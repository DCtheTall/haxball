//! Stadium configuration, HaxBall presets (`Classic` & `Big`), and static geometry construction.

use crate::math::Vec2;
use crate::types::{collision_flags, ActiveStatFeatures, ArcGeometry, Disk, Plane, Segment};

/// Tunable physics and pitch parameters for a HaxBall stadium.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct StadiumConfig {
    /// Half-width of the playable pitch (goal lines at `x = ±pitch_half_width`).
    pub pitch_half_width: f32,
    /// Half-height of the playable pitch (sidelines at `y = ±pitch_half_height`).
    pub pitch_half_height: f32,
    /// Half-width of outer player boundary planes.
    pub outer_half_width: f32,
    /// Half-height of outer player boundary planes.
    pub outer_half_height: f32,
    /// Half-height of each goal opening (`y` in `[-goal_half_height, +goal_half_height]`).
    pub goal_half_height: f32,
    /// Depth of the goal net behind the goal line.
    pub goal_depth: f32,
    /// Radius of the center kickoff circle.
    pub kickoff_radius: f32,
    /// Radius of goalposts (static anchor discs at goal corners).
    pub goalpost_radius: f32,

    // Player physics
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

    // Ball physics
    pub ball_radius: f32,
    pub ball_inv_mass: f32,
    pub ball_damping: f32,
    pub ball_b_coef: f32,

    // Solver & rules
    pub collision_iterations: u8,
    pub goal_reset_ticks: u16,
    pub match_duration_ticks: u32,
    pub score_limit: u8,
    /// Optional deterministic seed-driven spawn jitter (world units; `0.0` = exact symmetric kickoff).
    pub kickoff_jitter: f32,

    // Stamina & variable kick power (decoupled flags; legacy `stamina_kick_enabled` enables both)
    /// Legacy combined flag enabling both stamina and 4-tier variable kick power (`v3`/`v4` compat).
    pub stamina_kick_enabled: bool,
    /// Independent feature flag enabling per-player stamina (sprint, fatigue, active-rest recovery, stamina costs).
    pub stamina_enabled: bool,
    /// Independent feature flag enabling 4-tier variable kick power (`Standard`/`Soft`/`Medium`/`Power`).
    pub variable_kick_enabled: bool,
    /// Acceleration multiplier while sprinting (with sufficient stamina).
    pub sprint_accel_mult: f32,
    /// Stamina drained per tick while sprinting (`dir != 0` and `SPRINT` bit set).
    pub sprint_drain_per_tick: f32,
    /// Stamina delta per tick while moving without sprinting (positive = slow regen, negative = mild drain).
    pub move_stamina_delta_per_tick: f32,
    /// Stamina regenerated per tick while standing still (`dir == 0` and not kicking).
    pub idle_regen_per_tick: f32,
    /// Minimum stamina required to engage sprint boost.
    pub min_sprint_stamina: f32,
    /// Minimum movement acceleration multiplier at `0.0` stamina (lerps to `1.0` at full stamina).
    pub min_fatigue_accel_mult: f32,
    /// Minimum kick impulse multiplier at `0.0` stamina (lerps to `1.0` at full stamina).
    pub min_fatigue_kick_mult: f32,
    /// Partial stamina recovery added to all players after a goal (initial kickoff always starts at `1.0`).
    pub goal_stamina_recovery: f32,
    /// Kick impulse multipliers indexed by 2-bit tier: `[Standard, Soft, Medium, Power]`.
    pub kick_power_mults: [f32; 4],
    /// Stamina cost deducted on ball kick contact indexed by 2-bit tier: `[Standard, Soft, Medium, Power]`.
    pub kick_stamina_costs: [f32; 4],

    // Curve shots & damped ball angular momentum (independent opt-in via `curve_shots_enabled`)
    /// Independent feature flag enabling 2D Magnus curve shots and damped ball angular velocity (`omega`).
    pub curve_shots_enabled: bool,
    /// Lateral Magnus acceleration coefficient (`v_next = v + magnus_coef * omega * (-vy, vx)`).
    pub magnus_coef: f32,
    /// Per-tick angular velocity air damping (`omega_next = omega * spin_damping`).
    pub spin_damping: f32,
    /// Fraction of existing ball spin carried over on subsequent player kick contact (`0.25` = 75% damping).
    pub kick_spin_carryover: f32,
    /// Fraction of ball spin retained on static wall/goalpost bounce (`0.50`).
    pub wall_spin_retention: f32,
    /// Tangential rebound impulse multiplier on wall/goalpost bounce (`0.08 * omega * speed`).
    pub wall_english_coef: f32,
    /// Base stamina surcharge for a full `|kick_curve| = 100` curve shot when `stamina_enabled` is true (`0.10`).
    pub max_curve_stamina_cost: f32,
    /// Baseline peak spin impulse at `|kick_curve| = 100` when `player_stats_enabled` is false (`0.65`).
    pub base_max_spin_impulse: f32,

    // Zero-sum player stat customization (independent opt-in; activates stats for enabled mechanics)
    /// Feature flag enabling pre-match zero-sum per-player stat customization.
    pub player_stats_enabled: bool,
    /// When true (default), bots only see their own controlled players' custom attributes.
    pub fog_of_stats: bool,

    // Outdoor 11v11 soccer rules (out of bounds, throw-ins, corners, goal kicks, offside, barriers)
    /// Enables outdoor soccer rules: ball rolls out of bounds (no indoor walls), throw-in kicks,
    /// corner kicks, goal kicks from the inner goal-box corner, offside indirect free kicks, and
    /// hard-enforced minimum opposing-player distance barriers on all free kicks.
    pub soccer_rules_enabled: bool,
    /// Depth of the inner goal box (6-yard box) inward from each goal line (for goal-kick spots).
    pub goal_box_depth: f32,
    /// Half-height of the inner goal box (6-yard box) from `y = 0` (for goal-kick corner spots).
    pub goal_box_half_height: f32,
    /// Hard-enforced minimum distance opposing players must keep from the ball during free kicks.
    pub set_piece_barrier_radius: f32,
}

impl StadiumConfig {
    /// Classic HaxBall 1v1 / 2v2 dimensions and physics constants.
    pub const fn classic() -> Self {
        Self {
            pitch_half_width: 370.0,
            pitch_half_height: 170.0,
            outer_half_width: 420.0,
            outer_half_height: 200.0,
            goal_half_height: 64.0,
            goal_depth: 30.0,
            kickoff_radius: 75.0,
            goalpost_radius: 8.0,

            player_radius: 15.0,
            player_inv_mass: 0.5,
            player_damping: 0.96,
            player_b_coef: 0.5,
            player_accel: 0.1,
            kicking_accel: 0.07,
            kicking_damping: 0.96,
            kick_strength: 5.0,
            kick_margin: 4.0,
            kick_cooldown_ticks: 12,

            ball_radius: 10.0,
            ball_inv_mass: 1.0,
            ball_damping: 0.99,
            ball_b_coef: 0.5,

            collision_iterations: 3,
            goal_reset_ticks: 120,       // 2 seconds at 60Hz
            match_duration_ticks: 10800, // 3 minutes at 60Hz
            score_limit: 3,
            kickoff_jitter: 0.0,

            stamina_kick_enabled: false,
            stamina_enabled: false,
            variable_kick_enabled: false,
            sprint_accel_mult: 1.35,
            sprint_drain_per_tick: 0.0045,
            move_stamina_delta_per_tick: 0.0010,
            idle_regen_per_tick: 0.0055,
            min_sprint_stamina: 0.05,
            min_fatigue_accel_mult: 0.65,
            min_fatigue_kick_mult: 0.70,
            goal_stamina_recovery: 0.40,
            kick_power_mults: [1.0, 0.40, 0.70, 1.30],
            kick_stamina_costs: [0.12, 0.04, 0.08, 0.22],

            curve_shots_enabled: false,
            magnus_coef: 0.015,
            spin_damping: 0.985,
            kick_spin_carryover: 0.25,
            wall_spin_retention: 0.50,
            wall_english_coef: 0.08,
            max_curve_stamina_cost: 0.10,
            base_max_spin_impulse: 0.65,

            player_stats_enabled: false,
            fog_of_stats: true,

            soccer_rules_enabled: false,
            goal_box_depth: 75.0,
            goal_box_half_height: 110.0,
            set_piece_barrier_radius: 100.0,
        }
    }

    /// Larger HaxBall pitch suited for 2v2 / 3v3 play.
    pub const fn big() -> Self {
        Self {
            pitch_half_width: 550.0,
            pitch_half_height: 240.0,
            outer_half_width: 600.0,
            outer_half_height: 270.0,
            goal_half_height: 80.0,
            goal_depth: 35.0,
            kickoff_radius: 80.0,
            goalpost_radius: 8.0,
            ..Self::classic()
        }
    }

    /// Huge HaxBall pitch suited for 4v4 / 5v5 / 6v6 play.
    pub const fn huge() -> Self {
        Self {
            pitch_half_width: 750.0,
            pitch_half_height: 320.0,
            outer_half_width: 810.0,
            outer_half_height: 360.0,
            goal_half_height: 105.0,
            goal_depth: 40.0,
            kickoff_radius: 100.0,
            goalpost_radius: 8.0,
            goal_box_depth: 90.0,
            goal_box_half_height: 145.0,
            set_piece_barrier_radius: 115.0,
            ..Self::classic()
        }
    }

    /// Full 11v11 outdoor soccer pitch (`2400×1200` playable field, `270`-unit goals)
    /// with outdoor soccer rules (offside, throw-ins, corner kicks, goal kicks, and
    /// hard-enforced `150`-unit opposing-player free-kick barriers).
    ///
    /// Stamina rates are kept identical to 5v5 (`classic()`/`huge()`) so coaches must
    /// manage positional structure and stamina strategically across the full field.
    pub const fn soccer() -> Self {
        Self {
            pitch_half_width: 1200.0,
            pitch_half_height: 600.0,
            outer_half_width: 1280.0,
            outer_half_height: 680.0,
            goal_half_height: 135.0,
            goal_depth: 50.0,
            kickoff_radius: 150.0,
            goalpost_radius: 8.0,
            match_duration_ticks: 32_400, // 9 minutes at 60Hz
            soccer_rules_enabled: true,
            goal_box_depth: 110.0,
            goal_box_half_height: 190.0,
            set_piece_barrier_radius: 150.0,
            ..Self::classic()
        }
    }

    /// Look up a stadium preset by name (`"classic"`, `"big"`, `"huge"`, or `"soccer"`).
    pub fn from_preset(name: &str) -> Self {
        match name {
            "big" | "Big" | "BIG" => Self::big(),
            "huge" | "Huge" | "HUGE" => Self::huge(),
            "soccer" | "Soccer" | "SOCCER" | "11v11" | "full" | "Full" | "FULL" => Self::soccer(),
            _ => Self::classic(),
        }
    }

    /// Reconciles legacy `stamina_kick_enabled` and `player_stats_enabled` with the decoupled
    /// `stamina_enabled`, `variable_kick_enabled`, and `curve_shots_enabled` flags.
    pub fn sync_feature_flags(&mut self) {
        if self.stamina_kick_enabled {
            self.stamina_enabled = true;
            self.variable_kick_enabled = true;
        }
        // Legacy `v4` compatibility: enabling `player_stats_enabled` alone without any
        // mechanic flag defaults to enabling stamina + variable kick (matching `v4`).
        if self.player_stats_enabled
            && !self.stamina_enabled
            && !self.variable_kick_enabled
            && !self.curve_shots_enabled
        {
            self.stamina_enabled = true;
            self.variable_kick_enabled = true;
        }
        self.stamina_kick_enabled = self.stamina_enabled && self.variable_kick_enabled;
    }

    /// Returns the active zero-sum stat dimensions corresponding to the enabled mechanics.
    #[inline]
    pub const fn active_stat_features(&self) -> ActiveStatFeatures {
        ActiveStatFeatures {
            stamina_enabled: self.stamina_enabled,
            variable_kick_enabled: self.variable_kick_enabled,
            curve_shots_enabled: self.curve_shots_enabled,
        }
    }
}

impl Default for StadiumConfig {
    fn default() -> Self {
        Self::classic()
    }
}

/// Fixed-capacity static geometry generated from a `StadiumConfig`.
#[derive(Clone, Debug, PartialEq)]
pub struct StadiumGeometry {
    /// Four static goalpost anchor discs (`inv_mass = 0`).
    pub goalposts: [Disk; 4],
    /// Pitch walls (ball-only), goal nets (ball + players), and kickoff barriers.
    pub segments: [Segment; 16],
    /// Outer arena planes bounding players and ball.
    pub planes: [Plane; 4],
}

impl StadiumGeometry {
    pub fn from_config(cfg: &StadiumConfig) -> Self {
        let pw = cfg.pitch_half_width;
        let ph = cfg.pitch_half_height;
        let ow = cfg.outer_half_width;
        let oh = cfg.outer_half_height;
        let gh = cfg.goal_half_height;
        let gd = cfg.goal_depth;
        let kr = cfg.kickoff_radius;

        let make_post = |x: f32, y: f32| Disk {
            pos: Vec2::new(x, y),
            vel: Vec2::ZERO,
            radius: cfg.goalpost_radius,
            inv_mass: 0.0,
            damping: 1.0,
            b_coef: 0.5,
            c_group: collision_flags::WALL,
            c_mask: collision_flags::BALL | collision_flags::RED | collision_flags::BLUE,
            omega: 0.0,
        };

        let goalposts = [
            make_post(-pw, -gh),
            make_post(-pw, gh),
            make_post(pw, -gh),
            make_post(pw, gh),
        ];

        // In outdoor soccer mode, pitch boundary walls do NOT bounce the ball so it can
        // roll out of bounds across sidelines and goal lines (triggering throw-ins, corners,
        // or goal kicks). Goalposts, goal nets, kickoff barriers, and outer planes stay active.
        let ball_wall_mask = if cfg.soccer_rules_enabled {
            0
        } else {
            collision_flags::BALL
        };
        let net_mask = collision_flags::BALL | collision_flags::RED | collision_flags::BLUE;
        let ko_mask = collision_flags::RED | collision_flags::BLUE;

        let segments = [
            // --- Ball-only pitch boundary walls (players can step slightly onto the apron) ---
            // 0: Top sideline
            Segment::straight(
                Vec2::new(-pw, -ph),
                Vec2::new(pw, -ph),
                1.0,
                collision_flags::WALL,
                ball_wall_mask,
            ),
            // 1: Bottom sideline
            Segment::straight(
                Vec2::new(-pw, ph),
                Vec2::new(pw, ph),
                1.0,
                collision_flags::WALL,
                ball_wall_mask,
            ),
            // 2: Left endline (above goal)
            Segment::straight(
                Vec2::new(-pw, -ph),
                Vec2::new(-pw, -gh),
                1.0,
                collision_flags::WALL,
                ball_wall_mask,
            ),
            // 3: Left endline (below goal)
            Segment::straight(
                Vec2::new(-pw, gh),
                Vec2::new(-pw, ph),
                1.0,
                collision_flags::WALL,
                ball_wall_mask,
            ),
            // 4: Right endline (above goal)
            Segment::straight(
                Vec2::new(pw, -ph),
                Vec2::new(pw, -gh),
                1.0,
                collision_flags::WALL,
                ball_wall_mask,
            ),
            // 5: Right endline (below goal)
            Segment::straight(
                Vec2::new(pw, gh),
                Vec2::new(pw, ph),
                1.0,
                collision_flags::WALL,
                ball_wall_mask,
            ),
            // --- Left goal net (low restitution so ball settles in net) ---
            // 6: Left net top
            Segment::straight(
                Vec2::new(-pw, -gh),
                Vec2::new(-pw - gd, -gh),
                0.1,
                collision_flags::WALL,
                net_mask,
            ),
            // 7: Left net back
            Segment::straight(
                Vec2::new(-pw - gd, -gh),
                Vec2::new(-pw - gd, gh),
                0.1,
                collision_flags::WALL,
                net_mask,
            ),
            // 8: Left net bottom
            Segment::straight(
                Vec2::new(-pw - gd, gh),
                Vec2::new(-pw, gh),
                0.1,
                collision_flags::WALL,
                net_mask,
            ),
            // --- Right goal net ---
            // 9: Right net top
            Segment::straight(
                Vec2::new(pw, -gh),
                Vec2::new(pw + gd, -gh),
                0.1,
                collision_flags::WALL,
                net_mask,
            ),
            // 10: Right net back
            Segment::straight(
                Vec2::new(pw + gd, -gh),
                Vec2::new(pw + gd, gh),
                0.1,
                collision_flags::WALL,
                net_mask,
            ),
            // 11: Right net bottom
            Segment::straight(
                Vec2::new(pw + gd, gh),
                Vec2::new(pw, gh),
                0.1,
                collision_flags::WALL,
                net_mask,
            ),
            // --- Kickoff barriers ---
            // 12: Top midline (active for both KickoffRed and KickoffBlue)
            Segment::straight(
                Vec2::new(0.0, -oh),
                Vec2::new(0.0, -kr),
                0.1,
                collision_flags::RED_KO | collision_flags::BLUE_KO,
                ko_mask,
            ),
            // 13: Bottom midline (active for both KickoffRed and KickoffBlue)
            Segment::straight(
                Vec2::new(0.0, kr),
                Vec2::new(0.0, oh),
                0.1,
                collision_flags::RED_KO | collision_flags::BLUE_KO,
                ko_mask,
            ),
            // 14: Right semicircle of center circle (active during KickoffRed so Red can enter center circle and Blue cannot)
            Segment::circular_arc(
                Vec2::new(0.0, -kr),
                Vec2::new(0.0, kr),
                ArcGeometry::from_endpoints(
                    Vec2::new(0.0, -kr),
                    Vec2::new(0.0, kr),
                    Vec2::ZERO,
                    kr,
                    Vec2::new(kr, 0.0),
                ),
                0.1,
                collision_flags::RED_KO,
                ko_mask,
            ),
            // 15: Left semicircle of center circle (active during KickoffBlue so Blue can enter center circle and Red cannot)
            Segment::circular_arc(
                Vec2::new(0.0, -kr),
                Vec2::new(0.0, kr),
                ArcGeometry::from_endpoints(
                    Vec2::new(0.0, -kr),
                    Vec2::new(0.0, kr),
                    Vec2::ZERO,
                    kr,
                    Vec2::new(-kr, 0.0),
                ),
                0.1,
                collision_flags::BLUE_KO,
                ko_mask,
            ),
        ];

        // Outer boundary planes (valid region: dot(pos, normal) >= dist + radius)
        let planes = [
            // Left outer wall: x >= -ow + r
            Plane {
                normal: Vec2::new(1.0, 0.0),
                dist: -ow,
                b_coef: 0.1,
                c_group: collision_flags::WALL,
                c_mask: net_mask,
            },
            // Right outer wall: -x >= -ow + r  =>  x <= ow - r
            Plane {
                normal: Vec2::new(-1.0, 0.0),
                dist: -ow,
                b_coef: 0.1,
                c_group: collision_flags::WALL,
                c_mask: net_mask,
            },
            // Top outer wall: y >= -oh + r
            Plane {
                normal: Vec2::new(0.0, 1.0),
                dist: -oh,
                b_coef: 0.1,
                c_group: collision_flags::WALL,
                c_mask: net_mask,
            },
            // Bottom outer wall: -y >= -oh + r  =>  y <= oh - r
            Plane {
                normal: Vec2::new(0.0, -1.0),
                dist: -oh,
                b_coef: 0.1,
                c_group: collision_flags::WALL,
                c_mask: net_mask,
            },
        ];

        Self {
            goalposts,
            segments,
            planes,
        }
    }
}
