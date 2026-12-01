//! WebAssembly (`wasm-bindgen`) bindings for `haxball-core`.

use haxball_core::{
    GamePhase, GameState, PlayerAttributes, PlayerInput, StadiumConfig, StatWeights, Team,
    MAX_PLAYERS,
};
use serde::{Deserialize, Serialize};
use wasm_bindgen::prelude::*;

#[derive(Serialize, Deserialize, Clone, Copy, Default)]
#[serde(rename_all = "camelCase")]
struct JsStatWeights {
    #[serde(default)]
    cruise: f32,
    #[serde(default)]
    sprint: f32,
    #[serde(default)]
    kick: f32,
    #[serde(default)]
    stamina: f32,
    #[serde(default)]
    regen: f32,
    #[serde(default)]
    finesse: f32,
}

impl From<JsStatWeights> for StatWeights {
    fn from(w: JsStatWeights) -> Self {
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

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct JsPlayerAttributes {
    cruise_accel: f32,
    sprint_mult: f32,
    max_kick_strength: f32,
    max_stamina: f32,
    stamina_regen_max: f32,
    max_spin_impulse: f32,
    curve_stamina_cost_mult: f32,
}

impl From<PlayerAttributes> for JsPlayerAttributes {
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

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct JsEntityObservation {
    x: f32,
    y: f32,
    vx: f32,
    vy: f32,
    radius: f32,
    omega: f32,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct JsPlayerObservation {
    id: u8,
    team: u8,
    x: f32,
    y: f32,
    vx: f32,
    vy: f32,
    radius: f32,
    is_kicking: bool,
    kick_cooldown: u8,
    kick_flash: u8,
    stamina: f32,
    max_stamina: f32,
    last_kick_power: u8,
    stamina_state: u8,
    attributes: JsPlayerAttributes,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct JsPitchInfo {
    width: f32,
    height: f32,
    outer_width: f32,
    outer_height: f32,
    goal_half_height: f32,
    goal_depth: f32,
    kickoff_radius: f32,
    goalpost_radius: f32,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct JsGameStateSnapshot {
    tick: u32,
    time_remaining_ticks: u32,
    phase: &'static str,
    scores: [u8; 2],
    stamina_kick_enabled: bool,
    stamina_enabled: bool,
    variable_kick_enabled: bool,
    curve_shots_enabled: bool,
    player_stats_enabled: bool,
    pitch: JsPitchInfo,
    ball: JsEntityObservation,
    players: Vec<JsPlayerObservation>,
}

fn default_sprint_accel_mult() -> f32 { StadiumConfig::classic().sprint_accel_mult }
fn default_sprint_drain_per_tick() -> f32 { StadiumConfig::classic().sprint_drain_per_tick }
fn default_move_stamina_delta() -> f32 { StadiumConfig::classic().move_stamina_delta_per_tick }
fn default_idle_regen_per_tick() -> f32 { StadiumConfig::classic().idle_regen_per_tick }
fn default_min_sprint_stamina() -> f32 { StadiumConfig::classic().min_sprint_stamina }
fn default_min_fatigue_accel() -> f32 { StadiumConfig::classic().min_fatigue_accel_mult }
fn default_min_fatigue_kick() -> f32 { StadiumConfig::classic().min_fatigue_kick_mult }
fn default_goal_stamina_recovery() -> f32 { StadiumConfig::classic().goal_stamina_recovery }
fn default_kick_power_mults() -> [f32; 4] { StadiumConfig::classic().kick_power_mults }
fn default_kick_stamina_costs() -> [f32; 4] { StadiumConfig::classic().kick_stamina_costs }
fn default_magnus_coef() -> f32 { StadiumConfig::classic().magnus_coef }
fn default_spin_damping() -> f32 { StadiumConfig::classic().spin_damping }
fn default_kick_spin_carryover() -> f32 { StadiumConfig::classic().kick_spin_carryover }
fn default_wall_spin_retention() -> f32 { StadiumConfig::classic().wall_spin_retention }
fn default_wall_english_coef() -> f32 { StadiumConfig::classic().wall_english_coef }
fn default_max_curve_stamina_cost() -> f32 { StadiumConfig::classic().max_curve_stamina_cost }
fn default_base_max_spin_impulse() -> f32 { StadiumConfig::classic().base_max_spin_impulse }
fn default_fog_of_stats() -> bool { true }

#[derive(Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct JsPhysicsConfig {
    pub pitch_half_width: f32,
    pub pitch_half_height: f32,
    pub outer_half_width: f32,
    pub outer_half_height: f32,
    pub goal_half_height: f32,
    pub goal_depth: f32,
    pub kickoff_radius: f32,
    pub goalpost_radius: f32,
    pub player_radius: f32,
    pub player_inv_mass: f32,
    pub player_damping: f32,
    pub player_b_coef: f32,
    pub player_accel: f32,
    pub kicking_accel: f32,
    pub kicking_damping: f32,
    pub kick_strength: f32,
    pub kick_margin: f32,
    pub kick_cooldown_ticks: u8,
    pub ball_radius: f32,
    pub ball_inv_mass: f32,
    pub ball_damping: f32,
    pub ball_b_coef: f32,
    pub collision_iterations: u8,
    pub goal_reset_ticks: u16,
    pub match_duration_ticks: u32,
    pub score_limit: u8,
    #[serde(default)]
    pub kickoff_jitter: f32,
    #[serde(default)]
    pub stamina_kick_enabled: bool,
    #[serde(default)]
    pub stamina_enabled: bool,
    #[serde(default)]
    pub variable_kick_enabled: bool,
    #[serde(default = "default_sprint_accel_mult")]
    pub sprint_accel_mult: f32,
    #[serde(default = "default_sprint_drain_per_tick")]
    pub sprint_drain_per_tick: f32,
    #[serde(default = "default_move_stamina_delta")]
    pub move_stamina_delta_per_tick: f32,
    #[serde(default = "default_idle_regen_per_tick")]
    pub idle_regen_per_tick: f32,
    #[serde(default = "default_min_sprint_stamina")]
    pub min_sprint_stamina: f32,
    #[serde(default = "default_min_fatigue_accel")]
    pub min_fatigue_accel_mult: f32,
    #[serde(default = "default_min_fatigue_kick")]
    pub min_fatigue_kick_mult: f32,
    #[serde(default = "default_goal_stamina_recovery")]
    pub goal_stamina_recovery: f32,
    #[serde(default = "default_kick_power_mults")]
    pub kick_power_mults: [f32; 4],
    #[serde(default = "default_kick_stamina_costs")]
    pub kick_stamina_costs: [f32; 4],
    #[serde(default)]
    pub curve_shots_enabled: bool,
    #[serde(default = "default_magnus_coef")]
    pub magnus_coef: f32,
    #[serde(default = "default_spin_damping")]
    pub spin_damping: f32,
    #[serde(default = "default_kick_spin_carryover")]
    pub kick_spin_carryover: f32,
    #[serde(default = "default_wall_spin_retention")]
    pub wall_spin_retention: f32,
    #[serde(default = "default_wall_english_coef")]
    pub wall_english_coef: f32,
    #[serde(default = "default_max_curve_stamina_cost")]
    pub max_curve_stamina_cost: f32,
    #[serde(default = "default_base_max_spin_impulse")]
    pub base_max_spin_impulse: f32,
    #[serde(default)]
    pub player_stats_enabled: bool,
    #[serde(default = "default_fog_of_stats")]
    pub fog_of_stats: bool,
    #[serde(default)]
    pub soccer_rules_enabled: bool,
    #[serde(default = "default_goal_box_depth")]
    pub goal_box_depth: f32,
    #[serde(default = "default_goal_box_half_height")]
    pub goal_box_half_height: f32,
    #[serde(default = "default_set_piece_barrier_radius")]
    pub set_piece_barrier_radius: f32,
}

fn default_goal_box_depth() -> f32 {
    StadiumConfig::classic().goal_box_depth
}

fn default_goal_box_half_height() -> f32 {
    StadiumConfig::classic().goal_box_half_height
}

fn default_set_piece_barrier_radius() -> f32 {
    StadiumConfig::classic().set_piece_barrier_radius
}

impl From<StadiumConfig> for JsPhysicsConfig {
    fn from(c: StadiumConfig) -> Self {
        Self {
            pitch_half_width: c.pitch_half_width,
            pitch_half_height: c.pitch_half_height,
            outer_half_width: c.outer_half_width,
            outer_half_height: c.outer_half_height,
            goal_half_height: c.goal_half_height,
            goal_depth: c.goal_depth,
            kickoff_radius: c.kickoff_radius,
            goalpost_radius: c.goalpost_radius,
            player_radius: c.player_radius,
            player_inv_mass: c.player_inv_mass,
            player_damping: c.player_damping,
            player_b_coef: c.player_b_coef,
            player_accel: c.player_accel,
            kicking_accel: c.kicking_accel,
            kicking_damping: c.kicking_damping,
            kick_strength: c.kick_strength,
            kick_margin: c.kick_margin,
            kick_cooldown_ticks: c.kick_cooldown_ticks,
            ball_radius: c.ball_radius,
            ball_inv_mass: c.ball_inv_mass,
            ball_damping: c.ball_damping,
            ball_b_coef: c.ball_b_coef,
            collision_iterations: c.collision_iterations,
            goal_reset_ticks: c.goal_reset_ticks,
            match_duration_ticks: c.match_duration_ticks,
            score_limit: c.score_limit,
            kickoff_jitter: c.kickoff_jitter,
            stamina_kick_enabled: c.stamina_kick_enabled,
            stamina_enabled: c.stamina_enabled,
            variable_kick_enabled: c.variable_kick_enabled,
            sprint_accel_mult: c.sprint_accel_mult,
            sprint_drain_per_tick: c.sprint_drain_per_tick,
            move_stamina_delta_per_tick: c.move_stamina_delta_per_tick,
            idle_regen_per_tick: c.idle_regen_per_tick,
            min_sprint_stamina: c.min_sprint_stamina,
            min_fatigue_accel_mult: c.min_fatigue_accel_mult,
            min_fatigue_kick_mult: c.min_fatigue_kick_mult,
            goal_stamina_recovery: c.goal_stamina_recovery,
            kick_power_mults: c.kick_power_mults,
            kick_stamina_costs: c.kick_stamina_costs,
            curve_shots_enabled: c.curve_shots_enabled,
            magnus_coef: c.magnus_coef,
            spin_damping: c.spin_damping,
            kick_spin_carryover: c.kick_spin_carryover,
            wall_spin_retention: c.wall_spin_retention,
            wall_english_coef: c.wall_english_coef,
            max_curve_stamina_cost: c.max_curve_stamina_cost,
            base_max_spin_impulse: c.base_max_spin_impulse,
            player_stats_enabled: c.player_stats_enabled,
            fog_of_stats: c.fog_of_stats,
            soccer_rules_enabled: c.soccer_rules_enabled,
            goal_box_depth: c.goal_box_depth,
            goal_box_half_height: c.goal_box_half_height,
            set_piece_barrier_radius: c.set_piece_barrier_radius,
        }
    }
}

impl JsPhysicsConfig {
    fn try_into_stadium_config(self) -> Result<StadiumConfig, &'static str> {
        let floats = [
            self.pitch_half_width,
            self.pitch_half_height,
            self.outer_half_width,
            self.outer_half_height,
            self.goal_half_height,
            self.goal_depth,
            self.kickoff_radius,
            self.goalpost_radius,
            self.player_radius,
            self.player_inv_mass,
            self.player_damping,
            self.player_b_coef,
            self.player_accel,
            self.kicking_accel,
            self.kicking_damping,
            self.kick_strength,
            self.kick_margin,
            self.ball_radius,
            self.ball_inv_mass,
            self.ball_damping,
            self.ball_b_coef,
            self.kickoff_jitter,
            self.sprint_accel_mult,
            self.sprint_drain_per_tick,
            self.move_stamina_delta_per_tick,
            self.idle_regen_per_tick,
            self.min_sprint_stamina,
            self.min_fatigue_accel_mult,
            self.min_fatigue_kick_mult,
            self.goal_stamina_recovery,
            self.kick_power_mults[0],
            self.kick_power_mults[1],
            self.kick_power_mults[2],
            self.kick_power_mults[3],
            self.kick_stamina_costs[0],
            self.kick_stamina_costs[1],
            self.kick_stamina_costs[2],
            self.kick_stamina_costs[3],
            self.magnus_coef,
            self.spin_damping,
            self.kick_spin_carryover,
            self.wall_spin_retention,
            self.wall_english_coef,
            self.max_curve_stamina_cost,
            self.base_max_spin_impulse,
        ];
        if !floats.iter().all(|v| v.is_finite()) {
            return Err("physics config contains non-finite float");
        }
        if self.pitch_half_width <= 50.0
            || self.pitch_half_height <= 50.0
            || self.outer_half_width < self.pitch_half_width + self.goal_depth
            || self.outer_half_height < self.pitch_half_height
            || self.goal_half_height <= 10.0
            || self.goal_half_height >= self.pitch_half_height
            || self.goal_depth <= 5.0
            || self.kickoff_radius <= 10.0
            || self.kickoff_radius >= self.pitch_half_height
            || self.kickoff_radius >= self.pitch_half_width
            || self.goalpost_radius < 1.0
            || self.player_radius <= 1.0
            || self.ball_radius <= 1.0
            || self.player_inv_mass <= 0.0
            || self.ball_inv_mass <= 0.0
            || !(0.0..=1.0).contains(&self.player_damping)
            || !(0.0..=1.0).contains(&self.kicking_damping)
            || !(0.0..=1.0).contains(&self.ball_damping)
            || !(0.0..=2.0).contains(&self.player_b_coef)
            || !(0.0..=2.0).contains(&self.ball_b_coef)
            || self.player_accel < 0.0
            || self.kicking_accel < 0.0
            || self.kick_strength < 0.0
            || self.kick_margin < 0.0
            || !(0.0..=40.0).contains(&self.kickoff_jitter)
            || !(1.0..=3.0).contains(&self.sprint_accel_mult)
            || !(0.0..=0.2).contains(&self.sprint_drain_per_tick)
            || !(-0.1..=0.1).contains(&self.move_stamina_delta_per_tick)
            || !(0.0..=0.2).contains(&self.idle_regen_per_tick)
            || !(0.0..=1.0).contains(&self.min_sprint_stamina)
            || !(0.1..=1.0).contains(&self.min_fatigue_accel_mult)
            || !(0.1..=1.0).contains(&self.min_fatigue_kick_mult)
            || !(0.0..=1.0).contains(&self.goal_stamina_recovery)
            || !self.kick_power_mults.iter().all(|v| (0.05..=3.0).contains(v))
            || !self.kick_stamina_costs.iter().all(|v| (0.0..=1.0).contains(v))
            || !(0.0..=0.2).contains(&self.magnus_coef)
            || !(0.5..=1.0).contains(&self.spin_damping)
            || !(0.0..=1.0).contains(&self.kick_spin_carryover)
            || !(0.0..=1.0).contains(&self.wall_spin_retention)
            || !(0.0..=0.5).contains(&self.wall_english_coef)
            || !(0.0..=1.0).contains(&self.max_curve_stamina_cost)
            || !(0.0..=2.0).contains(&self.base_max_spin_impulse)
        {
            return Err("physics config contains out-of-range values");
        }

        let mut cfg = StadiumConfig {
            pitch_half_width: self.pitch_half_width,
            pitch_half_height: self.pitch_half_height,
            outer_half_width: self.outer_half_width,
            outer_half_height: self.outer_half_height,
            goal_half_height: self.goal_half_height,
            goal_depth: self.goal_depth,
            kickoff_radius: self.kickoff_radius,
            goalpost_radius: self.goalpost_radius,
            player_radius: self.player_radius,
            player_inv_mass: self.player_inv_mass,
            player_damping: self.player_damping,
            player_b_coef: self.player_b_coef,
            player_accel: self.player_accel,
            kicking_accel: self.kicking_accel,
            kicking_damping: self.kicking_damping,
            kick_strength: self.kick_strength,
            kick_margin: self.kick_margin,
            kick_cooldown_ticks: self.kick_cooldown_ticks,
            ball_radius: self.ball_radius,
            ball_inv_mass: self.ball_inv_mass,
            ball_damping: self.ball_damping,
            ball_b_coef: self.ball_b_coef,
            collision_iterations: self.collision_iterations.clamp(1, 8),
            goal_reset_ticks: self.goal_reset_ticks,
            match_duration_ticks: self.match_duration_ticks,
            score_limit: self.score_limit,
            kickoff_jitter: self.kickoff_jitter,
            stamina_kick_enabled: self.stamina_kick_enabled,
            stamina_enabled: self.stamina_enabled,
            variable_kick_enabled: self.variable_kick_enabled,
            sprint_accel_mult: self.sprint_accel_mult,
            sprint_drain_per_tick: self.sprint_drain_per_tick,
            move_stamina_delta_per_tick: self.move_stamina_delta_per_tick,
            idle_regen_per_tick: self.idle_regen_per_tick,
            min_sprint_stamina: self.min_sprint_stamina,
            min_fatigue_accel_mult: self.min_fatigue_accel_mult,
            min_fatigue_kick_mult: self.min_fatigue_kick_mult,
            goal_stamina_recovery: self.goal_stamina_recovery,
            kick_power_mults: self.kick_power_mults,
            kick_stamina_costs: self.kick_stamina_costs,
            curve_shots_enabled: self.curve_shots_enabled,
            magnus_coef: self.magnus_coef,
            spin_damping: self.spin_damping,
            kick_spin_carryover: self.kick_spin_carryover,
            wall_spin_retention: self.wall_spin_retention,
            wall_english_coef: self.wall_english_coef,
            max_curve_stamina_cost: self.max_curve_stamina_cost,
            base_max_spin_impulse: self.base_max_spin_impulse,
            player_stats_enabled: self.player_stats_enabled,
            fog_of_stats: self.fog_of_stats,
            soccer_rules_enabled: self.soccer_rules_enabled,
            goal_box_depth: self.goal_box_depth,
            goal_box_half_height: self.goal_box_half_height,
            set_piece_barrier_radius: self.set_piece_barrier_radius,
        };
        cfg.sync_feature_flags();
        Ok(cfg)
    }
}

fn phase_str(phase: GamePhase) -> &'static str {
    match phase {
        GamePhase::KickoffRed => "KICKOFF_RED",
        GamePhase::KickoffBlue => "KICKOFF_BLUE",
        GamePhase::Playing => "PLAYING",
        GamePhase::GoalScored => "GOAL_SCORED",
        GamePhase::Finished => "FINISHED",
        GamePhase::SetPieceRed => "SET_PIECE_RED",
        GamePhase::SetPieceBlue => "SET_PIECE_BLUE",
    }
}

#[wasm_bindgen]
pub struct WasmGameEngine {
    state: GameState,
}

#[wasm_bindgen]
impl WasmGameEngine {
    /// Creates a new deterministic HaxBall match (`preset`: `"classic"` or `"big"`).
    #[wasm_bindgen(constructor)]
    pub fn new(seed: u64, team_size: usize, preset: &str) -> Self {
        let cfg = StadiumConfig::from_preset(preset);
        Self {
            state: GameState::with_config(seed, team_size, cfg),
        }
    }

    /// Resets the match to tick 0 with the given seed, team size, and stadium preset.
    pub fn reset(&mut self, seed: u64, team_size: usize, preset: &str) {
        let cfg = StadiumConfig::from_preset(preset);
        self.state = GameState::with_config(seed, team_size, cfg);
    }

    /// Re-initializes tick 0 kickoff positions using the current `StadiumConfig` (e.g. after setting `kickoff_jitter`).
    pub fn reset_kickoff(&mut self) {
        let prev_weights = self.state.player_stat_weights;
        self.state =
            GameState::with_config(self.state.seed, self.state.team_size, self.state.config);
        if self.state.config.player_stats_enabled {
            let active = self.state.active_players;
            self.state.set_player_stat_weights(&prev_weights[..active]);
        }
    }

    /// Sets per-player zero-sum stat weights (`StatWeights[]`, length `active_players`).
    pub fn set_player_stat_weights(&mut self, weights_js: JsValue) -> Result<(), JsValue> {
        let parsed: Vec<JsStatWeights> = serde_wasm_bindgen::from_value(weights_js)
            .map_err(|e| JsValue::from_str(&format!("invalid stat weights: {e}")))?;
        let core_weights: Vec<StatWeights> = parsed.into_iter().map(Into::into).collect();
        self.state.set_player_stat_weights(&core_weights);
        Ok(())
    }

    /// Returns the number of active players (`2` for 1v1, `4` for 2v2).
    pub fn active_players(&self) -> usize {
        self.state.active_players
    }

    /// Advances the simulation by one 1/60s tick using a slice of 1-byte `PlayerInput` masks.
    pub fn step(&mut self, inputs: &[u8]) {
        let mut parsed = [PlayerInput::default(); MAX_PLAYERS];
        let count = inputs.len().min(MAX_PLAYERS);
        for i in 0..count {
            parsed[i] = PlayerInput::new(inputs[i]);
        }
        self.state.step(&parsed[..self.state.active_players]);
    }

    /// Advances the simulation by one 1/60s tick using 1-byte masks + signed `-100..=100` curve requests.
    pub fn step_with_curves(&mut self, inputs: &[u8], curves: &[i8]) {
        let mut parsed = [PlayerInput::default(); MAX_PLAYERS];
        let count = inputs.len().min(MAX_PLAYERS);
        for i in 0..count {
            let curve = curves.get(i).copied().unwrap_or(0);
            parsed[i] = PlayerInput::with_curve(inputs[i], curve);
        }
        self.state.step(&parsed[..self.state.active_players]);
    }

    /// Advances the simulation by `ticks` ticks from a flat input buffer of length `>= ticks * active_players`.
    pub fn step_many(&mut self, flat_inputs: &[u8], ticks: u32) -> Result<(), JsValue> {
        let stride = self.state.active_players;
        let required = (ticks as usize)
            .checked_mul(stride)
            .ok_or_else(|| JsValue::from_str("tick count overflow"))?;
        if flat_inputs.len() < required {
            return Err(JsValue::from_str(
                "flat_inputs buffer shorter than ticks * active_players",
            ));
        }

        let mut parsed = [PlayerInput::default(); MAX_PLAYERS];
        for t in 0..(ticks as usize) {
            let base = t * stride;
            for i in 0..stride {
                parsed[i] = PlayerInput::new(flat_inputs[base + i]);
            }
            self.state.step(&parsed[..stride]);
        }
        Ok(())
    }

    /// Advances the simulation by `ticks` ticks from parallel flat input and signed curve buffers.
    pub fn step_many_with_curves(
        &mut self,
        flat_inputs: &[u8],
        flat_curves: &[i8],
        ticks: u32,
    ) -> Result<(), JsValue> {
        let stride = self.state.active_players;
        let required = (ticks as usize)
            .checked_mul(stride)
            .ok_or_else(|| JsValue::from_str("tick count overflow"))?;
        if flat_inputs.len() < required || flat_curves.len() < required {
            return Err(JsValue::from_str(
                "flat input/curve buffer shorter than ticks * active_players",
            ));
        }

        let mut parsed = [PlayerInput::default(); MAX_PLAYERS];
        for t in 0..(ticks as usize) {
            let base = t * stride;
            for i in 0..stride {
                parsed[i] = PlayerInput::with_curve(flat_inputs[base + i], flat_curves[base + i]);
            }
            self.state.step(&parsed[..stride]);
        }
        Ok(())
    }

    /// Returns a read-only `GameStateSnapshot` JS object for bots and renderers.
    pub fn get_snapshot(&self) -> Result<JsValue, JsValue> {
        let obs = self.state.observe();
        let players = obs.players[..obs.active_players]
            .iter()
            .map(|p| JsPlayerObservation {
                id: p.id,
                team: match p.team {
                    Team::Red => 0,
                    Team::Blue => 1,
                },
                x: p.x,
                y: p.y,
                vx: p.vx,
                vy: p.vy,
                radius: p.radius,
                is_kicking: p.is_kicking,
                kick_cooldown: p.kick_cooldown,
                kick_flash: p.kick_flash,
                stamina: p.stamina,
                max_stamina: p.max_stamina,
                last_kick_power: p.last_kick_power,
                stamina_state: p.stamina_state,
                attributes: JsPlayerAttributes::from(p.attributes),
            })
            .collect();

        let snap = JsGameStateSnapshot {
            tick: obs.tick,
            time_remaining_ticks: obs.time_remaining_ticks,
            phase: phase_str(obs.phase),
            scores: obs.scores,
            stamina_kick_enabled: self.state.config.stamina_kick_enabled,
            stamina_enabled: self.state.config.stamina_enabled,
            variable_kick_enabled: self.state.config.variable_kick_enabled,
            curve_shots_enabled: self.state.config.curve_shots_enabled,
            player_stats_enabled: self.state.config.player_stats_enabled,
            pitch: JsPitchInfo {
                width: obs.pitch_half_width * 2.0,
                height: obs.pitch_half_height * 2.0,
                outer_width: obs.outer_half_width * 2.0,
                outer_height: obs.outer_half_height * 2.0,
                goal_half_height: obs.goal_half_height,
                goal_depth: obs.goal_depth,
                kickoff_radius: obs.kickoff_radius,
                goalpost_radius: self.state.config.goalpost_radius,
            },
            ball: JsEntityObservation {
                x: obs.ball.x,
                y: obs.ball.y,
                vx: obs.ball.vx,
                vy: obs.ball.vy,
                radius: obs.ball.radius,
                omega: obs.ball.omega,
            },
            players,
        };

        serde_wasm_bindgen::to_value(&snap)
            .map_err(|e| JsValue::from_str(&format!("snapshot serialization failed: {e}")))
    }

    /// Returns the current `StadiumConfig` as a JS object.
    pub fn get_physics_config(&self) -> Result<JsValue, JsValue> {
        let cfg = JsPhysicsConfig::from(self.state.config);
        serde_wasm_bindgen::to_value(&cfg)
            .map_err(|e| JsValue::from_str(&format!("config serialization failed: {e}")))
    }

    /// Live-updates the stadium physics configuration without resetting scores.
    pub fn update_physics_config(&mut self, config: JsValue) -> Result<(), JsValue> {
        let js_cfg: JsPhysicsConfig = serde_wasm_bindgen::from_value(config)
            .map_err(|e| JsValue::from_str(&format!("invalid physics config: {e}")))?;
        let stadium_cfg = js_cfg
            .try_into_stadium_config()
            .map_err(JsValue::from_str)?;
        self.state.apply_config(stadium_cfg);
        Ok(())
    }

    /// Serializes dynamic simulation state to a compact byte array for keyframes/scrubbing.
    pub fn save_state(&self) -> Vec<u8> {
        self.state.to_bytes()
    }

    /// Restores dynamic simulation state from a byte array produced by `save_state()`.
    pub fn load_state(&mut self, bytes: &[u8]) -> Result<(), JsValue> {
        self.state.load_bytes(bytes).map_err(JsValue::from_str)
    }

    /// Returns the 64-bit deterministic state hash formatted as a 16-char lowercase hex string.
    pub fn state_hash_hex(&self) -> String {
        format!("{:016x}", self.state.state_hash())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn physics_config_roundtrip_classic_and_big() {
        for preset in [
            StadiumConfig::classic(),
            StadiumConfig::big(),
            StadiumConfig::huge(),
        ] {
            let js_cfg = JsPhysicsConfig::from(preset);
            let parsed = js_cfg.try_into_stadium_config().unwrap();
            assert_eq!(parsed, preset);
        }
    }

    #[test]
    fn physics_config_rejects_invalid_values() {
        // NaN rejection
        let mut nan_cfg = JsPhysicsConfig::from(StadiumConfig::classic());
        nan_cfg.ball_damping = f32::NAN;
        assert!(nan_cfg.try_into_stadium_config().is_err());

        // outer_half_width cutting off goal net
        let mut cut_net = JsPhysicsConfig::from(StadiumConfig::classic());
        cut_net.outer_half_width = cut_net.pitch_half_width + cut_net.goal_depth - 1.0;
        assert!(cut_net.try_into_stadium_config().is_err());

        // kickoff_radius exceeding pitch height
        let mut huge_ko = JsPhysicsConfig::from(StadiumConfig::classic());
        huge_ko.kickoff_radius = huge_ko.pitch_half_height;
        assert!(huge_ko.try_into_stadium_config().is_err());

        // restitution upper bound
        let mut extreme_bounce = JsPhysicsConfig::from(StadiumConfig::classic());
        extreme_bounce.ball_b_coef = 2.5;
        assert!(extreme_bounce.try_into_stadium_config().is_err());

        // collision_iterations clamping
        let mut clamp_iter = JsPhysicsConfig::from(StadiumConfig::classic());
        clamp_iter.collision_iterations = 99;
        let parsed = clamp_iter.try_into_stadium_config().unwrap();
        assert_eq!(parsed.collision_iterations, 8);
    }

    #[test]
    fn wasm_engine_native_methods_work_and_are_deterministic() {
        let mut a = WasmGameEngine::new(99, 1, "classic");
        let mut b = WasmGameEngine::new(99, 1, "classic");
        assert_eq!(a.active_players(), 2);
        assert_eq!(phase_str(GamePhase::KickoffRed), "KICKOFF_RED");

        for _ in 0..30 {
            a.step(&[PlayerInput::RIGHT, PlayerInput::LEFT]);
            b.step(&[PlayerInput::RIGHT, PlayerInput::LEFT]);
        }
        assert_eq!(a.state_hash_hex(), b.state_hash_hex());
        assert_eq!(a.state_hash_hex().len(), 16);

        let snap = a.save_state();
        assert!(!snap.is_empty());

        a.reset(99, 2, "big");
        assert_eq!(a.active_players(), 4);
    }
}
