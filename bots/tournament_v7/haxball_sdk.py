"""Strategy-neutral Python SDK for HaxBall Tournament v7.

Provides:
  - 60 FPS batched NDJSON stdio runner (`run_bot`) with `gc.disable()`.
  - Automatic canonical `+X` side-mirroring (`CanonicalState`, `PlayerView`,
    `BallView`, `MIRROR_LUT`, plus automatic sign inversion of `ball_omega`
    and output `curves` when playing Blue).
  - Exact `crates/haxball-core` physics constants, zero-sum 6-stat projection
    (`normalize_stat_weights`), attribute resolver (`resolve_player_stats`),
    and roster validator (`validate_roster`).
  - Low-level kinematics & geometry helpers: preallocated 64-tick `BallPredictor`
    (Stage-3 Magnus, Stage-4 wall/goalpost collisions + wall english, Stage-5
    velocity & spin damping), `steer_to_point`, `can_kick`,
    `compute_kick_velocity`, `time_to_intercept`, and `segment_circle_clearance`.

Explicitly excluded (zero tactical bias):
  - No formations, role assignments, GK positioning heuristics, shot-selection
    logic, or default stat vectors.
"""

from __future__ import annotations

import gc
import json
import math
import sys
from typing import Any, Callable, Sequence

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


# 256-entry lookup table flipping LEFT <-> RIGHT while preserving UP, DOWN,
# KICK, SPRINT, and the 2-bit KICK_POWER tier.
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

TEAM_RED = 0
TEAM_BLUE = 1

# ---------------------------------------------------------------------------
# Stadium & physics constants (crates/haxball-core/src/stadium.rs)
# ---------------------------------------------------------------------------
INV_SQRT_2 = 0.7071067811865475

# Default "huge" stadium dimensions (official v2-v7 arena)
HUGE_PITCH_HALF_WIDTH = 750.0
HUGE_PITCH_HALF_HEIGHT = 320.0
HUGE_OUTER_HALF_WIDTH = 810.0
HUGE_OUTER_HALF_HEIGHT = 360.0
HUGE_GOAL_HALF_HEIGHT = 105.0
HUGE_GOAL_DEPTH = 40.0
HUGE_KICKOFF_RADIUS = 100.0
GOALPOST_RADIUS = 8.0

# Player physics defaults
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

# Ball physics defaults
BALL_RADIUS = 10.0
BALL_INV_MASS = 1.0
BALL_DAMPING = 0.99
BALL_B_COEF = 0.5
COLLISION_ITERATIONS = 3

# Stamina & variable kick defaults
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

# Curve shots & wall english defaults
MAGNUS_COEF = 0.015
SPIN_DAMPING = 0.985
KICK_SPIN_CARRYOVER = 0.25
WALL_SPIN_RETENTION = 0.50
WALL_ENGLISH_COEF = 0.08
MAX_CURVE_STAMINA_COST = 0.10
BASE_MAX_SPIN_IMPULSE = 0.65

# 6-stat customization constants (crates/haxball-core/src/types.rs)
STAT_KEYS: tuple[str, ...] = ("cruise", "sprint", "kick", "stamina", "regen", "finesse")
MAX_COMPOUND_SPRINT_ACCEL = 0.195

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
        """Steady-state terminal cruise speed at full stamina: `a * d / (1 - d)`."""
        return self.cruise_accel * PLAYER_DAMPING / (1.0 - PLAYER_DAMPING)

    @property
    def max_sprint_speed(self) -> float:
        """Steady-state terminal sprint speed at full stamina."""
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
    """Deterministically clamp and water-fill project weights onto `sum(active) == 0.0`.

    Matches `StatWeights::normalized_for_features` in `crates/haxball-core/src/types.rs`.
    """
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
    """Resolve 6-stat zero-sum weights to validated `PlayerAttributes`.

    Matches `StatWeights::to_validated_attributes_for_features` in `types.rs`.
    """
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
    """Validate a team's 6-stat roster strictly and return clean JSON-serializable dicts.

    Raises `ValueError` if length != `team_size`, any unknown key is present,
    any value is non-finite or outside `[-1.0, 1.0]`, or any player's 6-stat
    sum deviates from `0.0` by more than `tol`.
    """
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
# Init config & canonical +X state views
# ---------------------------------------------------------------------------


class InitConfig:
    """Parsed `init` handshake configuration from `haxball-cli`."""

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
    )

    def __init__(self, msg: dict[str, Any]) -> None:
        self.team: int = int(msg.get("team", 0))
        self.is_blue: bool = self.team == TEAM_BLUE
        self.team_size: int = int(msg.get("teamSize", 5))
        self.batch_size: int = int(msg.get("batchSize", 1))
        self.pitch_half_width: float = float(msg.get("pitchHalfWidth", HUGE_PITCH_HALF_WIDTH))
        self.pitch_half_height: float = float(msg.get("pitchHalfHeight", HUGE_PITCH_HALF_HEIGHT))
        self.goal_half_height: float = float(msg.get("goalHalfHeight", HUGE_GOAL_HALF_HEIGHT))
        # Derive standard goal_depth from stadium preset dimensions
        if self.pitch_half_width >= 700.0:
            self.goal_depth: float = HUGE_GOAL_DEPTH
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
        "attributes",
    )

    def __init__(
        self,
        pid: int,
        slot: int,
        team: int,
        is_mine: bool,
        x: float,
        y: float,
        vx: float,
        vy: float,
        radius: float,
        is_kicking: bool,
        kick_cooldown: int,
        stamina: float,
        max_stamina: float,
        attributes: PlayerAttributes | None,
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


class CanonicalState:
    """Canonical `+X`-attacking state parsed from one `IpcMatchState`.

    When our team is Blue (`team == 1`), all coordinates (`x`, `vx`), ball spin
    (`ball.omega`), scores (`my_score`, `opp_score`), and kickoff phase helpers
    are transparently mirrored so the bot always attacks `+pitch_half_width`
    and defends `-pitch_half_width`.
    """

    __slots__ = (
        "match_id",
        "tick",
        "phase",
        "my_score",
        "opp_score",
        "is_our_kickoff",
        "is_opp_kickoff",
        "is_playing",
        "is_goal_scored",
        "is_finished",
        "ball",
        "my_players",
        "opp_players",
        "all_players",
        "is_blue",
    )

    def __init__(self, raw: dict[str, Any], cfg: InitConfig) -> None:
        is_blue = cfg.is_blue
        sign = -1.0 if is_blue else 1.0

        self.match_id: int = int(raw["matchId"])
        self.tick: int = int(raw["tick"])
        phase = int(raw["phase"])
        self.phase: int = phase
        self.is_blue: bool = is_blue

        scores = raw["scores"]
        if is_blue:
            self.my_score: int = int(scores[1])
            self.opp_score: int = int(scores[0])
            self.is_our_kickoff: bool = phase == PHASE_KICKOFF_BLUE
            self.is_opp_kickoff: bool = phase == PHASE_KICKOFF_RED
        else:
            self.my_score = int(scores[0])
            self.opp_score = int(scores[1])
            self.is_our_kickoff = phase == PHASE_KICKOFF_RED
            self.is_opp_kickoff = phase == PHASE_KICKOFF_BLUE

        self.is_playing: bool = phase == PHASE_PLAYING
        self.is_goal_scored: bool = phase == PHASE_GOAL_SCORED
        self.is_finished: bool = phase == PHASE_FINISHED

        b = raw["ball"]
        raw_omega = float(raw.get("ballOmega", 0.0) or 0.0)
        self.ball = BallView(
            x=sign * float(b[0]),
            y=float(b[1]),
            vx=sign * float(b[2]),
            vy=float(b[3]),
            radius=float(b[4]),
            omega=sign * raw_omega,
        )

        my_team = cfg.team
        my_players: list[PlayerView] = []
        opp_players: list[PlayerView] = []
        all_players: list[PlayerView] = []

        for p in raw["players"]:
            p_team = int(p["team"])
            is_mine = p_team == my_team
            attrs_raw = p.get("attributes")
            attrs = PlayerAttributes.from_ipc_dict(attrs_raw) if attrs_raw is not None else None
            stam = float(p.get("stamina", 1.0) if p.get("stamina") is not None else 1.0)
            max_stam_raw = p.get("maxStamina")
            if max_stam_raw is not None:
                max_stam = float(max_stam_raw)
            elif attrs is not None:
                max_stam = attrs.max_stamina
            else:
                max_stam = 1.0

            slot = len(my_players) if is_mine else len(opp_players)
            pv = PlayerView(
                pid=int(p["id"]),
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
                attributes=attrs,
            )
            all_players.append(pv)
            if is_mine:
                my_players.append(pv)
            else:
                opp_players.append(pv)

        self.my_players = my_players
        self.opp_players = opp_players
        self.all_players = all_players


# ---------------------------------------------------------------------------
# Preallocated 64-tick BallPredictor (Stages 3, 4, 5 exact physics)
# ---------------------------------------------------------------------------


class BallPredictor:
    """Zero-allocation forward ball trajectory predictor matching `haxball-core`.

    Simulates per tick:
      - Stage 3: 2D Magnus lateral acceleration + position integration
      - Stage 4: Iterative collisions (`collision_iterations=3`) against the 4
        goalposts, 6 pitch boundary walls, and 6 goal-net segments with exact
        restitution and wall-english spin rebound
      - Stage 5: Exponential velocity damping (`0.99`) and spin damping (`0.985`)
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
    ) -> None:
        if cfg is not None:
            pitch_half_width = cfg.pitch_half_width
            pitch_half_height = cfg.pitch_half_height
            goal_half_height = cfg.goal_half_height
            goal_depth = cfg.goal_depth
            curve_enabled = cfg.curve_shots_enabled
            magnus_coef = cfg.magnus_coef
            spin_damping = cfg.spin_damping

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

        # Preallocated buffers (index 0 = initial state, index t = state after t ticks)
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
        self._posts = (
            (-pw, -gh),
            (-pw, gh),
            (pw, -gh),
            (pw, gh),
        )
        # (x0, y0, x1, y1, b_coef, fallback_nx, fallback_ny)
        self._pitch_segs = (
            (-pw, -ph, pw, -ph, 1.0, 0.0, 1.0),    # top sideline
            (-pw, ph, pw, ph, 1.0, 0.0, -1.0),     # bottom sideline
            (-pw, -ph, -pw, -gh, 1.0, 1.0, 0.0),   # left endline top
            (-pw, gh, -pw, ph, 1.0, 1.0, 0.0),     # left endline bottom
            (pw, -ph, pw, -gh, 1.0, -1.0, 0.0),    # right endline top
            (pw, gh, pw, ph, 1.0, -1.0, 0.0),      # right endline bottom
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
    ) -> int:
        """Roll the ball forward up to `ticks` (default `max_ticks`) into preallocated buffers.

        Populates `self.xs[0..=n]`, `self.ys[0..=n]`, `self.vxs[0..=n]`,
        `self.vys[0..=n]`, `self.omegas[0..=n]` and returns `n` (number of
        simulated ticks; `self.count = n`).
        """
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
            # Stage 3: Magnus + position integration
            if curve_on and omega != 0.0:
                k = mag_c * omega
                nvx = vx - k * vy
                nvy = vy + k * vx
                vx = nvx
                vy = nvy
            x += vx
            y += vy

            # Stage 4: Iterative collisions (fast bounding check skips interior ticks)
            near_x = x > near_x_thresh or x < -near_x_thresh
            near_y = y > near_y_thresh or y < -near_y_thresh
            if near_x or near_y:
                for _ in range(iters):
                    # Goalposts (only possible near endlines)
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
                                        # out_n = (-nx, -ny), tangent = (-out_n.y, out_n.x) = (ny, -nx)
                                        sc = wall_eng * omega * pre_spd
                                        vx += ny * sc
                                        vy -= nx * sc
                                        omega *= wall_ret

                    # Pitch boundary segments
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

                    # Goal net segments (only if ball is near/past goal line)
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

            # Stage 5: Exponential velocity & spin damping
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

        self.count = sim_ticks
        return sim_ticks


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


def steer_to_point(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    *,
    damping: float = PLAYER_DAMPING,
    arrive_radius: float = 2.0,
    brake_lead: float = 1.0,
    sprint: bool = False,
) -> int:
    """Compute 8-way directional input (+ optional `SPRINT`) to reach `(tx, ty)`.

    Uses velocity-compensated lead (`coast = damping / (1 - damping)`) scaled by
    `brake_lead` (`1.0` = exact coast-stop at target, `0.0` = pure proportional seek).
    """
    coast = (damping / (1.0 - damping)) * brake_lead if damping < 1.0 else 0.0
    ex = tx - (px + pvx * coast)
    ey = ty - (py + pvy * coast)
    dist_sq = ex * ex + ey * ey
    if dist_sq <= arrive_radius * arrive_radius:
        return INPUT_NONE

    # 8-way quantization using tan(22.5°) = sqrt(2) - 1 ≈ 0.41421356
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
    """Estimate ticks required for a disc with `(accel, damping)` to reach within `radius` of `(tx, ty)`.

    Returns `0` if already within `radius`, or `None` if unreachable within `max_ticks`.
    """
    dx = tx - px
    dy = ty - py
    r_sq = radius * radius
    if dx * dx + dy * dy <= r_sq:
        return 0

    x = px
    y = py
    vx = pvx
    vy = pvy
    _sqrt = math.sqrt
    for t in range(1, max_ticks + 1):
        ex = tx - x
        ey = ty - y
        d_sq = ex * ex + ey * ey
        if d_sq <= r_sq:
            return t - 1
        d = _sqrt(d_sq)
        inv_d = 1.0 / d
        vx = (vx + ex * inv_d * accel) * damping
        vy = (vy + ey * inv_d * accel) * damping
        x += vx
        y += vy
        nx = tx - x
        ny = ty - y
        if nx * nx + ny * ny <= r_sq:
            return t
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
    """Signed clearance between segment `AB` and circle `(cx, cy, radius)`.

    Returns `distance(AB, center) - radius` (`> 0` clear, `<= 0` blocked/touching).
    """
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


# ---------------------------------------------------------------------------
# 60 FPS batched NDJSON stdio runner (`run_bot`)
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
) -> None:
    """Run a HaxBall IPC bot over batched NDJSON `stdin`/`stdout`.

    Protocol details verified against `crates/haxball-cli/src/ipc.rs`:
      - Sends `{"type": "ready", "teamName": team_name, "roster": [...]}` on `init`.
      - Mirrors Blue (`team == 1`) states into canonical `+X` coordinates before
        calling `step_fn(state, cfg)`.
      - Mirrors returned `inputs` via `MIRROR_LUT` and negates returned `curves`
        automatically when playing Blue.
      - `step_fn` may return either `inputs` (`Sequence[int]` of length `team_size`)
        or `(inputs, curves)` where `curves` is a `Sequence[int]` in `-100..=100`.
    """
    if disable_gc:
        gc.disable()

    in_stream = stdin if stdin is not None else sys.stdin
    out_stream = stdout if stdout is not None else sys.stdout
    loads = json.loads
    dumps = json.dumps
    mirror_lut = MIRROR_LUT

    validated_roster: list[dict[str, float]] | None = None
    if roster is not None:
        validated_roster = validate_roster(roster, team_size=len(roster))

    cfg: InitConfig | None = None

    for raw_line in in_stream:
        line = raw_line.strip()
        if not line:
            continue
        msg = loads(line)
        mtype = msg.get("type")

        if mtype == "init":
            cfg = InitConfig(msg)
            if validated_roster is not None and len(validated_roster) != cfg.team_size:
                validated_roster = validate_roster(roster, team_size=cfg.team_size)  # type: ignore[arg-type]
            if init_fn is not None:
                init_fn(cfg)
            ready_msg: dict[str, Any] = {
                "type": "ready",
                "teamName": team_name,
            }
            if validated_roster is not None:
                ready_msg["roster"] = validated_roster
            out_stream.write(dumps(ready_msg, separators=(",", ":")) + "\n")
            out_stream.flush()

        elif mtype == "reset_matches":
            if reset_fn is not None and cfg is not None:
                reset_fn([int(mid) for mid in msg.get("matchIds", ())], cfg)

        elif mtype == "step_batch":
            if cfg is None:
                continue
            is_blue = cfg.is_blue
            team_size = cfg.team_size
            actions: list[dict[str, Any]] = []

            for raw_state in msg.get("states", ()):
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
            out_stream.write(dumps(resp, separators=(",", ":")) + "\n")
            out_stream.flush()

        elif mtype == "shutdown":
            break
