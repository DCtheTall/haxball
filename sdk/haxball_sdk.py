"""Strategy-neutral Python SDK for HaxBall AI Tournaments (v9+, 5v5 & 11v11).

Upgraded with every empirical performance, kinematics, scouting, RL, and
11v11 outdoor soccer lesson from Tournaments v7 and v8:

  - **Zero-Allocation 60 FPS IPC (`run_bot`)**: Reuses `CanonicalState`,
    `BallView`, and `PlayerView` instances in-place per `match_id`, caches
    immutable `PlayerAttributes` once on `InitConfig.my_attrs`, runs
    `gc.collect(0)` cleanly on `reset_matches`, supports `orjson`
    serialization, and exposes `cfg.batch_elapsed_ms()` for budget-safe
    degradation under host load.
  - **Automatic Canonical `+X` Mirroring & Outdoor Rules (`v0.9.0`)**:
    Transparently mirrors positions, velocities, `ball.omega`, `scores`,
    `phase` flags, `last_touch_team`, `set_piece_spot`, output `inputs`
    (`MIRROR_LUT`), and output `curves` when playing Blue. Exposes engine
    `PlayerView.is_offside_flagged`, `CanonicalState.no_offside_restart`,
    `CanonicalState.set_piece_kicker_slot`, `state.offside_line_x()`, and
    `state.defensive_offside_line_x()`.
  - **Exact `crates/haxball-core` Physics & 6-Stat Resolver**: Constants,
    water-filling `normalize_stat_weights`, `resolve_player_stats` (with
    `0.195` compound sprint cap), and `validate_roster`.
  - **High-Speed Kinematics & Outdoor Geometry (`v0.9.0`)**:
    - Preallocated `BallPredictor` with interior fast-path, `stop_on_oob`,
      stateless `predict_shot_arc(..., walls=...)` (auto-disables wall banks
      under `--soccer-rules`), curve-aware `predict_outdoor_shot` (checks
      obstacles along the actual curved Magnus path), and `predict_to_x`.
    - Table-backed O(N) `time_to_intercept_traj`, `batch_time_to_intercept_traj`,
      and static `time_to_intercept`.
    - Velocity-matched `steer_to_point`, tangential `steer_around_circle`,
      and 2-stage collision-free `safe_set_piece_approach`.
    - Bounding-box-filtered multi-obstacle `lane_min_clearance`.
    - Exact Stage-2 `can_kick` and `compute_kick_velocity`.
  - **Scouting & RL / Neural Bot Primitives**:
    - Official `decode_replay_keyframe(state_b64)` for `HXB1`/`HXB2`/`HXB3`
      and `decode_input_bits(bits)`.
    - Strategy-neutral `extract_canonical_features(state, cfg)` flat normalized
      observation vector and `decode_discrete_action` for RL/neural policies.

Explicitly excluded (zero tactical bias):
  - No formations, role assignments, GK positioning heuristics, shot-selection
    logic, or default stat vectors.
"""

from __future__ import annotations

import base64
import gc
import json
import math
import struct
import sys
import time
from typing import Any, Callable, Sequence

try:
    import orjson as _orjson  # type: ignore[import-not-found]
except ImportError:
    _orjson = None

SDK_VERSION = "1.1.0"

# ---------------------------------------------------------------------------
# Input bitmasks & kick power tiers (crates/haxball-core/src/types.rs)
# ---------------------------------------------------------------------------
INPUT_NONE = 0
INPUT_UP = 1 << 0
INPUT_DOWN = 1 << 1
INPUT_LEFT = 1 << 2
INPUT_RIGHT = 1 << 3
INPUT_KICK = 1 << 4
INPUT_SPRINT = 1 << 5

KICK_POWER_SHIFT = 6
KICK_POWER_MASK = 0b11 << KICK_POWER_SHIFT

KICK_TIER_STANDARD = 0  # 1.00x impulse, 0.12 stamina
KICK_TIER_SOFT = 1      # 0.40x impulse, 0.04 stamina
KICK_TIER_MEDIUM = 2    # 0.70x impulse, 0.08 stamina
KICK_TIER_POWER = 3     # 1.30x impulse, 0.22 stamina

KICK_BITS_STANDARD = INPUT_KICK | (KICK_TIER_STANDARD << KICK_POWER_SHIFT)
KICK_BITS_SOFT = INPUT_KICK | (KICK_TIER_SOFT << KICK_POWER_SHIFT)
KICK_BITS_MEDIUM = INPUT_KICK | (KICK_TIER_MEDIUM << KICK_POWER_SHIFT)
KICK_BITS_POWER = INPUT_KICK | (KICK_TIER_POWER << KICK_POWER_SHIFT)


def make_input(bits: int = 0, kick_tier: int | None = None) -> int:
    """Apply an optional kick power tier (0..=3) onto a button bitmask."""
    out = bits & 0xFF
    if kick_tier is not None:
        out = (out & ~KICK_POWER_MASK) | ((kick_tier & 0b11) << KICK_POWER_SHIFT)
    return out


def _build_mirror_lut() -> tuple[int, ...]:
    lut = [0] * 256
    for b in range(256):
        m = b & ~(INPUT_LEFT | INPUT_RIGHT)
        if b & INPUT_LEFT:
            m |= INPUT_RIGHT
        if b & INPUT_RIGHT:
            m |= INPUT_LEFT
        lut[b] = m
    return tuple(lut)


MIRROR_LUT: tuple[int, ...] = _build_mirror_lut()

# ---------------------------------------------------------------------------
# Game phases & team IDs (crates/haxball-core/src/types.rs)
# ---------------------------------------------------------------------------
PHASE_KICKOFF_RED = 0
PHASE_KICKOFF_BLUE = 1
PHASE_PLAYING = 2
PHASE_GOAL_SCORED = 3
PHASE_FINISHED = 4
PHASE_SET_PIECE_RED = 5
PHASE_SET_PIECE_BLUE = 6

SET_PIECE_NONE = 0
SET_PIECE_THROW_IN = 1
SET_PIECE_CORNER_KICK = 2
SET_PIECE_GOAL_KICK = 3
SET_PIECE_OFFSIDE_FREE_KICK = 4

TEAM_RED = 0
TEAM_BLUE = 1

# ---------------------------------------------------------------------------
# Stadium & physics constants (crates/haxball-core/src/stadium.rs)
# ---------------------------------------------------------------------------
INV_SQRT_2 = 0.7071067811865475

HUGE_PITCH_HALF_WIDTH = 750.0
HUGE_PITCH_HALF_HEIGHT = 320.0
HUGE_OUTER_HALF_WIDTH = 810.0
HUGE_OUTER_HALF_HEIGHT = 360.0
HUGE_GOAL_HALF_HEIGHT = 105.0
HUGE_GOAL_DEPTH = 40.0
HUGE_KICKOFF_RADIUS = 100.0

SOCCER_PITCH_HALF_WIDTH = 1200.0
SOCCER_PITCH_HALF_HEIGHT = 600.0
SOCCER_OUTER_HALF_WIDTH = 1280.0
SOCCER_OUTER_HALF_HEIGHT = 680.0
SOCCER_GOAL_HALF_HEIGHT = 135.0
SOCCER_GOAL_DEPTH = 50.0
SOCCER_KICKOFF_RADIUS = 150.0
SOCCER_GOAL_BOX_DEPTH = 110.0
SOCCER_GOAL_BOX_HALF_HEIGHT = 190.0
SOCCER_SET_PIECE_BARRIER_RADIUS = 150.0
SOCCER_MATCH_DURATION_TICKS = 32400  # 9 minutes at 60Hz
GOALPOST_RADIUS = 8.0

PLAYER_RADIUS = 15.0
PLAYER_INV_MASS = 0.5
PLAYER_DAMPING = 0.96
PLAYER_B_COEF = 0.5
PLAYER_ACCEL = 0.1
KICKING_ACCEL = 0.07
KICKING_DAMPING = 0.96
KICK_STRENGTH = 5.0
KICK_MARGIN = 4.0
KICK_COOLDOWN_TICKS = 12

BALL_RADIUS = 10.0
BALL_INV_MASS = 1.0
BALL_DAMPING = 0.99
BALL_B_COEF = 0.5
COLLISION_ITERATIONS = 3

SPRINT_ACCEL_MULT = 1.35
SPRINT_DRAIN_PER_TICK = 0.0045
MOVE_STAMINA_DELTA_PER_TICK = 0.0010
IDLE_REGEN_PER_TICK = 0.0055
MIN_SPRINT_STAMINA = 0.05
MIN_FATIGUE_ACCEL_MULT = 0.65
MIN_FATIGUE_KICK_MULT = 0.70
GOAL_STAMINA_RECOVERY = 0.40
KICK_POWER_MULTS: tuple[float, float, float, float] = (1.0, 0.40, 0.70, 1.30)
KICK_STAMINA_COSTS: tuple[float, float, float, float] = (0.12, 0.04, 0.08, 0.22)

MAGNUS_COEF = 0.015
SPIN_DAMPING = 0.985
KICK_SPIN_CARRYOVER = 0.25
WALL_SPIN_RETENTION = 0.50
WALL_ENGLISH_COEF = 0.08
MAX_CURVE_STAMINA_COST = 0.10
BASE_MAX_SPIN_IMPULSE = 0.65

STAT_KEYS: tuple[str, ...] = ("cruise", "sprint", "kick", "stamina", "regen", "finesse")
MAX_COMPOUND_SPRINT_ACCEL = 0.195

# Precomputed exact geometric drift & unit-accel reach tables for `damping = 0.96`
# For a player with initial velocity `v0` and constant unit acceleration `1.0`:
#   pos(t) = pos(0) + v0 * _DRIFT_096[t] + accel * _REACH_096[t]
_MAX_TTI_TABLE = 128


def _build_kinematic_tables(damping: float, max_t: int) -> tuple[tuple[float, ...], tuple[float, ...]]:
    drift = [0.0] * (max_t + 1)
    reach = [0.0] * (max_t + 1)
    d_pow = 1.0
    d_sum = 0.0
    v_unit = 0.0
    p_unit = 0.0
    for t in range(1, max_t + 1):
        # Stage 1 adds accel, Stage 3 integrates pos += vel, Stage 5 scales vel *= damping
        d_sum += d_pow
        drift[t] = d_sum
        d_pow *= damping

        v_unit += 1.0
        p_unit += v_unit
        v_unit *= damping
        reach[t] = p_unit
    return tuple(drift), tuple(reach)


_DRIFT_096, _REACH_096 = _build_kinematic_tables(PLAYER_DAMPING, _MAX_TTI_TABLE)

# ---------------------------------------------------------------------------
# Stat weights & attribute resolution (exact mirror of StatWeights in types.rs)
# ---------------------------------------------------------------------------


class PlayerAttributes:
    """Validated per-player physical attributes matching `haxball_core::PlayerAttributes`."""

    __slots__ = (
        "cruise_accel",
        "sprint_mult",
        "max_kick_strength",
        "max_stamina",
        "stamina_regen_max",
        "max_spin_impulse",
        "curve_stamina_cost_mult",
    )

    def __init__(
        self,
        cruise_accel: float = 0.100,
        sprint_mult: float = 1.35,
        max_kick_strength: float = 5.0,
        max_stamina: float = 1.0,
        stamina_regen_max: float = 0.0055,
        max_spin_impulse: float = 0.65,
        curve_stamina_cost_mult: float = 1.0,
    ) -> None:
        self.cruise_accel = cruise_accel
        self.sprint_mult = sprint_mult
        self.max_kick_strength = max_kick_strength
        self.max_stamina = max_stamina
        self.stamina_regen_max = stamina_regen_max
        self.max_spin_impulse = max_spin_impulse
        self.curve_stamina_cost_mult = curve_stamina_cost_mult

    @classmethod
    def from_ipc_dict(cls, d: dict[str, Any] | None) -> "PlayerAttributes":
        if not d:
            return cls()
        return cls(
            cruise_accel=float(d.get("cruiseAccel", 0.100)),
            sprint_mult=float(d.get("sprintMult", 1.35)),
            max_kick_strength=float(d.get("maxKickStrength", 5.0)),
            max_stamina=float(d.get("maxStamina", 1.0)),
            stamina_regen_max=float(d.get("staminaRegenMax", 0.0055)),
            max_spin_impulse=float(d.get("maxSpinImpulse", 0.65)),
            curve_stamina_cost_mult=float(d.get("curveStaminaCostMult", 1.0)),
        )

    @property
    def max_cruise_speed(self) -> float:
        return self.cruise_accel * PLAYER_DAMPING / (1.0 - PLAYER_DAMPING)

    @property
    def max_sprint_speed(self) -> float:
        return self.cruise_accel * self.sprint_mult * PLAYER_DAMPING / (1.0 - PLAYER_DAMPING)

    def __repr__(self) -> str:
        return (
            f"PlayerAttributes(cruise_accel={self.cruise_accel:.4f}, "
            f"sprint_mult={self.sprint_mult:.4f}, "
            f"max_kick_strength={self.max_kick_strength:.3f}, "
            f"max_stamina={self.max_stamina:.3f}, "
            f"stamina_regen_max={self.stamina_regen_max:.5f}, "
            f"max_spin_impulse={self.max_spin_impulse:.3f}, "
            f"curve_stamina_cost_mult={self.curve_stamina_cost_mult:.3f})"
        )


def _map_piecewise(weight: float, vmin: float, vbase: float, vmax: float) -> float:
    if weight >= 0.0:
        return vbase + weight * (vmax - vbase)
    return vbase + weight * (vbase - vmin)


def normalize_stat_weights(
    weights: dict[str, float],
    *,
    stamina_enabled: bool = True,
    variable_kick_enabled: bool = True,
    curve_shots_enabled: bool = True,
) -> dict[str, float]:
    """Deterministically clamp and water-fill project weights onto `sum(active) == 0.0`."""
    if not (stamina_enabled or variable_kick_enabled or curve_shots_enabled):
        return {k: 0.0 for k in STAT_KEYS}

    active = (
        True,
        stamina_enabled,
        variable_kick_enabled,
        stamina_enabled,
        stamina_enabled,
        curve_shots_enabled,
    )
    w = [0.0] * 6
    for idx, key in enumerate(STAT_KEYS):
        raw = float(weights.get(key, 0.0))
        if active[idx] and math.isfinite(raw):
            w[idx] = -1.0 if raw < -1.0 else (1.0 if raw > 1.0 else raw)
        else:
            w[idx] = 0.0

    for _ in range(6):
        total = sum(w)
        if abs(total) <= 1e-4:
            break
        active_count = 0
        for idx in range(6):
            if active[idx] and ((total > 0.0 and w[idx] > -1.0) or (total < 0.0 and w[idx] < 1.0)):
                active_count += 1
        if active_count == 0:
            break
        delta = total / active_count
        for idx in range(6):
            if active[idx] and ((total > 0.0 and w[idx] > -1.0) or (total < 0.0 and w[idx] < 1.0)):
                nv = w[idx] - delta
                w[idx] = -1.0 if nv < -1.0 else (1.0 if nv > 1.0 else nv)

    return {STAT_KEYS[i]: w[i] for i in range(6)}


def resolve_player_stats(
    weights: dict[str, float],
    *,
    stamina_enabled: bool = True,
    variable_kick_enabled: bool = True,
    curve_shots_enabled: bool = True,
) -> PlayerAttributes:
    """Resolve 6-stat zero-sum weights to validated `PlayerAttributes`."""
    n = normalize_stat_weights(
        weights,
        stamina_enabled=stamina_enabled,
        variable_kick_enabled=variable_kick_enabled,
        curve_shots_enabled=curve_shots_enabled,
    )
    cruise_accel = _map_piecewise(n["cruise"], 0.080, 0.100, 0.125)
    sprint_mult = _map_piecewise(n["sprint"], 1.20, 1.35, 1.60) if stamina_enabled else 1.35
    if cruise_accel * sprint_mult > MAX_COMPOUND_SPRINT_ACCEL:
        sprint_mult = max(MAX_COMPOUND_SPRINT_ACCEL / cruise_accel, 1.20)

    max_kick_strength = _map_piecewise(n["kick"], 4.0, 5.0, 7.2) if variable_kick_enabled else 5.0
    max_stamina = _map_piecewise(n["stamina"], 0.80, 1.00, 1.25) if stamina_enabled else 1.0
    stamina_regen_max = _map_piecewise(n["regen"], 0.0040, 0.0055, 0.0085) if stamina_enabled else 0.0055
    max_spin_impulse = _map_piecewise(n["finesse"], 0.35, 0.65, 1.00) if curve_shots_enabled else 0.65
    curve_stamina_cost_mult = (
        _map_piecewise(-n["finesse"], 0.70, 1.00, 1.30)
        if (curve_shots_enabled and stamina_enabled)
        else 1.0
    )

    return PlayerAttributes(
        cruise_accel=cruise_accel,
        sprint_mult=sprint_mult,
        max_kick_strength=max_kick_strength,
        max_stamina=max_stamina,
        stamina_regen_max=stamina_regen_max,
        max_spin_impulse=max_spin_impulse,
        curve_stamina_cost_mult=curve_stamina_cost_mult,
    )


def validate_roster(
    roster: Sequence[dict[str, float]],
    team_size: int = 5,
    tol: float = 1e-3,
) -> list[dict[str, float]]:
    """Validate a team's 6-stat roster strictly and return clean JSON-serializable dicts."""
    if len(roster) != team_size:
        raise ValueError(f"Expected {team_size} players in roster, got {len(roster)}")
    cleaned: list[dict[str, float]] = []
    valid_keys = set(STAT_KEYS)
    for slot, raw in enumerate(roster):
        if not isinstance(raw, dict):
            raise ValueError(f"Roster slot {slot} must be a dict")
        extra = set(raw.keys()) - valid_keys
        if extra:
            raise ValueError(f"Roster slot {slot} has unknown stat keys: {sorted(extra)}")
        entry: dict[str, float] = {}
        total = 0.0
        for k in STAT_KEYS:
            v = float(raw.get(k, 0.0))
            if not math.isfinite(v) or v < -1.0 - 1e-6 or v > 1.0 + 1e-6:
                raise ValueError(f"Roster slot {slot} stat '{k}'={v} out of [-1.0, 1.0]")
            v = -1.0 if v < -1.0 else (1.0 if v > 1.0 else v)
            entry[k] = v
            total += v
        if abs(total) > tol:
            raise ValueError(f"Roster slot {slot} 6-stat sum={total:.5f} != 0.0 (tol={tol})")
        cleaned.append(entry)
    return cleaned


# ---------------------------------------------------------------------------
# Init config & zero-alloc canonical +X state views
# ---------------------------------------------------------------------------


class InitConfig:
    """Parsed `init` handshake configuration from `haxball-cli` with cached `my_attrs` & batch timer."""

    __slots__ = (
        "team",
        "is_blue",
        "team_size",
        "batch_size",
        "pitch_half_width",
        "pitch_half_height",
        "goal_half_height",
        "goal_depth",
        "kick_margin",
        "stamina_kick_enabled",
        "stamina_enabled",
        "variable_kick_enabled",
        "curve_shots_enabled",
        "sprint_accel_mult",
        "kick_power_mults",
        "magnus_coef",
        "spin_damping",
        "kick_spin_carryover",
        "max_curve_stamina_cost",
        "player_stats_enabled",
        "fog_of_stats",
        "soccer_rules_enabled",
        "goal_box_depth",
        "goal_box_half_height",
        "set_piece_barrier_radius",
        "my_attrs",
        "_batch_start_perf",
    )

    def __init__(self, msg: dict[str, Any], roster: Sequence[dict[str, float]] | None = None) -> None:
        self.team: int = int(msg.get("team", 0))
        self.is_blue: bool = self.team == TEAM_BLUE
        self.team_size: int = int(msg.get("teamSize", 5))
        self.batch_size: int = int(msg.get("batchSize", 1))
        self.pitch_half_width: float = float(msg.get("pitchHalfWidth", HUGE_PITCH_HALF_WIDTH))
        self.pitch_half_height: float = float(msg.get("pitchHalfHeight", HUGE_PITCH_HALF_HEIGHT))
        self.goal_half_height: float = float(msg.get("goalHalfHeight", HUGE_GOAL_HALF_HEIGHT))
        if self.pitch_half_width >= 1000.0:
            self.goal_depth: float = SOCCER_GOAL_DEPTH
        elif self.pitch_half_width >= 700.0:
            self.goal_depth = HUGE_GOAL_DEPTH
        elif self.pitch_half_width >= 500.0:
            self.goal_depth = 35.0
        else:
            self.goal_depth = 30.0
        self.kick_margin: float = float(msg.get("kickMargin", KICK_MARGIN))
        self.stamina_kick_enabled: bool = bool(msg.get("staminaKickEnabled", False))
        self.stamina_enabled: bool = bool(msg.get("staminaEnabled", self.stamina_kick_enabled))
        self.variable_kick_enabled: bool = bool(msg.get("variableKickEnabled", self.stamina_kick_enabled))
        self.curve_shots_enabled: bool = bool(msg.get("curveShotsEnabled", False))
        self.sprint_accel_mult: float = float(msg.get("sprintAccelMult", SPRINT_ACCEL_MULT))
        raw_mults = msg.get("kickPowerMults", KICK_POWER_MULTS)
        self.kick_power_mults: tuple[float, float, float, float] = (
            float(raw_mults[0]),
            float(raw_mults[1]),
            float(raw_mults[2]),
            float(raw_mults[3]),
        )
        self.magnus_coef: float = float(msg.get("magnusCoef", MAGNUS_COEF))
        self.spin_damping: float = float(msg.get("spinDamping", SPIN_DAMPING))
        self.kick_spin_carryover: float = float(msg.get("kickSpinCarryover", KICK_SPIN_CARRYOVER))
        self.max_curve_stamina_cost: float = float(msg.get("maxCurveStaminaCost", MAX_CURVE_STAMINA_COST))
        self.player_stats_enabled: bool = bool(msg.get("playerStatsEnabled", False))
        self.fog_of_stats: bool = bool(msg.get("fogOfStats", True))
        self.soccer_rules_enabled: bool = bool(msg.get("soccerRulesEnabled", False))
        self.goal_box_depth: float = float(msg.get("goalBoxDepth", SOCCER_GOAL_BOX_DEPTH if self.soccer_rules_enabled else 90.0))
        self.goal_box_half_height: float = float(msg.get("goalBoxHalfHeight", SOCCER_GOAL_BOX_HALF_HEIGHT if self.soccer_rules_enabled else 145.0))
        self.set_piece_barrier_radius: float = float(msg.get("setPieceBarrierRadius", SOCCER_SET_PIECE_BARRIER_RADIUS if self.soccer_rules_enabled else 115.0))
        self._batch_start_perf: float = 0.0

        if roster is not None and len(roster) >= self.team_size:
            self.my_attrs: tuple[PlayerAttributes, ...] = tuple(
                resolve_player_stats(
                    roster[i],
                    stamina_enabled=self.stamina_enabled,
                    variable_kick_enabled=self.variable_kick_enabled,
                    curve_shots_enabled=self.curve_shots_enabled,
                )
                for i in range(self.team_size)
            )
        else:
            self.my_attrs = tuple(PlayerAttributes() for _ in range(self.team_size))

    def batch_elapsed_ms(self) -> float:
        """Elapsed milliseconds since the current `step_batch` line was received."""
        if self._batch_start_perf == 0.0:
            return 0.0
        return (time.perf_counter() - self._batch_start_perf) * 1000.0


class BallView:
    """Canonical `+X`-attacking view of the ball."""

    __slots__ = ("x", "y", "vx", "vy", "radius", "omega")

    def __init__(
        self,
        x: float = 0.0,
        y: float = 0.0,
        vx: float = 0.0,
        vy: float = 0.0,
        radius: float = BALL_RADIUS,
        omega: float = 0.0,
    ) -> None:
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.radius = radius
        self.omega = omega

    @property
    def speed(self) -> float:
        return math.hypot(self.vx, self.vy)


class PlayerView:
    """Canonical `+X`-attacking view of a single player."""

    __slots__ = (
        "id",
        "slot",
        "team",
        "is_mine",
        "x",
        "y",
        "vx",
        "vy",
        "radius",
        "is_kicking",
        "kick_cooldown",
        "stamina",
        "max_stamina",
        "is_offside_flagged",
        "attributes",
    )

    def __init__(
        self,
        pid: int = 0,
        slot: int = 0,
        team: int = 0,
        is_mine: bool = False,
        x: float = 0.0,
        y: float = 0.0,
        vx: float = 0.0,
        vy: float = 0.0,
        radius: float = PLAYER_RADIUS,
        is_kicking: bool = False,
        kick_cooldown: int = 0,
        stamina: float = 1.0,
        max_stamina: float = 1.0,
        is_offside_flagged: bool = False,
        attributes: PlayerAttributes | None = None,
    ) -> None:
        self.id = pid
        self.slot = slot
        self.team = team
        self.is_mine = is_mine
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.radius = radius
        self.is_kicking = is_kicking
        self.kick_cooldown = kick_cooldown
        self.stamina = stamina
        self.max_stamina = max_stamina
        self.is_offside_flagged = is_offside_flagged
        self.attributes = attributes

    @property
    def speed(self) -> float:
        return math.hypot(self.vx, self.vy)

    @property
    def stamina_ratio(self) -> float:
        if self.max_stamina <= 1e-6:
            return 1.0
        r = self.stamina / self.max_stamina
        return 0.0 if r < 0.0 else (1.0 if r > 1.0 else r)

    def effective_accel(self, sprinting: bool = False) -> float:
        """Current fatigue-adjusted acceleration matching `state.rs` Stage 1."""
        base = self.attributes.cruise_accel if self.attributes is not None else PLAYER_ACCEL
        fatigue = MIN_FATIGUE_ACCEL_MULT + (1.0 - MIN_FATIGUE_ACCEL_MULT) * self.stamina_ratio
        if sprinting and self.stamina > MIN_SPRINT_STAMINA:
            sm = self.attributes.sprint_mult if self.attributes is not None else SPRINT_ACCEL_MULT
            return base * fatigue * sm
        return base * fatigue


class CanonicalState:
    """Canonical `+X`-attacking state parsed from one `IpcMatchState`.

    Supports both one-shot construction (`CanonicalState(raw, cfg)`) and
    zero-allocation in-place updates (`state.update_from_raw(raw, cfg)`).
    """

    __slots__ = (
        "match_id",
        "tick",
        "phase",
        "my_score",
        "opp_score",
        "is_our_kickoff",
        "is_opp_kickoff",
        "is_our_set_piece",
        "is_opp_set_piece",
        "set_piece_kind",
        "set_piece_spot_x",
        "set_piece_spot_y",
        "last_touch_team",
        "no_offside_restart",
        "set_piece_kicker_slot",
        "is_playing",
        "is_goal_scored",
        "is_finished",
        "ball",
        "my_players",
        "opp_players",
        "all_players",
        "is_blue",
        "_attr_cache",
    )

    def __init__(self, raw: dict[str, Any] | None, cfg: InitConfig) -> None:
        self.match_id: int = 0
        self.tick: int = 0
        self.phase: int = PHASE_PLAYING
        self.my_score: int = 0
        self.opp_score: int = 0
        self.is_our_kickoff: bool = False
        self.is_opp_kickoff: bool = False
        self.is_our_set_piece: bool = False
        self.is_opp_set_piece: bool = False
        self.set_piece_kind: int = SET_PIECE_NONE
        self.set_piece_spot_x: float = 0.0
        self.set_piece_spot_y: float = 0.0
        self.last_touch_team: int | None = None
        self.no_offside_restart: bool = False
        self.set_piece_kicker_slot: int | None = None
        self.is_playing: bool = True
        self.is_goal_scored: bool = False
        self.is_finished: bool = False
        self.is_blue: bool = cfg.is_blue
        self.ball: BallView = BallView()
        self.my_players: list[PlayerView] = []
        self.opp_players: list[PlayerView] = []
        self.all_players: list[PlayerView] = []
        self._attr_cache: dict[int, PlayerAttributes] = {}

        if raw is not None:
            self.update_from_raw(raw, cfg)

    @property
    def is_offside_exempt_restart(self) -> bool:
        """True if offside cannot be called on the active or most-recent restart."""
        return self.no_offside_restart or self.set_piece_kind in (
            SET_PIECE_THROW_IN,
            SET_PIECE_CORNER_KICK,
            SET_PIECE_GOAL_KICK,
        )

    def offside_line_x(self) -> float:
        """Exact canonical FIFA Law 11 attacking offside line `max(0.0, ball.x, second_last_opp_x)`."""
        max1 = -1e9
        max2 = -1e9
        for op in self.opp_players:
            ox = op.x
            if ox > max1:
                max2 = max1
                max1 = ox
            elif ox > max2:
                max2 = ox
        line = 0.0
        bx = self.ball.x
        if bx > line:
            line = bx
        if max2 > line:
            line = max2
        return line

    def defensive_offside_line_x(self) -> float:
        """Exact canonical defensive offside line `min(0.0, ball.x, second_last_my_x)`."""
        min1 = 1e9
        min2 = 1e9
        for mp in self.my_players:
            mx = mp.x
            if mx < min1:
                min2 = min1
                min1 = mx
            elif mx < min2:
                min2 = mx
        line = 0.0
        bx = self.ball.x
        if bx < line:
            line = bx
        if min2 < line:
            line = min2
        return line

    def update_from_raw(self, raw: dict[str, Any], cfg: InitConfig) -> None:
        """Update all fields in-place from a raw `IpcMatchState` dict (zero per-tick allocations)."""
        is_blue = cfg.is_blue
        sign = -1.0 if is_blue else 1.0

        self.match_id = int(raw["matchId"])
        self.tick = int(raw["tick"])
        phase = int(raw["phase"])
        self.phase = phase
        self.is_blue = is_blue

        scores = raw["scores"]
        if is_blue:
            self.my_score = int(scores[1])
            self.opp_score = int(scores[0])
            self.is_our_kickoff = phase == PHASE_KICKOFF_BLUE
            self.is_opp_kickoff = phase == PHASE_KICKOFF_RED
            self.is_our_set_piece = phase == PHASE_SET_PIECE_BLUE
            self.is_opp_set_piece = phase == PHASE_SET_PIECE_RED
        else:
            self.my_score = int(scores[0])
            self.opp_score = int(scores[1])
            self.is_our_kickoff = phase == PHASE_KICKOFF_RED
            self.is_opp_kickoff = phase == PHASE_KICKOFF_BLUE
            self.is_our_set_piece = phase == PHASE_SET_PIECE_RED
            self.is_opp_set_piece = phase == PHASE_SET_PIECE_BLUE

        self.set_piece_kind = int(raw.get("setPieceKind") or 0)
        sp_spot = raw.get("setPieceSpot")
        if sp_spot is not None:
            self.set_piece_spot_x = sign * float(sp_spot[0])
            self.set_piece_spot_y = float(sp_spot[1])
        else:
            self.set_piece_spot_x = 0.0
            self.set_piece_spot_y = 0.0

        raw_ltt = raw.get("lastTouchTeam")
        if raw_ltt is None:
            self.last_touch_team = None
        else:
            ltt_int = int(raw_ltt)
            self.last_touch_team = (1 - ltt_int) if is_blue else ltt_int
        self.no_offside_restart = bool(raw.get("noOffsideRestart", False))
        raw_ks = raw.get("setPieceKickerSlot")
        self.set_piece_kicker_slot = (
            (int(raw_ks) % cfg.team_size) if raw_ks is not None else None
        )

        self.is_playing = phase == PHASE_PLAYING
        self.is_goal_scored = phase == PHASE_GOAL_SCORED
        self.is_finished = phase == PHASE_FINISHED

        b = raw["ball"]
        ball = self.ball
        raw_omega = raw.get("ballOmega")
        ball.x = sign * float(b[0])
        ball.y = float(b[1])
        ball.vx = sign * float(b[2])
        ball.vy = float(b[3])
        ball.radius = float(b[4])
        ball.omega = sign * float(raw_omega) if raw_omega else 0.0

        raw_players = raw["players"]
        n_players = len(raw_players)
        my_team = cfg.team
        attr_cache = self._attr_cache

        if len(self.all_players) != n_players:
            # First tick (or player count changed): allocate PlayerView pool once
            self.my_players = []
            self.opp_players = []
            self.all_players = []
            for p in raw_players:
                pid = int(p["id"])
                p_team = int(p["team"])
                is_mine = p_team == my_team
                attrs_raw = p.get("attributes")
                if attrs_raw is not None:
                    attrs = attr_cache.get(pid)
                    if attrs is None:
                        attrs = PlayerAttributes.from_ipc_dict(attrs_raw)
                        attr_cache[pid] = attrs
                else:
                    attrs = None
                stam_raw = p.get("stamina")
                stam = float(stam_raw) if stam_raw is not None else 1.0
                max_stam_raw = p.get("maxStamina")
                if max_stam_raw is not None:
                    max_stam = float(max_stam_raw)
                elif attrs is not None:
                    max_stam = attrs.max_stamina
                else:
                    max_stam = 1.0
                slot = len(self.my_players) if is_mine else len(self.opp_players)
                pv = PlayerView(
                    pid=pid,
                    slot=slot,
                    team=p_team,
                    is_mine=is_mine,
                    x=sign * float(p["x"]),
                    y=float(p["y"]),
                    vx=sign * float(p["vx"]),
                    vy=float(p["vy"]),
                    radius=float(p["radius"]),
                    is_kicking=bool(p["isKicking"]),
                    kick_cooldown=int(p["kickCooldown"]),
                    stamina=stam,
                    max_stamina=max_stam,
                    is_offside_flagged=bool(p.get("isOffsideFlagged", False)),
                    attributes=attrs,
                )
                self.all_players.append(pv)
                if is_mine:
                    self.my_players.append(pv)
                else:
                    self.opp_players.append(pv)
        else:
            # Hot path: mutate preallocated PlayerView objects in-place
            all_p = self.all_players
            for i in range(n_players):
                p = raw_players[i]
                pv = all_p[i]
                pv.x = sign * float(p["x"])
                pv.y = float(p["y"])
                pv.vx = sign * float(p["vx"])
                pv.vy = float(p["vy"])
                pv.is_kicking = bool(p["isKicking"])
                pv.kick_cooldown = int(p["kickCooldown"])
                stam_raw = p.get("stamina")
                if stam_raw is not None:
                    pv.stamina = float(stam_raw)
                pv.is_offside_flagged = bool(p.get("isOffsideFlagged", False))


# ---------------------------------------------------------------------------
# Preallocated 64-tick BallPredictor + fast shot-arc & plane-crossing solvers
# ---------------------------------------------------------------------------


class BallPredictor:
    """Zero-allocation forward ball trajectory predictor matching `haxball-core`.

    Includes:
      - `predict(...)`: exact 1-tick rollout into preallocated `xs/ys/vxs/vys/omegas`.
      - `predict_shot_arc(...)`: stateless macro-step (stride 2–4) Magnus &
        wall-english shot/bank evaluator (does NOT overwrite `xs/ys`).
      - `predict_to_x(...)`: fast crossing solver for a vertical plane `x == target_x`.
    """

    __slots__ = (
        "max_ticks",
        "pw",
        "ph",
        "gh",
        "gd",
        "ball_radius",
        "ball_damping",
        "ball_b_coef",
        "post_radius",
        "curve_enabled",
        "magnus_coef",
        "spin_damping",
        "wall_spin_retention",
        "wall_english_coef",
        "collision_iterations",
        "soccer_rules_enabled",
        "xs",
        "ys",
        "vxs",
        "vys",
        "omegas",
        "count",
        "_posts",
        "_pitch_segs",
        "_net_segs",
    )

    def __init__(
        self,
        cfg: InitConfig | None = None,
        *,
        max_ticks: int = 64,
        pitch_half_width: float = HUGE_PITCH_HALF_WIDTH,
        pitch_half_height: float = HUGE_PITCH_HALF_HEIGHT,
        goal_half_height: float = HUGE_GOAL_HALF_HEIGHT,
        goal_depth: float = HUGE_GOAL_DEPTH,
        ball_radius: float = BALL_RADIUS,
        ball_damping: float = BALL_DAMPING,
        ball_b_coef: float = BALL_B_COEF,
        post_radius: float = GOALPOST_RADIUS,
        curve_enabled: bool = True,
        magnus_coef: float = MAGNUS_COEF,
        spin_damping: float = SPIN_DAMPING,
        wall_spin_retention: float = WALL_SPIN_RETENTION,
        wall_english_coef: float = WALL_ENGLISH_COEF,
        collision_iterations: int = COLLISION_ITERATIONS,
        soccer_rules_enabled: bool = False,
    ) -> None:
        if cfg is not None:
            pitch_half_width = cfg.pitch_half_width
            pitch_half_height = cfg.pitch_half_height
            goal_half_height = cfg.goal_half_height
            goal_depth = cfg.goal_depth
            curve_enabled = cfg.curve_shots_enabled
            magnus_coef = cfg.magnus_coef
            spin_damping = cfg.spin_damping
            soccer_rules_enabled = cfg.soccer_rules_enabled

        self.max_ticks = max_ticks
        self.pw = pitch_half_width
        self.ph = pitch_half_height
        self.gh = goal_half_height
        self.gd = goal_depth
        self.ball_radius = ball_radius
        self.ball_damping = ball_damping
        self.ball_b_coef = ball_b_coef
        self.post_radius = post_radius
        self.curve_enabled = curve_enabled
        self.magnus_coef = magnus_coef
        self.spin_damping = spin_damping
        self.wall_spin_retention = wall_spin_retention
        self.wall_english_coef = wall_english_coef
        self.collision_iterations = collision_iterations
        self.soccer_rules_enabled = soccer_rules_enabled

        buf_len = max_ticks + 1
        self.xs: list[float] = [0.0] * buf_len
        self.ys: list[float] = [0.0] * buf_len
        self.vxs: list[float] = [0.0] * buf_len
        self.vys: list[float] = [0.0] * buf_len
        self.omegas: list[float] = [0.0] * buf_len
        self.count: int = 0

        pw = self.pw
        ph = self.ph
        gh = self.gh
        gd = self.gd
        self._posts = ((-pw, -gh), (-pw, gh), (pw, -gh), (pw, gh))
        self._pitch_segs = (
            ()
            if soccer_rules_enabled
            else (
                (-pw, -ph, pw, -ph, 1.0, 0.0, 1.0),
                (-pw, ph, pw, ph, 1.0, 0.0, -1.0),
                (-pw, -ph, -pw, -gh, 1.0, 1.0, 0.0),
                (-pw, gh, -pw, ph, 1.0, 1.0, 0.0),
                (pw, -ph, pw, -gh, 1.0, -1.0, 0.0),
                (pw, gh, pw, ph, 1.0, -1.0, 0.0),
            )
        )
        self._net_segs = (
            (-pw, -gh, -pw - gd, -gh, 0.1, 0.0, 1.0),
            (-pw - gd, -gh, -pw - gd, gh, 0.1, 1.0, 0.0),
            (-pw - gd, gh, -pw, gh, 0.1, 0.0, -1.0),
            (pw, -gh, pw + gd, -gh, 0.1, 0.0, 1.0),
            (pw + gd, -gh, pw + gd, gh, 0.1, -1.0, 0.0),
            (pw + gd, gh, pw, gh, 0.1, 0.0, -1.0),
        )

    def predict(
        self,
        bx: float,
        by: float,
        bvx: float,
        bvy: float,
        b_omega: float = 0.0,
        ticks: int | None = None,
        *,
        stop_on_goal: bool = False,
        stop_on_oob: bool = False,
    ) -> int:
        """Exact 1-tick rollout into `self.xs/ys/vxs/vys/omegas[0..=n]`."""
        n_ticks = self.max_ticks if ticks is None else min(ticks, self.max_ticks)
        xs = self.xs
        ys = self.ys
        vxs = self.vxs
        vys = self.vys
        omegas = self.omegas

        x = bx
        y = by
        vx = bvx
        vy = bvy
        omega = b_omega if self.curve_enabled else 0.0

        xs[0] = x
        ys[0] = y
        vxs[0] = vx
        vys[0] = vy
        omegas[0] = omega

        pw = self.pw
        ph = self.ph
        gh = self.gh
        r = self.ball_radius
        r_sq = r * r
        post_min_d = r + self.post_radius
        post_min_d_sq = post_min_d * post_min_d
        ball_b = self.ball_b_coef
        post_rest = ball_b * 0.5
        damp = self.ball_damping
        curve_on = self.curve_enabled
        mag_c = self.magnus_coef
        spin_damp = self.spin_damping
        wall_ret = self.wall_spin_retention
        wall_eng = self.wall_english_coef
        iters = self.collision_iterations
        posts = self._posts
        pitch_segs = self._pitch_segs
        net_segs = self._net_segs
        goal_x = pw + r
        near_x_thresh = pw - post_min_d - 2.0
        near_y_thresh = ph - r - 2.0
        _sqrt = math.sqrt

        sim_ticks = 0
        for t in range(1, n_ticks + 1):
            if curve_on and omega != 0.0:
                k = mag_c * omega
                nvx = vx - k * vy
                nvy = vy + k * vx
                vx = nvx
                vy = nvy
            x += vx
            y += vy

            near_x = x > near_x_thresh or x < -near_x_thresh
            near_y = y > near_y_thresh or y < -near_y_thresh
            if near_x or near_y:
                for _ in range(iters):
                    if near_x:
                        for px, py in posts:
                            dx = px - x
                            dy = py - y
                            dsq = dx * dx + dy * dy
                            if dsq < post_min_d_sq:
                                d = _sqrt(dsq)
                                if d > 1e-6:
                                    inv_d = 1.0 / d
                                    nx = dx * inv_d
                                    ny = dy * inv_d
                                else:
                                    nx = 1.0
                                    ny = 0.0
                                pen = post_min_d - d
                                x -= nx * pen
                                y -= ny * pen
                                rel_v = -(vx * nx + vy * ny)
                                if rel_v < 0.0:
                                    pre_spd = _sqrt(vx * vx + vy * vy)
                                    imp = -(1.0 + post_rest) * rel_v
                                    vx -= nx * imp
                                    vy -= ny * imp
                                    if curve_on and omega != 0.0:
                                        sc = wall_eng * omega * pre_spd
                                        vx += ny * sc
                                        vy -= nx * sc
                                        omega *= wall_ret

                    for x0, y0, x1, y1, sb, fnx, fny in pitch_segs:
                        abx = x1 - x0
                        aby = y1 - y0
                        ab_sq = abx * abx + aby * aby
                        if ab_sq > 1e-12:
                            u = ((x - x0) * abx + (y - y0) * aby) / ab_sq
                            if u < 0.0:
                                u = 0.0
                            elif u > 1.0:
                                u = 1.0
                        else:
                            u = 0.0
                        cx = x0 + abx * u
                        cy = y0 + aby * u
                        dx = x - cx
                        dy = y - cy
                        dsq = dx * dx + dy * dy
                        if dsq < r_sq:
                            d = _sqrt(dsq)
                            if d > 1e-6:
                                inv_d = 1.0 / d
                                nx = dx * inv_d
                                ny = dy * inv_d
                            else:
                                nx = fnx
                                ny = fny
                            pen = r - d
                            x += nx * pen
                            y += ny * pen
                            vn = vx * nx + vy * ny
                            if vn < 0.0:
                                pre_spd = _sqrt(vx * vx + vy * vy)
                                rest = ball_b * sb
                                scale = (1.0 + rest) * vn
                                vx -= nx * scale
                                vy -= ny * scale
                                if curve_on and omega != 0.0:
                                    sc = wall_eng * omega * pre_spd
                                    vx += (-ny) * sc
                                    vy += nx * sc
                                    omega *= wall_ret

                    if x > pw - r or x < -pw + r:
                        for x0, y0, x1, y1, sb, fnx, fny in net_segs:
                            abx = x1 - x0
                            aby = y1 - y0
                            ab_sq = abx * abx + aby * aby
                            if ab_sq > 1e-12:
                                u = ((x - x0) * abx + (y - y0) * aby) / ab_sq
                                if u < 0.0:
                                    u = 0.0
                                elif u > 1.0:
                                    u = 1.0
                            else:
                                u = 0.0
                            cx = x0 + abx * u
                            cy = y0 + aby * u
                            dx = x - cx
                            dy = y - cy
                            dsq = dx * dx + dy * dy
                            if dsq < r_sq:
                                d = _sqrt(dsq)
                                if d > 1e-6:
                                    inv_d = 1.0 / d
                                    nx = dx * inv_d
                                    ny = dy * inv_d
                                else:
                                    nx = fnx
                                    ny = fny
                                pen = r - d
                                x += nx * pen
                                y += ny * pen
                                vn = vx * nx + vy * ny
                                if vn < 0.0:
                                    pre_spd = _sqrt(vx * vx + vy * vy)
                                    rest = ball_b * sb
                                    scale = (1.0 + rest) * vn
                                    vx -= nx * scale
                                    vy -= ny * scale
                                    if curve_on and omega != 0.0:
                                        sc = wall_eng * omega * pre_spd
                                        vx += (-ny) * sc
                                        vy += nx * sc
                                        omega *= wall_ret

            vx *= damp
            vy *= damp
            if curve_on and omega != 0.0:
                omega *= spin_damp
                if -1e-6 < omega < 1e-6:
                    omega = 0.0

            xs[t] = x
            ys[t] = y
            vxs[t] = vx
            vys[t] = vy
            omegas[t] = omega
            sim_ticks = t

            if stop_on_goal and (-gh <= y <= gh) and (x > goal_x or x < -goal_x):
                break
            if stop_on_oob and self.soccer_rules_enabled:
                if y > ph + r or y < -(ph + r):
                    break
                if (x > goal_x or x < -goal_x) and (y > gh or y < -gh):
                    break

        self.count = sim_ticks
        return sim_ticks

    def predict_shot_arc(
        self,
        bx: float,
        by: float,
        bvx: float,
        bvy: float,
        b_omega: float = 0.0,
        *,
        stride: int = 3,
        max_ticks: int = 72,
        target_x: float | None = None,
        walls: bool | None = None,
    ) -> tuple[bool, float, float, int, int]:
        """Fast stateless macro-step Magnus & (optional) wall-english shot tracer.

        Does NOT overwrite `self.xs/ys`. When `walls` is `None`, automatically
        disables wall bounces if `self.soccer_rules_enabled` is True (outdoor mode),
        terminating immediately on sideline or endline OOB instead of bouncing.
        Returns `(hit_goal, end_x, end_y, end_tick, bounces)`.
        """
        pw = self.pw
        ph = self.ph
        gh = self.gh
        r = self.ball_radius
        gx = pw if target_x is None else target_x
        use_walls = (not self.soccer_rules_enabled) if walls is None else walls
        top_lim = -ph + r
        bot_lim = ph - r
        oob_y = ph + r
        oob_left = -pw - r
        mouth_lim = gh - r - 1.0
        rest = self.ball_b_coef  # wall b_coef = 1.0
        curve_on = self.curve_enabled
        mag_c = self.magnus_coef * stride
        damp_s = self.ball_damping ** stride
        spin_damp_s = self.spin_damping ** stride
        wall_ret = self.wall_spin_retention
        wall_eng = self.wall_english_coef
        _sqrt = math.sqrt

        x = bx
        y = by
        vx = bvx
        vy = bvy
        omega = b_omega if curve_on else 0.0
        bounces = 0
        t = 0
        steps = max_ticks // stride

        for _ in range(steps):
            px, py = x, y
            if curve_on and omega != 0.0:
                k = mag_c * omega
                nvx = vx - k * vy
                nvy = vy + k * vx
                vx = nvx
                vy = nvy

            x += vx * stride
            y += vy * stride
            t += stride

            # Sideline handling: OOB termination (outdoor) vs wall-english bounce (indoor)
            if not use_walls:
                if y < -oob_y or y > oob_y or x < oob_left:
                    return False, x, y, t, bounces
            elif y < top_lim:
                y = top_lim + (top_lim - y) * rest
                if vy < 0.0:
                    pre_spd = _sqrt(vx * vx + vy * vy)
                    vy = -vy * rest
                    if curve_on and omega != 0.0:
                        # top wall normal (0, 1), tangent (-1, 0)
                        vx -= wall_eng * omega * pre_spd
                        omega *= wall_ret
                    bounces += 1
            elif y > bot_lim:
                y = bot_lim - (y - bot_lim) * rest
                if vy > 0.0:
                    pre_spd = _sqrt(vx * vx + vy * vy)
                    vy = -vy * rest
                    if curve_on and omega != 0.0:
                        # bottom wall normal (0, -1), tangent (1, 0)
                        vx += wall_eng * omega * pre_spd
                        omega *= wall_ret
                    bounces += 1

            # Check target plane crossing (interpolated)
            if x >= gx and x > px:
                frac = (gx - px) / (x - px)
                cross_y = py + (y - py) * frac
                cross_t = t - stride + int(round(frac * stride))
                if -mouth_lim <= cross_y <= mouth_lim:
                    return True, gx, cross_y, max(1, cross_t), bounces
                if not use_walls:
                    return False, gx, cross_y, max(1, cross_t), bounces
                # Hit endline outside goal mouth -> bounce back
                x = gx - (x - gx) * rest
                if vx > 0.0:
                    pre_spd = _sqrt(vx * vx + vy * vy)
                    vx = -vx * rest
                    if curve_on and omega != 0.0:
                        # right endline normal (-1, 0), tangent (0, -1)
                        vy -= wall_eng * omega * pre_spd
                        omega *= wall_ret
                    bounces += 1
                return False, x, cross_y, max(1, cross_t), bounces

            vx *= damp_s
            vy *= damp_s
            if curve_on and omega != 0.0:
                omega *= spin_damp_s
                if -1e-6 < omega < 1e-6:
                    omega = 0.0
            if vx * vx + vy * vy < 0.04:
                break

        return False, x, y, t, bounces

    def predict_outdoor_shot(
        self,
        bx: float,
        by: float,
        bvx: float,
        bvy: float,
        b_omega: float = 0.0,
        obstacles: Sequence[PlayerView] | None = None,
        *,
        stride: int = 3,
        max_ticks: int = 72,
        target_x: float | None = None,
        obstacle_radius: float = PLAYER_RADIUS,
        exclude_slot: int | None = None,
    ) -> tuple[bool, float, float, int, float]:
        """Outdoor no-wall curved shot tracer with exact along-arc obstacle clearance.

        Unlike straight-chord `lane_min_clearance`, evaluates every obstacle
        against the actual curved Magnus path so banana shots bending around
        defenders are scored accurately.

        Returns `(hit_goal, end_x, end_y, end_tick, min_clearance)`.
        """
        pw = self.pw
        ph = self.ph
        gh = self.gh
        r = self.ball_radius
        gx = pw if target_x is None else target_x
        oob_y = ph + r
        oob_left = -pw - r
        mouth_lim = gh - r - 1.0
        comb_r = obstacle_radius + r
        curve_on = self.curve_enabled
        mag_c = self.magnus_coef * stride
        damp_s = self.ball_damping ** stride
        spin_damp_s = self.spin_damping ** stride
        _sqrt = math.sqrt

        obs_pts: list[tuple[float, float]] = []
        if obstacles:
            min_ox = bx - 30.0
            max_ox = gx + 30.0
            for o in obstacles:
                if exclude_slot is not None and o.slot == exclude_slot:
                    continue
                if min_ox <= o.x <= max_ox:
                    obs_pts.append((o.x, o.y))

        x = bx
        y = by
        vx = bvx
        vy = bvy
        omega = b_omega if curve_on else 0.0
        min_clr = 1e9
        t = 0
        steps = max_ticks // stride

        for _ in range(steps):
            px, py = x, y
            if curve_on and omega != 0.0:
                k = mag_c * omega
                nvx = vx - k * vy
                nvy = vy + k * vx
                vx = nvx
                vy = nvy

            x += vx * stride
            y += vy * stride
            t += stride

            if obs_pts:
                seg_x = x - px
                seg_y = y - py
                seg_sq = seg_x * seg_x + seg_y * seg_y
                inv_seg = 1.0 / seg_sq if seg_sq > 1e-12 else 0.0
                for ox, oy in obs_pts:
                    if inv_seg > 0.0:
                        u = ((ox - px) * seg_x + (oy - py) * seg_y) * inv_seg
                        if u < 0.0:
                            u = 0.0
                        elif u > 1.0:
                            u = 1.0
                        dx = ox - (px + seg_x * u)
                        dy = oy - (py + seg_y * u)
                    else:
                        dx = ox - px
                        dy = oy - py
                    clr = _sqrt(dx * dx + dy * dy) - comb_r
                    if clr < min_clr:
                        min_clr = clr

            if y < -oob_y or y > oob_y or x < oob_left:
                return False, x, y, t, min_clr

            if x >= gx and x > px:
                frac = (gx - px) / (x - px)
                cross_y = py + (y - py) * frac
                cross_t = t - stride + int(round(frac * stride))
                hit = -mouth_lim <= cross_y <= mouth_lim
                return hit, gx, cross_y, max(1, cross_t), min_clr

            vx *= damp_s
            vy *= damp_s
            if curve_on and omega != 0.0:
                omega *= spin_damp_s
                if -1e-6 < omega < 1e-6:
                    omega = 0.0
            if vx * vx + vy * vy < 0.04:
                break

        return False, x, y, t, min_clr

    def predict_to_x(
        self,
        bx: float,
        by: float,
        bvx: float,
        bvy: float,
        b_omega: float = 0.0,
        *,
        target_x: float = -HUGE_PITCH_HALF_WIDTH,
        max_ticks: int = 64,
    ) -> tuple[bool, float, int, float, float]:
        """Predict when/where the ball crosses vertical line `x == target_x`.

        Uses the exact `predict()` buffers (`self.xs/ys`) and returns
        `(crossed, cross_y, cross_tick, vx, vy)`.
        """
        n = self.predict(bx, by, bvx, bvy, b_omega, ticks=max_ticks, stop_on_goal=False)
        xs = self.xs
        ys = self.ys
        going_left = target_x < bx
        for t in range(1, n + 1):
            x0 = xs[t - 1]
            x1 = xs[t]
            if (going_left and x1 <= target_x <= x0) or ((not going_left) and x0 <= target_x <= x1):
                dx = x1 - x0
                frac = (target_x - x0) / dx if abs(dx) > 1e-9 else 0.0
                cy = ys[t - 1] + (ys[t] - ys[t - 1]) * frac
                return True, cy, t, self.vxs[t], self.vys[t]
        return False, ys[n], n, self.vxs[n], self.vys[n]


# ---------------------------------------------------------------------------
# Low-level kinematics & geometry helpers (zero tactical bias)
# ---------------------------------------------------------------------------


def can_kick(
    px: float,
    py: float,
    bx: float,
    by: float,
    *,
    player_radius: float = PLAYER_RADIUS,
    ball_radius: float = BALL_RADIUS,
    kick_margin: float = KICK_MARGIN,
    kick_cooldown: int = 0,
) -> bool:
    """Return True if a player at `(px, py)` can legally kick a ball at `(bx, by)`."""
    if kick_cooldown > 0:
        return False
    max_d = player_radius + ball_radius + kick_margin
    dx = bx - px
    dy = by - py
    return (dx * dx + dy * dy) <= (max_d * max_d)


def compute_kick_velocity(
    px: float,
    py: float,
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    b_omega: float = 0.0,
    *,
    tier: int = KICK_TIER_STANDARD,
    curve: int = 0,
    stamina: float = 1.0,
    attrs: PlayerAttributes | None = None,
    stamina_enabled: bool = True,
    variable_kick_enabled: bool = True,
    curve_shots_enabled: bool = True,
    player_stats_enabled: bool = True,
    kick_power_mults: Sequence[float] = KICK_POWER_MULTS,
    kick_stamina_costs: Sequence[float] = KICK_STAMINA_COSTS,
    kick_spin_carryover: float = KICK_SPIN_CARRYOVER,
    max_curve_stamina_cost: float = MAX_CURVE_STAMINA_COST,
) -> tuple[float, float, float, float]:
    """Compute post-kick `(new_vx, new_vy, new_omega, new_stamina)` matching `state.rs` Stage 2."""
    dx = bx - px
    dy = by - py
    dsq = dx * dx + dy * dy
    if dsq > 1e-12:
        inv_d = 1.0 / math.sqrt(dsq)
        dir_x = dx * inv_d
        dir_y = dy * inv_d
    else:
        dir_x = 1.0
        dir_y = 0.0

    custom = player_stats_enabled and (attrs is not None)
    max_stam = attrs.max_stamina if (custom and stamina_enabled) else 1.0
    t_idx = min(max(int(tier), 0), 3) if variable_kick_enabled else 0
    base_kick = attrs.max_kick_strength if (custom and variable_kick_enabled) else KICK_STRENGTH

    cur_stam = stamina
    if stamina_enabled or variable_kick_enabled:
        tier_mult = float(kick_power_mults[t_idx]) if variable_kick_enabled else 1.0
        if stamina_enabled:
            stam_ratio = cur_stam / max(max_stam, 1e-6) if custom else cur_stam
            if stam_ratio < 0.0:
                stam_ratio = 0.0
            elif stam_ratio > 1.0:
                stam_ratio = 1.0
            kick_fatigue = MIN_FATIGUE_KICK_MULT + (1.0 - MIN_FATIGUE_KICK_MULT) * stam_ratio
        else:
            kick_fatigue = 1.0
        impulse_mag = base_kick * tier_mult * kick_fatigue * BALL_INV_MASS
        if stamina_enabled:
            cur_stam = cur_stam - float(kick_stamina_costs[t_idx])
            if cur_stam < 0.0:
                cur_stam = 0.0
            elif cur_stam > max_stam:
                cur_stam = max_stam
    else:
        impulse_mag = KICK_STRENGTH * BALL_INV_MASS

    new_vx = bvx + dir_x * impulse_mag
    new_vy = bvy + dir_y * impulse_mag
    new_omega = b_omega

    if curve_shots_enabled:
        c_clamped = -100 if curve < -100 else (100 if curve > 100 else int(curve))
        c_req = c_clamped / 100.0
        req_mag = abs(c_req)
        max_spin = attrs.max_spin_impulse if custom else BASE_MAX_SPIN_IMPULSE
        if stamina_enabled and req_mag > 0.0:
            cost_mult = attrs.curve_stamina_cost_mult if custom else 1.0
            eff_cost = max(max_curve_stamina_cost * cost_mult, 0.0)
            if eff_cost > 1e-6:
                affordable = cur_stam / eff_cost
                if affordable < 0.0:
                    affordable = 0.0
                elif affordable > 1.0:
                    affordable = 1.0
                actual_mag = req_mag if req_mag < affordable else affordable
                cur_stam = cur_stam - actual_mag * eff_cost
                if cur_stam < 0.0:
                    cur_stam = 0.0
                elif cur_stam > max_stam:
                    cur_stam = max_stam
            else:
                actual_mag = req_mag
        else:
            actual_mag = req_mag

        if c_req > 0.0:
            delta_omega = actual_mag * max_spin
        elif c_req < 0.0:
            delta_omega = -actual_mag * max_spin
        else:
            delta_omega = 0.0

        new_omega = b_omega * kick_spin_carryover + delta_omega
        if new_omega < -1.0:
            new_omega = -1.0
        elif new_omega > 1.0:
            new_omega = 1.0

    return new_vx, new_vy, new_omega, cur_stam


def steer_pd(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    *,
    tvx: float = 0.0,
    tvy: float = 0.0,
    arrive_tau: float = 2.6,
    max_speed: float = 4.8,
    deadband: float = 2.0,
    sprint: bool = False,
) -> int:
    """Physics-exact 8-way PD velocity controller for HaxBall (`v_next = (v + a) * 0.96`).

    Drives directly through moving targets without premature 24-tick coast-braking,
    while cleanly entering idle active-rest (`INPUT_NONE`) inside `deadband`.
    """
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    rvx = pvx - tvx
    rvy = pvy - tvy
    if deadband > 0.0 and d2 <= deadband * deadband and (rvx * rvx + rvy * rvy) <= 0.16:
        return INPUT_NONE
    dist = math.sqrt(d2)
    speed = dist / arrive_tau if arrive_tau > 1e-6 else max_speed
    if speed > max_speed:
        speed = max_speed
    if dist > 1e-6:
        inv_d = speed / dist
        vdx = tvx + dx * inv_d
        vdy = tvy + dy * inv_d
    else:
        vdx = tvx
        vdy = tvy
    ax = vdx / PLAYER_DAMPING - pvx
    ay = vdy / PLAYER_DAMPING - pvy
    aax = ax if ax >= 0.0 else -ax
    aay = ay if ay >= 0.0 else -ay
    if aax < 1e-4 and aay < 1e-4:
        return INPUT_NONE
    bits = 0
    if aax > aay * 0.41421356237309503:
        bits |= INPUT_RIGHT if ax > 0.0 else INPUT_LEFT
    if aay > aax * 0.41421356237309503:
        bits |= INPUT_DOWN if ay > 0.0 else INPUT_UP
    if sprint and bits:
        bits |= INPUT_SPRINT
    return bits


def steer_to_point(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    *,
    tvx: float = 0.0,
    tvy: float = 0.0,
    damping: float = PLAYER_DAMPING,
    arrive_radius: float = 2.0,
    deadband: float = 0.0,
    brake_lead: float = 1.0,
    sprint: bool = False,
) -> int:
    """Compute 8-way directional input (+ optional `SPRINT`) to reach `(tx, ty)` with optional velocity matching.

    - `tvx, tvy`: target velocity for moving-ball approach/carry (default `0.0`).
    - `deadband`: active-rest hysteresis radius — if already within `deadband`
      of `(tx, ty)` and relative speed is low, returns `INPUT_NONE` so the
      player triggers fast idle stamina regen.
    """
    if deadband > 0.0:
        dx0 = tx - px
        dy0 = ty - py
        if dx0 * dx0 + dy0 * dy0 <= deadband * deadband:
            rvx = pvx - tvx
            rvy = pvy - tvy
            if rvx * rvx + rvy * rvy <= 0.36:
                return INPUT_NONE

    coast = (damping / (1.0 - damping)) * brake_lead if damping < 1.0 else 0.0
    ex = tx - (px + (pvx - tvx) * coast)
    ey = ty - (py + (pvy - tvy) * coast)
    if ex * ex + ey * ey <= arrive_radius * arrive_radius:
        return INPUT_NONE

    ax = abs(ex)
    ay = abs(ey)
    bits = 0
    if ax > ay * 0.41421356237309503:
        bits |= INPUT_RIGHT if ex > 0.0 else INPUT_LEFT
    if ay > ax * 0.41421356237309503:
        bits |= INPUT_DOWN if ey > 0.0 else INPUT_UP
    if sprint and bits:
        bits |= INPUT_SPRINT
    return bits


def time_to_intercept(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    *,
    accel: float = PLAYER_ACCEL,
    damping: float = PLAYER_DAMPING,
    radius: float = PLAYER_RADIUS + BALL_RADIUS + KICK_MARGIN,
    max_ticks: int = 120,
) -> int | None:
    """Fast table-backed ticks required to reach within `radius` of static point `(tx, ty)`."""
    dx0 = tx - px
    dy0 = ty - py
    if dx0 * dx0 + dy0 * dy0 <= radius * radius:
        return 0

    if abs(damping - PLAYER_DAMPING) < 1e-6 and max_ticks <= _MAX_TTI_TABLE:
        drift = _DRIFT_096
        reach = _REACH_096
        for t in range(1, max_ticks + 1):
            d = drift[t]
            ex = tx - (px + pvx * d)
            ey = ty - (py + pvy * d)
            max_r = radius + accel * reach[t]
            if ex * ex + ey * ey <= max_r * max_r:
                return t
        return None

    # Fallback for non-standard damping
    x, y, vx, vy = px, py, pvx, pvy
    r_sq = radius * radius
    _sqrt = math.sqrt
    for t in range(1, max_ticks + 1):
        ex = tx - x
        ey = ty - y
        d_sq = ex * ex + ey * ey
        if d_sq <= r_sq:
            return t - 1
        inv_d = 1.0 / _sqrt(d_sq)
        vx = (vx + ex * inv_d * accel) * damping
        vy = (vy + ey * inv_d * accel) * damping
        x += vx
        y += vy
        nx = tx - x
        ny = ty - y
        if nx * nx + ny * ny <= r_sq:
            return t
    return None


def time_to_intercept_traj(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    xs: Sequence[float],
    ys: Sequence[float],
    count: int,
    *,
    accel: float = PLAYER_ACCEL,
    radius: float = PLAYER_RADIUS + BALL_RADIUS + KICK_MARGIN,
    step: int = 1,
) -> tuple[int, float, float] | None:
    """O(N) table-backed intercept solver scanning a predicted ball trajectory `(xs[0..=count], ys[0..=count])`.

    Returns `(intercept_tick, ix, iy)` for the earliest reachable tick, or `None`.
    """
    dx0 = xs[0] - px
    dy0 = ys[0] - py
    if dx0 * dx0 + dy0 * dy0 <= radius * radius:
        return 0, xs[0], ys[0]

    drift = _DRIFT_096
    reach = _REACH_096
    limit = min(count, _MAX_TTI_TABLE)
    for t in range(step, limit + 1, step):
        d = drift[t]
        bx = xs[t]
        by = ys[t]
        ex = bx - (px + pvx * d)
        ey = by - (py + pvy * d)
        max_r = radius + accel * reach[t]
        if ex * ex + ey * ey <= max_r * max_r:
            return t, bx, by
    return None


def segment_circle_clearance(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    cx: float,
    cy: float,
    radius: float,
) -> float:
    """Signed clearance between segment `AB` and circle `(cx, cy, radius)` (`> 0` clear)."""
    abx = bx - ax
    aby = by - ay
    ab_sq = abx * abx + aby * aby
    if ab_sq <= 1e-12:
        return math.hypot(cx - ax, cy - ay) - radius
    t = ((cx - ax) * abx + (cy - ay) * aby) / ab_sq
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    px = ax + abx * t
    py = ay + aby * t
    return math.hypot(cx - px, cy - py) - radius


def lane_min_clearance(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    obstacles: Sequence[PlayerView],
    *,
    radius: float = PLAYER_RADIUS + BALL_RADIUS,
    pad: float = 40.0,
) -> float:
    """Fast bounding-box-filtered minimum signed clearance along segment `AB` against `obstacles`."""
    min_x = (ax if ax < bx else bx) - pad
    max_x = (bx if ax < bx else ax) + pad
    min_y = (ay if ay < by else by) - pad
    max_y = (by if ay < by else ay) + pad

    abx = bx - ax
    aby = by - ay
    ab_sq = abx * abx + aby * aby
    inv_ab_sq = 1.0 / ab_sq if ab_sq > 1e-12 else 0.0
    _sqrt = math.sqrt
    best = 1e9

    for obs in obstacles:
        ox = obs.x
        oy = obs.y
        if ox < min_x or ox > max_x or oy < min_y or oy > max_y:
            continue
        if inv_ab_sq > 0.0:
            t = ((ox - ax) * abx + (oy - ay) * aby) * inv_ab_sq
            if t < 0.0:
                t = 0.0
            elif t > 1.0:
                t = 1.0
            dx = ox - (ax + abx * t)
            dy = oy - (ay + aby * t)
        else:
            dx = ox - ax
            dy = oy - ay
        clr = _sqrt(dx * dx + dy * dy) - radius
        if clr < best:
            best = clr
            if best <= -radius:
                return best
    return best


def steer_around_circle(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    ox: float,
    oy: float,
    avoid_radius: float,
    *,
    margin: float = 12.0,
    damping: float = PLAYER_DAMPING,
    deadband: float = 0.0,
    sprint: bool = False,
) -> int:
    """Steer from `(px, py)` toward `(tx, ty)` while detouring tangentially around circle `(ox, oy, avoid_radius)`.

    Useful for avoiding accidental ball bumps on set pieces (`avoid_radius = 27.0`)
    and routing around opposing `150 + 15 = 165`-unit free-kick barrier rings.
    """
    clr = segment_circle_clearance(px, py, tx, ty, ox, oy, avoid_radius)
    if clr >= 0.0:
        return steer_to_point(
            px, py, pvx, pvy, tx, ty,
            damping=damping, deadband=deadband, sprint=sprint,
        )

    # Pick the tangent waypoint around `(ox, oy)` closer to the straight segment
    dx = ox - px
    dy = oy - py
    d = math.hypot(dx, dy)
    if d < 1e-6:
        ux, uy = 1.0, 0.0
    else:
        ux, uy = dx / d, dy / d
    detour_r = avoid_radius + margin
    w1x, w1y = ox - uy * detour_r, oy + ux * detour_r
    w2x, w2y = ox + uy * detour_r, oy - ux * detour_r
    c1 = math.hypot(w1x - px, w1y - py) + math.hypot(tx - w1x, ty - w1y)
    c2 = math.hypot(w2x - px, w2y - py) + math.hypot(tx - w2x, ty - w2y)
    wx, wy = (w1x, w1y) if c1 <= c2 else (w2x, w2y)
    return steer_to_point(
        px, py, pvx, pvy, wx, wy,
        damping=damping, deadband=0.0, sprint=sprint,
    )


def safe_set_piece_approach(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    sx: float,
    sy: float,
    aim_ux: float,
    aim_uy: float,
    *,
    stage_dist: float = 27.0,
    align_dot: float = 0.85,
    kick_range: float = PLAYER_RADIUS + BALL_RADIUS + KICK_MARGIN,
    ball_avoid_radius: float = PLAYER_RADIUS + BALL_RADIUS + 4.0,
    sprint: bool = False,
) -> tuple[int, bool]:
    """Collision-free 2-stage set-piece approach behind `(sx, sy)` along `(aim_ux, aim_uy)`.

    Prevents accidental passive ball-bumps (which can nudge throw-ins or corners
    back out of bounds) by detouring around the ball until aligned behind it.
    Returns `(move_bits, ready_to_kick)`.
    """
    al = math.hypot(aim_ux, aim_uy)
    if al > 1e-9:
        ux, uy = aim_ux / al, aim_uy / al
    else:
        ux, uy = 1.0, 0.0

    # Check if already in kick range AND aligned with desired inward kick vector
    bx = sx - px
    by = sy - py
    bd = math.hypot(bx, by)
    if bd <= kick_range and bd > 1e-6:
        dot = (bx * ux + by * uy) / bd
        if dot >= align_dot:
            return INPUT_NONE, True

    # Target staging point strictly behind the ball along `-aim`
    tx = sx - ux * stage_dist
    ty = sy - uy * stage_dist
    bits = steer_around_circle(
        px, py, pvx, pvy, tx, ty, sx, sy, ball_avoid_radius,
        margin=10.0, deadband=0.0, sprint=sprint,
    )
    return bits, False


def batch_time_to_intercept_traj(
    players: Sequence[PlayerView],
    xs: Sequence[float],
    ys: Sequence[float],
    count: int,
    *,
    sprinting: bool = False,
    radius: float = PLAYER_RADIUS + BALL_RADIUS + KICK_MARGIN,
    step: int = 1,
    skip_slots: Sequence[int] = (),
) -> tuple[int, int, float, float, int, int]:
    """Single-pass O(P*N) intercept ranking for 11v11 rosters.

    Returns `(best_slot, best_tti, best_ix, best_iy, second_slot, second_tti)`.
    Uses `999` if no player can intercept within `count` ticks.
    """
    best_slot = -1
    best_tti = 999
    best_ix = xs[0]
    best_iy = ys[0]
    second_slot = -1
    second_tti = 999

    for p in players:
        if skip_slots and p.slot in skip_slots:
            continue
        acc = p.effective_accel(sprinting=sprinting)
        res = time_to_intercept_traj(
            p.x, p.y, p.vx, p.vy, xs, ys, count,
            accel=acc, radius=radius, step=step,
        )
        if res is None:
            continue
        t, ix, iy = res
        if t < best_tti:
            second_slot = best_slot
            second_tti = best_tti
            best_slot = p.slot
            best_tti = t
            best_ix = ix
            best_iy = iy
        elif t < second_tti:
            second_slot = p.slot
            second_tti = t

    return best_slot, best_tti, best_ix, best_iy, second_slot, second_tti


def decode_input_bits(bits: int) -> dict[str, Any]:
    """Decode an 8-bit `PlayerInput` bitmask into readable flags & kick tier."""
    b = bits & 0xFF
    return {
        "up": bool(b & INPUT_UP),
        "down": bool(b & INPUT_DOWN),
        "left": bool(b & INPUT_LEFT),
        "right": bool(b & INPUT_RIGHT),
        "kick": bool(b & INPUT_KICK),
        "sprint": bool(b & INPUT_SPRINT),
        "kickTier": (b & KICK_POWER_MASK) >> KICK_POWER_SHIFT,
    }


# ---------------------------------------------------------------------------
# Scouting helper: Official HXB1 / HXB2 / HXB3 binary keyframe decoder
# ---------------------------------------------------------------------------

_HDR_COMMON = struct.Struct("<4sQBIBBBHBB4f")  # 40 bytes
_PLAYER_BASE = struct.Struct("<4f5B")          # 21 bytes
_PLAYER_V2 = struct.Struct("<f2B")             # +6 bytes (stamina, kick_power_armed, last_kick_power)


def decode_replay_keyframe(state_b64: str) -> dict[str, Any]:
    """Decode a base64 `HXB1`/`HXB2`/`HXB3` replay keyframe from `.replay.json`."""
    raw = base64.b64decode(state_b64)
    magic, seed, team_size, tick, phase, s_red, s_blue, reset_t, next_ko, last_touch, bx, by, bvx, bvy = (
        _HDR_COMMON.unpack_from(raw, 0)
    )
    offset = 40
    is_v3 = magic == b"HXB3"
    is_v2 = magic == b"HXB2"
    if not (is_v3 or is_v2 or magic == b"HXB1"):
        raise ValueError(f"Unknown HaxBall snapshot magic: {magic!r}")

    if is_v3:
        (b_omega,) = struct.unpack_from("<f", raw, offset)
        offset += 4
    else:
        b_omega = 0.0

    active_players = team_size * 2
    players: list[dict[str, Any]] = []
    for idx in range(active_players):
        px, py, pvx, pvy, cd, prev_k, armed, kicking, flash = _PLAYER_BASE.unpack_from(raw, offset)
        offset += 21
        stamina = 1.0
        kp_armed = 0
        last_kp = 0
        kc_armed = 0
        if is_v2 or is_v3:
            stamina, kp_armed, last_kp = _PLAYER_V2.unpack_from(raw, offset)
            offset += 6
        if is_v3:
            (kc_armed,) = struct.unpack_from("<b", raw, offset)
            offset += 1
        players.append(
            {
                "id": idx,
                "team": TEAM_RED if idx < team_size else TEAM_BLUE,
                "x": px,
                "y": py,
                "vx": pvx,
                "vy": pvy,
                "kickCooldown": cd,
                "isKicking": bool(kicking),
                "stamina": stamina,
                "kickPowerArmed": kp_armed,
                "lastKickPower": last_kp,
                "kickCurveArmed": kc_armed,
            }
        )

    return {
        "magic": magic.decode("ascii"),
        "seed": seed,
        "teamSize": team_size,
        "tick": tick,
        "phase": phase,
        "scores": [s_red, s_blue],
        "goalResetTimer": reset_t,
        "nextKickoffTeam": next_ko,
        "lastTouchTeam": None if last_touch == 255 else last_touch,
        "ball": {"x": bx, "y": by, "vx": bvx, "vy": bvy, "omega": b_omega},
        "players": players,
    }


# ---------------------------------------------------------------------------
# RL / Neural Bot Primitives (strategy-neutral canonical feature extraction)
# ---------------------------------------------------------------------------

# 9-direction movement table (indices 0..8) for discrete RL action heads
DISCRETE_MOVE_DIRS: tuple[int, ...] = (
    INPUT_NONE,
    INPUT_UP,
    INPUT_DOWN,
    INPUT_LEFT,
    INPUT_RIGHT,
    INPUT_UP | INPUT_LEFT,
    INPUT_UP | INPUT_RIGHT,
    INPUT_DOWN | INPUT_LEFT,
    INPUT_DOWN | INPUT_RIGHT,
)


def decode_discrete_action(
    move_idx: int,
    *,
    sprint: bool = False,
    kick_tier: int | None = None,
    curve: int = 0,
) -> tuple[int, int]:
    """Convert discrete RL policy heads into `(input_bits, clamped_curve)`."""
    bits = DISCRETE_MOVE_DIRS[move_idx % 9]
    if sprint and bits:
        bits |= INPUT_SPRINT
    if kick_tier is not None:
        bits |= INPUT_KICK
        bits = make_input(bits, kick_tier)
    c = -100 if curve < -100 else (100 if curve > 100 else int(curve))
    return bits, c


def extract_canonical_features(state: CanonicalState, cfg: InitConfig) -> list[float]:
    """Build a flat, normalized, strategy-neutral observation vector in canonical `+X` space.

    Layout (for `team_size = N`):
      - Global (10 floats): `tick/10800`, `(my_score - opp_score)/10`,
        `is_playing`, `is_our_kickoff`, `is_opp_kickoff`,
        `ball.x/pw`, `ball.y/ph`, `ball.vx/10`, `ball.vy/10`, `ball.omega`.
      - `my_players` (`N × 7` floats): `x/pw`, `y/ph`, `vx/5`, `vy/5`,
        `stamina_ratio`, `kick_cooldown/12`, `1.0 if is_kicking else 0.0`.
      - `opp_players` (`N × 7` floats): same 7 features per opponent.
    Total length for 5v5 = `10 + 35 + 35 = 80` floats.
    """
    inv_pw = 1.0 / max(cfg.pitch_half_width, 1.0)
    inv_ph = 1.0 / max(cfg.pitch_half_height, 1.0)
    inv_dur = 1.0 / (float(SOCCER_MATCH_DURATION_TICKS) if cfg.soccer_rules_enabled else 10800.0)
    b = state.ball
    feats: list[float] = [
        state.tick * inv_dur,
        (state.my_score - state.opp_score) * 0.1,
        1.0 if state.is_playing else 0.0,
        1.0 if state.is_our_kickoff else 0.0,
        1.0 if state.is_opp_kickoff else 0.0,
        b.x * inv_pw,
        b.y * inv_ph,
        b.vx * 0.1,
        b.vy * 0.1,
        b.omega,
    ]
    for p in state.my_players:
        feats.extend((
            p.x * inv_pw,
            p.y * inv_ph,
            p.vx * 0.2,
            p.vy * 0.2,
            p.stamina_ratio,
            p.kick_cooldown / 12.0,
            1.0 if p.is_kicking else 0.0,
        ))
    for p in state.opp_players:
        feats.extend((
            p.x * inv_pw,
            p.y * inv_ph,
            p.vx * 0.2,
            p.vy * 0.2,
            p.stamina_ratio,
            p.kick_cooldown / 12.0,
            1.0 if p.is_kicking else 0.0,
        ))
    return feats


# ---------------------------------------------------------------------------
# 60 FPS zero-allocation batched NDJSON stdio runner (`run_bot`)
# ---------------------------------------------------------------------------

StepCallback = Callable[
    [CanonicalState, InitConfig],
    Sequence[int] | tuple[Sequence[int], Sequence[int]],
]
ResetCallback = Callable[[list[int], InitConfig], None]
InitCallback = Callable[[InitConfig], None]


def run_bot(
    team_name: str,
    roster: Sequence[dict[str, float]] | None,
    step_fn: StepCallback,
    *,
    reset_fn: ResetCallback | None = None,
    init_fn: InitCallback | None = None,
    stdin: Any = None,
    stdout: Any = None,
    disable_gc: bool = True,
    zero_alloc: bool = True,
) -> None:
    """Run a HaxBall IPC bot over batched NDJSON `stdin`/`stdout`.

    Protocol details verified against `crates/haxball-cli/src/ipc.rs`:
      - Sends `{"type": "ready", "teamName": team_name, "roster": [...]}` on `init`.
      - When `zero_alloc=True` (default), reuses `CanonicalState` / `PlayerView`
        instances in-place per `match_id` and caches `PlayerAttributes` once.
      - Runs `gc.collect(0)` cleanly on `reset_matches` when `disable_gc=True`.
      - Mirrors Blue (`team == 1`) states into canonical `+X` coordinates and
        automatically mirrors returned `inputs` (`MIRROR_LUT`) and `curves` (`-c`).
    """
    if disable_gc:
        gc.disable()

    in_stream = stdin if stdin is not None else sys.stdin
    out_stream = stdout if stdout is not None else sys.stdout
    loads = _orjson.loads if _orjson is not None else json.loads
    mirror_lut = MIRROR_LUT
    _perf = time.perf_counter

    def _dump_line(obj: dict[str, Any]) -> str:
        if _orjson is not None:
            return _orjson.dumps(obj).decode("utf-8") + "\n"
        return json.dumps(obj, separators=(",", ":")) + "\n"

    validated_roster: list[dict[str, float]] | None = None
    if roster is not None:
        validated_roster = validate_roster(roster, team_size=len(roster))

    cfg: InitConfig | None = None
    state_pool: dict[int, CanonicalState] = {}

    for raw_line in in_stream:
        line = raw_line.strip()
        if not line:
            continue
        batch_t0 = _perf()
        msg = loads(line)
        mtype = msg.get("type")

        if mtype == "init":
            cfg = InitConfig(msg, roster=validated_roster)
            state_pool.clear()
            if validated_roster is not None and len(validated_roster) != cfg.team_size:
                validated_roster = validate_roster(roster, team_size=cfg.team_size)  # type: ignore[arg-type]
                cfg = InitConfig(msg, roster=validated_roster)
            if init_fn is not None:
                init_fn(cfg)
            ready_msg: dict[str, Any] = {
                "type": "ready",
                "teamName": team_name,
            }
            if validated_roster is not None:
                ready_msg["roster"] = validated_roster
            out_stream.write(_dump_line(ready_msg))
            out_stream.flush()

        elif mtype == "reset_matches":
            if disable_gc:
                gc.collect(0)
            if reset_fn is not None and cfg is not None:
                reset_fn([int(mid) for mid in msg.get("matchIds", ())], cfg)

        elif mtype == "step_batch":
            if cfg is None:
                continue
            cfg._batch_start_perf = batch_t0
            is_blue = cfg.is_blue
            team_size = cfg.team_size
            actions: list[dict[str, Any]] = []

            for raw_state in msg.get("states", ()):
                if zero_alloc:
                    mid = int(raw_state["matchId"])
                    state = state_pool.get(mid)
                    if state is None:
                        state = CanonicalState(raw_state, cfg)
                        state_pool[mid] = state
                    else:
                        state.update_from_raw(raw_state, cfg)
                else:
                    state = CanonicalState(raw_state, cfg)

                res = step_fn(state, cfg)
                if isinstance(res, tuple) and len(res) == 2:
                    raw_inputs, raw_curves = res
                else:
                    raw_inputs = res  # type: ignore[assignment]
                    raw_curves = None

                if is_blue:
                    out_inputs = [mirror_lut[int(raw_inputs[i]) & 0xFF] for i in range(team_size)]
                else:
                    out_inputs = [int(raw_inputs[i]) & 0xFF for i in range(team_size)]

                action: dict[str, Any] = {
                    "matchId": state.match_id,
                    "inputs": out_inputs,
                }
                if raw_curves is not None:
                    if is_blue:
                        out_curves = [
                            max(-100, min(100, -int(raw_curves[i]))) for i in range(team_size)
                        ]
                    else:
                        out_curves = [
                            max(-100, min(100, int(raw_curves[i]))) for i in range(team_size)
                        ]
                    if any(out_curves):
                        action["curves"] = out_curves

                actions.append(action)

            resp = {
                "type": "act_batch",
                "batchSeq": msg["batchSeq"],
                "actions": actions,
            }
            out_stream.write(_dump_line(resp))
            out_stream.flush()

        elif mtype == "shutdown":
            break


# ---------------------------------------------------------------------------
# Re-export composable `PlayerSkill` / `TeamSkillRunner` / RL Skill API (`v1.0.0`)
# ---------------------------------------------------------------------------
if __package__:
    from .haxball_skills import (  # noqa: E402, F401
        ActionAdapter,
        BarrierHoldSkill,
        CornerKickSkill,
        CurvedShotSkill,
        DribbleCarrySkill,
        GoalKickSkill,
        GoalkeeperArcSkill,
        HoldPositionSkill,
        InterceptBallSkill,
        KickTowardSkill,
        KickoffSkill,
        MoveToPointSkill,
        NoOwnGoalGuardSkill,
        NumpyMLPPolicy,
        OffsideSafeRunSkill,
        OneTouchRedirectSkill,
        PassingSkill,
        PlayerSkill,
        RLPolicySkill,
        RawActionAdapter,
        SafeClearanceSkill,
        SetPieceApproachSkill,
        ShadowMarkSkill,
        ShotLineJockeySkill,
        SkillOptionAdapter,
        SkillStatus,
        TeamAgent,
        TeamSkillRunner,
        ThrowInSkill,
        extract_player_features,
        player_feature_dim,
        run_team_agent,
    )
else:
    from haxball_skills import (  # noqa: E402, F401
        ActionAdapter,
        BarrierHoldSkill,
        CornerKickSkill,
        CurvedShotSkill,
        DribbleCarrySkill,
        GoalKickSkill,
        GoalkeeperArcSkill,
        HoldPositionSkill,
        InterceptBallSkill,
        KickTowardSkill,
        KickoffSkill,
        MoveToPointSkill,
        NoOwnGoalGuardSkill,
        NumpyMLPPolicy,
        OffsideSafeRunSkill,
        OneTouchRedirectSkill,
        PassingSkill,
        PlayerSkill,
        RLPolicySkill,
        RawActionAdapter,
        SafeClearanceSkill,
        SetPieceApproachSkill,
        ShadowMarkSkill,
        ShotLineJockeySkill,
        SkillOptionAdapter,
        SkillStatus,
        TeamAgent,
        TeamSkillRunner,
        ThrowInSkill,
        extract_player_features,
        player_feature_dim,
        run_team_agent,
    )
