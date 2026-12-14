//! The standing dwell's environment values: what counts as asking for one, and what falls back
//! to the prototype's immediate handover (replica option, 2026-12-14). v4 the same day: the
//! lean gate's per-axis limits and the calm run.
use super::*;

#[test]
fn unset_or_blank_means_off() {
    assert_eq!(parse_standing_dwell(""), None);
    assert_eq!(parse_standing_dwell("   "), None);
    assert_eq!(parse_standing_dwell(" \t\n"), None);
}

#[test]
fn a_tick_count_is_taken_as_asked() {
    assert_eq!(parse_standing_dwell("0"), Some(0));
    assert_eq!(parse_standing_dwell("50"), Some(50));
    assert_eq!(parse_standing_dwell(" 25 "), Some(25));
}

#[test]
fn anything_else_is_unreadable_rather_than_guessed() {
    for raw in ["-5", "1.5", "50ms", "one second", "1e2", "99999999999"] {
        assert_eq!(parse_standing_dwell(raw), None, "{raw:?}");
    }
}

#[test]
fn gate_unset_or_blank_is_no_gate_and_zero_is_no_gate() {
    assert_eq!(parse_standing_dwell_action_max(""), None);
    assert_eq!(parse_standing_dwell_action_max("  "), None);
    assert_eq!(parse_standing_dwell_action_max("0"), Some(0.0));
    assert_eq!(parse_standing_dwell_action_max("0.0"), Some(0.0));
}

#[test]
fn gate_takes_a_plain_non_negative_number() {
    assert_eq!(parse_standing_dwell_action_max("0.45"), Some(0.45));
    assert_eq!(parse_standing_dwell_action_max(" 1 "), Some(1.0));
}

#[test]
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
