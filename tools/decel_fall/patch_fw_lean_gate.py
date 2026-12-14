#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""固件 v3 补丁 (2026-12-14 08:45): 给"停稳再交"加躯干倾角闸门 ROBOTD_STANDING_DWELL_TILT_DEG。

依据 (12-14 记录 §8.13, 去重后的 104 次真机松杆交接, 8 次摔): 松杆那一拍躯干前倾 ≥3° 的 16 次里摔 6 次 (38%),
  3° 以内的 88 次里摔 2 次 (2%); 另一次是侧倾 9.5°。把在役 stand 网络喂真机重建的观测, 摔的交接它同样逐帧翻转,
  清"上一拍动作"挡不住 —— 是网络对"前倾 + 迈步中"状态的反应。走路网络会迈步, 让它接。
改动:
  control.rs     standing_after_dwell 的 action_ok 改名 calm (调用方合成"动作闸门 && 倾角闸门"的结论);
                 新增纯函数 trunk_upright(gravity, max_deg); Controller 加 standing_dwell_tilt_deg 字段/设置/读取, carry_over 带过去;
                 step() 里合成 calm / gated; 修正函数文档里引用的 (线序有错的) 旧统计; 新增 2 个纯测试 + 2 个真网络端到端断言。
  main.rs        环境变量常量、解析、设置、日志。
  standing_dwell_tests.rs   解析测试 3 个。
守则 §1: 落盘执行; 每个锚点 assert 恰好 1 次; 改前已备份 (*.bak-lean-20261214-084131); 打完 py 侧自检, Rust 侧在测试机跑。
"""
import sys
from pathlib import Path

SRC = Path(r"E:\duck_work\kissqy-firmware\robotd\src")


def patch(name, edits):
    p = SRC / name
    s = p.read_bytes().decode("utf-8")
    crlf = "\r\n" in s
    if crlf:
        s = s.replace("\r\n", "\n")
    assert "standing_dwell_tilt_deg" not in s, "%s 已经打过 v3" % name
    for old, new in edits:
        assert s.count(old) == 1, "%s: 锚点应恰好 1 次: %r (%d)" % (name, old[:60], s.count(old))
        s = s.replace(old, new)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf-8"))
    print("已打补丁: %s (%d 处)" % (name, len(edits)))


# ---------------------------------------------------------------- control.rs
LEAN5 = "[5.0f64.to_radians().sin(), 0.0, -5.0f64.to_radians().cos()]"
CONTROL = [
    ("""/// the configured standing dwell; `band_ticks` carries how many consecutive ticks the twist
/// has spent in the band while walk was driving, and is advanced here. `gate`: an action gate
/// is configured; `action_ok`: walk's own last output is under it.
""",
     """/// the configured standing dwell; `band_ticks` carries how many consecutive ticks the twist
/// has spent in the band while walk was driving, and is advanced here. `gate`: the action gate
/// or the lean gate is configured; `calm`: this tick satisfies every gate that is.
"""),
    ("""/// The action gate is the second half of the same finding: of 150 recorded handovers, every
/// one that ended in a fall came with a large leg action in walk's last output (half a radian
/// and up — the swing leg mid-step), and none of the 52 under 0.5 rad did. So past the dwell a
/// gated handover also waits for walk to calm below the gate — but never past
/// [`MAX_STANDING_DWELL_TICKS`], or a walk that never calms would park the standing network
/// for good.
fn standing_after_dwell(
    in_band: bool,
    walk_driving: bool,
    dwell: u32,
    action_ok: bool,
    gate: bool,
    band_ticks: &mut u32,
) -> bool {
""",
     """/// `calm` is the caller's verdict on the tick — walk's own last output under the action gate,
/// the trunk upright under the lean gate ([`walk_is_calm`]) — and a gated handover waits past
/// the dwell for a calm tick, but never past [`MAX_STANDING_DWELL_TICKS`], or a walk that never
/// calms would park the standing network for good.
fn standing_after_dwell(
    in_band: bool,
    walk_driving: bool,
    dwell: u32,
    calm: bool,
    gate: bool,
    band_ticks: &mut u32,
) -> bool {
"""),
    ("""    let gate_open = !gate || action_ok || *band_ticks >= MAX_STANDING_DWELL_TICKS;
    in_band && *band_ticks > dwell && gate_open
}
""",
     """    let gate_open = !gate || calm || *band_ticks >= MAX_STANDING_DWELL_TICKS;
    in_band && *band_ticks > dwell && gate_open
}

/// Whether the trunk is upright enough to hand a standing network the duck: both leans —
/// forward (`gravity[0]`) and sideways (`gravity[1]`) — within `max_deg` of plumb. `0.0` is no
/// lean gate. A gravity that is not a direction — zero length, or not finite — is not upright:
/// an unknown trunk must not be handed over.
///
/// The replica's recorded releases (2026-12-14, 104 handovers with the duplicates out, 8
/// falls): 6 of the 8 came with the trunk leaning forward 3° or more at the instant the stick
/// was centred, and one with it leaning 9.5° sideways; of the 88 released within 3° of plumb,
/// 2 fell. A forward lean is the duck already tipping into its next step, and the walk network
/// — the one that can step — is what catches it.
fn trunk_upright(gravity: [f64; 3], max_deg: f32) -> bool {
    if !(max_deg.is_finite() && max_deg > 0.0) {
        return true;
    }
    let sq = |v: f64| v * v;
    let norm = (sq(gravity[0]) + sq(gravity[1]) + sq(gravity[2])).sqrt();
    if !norm.is_finite() || !(0.5..=1.5).contains(&norm) {
        return false;
    }
    let limit = f64::from(max_deg).to_radians();
    [gravity[0], gravity[1]]
        .iter()
        .all(|g| (g / norm).clamp(-1.0, 1.0).asin().abs() <= limit)
}

/// The caller's verdict for [`standing_after_dwell`]: walk's largest leg action under the
/// action gate and the trunk upright under the lean gate — each gate only when it is configured.
fn walk_is_calm(action_max: f32, last_leg_absmax: f32, gravity: [f64; 3], tilt_deg: f32) -> bool {
    (action_max <= 0.0 || last_leg_absmax <= action_max) && trunk_upright(gravity, tilt_deg)
}
"""),
    ("""    /// The standing dwell's action gate, in raw action units: `0.0` — the default — is no
    /// gate. See [`standing_after_dwell`].
    standing_dwell_action_max: f32,
}
""",
     """    /// The standing dwell's action gate, in raw action units: `0.0` — the default — is no
    /// gate. See [`standing_after_dwell`].
    standing_dwell_action_max: f32,
    /// The standing dwell's lean gate, in degrees off plumb on either axis: `0.0` — the
    /// default — is no gate. See [`trunk_upright`].
    standing_dwell_tilt_deg: f32,
}
"""),
    ("""            standing_dwell_action_max: 0.0,
        }
    }
""",
     """            standing_dwell_action_max: 0.0,
            standing_dwell_tilt_deg: 0.0,
        }
    }
"""),
    ("""        self.standing_dwell_action_max = from.standing_dwell_action_max;
    }
""",
     """        self.standing_dwell_action_max = from.standing_dwell_action_max;
        self.standing_dwell_tilt_deg = from.standing_dwell_tilt_deg;
    }
"""),
    ("""    pub fn standing_dwell_action_max(&self) -> f32 {
        self.standing_dwell_action_max
    }
""",
     """    pub fn standing_dwell_action_max(&self) -> f32 {
        self.standing_dwell_action_max
    }

    /// Set the standing dwell's lean gate in degrees: past the dwell, walk keeps driving until
    /// the trunk is within this of plumb on both axes ([`trunk_upright`]). `0.0` — and any
    /// negative value, which cannot be meant — is no gate. Has no effect without a dwell.
    pub fn set_standing_dwell_tilt_deg(&mut self, deg: f32) {
        self.standing_dwell_tilt_deg = if deg.is_finite() && deg > 0.0 {
            deg
        } else {
            0.0
        };
    }

    /// The standing dwell's lean gate in force; `0.0` is no gate.
    pub fn standing_dwell_tilt_deg(&self) -> f32 {
        self.standing_dwell_tilt_deg
    }
"""),
    ("""                    let standing = standing_after_dwell(
                        in_band,
                        self.last_net == Some(Net::Walk),
                        self.standing_dwell_ticks,
                        last_leg_absmax <= self.standing_dwell_action_max,
                        self.standing_dwell_action_max > 0.0,
                        &mut self.stand_band_ticks,
                    ) || (body_active && self.policy.has_standing());
""",
     """                    // A tick is calm when every configured gate is satisfied: walk's own
                    // output under the action gate, the trunk upright under the lean gate.
                    let calm = walk_is_calm(
                        self.standing_dwell_action_max,
                        last_leg_absmax,
                        sensors.imu.gravity,
                        self.standing_dwell_tilt_deg,
                    );
                    let gated = self.standing_dwell_action_max > 0.0
                        || self.standing_dwell_tilt_deg > 0.0;
                    let standing = standing_after_dwell(
                        in_band,
                        self.last_net == Some(Net::Walk),
                        self.standing_dwell_ticks,
                        calm,
                        gated,
                        &mut self.stand_band_ticks,
                    ) || (body_active && self.policy.has_standing());
"""),
    ("""    /// With an action gate set, walk is held past the dwell until its own last output is under
    /// the gate — and the cap still hands over if it never calms.
    #[test]
    fn action_gate_holds_until_walk_calms_down() {
""",
     """    /// The lean gate measures both leans off the observed gravity, forward and sideways; a
    /// gravity that is not a direction is not upright; with no gate configured anything is.
    #[test]
    fn trunk_upright_measures_both_leans() {
        let leaning = |deg: f64| [deg.to_radians().sin(), 0.0, -deg.to_radians().cos()];
        assert!(trunk_upright(leaning(3.9), 4.0));
        assert!(!trunk_upright(leaning(3.9), 3.0));
        assert!(!trunk_upright(leaning(-3.9), 3.0), "leaning back is leaning too");
        assert!(trunk_upright(leaning(-3.9), 4.0));
        let sideways = [0.0, 5.0f64.to_radians().sin(), -5.0f64.to_radians().cos()];
        assert!(!trunk_upright(sideways, 3.0), "sideways");
        let nearly = [0.0, 2.0f64.to_radians().sin(), -2.0f64.to_radians().cos()];
        assert!(trunk_upright(nearly, 3.0));
        assert!(trunk_upright([f64::NAN, 0.0, -1.0], 0.0), "no gate: anything passes");
        assert!(!trunk_upright([f64::NAN, 0.0, -1.0], 3.0), "not a direction: not upright");
        assert!(!trunk_upright([0.0, 0.0, 0.0], 3.0), "no gravity: not upright");
    }

    /// The verdict handed to the rule: both gates when both are set, each gate alone when it is
    /// the only one, and nothing to wait for when neither is.
    #[test]
    fn lean_and_action_gates_each_hold_the_handover() {
        let plumb = [0.0, 0.0, -1.0];
        assert!(!walk_is_calm(0.45, 0.2, %LENS%, 3.0), "leaning: not calm though the legs are");
        assert!(!walk_is_calm(0.45, 0.8, plumb, 3.0), "upright, big action: not calm");
        assert!(walk_is_calm(0.45, 0.2, plumb, 3.0), "upright and calm: calm");
        assert!(walk_is_calm(0.0, 9.0, %LENS%, 0.0), "no gates: nothing to wait for");
        assert!(walk_is_calm(0.45, 0.2, %LENS%, 0.0), "lean gate off: the action alone decides");
        assert!(walk_is_calm(0.0, 9.0, plumb, 3.0), "action gate off: the lean alone decides");
        let mut band = 0;
        for _ in 0..5 {
            assert!(!standing_after_dwell(true, true, 3, false, true, &mut band));
        }
        assert!(standing_after_dwell(true, true, 3, true, true, &mut band), "a calm tick hands over");
    }

    /// With an action gate set, walk is held past the dwell until its own last output is under
    /// the gate — and the cap still hands over if it never calms.
    #[test]
    fn action_gate_holds_until_walk_calms_down() {
""".replace("%LENS%", LEAN5)),
    ("""        old.set_standing_dwell_action_max(0.45);
        assert_eq!(old.standing_dwell_action_max(), 0.45);
""",
     """        old.set_standing_dwell_action_max(0.45);
        assert_eq!(old.standing_dwell_action_max(), 0.45);
        assert_eq!(old.standing_dwell_tilt_deg(), 0.0, "no lean gate unless asked for");
        old.set_standing_dwell_tilt_deg(-2.0);
        assert_eq!(old.standing_dwell_tilt_deg(), 0.0, "a negative lean gate cannot be meant: off");
        old.set_standing_dwell_tilt_deg(f32::INFINITY);
        assert_eq!(old.standing_dwell_tilt_deg(), 0.0, "not finite: off");
        old.set_standing_dwell_tilt_deg(3.0);
        assert_eq!(old.standing_dwell_tilt_deg(), 3.0);
"""),
    ("""        assert_eq!(replacement.standing_dwell_action_max(), 0.45, "the gate carries over too");
""",
     """        assert_eq!(replacement.standing_dwell_action_max(), 0.45, "the gate carries over too");
        assert_eq!(replacement.standing_dwell_tilt_deg(), 3.0, "the lean gate carries over too");
"""),
    ("""        controller.last_action[6] = 2.0;
        assert_eq!(label(&mut controller, &centre), "stand", "calm legs: hand over");
    }
""",
     """        controller.last_action[6] = 2.0;
        assert_eq!(label(&mut controller, &centre), "stand", "calm legs: hand over");
    }

    /// End to end: the stick centres while the trunk leans — walk keeps driving even with calm
    /// legs; once the trunk is upright it hands over.
    #[test]
    #[ignore = "requires ONNX Runtime >= 1.23"]
    fn a_lean_gate_holds_walk_while_the_trunk_leans() {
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
        controller.set_standing_dwell_tilt_deg(3.0);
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

        assert_eq!(label(&mut controller, &sensors, &drive), "walk");
        // Ticks 1–2 are held by the dwell, 3–4 by the lean gate: 5° forward is past a 3° gate.
        let lean = 5.0f64.to_radians();
        sensors.imu.gravity = [lean.sin(), 0.0, -lean.cos()];
        for tick in 1..=4 {
            assert_eq!(label(&mut controller, &sensors, &centre), "walk", "tick {tick}");
        }
        sensors.imu.gravity = [0.0, 0.0, -1.0];
        assert_eq!(label(&mut controller, &sensors, &centre), "stand", "upright: hand over");
    }
"""),
]

# ---------------------------------------------------------------- main.rs
MAIN = [
    ("""const STANDING_DWELL_ACTION_MAX_ENV: &str = "ROBOTD_STANDING_DWELL_ACTION_MAX";
""",
     """const STANDING_DWELL_ACTION_MAX_ENV: &str = "ROBOTD_STANDING_DWELL_ACTION_MAX";

/// Environment key for the standing dwell's lean gate, in degrees: past the dwell, walk keeps
/// driving until the trunk is within this of plumb on both axes. Unset, blank or `0` is no gate.
const STANDING_DWELL_TILT_DEG_ENV: &str = "ROBOTD_STANDING_DWELL_TILT_DEG";
"""),
    ("""fn parse_standing_dwell_action_max(raw: &str) -> Option<f32> {
    let raw = raw.trim();
    if raw.is_empty() {
        return None;
    }
    raw.parse::<f32>()
        .ok()
        .filter(|v| v.is_finite() && *v >= 0.0)
}
""",
     """fn parse_standing_dwell_action_max(raw: &str) -> Option<f32> {
    let raw = raw.trim();
    if raw.is_empty() {
        return None;
    }
    raw.parse::<f32>()
        .ok()
        .filter(|v| v.is_finite() && *v >= 0.0)
}

/// The lean gate asked for by [`STANDING_DWELL_TILT_DEG_ENV`], read like the action gate.
fn parse_standing_dwell_tilt_deg(raw: &str) -> Option<f32> {
    parse_standing_dwell_action_max(raw)
}
"""),
    ("""                controller.set_standing_dwell_action_max(gate.unwrap_or(0.0));
                tracing::warn!(
                    standing_dwell_ticks = controller.standing_dwell_ticks(),
                    standing_dwell_action_max = controller.standing_dwell_action_max(),
                    "standing dwell: walk keeps a centred stick this many ticks before stand takes over (0 = prototype rule); action gate: walk's largest leg action must be at or under this (0 = none)"
                );
""",
     """                controller.set_standing_dwell_action_max(gate.unwrap_or(0.0));
                let raw_tilt = std::env::var(STANDING_DWELL_TILT_DEG_ENV).unwrap_or_default();
                let tilt = parse_standing_dwell_tilt_deg(&raw_tilt);
                if tilt.is_none() && !raw_tilt.trim().is_empty() {
                    tracing::warn!(
                        value = %raw_tilt,
                        "standing dwell lean gate: not a non-negative number of degrees; using none"
                    );
                }
                controller.set_standing_dwell_tilt_deg(tilt.unwrap_or(0.0));
                tracing::warn!(
                    standing_dwell_ticks = controller.standing_dwell_ticks(),
                    standing_dwell_action_max = controller.standing_dwell_action_max(),
                    standing_dwell_tilt_deg = controller.standing_dwell_tilt_deg(),
                    "standing dwell: walk keeps a centred stick this many ticks before stand takes over (0 = prototype rule); action gate: walk's largest leg action must be at or under this (0 = none); lean gate: trunk must be within this many degrees of plumb on both axes (0 = none)"
                );
"""),
]

TESTS = [
    ("""#[test]
fn gate_rejects_what_cannot_be_meant() {
    for raw in ["-0.5", "NaN", "inf", "-inf", "0.45rad", "big", "1e400"] {
        assert_eq!(parse_standing_dwell_action_max(raw), None, "{raw:?}");
    }
}
""",
     """#[test]
fn gate_rejects_what_cannot_be_meant() {
    for raw in ["-0.5", "NaN", "inf", "-inf", "0.45rad", "big", "1e400"] {
        assert_eq!(parse_standing_dwell_action_max(raw), None, "{raw:?}");
    }
}

#[test]
fn lean_gate_unset_or_blank_is_no_lean_gate_and_zero_is_no_lean_gate() {
    assert_eq!(parse_standing_dwell_tilt_deg(""), None);
    assert_eq!(parse_standing_dwell_tilt_deg("  "), None);
    assert_eq!(parse_standing_dwell_tilt_deg("0"), Some(0.0));
}

#[test]
fn lean_gate_takes_a_plain_non_negative_number_of_degrees() {
    assert_eq!(parse_standing_dwell_tilt_deg("3"), Some(3.0));
    assert_eq!(parse_standing_dwell_tilt_deg(" 2.5 "), Some(2.5));
}

#[test]
fn lean_gate_rejects_what_cannot_be_meant() {
    for raw in ["-3", "NaN", "inf", "-inf", "3deg", "big", "1e400"] {
        assert_eq!(parse_standing_dwell_tilt_deg(raw), None, "{raw:?}");
    }
}
"""),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    patch("control.rs", CONTROL)
    patch("main.rs", MAIN)
    patch("standing_dwell_tests.rs", TESTS)
    for name, keys in (("control.rs", ("fn trunk_upright", "fn walk_is_calm", "standing_dwell_tilt_deg", "a_lean_gate_holds_walk_while_the_trunk_leans")),
                       ("main.rs", ("ROBOTD_STANDING_DWELL_TILT_DEG", "parse_standing_dwell_tilt_deg", "lean gate: trunk must be within")),
                       ("standing_dwell_tests.rs", ("lean_gate_unset_or_blank", "lean_gate_rejects_what_cannot_be_meant",))):
        t = (SRC / name).read_bytes().decode("utf-8")
        for k in keys:
            assert k in t, (name, k)
        print("复核通过: %s" % name)
    t = (SRC / "control.rs").read_bytes().decode("utf-8")
    assert "action_ok" not in t, "action_ok 还有残留"
    assert "none of the 52 under 0.5 rad" not in t, "旧统计还在"


if __name__ == "__main__":
    main()
