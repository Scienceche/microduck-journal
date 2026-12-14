#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""固件 v4 补丁 (2026-12-14 09:40): "停稳再交"的倾角闸门前倾 / 侧倾分开设阈值 + 连续稳定拍数。可重复执行 (标记: trunk_within)。

为什么 (证据链: 12-14 记录 §8.16; decel_fall/release_probe.py, walk_lean_stats.py, gate_variants.py):
  - 仿真: 摇杆回中后在役 walk 复合体停下来后躯干稳定侧倾 3.7–3.8° (p5 2.7 / p95 4.8), 前倾回到 +0.6° —— v3 的"两面都 ≤3°"
    让 92–95% 的松杆等满 250 拍兜底 (闸门形同虚设)。
  - 真机: 行驶 8.8 分钟里 45% 的帧侧倾 >3° (摆动 ±5–6.6°)。
  - 真机 104 次交接: "前倾 ≤3° 且 侧倾 ≤6°" 与 "两面 ≤3°" 同样挡掉 8 次摔里的 7 次, 但放行的没摔交接 71 次 vs 36 次。
  - 回中后躯干还要摆 1 s 左右 (前倾 5–95% 带 在 0.5 s 时 -6°…+7.6°, 2 s 才收到 -2.3°…+2.8°): 某一拍恰好过零不等于停稳 → 要连续若干拍都稳。
改动:
  control.rs
    standing_after_dwell(.., calm_needed, &mut calm_run): 闸门要连续 calm_needed 拍满足 (0/1 = v3 的"某一拍满足就交");
    trunk_upright → trunk_within(gravity, fwd_deg, fwd_one_sided, lat_deg): 前倾单向 (只挡往前栽), 侧倾双向, 各自可关;
    walk_is_calm 带上两个阈值; Controller 加 standing_dwell_fwd_deg / standing_dwell_lat_deg / standing_dwell_calm_ticks
    (+ getter/setter, carry_over, reset 清 stand_calm_ticks); 旧测试按新签名机械更新; 新增 纯逻辑 2 个 + 端到端 2 个。
  main.rs
    ROBOTD_STANDING_DWELL_FWD_DEG / ROBOTD_STANDING_DWELL_LAT_DEG / ROBOTD_STANDING_DWELL_CALM_TICKS; 启动日志那一行带上。
  standing_dwell_tests.rs  解析 2 个。
  不设新变量时行为与 v3 完全相同 (旧测试原样通过即证)。守则 §1: 落盘执行; 锚点 assert; 备份 (*.bak-v4-*); 打完 grep 复核。
改前 v3 源码另存: E:/duck_work/fw_backup_20261214/src_v3/。
"""
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

S = Path(r"E:\duck_work\kissqy-firmware\robotd\src")
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")


def cut(s, start, end):
    """返回 (之前, 含 start..end 的整块, 之后); start / end 必须各恰好出现 1 次。"""
    assert s.count(start) == 1, "起点应恰好 1 次: %r (%d)" % (start[:60], s.count(start))
    i = s.index(start)
    j = s.index(end, i) + len(end)
    assert s.count(end) == 1, "终点应恰好 1 次: %r (%d)" % (end[:60], s.count(end))
    return s[:i], s[i:j], s[j:]


def rep(s, old, new, n=1):
    assert s.count(old) == n, "锚点应出现 %d 次: %r (%d)" % (n, old[:60], s.count(old))
    return s.replace(old, new)


# ---------------------------------------------------------------- control.rs: 非测试部分 ----------------------------------------------------------------
DWELL_FN = r'''/// `calm` is the caller's verdict on the tick — walk's own last output under the action gate,
/// the trunk within the lean gates ([`walk_is_calm`]) — and a gated handover waits past the
/// dwell for `calm_needed` calm ticks in a row (`calm_run` carries that count and is advanced
/// here; 0 or 1 is a single calm tick), but never past [`MAX_STANDING_DWELL_TICKS`], or a walk
/// that never calms would park the standing network for good.
///
/// Why a run and not a tick (v4, 2026-12-14): in the simulator the trunk keeps swaying for the
/// first second after the stick centres — the forward lean's 5–95% band is −6°…+7.6° at 0.5 s
/// and only closes to −2.3°…+2.8° at 2 s (`decel_fall/release_probe.py`) — so one sample
/// through plumb hands over a duck that is still moving.
fn standing_after_dwell(
    in_band: bool,
    walk_driving: bool,
    dwell: u32,
    calm: bool,
    gate: bool,
    band_ticks: &mut u32,
    calm_needed: u32,
    calm_run: &mut u32,
) -> bool {
    if !walk_driving || dwell == 0 {
        *band_ticks = 0;
        *calm_run = 0;
        return in_band;
    }
    *band_ticks = if in_band {
        band_ticks.saturating_add(1)
    } else {
        0
    };
    // The stick leaving the band, or one off tick, starts the calm count over.
    *calm_run = if gate && calm && in_band {
        calm_run.saturating_add(1)
    } else {
        0
    };
    let gate_open = !gate
        || *calm_run >= calm_needed.max(1)
        || *band_ticks >= MAX_STANDING_DWELL_TICKS;
    in_band && *band_ticks > dwell && gate_open
}
'''

TRUNK_FN = r'''/// Whether the trunk may be handed to a standing network: the forward lean (`gravity[0]`,
/// positive when tipping forward) under `fwd_deg`, and the sideways lean (`gravity[1]`) under
/// `lat_deg` — an axis switched off by a value at or below zero, or not finite. A gravity that
/// is not a direction — zero length, or not finite — never passes a gate that is on: an
/// unknown trunk must not be handed over.
///
/// The forward limit is one-sided when `fwd_one_sided` is set: only a duck tipping *forward*
/// is held. None of the replica's recorded falls started leaning back, and a backward lean is
/// not a fall into the next step. With only the symmetric `ROBOTD_STANDING_DWELL_TILT_DEG` set
/// it stays two-sided, as in v3.
///
/// Why two limits (v4, 2026-12-14). The replica's 104 recorded releases, duplicates out, 8
/// falls: "forward 3°, sideways 6°" holds 7 of the 8 and lets 71 of the 96 standing releases
/// through, where 3° on both axes holds the same 7 and lets only 36 through
/// (`decel_fall/gate_variants.py`). And in the simulator the walk network, holding a centred
/// stick, comes to rest with the trunk about 3.8° off plumb sideways, 5–95% band 2.7°…4.8°
/// (`decel_fall/release_probe.py`); the replica sways ±5–6.6° sideways while it walks (8.8 min
/// of blackbox, `decel_fall/walk_lean_stats.py`). A 3° sideways gate parks 92–95% of releases
/// on the 5 s cap, which is no gate at all.
fn trunk_within(gravity: [f64; 3], fwd_deg: f32, fwd_one_sided: bool, lat_deg: f32) -> bool {
    let fwd_on = fwd_deg.is_finite() && fwd_deg > 0.0;
    let lat_on = lat_deg.is_finite() && lat_deg > 0.0;
    if !fwd_on && !lat_on {
        return true;
    }
    let sq = |v: f64| v * v;
    let norm = (sq(gravity[0]) + sq(gravity[1]) + sq(gravity[2])).sqrt();
    if !norm.is_finite() || !(0.5..=1.5).contains(&norm) {
        return false;
    }
    let lean = |g: f64| (g / norm).clamp(-1.0, 1.0).asin();
    let limit = |deg: f32| f64::from(deg).to_radians();
    let forward = if !fwd_on {
        true
    } else if fwd_one_sided {
        lean(gravity[0]) <= limit(fwd_deg)
    } else {
        lean(gravity[0]).abs() <= limit(fwd_deg)
    };
    let sideways = !lat_on || lean(gravity[1]).abs() <= limit(lat_deg);
    forward && sideways
}

/// The caller's verdict for [`standing_after_dwell`]: walk's largest leg action under the
/// action gate, and the trunk within the lean gates ([`trunk_within`]) — each gate only when
/// it is configured.
fn walk_is_calm(
    action_max: f32,
    last_leg_absmax: f32,
    gravity: [f64; 3],
    fwd_deg: f32,
    fwd_one_sided: bool,
    lat_deg: f32,
) -> bool {
    (action_max <= 0.0 || last_leg_absmax <= action_max)
        && trunk_within(gravity, fwd_deg, fwd_one_sided, lat_deg)
}
'''

FIELDS = r'''    /// The standing dwell's symmetric lean gate, in degrees off plumb on either axis: `0.0` —
    /// the default — is no gate. Used for an axis only while that axis's own gate is off.
    standing_dwell_tilt_deg: f32,
    /// v4 (2026-12-14): the forward lean gate in degrees, one-sided — only a duck tipping
    /// forward is held. `0.0` is off, and the symmetric gate applies to this axis instead.
    standing_dwell_fwd_deg: f32,
    /// v4: the sideways lean gate in degrees, two-sided. `0.0` is off, as above.
    standing_dwell_lat_deg: f32,
    /// v4: how many calm ticks in a row a gated handover waits for; `0` is one tick (v3).
    standing_dwell_calm_ticks: u32,
    /// Consecutive ticks the gates have found calm while the stick was centred and walk drove.
    stand_calm_ticks: u32,
}
'''

SETTERS = r'''
    /// v4: Set the standing dwell's forward lean gate in degrees, one-sided — past the dwell,
    /// walk keeps driving while the trunk tips forward more than this. `0.0` — and any negative
    /// value, which cannot be meant — is off for this axis, which then falls back to the
    /// symmetric gate. Has no effect without a dwell. See [`trunk_within`].
    pub fn set_standing_dwell_fwd_deg(&mut self, deg: f32) {
        self.standing_dwell_fwd_deg = if deg.is_finite() && deg > 0.0 {
            deg
        } else {
            0.0
        };
    }

    /// v4: The forward lean gate in force; `0.0` is off for this axis.
    pub fn standing_dwell_fwd_deg(&self) -> f32 {
        self.standing_dwell_fwd_deg
    }

    /// v4: Set the standing dwell's sideways lean gate in degrees, two-sided; off and fallback
    /// as for the forward one.
    pub fn set_standing_dwell_lat_deg(&mut self, deg: f32) {
        self.standing_dwell_lat_deg = if deg.is_finite() && deg > 0.0 {
            deg
        } else {
            0.0
        };
    }

    /// v4: The sideways lean gate in force; `0.0` is off for this axis.
    pub fn standing_dwell_lat_deg(&self) -> f32 {
        self.standing_dwell_lat_deg
    }

    /// v4: Set how many calm ticks in a row a gated handover waits for — at 50 Hz, 10 is a
    /// fifth of a second. `0` — the default — is one tick, the v3 rule. Clamped to
    /// [`MAX_STANDING_DWELL_TICKS`]. Has no effect without a dwell and a gate.
    pub fn set_standing_dwell_calm_ticks(&mut self, ticks: u32) {
        self.standing_dwell_calm_ticks = ticks.min(MAX_STANDING_DWELL_TICKS);
    }

    /// v4: The calm run in force, after clamping; `0` is one tick.
    pub fn standing_dwell_calm_ticks(&self) -> u32 {
        self.standing_dwell_calm_ticks
    }
'''

LEAN_GATE_FINAL = r'''    /// The lean gate as the rule reads it: `(forward limit, forward is one-sided, sideways
    /// limit)`. An axis with its own gate set uses it; otherwise the symmetric one, two-sided.
    fn lean_gate(&self) -> (f32, bool, f32) {
        let sym = self.standing_dwell_tilt_deg;
        let fwd_own = self.standing_dwell_fwd_deg > 0.0;
        let lat_own = self.standing_dwell_lat_deg > 0.0;
        (
            if fwd_own { self.standing_dwell_fwd_deg } else { sym },
            fwd_own,
            if lat_own { self.standing_dwell_lat_deg } else { sym },
        )
    }

    /// Whether any lean gate is on.
    fn lean_gate_on(&self) -> bool {
        self.standing_dwell_tilt_deg > 0.0
            || self.standing_dwell_fwd_deg > 0.0
            || self.standing_dwell_lat_deg > 0.0
    }
'''

STEP = r'''                        // A tick is calm when every configured gate is satisfied: walk's own
                        // output under the action gate, the trunk within the lean gates.
                        let (fwd_deg, fwd_one_sided, lat_deg) = self.lean_gate();
                        let calm = walk_is_calm(
                            self.standing_dwell_action_max,
                            last_leg_absmax,
                            sensors.imu.gravity,
                            fwd_deg,
                            fwd_one_sided,
                            lat_deg,
                        );
                        let gated = self.standing_dwell_action_max > 0.0 || self.lean_gate_on();
                        let standing = standing_after_dwell(
                            in_band,
                            self.last_net == Some(Net::Walk),
                            self.standing_dwell_ticks,
                            calm,
                            gated,
                            &mut self.stand_band_ticks,
                            self.standing_dwell_calm_ticks,
                            &mut self.stand_calm_ticks,
                        ) || (body_active && self.policy.has_standing());
'''

# ---------------------------------------------------------------- control.rs: 测试 ----------------------------------------------------------------
TRUNK_TEST = r'''    /// v4: the lean gate measures each lean off the observed gravity under its own limit. The
    /// symmetric setting is two-sided on both axes; the per-axis forward setting holds only a
    /// duck tipping forward — none of the recorded falls started leaning back. A gravity that is
    /// not a direction never passes a gate that is on; with every gate off anything passes.
    #[test]
    fn trunk_within_measures_each_lean() {
        let lean = |fwd_deg: f64, lat_deg: f64| {
            let (f, l) = (fwd_deg.to_radians(), lat_deg.to_radians());
            [f.sin() * l.cos(), l.sin(), -f.cos() * l.cos()]
        };
        // Symmetric — the v3 setting: both leans two-sided.
        assert!(trunk_within(lean(3.9, 0.0), 4.0, false, 4.0));
        assert!(!trunk_within(lean(3.9, 0.0), 3.0, false, 3.0));
        assert!(!trunk_within(lean(-3.9, 0.0), 3.0, false, 3.0), "leaning back is leaning too");
        assert!(!trunk_within(lean(0.0, 5.0), 3.0, false, 3.0), "sideways");
        assert!(trunk_within(lean(0.0, 2.0), 3.0, false, 3.0));
        // Per-axis: forward one-sided at 3°, sideways at 6°.
        assert!(trunk_within(lean(0.0, 3.8), 3.0, true, 6.0), "the walk network's resting sideways lean passes");
        assert!(trunk_within(lean(0.0, 5.9), 3.0, true, 6.0));
        assert!(!trunk_within(lean(3.8, 0.0), 3.0, true, 6.0), "tipping forward is held");
        assert!(trunk_within(lean(2.9, 0.0), 3.0, true, 6.0));
        assert!(trunk_within(lean(-3.8, 0.0), 3.0, true, 6.0), "leaning back is not a fall into the next step");
        assert!(!trunk_within(lean(0.0, 6.4), 3.0, true, 6.0), "sideways past 6° is held");
        assert!(!trunk_within(lean(0.0, -6.4), 3.0, true, 6.0), "either way");
        // One axis set: the other is off.
        assert!(trunk_within(lean(0.0, 20.0), 0.0, true, 0.0), "no gate: anything passes");
        assert!(trunk_within(lean(20.0, 20.0), 0.0, true, 0.0));
        assert!(!trunk_within(lean(20.0, 0.0), 3.0, true, 0.0), "forward only");
        assert!(trunk_within(lean(0.0, 20.0), 3.0, true, 0.0), "forward only: sideways is off");
        assert!(trunk_within(lean(20.0, 0.0), 0.0, true, 6.0), "sideways only: forward is off");
        assert!(!trunk_within(lean(0.0, 20.0), 0.0, true, 6.0), "sideways only");
        assert!(!trunk_within([f64::NAN, 0.0, -1.0], 3.0, true, 6.0), "not a direction: not upright");
        assert!(!trunk_within([0.0, 0.0, 0.0], 0.0, true, 6.0), "no gravity: not upright");
    }
'''

RUN_TEST = r'''    /// v4: a gated handover waits for `calm_needed` calm ticks in a row, not one — the trunk
    /// sways for a second or so after the stick centres — and an off tick, or the stick leaving
    /// the band, starts the count over. With no gate on there is nothing to wait for, and the
    /// cap still hands over if calm never lasts that long.
    #[test]
    fn a_gate_needs_calm_ticks_in_a_row() {
        let (mut band, mut calm_run) = (0, 0);
        for _ in 0..3 {
            assert!(!standing_after_dwell(true, true, 3, false, true, &mut band, 3, &mut calm_run));
        }
        assert_eq!(calm_run, 0);
        assert!(!standing_after_dwell(true, true, 3, true, true, &mut band, 3, &mut calm_run), "one calm tick");
        assert!(!standing_after_dwell(true, true, 3, true, true, &mut band, 3, &mut calm_run), "two calm ticks");
        assert_eq!(calm_run, 2);
        assert!(!standing_after_dwell(true, true, 3, false, true, &mut band, 3, &mut calm_run), "off again: start over");
        assert_eq!(calm_run, 0);
        assert!(!standing_after_dwell(true, true, 3, true, true, &mut band, 3, &mut calm_run));
        assert!(!standing_after_dwell(false, true, 3, true, true, &mut band, 3, &mut calm_run), "stick off centre");
        assert_eq!((band, calm_run), (0, 0));
        for _ in 0..3 {
            assert!(!standing_after_dwell(true, true, 3, true, true, &mut band, 3, &mut calm_run), "the dwell first");
        }
        assert_eq!(calm_run, 3);
        assert!(standing_after_dwell(true, true, 3, true, true, &mut band, 3, &mut calm_run), "dwell served, calm all through");
        let (mut band, mut calm_run) = (0, 0);
        for _ in 0..3 {
            assert!(!standing_after_dwell(true, true, 3, true, false, &mut band, 10, &mut calm_run));
        }
        assert!(standing_after_dwell(true, true, 3, true, false, &mut band, 10, &mut calm_run), "no gate: nothing to wait for");
        assert_eq!(calm_run, 0, "no gate: nothing is counted");
        let (mut band, mut calm_run) = (0, 0);
        for _ in 0..(MAX_STANDING_DWELL_TICKS - 1) {
            assert!(!standing_after_dwell(true, true, 3, false, true, &mut band, 50, &mut calm_run));
        }
        assert!(standing_after_dwell(true, true, 3, false, true, &mut band, 50, &mut calm_run), "cap: hand over though calm never lasted");
    }
'''

E2E_TESTS = r'''    /// End to end, v4: with a calm run asked for, two calm ticks in a row still leave walk on the
    /// stick; the third hands over.
    #[test]
    #[ignore = "requires ONNX Runtime >= 1.23"]
    fn a_calm_run_hands_over_only_after_calm_ticks_in_a_row() {
        let fixtures = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../duck-control/tests/fixtures");
        let mut controller = Controller::new(
            Policy::load(
                &duck_control::policy::PolicyPaths {
                    walk: fixtures.join("lstm.onnx"),
                    stand: Some(fixtures.join("feedforward.onnx")),
                    ..Default::default()
                },
                0.05,
            )
            .unwrap(),
            Tuning::default(),
            SkillTuning::default(),
        );
        controller.set_standing_dwell_ticks(2);
        controller.set_standing_dwell_action_max(0.5);
        controller.set_standing_dwell_calm_ticks(3);
        let sensors = duck_control::Sensors::default();
        let drive = Command {
            twist: [0.3, 0.0, 0.0],
            ..Default::default()
        };
        let centre = Command::default();
        let label = |controller: &mut Controller, command: &Command| {
            controller
                .step(&sensors, command, false, 0.02, 1.0)
                .unwrap()
                .label
                .to_string()
        };

        assert_eq!(label(&mut controller, &drive), "walk");
        // Ticks 1–2 are the dwell.
        for tick in 1..=2 {
            controller.last_action = [0.0; ACTION_LEN];
            controller.last_action[3] = 2.0;
            assert_eq!(label(&mut controller, &centre), "walk", "dwell tick {tick}");
        }
        // Ticks 3–4: the legs are calm, but only one and two calm ticks in a row.
        for run in 1..=2 {
            controller.last_action = [0.0; ACTION_LEN];
            assert_eq!(label(&mut controller, &centre), "walk", "calm tick {run} of 3");
        }
        controller.last_action = [0.0; ACTION_LEN];
        assert_eq!(label(&mut controller, &centre), "stand", "third calm tick in a row");
    }

    /// End to end, v4: a 4° sideways lean passes a 6° sideways gate, a 4° forward lean is held
    /// by the 3° forward gate, and 4° back is let through — the forward gate is one-sided.
    #[test]
    #[ignore = "requires ONNX Runtime >= 1.23"]
    fn per_axis_lean_gates_hold_only_what_they_are_set_to() {
        let fixtures = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../duck-control/tests/fixtures");
        let mut controller = Controller::new(
            Policy::load(
                &duck_control::policy::PolicyPaths {
                    walk: fixtures.join("lstm.onnx"),
                    stand: Some(fixtures.join("feedforward.onnx")),
                    ..Default::default()
                },
                0.05,
            )
            .unwrap(),
            Tuning::default(),
            SkillTuning::default(),
        );
        controller.set_standing_dwell_ticks(1);
        controller.set_standing_dwell_fwd_deg(3.0);
        controller.set_standing_dwell_lat_deg(6.0);
        let mut sensors = duck_control::Sensors::default();
        let drive = Command {
            twist: [0.3, 0.0, 0.0],
            ..Default::default()
        };
        let centre = Command::default();
        let label = |controller: &mut Controller, sensors: &duck_control::Sensors, command: &Command| {
            controller
                .step(sensors, command, false, 0.02, 1.0)
                .unwrap()
                .label
                .to_string()
        };
        // One tick walking, then the centred stick with the trunk at `gravity`: the first
        // centred tick is the dwell, the second is the verdict.
        let mut verdict = |controller: &mut Controller, gravity: [f64; 3]| -> String {
            sensors.imu.gravity = [0.0, 0.0, -1.0];
            assert_eq!(label(controller, &sensors, &drive), "walk");
            controller.last_action = [0.0; ACTION_LEN];
            sensors.imu.gravity = gravity;
            assert_eq!(label(controller, &sensors, &centre), "walk", "the dwell tick");
            label(controller, &sensors, &centre)
        };
        let d = 4.0f64.to_radians();
        assert_eq!(verdict(&mut controller, [0.0, d.sin(), -d.cos()]), "stand", "4° sideways passes a 6° sideways gate");
        assert_eq!(verdict(&mut controller, [d.sin(), 0.0, -d.cos()]), "walk", "4° forward is held by the 3° forward gate");
        assert_eq!(verdict(&mut controller, [-d.sin(), 0.0, -d.cos()]), "stand", "4° back is let through: the forward gate is one-sided");
    }

'''


def patch_control():
    p = S / "control.rs"
    s = p.read_text(encoding="utf-8")
    if "fn trunk_within(" in s:
        print("已打过, 不重复: control.rs")
        return
    shutil.copy2(p, p.with_name(p.name + ".bak-v4-" + STAMP))

    # ---- 非测试部分 ----
    i = s.index("mod tests {\n    use super::*;")
    head, T = s[:i], s[i:]

    before, _, after = cut(head, "/// `calm` is the caller's verdict on the tick — walk's own last output under the action gate,",
                           "    in_band && *band_ticks > dwell && gate_open\n}\n")
    head = before + DWELL_FN + after
    before, _, after = cut(head, "/// Whether the trunk is upright enough to hand a standing network the duck: both leans —",
                           "    (action_max <= 0.0 || last_leg_absmax <= action_max) && trunk_upright(gravity, tilt_deg)\n}\n")
    head = before + TRUNK_FN + after
    before, _, after = cut(head, "    /// The standing dwell's lean gate, in degrees off plumb on either axis: `0.0` — the\n",
                           "    standing_dwell_tilt_deg: f32,\n}\n")
    head = before + FIELDS + after
    head = rep(head, "            standing_dwell_tilt_deg: 0.0,\n        }\n",
               "            standing_dwell_tilt_deg: 0.0,\n            standing_dwell_fwd_deg: 0.0,\n            standing_dwell_lat_deg: 0.0,\n"
               "            standing_dwell_calm_ticks: 0,\n            stand_calm_ticks: 0,\n        }\n")
    head = rep(head, "        self.standing_dwell_tilt_deg = from.standing_dwell_tilt_deg;\n",
               "        self.standing_dwell_tilt_deg = from.standing_dwell_tilt_deg;\n        self.standing_dwell_fwd_deg = from.standing_dwell_fwd_deg;\n"
               "        self.standing_dwell_lat_deg = from.standing_dwell_lat_deg;\n        self.standing_dwell_calm_ticks = from.standing_dwell_calm_ticks;\n"
               "        self.stand_calm_ticks = from.stand_calm_ticks;\n")
    head = rep(head, "    /// the trunk is within this of plumb on both axes ([`trunk_upright`]). `0.0` — and any\n"
                     "    /// negative value, which cannot be meant — is no gate. Has no effect without a dwell.\n",
               "    /// the trunk is within this of plumb on both axes ([`trunk_within`]). `0.0` — and any\n"
               "    /// negative value, which cannot be meant — is no gate. Has no effect without a dwell.\n"
               "    /// An axis with its own gate set (v4) does not use it.\n")
    before, _, after = cut(head, "    /// The standing dwell's lean gate in force; `0.0` is no gate.\n",
                           "    pub fn standing_dwell_tilt_deg(&self) -> f32 {\n        self.standing_dwell_tilt_deg\n    }\n")
    head = before + ("    /// The standing dwell's symmetric lean gate in force; `0.0` is no gate.\n"
                     "    pub fn standing_dwell_tilt_deg(&self) -> f32 {\n        self.standing_dwell_tilt_deg\n    }\n") + SETTERS + LEAN_GATE_FINAL + after
    head = rep(head, "        // The dwell setting survives a reset; a half-served dwell does not.\n        self.stand_band_ticks = 0;\n",
               "        // The dwell setting survives a reset; a half-served dwell does not.\n        self.stand_band_ticks = 0;\n        self.stand_calm_ticks = 0;\n")
    before, _, after = cut(head, "                        // A tick is calm when every configured gate is satisfied: walk's own\n",
                           "                            &mut self.stand_band_ticks,\n                        ) || (body_active && self.policy.has_standing());\n")
    head = before + STEP + after

    # ---- 测试部分 ----
    before, _, after = cut(T, "    /// The lean gate measures both leans off the observed gravity, forward and sideways; a\n",
                           "        assert!(!trunk_upright([0.0, 0.0, 0.0], 3.0), \"no gravity: not upright\");\n    }\n")
    T = before + TRUNK_TEST + after
    T = rep(T, '], 3.0), "leaning: not calm though the legs are");', '], 3.0, false, 3.0), "leaning: not calm though the legs are");')
    T = rep(T, "plumb, 3.0)", "plumb, 3.0, false, 3.0)", n=3)
    T = rep(T, "], 0.0)", "], 0.0, false, 0.0)", n=2)
    T, n_decl = re.subn(r"(?m)^(\s*)let mut band = [^;\n]+;\n", lambda m: m.group(0) + m.group(1) + "let mut calm_run = 0;\n", T)
    assert n_decl == 9, n_decl
    out, n_calls = [], 0
    for line in T.split("\n"):
        if "standing_after_dwell(" in line and "&mut band)" in line:
            line = line.replace("&mut band)", "&mut band, 0, &mut calm_run)")
            n_calls += 1
        out.append(line)
    T = "\n".join(out)
    assert n_calls == 21, n_calls
    before, _, after = cut(T, "    /// The setting is off unless asked for, clamped, kept across a reset and carried across a\n",
                           "    /// controller replacement — while a half-served dwell is not.\n")
    T = before + "    /// The setting is off unless asked for, clamped, kept across a reset and carried across a\n    /// controller replacement — while a half-served dwell is not.\n" + E2E_TESTS + after
    T = rep(T, "        old.set_standing_dwell_tilt_deg(3.0);\n        assert_eq!(old.standing_dwell_tilt_deg(), 3.0);\n",
            "        old.set_standing_dwell_tilt_deg(3.0);\n        assert_eq!(old.standing_dwell_tilt_deg(), 3.0);\n"
            "        assert_eq!(old.standing_dwell_fwd_deg(), 0.0, \"v4: no per-axis gate unless asked for\");\n"
            "        assert_eq!(old.standing_dwell_lat_deg(), 0.0);\n"
            "        assert_eq!(old.standing_dwell_calm_ticks(), 0, \"v4: one calm tick unless asked for more\");\n"
            "        old.set_standing_dwell_fwd_deg(-2.0);\n        assert_eq!(old.standing_dwell_fwd_deg(), 0.0, \"negative: off\");\n"
            "        old.set_standing_dwell_lat_deg(f32::NAN);\n        assert_eq!(old.standing_dwell_lat_deg(), 0.0, \"not a number: off\");\n"
            "        old.set_standing_dwell_fwd_deg(3.0);\n        old.set_standing_dwell_lat_deg(6.0);\n"
            "        old.set_standing_dwell_calm_ticks(u32::MAX);\n        assert_eq!(old.standing_dwell_calm_ticks(), MAX_STANDING_DWELL_TICKS);\n")
    T = rep(T, "        assert_eq!(replacement.standing_dwell_tilt_deg(), 3.0, \"the lean gate carries over too\");\n",
            "        assert_eq!(replacement.standing_dwell_tilt_deg(), 3.0, \"the lean gate carries over too\");\n"
            "        assert_eq!(replacement.standing_dwell_fwd_deg(), 3.0, \"v4: the per-axis gates carry over too\");\n"
            "        assert_eq!(replacement.standing_dwell_lat_deg(), 6.0);\n"
            "        assert_eq!(replacement.standing_dwell_calm_ticks(), MAX_STANDING_DWELL_TICKS, \"v4: the calm run carries over too\");\n"
            "        assert_eq!(replacement.stand_calm_ticks, old.stand_calm_ticks, \"v4: the half-served calm run carries over with the dwell\");\n")
    T = rep(T, "        assert_eq!(replacement.stand_band_ticks, 0);\n    }\n",
            "        assert_eq!(replacement.stand_band_ticks, 0);\n        assert_eq!(replacement.stand_calm_ticks, 0, \"v4: a half-served calm run does not survive a reset either\");\n    }\n")
    # 新增的纯逻辑测试放在动作闸门测试之后
    T = rep(T, "    /// The gate never acts before the dwell is served: a calm walk still waits its ticks.\n",
            RUN_TEST + "\n    /// The gate never acts before the dwell is served: a calm walk still waits its ticks.\n")

    s = head + T
    assert "trunk_upright" not in s, "旧函数名还有残留"
    p.write_text(s, encoding="utf-8")
    print("已打补丁: control.rs")


# ---------------------------------------------------------------- main.rs ----------------------------------------------------------------
MAIN_CONSTS = r'''const STANDING_DWELL_TILT_DEG_ENV: &str = "ROBOTD_STANDING_DWELL_TILT_DEG";

/// v4 (2026-12-14): the lean gate's per-axis limits, in degrees. [`STANDING_DWELL_FWD_DEG_ENV`]
/// holds a duck tipping *forward* more than this; [`STANDING_DWELL_LAT_DEG_ENV`] one leaning
/// more than this sideways. Each, when unset, blank or `0`, leaves that axis to the symmetric
/// [`STANDING_DWELL_TILT_DEG_ENV`]. [`STANDING_DWELL_CALM_TICKS_ENV`]: a gated handover waits
/// for this many calm ticks in a row; unset, blank or `0` is one tick, as in v3.
const STANDING_DWELL_FWD_DEG_ENV: &str = "ROBOTD_STANDING_DWELL_FWD_DEG";
const STANDING_DWELL_LAT_DEG_ENV: &str = "ROBOTD_STANDING_DWELL_LAT_DEG";
const STANDING_DWELL_CALM_TICKS_ENV: &str = "ROBOTD_STANDING_DWELL_CALM_TICKS";
'''

MAIN_PARSE = r'''fn parse_standing_dwell_tilt_deg(raw: &str) -> Option<f32> {
    parse_standing_dwell_action_max(raw)
}

/// v4: The per-axis lean gates, read like the symmetric one.
fn parse_standing_dwell_fwd_deg(raw: &str) -> Option<f32> {
    parse_standing_dwell_tilt_deg(raw)
}

fn parse_standing_dwell_lat_deg(raw: &str) -> Option<f32> {
    parse_standing_dwell_tilt_deg(raw)
}

/// v4: The calm run asked for by [`STANDING_DWELL_CALM_TICKS_ENV`], read like the dwell.
fn parse_standing_dwell_calm_ticks(raw: &str) -> Option<u32> {
    parse_standing_dwell(raw)
}
'''

MAIN_APPLY = r'''                controller.set_standing_dwell_tilt_deg(tilt.unwrap_or(0.0));
                let raw_fwd = std::env::var(STANDING_DWELL_FWD_DEG_ENV).unwrap_or_default();
                let fwd = parse_standing_dwell_fwd_deg(&raw_fwd);
                if fwd.is_none() && !raw_fwd.trim().is_empty() {
                    tracing::warn!(
                        value = %raw_fwd,
                        "standing dwell forward lean gate: not a non-negative number of degrees; using none"
                    );
                }
                controller.set_standing_dwell_fwd_deg(fwd.unwrap_or(0.0));
                let raw_lat = std::env::var(STANDING_DWELL_LAT_DEG_ENV).unwrap_or_default();
                let lat = parse_standing_dwell_lat_deg(&raw_lat);
                if lat.is_none() && !raw_lat.trim().is_empty() {
                    tracing::warn!(
                        value = %raw_lat,
                        "standing dwell sideways lean gate: not a non-negative number of degrees; using none"
                    );
                }
                controller.set_standing_dwell_lat_deg(lat.unwrap_or(0.0));
                let raw_calm = std::env::var(STANDING_DWELL_CALM_TICKS_ENV).unwrap_or_default();
                let calm = parse_standing_dwell_calm_ticks(&raw_calm);
                if calm.is_none() && !raw_calm.trim().is_empty() {
                    tracing::warn!(
                        value = %raw_calm,
                        "standing dwell calm ticks: not a non-negative tick count; using one"
                    );
                }
                controller.set_standing_dwell_calm_ticks(calm.unwrap_or(0));
                tracing::warn!(
                    standing_dwell_ticks = controller.standing_dwell_ticks(),
                    standing_dwell_action_max = controller.standing_dwell_action_max(),
                    standing_dwell_tilt_deg = controller.standing_dwell_tilt_deg(),
                    standing_dwell_fwd_deg = controller.standing_dwell_fwd_deg(),
                    standing_dwell_lat_deg = controller.standing_dwell_lat_deg(),
                    standing_dwell_calm_ticks = controller.standing_dwell_calm_ticks(),
                    "standing dwell: walk keeps a centred stick this many ticks before stand takes over (0 = prototype rule); action gate: walk's largest leg action must be at or under this (0 = none); lean gate: trunk must be within this many degrees of plumb on both axes on any axis without its own gate (0 = none); forward lean gate: a duck tipping forward more than this many degrees is held (0 = use the lean gate); sideways lean gate: likewise for sideways (0 = use the lean gate); calm ticks: a gated handover waits for this many calm ticks in a row (0 = one)"
                );
'''

OLD_LOG_HEAD = '''                controller.set_standing_dwell_tilt_deg(tilt.unwrap_or(0.0));
                tracing::warn!(
                    standing_dwell_ticks = controller.standing_dwell_ticks(),
                    standing_dwell_action_max = controller.standing_dwell_action_max(),
                    standing_dwell_tilt_deg = controller.standing_dwell_tilt_deg(),
                    "standing dwell: walk keeps a centred stick this many ticks before stand takes over (0 = prototype rule); action gate: walk's largest leg action must be at or under this (0 = none); lean gate: trunk must be within this many degrees of plumb on both axes (0 = none)"
                );
'''


def patch_main():
    p = S / "main.rs"
    s = p.read_text(encoding="utf-8")
    if "STANDING_DWELL_FWD_DEG_ENV" in s:
        print("已打过, 不重复: main.rs")
        return
    shutil.copy2(p, p.with_name(p.name + ".bak-v4-" + STAMP))
    s = rep(s, 'const STANDING_DWELL_TILT_DEG_ENV: &str = "ROBOTD_STANDING_DWELL_TILT_DEG";\n', MAIN_CONSTS)
    s = rep(s, "fn parse_standing_dwell_tilt_deg(raw: &str) -> Option<f32> {\n    parse_standing_dwell_action_max(raw)\n}\n", MAIN_PARSE)
    s = rep(s, OLD_LOG_HEAD, MAIN_APPLY)
    p.write_text(s, encoding="utf-8")
    print("已打补丁: main.rs")


PARSER_TESTS = r'''

#[test]
fn per_axis_lean_gates_are_read_like_the_symmetric_one() {
    assert_eq!(parse_standing_dwell_fwd_deg(""), None);
    assert_eq!(parse_standing_dwell_fwd_deg("0"), Some(0.0));
    assert_eq!(parse_standing_dwell_fwd_deg("3"), Some(3.0));
    assert_eq!(parse_standing_dwell_lat_deg(" 6.5 "), Some(6.5));
    for raw in ["-3", "NaN", "inf", "3deg", "big", "1e400"] {
        assert_eq!(parse_standing_dwell_fwd_deg(raw), None, "{raw:?}");
        assert_eq!(parse_standing_dwell_lat_deg(raw), None, "{raw:?}");
    }
}

#[test]
fn calm_ticks_are_read_like_the_dwell() {
    assert_eq!(parse_standing_dwell_calm_ticks(""), None);
    assert_eq!(parse_standing_dwell_calm_ticks("0"), Some(0));
    assert_eq!(parse_standing_dwell_calm_ticks(" 10 "), Some(10));
    for raw in ["-5", "1.5", "10ms", "one second", "1e2", "99999999999"] {
        assert_eq!(parse_standing_dwell_calm_ticks(raw), None, "{raw:?}");
    }
}
'''


def patch_tests_file():
    p = S / "standing_dwell_tests.rs"
    s = p.read_text(encoding="utf-8")
    if "per_axis_lean_gates_are_read_like_the_symmetric_one" in s:
        print("已打过, 不重复: standing_dwell_tests.rs")
        return
    shutil.copy2(p, p.with_name(p.name + ".bak-v4-" + STAMP))
    s = rep(s, '//! to the prototype\'s immediate handover (replica option, 2026-12-14).\n',
            '//! to the prototype\'s immediate handover (replica option, 2026-12-14). v4 the same day: the\n'
            '//! lean gate\'s per-axis limits and the calm run.\n')
    assert s.endswith("}\n"), repr(s[-20:])
    s = s + PARSER_TESTS
    p.write_text(s, encoding="utf-8")
    print("已打补丁: standing_dwell_tests.rs")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    patch_control()
    patch_main()
    patch_tests_file()
    c = (S / "control.rs").read_text(encoding="utf-8")
    for k in ("fn trunk_within(", "fn walk_is_calm(", "stand_calm_ticks", "standing_dwell_fwd_deg", "fn lean_gate(&self)",
              "fn lean_gate_on(&self)", "fn trunk_within_measures_each_lean", "fn a_gate_needs_calm_ticks_in_a_row",
              "fn a_calm_run_hands_over_only_after_calm_ticks_in_a_row", "fn per_axis_lean_gates_hold_only_what_they_are_set_to"):
        assert k in c, k
    assert "trunk_upright" not in c
    # 旧测试 21 处 + a_gate_needs_calm_ticks_in_a_row 12 行 (step() 里是 &mut self.stand_calm_ticks, 不计)
    assert c.count("&mut calm_run)") >= 21 + 12, c.count("&mut calm_run)")
    m = (S / "main.rs").read_text(encoding="utf-8")
    for k in ("ROBOTD_STANDING_DWELL_FWD_DEG", "ROBOTD_STANDING_DWELL_LAT_DEG", "ROBOTD_STANDING_DWELL_CALM_TICKS",
              "fn parse_standing_dwell_fwd_deg", "fn parse_standing_dwell_lat_deg", "fn parse_standing_dwell_calm_ticks",
              "standing_dwell_calm_ticks = controller.standing_dwell_calm_ticks()"):
        assert k in m, k
    t = (S / "standing_dwell_tests.rs").read_text(encoding="utf-8")
    assert t.count("fn per_axis_lean_gates_are_read_like_the_symmetric_one") == 1 and t.count("fn calm_ticks_are_read_like_the_dwell") == 1
    print("复核通过: control.rs / main.rs / standing_dwell_tests.rs")


if __name__ == "__main__":
    main()
