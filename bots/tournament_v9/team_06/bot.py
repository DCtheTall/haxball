#!/usr/bin/env python3
"""Real Galerna FC (team_06) — Tournament v9 11v11 Full Outdoor Soccer Bot.

Tactical Archetype: Wing-Play / Overlapping Overload (4-2-3-1 Wide)
Built on `sdk/haxball_sdk.py` (v1.0.0) and `sdk/haxball_skills.py`:
  - TeamAgent + TeamSkillRunner managing all 7 specialized 11v11 skills:
      * GoalkeeperArcSkill (slot 0 shot-stopping + quick wide distribution)
      * GoalKickSkill (slot 0 normalized % team_size, aimed wide to open fullbacks)
      * ThrowInSkill (2-stage apron routing, inward flank overload / box throws)
      * CornerKickSkill (2-stage L-bracket apron + auto in-swinging Magnus curve)
      * BarrierHoldSkill (active-rest marking safely outside 150u opp barrier)
      * OffsideSafeRunSkill (Law 11 clamped flank/box runs + auto flagged retreat)
      * ShotLineJockeySkill (goal-side ball-to-goal sealing, zero escort trap)
  - Wing-Play / Overlapping Overload Engine:
      * Single-flank activation: ball-side fullback (LB/RB) overlaps wide outside
        the tucked ball-side winger; weak-side fullback tucks in as 3rd CB to rest.
      * Drifting CAM (6) joins the ball-side half-space to form 3v1 / 3v2 overloads.
      * Double-pivot insurance: LCDM (5) & RCDM (7) anchor centrally (>70% stamina)
        to guard transitions and launch diagonal switches to the isolated weak-side
        winger (LW/RW), who holds width then crashes the back post on byline entry.
      * ST (9) works near-post / penalty-spot cutback pockets with behind-ball
        offside exemption and curve-aware `predict_outdoor_shot` finishing.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

_SDK_DIR = str(Path(__file__).resolve().parents[3] / "sdk")
if _SDK_DIR not in sys.path:
    sys.path.insert(0, _SDK_DIR)

import haxball_sdk as sdk  # noqa: E402

TEAM_NAME = "Real Galerna FC"

# Slots in 4-2-3-1 Wide:
SLOT_GK = 0
SLOT_LB = 1
SLOT_LCB = 2
SLOT_RCB = 3
SLOT_RB = 4
SLOT_LCDM = 5
SLOT_CAM = 6
SLOT_RCDM = 7
SLOT_LW = 8
SLOT_ST = 9
SLOT_RW = 10

# Zero-sum 6-stat ROSTER faithfully aligned with Wing-Play 4-2-3-1 positional priorities:
#   GK:        cruise > finesse > sprint > regen
#   LB, RB:    regen > sprint > cruise > finesse
#   LCB, RCB:  cruise > sprint > finesse > regen
#   LCDM,RCDM: cruise > finesse > regen > sprint
#   CAM:       finesse > cruise > regen > sprint
#   LW, RW:    finesse > sprint > cruise > regen
#   ST:        finesse > sprint > cruise > regen
ROSTER: list[dict[str, float]] = [
    # 0 GK: high cruise + finesse > sprint > regen + strong distribution kick
    {"cruise": 0.80, "sprint": 0.38, "kick": 0.40, "stamina": -1.00, "regen": -1.00, "finesse": 0.42},
    # 1 LB: overlapping engine — high regen > sprint > cruise > finesse + solid cutback kick
    {"cruise": 0.45, "sprint": 0.55, "kick": 0.35, "stamina": -1.00, "regen": 0.65, "finesse": -1.00},
    # 2 LCB: covering stopper — high cruise > sprint > finesse > regen + cannon clearance
    {"cruise": 1.00, "sprint": 0.60, "kick": 0.70, "stamina": -0.80, "regen": -0.90, "finesse": -0.60},
    # 3 RCB: covering stopper — high cruise > sprint > finesse > regen + cannon clearance
    {"cruise": 1.00, "sprint": 0.60, "kick": 0.70, "stamina": -0.80, "regen": -0.90, "finesse": -0.60},
    # 4 RB: overlapping engine — high regen > sprint > cruise > finesse + solid cutback kick
    {"cruise": 0.45, "sprint": 0.55, "kick": 0.35, "stamina": -1.00, "regen": 0.65, "finesse": -1.00},
    # 5 LCDM: anchor & diagonal switch — cruise > finesse > regen > sprint (Pre-DE cannon switch kick upgrade)
    {"cruise": 1.00, "sprint": -0.60, "kick": 0.90, "stamina": -1.00, "regen": -0.40, "finesse": 0.10},
    # 6 CAM: drifting playmaker — finesse > cruise > regen > sprint
    {"cruise": 0.70, "sprint": -0.60, "kick": 0.40, "stamina": -1.00, "regen": -0.30, "finesse": 0.80},
    # 7 RCDM: anchor & diagonal switch — cruise > finesse > regen > sprint
    {"cruise": 1.00, "sprint": -0.60, "kick": 0.70, "stamina": -0.80, "regen": -0.40, "finesse": 0.10},
    # 8 LW: inverted/back-post winger — finesse > sprint > cruise > regen
    {"cruise": 0.40, "sprint": 0.50, "kick": 0.50, "stamina": -1.00, "regen": -1.00, "finesse": 0.60},
    # 9 ST: cutback finisher — finesse > sprint > cruise > regen + lethal kick (Mid-Season pace+finesse boost)
    {"cruise": 0.35, "sprint": 0.45, "kick": 0.70, "stamina": -1.00, "regen": -1.00, "finesse": 0.50},
    # 10 RW: inverted/back-post winger — finesse > sprint > cruise > regen
    {"cruise": 0.40, "sprint": 0.50, "kick": 0.50, "stamina": -1.00, "regen": -1.00, "finesse": 0.60},
]

_HYPOT = math.hypot
_CURVE_FULL = (0, -65, 65, -85, 85, -100, 100)
_CURVE_MED = (0, -75, 75)
_CURVE_MIN = (0,)


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _steer_into_set_piece_spot(
    p: sdk.PlayerView,
    sx: float,
    sy: float,
    ux: float,
    uy: float,
    *,
    stage_dist: float = 26.6,
    avoid_radius: float = 25.0,
    sprint: bool = False,
) -> int:
    """Steer cleanly to `(sx - ux * stage_dist, sy - uy * stage_dist)` inside the 25..29u kick ring."""
    tx = sx - ux * stage_dist
    ty = sy - uy * stage_dist
    clr = sdk.segment_circle_clearance(p.x, p.y, tx, ty, sx, sy, avoid_radius)
    if clr >= 0.0:
        return sdk.steer_to_point(
            p.x, p.y, p.vx, p.vy, tx, ty,
            arrive_radius=0.4, deadband=0.0, sprint=sprint,
        )
    return sdk.steer_around_circle(
        p.x, p.y, p.vx, p.vy, tx, ty, sx, sy,
        avoid_radius=avoid_radius, margin=7.0, deadband=0.0, sprint=sprint,
    )


class WingGoalKickSkill(sdk.GoalKickSkill):
    """GoalKickSkill wrapper that normalizes `set_piece_kicker_slot % team_size` & guarantees <=29u reach."""

    name = "WingGoalKick"

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, sdk.SkillStatus]:
        if not state.is_our_set_piece or state.set_piece_kind != sdk.SET_PIECE_GOAL_KICK:
            return sdk.INPUT_NONE, 0, sdk.SkillStatus.DONE
        if state.set_piece_kicker_slot is not None and (state.set_piece_kicker_slot % cfg.team_size) != slot:
            return sdk.INPUT_NONE, 0, sdk.SkillStatus.DONE

        p = state.my_players[slot]
        sx, sy = state.set_piece_spot_x, state.set_piece_spot_y
        ux, uy = self._forward_aim(sx, sy)

        dx = sx - p.x
        dy = sy - p.y
        bd = _HYPOT(dx, dy)
        eff_align = self.align_dot if self.ticks < 70 else 0.72
        aligned = bd > 1e-6 and (dx * ux + dy * uy) / bd >= eff_align

        if self.ticks >= self.wait_ticks and aligned and sdk.can_kick(
            p.x, p.y, sx, sy, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown
        ):
            k_bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=self.kick_tier)
            return k_bits, self.curve, sdk.SkillStatus.DONE

        if bd < 26.2 and not (aligned and self.ticks >= self.wait_ticks) and bd > 1e-6:
            bx = sx + ((p.x - sx) / bd) * 35.0
            by = sy + ((p.y - sy) / bd) * 35.0
            bits = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, bx, by, arrive_radius=0.5, sprint=False)
            done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
            return bits, 0, (sdk.SkillStatus.DONE if done else sdk.SkillStatus.RUNNING)

        if aligned and self.ticks >= self.wait_ticks and bd > 28.0:
            bits = sdk.steer_to_point(
                p.x, p.y, p.vx, p.vy, sx - ux * 26.4, sy - uy * 26.4,
                arrive_radius=0.4, sprint=False,
            )
            done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
            return bits, 0, (sdk.SkillStatus.DONE if done else sdk.SkillStatus.RUNNING)

        dist = 26.6 if (aligned and self.ticks >= self.wait_ticks) else 35.0
        bits = _steer_into_set_piece_spot(
            p, sx, sy, ux, uy, stage_dist=dist, avoid_radius=25.0,
            sprint=self.sprint and p.stamina_ratio > 0.30,
        )
        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (sdk.SkillStatus.DONE if done else sdk.SkillStatus.RUNNING)


class WingThrowInSkill(sdk.ThrowInSkill):
    """ThrowInSkill with strict <=29u step-in and zero Stage-2 orbit deadlock."""

    name = "WingThrowIn"

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, sdk.SkillStatus]:
        if not state.is_our_set_piece or state.set_piece_kind != sdk.SET_PIECE_THROW_IN:
            return sdk.INPUT_NONE, 0, sdk.SkillStatus.DONE

        p = state.my_players[slot]
        sx, sy = state.set_piece_spot_x, state.set_piece_spot_y
        ph = cfg.pitch_half_height
        side = 1.0 if sy >= 0.0 else -1.0
        ux, uy = self._inward_aim(sx, sy, cfg)
        dist_b = _HYPOT(p.x - sx, p.y - sy)
        use_sprint = self.sprint and p.stamina_ratio > 0.25 and dist_b > 95.0

        outside_sideline = (p.y * side) >= (ph + 4.0)
        eff_align = 0.72 if self.ticks < 75 else 0.40
        if outside_sideline and sdk.can_kick(
            p.x, p.y, sx, sy, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown
        ):
            dx = sx - p.x
            dy = sy - p.y
            bd = _HYPOT(dx, dy)
            if bd > 1e-6:
                kux, kuy = dx / bd, dy / bd
                inward_ok = (-kuy * side) >= 0.35
                endline_ok = (
                    (sx >= -cfg.pitch_half_width + 120.0 or kux >= 0.15)
                    and (sx <= cfg.pitch_half_width - 120.0 or kux <= -0.15)
                )
                if inward_ok and endline_ok and (kux * ux + kuy * uy) >= eff_align:
                    k_bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=self.kick_tier)
                    return k_bits, self.curve, sdk.SkillStatus.DONE

        if dist_b < 26.0 and dist_b > 1e-6:
            bx = sx + ((p.x - sx) / dist_b) * 34.0
            by = sy + ((p.y - sy) / dist_b) * 34.0
            bits = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, bx, by, arrive_radius=0.5, sprint=False)
            done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
            return bits, 0, (sdk.SkillStatus.DONE if done else sdk.SkillStatus.RUNNING)

        if (p.y * side) < (ph + 14.0):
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
            tx = sx - ux * 26.6
            ty = sy - uy * 26.6
            if (ty * side) < (ph + 8.0):
                ty = sy + side * 12.0
                dx_t = tx - sx
                tx = sx + math.copysign(math.sqrt(max(1.0, 26.6 * 26.6 - 144.0)), dx_t if abs(dx_t) > 1e-6 else -ux)
            clr = sdk.segment_circle_clearance(p.x, p.y, tx, ty, sx, sy, 25.0)
            if clr >= 0.0:
                bits = sdk.steer_to_point(
                    p.x, p.y, p.vx, p.vy, tx, ty,
                    arrive_radius=0.4, sprint=use_sprint,
                )
            else:
                bits = sdk.steer_around_circle(
                    p.x, p.y, p.vx, p.vy, tx, ty, sx, sy,
                    avoid_radius=25.0, margin=6.0, sprint=use_sprint,
                )

        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (sdk.SkillStatus.DONE if done else sdk.SkillStatus.RUNNING)


class WingCornerKickSkill(sdk.CornerKickSkill):
    """CornerKickSkill with <=29u step-in guarantee in the outer corner quadrant."""

    name = "WingCornerKick"

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, sdk.SkillStatus]:
        if not state.is_our_set_piece or state.set_piece_kind != sdk.SET_PIECE_CORNER_KICK:
            return sdk.INPUT_NONE, 0, sdk.SkillStatus.DONE

        p = state.my_players[slot]
        sx, sy = state.set_piece_spot_x, state.set_piece_spot_y
        pw, ph = cfg.pitch_half_width, cfg.pitch_half_height
        side = 1.0 if sy >= 0.0 else -1.0
        ux, uy = self._inward_aim(sx, sy)
        dist_b = _HYPOT(p.x - sx, p.y - sy)
        use_sprint = self.sprint and p.stamina_ratio > 0.25 and dist_b > 55.0

        if self.curve is None:
            crv = (65 if side > 0.0 else -65) if cfg.curve_shots_enabled else 0
        else:
            crv = self.curve

        in_corner_quad = (p.x >= pw + 5.0) and ((p.y * side) >= ph + 5.0)
        eff_align = self.align_dot if self.ticks < 80 else 0.65
        if in_corner_quad and sdk.can_kick(
            p.x, p.y, sx, sy, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown
        ):
            dx = sx - p.x
            dy = sy - p.y
            bd = _HYPOT(dx, dy)
            if bd > 1e-6 and (dx * ux + dy * uy) / bd >= eff_align:
                k_bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=self.kick_tier)
                return k_bits, crv, sdk.SkillStatus.DONE

        if not in_corner_quad:
            if (p.y * side) < (ph + 16.0):
                wp_x = min(p.x, pw - 64.0) if p.x > pw - 64.0 else p.x
                wp_y = sy + side * 44.0
            else:
                wp_x = pw + 34.0
                wp_y = sy + side * 42.0
            bits = sdk.steer_around_circle(
                p.x, p.y, p.vx, p.vy, wp_x, wp_y, sx, sy,
                avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 14.0,
                margin=12.0, sprint=use_sprint,
            )
        else:
            tx = max(pw + 7.0, sx - ux * 26.5)
            ty = sy - uy * 26.5
            if (ty * side) < (ph + 7.0):
                ty = sy + side * 12.0
            clr = sdk.segment_circle_clearance(p.x, p.y, tx, ty, sx, sy, 25.0)
            if clr >= 0.0:
                bits = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, arrive_radius=0.4, sprint=use_sprint)
            else:
                bits = sdk.steer_around_circle(
                    p.x, p.y, p.vx, p.vy, tx, ty, sx, sy,
                    avoid_radius=25.0, margin=6.0, sprint=use_sprint,
                )

        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (sdk.SkillStatus.DONE if done else sdk.SkillStatus.RUNNING)


class WingSetPieceApproachSkill(sdk.SetPieceApproachSkill):
    """SetPieceApproachSkill with <=29u step-in guarantee for Offside Free Kicks."""

    name = "WingSetPieceApproach"

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, sdk.SkillStatus]:
        if not state.is_our_set_piece:
            return sdk.INPUT_NONE, 0, sdk.SkillStatus.DONE
        p = state.my_players[slot]
        sx, sy = state.set_piece_spot_x, state.set_piece_spot_y
        ax, ay = self.target_x - sx, self.target_y - sy
        al = _HYPOT(ax, ay)
        ux, uy = (ax / al, ay / al) if al > 1e-6 else (1.0, 0.0)
        dx, dy = sx - p.x, sy - p.y
        bd = _HYPOT(dx, dy)
        eff_align = self.align_dot if self.ticks < 70 else 0.65
        if bd <= sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + cfg.kick_margin and bd > 1e-6 and p.kick_cooldown == 0:
            if (dx * ux + dy * uy) / bd >= eff_align:
                return sdk.make_input(sdk.INPUT_KICK, kick_tier=self.kick_tier), self.curve, sdk.SkillStatus.DONE
        bits = _steer_into_set_piece_spot(
            p, sx, sy, ux, uy, stage_dist=26.6, avoid_radius=25.0,
            sprint=self.sprint and p.stamina_ratio > 0.25,
        )
        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (sdk.SkillStatus.DONE if done else sdk.SkillStatus.RUNNING)


class MatchCtx:
    """Zero-allocation per-match tactical context & reusable skill pool."""

    __slots__ = (
        "active_flank",
        "control_ema",
        "primary_slot",
        "sp_taker_slot",
        "sp_ticks",
        "sp_best_dist",
        "sp_stall_ticks",
        "gk_skill",
        "goal_kick_skill",
        "throw_in_skill",
        "corner_kick_skill",
        "offside_fk_skill",
        "barrier_skills",
        "offside_skills",
        "hold_skills",
        "jockey_skills",
        "intercept_skills",
    )

    def __init__(self, team_size: int = 11) -> None:
        self.active_flank: float = 1.0  # -1.0 Left (-Y), +1.0 Right (+Y)
        self.control_ema: float = 0.5
        self.primary_slot: int = SLOT_ST
        self.sp_taker_slot: int = -1
        self.sp_ticks: int = 0
        self.sp_best_dist: float = 1e9
        self.sp_stall_ticks: int = 0

        self.gk_skill = sdk.GoalkeeperArcSkill(
            min_depth=22.0, max_depth=56.0, clear_on_reach=False, min_sprint_stamina_ratio=0.08
        )
        self.goal_kick_skill = WingGoalKickSkill(
            -460.0, 470.0, kick_tier=sdk.KICK_TIER_POWER, wait_ticks=6, align_dot=0.92
        )
        self.throw_in_skill = WingThrowInSkill(0.0, 0.0, kick_tier=sdk.KICK_TIER_STANDARD)
        self.corner_kick_skill = WingCornerKickSkill(1040.0, 0.0, kick_tier=sdk.KICK_TIER_POWER, curve=None)
        self.offside_fk_skill = WingSetPieceApproachSkill(0.0, 0.0, kick_tier=sdk.KICK_TIER_POWER)

        self.barrier_skills = [
            sdk.BarrierHoldSkill(0.0, 0.0, clearance=185.0, deadband=18.0, sprint_dist=260.0)
            for _ in range(team_size)
        ]
        self.offside_skills = [
            sdk.OffsideSafeRunSkill(0.0, 0.0, margin=18.0, arrive_radius=16.0, sprint=False)
            for _ in range(team_size)
        ]
        self.hold_skills = [
            sdk.HoldPositionSkill(0.0, 0.0, deadband=18.0, sprint_dist=0.0)
            for _ in range(team_size)
        ]
        self.jockey_skills = [
            sdk.ShotLineJockeySkill(offset=16.0, clear_on_reach=True, clear_tier=sdk.KICK_TIER_POWER, sprint=True, min_sprint_stamina_ratio=0.25)
            for _ in range(team_size)
        ]
        self.intercept_skills = [
            sdk.InterceptBallSkill(sprint=True, min_sprint_stamina_ratio=0.30, kick_on_reach=False)
            for _ in range(team_size)
        ]

    def reset(self) -> None:
        self.active_flank = 1.0
        self.control_ema = 0.5
        self.primary_slot = SLOT_ST
        self.sp_taker_slot = -1
        self.sp_ticks = 0
        self.sp_best_dist = 1e9
        self.sp_stall_ticks = 0


class WingPlayAgent(sdk.TeamAgent):
    """4-2-3-1 Wide Wing-Play / Overlapping Overload TeamAgent."""

    team_name = TEAM_NAME
    roster = ROSTER

    def __init__(self) -> None:
        super().__init__(predict_ticks=48)
        self.ctxs: dict[int, MatchCtx] = {}

    def on_init(self, cfg: sdk.InitConfig) -> None:
        super().on_init(cfg)
        self.ctxs.clear()

    def on_reset(self, match_ids: list[int], cfg: sdk.InitConfig) -> None:
        super().on_reset(match_ids, cfg)
        for mid in match_ids:
            ctx = self.ctxs.get(mid)
            if ctx is not None:
                ctx.reset()

    def _get_ctx(self, match_id: int, team_size: int) -> MatchCtx:
        ctx = self.ctxs.get(match_id)
        if ctx is None:
            ctx = MatchCtx(team_size)
            self.ctxs[match_id] = ctx
        return ctx

    # ------------------------------------------------------------------
    # Skill assignment helpers (in-place parameter updates to avoid allocs)
    # ------------------------------------------------------------------

    def _assign_hold(
        self,
        runner: sdk.TeamSkillRunner,
        ctx: MatchCtx,
        slot: int,
        tx: float,
        ty: float,
        *,
        deadband: float = 18.0,
        sprint_dist: float = 0.0,
        min_stam: float = 0.45,
    ) -> None:
        sk = ctx.hold_skills[slot]
        sk.tx = tx
        sk.ty = ty
        sk.deadband = deadband
        sk.sprint_dist = sprint_dist
        sk.min_sprint_stamina_ratio = min_stam
        if runner.active[slot] is not sk:
            runner.set_skill(slot, sk)

    def _assign_offside_run(
        self,
        runner: sdk.TeamSkillRunner,
        ctx: MatchCtx,
        slot: int,
        p: sdk.PlayerView,
        tx: float,
        ty: float,
        *,
        margin: float = 18.0,
        deadband: float = 18.0,
        sprint: bool = False,
        min_stam: float = 0.42,
        behind_ball_x: float | None = None,
        offside_line: float = 1200.0,
        exempt: bool = False,
    ) -> None:
        # Clamp target X with behind-ball exemption for square cutbacks when in final third
        adj_tx = tx
        if not exempt and not p.is_offside_flagged:
            eff_line = offside_line - margin
            if behind_ball_x is not None and behind_ball_x - 2.0 > eff_line:
                eff_line = behind_ball_x - 2.0
            if adj_tx > eff_line:
                adj_tx = eff_line

        if not p.is_offside_flagged:
            dx = adj_tx - p.x
            dy = ty - p.y
            if dx * dx + dy * dy <= deadband * deadband and (p.vx * p.vx + p.vy * p.vy) <= 0.36:
                self._assign_hold(runner, ctx, slot, adj_tx, ty, deadband=deadband, sprint_dist=0.0)
                return

        sk = ctx.offside_skills[slot]
        sk.target_x = adj_tx
        sk.target_y = ty
        # If behind_ball_x extends eff_line, lower OffsideSafeRunSkill.margin=2 when behind ball
        if behind_ball_x is not None and p.x <= behind_ball_x - 2.0 and tx <= behind_ball_x - 2.0:
            sk.margin = min(margin, max(2.0, offside_line - (behind_ball_x - 2.0)))
        else:
            sk.margin = margin
        sk.sprint = sprint
        sk.min_sprint_stamina_ratio = min_stam
        if runner.active[slot] is not sk:
            runner.set_skill(slot, sk)

    def _assign_barrier_hold(
        self,
        runner: sdk.TeamSkillRunner,
        ctx: MatchCtx,
        slot: int,
        tx: float,
        ty: float,
    ) -> None:
        sk = ctx.barrier_skills[slot]
        sk.target_x = tx
        sk.target_y = ty
        if runner.active[slot] is not sk:
            runner.set_skill(slot, sk)

    def _assign_jockey(
        self,
        runner: sdk.TeamSkillRunner,
        ctx: MatchCtx,
        slot: int,
        *,
        offset: float = 16.0,
        clear_on_reach: bool = True,
        sprint: bool = True,
        min_stam: float = 0.25,
    ) -> None:
        sk = ctx.jockey_skills[slot]
        sk.offset = offset
        sk.clear_on_reach = clear_on_reach
        sk.sprint = sprint
        sk.min_sprint_stamina_ratio = min_stam
        if runner.active[slot] is not sk:
            runner.set_skill(slot, sk)

    # ------------------------------------------------------------------
    # Geometry, shot & pass evaluators
    # ------------------------------------------------------------------

    @staticmethod
    def _find_opp_gk(opps: list[sdk.PlayerView]) -> sdk.PlayerView | None:
        best: sdk.PlayerView | None = None
        best_x = -1e9
        for o in opps:
            if o.x > best_x:
                best_x = o.x
                best = o
        return best

    def _choose_best_shot(
        self,
        p: sdk.PlayerView,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        pred: sdk.BallPredictor,
        opp_gk: sdk.PlayerView | None,
    ) -> tuple[bool, int, int, float]:
        """Evaluate curved & straight outdoor shots with `pred.predict_outdoor_shot`."""
        b = state.ball
        pw = cfg.pitch_half_width
        if b.x <= p.x - 1.5:
            return False, 0, 0, -1e9

        dist_goal = pw - b.x
        very_high_gk = opp_gk is not None and opp_gk.x < pw - 160.0
        high_gk = opp_gk is not None and opp_gk.x < pw - 85.0
        max_dist = 840.0 if very_high_gk else (780.0 if high_gk else 650.0)
        if dist_goal > max_dist:
            return False, 0, 0, -1e9

        elapsed = cfg.batch_elapsed_ms()
        if elapsed > 8.5:
            return False, 0, 0, -1e9
        if elapsed > 6.0:
            curves = _CURVE_MIN
        elif elapsed > 4.2:
            curves = _CURVE_MED
        else:
            curves = _CURVE_FULL
        if not cfg.curve_shots_enabled:
            curves = _CURVE_MIN

        tier = sdk.KICK_TIER_POWER if p.stamina >= 0.22 else sdk.KICK_TIER_STANDARD
        opps = state.opp_players
        gk_slot = opp_gk.slot if opp_gk is not None else None
        gk_x = opp_gk.x if opp_gk is not None else pw - 30.0
        gk_y = opp_gk.y if opp_gk is not None else 0.0
        gk_vx = opp_gk.vx if opp_gk is not None else 0.0
        gk_vy = opp_gk.vy if opp_gk is not None else 0.0
        gk_accel = opp_gk.effective_accel(True) if opp_gk is not None else 0.14

        best_ok = False
        best_score = -1e9
        best_curve = 0

        for crv in curves:
            nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
                p.x, p.y, b.x, b.y, b.vx, b.vy, b.omega,
                tier=tier, curve=crv, stamina=p.stamina, attrs=p.attributes,
                stamina_enabled=cfg.stamina_enabled,
                variable_kick_enabled=cfg.variable_kick_enabled,
                curve_shots_enabled=cfg.curve_shots_enabled,
                player_stats_enabled=cfg.player_stats_enabled,
                kick_power_mults=cfg.kick_power_mults,
                kick_spin_carryover=cfg.kick_spin_carryover,
                max_curve_stamina_cost=cfg.max_curve_stamina_cost,
            )
            if nvx <= 1.5:
                continue

            hits, _, cross_y, cross_t, min_clr = pred.predict_outdoor_shot(
                b.x, b.y, nvx, nvy, nomega,
                obstacles=opps, stride=3, max_ticks=72, exclude_slot=gk_slot,
            )
            if not hits:
                continue
            if min_clr < 1.0 and dist_goal > 185.0:
                continue

            gk_reach = sdk.time_to_intercept(
                gk_x, gk_y, gk_vx, gk_vy, pw - 16.0, cross_y,
                accel=gk_accel, radius=20.0, max_ticks=min(cross_t + 12, 96),
            )
            gk_margin = 18 if gk_reach is None else (gk_reach - cross_t)

            # Allow sharp corner curlers inside 460u & high-spin banana shots vs Low-Block inside 420u
            corner_shot = abs(cross_y) >= 68.0 and min_clr >= 3.0 and dist_goal < 460.0
            banana_shot = abs(crv) >= 65 and abs(cross_y) >= 82.0 and min_clr >= 2.5 and dist_goal < 420.0
            min_margin = -4 if banana_shot else (-2 if corner_shot else 0)
            if gk_margin < min_margin and dist_goal > 195.0:
                continue

            score = (
                gk_margin * 13.0
                + min(min_clr, 35.0) * 1.4
                + abs(cross_y) * 0.35
                + abs(cross_y - gk_y) * 0.45
                - cross_t * 0.45
                - (4.0 if crv != 0 else 0.0)
            )
            if score > best_score:
                best_score = score
                best_ok = True
                best_curve = crv

        return best_ok, tier, best_curve, best_score

    def _choose_best_pass(
        self,
        p: sdk.PlayerView,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        offside_line: float,
        nearest_opp_d: float,
    ) -> tuple[bool, float, float, int, int, float]:
        """Wing-play pass evaluator: cutbacks, overlap slips, diagonal switches, & progressions."""
        b = state.ball
        pw = cfg.pitch_half_width
        ph = cfg.pitch_half_height
        opps = state.opp_players
        exempt = state.is_offside_exempt_restart

        best_found = False
        best_score = -1e9
        best_tx = 0.0
        best_ty = 0.0
        best_tier = sdk.KICK_TIER_STANDARD
        best_curve = 0

        in_def_third = b.x < -450.0
        in_cutback_zone = b.x > 800.0 and abs(b.y) > 170.0
        on_flank = abs(b.y) > 230.0
        under_pressure = nearest_opp_d < 85.0

        for m in state.my_players:
            if m.slot == p.slot or m.slot == SLOT_GK:
                continue
            if m.is_offside_flagged:
                continue

            # Strict FIFA Law 11 open-play offside guard
            behind_ball = m.x <= b.x - 2.0
            if not exempt and not behind_ball and m.x > offside_line - 6.0:
                continue

            # Target lead point (strictly inside OOB margins)
            is_cutback_pass = in_cutback_zone and m.slot in (SLOT_ST, SLOT_CAM, SLOT_LW, SLOT_RW)
            if is_cutback_pass:
                tx = _clamp(m.x + m.vx * 3.0, 880.0, pw - 55.0)
                ty = _clamp(m.y + m.vy * 3.0, -165.0, 165.0)
            else:
                lead_t = 8.0 if _HYPOT(m.x - b.x, m.y - b.y) > 360.0 else 3.5
                max_px = pw - 150.0 if abs(m.y) >= 170.0 else pw - 85.0
                tx = _clamp(m.x + m.vx * lead_t, -pw + 80.0, max_px)
                ty = _clamp(m.y + m.vy * lead_t, -ph + 75.0, ph - 75.0)

            dx = tx - b.x
            dy = ty - b.y
            dist = _HYPOT(dx, dy)
            if dist < 90.0 or dist > 980.0:
                continue

            # Never pass backward toward our own box unless wide recycle
            if dx < -180.0 and abs(ty) < 220.0:
                continue
            if in_def_third and dx < 10.0 and abs(ty) < 260.0:
                continue

            clr = sdk.lane_min_clearance(b.x, b.y, tx, ty, opps, radius=24.0, pad=36.0)
            min_clr_req = 2.5 if (in_cutback_zone and b.x > 940.0 and abs(ty) < 165.0) else 6.0
            if clr < min_clr_req:
                continue

            # Opponent pressure around receiver
            rec_space = 999.0
            for o in opps:
                od = _HYPOT(o.x - tx, o.y - ty)
                if od < rec_space:
                    rec_space = od
            if rec_space < 42.0 and not in_cutback_zone:
                continue

            # Archetype tactical scoring
            score = dx * 0.34 + min(clr, 55.0) * 1.5 + min(rec_space, 180.0) * 0.35 - dist * 0.07

            # 1. Cutback across the 6-yard box / penalty spot!
            if in_cutback_zone and m.slot in (SLOT_ST, SLOT_CAM, SLOT_LW, SLOT_RW) and abs(ty) < 165.0:
                score += 240.0 if b.x > 940.0 else 185.0

            # 2. Overlapping fullback slip pass down the flank!
            if m.slot in (SLOT_LB, SLOT_RB) and dx > 70.0 and abs(ty) > 320.0 and b.x > -150.0:
                score += 120.0

            # 3. Diagonal switch of play to isolated weak-side winger!
            if on_flank and (ty * b.y < 0.0) and m.slot in (SLOT_LW, SLOT_RW, SLOT_CAM) and abs(ty) > 260.0:
                if rec_space > 110.0:
                    score += 130.0

            # 4. Out of defensive third to wide wingers / fullbacks
            if in_def_third and abs(ty) > 220.0 and dx > 110.0:
                score += 90.0

            # 5. Recycle to CDM if under heavy pressure
            if under_pressure and m.slot in (SLOT_LCDM, SLOT_RCDM) and rec_space > 90.0:
                score += 55.0

            # Mild alignment preference (never reject a great pass just because we need 2 ticks to align)
            bd = _HYPOT(b.x - p.x, b.y - p.y)
            dot = ((b.x - p.x) * dx + (b.y - p.y) * dy) / (bd * dist) if bd > 1e-6 else 0.0
            if dot < 0.72:
                score -= 18.0

            if score > best_score:
                best_score = score
                best_found = True
                best_tx = tx
                best_ty = ty
                if dist > 460.0:
                    best_tier = sdk.KICK_TIER_POWER if p.stamina > 0.25 else sdk.KICK_TIER_STANDARD
                elif dist > 230.0:
                    best_tier = sdk.KICK_TIER_STANDARD
                else:
                    best_tier = sdk.KICK_TIER_MEDIUM
                best_curve = 0

        min_thresh = 15.0 if under_pressure else 42.0
        if not best_found or best_score < min_thresh:
            return False, 0.0, 0.0, sdk.KICK_TIER_STANDARD, 0, -1e9
        return True, best_tx, best_ty, best_tier, best_curve, best_score

    # ------------------------------------------------------------------
    # Main 60 Hz Tactical Dispatcher
    # ------------------------------------------------------------------

    def decide(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        pred: sdk.BallPredictor | None,
    ) -> None:
        my_p = state.my_players
        opps = state.opp_players
        if len(my_p) < 11:
            return

        ctx = self._get_ctx(state.match_id, cfg.team_size)
        b = state.ball
        pw = cfg.pitch_half_width
        ph = cfg.pitch_half_height
        offside_line = state.offside_line_x() if cfg.soccer_rules_enabled else pw

        # Update active flank with hysteresis
        if b.y < -105.0:
            ctx.active_flank = -1.0
        elif b.y > 105.0:
            ctx.active_flank = 1.0
        side = ctx.active_flank

        if state.is_goal_scored or state.is_finished:
            for slot in range(11):
                runner.set_raw(slot, sdk.INPUT_NONE, 0)
            return

        if state.is_our_kickoff:
            self._handle_our_kickoff(state, cfg, runner, ctx)
            return
        if state.is_opp_kickoff:
            self._handle_opp_kickoff(state, cfg, runner, ctx)
            return
        if state.is_our_set_piece:
            self._handle_our_set_piece(state, cfg, runner, ctx, offside_line)
            return
        if state.is_opp_set_piece:
            self._handle_opp_set_piece(state, cfg, runner, ctx)
            return

        # Reset set-piece tracker in open play
        ctx.sp_taker_slot = -1
        ctx.sp_ticks = 0
        ctx.sp_stall_ticks = 0
        ctx.sp_best_dist = 1e9

        # ---------------- OPEN PLAY ----------------
        opp_gk = self._find_opp_gk(opps)

        # Single-pass TTI ranking for our outfielders & opponents (step=2 for sub-ms speed)
        if pred is not None and pred.count > 0:
            skip = [SLOT_GK]
            for p in my_p:
                if p.slot != SLOT_GK and p.is_offside_flagged:
                    skip.append(p.slot)
            my_best_slot, my_best_tti, my_ix, my_iy, my_second_slot, my_second_tti = sdk.batch_time_to_intercept_traj(
                my_p, pred.xs, pred.ys, pred.count, sprinting=False, step=2, skip_slots=skip,
            )
            opp_best_slot, opp_best_tti, _, _, _, _ = sdk.batch_time_to_intercept_traj(
                opps, pred.xs, pred.ys, pred.count, sprinting=False, step=2,
            )
        else:
            my_best_slot, my_best_tti, my_ix, my_iy = SLOT_ST, 20, b.x, b.y
            my_second_slot, my_second_tti = SLOT_CAM, 30
            opp_best_slot, opp_best_tti = 0, 20

        if my_best_slot < 0:
            my_best_slot = SLOT_CAM

        # Defensive-third strict possession check
        if b.x < -700.0:
            raw_ctrl = 1.0 if (my_best_tti <= 5 and my_best_tti + 4 <= opp_best_tti) else 0.0
        else:
            raw_ctrl = 1.0 if (my_best_tti <= opp_best_tti + 1) else 0.0
        ctx.control_ema = 0.72 * ctx.control_ema + 0.28 * raw_ctrl
        we_have_control = ctx.control_ema >= 0.48

        # Select primary active ball slot with wrong-side penalty & hysteresis
        primary_slot = my_best_slot
        if not we_have_control and b.x < 120.0:
            # Prefer a goal-side presser/jockey rather than chasing from behind
            best_p_score = 1e9
            for p in my_p:
                if p.slot == SLOT_GK or p.is_offside_flagged:
                    continue
                d = _HYPOT(p.x - b.x, p.y - b.y)
                pen = 0.0
                if p.x > b.x + 25.0:
                    pen += 190.0  # wrong-side penalty
                if p.slot in (SLOT_LCB, SLOT_RCB) and b.x > -620.0:
                    pen += 130.0  # keep CBs holding line unless deep
                if p.slot == ctx.primary_slot:
                    pen -= 35.0
                if d + pen < best_p_score:
                    best_p_score = d + pen
                    primary_slot = p.slot
        ctx.primary_slot = primary_slot

        # Check GK slot 0 first: distribution / sweep / GoalkeeperArcSkill
        self._step_gk_open_play(state, cfg, runner, ctx, pred)

        # Handle active primary ball player
        self._step_primary_player(
            state, cfg, runner, ctx, pred, opp_gk, primary_slot,
            my_best_tti, opp_best_tti, my_ix, my_iy, we_have_control, offside_line,
        )

        # Choose one goal-side cover/support slot when defending deep/midfield
        cover_slot = -1
        if not we_have_control and b.x < 150.0:
            if my_second_slot > 0 and my_second_slot != primary_slot and my_second_slot not in (SLOT_LCB, SLOT_RCB):
                cover_slot = my_second_slot

        # Assign 4-2-3-1 Wide Wing-Play / Overlapping Overload roles to remaining outfield slots
        if we_have_control:
            self._assign_attacking_shape(state, cfg, runner, ctx, primary_slot, offside_line, side)
        else:
            self._assign_defensive_shape(state, cfg, runner, ctx, primary_slot, cover_slot, offside_line, side)

    # ------------------------------------------------------------------
    # GK Open Play (GoalkeeperArcSkill + Quick Wide Distribution)
    # ------------------------------------------------------------------

    def _step_gk_open_play(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        ctx: MatchCtx,
        pred: sdk.BallPredictor | None,
    ) -> None:
        gk = state.my_players[SLOT_GK]
        b = state.ball
        opps = state.opp_players

        # In kick range and goal-side: distribute quickly to open fullback or emergency clear
        if gk.kick_cooldown == 0 and sdk.can_kick(
            gk.x, gk.y, b.x, b.y, kick_margin=cfg.kick_margin, kick_cooldown=gk.kick_cooldown
        ):
            if gk.x <= b.x + 4.0:
                min_opp = 999.0
                for o in opps:
                    d = _HYPOT(o.x - b.x, o.y - b.y)
                    if d < min_opp:
                        min_opp = d

                # Emergency clear if pressured or fast incoming shot
                if min_opp < 140.0 or b.vx < -1.8:
                    clear_side = -1.0 if b.y < 0.0 else 1.0
                    if b.x - gk.x > 1.0:
                        k_bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=sdk.KICK_TIER_POWER)
                        runner.set_raw(SLOT_GK, k_bits, 0)
                        return

                # Distribute to open LB/RB or LW/RW to initiate wide build-up
                best_tx, best_ty = -480.0, (440.0 if b.y >= 0.0 else -440.0)
                best_s = -1e9
                for slot_cand in (SLOT_LB, SLOT_RB, SLOT_LW, SLOT_RW):
                    tm = state.my_players[slot_cand]
                    if tm.x < -980.0:
                        continue
                    clr = sdk.lane_min_clearance(b.x, b.y, tm.x, tm.y, opps, radius=24.0, pad=36.0)
                    if clr < 16.0:
                        continue
                    sc = clr + (tm.x + 1200.0) * 0.15 + abs(tm.y) * 0.15
                    if sc > best_s:
                        best_s = sc
                        best_tx, best_ty = tm.x + 40.0, tm.y

                aim_x = best_tx - b.x
                aim_y = best_ty - b.y
                al = _HYPOT(aim_x, aim_y)
                if al > 1e-6:
                    ux, uy = aim_x / al, aim_y / al
                    dx, dy = b.x - gk.x, b.y - gk.y
                    bd = _HYPOT(dx, dy)
                    dot = (dx * ux + dy * uy) / bd if bd > 1e-6 else 0.0
                    if dot >= 0.84 and ux > 0.25:
                        k_bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=sdk.KICK_TIER_POWER)
                        runner.set_raw(SLOT_GK, k_bits, 0)
                        return
                    if ux > 0.25:
                        bits = sdk.steer_around_circle(
                            gk.x, gk.y, gk.vx, gk.vy,
                            b.x - ux * 26.0, b.y - uy * 26.0, b.x, b.y,
                            avoid_radius=27.0, sprint=False,
                        )
                        runner.set_raw(SLOT_GK, bits, 0)
                        return
                k_bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=sdk.KICK_TIER_POWER)
                runner.set_raw(SLOT_GK, k_bits, 0)
                return

        # Sweeper-clear if ball is loose inside our penalty box and GK is uncontested
        if b.x < -1020.0 and abs(b.y) < 195.0 and b.vx > -1.2:
            min_opp = 999.0
            for o in opps:
                d = _HYPOT(o.x - b.x, o.y - b.y)
                if d < min_opp:
                    min_opp = d
            if _HYPOT(gk.x - b.x, gk.y - b.y) + 15.0 < min_opp:
                tx = b.x - 24.0
                ty = b.y
                bits = sdk.steer_to_point(gk.x, gk.y, gk.vx, gk.vy, tx, ty, tvx=b.vx * 0.5, tvy=b.vy * 0.5, sprint=False)
                runner.set_raw(SLOT_GK, bits, 0)
                return

        # Default: GoalkeeperArcSkill
        if runner.active[SLOT_GK] is not ctx.gk_skill:
            runner.set_skill(SLOT_GK, ctx.gk_skill)

    # ------------------------------------------------------------------
    # Active Ball Carrier / Primary Interceptor / Jockey
    # ------------------------------------------------------------------

    def _step_primary_player(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        ctx: MatchCtx,
        pred: sdk.BallPredictor | None,
        opp_gk: sdk.PlayerView | None,
        slot: int,
        my_best_tti: int,
        opp_best_tti: int,
        my_ix: float,
        my_iy: float,
        we_have_control: bool,
        offside_line: float,
    ) -> None:
        p = state.my_players[slot]
        b = state.ball
        pw = cfg.pitch_half_width
        ph = cfg.pitch_half_height
        opps = state.opp_players

        if p.is_offside_flagged:
            self._assign_offside_run(
                runner, ctx, slot, p, offside_line - 35.0, p.y,
                sprint=True, offside_line=offside_line,
            )
            return

        nearest_opp_d = 999.0
        for o in opps:
            od = _HYPOT(o.x - b.x, o.y - b.y)
            if od < nearest_opp_d:
                nearest_opp_d = od

        dist_b = _HYPOT(b.x - p.x, b.y - p.y)
        can_kick_now = p.kick_cooldown == 0 and sdk.can_kick(
            p.x, p.y, b.x, b.y, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown
        )

        # 1. Shooting / Passing / Safe Clearing decision when in kick range
        if can_kick_now and pred is not None:
            shot_ok, shot_tier, shot_crv, _ = self._choose_best_shot(p, state, cfg, pred, opp_gk)
            if shot_ok:
                bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=shot_tier)
                runner.set_raw(slot, bits, shot_crv)
                return

            pass_ok, pass_tx, pass_ty, pass_tier, pass_crv, _ = self._choose_best_pass(
                p, state, cfg, offside_line, nearest_opp_d
            )
            if pass_ok:
                dx_p = pass_tx - b.x
                dy_p = pass_ty - b.y
                dl = _HYPOT(dx_p, dy_p)
                ux, uy = (dx_p / dl, dy_p / dl) if dl > 1e-6 else (1.0, 0.0)
                bd = _HYPOT(b.x - p.x, b.y - p.y)
                dot = ((b.x - p.x) * ux + (b.y - p.y) * uy) / bd if bd > 1e-6 else 0.0
                pressured_cutback = (b.x > 840.0 and abs(b.y) > 160.0 and abs(pass_ty) < 175.0 and nearest_opp_d <= 54.0 and dot >= 0.52)
                if dot >= 0.84 or pressured_cutback:
                    bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=pass_tier)
                    runner.set_raw(slot, bits, pass_crv)
                    return
                if nearest_opp_d > 52.0:
                    bits = sdk.steer_around_circle(
                        p.x, p.y, p.vx, p.vy,
                        b.x - ux * 25.0, b.y - uy * 25.0, b.x, b.y,
                        avoid_radius=26.5, sprint=False,
                    )
                    runner.set_raw(slot, bits, 0)
                    return

            # Defensive-box & defensive-third safety clearance (never slow-dribble inside own box!)
            in_own_box = b.x < -860.0 and abs(b.y) < 280.0
            if (in_own_box and (nearest_opp_d < 175.0 or b.vx < -0.3)) or (b.x < -650.0 and nearest_opp_d < 85.0):
                dx = b.x - p.x
                dy = b.y - p.y
                bd = _HYPOT(dx, dy)
                if bd > 1e-6 and (dx / bd) > 0.18:
                    bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=sdk.KICK_TIER_POWER)
                    runner.set_raw(slot, bits, 0)
                    return

        # 2. If opponent is winning the race cleanly -> tight goal-side ShotLineJockeySkill (16u, clear on reach)
        if not we_have_control and opp_best_tti + 2 < my_best_tti and dist_b > 32.0:
            self._assign_jockey(runner, ctx, slot, offset=16.0, clear_on_reach=True, sprint=True, min_stam=0.25)
            return

        # 3. Wing-Play Dribbling & Approach
        if dist_b <= 58.0:
            # Determine wing-play dribble vector (strictly inside pitch bounds!)
            if b.x < -450.0:
                # Exit defensive third wide to open flank
                drib_x, drib_y = b.x + 260.0, ctx.active_flank * 350.0
            elif b.x > 820.0 and abs(b.y) > 200.0:
                # Final-third wide carrier: drive to byline pocket (1095, ±195) then cut straight inside!
                if b.x < 1015.0 and nearest_opp_d > 50.0:
                    drib_x, drib_y = pw - 105.0, math.copysign(195.0, b.y)
                else:
                    drib_x, drib_y = pw - 135.0, math.copysign(88.0, b.y)
            elif b.x > 800.0:
                # Attack goal corner away from opp GK
                gk_y = opp_gk.y if opp_gk is not None else 0.0
                aim_y = -70.0 if gk_y > 10.0 else 70.0
                drib_x, drib_y = pw - 40.0, aim_y
            elif slot in (SLOT_LW, SLOT_RW) and abs(b.y) > 220.0:
                # Winger drives slightly inside half-space to open outside overlap lane for LB/RB!
                drib_x, drib_y = b.x + 220.0, math.copysign(230.0, b.y)
            elif slot in (SLOT_LB, SLOT_RB):
                # Overlapping fullback charges down wide corridor (staying well inside sideline!)
                drib_x, drib_y = b.x + 260.0, math.copysign(340.0, b.y if abs(b.y) > 60.0 else ctx.active_flank)
            else:
                # Central carrier steers toward wide half-space to trigger wing overload
                drib_x, drib_y = b.x + 240.0, ctx.active_flank * 250.0

            drib_x = _clamp(drib_x, -pw + 120.0, pw - 45.0)
            drib_y = _clamp(drib_y, -ph + 115.0, ph - 115.0)
            ax = drib_x - b.x
            ay = drib_y - b.y
            ad = _HYPOT(ax, ay)
            ux, uy = (ax / ad, ay / ad) if ad > 1e-6 else (1.0, 0.0)

            # Breakaway soft/medium knock-ahead only when wide open and safely inward from sidelines
            if can_kick_now and nearest_opp_d > 120.0 and b.x < 760.0 and abs(b.y) < ph - 140.0:
                bd = _HYPOT(b.x - p.x, b.y - p.y)
                dot = ((b.x - p.x) * ux + (b.y - p.y) * uy) / bd if bd > 1e-6 else 0.0
                if dot >= 0.90 and _HYPOT(b.vx, b.vy) < 4.2:
                    bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=sdk.KICK_TIER_MEDIUM)
                    runner.set_raw(slot, bits, 0)
                    return

            # Push-dribble behind ball along dribble direction (cruise speed to save stamina & control!)
            tx = b.x + b.vx * 2.5 - ux * 20.0
            ty = b.y + b.vy * 2.5 - uy * 20.0
            use_sprint = (nearest_opp_d > 125.0 and p.stamina_ratio > 0.60 and b.x > 100.0)
            bits = sdk.steer_to_point(
                p.x, p.y, p.vx, p.vy, tx, ty,
                tvx=b.vx * 0.85, tvy=b.vy * 0.85, arrive_radius=1.5, sprint=use_sprint,
            )
            runner.set_raw(slot, bits, 0)
            return

        # Approach predicted intercept point
        use_sprint = (
            p.stamina_ratio > 0.35
            and (abs(my_best_tti - opp_best_tti) <= 8 or b.x < -300.0)
        )
        # Never sprint onto own goal side wrong-way if behind ball
        if p.x > b.x + 40.0 and b.x < -200.0:
            self._assign_jockey(runner, ctx, slot, offset=42.0, sprint=True, min_stam=0.25)
            return

        sk = ctx.intercept_skills[slot]
        sk.sprint = use_sprint
        sk.min_sprint_stamina_ratio = 0.32
        if runner.active[slot] is not sk:
            runner.set_skill(slot, sk)

    # ------------------------------------------------------------------
    # 4-2-3-1 Wide Wing-Play Shapes (Attacking & Defensive)
    # ------------------------------------------------------------------

    def _assign_attacking_shape(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        ctx: MatchCtx,
        primary_slot: int,
        offside_line: float,
        side: float,
    ) -> None:
        """Wing-Play / Overlapping Overload in possession (3-2-5 asymmetric morph)."""
        b = state.ball
        pw = cfg.pitch_half_width
        ph = cfg.pitch_half_height
        my_p = state.my_players
        exempt = state.is_offside_exempt_restart
        bx = b.x

        # Single-flank activation: ball-side FB overlaps, weak-side FB tucks into back-3!
        ball_left = side < 0.0
        over_fb = SLOT_LB if ball_left else SLOT_RB
        tuck_fb = SLOT_RB if ball_left else SLOT_LB
        ball_w = SLOT_LW if ball_left else SLOT_RW
        weak_w = SLOT_RW if ball_left else SLOT_LW
        ball_cdm = SLOT_LCDM if ball_left else SLOT_RCDM
        weak_cdm = SLOT_RCDM if ball_left else SLOT_LCDM
        ball_cb = SLOT_LCB if ball_left else SLOT_RCB
        weak_cb = SLOT_RCB if ball_left else SLOT_LCB

        # 1. Rest Defense Back-3 (two CBs + tucked weak-side FB) — cruise & rest
        cb_x = _clamp(bx - 430.0, -980.0, 20.0)
        if ball_cb != primary_slot:
            self._assign_hold(
                runner, ctx, ball_cb, cb_x, side * 145.0,
                deadband=20.0, sprint_dist=0.0,
            )
        if weak_cb != primary_slot:
            self._assign_hold(
                runner, ctx, weak_cb, cb_x - 25.0, -side * 30.0,
                deadband=20.0, sprint_dist=0.0,
            )
        if tuck_fb != primary_slot:
            # Weak-side FB tucks inside as 3rd CB to rest & guard counters!
            self._assign_hold(
                runner, ctx, tuck_fb, _clamp(cb_x + 25.0, -940.0, 80.0), -side * 195.0,
                deadband=22.0, sprint_dist=0.0,
            )

        # 2. Double-Pivot Insurance (CDMs stay anchored centrally, NEVER overlap -> >70% stamina!)
        if ball_cdm != primary_slot:
            self._assign_hold(
                runner, ctx, ball_cdm, _clamp(bx - 210.0, -700.0, 440.0), side * 155.0,
                deadband=20.0, sprint_dist=0.0,
            )
        if weak_cdm != primary_slot:
            self._assign_hold(
                runner, ctx, weak_cdm, _clamp(bx - 270.0, -760.0, 320.0), -side * 95.0,
                deadband=20.0, sprint_dist=0.0,
            )

        # 3. Ball-Side Overlapping Fullback (active flank overload once ball approaches midfield!)
        if over_fb != primary_slot:
            if bx > -80.0:
                # Bomb forward outside the ball-side winger!
                fb_tx = _clamp(max(bx + 190.0, 220.0), -80.0, pw - 110.0)
                fb_ty = side * 475.0 if bx < 840.0 else side * 365.0
                fb_sprint = (my_p[over_fb].stamina_ratio > 0.50 and bx > 0.0 and fb_tx - my_p[over_fb].x > 140.0)
                self._assign_offside_run(
                    runner, ctx, over_fb, my_p[over_fb], fb_tx, fb_ty,
                    margin=18.0, deadband=18.0, sprint=fb_sprint, min_stam=0.48,
                    behind_ball_x=bx, offside_line=offside_line, exempt=exempt,
                )
            elif bx > -480.0:
                self._assign_hold(
                    runner, ctx, over_fb, _clamp(bx + 60.0, -720.0, -120.0), side * 430.0,
                    deadband=20.0, sprint_dist=0.0,
                )
            else:
                self._assign_hold(
                    runner, ctx, over_fb, _clamp(bx - 160.0, -1040.0, -580.0), side * 360.0,
                    deadband=20.0, sprint_dist=260.0, min_stam=0.35,
                )

        # 4. Ball-Side Winger (tucks into half-space to open overlap lane; attacks box if FB overlaps)
        if ball_w != primary_slot:
            if bx > 840.0:
                bw_tx = _clamp(bx + 60.0, 880.0, pw - 95.0)
                bw_ty = side * 195.0
            else:
                bw_tx = _clamp(bx + 150.0, -220.0, pw - 160.0)
                bw_ty = side * 265.0
            self._assign_offside_run(
                runner, ctx, ball_w, my_p[ball_w], bw_tx, bw_ty,
                margin=16.0, deadband=18.0, sprint=(bx > 550.0 and my_p[ball_w].stamina_ratio > 0.58),
                behind_ball_x=bx, offside_line=offside_line, exempt=exempt,
            )

        # 5. Drifting CAM (forms 3v2 / 3v1 ball-side overload, then arrives at Zone 14 / penalty-spot!)
        if SLOT_CAM != primary_slot:
            if bx > 780.0:
                cam_tx = _clamp(bx + 15.0, 900.0, 1030.0)
                cam_ty = side * 58.0
            else:
                cam_tx = _clamp(bx + 65.0, -340.0, 940.0)
                cam_ty = side * 195.0
            cam_dist = _HYPOT(cam_tx - my_p[SLOT_CAM].x, cam_ty - my_p[SLOT_CAM].y)
            self._assign_offside_run(
                runner, ctx, SLOT_CAM, my_p[SLOT_CAM], cam_tx, cam_ty,
                margin=18.0, deadband=20.0,
                sprint=(bx > 720.0 and cam_dist > 140.0 and my_p[SLOT_CAM].stamina_ratio > 0.62),
                min_stam=0.58, behind_ball_x=bx, offside_line=offside_line, exempt=exempt,
            )

        # 6. Weak-Side Winger (holds isolated far touchline for switches; crashes back post on byline!)
        if weak_w != primary_slot:
            if bx > 740.0:
                ww_tx = pw - 90.0
                ww_ty = -side * 95.0  # Back-post tap-in!
                ww_sprint = my_p[weak_w].stamina_ratio > 0.42
            else:
                ww_tx = _clamp(bx + 190.0, -140.0, pw - 150.0)
                ww_ty = -side * (ph - 125.0)  # Wide isolated outlet
                ww_sprint = False
            self._assign_offside_run(
                runner, ctx, weak_w, my_p[weak_w], ww_tx, ww_ty,
                margin=16.0, deadband=18.0, sprint=ww_sprint,
                behind_ball_x=bx, offside_line=offside_line, exempt=exempt,
            )

        # 7. Center Forward ST (9) (near-post / penalty-spot movement to finish cutbacks!)
        if SLOT_ST != primary_slot:
            if bx > 720.0:
                st_tx = pw - 95.0
                st_ty = side * 38.0 if abs(b.y) > 210.0 else 0.0
                st_sprint = my_p[SLOT_ST].stamina_ratio > 0.40
            else:
                st_tx = _clamp(bx + 260.0, 40.0, pw - 130.0)
                st_ty = side * 35.0
                st_sprint = (bx > 350.0 and my_p[SLOT_ST].stamina_ratio > 0.58)
            self._assign_offside_run(
                runner, ctx, SLOT_ST, my_p[SLOT_ST], st_tx, st_ty,
                margin=14.0, deadband=16.0, sprint=st_sprint,
                behind_ball_x=bx, offside_line=offside_line, exempt=exempt,
            )

    def _assign_defensive_shape(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        ctx: MatchCtx,
        primary_slot: int,
        cover_slot: int,
        offside_line: float,
        side: float,
    ) -> None:
        """Compact 4-2-3-1 / 4-4-2 mid-low defensive block with attacking-third high-press lock."""
        b = state.ball
        my_p = state.my_players
        pw = cfg.pitch_half_width
        bx, by = b.x, b.y
        exempt = state.is_offside_exempt_restart

        if cover_slot > 0 and cover_slot != primary_slot:
            self._assign_jockey(runner, ctx, cover_slot, offset=95.0, clear_on_reach=True, sprint=True, min_stam=0.35)

        # Compact Back-4 line (Route-One guard: never let deepest opp striker slip behind CBs!)
        deepest_opp_x = 1200.0
        for o in state.opp_players:
            if o.x < deepest_opp_x:
                deepest_opp_x = o.x
        line_x = _clamp(bx - 245.0, -1065.0, -120.0)
        if deepest_opp_x < -120.0:
            safe_line_x = _clamp(deepest_opp_x - 55.0, -1085.0, -120.0)
            if safe_line_x < line_x:
                line_x = safe_line_x
        if bx < -650.0:
            line_x = _clamp(bx - 165.0, -1090.0, -820.0)
        shift_y = _clamp(by * 0.28, -140.0, 140.0)

        cb_half = 68.0 if bx < -550.0 else 82.0
        def_targets = (
            (SLOT_LB, line_x + 25.0, _clamp(shift_y - 235.0, -485.0, -120.0), 260.0),
            (SLOT_LCB, line_x, _clamp(shift_y - cb_half, -220.0, 40.0), 240.0),
            (SLOT_RCB, line_x, _clamp(shift_y + cb_half, -40.0, 220.0), 240.0),
            (SLOT_RB, line_x + 25.0, _clamp(shift_y + 235.0, 120.0, 485.0), 260.0),
        )
        for slot, tx, ty, s_dist in def_targets:
            if slot == primary_slot or slot == cover_slot:
                continue
            p = my_p[slot]
            # Only sprint if caught wrong-side of the ball in our half!
            need_rec = (p.x > bx + 55.0 and bx < -100.0)
            use_sdist = s_dist if need_rec else 0.0
            self._assign_hold(runner, ctx, slot, tx, ty, deadband=18.0, sprint_dist=use_sdist, min_stam=0.35)

        # Double-Pivot Screen (CDMs protect Zone 14 & cutback lanes in front of CBs)
        dm_x = _clamp(bx - 115.0, -1020.0, 60.0)
        if bx < -820.0:
            dm_x = -1020.0
        elif bx < -720.0:
            dm_x = -965.0
        dm_half = 55.0 if bx < -820.0 else (66.0 if bx < -550.0 else 85.0)
        dm_targets = (
            (SLOT_LCDM, dm_x, _clamp(shift_y - dm_half, -220.0, 60.0)),
            (SLOT_RCDM, dm_x, _clamp(shift_y + dm_half, -60.0, 220.0)),
        )
        for slot, tx, ty in dm_targets:
            if slot == primary_slot or slot == cover_slot:
                continue
            p = my_p[slot]
            # Keep CDMs anchored (>70% stamina): only sprint back if ball is deep in box & behind them
            s_dist = 300.0 if (bx < -550.0 and p.x > bx + 120.0) else 0.0
            self._assign_hold(runner, ctx, slot, tx, ty, deadband=20.0, sprint_dist=s_dist, min_stam=0.48)

        # Attacking-third High-Press Lock: keep front 4 in/around opp box when ball is at bx > 520!
        if bx > 520.0:
            ball_left = side < 0.0
            ball_w = SLOT_LW if ball_left else SLOT_RW
            weak_w = SLOT_RW if ball_left else SLOT_LW
            if ball_w != primary_slot and ball_w != cover_slot:
                self._assign_offside_run(
                    runner, ctx, ball_w, my_p[ball_w], _clamp(bx + 30.0, 520.0, pw - 120.0), side * 245.0,
                    margin=16.0, deadband=18.0, sprint=False, behind_ball_x=bx, offside_line=offside_line, exempt=exempt,
                )
            if weak_w != primary_slot and weak_w != cover_slot:
                self._assign_offside_run(
                    runner, ctx, weak_w, my_p[weak_w], _clamp(bx + 60.0, 560.0, pw - 100.0), -side * 125.0,
                    margin=16.0, deadband=18.0, sprint=False, behind_ball_x=bx, offside_line=offside_line, exempt=exempt,
                )
            if SLOT_CAM != primary_slot and SLOT_CAM != cover_slot:
                self._assign_offside_run(
                    runner, ctx, SLOT_CAM, my_p[SLOT_CAM], _clamp(bx - 65.0, 480.0, 995.0), side * 75.0,
                    margin=18.0, deadband=20.0, sprint=False, behind_ball_x=bx, offside_line=offside_line, exempt=exempt,
                )
            if SLOT_ST != primary_slot and SLOT_ST != cover_slot:
                self._assign_offside_run(
                    runner, ctx, SLOT_ST, my_p[SLOT_ST], _clamp(bx + 90.0, 620.0, pw - 100.0), side * 32.0,
                    margin=14.0, deadband=18.0, sprint=False, behind_ball_x=bx, offside_line=offside_line, exempt=exempt,
                )
            return

        # Wingers drop to double flanks & stay ready for transition switches
        wing_x = _clamp(bx - 60.0, -760.0, 320.0)
        for slot, base_y in ((SLOT_LW, -340.0), (SLOT_RW, 340.0)):
            if slot == primary_slot or slot == cover_slot:
                continue
            ty = _clamp(shift_y + base_y, -510.0, 510.0)
            self._assign_hold(runner, ctx, slot, wing_x, ty, deadband=22.0, sprint_dist=0.0)

        # CAM & ST stay compact centrally ready to break
        if SLOT_CAM != primary_slot and SLOT_CAM != cover_slot:
            self._assign_hold(
                runner, ctx, SLOT_CAM, _clamp(bx + 70.0, -580.0, 380.0), side * 120.0,
                deadband=22.0, sprint_dist=0.0,
            )
        if SLOT_ST != primary_slot and SLOT_ST != cover_slot:
            self._assign_hold(
                runner, ctx, SLOT_ST, _clamp(bx + 220.0, -280.0, 520.0), 0.0,
                deadband=22.0, sprint_dist=0.0,
            )

    # ------------------------------------------------------------------
    # Kickoffs & Set Pieces (All 5 Specialized Set-Piece Skills!)
    # ------------------------------------------------------------------

    def _handle_our_kickoff(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        ctx: MatchCtx,
    ) -> None:
        runner.set_skill(SLOT_GK, ctx.gk_skill)
        st = state.my_players[SLOT_ST]
        b = state.ball
        # ST taps kickoff cleanly back/wide to LCDM/RCDM to start wing-play buildup
        target = state.my_players[SLOT_LCDM]
        ax = target.x - b.x
        ay = target.y - b.y
        al = _HYPOT(ax, ay)
        ux, uy = (ax / al, ay / al) if al > 1e-6 else (-1.0, -0.3)
        if st.kick_cooldown == 0 and sdk.can_kick(st.x, st.y, b.x, b.y, kick_margin=cfg.kick_margin):
            bd = _HYPOT(b.x - st.x, b.y - st.y)
            dot = ((b.x - st.x) * ux + (b.y - st.y) * uy) / bd if bd > 1e-6 else 0.0
            if dot >= 0.80:
                runner.set_raw(SLOT_ST, sdk.make_input(sdk.INPUT_KICK, kick_tier=sdk.KICK_TIER_MEDIUM), 0)
            else:
                bits = sdk.steer_around_circle(
                    st.x, st.y, st.vx, st.vy,
                    b.x - ux * 25.0, b.y - uy * 25.0, b.x, b.y,
                    avoid_radius=26.0, sprint=False,
                )
                runner.set_raw(SLOT_ST, bits, 0)
        else:
            bits = sdk.steer_around_circle(
                st.x, st.y, st.vx, st.vy,
                b.x - ux * 25.0, b.y - uy * 25.0, b.x, b.y,
                avoid_radius=26.0, sprint=True,
            )
            runner.set_raw(SLOT_ST, bits, 0)

        for slot in range(1, 11):
            if slot == SLOT_ST:
                continue
            p = state.my_players[slot]
            self._assign_hold(runner, ctx, slot, min(p.x, -40.0), p.y, deadband=18.0, sprint_dist=0.0)

    def _handle_opp_kickoff(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        ctx: MatchCtx,
    ) -> None:
        if runner.active[SLOT_GK] is not ctx.gk_skill:
            runner.set_skill(SLOT_GK, ctx.gk_skill)
        for slot in range(1, 11):
            p = state.my_players[slot]
            self._assign_hold(runner, ctx, slot, min(p.x, -175.0), p.y, deadband=18.0, sprint_dist=0.0)

    def _pick_unobstructed_taker(
        self,
        state: sdk.CanonicalState,
        preferred: tuple[int, ...],
        sx: float,
        sy: float,
    ) -> int:
        opps = state.opp_players
        best_slot = preferred[0]
        best_score = 1e18
        for slot in range(1, 11):
            p = state.my_players[slot]
            d = _HYPOT(p.x - sx, p.y - sy)
            # Strong bonus for preferred wing/fullback role so CAM stays inside as receiver
            pref_bonus = -260.0 if slot in preferred else 0.0
            clr = sdk.lane_min_clearance(p.x, p.y, sx, sy, opps, radius=24.0, pad=40.0)
            block_pen = 600.0 if clr < 0.0 else 0.0
            sc = d + pref_bonus + block_pen
            if sc < best_score:
                best_score = sc
                best_slot = slot
        return best_slot

    def _handle_our_set_piece(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        ctx: MatchCtx,
        offside_line: float,
    ) -> None:
        kind = state.set_piece_kind
        sx = state.set_piece_spot_x
        sy = state.set_piece_spot_y
        pw = cfg.pitch_half_width
        ph = cfg.pitch_half_height
        opps = state.opp_players
        side = -1.0 if sy < 0.0 else 1.0

        # 1. GOAL KICK -> WingGoalKickSkill (slot 0 GK normalized % team_size!)
        if kind == sdk.SET_PIECE_GOAL_KICK:
            # Pick cleaner wide flank for distribution to LB/RB
            top_clr = sdk.lane_min_clearance(sx, sy, -460.0, -470.0, opps, radius=26.0, pad=50.0)
            bot_clr = sdk.lane_min_clearance(sx, sy, -460.0, 470.0, opps, radius=26.0, pad=50.0)
            target_y = -470.0 if top_clr >= bot_clr else 470.0
            gk_sk = ctx.goal_kick_skill
            gk_sk.target_x = -460.0
            gk_sk.target_y = target_y
            gk_sk.kick_tier = sdk.KICK_TIER_POWER
            if runner.active[SLOT_GK] is not gk_sk:
                runner.set_skill(SLOT_GK, gk_sk)

            # Outfielders form wide build-up outlets
            outlets = (
                (SLOT_LB, -680.0, -485.0),
                (SLOT_RB, -680.0, 485.0),
                (SLOT_LCB, -910.0, -185.0),
                (SLOT_RCB, -910.0, 185.0),
                (SLOT_LCDM, -510.0, -180.0),
                (SLOT_RCDM, -510.0, 180.0),
                (SLOT_CAM, -220.0, 0.0 if top_clr == bot_clr else (-180.0 if top_clr > bot_clr else 180.0)),
                (SLOT_LW, -140.0, -460.0),
                (SLOT_RW, -140.0, 460.0),
                (SLOT_ST, 60.0, 0.0),
            )
            for slot, tx, ty in outlets:
                self._assign_hold(runner, ctx, slot, tx, ty, deadband=18.0, sprint_dist=0.0)
            return

        # Keep GK in GoalkeeperArcSkill for Throw-In / Corner / Offside FK
        if runner.active[SLOT_GK] is not ctx.gk_skill:
            runner.set_skill(SLOT_GK, ctx.gk_skill)

        # Select / monitor taker with stall watchdog
        ctx.sp_ticks += 1
        if kind == sdk.SET_PIECE_CORNER_KICK:
            pref = (SLOT_LW, SLOT_LB) if sy < 0.0 else (SLOT_RW, SLOT_RB)
        elif kind == sdk.SET_PIECE_THROW_IN:
            if sx > 300.0:
                pref = (SLOT_LW, SLOT_LB) if sy < 0.0 else (SLOT_RW, SLOT_RB)
            else:
                pref = (SLOT_LB, SLOT_LW) if sy < 0.0 else (SLOT_RB, SLOT_RW)
        else:
            pref = (SLOT_LCDM, SLOT_RCDM, SLOT_LCB, SLOT_RCB)

        if ctx.sp_taker_slot < 1 or ctx.sp_taker_slot >= cfg.team_size:
            ctx.sp_taker_slot = self._pick_unobstructed_taker(state, pref, sx, sy)
            ctx.sp_best_dist = 1e9
            ctx.sp_stall_ticks = 0
        else:
            tp = state.my_players[ctx.sp_taker_slot]
            d = _HYPOT(tp.x - sx, tp.y - sy)
            if d < ctx.sp_best_dist - 2.0:
                ctx.sp_best_dist = d
                ctx.sp_stall_ticks = 0
            else:
                ctx.sp_stall_ticks += 1
                if ctx.sp_stall_ticks > 95:
                    # Switch to next unobstructed taker
                    alt = self._pick_unobstructed_taker(state, (SLOT_LW, SLOT_RW, SLOT_LB, SLOT_RB), sx, sy)
                    if alt != ctx.sp_taker_slot:
                        ctx.sp_taker_slot = alt
                        ctx.sp_best_dist = 1e9
                        ctx.sp_stall_ticks = 0

        taker = ctx.sp_taker_slot

        # 2. THROW-IN -> ThrowInSkill
        if kind == sdk.SET_PIECE_THROW_IN:
            if sx > 550.0:
                aim_x, aim_y = 1045.0, side * 55.0
                tier = sdk.KICK_TIER_POWER
            elif sx >= -350.0:
                aim_x, aim_y = _clamp(sx + 290.0, -200.0, pw - 150.0), side * 240.0
                tier = sdk.KICK_TIER_STANDARD
            else:
                # Defensive third: strictly forward & inward!
                aim_x, aim_y = sx + 310.0, side * 290.0
                tier = sdk.KICK_TIER_STANDARD

            sk = ctx.throw_in_skill
            sk.target_x = aim_x
            sk.target_y = aim_y
            sk.kick_tier = tier
            if runner.active[taker] is not sk:
                runner.set_skill(taker, sk)

            # Support positions (offside-exempt on throw-in!)
            self._assign_throw_in_support(state, cfg, runner, ctx, taker, sx, sy, side)
            return

        # 3. CORNER KICK -> CornerKickSkill
        if kind == sdk.SET_PIECE_CORNER_KICK:
            ck_sk = ctx.corner_kick_skill
            ck_sk.target_x = 1055.0
            ck_sk.target_y = -side * 42.0
            ck_sk.kick_tier = sdk.KICK_TIER_POWER
            ck_sk.curve = None  # auto in-swinging curve (±65)
            if runner.active[taker] is not ck_sk:
                runner.set_skill(taker, ck_sk)

            # Offside-exempt corner box targets + 4-man rest defense!
            targets = {
                SLOT_ST: (1085.0, side * 48.0),
                SLOT_CAM: (990.0, 0.0),
                SLOT_LW if sy > 0.0 else SLOT_RW: (1095.0, -side * 105.0),
                SLOT_LCB if sy < 0.0 else SLOT_RCB: (1035.0, -side * 30.0),
                SLOT_RCB if sy < 0.0 else SLOT_LCB: (560.0, -side * 80.0),
                SLOT_LB if sy > 0.0 else SLOT_RB: (540.0, -side * 220.0),
                SLOT_RB if sy > 0.0 else SLOT_LB: (820.0, side * 320.0),
                SLOT_LCDM: (690.0, -130.0),
                SLOT_RCDM: (690.0, 130.0),
                SLOT_LW if sy < 0.0 else SLOT_RW: (860.0, side * 260.0),
            }
            for slot, (tx, ty) in targets.items():
                if slot == taker:
                    continue
                s_dist = 260.0 if slot in (SLOT_ST, SLOT_CAM, SLOT_LW, SLOT_RW) else 0.0
                self._assign_hold(runner, ctx, slot, tx, ty, deadband=16.0, sprint_dist=s_dist, min_stam=0.45)
            return

        # 4. OFFSIDE FREE KICK -> SetPieceApproachSkill (NOT offside-exempt!)
        weak_w = SLOT_RW if sy < 0.0 else SLOT_LW
        ww = state.my_players[weak_w]
        fk_tx = _clamp(min(ww.x, offside_line - 20.0), sx + 220.0, pw - 160.0)
        fk_ty = -side * 420.0
        fk_sk = ctx.offside_fk_skill
        fk_sk.target_x = fk_tx
        fk_sk.target_y = fk_ty
        fk_sk.kick_tier = sdk.KICK_TIER_POWER
        if runner.active[taker] is not fk_sk:
            runner.set_skill(taker, fk_sk)

        for slot in range(1, 11):
            if slot == taker:
                continue
            p = state.my_players[slot]
            if slot in (SLOT_ST, SLOT_LW, SLOT_RW, SLOT_CAM):
                tx = _clamp(sx + 260.0, -200.0, offside_line - 24.0)
                ty = -390.0 if slot == SLOT_LW else (390.0 if slot == SLOT_RW else (0.0 if slot == SLOT_ST else side * 160.0))
                self._assign_offside_run(runner, ctx, slot, p, tx, ty, margin=22.0, offside_line=offside_line, exempt=False)
            else:
                self._assign_hold(runner, ctx, slot, _clamp(sx - 200.0, -900.0, 200.0), p.y, deadband=20.0, sprint_dist=0.0)

    def _assign_throw_in_support(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        ctx: MatchCtx,
        taker: int,
        sx: float,
        sy: float,
        side: float,
    ) -> None:
        pw = cfg.pitch_half_width
        if sx > 550.0:
            # Final-third throw-in: box crash (offside-exempt!)
            map_t = {
                SLOT_ST: (1065.0, side * 40.0),
                SLOT_CAM: (990.0, side * 145.0),
                SLOT_LW if sy > 0.0 else SLOT_RW: (1075.0, -side * 105.0),
                SLOT_LW if sy < 0.0 else SLOT_RW: (_clamp(sx + 160.0, 650.0, pw - 160.0), side * 340.0),
                SLOT_LCDM: (sx - 180.0, -120.0),
                SLOT_RCDM: (sx - 180.0, 120.0),
                SLOT_LCB: (320.0, -110.0),
                SLOT_RCB: (320.0, 110.0),
                SLOT_LB if sy > 0.0 else SLOT_RB: (360.0, -side * 220.0),
                SLOT_RB if sy > 0.0 else SLOT_LB: (sx - 140.0, side * 380.0),
            }
        else:
            # Build-up / midfield throw-in outlets
            map_t = {
                SLOT_LW if sy < 0.0 else SLOT_RW: (_clamp(sx + 290.0, -600.0, pw - 180.0), side * 300.0),
                SLOT_LW if sy > 0.0 else SLOT_RW: (_clamp(sx + 220.0, -400.0, pw - 180.0), -side * 440.0),
                SLOT_CAM: (_clamp(sx + 240.0, -500.0, 880.0), side * 190.0),
                SLOT_ST: (_clamp(sx + 380.0, -250.0, 960.0), 0.0),
                SLOT_LCDM: (_clamp(sx - 120.0, -820.0, 380.0), side * 160.0 if side < 0 else -110.0),
                SLOT_RCDM: (_clamp(sx - 120.0, -820.0, 380.0), side * 160.0 if side > 0 else 110.0),
                SLOT_LCB: (_clamp(sx - 340.0, -960.0, 60.0), -115.0),
                SLOT_RCB: (_clamp(sx - 340.0, -960.0, 60.0), 115.0),
                SLOT_LB if sy > 0.0 else SLOT_RB: (_clamp(sx - 310.0, -940.0, 100.0), -side * 240.0),
                SLOT_RB if sy > 0.0 else SLOT_LB: (_clamp(sx + 160.0, -760.0, pw - 220.0), side * 470.0),
            }
        for slot, (tx, ty) in map_t.items():
            if slot == taker:
                continue
            self._assign_hold(runner, ctx, slot, tx, ty, deadband=18.0, sprint_dist=0.0)

    def _handle_opp_set_piece(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        ctx: MatchCtx,
    ) -> None:
        """Opponent Set Piece: GK on GoalkeeperArcSkill + all outfielders on BarrierHoldSkill."""
        if runner.active[SLOT_GK] is not ctx.gk_skill:
            runner.set_skill(SLOT_GK, ctx.gk_skill)

        sx = state.set_piece_spot_x
        sy = state.set_piece_spot_y
        pw = cfg.pitch_half_width
        side = -1.0 if sy < 0.0 else 1.0

        # Opponent corner or deep threat -> compact box marks strictly inside pitch interior
        if sx < -850.0:
            marks = (
                (SLOT_LB, -1045.0, -185.0),
                (SLOT_LCB, -1085.0, -72.0),
                (SLOT_RCB, -1085.0, 72.0),
                (SLOT_RB, -1045.0, 185.0),
                (SLOT_LCDM, -995.0, -75.0),
                (SLOT_RCDM, -995.0, 75.0),
                (SLOT_CAM, -820.0, side * 120.0),
                (SLOT_LW, -760.0, -280.0),
                (SLOT_ST, -520.0, 0.0),
                (SLOT_RW, -760.0, 280.0),
            )
            ph = cfg.pitch_half_height
            for slot, tx, ty in marks:
                p = state.my_players[slot]
                # Guard: if barrier pushed a defender outside pitch apron, route back inside first!
                if p.x < -pw + 15.0 or abs(p.y) > ph - 15.0:
                    self._assign_barrier_hold(runner, ctx, slot, -1010.0, 0.0)
                else:
                    self._assign_barrier_hold(runner, ctx, slot, tx, ty)
            return
        else:
            line_x = _clamp(sx - 260.0, -1060.0, 120.0)
            shift_y = _clamp(sy * 0.30, -150.0, 150.0)
            marks = (
                (SLOT_LB, line_x + 20.0, _clamp(shift_y - 245.0, -490.0, -120.0)),
                (SLOT_LCB, line_x, _clamp(shift_y - 85.0, -230.0, 40.0)),
                (SLOT_RCB, line_x, _clamp(shift_y + 85.0, -40.0, 230.0)),
                (SLOT_RB, line_x + 20.0, _clamp(shift_y + 245.0, 120.0, 490.0)),
                (SLOT_LCDM, _clamp(line_x + 140.0, -940.0, 260.0), _clamp(shift_y - 90.0, -240.0, 60.0)),
                (SLOT_RCDM, _clamp(line_x + 140.0, -940.0, 260.0), _clamp(shift_y + 90.0, -60.0, 240.0)),
                (SLOT_CAM, _clamp(line_x + 260.0, -750.0, 420.0), side * 120.0),
                (SLOT_LW, _clamp(line_x + 220.0, -760.0, 400.0), -340.0),
                (SLOT_ST, _clamp(line_x + 390.0, -450.0, min(pw - 350.0, 620.0)), 0.0),
                (SLOT_RW, _clamp(line_x + 220.0, -760.0, 400.0), 340.0),
            )

        for slot, tx, ty in marks:
            self._assign_barrier_hold(runner, ctx, slot, tx, ty)


if __name__ == "__main__":
    sdk.validate_roster(ROSTER, team_size=11)
    sdk.run_team_agent(WingPlayAgent())
