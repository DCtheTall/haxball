"""Composable multi-tick `PlayerSkill`, `TeamSkillRunner`, `RLPolicySkill`, and RL `ActionAdapter`s.

Inspired by `fencing_sdk`'s `Skill` / `SkillRunner` / `FencerAgent` / `ActionAdapter`
architecture, adapted for multi-agent 5v5 and 11v11 HaxBall teams with strict
60 FPS (`<= 16 ms` batch-10) real-time performance and zero tactical bias:

  - **Stateful Multi-Tick Skills (`PlayerSkill`, `SkillStatus`, `TeamSkillRunner`)**:
    Each player slot `0..team_size-1` runs an independent 60 Hz motor skill
    (`MoveToPointSkill`, `InterceptBallSkill`, `KickTowardSkill`,
    `SetPieceApproachSkill`, `HoldPositionSkill`, or custom/RL skills) with clean
    preemption and automatic phase-reset clearing on `GoalScored` / `Kickoff` /
    `SetPiece` transitions.
  - **Plug-in Subtask RL (`extract_player_features`, `RLPolicySkill`, `NumpyMLPPolicy`)**:
    Attach a trained RL policy (pure-NumPy MLP, PyTorch, ONNX, or any callable)
    to *specific* player slots or game situations (e.g., GK shot-stopping,
    1v1 dribbling/finishing, or set-piece execution) while heuristics or other
    skills control the rest of the team.
  - **Composable `TeamAgent` + `run_team_agent`**:
    Manages per-`match_id` `TeamSkillRunner` pools inside `sdk.run_bot(..., zero_alloc=True)`
    so coaches implement `decide(state, cfg, runner)` cleanly.
  - **Hierarchical RL `ActionAdapter`s (`RawActionAdapter`, `SkillOptionAdapter`)**:
    Maps per-player RL actions (60 Hz raw or 10–15 Hz skill options + continuous
    target parameters) into 60 Hz `(inputs, curves)` for training or inference.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import Enum
import math
from typing import Any, Callable, Sequence

if __package__:
    from . import haxball_sdk as sdk
else:
    import haxball_sdk as sdk


class SkillStatus(str, Enum):
    """Execution status returned by `PlayerSkill.step(...)`."""

    RUNNING = "running"
    DONE = "done"


class PlayerSkill(ABC):
    """Stateful multi-tick HaxBall skill executed at 60 Hz for a single player slot."""

    name: str = "PlayerSkill"

    def __init__(self) -> None:
        self.ticks: int = 0

    def reset(self) -> None:
        """Reset internal skill counters/state when newly assigned to a slot."""
        self.ticks = 0

    @abstractmethod
    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        """Advance the skill by one 60 Hz tick.

        Returns `(input_bits, curve_i8, SkillStatus)` in canonical `+X` coordinates.
        """


class TeamSkillRunner:
    """Per-match 60 Hz motor controller managing one active `PlayerSkill` per player slot."""

    __slots__ = (
        "team_size",
        "active",
        "overrides",
        "_last_phase",
        "_last_set_piece_kind",
    )

    def __init__(self, team_size: int) -> None:
        self.team_size: int = team_size
        self.active: list[PlayerSkill | None] = [None] * team_size
        self.overrides: list[tuple[int, int] | None] = [None] * team_size
        self._last_phase: int = -1
        self._last_set_piece_kind: int = -1

    def clear_all(self) -> None:
        """Clear all active skills and single-tick overrides."""
        for i in range(self.team_size):
            self.active[i] = None
            self.overrides[i] = None

    def clear_slot(self, slot: int) -> None:
        self.active[slot] = None
        self.overrides[slot] = None

    def set_skill(self, slot: int, skill: PlayerSkill | None, *, reset: bool = True) -> None:
        """Assign (preempt) a `PlayerSkill` on `slot`, or clear if `None`."""
        self.overrides[slot] = None
        self.active[slot] = skill
        if skill is not None and reset:
            skill.reset()

    def set_raw(self, slot: int, bits: int, curve: int = 0, *, clear_skill: bool = True) -> None:
        """Issue a direct single-tick `(bits, curve)` override on `slot`."""
        if clear_skill:
            self.active[slot] = None
        self.overrides[slot] = (bits & 0xFF, max(-100, min(100, int(curve))))

    def is_running(self, slot: int) -> bool:
        return self.active[slot] is not None

    def active_name(self, slot: int) -> str | None:
        sk = self.active[slot]
        return sk.name if sk is not None else None

    def sync_phase(self, state: sdk.CanonicalState) -> bool:
        """Auto-clear in-flight skills on discrete match phase transitions.

        Clears whenever entering `GoalScored`, `Finished`, a kickoff, or a new
        set-piece kind. Returns `True` if a reset occurred.
        """
        phase = state.phase
        sp_kind = state.set_piece_kind
        changed = False
        if self._last_phase != -1:
            if phase != self._last_phase and (
                phase in (
                    sdk.PHASE_GOAL_SCORED,
                    sdk.PHASE_FINISHED,
                    sdk.PHASE_KICKOFF_RED,
                    sdk.PHASE_KICKOFF_BLUE,
                    sdk.PHASE_SET_PIECE_RED,
                    sdk.PHASE_SET_PIECE_BLUE,
                )
                or self._last_phase in (
                    sdk.PHASE_GOAL_SCORED,
                    sdk.PHASE_KICKOFF_RED,
                    sdk.PHASE_KICKOFF_BLUE,
                )
            ):
                self.clear_all()
                changed = True
            elif sp_kind != self._last_set_piece_kind and sp_kind != sdk.SET_PIECE_NONE:
                self.clear_all()
                changed = True
        self._last_phase = phase
        self._last_set_piece_kind = sp_kind
        return changed

    def step_all(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[list[int], list[int]]:
        """Step every slot by one 60 Hz tick and return `(inputs, curves)`."""
        n = min(self.team_size, len(state.my_players))
        inputs = [sdk.INPUT_NONE] * self.team_size
        curves = [0] * self.team_size
        for slot in range(n):
            ov = self.overrides[slot]
            if ov is not None:
                inputs[slot], curves[slot] = ov
                self.overrides[slot] = None
                continue
            sk = self.active[slot]
            if sk is None:
                continue
            bits, crv, status = sk.step(state, cfg, slot, pred)
            sk.ticks += 1
            inputs[slot] = bits & 0xFF
            curves[slot] = -100 if crv < -100 else (100 if crv > 100 else int(crv))
            if status == SkillStatus.DONE:
                self.active[slot] = None
        return inputs, curves


# ---------------------------------------------------------------------------
# Strategy-neutral built-in motor skills (zero tactical bias)
# ---------------------------------------------------------------------------


class HoldPositionSkill(PlayerSkill):
    """Hold a target `(tx, ty)` with active-rest deadband for fast stamina regen."""

    name = "HoldPosition"

    def __init__(
        self,
        tx: float,
        ty: float,
        *,
        deadband: float = 18.0,
        sprint_dist: float = 0.0,
        min_sprint_stamina_ratio: float = 0.45,
        duration_ticks: int | None = None,
    ) -> None:
        super().__init__()
        self.tx = tx
        self.ty = ty
        self.deadband = deadband
        self.sprint_dist = sprint_dist
        self.min_sprint_stamina_ratio = min_sprint_stamina_ratio
        self.duration_ticks = duration_ticks

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        p = state.my_players[slot]
        sprint = False
        if self.sprint_dist > 0.0 and p.stamina_ratio >= self.min_sprint_stamina_ratio:
            dx = self.tx - p.x
            dy = self.ty - p.y
            sprint = (dx * dx + dy * dy) > (self.sprint_dist * self.sprint_dist)
        bits = sdk.steer_pd(
            p.x, p.y, p.vx, p.vy, self.tx, self.ty,
            arrive_tau=4.0, max_speed=4.8 if sprint else 3.4, deadband=self.deadband, sprint=sprint,
        )
        done = self.duration_ticks is not None and (self.ticks + 1) >= self.duration_ticks
        return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)


class MoveToPointSkill(PlayerSkill):
    """Steer to `(tx, ty)` and finish once within `arrive_radius` (or `max_ticks`)."""

    name = "MoveToPoint"

    def __init__(
        self,
        tx: float,
        ty: float,
        *,
        arrive_radius: float = 14.0,
        sprint: bool = False,
        min_sprint_stamina_ratio: float = 0.25,
        max_ticks: int | None = None,
    ) -> None:
        super().__init__()
        self.tx = tx
        self.ty = ty
        self.arrive_radius = arrive_radius
        self.sprint = sprint
        self.min_sprint_stamina_ratio = min_sprint_stamina_ratio
        self.max_ticks = max_ticks

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        p = state.my_players[slot]
        dx = self.tx - p.x
        dy = self.ty - p.y
        if dx * dx + dy * dy <= self.arrive_radius * self.arrive_radius:
            return sdk.INPUT_NONE, 0, SkillStatus.DONE
        use_sprint = self.sprint and p.stamina_ratio >= self.min_sprint_stamina_ratio
        bits = sdk.steer_pd(
            p.x, p.y, p.vx, p.vy, self.tx, self.ty,
            arrive_tau=2.6, max_speed=4.8 if use_sprint else 3.4,
            deadband=min(2.0, self.arrive_radius * 0.25),
            sprint=use_sprint,
        )
        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)


class InterceptBallSkill(PlayerSkill):
    """Intercept the predicted ball trajectory using table-backed `time_to_intercept_traj`."""

    name = "InterceptBall"

    def __init__(
        self,
        *,
        sprint: bool = True,
        min_sprint_stamina_ratio: float = 0.20,
        kick_on_reach: bool = False,
        kick_tier: int = sdk.KICK_TIER_STANDARD,
        curve: int = 0,
        max_ticks: int | None = None,
    ) -> None:
        super().__init__()
        self.sprint = sprint
        self.min_sprint_stamina_ratio = min_sprint_stamina_ratio
        self.kick_on_reach = kick_on_reach
        self.kick_tier = kick_tier
        self.curve = curve
        self.max_ticks = max_ticks

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        p = state.my_players[slot]
        b = state.ball
        use_sprint = self.sprint and p.stamina_ratio >= self.min_sprint_stamina_ratio
        tx, ty = b.x, b.y
        if pred is not None and pred.count > 0:
            hit = sdk.time_to_intercept_traj(
                p.x, p.y, p.vx, p.vy, pred.xs, pred.ys, pred.count,
                accel=p.effective_accel(sprinting=use_sprint),
            )
            if hit is not None:
                tx, ty = hit[1], hit[2]
        bits = sdk.steer_pd(
            p.x, p.y, p.vx, p.vy, tx, ty,
            tvx=b.vx * 0.5, tvy=b.vy * 0.5, arrive_tau=2.2, max_speed=4.8, deadband=1.5, sprint=use_sprint,
        )
        crv = 0
        reached = sdk.can_kick(
            p.x, p.y, b.x, b.y,
            kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown,
        )
        if reached and self.kick_on_reach:
            bits = sdk.make_input(bits | sdk.INPUT_KICK, kick_tier=self.kick_tier)
            crv = self.curve
            return bits, crv, SkillStatus.DONE
        done = reached or (self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks)
        return bits, crv, (SkillStatus.DONE if done else SkillStatus.RUNNING)


class KickTowardSkill(PlayerSkill):
    """Orbit behind the ball and strike it toward `(target_x, target_y)` with optional curve."""

    name = "KickToward"

    def __init__(
        self,
        target_x: float,
        target_y: float,
        *,
        kick_tier: int = sdk.KICK_TIER_STANDARD,
        curve: int = 0,
        align_dot: float = 0.85,
        sprint: bool = True,
        min_sprint_stamina_ratio: float = 0.20,
        max_ticks: int | None = 60,
    ) -> None:
        super().__init__()
        self.target_x = target_x
        self.target_y = target_y
        self.kick_tier = kick_tier
        self.curve = curve
        self.align_dot = align_dot
        self.sprint = sprint
        self.min_sprint_stamina_ratio = min_sprint_stamina_ratio
        self.max_ticks = max_ticks

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        p = state.my_players[slot]
        b = state.ball
        aim_x = self.target_x - b.x
        aim_y = self.target_y - b.y
        aim_d = math.hypot(aim_x, aim_y)
        ux, uy = (aim_x / aim_d, aim_y / aim_d) if aim_d > 1e-6 else (1.0, 0.0)

        use_sprint = self.sprint and p.stamina_ratio >= self.min_sprint_stamina_ratio
        if sdk.can_kick(
            p.x, p.y, b.x, b.y,
            kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown,
        ):
            dx = b.x - p.x
            dy = b.y - p.y
            bd = math.hypot(dx, dy)
            if bd > 1e-6 and (dx * ux + dy * uy) / bd >= self.align_dot:
                bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=self.kick_tier)
                return bits, self.curve, SkillStatus.DONE

        # Approach into the kick annulus along `-aim` with drive-through momentum
        stage_x = b.x + b.vx * 2.0 - ux * 22.0
        stage_y = b.y + b.vy * 2.0 - uy * 22.0
        if ((p.x - b.x) * ux + (p.y - b.y) * uy) > 3.0 and math.hypot(p.x - b.x, p.y - b.y) < 75.0:
            bits = sdk.steer_around_circle(
                p.x, p.y, p.vx, p.vy, stage_x, stage_y, b.x, b.y,
                avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 3.0,
                margin=8.0, sprint=use_sprint,
            )
        else:
            bits = sdk.steer_pd(
                p.x, p.y, p.vx, p.vy, stage_x, stage_y,
                tvx=b.vx * 0.75, tvy=b.vy * 0.75, arrive_tau=2.0, max_speed=4.8, deadband=1.5, sprint=use_sprint,
            )
        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)


class SetPieceApproachSkill(PlayerSkill):
    """Collision-free 2-stage outdoor set-piece delivery using `sdk.safe_set_piece_approach`."""

    name = "SetPieceApproach"

    def __init__(
        self,
        target_x: float,
        target_y: float,
        *,
        kick_tier: int = sdk.KICK_TIER_STANDARD,
        curve: int = 0,
        stage_dist: float = 28.0,
        align_dot: float = 0.85,
        sprint: bool = True,
        max_ticks: int | None = 180,
    ) -> None:
        super().__init__()
        self.target_x = target_x
        self.target_y = target_y
        self.kick_tier = kick_tier
        self.curve = curve
        self.stage_dist = stage_dist
        self.align_dot = align_dot
        self.sprint = sprint
        self.max_ticks = max_ticks

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        if not state.is_our_set_piece:
            return sdk.INPUT_NONE, 0, SkillStatus.DONE
        p = state.my_players[slot]
        sx, sy = state.set_piece_spot_x, state.set_piece_spot_y
        bits, ready = sdk.safe_set_piece_approach(
            p.x, p.y, p.vx, p.vy, sx, sy,
            self.target_x - sx, self.target_y - sy,
            stage_dist=self.stage_dist, align_dot=self.align_dot,
            kick_range=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + cfg.kick_margin,
            sprint=self.sprint and p.stamina_ratio > 0.25,
        )
        if ready and p.kick_cooldown == 0:
            k_bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=self.kick_tier)
            return k_bits, self.curve, SkillStatus.DONE
        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)


# ---------------------------------------------------------------------------
# Specialized 11v11 Outdoor Soccer Motor Skills (zero tactical bias)
# ---------------------------------------------------------------------------


class ThrowInSkill(PlayerSkill):
    """Collision-free 2-stage sideline Throw-In delivery (zero accidental OOB bumps).

    Routes the taker onto the outer sideline apron (`|y| > ph`) *before* sliding
    behind `(sx, sy)` so the player never walks through the ball, and clamps the
    aim vector strictly inward (`|uy_inward| >= 0.35`) so the throw-in never
    skims back out of bounds.
    """

    name = "ThrowIn"

    def __init__(
        self,
        target_x: float,
        target_y: float,
        *,
        kick_tier: int = sdk.KICK_TIER_STANDARD,
        curve: int = 0,
        stage_dist: float = 28.0,
        align_dot: float = 0.85,
        sprint: bool = True,
        max_ticks: int | None = 220,
    ) -> None:
        super().__init__()
        self.target_x = target_x
        self.target_y = target_y
        self.kick_tier = kick_tier
        self.curve = curve
        self.stage_dist = stage_dist
        self.align_dot = align_dot
        self.sprint = sprint
        self.max_ticks = max_ticks

    def _inward_aim(self, sx: float, sy: float, cfg: sdk.InitConfig) -> tuple[float, float]:
        side = 1.0 if sy >= 0.0 else -1.0  # +1 bottom sideline, -1 top sideline
        ax = self.target_x - sx
        ay = self.target_y - sy
        d = math.hypot(ax, ay)
        ux, uy = (ax / d, ay / d) if d > 1e-6 else (0.0, -side)
        # Enforce strictly inward Y component (toward pitch interior)
        inward_y = -uy * side
        if inward_y < 0.38:
            uy = -side * 0.45
            ux = math.copysign(math.sqrt(max(0.0, 1.0 - uy * uy)), ux if abs(ux) > 1e-6 else 1.0)
        # Keep away from endlines when throwing near corners
        pw = cfg.pitch_half_width
        if sx < -pw + 120.0 and ux < 0.25:
            ux = 0.35
            uy = -side * math.sqrt(max(0.0, 1.0 - ux * ux))
        elif sx > pw - 120.0 and ux > -0.25:
            ux = -0.35
            uy = -side * math.sqrt(max(0.0, 1.0 - ux * ux))
        norm = math.hypot(ux, uy)
        return (ux / norm, uy / norm) if norm > 1e-9 else (0.0, -side)

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        if not state.is_our_set_piece or state.set_piece_kind != sdk.SET_PIECE_THROW_IN:
            return sdk.INPUT_NONE, 0, SkillStatus.DONE

        p = state.my_players[slot]
        sx, sy = state.set_piece_spot_x, state.set_piece_spot_y
        ph = cfg.pitch_half_height
        side = 1.0 if sy >= 0.0 else -1.0
        ux, uy = self._inward_aim(sx, sy, cfg)
        dist_b = math.hypot(p.x - sx, p.y - sy)
        use_sprint = self.sprint and p.stamina_ratio > 0.25 and dist_b > 95.0

        # Strictly require taker to be outside the sideline apron before kicking
        outside_sideline = (p.y * side) >= (ph + 4.0)
        if outside_sideline and sdk.can_kick(
            p.x, p.y, sx, sy, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown
        ):
            dx = sx - p.x
            dy = sy - p.y
            bd = math.hypot(dx, dy)
            if bd > 1e-6:
                kux, kuy = dx / bd, dy / bd
                inward_ok = (-kuy * side) >= 0.35
                endline_ok = (
                    (sx >= -cfg.pitch_half_width + 120.0 or kux >= 0.15)
                    and (sx <= cfg.pitch_half_width - 120.0 or kux <= -0.15)
                )
                if inward_ok and endline_ok and (kux * ux + kuy * uy) >= self.align_dot:
                    k_bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=self.kick_tier)
                    return k_bits, self.curve, SkillStatus.DONE

        # Radial cushion guard: if misaligned and within 26.8u of ball, step radially back first
        if dist_b < 26.8 and dist_b > 1e-6:
            bx = sx + ((p.x - sx) / dist_b) * 34.0
            by = sy + ((p.y - sy) / dist_b) * 34.0
            bits = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, bx, by, sprint=False)
            done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
            return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)

        # Stage 1: If inside the pitch, exit onto the outer apron well clear of the ball first
        if (p.y * side) < (ph + 16.0):
            apron_y = sy + side * 42.0
            if abs(p.x - sx) < 58.0:
                shift_x = 64.0 if p.x >= sx else -64.0
                if abs(sx + shift_x) > cfg.pitch_half_width + 55.0:
                    shift_x = -shift_x
                wp_x = sx + shift_x
            else:
                wp_x = p.x
            bits = sdk.steer_around_circle(
                p.x, p.y, p.vx, p.vy, wp_x, apron_y, sx, sy,
                avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 16.0,
                margin=14.0, sprint=use_sprint,
            )
        else:
            # Stage 2: On the outer apron -> slide cleanly behind the ball along -aim
            tx = sx - ux * self.stage_dist
            ty = sy - uy * self.stage_dist
            if (ty * side) < (ph + 12.0):
                ty = sy + side * 16.0
            bits = sdk.steer_around_circle(
                p.x, p.y, p.vx, p.vy, tx, ty, sx, sy,
                avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 8.0,
                margin=10.0, sprint=use_sprint,
            )

        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)


class CornerKickSkill(PlayerSkill):
    """Collision-free 2-stage L-bracket Corner Kick delivery (zero corner-bump OOB turnovers).

    Routes the taker into the outer corner quadrant (`x >= pw + 6` AND `|y| >= ph + 6`)
    via an L-bracket apron waypoint so the player never grazes `(pw, ±ph)`, then
    steps into `(sx - ux * 27, sy - uy * 27)` and fires strictly inward (with
    optional auto in-swinging Magnus curve).
    """

    name = "CornerKick"

    def __init__(
        self,
        target_x: float,
        target_y: float,
        *,
        kick_tier: int = sdk.KICK_TIER_POWER,
        curve: int | None = None,
        stage_dist: float = 27.0,
        align_dot: float = 0.85,
        sprint: bool = True,
        max_ticks: int | None = 220,
    ) -> None:
        super().__init__()
        self.target_x = target_x
        self.target_y = target_y
        self.kick_tier = kick_tier
        self.curve = curve
        self.stage_dist = stage_dist
        self.align_dot = align_dot
        self.sprint = sprint
        self.max_ticks = max_ticks

    def _inward_aim(self, sx: float, sy: float) -> tuple[float, float]:
        side = 1.0 if sy >= 0.0 else -1.0  # +1 bottom corner, -1 top corner
        ax = self.target_x - sx
        ay = self.target_y - sy
        d = math.hypot(ax, ay)
        ux, uy = (ax / d, ay / d) if d > 1e-6 else (-0.7071, -0.7071 * side)
        # Must point strictly inward from the corner flag (+pw, ±ph)
        if ux > -0.35:
            ux = -0.45
        if (-uy * side) < 0.35:
            uy = -side * 0.45
        norm = math.hypot(ux, uy)
        return (ux / norm, uy / norm) if norm > 1e-9 else (-0.7071, -0.7071 * side)

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        if not state.is_our_set_piece or state.set_piece_kind != sdk.SET_PIECE_CORNER_KICK:
            return sdk.INPUT_NONE, 0, SkillStatus.DONE

        p = state.my_players[slot]
        sx, sy = state.set_piece_spot_x, state.set_piece_spot_y
        pw, ph = cfg.pitch_half_width, cfg.pitch_half_height
        side = 1.0 if sy >= 0.0 else -1.0
        ux, uy = self._inward_aim(sx, sy)
        dist_b = math.hypot(p.x - sx, p.y - sy)
        use_sprint = self.sprint and p.stamina_ratio > 0.25 and dist_b > 110.0

        # Auto in-swinging curve when curve is None (in +Y-down coords: top=-65, bottom=+65)
        if self.curve is None:
            crv = (65 if side > 0.0 else -65) if cfg.curve_shots_enabled else 0
        else:
            crv = self.curve

        in_corner_quad = (p.x >= pw + 5.0) and ((p.y * side) >= ph + 5.0)
        if in_corner_quad and sdk.can_kick(
            p.x, p.y, sx, sy, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown
        ):
            dx = sx - p.x
            dy = sy - p.y
            bd = math.hypot(dx, dy)
            if bd > 1e-6 and (dx * ux + dy * uy) / bd >= self.align_dot:
                k_bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=self.kick_tier)
                return k_bits, crv, SkillStatus.DONE

        # 2-stage L-bracket routing into outer corner quadrant (never cutting across the ball)
        if not in_corner_quad:
            if (p.y * side) < (ph + 26.0):
                # First step onto the sideline apron well left of the corner flag
                wp_x = min(p.x, pw - 64.0) if p.x > pw - 64.0 else p.x
                wp_y = sy + side * 44.0
            else:
                # Already deep on the sideline apron -> slide past x = pw + 36 into corner quadrant
                wp_x = pw + 38.0
                wp_y = sy + side * 44.0
            bits = sdk.steer_around_circle(
                p.x, p.y, p.vx, p.vy, wp_x, wp_y, sx, sy,
                avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 14.0,
                margin=14.0, sprint=use_sprint,
            )
        else:
            tx = max(pw + 7.0, sx - ux * self.stage_dist)
            ty = sy - uy * self.stage_dist
            if (ty * side) < (ph + 7.0):
                ty = sy + side * 12.0
            bits = sdk.steer_around_circle(
                p.x, p.y, p.vx, p.vy, tx, ty, sx, sy,
                avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 6.0,
                margin=10.0, sprint=use_sprint,
            )

        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)


class GoalKickSkill(PlayerSkill):
    """Collision-free Goal Kick skill for `slot 0` GK (36u safety-ring orbit, strictly forward aim).

    Prevents accidental passive touches while orbiting the goal-box ball and
    enforces a forward-outward aim (`ux >= 0.25`) so the keeper never kicks
    across its own goal mouth.
    """

    name = "GoalKick"

    def __init__(
        self,
        target_x: float,
        target_y: float,
        *,
        kick_tier: int = sdk.KICK_TIER_POWER,
        curve: int = 0,
        wait_ticks: int = 6,
        stage_dist: float = 28.0,
        align_dot: float = 0.96,
        sprint: bool = False,
        max_ticks: int | None = 180,
    ) -> None:
        super().__init__()
        self.target_x = target_x
        self.target_y = target_y
        self.kick_tier = kick_tier
        self.curve = curve
        self.wait_ticks = max(0, wait_ticks)
        self.stage_dist = stage_dist
        self.align_dot = align_dot
        self.sprint = sprint
        self.max_ticks = max_ticks

    def _forward_aim(self, sx: float, sy: float) -> tuple[float, float]:
        ax = self.target_x - sx
        ay = self.target_y - sy
        d = math.hypot(ax, ay)
        ux, uy = (ax / d, ay / d) if d > 1e-6 else (1.0, 0.0)
        if ux < 0.25:
            ux = 0.35
            uy = math.copysign(math.sqrt(max(0.0, 1.0 - ux * ux)), uy if abs(uy) > 1e-6 else 1.0)
        norm = math.hypot(ux, uy)
        return (ux / norm, uy / norm) if norm > 1e-9 else (1.0, 0.0)

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        if not state.is_our_set_piece or state.set_piece_kind != sdk.SET_PIECE_GOAL_KICK:
            return sdk.INPUT_NONE, 0, SkillStatus.DONE
        if state.set_piece_kicker_slot is not None and slot != state.set_piece_kicker_slot:
            return sdk.INPUT_NONE, 0, SkillStatus.DONE

        p = state.my_players[slot]
        sx, sy = state.set_piece_spot_x, state.set_piece_spot_y
        ux, uy = self._forward_aim(sx, sy)

        dx = sx - p.x
        dy = sy - p.y
        bd = math.hypot(dx, dy)
        aligned = bd > 1e-6 and (dx * ux + dy * uy) / bd >= self.align_dot

        if self.ticks >= self.wait_ticks and aligned and sdk.can_kick(
            p.x, p.y, sx, sy, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown
        ):
            k_bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=self.kick_tier)
            return k_bits, self.curve, SkillStatus.DONE

        # Radial cushion guard: step cleanly back to 36u safety ring before orbiting
        if bd < 28.5 and not (aligned and self.ticks >= self.wait_ticks) and bd > 1e-6:
            bx = sx + ((p.x - sx) / bd) * 38.0
            by = sy + ((p.y - sy) / bd) * 38.0
            bits = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, bx, by, sprint=False)
            done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
            return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)

        # Orbit at 36u safety radius until aligned, then step cleanly into stage_dist
        dist = self.stage_dist if (aligned and self.ticks >= self.wait_ticks) else 36.0
        tx = sx - ux * dist
        ty = sy - uy * dist
        bits = sdk.steer_around_circle(
            p.x, p.y, p.vx, p.vy, tx, ty, sx, sy,
            avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 4.0,
            margin=10.0, sprint=self.sprint and p.stamina_ratio > 0.30,
        )
        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)


class BarrierHoldSkill(PlayerSkill):
    """Hold a defensive mark safely outside the opposing free-kick barrier ring in active rest."""

    name = "BarrierHold"

    def __init__(
        self,
        target_x: float,
        target_y: float,
        *,
        clearance: float = 185.0,
        deadband: float = 18.0,
        sprint_dist: float = 240.0,
    ) -> None:
        super().__init__()
        self.target_x = target_x
        self.target_y = target_y
        self.clearance = clearance
        self.deadband = deadband
        self.sprint_dist = sprint_dist

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        if not state.is_opp_set_piece:
            return sdk.INPUT_NONE, 0, SkillStatus.DONE

        p = state.my_players[slot]
        sx, sy = state.set_piece_spot_x, state.set_piece_spot_y
        min_r = max(self.clearance, cfg.set_piece_barrier_radius + sdk.PLAYER_RADIUS + 18.0)

        # Project target radially outside the barrier ring if inside
        tx, ty = self.target_x, self.target_y
        dx = tx - sx
        dy = ty - sy
        d = math.hypot(dx, dy)
        if d < min_r:
            if d > 1e-6:
                tx = sx + (dx / d) * min_r
                ty = sy + (dy / d) * min_r
            else:
                tx = sx - min_r
                ty = sy
        # On opposing GoalKick, also keep strictly outside opponent's penalty box
        if (
            state.set_piece_kind == sdk.SET_PIECE_GOAL_KICK
            and cfg.goal_box_depth > 0.0
            and cfg.goal_box_half_height > 0.0
        ):
            box_x_lim = cfg.pitch_half_width - cfg.goal_box_depth - sdk.PLAYER_RADIUS - 12.0
            box_y_lim = cfg.goal_box_half_height + sdk.PLAYER_RADIUS + 12.0
            if tx > box_x_lim and abs(ty) < box_y_lim:
                tx = box_x_lim
        # Clamp inside pitch
        tx = max(-cfg.pitch_half_width + 20.0, min(cfg.pitch_half_width - 20.0, tx))
        ty = max(-cfg.pitch_half_height + 20.0, min(cfg.pitch_half_height - 20.0, ty))

        use_sprint = (
            self.sprint_dist > 0.0
            and p.stamina_ratio > 0.45
            and ((tx - p.x) ** 2 + (ty - p.y) ** 2) > (self.sprint_dist * self.sprint_dist)
        )
        bits = sdk.steer_around_circle(
            p.x, p.y, p.vx, p.vy, tx, ty, sx, sy,
            avoid_radius=cfg.set_piece_barrier_radius + sdk.PLAYER_RADIUS + 8.0,
            margin=12.0, deadband=self.deadband, sprint=use_sprint,
        )
        return bits, 0, SkillStatus.RUNNING


class OffsideSafeRunSkill(PlayerSkill):
    """Run to `(target_x, target_y)` while strictly respecting FIFA Law 11 offside.

    - If `p.is_offside_flagged` is True (from engine IPC), actively dodges the
      ball and retreats back onside until the engine clears the flag.
    - Otherwise, when `cfg.soccer_rules_enabled` and not on an offside-exempt
      restart, clamps `target_x <= state.offside_line_x() - margin`.
    """

    name = "OffsideSafeRun"

    def __init__(
        self,
        target_x: float,
        target_y: float,
        *,
        margin: float = 18.0,
        arrive_radius: float = 16.0,
        sprint: bool = False,
        min_sprint_stamina_ratio: float = 0.35,
        max_ticks: int | None = None,
    ) -> None:
        super().__init__()
        self.target_x = target_x
        self.target_y = target_y
        self.margin = margin
        self.arrive_radius = arrive_radius
        self.sprint = sprint
        self.min_sprint_stamina_ratio = min_sprint_stamina_ratio
        self.max_ticks = max_ticks

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        p = state.my_players[slot]
        b = state.ball
        use_sprint = self.sprint and p.stamina_ratio >= self.min_sprint_stamina_ratio

        if cfg.soccer_rules_enabled and p.is_offside_flagged:
            # Retreat onside and dodge the ball to avoid active-involvement whistle
            safe_x = state.offside_line_x() - self.margin - 20.0
            bits = sdk.steer_around_circle(
                p.x, p.y, p.vx, p.vy, safe_x, p.y, b.x, b.y,
                avoid_radius=85.0, margin=15.0, sprint=use_sprint,
            )
            done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
            return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)

        tx = self.target_x
        if cfg.soccer_rules_enabled and not state.is_offside_exempt_restart:
            max_x = state.offside_line_x() - self.margin
            if tx > max_x:
                tx = max_x
        ty = max(-cfg.pitch_half_height + 24.0, min(cfg.pitch_half_height - 24.0, self.target_y))

        dx = tx - p.x
        dy = ty - p.y
        if dx * dx + dy * dy <= self.arrive_radius * self.arrive_radius:
            return sdk.INPUT_NONE, 0, SkillStatus.DONE

        bits = sdk.steer_to_point(
            p.x, p.y, p.vx, p.vy, tx, ty,
            arrive_radius=min(2.0, self.arrive_radius * 0.25),
            sprint=use_sprint,
        )
        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)


class ShotLineJockeySkill(PlayerSkill):
    """Goal-side defensive jockey sealing the ball-to-goal shooting ray (prevents escort trap).

    Holds a point `offset` units behind the ball along the ray toward `(-pw, 0)`,
    sprints back goal-side if caught ahead of the ball, and fires a safe outward
    clearance when in kick range on the goal side.
    """

    name = "ShotLineJockey"

    def __init__(
        self,
        *,
        offset: float = 48.0,
        clear_on_reach: bool = True,
        clear_tier: int = sdk.KICK_TIER_POWER,
        tackle_stationary: bool = True,
        sprint: bool = True,
        min_sprint_stamina_ratio: float = 0.22,
        max_ticks: int | None = None,
    ) -> None:
        super().__init__()
        self.offset = offset
        self.clear_on_reach = clear_on_reach
        self.clear_tier = clear_tier
        self.tackle_stationary = tackle_stationary
        self.sprint = sprint
        self.min_sprint_stamina_ratio = min_sprint_stamina_ratio
        self.max_ticks = max_ticks

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        p = state.my_players[slot]
        b = state.ball
        pw = cfg.pitch_half_width
        use_sprint = self.sprint and p.stamina_ratio >= self.min_sprint_stamina_ratio

        # Goal-side safe clearance (never kick toward own goal)
        if self.clear_on_reach and sdk.can_kick(
            p.x, p.y, b.x, b.y, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown
        ):
            dx = b.x - p.x
            dy = b.y - p.y
            bd = math.hypot(dx, dy)
            if bd > 1e-6 and (dx / bd) > 0.15:
                k_bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=self.clear_tier)
                return k_bits, 0, SkillStatus.DONE

        # Stationary-ball standoff guard: if ball is nearly stopped and no opponent is right on it,
        # step into the kick annulus (<= 23u) instead of hovering forever at offset + deadband > 29u.
        eff_offset = self.offset
        if self.tackle_stationary and (b.vx * b.vx + b.vy * b.vy) < 0.08:
            nearest_opp_sq = 1e12
            for op in state.opp_players:
                odx = op.x - b.x
                ody = op.y - b.y
                od2 = odx * odx + ody * ody
                if od2 < nearest_opp_sq:
                    nearest_opp_sq = od2
            if nearest_opp_sq > 34.0 * 34.0:
                eff_offset = min(eff_offset, 22.0)

        # Ray from ball toward own goal center (-pw, 0)
        gx, gy = -pw, 0.0
        rx, ry = gx - b.x, gy - b.y
        rd = math.hypot(rx, ry)
        if rd > 1e-6:
            tx = b.x + (rx / rd) * eff_offset
            ty = b.y + (ry / rd) * eff_offset
        else:
            tx, ty = -pw + 30.0, 0.0
        tx = max(-pw + 22.0, tx)

        # Wrong-side ball avoidance: if caught ahead of the ball, route around it instead of nudging it own-goal-ward
        if p.x > b.x + 2.0 and math.hypot(p.x - b.x, p.y - b.y) < 110.0:
            bits = sdk.steer_around_circle(
                p.x, p.y, p.vx, p.vy, tx, ty, b.x, b.y,
                avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 4.0,
                margin=10.0, deadband=4.0, sprint=use_sprint,
            )
        else:
            bits = sdk.steer_pd(
                p.x, p.y, p.vx, p.vy, tx, ty,
                tvx=b.vx * 0.6, tvy=b.vy * 0.6,
                arrive_tau=2.2, max_speed=4.8, deadband=2.5 if eff_offset <= 24.0 else 3.5, sprint=use_sprint,
            )
        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)


class GoalkeeperArcSkill(PlayerSkill):
    """Post-to-post angle-bisector Goalkeeper positioning + predicted shot-line save."""

    name = "GoalkeeperArc"

    def __init__(
        self,
        *,
        min_depth: float = 24.0,
        max_depth: float = 72.0,
        clear_on_reach: bool = True,
        clear_tier: int = sdk.KICK_TIER_POWER,
        min_sprint_stamina_ratio: float = 0.08,
        max_ticks: int | None = None,
    ) -> None:
        super().__init__()
        self.min_depth = min_depth
        self.max_depth = max_depth
        self.clear_on_reach = clear_on_reach
        self.clear_tier = clear_tier
        self.min_sprint_stamina_ratio = min_sprint_stamina_ratio
        self.max_ticks = max_ticks

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        p = state.my_players[slot]
        b = state.ball
        pw, gh = cfg.pitch_half_width, cfg.goal_half_height
        line_x = -pw + self.min_depth

        # Safe forward clearance if ball is in kick range and keeper is goal-side
        if self.clear_on_reach and sdk.can_kick(
            p.x, p.y, b.x, b.y, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown
        ):
            if p.x <= b.x + 2.0:
                k_bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=self.clear_tier)
                return k_bits, 0, SkillStatus.DONE

        # 1. Check predicted ball trajectory for an incoming shot crossing our goal line
        shot_y: float | None = None
        shot_x: float = line_x
        shot_t: int = -1
        if pred is not None and pred.count > 0 and b.vx < -0.25:
            xs, ys = pred.xs, pred.ys
            for t in range(1, pred.count + 1):
                if xs[t] <= line_x <= xs[t - 1]:
                    dx = xs[t] - xs[t - 1]
                    frac = (line_x - xs[t - 1]) / dx if abs(dx) > 1e-9 else 0.0
                    cy = ys[t - 1] + (ys[t] - ys[t - 1]) * frac
                    if -(gh + 22.0) <= cy <= (gh + 22.0):
                        shot_y = max(-(gh - 8.0), min(gh - 8.0, cy))
                        shot_t = t
                    break
            # Extended 96-tick vision for fast long-range shots when pred horizon is shorter
            if shot_y is None and b.vx < -2.0 and pred.count < 96:
                crossed, cy, ct, _vx, _vy = pred.predict_to_x(
                    b.x, b.y, b.vx, b.vy, b.omega,
                    target_x=line_x, max_ticks=96,
                )
                if crossed and -(gh + 24.0) <= cy <= (gh + 24.0):
                    shot_y = max(-(gh - 8.0), min(gh - 8.0, cy))
                    shot_t = ct
            # Step up to earliest reachable intercept point inside goal box if possible
            if shot_y is not None and shot_t > 1:
                gk_spd = p.effective_accel(True)
                for t in range(1, min(shot_t, pred.count) + 1):
                    tx_i, ty_i = xs[t], ys[t]
                    if tx_i < line_x - 4.0:
                        break
                    if tx_i <= -pw + 92.0 and abs(ty_i) <= gh + 10.0:
                        est_t = math.hypot(tx_i - p.x, ty_i - p.y) / max(3.2, gk_spd * 22.0)
                        if est_t <= t:
                            shot_x = max(-pw + 14.0, min(-pw + 88.0, tx_i))
                            shot_y = max(-(gh - 8.0), min(gh - 8.0, ty_i))
                            break

        if shot_y is not None:
            tx, ty = shot_x, shot_y
            need_sprint = p.stamina_ratio > self.min_sprint_stamina_ratio and (
                abs(p.y - ty) > 20.0 or (shot_t <= 36 and abs(p.y - ty) > 12.0)
            )
            bits = sdk.steer_pd(
                p.x, p.y, p.vx, p.vy, tx, ty, arrive_tau=2.0, max_speed=4.8, deadband=2.0, sprint=need_sprint
            )
        else:
            # Post-to-post angle bisector with far-post safety clamp & fast retreat on threat
            d_top = math.hypot(b.x + pw, b.y + gh)
            d_bot = math.hypot(b.x + pw, b.y - gh)
            if d_top + d_bot > 1e-6:
                w_top = 1.0 / max(d_top, 1.0)
                w_bot = 1.0 / max(d_bot, 1.0)
                bis_y = ((-gh) * w_top + gh * w_bot) / (w_top + w_bot)
                y_clamp = max(16.0, gh - 32.0)
                ty = max(-y_clamp, min(y_clamp, 0.68 * bis_y + 0.32 * max(-gh, min(gh, b.y))))
            else:
                ty = 0.0
            if b.vx < -1.4 or b.x < -pw * 0.35:
                tx = -pw + self.min_depth
                tau = 3.2
                db = 6.0
                need_sprint = p.stamina_ratio > 0.60 and p.x > -pw + 105.0
            else:
                depth = self.min_depth + max(0.0, (b.x + pw) / (2.0 * pw)) * (self.max_depth - self.min_depth)
                tx = -pw + depth
                tau = 5.2
                db = 12.0
                need_sprint = False
            bits = sdk.steer_pd(
                p.x, p.y, p.vx, p.vy, tx, ty, arrive_tau=tau, max_speed=3.4, deadband=db, sprint=need_sprint
            )

        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)


# ---------------------------------------------------------------------------
# Player-centric subtask features + Plug-in RL Skill (`RLPolicySkill`)
# ---------------------------------------------------------------------------


def player_feature_dim(k_teammates: int = 4, k_opponents: int = 4) -> int:
    """Return exact float length of `extract_player_features(...)`."""
    return 6 + 6 + 6 + 4 * k_teammates + 4 * k_opponents + 6


def extract_player_features(
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    slot: int,
    *,
    k_teammates: int = 4,
    k_opponents: int = 4,
) -> list[float]:
    """Extract a fixed-size, scale-invariant, player-centric canonical `+X` feature vector.

    Designed so a single subtask RL policy (e.g., GK shot-stopper, 1v1 ball
    carrier/finisher, or defender jockey) works identically across 5v5 and 11v11
    rosters and can be plugged into ANY slot via `RLPolicySkill`.

    Layout (`24 + 4*k_teammates + 4*k_opponents` floats; `56` floats for `k=4`):
      - `[0..6)`   Self: `(x/pw, y/ph, vx/6, vy/6, stamina_ratio, kick_cooldown/12)`
      - `[6..12)`  Ball relative to self: `((bx-px)/pw, (by-py)/ph, (bvx-pvx)/10, (bvy-pvy)/10, omega, can_kick)`
      - `[12..18)` Pitch & goals relative to self:
                   `((pw-px)/pw, (-py)/ph, (-pw-px)/pw, gh/ph, (offside_line-px)/pw, is_offside_flagged)`
      - Nearest `k_teammates` (sorted by distance to self, zero-padded):
                   `((tx-px)/pw, (ty-py)/ph, (tvx-pvx)/6, (tvy-pvy)/6)` each
      - Nearest `k_opponents` (sorted by distance to self, zero-padded):
                   `((ox-px)/pw, (oy-py)/ph, (ovx-pvx)/6, (ovy-pvy)/6)` each
      - Final `6` context floats:
                   `(is_playing, is_our_set_piece, is_opp_set_piece, set_piece_kind/4, (my_score-opp_score)/5, tick_frac)`
    """
    pw = max(cfg.pitch_half_width, 1.0)
    ph = max(cfg.pitch_half_height, 1.0)
    inv_pw = 1.0 / pw
    inv_ph = 1.0 / ph
    p = state.my_players[slot]
    px, py, pvx, pvy = p.x, p.y, p.vx, p.vy
    b = state.ball

    kickable = 1.0 if sdk.can_kick(
        px, py, b.x, b.y, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown
    ) else 0.0
    off_line = state.offside_line_x() if cfg.soccer_rules_enabled else pw

    feats: list[float] = [
        # Self (6)
        px * inv_pw,
        py * inv_ph,
        pvx / 6.0,
        pvy / 6.0,
        p.stamina_ratio,
        p.kick_cooldown / float(sdk.KICK_COOLDOWN_TICKS),
        # Ball relative (6)
        (b.x - px) * inv_pw,
        (b.y - py) * inv_ph,
        (b.vx - pvx) / 10.0,
        (b.vy - pvy) / 10.0,
        b.omega,
        kickable,
        # Goals & offside relative (6)
        (pw - px) * inv_pw,
        -py * inv_ph,
        (-pw - px) * inv_pw,
        cfg.goal_half_height * inv_ph,
        (off_line - px) * inv_pw,
        1.0 if p.is_offside_flagged else 0.0,
    ]

    # Nearest k_teammates
    mates: list[tuple[float, sdk.PlayerView]] = []
    for m in state.my_players:
        if m.slot == slot:
            continue
        dx = m.x - px
        dy = m.y - py
        mates.append((dx * dx + dy * dy, m))
    mates.sort(key=lambda t: t[0])
    for idx in range(k_teammates):
        if idx < len(mates):
            m = mates[idx][1]
            feats.extend(((m.x - px) * inv_pw, (m.y - py) * inv_ph, (m.vx - pvx) / 6.0, (m.vy - pvy) / 6.0))
        else:
            feats.extend((0.0, 0.0, 0.0, 0.0))

    # Nearest k_opponents
    opps: list[tuple[float, sdk.PlayerView]] = []
    for o in state.opp_players:
        dx = o.x - px
        dy = o.y - py
        opps.append((dx * dx + dy * dy, o))
    opps.sort(key=lambda t: t[0])
    for idx in range(k_opponents):
        if idx < len(opps):
            o = opps[idx][1]
            feats.extend(((o.x - px) * inv_pw, (o.y - py) * inv_ph, (o.vx - pvx) / 6.0, (o.vy - pvy) / 6.0))
        else:
            feats.extend((0.0, 0.0, 0.0, 0.0))

    # Match context (6)
    max_t = float(sdk.SOCCER_MATCH_DURATION_TICKS if cfg.soccer_rules_enabled else 10800)
    feats.extend((
        1.0 if state.is_playing else 0.0,
        1.0 if state.is_our_set_piece else 0.0,
        1.0 if state.is_opp_set_piece else 0.0,
        state.set_piece_kind / 4.0,
        max(-1.0, min(1.0, (state.my_score - state.opp_score) / 5.0)),
        min(1.0, state.tick / max_t),
    ))
    return feats


class NoOwnGoalGuardSkill(PlayerSkill):
    """Safety wrapper around any child `PlayerSkill` that prevents accidental own goals.

    Works in both 5v5 indoor futsal (`walls=True`) and 11v11 outdoor soccer (`walls=False`):
      1. **Kick safety:** If the child emits `INPUT_KICK` while the ball is in the defensive
         danger zone (`ball.x < danger_x`), projects the kick vector toward own goal (`x = -pw`);
         if it threatens the own goal mouth (within `goal_half_height + goal_margin`, including
         sideline bounce rebounds when indoor walls are active), suppresses the kick and routes
         around the ball to a goal-side position.
      2. **Body-bump safety:** When the player is caught wrong-side (`p.x > b.x + 1.5`) near the
         ball inside the defensive danger zone, overrides straight-line chasing with
         `steer_around_circle` so the player wraps goal-side instead of nudging the ball into
         their own net.
    """

    name = "NoOwnGoalGuard"

    def __init__(
        self,
        child: PlayerSkill,
        *,
        danger_x_frac: float = -0.25,
        goal_margin: float = 42.0,
        bump_guard_dist: float = 95.0,
    ) -> None:
        super().__init__()
        self.child = child
        self.danger_x_frac = danger_x_frac
        self.goal_margin = goal_margin
        self.bump_guard_dist = bump_guard_dist

    def reset(self) -> None:
        super().reset()
        self.child.reset()

    def _kick_threatens_own_goal(
        self,
        px: float,
        py: float,
        bx: float,
        by: float,
        cfg: sdk.InitConfig,
    ) -> bool:
        dx = bx - px
        dy = by - py
        d = math.hypot(dx, dy)
        if d < 1e-6:
            return False
        ux, uy = dx / d, dy / d
        if ux >= -0.05:
            return False
        pw = cfg.pitch_half_width
        ph = cfg.pitch_half_height
        gh_lim = cfg.goal_half_height + self.goal_margin
        # Direct ray intersection with own goal line x = -pw
        t_goal = (-pw - bx) / ux
        if t_goal > 0.0:
            hit_y = by + uy * t_goal
            if abs(hit_y) <= gh_lim:
                return True
            # Indoor wall-rebound check (single reflection off y = ±ph)
            if not cfg.soccer_rules_enabled and abs(hit_y) > ph:
                reflected_y = (2.0 * ph - hit_y) if hit_y > 0.0 else (-2.0 * ph - hit_y)
                if abs(reflected_y) <= gh_lim:
                    return True
        return False

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        bits, crv, status = self.child.step(state, cfg, slot, pred)
        self.child.ticks += 1

        p = state.my_players[slot]
        b = state.ball
        pw = cfg.pitch_half_width
        danger_x = pw * self.danger_x_frac

        if b.x < danger_x:
            has_kick = bool(bits & sdk.INPUT_KICK)
            if has_kick and sdk.can_kick(
                p.x, p.y, b.x, b.y, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown
            ):
                if self._kick_threatens_own_goal(p.x, p.y, b.x, b.y, cfg):
                    # Suppress dangerous kick & wrap goal-side around the ball
                    safe_tx = max(-pw + 22.0, b.x - 42.0)
                    safe_ty = b.y + (26.0 if b.y >= 0.0 else -26.0)
                    wrap_bits = sdk.steer_around_circle(
                        p.x, p.y, p.vx, p.vy, safe_tx, safe_ty, b.x, b.y,
                        avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 6.0,
                        margin=12.0, deadband=3.0, sprint=p.stamina_ratio > 0.15,
                    )
                    return wrap_bits, 0, SkillStatus.RUNNING

            # Wrong-side body-bump guard inside own danger zone (surgical: only when moving -X into ball, not endline-pinned)
            if (
                b.x > -pw + 42.0
                and p.x > b.x + 2.0
                and (bits & sdk.INPUT_LEFT) != 0
                and math.hypot(p.x - b.x, p.y - b.y) < min(self.bump_guard_dist, 60.0)
            ):
                safe_tx = max(-pw + 22.0, b.x - 32.0)
                safe_ty = b.y + (22.0 if p.y >= b.y else -22.0)
                wrap_bits = sdk.steer_around_circle(
                    p.x, p.y, p.vx, p.vy, safe_tx, safe_ty, b.x, b.y,
                    avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 4.0,
                    margin=8.0, deadband=2.0, sprint=p.stamina_ratio > 0.16,
                )
                return wrap_bits, 0, SkillStatus.RUNNING

        return bits, crv, status


class PassingSkill(PlayerSkill):
    """Velocity-led teammate passing skill with lane-clearance check and auto kick-tier/curve.

    Works in both 5v5 and 11v11. If `target_slot` is `None`, automatically picks the best
    open teammate from `candidate_slots` (or all outfield teammates). Aligns cleanly behind
    the ball along the led pass vector and kicks when aligned (`DONE` on kick or timeout).
    """

    name = "Passing"

    def __init__(
        self,
        target_slot: int | None = None,
        *,
        candidate_slots: Sequence[int] | None = None,
        lead_ticks: float = 8.0,
        kick_tier: int | None = None,
        allow_curve: bool = True,
        min_clearance: float = 14.0,
        align_dot: float = 0.88,
        sprint: bool = True,
        max_ticks: int | None = 45,
    ) -> None:
        super().__init__()
        self.target_slot = target_slot
        self.candidate_slots = tuple(candidate_slots) if candidate_slots is not None else None
        self.lead_ticks = lead_ticks
        self.kick_tier = kick_tier
        self.allow_curve = allow_curve
        self.min_clearance = min_clearance
        self.align_dot = align_dot
        self.sprint = sprint
        self.max_ticks = max_ticks

    def _select_target(
        self, state: sdk.CanonicalState, cfg: sdk.InitConfig, slot: int
    ) -> tuple[float, float, float, int] | None:
        b = state.ball
        pw, ph = cfg.pitch_half_width, cfg.pitch_half_height
        opps = state.opp_players
        slots = (
            (self.target_slot,)
            if self.target_slot is not None
            else (self.candidate_slots if self.candidate_slots is not None else range(len(state.my_players)))
        )
        best: tuple[float, float, float, float, int] | None = None
        for ts in slots:
            if ts == slot or ts < 0 or ts >= len(state.my_players):
                continue
            tm = state.my_players[ts]
            if cfg.soccer_rules_enabled and tm.is_offside_flagged:
                continue
            dist = math.hypot(tm.x - b.x, tm.y - b.y)
            if dist < 45.0:
                continue
            lt = min(self.lead_ticks, dist / 28.0)
            tx = max(-pw + 35.0, min(pw - 35.0, tm.x + tm.vx * lt))
            ty = max(-ph + 35.0, min(ph - 35.0, tm.y + tm.vy * lt))
            clr = sdk.lane_min_clearance(b.x, b.y, tx, ty, opps, radius=sdk.PLAYER_RADIUS)
            if self.target_slot is None and clr < self.min_clearance:
                continue
            # Score: forward progression + lane clearance - overly long distance
            score = (tx - b.x) * 0.6 + min(clr, 80.0) * 1.4 - abs(dist - 280.0) * 0.15
            if best is None or score > best[0]:
                best = (score, tx, ty, dist, ts)
        if best is None:
            return None
        return best[1], best[2], best[3], best[4]

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        p = state.my_players[slot]
        b = state.ball
        sel = self._select_target(state, cfg, slot)
        if sel is None:
            return sdk.INPUT_NONE, 0, SkillStatus.DONE
        tx, ty, dist, _ts = sel

        # Auto-select kick tier based on pass distance if not fixed
        tier = self.kick_tier
        if tier is None:
            if dist < 170.0:
                tier = sdk.KICK_TIER_SOFT
            elif dist < 340.0:
                tier = sdk.KICK_TIER_MEDIUM
            elif dist < 620.0:
                tier = sdk.KICK_TIER_STANDARD
            else:
                tier = sdk.KICK_TIER_POWER

        # Optional subtle curve around the closest defender near the pass lane
        crv = 0
        if self.allow_curve and cfg.curve_shots_enabled and dist > 160.0:
            dx, dy = tx - b.x, ty - b.y
            d_inv = 1.0 / max(1e-6, math.hypot(dx, dy))
            ux, uy = dx * d_inv, dy * d_inv
            nx, ny = -uy, ux
            signed_block = 0.0
            min_abs_lat = 42.0
            for op in state.opp_players:
                ox, oy = op.x - b.x, op.y - b.y
                proj = ox * ux + oy * uy
                if 30.0 < proj < dist - 25.0:
                    lat = ox * nx + oy * ny
                    if abs(lat) < min_abs_lat:
                        min_abs_lat = abs(lat)
                        signed_block = lat
            if abs(signed_block) > 1e-6 and min_abs_lat < 36.0:
                # Curve away from blocking defender
                crv = -45 if signed_block > 0.0 else 45

        dx = tx - b.x
        dy = ty - b.y
        d = math.hypot(dx, dy)
        ux, uy = (dx / d, dy / d) if d > 1e-6 else (1.0, 0.0)
        use_sprint = self.sprint and p.stamina_ratio > 0.20

        # Relax alignment slightly when an opponent is closing fast (< 65u)
        under_pressure = any(
            (op.x - b.x) ** 2 + (op.y - b.y) ** 2 < 65.0 * 65.0 for op in state.opp_players
        )
        eff_dot = max(0.58, self.align_dot - 0.25) if under_pressure else self.align_dot

        if sdk.can_kick(
            p.x, p.y, b.x, b.y, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown
        ):
            kdx, kdy = b.x - p.x, b.y - p.y
            kd = math.hypot(kdx, kdy)
            if kd > 1e-6:
                dot = (kdx * ux + kdy * uy) / kd
                if dot >= eff_dot:
                    bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=tier)
                    return bits, crv, SkillStatus.DONE

        # Approach into the kick annulus along -u with drive-through momentum
        stage_d = sdk.PLAYER_RADIUS + sdk.BALL_RADIUS - 3.0
        ax = b.x - ux * stage_d
        ay = b.y - uy * stage_d
        if ((p.x - b.x) * ux + (p.y - b.y) * uy) > 3.0 and math.hypot(p.x - b.x, p.y - b.y) < 75.0:
            bits = sdk.steer_around_circle(
                p.x, p.y, p.vx, p.vy, ax, ay, b.x, b.y,
                avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 3.0,
                margin=8.0, deadband=2.0, sprint=use_sprint,
            )
        else:
            bits = sdk.steer_pd(
                p.x, p.y, p.vx, p.vy, ax, ay,
                tvx=b.vx * 0.75, tvy=b.vy * 0.75,
                arrive_tau=2.2, max_speed=4.8, deadband=1.5, sprint=use_sprint,
            )
        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)


class DribbleCarrySkill(PlayerSkill):
    """Controlled ball carry / cut-inside toward `(target_x, target_y)` with tackler evasion.

    Uses soft micro-touches (`KICK_TIER_SOFT`) or body guidance rather than blasting the ball
    away, biases away from incoming tacklers within `evade_radius`, and stays safely inside
    pitch bounds (preventing accidental out-of-bounds dribbles in 11v11 outdoor soccer).
    """

    name = "DribbleCarry"

    def __init__(
        self,
        target_x: float,
        target_y: float,
        *,
        arrive_radius: float = 45.0,
        evade_radius: float = 85.0,
        touch_tier: int = sdk.KICK_TIER_SOFT,
        sprint: bool = True,
        min_sprint_stamina_ratio: float = 0.30,
        max_ticks: int | None = 60,
    ) -> None:
        super().__init__()
        self.target_x = target_x
        self.target_y = target_y
        self.arrive_radius = arrive_radius
        self.evade_radius = evade_radius
        self.touch_tier = touch_tier
        self.sprint = sprint
        self.min_sprint_stamina_ratio = min_sprint_stamina_ratio
        self.max_ticks = max_ticks

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        p = state.my_players[slot]
        b = state.ball
        pw, ph = cfg.pitch_half_width, cfg.pitch_half_height

        # Clamp carry target safely inside pitch bounds when outdoor rules are active
        margin = 55.0 if cfg.soccer_rules_enabled else 25.0
        tx = max(-pw + margin, min(pw - margin, self.target_x))
        ty = max(-ph + margin, min(ph - margin, self.target_y))

        if math.hypot(b.x - tx, b.y - ty) <= self.arrive_radius:
            return sdk.INPUT_NONE, 0, SkillStatus.DONE

        dx, dy = tx - b.x, ty - b.y
        d = math.hypot(dx, dy)
        ux, uy = (dx / d, dy / d) if d > 1e-6 else (1.0, 0.0)

        # Tackler evasion: bias carry direction laterally away from closest incoming opponent
        ev_x, ev_y = 0.0, 0.0
        for op in state.opp_players:
            odx, ody = b.x - op.x, b.y - op.y
            od = math.hypot(odx, ody)
            if 1e-6 < od < self.evade_radius:
                w = (self.evade_radius - od) / self.evade_radius
                ev_x += (odx / od) * w * 0.55
                ev_y += (ody / od) * w * 0.55
        if ev_x != 0.0 or ev_y != 0.0:
            bx_dir = ux + ev_x
            by_dir = uy + ev_y
            # Keep outdoor carries away from touchline/endline
            if cfg.soccer_rules_enabled:
                if b.y > ph - 90.0 and by_dir > 0.0:
                    by_dir = -0.35
                elif b.y < -ph + 90.0 and by_dir < 0.0:
                    by_dir = 0.35
            bd = math.hypot(bx_dir, by_dir)
            if bd > 1e-6:
                ux, uy = bx_dir / bd, by_dir / bd

        use_sprint = self.sprint and p.stamina_ratio >= self.min_sprint_stamina_ratio
        ball_spd = math.hypot(b.vx, b.vy)

        # Soft forward micro-touch when aligned and ball has slowed down
        if ball_spd < 3.0 and sdk.can_kick(
            p.x, p.y, b.x, b.y, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown
        ):
            kdx, kdy = b.x - p.x, b.y - p.y
            kd = math.hypot(kdx, kdy)
            if kd > 1e-6 and ((kdx * ux + kdy * uy) / kd) >= 0.80:
                bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=self.touch_tier)
                return bits, 0, SkillStatus.RUNNING

        ax = b.x - ux * (sdk.PLAYER_RADIUS + sdk.BALL_RADIUS - 1.0)
        ay = b.y - uy * (sdk.PLAYER_RADIUS + sdk.BALL_RADIUS - 1.0)
        if ((p.x - b.x) * ux + (p.y - b.y) * uy) > 3.0 and math.hypot(p.x - b.x, p.y - b.y) < 85.0:
            bits = sdk.steer_around_circle(
                p.x, p.y, p.vx, p.vy, ax, ay, b.x, b.y,
                avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 4.0,
                margin=8.0, deadband=2.5, sprint=use_sprint,
            )
        else:
            bits = sdk.steer_pd(
                p.x, p.y, p.vx, p.vy, ax, ay,
                tvx=b.vx * 0.85, tvy=b.vy * 0.85,
                arrive_tau=2.2, max_speed=4.8, deadband=1.5, sprint=use_sprint,
            )
        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)


class CurvedShotSkill(PlayerSkill):
    """Unified 5v5 indoor & 11v11 outdoor curved finishing skill.

    Scans candidate goal-mouth aim points (`near post`, `center`, `far post`) × curve
    impulses (`0, ±55, ±95` when `--curve-shots` is active) using `walls=not cfg.soccer_rules_enabled`,
    selects the highest-clearance scoring arc past the opponent GK and defenders, aligns
    behind the ball, and fires with `kick_tier`.
    """

    name = "CurvedShot"

    def __init__(
        self,
        *,
        kick_tier: int = sdk.KICK_TIER_POWER,
        align_dot: float = 0.90,
        min_clearance: float = 1.5,
        sprint: bool = True,
        max_ticks: int | None = 45,
    ) -> None:
        super().__init__()
        self.kick_tier = kick_tier
        self.align_dot = align_dot
        self.min_clearance = min_clearance
        self.sprint = sprint
        self.max_ticks = max_ticks

    def _choose_shot(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[float, float, int]:
        p = state.my_players[slot]
        b = state.ball
        pw, ph, gh = cfg.pitch_half_width, cfg.pitch_half_height, cfg.goal_half_height
        opps = state.opp_players
        opp_gk = max(opps, key=lambda o: o.x) if opps else None
        post_y = max(18.0, gh - 18.0)
        walls = not cfg.soccer_rules_enabled
        # Fast approach mode when far from ball: aim directly away from opponent GK
        if (p.x - b.x) ** 2 + (p.y - b.y) ** 2 > 75.0 * 75.0:
            if opp_gk is not None:
                ay = -post_y if opp_gk.y >= 0.0 else post_y
            else:
                ay = 0.0
            return (pw, ay, 0)

        if walls:
            aim_ys = (-post_y, 0.0, post_y, 2.0 * ph - post_y * 0.5, -2.0 * ph + post_y * 0.5)
        else:
            aim_ys = (-post_y, 0.0, post_y)
        curves = (0, -70, 70, -100, 100) if cfg.curve_shots_enabled else (0,)
        bp = pred if pred is not None else sdk.BallPredictor(cfg)
        kick_mult = sdk.KICK_POWER_MULTS[self.kick_tier] if cfg.variable_kick_enabled else 1.0
        base_kick = p.attributes.max_kick_strength if p.attributes is not None else 5.0
        max_spin = p.attributes.max_spin_impulse if p.attributes is not None else 0.65
        eff_kick = base_kick * kick_mult

        best_score = -1e9
        best_aim = (pw, -post_y if (opp_gk is not None and opp_gk.y >= 0.0) else post_y, 0)
        for ay in aim_ys:
            dx, dy = pw - b.x, ay - b.y
            d = math.hypot(dx, dy)
            if d < 1e-6:
                continue
            ux, uy = dx / d, dy / d
            is_bank = abs(ay) > ph
            for crv in curves:
                omega = b.omega * cfg.kick_spin_carryover + (crv / 100.0) * max_spin
                svx = b.vx + ux * eff_kick
                svy = b.vy + uy * eff_kick
                if walls:
                    hit_goal, _ex, cross_y, t_hit, bounces = bp.predict_shot_arc(
                        b.x, b.y, svx, svy, omega,
                        max_ticks=96, walls=True,
                    )
                    if not hit_goal or abs(cross_y) > gh - 8.0:
                        continue
                    gk_margin = 0.0
                    if opp_gk is not None:
                        gk_reach_t = math.hypot(pw - 22.0 - opp_gk.x, cross_y - opp_gk.y) / 4.2
                        gk_margin = (gk_reach_t - t_hit) * 4.0
                    clr = sdk.lane_min_clearance(b.x, b.y, pw, cross_y, opps, radius=sdk.PLAYER_RADIUS)
                    bank_bonus = 22.0 if (is_bank and bounces >= 1) else 0.0
                    score = clr * 1.8 + gk_margin + abs(cross_y) * 0.25 + bank_bonus - abs(crv) * 0.02
                else:
                    hit_goal, _ex, cross_y, t_hit, min_clr = bp.predict_outdoor_shot(
                        b.x, b.y, svx, svy, omega, opps,
                        max_ticks=100,
                    )
                    if not hit_goal or abs(cross_y) > gh - 10.0 or min_clr < self.min_clearance:
                        continue
                    gk_margin = 0.0
                    if opp_gk is not None:
                        gk_reach_t = math.hypot(pw - 24.0 - opp_gk.x, cross_y - opp_gk.y) / 4.0
                        gk_margin = (gk_reach_t - t_hit) * 4.0
                    score = min_clr * 2.5 + gk_margin + abs(cross_y) * 0.30 - abs(crv) * 0.02
                if score > best_score:
                    best_score = score
                    best_aim = (pw, ay, crv)
        return best_aim

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        p = state.my_players[slot]
        b = state.ball
        # Instant live-tick shot check: if already in kick range, test ACTUAL kick vector right now!
        if sdk.can_kick(
            p.x, p.y, b.x, b.y, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown
        ):
            kdx, kdy = b.x - p.x, b.y - p.y
            kd = math.hypot(kdx, kdy)
            if kd > 1e-6 and kdx > 0.0:
                knx, kny = kdx / kd, kdy / kd
                pw, gh = cfg.pitch_half_width, cfg.goal_half_height
                walls = not cfg.soccer_rules_enabled
                bp = pred if pred is not None else sdk.BallPredictor(cfg)
                opp_gk = max(state.opp_players, key=lambda o: o.x) if state.opp_players else None
                base_kick = p.attributes.max_kick_strength if p.attributes is not None else 5.0
                max_spin = p.attributes.max_spin_impulse if p.attributes is not None else 0.65
                tiers = (
                    (sdk.KICK_TIER_POWER, sdk.KICK_TIER_STANDARD)
                    if (cfg.variable_kick_enabled and p.stamina_ratio > 0.72)
                    else (self.kick_tier,)
                )
                curves = (0, -70, 70, -100, 100) if cfg.curve_shots_enabled else (0,)
                best_live_sc = -1e9
                best_live_crv = 0
                best_live_tier = self.kick_tier
                for tr in tiers:
                    km = sdk.KICK_POWER_MULTS[tr] if cfg.variable_kick_enabled else 1.0
                    ek = base_kick * km
                    svx = b.vx + knx * ek
                    svy = b.vy + kny * ek
                    for c_try in curves:
                        om = b.omega * cfg.kick_spin_carryover + (c_try / 100.0) * max_spin
                        if walls:
                            hg, _ex, cy, t_hit, _bn = bp.predict_shot_arc(b.x, b.y, svx, svy, om, max_ticks=96, walls=True)
                            if hg and abs(cy) <= gh - 7.0:
                                gk_m = 0.0
                                if opp_gk is not None:
                                    gk_m = (math.hypot(pw - 22.0 - opp_gk.x, cy - opp_gk.y) / 4.2 - t_hit) * 4.0
                                clr = sdk.lane_min_clearance(b.x, b.y, pw, cy, state.opp_players, radius=sdk.PLAYER_RADIUS)
                                if clr >= self.min_clearance or gk_m > 4.0:
                                    sc = clr * 1.8 + gk_m + abs(cy) * 0.25
                                    if sc > best_live_sc:
                                        best_live_sc = sc
                                        best_live_crv = c_try
                                        best_live_tier = tr
                        else:
                            hg, _ex, cy, t_hit, mclr = bp.predict_outdoor_shot(b.x, b.y, svx, svy, om, state.opp_players, max_ticks=100)
                            if hg and abs(cy) <= gh - 10.0 and mclr >= self.min_clearance:
                                sc = mclr * 2.5 + abs(cy) * 0.30
                                if sc > best_live_sc:
                                    best_live_sc = sc
                                    best_live_crv = c_try
                                    best_live_tier = tr
                if best_live_sc > -1e8:
                    bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=best_live_tier)
                    return bits, best_live_crv, SkillStatus.DONE

        tx, ty, crv = self._choose_shot(state, cfg, slot, pred)
        dx, dy = tx - b.x, ty - b.y
        d = math.hypot(dx, dy)
        ux, uy = (dx / d, dy / d) if d > 1e-6 else (1.0, 0.0)
        # Velocity-compensated approach direction so moving ball kicks cleanly toward target
        v_kick = (p.attributes.max_kick_strength if p.attributes is not None else 5.0)
        vcx = ux * v_kick - b.vx * 0.65
        vcy = uy * v_kick - b.vy * 0.65
        vcd = math.hypot(vcx, vcy)
        if vcd > 1e-6:
            ux, uy = vcx / vcd, vcy / vcd
        use_sprint = self.sprint and p.stamina_ratio > 0.78
        under_pressure = any(
            (op.x - b.x) ** 2 + (op.y - b.y) ** 2 < 68.0 * 68.0 for op in state.opp_players
        )
        eff_dot = max(0.55, self.align_dot - 0.30) if under_pressure else self.align_dot

        if sdk.can_kick(
            p.x, p.y, b.x, b.y, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown
        ):
            kdx, kdy = b.x - p.x, b.y - p.y
            kd = math.hypot(kdx, kdy)
            if kd > 1e-6 and ((kdx * ux + kdy * uy) / kd) >= eff_dot:
                bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=self.kick_tier)
                return bits, crv, SkillStatus.DONE

        stage_d = sdk.PLAYER_RADIUS + sdk.BALL_RADIUS - 3.0
        ax = b.x - ux * stage_d
        ay = b.y - uy * stage_d
        if ((p.x - b.x) * ux + (p.y - b.y) * uy) > 3.0 and math.hypot(p.x - b.x, p.y - b.y) < 75.0:
            bits = sdk.steer_around_circle(
                p.x, p.y, p.vx, p.vy, ax, ay, b.x, b.y,
                avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 3.0,
                margin=8.0, deadband=2.0, sprint=use_sprint,
            )
        else:
            bits = sdk.steer_pd(
                p.x, p.y, p.vx, p.vy, ax, ay,
                tvx=b.vx * 0.75, tvy=b.vy * 0.75,
                arrive_tau=2.0, max_speed=4.8, deadband=1.5, sprint=use_sprint,
            )
        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)


class SafeClearanceSkill(PlayerSkill):
    """Pressured defensive clearance skill that picks the widest open forward/flank exit lane.

    Strictly avoids kicking across the own goal mouth. Supports both 5v5 indoor wall-bank
    escapes and 11v11 outdoor flank/diagonal clearances.
    """

    name = "SafeClearance"

    def __init__(
        self,
        *,
        kick_tier: int = sdk.KICK_TIER_POWER,
        align_dot: float = 0.72,
        sprint: bool = True,
        max_ticks: int | None = 35,
    ) -> None:
        super().__init__()
        self.kick_tier = kick_tier
        self.align_dot = align_dot
        self.sprint = sprint
        self.max_ticks = max_ticks

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        p = state.my_players[slot]
        b = state.ball
        pw, ph = cfg.pitch_half_width, cfg.pitch_half_height
        opps = state.opp_players
        side = 1.0 if b.y >= 0.0 else -1.0

        # Candidate safe exit targets: same-flank upfield, diagonal switch, straight upfield
        cands = (
            (min(pw - 80.0, b.x + 420.0), side * (ph - 70.0)),
            (min(pw - 80.0, b.x + 520.0), side * (ph * 0.45)),
            (min(pw - 80.0, b.x + 480.0), -side * (ph * 0.55)),
            (min(pw - 80.0, b.x + 550.0), 0.0),
        )
        best_tx, best_ty = cands[0]
        best_score = -1e9
        for cx, cy in cands:
            clr = sdk.lane_min_clearance(b.x, b.y, cx, cy, opps, radius=sdk.PLAYER_RADIUS)
            # Penalize crossing directly across own goal mouth when deep
            cross_pen = 60.0 if (b.x < -pw * 0.65 and cy * b.y < 0.0) else 0.0
            score = clr * 2.0 + (cx - b.x) * 0.15 - cross_pen
            if score > best_score:
                best_score = score
                best_tx, best_ty = cx, cy

        dx, dy = best_tx - b.x, best_ty - b.y
        d = math.hypot(dx, dy)
        ux, uy = (dx / d, dy / d) if d > 1e-6 else (1.0, 0.0)
        use_sprint = self.sprint and p.stamina_ratio > 0.12

        if sdk.can_kick(
            p.x, p.y, b.x, b.y, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown
        ):
            kdx, kdy = b.x - p.x, b.y - p.y
            kd = math.hypot(kdx, kdy)
            # Only fire if strictly away from own goal (kdx > 0) and reasonably aligned (relaxes under pressure)
            under_p = any((op.x - b.x) ** 2 + (op.y - b.y) ** 2 < 65.0 * 65.0 for op in opps)
            eff_dot = 0.45 if under_p else self.align_dot
            if kd > 1e-6 and (kdx / kd) > 0.15 and ((kdx * ux + kdy * uy) / kd) >= eff_dot:
                bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=self.kick_tier)
                return bits, 0, SkillStatus.DONE

        ax = max(-pw + 22.0, b.x - ux * (sdk.PLAYER_RADIUS + sdk.BALL_RADIUS - 3.0))
        ay = b.y - uy * (sdk.PLAYER_RADIUS + sdk.BALL_RADIUS - 3.0)
        if p.x > b.x + 2.0 and math.hypot(p.x - b.x, p.y - b.y) < 75.0:
            bits = sdk.steer_around_circle(
                p.x, p.y, p.vx, p.vy, ax, ay, b.x, b.y,
                avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 3.0,
                margin=8.0, deadband=2.0, sprint=use_sprint,
            )
        else:
            bits = sdk.steer_pd(
                p.x, p.y, p.vx, p.vy, ax, ay,
                tvx=b.vx * 0.75, tvy=b.vy * 0.75,
                arrive_tau=2.0, max_speed=4.8, deadband=1.5, sprint=use_sprint,
            )
        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)


class OneTouchRedirectSkill(PlayerSkill):
    """First-time volley / cutback finish / one-touch layoff toward `(target_x, target_y)`.

    Intercepts the predicted ball arrival point slightly behind the desired exit vector so
    the player fires immediately on the first tick the ball enters kick range without
    stopping to dribble.
    """

    name = "OneTouchRedirect"

    def __init__(
        self,
        target_x: float,
        target_y: float,
        *,
        kick_tier: int = sdk.KICK_TIER_POWER,
        curve: int = 0,
        align_dot: float = 0.65,
        sprint: bool = True,
        max_ticks: int | None = 45,
    ) -> None:
        super().__init__()
        self.target_x = target_x
        self.target_y = target_y
        self.kick_tier = kick_tier
        self.curve = max(-100, min(100, int(curve)))
        self.align_dot = align_dot
        self.sprint = sprint
        self.max_ticks = max_ticks

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        p = state.my_players[slot]
        b = state.ball
        use_sprint = self.sprint and p.stamina_ratio > 0.16

        # Predict earliest intercept point along ball trajectory
        ix, iy = b.x, b.y
        if pred is not None and pred.count > 0:
            hit = sdk.time_to_intercept_traj(
                p.x, p.y, p.vx, p.vy, pred.xs, pred.ys, pred.count,
                accel=p.effective_accel(use_sprint),
                radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + cfg.kick_margin - 2.0,
            )
            if hit is not None:
                _t, ix, iy = hit

        dx, dy = self.target_x - ix, self.target_y - iy
        d = math.hypot(dx, dy)
        ux, uy = (dx / d, dy / d) if d > 1e-6 else (1.0, 0.0)

        # Fire on the very first tick the ball enters kick range with positive alignment
        if sdk.can_kick(
            p.x, p.y, b.x, b.y, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown
        ):
            kdx, kdy = b.x - p.x, b.y - p.y
            kd = math.hypot(kdx, kdy)
            if kd > 1e-6 and ((kdx * ux + kdy * uy) / kd) >= self.align_dot:
                bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=self.kick_tier)
                return bits, self.curve, SkillStatus.DONE

        # Meet the ball slightly behind the intercept along -u so first touch aims at target
        stage_d = sdk.PLAYER_RADIUS + sdk.BALL_RADIUS - 2.0
        tx = ix - ux * stage_d
        ty = iy - uy * stage_d
        bits = sdk.steer_pd(
            p.x, p.y, p.vx, p.vy, tx, ty,
            tvx=b.vx * 0.5, tvy=b.vy * 0.5,
            arrive_tau=2.0, max_speed=4.8, deadband=1.5, sprint=use_sprint,
        )
        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)


class ShadowMarkSkill(PlayerSkill):
    """Off-ball man-marking & passing-lane screening skill with stamina-saving active rest.

    Tracks `opp_slot` (or nearest threat inside `zone_x, zone_y`), positioning strictly
    goal-side and shaded toward the ball-to-opponent passing lane. Uses deadband active rest
    when already in position to regenerate stamina.
    """

    name = "ShadowMark"

    def __init__(
        self,
        opp_slot: int | None = None,
        *,
        goal_side_offset: float = 34.0,
        ball_shade: float = 0.25,
        deadband: float = 16.0,
        sprint_dist: float = 175.0,
        min_sprint_stamina_ratio: float = 0.35,
        max_ticks: int | None = None,
    ) -> None:
        super().__init__()
        self.opp_slot = opp_slot
        self.goal_side_offset = goal_side_offset
        self.ball_shade = ball_shade
        self.deadband = deadband
        self.sprint_dist = sprint_dist
        self.min_sprint_stamina_ratio = min_sprint_stamina_ratio
        self.max_ticks = max_ticks

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        p = state.my_players[slot]
        b = state.ball
        pw, ph = cfg.pitch_half_width, cfg.pitch_half_height

        # Resolve opponent to mark
        op = None
        if self.opp_slot is not None and 0 <= self.opp_slot < len(state.opp_players):
            op = state.opp_players[self.opp_slot]
        elif state.opp_players:
            op = min(state.opp_players, key=lambda o: (o.x - p.x) ** 2 + (o.y - p.y) ** 2)
        if op is None:
            return sdk.INPUT_NONE, 0, SkillStatus.DONE

        # Goal-side point along ray from opponent toward own goal (-pw, 0)
        gx, gy = -pw, 0.0
        rx, ry = gx - op.x, gy - op.y
        rd = math.hypot(rx, ry)
        if rd > 1e-6:
            mx = op.x + (rx / rd) * self.goal_side_offset
            my = op.y + (ry / rd) * self.goal_side_offset
        else:
            mx, my = -pw + 30.0, op.y

        # Shade toward the ball-to-opponent passing lane
        if self.ball_shade > 0.0:
            mx += (b.x - op.x) * self.ball_shade * 0.25
            my += (b.y - op.y) * self.ball_shade * 0.25

        mx = max(-pw + 26.0, min(pw - 26.0, mx))
        my = max(-ph + 26.0, min(ph - 26.0, my))

        dist_sq = (mx - p.x) ** 2 + (my - p.y) ** 2
        if dist_sq <= self.deadband * self.deadband:
            bits = sdk.INPUT_NONE  # Active rest!
        else:
            use_sprint = (
                self.sprint_dist > 0.0
                and p.stamina_ratio >= self.min_sprint_stamina_ratio
                and dist_sq > self.sprint_dist * self.sprint_dist
            )
            bits = sdk.steer_pd(
                p.x, p.y, p.vx, p.vy, mx, my,
                tvx=op.vx * 0.6, tvy=op.vy * 0.6,
                arrive_tau=3.4, max_speed=4.8 if use_sprint else 3.4,
                deadband=self.deadband * 0.5, sprint=use_sprint,
            )
        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)


class KickoffSkill(PlayerSkill):
    """Clean, zero-bump kickoff execution skill.

    Approaches strictly from the `-X` side behind the center spot `(0, 0)`, aligns to a
    configured layoff target `(layoff_x, layoff_y)` (or `target_slot`), and fires a clean
    kick on the first valid kick tick so the kicker never body-bumps the ball into a standoff.
    """

    name = "Kickoff"

    def __init__(
        self,
        layoff_x: float = -180.0,
        layoff_y: float = 95.0,
        *,
        target_slot: int | None = None,
        kick_tier: int = sdk.KICK_TIER_MEDIUM,
        sprint: bool = False,
        max_ticks: int | None = 120,
    ) -> None:
        super().__init__()
        self.layoff_x = layoff_x
        self.layoff_y = layoff_y
        self.target_slot = target_slot
        self.kick_tier = kick_tier
        self.sprint = sprint
        self.max_ticks = max_ticks

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        if not state.is_our_kickoff:
            return sdk.INPUT_NONE, 0, SkillStatus.DONE

        p = state.my_players[slot]
        b = state.ball
        tx, ty = self.layoff_x, self.layoff_y
        if self.target_slot is not None and 0 <= self.target_slot < len(state.my_players):
            tm = state.my_players[self.target_slot]
            tx, ty = tm.x, tm.y

        # Always keep kickoff approach on the -X side (never graze across center line before kicking)
        dx, dy = tx - b.x, ty - b.y
        d = math.hypot(dx, dy)
        ux, uy = (dx / d, dy / d) if d > 1e-6 else (1.0, 0.0)
        # If target is backward (ux < 0), stage slightly off-axis on -X so we still kick cleanly
        # without crossing x = 0; otherwise stage behind ball along -u.
        if ux < 0.0:
            ax = b.x - (sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 2.0) * 0.85
            ay = b.y - (1.0 if ty >= b.y else -1.0) * 14.0
        else:
            ax = b.x - ux * (sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 1.5)
            ay = b.y - uy * (sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 1.5)

        if sdk.can_kick(
            p.x, p.y, b.x, b.y, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown
        ):
            bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=self.kick_tier)
            return bits, 0, SkillStatus.DONE

        bits = sdk.steer_pd(
            p.x, p.y, p.vx, p.vy, ax, ay,
            arrive_tau=2.0, max_speed=4.8, deadband=1.5, sprint=self.sprint and p.stamina_ratio > 0.30,
        )
        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (SkillStatus.DONE if done else SkillStatus.RUNNING)


class NumpyMLPPolicy:
    """Ultra-fast pure-NumPy (or pure-Python fallback) MLP policy for `< 0.1 ms` 16ms-safe RL inference.

    Outputs factored action logits:
      - `logits[0:9]`   -> 9 discrete movement directions (`0..8`)
      - `logits[9]`     -> sprint (`> 0.0`)
      - `logits[10:15]` -> kick choice (`0=no kick`, `1=STANDARD`, `2=SOFT`, `3=MEDIUM`, `4=POWER`)
      - `logits[15]`    -> `tanh(val) * 100` signed curve request (optional if output dim >= 16)
    """

    ACTION_DIM = 16

    def __init__(
        self,
        weights: Sequence[Any],
        biases: Sequence[Any],
        *,
        activation: str = "tanh",
    ) -> None:
        if len(weights) != len(biases) or len(weights) == 0:
            raise ValueError("weights and biases must be non-empty sequences of equal length")
        self.activation = activation
        try:
            import numpy as np  # type: ignore[import-not-found]
            self._np = np
            self.weights = [np.asarray(w, dtype=np.float32) for w in weights]
            self.biases = [np.asarray(b, dtype=np.float32) for b in biases]
        except ImportError:
            self._np = None
            self.weights = [[list(row) for row in w] for w in weights]
            self.biases = [list(b) for b in biases]

    def forward(self, obs: Sequence[float]) -> list[float]:
        if self._np is not None:
            np = self._np
            x = np.asarray(obs, dtype=np.float32)
            last = len(self.weights) - 1
            for idx, (w, b) in enumerate(zip(self.weights, self.biases)):
                x = x @ w + b
                if idx < last:
                    x = np.tanh(x) if self.activation == "tanh" else np.maximum(0.0, x)
            return x.tolist()

        # Pure-Python fallback
        x_list = [float(v) for v in obs]
        last = len(self.weights) - 1
        for idx, (w, b) in enumerate(zip(self.weights, self.biases)):
            out_dim = len(b)
            nxt = [0.0] * out_dim
            for j in range(out_dim):
                acc = float(b[j])
                for i, xi in enumerate(x_list):
                    acc += xi * float(w[i][j])
                if idx < last:
                    acc = math.tanh(acc) if self.activation == "tanh" else (acc if acc > 0.0 else 0.0)
                nxt[j] = acc
            x_list = nxt
        return x_list

    def __call__(self, obs: Sequence[float]) -> tuple[int, int]:
        logits = self.forward(obs)
        # argmax over 9 move directions
        move_idx = 0
        best_m = logits[0]
        for i in range(1, 9):
            if logits[i] > best_m:
                best_m = logits[i]
                move_idx = i
        sprint = logits[9] > 0.0
        # argmax over 5 kick choices (0=none, 1..4=tiers 0..3)
        kick_idx = 0
        best_k = logits[10]
        for i in range(1, 5):
            if logits[10 + i] > best_k:
                best_k = logits[10 + i]
                kick_idx = i
        kick_tier = None if kick_idx == 0 else (kick_idx - 1)
        curve = int(round(math.tanh(logits[15]) * 100.0)) if len(logits) >= 16 else 0
        return sdk.decode_discrete_action(move_idx, sprint=sprint, kick_tier=kick_tier, curve=curve)

    @classmethod
    def random_init(cls, in_dim: int, hidden_dim: int = 32, seed: int = 0) -> NumpyMLPPolicy:
        """Create a deterministic small random MLP (useful for testing/scaffolding)."""
        import random
        rng = random.Random(seed)
        s1 = 1.0 / math.sqrt(max(1, in_dim))
        s2 = 1.0 / math.sqrt(max(1, hidden_dim))
        w1 = [[rng.uniform(-s1, s1) for _ in range(hidden_dim)] for _ in range(in_dim)]
        b1 = [0.0] * hidden_dim
        w2 = [[rng.uniform(-s2, s2) for _ in range(cls.ACTION_DIM)] for _ in range(hidden_dim)]
        b2 = [0.0] * cls.ACTION_DIM
        return cls([w1, w2], [b1, b2])


class RLPolicySkill(PlayerSkill):
    """Plug any RL policy (NumPy MLP, PyTorch, ONNX, or callable) into a single player slot/subtask.

    Example:
        # Delegate GK shot-stopping or 1v1 finishing to a trained RL specialist
        # while heuristics run the rest of the 11-player squad:
        if state.ball.x > 750 and slot == best_carrier:
            runner.set_skill(slot, RLPolicySkill(finisher_policy, done_fn=lost_ball))
    """

    name = "RLPolicySkill"

    def __init__(
        self,
        policy_fn: Callable[[Sequence[float]], tuple[int, int]],
        *,
        feature_fn: Callable[[sdk.CanonicalState, sdk.InitConfig, int], Sequence[float]] | None = None,
        k_teammates: int = 4,
        k_opponents: int = 4,
        frame_skip: int = 1,
        max_ticks: int | None = None,
        done_fn: Callable[[sdk.CanonicalState, sdk.InitConfig, int, int], bool] | None = None,
        name: str = "RLPolicySkill",
    ) -> None:
        super().__init__()
        self.policy_fn = policy_fn
        self.feature_fn = feature_fn
        self.k_teammates = k_teammates
        self.k_opponents = k_opponents
        self.frame_skip = max(1, frame_skip)
        self.max_ticks = max_ticks
        self.done_fn = done_fn
        self.name = name
        self._cached_bits: int = sdk.INPUT_NONE
        self._cached_curve: int = 0

    def reset(self) -> None:
        super().reset()
        self._cached_bits = sdk.INPUT_NONE
        self._cached_curve = 0

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, SkillStatus]:
        if self.ticks % self.frame_skip == 0:
            if self.feature_fn is not None:
                obs = self.feature_fn(state, cfg, slot)
            else:
                obs = extract_player_features(
                    state, cfg, slot,
                    k_teammates=self.k_teammates,
                    k_opponents=self.k_opponents,
                )
            bits, crv = self.policy_fn(obs)
            self._cached_bits = bits & 0xFF
            self._cached_curve = -100 if crv < -100 else (100 if crv > 100 else int(crv))

        done = False
        if self.done_fn is not None and self.done_fn(state, cfg, slot, self.ticks):
            done = True
        elif self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks:
            done = True
        return self._cached_bits, self._cached_curve, (SkillStatus.DONE if done else SkillStatus.RUNNING)


# ---------------------------------------------------------------------------
# Composable `TeamAgent` base class + `run_team_agent` IPC entry point
# ---------------------------------------------------------------------------


class TeamAgent(ABC):
    """High-level composable HaxBall team controller (mirrors `fencing_sdk.FencerAgent`).

    Maintains one `TeamSkillRunner` per parallel `match_id` in the IPC batch,
    auto-clears skills on phase transitions, and delegates per-tick tactical
    dispatch to `decide(state, cfg, runner, pred)`.
    """

    team_name: str = "TeamAgent"
    roster: Sequence[dict[str, float]] | None = None

    def __init__(self, *, predict_ticks: int = 64) -> None:
        self.predict_ticks = predict_ticks
        self.pred: sdk.BallPredictor | None = None
        self.runners: dict[int, TeamSkillRunner] = {}

    def on_init(self, cfg: sdk.InitConfig) -> None:
        """Called once on IPC `init` (override for custom precomputations)."""
        self.pred = sdk.BallPredictor(cfg, max_ticks=self.predict_ticks)

    def on_reset(self, match_ids: list[int], cfg: sdk.InitConfig) -> None:
        """Called on IPC `reset_matches` to clear per-match skill runners."""
        for mid in match_ids:
            runner = self.runners.get(mid)
            if runner is not None:
                runner.clear_all()

    @abstractmethod
    def decide(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: TeamSkillRunner,
        pred: sdk.BallPredictor | None,
    ) -> None:
        """Inspect `state` and optionally assign/preempt skills on `runner` (`set_skill` / `set_raw`)."""

    def step_match(self, state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
        mid = state.match_id
        runner = self.runners.get(mid)
        if runner is None or runner.team_size != cfg.team_size:
            runner = TeamSkillRunner(cfg.team_size)
            self.runners[mid] = runner

        runner.sync_phase(state)
        if self.pred is not None and state.is_playing:
            self.pred.predict(
                state.ball.x, state.ball.y, state.ball.vx, state.ball.vy,
                state.ball.omega, ticks=self.predict_ticks,
                stop_on_oob=cfg.soccer_rules_enabled,
            )
        elif self.pred is not None:
            self.pred.count = 0

        self.decide(state, cfg, runner, self.pred)
        return runner.step_all(state, cfg, self.pred)


def run_team_agent(
    agent: TeamAgent,
    *,
    team_name: str | None = None,
    roster: Sequence[dict[str, float]] | None = None,
    disable_gc: bool = True,
) -> None:
    """Run any `TeamAgent` inside `haxball-cli ipc-match` using zero-alloc `sdk.run_bot`."""
    name = team_name if team_name is not None else agent.team_name
    ros = roster if roster is not None else agent.roster
    sdk.run_bot(
        name,
        ros,
        agent.step_match,
        init_fn=agent.on_init,
        reset_fn=agent.on_reset,
        disable_gc=disable_gc,
        zero_alloc=True,
    )


# ---------------------------------------------------------------------------
# Pluggable Hierarchical RL ActionAdapters (`RawActionAdapter`, `SkillOptionAdapter`)
# ---------------------------------------------------------------------------


class ActionAdapter(ABC):
    """Maps a per-player RL action vector into 60 Hz `(input_bits, curve)` commands."""

    frame_skip: int = 1

    def reset(self, num_matches: int = 1, team_size: int = 5) -> None:
        """Reset any internal per-match `TeamSkillRunner` pools."""

    @abstractmethod
    def decode_player(
        self,
        match_id: int,
        slot: int,
        action: Sequence[float],
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        substep: int = 0,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int]:
        """Decode one player's RL action at `substep in 0..frame_skip` into `(bits, curve)`."""


class RawActionAdapter(ActionAdapter):
    """60 Hz direct per-player action adapter `[move_idx(0..8), sprint(0..1), kick_choice(0..4), curve(-1..1)]`."""

    def __init__(self, frame_skip: int = 1) -> None:
        self.frame_skip = max(1, frame_skip)

    def decode_player(
        self,
        match_id: int,
        slot: int,
        action: Sequence[float],
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        substep: int = 0,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int]:
        move_idx = max(0, min(8, int(round(float(action[0])))))
        sprint = float(action[1]) > 0.5
        kick_choice = max(0, min(4, int(round(float(action[2]))))) if len(action) >= 3 else 0
        kick_tier = None if kick_choice == 0 else (kick_choice - 1)
        curve = int(round(max(-1.0, min(1.0, float(action[3]))) * 100.0)) if len(action) >= 4 else 0
        return sdk.decode_discrete_action(move_idx, sprint=sprint, kick_tier=kick_tier, curve=curve)


class SkillOptionAdapter(ActionAdapter):
    """Hierarchical multi-tick RL skill-selection adapter (6 skills + 3 continuous params in `[-1, 1]`).

    At `substep == 0` (e.g., 15 Hz with `frame_skip=4`), the RL policy picks
    `[skill_id, p0, p1, p2]` for a player slot, and `TeamSkillRunner` executes the
    chosen motor skill smoothly across all 60 Hz substeps:
      - `0`: `HoldPositionSkill(tx=p0*pw, ty=p1*ph, sprint_dist=200 if p2>0 else 0)`
      - `1`: `MoveToPointSkill(tx=p0*pw, ty=p1*ph, sprint=p2>0)`
      - `2`: `InterceptBallSkill(sprint=p0>0, kick_on_reach=p1>0, curve=int(p2*100))`
      - `3`: `KickTowardSkill(target_x=pw, target_y=p0*gh, kick_tier=POWER if p1>0.3 else STANDARD, curve=int(p2*100))`
      - `4`: `KickTowardSkill(target_x=p0*pw, target_y=p1*ph, kick_tier=MEDIUM if p2<0 else STANDARD)` (passing/clearing)
      - `5`: `SetPieceApproachSkill(target_x=p0*pw, target_y=p1*ph, curve=int(p2*100))`
    """

    NUM_SKILLS = 6

    def __init__(self, frame_skip: int = 4) -> None:
        self.frame_skip = max(1, frame_skip)
        self._runners: dict[int, TeamSkillRunner] = {}

    def reset(self, num_matches: int = 1, team_size: int = 5) -> None:
        self._runners = {m: TeamSkillRunner(team_size) for m in range(max(1, num_matches))}

    def _build_skill(
        self,
        skill_id: int,
        p0: float,
        p1: float,
        p2: float,
        cfg: sdk.InitConfig,
    ) -> PlayerSkill:
        pw = cfg.pitch_half_width
        ph = cfg.pitch_half_height
        gh = cfg.goal_half_height
        if skill_id == 0:
            return HoldPositionSkill(
                p0 * pw, p1 * ph,
                sprint_dist=200.0 if p2 > 0.0 else 0.0,
                duration_ticks=self.frame_skip,
            )
        if skill_id == 1:
            return MoveToPointSkill(
                p0 * pw, p1 * ph, sprint=(p2 > 0.0), max_ticks=self.frame_skip,
            )
        if skill_id == 2:
            return InterceptBallSkill(
                sprint=(p0 > -0.2), kick_on_reach=(p1 > 0.0),
                curve=int(round(p2 * 100.0)), max_ticks=self.frame_skip,
            )
        if skill_id == 3:
            tier = sdk.KICK_TIER_POWER if p1 > 0.3 else (sdk.KICK_TIER_MEDIUM if p1 < -0.3 else sdk.KICK_TIER_STANDARD)
            return KickTowardSkill(
                pw, p0 * gh, kick_tier=tier,
                curve=int(round(p2 * 100.0)), max_ticks=self.frame_skip,
            )
        if skill_id == 4:
            tier = sdk.KICK_TIER_MEDIUM if p2 < 0.0 else sdk.KICK_TIER_STANDARD
            return KickTowardSkill(
                p0 * pw, p1 * ph, kick_tier=tier, max_ticks=self.frame_skip,
            )
        return SetPieceApproachSkill(
            p0 * pw, p1 * ph, curve=int(round(p2 * 100.0)), max_ticks=self.frame_skip,
        )

    def decode_player(
        self,
        match_id: int,
        slot: int,
        action: Sequence[float],
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        substep: int = 0,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int]:
        runner = self._runners.get(match_id)
        if runner is None or runner.team_size != cfg.team_size:
            runner = TeamSkillRunner(cfg.team_size)
            self._runners[match_id] = runner

        if substep == 0:
            skill_id = max(0, min(self.NUM_SKILLS - 1, int(round(float(action[0])))))
            p0 = max(-1.0, min(1.0, float(action[1]))) if len(action) >= 2 else 0.0
            p1 = max(-1.0, min(1.0, float(action[2]))) if len(action) >= 3 else 0.0
            p2 = max(-1.0, min(1.0, float(action[3]))) if len(action) >= 4 else 0.0
            runner.set_skill(slot, self._build_skill(skill_id, p0, p1, p2, cfg))

        sk = runner.active[slot]
        if sk is None:
            return sdk.INPUT_NONE, 0
        bits, crv, status = sk.step(state, cfg, slot, pred)
        sk.ticks += 1
        if status == SkillStatus.DONE:
            runner.active[slot] = None
        return bits & 0xFF, max(-100, min(100, int(crv)))
