//! Deterministic 60Hz `GameState`, 6-stage `step()` pipeline, observations, and binary snapshots.

use crate::math::{deterministic_signed_unit, Vec2};
use crate::physics::{
    resolve_disc_disc, resolve_disc_disc_with_spin, resolve_disc_plane,
    resolve_disc_plane_with_spin, resolve_disc_segment, resolve_disc_segment_with_spin,
};
use crate::stadium::{StadiumConfig, StadiumGeometry};
use crate::types::{
    collision_flags, Disk, EntityObservation, GamePhase, ObservationSnapshot, PlayerAttributes,
    PlayerInput, PlayerObservation, SetPieceKind, StatWeights, Team, MAX_PLAYERS,
};

const KICK_FLASH_TICKS: u8 = 8;
const SNAPSHOT_MAGIC: [u8; 4] = *b"HXB1";
const SNAPSHOT_MAGIC_V2: [u8; 4] = *b"HXB2";
const SNAPSHOT_MAGIC_V3: [u8; 4] = *b"HXB3";
const SNAPSHOT_HEADER_BYTES: usize = 40;
const SNAPSHOT_V3_HEADER_BYTES: usize = 44;
const SNAPSHOT_PLAYER_BYTES: usize = 21;
const SNAPSHOT_V2_PLAYER_BYTES: usize = 27;
const SNAPSHOT_V3_PLAYER_BYTES: usize = 28;
const LEGACY_SNAPSHOT_SLOTS_4: usize = 4;
const LEGACY_SNAPSHOT_SLOTS_6: usize = 6;
const LEGACY_SNAPSHOT_SLOTS_12: usize = 12;

/// Complete deterministic match state.
#[derive(Clone, Debug, PartialEq)]
pub struct GameState {
    pub seed: u64,
    pub config: StadiumConfig,
    pub geometry: StadiumGeometry,
    pub team_size: usize,
    pub active_players: usize,
    pub tick: u32,
    pub phase: GamePhase,
    pub scores: [u8; 2],
    pub ball: Disk,
    pub players: [Disk; MAX_PLAYERS],
    pub kick_cooldowns: [u8; MAX_PLAYERS],
    pub prev_kick_pressed: [bool; MAX_PLAYERS],
    pub kick_armed: [bool; MAX_PLAYERS],
    pub is_kicking: [bool; MAX_PLAYERS],
    pub kick_flash: [u8; MAX_PLAYERS],
    pub stamina: [f32; MAX_PLAYERS],
    pub kick_power_armed: [u8; MAX_PLAYERS],
    pub kick_curve_armed: [i8; MAX_PLAYERS],
    pub last_kick_power: [u8; MAX_PLAYERS],
    pub stamina_state: [u8; MAX_PLAYERS],
    pub player_stat_weights: [StatWeights; MAX_PLAYERS],
    pub player_attributes: [PlayerAttributes; MAX_PLAYERS],
    pub goal_reset_timer: u16,
    pub next_kickoff_team: Team,
    pub last_touch_team: Option<Team>,
    pub last_touch_player: Option<usize>,
    pub prev_ball_pos: Vec2,
    pub set_piece_kind: SetPieceKind,
    pub set_piece_team: Team,
    pub set_piece_spot: Vec2,
    pub set_piece_kicker_slot: Option<usize>,
    pub set_piece_taker: Option<usize>,
    pub set_piece_taker_separated: bool,
    pub set_piece_taker_contact_ticks: u8,
    pub offside_flagged: [bool; MAX_PLAYERS],
    pub last_kick_was_no_offside_restart: bool,
    pub offside_count: [u32; 2],
    pub throw_in_count: [u32; 2],
    pub corner_count: [u32; 2],
    pub goal_kick_count: [u32; 2],
}

impl GameState {
    /// Creates a new match using the classic stadium preset.
    /// `team_size` is clamped to `1..=6` (1v1 through 6v6).
    pub fn new(seed: u64, team_size: usize) -> Self {
        Self::with_config(seed, team_size, StadiumConfig::classic())
    }

    /// Creates a new match with an explicit `StadiumConfig`.
    pub fn with_config(seed: u64, team_size: usize, mut config: StadiumConfig) -> Self {
        config.sync_feature_flags();
        let clamped_team_size = team_size.clamp(1, MAX_PLAYERS / 2);
        let active_players = clamped_team_size * 2;
        let geometry = StadiumGeometry::from_config(&config);

        let mut state = Self {
            seed,
            config,
            geometry,
            team_size: clamped_team_size,
            active_players,
            tick: 0,
            phase: GamePhase::KickoffRed,
            scores: [0, 0],
            ball: Self::make_ball(&config),
            players: [Disk::default(); MAX_PLAYERS],
            kick_cooldowns: [0; MAX_PLAYERS],
            prev_kick_pressed: [false; MAX_PLAYERS],
            kick_armed: [false; MAX_PLAYERS],
            is_kicking: [false; MAX_PLAYERS],
            kick_flash: [0; MAX_PLAYERS],
            stamina: [1.0; MAX_PLAYERS],
            kick_power_armed: [0; MAX_PLAYERS],
            kick_curve_armed: [0; MAX_PLAYERS],
            last_kick_power: [0; MAX_PLAYERS],
            stamina_state: [0; MAX_PLAYERS],
            player_stat_weights: [StatWeights::default(); MAX_PLAYERS],
            player_attributes: [PlayerAttributes::default(); MAX_PLAYERS],
            goal_reset_timer: 0,
            next_kickoff_team: Team::Red,
            last_touch_team: None,
            last_touch_player: None,
            prev_ball_pos: Vec2::ZERO,
            set_piece_kind: SetPieceKind::None,
            set_piece_team: Team::Red,
            set_piece_spot: Vec2::ZERO,
            set_piece_kicker_slot: None,
            set_piece_taker: None,
            set_piece_taker_separated: false,
            set_piece_taker_contact_ticks: 0,
            offside_flagged: [false; MAX_PLAYERS],
            last_kick_was_no_offside_restart: false,
            offside_count: [0, 0],
            throw_in_count: [0, 0],
            corner_count: [0, 0],
            goal_kick_count: [0, 0],
        };

        state.reset_positions_for_kickoff(Team::Red);
        state
    }

    /// Updates physics configuration live (e.g. from the Playground tuning UI),
    /// rebuilding static geometry and syncing active disc properties without resetting scores.
    pub fn apply_config(&mut self, mut config: StadiumConfig) {
        config.sync_feature_flags();
        self.config = config;
        self.geometry = StadiumGeometry::from_config(&config);

        self.ball.radius = config.ball_radius;
        self.ball.inv_mass = config.ball_inv_mass;
        self.ball.damping = config.ball_damping;
        self.ball.b_coef = config.ball_b_coef;
        if !config.curve_shots_enabled {
            self.ball.omega = 0.0;
            self.kick_curve_armed = [0; MAX_PLAYERS];
        }

        for i in 0..self.active_players {
            self.players[i].radius = config.player_radius;
            self.players[i].inv_mass = config.player_inv_mass;
            self.players[i].damping = config.player_damping;
            self.players[i].b_coef = config.player_b_coef;
        }
        if !config.player_stats_enabled {
            self.player_stat_weights = [StatWeights::default(); MAX_PLAYERS];
            self.player_attributes = [PlayerAttributes::default(); MAX_PLAYERS];
        } else {
            let features = config.active_stat_features();
            for i in 0..self.active_players {
                let w = self.player_stat_weights[i].normalized_for_features(features);
                self.player_stat_weights[i] = w;
                self.player_attributes[i] = w.to_validated_attributes_for_features(features);
            }
        }
        if !config.variable_kick_enabled {
            self.kick_power_armed = [0; MAX_PLAYERS];
            self.last_kick_power = [0; MAX_PLAYERS];
        }
        if !config.stamina_enabled {
            self.stamina = [1.0; MAX_PLAYERS];
            self.stamina_state = [0; MAX_PLAYERS];
        } else {
            for i in 0..self.active_players {
                let cap = if config.player_stats_enabled {
                    self.player_attributes[i].max_stamina
                } else {
                    1.0
                };
                self.stamina[i] = self.stamina[i].clamp(0.0, cap);
            }
        }
    }

    /// Configures per-player zero-sum stat weights for active players (`0..active_players`).
    /// Ignored when `config.player_stats_enabled` is `false` (preserving legacy determinism).
    pub fn set_player_stat_weights(&mut self, weights: &[StatWeights]) {
        if !self.config.player_stats_enabled {
            return;
        }
        let features = self.config.active_stat_features();
        for i in 0..self.active_players {
            let w = weights
                .get(i)
                .copied()
                .unwrap_or_default()
                .normalized_for_features(features);
            let attrs = w.to_validated_attributes_for_features(features);
            self.player_stat_weights[i] = w;
            self.player_attributes[i] = attrs;
            if self.config.stamina_enabled {
                if self.tick == 0 {
                    self.stamina[i] = attrs.max_stamina;
                } else {
                    self.stamina[i] = self.stamina[i].clamp(0.0, attrs.max_stamina);
                }
            }
        }
    }

    /// Configures zero-sum stat weights for one team's controlled players (`0..team_size`).
    /// Ignored when `config.player_stats_enabled` is `false`.
    pub fn set_team_stat_weights(&mut self, team: Team, weights: &[StatWeights]) {
        if !self.config.player_stats_enabled {
            return;
        }
        let features = self.config.active_stat_features();
        let start = if team == Team::Red { 0 } else { self.team_size };
        for slot in 0..self.team_size {
            let idx = start + slot;
            let w = weights
                .get(slot)
                .copied()
                .unwrap_or_default()
                .normalized_for_features(features);
            let attrs = w.to_validated_attributes_for_features(features);
            self.player_stat_weights[idx] = w;
            self.player_attributes[idx] = attrs;
            if self.config.stamina_enabled {
                if self.tick == 0 {
                    self.stamina[idx] = attrs.max_stamina;
                } else {
                    self.stamina[idx] = self.stamina[idx].clamp(0.0, attrs.max_stamina);
                }
            }
        }
    }

    /// Returns the team for player index `idx` (`0..team_size` = Red, `team_size..active_players` = Blue).
    #[inline]
    pub fn player_team(&self, idx: usize) -> Team {
        if idx < self.team_size {
            Team::Red
        } else {
            Team::Blue
        }
    }

    fn make_ball(cfg: &StadiumConfig) -> Disk {
        Disk {
            pos: Vec2::ZERO,
            vel: Vec2::ZERO,
            radius: cfg.ball_radius,
            inv_mass: cfg.ball_inv_mass,
            damping: cfg.ball_damping,
            b_coef: cfg.ball_b_coef,
            c_group: collision_flags::BALL,
            c_mask: collision_flags::ALL & !(collision_flags::RED_KO | collision_flags::BLUE_KO),
            omega: 0.0,
        }
    }

    fn player_collision_mask(phase: GamePhase) -> u32 {
        let base = collision_flags::ALL & !(collision_flags::RED_KO | collision_flags::BLUE_KO);
        match phase {
            GamePhase::KickoffRed => base | collision_flags::RED_KO,
            GamePhase::KickoffBlue => base | collision_flags::BLUE_KO,
            GamePhase::Playing
            | GamePhase::GoalScored
            | GamePhase::Finished
            | GamePhase::SetPieceRed
            | GamePhase::SetPieceBlue => base,
        }
    }

    fn sync_kickoff_masks(&mut self) {
        let mask = Self::player_collision_mask(self.phase);
        for i in 0..self.active_players {
            self.players[i].c_mask = mask;
        }
    }

    /// Resets ball and player positions for kickoff and activates the corresponding kickoff barrier.
    pub fn reset_positions_for_kickoff(&mut self, kickoff_team: Team) {
        self.phase = match kickoff_team {
            Team::Red => GamePhase::KickoffRed,
            Team::Blue => GamePhase::KickoffBlue,
        };
        self.ball = Self::make_ball(&self.config);
        self.prev_ball_pos = self.ball.pos;
        self.goal_reset_timer = 0;
        self.set_piece_kind = SetPieceKind::None;
        self.set_piece_kicker_slot = None;
        self.set_piece_taker = None;
        self.set_piece_taker_separated = false;
        self.set_piece_taker_contact_ticks = 0;
        self.offside_flagged = [false; MAX_PLAYERS];
        self.last_kick_was_no_offside_restart = false;
        self.last_touch_player = None;

        let spawn_x = (self.config.pitch_half_width * 0.45)
            .max(self.config.kickoff_radius + self.config.player_radius + 20.0);
        let keeper_x = (self.config.pitch_half_width * 0.68)
            .max(spawn_x + 30.0)
            .min(self.config.pitch_half_width - self.config.player_radius);
        let spread_y = if self.team_size >= 2 {
            self.config.pitch_half_height * 0.38
        } else {
            0.0
        };

        let mask = Self::player_collision_mask(self.phase);
        let jitter = self.config.kickoff_jitter.clamp(0.0, 40.0);
        let kickoff_salt =
            ((self.scores[0] as u64) << 48) | ((self.scores[1] as u64) << 40) | (self.tick as u64);

        if jitter > 0.0 {
            let ball_jy =
                deterministic_signed_unit(self.seed, kickoff_salt ^ 0xB411) * (jitter * 0.25);
            let max_ball_y = (self.config.kickoff_radius - self.config.ball_radius - 2.0).max(0.0);
            self.ball.pos.y = ball_jy.clamp(-max_ball_y, max_ball_y);
        }

        let min_x_abs = self.config.kickoff_radius + self.config.player_radius + 4.0;
        let max_x_abs = (self.config.pitch_half_width - self.config.player_radius).max(min_x_abs);
        let max_y_abs = (self.config.pitch_half_height - self.config.player_radius).max(0.0);

        for i in 0..self.active_players {
            let team = self.player_team(i);
            let slot = if team == Team::Red {
                i
            } else {
                i - self.team_size
            };
            let side = if team == Team::Red { -1.0_f32 } else { 1.0_f32 };
            let (mut x, mut y) = match self.team_size {
                1 => (side * spawn_x, 0.0),
                2 => (side * spawn_x, if slot == 0 { -spread_y } else { spread_y }),
                3 => match slot {
                    0 => (side * keeper_x, 0.0),
                    1 => (side * spawn_x, -spread_y),
                    _ => (side * spawn_x, spread_y),
                },
                4 => {
                    let mid_x = (self.config.pitch_half_width * 0.52).clamp(min_x_abs, max_x_abs);
                    let fwd_x = (self.config.pitch_half_width * 0.32).clamp(min_x_abs, max_x_abs);
                    match slot {
                        0 => (side * keeper_x, 0.0),
                        1 => (side * mid_x, -spread_y),
                        2 => (side * mid_x, spread_y),
                        _ => (side * fwd_x, 0.0),
                    }
                }
                5 => {
                    // 1-2-2 formation: GK, 2 defenders/mids, 2 forwards
                    let gk_x = (self.config.pitch_half_width * 0.78).clamp(min_x_abs, max_x_abs);
                    let def_x = (self.config.pitch_half_width * 0.52).clamp(min_x_abs, max_x_abs);
                    let fwd_x = (self.config.pitch_half_width * 0.30).clamp(min_x_abs, max_x_abs);
                    let wide_y = (self.config.pitch_half_height * 0.45).min(max_y_abs);
                    let narrow_y = (self.config.pitch_half_height * 0.30).min(max_y_abs);
                    match slot {
                        0 => (side * gk_x, 0.0),
                        1 => (side * def_x, -wide_y),
                        2 => (side * def_x, wide_y),
                        3 => (side * fwd_x, -narrow_y),
                        _ => (side * fwd_x, narrow_y),
                    }
                }
                6 => {
                    // 6v6: 1-2-2-1 formation
                    let gk_x = (self.config.pitch_half_width * 0.80).clamp(min_x_abs, max_x_abs);
                    let def_x = (self.config.pitch_half_width * 0.58).clamp(min_x_abs, max_x_abs);
                    let mid_x = (self.config.pitch_half_width * 0.38).clamp(min_x_abs, max_x_abs);
                    let fwd_x = (self.config.pitch_half_width * 0.24).clamp(min_x_abs, max_x_abs);
                    let wide_y = (self.config.pitch_half_height * 0.48).min(max_y_abs);
                    let mid_y = (self.config.pitch_half_height * 0.35).min(max_y_abs);
                    match slot {
                        0 => (side * gk_x, 0.0),
                        1 => (side * def_x, -wide_y),
                        2 => (side * def_x, wide_y),
                        3 => (side * mid_x, -mid_y),
                        4 => (side * mid_x, mid_y),
                        _ => (side * fwd_x, 0.0),
                    }
                }
                _ => {
                    // 7v7..=11v11 full soccer formation (GK + 4-3-3 layout for 11v11)
                    let gk_x = (self.config.pitch_half_width * 0.88).clamp(min_x_abs, max_x_abs);
                    let def_x = (self.config.pitch_half_width * 0.64).clamp(min_x_abs, max_x_abs);
                    let mid_x = (self.config.pitch_half_width * 0.38).clamp(min_x_abs, max_x_abs);
                    let fwd_x = (self.config.pitch_half_width * 0.18).clamp(min_x_abs, max_x_abs);
                    let ph = self.config.pitch_half_height;
                    let clamp_y = |frac: f32| (ph * frac).clamp(-max_y_abs, max_y_abs);
                    match slot {
                        0 => (side * gk_x, 0.0),
                        1 => (side * def_x, clamp_y(-0.62)),
                        2 => (side * def_x, clamp_y(-0.22)),
                        3 => (side * def_x, clamp_y(0.22)),
                        4 => (side * def_x, clamp_y(0.62)),
                        5 => (side * mid_x, clamp_y(-0.46)),
                        6 => (side * mid_x, 0.0),
                        7 => (side * mid_x, clamp_y(0.46)),
                        8 => (side * fwd_x, clamp_y(-0.50)),
                        9 => (side * fwd_x, 0.0),
                        _ => (side * fwd_x, clamp_y(0.50)),
                    }
                }
            };

            if jitter > 0.0 {
                let p_salt = kickoff_salt ^ ((i as u64 + 1) * 0x1000_0001);
                let jx = deterministic_signed_unit(self.seed, p_salt) * jitter;
                let jy = deterministic_signed_unit(self.seed, p_salt ^ 0x55AA_55AA) * jitter;
                let abs_x = (x.abs() + jx).clamp(min_x_abs, max_x_abs);
                x = side * abs_x;
                y = (y + jy).clamp(-max_y_abs, max_y_abs);
            }

            let c_group = if team == Team::Red {
                collision_flags::RED
            } else {
                collision_flags::BLUE
            };

            self.players[i] = Disk {
                pos: Vec2::new(x, y),
                vel: Vec2::ZERO,
                radius: self.config.player_radius,
                inv_mass: self.config.player_inv_mass,
                damping: self.config.player_damping,
                b_coef: self.config.player_b_coef,
                c_group,
                c_mask: mask,
                omega: 0.0,
            };
            self.kick_cooldowns[i] = 0;
            self.kick_armed[i] = false;
            self.is_kicking[i] = false;
            self.kick_flash[i] = 0;
            self.kick_power_armed[i] = 0;
            self.kick_curve_armed[i] = 0;
            self.last_kick_power[i] = 0;
            self.stamina_state[i] = 0;
            let max_stam = if self.config.player_stats_enabled && self.config.stamina_enabled {
                self.player_attributes[i].max_stamina
            } else {
                1.0
            };
            if self.tick == 0 || !self.config.stamina_enabled {
                self.stamina[i] = max_stam;
            } else {
                self.stamina[i] =
                    (self.stamina[i] + self.config.goal_stamina_recovery).clamp(0.0, max_stam);
            }
        }
    }

    /// Advances the simulation by exactly one 1/60s tick using the 6-stage deterministic pipeline.
    pub fn step(&mut self, inputs: &[PlayerInput]) {
        if self.phase == GamePhase::Finished {
            return;
        }

        self.tick = self.tick.saturating_add(1);

        // --- Stage 1: Input Acceleration & Kick Arming ---
        for i in 0..self.active_players {
            let input = inputs.get(i).copied().unwrap_or_default();

            if self.kick_cooldowns[i] > 0 {
                self.kick_cooldowns[i] -= 1;
            }
            if self.kick_flash[i] > 0 {
                self.kick_flash[i] -= 1;
            }

            let kick_pressed = input.has(PlayerInput::KICK);
            if kick_pressed && !self.prev_kick_pressed[i] {
                self.kick_armed[i] = true;
                if self.config.variable_kick_enabled {
                    self.kick_power_armed[i] = input.kick_power_tier();
                }
                if self.config.curve_shots_enabled {
                    self.kick_curve_armed[i] = input.kick_curve.clamp(-100, 100);
                }
            } else if !kick_pressed {
                self.kick_armed[i] = false;
            } else if self.kick_armed[i] {
                if self.config.variable_kick_enabled {
                    self.kick_power_armed[i] = input.kick_power_tier();
                }
                if self.config.curve_shots_enabled {
                    self.kick_curve_armed[i] = input.kick_curve.clamp(-100, 100);
                }
            }
            self.prev_kick_pressed[i] = kick_pressed;

            let kicking_now = self.kick_armed[i] && self.kick_cooldowns[i] == 0;
            self.is_kicking[i] = kicking_now;

            let dir = input.move_dir();
            let custom_stats = self.config.player_stats_enabled;
            let attrs = self.player_attributes[i];
            let base_accel = if custom_stats {
                if kicking_now {
                    if self.config.player_accel > 1e-6 {
                        self.config.kicking_accel * (attrs.cruise_accel / self.config.player_accel)
                    } else {
                        self.config.kicking_accel
                    }
                } else {
                    attrs.cruise_accel
                }
            } else if kicking_now {
                self.config.kicking_accel
            } else {
                self.config.player_accel
            };
            let accel = if self.config.stamina_enabled {
                let max_stam = if custom_stats { attrs.max_stamina } else { 1.0 };
                let idle_regen = if custom_stats {
                    attrs.stamina_regen_max
                } else {
                    self.config.idle_regen_per_tick
                };
                let is_moving = dir.x != 0.0 || dir.y != 0.0;
                let sprinting = is_moving
                    && !kicking_now
                    && input.is_sprinting()
                    && self.stamina[i] > self.config.min_sprint_stamina;
                let prev_stamina = self.stamina[i];
                if sprinting {
                    self.stamina[i] =
                        (self.stamina[i] - self.config.sprint_drain_per_tick).clamp(0.0, max_stam);
                    self.stamina_state[i] = 1;
                } else if is_moving {
                    self.stamina[i] = (self.stamina[i] + self.config.move_stamina_delta_per_tick)
                        .clamp(0.0, max_stam);
                    self.stamina_state[i] = if self.stamina[i] > prev_stamina + 1e-6 {
                        2
                    } else {
                        0
                    };
                } else if !kicking_now {
                    self.stamina[i] = (self.stamina[i] + idle_regen).clamp(0.0, max_stam);
                    self.stamina_state[i] = if self.stamina[i] > prev_stamina + 1e-6 {
                        3
                    } else {
                        0
                    };
                } else {
                    self.stamina_state[i] = 0;
                }
                let stamina_ratio = if custom_stats {
                    (self.stamina[i] / max_stam.max(1e-6)).clamp(0.0, 1.0)
                } else {
                    self.stamina[i]
                };
                let fatigue_mult = self.config.min_fatigue_accel_mult
                    + (1.0 - self.config.min_fatigue_accel_mult) * stamina_ratio;
                let sprint_mult = if sprinting {
                    if custom_stats {
                        attrs.sprint_mult
                    } else {
                        self.config.sprint_accel_mult
                    }
                } else {
                    1.0
                };
                base_accel * fatigue_mult * sprint_mult
            } else {
                base_accel
            };
            self.players[i].vel = self.players[i].vel + dir.scale(accel);
        }

        // --- Stage 2: Kick Detection & Impulse ---
        let in_set_piece = matches!(self.phase, GamePhase::SetPieceRed | GamePhase::SetPieceBlue);
        let mut ball_touched_by: Option<Team> = None;
        let mut ball_touched_player: Option<usize> = None;
        let mut ball_kicked_player: Option<usize> = None;
        let max_kick_dist =
            self.config.player_radius + self.config.ball_radius + self.config.kick_margin;
        let max_kick_dist_sq = max_kick_dist * max_kick_dist;

        for i in 0..self.active_players {
            if self.is_kicking[i] {
                if in_set_piece && !self.can_player_take_set_piece(i) {
                    continue;
                }
                let delta = self.ball.pos - self.players[i].pos;
                let dist_sq = delta.length_sq();
                if dist_sq <= max_kick_dist_sq {
                    let dir = if dist_sq > 1e-12 {
                        delta.scale(1.0 / dist_sq.sqrt())
                    } else {
                        Vec2::new(1.0, 0.0)
                    };
                    let custom_stats = self.config.player_stats_enabled;
                    let stamina_on = self.config.stamina_enabled;
                    let var_kick_on = self.config.variable_kick_enabled;
                    let max_stam = if custom_stats && stamina_on {
                        self.player_attributes[i].max_stamina
                    } else {
                        1.0
                    };
                    let tier = if var_kick_on {
                        (self.kick_power_armed[i] as usize).min(3)
                    } else {
                        0
                    };
                    let base_kick = if custom_stats && var_kick_on {
                        self.player_attributes[i].max_kick_strength
                    } else {
                        self.config.kick_strength
                    };
                    let impulse_mag = if stamina_on || var_kick_on {
                        let tier_mult = if var_kick_on {
                            self.config.kick_power_mults[tier]
                        } else {
                            1.0
                        };
                        let kick_fatigue = if stamina_on {
                            let stamina_ratio = if custom_stats {
                                (self.stamina[i] / max_stam.max(1e-6)).clamp(0.0, 1.0)
                            } else {
                                self.stamina[i]
                            };
                            self.config.min_fatigue_kick_mult
                                + (1.0 - self.config.min_fatigue_kick_mult) * stamina_ratio
                        } else {
                            1.0
                        };
                        let mag = base_kick * tier_mult * kick_fatigue * self.ball.inv_mass;
                        if stamina_on {
                            self.stamina[i] = (self.stamina[i]
                                - self.config.kick_stamina_costs[tier])
                                .clamp(0.0, max_stam);
                        }
                        if var_kick_on {
                            self.last_kick_power[i] = tier as u8;
                        }
                        mag
                    } else {
                        self.config.kick_strength * self.ball.inv_mass
                    };
                    self.ball.vel = self.ball.vel + dir.scale(impulse_mag);

                    // Curve spin resolution (priority second after linear kick stamina cost).
                    if self.config.curve_shots_enabled {
                        let c_req = (self.kick_curve_armed[i].clamp(-100, 100) as f32) / 100.0;
                        let req_mag = c_req.abs();
                        let max_spin = if custom_stats {
                            self.player_attributes[i].max_spin_impulse
                        } else {
                            self.config.base_max_spin_impulse
                        };
                        let actual_mag = if stamina_on && req_mag > 0.0 {
                            let cost_mult = if custom_stats {
                                self.player_attributes[i].curve_stamina_cost_mult
                            } else {
                                1.0
                            };
                            let eff_cost =
                                (self.config.max_curve_stamina_cost * cost_mult).max(0.0);
                            if eff_cost > 1e-6 {
                                let affordable = (self.stamina[i] / eff_cost).clamp(0.0, 1.0);
                                let mag = req_mag.min(affordable);
                                self.stamina[i] =
                                    (self.stamina[i] - mag * eff_cost).clamp(0.0, max_stam);
                                mag
                            } else {
                                req_mag
                            }
                        } else {
                            req_mag
                        };
                        let delta_omega = if c_req > 0.0 {
                            actual_mag * max_spin
                        } else if c_req < 0.0 {
                            -actual_mag * max_spin
                        } else {
                            0.0
                        };
                        self.ball.omega = (self.ball.omega * self.config.kick_spin_carryover
                            + delta_omega)
                            .clamp(-1.0, 1.0);
                    }

                    self.kick_cooldowns[i] = self.config.kick_cooldown_ticks;
                    self.kick_flash[i] = KICK_FLASH_TICKS;
                    self.kick_armed[i] = false;
                    self.is_kicking[i] = false;
                    ball_touched_by = Some(self.player_team(i));
                    ball_touched_player = Some(i);
                    ball_kicked_player = Some(i);
                }
            }
        }

        // --- Stage 3: Position Integration (with 2D Magnus lateral acceleration when enabled) ---
        self.prev_ball_pos = self.ball.pos;
        if in_set_piece && ball_touched_player.is_none() {
            // Keep ball pinned at set_piece_spot until legally kicked or touched
            self.ball.pos = self.set_piece_spot;
            self.ball.vel = Vec2::ZERO;
            self.ball.omega = 0.0;
        } else {
            if self.config.curve_shots_enabled && self.ball.omega != 0.0 {
                let v_perp = Vec2::new(-self.ball.vel.y, self.ball.vel.x);
                self.ball.vel =
                    self.ball.vel + v_perp.scale(self.config.magnus_coef * self.ball.omega);
            }
            self.ball.pos = self.ball.pos + self.ball.vel;
        }
        for i in 0..self.active_players {
            self.players[i].pos = self.players[i].pos + self.players[i].vel;
        }

        // --- Stage 4: Iterative Collision Resolution ---
        let wall_spin_params = if self.config.curve_shots_enabled {
            Some((
                self.config.wall_spin_retention,
                self.config.wall_english_coef,
            ))
        } else {
            None
        };
        let iterations = self.config.collision_iterations.max(1);
        for _ in 0..iterations {
            // Player vs Player
            for i in 0..self.active_players {
                for j in (i + 1)..self.active_players {
                    let (left, right) = self.players.split_at_mut(j);
                    resolve_disc_disc(&mut left[i], &mut right[0]);
                }
            }

            // Player vs Ball
            for i in 0..self.active_players {
                if in_set_piece && !self.can_player_take_set_piece(i) {
                    continue;
                }
                if resolve_disc_disc(&mut self.players[i], &mut self.ball) {
                    ball_touched_by = Some(self.player_team(i));
                    ball_touched_player = Some(i);
                    ball_kicked_player = Some(i);
                }
            }

            // Hard-enforced opposing-player minimum distance barrier on active free kicks
            if in_set_piece && ball_touched_player.is_none() {
                self.enforce_set_piece_barrier();
                self.ball.pos = self.set_piece_spot;
                self.ball.vel = Vec2::ZERO;
            }

            // Discs vs Goalposts (static anchor discs)
            for post in &self.geometry.goalposts {
                let mut static_post = *post;
                resolve_disc_disc_with_spin(&mut self.ball, &mut static_post, wall_spin_params);
                for i in 0..self.active_players {
                    let mut static_post = *post;
                    resolve_disc_disc(&mut self.players[i], &mut static_post);
                }
            }

            // Discs vs Segments (walls, nets, kickoff barriers)
            for seg in &self.geometry.segments {
                resolve_disc_segment_with_spin(&mut self.ball, seg, wall_spin_params);
                for i in 0..self.active_players {
                    resolve_disc_segment(&mut self.players[i], seg);
                }
            }

            // Discs vs Planes (outer arena boundaries)
            for plane in &self.geometry.planes {
                resolve_disc_plane_with_spin(&mut self.ball, plane, wall_spin_params);
                for i in 0..self.active_players {
                    resolve_disc_plane(&mut self.players[i], plane);
                }
            }
        }

        // --- Stage 5: Exponential Velocity & Spin Damping ---
        self.ball.vel = self.ball.vel.scale(self.ball.damping);
        if self.config.curve_shots_enabled && self.ball.omega != 0.0 {
            self.ball.omega *= self.config.spin_damping;
            if self.ball.omega.abs() < 1e-6 {
                self.ball.omega = 0.0;
            }
        }
        for i in 0..self.active_players {
            let damp = if self.is_kicking[i] {
                self.config.kicking_damping
            } else {
                self.players[i].damping
            };
            self.players[i].vel = self.players[i].vel.scale(damp);
        }

        // --- Stage 6: Game Rules & Phase Transitions ---
        let mut offside_called = false;
        if let Some(p_idx) = ball_touched_player {
            let touch_team = self.player_team(p_idx);
            if in_set_piece {
                // Legal set-piece taker put the ball back into play
                let exempt = matches!(
                    self.set_piece_kind,
                    SetPieceKind::ThrowIn | SetPieceKind::CornerKick | SetPieceKind::GoalKick
                );
                let took_by_kick = ball_kicked_player == Some(p_idx);
                self.phase = GamePhase::Playing;
                self.set_piece_kind = SetPieceKind::None;
                self.set_piece_kicker_slot = None;
                self.set_piece_taker = Some(p_idx);
                self.set_piece_taker_separated = took_by_kick;
                self.set_piece_taker_contact_ticks = if took_by_kick { 0 } else { 1 };
                self.offside_flagged = [false; MAX_PLAYERS];
                self.last_kick_was_no_offside_restart = exempt;
                self.last_touch_team = Some(touch_team);
                self.last_touch_player = Some(p_idx);
                if self.config.soccer_rules_enabled && !exempt {
                    // Indirect free kick (e.g., offside restart) IS subject to offside on the pass
                    self.update_offside_flags(p_idx);
                }
            } else if matches!(self.phase, GamePhase::KickoffRed | GamePhase::KickoffBlue) {
                self.last_touch_team = Some(touch_team);
                self.last_touch_player = Some(p_idx);
                self.set_piece_taker = None;
                self.set_piece_taker_separated = false;
                self.set_piece_taker_contact_ticks = 0;
                self.phase = GamePhase::Playing;
                self.sync_kickoff_masks();
                if self.config.soccer_rules_enabled {
                    self.update_offside_flags(p_idx);
                }
            } else if self.phase == GamePhase::Playing {
                if self.config.soccer_rules_enabled && self.set_piece_taker == Some(p_idx) {
                    let is_second_kick = ball_kicked_player == Some(p_idx);
                    self.set_piece_taker_contact_ticks =
                        self.set_piece_taker_contact_ticks.saturating_add(1);
                    if self.set_piece_taker_separated
                        || is_second_kick
                        || self.set_piece_taker_contact_ticks >= 3
                    {
                        // FIFA Laws 13/15/16/17: Set-piece taker cannot touch the ball a second
                        // time before another player touches it (disallows self-passes).
                        let restart_team = Self::opposite_team(touch_team);
                        let r = self.ball.radius;
                        let spot = Vec2::new(
                            self.ball
                                .pos
                                .x
                                .clamp(-self.config.pitch_half_width + r, self.config.pitch_half_width - r),
                            self.ball
                                .pos
                                .y
                                .clamp(-self.config.pitch_half_height + r, self.config.pitch_half_height - r),
                        );
                        self.enter_set_piece(SetPieceKind::OffsideFreeKick, restart_team, spot);
                        offside_called = true;
                    }
                } else if self.config.soccer_rules_enabled && self.offside_flagged[p_idx] {
                    // FIFA Law 11: Flagged offside player became involved in active play!
                    let offending_idx = if touch_team == Team::Red { 0 } else { 1 };
                    self.offside_count[offending_idx] =
                        self.offside_count[offending_idx].saturating_add(1);
                    let restart_team = Self::opposite_team(touch_team);
                    let r = self.ball.radius;
                    let spot = Vec2::new(
                        self.players[p_idx]
                            .pos
                            .x
                            .clamp(-self.config.pitch_half_width + r, self.config.pitch_half_width - r),
                        self.players[p_idx]
                            .pos
                            .y
                            .clamp(-self.config.pitch_half_height + r, self.config.pitch_half_height - r),
                    );
                    self.enter_set_piece(SetPieceKind::OffsideFreeKick, restart_team, spot);
                    offside_called = true;
                } else {
                    self.set_piece_taker = None;
                    self.set_piece_taker_separated = false;
                    self.set_piece_taker_contact_ticks = 0;
                    self.last_touch_team = Some(touch_team);
                    self.last_touch_player = Some(p_idx);
                    if self.config.soccer_rules_enabled {
                        if self.last_kick_was_no_offside_restart {
                            self.last_kick_was_no_offside_restart = false;
                            self.offside_flagged = [false; MAX_PLAYERS];
                        } else {
                            self.update_offside_flags(p_idx);
                        }
                    }
                }
            } else {
                self.last_touch_team = Some(touch_team);
                self.last_touch_player = Some(p_idx);
            }
        } else {
            if self.phase == GamePhase::Playing && self.set_piece_taker.is_some() {
                self.set_piece_taker_separated = true;
            }
            if let Some(team) = ball_touched_by {
                self.last_touch_team = Some(team);
            }
        }

        if offside_called {
            if self.config.match_duration_ticks > 0 && self.tick >= self.config.match_duration_ticks
            {
                self.phase = GamePhase::Finished;
            }
            return;
        }

        match self.phase {
            GamePhase::Playing => {
                // Check goal-line crossings (full ball past goal line within goal mouth)
                let goal_x = self.config.pitch_half_width + self.ball.radius;
                let in_goal_mouth = self.ball.pos.y.abs() <= self.config.goal_half_height;
                if in_goal_mouth && self.ball.pos.x < -goal_x {
                    // Ball entered Red's goal (left) -> Blue scores
                    self.scores[1] = self.scores[1].saturating_add(1);
                    self.next_kickoff_team = Team::Red;
                    self.enter_goal_or_finish();
                } else if in_goal_mouth && self.ball.pos.x > goal_x {
                    // Ball entered Blue's goal (right) -> Red scores
                    self.scores[0] = self.scores[0].saturating_add(1);
                    self.next_kickoff_team = Team::Blue;
                    self.enter_goal_or_finish();
                } else if self.config.soccer_rules_enabled {
                    // Outdoor soccer out-of-bounds detection (sidelines & goal lines outside mouth)
                    let pw = self.config.pitch_half_width;
                    let ph = self.config.pitch_half_height;
                    let r = self.ball.radius;
                    let side_y = ph + r;
                    if self.ball.pos.y < -side_y || self.ball.pos.y > side_y {
                        // Sideline out-of-bounds -> Throw-in kick for team that touched least recently
                        let restart_team = match self.last_touch_team {
                            Some(t) => Self::opposite_team(t),
                            None => Self::opposite_team(self.next_kickoff_team),
                        };
                        let boundary_y = if self.ball.pos.y < 0.0 { -ph } else { ph };
                        let dy = self.ball.pos.y - self.prev_ball_pos.y;
                        let frac = if dy.abs() > 1e-6 {
                            ((boundary_y - self.prev_ball_pos.y) / dy).clamp(0.0, 1.0)
                        } else {
                            1.0
                        };
                        let tangent_x = (self.prev_ball_pos.x
                            + (self.ball.pos.x - self.prev_ball_pos.x) * frac)
                            .clamp(-pw + r, pw - r);
                        let t_idx = if restart_team == Team::Red { 0 } else { 1 };
                        self.throw_in_count[t_idx] = self.throw_in_count[t_idx].saturating_add(1);
                        self.enter_set_piece(
                            SetPieceKind::ThrowIn,
                            restart_team,
                            Vec2::new(tangent_x, boundary_y),
                        );
                    } else if !in_goal_mouth && (self.ball.pos.x < -goal_x || self.ball.pos.x > goal_x)
                    {
                        // Goal-line out-of-bounds outside the goal mouth -> Corner Kick or Goal Kick
                        let left_end = self.ball.pos.x < 0.0;
                        let defending_team = if left_end { Team::Red } else { Team::Blue };
                        let striking_team = Self::opposite_team(defending_team);
                        let top_side = self.ball.pos.y < 0.0;
                        if self.last_touch_team == Some(defending_team) {
                            // Defending team touched last -> Corner kick for striking team at field corner
                            let cx = if left_end { -pw } else { pw };
                            let cy = if top_side { -ph } else { ph };
                            let s_idx = if striking_team == Team::Red { 0 } else { 1 };
                            self.corner_count[s_idx] = self.corner_count[s_idx].saturating_add(1);
                            self.enter_set_piece(
                                SetPieceKind::CornerKick,
                                striking_team,
                                Vec2::new(cx, cy),
                            );
                        } else {
                            // Striking team touched last -> Goal kick for defending GK at inner goal-box corner
                            let gx = if left_end {
                                -pw + self.config.goal_box_depth
                            } else {
                                pw - self.config.goal_box_depth
                            };
                            let gy = if top_side {
                                -self.config.goal_box_half_height
                            } else {
                                self.config.goal_box_half_height
                            };
                            let d_idx = if defending_team == Team::Red { 0 } else { 1 };
                            self.goal_kick_count[d_idx] =
                                self.goal_kick_count[d_idx].saturating_add(1);
                            self.enter_set_piece(
                                SetPieceKind::GoalKick,
                                defending_team,
                                Vec2::new(gx, gy),
                            );
                        }
                    } else if self.config.match_duration_ticks > 0
                        && self.tick >= self.config.match_duration_ticks
                    {
                        self.phase = GamePhase::Finished;
                    }
                } else if self.config.match_duration_ticks > 0
                    && self.tick >= self.config.match_duration_ticks
                {
                    self.phase = GamePhase::Finished;
                }
            }
            GamePhase::KickoffRed
            | GamePhase::KickoffBlue
            | GamePhase::SetPieceRed
            | GamePhase::SetPieceBlue => {
                if self.config.match_duration_ticks > 0
                    && self.tick >= self.config.match_duration_ticks
                {
                    self.phase = GamePhase::Finished;
                }
            }
            GamePhase::GoalScored => {
                if self.goal_reset_timer > 0 {
                    self.goal_reset_timer -= 1;
                }
                if self.goal_reset_timer == 0 {
                    if self.config.match_duration_ticks > 0
                        && self.tick >= self.config.match_duration_ticks
                    {
                        self.phase = GamePhase::Finished;
                    } else {
                        self.reset_positions_for_kickoff(self.next_kickoff_team);
                    }
                }
            }
            GamePhase::Finished => {}
        }
    }

    fn enter_goal_or_finish(&mut self) {
        self.set_piece_kind = SetPieceKind::None;
        self.set_piece_kicker_slot = None;
        self.set_piece_taker = None;
        self.set_piece_taker_separated = false;
        self.set_piece_taker_contact_ticks = 0;
        self.offside_flagged = [false; MAX_PLAYERS];
        self.last_kick_was_no_offside_restart = false;
        if self.config.score_limit > 0
            && (self.scores[0] >= self.config.score_limit
                || self.scores[1] >= self.config.score_limit)
        {
            self.phase = GamePhase::Finished;
            self.sync_kickoff_masks();
        } else {
            self.phase = GamePhase::GoalScored;
            self.goal_reset_timer = self.config.goal_reset_ticks;
            self.sync_kickoff_masks();
        }
    }

    #[inline]
    fn opposite_team(team: Team) -> Team {
        match team {
            Team::Red => Team::Blue,
            Team::Blue => Team::Red,
        }
    }

    #[inline]
    fn can_player_take_set_piece(&self, idx: usize) -> bool {
        if self.player_team(idx) != self.set_piece_team {
            return false;
        }
        match self.set_piece_kicker_slot {
            Some(req) => idx == req,
            None => true,
        }
    }

    /// Transitions into an outdoor soccer set piece (`ThrowIn`, `CornerKick`, `GoalKick`, or
    /// `OffsideFreeKick`), placing the ball at `spot` and immediately enforcing the minimum
    /// opposing-player distance barrier.
    pub fn enter_set_piece(&mut self, kind: SetPieceKind, team: Team, spot: Vec2) {
        self.phase = match team {
            Team::Red => GamePhase::SetPieceRed,
            Team::Blue => GamePhase::SetPieceBlue,
        };
        self.set_piece_kind = kind;
        self.set_piece_team = team;
        self.set_piece_spot = spot;
        self.ball.pos = spot;
        self.ball.vel = Vec2::ZERO;
        self.ball.omega = 0.0;
        self.prev_ball_pos = spot;
        self.set_piece_taker = None;
        self.set_piece_taker_separated = false;
        self.set_piece_taker_contact_ticks = 0;
        self.offside_flagged = [false; MAX_PLAYERS];
        self.last_kick_was_no_offside_restart = false;
        self.sync_kickoff_masks();

        if kind == SetPieceKind::GoalKick {
            // Goalie (slot 0 of `team`) is the sole legal kicker and is positioned behind the ball.
            let gk_idx = if team == Team::Red { 0 } else { self.team_size };
            self.set_piece_kicker_slot = Some(gk_idx);
            let offset_x = if team == Team::Red { -1.0 } else { 1.0 }
                * (self.config.player_radius + self.ball.radius + 2.0);
            let max_ox = self.config.outer_half_width - self.config.player_radius;
            let max_oy = self.config.outer_half_height - self.config.player_radius;
            self.players[gk_idx].pos = Vec2::new(
                (spot.x + offset_x).clamp(-max_ox, max_ox),
                spot.y.clamp(-max_oy, max_oy),
            );
            self.players[gk_idx].vel = Vec2::ZERO;
            self.kick_cooldowns[gk_idx] = 0;
        } else {
            self.set_piece_kicker_slot = None;
        }

        // Immediately push all opposing players outside the hard-enforced barrier radius.
        self.enforce_set_piece_barrier();
    }

    /// Hard-enforces set-piece spatial barriers:
    /// 1. On a `GoalKick`, ALL players except the kicking goalie (`set_piece_kicker_slot`) must
    ///    remain strictly outside the kicking team's penalty/goal box (`goal_box_depth × goal_box_half_height`).
    /// 2. On all set pieces, all opposing players must remain at least `set_piece_barrier_radius + player_radius`
    ///    away from `set_piece_spot` so the defense cannot block-rush restarts.
    fn enforce_set_piece_barrier(&mut self) {
        let max_ox = self.config.outer_half_width - self.config.player_radius;
        let max_oy = self.config.outer_half_height - self.config.player_radius;

        if self.set_piece_kind == SetPieceKind::GoalKick
            && self.config.goal_box_depth > 0.0
            && self.config.goal_box_half_height > 0.0
        {
            let pw = self.config.pitch_half_width;
            let gbd = self.config.goal_box_depth;
            let gbh = self.config.goal_box_half_height;
            for i in 0..self.active_players {
                if Some(i) == self.set_piece_kicker_slot {
                    continue;
                }
                let r = self.players[i].radius;
                let y_lim = gbh + r;
                let p = self.players[i].pos;
                if self.set_piece_team == Team::Red {
                    let x_lim = -pw + gbd + r;
                    if p.x < x_lim && p.y.abs() < y_lim {
                        let dx_out = x_lim - p.x;
                        let dy_out = y_lim - p.y.abs();
                        if dx_out <= dy_out {
                            self.players[i].pos.x = x_lim.clamp(-max_ox, max_ox);
                            if self.players[i].vel.x < 0.0 {
                                self.players[i].vel.x = 0.0;
                            }
                        } else {
                            let sign_y = if p.y >= 0.0 { 1.0 } else { -1.0 };
                            self.players[i].pos.y = (sign_y * y_lim).clamp(-max_oy, max_oy);
                            if self.players[i].vel.y * sign_y < 0.0 {
                                self.players[i].vel.y = 0.0;
                            }
                        }
                    }
                } else {
                    let x_lim = pw - gbd - r;
                    if p.x > x_lim && p.y.abs() < y_lim {
                        let dx_out = p.x - x_lim;
                        let dy_out = y_lim - p.y.abs();
                        if dx_out <= dy_out {
                            self.players[i].pos.x = x_lim.clamp(-max_ox, max_ox);
                            if self.players[i].vel.x > 0.0 {
                                self.players[i].vel.x = 0.0;
                            }
                        } else {
                            let sign_y = if p.y >= 0.0 { 1.0 } else { -1.0 };
                            self.players[i].pos.y = (sign_y * y_lim).clamp(-max_oy, max_oy);
                            if self.players[i].vel.y * sign_y < 0.0 {
                                self.players[i].vel.y = 0.0;
                            }
                        }
                    }
                }
            }
        }

        let barrier = self.config.set_piece_barrier_radius.max(0.0);
        if barrier <= 0.0 {
            return;
        }
        let spot = self.set_piece_spot;

        for i in 0..self.active_players {
            if self.player_team(i) == self.set_piece_team {
                continue;
            }
            let min_dist = barrier + self.players[i].radius;
            let delta = self.players[i].pos - spot;
            let dist_sq = delta.length_sq();
            if dist_sq < min_dist * min_dist {
                // Default push direction toward center of pitch if player is exactly on `spot`
                let out_dir = if dist_sq > 1e-6 {
                    delta.scale(1.0 / dist_sq.sqrt())
                } else {
                    let to_center = Vec2::new(-spot.x, -spot.y);
                    let cl = to_center.length();
                    if cl > 1e-6 {
                        to_center.scale(1.0 / cl)
                    } else {
                        Vec2::new(if self.set_piece_team == Team::Red { 1.0 } else { -1.0 }, 0.0)
                    }
                };
                let pushed = spot + out_dir.scale(min_dist);
                self.players[i].pos = Vec2::new(
                    pushed.x.clamp(-max_ox, max_ox),
                    pushed.y.clamp(-max_oy, max_oy),
                );
                let vn = self.players[i].vel.dot(out_dir);
                if vn < 0.0 {
                    self.players[i].vel = self.players[i].vel - out_dir.scale(vn);
                }
            }
        }
    }

    /// Computes FIFA Law 11 offside flags for teammates of `passer_idx` at the moment of a pass.
    fn update_offside_flags(&mut self, passer_idx: usize) {
        self.offside_flagged = [false; MAX_PLAYERS];
        let team = self.player_team(passer_idx);
        let ball_x = self.ball.pos.x;

        if team == Team::Red {
            // Attacking +X: find second-highest Blue X coordinate (second-last opponent)
            let mut max1 = f32::NEG_INFINITY;
            let mut max2 = f32::NEG_INFINITY;
            for j in self.team_size..self.active_players {
                let x = self.players[j].pos.x;
                if x >= max1 {
                    max2 = max1;
                    max1 = x;
                } else if x > max2 {
                    max2 = x;
                }
            }
            let second_last = if self.team_size >= 2 { max2 } else { max1 };
            let offside_line = 0.0_f32.max(ball_x).max(second_last);
            for j in 0..self.team_size {
                if j != passer_idx && self.players[j].pos.x > offside_line {
                    self.offside_flagged[j] = true;
                }
            }
        } else {
            // Attacking -X: find second-lowest Red X coordinate (second-last opponent)
            let mut min1 = f32::INFINITY;
            let mut min2 = f32::INFINITY;
            for j in 0..self.team_size {
                let x = self.players[j].pos.x;
                if x <= min1 {
                    min2 = min1;
                    min1 = x;
                } else if x < min2 {
                    min2 = x;
                }
            }
            let second_last = if self.team_size >= 2 { min2 } else { min1 };
            let offside_line = 0.0_f32.min(ball_x).min(second_last);
            for j in self.team_size..self.active_players {
                if j != passer_idx && self.players[j].pos.x < offside_line {
                    self.offside_flagged[j] = true;
                }
            }
        }
    }

    /// Produces a sanitized, read-only observation snapshot for bots, RL, or rendering.
    pub fn observe(&self) -> ObservationSnapshot {
        let mut players = [PlayerObservation {
            id: 0,
            team: Team::Red,
            x: 0.0,
            y: 0.0,
            vx: 0.0,
            vy: 0.0,
            radius: self.config.player_radius,
            is_kicking: false,
            kick_cooldown: 0,
            kick_flash: 0,
            stamina: 1.0,
            max_stamina: 1.0,
            last_kick_power: 0,
            stamina_state: 0,
            is_offside_flagged: false,
            attributes: PlayerAttributes::default(),
        }; MAX_PLAYERS];

        for (i, slot) in players.iter_mut().enumerate().take(self.active_players) {
            let p = &self.players[i];
            let attrs = if self.config.player_stats_enabled {
                self.player_attributes[i]
            } else {
                PlayerAttributes::default()
            };
            *slot = PlayerObservation {
                id: i as u8,
                team: self.player_team(i),
                x: p.pos.x,
                y: p.pos.y,
                vx: p.vel.x,
                vy: p.vel.y,
                radius: p.radius,
                is_kicking: self.is_kicking[i],
                kick_cooldown: self.kick_cooldowns[i],
                kick_flash: self.kick_flash[i],
                stamina: self.stamina[i],
                max_stamina: attrs.max_stamina,
                last_kick_power: self.last_kick_power[i],
                stamina_state: self.stamina_state[i],
                is_offside_flagged: self.config.soccer_rules_enabled && self.offside_flagged[i],
                attributes: attrs,
            };
        }

        let time_remaining_ticks = self.config.match_duration_ticks.saturating_sub(self.tick);

        ObservationSnapshot {
            tick: self.tick,
            time_remaining_ticks,
            phase: self.phase,
            scores: self.scores,
            pitch_half_width: self.config.pitch_half_width,
            pitch_half_height: self.config.pitch_half_height,
            outer_half_width: self.config.outer_half_width,
            outer_half_height: self.config.outer_half_height,
            goal_half_height: self.config.goal_half_height,
            goal_depth: self.config.goal_depth,
            kickoff_radius: self.config.kickoff_radius,
            soccer_rules_enabled: self.config.soccer_rules_enabled,
            goal_box_depth: self.config.goal_box_depth,
            goal_box_half_height: self.config.goal_box_half_height,
            set_piece_kind: self.set_piece_kind,
            set_piece_spot: [self.set_piece_spot.x, self.set_piece_spot.y],
            set_piece_barrier_radius: self.config.set_piece_barrier_radius,
            last_touch_team: self.last_touch_team,
            no_offside_restart: self.config.soccer_rules_enabled && self.last_kick_was_no_offside_restart,
            set_piece_kicker_slot: if self.config.soccer_rules_enabled {
                self.set_piece_kicker_slot.map(|s| s as u8)
            } else {
                None
            },
            ball: EntityObservation {
                x: self.ball.pos.x,
                y: self.ball.pos.y,
                vx: self.ball.vel.x,
                vy: self.ball.vel.y,
                radius: self.ball.radius,
                omega: if self.config.curve_shots_enabled {
                    self.ball.omega
                } else {
                    0.0
                },
            },
            active_players: self.active_players,
            players,
        }
    }

    /// Computes a deterministic 64-bit FNV-1a hash of the dynamic simulation state.
    pub fn state_hash(&self) -> u64 {
        let mut h: u64 = 0xcbf29ce484222325;
        let mix = |hash: &mut u64, bytes: &[u8]| {
            for &b in bytes {
                *hash ^= b as u64;
                *hash = hash.wrapping_mul(0x100000001b3);
            }
        };
        let canon_f32 = |v: f32| -> u32 {
            if v == 0.0 {
                0.0_f32.to_bits()
            } else {
                v.to_bits()
            }
        };

        mix(&mut h, &self.tick.to_le_bytes());
        mix(
            &mut h,
            &[
                self.phase as u8,
                self.scores[0],
                self.scores[1],
                self.next_kickoff_team as u8,
                match self.last_touch_team {
                    None => 255,
                    Some(Team::Red) => 0,
                    Some(Team::Blue) => 1,
                },
            ],
        );
        mix(&mut h, &self.goal_reset_timer.to_le_bytes());
        mix(&mut h, &canon_f32(self.ball.pos.x).to_le_bytes());
        mix(&mut h, &canon_f32(self.ball.pos.y).to_le_bytes());
        mix(&mut h, &canon_f32(self.ball.vel.x).to_le_bytes());
        mix(&mut h, &canon_f32(self.ball.vel.y).to_le_bytes());
        if self.config.curve_shots_enabled {
            mix(&mut h, &canon_f32(self.ball.omega).to_le_bytes());
        }

        let hash_v2_fields = self.config.stamina_enabled || self.config.variable_kick_enabled;
        for i in 0..self.active_players {
            let p = &self.players[i];
            mix(&mut h, &canon_f32(p.pos.x).to_le_bytes());
            mix(&mut h, &canon_f32(p.pos.y).to_le_bytes());
            mix(&mut h, &canon_f32(p.vel.x).to_le_bytes());
            mix(&mut h, &canon_f32(p.vel.y).to_le_bytes());
            mix(
                &mut h,
                &[
                    self.kick_cooldowns[i],
                    self.prev_kick_pressed[i] as u8,
                    self.kick_armed[i] as u8,
                    self.is_kicking[i] as u8,
                    self.kick_flash[i],
                ],
            );
            if hash_v2_fields {
                mix(&mut h, &canon_f32(self.stamina[i]).to_le_bytes());
                mix(&mut h, &[self.kick_power_armed[i], self.last_kick_power[i]]);
            }
            if self.config.curve_shots_enabled {
                mix(&mut h, &[self.kick_curve_armed[i] as u8]);
            }
            if self.config.player_stats_enabled {
                let a = &self.player_attributes[i];
                mix(&mut h, &canon_f32(a.cruise_accel).to_le_bytes());
                mix(&mut h, &canon_f32(a.sprint_mult).to_le_bytes());
                mix(&mut h, &canon_f32(a.max_kick_strength).to_le_bytes());
                mix(&mut h, &canon_f32(a.max_stamina).to_le_bytes());
                mix(&mut h, &canon_f32(a.stamina_regen_max).to_le_bytes());
                if self.config.curve_shots_enabled {
                    mix(&mut h, &canon_f32(a.max_spin_impulse).to_le_bytes());
                    mix(&mut h, &canon_f32(a.curve_stamina_cost_mult).to_le_bytes());
                }
            }
        }

        h
    }

    /// Serializes dynamic match state to a compact little-endian byte buffer (for keyframes / rollback).
    pub fn to_bytes(&self) -> Vec<u8> {
        let v3 = self.config.curve_shots_enabled;
        let v2 = !v3 && (self.config.stamina_enabled || self.config.variable_kick_enabled);
        let (header_bytes, per_player, magic) = if v3 {
            (
                SNAPSHOT_V3_HEADER_BYTES,
                SNAPSHOT_V3_PLAYER_BYTES,
                &SNAPSHOT_MAGIC_V3,
            )
        } else if v2 {
            (
                SNAPSHOT_HEADER_BYTES,
                SNAPSHOT_V2_PLAYER_BYTES,
                &SNAPSHOT_MAGIC_V2,
            )
        } else {
            (
                SNAPSHOT_HEADER_BYTES,
                SNAPSHOT_PLAYER_BYTES,
                &SNAPSHOT_MAGIC,
            )
        };
        let mut buf = Vec::with_capacity(header_bytes + MAX_PLAYERS * per_player);
        buf.extend_from_slice(magic);
        buf.extend_from_slice(&self.seed.to_le_bytes());
        buf.push(self.team_size as u8);
        buf.extend_from_slice(&self.tick.to_le_bytes());
        buf.push(self.phase as u8);
        buf.push(self.scores[0]);
        buf.push(self.scores[1]);
        buf.extend_from_slice(&self.goal_reset_timer.to_le_bytes());
        buf.push(self.next_kickoff_team as u8);
        buf.push(match self.last_touch_team {
            None => 255,
            Some(Team::Red) => 0,
            Some(Team::Blue) => 1,
        });

        let write_vec = |b: &mut Vec<u8>, v: Vec2| {
            b.extend_from_slice(&v.x.to_le_bytes());
            b.extend_from_slice(&v.y.to_le_bytes());
        };

        write_vec(&mut buf, self.ball.pos);
        write_vec(&mut buf, self.ball.vel);
        if v3 {
            buf.extend_from_slice(&self.ball.omega.to_le_bytes());
        }

        for i in 0..MAX_PLAYERS {
            write_vec(&mut buf, self.players[i].pos);
            write_vec(&mut buf, self.players[i].vel);
            buf.push(self.kick_cooldowns[i]);
            buf.push(self.prev_kick_pressed[i] as u8);
            buf.push(self.kick_armed[i] as u8);
            buf.push(self.is_kicking[i] as u8);
            buf.push(self.kick_flash[i]);
            if v2 || v3 {
                buf.extend_from_slice(&self.stamina[i].to_le_bytes());
                buf.push(self.kick_power_armed[i]);
                buf.push(self.last_kick_power[i]);
            }
            if v3 {
                buf.push(self.kick_curve_armed[i] as u8);
            }
        }

        buf
    }

    /// Restores dynamic match state from a buffer produced by `to_bytes()`.
    pub fn load_bytes(&mut self, bytes: &[u8]) -> Result<(), &'static str> {
        let mut offset = 0usize;
        let read_slice = |off: &mut usize, len: usize| -> Result<&[u8], &'static str> {
            if *off + len > bytes.len() {
                return Err("snapshot buffer truncated");
            }
            let s = &bytes[*off..*off + len];
            *off += len;
            Ok(s)
        };

        let magic = read_slice(&mut offset, 4)?;
        let (is_v2, is_v3) = if magic == SNAPSHOT_MAGIC {
            (false, false)
        } else if magic == SNAPSHOT_MAGIC_V2 {
            (true, false)
        } else if magic == SNAPSHOT_MAGIC_V3 {
            (true, true)
        } else {
            return Err("invalid snapshot magic");
        };

        let seed = u64::from_le_bytes(read_slice(&mut offset, 8)?.try_into().unwrap());
        let raw_team_size = read_slice(&mut offset, 1)?[0] as usize;
        if !(1..=MAX_PLAYERS / 2).contains(&raw_team_size) {
            return Err("invalid team size");
        }
        let team_size = raw_team_size;
        let tick = u32::from_le_bytes(read_slice(&mut offset, 4)?.try_into().unwrap());
        let phase = match read_slice(&mut offset, 1)?[0] {
            0 => GamePhase::KickoffRed,
            1 => GamePhase::KickoffBlue,
            2 => GamePhase::Playing,
            3 => GamePhase::GoalScored,
            4 => GamePhase::Finished,
            5 => GamePhase::SetPieceRed,
            6 => GamePhase::SetPieceBlue,
            _ => return Err("invalid game phase"),
        };
        let s0 = read_slice(&mut offset, 1)?[0];
        let s1 = read_slice(&mut offset, 1)?[0];
        let goal_reset_timer = u16::from_le_bytes(read_slice(&mut offset, 2)?.try_into().unwrap());
        let next_kickoff_team = match read_slice(&mut offset, 1)?[0] {
            0 => Team::Red,
            1 => Team::Blue,
            _ => return Err("invalid kickoff team"),
        };
        let last_touch_team = match read_slice(&mut offset, 1)?[0] {
            0 => Some(Team::Red),
            1 => Some(Team::Blue),
            255 => None,
            _ => return Err("invalid last touch team"),
        };

        let read_f32 = |off: &mut usize| -> Result<f32, &'static str> {
            let s = read_slice(off, 4)?;
            Ok(f32::from_le_bytes(s.try_into().unwrap()))
        };

        let ball_pos = Vec2::new(read_f32(&mut offset)?, read_f32(&mut offset)?);
        let ball_vel = Vec2::new(read_f32(&mut offset)?, read_f32(&mut offset)?);
        let ball_omega = if is_v3 {
            let raw_omega = read_f32(&mut offset)?;
            if !raw_omega.is_finite() {
                return Err("snapshot contains non-finite ball omega");
            }
            raw_omega.clamp(-1.0, 1.0)
        } else {
            0.0
        };

        let mut p_pos = [Vec2::ZERO; MAX_PLAYERS];
        let mut p_vel = [Vec2::ZERO; MAX_PLAYERS];
        let mut kick_cooldowns = [0u8; MAX_PLAYERS];
        let mut prev_kick_pressed = [false; MAX_PLAYERS];
        let mut kick_armed = [false; MAX_PLAYERS];
        let mut is_kicking = [false; MAX_PLAYERS];
        let mut kick_flash = [0u8; MAX_PLAYERS];
        let mut stamina = [1.0_f32; MAX_PLAYERS];
        let mut kick_power_armed = [0u8; MAX_PLAYERS];
        let mut kick_curve_armed = [0i8; MAX_PLAYERS];
        let mut last_kick_power = [0u8; MAX_PLAYERS];

        let remaining = bytes.len().saturating_sub(offset);
        let per_player = if is_v3 {
            SNAPSHOT_V3_PLAYER_BYTES
        } else if is_v2 {
            SNAPSHOT_V2_PLAYER_BYTES
        } else {
            SNAPSHOT_PLAYER_BYTES
        };
        let slots_in_snapshot = if remaining == MAX_PLAYERS * per_player {
            MAX_PLAYERS
        } else if remaining == LEGACY_SNAPSHOT_SLOTS_12 * per_player
            && team_size * 2 <= LEGACY_SNAPSHOT_SLOTS_12
        {
            LEGACY_SNAPSHOT_SLOTS_12
        } else if !is_v2
            && remaining == LEGACY_SNAPSHOT_SLOTS_6 * SNAPSHOT_PLAYER_BYTES
            && team_size * 2 <= LEGACY_SNAPSHOT_SLOTS_6
        {
            LEGACY_SNAPSHOT_SLOTS_6
        } else if !is_v2
            && remaining == LEGACY_SNAPSHOT_SLOTS_4 * SNAPSHOT_PLAYER_BYTES
            && team_size * 2 <= LEGACY_SNAPSHOT_SLOTS_4
        {
            LEGACY_SNAPSHOT_SLOTS_4
        } else {
            return Err("snapshot buffer length mismatch");
        };

        for i in 0..slots_in_snapshot {
            p_pos[i] = Vec2::new(read_f32(&mut offset)?, read_f32(&mut offset)?);
            p_vel[i] = Vec2::new(read_f32(&mut offset)?, read_f32(&mut offset)?);
            let flags = read_slice(&mut offset, 5)?;
            kick_cooldowns[i] = flags[0];
            prev_kick_pressed[i] = flags[1] != 0;
            kick_armed[i] = flags[2] != 0;
            is_kicking[i] = flags[3] != 0;
            kick_flash[i] = flags[4];
            if is_v2 {
                let raw_st = read_f32(&mut offset)?;
                if !raw_st.is_finite() {
                    return Err("snapshot contains non-finite stamina");
                }
                let max_cap = if self.config.player_stats_enabled && self.config.stamina_enabled {
                    self.player_attributes[i].max_stamina
                } else {
                    1.0
                };
                stamina[i] = raw_st.clamp(0.0, max_cap);
                let extra = read_slice(&mut offset, 2)?;
                kick_power_armed[i] = extra[0] & 0b11;
                last_kick_power[i] = extra[1] & 0b11;
            }
            if is_v3 {
                let curve_byte = read_slice(&mut offset, 1)?[0] as i8;
                kick_curve_armed[i] = curve_byte.clamp(-100, 100);
            }
        }

        // Apply parsed values
        self.seed = seed;
        self.team_size = team_size;
        self.active_players = team_size * 2;
        self.tick = tick;
        self.phase = phase;
        self.scores = [s0, s1];
        self.goal_reset_timer = goal_reset_timer;
        self.next_kickoff_team = next_kickoff_team;
        self.last_touch_team = last_touch_team;

        self.ball = Self::make_ball(&self.config);
        self.ball.pos = ball_pos;
        self.ball.vel = ball_vel;
        self.ball.omega = if self.config.curve_shots_enabled {
            ball_omega
        } else {
            0.0
        };

        let mask = Self::player_collision_mask(self.phase);
        for i in 0..MAX_PLAYERS {
            if i < self.active_players {
                let team = self.player_team(i);
                let c_group = if team == Team::Red {
                    collision_flags::RED
                } else {
                    collision_flags::BLUE
                };
                self.players[i] = Disk {
                    pos: p_pos[i],
                    vel: p_vel[i],
                    radius: self.config.player_radius,
                    inv_mass: self.config.player_inv_mass,
                    damping: self.config.player_damping,
                    b_coef: self.config.player_b_coef,
                    c_group,
                    c_mask: mask,
                    omega: 0.0,
                };
            } else {
                self.players[i] = Disk::default();
            }
        }
        self.kick_cooldowns = kick_cooldowns;
        self.prev_kick_pressed = prev_kick_pressed;
        self.kick_armed = kick_armed;
        self.is_kicking = is_kicking;
        self.kick_flash = kick_flash;
        self.stamina = stamina;
        self.kick_power_armed = kick_power_armed;
        self.kick_curve_armed = kick_curve_armed;
        self.last_kick_power = last_kick_power;
        self.stamina_state = [0; MAX_PLAYERS];
        self.set_piece_taker = None;
        self.set_piece_taker_separated = false;
        self.set_piece_taker_contact_ticks = 0;

        Ok(())
    }
}
