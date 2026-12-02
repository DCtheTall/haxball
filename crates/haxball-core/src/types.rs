//! Core entity types, input bitmasks, collision groups, and game phases.

use crate::math::{Vec2, INV_SQRT_2};

/// Maximum number of players supported in fixed-size state arrays (up to 11v11 full soccer).
pub const MAX_PLAYERS: usize = 22;

/// Collision group and mask bitflags matching HaxBall semantics.
pub mod collision_flags {
    pub const BALL: u32 = 1 << 0;
    pub const RED: u32 = 1 << 1;
    pub const BLUE: u32 = 1 << 2;
    pub const RED_KO: u32 = 1 << 3;
    pub const BLUE_KO: u32 = 1 << 4;
    pub const WALL: u32 = 1 << 5;
    pub const ALL: u32 = 0xFFFF_FFFF;

    /// Returns true if two entities collide based on their group/mask bitflags.
    #[inline]
    pub const fn masks_collide(g1: u32, m1: u32, g2: u32, m2: u32) -> bool {
        (g1 & m2) != 0 && (g2 & m1) != 0
    }
}

/// Per-player action on a single tick: 1-byte button bitmask + optional signed curve (`-100..=100`).
#[repr(C)]
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct PlayerInput {
    pub buttons: u8,
    /// Signed curve request in `-100..=100` (only active when `StadiumConfig::curve_shots_enabled` is true).
    pub kick_curve: i8,
}

impl PlayerInput {
    pub const NONE: u8 = 0;
    pub const UP: u8 = 1 << 0;
    pub const DOWN: u8 = 1 << 1;
    pub const LEFT: u8 = 1 << 2;
    pub const RIGHT: u8 = 1 << 3;
    pub const KICK: u8 = 1 << 4;
    /// Bit 5: Sprint modifier (only active when `StadiumConfig::stamina_enabled` is true).
    pub const SPRINT: u8 = 1 << 5;
    /// Bits 6..=7: 2-bit kick power tier (only active when `StadiumConfig::variable_kick_enabled` is true).
    pub const KICK_POWER_SHIFT: u8 = 6;
    pub const KICK_POWER_MASK: u8 = 0b11 << Self::KICK_POWER_SHIFT;

    /// Kick power tier `00` (default for legacy bots): Standard `1.00x`.
    pub const KICK_POWER_STANDARD: u8 = 0;
    /// Kick power tier `01`: Soft / touch pass (`0.40x`).
    pub const KICK_POWER_SOFT: u8 = 1;
    /// Kick power tier `10`: Medium / driven pass (`0.70x`).
    pub const KICK_POWER_MEDIUM: u8 = 2;
    /// Kick power tier `11`: Power / rocket shot (`1.30x`).
    pub const KICK_POWER_POWER: u8 = 3;

    #[inline]
    pub const fn new(bits: u8) -> Self {
        Self {
            buttons: bits,
            kick_curve: 0,
        }
    }

    /// Constructs a `PlayerInput` with button bits and a signed curve request in `-100..=100`.
    #[inline]
    pub const fn with_curve(bits: u8, kick_curve: i8) -> Self {
        Self {
            buttons: bits,
            kick_curve,
        }
    }

    #[inline]
    pub const fn has(self, flag: u8) -> bool {
        (self.buttons & flag) != 0
    }

    /// Returns true if the sprint bit (bit 5) is set.
    #[inline]
    pub const fn is_sprinting(self) -> bool {
        self.has(Self::SPRINT)
    }

    /// Returns the 2-bit kick power tier (`0..=3`: Standard, Soft, Medium, Power).
    #[inline]
    pub const fn kick_power_tier(self) -> u8 {
        (self.buttons & Self::KICK_POWER_MASK) >> Self::KICK_POWER_SHIFT
    }

    /// Constructs a `PlayerInput` with explicit kick power tier (`0..=3`) applied to base bits.
    #[inline]
    pub const fn with_kick_power(base_bits: u8, tier: u8) -> Self {
        Self {
            buttons: (base_bits & !Self::KICK_POWER_MASK)
                | ((tier & 0b11) << Self::KICK_POWER_SHIFT),
            kick_curve: 0,
        }
    }

    /// Constructs a `PlayerInput` with explicit kick power tier (`0..=3`) and signed curve (`-100..=100`).
    #[inline]
    pub const fn with_kick_power_and_curve(base_bits: u8, tier: u8, kick_curve: i8) -> Self {
        Self {
            buttons: (base_bits & !Self::KICK_POWER_MASK)
                | ((tier & 0b11) << Self::KICK_POWER_SHIFT),
            kick_curve,
        }
    }

    /// Computes normalized movement direction vector (Y-down screen coordinates: UP is -Y).
    #[inline]
    pub fn move_dir(self) -> Vec2 {
        let mut x = 0.0_f32;
        let mut y = 0.0_f32;

        if self.has(Self::LEFT) {
            x -= 1.0;
        }
        if self.has(Self::RIGHT) {
            x += 1.0;
        }
        if self.has(Self::UP) {
            y -= 1.0;
        }
        if self.has(Self::DOWN) {
            y += 1.0;
        }

        if x != 0.0 && y != 0.0 {
            Vec2::new(x * INV_SQRT_2, y * INV_SQRT_2)
        } else {
            Vec2::new(x, y)
        }
    }
}

/// Dynamic or static circular entity (players, ball, goalposts).
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Disk {
    pub pos: Vec2,
    pub vel: Vec2,
    pub radius: f32,
    pub inv_mass: f32,
    pub damping: f32,
    pub b_coef: f32,
    pub c_group: u32,
    pub c_mask: u32,
    /// Angular velocity in `[-1.0, +1.0]` (used by the ball when `curve_shots_enabled` is true).
    pub omega: f32,
}

impl Default for Disk {
    fn default() -> Self {
        Self {
            pos: Vec2::ZERO,
            vel: Vec2::ZERO,
            radius: 10.0,
            inv_mass: 1.0,
            damping: 0.99,
            b_coef: 0.5,
            c_group: 0,
            c_mask: 0,
            omega: 0.0,
        }
    }
}

/// Precomputed circular arc geometry for trig-free deterministic runtime collision.
///
/// `u0` and `u1` are oriented such that any point `p` inside the arc angular wedge
/// satisfies `cross(u0, p - center) >= 0.0 && cross(p - center, u1) >= 0.0` (for arc angle <= 180°).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ArcGeometry {
    pub center: Vec2,
    pub radius: f32,
    /// Vector from `center` to the CCW-start endpoint.
    pub u0: Vec2,
    /// Vector from `center` to the CCW-end endpoint.
    pub u1: Vec2,
    /// Unit vector from `center` toward the midpoint of the arc (fallback when `p == center`).
    pub mid_dir: Vec2,
}

impl ArcGeometry {
    /// Constructs precomputed arc geometry from endpoints, center, radius, and a point on the bulge side.
    pub fn from_endpoints(
        v0: Vec2,
        v1: Vec2,
        center: Vec2,
        radius: f32,
        bulge_point: Vec2,
    ) -> Self {
        let mut u0 = v0 - center;
        let mut u1 = v1 - center;
        let bulge_vec = bulge_point - center;

        // Orient (u0, u1) so that cross(u0, bulge_vec) >= 0 and cross(bulge_vec, u1) >= 0.
        if u0.cross(bulge_vec) < 0.0 {
            core::mem::swap(&mut u0, &mut u1);
        }

        let mid_dir = bulge_vec.normalize_or_zero();
        Self {
            center,
            radius,
            u0,
            u1,
            mid_dir,
        }
    }
}

/// Arena wall, goal net, or kickoff barrier segment (straight or circular arc).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Segment {
    pub v0: Vec2,
    pub v1: Vec2,
    pub b_coef: f32,
    pub c_group: u32,
    pub c_mask: u32,
    pub arc: Option<ArcGeometry>,
}

impl Segment {
    /// Creates a straight collision segment.
    pub const fn straight(v0: Vec2, v1: Vec2, b_coef: f32, c_group: u32, c_mask: u32) -> Self {
        Self {
            v0,
            v1,
            b_coef,
            c_group,
            c_mask,
            arc: None,
        }
    }

    /// Creates a circular arc segment from `v0` to `v1` using precomputed `ArcGeometry`.
    pub const fn circular_arc(
        v0: Vec2,
        v1: Vec2,
        arc: ArcGeometry,
        b_coef: f32,
        c_group: u32,
        c_mask: u32,
    ) -> Self {
        Self {
            v0,
            v1,
            b_coef,
            c_group,
            c_mask,
            arc: Some(arc),
        }
    }
}

/// Infinite half-space boundary plane: valid region is `dot(pos, normal) >= dist + radius`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Plane {
    pub normal: Vec2,
    pub dist: f32,
    pub b_coef: f32,
    pub c_group: u32,
    pub c_mask: u32,
}

#[repr(u8)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GamePhase {
    KickoffRed = 0,
    KickoffBlue = 1,
    Playing = 2,
    GoalScored = 3,
    Finished = 4,
    /// Outdoor soccer set piece (throw-in, corner kick, goal kick, or offside free kick) for Red.
    SetPieceRed = 5,
    /// Outdoor soccer set piece for Blue.
    SetPieceBlue = 6,
}

/// Type of outdoor soccer set piece currently active (when `phase` is `SetPieceRed`/`SetPieceBlue`).
#[repr(u8)]
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum SetPieceKind {
    #[default]
    None = 0,
    ThrowIn = 1,
    CornerKick = 2,
    GoalKick = 3,
    OffsideFreeKick = 4,
}

/// Team identifier (0 = Red / Left, 1 = Blue / Right).
#[repr(u8)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Team {
    Red = 0,
    Blue = 1,
}

/// Read-only observation of a single disc entity.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct EntityObservation {
    pub x: f32,
    pub y: f32,
    pub vx: f32,
    pub vy: f32,
    pub radius: f32,
    /// Angular velocity in `[-1.0, +1.0]` (`0.0` when `curve_shots_enabled` is false).
    pub omega: f32,
}

/// Which mechanic flags are active when projecting zero-sum `StatWeights`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ActiveStatFeatures {
    pub stamina_enabled: bool,
    pub variable_kick_enabled: bool,
    pub curve_shots_enabled: bool,
}

impl ActiveStatFeatures {
    /// Legacy `v4` feature set (`stamina` + `variable_kick`, no `curve_shots`).
    pub const fn legacy_v4() -> Self {
        Self {
            stamina_enabled: true,
            variable_kick_enabled: true,
            curve_shots_enabled: false,
        }
    }

    /// Returns `true` if at least one tunable mechanic besides base `cruise` is active.
    #[inline]
    pub const fn has_tradeoff_dimension(self) -> bool {
        self.stamina_enabled || self.variable_kick_enabled || self.curve_shots_enabled
    }

    /// Boolean mask of which of the 6 weights `[cruise, sprint, kick, stamina, regen, finesse]` are active.
    #[inline]
    pub const fn mask(self) -> [bool; 6] {
        [
            true,                       // cruise (always active)
            self.stamina_enabled,       // sprint
            self.variable_kick_enabled, // kick
            self.stamina_enabled,       // stamina
            self.stamina_enabled,       // regen
            self.curve_shots_enabled,   // finesse
        ]
    }
}

/// Normalized zero-sum player stat weights in `[-1.0, +1.0]^6`.
///
/// Only dimensions enabled by the active mechanic flags participate in the zero-sum
/// hyperplane (`sum(active_weights) == 0.0`); inactive dimensions are forced to `0.0`.
#[repr(C)]
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct StatWeights {
    pub cruise: f32,
    pub sprint: f32,
    pub kick: f32,
    pub stamina: f32,
    pub regen: f32,
    pub finesse: f32,
}

/// Validated per-player physical attributes derived from `StatWeights`.
///
/// Scaled proportionally to the engine's `0.0..=1.0` stamina model so `0.0` weights
/// match baseline physics bit-for-bit.
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct PlayerAttributes {
    pub cruise_accel: f32,
    pub sprint_mult: f32,
    pub max_kick_strength: f32,
    pub max_stamina: f32,
    pub stamina_regen_max: f32,
    /// Peak angular velocity impulse imparted at `|kick_curve| = 100` (`0.35..=1.00`, base `0.65`).
    pub max_spin_impulse: f32,
    /// Stamina cost multiplier for curve shots when `stamina_enabled` is true (`0.70..=1.30`, base `1.00`).
    pub curve_stamina_cost_mult: f32,
}

impl Default for PlayerAttributes {
    fn default() -> Self {
        Self {
            cruise_accel: 0.100,
            sprint_mult: 1.35,
            max_kick_strength: 5.0,
            max_stamina: 1.0,
            stamina_regen_max: 0.0055,
            max_spin_impulse: 0.65,
            curve_stamina_cost_mult: 1.0,
        }
    }
}

impl StatWeights {
    /// Compound sprint acceleration product ceiling (`0.195` => max sprint speed `4.68 u/tick`).
    pub const MAX_COMPOUND_SPRINT_ACCEL: f32 = 0.195;

    /// Deterministically sanitizes non-finite values, clamps to `[-1.0, 1.0]`, and
    /// projects onto the legacy 5-stat zero-sum hyperplane (`v4` compatibility).
    pub fn normalized(self) -> Self {
        self.normalized_for_features(ActiveStatFeatures::legacy_v4())
    }

    /// Deterministically sanitizes non-finite values, zeros inactive dimensions, clamps active
    /// dimensions to `[-1.0, 1.0]`, and projects active weights onto `sum == 0.0` within `1e-4`.
    pub fn normalized_for_features(self, features: ActiveStatFeatures) -> Self {
        if !features.has_tradeoff_dimension() {
            return Self::default();
        }
        let active = features.mask();
        let sanitize = |v: f32, is_active: bool| -> f32 {
            if is_active && v.is_finite() {
                v.clamp(-1.0, 1.0)
            } else {
                0.0
            }
        };
        let mut w = [
            sanitize(self.cruise, active[0]),
            sanitize(self.sprint, active[1]),
            sanitize(self.kick, active[2]),
            sanitize(self.stamina, active[3]),
            sanitize(self.regen, active[4]),
            sanitize(self.finesse, active[5]),
        ];

        // Exact water-filling projection onto {w_active in [-1, 1]^k : sum(w_active) == 0}.
        for _ in 0..6 {
            let sum: f32 = w.iter().sum();
            if sum.abs() <= 1e-4 {
                break;
            }
            let active_count = w
                .iter()
                .enumerate()
                .filter(|&(idx, &v)| {
                    active[idx] && ((sum > 0.0 && v > -1.0) || (sum < 0.0 && v < 1.0))
                })
                .count();
            if active_count == 0 {
                break;
            }
            let delta = sum / (active_count as f32);
            for (idx, val) in w.iter_mut().enumerate() {
                if active[idx] && ((sum > 0.0 && *val > -1.0) || (sum < 0.0 && *val < 1.0)) {
                    *val = (*val - delta).clamp(-1.0, 1.0);
                }
            }
        }

        Self {
            cruise: w[0],
            sprint: w[1],
            kick: w[2],
            stamina: w[3],
            regen: w[4],
            finesse: w[5],
        }
    }

    /// Maps normalized zero-sum weights piecewise-linearly to validated `PlayerAttributes`
    /// using the legacy `v4` 5-stat feature set.
    pub fn to_validated_attributes(self) -> PlayerAttributes {
        self.to_validated_attributes_for_features(ActiveStatFeatures::legacy_v4())
    }

    /// Maps normalized zero-sum weights piecewise-linearly to validated `PlayerAttributes`
    /// for the active mechanic feature set, enforcing the compound sprint velocity safety clamp.
    pub fn to_validated_attributes_for_features(
        self,
        features: ActiveStatFeatures,
    ) -> PlayerAttributes {
        let n = self.normalized_for_features(features);
        let map_piecewise = |weight: f32, min: f32, base: f32, max: f32| -> f32 {
            if weight >= 0.0 {
                base + weight * (max - base)
            } else {
                base + weight * (base - min)
            }
        };

        let cruise_accel = map_piecewise(n.cruise, 0.080, 0.100, 0.125);
        let mut sprint_mult = if features.stamina_enabled {
            map_piecewise(n.sprint, 1.20, 1.35, 1.60)
        } else {
            1.35
        };

        if cruise_accel * sprint_mult > Self::MAX_COMPOUND_SPRINT_ACCEL {
            sprint_mult = (Self::MAX_COMPOUND_SPRINT_ACCEL / cruise_accel).max(1.20);
        }

        let max_kick_strength = if features.variable_kick_enabled {
            map_piecewise(n.kick, 4.0, 5.0, 7.2)
        } else {
            5.0
        };
        let max_stamina = if features.stamina_enabled {
            map_piecewise(n.stamina, 0.80, 1.00, 1.25)
        } else {
            1.0
        };
        let stamina_regen_max = if features.stamina_enabled {
            map_piecewise(n.regen, 0.0040, 0.0055, 0.0085)
        } else {
            0.0055
        };
        let max_spin_impulse = if features.curve_shots_enabled {
            map_piecewise(n.finesse, 0.35, 0.65, 1.00)
        } else {
            0.65
        };
        let curve_stamina_cost_mult = if features.curve_shots_enabled && features.stamina_enabled {
            // Higher finesse lowers stamina surcharge (`+1.0 -> 0.70x`, `0.0 -> 1.00x`, `-1.0 -> 1.30x`).
            map_piecewise(-n.finesse, 0.70, 1.00, 1.30)
        } else {
            1.0
        };

        PlayerAttributes {
            cruise_accel,
            sprint_mult,
            max_kick_strength,
            max_stamina,
            stamina_regen_max,
            max_spin_impulse,
            curve_stamina_cost_mult,
        }
    }
}

/// Read-only observation of a player.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct PlayerObservation {
    pub id: u8,
    pub team: Team,
    pub x: f32,
    pub y: f32,
    pub vx: f32,
    pub vy: f32,
    pub radius: f32,
    pub is_kicking: bool,
    pub kick_cooldown: u8,
    pub kick_flash: u8,
    /// Current stamina in `0.0..=max_stamina` (always `1.0` when `stamina_kick_enabled` is false).
    pub stamina: f32,
    /// Player's stamina pool capacity (`1.0` unless `player_stats_enabled` is true).
    pub max_stamina: f32,
    /// Last executed kick power tier (`0..=3`: Standard, Soft, Medium, Power).
    pub last_kick_power: u8,
    /// Visual stamina activity state (`0` = normal, `1` = sprinting, `2` = jog-recovering, `3` = idle-recovering).
    pub stamina_state: u8,
    /// True if this player is currently flagged offside on the active pass (when `soccer_rules_enabled`).
    pub is_offside_flagged: bool,
    /// Validated per-player attributes (baseline defaults when `player_stats_enabled` is false).
    pub attributes: PlayerAttributes,
}

/// Sanitized read-only state snapshot exposed to bots, RL environments, and renderers.
#[derive(Clone, Debug, PartialEq)]
pub struct ObservationSnapshot {
    pub tick: u32,
    pub time_remaining_ticks: u32,
    pub phase: GamePhase,
    pub scores: [u8; 2],
    pub pitch_half_width: f32,
    pub pitch_half_height: f32,
    pub outer_half_width: f32,
    pub outer_half_height: f32,
    pub goal_half_height: f32,
    pub goal_depth: f32,
    pub kickoff_radius: f32,
    pub soccer_rules_enabled: bool,
    pub goal_box_depth: f32,
    pub goal_box_half_height: f32,
    pub set_piece_kind: SetPieceKind,
    pub set_piece_spot: [f32; 2],
    pub set_piece_barrier_radius: f32,
    /// Last team that touched the ball (`None` before first touch or after kickoff reset).
    pub last_touch_team: Option<Team>,
    /// True if the most recent restart kick was offside-exempt (ThrowIn, CornerKick, or GoalKick).
    pub no_offside_restart: bool,
    /// Slot index (`0..team_size`) restricted to taking the current set piece (e.g. `Some(0)` on GoalKick).
    pub set_piece_kicker_slot: Option<u8>,
    pub ball: EntityObservation,
    pub active_players: usize,
    pub players: [PlayerObservation; MAX_PLAYERS],
}
