//! Core entity types, input bitmasks, collision groups, and game phases.

use crate::math::{Vec2, INV_SQRT_2};

/// Maximum number of players supported in fixed-size state arrays (up to 6v6).
pub const MAX_PLAYERS: usize = 12;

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

/// 1-byte bitmask representing all possible player actions on a single tick.
#[repr(transparent)]
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct PlayerInput(pub u8);

impl PlayerInput {
    pub const NONE: u8 = 0;
    pub const UP: u8 = 1 << 0;
    pub const DOWN: u8 = 1 << 1;
    pub const LEFT: u8 = 1 << 2;
    pub const RIGHT: u8 = 1 << 3;
    pub const KICK: u8 = 1 << 4;
    /// Bit 5: Sprint modifier (only active when `StadiumConfig::stamina_kick_enabled` is true).
    pub const SPRINT: u8 = 1 << 5;
    /// Bits 6..=7: 2-bit kick power tier (only active when `stamina_kick_enabled` is true).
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
        Self(bits)
    }

    #[inline]
    pub const fn has(self, flag: u8) -> bool {
        (self.0 & flag) != 0
    }

    /// Returns true if the sprint bit (bit 5) is set.
    #[inline]
    pub const fn is_sprinting(self) -> bool {
        self.has(Self::SPRINT)
    }

    /// Returns the 2-bit kick power tier (`0..=3`: Standard, Soft, Medium, Power).
    #[inline]
    pub const fn kick_power_tier(self) -> u8 {
        (self.0 & Self::KICK_POWER_MASK) >> Self::KICK_POWER_SHIFT
    }

    /// Constructs a `PlayerInput` with explicit kick power tier (`0..=3`) applied to base bits.
    #[inline]
    pub const fn with_kick_power(base_bits: u8, tier: u8) -> Self {
        Self((base_bits & !Self::KICK_POWER_MASK) | ((tier & 0b11) << Self::KICK_POWER_SHIFT))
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
}

/// Normalized zero-sum player stat weights in `[-1.0, +1.0]^5`.
///
/// Positive weights buff an attribute above baseline; negative weights trade off
/// an equal amount elsewhere so `cruise + sprint + kick + stamina + regen == 0.0`.
#[repr(C)]
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct StatWeights {
    pub cruise: f32,
    pub sprint: f32,
    pub kick: f32,
    pub stamina: f32,
    pub regen: f32,
}

/// Validated per-player physical attributes derived from `StatWeights`.
///
/// Scaled proportionally to the engine's `0.0..=1.0` stamina model so `0.0` weights
/// match baseline `--stamina-kick` (`tournament_v3`) physics bit-for-bit.
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct PlayerAttributes {
    pub cruise_accel: f32,
    pub sprint_mult: f32,
    pub max_kick_strength: f32,
    pub max_stamina: f32,
    pub stamina_regen_max: f32,
}

impl Default for PlayerAttributes {
    fn default() -> Self {
        Self {
            cruise_accel: 0.100,
            sprint_mult: 1.35,
            max_kick_strength: 5.0,
            max_stamina: 1.0,
            stamina_regen_max: 0.0055,
        }
    }
}

impl StatWeights {
    /// Compound sprint acceleration product ceiling (`0.195` => max sprint speed `4.68 u/tick`).
    pub const MAX_COMPOUND_SPRINT_ACCEL: f32 = 0.195;

    /// Deterministically sanitizes non-finite values, clamps to `[-1.0, 1.0]`, and
    /// projects onto the zero-sum hyperplane (`sum == 0.0` within `1e-4`).
    pub fn normalized(self) -> Self {
        let mut w = [
            if self.cruise.is_finite() {
                self.cruise.clamp(-1.0, 1.0)
            } else {
                0.0
            },
            if self.sprint.is_finite() {
                self.sprint.clamp(-1.0, 1.0)
            } else {
                0.0
            },
            if self.kick.is_finite() {
                self.kick.clamp(-1.0, 1.0)
            } else {
                0.0
            },
            if self.stamina.is_finite() {
                self.stamina.clamp(-1.0, 1.0)
            } else {
                0.0
            },
            if self.regen.is_finite() {
                self.regen.clamp(-1.0, 1.0)
            } else {
                0.0
            },
        ];

        // Exact water-filling projection onto {w in [-1, 1]^5 : sum(w) == 0}.
        for _ in 0..5 {
            let sum: f32 = w.iter().sum();
            if sum.abs() <= 1e-4 {
                break;
            }
            let active_count = w
                .iter()
                .filter(|&&v| (sum > 0.0 && v > -1.0) || (sum < 0.0 && v < 1.0))
                .count();
            if active_count == 0 {
                break;
            }
            let delta = sum / (active_count as f32);
            for val in &mut w {
                if (sum > 0.0 && *val > -1.0) || (sum < 0.0 && *val < 1.0) {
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
        }
    }

    /// Maps normalized zero-sum weights piecewise-linearly to validated `PlayerAttributes`,
    /// enforcing the compound sprint velocity safety clamp (`cruise_accel * sprint_mult <= 0.195`).
    pub fn to_validated_attributes(self) -> PlayerAttributes {
        let n = self.normalized();
        let map_piecewise = |weight: f32, min: f32, base: f32, max: f32| -> f32 {
            if weight >= 0.0 {
                base + weight * (max - base)
            } else {
                base + weight * (base - min)
            }
        };

        let cruise_accel = map_piecewise(n.cruise, 0.080, 0.100, 0.125);
        let mut sprint_mult = map_piecewise(n.sprint, 1.20, 1.35, 1.60);

        if cruise_accel * sprint_mult > Self::MAX_COMPOUND_SPRINT_ACCEL {
            sprint_mult = (Self::MAX_COMPOUND_SPRINT_ACCEL / cruise_accel).max(1.20);
        }

        PlayerAttributes {
            cruise_accel,
            sprint_mult,
            max_kick_strength: map_piecewise(n.kick, 4.0, 5.0, 7.2),
            max_stamina: map_piecewise(n.stamina, 0.80, 1.00, 1.25),
            stamina_regen_max: map_piecewise(n.regen, 0.0040, 0.0055, 0.0085),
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
    pub ball: EntityObservation,
    pub active_players: usize,
    pub players: [PlayerObservation; MAX_PLAYERS],
}
