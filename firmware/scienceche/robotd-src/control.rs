//! Turning sensors and a command into joint targets — and scheduling the skills.
//!
//! Everything here is pure computation between [`duck_control::io::RobotIo::read`] and the
//! safety layer's `apply`. It holds no IO handle — by construction it cannot command a
//! motor, only propose targets.
//!
//! The tick, in order:
//!
//! ```text
//! skill windows ← advance / expire (roulade window, kick timer, ground-pick phase, sit↔stand rise)
//! command      ← the caller's smoothed command, re-encoded for the active skill
//! net          ← roulade > kick > ground pick > sit/rise > stand-by-magnitude > walk
//! action       ← ONNX
//! targets      ← home pose + action_scale × action
//! filters      ← optional first-order low-pass on head and legs
//! ```
//!
//! The priority chain and every numeric default come from `microduck_runtime`'s
//! `control_step`, which this replaces. Two of its subtleties are worth naming because they
//! are easy to "fix" by accident:
//!
//!  - **A kick window runs at standing tuning.** The kick's observation carries an all-zero
//!    command, and in the prototype the standing transition fires on exactly that — so a
//!    kick runs at `standing_action_scale` and the softened standing gain. Kept, because
//!    the kicks were tuned against it.
//!  - **The sitstand *rise* also runs at the standing gain** (its command is all-zero),
//!    while the *sit* does not (its posture flag makes the twist magnitude 1). Same
//!    mechanism, same reason.
//!
//! One deliberate divergence: the prototype tracks the standing action scale by
//! saving/restoring `action_scale` on transitions, which can leave a stale value behind
//! after a sit→stand cycle until the next walk. Here scale and gain are recomputed from
//! the active state every tick — same values on every path that matters, no leftovers.

use duck_control::model::{DEFAULT_POSITION, NUM_JOINTS};
use duck_control::obs::{ACTION_LEN, Command, Observation};
use duck_control::policy::{Net, Policy, PolicyError};

/// Joint indices the head low-pass covers: neck_pitch, head_pitch, head_yaw, head_roll.
const HEAD_JOINTS: std::ops::Range<usize> = 5..9;

/// How recently a request must have arrived, at the end of a chaining skill's window, for
/// another to start. The prototype chains roulade on "X still held at the window boundary";
/// here the client holds the button by re-sending the request every tick, so "held" is "a
/// request landed within the last few ticks". 150 ms is seven ticks — generous against a
/// dropped packet, far too short to mistake a fresh press for a hold.
const CHAIN_WINDOW: f64 = 0.15;

/// Ceiling on the standing dwell, in ticks — five seconds at 50 Hz. The dwell comes from the
/// environment (`ROBOTD_STANDING_DWELL_TICKS`, read in `main.rs`), and a mistyped value must
/// not leave the standing network unreachable for minutes.
const MAX_STANDING_DWELL_TICKS: u32 = 250;

/// The action slots that carry leg joints: five per leg, with the head's four between them —
/// the same layout as the joint names with the mouth read out (`Observation::scatter_action`).
const LEG_ACTION_SLOTS: [usize; 10] = [0, 1, 2, 3, 4, 9, 10, 11, 12, 13];

/// Whether this tick hands the walk network over to the standing network. Pure, so the rule
/// is tested without a network in the loop.
///
/// `in_band`: the standing network is selectable for this twist — it exists, is enabled and
/// the twist is inside the threshold. `walk_driving`: walk drove the previous tick. `dwell`:
/// the configured standing dwell; `band_ticks` carries how many consecutive ticks the twist
/// has spent in the band while walk was driving, and is advanced here. `gate`: the action gate
/// or the lean gate is configured; `calm`: this tick satisfies every gate that is.
///
/// **Only walk → standing waits** (replica option, 2026-12-14). On the replica the standing
/// network is a get-up policy that had never seen a body still rolling forward when the stick
/// was centred, and handing it a duck at walking speed is where the deceleration falls
/// happened: the walk network's own rule is "stands still at zero command", so it is the one
/// that brakes. Every other entry into the standing network — a fresh controller, the end of
/// a skill, the sitstand rise, the all-clear after a fall — has not been travelling and hands
/// over at once whatever the dwell. With a dwell of zero the handover waits nothing either:
/// that is the prototype's rule, tick for tick.
///
/// `calm` is the caller's verdict on the tick — walk's own last output under the action gate,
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

/// Whether the trunk may be handed to a standing network: the forward lean (`gravity[0]`,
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

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Tuning {
    /// Scales raw policy output before it becomes a joint offset. The prototype's current
    /// alpha default.
    pub action_scale: f64,
    /// The standing policy is trained to be applied whole.
    pub standing_action_scale: f64,
    /// Standing runs softer, at this fraction of the running gain. `--standing-kp-ratio`.
    pub standing_gain_ratio: f64,
    pub gain: u16,
    /// First-order low-pass on the head joints. `None` is no filtering. The alpha policies
    /// are trained with 0.5 — it must match training or transfer degrades.
    pub head_lowpass: Option<f64>,
    /// Same, for the ten leg joints. Trained with 0.7.
    pub legs_lowpass: Option<f64>,
}

impl Default for Tuning {
    fn default() -> Self {
        Self {
            action_scale: 0.9,
            standing_action_scale: 1.0,
            standing_gain_ratio: 0.8,
            gain: 200,
            head_lowpass: Some(0.5),
            legs_lowpass: Some(0.7),
        }
    }
}

/// The scripted-skill numbers, resolved per mode by `params` — from the installed set's
/// manifest where it says, and from the prototype's literals where it does not.
#[derive(Debug, Clone, PartialEq)]
pub struct SkillTuning {
    /// One ground-pick cycle, seconds.
    pub ground_pick_period: f64,
    /// The ground pick hands back at this fraction of its cycle — the prototype's cutoff is
    /// 0.7. Ending at 1.0 replays the reach on the way out.
    pub ground_pick_end_phase: f64,
    pub ground_pick_action_scale: f64,
    /// Gain multiplier while the pick runs.
    pub ground_pick_gain_ratio: f64,
    /// How long the sitstand network rises (posture flag 0) before the main policy takes over.
    /// 1 s is enough on the robot — velstand owns the tail of the rise fine.
    pub sitstand_rise_s: f64,
    /// How long the seat takes to settle after the posture flag flips: the ~2 s glide the
    /// network is trained on. The shutdown sit waits twice this before cutting torque.
    pub sitstand_ramp_s: f64,
    /// The one-shot skills, in priority order — name, duration, whether holding chains, and
    /// what each changes about the robot while it runs. Config, resolved over the built-ins.
    pub skills: Vec<robotd_params::SkillDef>,
}

impl Default for SkillTuning {
    fn default() -> Self {
        Self {
            ground_pick_period: 4.0,
            ground_pick_end_phase: robotd_params::DEFAULT_GROUND_PICK_END_PHASE,
            ground_pick_action_scale: 1.0,
            ground_pick_gain_ratio: 1.0,
            sitstand_rise_s: robotd_params::DEFAULT_SITSTAND_RISE_S,
            sitstand_ramp_s: robotd_params::DEFAULT_SITSTAND_RAMP_S,
            skills: Vec::new(),
        }
    }
}

/// One tick's worth of decisions, for the caller to act on and report.
#[derive(Debug, Clone, PartialEq)]
pub struct Step {
    pub targets: [f64; NUM_JOINTS],
    /// Which network drove, as the wire label: `walk`, `stand`, `ground_pick`, `sit`, `rise`,
    /// or a configured skill's own name.
    ///
    /// Borrowed for the fixed set and owned for a skill, whose name comes from config rather
    /// than from this build — which is the whole point of a skill being config.
    pub label: std::borrow::Cow<'static, str>,
    /// What the gain should be for this tick.
    pub gain: u16,
    /// A scripted move is mid-flight — the robot is moving regardless of the twist, so
    /// restarting the daemon now would put it on the floor.
    pub busy: bool,
    /// What the policy was shown on this tick and what it answered, both raw: the
    /// observation exactly as it went into the network, and the action exactly as it came
    /// out, before any scaling or limit.
    ///
    /// The controller hands these back rather than acting on them itself, so that whatever
    /// wants the pair — a shadow policy comparing its own answer — gets *this* tick's
    /// observation and not a second assembly of it that could drift from the first.
    pub saw: Saw,
}

/// One tick's policy input and output, unscaled.
#[derive(Debug, Clone, Copy)]
pub struct Saw {
    pub observation: Observation,
    pub action: [f32; ACTION_LEN],
}

/// By value. `Observation` itself does not implement `PartialEq`, and it is a type the
/// driving policy is built on, so it is left alone and compared through its slice — which
/// keeps `Step` comparable, as it was before this field existed.
impl PartialEq for Saw {
    fn eq(&self, other: &Self) -> bool {
        self.observation.as_slice() == other.observation.as_slice() && self.action == other.action
    }
}

/// Where the robot is in the sit↔stand cycle.
#[derive(Debug, Clone, Copy, PartialEq)]
enum Sit {
    Up,
    /// The sitstand network holds the seat (posture flag 1).
    Sitting,
    /// The sitstand network rises (posture flag 0) for the remaining seconds, then the
    /// main policy takes over.
    Rising {
        remaining: f64,
    },
}

/// A one-shot skill mid-flight.
#[derive(Debug, Clone, Copy)]
struct ActiveSkill {
    /// Index into the resolved skill list, which is also [`Net::Skill`]'s index.
    index: usize,
    /// Whether it is doing the thing or coming back from it.
    phase: SkillPhase,
    /// Seconds left in this phase.
    remaining: f64,
    /// Seconds left during which another request still counts as the button being held.
    /// Roulade's chaining, generalised: counted down every tick, refreshed by each request
    /// that lands while the skill runs, and positive at the end of a window means start
    /// another.
    chain: f64,
}

/// Which half of a skill is running.
///
/// Most skills only ever have the first. The second exists for a policy that does not end
/// itself — one that holds until told otherwise — where handing straight back to walk would
/// give it a robot mid-pose.
#[derive(Debug, Clone, Copy, PartialEq)]
enum SkillPhase {
    /// Driving `command`, for `duration`.
    Holding,
    /// Driving `unwind`, for `unwind_s`, before handing back.
    Unwinding,
}

/// Which network drove the robot on the last step, as a policy change needs to know it.
///
/// [`Net`] with the skill index replaced by the skill's name, because an index is only meaningful
/// against one skill list and a change may be about to install another.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Driving {
    Walk,
    Stand,
    /// The sitstand network, in motion: rising, or the tick the flag flipped.
    SitStand,
    /// The sitstand network holding the seat. Parked, not travelling — the one driving state a
    /// network can be swapped under without the robot noticing, which is why it is its own
    /// variant rather than a flag beside `SitStand`.
    Seated,
    GroundPick,
    /// A one-shot skill, by its config name.
    Skill(String),
}

impl std::fmt::Display for Driving {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Driving::Walk => f.write_str("walk"),
            Driving::Stand => f.write_str("stand"),
            Driving::SitStand => f.write_str("sitstand"),
            Driving::Seated => f.write_str("seated"),
            Driving::GroundPick => f.write_str("ground_pick"),
            Driving::Skill(name) => f.write_str(name),
        }
    }
}

pub struct Controller {
    policy: Policy,
    tuning: Tuning,
    skills: SkillTuning,
    // Rebuilt with every successful controller replacement, never on a tick.
    loaded_models: std::sync::Arc<serde_json::Value>,
    /// Raw previous policy output, which the observation feeds back. Raw, not scaled: the
    /// policy was trained observing its own output, not the actuator command derived from
    /// it. Shared across every network, as the prototype shares it.
    last_action: [f32; ACTION_LEN],
    /// Previous filtered targets, kept only for the low-pass. `None` until the first tick,
    /// so the filter starts from reality rather than dragging up from zero.
    previous: Option<[f64; NUM_JOINTS]>,
    /// Ground-pick phase, 0..`skills.ground_pick_end_phase`. `None` when inactive.
    ground_pick: Option<f64>,
    /// **A running skill switches the fall reflex off**, because `busy()` is what gates the
    /// limp-fall predictor and any active skill makes it true. That was uncontroversial when
    /// every one-shot was under a second; a skill configured to hold for ten is a robot with no
    /// fall reflex for ten seconds, which wants deciding rather than inheriting.
    ///
    /// The one-shot skill driving right now: which one, and how long it has left.
    ///
    /// One field where there were three, because a kick and a roulade were the same thing
    /// with different numbers.
    active: Option<ActiveSkill>,
    sit: Sit,
    /// Hot-fix 2026-11-11: when the safety layer reports fallen, the walk network
    /// (a pure velocity task export with no recovery training) keeps commanding
    /// a pose it cannot get up from. Route to the stand network instead — the
    /// StandUp-trained export has the get-up gene and recovers from lying poses.
    fallen: bool,
    /// The network the last [`Self::step`] ran. `None` before the first.
    last_net: Option<Net>,
    applied_action_scale: Option<f64>,
    applied_target_filters: Option<(f64, f64)>,
    contract_previous: Option<[f64; NUM_JOINTS]>,
    /// **Standing dwell**, in ticks: how long walk keeps a centred stick before the standing
    /// network takes over from it. `0` — the default — is the prototype's immediate handover.
    /// The rule itself is [`standing_after_dwell`]; set through
    /// [`Self::set_standing_dwell_ticks`].
    standing_dwell_ticks: u32,
    /// Consecutive ticks the twist has spent in the standing band while walk was driving.
    stand_band_ticks: u32,
    /// The standing dwell's action gate, in raw action units: `0.0` — the default — is no
    /// gate. See [`standing_after_dwell`].
    standing_dwell_action_max: f32,
    /// The standing dwell's symmetric lean gate, in degrees off plumb on either axis: `0.0` —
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

impl Controller {
    pub fn applied_action_scale(&self) -> Option<f64> {
        self.applied_action_scale
    }
    pub fn active_target_filters(&self) -> (f64, f64) {
        self.applied_target_filters.unwrap_or((
            self.tuning.head_lowpass.unwrap_or(1.0),
            self.tuning.legs_lowpass.unwrap_or(1.0),
        ))
    }
    pub fn active_uniform_profile(&self) -> bool {
        self.applied_action_scale.is_some()
            && self.last_net == Some(Net::Walk)
            && self
                .policy
                .contract(Net::Walk)
                .is_some_and(|c| c.runtime_execution_profile.is_some())
    }
    #[allow(dead_code)] // Existing read-only view, also used by model cache regression tests.
    pub fn loaded_models(&self) -> &serde_json::Value {
        &self.loaded_models
    }
    pub fn loaded_models_shared(&self) -> std::sync::Arc<serde_json::Value> {
        self.loaded_models.clone()
    }
    pub fn active_model(&self) -> Option<&duck_control::policy::LoadedModel> {
        self.last_net.and_then(|n| self.policy.loaded_model(n))
    }
    pub fn new(policy: Policy, tuning: Tuning, skills: SkillTuning) -> Self {
        let mut loaded_models = serde_json::json!({"walk":policy.loaded_model(Net::Walk),"stand":policy.loaded_model(Net::Stand),"sitstand":policy.loaded_model(Net::SitStand),"ground_pick":policy.loaded_model(Net::GroundPick)});
        for (index, skill) in skills.skills.iter().enumerate() {
            loaded_models[&skill.name] = serde_json::json!(policy.loaded_model(Net::Skill(index)));
        }
        Self {
            policy,
            tuning,
            skills,
            loaded_models: std::sync::Arc::new(loaded_models),
            last_action: [0.0; ACTION_LEN],
            previous: None,
            ground_pick: None,
            active: None,
            sit: Sit::Up,
            fallen: false,
            last_net: None,
            applied_action_scale: None,
            applied_target_filters: None,
            contract_previous: None,
            standing_dwell_ticks: 0,
            stand_band_ticks: 0,
            standing_dwell_action_max: 0.0,
            standing_dwell_tilt_deg: 0.0,
            standing_dwell_fwd_deg: 0.0,
            standing_dwell_lat_deg: 0.0,
            standing_dwell_calm_ticks: 0,
            stand_calm_ticks: 0,
        }
    }

    /// The network that drove on the last step, or `None` before there was one.
    pub fn driving(&self) -> Option<Driving> {
        Some(match self.last_net? {
            Net::Walk => Driving::Walk,
            Net::Stand => Driving::Stand,
            Net::SitStand if self.sit == Sit::Sitting => Driving::Seated,
            Net::SitStand => Driving::SitStand,
            Net::GroundPick => Driving::GroundPick,
            Net::Skill(index) => Driving::Skill(
                self.skills
                    .skills
                    .get(index)
                    .map_or_else(|| index.to_string(), |d| d.name.clone()),
            ),
        })
    }

    /// Pick up where `from` left off.
    ///
    /// For a controller built to replace one whose driving network it has *not* changed — a new
    /// `walk` under a robot that is sitting, a new `stand` under one that is walking. The seat,
    /// the skill mid-flight, the ground-pick phase, the last action the observation feeds back
    /// and the low-pass anchor all carry across, so the swap is invisible: the next tick runs the
    /// same network from the same state, and the replaced one is simply there when it is next
    /// selected. A fresh controller in its place would start `Sit::Up`, which under a seated
    /// robot is a stand-up nobody asked for.
    ///
    /// The caller has checked that the network driving is unchanged, and that the skill list is
    /// unchanged if a skill is what is driving — `active` addresses that list by index. The one
    /// exception is a seated robot, which carries across whatever changed: the seat is a static
    /// pose on a constant flag, and any sitstand network asked to hold it holds it.
    pub fn carry_over(&mut self, from: &Controller) {
        self.policy.carry_over(&from.policy);
        self.last_action = from.last_action;
        self.previous = from.previous;
        self.ground_pick = from.ground_pick;
        self.active = from.active;
        self.sit = from.sit;
        self.last_net = from.last_net;
        self.applied_action_scale = from.applied_action_scale;
        self.applied_target_filters = from.applied_target_filters;
        self.contract_previous = from.contract_previous;
        self.standing_dwell_ticks = from.standing_dwell_ticks;
        self.stand_band_ticks = from.stand_band_ticks;
        self.standing_dwell_action_max = from.standing_dwell_action_max;
        self.standing_dwell_tilt_deg = from.standing_dwell_tilt_deg;
        self.standing_dwell_fwd_deg = from.standing_dwell_fwd_deg;
        self.standing_dwell_lat_deg = from.standing_dwell_lat_deg;
        self.standing_dwell_calm_ticks = from.standing_dwell_calm_ticks;
        self.stand_calm_ticks = from.stand_calm_ticks;
    }

    /// Reset the feedback state.
    ///
    /// Called when the policy is re-enabled, so a robot that sat disabled for a minute does
    /// not resume with a stale action in its observation and a filter anchored to wherever
    /// it was before. Recurrent networks also discard their episode memory.
    pub fn set_fallen(&mut self, fallen: bool) {
        self.fallen = fallen;
    }

    /// Set the standing dwell in ticks — at 50 Hz, 50 is one second. `0` is off. Clamped to
    /// [`MAX_STANDING_DWELL_TICKS`]; see the field on [`Controller`].
    pub fn set_standing_dwell_ticks(&mut self, ticks: u32) {
        self.standing_dwell_ticks = ticks.min(MAX_STANDING_DWELL_TICKS);
    }

    /// The standing dwell in force, after clamping.
    pub fn standing_dwell_ticks(&self) -> u32 {
        self.standing_dwell_ticks
    }

    /// Set the standing dwell's action gate in raw action units: past the dwell, walk keeps
    /// driving until the largest leg joint of its own last output is at or under this. `0.0`
    /// — and any negative value, which cannot be meant — is no gate. Has no effect without a
    /// dwell. See the field on [`Controller`].
    pub fn set_standing_dwell_action_max(&mut self, max: f32) {
        self.standing_dwell_action_max = if max.is_finite() && max > 0.0 {
            max
        } else {
            0.0
        };
    }

    /// The standing dwell's action gate in force; `0.0` is no gate.
    pub fn standing_dwell_action_max(&self) -> f32 {
        self.standing_dwell_action_max
    }

    /// Set the standing dwell's lean gate in degrees: past the dwell, walk keeps driving until
    /// the trunk is within this of plumb on both axes ([`trunk_within`]). `0.0` — and any
    /// negative value, which cannot be meant — is no gate. Has no effect without a dwell.
    /// An axis with its own gate set (v4) does not use it.
    pub fn set_standing_dwell_tilt_deg(&mut self, deg: f32) {
        self.standing_dwell_tilt_deg = if deg.is_finite() && deg > 0.0 {
            deg
        } else {
            0.0
        };
    }

    /// The standing dwell's symmetric lean gate in force; `0.0` is no gate.
    pub fn standing_dwell_tilt_deg(&self) -> f32 {
        self.standing_dwell_tilt_deg
    }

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
    /// The lean gate as the rule reads it: `(forward limit, forward is one-sided, sideways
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

    pub fn reset(&mut self) {
        self.policy.reset();
        self.last_action = [0.0; ACTION_LEN];
        self.previous = None;
        self.contract_previous = None;
        self.applied_action_scale = None;
        self.applied_target_filters = None;
        // The dwell setting survives a reset; a half-served dwell does not.
        self.stand_band_ticks = 0;
        self.stand_calm_ticks = 0;
    }

    /// R17 explicitly returning HOME ends the skill as well as its inference episode.
    /// Ordinary resets after a sensor pause or a policy reload still preserve the seat.
    pub fn reset_for_home(&mut self) {
        self.sit = Sit::Up;
        self.ground_pick = None;
        self.active = None;
        self.last_net = None;
        self.reset();
    }

    pub fn has_sitstand(&self) -> bool {
        self.policy.has_sitstand()
    }

    /// How long a shutdown sit gets before torque is cut: twice the seat's settle time, which
    /// is the prototype's four seconds over its ~2 s glide.
    pub fn shutdown_sit_secs(&self) -> f64 {
        2.0 * self.skills.sitstand_ramp_s
    }

    pub fn is_sitting(&self) -> bool {
        self.sit == Sit::Sitting
    }

    /// A scripted move is mid-flight. Sitting itself is not busy — a seated robot is
    /// parked, not travelling.
    pub fn busy(&self) -> bool {
        self.ground_pick.is_some()
            || self.active.is_some()
            || matches!(self.sit, Sit::Rising { .. })
    }

    /// HOME-origin recovery must stop before `step` expires the skill into Walk.
    pub fn skill_has_time(&self, name: &str) -> bool {
        self.active.is_some_and(|active| {
            active.remaining > 0.0
                && self
                    .skills
                    .skills
                    .get(active.index)
                    .is_some_and(|s| s.name == name)
        })
    }

    /// Start a one-shot ground pick. The prototype gates the trigger on nothing but the
    /// network existing and the move not already running — a pick can even preempt a kick's
    /// tail, and that stays as it was.
    pub fn start_ground_pick(&mut self) -> Result<(), &'static str> {
        if !self.policy.has_ground_pick() {
            return Err("no ground-pick policy loaded");
        }
        if self.ground_pick.is_some() {
            return Err("ground pick already running");
        }
        self.ground_pick = Some(0.0);
        Ok(())
    }

    /// Every one-shot skill this robot has, in priority order — what a client may ask for.
    pub fn skill_names(&self) -> Vec<String> {
        self.skills
            .skills
            .iter()
            .take(self.policy.skill_count())
            .map(|skill| skill.name.clone())
            .collect()
    }

    /// Start a one-shot skill, or — for a chaining one already running — keep the chain alive.
    ///
    /// `Ok(true)` started it; `Ok(false)` refreshed a running one, and the caller should stay
    /// quiet about that, because a held button lands here fifty times a second.
    ///
    /// The gating is the prototype's, generalised. A scripted move blocks another, except that
    /// a chaining skill may preempt one that is not chaining — which is how the X press could
    /// always roll out of a kick's tail or out of the seat. A ground pick blocks everything, as
    /// it always has.
    pub fn start_skill(&mut self, index: usize) -> Result<bool, &'static str> {
        let Some(def) = self.skills.skills.get(index) else {
            return Err("no such skill on this robot");
        };
        let (duration, chains) = (def.duration, def.chain);

        if let Some(active) = &mut self.active {
            if active.index == index && chains {
                active.chain = CHAIN_WINDOW;
                return Ok(false);
            }
            if !chains {
                return Err("a scripted move is already running");
            }
        }
        if self.ground_pick.is_some() {
            return Err("a ground pick is running");
        }
        self.active = Some(ActiveSkill {
            index,
            phase: SkillPhase::Holding,
            remaining: duration,
            chain: 0.0,
        });
        Ok(true)
    }

    /// Sit if standing, stand if sitting. Refused mid-rise, as the prototype refuses it
    /// while a stand transition is in flight.
    pub fn sit_toggle(&mut self) -> Result<&'static str, &'static str> {
        match self.sit {
            Sit::Up => {
                if !self.policy.has_sitstand() {
                    return Err("no sitstand policy loaded");
                }
                self.sit = Sit::Sitting;
                Ok("sit")
            }
            Sit::Sitting => {
                self.sit = Sit::Rising {
                    remaining: self.skills.sitstand_rise_s,
                };
                Ok("stand")
            }
            Sit::Rising { .. } => Err("already standing up"),
        }
    }

    /// Engage the sit for the shutdown sequence. The caller owns the timing (sit for a few
    /// seconds, then cut torque and power off); this just puts the sitstand network in
    /// charge with the posture flag at 1.
    pub fn begin_shutdown_sit(&mut self) {
        self.sit = Sit::Sitting;
    }

    /// Seated boot: the robot powered on already sitting, so rise via the sitstand network
    /// instead of dragging the legs through a linear ramp to the standing pose.
    pub fn begin_boot_rise(&mut self) {
        self.sit = Sit::Rising {
            remaining: self.skills.sitstand_rise_s,
        };
    }

    /// One tick.
    ///
    /// `body_active` says a client is holding the body-pose mode: the twist is zeroed and
    /// the standing network drives (by magnitude where it is selectable, forced where it is
    /// reserved), exactly as the prototype's B-button mode behaves.
    ///
    /// `scale_mult` multiplies the action scale — voltage adaptation, 1.0 when off.
    pub fn step(
        &mut self,
        sensors: &duck_control::Sensors,
        command: &Command,
        body_active: bool,
        dt: f64,
        scale_mult: f64,
    ) -> Result<Step, PolicyError> {
        // Failed inference holds in the caller: a previous frame's action mapping
        // must not be reported as though this attempt produced a new command.
        self.applied_action_scale = None;
        self.applied_target_filters = None;
        // Expire windows first, so a tick after the deadline runs the next thing rather
        // than one more frame of a finished move — the prototype checks its timers at the
        // same point relative to inference.
        // The end of a window is a fork, as the prototype forks a roll: the button still held
        // — a request landed within the chain window — restarts it, and released hands back.
        // Only a chaining skill can take the first branch, so a kick still ends when it ends.
        if let Some(active) = self.active
            && active.remaining <= 0.0
        {
            let def = self.skills.skills.get(active.index);
            self.active = match active.phase {
                // A skill that does not end itself comes back first, so walk never inherits a
                // robot mid-pose. `unwind_s` of zero — the common case — skips straight past.
                SkillPhase::Holding if def.is_some_and(|d| d.unwind_s > 0.0) => Some(ActiveSkill {
                    phase: SkillPhase::Unwinding,
                    remaining: def.map_or(0.0, |d| d.unwind_s),
                    ..active
                }),
                // The end of a window is a fork, as the prototype forks a roll: the button still
                // held — a request landed within the chain window — restarts it, and released
                // hands back. Only a chaining skill can take that branch, so a kick still ends
                // when it ends, and a skill that unwound is finished either way.
                SkillPhase::Holding | SkillPhase::Unwinding => {
                    let chains = active.phase == SkillPhase::Holding
                        && def.is_some_and(|d| d.chain)
                        && active.chain > 0.0;
                    if chains {
                        // A chained replay is a new episode even though Net is unchanged.
                        self.policy.reset();
                    }
                    chains.then(|| ActiveSkill {
                        phase: SkillPhase::Holding,
                        remaining: def.map_or(0.0, |d| d.duration),
                        chain: 0.0,
                        ..active
                    })
                }
            };
        }
        if let Sit::Rising { remaining } = self.sit
            && remaining <= 0.0
        {
            self.sit = Sit::Up;
        }

        // Re-encode the command for the active skill and pick the network. The priority chain
        // is the prototype's, with its three one-shots now one entry: skill > ground pick >
        // sit/rise > stand-by-magnitude > walk, and the skills themselves ordered by config.
        let (net, effective, label) = if let Some(active) = self.active {
            // Head and body are zeroed whatever the phase — every one-shot published so far
            // declares them unused, and a policy trained with `zero_command_padding` expects
            // exactly that. Only the twist differs, and for most skills it is zero too, which is
            // what made the kick and roulade arms the same arm.
            let def = self.skills.skills.get(active.index);
            let twist = def.map_or([0.0; 3], |d| match active.phase {
                SkillPhase::Holding => d.command,
                SkillPhase::Unwinding => d.unwind,
            });
            let label = def.map_or(std::borrow::Cow::Borrowed("skill"), |d| {
                std::borrow::Cow::Owned(match active.phase {
                    SkillPhase::Holding => d.name.clone(),
                    SkillPhase::Unwinding => format!("{}:unwind", d.name),
                })
            });
            let c = Command {
                twist,
                ..Command::default()
            };
            (Net::Skill(active.index), c, label)
        } else if let Some(phase) = self.ground_pick {
            // The twist slots carry the phase encoding; head and body are zero-padded,
            // mirroring the training env's `zero_command_padding`.
            let angle = std::f64::consts::TAU * phase;
            let c = Command {
                twist: [angle.cos(), angle.sin(), 0.0],
                ..Command::default()
            };
            (Net::GroundPick, c, "ground_pick".into())
        } else {
            let mut c = *command;
            match self.sit {
                // The posture flag rides the twist vx slot: 1 = sit, 0 = stand. Head and
                // body slots stay live — the prototype keeps them in the buffer too.
                Sit::Sitting => {
                    c.twist = [1.0, 0.0, 0.0];
                    (Net::SitStand, c, "sit".into())
                }
                Sit::Rising { .. } => {
                    c.twist = [0.0; 3];
                    (Net::SitStand, c, "rise".into())
                }
                Sit::Up => {
                    if body_active {
                        c.twist = [0.0; 3];
                    }
                    // Hot-fix: fallen → stand network (get-up gene), regardless of twist.
                    if self.fallen && self.policy.has_standing() {
                        c.twist = [0.0; 3];
                        (Net::Stand, c, "stand_fallen".into())
                    } else {
                        let in_band = self.policy.will_stand(c.twist_magnitude());
                        // The largest leg joint of the raw action the observation feeds back —
                        // with walk driving, walk's own last output.
                        let last_leg_absmax = LEG_ACTION_SLOTS
                            .iter()
                            .map(|&slot| self.last_action[slot].abs())
                            .fold(0.0f32, f32::max);
                        // Walk → standing is the only handover the dwell delays; body-pose mode
                        // below still forces the standing network, dwell or not.
                        // A tick is calm when every configured gate is satisfied: walk's own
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
                        if standing {
                            (Net::Stand, c, "stand".into())
                        } else {
                            (Net::Walk, c, "walk".into())
                        }
                    }
                }
            }
        };

        let contract = self.policy.contract(net);
        let home = contract.map_or(DEFAULT_POSITION, |c| c.home);
        let contract_scale = contract.map_or(1.0, |c| c.scale);
        let training_action_scale = contract.map_or(1.0, |c| c.training_action_scale);
        let uses_global_scale = contract.is_some_and(|c| c.uses_global_action_scale());
        let ema_old_weight = contract.map_or(0.0, |c| c.ema_old_weight);
        let target_filter_passthrough = contract.is_some_and(|c| c.target_filter_passthrough);
        let unfiltered_joint_walk =
            net == Net::Walk && contract.is_some_and(|c| c.is_unfiltered_joint_walk());
        let uniform = if net == Net::Walk {
            contract
                .and_then(|c| c.runtime_execution_profile.as_ref())
                .map(|p| (p.action_scale, p.head_lowpass, p.legs_lowpass))
        } else {
            None
        };
        // Each roller network owns its exported runtime scale/filter. Crouch's
        // deployment EMA differs from its unfiltered training data; switching back
        // to swizzle or spin must immediately recover those models' coefficients.
        let execution = uniform.or_else(|| contract.and_then(|c| c.roller_execution));
        if self.last_net != Some(net) && contract.is_some_and(|c| c.roller_execution.is_some()) {
            self.previous = None;
            self.contract_previous = None;
        }
        let body_padding = contract.is_some_and(|c| c.body_padding);
        let effective =
            contract.map_or(effective, |c| c.clamp_command(effective, net == Net::Walk));
        let mut observation = Observation::build(
            &sensors.imu,
            &sensors.positions,
            &sensors.velocities,
            &home,
            &self.last_action,
            &effective,
        );

        if body_padding {
            observation = observation.with_body_padding();
        }
        let action = self.policy.infer(&observation, net)?;
        self.last_net = Some(net);
        self.last_action = action;

        // Scale and gain follow the active state, recomputed every tick. "Standing tuning"
        // applies whenever the *effective* command is inside the standing threshold and the
        // standing network exists — which is how a kick window and the sitstand rise end up
        // at standing gain in the prototype, so they do here too.
        let standing_tuned = matches!(net, Net::Stand)
            || (matches!(net, Net::Skill(_) | Net::SitStand)
                && self.policy.will_stand(effective.twist_magnitude()));
        let (scale, gain) = match net {
            // A skill's own overrides, falling back to the gait's — which is how a kick keeps
            // running at the standing tuning it was tuned against while a roulade can ask for
            // something else.
            Net::Skill(index) => {
                let overrides = self.skills.skills.get(index).map(|d| &d.params);
                let scale = overrides
                    .and_then(|o| o.action_scale)
                    .unwrap_or(if standing_tuned {
                        self.tuning.standing_action_scale
                    } else {
                        self.tuning.action_scale
                    });
                let ratio = overrides.and_then(|o| o.gain_ratio).unwrap_or({
                    if standing_tuned {
                        self.tuning.standing_gain_ratio
                    } else {
                        1.0
                    }
                });
                (scale, (self.tuning.gain as f64 * ratio).round() as u16)
            }
            Net::GroundPick => (
                self.skills.ground_pick_action_scale,
                (self.tuning.gain as f64 * self.skills.ground_pick_gain_ratio).round() as u16,
            ),
            Net::SitStand => (
                // The prototype's `start_sit_toggle` pins the scale at 1.0 for the whole
                // sit/rise cycle.
                1.0,
                if standing_tuned {
                    (self.tuning.gain as f64 * self.tuning.standing_gain_ratio).round() as u16
                } else {
                    self.tuning.gain
                },
            ),
            _ if standing_tuned => (
                if uses_global_scale {
                    self.tuning.action_scale
                } else {
                    self.tuning.standing_action_scale
                },
                (self.tuning.gain as f64 * self.tuning.standing_gain_ratio).round() as u16,
            ),
            _ => (self.tuning.action_scale, self.tuning.gain),
        };
        // The student's declared training mapping remains its no-override baseline.
        // A separately declared uniform profile is the user's explicit runtime choice:
        // walking, holding and recovery use the same arithmetic, without a phase gate.
        let base_scale = execution.map_or_else(
            || {
                if unfiltered_joint_walk {
                    training_action_scale
                } else {
                    scale
                }
            },
            |(scale, _, _)| scale,
        );
        let (head_filter, legs_filter) = execution.map_or_else(
            || {
                if target_filter_passthrough {
                    (1.0, 1.0)
                } else {
                    (
                        self.tuning.head_lowpass.unwrap_or(1.0),
                        self.tuning.legs_lowpass.unwrap_or(1.0),
                    )
                }
            },
            |(_, head, legs)| (head, legs),
        );
        let runtime_scale = base_scale * scale_mult;
        self.applied_action_scale = Some(runtime_scale);
        self.applied_target_filters = Some((head_filter, legs_filter));
        let scale = contract_scale * runtime_scale;

        let offsets = Observation::scatter_action(&action);
        let mut targets = [0.0; NUM_JOINTS];
        for joint in 0..NUM_JOINTS {
            targets[joint] = home[joint] + scale * offsets[joint];
        }

        if ema_old_weight > 0.0 {
            let previous = self.contract_previous.unwrap_or(home);
            for joint in 0..NUM_JOINTS {
                targets[joint] =
                    ema_old_weight * previous[joint] + (1.0 - ema_old_weight) * targets[joint];
            }
        }
        self.contract_previous = Some(targets);
        if let Some(previous) = self.previous {
            if head_filter < 1.0 {
                let alpha = head_filter;
                for joint in HEAD_JOINTS {
                    targets[joint] = alpha * targets[joint] + (1.0 - alpha) * previous[joint];
                }
            }
            if legs_filter < 1.0 {
                let alpha = legs_filter;
                for (joint, target) in targets.iter_mut().enumerate() {
                    if HEAD_JOINTS.contains(&joint) || joint == duck_control::model::MOUTH_INDEX {
                        continue;
                    }
                    *target = alpha * *target + (1.0 - alpha) * previous[joint];
                }
            }
        }
        self.previous = Some(targets);

        // Advance the windows, after the tick that used them — the prototype advances its
        // phase after the motor write.
        if let Some(phase) = self.ground_pick.as_mut() {
            *phase += dt / self.skills.ground_pick_period;
            if *phase >= self.skills.ground_pick_end_phase {
                self.ground_pick = None;
            }
        }
        if let Some(active) = self.active.as_mut() {
            active.remaining -= dt;
            active.chain = (active.chain - dt).max(0.0);
        }
        if let Sit::Rising { remaining } = &mut self.sit {
            *remaining -= dt;
        }

        Ok(Step {
            targets,
            label,
            gain,
            busy: self.busy(),
            saw: Saw { observation, action },
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    #[ignore = "requires ONNX Runtime >= 1.23"]
    fn cached_model_metadata_refreshes_on_reload_without_changing_active_state() {
        // Swapping an inactive slot preserves the active network's memory, but
        // must publish the replacement slot's identity rather than an old cache.
        let fixtures =
            std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../duck-control/tests/fixtures");
        let make = |stand: &str| {
            Controller::new(
                Policy::load(
                    &duck_control::policy::PolicyPaths {
                        walk: fixtures.join("lstm.onnx"),
                        stand: Some(fixtures.join(stand)),
                        ..Default::default()
                    },
                    0.05,
                )
                .unwrap(),
                Tuning::default(),
                SkillTuning::default(),
            )
        };
        let mut old = make("feedforward.onnx");
        let sensors = duck_control::Sensors::default();
        let command = Command {
            twist: [0.3, 0.0, 0.0],
            ..Default::default()
        };
        let before = old.loaded_models().clone();
        let shared_before = old.loaded_models_shared();
        assert_eq!(shared_before.as_ref(), &before);
        old.step(&sensors, &command, false, 0.02, 1.0).unwrap();
        assert_eq!(old.loaded_models(), &before);
        assert!(std::sync::Arc::ptr_eq(
            &shared_before,
            &old.loaded_models_shared()
        ));
        assert!(std::ptr::eq(
            old.active_model().unwrap(),
            old.policy.loaded_model(Net::Walk).unwrap()
        ));
        let mut replacement = make("lstm_changed.onnx");
        replacement.carry_over(&old);
        let after = replacement.loaded_models().clone();
        assert!(!std::sync::Arc::ptr_eq(
            &shared_before,
            &replacement.loaded_models_shared()
        ));
        assert_eq!(after["walk"], before["walk"]);
        assert_ne!(after["stand"]["sha256"], before["stand"]["sha256"]);
        assert_eq!(
            after["stand"]["path"],
            serde_json::json!(fixtures.join("lstm_changed.onnx"))
        );
        assert!(after["sitstand"].is_null() && after["ground_pick"].is_null());
        assert_eq!(
            old.step(&sensors, &command, false, 0.02, 1.0)
                .unwrap()
                .targets,
            replacement
                .step(&sensors, &command, false, 0.02, 1.0)
                .unwrap()
                .targets
        );
        replacement.reset_for_home();
        assert!(replacement.active_model().is_none());
        assert_eq!(replacement.loaded_models(), &after);
    }

    #[test]
    #[ignore = "requires ONNX Runtime >= 1.23"]
    fn recurrent_memory_resets_with_controller_feedback() {
        let path = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../duck-control/tests/fixtures/lstm.onnx");
        let policy = Policy::load(
            &duck_control::policy::PolicyPaths {
                walk: path,
                ..Default::default()
            },
            0.05,
        )
        .unwrap();
        let mut controller = Controller::new(policy, Tuning::default(), SkillTuning::default());
        let sensors = duck_control::Sensors::default();
        let command = Command::default();
        let first = controller
            .step(&sensors, &command, false, 0.02, 1.0)
            .unwrap()
            .targets;
        let next = controller
            .step(&sensors, &command, false, 0.02, 1.0)
            .unwrap()
            .targets;
        assert_ne!(first, next);
        controller.reset();
        assert_eq!(
            first,
            controller
                .step(&sensors, &command, false, 0.02, 1.0)
                .unwrap()
                .targets
        );
    }

    /// With no dwell the rule is the prototype's: the tick the twist enters the band is the
    /// tick the standing network takes over, and nothing is counted.
    #[test]
    fn no_dwell_hands_over_at_once() {
        let mut band = 0;
        let mut calm_run = 0;
        assert!(standing_after_dwell(true, true, 0, false, false, &mut band, 0, &mut calm_run));
        assert_eq!(band, 0);
        assert!(standing_after_dwell(true, false, 0, false, false, &mut band, 0, &mut calm_run));
        assert!(!standing_after_dwell(false, true, 0, false, false, &mut band, 0, &mut calm_run));
    }

    /// The dwell is walk keeping the centred stick for exactly `dwell` ticks: tick `dwell + 1`
    /// is the first the standing network drives, and standing keeps standing.
    #[test]
    fn dwell_keeps_walk_for_exactly_dwell_ticks() {
        let mut band = 0;
        let mut calm_run = 0;
        for _ in 0..5 {
            assert!(!standing_after_dwell(true, true, 5, false, false, &mut band, 0, &mut calm_run));
        }
        assert_eq!(band, 5);
        assert!(standing_after_dwell(true, false, 5, false, false, &mut band, 0, &mut calm_run));
    }

    /// A stick moved again during the dwell restarts it: the duck is travelling once more.
    #[test]
    fn dwell_restarts_when_the_stick_moves_again() {
        let mut band = 0;
        let mut calm_run = 0;
        for _ in 0..3 {
            assert!(!standing_after_dwell(true, true, 5, false, false, &mut band, 0, &mut calm_run));
        }
        assert!(!standing_after_dwell(false, true, 5, false, false, &mut band, 0, &mut calm_run));
        assert_eq!(band, 0);
        for _ in 0..5 {
            assert!(!standing_after_dwell(true, true, 5, false, false, &mut band, 0, &mut calm_run));
        }
        assert!(standing_after_dwell(true, true, 5, false, false, &mut band, 0, &mut calm_run));
    }

    /// Only walk → standing waits. A controller that has not been travelling — fresh, or just
    /// out of a skill, a rise or a fall — hands over on the first in-band tick whatever the
    /// dwell, and a count left over from earlier walking does not leak into it.
    #[test]
    fn dwell_never_delays_an_entry_that_was_not_walking() {
        let mut band = 7;
        let mut calm_run = 0;
        assert!(standing_after_dwell(true, false, 50, false, false, &mut band, 0, &mut calm_run));
        assert_eq!(band, 0);
        assert!(!standing_after_dwell(false, false, 50, false, false, &mut band, 0, &mut calm_run));
    }

    #[test]
    fn dwell_counter_saturates_instead_of_wrapping() {
        let mut band = u32::MAX;
        let mut calm_run = 0;
        assert!(!standing_after_dwell(true, true, u32::MAX, false, false, &mut band, 0, &mut calm_run));
        assert_eq!(band, u32::MAX);
    }

    /// v4: the lean gate measures each lean off the observed gravity under its own limit. The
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

    /// The verdict handed to the rule: both gates when both are set, each gate alone when it is
    /// the only one, and nothing to wait for when neither is.
    #[test]
    fn lean_and_action_gates_each_hold_the_handover() {
        let plumb = [0.0, 0.0, -1.0];
        assert!(!walk_is_calm(0.45, 0.2, [5.0f64.to_radians().sin(), 0.0, -5.0f64.to_radians().cos()], 3.0, false, 3.0), "leaning: not calm though the legs are");
        assert!(!walk_is_calm(0.45, 0.8, plumb, 3.0, false, 3.0), "upright, big action: not calm");
        assert!(walk_is_calm(0.45, 0.2, plumb, 3.0, false, 3.0), "upright and calm: calm");
        assert!(walk_is_calm(0.0, 9.0, [5.0f64.to_radians().sin(), 0.0, -5.0f64.to_radians().cos()], 0.0, false, 0.0), "no gates: nothing to wait for");
        assert!(walk_is_calm(0.45, 0.2, [5.0f64.to_radians().sin(), 0.0, -5.0f64.to_radians().cos()], 0.0, false, 0.0), "lean gate off: the action alone decides");
        assert!(walk_is_calm(0.0, 9.0, plumb, 3.0, false, 3.0), "action gate off: the lean alone decides");
        let mut band = 0;
        let mut calm_run = 0;
        for _ in 0..5 {
            assert!(!standing_after_dwell(true, true, 3, false, true, &mut band, 0, &mut calm_run));
        }
        assert!(standing_after_dwell(true, true, 3, true, true, &mut band, 0, &mut calm_run), "a calm tick hands over");
    }

    /// With an action gate set, walk is held past the dwell until its own last output is under
    /// the gate — and the cap still hands over if it never calms.
    #[test]
    fn action_gate_holds_until_walk_calms_down() {
        let mut band = 0;
        let mut calm_run = 0;
        for _ in 0..10 {
            assert!(!standing_after_dwell(true, true, 3, false, true, &mut band, 0, &mut calm_run));
        }
        assert_eq!(band, 10);
        assert!(!standing_after_dwell(true, true, 3, false, true, &mut band, 0, &mut calm_run));
        assert!(standing_after_dwell(true, true, 3, true, true, &mut band, 0, &mut calm_run), "calm: hand over");

        let mut band = 0;

        let mut calm_run = 0;
        for _ in 0..(MAX_STANDING_DWELL_TICKS - 1) {
            assert!(!standing_after_dwell(true, true, 3, false, true, &mut band, 0, &mut calm_run));
        }
        assert_eq!(band, MAX_STANDING_DWELL_TICKS - 1);
        assert!(
            standing_after_dwell(true, true, 3, false, true, &mut band, 0, &mut calm_run),
            "cap: hand over even though walk never calmed"
        );
    }

    /// v4: a gated handover waits for `calm_needed` calm ticks in a row, not one — the trunk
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

    /// The gate never acts before the dwell is served: a calm walk still waits its ticks.
    #[test]
    fn action_gate_does_not_shorten_the_dwell() {
        let mut band = 0;
        let mut calm_run = 0;
        for _ in 0..3 {
            assert!(!standing_after_dwell(true, true, 3, true, true, &mut band, 0, &mut calm_run));
        }
        assert!(standing_after_dwell(true, true, 3, true, true, &mut band, 0, &mut calm_run));
    }

    /// The setting is off unless asked for, clamped, kept across a reset and carried across a
    /// controller replacement — while a half-served dwell is not.
    /// End to end, v4: with a calm run asked for, two calm ticks in a row still leave walk on the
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

    #[test]
    #[ignore = "requires ONNX Runtime >= 1.23"]
    fn dwell_setting_is_clamped_and_carries_over_but_a_half_served_dwell_does_not() {
        let fixtures = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../duck-control/tests/fixtures");
        let make = || {
            Controller::new(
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
            )
        };
        let sensors = duck_control::Sensors::default();
        let drive = Command {
            twist: [0.3, 0.0, 0.0],
            ..Default::default()
        };
        let centre = Command::default();
        let mut old = make();
        assert_eq!(old.standing_dwell_ticks(), 0, "off unless asked for");
        assert_eq!(old.standing_dwell_action_max(), 0.0, "no gate unless asked for");
        old.set_standing_dwell_action_max(-1.0);
        assert_eq!(old.standing_dwell_action_max(), 0.0, "a negative gate cannot be meant: off");
        old.set_standing_dwell_action_max(f32::NAN);
        assert_eq!(old.standing_dwell_action_max(), 0.0, "not a number: off");
        old.set_standing_dwell_action_max(0.45);
        assert_eq!(old.standing_dwell_action_max(), 0.45);
        assert_eq!(old.standing_dwell_tilt_deg(), 0.0, "no lean gate unless asked for");
        old.set_standing_dwell_tilt_deg(-2.0);
        assert_eq!(old.standing_dwell_tilt_deg(), 0.0, "a negative lean gate cannot be meant: off");
        old.set_standing_dwell_tilt_deg(f32::INFINITY);
        assert_eq!(old.standing_dwell_tilt_deg(), 0.0, "not finite: off");
        old.set_standing_dwell_tilt_deg(3.0);
        assert_eq!(old.standing_dwell_tilt_deg(), 3.0);
        assert_eq!(old.standing_dwell_fwd_deg(), 0.0, "v4: no per-axis gate unless asked for");
        assert_eq!(old.standing_dwell_lat_deg(), 0.0);
        assert_eq!(old.standing_dwell_calm_ticks(), 0, "v4: one calm tick unless asked for more");
        old.set_standing_dwell_fwd_deg(-2.0);
        assert_eq!(old.standing_dwell_fwd_deg(), 0.0, "negative: off");
        old.set_standing_dwell_lat_deg(f32::NAN);
        assert_eq!(old.standing_dwell_lat_deg(), 0.0, "not a number: off");
        old.set_standing_dwell_fwd_deg(3.0);
        old.set_standing_dwell_lat_deg(6.0);
        old.set_standing_dwell_calm_ticks(u32::MAX);
        assert_eq!(old.standing_dwell_calm_ticks(), MAX_STANDING_DWELL_TICKS);
        old.set_standing_dwell_ticks(u32::MAX);
        assert_eq!(old.standing_dwell_ticks(), MAX_STANDING_DWELL_TICKS);
        old.step(&sensors, &drive, false, 0.02, 1.0).unwrap();
        old.step(&sensors, &centre, false, 0.02, 1.0).unwrap();
        assert_eq!(old.stand_band_ticks, 1);
        let mut replacement = make();
        replacement.carry_over(&old);
        assert_eq!(replacement.standing_dwell_ticks(), MAX_STANDING_DWELL_TICKS);
        assert_eq!(replacement.standing_dwell_action_max(), 0.45, "the gate carries over too");
        assert_eq!(replacement.standing_dwell_tilt_deg(), 3.0, "the lean gate carries over too");
        assert_eq!(replacement.standing_dwell_fwd_deg(), 3.0, "v4: the per-axis gates carry over too");
        assert_eq!(replacement.standing_dwell_lat_deg(), 6.0);
        assert_eq!(replacement.standing_dwell_calm_ticks(), MAX_STANDING_DWELL_TICKS, "v4: the calm run carries over too");
        assert_eq!(replacement.stand_calm_ticks, old.stand_calm_ticks, "v4: the half-served calm run carries over with the dwell");
        assert_eq!(replacement.stand_band_ticks, 1);
        replacement.reset();
        assert_eq!(replacement.standing_dwell_ticks(), MAX_STANDING_DWELL_TICKS);
        assert_eq!(replacement.stand_band_ticks, 0);
        assert_eq!(replacement.stand_calm_ticks, 0, "v4: a half-served calm run does not survive a reset either");
    }

    /// End to end with real (fixture) networks, read off the labels the state stream carries.
    #[test]
    #[ignore = "requires ONNX Runtime >= 1.23"]
    fn a_dwell_keeps_walk_on_a_centred_stick_then_hands_over_to_stand() {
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
        assert_eq!(label(&mut controller, &centre), "stand", "no dwell: at once");

        controller.set_standing_dwell_ticks(3);
        assert_eq!(label(&mut controller, &drive), "walk");
        for tick in 1..=3 {
            assert_eq!(label(&mut controller, &centre), "walk", "dwell tick {tick}");
        }
        assert_eq!(label(&mut controller, &centre), "stand");
        assert_eq!(label(&mut controller, &centre), "stand");

        // The stick moved again mid-dwell: the dwell starts over once it is centred.
        assert_eq!(label(&mut controller, &drive), "walk");
        assert_eq!(label(&mut controller, &centre), "walk");
        assert_eq!(label(&mut controller, &drive), "walk");
        for tick in 1..=3 {
            assert_eq!(label(&mut controller, &centre), "walk", "restarted dwell tick {tick}");
        }
        assert_eq!(label(&mut controller, &centre), "stand");

        // Body-pose mode never waited for the dwell.
        controller.reset_for_home();
        controller.step(&sensors, &drive, false, 0.02, 1.0).unwrap();
        let forced = controller
            .step(&sensors, &centre, true, 0.02, 1.0)
            .unwrap()
            .label;
        assert_eq!(forced, "stand");
    }

    /// End to end with a gate set: walk is held through the dwell and then for as long as its
    /// own last output is big, and hands over on the first tick that output is small.
    #[test]
    #[ignore = "requires ONNX Runtime >= 1.23"]
    fn an_action_gate_holds_walk_until_its_own_output_calms() {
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
        // Ticks 1–2 are held by the dwell, 3–4 by the gate: the leg action fed back is big —
        // walk's own output with a swing knee mid-step, as in every recorded fall.
        for tick in 1..=4 {
            controller.last_action = [0.0; ACTION_LEN];
            controller.last_action[3] = 2.0;
            assert_eq!(label(&mut controller, &centre), "walk", "tick {tick}");
        }
        // A head action is not a leg action: the gate ignores it.
        controller.last_action = [0.0; ACTION_LEN];
        controller.last_action[6] = 2.0;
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

    /// The prototype's **current alpha configuration** — its built-in defaults, which the
    /// installer deliberately passes no flags to override. The filters are ON at the values
    /// the policies are trained with; changing any of these silently changes how the robot
    /// moves relative to the thing it replaces.
    #[test]
    fn the_defaults_match_the_prototype() {
        let t = Tuning::default();
        assert_eq!(t.action_scale, 0.9);
        assert_eq!(t.standing_action_scale, 1.0);
        assert_eq!(t.standing_gain_ratio, 0.8);
        assert_eq!(
            t.head_lowpass,
            Some(0.5),
            "trained with ACTION_LOW_PASS_HEAD_ALPHA"
        );
        assert_eq!(
            t.legs_lowpass,
            Some(0.7),
            "trained with ACTION_LOW_PASS_LEG_ALPHA"
        );

        let s = SkillTuning::default();
        assert_eq!(s.ground_pick_period, 4.0);
        assert_eq!(s.ground_pick_end_phase, 0.7);
        assert_eq!(s.ground_pick_action_scale, 1.0);
        assert_eq!(s.ground_pick_gain_ratio, 1.0);
        assert_eq!(s.sitstand_rise_s, 1.0);
        assert_eq!(s.sitstand_ramp_s, 2.0);
        // The one-shots' numbers live with the skills now — `robotd_params` owns the built-in
        // three and asserts their durations, and this struct simply carries the resolved list.
        assert!(
            s.skills.is_empty(),
            "a bare tuning has no skills of its own"
        );
    }

    /// Standing must drop the gain. Running the standing policy at walking stiffness is a
    /// visibly different robot, and the ratio is the prototype's.
    #[test]
    fn standing_softens_the_gain() {
        let t = Tuning::default();
        let standing_gain = (t.gain as f64 * t.standing_gain_ratio).round() as u16;
        assert_eq!(standing_gain, 160);
        assert!(standing_gain < t.gain);
    }

    /// The ground pick ends at 70% of its cycle — ending at 100% replays the reach on the
    /// way out, which is the prototype bug the 0.7 cutoff fixed there. The cutoff and the rise
    /// come from the set's manifest now; these are what a board with no manifest gets.
    #[test]
    fn the_ground_pick_cutoff_is_the_prototypes() {
        assert_eq!(robotd_params::DEFAULT_GROUND_PICK_END_PHASE, 0.7);
        assert_eq!(robotd_params::DEFAULT_SITSTAND_RISE_S, 1.0);
    }
}

#[cfg(test)]
#[path = "selftrained_checks.rs"]
mod selftrained_checks;

#[cfg(test)]
#[path = "joint_uniform_tests.rs"]
mod joint_uniform_tests;

#[cfg(test)]
#[path = "unfiltered_skill_tests.rs"]
mod unfiltered_skill_tests;
