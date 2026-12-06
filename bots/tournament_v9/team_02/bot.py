#!/usr/bin/env python3
"""Blaugrana Rondo FC (team_02) — Tournament v9 11v11 Tiki-Taka (False 9) Bot.

Built on `sdk/haxball_sdk.py` (`v1.0.0`) and `sdk/haxball_skills.py` (`TeamAgent`,
`TeamSkillRunner`, `run_team_agent`) with full integration of all 7 outdoor 11v11
skills (`ThrowInSkill`, `CornerKickSkill`, `GoalKickSkill`, `BarrierHoldSkill`,
`OffsideSafeRunSkill`, `ShotLineJockeySkill`, `GoalkeeperArcSkill`) plus
`BallPredictor.predict_outdoor_shot` and `batch_time_to_intercept_traj`.

Tactical Identity — 4-3-3 False 9 Tiki-Taka (Positional Possession):
  1. Cruising Positional Play & Triangle Geometry:
     - Slot 9 (False 9) drops into the central midfield pocket to create a 4v3
       diamond overload with CDM (6) and interiors LCM/RCM (5, 7).
     - Weak-side fullback (LB 1 / RB 4) tucks inward as an inverted pivot
       while the ball-side fullback offers a touchline triangle outlet.
     - Wingers (LW 8, RW 10) stretch horizontal width and make blindside
       diagonal runs behind opposing fullbacks via `OffsideSafeRunSkill`.
  2. No-Sub 9-Minute (`32,400`-tick) Stamina Economy:
     - Ball carriers dribble at Cruising Speed (`sprint=False`); off-ball
       players make 5-yard micro-adjustments with `deadband=20.0` active rest.
     - Immediate counter-press uses only the 2-3 nearest players on turnover;
       all remaining outfielders hold compact `4-1-4-1` lanes to regenerate.
  3. Curve-Aware Finishing & 11th-Outfielder Goalkeeper:
     - `predict_outdoor_shot` evaluates `(0, ±65, ±85, ±100)` Magnus curlers
       with realistic GK intercept reachability; GK (`slot 0`) uses
       `GoalkeeperArcSkill` + `GoalKickSkill` and steps up as an 11th
       outfielder in possession to break the opponent's first press line.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

_SDK_DIR = str(Path(__file__).resolve().parents[3] / "sdk")
if _SDK_DIR not in sys.path:
    sys.path.insert(0, _SDK_DIR)

import haxball_sdk as sdk  # noqa: E402

TEAM_NAME = "Blaugrana Rondo FC"

# Position-by-position 6-stat zero-sum ROSTER strictly faithful to Tiki-Taka priorities:
#   0 GK:          finesse > cruise > regen > sprint (+ kick/stamina balance)
#   1 LB, 4 RB:    finesse > cruise > regen > sprint
#   2 LCB, 3 RCB:  finesse > cruise > sprint > regen
#   6 CDM:         finesse > cruise > regen > sprint
#   5 LCM, 7 RCM:  finesse > cruise > regen > sprint
#   8 LW, 10 RW:   finesse > sprint > cruise > regen
#   9 CF (False9): finesse > cruise > regen > sprint
ROSTER: list[dict[str, float]] = [
    {"cruise": 0.32, "sprint": 0.28, "kick": -0.25, "stamina": -1.00, "regen": 0.31, "finesse": 0.34},  # 0 GK
    {"cruise": 0.30, "sprint": 0.10, "kick": 0.05, "stamina": -1.00, "regen": 0.20, "finesse": 0.35},   # 1 LB
    {"cruise": 0.30, "sprint": 0.25, "kick": 0.30, "stamina": -0.90, "regen": -0.30, "finesse": 0.35},  # 2 LCB
    {"cruise": 0.30, "sprint": 0.25, "kick": 0.30, "stamina": -0.90, "regen": -0.30, "finesse": 0.35},  # 3 RCB
    {"cruise": 0.30, "sprint": 0.10, "kick": 0.05, "stamina": -1.00, "regen": 0.20, "finesse": 0.35},   # 4 RB
    {"cruise": 0.30, "sprint": 0.10, "kick": 0.00, "stamina": -1.00, "regen": 0.20, "finesse": 0.40},   # 5 LCM
    {"cruise": 0.32, "sprint": 0.05, "kick": 0.05, "stamina": -1.00, "regen": 0.20, "finesse": 0.38},   # 6 CDM
    {"cruise": 0.30, "sprint": 0.10, "kick": 0.00, "stamina": -1.00, "regen": 0.20, "finesse": 0.40},   # 7 RCM
    {"cruise": 0.35, "sprint": 0.45, "kick": 0.25, "stamina": -1.00, "regen": -0.55, "finesse": 0.50},  # 8 LW
    {"cruise": 0.18, "sprint": -0.12, "kick": 0.65, "stamina": -1.00, "regen": -0.06, "finesse": 0.35},  # 9 CF (False 9)
    {"cruise": 0.35, "sprint": 0.45, "kick": 0.25, "stamina": -1.00, "regen": -0.55, "finesse": 0.50},  # 10 RW
]

_CURVE_CANDS = (0, -70, 70, -95, 95)
_PASS_CURVE_CANDS = (0, -65, 65)
_HYPOT = math.hypot
_SQRT = math.sqrt


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


class TikiTakaKickSkill(sdk.KickTowardSkill):
    """KickTowardSkill that orbits safely at 30u when unaligned, then steps into 24u kick range."""

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, sdk.SkillStatus]:
        p = state.my_players[slot]
        b = state.ball
        aim_x = self.target_x - b.x
        aim_y = self.target_y - b.y
        aim_d = _HYPOT(aim_x, aim_y)
        ux, uy = (aim_x / aim_d, aim_y / aim_d) if aim_d > 1e-6 else (1.0, 0.0)
        use_sprint = self.sprint and p.stamina_ratio >= self.min_sprint_stamina_ratio

        dx = b.x - p.x
        dy = b.y - p.y
        bd = _HYPOT(dx, dy)
        dot = (dx * ux + dy * uy) / bd if bd > 1e-6 else 0.0

        if sdk.can_kick(
            p.x, p.y, b.x, b.y,
            kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown,
        ):
            if dot >= self.align_dot:
                bits = sdk.make_input(sdk.INPUT_KICK, kick_tier=self.kick_tier)
                return bits, self.curve, sdk.SkillStatus.DONE

        # Once roughly behind the ball, step straight inside 29u kick range!
        if dot >= self.align_dot - 0.14 and bd < 52.0:
            tx = b.x + b.vx * 1.5 - ux * 23.5
            ty = b.y + b.vy * 1.5 - uy * 23.5
            bits = sdk.steer_to_point(
                p.x, p.y, p.vx, p.vy, tx, ty,
                tvx=b.vx * 0.75, tvy=b.vy * 0.75, sprint=use_sprint,
            )
        else:
            stage_x = b.x + b.vx * 1.5 - ux * 30.0
            stage_y = b.y + b.vy * 1.5 - uy * 30.0
            bits = sdk.steer_around_circle(
                p.x, p.y, p.vx, p.vy, stage_x, stage_y, b.x, b.y,
                avoid_radius=27.0, margin=8.0, sprint=use_sprint,
            )
        done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
        return bits, 0, (sdk.SkillStatus.DONE if done else sdk.SkillStatus.RUNNING)


class TikiTakaGoalkeeperSkill(sdk.GoalkeeperArcSkill):
    """Enhances `GoalkeeperArcSkill` with sprint lateral shifts and far-post cross discipline."""

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, sdk.SkillStatus]:
        bits, crv, status = super().step(state, cfg, slot, pred)
        p = state.my_players[slot]
        b = state.ball
        # Prevent GK from over-committing onto the near post when ball is wide inside our third
        if b.x < -750.0 and abs(b.y) > 160.0 and (bits & sdk.INPUT_KICK) == 0 and b.vx >= -1.2:
            gh = cfg.goal_half_height
            cap_y = _clamp(b.y * 0.42, -(gh - 36.0), gh - 36.0)
            if abs(p.y) > abs(cap_y) + 8.0 and (p.y * b.y) > 0.0:
                tx = -cfg.pitch_half_width + 26.0
                bits = sdk.steer_to_point(
                    p.x, p.y, p.vx, p.vy, tx, cap_y, deadband=4.0,
                    sprint=(p.stamina_ratio > 0.20 and abs(p.y - cap_y) > 22.0),
                )
        if b.x < -720.0 and bits != sdk.INPUT_NONE and (bits & sdk.INPUT_KICK) == 0:
            if p.stamina_ratio > 0.16 and (abs(b.vy) > 2.0 or abs(p.y - _clamp(b.y * 0.42, -cfg.goal_half_height + 24.0, cfg.goal_half_height - 24.0)) > 28.0):
                bits |= sdk.INPUT_SPRINT
        return bits, crv, status


class TikiTakaGoalKickSkill(sdk.GoalKickSkill):
    """Normalizes engine Blue-team `set_piece_kicker_slot` (`team_size`) to local slot `0`."""

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, sdk.SkillStatus]:
        orig_ks = state.set_piece_kicker_slot
        if orig_ks is not None and orig_ks >= cfg.team_size:
            state.set_piece_kicker_slot = orig_ks % cfg.team_size
        try:
            return super().step(state, cfg, slot, pred)
        finally:
            state.set_piece_kicker_slot = orig_ks


class TikiTakaThrowInSkill(sdk.ThrowInSkill):
    """Detours inside the pitch past `165u` barrier packs to the open apron side before `ThrowInSkill`."""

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
        pw, ph = cfg.pitch_half_width, cfg.pitch_half_height
        side = 1.0 if sy >= 0.0 else -1.0
        opps = state.opp_players
        ux, uy = self._inward_aim(sx, sy, cfg)
        dist_b = _HYPOT(p.x - sx, p.y - sy)

        # If already on the outer apron and close to the ball, align cleanly & kick without Stage-1 trap!
        if (p.y * side) >= (ph + 4.0) and dist_b < 75.0:
            dx = sx - p.x
            dy = sy - p.y
            bd = _HYPOT(dx, dy)
            dot = (dx * ux + dy * uy) / bd if bd > 1e-6 else 0.0
            if sdk.can_kick(p.x, p.y, sx, sy, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown):
                kux, kuy = (dx / bd, dy / bd) if bd > 1e-6 else (ux, uy)
                inward_ok = (-kuy * side) >= 0.35
                endline_ok = (sx >= -pw + 120.0 or kux >= 0.15) and (sx <= pw - 120.0 or kux <= -0.15)
                if inward_ok and endline_ok and dot >= self.align_dot:
                    return sdk.make_input(sdk.INPUT_KICK, kick_tier=self.kick_tier), self.curve, sdk.SkillStatus.DONE

            # Step straight onto deep apron first if barely outside sideline and unaligned
            if (p.y * side) < (ph + 16.0) and dot < self.align_dot - 0.10:
                out_x = p.x + (18.0 if p.x >= sx else -18.0)
                bits = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, out_x, sy + side * 40.0, sprint=False)
                done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
                return bits, 0, (sdk.SkillStatus.DONE if done else sdk.SkillStatus.RUNNING)

            if dot >= self.align_dot - 0.10 and bd < 44.0:
                tx = sx - ux * 24.0
                ty = sy - uy * 24.0
                if (ty * side) < (ph + 8.0):
                    ty = sy + side * 12.0
                bits = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, sprint=False)
            else:
                tx = sx - ux * 32.0
                ty = sy - uy * 32.0
                if (ty * side) < (ph + 16.0):
                    ty = sy + side * 20.0
                bits = sdk.steer_around_circle(
                    p.x, p.y, p.vx, p.vy, tx, ty, sx, sy,
                    avoid_radius=27.5, margin=8.0, sprint=False,
                )
            done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
            return bits, 0, (sdk.SkillStatus.DONE if done else sdk.SkillStatus.RUNNING)

        # Choose the unblocked side (-1 = left of ball, +1 = right of ball) along the apron
        open_dir = _open_throw_side(sx, sy, cfg, opps)
        entry_x = _clamp(sx + open_dir * 68.0, -pw - 40.0, pw + 40.0)
        entry_y = sy + side * 38.0

        clr_ball = sdk.lane_min_clearance(p.x, p.y, sx, sy, opps, radius=28.0, pad=26.0)
        if clr_ball >= 6.0 and ((p.y * side) >= (ph + 8.0) or dist_b < 140.0):
            return super().step(state, cfg, slot, pred)

        # If path to open entry pocket is blocked (e.g. opponent wall on apron or inside pitch),
        # route safely inside the pitch at |y| = ph - 205 (clear of 165u barrier) until aligned with entry_x!
        clr_entry = sdk.lane_min_clearance(p.x, p.y, entry_x, entry_y, opps, radius=30.0, pad=28.0)
        if clr_entry < 4.0:
            lane_y = sy - side * 205.0
            if (p.y * side) > (ph - 120.0) and abs(p.x - entry_x) > 85.0:
                tx, ty = p.x, lane_y
            else:
                tx, ty = entry_x, lane_y
            bits = sdk.steer_around_circle(
                p.x, p.y, p.vx, p.vy, tx, ty, sx, sy,
                avoid_radius=cfg.set_piece_barrier_radius + 25.0,
                margin=16.0, sprint=(p.stamina_ratio > 0.30),
            )
            done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
            return bits, 0, (sdk.SkillStatus.DONE if done else sdk.SkillStatus.RUNNING)

        # Path to open apron entry is clear -> move into entry pocket, then ThrowInSkill takes over
        if (p.y * side) < (ph + 12.0):
            bits = sdk.steer_around_circle(
                p.x, p.y, p.vx, p.vy, entry_x, entry_y, sx, sy,
                avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 18.0,
                margin=14.0, sprint=(p.stamina_ratio > 0.30 and dist_b > 95.0),
            )
            done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
            return bits, 0, (sdk.SkillStatus.DONE if done else sdk.SkillStatus.RUNNING)

        return super().step(state, cfg, slot, pred)


def _open_throw_side(
    sx: float,
    sy: float,
    cfg: sdk.InitConfig,
    opps: list[sdk.PlayerView],
) -> float:
    """Return `-1.0` or `+1.0` indicating which side of `(sx, sy)` on the apron is unblocked."""
    pw = cfg.pitch_half_width
    side = 1.0 if sy >= 0.0 else -1.0
    best_dir = -1.0 if sx > 0.0 else 1.0
    best_clear = -1e9
    for d in (-1.0, 1.0):
        px = sx + d * 72.0
        if abs(px) > pw + 45.0:
            continue
        py = sy + side * 38.0
        min_d = 1e9
        for o in opps:
            od = _HYPOT(o.x - px, o.y - py)
            if od < min_d:
                min_d = od
        # Slightly prefer moving from behind/attacking direction when equally clear
        bias = 15.0 if d == (-1.0 if sx > -pw + 150.0 else 1.0) else 0.0
        if min_d + bias > best_clear:
            best_clear = min_d + bias
            best_dir = d
    return best_dir


class _MatchContext:
    """Pre-allocated per-match skill pool and tactical state (zero per-tick allocs)."""

    __slots__ = (
        "team_size",
        "primary_slot",
        "primary_hold_until",
        "sp_kind",
        "sp_spot_x",
        "sp_spot_y",
        "sp_taker_slot",
        "sp_stall_ticks",
        "sp_total_ticks",
        "sp_last_dist",
        "sp_banned_mask",
        "gk_arc",
        "gk_goal_kick",
        "holds",
        "offside_runs",
        "barriers",
        "jockeys",
        "intercepts",
        "kicks",
        "throw_in",
        "corner_kick",
        "free_kick",
        "skip_flagged",
    )

    def __init__(self, team_size: int) -> None:
        self.team_size = team_size
        self.primary_slot = 9 if team_size > 9 else 1
        self.primary_hold_until = -1
        self.sp_kind = sdk.SET_PIECE_NONE
        self.sp_spot_x = 0.0
        self.sp_spot_y = 0.0
        self.sp_taker_slot = -1
        self.sp_stall_ticks = 0
        self.sp_total_ticks = 0
        self.sp_last_dist = 1e9
        self.sp_banned_mask = 0

        self.gk_arc = TikiTakaGoalkeeperSkill(min_depth=22.0, max_depth=54.0, clear_on_reach=True)
        self.gk_goal_kick = TikiTakaGoalKickSkill(-450.0, 400.0, kick_tier=sdk.KICK_TIER_MEDIUM, wait_ticks=6, align_dot=0.84)

        self.holds = [sdk.HoldPositionSkill(0.0, 0.0, deadband=20.0) for _ in range(team_size)]
        self.offside_runs = [sdk.OffsideSafeRunSkill(0.0, 0.0, margin=14.0, arrive_radius=12.0) for _ in range(team_size)]
        self.barriers = [sdk.BarrierHoldSkill(0.0, 0.0, clearance=185.0, deadband=18.0) for _ in range(team_size)]
        self.jockeys = [sdk.ShotLineJockeySkill(offset=42.0, clear_on_reach=False) for _ in range(team_size)]
        self.intercepts = [sdk.InterceptBallSkill(sprint=False, kick_on_reach=False) for _ in range(team_size)]
        self.kicks = [TikiTakaKickSkill(0.0, 0.0, kick_tier=sdk.KICK_TIER_MEDIUM, align_dot=0.80, sprint=False) for _ in range(team_size)]

        self.throw_in = TikiTakaThrowInSkill(0.0, 0.0, kick_tier=sdk.KICK_TIER_MEDIUM, align_dot=0.82)
        self.corner_kick = sdk.CornerKickSkill(1065.0, 0.0, kick_tier=sdk.KICK_TIER_POWER, curve=None, align_dot=0.84)
        self.free_kick = sdk.SetPieceApproachSkill(0.0, 0.0, kick_tier=sdk.KICK_TIER_MEDIUM, align_dot=0.84)
        self.skip_flagged: list[int] = [0]

    def reset_set_piece(self) -> None:
        self.sp_kind = sdk.SET_PIECE_NONE
        self.sp_taker_slot = -1
        self.sp_stall_ticks = 0
        self.sp_total_ticks = 0
        self.sp_last_dist = 1e9
        self.sp_banned_mask = 0


def _assign_persistent(runner: sdk.TeamSkillRunner, slot: int, skill: sdk.PlayerSkill) -> None:
    """Attach `skill` only if not already active on `slot` (keeps internal state alive)."""
    if runner.active[slot] is not skill:
        runner.set_skill(slot, skill, reset=True)
    else:
        runner.overrides[slot] = None


def _find_opp_gk(opps: list[sdk.PlayerView]) -> sdk.PlayerView | None:
    best: sdk.PlayerView | None = None
    best_x = -1e9
    for o in opps:
        if o.x > best_x:
            best_x = o.x
            best = o
    return best


def _would_hit_own_goal(p: sdk.PlayerView, bx: float, by: float, cfg: sdk.InitConfig) -> bool:
    kdx = bx - p.x
    if kdx >= -0.1:
        return False
    kdy = by - p.y
    proj_y = by + (kdy / kdx) * (-cfg.pitch_half_width - bx)
    return abs(proj_y) < (cfg.goal_half_height + 75.0)


def _eval_tiki_taka_shot(
    p: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    pred: sdk.BallPredictor,
    opp_gk: sdk.PlayerView | None,
    tier: int,
) -> tuple[bool, int, float, float]:
    """Evaluate curved & straight outdoor shots with `BallPredictor.predict_outdoor_shot`."""
    bx, by = state.ball.x, state.ball.y
    bvx, bvy, b_omega = state.ball.vx, state.ball.vy, state.ball.omega
    pw = cfg.pitch_half_width
    gh = cfg.goal_half_height
    mouth = gh - sdk.BALL_RADIUS - 3.0
    opps = state.opp_players
    gk_slot = opp_gk.slot if opp_gk is not None else -1
    gk_x = opp_gk.x if opp_gk is not None else pw - 30.0
    gk_y = opp_gk.y if opp_gk is not None else 0.0
    gk_acc = opp_gk.effective_accel(sprinting=True) if opp_gk is not None else 0.16

    best_found = False
    best_curve = 0
    best_cy = 0.0
    best_score = -1e9

    for curve in _CURVE_CANDS:
        nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
            p.x, p.y, bx, by, bvx, bvy, b_omega,
            tier=tier,
            curve=curve,
            stamina=p.stamina,
            attrs=p.attributes,
            stamina_enabled=cfg.stamina_enabled,
            variable_kick_enabled=cfg.variable_kick_enabled,
            curve_shots_enabled=cfg.curve_shots_enabled,
            player_stats_enabled=cfg.player_stats_enabled,
            kick_power_mults=cfg.kick_power_mults,
            kick_spin_carryover=cfg.kick_spin_carryover,
            max_curve_stamina_cost=cfg.max_curve_stamina_cost,
        )
        if nvx <= 2.2:
            continue

        hit, _, cross_y, end_t, min_clr = pred.predict_outdoor_shot(
            bx, by, nvx, nvy, nomega,
            obstacles=opps,
            stride=4,
            max_ticks=64,
            target_x=pw,
            obstacle_radius=19.0,
            exclude_slot=gk_slot if gk_slot >= 0 else None,
        )
        if not hit or abs(cross_y) > mouth or min_clr < 1.2:
            continue

        gk_sep = abs(cross_y - gk_y)
        if opp_gk is not None and gk_x > pw - 85.0 and gk_sep < 22.0:
            gk_t = sdk.time_to_intercept(
                opp_gk.x, opp_gk.y, opp_gk.vx, opp_gk.vy,
                pw - 24.0, cross_y,
                accel=gk_acc, radius=24.0, max_ticks=min(48, end_t + 2),
            )
            if gk_t is not None and gk_t + 3 <= end_t:
                continue

        post_margin = mouth - abs(cross_y)
        sc = gk_sep * 1.60 + min(post_margin, 32.0) * 0.65 - end_t * 1.65 - abs(curve) * 0.05
        if gk_x < pw - 80.0:
            sc += 40.0
        if sc > best_score:
            best_score = sc
            best_found = True
            best_curve = curve
            best_cy = cross_y

    return best_found, best_curve, best_cy, best_score


def _choose_tiki_taka_pass(
    kicker: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    offside_line: float,
    exempt_offside: bool,
    *,
    allow_backward: bool = True,
    min_gain_x: float = -240.0,
    min_dist: float = 95.0,
    max_dist: float = 620.0,
    allow_gk_recycle: bool = False,
) -> tuple[float, float, int, int, float]:
    """Select best Tiki-Taka triangle / third-man / blindside pass `(tx, ty, tier, curve, score)`."""
    bx = state.ball.x
    by = state.ball.y
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    opps = state.opp_players

    onside_limit = (bx - 1.0) if (bx - 1.0) > (offside_line - 10.0) else (offside_line - 10.0)

    best_score = -1e9
    best_tx = bx + 180.0
    best_ty = by * 0.5
    best_tier = sdk.KICK_TIER_MEDIUM
    best_curve = 0

    for tm in state.my_players:
        if tm.slot == kicker.slot:
            continue
        if tm.slot == 0 and not allow_gk_recycle:
            continue
        if tm.slot == 0 and bx < -450.0:
            continue
        if not exempt_offside and tm.x > onside_limit:
            continue
        gain_x = tm.x - bx
        is_switch = abs(tm.y - by) > 220.0
        if gain_x < min_gain_x and not (is_switch and gain_x >= -110.0):
            continue
        if not allow_backward and gain_x < -20.0 and not (is_switch and gain_x >= -90.0):
            continue

        lead_mult = 3.5 if tm.x > 650.0 else 6.0
        tx = _clamp(tm.x + tm.vx * lead_mult + (8.0 if (0 < tm.slot and tm.x < 650.0) else 0.0), -pw + 75.0, pw - 95.0)
        ty = _clamp(tm.y + tm.vy * lead_mult, -ph + 75.0, ph - 75.0)
        if abs(ty) > 240.0 and tx > pw - 145.0:
            tx = pw - 145.0
        if not exempt_offside and tx > onside_limit:
            tx = onside_limit

        dist = _HYPOT(tx - bx, ty - by)
        if dist < min_dist or dist > max_dist:
            continue

        min_opp_d2 = 1e9
        bypasses = 0
        for o in opps:
            ox = o.x - tx
            oy = o.y - ty
            d2 = ox * ox + oy * oy
            if d2 < min_opp_d2:
                min_opp_d2 = d2
            if bx < o.x < tx - 15.0:
                bypasses += 1
        min_opp_d = _SQRT(min_opp_d2)

        # Role-specific Tiki-Taka bonuses
        switch_bonus = 95.0 if (is_switch and min_opp_d > 145.0 and gain_x >= -90.0) else 0.0
        false9_pocket = 80.0 if (tm.slot == 9 and 80.0 < tx < 960.0 and abs(ty) < 220.0 and min_opp_d > 95.0) else 0.0
        blindside_run = (
            100.0
            if (tm.slot in (8, 10) and abs(by) < 260.0 and gain_x > 95.0 and tx > 440.0 and min_opp_d > 105.0)
            else 0.0
        )
        zone14_box = 130.0 if (tx > 740.0 and abs(ty) < 245.0 and min_opp_d > 75.0) else 0.0
        short_triangle = 45.0 if (120.0 <= dist <= 420.0 and min_opp_d > 90.0) else 0.0
        safe_recycle = 30.0 if (gain_x < 0.0 and min_opp_d > 165.0 and tx > -800.0) else (-35.0 if gain_x < -60.0 else 0.0)
        line_break = min(bypasses, 4) * 32.0 if gain_x > 50.0 else 0.0

        pre_sc = (
            gain_x * 0.65
            + min(min_opp_d, 220.0) * 0.88
            + switch_bonus
            + false9_pocket
            + blindside_run
            + zone14_box
            + short_triangle
            + safe_recycle
            + line_break
            + 130.0
        )
        if pre_sc <= best_score:
            continue

        clr = sdk.lane_min_clearance(bx, by, tx, ty, opps, radius=22.0, pad=36.0)
        chosen_curve = 0
        if clr < 3.0:
            # High-finesse Tiki-Taka bend pass around an intermediate presser
            if cfg.curve_shots_enabled and dist < 520.0 and kicker.slot != 0:
                # Check which side of the chord the blocking opponent sits on
                abx = tx - bx
                aby = ty - by
                ab_l = _HYPOT(abx, aby)
                if ab_l > 1e-4:
                    nx = -aby / ab_l
                    ny = abx / ab_l
                    # Try slight lateral mid-point offset to test if bending around helps
                    side_sum = 0.0
                    for o in opps:
                        if min(bx, tx) - 25.0 <= o.x <= max(bx, tx) + 25.0:
                            d_line = (o.x - bx) * nx + (o.y - by) * ny
                            if abs(d_line) < 42.0:
                                side_sum += (1.0 if d_line >= 0.0 else -1.0)
                    # Bend away from blocker side
                    bend_dir = -1 if side_sum >= 0.0 else 1
                    mid_x = (bx + tx) * 0.5 + nx * (bend_dir * 42.0)
                    mid_y = (by + ty) * 0.5 + ny * (bend_dir * 42.0)
                    if abs(mid_y) < ph - 45.0:
                        c1 = sdk.lane_min_clearance(bx, by, mid_x, mid_y, opps, radius=19.0, pad=28.0)
                        c2 = sdk.lane_min_clearance(mid_x, mid_y, tx, ty, opps, radius=19.0, pad=28.0)
                        if min(c1, c2) > 6.0:
                            clr = min(c1, c2)
                            chosen_curve = 65 * bend_dir
            if clr < 3.0:
                continue

        sc = (
            gain_x * 0.65
            + min(clr, 90.0) * 1.35
            + min(min_opp_d, 220.0) * 0.88
            + switch_bonus
            + false9_pocket
            + blindside_run
            + zone14_box
            + short_triangle
            + safe_recycle
            + line_break
            - abs(ty) * 0.025
        )
        if dist > 560.0:
            sc -= (dist - 560.0) * 0.14
        if tm.slot == 0:
            sc -= 50.0

        if sc > best_score:
            best_score = sc
            best_tx = tx
            best_ty = ty
            best_curve = chosen_curve
            if dist < 210.0 or (bx > 720.0 and dist < 280.0):
                best_tier = sdk.KICK_TIER_SOFT
            elif dist < 440.0 or bx > 680.0:
                best_tier = sdk.KICK_TIER_MEDIUM
            else:
                best_tier = sdk.KICK_TIER_STANDARD

    return best_tx, best_ty, best_tier, best_curve, best_score


def _pick_unblocked_taker(
    state: sdk.CanonicalState,
    sx: float,
    sy: float,
    cfg: sdk.InitConfig,
    banned_mask: int,
    prefer_slots: tuple[int, ...] = (),
) -> int:
    """Pick closest outfielder not obstructed by a 165u opponent barrier wall."""
    best_slot = -1
    best_cost = 1e12
    opps = state.opp_players
    if state.set_piece_kind == sdk.SET_PIECE_THROW_IN:
        open_dir = _open_throw_side(sx, sy, cfg, opps)
        side = 1.0 if sy >= 0.0 else -1.0
        tx = _clamp(sx + open_dir * 68.0, -cfg.pitch_half_width - 40.0, cfg.pitch_half_width + 40.0)
        ty = sy + side * 38.0
    else:
        tx, ty = sx, sy

    for p in state.my_players:
        if p.slot == 0:
            continue
        if banned_mask & (1 << p.slot):
            continue
        d = _HYPOT(p.x - tx, p.y - ty)
        clr = sdk.lane_min_clearance(p.x, p.y, tx, ty, opps, radius=30.0, pad=34.0)
        penalty = 550.0 if clr < 4.0 else 0.0
        pref = -60.0 if p.slot in prefer_slots else 0.0
        cost = d + penalty + pref
        if cost < best_cost:
            best_cost = cost
            best_slot = p.slot
    if best_slot < 0:
        for p in state.my_players:
            if p.slot > 0:
                d = _HYPOT(p.x - tx, p.y - ty)
                if d < best_cost:
                    best_cost = d
                    best_slot = p.slot
    return best_slot if best_slot > 0 else 1


def _tiki_taka_anchor(
    slot: int,
    bx: float,
    by: float,
    in_possession: bool,
    cfg: sdk.InitConfig,
) -> tuple[float, float]:
    """4-3-3 False 9 positional-play anchors (in-possession triangles / 4-1-4-1 mid-block)."""
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    shift_y = by * 0.25

    if in_possession:
        # Back line + inverted weak-side fullback pivot + False 9 central pocket
        def_x = _clamp(bx - 375.0, -860.0, 140.0)
        mid_x = _clamp(bx - 165.0, -620.0, 520.0)
        ball_top = by < -70.0
        ball_bot = by > 70.0

        if slot == 1:  # LB: wide touchline triangle on ball side, inverted pivot on weak side
            if ball_top:
                return _clamp(bx - 40.0, -760.0, 620.0), _clamp(-430.0 + shift_y * 0.2, -ph + 65.0, -290.0)
            return _clamp(mid_x - 30.0, -720.0, 420.0), _clamp(-175.0 + shift_y * 0.3, -300.0, -65.0)
        if slot == 2:  # LCB
            return def_x, _clamp(-125.0 + shift_y * 0.45, -260.0, 80.0)
        if slot == 3:  # RCB
            return def_x, _clamp(125.0 + shift_y * 0.45, -80.0, 260.0)
        if slot == 4:  # RB
            if ball_bot:
                return _clamp(bx - 40.0, -760.0, 620.0), _clamp(430.0 + shift_y * 0.2, 290.0, ph - 65.0)
            return _clamp(mid_x - 30.0, -720.0, 420.0), _clamp(175.0 + shift_y * 0.3, 65.0, 300.0)
        if slot == 6:  # CDM Metronome: guaranteed triangle recycle pivot behind ball
            return _clamp(bx - 175.0, -700.0, 620.0), _clamp(by * 0.42, -210.0, 210.0)
        if slot == 5:  # LCM interior #8
            if bx > 680.0 and abs(by) > 175.0:
                return (870.0, _clamp(by * 0.55, -240.0, -75.0)) if by < 0.0 else (915.0, -65.0)
            if bx > 580.0 and not ball_top:
                return 965.0, -95.0  # Third-man arrival into Zone 14 / box pocket
            if ball_top:
                return _clamp(bx + 175.0, -300.0, 955.0), _clamp(-205.0 + shift_y * 0.25, -320.0, -75.0)
            return _clamp(bx + 95.0, -340.0, 880.0), _clamp(-145.0 + shift_y * 0.35, -260.0, -45.0)
        if slot == 7:  # RCM interior #8
            if bx > 680.0 and abs(by) > 175.0:
                return (870.0, _clamp(by * 0.55, 75.0, 240.0)) if by > 0.0 else (915.0, 65.0)
            if bx > 580.0 and not ball_bot:
                return 965.0, 95.0
            if ball_bot:
                return _clamp(bx + 175.0, -300.0, 955.0), _clamp(205.0 + shift_y * 0.25, 75.0, 320.0)
            return _clamp(bx + 95.0, -340.0, 880.0), _clamp(145.0 + shift_y * 0.35, 45.0, 260.0)
        if slot == 9:  # False 9: drops into midfield hole to overload, attacks cutback spot in final third
            if bx > 660.0 and abs(by) > 175.0:
                return 1025.0, _clamp(by * 0.16, -50.0, 50.0)
            if bx > 760.0:
                return 995.0, _clamp(-by * 0.25, -75.0, 75.0)
            return _clamp(bx + 205.0, 120.0, 975.0), _clamp(by * 0.22, -135.0, 135.0)
        if slot == 8:  # LW: stretch high & wide, or pinch/Segundo Palo run in final third
            if bx > 680.0 and by > 165.0:
                return 1075.0, -95.0  # Far-post tap-in!
            if bx > 680.0 and abs(by) <= 165.0:
                return 1035.0, -135.0
            if bx > 80.0 and by > 30.0:
                return _clamp(bx + 320.0, 320.0, pw - 95.0), _clamp(-120.0 + shift_y * 0.15, -210.0, -55.0)
            return _clamp(bx + 250.0, 220.0, pw - 120.0), _clamp(-385.0 + shift_y * 0.18, -ph + 80.0, -210.0)
        # 10 RW
        if bx > 680.0 and by < -165.0:
            return 1075.0, 95.0  # Far-post tap-in!
        if bx > 680.0 and abs(by) <= 165.0:
            return 1035.0, 135.0
        if bx > 80.0 and by < -30.0:
            return _clamp(bx + 320.0, 320.0, pw - 95.0), _clamp(120.0 + shift_y * 0.15, 55.0, 210.0)
        return _clamp(bx + 250.0, 220.0, pw - 120.0), _clamp(385.0 + shift_y * 0.18, 210.0, ph - 80.0)

    # Out of possession: compact 4-1-4-1 mid-block (active rest stamina regen)
    def_x = _clamp(bx - 245.0, -1105.0, 40.0)
    mid_x = _clamp(def_x + 235.0, -820.0, 310.0)
    fwd_x = _clamp(mid_x + 215.0, -520.0, 560.0)
    box_shift_y = by * 0.54 if bx < -350.0 else shift_y

    if slot == 1:
        return def_x, _clamp(-315.0 + box_shift_y * 0.68, -ph + 65.0, -105.0)
    if slot == 2:
        if bx < -720.0 and by > 110.0:
            return -1095.0, -55.0  # Weak-side CB seals far post vs crosses
        cb_y = -72.0 if bx < -780.0 else -105.0
        return def_x, _clamp(cb_y + box_shift_y * 0.60, -210.0, 45.0)
    if slot == 3:
        if bx < -720.0 and by < -110.0:
            return -1095.0, 55.0  # Weak-side CB seals far post vs crosses
        cb_y = 72.0 if bx < -780.0 else 105.0
        return def_x, _clamp(cb_y + box_shift_y * 0.60, -45.0, 210.0)
    if slot == 4:
        return def_x, _clamp(315.0 + box_shift_y * 0.68, 105.0, ph - 65.0)
    if slot == 6:  # CDM screens Zone 14 & central 6-yard cutback lane
        if bx < -720.0:
            return -1045.0, _clamp(by * 0.25, -65.0, 65.0)
        if bx < -420.0:
            return _clamp(bx - 125.0, -960.0, -550.0), _clamp(by * 0.42, -140.0, 140.0)
        return mid_x - 35.0, _clamp(by * 0.40, -175.0, 175.0)
    if slot == 5:
        if bx < -420.0 and by > 60.0:
            return _clamp(mid_x - 30.0, -920.0, -510.0), _clamp(-65.0 + by * 0.25, -175.0, 40.0)
        return mid_x + 15.0, _clamp(-170.0 + shift_y * 0.50, -320.0, -45.0)
    if slot == 7:
        if bx < -420.0 and by < -60.0:
            return _clamp(mid_x - 30.0, -920.0, -510.0), _clamp(65.0 + by * 0.25, -40.0, 175.0)
        return mid_x + 15.0, _clamp(170.0 + shift_y * 0.50, 45.0, 320.0)
    if slot == 8:
        return mid_x + 100.0, _clamp(-275.0 + shift_y * 0.45, -460.0, -70.0)
    if slot == 10:
        return mid_x + 100.0, _clamp(275.0 + shift_y * 0.45, 70.0, 460.0)
    return fwd_x, _clamp(by * 0.30, -165.0, 165.0)


class BlaugranaRondoAgent(sdk.TeamAgent):
    """Tiki-Taka 4-3-3 False 9 `TeamAgent` powered by all 7 SDK v1.0.0 11v11 skills."""

    team_name = TEAM_NAME
    roster = ROSTER

    def __init__(self) -> None:
        super().__init__(predict_ticks=48)
        self.contexts: dict[int, _MatchContext] = {}

    def step_match(self, state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
        # Keep 40+ tick lookahead whenever ball is in our defensive half so GK tracks 10 u/tick curlers
        if cfg.batch_elapsed_ms() > 4.5 and state.ball.x > -200.0:
            self.predict_ticks = 22
        else:
            self.predict_ticks = 48
        return super().step_match(state, cfg)

    def on_reset(self, match_ids: list[int], cfg: sdk.InitConfig) -> None:
        super().on_reset(match_ids, cfg)
        for mid in match_ids:
            ctx = self.contexts.get(mid)
            if ctx is not None:
                ctx.reset_set_piece()
                ctx.primary_hold_until = -1

    def _ctx(self, match_id: int, team_size: int) -> _MatchContext:
        ctx = self.contexts.get(match_id)
        if ctx is None or ctx.team_size != team_size:
            ctx = _MatchContext(team_size)
            self.contexts[match_id] = ctx
        return ctx

    def _decide_goalkeeper(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        pred: sdk.BallPredictor | None,
        ctx: _MatchContext,
        offside_line: float,
        in_possession: bool,
        min_opp_tti: int,
    ) -> None:
        gk = state.my_players[0]
        b = state.ball
        pw = cfg.pitch_half_width
        ph = cfg.pitch_half_height

        # 1. Goal Kick (slot 0 sole kicker via GoalKickSkill)
        if state.is_our_set_piece and state.set_piece_kind == sdk.SET_PIECE_GOAL_KICK:
            tx, ty, tier, _, sc = _choose_tiki_taka_pass(
                gk, state, cfg, offside_line, exempt_offside=True,
                allow_backward=False, min_gain_x=300.0, min_dist=280.0, max_dist=840.0,
            )
            if sc < 40.0:
                tx = -400.0
                ty = -420.0 if b.y <= 0.0 else 420.0
                tier = sdk.KICK_TIER_POWER
            else:
                tier = sdk.KICK_TIER_POWER if _HYPOT(tx - b.x, ty - b.y) > 540.0 else sdk.KICK_TIER_STANDARD
            ctx.gk_goal_kick.target_x = tx
            ctx.gk_goal_kick.target_y = ty
            ctx.gk_goal_kick.kick_tier = tier
            _assign_persistent(runner, 0, ctx.gk_goal_kick)
            return

        # 2. Other team set pieces: calm active rest inside goal mouth
        if state.is_our_set_piece:
            h0 = ctx.holds[0]
            h0.tx = -pw + 34.0
            h0.ty = _clamp(b.y * 0.22, -75.0, 75.0)
            h0.deadband = 14.0
            h0.sprint_dist = 0.0
            _assign_persistent(runner, 0, h0)
            return

        # 3. 11th-Outfielder calm distribution if ball is kickable without immediate danger
        if (
            state.is_playing
            and sdk.can_kick(gk.x, gk.y, b.x, b.y, kick_margin=cfg.kick_margin, kick_cooldown=gk.kick_cooldown)
            and gk.x <= b.x + 2.0
            and min_opp_tti > 16
        ):
            tx, ty, tier, crv, sc = _choose_tiki_taka_pass(
                gk, state, cfg, offside_line, exempt_offside=state.is_offside_exempt_restart,
                allow_backward=False, min_gain_x=120.0, min_dist=120.0, max_dist=840.0,
            )
            if sc > 35.0:
                dx = tx - b.x
                dy = ty - b.y
                d = _HYPOT(dx, dy)
                if d > 1e-4:
                    kdx = b.x - gk.x
                    kdy = b.y - gk.y
                    kd = _HYPOT(kdx, kdy)
                    if kd > 1e-4 and (kdx * dx + kdy * dy) / (kd * d) >= 0.72:
                        runner.set_raw(0, sdk.make_input(sdk.INPUT_KICK, kick_tier=tier), crv, clear_skill=False)
                        return

        # 4. Sweeper-keeper intercept strictly inside central goal corridor when clearly first
        if state.is_playing and -900.0 < b.x < -720.0 and abs(b.y) < 105.0 and pred is not None and pred.count > 0:
            hit0 = sdk.time_to_intercept_traj(
                gk.x, gk.y, gk.vx, gk.vy, pred.xs, pred.ys, pred.count,
                accel=gk.effective_accel(gk.stamina_ratio > 0.30), step=3,
            )
            if hit0 is not None and hit0[0] + 10 <= min_opp_tti and hit0[0] < 32 and hit0[1] > gk.x + 8.0 and abs(hit0[2]) < 100.0:
                tx, ty, tier, crv, sc = _choose_tiki_taka_pass(
                    gk, state, cfg, offside_line, exempt_offside=state.is_offside_exempt_restart,
                    allow_backward=False, min_gain_x=180.0,
                )
                if sc < 20.0:
                    tx, ty, tier, crv = -420.0, (-360.0 if b.y <= 0.0 else 360.0), sdk.KICK_TIER_POWER, 0
                k0 = ctx.kicks[0]
                k0.target_x = tx
                k0.target_y = ty
                k0.kick_tier = tier
                k0.curve = crv
                k0.align_dot = 0.74
                k0.sprint = (hit0[0] >= min_opp_tti - 10) and gk.stamina_ratio > 0.25
                _assign_persistent(runner, 0, k0)
                return

        # 5. Post-to-post angle bisector & predicted shot-line save (`GoalkeeperArcSkill`)
        #    Keep deep (-pw+20..-pw+52) against Zone 14 curlers; step up when team holds high ball
        if in_possession and b.x > -250.0 and b.vx >= -0.6:
            ctx.gk_arc.min_depth = 64.0
            ctx.gk_arc.max_depth = 128.0
        elif b.x < -580.0:
            ctx.gk_arc.min_depth = 20.0
            ctx.gk_arc.max_depth = 48.0
        else:
            ctx.gk_arc.min_depth = 22.0
            ctx.gk_arc.max_depth = 66.0
        _assign_persistent(runner, 0, ctx.gk_arc)

    def _decide_set_piece(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        ctx: _MatchContext,
        offside_line: float,
    ) -> None:
        sx = state.set_piece_spot_x
        sy = state.set_piece_spot_y
        pw = cfg.pitch_half_width
        ph = cfg.pitch_half_height

        if state.is_opp_set_piece:
            ctx.reset_set_piece()
            for p in state.my_players:
                if p.slot == 0:
                    continue
                ax, ay = _tiki_taka_anchor(p.slot, sx, sy, False, cfg)
                bh = ctx.barriers[p.slot]
                bh.target_x = ax
                bh.target_y = ay
                bh.sprint_dist = 260.0
                _assign_persistent(runner, p.slot, bh)
            return

        # Our set piece: track taker and stall recovery
        kind = state.set_piece_kind
        if kind != ctx.sp_kind or abs(sx - ctx.sp_spot_x) > 4.0 or abs(sy - ctx.sp_spot_y) > 4.0:
            ctx.sp_kind = kind
            ctx.sp_spot_x = sx
            ctx.sp_spot_y = sy
            ctx.sp_taker_slot = -1
            ctx.sp_stall_ticks = 0
            ctx.sp_total_ticks = 0
            ctx.sp_last_dist = 1e9
            ctx.sp_banned_mask = 0
        ctx.sp_total_ticks += 1

        if kind == sdk.SET_PIECE_GOAL_KICK:
            for p in state.my_players:
                if p.slot == 0:
                    continue
                if p.slot == 1:
                    tx, ty = -810.0, -400.0
                elif p.slot == 4:
                    tx, ty = -810.0, 400.0
                elif p.slot == 2:
                    tx, ty = -870.0, -210.0
                elif p.slot == 3:
                    tx, ty = -870.0, 210.0
                elif p.slot == 6:
                    tx, ty = -640.0, 0.0
                elif p.slot == 5:
                    tx, ty = -380.0, -210.0
                elif p.slot == 7:
                    tx, ty = -380.0, 210.0
                elif p.slot == 8:
                    tx, ty = -100.0, -460.0
                elif p.slot == 10:
                    tx, ty = -100.0, 460.0
                else:
                    tx, ty = -160.0, 0.0
                hp = ctx.holds[p.slot]
                hp.tx, hp.ty, hp.deadband, hp.sprint_dist = tx, ty, 18.0, 0.0
                _assign_persistent(runner, p.slot, hp)
            return

        # Select or rotate unblocked outfield taker
        if ctx.sp_taker_slot <= 0 or (ctx.sp_banned_mask & (1 << ctx.sp_taker_slot)):
            if kind == sdk.SET_PIECE_CORNER_KICK:
                pref = (8, 5, 1) if sy < 0.0 else (10, 7, 4)
            elif kind == sdk.SET_PIECE_THROW_IN:
                pref = (1, 5, 8) if sy < 0.0 else (4, 7, 10)
            else:
                pref = (6, 5, 7, 2, 3) if sx < 350.0 else (9, 5, 7)
            ctx.sp_taker_slot = _pick_unblocked_taker(state, sx, sy, cfg, ctx.sp_banned_mask, pref)
            ctx.sp_stall_ticks = 0
            ctx.sp_last_dist = 1e9

        taker_p = state.my_players[ctx.sp_taker_slot]
        d_taker = _HYPOT(taker_p.x - sx, taker_p.y - sy)
        if d_taker < ctx.sp_last_dist - 1.2 or (d_taker <= 55.0 and ctx.sp_total_ticks < 220):
            ctx.sp_stall_ticks = 0
        else:
            ctx.sp_stall_ticks += 1
        ctx.sp_last_dist = min(ctx.sp_last_dist, d_taker)
        if ctx.sp_stall_ticks > 75:
            ctx.sp_banned_mask |= (1 << ctx.sp_taker_slot)
            ctx.sp_taker_slot = -1
            ctx.sp_stall_ticks = 0
            return

        exempt = state.is_offside_exempt_restart
        tx, ty, ptier, pcrv, psc = _choose_tiki_taka_pass(
            taker_p, state, cfg, offside_line, exempt_offside=exempt,
            allow_backward=(sx > -350.0 and kind != sdk.SET_PIECE_CORNER_KICK),
            min_gain_x=(20.0 if (sx < -350.0 and kind == sdk.SET_PIECE_THROW_IN) else -220.0),
            min_dist=110.0,
        )

        if kind == sdk.SET_PIECE_THROW_IN:
            side = 1.0 if sy >= 0.0 else -1.0
            if psc < 20.0:
                tx = _clamp(sx + 190.0, -pw + 180.0, pw - 160.0)
                ty = sy - side * 210.0
                ptier = sdk.KICK_TIER_MEDIUM
            else:
                ty = _clamp(ty, -ph + 125.0, ph - 125.0)
            ctx.throw_in.target_x = tx
            ctx.throw_in.target_y = ty
            ctx.throw_in.kick_tier = ptier
            ctx.throw_in.curve = 0
            _assign_persistent(runner, ctx.sp_taker_slot, ctx.throw_in)
        elif kind == sdk.SET_PIECE_CORNER_KICK:
            side = 1.0 if sy >= 0.0 else -1.0
            # Short corner triangle if teammate is open on edge; otherwise in-swinging delivery
            if psc > 180.0 and tx > 920.0 and abs(ty - sy) < 340.0 and min(
                _HYPOT(o.x - tx, o.y - ty) for o in state.opp_players
            ) > 155.0:
                ctx.corner_kick.target_x = tx
                ctx.corner_kick.target_y = ty
                ctx.corner_kick.kick_tier = sdk.KICK_TIER_MEDIUM
                ctx.corner_kick.curve = 0
            else:
                ctx.corner_kick.target_x = 1065.0
                ctx.corner_kick.target_y = -side * 30.0
                ctx.corner_kick.kick_tier = sdk.KICK_TIER_POWER
                ctx.corner_kick.curve = None  # Auto in-swinging curve
            _assign_persistent(runner, ctx.sp_taker_slot, ctx.corner_kick)
        else:
            # Offside Free Kick (not offside-exempt)
            if psc < 20.0:
                tx = _clamp(sx + 260.0, -pw + 180.0, pw - 120.0)
                ty = _clamp(-sy * 0.35, -ph + 140.0, ph - 140.0)
                ptier = sdk.KICK_TIER_STANDARD
            ctx.free_kick.target_x = tx
            ctx.free_kick.target_y = ty
            ctx.free_kick.kick_tier = ptier
            ctx.free_kick.curve = pcrv
            _assign_persistent(runner, ctx.sp_taker_slot, ctx.free_kick)

        # Position remaining teammates cleanly into Tiki-Taka triangle / box targets
        for p in state.my_players:
            if p.slot == 0 or p.slot == ctx.sp_taker_slot:
                continue
            if kind == sdk.SET_PIECE_CORNER_KICK:
                side = 1.0 if sy >= 0.0 else -1.0
                if p.slot == 9:
                    ax, ay = 1045.0, -side * 35.0
                elif p.slot == 5:
                    ax, ay = 945.0, -95.0
                elif p.slot == 7:
                    ax, ay = 945.0, 95.0
                elif p.slot in (8, 10):
                    ax, ay = 1075.0, -side * 120.0
                else:
                    ax, ay = _tiki_taka_anchor(p.slot, sx, sy, True, cfg)
                    ax = min(ax, 760.0)
                hp = ctx.holds[p.slot]
                hp.tx, hp.ty, hp.deadband, hp.sprint_dist = ax, ay, 18.0, 0.0
                _assign_persistent(runner, p.slot, hp)
            elif kind == sdk.SET_PIECE_THROW_IN:
                side = 1.0 if sy >= 0.0 else -1.0
                # Form nearby triangle options while keeping clear of ball
                ax, ay = _tiki_taka_anchor(p.slot, sx, sy, True, cfg)
                if _HYPOT(ax - sx, ay - sy) < 95.0:
                    ay = sy - side * 145.0
                hp = ctx.holds[p.slot]
                hp.tx = _clamp(ax, -pw + 80.0, pw - 90.0)
                hp.ty = _clamp(ay, -ph + 95.0, ph - 95.0)
                hp.deadband = 18.0
                hp.sprint_dist = 0.0
                _assign_persistent(runner, p.slot, hp)
            else:
                # Offside Free Kick: strictly respect FIFA Law 11 via OffsideSafeRunSkill
                ax, ay = _tiki_taka_anchor(p.slot, sx, sy, True, cfg)
                os_run = ctx.offside_runs[p.slot]
                os_run.target_x = ax
                os_run.target_y = ay
                os_run.margin = 20.0
                os_run.sprint = False
                _assign_persistent(runner, p.slot, os_run)

    def decide(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        pred: sdk.BallPredictor | None,
    ) -> None:
        if state.is_finished or state.is_goal_scored:
            return

        ctx = self._ctx(state.match_id, cfg.team_size)
        b = state.ball
        bx, by = b.x, b.y
        pw = cfg.pitch_half_width
        ph = cfg.pitch_half_height
        gh = cfg.goal_half_height
        offside_line = state.offside_line_x() if cfg.soccer_rules_enabled else pw

        # 1. Kickoffs
        if state.is_our_kickoff:
            ctx.reset_set_piece()
            h0 = ctx.holds[0]
            h0.tx, h0.ty, h0.deadband, h0.sprint_dist = -pw + 34.0, 0.0, 14.0, 0.0
            _assign_persistent(runner, 0, h0)

            kicker_slot = 9 if cfg.team_size > 9 else 1
            cdm = state.my_players[6] if cfg.team_size > 6 else state.my_players[0]
            ko = ctx.kicks[kicker_slot]
            ko.target_x = cdm.x
            ko.target_y = cdm.y
            ko.kick_tier = sdk.KICK_TIER_MEDIUM
            ko.curve = 0
            ko.align_dot = 0.82
            ko.sprint = False
            _assign_persistent(runner, kicker_slot, ko)

            for p in state.my_players:
                if p.slot == 0 or p.slot == kicker_slot:
                    continue
                ax, ay = _tiki_taka_anchor(p.slot, 0.0, 0.0, True, cfg)
                hp = ctx.holds[p.slot]
                hp.tx, hp.ty, hp.deadband, hp.sprint_dist = ax, ay, 18.0, 0.0
                _assign_persistent(runner, p.slot, hp)
            return

        if state.is_opp_kickoff:
            ctx.reset_set_piece()
            h0 = ctx.holds[0]
            h0.tx, h0.ty, h0.deadband, h0.sprint_dist = -pw + 34.0, 0.0, 14.0, 0.0
            _assign_persistent(runner, 0, h0)
            for p in state.my_players:
                if p.slot == 0:
                    continue
                ax, ay = _tiki_taka_anchor(p.slot, 0.0, 0.0, False, cfg)
                hp = ctx.holds[p.slot]
                hp.tx, hp.ty, hp.deadband, hp.sprint_dist = ax, ay, 18.0, 0.0
                _assign_persistent(runner, p.slot, hp)
            return

        # 2. Set Pieces
        if state.is_our_set_piece or state.is_opp_set_piece:
            self._decide_goalkeeper(state, cfg, runner, pred, ctx, offside_line, False, 999)
            self._decide_set_piece(state, cfg, runner, ctx, offside_line)
            return

        ctx.reset_set_piece()

        # 3. Open Play: Fast TTI Ranking via `sdk.batch_time_to_intercept_traj`
        low_budget = cfg.batch_elapsed_ms() > 4.5
        skip_slots = ctx.skip_flagged
        skip_slots.clear()
        skip_slots.append(0)
        for p in state.my_players:
            if p.slot > 0 and p.is_offside_flagged:
                skip_slots.append(p.slot)

        if pred is not None and pred.count > 0 and not low_budget:
            best_out_slot, best_out_tti, ix1, iy1, second_out_slot, second_out_tti = sdk.batch_time_to_intercept_traj(
                state.my_players, pred.xs, pred.ys, pred.count,
                sprinting=True, step=3, skip_slots=skip_slots,
            )
            if cfg.batch_elapsed_ms() < 3.5:
                opp_best_slot, min_opp_tti, _, _, _, _ = sdk.batch_time_to_intercept_traj(
                    state.opp_players, pred.xs, pred.ys, pred.count,
                    sprinting=True, step=4,
                )
            else:
                min_opp_tti = 25
        else:
            # Emergency low-budget / empty-pred fallback
            best_out_slot, best_out_tti = 9, 999
            second_out_slot, second_out_tti = 6, 999
            best_d2 = 1e12
            sec_d2 = 1e12
            for p in state.my_players:
                if p.slot == 0 or p.is_offside_flagged:
                    continue
                d2 = (p.x - bx) ** 2 + (p.y - by) ** 2
                if d2 < best_d2:
                    sec_d2, second_out_slot = best_d2, best_out_slot
                    best_d2, best_out_slot = d2, p.slot
                elif d2 < sec_d2:
                    sec_d2, second_out_slot = d2, p.slot
            best_out_tti = int(_SQRT(best_d2) * 0.34)
            second_out_tti = int(_SQRT(sec_d2) * 0.34)
            ix1, iy1 = bx, by
            min_opp_tti = 30

        if best_out_slot <= 0:
            best_out_slot = 9

        # Hysteresis on primary ball player to prevent oscillation
        cur_p = ctx.primary_slot
        if (
            0 < cur_p < cfg.team_size
            and not state.my_players[cur_p].is_offside_flagged
            and state.tick < ctx.primary_hold_until
            and (cur_p == best_out_slot or cur_p == second_out_slot)
        ):
            primary_slot = cur_p
        else:
            primary_slot = best_out_slot
            ctx.primary_slot = primary_slot
            ctx.primary_hold_until = state.tick + 8

        p1 = state.my_players[primary_slot]
        dist_p1_ball = _HYPOT(p1.x - bx, p1.y - by)

        closest_opp_d2 = 1e12
        for o in state.opp_players:
            d2 = (o.x - bx) ** 2 + (o.y - by) ** 2
            if d2 < closest_opp_d2:
                closest_opp_d2 = d2
        closest_opp_dist = _SQRT(closest_opp_d2) if closest_opp_d2 < 1e11 else 999.0

        opp_has_ctrl = closest_opp_dist < 36.0 and (closest_opp_dist + 4.0 < dist_p1_ball or b.vx < -1.2)
        in_possession = (not opp_has_ctrl) and (
            best_out_tti <= min_opp_tti + 4
            or (state.last_touch_team == 0 and min_opp_tti > 7)
        )
        # Strict defensive lock in own third: never retreat back line to -860 while ball is deep!
        if bx < -520.0 and not (best_out_tti + 4 <= min_opp_tti and closest_opp_dist > 140.0):
            in_possession = False
        if bx < -750.0 and (closest_opp_dist < 220.0 or min_opp_tti < 28):
            in_possession = False
        # Keep attacking shape in final third while contesting/dribbling (don't flee box when 1 defender jockeys!)
        attack_shape = in_possession or (bx > 480.0 and best_out_tti <= min_opp_tti + 9 and not opp_has_ctrl)

        # 4. Goalkeeper
        self._decide_goalkeeper(state, cfg, runner, pred, ctx, offside_line, in_possession, min_opp_tti)

        # 5. Primary Ball Player Decision (Shoot / Tiki-Taka Triangle Pass / Cruise Carry / Jockey)
        opp_gk = _find_opp_gk(state.opp_players)
        opp_gk_x = opp_gk.x if opp_gk is not None else pw - 30.0
        opp_gk_y = opp_gk.y if opp_gk is not None else 0.0
        exempt_now = state.is_offside_exempt_restart

        if sdk.can_kick(p1.x, p1.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=p1.kick_cooldown):
            kdx = bx - p1.x
            kdy = by - p1.y
            kd = _HYPOT(kdx, kdy)
            knx, kny = (kdx / kd, kdy / kd) if kd > 1e-4 else (1.0, 0.0)
            decided = False

            # A. Urgent defensive safety clearance if pressed in danger zone
            if not in_possession and (opp_has_ctrl or closest_opp_dist < 48.0 or bx < -360.0):
                if _would_hit_own_goal(p1, bx, by, cfg):
                    ctx.jockeys[primary_slot].clear_on_reach = False
                    _assign_persistent(runner, primary_slot, ctx.jockeys[primary_slot])
                    decided = True
                elif knx > 0.05:
                    # Try safe pass first if not immediately tackled
                    if closest_opp_dist > 36.0:
                        tx, ty, ptier, pcrv, psc = _choose_tiki_taka_pass(
                            p1, state, cfg, offside_line, exempt_offside=exempt_now,
                            allow_backward=False, min_gain_x=90.0,
                        )
                        if psc > 45.0:
                            dx = tx - bx
                            dy = ty - by
                            d = _HYPOT(dx, dy)
                            if d > 1e-4 and (knx * dx + kny * dy) / d >= 0.65:
                                runner.set_raw(primary_slot, sdk.make_input(sdk.INPUT_KICK, ptier), pcrv, clear_skill=False)
                                decided = True
                    if not decided:
                        runner.set_raw(primary_slot, sdk.KICK_BITS_POWER, 0, clear_skill=False)
                        decided = True

            # B. Curved Outdoor Finishing (`BallPredictor.predict_outdoor_shot`)
            shot_min_x = 440.0 if opp_gk_x < (pw - 85.0) else 565.0
            if not decided and pred is not None and bx > shot_min_x and not low_budget:
                shot_tier = sdk.KICK_TIER_POWER if p1.stamina_ratio > 0.28 else sdk.KICK_TIER_STANDARD
                if knx > 0.15:
                    found, crv, _, _ = _eval_tiki_taka_shot(p1, state, cfg, pred, opp_gk, shot_tier)
                    if found:
                        runner.set_raw(primary_slot, sdk.make_input(sdk.INPUT_KICK, shot_tier), crv, clear_skill=False)
                        decided = True

                # Quick align-and-bend curler inside Zone 14 / Box when unpressured
                if not decided and bx > 745.0 and abs(by) < 260.0 and closest_opp_dist > 28.0:
                    c_top = -gh + 26.0
                    c_bot = gh - 26.0
                    clr_top = sdk.lane_min_clearance(bx, by, pw, c_top, state.opp_players, radius=18.0, pad=16.0)
                    clr_bot = sdk.lane_min_clearance(bx, by, pw, c_bot, state.opp_players, radius=18.0, pad=16.0)
                    if opp_gk_y > 16.0:
                        best_cy, best_clr = (c_top, clr_top) if clr_top >= 4.0 else (c_bot, clr_bot)
                    elif opp_gk_y < -16.0:
                        best_cy, best_clr = (c_bot, clr_bot) if clr_bot >= 4.0 else (c_top, clr_top)
                    else:
                        best_cy, best_clr = (c_top, clr_top) if clr_top >= clr_bot else (c_bot, clr_bot)
                    if best_clr > 4.5:
                        k_shot = ctx.kicks[primary_slot]
                        k_shot.target_x = pw
                        k_shot.target_y = best_cy
                        k_shot.kick_tier = shot_tier
                        k_shot.curve = -85 if best_cy <= opp_gk_y else 85
                        k_shot.align_dot = 0.78
                        k_shot.sprint = False
                        _assign_persistent(runner, primary_slot, k_shot)
                        decided = True

            # C. Tiki-Taka Rapid Triangle & Third-Man Passing
            if not decided:
                tx, ty, ptier, pcrv, psc = _choose_tiki_taka_pass(
                    p1, state, cfg, offside_line, exempt_offside=exempt_now,
                    allow_backward=(bx > -420.0),
                    min_gain_x=(-240.0 if bx > -420.0 else -15.0),
                    allow_gk_recycle=(-260.0 < bx < 220.0 and closest_opp_dist < 85.0),
                )
                ahead_opp_d = 999.0
                for o in state.opp_players:
                    if o.x > bx - 15.0 and abs(o.y - by) < 115.0:
                        d_o = _HYPOT(o.x - bx, o.y - by)
                        if d_o < ahead_opp_d:
                            ahead_opp_d = d_o

                under_pressure = closest_opp_dist < 105.0
                open_ahead = ahead_opp_d > 155.0 and bx < 920.0 and abs(by) < ph - 90.0
                pass_thresh = 95.0 if (bx > 740.0 and not under_pressure) else 60.0

                should_pass = (
                    (psc > pass_thresh and (under_pressure or not open_ahead or tx > bx + 50.0 or psc > 150.0))
                    or (bx < -420.0 and psc > 10.0)
                    or (bx > 760.0 and abs(by) > 180.0 and tx > 850.0 and abs(ty) < 175.0 and psc > 20.0)
                    or (bx > 780.0 and abs(by) > 195.0 and psc > 35.0)
                    or (bx > 700.0 and tx > 850.0 and abs(ty) < 175.0 and psc > 45.0)
                )
                if should_pass:
                    dx = tx - bx
                    dy = ty - by
                    d = _HYPOT(dx, dy)
                    aim_x, aim_y = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
                    dot_now = knx * aim_x + kny * aim_y
                    if dot_now >= 0.68 or (under_pressure and dot_now >= 0.36 and aim_x > -0.10) or (bx > 760.0 and abs(by) > 180.0 and tx > 850.0 and dot_now >= 0.32):
                        runner.set_raw(primary_slot, sdk.make_input(sdk.INPUT_KICK, ptier), pcrv, clear_skill=False)
                    else:
                        kp = ctx.kicks[primary_slot]
                        kp.target_x = tx
                        kp.target_y = ty
                        kp.kick_tier = ptier
                        kp.curve = pcrv
                        kp.align_dot = 0.72
                        kp.sprint = False
                        _assign_persistent(runner, primary_slot, kp)
                    decided = True

                # Pressure escape in own half when no clean pass is aligned
                if not decided and closest_opp_dist < 56.0 and bx < -280.0 and knx > -0.10 and not _would_hit_own_goal(p1, bx, by, cfg):
                    runner.set_raw(primary_slot, sdk.KICK_BITS_POWER if knx > 0.25 else sdk.KICK_BITS_STANDARD, 0, clear_skill=False)
                    decided = True

            # D. Cruising Ball-Carrying (Wait for triangle / penetrate open half-space, cut inward from flanks)
            if not decided:
                if bx > 840.0 and abs(by) > 205.0:
                    carry_x = pw - 175.0
                    carry_y = _clamp(by * 0.22, -65.0, 65.0)
                elif abs(by) > 360.0 and bx > 400.0:
                    carry_x = min(pw - 180.0, bx + 110.0)
                    carry_y = by * 0.48
                elif bx > 820.0:
                    carry_x = pw
                    carry_y = _clamp(by * 0.30, -85.0, 85.0)
                else:
                    carry_x = min(pw - 120.0, bx + 145.0)
                    carry_y = _clamp(by * 0.88, -ph + 140.0, ph - 140.0)
                dx = carry_x - bx
                dy = carry_y - by
                d = _HYPOT(dx, dy)
                aim_x, aim_y = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
                dot_c = knx * aim_x + kny * aim_y
                if b.speed < 3.8 and dot_c > 0.68:
                    bits = sdk.steer_to_point(
                        p1.x, p1.y, p1.vx, p1.vy, bx + b.vx * 2.0, by + b.vy * 2.0,
                        tvx=b.vx, tvy=b.vy, sprint=False,
                    ) | sdk.KICK_BITS_SOFT
                    runner.set_raw(primary_slot, bits, 0, clear_skill=False)
                else:
                    kc = ctx.kicks[primary_slot]
                    kc.target_x = carry_x
                    kc.target_y = carry_y
                    kc.kick_tier = sdk.KICK_TIER_SOFT
                    kc.curve = 0
                    kc.align_dot = 0.99  # Keep dribbling without premature kick
                    kc.sprint = False
                    _assign_persistent(runner, primary_slot, kc)
        else:
            # Not in kick range: either goal-side jockey or intercept at cruising/contested speed
            if not in_possession and (opp_has_ctrl or bx < -180.0 or p1.x > bx - 5.0):
                jock = ctx.jockeys[primary_slot]
                jock.offset = 42.0
                jock.clear_on_reach = (bx < -460.0 or closest_opp_dist < 62.0)
                jock.sprint = p1.stamina_ratio > 0.25 and dist_p1_ball > 32.0
                _assign_persistent(runner, primary_slot, jock)
            else:
                need_sp = (
                    p1.stamina_ratio > 0.40
                    and dist_p1_ball > 48.0
                    and (
                        (abs(best_out_tti - min_opp_tti) <= 5 and min_opp_tti < 36)
                        or (not in_possession and bx < -300.0 and p1.stamina_ratio > 0.46)
                    )
                )
                ic = ctx.intercepts[primary_slot]
                ic.sprint = need_sp
                ic.kick_on_reach = False
                _assign_persistent(runner, primary_slot, ic)

        # 6. Immediate Counter-Press (only 2-3 nearest players!) & Off-Ball Triangles
        presser2_slot = -1
        if not in_possession and second_out_slot > 0 and second_out_slot != primary_slot:
            if second_out_tti < 46 or second_out_slot in (5, 6, 7, 8, 9, 10):
                presser2_slot = second_out_slot

        # Optional 3rd immediate counter-presser ONLY high up the pitch with plenty of stamina
        presser3_slot = -1
        if not in_possession and opp_has_ctrl and bx > -220.0:
            best3_d2 = 210.0 * 210.0
            for p in state.my_players:
                if p.slot in (0, primary_slot, presser2_slot) or p.is_offside_flagged:
                    continue
                if p.stamina_ratio > 0.56:
                    d2 = (p.x - bx) ** 2 + (p.y - by) ** 2
                    if d2 < best3_d2:
                        best3_d2 = d2
                        presser3_slot = p.slot

        g_dx = -pw - bx
        g_dy = -by
        g_d = _HYPOT(g_dx, g_dy)
        gnx, gny = (g_dx / g_d, g_dy / g_d) if g_d > 1e-4 else (-1.0, 0.0)

        for p in state.my_players:
            slot = p.slot
            if slot == 0 or slot == primary_slot:
                continue

            # Offside-flagged teammate: `OffsideSafeRunSkill` automatically dodges ball & retreats onside
            if p.is_offside_flagged:
                ax, ay = _tiki_taka_anchor(slot, bx, by, in_possession, cfg)
                os_run = ctx.offside_runs[slot]
                os_run.target_x = ax
                os_run.target_y = ay
                os_run.margin = 22.0
                os_run.sprint = False
                _assign_persistent(runner, slot, os_run)
                continue

            # 2nd / 3rd Counter-Pressers
            if slot == presser2_slot and not in_possession:
                if bx < -240.0 and opp_has_ctrl:
                    tx = _clamp(bx + gnx * 54.0, -pw + 80.0, pw - 80.0)
                    ty = _clamp(by * 0.85 + gny * 54.0, -ph + 40.0, ph - 40.0)
                    hp = ctx.holds[slot]
                    hp.tx, hp.ty, hp.deadband = tx, ty, 8.0
                    hp.sprint_dist = 75.0 if p.stamina_ratio > 0.42 else 0.0
                    _assign_persistent(runner, slot, hp)
                    if sdk.can_kick(p.x, p.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown):
                        if not _would_hit_own_goal(p, bx, by, cfg):
                            runner.set_raw(slot, sdk.KICK_BITS_POWER, 0, clear_skill=False)
                else:
                    hp = ctx.holds[slot]
                    hp.tx = _clamp(bx + gnx * 86.0, -pw + 110.0, pw - 110.0)
                    hp.ty = _clamp(by + gny * 86.0, -ph + 60.0, ph - 60.0)
                    hp.deadband = 12.0
                    hp.sprint_dist = 0.0
                    _assign_persistent(runner, slot, hp)
                continue

            if slot == presser3_slot:
                # Cut off nearest horizontal opponent pass outlet
                hp = ctx.holds[slot]
                hp.tx = _clamp(bx + 120.0, -pw + 180.0, pw - 160.0)
                hp.ty = _clamp(by + (-130.0 if p.y <= by else 130.0), -ph + 75.0, ph - 75.0)
                hp.deadband = 14.0
                hp.sprint_dist = 0.0
                _assign_persistent(runner, slot, hp)
                continue

            # Remaining 8-9 outfielders: 5-yard cruising micro-adjustments & active-rest `deadband`
            ax, ay = _tiki_taka_anchor(slot, bx, by, attack_shape, cfg)
            if not attack_shape and bx < -550.0 and slot in (1, 2, 3, 4, 6):
                ax = min(ax, bx - 25.0)

            dist_anchor = _HYPOT(ax - p.x, ay - p.y)

            # High-ROI selective sprint gates ONLY
            urgent_def = (
                not attack_shape
                and p.stamina_ratio > 0.45
                and (
                    (bx < p.x - 105.0 and slot in (1, 2, 3, 4, 6) and dist_anchor > 130.0)
                    or (bx < -360.0 and bx < p.x - 80.0 and slot in (5, 7) and dist_anchor > 115.0 and p.stamina_ratio > 0.50)
                )
            )
            blindside_burst = (
                attack_shape
                and p.stamina_ratio > 0.50
                and slot in (5, 7, 8, 9, 10)
                and bx > 120.0
                and ax > p.x + 85.0
                and dist_anchor > 115.0
                and (not cfg.soccer_rules_enabled or exempt_now or ax <= offside_line - 14.0)
            )

            # Attacking slots in possession use `OffsideSafeRunSkill` (automatically respects Law 11)
            if attack_shape and slot in (5, 7, 8, 9, 10) and dist_anchor > 16.0:
                os_run = ctx.offside_runs[slot]
                os_run.target_x = ax
                os_run.target_y = ay
                os_run.margin = 7.0 if (bx > 820.0 and abs(ax - bx) < 250.0) else 14.0
                os_run.sprint = blindside_burst
                _assign_persistent(runner, slot, os_run)
            else:
                hp = ctx.holds[slot]
                if attack_shape and not exempt_now:
                    ax = min(ax, offside_line - 12.0)
                hp.tx = ax
                hp.ty = ay
                hp.deadband = 20.0
                hp.sprint_dist = 120.0 if (urgent_def or blindside_burst) else 0.0
                hp.min_sprint_stamina_ratio = 0.45
                _assign_persistent(runner, slot, hp)

            # Opportunistic 1-touch finish / clearance if ball runs across an off-ball teammate
            if sdk.can_kick(p.x, p.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown):
                if bx > 720.0 and (bx - p.x) > 2.0 and abs(by) < 230.0:
                    runner.set_raw(slot, sdk.KICK_BITS_POWER, -65 if by <= 0.0 else 65, clear_skill=False)
                elif (bx - p.x) > 4.0 and abs(by) < ph - 80.0 and not in_possession:
                    runner.set_raw(slot, sdk.KICK_BITS_MEDIUM, 0, clear_skill=False)


if __name__ == "__main__":
    sdk.validate_roster(ROSTER, team_size=11)
    sdk.run_team_agent(BlaugranaRondoAgent())
