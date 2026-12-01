//! Headless match execution, panic isolation, structured telemetry, and compact `.replay.json` serialization.

use std::panic::{catch_unwind, AssertUnwindSafe};
use std::time::Instant;

use base64::engine::general_purpose::STANDARD as BASE64;
use base64::Engine as _;
use haxball_core::{
    GamePhase, GameState, PlayerAttributes, PlayerInput, StadiumConfig, StatWeights, Team,
    MAX_PLAYERS,
};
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

fn is_false(v: &bool) -> bool {
    !*v
}

fn is_zero_f32(v: &f32) -> bool {
    *v == 0.0
}

fn default_max_spin_impulse() -> f32 {
    PlayerAttributes::default().max_spin_impulse
}

fn default_curve_stamina_cost_mult() -> f32 {
    PlayerAttributes::default().curve_stamina_cost_mult
}

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct ReplayStatWeights {
    #[serde(default)]
    pub cruise: f32,
    #[serde(default)]
    pub sprint: f32,
    #[serde(default)]
    pub kick: f32,
    #[serde(default)]
    pub stamina: f32,
    #[serde(default)]
    pub regen: f32,
    #[serde(default, skip_serializing_if = "is_zero_f32")]
    pub finesse: f32,
}

impl From<StatWeights> for ReplayStatWeights {
    fn from(w: StatWeights) -> Self {
        Self {
            cruise: w.cruise,
            sprint: w.sprint,
            kick: w.kick,
            stamina: w.stamina,
            regen: w.regen,
            finesse: w.finesse,
        }
    }
}

impl From<ReplayStatWeights> for StatWeights {
    fn from(w: ReplayStatWeights) -> Self {
        Self {
            cruise: w.cruise,
            sprint: w.sprint,
            kick: w.kick,
            stamina: w.stamina,
            regen: w.regen,
            finesse: w.finesse,
        }
    }
}

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct ReplayPlayerAttributes {
    pub cruise_accel: f32,
    pub sprint_mult: f32,
    pub max_kick_strength: f32,
    pub max_stamina: f32,
    pub stamina_regen_max: f32,
    #[serde(default = "default_max_spin_impulse")]
    pub max_spin_impulse: f32,
    #[serde(default = "default_curve_stamina_cost_mult")]
    pub curve_stamina_cost_mult: f32,
}

impl From<PlayerAttributes> for ReplayPlayerAttributes {
    fn from(a: PlayerAttributes) -> Self {
        Self {
            cruise_accel: a.cruise_accel,
            sprint_mult: a.sprint_mult,
            max_kick_strength: a.max_kick_strength,
            max_stamina: a.max_stamina,
            stamina_regen_max: a.stamina_regen_max,
            max_spin_impulse: a.max_spin_impulse,
            curve_stamina_cost_mult: a.curve_stamina_cost_mult,
        }
    }
}

impl From<ReplayPlayerAttributes> for PlayerAttributes {
    fn from(a: ReplayPlayerAttributes) -> Self {
        Self {
            cruise_accel: a.cruise_accel,
            sprint_mult: a.sprint_mult,
            max_kick_strength: a.max_kick_strength,
            max_stamina: a.max_stamina,
            stamina_regen_max: a.stamina_regen_max,
            max_spin_impulse: a.max_spin_impulse,
            curve_stamina_cost_mult: a.curve_stamina_cost_mult,
        }
    }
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
    #[serde(default)]
    pub kickoff_jitter: f32,
    #[serde(default)]
    pub stamina_kick_enabled: bool,
    #[serde(default, skip_serializing_if = "is_false")]
    pub stamina_enabled: bool,
    #[serde(default, skip_serializing_if = "is_false")]
    pub variable_kick_enabled: bool,
    #[serde(default, skip_serializing_if = "is_false")]
    pub curve_shots_enabled: bool,
    #[serde(default, skip_serializing_if = "is_false")]
    pub player_stats_enabled: bool,
    #[serde(default, skip_serializing_if = "is_false")]
    pub soccer_rules_enabled: bool,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub player_stat_weights: Option<Vec<ReplayStatWeights>>,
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

impl ReplayMetadata {
    /// Applies recorded feature flags to `cfg` and reconciles legacy `stamina_kick_enabled`.
    pub fn apply_feature_flags(&self, cfg: &mut StadiumConfig) {
        cfg.stamina_kick_enabled = self.stamina_kick_enabled;
        cfg.stamina_enabled = self.stamina_enabled;
        cfg.variable_kick_enabled = self.variable_kick_enabled;
        cfg.curve_shots_enabled = self.curve_shots_enabled;
        cfg.player_stats_enabled = self.player_stats_enabled;
        if self.soccer_rules_enabled {
            cfg.soccer_rules_enabled = true;
        }
        cfg.sync_feature_flags();
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ReplayFile {
    pub metadata: ReplayMetadata,
    /// Base64-encoded flat `PlayerInput.buttons` stream of length `total_ticks * (team_size * 2)`.
    pub inputs_b64: String,
    /// Optional base64-encoded flat signed `i8` (`-100..=100`) curve stream (present when `curve_shots_enabled` is true).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub curves_b64: Option<String>,
    /// Periodic state keyframes for instant timeline scrubbing in Replay Theater.
    pub keyframes: Vec<ReplayKeyframe>,
}

/// Structured per-match telemetry for agent self-play evaluation and benchmarking.
#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct MatchTelemetry {
    pub seed: u64,
    pub red_team: String,
    pub blue_team: String,
    pub final_score: [u8; 2],
    pub total_ticks: u32,
    pub red_possession_ticks: u32,
    pub blue_possession_ticks: u32,
    pub red_kicks: u32,
    pub blue_kicks: u32,
    pub red_half_ticks: u32,
    pub blue_half_ticks: u32,
    pub avg_ball_x: f64,
    pub red_faults: u32,
    pub blue_faults: u32,
    pub elapsed_ms: f64,
    pub final_state_hash: String,
}

/// Result of running a single headless match.
#[derive(Clone, Debug)]
pub struct MatchOutcome {
    pub telemetry: MatchTelemetry,
    pub replay: Option<ReplayFile>,
}

/// Controls which replays are persisted to disk during batch/self-play runs.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SaveReplayPolicy {
    None,
    Losses,
    Goals,
    All,
}

impl SaveReplayPolicy {
    pub fn parse(s: &str) -> Result<Self, String> {
        match s.to_ascii_lowercase().as_str() {
            "none" => Ok(Self::None),
            "losses" => Ok(Self::Losses),
            "goals" => Ok(Self::Goals),
            "all" => Ok(Self::All),
            other => Err(format!(
                "invalid --save-replays '{other}' (available: none, losses, goals, all)"
            )),
        }
    }

    /// Returns true if a replay with `final_score = [red, blue]` should be written.
    pub fn should_save(self, final_score: [u8; 2]) -> bool {
        match self {
            Self::None => false,
            Self::Losses => final_score[0] < final_score[1],
            Self::Goals => final_score[0] > 0 || final_score[1] > 0,
            Self::All => true,
        }
    }
}

/// Clamps finite jitter to `0.0..=40.0`, defaulting non-finite values (`NaN`/`Inf`) to `0.0`.
#[inline]
pub fn sanitize_jitter(v: f32) -> f32 {
    if v.is_finite() {
        v.clamp(0.0, 40.0)
    } else {
        0.0
    }
}

/// Incremental telemetry accumulator shared between in-process and batched-IPC runners.
#[derive(Default)]
pub struct TelemetryAccumulator {
    pub playing_ticks: u32,
    pub red_possession_ticks: u32,
    pub blue_possession_ticks: u32,
    pub red_kicks: u32,
    pub blue_kicks: u32,
    pub red_half_ticks: u32,
    pub blue_half_ticks: u32,
    pub sum_ball_x: f64,
    pub prev_flash: [u8; MAX_PLAYERS],
}

impl TelemetryAccumulator {
    pub fn observe_tick(&mut self, state: &GameState) {
        if state.phase == GamePhase::Playing {
            self.playing_ticks += 1;
            match state.last_touch_team {
                Some(Team::Red) => self.red_possession_ticks += 1,
                Some(Team::Blue) => self.blue_possession_ticks += 1,
                None => {}
            }
            if state.ball.pos.x < 0.0 {
                self.red_half_ticks += 1;
            } else if state.ball.pos.x > 0.0 {
                self.blue_half_ticks += 1;
            }
            self.sum_ball_x += f64::from(state.ball.pos.x);
        }

        for i in 0..state.active_players {
            // Detect rising edge of kick_flash (fires on the tick a kick impulse lands)
            if state.kick_flash[i] > self.prev_flash[i] {
                if state.player_team(i) == Team::Red {
                    self.red_kicks += 1;
                } else {
                    self.blue_kicks += 1;
                }
            }
            self.prev_flash[i] = state.kick_flash[i];
        }
    }

    pub fn avg_ball_x(&self) -> f64 {
        if self.playing_ticks > 0 {
            self.sum_ball_x / f64::from(self.playing_ticks)
        } else {
            0.0
        }
    }
}

/// Configuration for running a headless match.
#[derive(Clone, Debug)]
pub struct MatchOptions {
    pub seed: u64,
    pub team_size: usize,
    pub preset: String,
    pub max_ticks: Option<u32>,
    pub score_limit: Option<u8>,
    pub kickoff_jitter: f32,
    pub stamina_kick_enabled: bool,
    pub stamina_enabled: bool,
    pub variable_kick_enabled: bool,
    pub curve_shots_enabled: bool,
    pub player_stats_enabled: bool,
    pub soccer_rules_enabled: bool,
    pub keyframe_interval: u32,
    pub record_replay: bool,
}

impl Default for MatchOptions {
    fn default() -> Self {
        Self {
            seed: 1,
            team_size: 1,
            preset: "classic".to_string(),
            max_ticks: None,
            score_limit: None,
            kickoff_jitter: 0.0,
            stamina_kick_enabled: false,
            stamina_enabled: false,
            variable_kick_enabled: false,
            curve_shots_enabled: false,
            player_stats_enabled: false,
            soccer_rules_enabled: false,
            keyframe_interval: DEFAULT_KEYFRAME_INTERVAL,
            record_replay: true,
        }
    }
}

/// Runs a complete deterministic match and returns both structured telemetry and an optional `ReplayFile`.
pub fn run_match_with_telemetry(
    red_bot: &mut dyn TeamController,
    blue_bot: &mut dyn TeamController,
    opts: &MatchOptions,
) -> MatchOutcome {
    let start = Instant::now();
    let mut cfg = StadiumConfig::from_preset(&opts.preset);
    if let Some(max_ticks) = opts.max_ticks {
        cfg.match_duration_ticks = max_ticks;
    }
    if let Some(score_limit) = opts.score_limit {
        cfg.score_limit = score_limit;
    }
    cfg.kickoff_jitter = sanitize_jitter(opts.kickoff_jitter);
    cfg.stamina_kick_enabled = opts.stamina_kick_enabled;
    cfg.stamina_enabled = opts.stamina_enabled;
    cfg.variable_kick_enabled = opts.variable_kick_enabled;
    cfg.curve_shots_enabled = opts.curve_shots_enabled;
    cfg.player_stats_enabled = opts.player_stats_enabled;
    if opts.soccer_rules_enabled {
        cfg.soccer_rules_enabled = true;
    }
    cfg.sync_feature_flags();

    let mut state = GameState::with_config(opts.seed, opts.team_size, cfg);
    let team_size = state.team_size;
    let active_players = state.active_players;

    let mut red_faults = 0u32;
    let mut blue_faults = 0u32;

    if catch_unwind(AssertUnwindSafe(|| red_bot.init(Team::Red, &cfg))).is_err() {
        red_faults += 1;
    }
    if catch_unwind(AssertUnwindSafe(|| blue_bot.init(Team::Blue, &cfg))).is_err() {
        blue_faults += 1;
    }

    let expected_ticks = if cfg.match_duration_ticks > 0 {
        cfg.match_duration_ticks as usize
    } else {
        10800
    };
    let mut raw_inputs = if opts.record_replay {
        Vec::with_capacity(expected_ticks * active_players)
    } else {
        Vec::new()
    };
    let mut raw_curves = if opts.record_replay && cfg.curve_shots_enabled {
        Vec::with_capacity(expected_ticks * active_players)
    } else {
        Vec::new()
    };
    let mut keyframes = Vec::new();
    let mut goal_events = Vec::new();
    let mut telemetry_acc = TelemetryAccumulator::default();

    let kf_interval = opts.keyframe_interval.max(1);
    if opts.record_replay {
        keyframes.push(ReplayKeyframe {
            tick: 0,
            state_b64: BASE64.encode(state.to_bytes()),
        });
    }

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

        for slot in tick_inputs.iter_mut().take(active_players) {
            *slot = PlayerInput::default();
        }

        let red_res = catch_unwind(AssertUnwindSafe(|| {
            red_bot.act(&obs, &mut tick_inputs[..team_size]);
        }));
        if red_res.is_err() {
            red_faults += 1;
            for slot in tick_inputs.iter_mut().take(team_size) {
                *slot = PlayerInput::default();
            }
        }

        let blue_res = catch_unwind(AssertUnwindSafe(|| {
            blue_bot.act(&obs, &mut tick_inputs[team_size..active_players]);
        }));
        if blue_res.is_err() {
            blue_faults += 1;
            for slot in tick_inputs.iter_mut().skip(team_size).take(team_size) {
                *slot = PlayerInput::default();
            }
        }

        if opts.record_replay {
            for inp in tick_inputs.iter().take(active_players) {
                raw_inputs.push(inp.buttons);
                if cfg.curve_shots_enabled {
                    raw_curves.push(inp.kick_curve as u8);
                }
            }
        }

        state.step(&tick_inputs[..active_players]);
        telemetry_acc.observe_tick(&state);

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

        if opts.record_replay && state.tick.is_multiple_of(kf_interval) {
            keyframes.push(ReplayKeyframe {
                tick: state.tick,
                state_b64: BASE64.encode(state.to_bytes()),
            });
        }
    }

    let elapsed_ms = start.elapsed().as_secs_f64() * 1000.0;
    let final_state_hash = format!("{:016x}", state.state_hash());
    let red_team = red_bot.team_name().to_string();
    let blue_team = blue_bot.team_name().to_string();

    let telemetry = MatchTelemetry {
        seed: opts.seed,
        red_team: red_team.clone(),
        blue_team: blue_team.clone(),
        final_score: state.scores,
        total_ticks: state.tick,
        red_possession_ticks: telemetry_acc.red_possession_ticks,
        blue_possession_ticks: telemetry_acc.blue_possession_ticks,
        red_kicks: telemetry_acc.red_kicks,
        blue_kicks: telemetry_acc.blue_kicks,
        red_half_ticks: telemetry_acc.red_half_ticks,
        blue_half_ticks: telemetry_acc.blue_half_ticks,
        avg_ball_x: telemetry_acc.avg_ball_x(),
        red_faults,
        blue_faults,
        elapsed_ms,
        final_state_hash: final_state_hash.clone(),
    };

    let replay = if opts.record_replay {
        Some(ReplayFile {
            metadata: ReplayMetadata {
                version: REPLAY_FORMAT_VERSION,
                seed: opts.seed,
                stadium_preset: opts.preset.clone(),
                team_size,
                match_duration_ticks: cfg.match_duration_ticks,
                score_limit: cfg.score_limit,
                kickoff_jitter: cfg.kickoff_jitter,
                stamina_kick_enabled: cfg.stamina_kick_enabled,
                stamina_enabled: cfg.stamina_enabled,
                variable_kick_enabled: cfg.variable_kick_enabled,
                curve_shots_enabled: cfg.curve_shots_enabled,
                player_stats_enabled: cfg.player_stats_enabled,
                soccer_rules_enabled: cfg.soccer_rules_enabled,
                player_stat_weights: if cfg.player_stats_enabled {
                    Some(
                        state.player_stat_weights[..active_players]
                            .iter()
                            .copied()
                            .map(ReplayStatWeights::from)
                            .collect(),
                    )
                } else {
                    None
                },
                red_team,
                blue_team,
                final_score: state.scores,
                total_ticks: state.tick,
                goal_events,
                final_state_hash,
                keyframe_interval: kf_interval,
                elapsed_ms,
                red_faults,
                blue_faults,
            },
            inputs_b64: BASE64.encode(&raw_inputs),
            curves_b64: if cfg.curve_shots_enabled {
                Some(BASE64.encode(&raw_curves))
            } else {
                None
            },
            keyframes,
        })
    } else {
        None
    };

    MatchOutcome { telemetry, replay }
}

/// Convenience wrapper returning a recorded `ReplayFile`.
pub fn run_match(
    red_bot: &mut dyn TeamController,
    blue_bot: &mut dyn TeamController,
    opts: &MatchOptions,
) -> ReplayFile {
    let mut rec_opts = opts.clone();
    rec_opts.record_replay = true;
    run_match_with_telemetry(red_bot, blue_bot, &rec_opts)
        .replay
        .expect("record_replay=true always produces a ReplayFile")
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

    let raw_curves = if let Some(ref b64) = replay.curves_b64 {
        let decoded = BASE64
            .decode(b64)
            .map_err(|e| format!("failed to decode curves_b64: {e}"))?;
        if decoded.len() != expected_len {
            return Err(format!(
                "curves length mismatch: got {}, expected {}",
                decoded.len(),
                expected_len
            ));
        }
        Some(decoded)
    } else {
        None
    };

    let mut cfg = StadiumConfig::from_preset(&replay.metadata.stadium_preset);
    cfg.match_duration_ticks = replay.metadata.match_duration_ticks;
    cfg.score_limit = replay.metadata.score_limit;
    cfg.kickoff_jitter = sanitize_jitter(replay.metadata.kickoff_jitter);
    replay.metadata.apply_feature_flags(&mut cfg);

    let mut state = GameState::with_config(replay.metadata.seed, replay.metadata.team_size, cfg);
    if cfg.player_stats_enabled {
        if let Some(ref weights) = replay.metadata.player_stat_weights {
            let core_weights: Vec<StatWeights> = weights.iter().copied().map(Into::into).collect();
            state.set_player_stat_weights(&core_weights);
        }
    }
    let mut tick_inputs = [PlayerInput::default(); MAX_PLAYERS];

    for t in 0..(replay.metadata.total_ticks as usize) {
        let base = t * stride;
        for i in 0..stride {
            let curve = raw_curves
                .as_ref()
                .map(|c| c[base + i] as i8)
                .unwrap_or(0);
            tick_inputs[i] = PlayerInput::with_curve(raw_inputs[base + i], curve);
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
