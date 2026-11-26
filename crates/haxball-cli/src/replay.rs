//! Headless match execution, panic isolation, and compact `.replay.json` serialization.

use std::panic::{catch_unwind, AssertUnwindSafe};
use std::time::Instant;

use base64::engine::general_purpose::STANDARD as BASE64;
use base64::Engine as _;
use haxball_core::{GamePhase, GameState, PlayerInput, StadiumConfig, MAX_PLAYERS};
use serde::{Deserialize, Serialize};

use crate::bot::TeamController;

pub const REPLAY_FORMAT_VERSION: u32 = 1;
pub const DEFAULT_KEYFRAME_INTERVAL: u32 = 60;

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "camelCase")]
pub struct GoalEvent {
    pub tick: u32,
    /// `0` = Red scored, `1` = Blue scored.
    pub team: u8,
    pub scores: [u8; 2],
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "camelCase")]
pub struct ReplayKeyframe {
    pub tick: u32,
    /// Base64-encoded `GameState::to_bytes()` snapshot.
    pub state_b64: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ReplayMetadata {
    pub version: u32,
    pub seed: u64,
    pub stadium_preset: String,
    pub team_size: usize,
    pub match_duration_ticks: u32,
    pub score_limit: u8,
    pub red_team: String,
    pub blue_team: String,
    pub final_score: [u8; 2],
    pub total_ticks: u32,
    pub goal_events: Vec<GoalEvent>,
    pub final_state_hash: String,
    pub keyframe_interval: u32,
    pub elapsed_ms: f64,
    pub red_faults: u32,
    pub blue_faults: u32,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ReplayFile {
    pub metadata: ReplayMetadata,
    /// Base64-encoded flat `PlayerInput` stream of length `total_ticks * (team_size * 2)`.
    pub inputs_b64: String,
    /// Periodic state keyframes for instant timeline scrubbing in Replay Theater.
    pub keyframes: Vec<ReplayKeyframe>,
}

/// Configuration for running a headless match.
#[derive(Clone, Debug)]
pub struct MatchOptions {
    pub seed: u64,
    pub team_size: usize,
    pub preset: String,
    pub max_ticks: Option<u32>,
    pub score_limit: Option<u8>,
    pub keyframe_interval: u32,
}

impl Default for MatchOptions {
    fn default() -> Self {
        Self {
            seed: 1,
            team_size: 1,
            preset: "classic".to_string(),
            max_ticks: None,
            score_limit: None,
            keyframe_interval: DEFAULT_KEYFRAME_INTERVAL,
        }
    }
}

/// Runs a complete deterministic match between two Rust bots and returns a `ReplayFile`.
/// Bot panics are caught per-tick and replaced with `PlayerInput::NONE` so tournaments never crash.
pub fn run_match(
    red_bot: &mut dyn TeamController,
    blue_bot: &mut dyn TeamController,
    opts: &MatchOptions,
) -> ReplayFile {
    let start = Instant::now();
    let mut cfg = StadiumConfig::from_preset(&opts.preset);
    if let Some(max_ticks) = opts.max_ticks {
        cfg.match_duration_ticks = max_ticks;
    }
    if let Some(score_limit) = opts.score_limit {
        cfg.score_limit = score_limit;
    }

    let mut state = GameState::with_config(opts.seed, opts.team_size, cfg);
    let team_size = state.team_size;
    let active_players = state.active_players;

    let mut red_faults = 0u32;
    let mut blue_faults = 0u32;

    if catch_unwind(AssertUnwindSafe(|| {
        red_bot.init(haxball_core::Team::Red, &cfg)
    }))
    .is_err()
    {
        red_faults += 1;
    }
    if catch_unwind(AssertUnwindSafe(|| {
        blue_bot.init(haxball_core::Team::Blue, &cfg)
    }))
    .is_err()
    {
        blue_faults += 1;
    }

    let expected_ticks = if cfg.match_duration_ticks > 0 {
        cfg.match_duration_ticks as usize
    } else {
        10800
    };
    let mut raw_inputs = Vec::with_capacity(expected_ticks * active_players);
    let mut keyframes = Vec::new();
    let mut goal_events = Vec::new();

    let kf_interval = opts.keyframe_interval.max(1);
    keyframes.push(ReplayKeyframe {
        tick: 0,
        state_b64: BASE64.encode(state.to_bytes()),
    });

    let mut tick_inputs = [PlayerInput::default(); MAX_PLAYERS];
    let mut prev_scores = state.scores;

    // Hard safety cap if match_duration_ticks == 0 (unlimited time)
    let hard_tick_cap = if cfg.match_duration_ticks > 0 {
        cfg.match_duration_ticks
    } else {
        36_000 // 10 minutes
    };

    while state.phase != GamePhase::Finished && state.tick < hard_tick_cap {
        let obs = state.observe();

        // Clear tick inputs
        for slot in tick_inputs.iter_mut().take(active_players) {
            *slot = PlayerInput::default();
        }

        // Red team act (panic-isolated)
        let red_res = catch_unwind(AssertUnwindSafe(|| {
            red_bot.act(&obs, &mut tick_inputs[..team_size]);
        }));
        if red_res.is_err() {
            red_faults += 1;
            for slot in tick_inputs.iter_mut().take(team_size) {
                *slot = PlayerInput::default();
            }
        }

        // Blue team act (panic-isolated)
        let blue_res = catch_unwind(AssertUnwindSafe(|| {
            blue_bot.act(&obs, &mut tick_inputs[team_size..active_players]);
        }));
        if blue_res.is_err() {
            blue_faults += 1;
            for slot in tick_inputs.iter_mut().skip(team_size).take(team_size) {
                *slot = PlayerInput::default();
            }
        }

        for inp in tick_inputs.iter().take(active_players) {
            raw_inputs.push(inp.0);
        }

        state.step(&tick_inputs[..active_players]);

        if state.scores[0] > prev_scores[0] {
            goal_events.push(GoalEvent {
                tick: state.tick,
                team: 0,
                scores: state.scores,
            });
            prev_scores = state.scores;
        } else if state.scores[1] > prev_scores[1] {
            goal_events.push(GoalEvent {
                tick: state.tick,
                team: 1,
                scores: state.scores,
            });
            prev_scores = state.scores;
        }

        if state.tick.is_multiple_of(kf_interval) {
            keyframes.push(ReplayKeyframe {
                tick: state.tick,
                state_b64: BASE64.encode(state.to_bytes()),
            });
        }
    }

    let elapsed_ms = start.elapsed().as_secs_f64() * 1000.0;
    let metadata = ReplayMetadata {
        version: REPLAY_FORMAT_VERSION,
        seed: opts.seed,
        stadium_preset: opts.preset.clone(),
        team_size,
        match_duration_ticks: cfg.match_duration_ticks,
        score_limit: cfg.score_limit,
        red_team: red_bot.team_name().to_string(),
        blue_team: blue_bot.team_name().to_string(),
        final_score: state.scores,
        total_ticks: state.tick,
        goal_events,
        final_state_hash: format!("{:016x}", state.state_hash()),
        keyframe_interval: kf_interval,
        elapsed_ms,
        red_faults,
        blue_faults,
    };

    ReplayFile {
        metadata,
        inputs_b64: BASE64.encode(&raw_inputs),
        keyframes,
    }
}

/// Re-simulates a `ReplayFile` from tick 0 using its recorded input stream and verifies
/// the resulting state hash matches `metadata.final_state_hash`.
pub fn verify_replay(replay: &ReplayFile) -> Result<String, String> {
    if replay.metadata.version != REPLAY_FORMAT_VERSION {
        return Err(format!(
            "unsupported replay version {} (expected {})",
            replay.metadata.version, REPLAY_FORMAT_VERSION
        ));
    }
    if !(1..=MAX_PLAYERS / 2).contains(&replay.metadata.team_size) {
        return Err(format!(
            "invalid team_size {} (must be 1..={})",
            replay.metadata.team_size,
            MAX_PLAYERS / 2
        ));
    }

    let raw_inputs = BASE64
        .decode(&replay.inputs_b64)
        .map_err(|e| format!("failed to decode inputs_b64: {e}"))?;
    let stride = replay.metadata.team_size * 2;
    let expected_len = (replay.metadata.total_ticks as usize)
        .checked_mul(stride)
        .ok_or_else(|| "replay input size overflow".to_string())?;
    if raw_inputs.len() != expected_len {
        return Err(format!(
            "input length mismatch: got {}, expected {}",
            raw_inputs.len(),
            expected_len
        ));
    }

    let mut cfg = StadiumConfig::from_preset(&replay.metadata.stadium_preset);
    cfg.match_duration_ticks = replay.metadata.match_duration_ticks;
    cfg.score_limit = replay.metadata.score_limit;

    let mut state = GameState::with_config(replay.metadata.seed, replay.metadata.team_size, cfg);
    let mut tick_inputs = [PlayerInput::default(); MAX_PLAYERS];

    for t in 0..(replay.metadata.total_ticks as usize) {
        let base = t * stride;
        for i in 0..stride {
            tick_inputs[i] = PlayerInput::new(raw_inputs[base + i]);
        }
        state.step(&tick_inputs[..stride]);
    }

    let hash = format!("{:016x}", state.state_hash());
    if hash != replay.metadata.final_state_hash {
        return Err(format!(
            "state hash mismatch: got {}, expected {}",
            hash, replay.metadata.final_state_hash
        ));
    }
    if state.scores != replay.metadata.final_score {
        return Err(format!(
            "score mismatch on replay: got {:?}, expected {:?}",
            state.scores, replay.metadata.final_score
        ));
    }

    Ok(hash)
}
