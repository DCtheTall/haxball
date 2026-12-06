#!/usr/bin/env python3
"""Gegensturm 09 FC (team_01) — Tournament v9 11v11 Full Outdoor Soccer Bot.

Tactical Archetype: 1. Gegenpressing (High-Intensity Counter-Press)
Formation: 4-3-3 (0:GK, 1:LB, 2:LCB, 3:RCB, 4:RB, 5:LCM, 6:CDM, 7:RCM, 8:LW, 9:ST, 10:RW)

Built on `sdk/haxball_sdk.py` (`v1.0.0`) using `TeamAgent`, `TeamSkillRunner`,
`run_team_agent`, and all 7 specialized 11v11 outdoor soccer skills:
  - `GoalkeeperArcSkill` + sweeper-keeper through-ball interception
  - `GoalKickSkill`, `ThrowInSkill`, `CornerKickSkill` (unobstructed set pieces)
  - `BarrierHoldSkill` (165u opponent set-piece barrier avoidance)
  - `ShotLineJockeySkill` (goal-side anti-escort defending)
  - `OffsideSafeRunSkill` (engine `is_offside_flagged` + `offside_line_x()` discipline)
  - Plus `HoldPositionSkill`, `MoveToPointSkill`, `InterceptBallSkill`, `KickTowardSkill`

Gegenpressing Pillars:
  1. 5-Second Counter-Press Window (300 ticks after high turnover): swarm ball +
     immediate outlets with 2-3 nearest midfielders/forwards.
  2. Trigger-Based Pressing (no blind sprinting): sprint press only on back-pass,
     heavy/loose touch, touchline trap (`|y| > 400`), or emergency defense.
  3. Cover Shadows & Angled Traps: ST curves runs to cut GK-to-CB lanes; LW/RW
     angle from inside-out to funnel carriers into touchline traps.
  4. Compact Vertical Spacing & High Offside Line: back 4 stays tight behind
     midfield; steps up on back-passes to spring offside traps.
  5. Rest With the Ball: after winning possession, launch vertical counters when
     lanes are open, or circulate short low-risk passes to recharge stamina
     between pressing waves.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

_SDK_DIR = str(Path(__file__).resolve().parents[3] / "sdk")
if _SDK_DIR not in sys.path:
    sys.path.insert(0, _SDK_DIR)

import haxball_sdk as sdk  # noqa: E402

TEAM_NAME = "Gegensturm 09 FC"

# Position-by-position 6-stat weights strictly following Gegenpressing priorities
# (all weights in [-1.0, 1.0], sum == 0.0 per slot).
ROSTER: list[dict[str, float]] = [
    # 0 GK: Cruising Speed > Finesse > Speed > Stamina Regen (Sweeper-Keeper)
    {"cruise": 1.00, "sprint": 0.33, "kick": 0.32, "stamina": -1.00, "regen": -1.00, "finesse": 0.35},
    # 1 LB: Stamina Regen > Speed > Cruising Speed > Finesse (High-line recovery & touchline press)
    {"cruise": 0.30, "sprint": 0.50, "kick": 0.50, "stamina": -1.00, "regen": 0.60, "finesse": -0.90},
    # 2 LCB: Speed > Cruising Speed > Stamina Regen > Finesse (Footrace recovery & offside trap)
    {"cruise": 0.50, "sprint": 0.80, "kick": 0.60, "stamina": -0.70, "regen": -0.20, "finesse": -1.00},
    # 3 RCB: Speed > Cruising Speed > Stamina Regen > Finesse (Footrace recovery & offside trap)
    {"cruise": 0.50, "sprint": 0.80, "kick": 0.60, "stamina": -0.70, "regen": -0.20, "finesse": -1.00},
    # 4 RB: Stamina Regen > Speed > Cruising Speed > Finesse (High-line recovery & touchline press)
    {"cruise": 0.30, "sprint": 0.50, "kick": 0.50, "stamina": -1.00, "regen": 0.60, "finesse": -0.90},
    # 5 LCM: Stamina Regen > Cruising Speed > Finesse > Speed (Midfield press traps & shuttling)
    {"cruise": 0.45, "sprint": -0.45, "kick": 0.60, "stamina": -1.00, "regen": 0.50, "finesse": -0.10},
    # 6 CDM: Cruising Speed > Stamina Regen > Finesse > Speed (Screening lanes at cruise pace)
    {"cruise": 0.80, "sprint": -0.50, "kick": 0.50, "stamina": -0.90, "regen": 0.30, "finesse": -0.20},
    # 7 RCM: Stamina Regen > Cruising Speed > Finesse > Speed (Midfield press traps & shuttling)
    {"cruise": 0.45, "sprint": -0.45, "kick": 0.60, "stamina": -1.00, "regen": 0.50, "finesse": -0.10},
    # 8 LW: Speed > Stamina Regen > Finesse > Cruising Speed (Angling press triggers inside)
    {"cruise": 0.00, "sprint": 0.45, "kick": 0.40, "stamina": -1.00, "regen": 0.10, "finesse": 0.05},
    # 9 ST: Stamina Regen > Finesse > Speed > Cruising Speed (Curving runs cutting GK-to-CB lanes)
    {"cruise": -0.15, "sprint": 0.05, "kick": 0.85, "stamina": -1.00, "regen": 0.15, "finesse": 0.10},
    # 10 RW: Speed > Stamina Regen > Finesse > Cruising Speed (Angling press triggers inside)
    {"cruise": 0.00, "sprint": 0.45, "kick": 0.40, "stamina": -1.00, "regen": 0.10, "finesse": 0.05},
]

SLOT_GK = 0
SLOT_LB = 1
SLOT_LCB = 2
SLOT_RCB = 3
SLOT_RB = 4
SLOT_LCM = 5
SLOT_CDM = 6
SLOT_RCM = 7
SLOT_LW = 8
SLOT_ST = 9
SLOT_RW = 10

_HYPOT = math.hypot
_SQRT = math.sqrt
_CURVE_CANDS_FULL = (0, -65, 65, -90, 90)
_CURVE_CANDS_LONG = (0, -65, 65)


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _open_play_approach(
    p: sdk.PlayerView,
    bx: float,
    by: float,
    aim_x: float,
    aim_y: float,
    *,
    stage_dist: float = 18.0,
    align_dot: float = 0.78,
    sprint: bool = False,
) -> tuple[int, bool]:
    """Steer cleanly behind moving ball without unnecessary wide detour when already goal-side."""
    d = _HYPOT(aim_x, aim_y)
    ux, uy = (aim_x / d, aim_y / d) if d > 1e-6 else (1.0, 0.0)
    dx_b = bx - p.x
    dy_b = by - p.y
    dist_b = _HYPOT(dx_b, dy_b)
    dot = (dx_b * ux + dy_b * uy) / dist_b if dist_b > 1e-4 else 0.0
    if dist_b <= 29.0 and dot >= align_dot and p.kick_cooldown == 0:
        return sdk.steer_to_point(p.x, p.y, p.vx, p.vy, bx, by, sprint=False), True
    tx = bx - ux * stage_dist
    ty = by - uy * stage_dist
    if dist_b < 54.0 and dot < 0.25:
        bits = sdk.steer_around_circle(
            p.x, p.y, p.vx, p.vy, tx, ty, bx, by,
            avoid_radius=27.0, margin=9.0, sprint=sprint,
        )
    else:
        bits = sdk.steer_to_point(
            p.x, p.y, p.vx, p.vy, tx, ty, arrive_radius=1.5, sprint=sprint,
        )
    return bits, False


class MatchCtx:
    """Zero-allocation per-match tactical memory for Gegenpressing transitions."""

    __slots__ = (
        "last_tick",
        "was_in_poss",
        "poss_lost_tick",
        "poss_won_tick",
        "opp_hold_ticks",
        "primary_slot",
        "primary_hold_until",
        "sp_taker_slot",
        "sp_best_dist",
        "sp_stall_ticks",
        "opp_tti",
        "opp_best_tti",
        "opp_gk_slot",
        "opp_gk_x",
        "opp_gk_y",
        "hold_pool",
        "offside_pool",
        "barrier_pool",
        "jockey_pool",
        "intercept_pool",
        "gk_arc",
    )

    def __init__(self, team_size: int) -> None:
        self.last_tick: int = -1
        self.was_in_poss: bool = False
        self.poss_lost_tick: int = -9999
        self.poss_won_tick: int = -9999
        self.opp_hold_ticks: int = 0
        self.primary_slot: int = SLOT_ST
        self.primary_hold_until: int = 0
        self.sp_taker_slot: int = -1
        self.sp_best_dist: float = 1e9
        self.sp_stall_ticks: int = 0
        self.opp_tti: list[int] = [999] * team_size
        self.opp_best_tti: int = 999
        self.opp_gk_slot: int = 0
        self.opp_gk_x: float = 1160.0
        self.opp_gk_y: float = 0.0
        # Reusable persistent skill instances per slot to keep allocations near zero
        self.hold_pool: list[sdk.HoldPositionSkill] = [
            sdk.HoldPositionSkill(0.0, 0.0, deadband=16.0, sprint_dist=0.0)
            for _ in range(team_size)
        ]
        self.offside_pool: list[sdk.OffsideSafeRunSkill] = [
            sdk.OffsideSafeRunSkill(0.0, 0.0, margin=14.0, arrive_radius=12.0, sprint=False)
            for _ in range(team_size)
        ]
        self.barrier_pool: list[sdk.BarrierHoldSkill] = [
            sdk.BarrierHoldSkill(0.0, 0.0, clearance=185.0, deadband=18.0, sprint_dist=250.0)
            for _ in range(team_size)
        ]
        self.jockey_pool: list[sdk.ShotLineJockeySkill] = [
            sdk.ShotLineJockeySkill(offset=40.0, clear_on_reach=True, sprint=True)
            for _ in range(team_size)
        ]
        self.intercept_pool: list[sdk.InterceptBallSkill] = [
            sdk.InterceptBallSkill(sprint=False, min_sprint_stamina_ratio=0.26, kick_on_reach=False)
            for _ in range(team_size)
        ]
        self.gk_arc: sdk.GoalkeeperArcSkill = sdk.GoalkeeperArcSkill(
            min_depth=18.0, max_depth=48.0, clear_on_reach=True,
            clear_tier=sdk.KICK_TIER_POWER, min_sprint_stamina_ratio=0.08,
        )

    def reset_for_new_match(self) -> None:
        self.last_tick = -1
        self.was_in_poss = False
        self.poss_lost_tick = -9999
        self.poss_won_tick = -9999
        self.opp_hold_ticks = 0
        self.primary_slot = SLOT_ST
        self.primary_hold_until = 0
        self.sp_taker_slot = -1
        self.sp_best_dist = 1e9
        self.sp_stall_ticks = 0


def _assign_hold(
    runner: sdk.TeamSkillRunner,
    ctx: MatchCtx,
    slot: int,
    tx: float,
    ty: float,
    *,
    deadband: float = 16.0,
    sprint_dist: float = 0.0,
    min_stam: float = 0.42,
) -> None:
    sk = ctx.hold_pool[slot]
    sk.tx = tx
    sk.ty = ty
    sk.deadband = deadband
    sk.sprint_dist = sprint_dist
    sk.min_sprint_stamina_ratio = min_stam
    if runner.active[slot] is not sk:
        runner.set_skill(slot, sk, reset=True)


def _assign_offside_run(
    runner: sdk.TeamSkillRunner,
    ctx: MatchCtx,
    slot: int,
    tx: float,
    ty: float,
    *,
    margin: float = 14.0,
    arrive_radius: float = 12.0,
    sprint: bool = False,
    min_stam: float = 0.38,
) -> None:
    sk = ctx.offside_pool[slot]
    sk.target_x = tx
    sk.target_y = ty
    sk.margin = margin
    sk.arrive_radius = arrive_radius
    sk.sprint = sprint
    sk.min_sprint_stamina_ratio = min_stam
    if runner.active[slot] is not sk:
        runner.set_skill(slot, sk, reset=True)


def _assign_barrier(
    runner: sdk.TeamSkillRunner,
    ctx: MatchCtx,
    slot: int,
    tx: float,
    ty: float,
) -> None:
    sk = ctx.barrier_pool[slot]
    sk.target_x = tx
    sk.target_y = ty
    if runner.active[slot] is not sk:
        runner.set_skill(slot, sk, reset=True)


def _assign_jockey(
    runner: sdk.TeamSkillRunner,
    ctx: MatchCtx,
    slot: int,
    *,
    offset: float = 40.0,
    sprint: bool = True,
    min_stam: float = 0.24,
) -> None:
    sk = ctx.jockey_pool[slot]
    sk.offset = offset
    sk.sprint = sprint
    sk.min_sprint_stamina_ratio = min_stam
    if runner.active[slot] is not sk:
        runner.set_skill(slot, sk, reset=True)


def _assign_intercept(
    runner: sdk.TeamSkillRunner,
    ctx: MatchCtx,
    slot: int,
    *,
    sprint: bool = False,
    min_stam: float = 0.26,
) -> None:
    sk = ctx.intercept_pool[slot]
    sk.sprint = sprint
    sk.min_sprint_stamina_ratio = min_stam
    if runner.active[slot] is not sk:
        runner.set_skill(slot, sk, reset=True)


def _eval_outdoor_shot(
    p: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    pred: sdk.BallPredictor,
    tier: int,
    opp_gk_slot: int,
    opp_gk_y: float,
) -> tuple[bool, int, float, float]:
    """Evaluate straight and curved outdoor shots using `BallPredictor.predict_outdoor_shot`."""
    b = state.ball
    bx, by, bvx, bvy, bo = b.x, b.y, b.vx, b.vy, b.omega
    attrs = p.attributes
    opps = state.opp_players
    mouth_lim = cfg.goal_half_height - sdk.BALL_RADIUS - 3.0

    best_found = False
    best_curve = 0
    best_cy = 0.0
    best_score = -1e9

    cands = _CURVE_CANDS_FULL if (bx > 780.0 and cfg.batch_elapsed_ms() < 3.5) else _CURVE_CANDS_LONG
    max_t = 72 if bx > 780.0 else 84
    for curve in cands:
        nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
            p.x, p.y, bx, by, bvx, bvy, bo,
            tier=tier, curve=curve, stamina=p.stamina, attrs=attrs,
            stamina_enabled=cfg.stamina_enabled,
            variable_kick_enabled=cfg.variable_kick_enabled,
            curve_shots_enabled=cfg.curve_shots_enabled,
            player_stats_enabled=cfg.player_stats_enabled,
            kick_power_mults=cfg.kick_power_mults,
            kick_spin_carryover=cfg.kick_spin_carryover,
            max_curve_stamina_cost=cfg.max_curve_stamina_cost,
        )
        if nvx <= 2.3:
            continue

        hit, _, cross_y, cross_t, min_clr = pred.predict_outdoor_shot(
            bx, by, nvx, nvy, nomega, opps,
            stride=3, max_ticks=max_t, obstacle_radius=12.0, exclude_slot=opp_gk_slot,
        )
        if not hit or min_clr < 0.0:
            continue

        gk_sep = abs(cross_y - opp_gk_y)
        post_margin = mouth_lim - abs(cross_y)
        if post_margin < 0.0 or (cross_t > 14 and gk_sep < 30.0):
            continue
        sc = gk_sep * 1.5 + min(post_margin, 32.0) * 0.6 + min(min_clr, 40.0) * 0.35 - cross_t * 1.65 - abs(curve) * 0.06
        if sc > best_score:
            best_score = sc
            best_found = True
            best_curve = curve
            best_cy = cross_y

    return best_found, best_curve, best_cy, best_score


def _choose_best_pass(
    kicker: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    offside_line: float,
    exempt_offside: bool,
    *,
    allow_backward: bool = True,
    min_gain_x: float = -220.0,
    rest_mode: bool = False,
    vertical_priority: bool = False,
) -> tuple[float, float, int, float]:
    """Choose best pass target `(tx, ty, kick_tier, score)` respecting offside & OOB."""
    bx, by = state.ball.x, state.ball.y
    pw, ph = cfg.pitch_half_width, cfg.pitch_half_height
    opps = state.opp_players
    onside_limit = max(bx - 1.0, offside_line - 10.0)

    best_score = -1e9
    best_tx = bx + 180.0
    best_ty = by * 0.5
    best_tier = sdk.KICK_TIER_MEDIUM

    for tm in state.my_players:
        if tm.slot == kicker.slot or tm.slot == SLOT_GK:
            continue
        if not exempt_offside and tm.x > onside_limit:
            continue
        gain_x = tm.x - bx
        if gain_x < min_gain_x:
            continue
        if not allow_backward and gain_x < 25.0:
            continue

        lead = 13.0 if (vertical_priority and bx < 450.0 and gain_x > 160.0) else (10.0 if vertical_priority else 7.0)
        tx = _clamp(tm.x + tm.vx * lead + (28.0 if gain_x > 60.0 else 0.0), -pw + 90.0, pw - 70.0)
        ty = _clamp(tm.y + tm.vy * lead, -ph + 75.0, ph - 75.0)
        if not exempt_offside and tx > onside_limit:
            tx = onside_limit

        dist = _HYPOT(tx - bx, ty - by)
        if dist < 75.0 or dist > 960.0:
            continue

        min_opp_d2 = 1e9
        for o in opps:
            ox = o.x - tx
            oy = o.y - ty
            d2 = ox * ox + oy * oy
            if d2 < min_opp_d2:
                min_opp_d2 = d2
        min_opp_d = _SQRT(min_opp_d2)

        box_bonus = 115.0 if (tx > 700.0 and abs(ty) < 250.0) else 0.0
        cutback_bonus = 210.0 if (bx > 800.0 and abs(by) > 195.0 and tx > 860.0 and abs(ty) < 205.0) else 0.0
        switch_bonus = 75.0 if (abs(ty - by) > 290.0 and min_opp_d > 200.0 and gain_x > -70.0) else 0.0
        vert_bonus = 65.0 if (vertical_priority and gain_x > 160.0 and min_opp_d > 140.0) else 0.0
        rest_bonus = 55.0 if (rest_mode and dist < 380.0 and min_opp_d > 175.0) else 0.0
        gain_w = 0.62 if vertical_priority else (0.28 if rest_mode else 0.48)

        pre_sc = (
            gain_x * gain_w
            + min(min_opp_d, 240.0) * 0.92
            + box_bonus + cutback_bonus + switch_bonus + vert_bonus + rest_bonus + 140.0
        )
        if pre_sc <= best_score:
            continue

        clr = sdk.lane_min_clearance(bx, by, tx, ty, opps, radius=24.0, pad=36.0)
        min_clr_req = 0.5 if cutback_bonus > 0.0 else 3.0
        if clr < min_clr_req:
            continue

        sc = (
            gain_x * gain_w
            + min(clr, 95.0) * 1.40
            + min(min_opp_d, 240.0) * 0.92
            + box_bonus + cutback_bonus + switch_bonus + vert_bonus + rest_bonus
            - abs(ty) * 0.03
        )
        if dist > 620.0:
            sc -= (dist - 620.0) * 0.14

        if sc > best_score:
            best_score = sc
            best_tx = tx
            best_ty = ty
            if dist < 240.0:
                best_tier = sdk.KICK_TIER_SOFT
            elif dist < 440.0:
                best_tier = sdk.KICK_TIER_MEDIUM
            elif dist < 690.0:
                best_tier = sdk.KICK_TIER_STANDARD
            else:
                best_tier = sdk.KICK_TIER_POWER

    return best_tx, best_ty, best_tier, best_score


def _pick_unobstructed_taker(state: sdk.CanonicalState, sx: float, sy: float) -> int:
    """Pick closest outfielder not blocked by the opponent 165u barrier wall."""
    opps = state.opp_players
    best_slot = SLOT_CDM
    best_cost = 1e9
    for p in state.my_players:
        if p.slot == SLOT_GK:
            continue
        d = _HYPOT(p.x - sx, p.y - sy)
        clr = sdk.lane_min_clearance(p.x, p.y, sx, sy, opps, radius=24.0, pad=35.0)
        cost = d + (650.0 if clr < 2.0 else 0.0)
        if abs(p.y) > 635.0 and d > 60.0:
            cost += 300.0
        if cost < best_cost:
            best_cost = cost
            best_slot = p.slot
    return best_slot


def _formation_anchor(
    slot: int,
    bx: float,
    by: float,
    in_possession: bool,
    counter_pressing: bool,
    cfg: sdk.InitConfig,
) -> tuple[float, float]:
    """4-3-3 Gegenpressing zonal anchors: compact vertical block + aggressive high line."""
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    shift_y = by * 0.26

    if in_possession:
        # Compact 4-3-3 morphing to 2-3-5 / 3-2-5 with high rest defense behind the ball
        def_x = _clamp(bx - 300.0, -780.0, 180.0)
        mid_x = _clamp(bx - 115.0, -490.0, 540.0)
        att_x = _clamp(bx + 225.0, -120.0, pw - 105.0)
        ball_top = by < -40.0
        ball_bot = by > 40.0

        if slot == SLOT_LB:
            if ball_top:
                return _clamp(bx + 55.0, -450.0, 780.0), _clamp(-465.0 + shift_y * 0.3, -ph + 65.0, -270.0)
            return def_x, _clamp(-210.0 + shift_y * 0.35, -400.0, -65.0)
        if slot == SLOT_LCB:
            return def_x - 25.0, _clamp(-90.0 + shift_y * 0.4, -230.0, 110.0)
        if slot == SLOT_RCB:
            return def_x - 25.0, _clamp(90.0 + shift_y * 0.4, -110.0, 230.0)
        if slot == SLOT_RB:
            if ball_bot:
                return _clamp(bx + 55.0, -450.0, 780.0), _clamp(465.0 + shift_y * 0.3, 270.0, ph - 65.0)
            return def_x, _clamp(210.0 + shift_y * 0.35, 65.0, 400.0)
        if slot == SLOT_CDM:
            # Pivot + instant counter-press launchpad behind ball
            return _clamp(mid_x - 55.0, -620.0, 460.0), _clamp(by * 0.35, -210.0, 210.0)
        if slot == SLOT_LCM:
            if bx > 660.0 and not ball_top:
                return 915.0, -95.0  # Zone 14 pocket
            if ball_top:
                return _clamp(bx + 150.0, -280.0, 920.0), _clamp(-215.0 + shift_y * 0.25, -330.0, -85.0)
            return mid_x + 45.0, _clamp(-165.0 + shift_y * 0.35, -310.0, -40.0)
        if slot == SLOT_RCM:
            if bx > 660.0 and not ball_bot:
                return 915.0, 95.0  # Zone 14 pocket
            if ball_bot:
                return _clamp(bx + 150.0, -280.0, 920.0), _clamp(215.0 + shift_y * 0.25, 85.0, 330.0)
            return mid_x + 45.0, _clamp(165.0 + shift_y * 0.35, 40.0, 310.0)
        if slot == SLOT_LW:
            wy = -400.0 if by <= 130.0 else -115.0
            return (1080.0 if (bx > 760.0 and by > 130.0) else att_x), _clamp(wy + shift_y * 0.2, -ph + 70.0, -60.0)
        if slot == SLOT_ST:
            return _clamp(att_x + 75.0, -60.0, pw - 95.0), _clamp(by * 0.22, -145.0, 145.0)
        wy = 400.0 if by >= -130.0 else 115.0
        return (1080.0 if (bx > 760.0 and by < -130.0) else att_x), _clamp(wy + shift_y * 0.2, 60.0, ph - 70.0)

    # Out of possession: Counter-Press (compressed high block) vs Compact 4-1-4-1 / 4-3-3
    if counter_pressing:
        def_x = _clamp(bx - 245.0, -880.0, 220.0)
        mid_x = _clamp(def_x + 205.0, -610.0, 580.0)
        fwd_x = _clamp(max(mid_x + 215.0, bx + 80.0 if bx > 300.0 else -200.0), -200.0, pw - 110.0)
    else:
        def_x = _clamp(bx - 255.0, -940.0, 150.0)
        mid_x = _clamp(def_x + 215.0, -690.0, 480.0)
        fwd_x = _clamp(max(mid_x + 225.0, bx + 60.0 if bx > 450.0 else -280.0), -280.0, pw - 115.0)

    box_shift_y = by * 0.52 if bx < -350.0 else shift_y

    if slot == SLOT_LB:
        return def_x, _clamp(-295.0 + box_shift_y * 0.68, -ph + 65.0, -95.0)
    if slot == SLOT_LCB:
        return def_x, _clamp(-100.0 + box_shift_y * 0.62, -230.0, 50.0)
    if slot == SLOT_RCB:
        return def_x, _clamp(100.0 + box_shift_y * 0.62, -50.0, 230.0)
    if slot == SLOT_RB:
        return def_x, _clamp(295.0 + box_shift_y * 0.68, 95.0, ph - 65.0)
    if slot == SLOT_CDM:
        # Anchor screens Zone 14 / central channel at cruise pace
        if bx < -400.0:
            return _clamp(bx - 125.0, -950.0, -560.0), _clamp(by * 0.38, -120.0, 120.0)
        return _clamp(mid_x - 65.0, -760.0, 210.0), _clamp(by * 0.44, -180.0, 180.0)
    if slot == SLOT_LCM:
        if bx < -420.0 and by > 60.0:
            return _clamp(mid_x - 30.0, -820.0, -480.0), _clamp(-70.0 + by * 0.25, -180.0, 40.0)
        return mid_x + (30.0 if by < -60.0 else 0.0), _clamp(-185.0 + box_shift_y * 0.60, -ph + 85.0, -35.0)
    if slot == SLOT_RCM:
        if bx < -420.0 and by < -60.0:
            return _clamp(mid_x - 30.0, -820.0, -480.0), _clamp(70.0 + by * 0.25, -40.0, 180.0)
        return mid_x + (30.0 if by > 60.0 else 0.0), _clamp(185.0 + box_shift_y * 0.60, 35.0, ph - 85.0)
    if slot == SLOT_LW:
        return fwd_x, _clamp(-235.0 + shift_y * 0.48, -440.0, -55.0)
    if slot == SLOT_ST:
        return fwd_x + 45.0, _clamp(by * 0.35, -180.0, 180.0)
    return fwd_x, _clamp(235.0 + shift_y * 0.48, 55.0, 440.0)


class GegenpressingAgent(sdk.TeamAgent):
    """Composable `TeamAgent` executing 4-3-3 Gegenpressing via `sdk v1.0.0` skills."""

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
                ctx.reset_for_new_match()

    def _get_ctx(self, match_id: int, team_size: int) -> MatchCtx:
        ctx = self.ctxs.get(match_id)
        if ctx is None:
            ctx = MatchCtx(team_size)
            self.ctxs[match_id] = ctx
        return ctx

    def decide(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        pred: sdk.BallPredictor | None,
    ) -> None:
        if state.is_finished or state.is_goal_scored:
            return

        ctx = self._get_ctx(state.match_id, cfg.team_size)
        b = state.ball
        bx, by = b.x, b.y
        pw, ph, gh = cfg.pitch_half_width, cfg.pitch_half_height, cfg.goal_half_height
        offside_line = state.offside_line_x() if cfg.soccer_rules_enabled else pw
        low_budget = cfg.batch_elapsed_ms() > 5.5

        # Reset set-piece taker tracker when not in set piece
        if not (state.is_our_set_piece or state.is_opp_set_piece):
            ctx.sp_taker_slot = -1
            ctx.sp_best_dist = 1e9
            ctx.sp_stall_ticks = 0

        # Track opponent GK + closest opp to ball
        opp_gk_slot = 0
        opp_gk_x = -1e9
        opp_gk_y = 0.0
        closest_opp_d2 = 1e12
        for opp in state.opp_players:
            if opp.x > opp_gk_x:
                opp_gk_x = opp.x
                opp_gk_y = opp.y
                opp_gk_slot = opp.slot
            dx = opp.x - bx
            dy = opp.y - by
            d2 = dx * dx + dy * dy
            if d2 < closest_opp_d2:
                closest_opp_d2 = d2
        ctx.opp_gk_slot = opp_gk_slot
        ctx.opp_gk_x = opp_gk_x
        ctx.opp_gk_y = opp_gk_y
        closest_opp_dist = _SQRT(closest_opp_d2) if closest_opp_d2 < 1e11 else 999.0

        # --- KICKOFFS ---
        if state.is_our_kickoff:
            cdm = state.my_players[SLOT_CDM]
            runner.set_skill(SLOT_GK, ctx.gk_arc, reset=False)
            runner.set_skill(
                SLOT_ST,
                sdk.KickTowardSkill(
                    cdm.x, cdm.y, kick_tier=sdk.KICK_TIER_MEDIUM, align_dot=0.78, sprint=False, max_ticks=60
                ),
            )
            for p in state.my_players:
                if p.slot in (SLOT_GK, SLOT_ST):
                    continue
                rx, ry = _formation_anchor(p.slot, 0.0, 0.0, True, False, cfg)
                _assign_hold(runner, ctx, p.slot, rx, ry, deadband=16.0)
            return

        if state.is_opp_kickoff:
            runner.set_skill(SLOT_GK, ctx.gk_arc, reset=False)
            for p in state.my_players:
                if p.slot == SLOT_GK:
                    continue
                rx, ry = _formation_anchor(p.slot, 0.0, 0.0, False, False, cfg)
                _assign_hold(runner, ctx, p.slot, rx, ry, deadband=16.0)
            return

        # --- SET PIECES (ThrowInSkill, CornerKickSkill, GoalKickSkill, BarrierHoldSkill) ---
        if state.is_our_set_piece:
            self._decide_our_set_piece(state, cfg, runner, ctx, offside_line)
            return

        if state.is_opp_set_piece:
            runner.set_skill(SLOT_GK, ctx.gk_arc, reset=False)
            sx, sy = state.set_piece_spot_x, state.set_piece_spot_y
            for p in state.my_players:
                if p.slot == SLOT_GK:
                    continue
                rx, ry = _formation_anchor(p.slot, sx, sy, False, False, cfg)
                _assign_barrier(runner, ctx, p.slot, rx, ry)
            return

        # --- OPEN PLAY: Trajectory TTI Ranking ---
        n_pred = pred.count if (pred is not None and pred.count > 0) else 0
        best_out_slot = SLOT_ST
        best_out_tti = 999
        best_ix = bx
        best_iy = by
        second_out_slot = -1
        second_out_tti = 999
        gk_tti = 999
        gk_ix = bx
        gk_iy = by
        min_opp_tti = 999

        if n_pred > 0 and pred is not None and not low_budget:
            xs, ys = pred.xs, pred.ys
            idx_ref = 10 if n_pred >= 10 else n_pred
            ref_x, ref_y = xs[idx_ref], ys[idx_ref]

            # Top-3 closest non-flagged outfielders (avoids 11-player TTI overhead)
            m1_s = m2_s = m3_s = -1
            m1_d = m2_d = m3_d = 1e12
            for p in state.my_players:
                s = p.slot
                if s == SLOT_GK or p.is_offside_flagged:
                    continue
                d2 = (p.x - ref_x) ** 2 + (p.y - ref_y) ** 2
                if d2 < m1_d:
                    m3_d, m3_s = m2_d, m2_s
                    m2_d, m2_s = m1_d, m1_s
                    m1_d, m1_s = d2, s
                elif d2 < m2_d:
                    m3_d, m3_s = m2_d, m2_s
                    m2_d, m2_s = d2, s
                elif d2 < m3_d:
                    m3_d, m3_s = d2, s

            for slot in (m1_s, m2_s, m3_s):
                if slot < 0:
                    continue
                p = state.my_players[slot]
                hit = sdk.time_to_intercept_traj(
                    p.x, p.y, p.vx, p.vy, xs, ys, n_pred,
                    accel=p.effective_accel(p.stamina_ratio > 0.30), step=4,
                )
                if hit is not None:
                    t_hit, hx, hy = hit
                else:
                    t_hit = 140 + int(_HYPOT(xs[n_pred] - p.x, ys[n_pred] - p.y) * 0.25)
                    hx, hy = xs[n_pred], ys[n_pred]
                if t_hit < best_out_tti:
                    second_out_slot, second_out_tti = best_out_slot, best_out_tti
                    best_out_slot, best_out_tti, best_ix, best_iy = slot, t_hit, hx, hy
                elif second_out_slot < 0 or t_hit < second_out_tti:
                    second_out_slot, second_out_tti = slot, t_hit

            # GK sweeper TTI when ball is in defensive half
            if bx < -420.0:
                gk = state.my_players[SLOT_GK]
                hit_gk = sdk.time_to_intercept_traj(
                    gk.x, gk.y, gk.vx, gk.vy, xs, ys, n_pred,
                    accel=gk.effective_accel(gk.stamina_ratio > 0.25), step=3,
                )
                if hit_gk is not None:
                    gk_tti, gk_ix, gk_iy = hit_gk

            # Top-2 closest opponents
            o1_s = o2_s = -1
            o1_d = o2_d = 1e12
            for opp in state.opp_players:
                d2 = (opp.x - ref_x) ** 2 + (opp.y - ref_y) ** 2
                if d2 < o1_d:
                    o2_d, o2_s = o1_d, o1_s
                    o1_d, o1_s = d2, opp.slot
                elif d2 < o2_d:
                    o2_d, o2_s = d2, opp.slot
            for oslot in (o1_s, o2_s):
                if oslot < 0:
                    continue
                opp = state.opp_players[oslot]
                hit_o = sdk.time_to_intercept_traj(
                    opp.x, opp.y, opp.vx, opp.vy, xs, ys, n_pred,
                    accel=opp.effective_accel(opp.stamina_ratio > 0.30), step=4,
                )
                to_val = hit_o[0] if hit_o is not None else 140 + int(_HYPOT(xs[n_pred] - opp.x, ys[n_pred] - opp.y) * 0.25)
                if to_val < min_opp_tti:
                    min_opp_tti = to_val
        else:
            # Low-budget distance fallback
            best_d2 = 1e12
            sec_d2 = 1e12
            for p in state.my_players:
                if p.slot == SLOT_GK or p.is_offside_flagged:
                    continue
                d2 = (p.x - bx) ** 2 + (p.y - by) ** 2
                if d2 < best_d2:
                    sec_d2, second_out_slot = best_d2, best_out_slot
                    best_d2, best_out_slot = d2, p.slot
                elif d2 < sec_d2:
                    sec_d2, second_out_slot = d2, p.slot
            best_out_tti = int(_SQRT(best_d2) * 0.34)
            min_opp_tti = int(closest_opp_dist * 0.34)

        # Primary slot hysteresis (avoids jitter)
        cur_p = ctx.primary_slot
        if (
            0 < cur_p < cfg.team_size
            and not state.my_players[cur_p].is_offside_flagged
            and state.tick < ctx.primary_hold_until
        ):
            d_cur = _HYPOT(state.my_players[cur_p].x - bx, state.my_players[cur_p].y - by)
            d_best = _HYPOT(state.my_players[best_out_slot].x - bx, state.my_players[best_out_slot].y - by)
            if d_cur <= d_best + 42.0:
                primary_slot = cur_p
            else:
                primary_slot = best_out_slot
                ctx.primary_slot = primary_slot
                ctx.primary_hold_until = state.tick + 10
        else:
            primary_slot = best_out_slot
            ctx.primary_slot = primary_slot
            ctx.primary_hold_until = state.tick + 10

        p1 = state.my_players[primary_slot]
        dist_p1 = _HYPOT(p1.x - bx, p1.y - by)

        # Possession & 5-second Counter-Pressing State Machine
        opp_clear_ctrl = closest_opp_dist < 32.0 and (b.vx < -0.55 or (dist_p1 > 46.0 and closest_opp_dist < 30.0))
        opp_has_ctrl = closest_opp_dist < 40.0 and (b.vx < -0.25 or closest_opp_dist <= dist_p1 + 3.0)
        in_possession = (not opp_clear_ctrl) and (
            (not opp_has_ctrl and best_out_tti <= min_opp_tti + 2)
            or (state.last_touch_team == sdk.TEAM_RED and (min_opp_tti > 8 or (bx > 180.0 and dist_p1 < 56.0)))
        )

        if ctx.was_in_poss and not in_possession and bx > -360.0:
            ctx.poss_lost_tick = state.tick
        elif (not ctx.was_in_poss) and in_possession:
            ctx.poss_won_tick = state.tick
        ctx.was_in_poss = in_possession

        if not in_possession and opp_has_ctrl and bx > -150.0:
            ctx.opp_hold_ticks += 1
        else:
            ctx.opp_hold_ticks = 0

        counter_pressing = (not in_possession) and (0 <= (state.tick - ctx.poss_lost_tick) <= 300) and (bx > -420.0)
        stall_press = (not in_possession) and ctx.opp_hold_ticks >= 45

        # Specific Gegenpressing Triggers (never sprint aimlessly!)
        back_pass_cue = (not in_possession) and b.vx > 0.45 and bx > -120.0
        heavy_touch_cue = (not in_possession) and (2.2 < b.speed < 6.8) and closest_opp_dist > 34.0 and (best_out_tti <= min_opp_tti + 6)
        touchline_trap_cue = (not in_possession) and abs(by) > 395.0 and bx > -420.0
        def_danger_cue = (not in_possession) and (bx < -320.0)
        press_trigger = counter_pressing or back_pass_cue or heavy_touch_cue or touchline_trap_cue or stall_press

        # Team stamina average for Rest-With-Ball circulation check (own half / midfield only)
        stam_sum = 0.0
        for mp in state.my_players:
            if mp.slot != SLOT_GK:
                stam_sum += mp.stamina_ratio
        avg_stam = stam_sum / max(1, cfg.team_size - 1)
        vertical_window = (state.tick - ctx.poss_won_tick) <= 180
        rest_with_ball = in_possession and (bx < 200.0) and (avg_stam < 0.54) and not vertical_window

        # --- GOALKEEPER (GoalkeeperArcSkill + Sweeper-Keeper Intercept) ---
        gk = state.my_players[SLOT_GK]
        if (
            -1165.0 < bx < -520.0
            and abs(by) < 300.0
            and gk_tti + 3 <= min_opp_tti
            and gk_tti <= best_out_tti + 1
            and gk_tti < 38
            and gk_ix > gk.x - 4.0
        ):
            # Sweeper-keeper rushes out to intercept through ball & launch counter
            tx, ty, ptier, sc = _choose_best_pass(
                gk, state, cfg, offside_line, exempt_offside=state.is_offside_exempt_restart,
                allow_backward=False, min_gain_x=140.0, vertical_priority=True,
            )
            if sc < -1e6:
                tx, ty, ptier = -350.0, (-340.0 if gk_iy <= 0.0 else 340.0), sdk.KICK_TIER_POWER
            runner.set_skill(
                SLOT_GK,
                sdk.KickTowardSkill(
                    tx, ty, kick_tier=ptier, align_dot=0.72,
                    sprint=(gk_tti >= min_opp_tti - 7 and gk.stamina_ratio > 0.25), max_ticks=30,
                ),
            )
        else:
            if runner.active[SLOT_GK] is not ctx.gk_arc:
                runner.set_skill(SLOT_GK, ctx.gk_arc, reset=True)

        # --- PRIMARY PLAYER (Ball Carrier / Primary Presser / Jockey) ---
        if sdk.can_kick(p1.x, p1.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=p1.kick_cooldown):
            bits, crv = self._decide_on_ball_action(
                p1, state, cfg, pred, ctx, offside_line,
                in_possession=in_possession, opp_has_ctrl=opp_has_ctrl,
                closest_opp_dist=closest_opp_dist, low_budget=low_budget,
                vertical_window=vertical_window, rest_with_ball=rest_with_ball,
            )
            runner.set_raw(primary_slot, bits, crv, clear_skill=True)
        elif not in_possession and (bx < -260.0 or p1.x > bx + 4.0):
            # Goal-side jockey prevents ball-side escort trap when deep or caught ball-wrong-side
            use_sp1 = press_trigger or def_danger_cue or (dist_p1 > 40.0 and bx < -200.0)
            _assign_jockey(runner, ctx, primary_slot, offset=28.0, sprint=use_sp1, min_stam=0.22)
        elif in_possession:
            # Move behind ball along carry/attack vector to collect or strike cleanly
            if bx > 800.0 and abs(by) > 190.0:
                gx = min(pw - 65.0, max(bx + 35.0, pw - 135.0))
                gy = _clamp(by * 0.35, -105.0, 105.0)
            elif bx > 680.0 and abs(by) < 280.0:
                gx, gy = pw, (-105.0 if opp_gk_y >= 0.0 else 105.0)
            else:
                gx, gy = min(pw - 95.0, best_ix + 180.0), _clamp(best_iy, -ph + 115.0, ph - 115.0)
            dx, dy = gx - best_ix, gy - best_iy
            d = _HYPOT(dx, dy)
            ux, uy = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
            need_sp = (
                p1.stamina_ratio > 0.38
                and dist_p1 > 52.0
                and abs(best_out_tti - min_opp_tti) <= 5
                and min_opp_tti < 38
            )
            if dist_p1 < 64.0:
                bits, _ = _open_play_approach(
                    p1, bx, by, ux, uy, stage_dist=18.0, align_dot=0.95, sprint=need_sp,
                )
            else:
                bits = sdk.steer_to_point(
                    p1.x, p1.y, p1.vx, p1.vy,
                    best_ix - ux * 16.0, best_iy - uy * 16.0,
                    tvx=b.vx * 0.5, tvy=b.vy * 0.5, arrive_radius=2.0, sprint=need_sp,
                )
            runner.set_raw(primary_slot, bits, 0, clear_skill=True)
        else:
            # Press trigger chase using pooled InterceptBallSkill
            _assign_intercept(
                runner, ctx, primary_slot,
                sprint=(press_trigger or def_danger_cue), min_stam=0.26,
            )

        # --- COUNTER-PRESS COVER SHADOWS & SUPPORTING 9 OUTFIELDERS ---
        presser2_slot = -1
        presser3_slot = -1
        if not in_possession and (press_trigger or bx < -260.0):
            if second_out_slot > 0 and second_out_slot != primary_slot:
                presser2_slot = second_out_slot
            # Third presser only during active 5s counter-press or touchline trap in opp half
            if (counter_pressing or touchline_trap_cue) and bx > -120.0:
                best3_d = 1e9
                for p in state.my_players:
                    if p.slot in (SLOT_GK, primary_slot, presser2_slot) or p.slot in (SLOT_LCB, SLOT_RCB):
                        continue
                    d = _HYPOT(p.x - bx, p.y - by)
                    if d < best3_d and d < 360.0:
                        best3_d = d
                        presser3_slot = p.slot

        exempt_now = state.is_offside_exempt_restart
        onside_max = max(bx - 1.0, offside_line - 14.0)
        trap_step_up = 45.0 if back_pass_cue else 0.0

        for p in state.my_players:
            slot = p.slot
            if slot == SLOT_GK or slot == primary_slot:
                continue

            # Engine-flagged offside avoidance via OffsideSafeRunSkill
            if p.is_offside_flagged:
                rx, ry = _formation_anchor(slot, bx, by, in_possession, counter_pressing, cfg)
                _assign_offside_run(runner, ctx, slot, rx, ry, margin=22.0, sprint=False)
                continue

            # Presser 2 & 3: Cover shadows & touchline traps
            if slot == presser2_slot and not in_possession:
                if bx > 450.0 and slot == SLOT_ST:
                    # ST curving press to cut off GK-to-CB / central pivot lane
                    tx = _clamp(bx - 28.0, -pw + 120.0, pw - 90.0)
                    ty = _clamp(by * 0.58 + (opp_gk_y - by) * 0.15, -ph + 60.0, ph - 60.0)
                elif slot in (SLOT_LW, SLOT_RW) and abs(by) < 380.0 and bx > -150.0:
                    # Wingers angle inside-out to force opponent into touchline trap
                    side_sign = 1.0 if by >= 0.0 else -1.0
                    tx = _clamp(bx + 26.0, -pw + 120.0, pw - 90.0)
                    ty = _clamp(by - side_sign * 42.0, -ph + 50.0, ph - 50.0)
                else:
                    # Goal-side inside lane squeeze
                    gx_v = -pw * 0.7 - bx
                    gy_v = -by * 0.75
                    gd = _HYPOT(gx_v, gy_v)
                    nx, ny = (gx_v / gd, gy_v / gd) if gd > 1e-4 else (-1.0, 0.0)
                    tx = _clamp(bx + nx * 64.0, -pw + 90.0, pw - 90.0)
                    ty = _clamp(by + ny * 64.0, -ph + 50.0, ph - 50.0)
                sp2 = (counter_pressing or touchline_trap_cue or bx < -280.0) and p.stamina_ratio > 0.36
                if sdk.can_kick(p.x, p.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown):
                    kdx, kdy = bx - p.x, by - p.y
                    if not (kdx < -0.1 and abs(by + (kdy / kdx) * (-pw - bx)) < gh + 75.0):
                        runner.set_raw(slot, sdk.KICK_BITS_POWER if kdx > 0 else sdk.KICK_BITS_STANDARD, 0)
                        continue
                runner.set_raw(
                    slot,
                    sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, deadband=6.0, sprint=sp2),
                    0,
                    clear_skill=True,
                )
                continue

            if slot == presser3_slot and not in_possession:
                # Seal square pass / touchline escape route
                tx = _clamp(bx - 55.0, -pw + 120.0, pw - 110.0)
                ty = _clamp(by * 0.65, -ph + 70.0, ph - 70.0)
                sp3 = counter_pressing and p.stamina_ratio > 0.44 and _HYPOT(tx - p.x, ty - p.y) > 75.0
                _assign_hold(runner, ctx, slot, tx, ty, deadband=10.0, sprint_dist=(75.0 if sp3 else 0.0), min_stam=0.44)
                continue

            # Zonal anchors with high-line offside trap & stamina-smart movement
            rx, ry = _formation_anchor(slot, bx, by, in_possession, counter_pressing, cfg)
            if not in_possession and slot in (SLOT_LB, SLOT_LCB, SLOT_RCB, SLOT_RB):
                rx = _clamp(rx + trap_step_up, -1030.0, 120.0)
            if bx < -540.0 and slot in (SLOT_LB, SLOT_LCB, SLOT_RCB, SLOT_RB, SLOT_CDM):
                rx = min(rx, bx - 25.0)

            dist_anchor = _HYPOT(rx - p.x, ry - p.y)
            urgent_def = (
                not in_possession
                and p.stamina_ratio > 0.42
                and (
                    (bx < p.x - 95.0 and slot in (SLOT_LB, SLOT_LCB, SLOT_RCB, SLOT_RB, SLOT_CDM) and dist_anchor > 120.0)
                    or (bx < -360.0 and bx < p.x - 75.0 and slot in (SLOT_LCM, SLOT_RCM) and dist_anchor > 110.0)
                )
            )
            urgent_counter = (
                in_possession
                and not rest_with_ball
                and p.stamina_ratio > 0.36
                and (
                    (rx > p.x + 65.0 and slot in (SLOT_LW, SLOT_ST, SLOT_RW, SLOT_LCM, SLOT_RCM) and dist_anchor > 105.0)
                    or (b.vx > 1.8 and bx > 40.0 and slot in (SLOT_LW, SLOT_ST, SLOT_RW) and dist_anchor > 95.0)
                )
            )

            # Attacking runners use OffsideSafeRunSkill; defenders/rest players use HoldPositionSkill
            if in_possession and not exempt_now and slot in (SLOT_LCM, SLOT_RCM, SLOT_LW, SLOT_ST, SLOT_RW, SLOT_LB, SLOT_RB):
                margin_use = 10.0 if bx > 900.0 else 15.0
                if dist_anchor <= 14.0 and not p.is_offside_flagged and rx <= onside_max:
                    _assign_hold(runner, ctx, slot, rx, ry, deadband=16.0, sprint_dist=0.0)
                else:
                    _assign_offside_run(
                        runner, ctx, slot, rx, ry,
                        margin=margin_use, arrive_radius=12.0,
                        sprint=urgent_counter, min_stam=0.40,
                    )
            else:
                _assign_hold(
                    runner, ctx, slot, rx, ry,
                    deadband=16.0,
                    sprint_dist=(110.0 if (urgent_def or urgent_counter) else 0.0),
                    min_stam=0.42,
                )

            # Opportunistic off-ball 1-touch shot/clearance if ball passes across kick radius
            if sdk.can_kick(p.x, p.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown):
                if bx > 710.0 and (bx - p.x) > 2.0 and abs(by) < 230.0:
                    crv_open = -75 if opp_gk_y >= 0.0 else 75
                    runner.set_raw(slot, sdk.KICK_BITS_POWER, crv_open, clear_skill=False)
                elif (bx - p.x) > 4.0 and abs(by) < ph - 85.0:
                    runner.set_raw(slot, sdk.KICK_BITS_MEDIUM, 0, clear_skill=False)

    def _decide_on_ball_action(
        self,
        p1: sdk.PlayerView,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        pred: sdk.BallPredictor | None,
        ctx: MatchCtx,
        offside_line: float,
        *,
        in_possession: bool,
        opp_has_ctrl: bool,
        closest_opp_dist: float,
        low_budget: bool,
        vertical_window: bool,
        rest_with_ball: bool,
    ) -> tuple[int, int]:
        b = state.ball
        bx, by = b.x, b.y
        pw, ph, gh = cfg.pitch_half_width, cfg.pitch_half_height, cfg.goal_half_height
        kdx, kdy = bx - p1.x, by - p1.y
        kd = _HYPOT(kdx, kdy)
        knx, kny = (kdx / kd, kdy / kd) if kd > 1e-4 else (1.0, 0.0)

        # 1. Defensive tackle / safe clearance
        if not in_possession:
            would_hit_own = kdx < -0.1 and abs(by + (kdy / kdx) * (-pw - bx)) < (gh + 75.0)
            if not would_hit_own and (opp_has_ctrl or closest_opp_dist < 48.0 or bx < -320.0):
                return (sdk.KICK_BITS_POWER if knx > 0.0 else sdk.KICK_BITS_STANDARD), 0
            if would_hit_own:
                gx, gy = -pw - bx, -by
                gd = _HYPOT(gx, gy)
                gnx, gny = (gx / gd, gy / gd) if gd > 1e-4 else (-1.0, 0.0)
                bits = sdk.steer_to_point(
                    p1.x, p1.y, p1.vx, p1.vy,
                    bx + b.vx * 3.0 + gnx * 16.0, by + b.vy * 3.0 + gny * 16.0,
                    arrive_radius=1.5, sprint=(p1.stamina_ratio > 0.25),
                )
                return bits, 0

        # 2. Curved & straight outdoor finishing via BallPredictor.predict_outdoor_shot
        shot_min_x = 370.0 if ctx.opp_gk_x < (pw - 75.0) else 490.0
        if bx > shot_min_x and pred is not None and not low_budget:
            shot_tier = sdk.KICK_TIER_POWER if p1.stamina_ratio > 0.28 else sdk.KICK_TIER_STANDARD
            if knx > 0.15 or (bx > 760.0 and abs(by) < 280.0 and closest_opp_dist > 36.0):
                found, crv, cross_y, _ = _eval_outdoor_shot(
                    p1, state, cfg, pred, shot_tier, ctx.opp_gk_slot, ctx.opp_gk_y
                )
                if found:
                    if knx > 0.15:
                        return sdk.make_input(sdk.INPUT_KICK, kick_tier=shot_tier), crv
                    bits, ready = _open_play_approach(
                        p1, bx, by, pw - bx, cross_y - by,
                        stage_dist=18.0, align_dot=0.75, sprint=False,
                    )
                    if ready:
                        return sdk.make_input(sdk.INPUT_KICK, kick_tier=shot_tier), crv
                    return bits, 0

                if bx > 840.0 and abs(by) < 225.0 and knx > 0.28:
                    proj_y = by + (kny / knx) * (pw - bx)
                    if abs(proj_y) < gh - 14.0:
                        gk_clr = sdk.segment_circle_clearance(
                            bx, by, pw, proj_y, ctx.opp_gk_x, ctx.opp_gk_y, 22.0
                        )
                        if gk_clr > 4.5:
                            crv = -85 if proj_y <= ctx.opp_gk_y else 85
                            return sdk.make_input(sdk.INPUT_KICK, kick_tier=shot_tier), crv

            # Curled far-post corner staging inside Zone 14 / penalty box
            if bx > 700.0 and abs(by) < 275.0 and closest_opp_dist > 28.0:
                c_top, c_bot = -gh + 24.0, gh - 24.0
                clr_top = sdk.lane_min_clearance(bx, by, pw, c_top, state.opp_players, radius=17.0, pad=14.0)
                clr_bot = sdk.lane_min_clearance(bx, by, pw, c_bot, state.opp_players, radius=17.0, pad=14.0)
                if ctx.opp_gk_y > 16.0:
                    best_ty, best_clr = (c_top, clr_top) if clr_top >= 3.0 else (c_bot, clr_bot)
                elif ctx.opp_gk_y < -16.0:
                    best_ty, best_clr = (c_bot, clr_bot) if clr_bot >= 3.0 else (c_top, clr_top)
                else:
                    best_ty, best_clr = (c_top, clr_top) if clr_top >= clr_bot else (c_bot, clr_bot)
                if best_clr > 3.0:
                    bits, ready = _open_play_approach(
                        p1, bx, by, pw - bx, best_ty - by,
                        stage_dist=18.0, align_dot=0.72, sprint=False,
                    )
                    if ready:
                        crv = -85 if best_ty <= ctx.opp_gk_y else 85
                        return sdk.make_input(sdk.INPUT_KICK, kick_tier=shot_tier), crv
                    return bits, 0

        # 3. Vertical Counter Pass vs. Cutback vs. Rest-With-Ball Circulation
        allow_back = rest_with_ball or (bx > 350.0) or (closest_opp_dist < 58.0)
        min_gx = -200.0 if rest_with_ball else (-45.0 if bx > 200.0 else -65.0)
        tx, ty, ptier, pscore = _choose_best_pass(
            p1, state, cfg, offside_line, exempt_offside=state.is_offside_exempt_restart,
            allow_backward=allow_back, min_gain_x=min_gx,
            rest_mode=rest_with_ball, vertical_priority=(vertical_window or bx >= 120.0),
        )
        ahead_opp_d = 999.0
        for o in state.opp_players:
            if o.x > bx - 15.0 and abs(o.y - by) < 115.0:
                d_o = _HYPOT(o.x - bx, o.y - by)
                if d_o < ahead_opp_d:
                    ahead_opp_d = d_o

        under_pressure = closest_opp_dist < 72.0
        open_ahead = ahead_opp_d > 125.0 and bx < 930.0 and abs(by) < ph - 90.0
        is_box_cutback = bx > 800.0 and abs(by) > 195.0 and tx > 860.0 and abs(ty) < 205.0
        pass_thresh = 115.0 if (bx > 720.0 and not under_pressure) else (70.0 if rest_with_ball else 84.0)
        should_pass = (
            (is_box_cutback and pscore > 35.0)
            or (pscore > pass_thresh and (under_pressure or rest_with_ball or not open_ahead or tx > bx + 100.0))
            or (bx < -720.0 and pscore > 10.0)
            or (bx > 820.0 and abs(by) > 205.0 and pscore > 35.0)
            or (bx > 700.0 and tx > 860.0 and abs(ty) < 165.0 and pscore > 40.0)
        )
        if should_pass:
            dx, dy = tx - bx, ty - by
            d = _HYPOT(dx, dy)
            ux, uy = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
            dot_now = knx * ux + kny * uy
            if dot_now >= 0.68 or (under_pressure and dot_now >= 0.42 and knx > 0.10):
                return sdk.make_input(sdk.INPUT_KICK, kick_tier=ptier), 0
            bits, ready = _open_play_approach(
                p1, bx, by, ux, uy, stage_dist=18.0, align_dot=(0.66 if is_box_cutback else 0.72), sprint=False,
            )
            if ready:
                bits |= sdk.make_input(sdk.INPUT_KICK, kick_tier=ptier)
            return bits, 0

        if under_pressure and bx < -200.0 and knx > 0.20:
            return sdk.KICK_BITS_POWER, 0

        # 4. Controlled dribble / drive diagonally into scoring pocket away from corner/sideline OOB
        if bx > 800.0 and abs(by) > 190.0:
            carry_x = min(pw - 65.0, max(bx + 35.0, pw - 135.0))
            carry_y = _clamp(by * 0.35, -105.0, 105.0)
        elif bx > 830.0:
            carry_x, carry_y = pw, _clamp(by * 0.32, -85.0, 85.0)
        else:
            carry_x, carry_y = min(pw - 80.0, bx + 150.0), _clamp(by, -ph + 120.0, ph - 120.0)
        dx, dy = carry_x - bx, carry_y - by
        d = _HYPOT(dx, dy)
        ux, uy = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
        dot_carry = knx * ux + kny * uy
        if b.speed < 4.2 and dot_carry > 0.65:
            bits = sdk.steer_to_point(
                p1.x, p1.y, p1.vx, p1.vy, bx + b.vx * 2.0, by + b.vy * 2.0,
                tvx=b.vx, tvy=b.vy, sprint=False,
            ) | sdk.KICK_BITS_SOFT
            return bits, 0
        if dot_carry > 0.30:
            return sdk.steer_to_point(
                p1.x, p1.y, p1.vx, p1.vy,
                bx - ux * 12.0 + b.vx * 2.0, by - uy * 12.0 + b.vy * 2.0,
                tvx=b.vx * 0.5, tvy=b.vy * 0.5, sprint=False,
            ), 0
        bits, _ = _open_play_approach(
            p1, bx, by, ux, uy, stage_dist=17.0, align_dot=0.95, sprint=False,
        )
        return bits, 0

    def _decide_our_set_piece(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        ctx: MatchCtx,
        offside_line: float,
    ) -> None:
        kind = state.set_piece_kind
        sx, sy = state.set_piece_spot_x, state.set_piece_spot_y
        pw, ph = cfg.pitch_half_width, cfg.pitch_half_height

        # 1. Goal Kick (slot 0 GK via GoalKickSkill)
        if kind == sdk.SET_PIECE_GOAL_KICK:
            gk = state.my_players[SLOT_GK]
            if not isinstance(runner.active[SLOT_GK], sdk.GoalKickSkill):
                tx, ty, tier, sc = _choose_best_pass(
                    gk, state, cfg, offside_line, exempt_offside=True,
                    allow_backward=False, min_gain_x=260.0,
                )
                if sc < 40.0:
                    tx = -520.0
                    ty = -410.0 if sy <= 0.0 else 410.0
                    tier = sdk.KICK_TIER_POWER
                runner.set_skill(SLOT_GK, sdk.GoalKickSkill(tx, ty, kick_tier=tier, wait_ticks=8))

            for p in state.my_players:
                if p.slot == SLOT_GK:
                    continue
                if p.slot in (SLOT_LB, SLOT_RB):
                    rx, ry = -840.0, (-415.0 if p.slot == SLOT_LB else 415.0)
                elif p.slot in (SLOT_LCB, SLOT_RCB):
                    rx, ry = -880.0, (-155.0 if p.slot == SLOT_LCB else 155.0)
                elif p.slot == SLOT_CDM:
                    rx, ry = -690.0, (-90.0 if sy < 0.0 else 90.0)
                else:
                    rx, ry = _formation_anchor(p.slot, -760.0, sy, True, False, cfg)
                _assign_hold(runner, ctx, p.slot, rx, ry, deadband=16.0)
            return

        # Keep GK in position during non-GoalKick set pieces
        runner.set_skill(SLOT_GK, ctx.gk_arc, reset=False)

        # Unobstructed taker selection with stall-reselection
        cur = ctx.sp_taker_slot
        if cur > 0:
            cur_p = state.my_players[cur]
            cur_d = _HYPOT(cur_p.x - sx, cur_p.y - sy)
            if cur_d < ctx.sp_best_dist - 1.2:
                ctx.sp_best_dist = cur_d
                ctx.sp_stall_ticks = 0
            else:
                ctx.sp_stall_ticks += 1
            cur_clr = sdk.lane_min_clearance(
                cur_p.x, cur_p.y, sx, sy, state.opp_players, radius=22.0, pad=30.0
            )
            if (cur_d > 55.0 and cur_clr < 0.0) or ctx.sp_stall_ticks > 40:
                new_slot = _pick_unobstructed_taker(state, sx, sy)
                if new_slot != cur:
                    ctx.sp_taker_slot = new_slot
                    np = state.my_players[new_slot]
                    ctx.sp_best_dist = _HYPOT(np.x - sx, np.y - sy)
                    ctx.sp_stall_ticks = 0
                    runner.clear_slot(cur)
        else:
            ctx.sp_taker_slot = _pick_unobstructed_taker(state, sx, sy)
            tp = state.my_players[ctx.sp_taker_slot]
            ctx.sp_best_dist = _HYPOT(tp.x - sx, tp.y - sy)
            ctx.sp_stall_ticks = 0

        taker_slot = ctx.sp_taker_slot
        taker = state.my_players[taker_slot]

        # 2. Corner Kick (CornerKickSkill with driven inswinging Magnus delivery to box)
        if kind == sdk.SET_PIECE_CORNER_KICK:
            if not isinstance(runner.active[taker_slot], sdk.CornerKickSkill):
                tx, ty, tier, sc = _choose_best_pass(
                    taker, state, cfg, offside_line, exempt_offside=True,
                    allow_backward=True, min_gain_x=-300.0,
                )
                if sc < 95.0 or tx < 940.0:
                    tx, ty, tier = pw - 145.0, (45.0 if sy < 0.0 else -45.0), sdk.KICK_TIER_POWER
                else:
                    tier = sdk.KICK_TIER_POWER if tier in (sdk.KICK_TIER_MEDIUM, sdk.KICK_TIER_SOFT) else tier
                runner.set_skill(
                    taker_slot,
                    sdk.CornerKickSkill(tx, ty, kick_tier=tier, curve=None, align_dot=0.80),
                )
            corner_targets = {
                SLOT_LB: (490.0, -240.0),
                SLOT_LCB: (530.0, 0.0),
                SLOT_RCB: (680.0, 140.0),
                SLOT_RB: (500.0, 240.0),
                SLOT_LCM: (935.0, -135.0),
                SLOT_CDM: (870.0, 0.0),
                SLOT_RCM: (935.0, 135.0),
                SLOT_LW: (1085.0, -85.0),
                SLOT_ST: (1065.0, 0.0),
                SLOT_RW: (1085.0, 85.0),
            }
            for p in state.my_players:
                if p.slot == SLOT_GK or p.slot == taker_slot:
                    continue
                rx, ry = corner_targets[p.slot]
                _assign_hold(runner, ctx, p.slot, rx, ry, deadband=15.0)
            return

        # 3. Throw-In (ThrowInSkill)
        if kind == sdk.SET_PIECE_THROW_IN:
            if not isinstance(runner.active[taker_slot], sdk.ThrowInSkill):
                def_third = sx < -350.0
                tx, ty, tier, sc = _choose_best_pass(
                    taker, state, cfg, offside_line, exempt_offside=True,
                    allow_backward=not def_third,
                    min_gain_x=(40.0 if def_third else -250.0),
                )
                if sc < -1e6:
                    if def_third:
                        tx = _clamp(sx + 280.0, -pw + 120.0, pw - 120.0)
                        ty = sy * 0.70
                        tier = sdk.KICK_TIER_STANDARD
                    else:
                        tx = _clamp(sx + 180.0, -pw + 120.0, pw - 120.0)
                        ty = 0.0 if abs(sy) > 300.0 else -sy * 0.5
                        tier = sdk.KICK_TIER_MEDIUM
                runner.set_skill(taker_slot, sdk.ThrowInSkill(tx, ty, kick_tier=tier, align_dot=0.82))

            for p in state.my_players:
                if p.slot == SLOT_GK or p.slot == taker_slot:
                    continue
                rx, ry = _formation_anchor(p.slot, sx, sy, True, False, cfg)
                if p.slot in (SLOT_LW, SLOT_RW):
                    rx = _clamp(sx + 220.0, -400.0, pw - 140.0)
                    ry = _clamp(sy * 0.65 + (140.0 if sy < 0.0 else -140.0), -ph + 90.0, ph - 90.0)
                elif p.slot == SLOT_ST:
                    rx = _clamp(sx + 320.0, -200.0, pw - 140.0)
                    ry = _clamp(sy * 0.35, -220.0, 220.0)
                _assign_hold(runner, ctx, p.slot, rx, ry, deadband=16.0)
            return

        # 4. Offside Free Kick (SetPieceApproachSkill + OffsideSafeRunSkill support)
        if not isinstance(runner.active[taker_slot], sdk.SetPieceApproachSkill):
            tx, ty, tier, sc = _choose_best_pass(
                taker, state, cfg, offside_line, exempt_offside=False,
                allow_backward=True, min_gain_x=-150.0,
            )
            if sc < -1e6:
                tx = _clamp(sx + 260.0, -pw + 150.0, pw - 150.0)
                ty = _clamp(sy * 0.5, -ph + 120.0, ph - 120.0)
                tier = sdk.KICK_TIER_STANDARD
            runner.set_skill(taker_slot, sdk.SetPieceApproachSkill(tx, ty, kick_tier=tier, align_dot=0.82))

        for p in state.my_players:
            if p.slot == SLOT_GK or p.slot == taker_slot:
                continue
            rx, ry = _formation_anchor(p.slot, sx, sy, True, False, cfg)
            _assign_offside_run(runner, ctx, p.slot, rx, ry, margin=18.0, sprint=False)


if __name__ == "__main__":
    sdk.validate_roster(ROSTER, team_size=11)
    sdk.run_team_agent(GegenpressingAgent())
