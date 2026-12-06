#!/usr/bin/env python3
"""Oranje Diamond FC (team_04) — HaxBall Tournament v9 11v11 Outdoor Soccer Bot.

Tactical Archetype: 4. Total Football (Fluid Positional Interchange)
Formation: 3-4-3 Diamond (3 CBs, 1 CDM, 2 Wide Midfielders, 1 CAM, 3 Forwards)

Built on `sdk/haxball_sdk.py` (`v1.0.0`) using `TeamAgent`, `TeamSkillRunner`,
`run_team_agent`, `BallPredictor.predict_outdoor_shot`, `batch_time_to_intercept_traj`,
and all 7 physics-verified 11v11 skills (`GoalkeeperArcSkill`, `GoalKickSkill`,
`ThrowInSkill`, `CornerKickSkill`, `BarrierHoldSkill`, `OffsideSafeRunSkill`,
`ShotLineJockeySkill`) plus `HoldPositionSkill`, `MoveToPointSkill`,
`InterceptBallSkill`, and `SetPieceApproachSkill`.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

_SDK_DIR = str(Path(__file__).resolve().parents[3] / "sdk")
if _SDK_DIR not in sys.path:
    sys.path.insert(0, _SDK_DIR)

import haxball_sdk as sdk  # noqa: E402

TEAM_NAME = "Oranje Diamond FC"

# 11-slot 3-4-3 Diamond Total Football roster (all rows in [-1.0, 1.0], sum == 0.0).
# Slots map cleanly to native 11v11 kickoff spawns:
#   0: GK  (-1056,    0)
#   1: LCB (-768,  -372)   2: CCB (-768,  -132)   3: CDM (-768, +132)   4: RCB (-768, +372)
#   5: LM  (-456,  -276)   6: CAM (-456,     0)   7: RM  (-456, +276)
#   8: LW  (-216,  -300)   9: ST  (-216,     0)  10: RW  (-216, +300)
ROSTER: list[dict[str, float]] = [
    # 0 GK: Cruising Speed > Finesse > Speed > Stamina Regen (sweeping & shot-stopping)
    {"cruise": 0.90, "finesse": 0.43, "sprint": 0.42, "regen": -1.00, "kick": 0.25, "stamina": -1.00},
    # 1 LCB: Finesse > Cruising Speed > Speed > Stamina Regen
    {"finesse": 0.65, "cruise": 0.55, "sprint": 0.30, "regen": -1.00, "kick": 0.50, "stamina": -1.00},
    # 2 CCB: Cruising Speed > Finesse > Speed > Stamina Regen
    {"cruise": 0.80, "finesse": 0.35, "sprint": 0.30, "regen": -1.00, "kick": 0.55, "stamina": -1.00},
    # 3 CDM: Cruising Speed > Finesse > Stamina Regen > Speed
    {"cruise": 0.80, "finesse": 0.20, "regen": -0.20, "sprint": -0.30, "kick": 0.50, "stamina": -1.00},
    # 4 RCB: Finesse > Cruising Speed > Speed > Stamina Regen
    {"finesse": 0.65, "cruise": 0.55, "sprint": 0.30, "regen": -1.00, "kick": 0.50, "stamina": -1.00},
    # 5 LM: Stamina Regen > Cruising Speed > Finesse > Speed
    {"regen": 0.55, "cruise": 0.50, "finesse": 0.05, "sprint": -0.20, "kick": 0.10, "stamina": -1.00},
    # 6 CAM: Finesse > Cruising Speed > Stamina Regen > Speed (Pre-DE 1-slot upgrade: 6.32 Zone-14 cannon)
    {"finesse": 0.55, "cruise": 0.45, "regen": -0.20, "sprint": -0.40, "kick": 0.60, "stamina": -1.00},
    # 7 RM: Stamina Regen > Cruising Speed > Finesse > Speed
    {"regen": 0.55, "cruise": 0.50, "finesse": 0.05, "sprint": -0.20, "kick": 0.10, "stamina": -1.00},
    # 8 LW: Finesse > Speed > Cruising Speed > Stamina Regen
    {"finesse": 0.60, "sprint": 0.55, "cruise": 0.40, "regen": -1.00, "kick": 0.45, "stamina": -1.00},
    # 9 ST: Finesse > Cruising Speed > Speed > Stamina Regen (Mid-Season 1-slot upgrade: 6.87 kick cannon)
    {"finesse": 0.50, "cruise": 0.40, "sprint": 0.25, "regen": -1.00, "kick": 0.85, "stamina": -1.00},
    # 10 RW: Finesse > Speed > Cruising Speed > Stamina Regen
    {"finesse": 0.60, "sprint": 0.55, "cruise": 0.40, "regen": -1.00, "kick": 0.45, "stamina": -1.00},
]

_HYPOT = math.hypot
_SQRT = math.sqrt
_KICK_RANGE = sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + sdk.KICK_MARGIN
_CURVE_CANDS = (0, -65, 65, -90, 90)
_PRED_TICKS = 48

# Outfield role indices 0..9 correspond to default home slots 1..10:
# 0:LCB, 1:CCB, 2:CDM, 3:RCB, 4:LM, 5:CAM, 6:RM, 7:LW, 8:ST, 9:RW
_ROLE_LCB = 0
_ROLE_CCB = 1
_ROLE_CDM = 2
_ROLE_RCB = 3
_ROLE_LM = 4
_ROLE_CAM = 5
_ROLE_RM = 6
_ROLE_LW = 7
_ROLE_ST = 8
_ROLE_RW = 9


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


class MatchBrain:
    """Per-match zero-alloc tactical state for Total Football rotations & set pieces."""

    __slots__ = (
        "primary_slot",
        "primary_hold_until",
        "control_ema",
        "role_of_slot",
        "last_rotate_tick",
        "prev_phase",
        "sp_taker_slot",
        "sp_start_tick",
        "sp_best_dist",
        "sp_stall_ticks",
        "role_xs",
        "role_ys",
        "slot_order",
        # Reusable skill pools per slot to eliminate per-tick allocations
        "gk_arc_skill",
        "hold_skills",
        "offside_skills",
        "barrier_skills",
        "jockey_skills",
        "intercept_skills",
    )

    def __init__(self, team_size: int) -> None:
        self.primary_slot: int = 9
        self.primary_hold_until: int = 0
        self.control_ema: float = 0.0
        self.role_of_slot: list[int] = [i - 1 for i in range(team_size)]
        self.last_rotate_tick: int = -100
        self.prev_phase: int = -1
        self.sp_taker_slot: int = -1
        self.sp_start_tick: int = -1
        self.sp_best_dist: float = 1e9
        self.sp_stall_ticks: int = 0
        self.role_xs: list[float] = [0.0] * 10
        self.role_ys: list[float] = [0.0] * 10
        self.slot_order: list[int] = [0] * 10

        self.gk_arc_skill = sdk.GoalkeeperArcSkill(
            min_depth=18.0, max_depth=46.0, clear_tier=sdk.KICK_TIER_POWER, min_sprint_stamina_ratio=0.05
        )
        self.hold_skills = [sdk.HoldPositionSkill(0.0, 0.0, deadband=16.0) for _ in range(team_size)]
        self.offside_skills = [sdk.OffsideSafeRunSkill(0.0, 0.0, margin=14.0, arrive_radius=16.0) for _ in range(team_size)]
        self.barrier_skills = [sdk.BarrierHoldSkill(0.0, 0.0, clearance=185.0, deadband=18.0) for _ in range(team_size)]
        self.jockey_skills = [sdk.ShotLineJockeySkill(offset=44.0, clear_on_reach=True) for _ in range(team_size)]
        self.intercept_skills = [sdk.InterceptBallSkill(sprint=False, kick_on_reach=False) for _ in range(team_size)]

    def reset_roles(self) -> None:
        for i in range(1, len(self.role_of_slot)):
            self.role_of_slot[i] = i - 1
        self.last_rotate_tick = -100


def _compute_diamond_anchors(
    bx: float,
    by: float,
    in_possession: bool,
    cfg: sdk.InitConfig,
    role_xs: list[float],
    role_ys: list[float],
    trap_boost: float = 0.0,
    offside_line: float = 1200.0,
) -> None:
    """Populate 10 outfield 3-4-3 Diamond role anchors `(role_xs, role_ys)` in-place."""
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    shift_y = by * 0.24
    onside_cap = min(offside_line - 12.0, pw - 75.0)

    if in_possession:
        def_x = _clamp(bx - 360.0, -900.0, 140.0)
        mid_x = _clamp(bx - 60.0, -480.0, 520.0)
        att_x = _clamp(bx + 290.0, -40.0, onside_cap)
        ball_top = by < -75.0
        ball_bot = by > 75.0

        # Back 3 + CDM with Total Football asymmetric step-up & cover
        role_xs[_ROLE_CCB] = def_x - 28.0
        role_ys[_ROLE_CCB] = _clamp(by * 0.22, -125.0, 125.0)

        if ball_top and bx > -320.0:
            role_xs[_ROLE_LCB] = _clamp(bx - 120.0, -500.0, 480.0)
            role_ys[_ROLE_LCB] = _clamp(-235.0 + shift_y * 0.30, -340.0, -110.0)
            role_xs[_ROLE_CDM] = def_x + 10.0
            role_ys[_ROLE_CDM] = _clamp(-70.0 + shift_y * 0.25, -180.0, 60.0)
            role_xs[_ROLE_RCB] = def_x - 10.0
            role_ys[_ROLE_RCB] = _clamp(140.0 + shift_y * 0.35, 30.0, 270.0)
        elif ball_bot and bx > -320.0:
            role_xs[_ROLE_RCB] = _clamp(bx - 120.0, -500.0, 480.0)
            role_ys[_ROLE_RCB] = _clamp(235.0 + shift_y * 0.30, 110.0, 340.0)
            role_xs[_ROLE_CDM] = def_x + 10.0
            role_ys[_ROLE_CDM] = _clamp(70.0 + shift_y * 0.25, -60.0, 180.0)
            role_xs[_ROLE_LCB] = def_x - 10.0
            role_ys[_ROLE_LCB] = _clamp(-140.0 + shift_y * 0.35, -270.0, -30.0)
        else:
            role_xs[_ROLE_LCB] = def_x
            role_ys[_ROLE_LCB] = _clamp(-205.0 + shift_y * 0.35, -340.0, -70.0)
            role_xs[_ROLE_RCB] = def_x
            role_ys[_ROLE_RCB] = _clamp(205.0 + shift_y * 0.35, 70.0, 340.0)
            role_xs[_ROLE_CDM] = _clamp(bx - 185.0, -600.0, 380.0)
            role_ys[_ROLE_CDM] = _clamp(by * 0.28, -145.0, 145.0)

        # Wide Midfielders (LM, RM): ball-side overlaps high & wide; weak-side arrives late
        if ball_top:
            role_xs[_ROLE_LM] = _clamp(bx + 150.0, -280.0, min(onside_cap, 950.0))
            role_ys[_ROLE_LM] = _clamp(-465.0 + shift_y * 0.25, -ph + 65.0, -290.0)
        else:
            if bx > 680.0:
                role_xs[_ROLE_LM], role_ys[_ROLE_LM] = min(900.0, onside_cap), -110.0
            else:
                role_xs[_ROLE_LM] = mid_x + 45.0
                role_ys[_ROLE_LM] = _clamp(-235.0 + shift_y * 0.35, -390.0, -80.0)

        if ball_bot:
            role_xs[_ROLE_RM] = _clamp(bx + 150.0, -280.0, min(onside_cap, 950.0))
            role_ys[_ROLE_RM] = _clamp(465.0 + shift_y * 0.25, 290.0, ph - 65.0)
        else:
            if bx > 680.0:
                role_xs[_ROLE_RM], role_ys[_ROLE_RM] = min(900.0, onside_cap), 110.0
            else:
                role_xs[_ROLE_RM] = mid_x + 45.0
                role_ys[_ROLE_RM] = _clamp(235.0 + shift_y * 0.35, 80.0, 390.0)

        # CAM (Tip of Diamond / Zone 14 pocket)
        if bx > 660.0:
            role_xs[_ROLE_CAM] = min(915.0, onside_cap)
            role_ys[_ROLE_CAM] = _clamp(-by * 0.16, -95.0, 95.0)
        else:
            role_xs[_ROLE_CAM] = _clamp(bx + 145.0, -180.0, min(onside_cap, 900.0))
            role_ys[_ROLE_CAM] = _clamp(-by * 0.22, -140.0, 140.0)

        # Front Three (LW, ST, RW) stretch opponent backline all the way to onside_cap
        if bx > 740.0 and by > 130.0:
            role_xs[_ROLE_LW] = min(1085.0, onside_cap)
            role_ys[_ROLE_LW] = -95.0
        elif ball_top:
            role_xs[_ROLE_LW] = att_x
            role_ys[_ROLE_LW] = _clamp(-195.0 + shift_y * 0.20, -300.0, -75.0)
        else:
            role_xs[_ROLE_LW] = att_x
            role_ys[_ROLE_LW] = _clamp(-340.0 + shift_y * 0.22, -ph + 75.0, -90.0)

        if bx > 740.0 and by < -130.0:
            role_xs[_ROLE_RW] = min(1085.0, onside_cap)
            role_ys[_ROLE_RW] = 95.0
        elif ball_bot:
            role_xs[_ROLE_RW] = att_x
            role_ys[_ROLE_RW] = _clamp(195.0 + shift_y * 0.20, 75.0, 300.0)
        else:
            role_xs[_ROLE_RW] = att_x
            role_ys[_ROLE_RW] = _clamp(340.0 + shift_y * 0.22, 90.0, ph - 75.0)

        role_xs[_ROLE_ST] = _clamp(bx + 360.0, 60.0, onside_cap)
        role_ys[_ROLE_ST] = _clamp(by * 0.20, -135.0, 135.0)
        return

    # Out of Possession: Compact 3-4-3 / 5-2-3 Diamond High-Mid Block + Box Sealing
    if bx < -950.0:
        def_x = _clamp(bx - 65.0, -1150.0, -980.0)
    elif bx < -620.0:
        def_x = _clamp(bx - 135.0, -1095.0, -760.0)
    else:
        def_x = _clamp(bx - 235.0 + trap_boost, -1055.0, 60.0)
    mid_x = _clamp(def_x + 240.0, -760.0, 310.0)
    fwd_x = _clamp(mid_x + 235.0, -420.0, min(onside_cap, 580.0))
    box_shift_y = by * 0.52 if bx < -350.0 else shift_y

    # Back 3 protects central corridor; ball-side CB/WB seals near-post cutback lane at x=-1140
    role_xs[_ROLE_LCB] = -1138.0 if (bx < -950.0 and by < -60.0) else def_x
    role_ys[_ROLE_LCB] = -185.0 if (bx < -950.0 and by < -60.0) else _clamp(-170.0 + box_shift_y * 0.65, -285.0, -40.0)
    role_xs[_ROLE_CCB] = def_x - 15.0
    role_ys[_ROLE_CCB] = _clamp(box_shift_y * 0.55, -105.0, 105.0)
    role_xs[_ROLE_RCB] = -1138.0 if (bx < -950.0 and by > 60.0) else def_x
    role_ys[_ROLE_RCB] = 185.0 if (bx < -950.0 and by > 60.0) else _clamp(170.0 + box_shift_y * 0.65, 40.0, 285.0)

    # Wide mids tuck into wingback corridors when defending deep
    wb_x = def_x + 30.0 if bx < -320.0 else mid_x - 15.0
    role_xs[_ROLE_LM] = wb_x
    role_ys[_ROLE_LM] = _clamp(-345.0 + box_shift_y * 0.68, -ph + 65.0, -110.0)
    role_xs[_ROLE_RM] = wb_x
    role_ys[_ROLE_RM] = _clamp(345.0 + box_shift_y * 0.68, 110.0, ph - 65.0)

    # CDM screens Zone 14 / penalty arc
    if bx < -420.0:
        role_xs[_ROLE_CDM] = _clamp(bx - 135.0, -960.0, -560.0)
        role_ys[_ROLE_CDM] = _clamp(by * 0.40, -145.0, 145.0)
    else:
        role_xs[_ROLE_CDM] = mid_x - 25.0
        role_ys[_ROLE_CDM] = _clamp(box_shift_y * 0.50, -150.0, 150.0)

    # CAM screens central progression lane
    role_xs[_ROLE_CAM] = mid_x + 85.0
    role_ys[_ROLE_CAM] = _clamp(shift_y * 0.48, -190.0, 190.0)

    # Front 3 stay poised as high transition outlets unless pinned inside box
    outlet_min_w = -160.0 if bx > -750.0 else -380.0
    outlet_min_st = 20.0 if bx > -750.0 else -220.0
    role_xs[_ROLE_LW] = min(onside_cap, max(mid_x + 190.0, outlet_min_w))
    role_ys[_ROLE_LW] = _clamp(-240.0 + shift_y * 0.42, -410.0, -60.0)
    role_xs[_ROLE_ST] = min(onside_cap, max(fwd_x, outlet_min_st))
    role_ys[_ROLE_ST] = _clamp(shift_y * 0.35, -160.0, 160.0)
    role_xs[_ROLE_RW] = min(onside_cap, max(mid_x + 190.0, outlet_min_w))
    role_ys[_ROLE_RW] = _clamp(240.0 + shift_y * 0.42, 60.0, 410.0)


def _update_total_football_roles(
    brain: MatchBrain,
    state: sdk.CanonicalState,
    primary_slot: int,
    bx: float,
    by: float,
) -> None:
    """Assign outfield slots 1..10 to 3-4-3 Diamond roles with 2-opt hysteresis.

    When a CB steps forward or a forward drifts wide, an adjacent teammate swaps
    smoothly into the vacated space — eliminating 60-yard recovery sprints.
    """
    if state.tick - brain.last_rotate_tick < 18:
        return
    brain.last_rotate_tick = state.tick

    roles = brain.role_of_slot
    rxs = brain.role_xs
    rys = brain.role_ys
    players = state.my_players

    # Let primary_slot claim the role closest to its current position (with gentle bias)
    if 1 <= primary_slot < len(players):
        pp = players[primary_slot]
        best_r = roles[primary_slot]
        dx0 = pp.x - rxs[best_r]
        dy0 = pp.y - rys[best_r]
        best_c = dx0 * dx0 + dy0 * dy0
        for r in range(10):
            dx = pp.x - rxs[r]
            dy = pp.y - rys[r]
            c = dx * dx + dy * dy + (6400.0 if r != (primary_slot - 1) else 0.0)
            if c + 4900.0 < best_c:
                best_c = c
                best_r = r
        if best_r != roles[primary_slot]:
            old_r = roles[primary_slot]
            for s in range(1, 11):
                if s != primary_slot and roles[s] == best_r:
                    roles[s] = old_r
                    break
            roles[primary_slot] = best_r

    # Strong home-role preference (110u^2 = 12100) + swap hysteresis (70u^2 = 4900)
    home_pen = 12100.0
    hyst = 4900.0
    for _ in range(2):
        swapped = False
        for s1 in range(1, 10):
            if s1 == primary_slot:
                continue
            p1 = players[s1]
            r1 = roles[s1]
            dx11 = p1.x - rxs[r1]
            dy11 = p1.y - rys[r1]
            c11 = dx11 * dx11 + dy11 * dy11 + (home_pen if r1 != (s1 - 1) else 0.0)
            for s2 in range(s1 + 1, 11):
                if s2 == primary_slot:
                    continue
                p2 = players[s2]
                r2 = roles[s2]
                dx22 = p2.x - rxs[r2]
                dy22 = p2.y - rys[r2]
                c22 = dx22 * dx22 + dy22 * dy22 + (home_pen if r2 != (s2 - 1) else 0.0)

                dx12 = p1.x - rxs[r2]
                dy12 = p1.y - rys[r2]
                c12 = dx12 * dx12 + dy12 * dy12 + (home_pen if r2 != (s1 - 1) else 0.0)

                dx21 = p2.x - rxs[r1]
                dy21 = p2.y - rys[r1]
                c21 = dx21 * dx21 + dy21 * dy21 + (home_pen if r1 != (s2 - 1) else 0.0)

                if c12 + c21 + hyst < c11 + c22:
                    roles[s1] = r2
                    roles[s2] = r1
                    r1 = r2
                    c11 = c12
                    swapped = True
        if not swapped:
            break


def _aimed_kick_steer(
    p: sdk.PlayerView,
    bx: float,
    by: float,
    aim_x: float,
    aim_y: float,
    *,
    sprint: bool = False,
    stage_dist: float = 21.0,
    align_thresh: float = 0.86,
) -> tuple[int, bool]:
    dx_b = bx - p.x
    dy_b = by - p.y
    dist_b = _HYPOT(dx_b, dy_b)
    dot_align = (dx_b * aim_x + dy_b * aim_y) / dist_b if dist_b > 1e-4 else 0.0
    if dist_b <= _KICK_RANGE and dot_align >= align_thresh and p.kick_cooldown == 0:
        return sdk.steer_to_point(p.x, p.y, p.vx, p.vy, bx, by, sprint=False), True
    tx = bx - aim_x * stage_dist
    ty = by - aim_y * stage_dist
    bits = sdk.steer_around_circle(
        p.x, p.y, p.vx, p.vy, tx, ty, bx, by,
        avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 2.0,
        margin=8.0, sprint=sprint,
    )
    return bits, False


def _choose_best_pass(
    kicker: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    offside_line: float,
    exempt_offside: bool,
    *,
    allow_backward: bool = True,
    min_gain_x: float = -220.0,
) -> tuple[float, float, int, float]:
    """Select optimal pass target `(tx, ty, tier, score)` with Law 11 discipline."""
    bx = state.ball.x
    by = state.ball.y
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    opps = state.opp_players
    onside_limit = (bx - 1.0) if (bx - 1.0) > (offside_line - 10.0) else (offside_line - 10.0)

    best_score = -1e9
    best_tx = bx + 200.0
    best_ty = by * 0.5
    best_tier = sdk.KICK_TIER_MEDIUM

    for tm in state.my_players:
        if tm.slot == kicker.slot or tm.slot == 0:
            continue
        if not exempt_offside and (tm.is_offside_flagged or tm.x > onside_limit):
            continue
        gain_x = tm.x - bx
        if gain_x < min_gain_x:
            continue
        if not allow_backward and gain_x < 25.0:
            continue

        extra_lead = 120.0 if (tm.slot >= 6 and tm.x > -220.0 and bx < 640.0 and not exempt_offside and tm.x <= offside_line - 14.0) else 18.0
        tx = _clamp(tm.x + tm.vx * 9.0 + extra_lead, -pw + 85.0, pw - 70.0)
        ty = _clamp(tm.y + tm.vy * 9.0, -ph + 95.0, ph - 95.0)
        if not exempt_offside and tx > onside_limit:
            tx = onside_limit

        dist = _HYPOT(tx - bx, ty - by)
        if dist < 80.0 or dist > 980.0:
            continue

        min_opp_d2 = 1e9
        for o in opps:
            ox = o.x - tx
            oy = o.y - ty
            d2 = ox * ox + oy * oy
            if d2 < min_opp_d2:
                min_opp_d2 = d2
        min_opp_d = _SQRT(min_opp_d2)

        box_bonus = 125.0 if (tx > 720.0 and abs(ty) < 255.0) else 0.0
        pocket_bonus = 70.0 if (tx > 450.0 and abs(ty) < 195.0 and gain_x > -30.0) else 0.0
        switch_bonus = 85.0 if (abs(ty - by) > 300.0 and min_opp_d > 195.0 and gain_x > 0.0) else 0.0
        channel_bonus = 75.0 if (bx < 400.0 and gain_x > 130.0 and min_opp_d > 145.0) else 0.0
        # Penalize backward passes so we only reset backward when genuinely needed
        back_pen = (gain_x * 0.75 - 105.0) if gain_x < 0.0 else 0.0

        pre_sc = (
            gain_x * 0.56
            + min(min_opp_d, 230.0) * 0.85
            + box_bonus + pocket_bonus + switch_bonus + channel_bonus + back_pen
            + 135.0
        )
        if pre_sc <= best_score:
            continue

        clr = sdk.lane_min_clearance(bx, by, tx, ty, opps, radius=24.0, pad=36.0)
        if clr < 2.0:
            continue

        sc = (
            gain_x * 0.56
            + min(clr, 95.0) * 1.35
            + min(min_opp_d, 230.0) * 0.85
            + box_bonus + pocket_bonus + switch_bonus + channel_bonus + back_pen
            - abs(ty) * 0.03
        )
        if dist > 640.0:
            sc -= (dist - 640.0) * 0.12

        if sc > best_score:
            best_score = sc
            best_tx = tx
            best_ty = ty
            if dist < 240.0:
                best_tier = sdk.KICK_TIER_SOFT
            elif dist < 450.0:
                best_tier = sdk.KICK_TIER_MEDIUM
            elif dist < 690.0:
                best_tier = sdk.KICK_TIER_STANDARD
            else:
                best_tier = sdk.KICK_TIER_POWER

    return best_tx, best_ty, best_tier, best_score


def _eval_outdoor_shot(
    p: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    pred: sdk.BallPredictor,
    tier: int,
) -> tuple[bool, int, float, float]:
    """Evaluate curved & straight outdoor shots via `sdk.BallPredictor.predict_outdoor_shot`."""
    b = state.ball
    bx, by = b.x, b.y
    opps = state.opp_players
    mouth_lim = cfg.goal_half_height - sdk.BALL_RADIUS - 3.0
    attrs = p.attributes

    opp_gk_y = 0.0
    opp_gk_x = -1e9
    for o in opps:
        if o.x > opp_gk_x:
            opp_gk_x = o.x
            opp_gk_y = o.y

    best_found = False
    best_curve = 0
    best_cy = 0.0
    best_score = -1e9

    for curve in _CURVE_CANDS:
        nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
            p.x, p.y, bx, by, b.vx, b.vy, b.omega,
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
        hit, _, cross_y, end_t, min_clr = pred.predict_outdoor_shot(
            bx, by, nvx, nvy, nomega, opps,
            stride=3, max_ticks=72, obstacle_radius=sdk.PLAYER_RADIUS + 0.8,
        )
        if not hit or min_clr < 0.5 or abs(cross_y) > mouth_lim:
            continue

        gk_sep = abs(cross_y - opp_gk_y)
        post_margin = mouth_lim - abs(cross_y)
        sc = gk_sep * 1.5 + min(post_margin, 35.0) * 0.6 - end_t * 1.7 - abs(curve) * 0.06
        if sc > best_score:
            best_score = sc
            best_found = True
            best_curve = curve
            best_cy = cross_y

    return best_found, best_curve, best_cy, best_score


def _pick_unobstructed_taker(state: sdk.CanonicalState, sx: float, sy: float) -> int:
    """Pick closest outfielder not blocked behind an opponent 165u barrier wall."""
    opps = state.opp_players
    best_slot = 3
    best_cost = 1e9
    for p in state.my_players:
        if p.slot == 0:
            continue
        d = _HYPOT(p.x - sx, p.y - sy)
        clr = sdk.lane_min_clearance(p.x, p.y, sx, sy, opps, radius=24.0, pad=35.0)
        cost = d + (650.0 if clr < 2.0 else 0.0)
        if abs(p.y) > cfg_ph_guard(state, d) and d > 60.0:
            cost += 260.0
        if cost < best_cost:
            best_cost = cost
            best_slot = p.slot
    return best_slot


def cfg_ph_guard(state: sdk.CanonicalState, d: float) -> float:
    return 635.0


class OranjeDiamondAgent(sdk.TeamAgent):
    """Total Football 3-4-3 Diamond TeamAgent built on `sdk/haxball_skills.py`."""

    team_name = TEAM_NAME
    roster = ROSTER

    def __init__(self) -> None:
        super().__init__(predict_ticks=_PRED_TICKS)
        self.brains: dict[int, MatchBrain] = {}

    def step_match(self, state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
        mid = state.match_id
        runner = self.runners.get(mid)
        if runner is None or runner.team_size != cfg.team_size:
            runner = sdk.TeamSkillRunner(cfg.team_size)
            self.runners[mid] = runner

        runner.sync_phase(state)
        if self.pred is not None and state.is_playing:
            elapsed = cfg.batch_elapsed_ms()
            if elapsed > 1.8:
                pt = 12
            elif state.ball.x < -150.0 or state.ball.vx < -0.6:
                pt = _PRED_TICKS
            else:
                pt = 20
            self.pred.predict(
                state.ball.x, state.ball.y, state.ball.vx, state.ball.vy,
                state.ball.omega, ticks=pt, stop_on_oob=cfg.soccer_rules_enabled,
            )
        elif self.pred is not None:
            self.pred.count = 0

        self.decide(state, cfg, runner, self.pred)
        return runner.step_all(state, cfg, self.pred)

    def on_reset(self, match_ids: list[int], cfg: sdk.InitConfig) -> None:
        super().on_reset(match_ids, cfg)
        for mid in match_ids:
            b = self.brains.get(mid)
            if b is not None:
                b.reset_roles()
                b.prev_phase = -1
                b.sp_taker_slot = -1
                b.sp_stall_ticks = 0

    def _get_brain(self, state: sdk.CanonicalState, cfg: sdk.InitConfig) -> MatchBrain:
        b = self.brains.get(state.match_id)
        if b is None:
            b = MatchBrain(cfg.team_size)
            self.brains[state.match_id] = b
        return b

    def _set_hold(
        self,
        runner: sdk.TeamSkillRunner,
        brain: MatchBrain,
        slot: int,
        tx: float,
        ty: float,
        *,
        deadband: float = 16.0,
        sprint_dist: float = 0.0,
        min_stam: float = 0.48,
    ) -> None:
        sk = brain.hold_skills[slot]
        sk.tx = tx
        sk.ty = ty
        sk.deadband = deadband
        sk.sprint_dist = sprint_dist
        sk.min_sprint_stamina_ratio = min_stam
        if runner.active[slot] is not sk:
            runner.set_skill(slot, sk)

    def _set_offside_run(
        self,
        runner: sdk.TeamSkillRunner,
        brain: MatchBrain,
        slot: int,
        tx: float,
        ty: float,
        *,
        margin: float = 14.0,
        sprint: bool = False,
        min_stam: float = 0.50,
    ) -> None:
        sk = brain.offside_skills[slot]
        sk.target_x = tx
        sk.target_y = ty
        sk.margin = margin
        sk.sprint = sprint
        sk.min_sprint_stamina_ratio = min_stam
        if runner.active[slot] is not sk:
            runner.set_skill(slot, sk)

    def _set_barrier_hold(
        self,
        runner: sdk.TeamSkillRunner,
        brain: MatchBrain,
        slot: int,
        tx: float,
        ty: float,
    ) -> None:
        sk = brain.barrier_skills[slot]
        sk.target_x = tx
        sk.target_y = ty
        if runner.active[slot] is not sk:
            runner.set_skill(slot, sk)

    def decide(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        pred: sdk.BallPredictor | None,
    ) -> None:
        # Critical Blue-team fix: normalize engine's global set_piece_kicker_slot (11 -> 0)
        if state.set_piece_kicker_slot is not None:
            state.set_piece_kicker_slot = state.set_piece_kicker_slot % cfg.team_size

        brain = self._get_brain(state, cfg)
        if state.is_finished or state.is_goal_scored:
            brain.prev_phase = state.phase
            runner.clear_all()
            return

        phase_changed = state.phase != brain.prev_phase
        if phase_changed:
            if state.is_our_kickoff or state.is_opp_kickoff:
                brain.reset_roles()
            if state.is_our_set_piece or state.is_opp_set_piece:
                brain.sp_start_tick = state.tick
                brain.sp_taker_slot = -1
                brain.sp_best_dist = 1e9
                brain.sp_stall_ticks = 0
            brain.prev_phase = state.phase

        if pred is None:
            return

        b = state.ball
        bx, by = b.x, b.y
        pw, ph, gh = cfg.pitch_half_width, cfg.pitch_half_height, cfg.goal_half_height
        offside_line = state.offside_line_x() if cfg.soccer_rules_enabled else pw
        low_budget = cfg.batch_elapsed_ms() > 1.6
        n_pred = pred.count
        xs, ys = pred.xs, pred.ys

        # 1. Fast top-3 squared-distance pre-filter + SDK batch_time_to_intercept_traj
        if low_budget or not state.is_playing or n_pred <= 0:
            best_out_slot = 9
            best_out_tti = 999
            best_ix, best_iy = bx, by
            second_out_slot = 6
            second_tti = 999
            b_d1 = 1e12
            b_d2 = 1e12
            for p in state.my_players:
                if p.slot == 0 or p.is_offside_flagged:
                    continue
                d2 = (p.x - bx) ** 2 + (p.y - by) ** 2
                if d2 < b_d1:
                    b_d2, second_out_slot = b_d1, best_out_slot
                    b_d1, best_out_slot = d2, p.slot
                elif d2 < b_d2:
                    b_d2, second_out_slot = d2, p.slot
            best_out_tti = int(_SQRT(b_d1) * 0.33)
            second_tti = int(_SQRT(b_d2) * 0.33)
        else:
            idx_r = 10 if n_pred >= 10 else n_pred
            rx_r, ry_r = xs[idx_r], ys[idx_r]
            m1_s = m2_s = m3_s = -1
            m1_d = m2_d = m3_d = 1e12
            for p in state.my_players:
                if p.slot == 0 or p.is_offside_flagged:
                    continue
                d2 = (p.x - rx_r) ** 2 + (p.y - ry_r) ** 2
                if d2 < m1_d:
                    m3_d, m3_s = m2_d, m2_s
                    m2_d, m2_s = m1_d, m1_s
                    m1_d, m1_s = d2, p.slot
                elif d2 < m2_d:
                    m3_d, m3_s = m2_d, m2_s
                    m2_d, m2_s = d2, p.slot
                elif d2 < m3_d:
                    m3_d, m3_s = d2, p.slot
            cands = [state.my_players[s] for s in (m1_s, m2_s, m3_s) if s > 0]
            if cands:
                best_out_slot, best_out_tti, best_ix, best_iy, second_out_slot, second_tti = (
                    sdk.batch_time_to_intercept_traj(
                        cands, xs, ys, n_pred,
                        sprinting=False, step=5,
                    )
                )
            else:
                best_out_slot, best_out_tti, best_ix, best_iy, second_out_slot, second_tti = (9, 999, bx, by, 6, 999)
            if best_out_slot < 0:
                best_out_slot = m1_s if m1_s > 0 else 9
                best_ix, best_iy = rx_r, ry_r

        # Closest opponent & min_opp_tti
        closest_opp_d2 = 1e12
        o1_s = o2_s = -1
        o1_d = o2_d = 1e12
        idx_ref = 8 if n_pred >= 8 else n_pred
        ref_x = xs[idx_ref] if n_pred > 0 else bx
        ref_y = ys[idx_ref] if n_pred > 0 else by
        for o in state.opp_players:
            db2 = (o.x - bx) ** 2 + (o.y - by) ** 2
            if db2 < closest_opp_d2:
                closest_opp_d2 = db2
            dr2 = (o.x - ref_x) ** 2 + (o.y - ref_y) ** 2
            if dr2 < o1_d:
                o2_d, o2_s = o1_d, o1_s
                o1_d, o1_s = dr2, o.slot
            elif dr2 < o2_d:
                o2_d, o2_s = dr2, o.slot
        closest_opp_dist = _SQRT(closest_opp_d2) if closest_opp_d2 < 1e11 else 999.0

        min_opp_tti = 999
        if low_budget or not state.is_playing or n_pred <= 0:
            min_opp_tti = int(_SQRT(o1_d) * 0.33) if o1_s >= 0 else 999
        else:
            for os in (o1_s, o2_s):
                if os < 0:
                    continue
                op = state.opp_players[os]
                ho = sdk.time_to_intercept_traj(
                    op.x, op.y, op.vx, op.vy, xs, ys, n_pred,
                    accel=op.effective_accel(op.stamina_ratio > 0.30), step=4,
                )
                to = ho[0] if ho is not None else 140
                if to < min_opp_tti:
                    min_opp_tti = to

        # Primary slot hysteresis
        cur_p = brain.primary_slot
        if (
            0 < cur_p < cfg.team_size
            and not state.my_players[cur_p].is_offside_flagged
            and state.tick < brain.primary_hold_until
            and best_out_tti < 900
        ):
            cur_pv = state.my_players[cur_p]
            cur_d = _HYPOT(cur_pv.x - bx, cur_pv.y - by)
            best_pv = state.my_players[best_out_slot]
            if cur_d <= _HYPOT(best_pv.x - bx, best_pv.y - by) + 55.0:
                primary_slot = cur_p
            else:
                primary_slot = best_out_slot
                brain.primary_slot = primary_slot
                brain.primary_hold_until = state.tick + 10
        else:
            primary_slot = best_out_slot
            brain.primary_slot = primary_slot
            brain.primary_hold_until = state.tick + 10

        # Wrong-side pressing handoff: if defending primary_slot is wrong-side or exhausted,
        # hand pressing duty to a healthy goal-side teammate within 170u
        p_cand = state.my_players[primary_slot]
        if (
            state.is_playing
            and (best_out_tti > min_opp_tti or closest_opp_dist < 55.0)
            and (p_cand.x > bx + 10.0 or p_cand.stamina_ratio < 0.24)
        ):
            best_gs = -1
            best_gs_d2 = 170.0 * 170.0
            for tm in state.my_players:
                if tm.slot == 0 or tm.slot == primary_slot or tm.is_offside_flagged:
                    continue
                if tm.x < bx - 8.0 and tm.stamina_ratio >= 0.34:
                    d2 = (tm.x - bx) ** 2 + (tm.y - by) ** 2
                    if d2 < best_gs_d2:
                        best_gs_d2 = d2
                        best_gs = tm.slot
            if best_gs > 0:
                primary_slot = best_gs
                brain.primary_slot = best_gs
                brain.primary_hold_until = state.tick + 10

        # 2. Goalkeeper (Slot 0): GoalKickSkill / Sweeper-Keeper / GoalkeeperArcSkill
        gk = state.my_players[0]
        if state.is_our_set_piece and state.set_piece_kind == sdk.SET_PIECE_GOAL_KICK:
            tx, ty, tier, sc = _choose_best_pass(
                gk, state, cfg, offside_line, exempt_offside=True,
                allow_backward=False, min_gain_x=160.0,
            )
            if sc < 40.0:
                tx = -500.0
                ty = -410.0 if b.y <= 0.0 else 410.0
                tier = sdk.KICK_TIER_POWER
            if runner.active_name(0) != "GoalKick":
                runner.set_skill(0, sdk.GoalKickSkill(tx, ty, kick_tier=tier, wait_ticks=6))
            else:
                sk_gk = runner.active[0]
                sk_gk.target_x = tx
                sk_gk.target_y = ty
                sk_gk.kick_tier = tier
        elif state.is_our_set_piece:
            self._set_hold(runner, brain, 0, -pw + 34.0, _clamp(by * 0.20, -70.0, 70.0), deadband=14.0)
        else:
            # Sweeper-Keeper check behind aggressive 3-man backline
            sweeping = False
            if state.is_playing and -960.0 < bx < -580.0 and abs(by) < 330.0 and n_pred > 0:
                hit0 = sdk.time_to_intercept_traj(
                    gk.x, gk.y, gk.vx, gk.vy, xs, ys, n_pred,
                    accel=gk.effective_accel(gk.stamina_ratio > 0.30), step=3,
                )
                if hit0 is not None and hit0[0] + 5 <= min_opp_tti and hit0[0] < 38 and hit0[1] > gk.x + 8.0:
                    sweeping = True
                    if sdk.can_kick(gk.x, gk.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=gk.kick_cooldown) and bx >= gk.x - 1.0:
                        tx, ty, tier, sc = _choose_best_pass(
                            gk, state, cfg, offside_line,
                            exempt_offside=state.is_offside_exempt_restart,
                            allow_backward=False, min_gain_x=120.0,
                        )
                        if sc < 20.0:
                            runner.set_raw(0, sdk.KICK_BITS_POWER)
                        else:
                            dx = tx - bx
                            dy = ty - by
                            d = _HYPOT(dx, dy)
                            ax, ay = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
                            bits, ready = _aimed_kick_steer(gk, bx, by, ax, ay, stage_dist=18.0, align_thresh=0.72)
                            if ready:
                                bits |= sdk.make_input(sdk.INPUT_KICK, tier)
                            runner.set_raw(0, bits)
                    else:
                        sk_i = brain.intercept_skills[0]
                        sk_i.sprint = (hit0[0] >= min_opp_tti - 8) and gk.stamina_ratio > 0.25
                        sk_i.kick_on_reach = False
                        if runner.active[0] is not sk_i:
                            runner.set_skill(0, sk_i)

            if not sweeping:
                # Check incoming shot crossing current GK plane early (catches curved rockets)
                intercept_raw = False
                if state.is_playing and b.vx < -1.4 and bx < 100.0 and n_pred > 0:
                    check_x = _clamp(gk.x, -pw + 18.0, -pw + 42.0)
                    for t in range(1, n_pred + 1):
                        x0, x1 = xs[t - 1], xs[t]
                        if x1 <= check_x <= x0:
                            dx = x1 - x0
                            frac = (check_x - x0) / dx if abs(dx) > 1e-9 else 0.0
                            cy = ys[t - 1] + (ys[t] - ys[t - 1]) * frac
                            if -(gh + 22.0) <= cy <= (gh + 22.0):
                                ty_s = _clamp(cy, -(gh - 11.0), gh - 11.0)
                                need_sp = gk.stamina_ratio > 0.05 and abs(gk.y - ty_s) > 4.0
                                bits = sdk.steer_to_point(
                                    gk.x, gk.y, gk.vx, gk.vy, check_x, ty_s,
                                    deadband=1.5, sprint=need_sp,
                                )
                                if sdk.can_kick(gk.x, gk.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=gk.kick_cooldown) and bx >= gk.x - 1.0:
                                    bits |= sdk.KICK_BITS_POWER
                                runner.set_raw(0, bits)
                                intercept_raw = True
                            break
                if not intercept_raw:
                    gk_arc = brain.gk_arc_skill
                    gk_arc.min_depth = 18.0 if bx < -550.0 else 24.0
                    gk_arc.max_depth = 38.0 if (bx < -720.0 or abs(b.vy) > 3.5) else (42.0 if bx < -550.0 else 58.0)
                    if runner.active[0] is not gk_arc:
                        runner.set_skill(0, gk_arc)

        # 3. Kickoffs: crisp layoff to CAM or wide forward (avoid backward cascade)
        if state.is_our_kickoff:
            st = state.my_players[9]
            cam = state.my_players[6]
            dx = cam.x - bx
            dy = cam.y - by
            d = _HYPOT(dx, dy)
            ax, ay = (dx / d, dy / d) if d > 1e-4 else (-1.0, 0.0)
            bits, ready = _aimed_kick_steer(st, bx, by, ax, ay, sprint=False, stage_dist=20.0)
            if ready:
                bits |= sdk.KICK_BITS_SOFT
            runner.set_raw(9, bits)
            _compute_diamond_anchors(0.0, 0.0, True, cfg, brain.role_xs, brain.role_ys)
            for p in state.my_players:
                if p.slot == 0 or p.slot == 9:
                    continue
                r = brain.role_of_slot[p.slot]
                self._set_hold(runner, brain, p.slot, brain.role_xs[r], brain.role_ys[r], deadband=16.0)
            return

        if state.is_opp_kickoff:
            _compute_diamond_anchors(0.0, 0.0, False, cfg, brain.role_xs, brain.role_ys)
            for p in state.my_players:
                if p.slot == 0:
                    continue
                r = brain.role_of_slot[p.slot]
                self._set_hold(runner, brain, p.slot, brain.role_xs[r], brain.role_ys[r], deadband=16.0)
            return

        # 4. Set Pieces (ThrowInSkill, CornerKickSkill, GoalKick support, Offside FK, BarrierHoldSkill)
        if state.is_our_set_piece or state.is_opp_set_piece:
            self._decide_set_piece_outfield(state, cfg, runner, brain, offside_line)
            return

        # 5. Open Play (PHASE_PLAYING)
        p1 = state.my_players[primary_slot]
        dist_p1_ball = _HYPOT(p1.x - bx, p1.y - by)
        opp_has_ctrl = closest_opp_dist < 38.0 and (b.vx < -0.35 or closest_opp_dist <= dist_p1_ball + 2.5)
        raw_ctrl = (not opp_has_ctrl) and (
            best_out_tti <= min_opp_tti + 2
            or (state.last_touch_team == 0 and min_opp_tti > 8)
        )
        brain.control_ema = brain.control_ema * 0.72 + (1.0 if raw_ctrl else 0.0) * 0.28
        in_possession = raw_ctrl if opp_has_ctrl is False and best_out_tti <= min_opp_tti + 1 else (brain.control_ema >= 0.45 and not opp_has_ctrl)

        # Coordinated offside trap step-up when opponent backpasses in middle third
        trap_boost = 45.0 if (not in_possession and -550.0 < bx < 450.0 and b.vx > 0.35) else 0.0

        # Compute 3-4-3 Diamond targets & Total Football role swap
        # Keep attacking box support locked high during live final-third duels (bx > 640)
        box_attack_live = in_possession or (bx > 640.0 and best_out_tti <= min_opp_tti + 14)
        _compute_diamond_anchors(
            bx, by, box_attack_live, cfg, brain.role_xs, brain.role_ys,
            trap_boost=trap_boost, offside_line=offside_line,
        )
        _update_total_football_roles(brain, state, primary_slot, bx, by)

        # 5a. Primary player decision (shoot / pass / dribble / ShotLineJockeySkill)
        self._decide_primary_open_play(
            state, cfg, runner, pred, brain, primary_slot,
            offside_line, opp_has_ctrl, in_possession, closest_opp_dist,
            best_out_tti, min_opp_tti,
        )

        # 5b. Second presser (cover shadow / double-team in own half)
        presser2_slot = -1
        if not in_possession and second_out_slot > 0 and second_out_slot != primary_slot:
            if second_tti < 46 or state.my_players[second_out_slot].x > bx - 120.0:
                presser2_slot = second_out_slot

        exempt_now = state.is_offside_exempt_restart
        onside_max = max(bx - 1.0, offside_line - 12.0)

        # 5c. Remaining 9 outfielders execute Total Football 3-4-3 Diamond roles
        g_dx, g_dy = -pw - bx, -by
        g_d = _HYPOT(g_dx, g_dy)
        gnx, gny = (g_dx / g_d, g_dy / g_d) if g_d > 1e-4 else (-1.0, 0.0)

        for p in state.my_players:
            slot = p.slot
            if slot == 0 or slot == primary_slot:
                continue

            if p.is_offside_flagged:
                r = brain.role_of_slot[slot]
                self._set_offside_run(
                    runner, brain, slot, brain.role_xs[r], brain.role_ys[r],
                    margin=22.0, sprint=False,
                )
                continue

            if slot == presser2_slot and not in_possession:
                if bx < -240.0 and opp_has_ctrl:
                    tx = _clamp(bx + gnx * 54.0, -pw + 80.0, pw - 80.0)
                    ty = _clamp(by * 0.85 + gny * 54.0, -ph + 40.0, ph - 40.0)
                    sp2 = p.stamina_ratio > 0.38 and _HYPOT(tx - p.x, ty - p.y) > 65.0
                    bits = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, deadband=6.0, sprint=sp2)
                    if sdk.can_kick(p.x, p.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown):
                        kdx = bx - p.x
                        kdy = by - p.y
                        if not (kdx < -0.1 and abs(by + (kdy / kdx) * (-pw - bx)) < gh + 75.0):
                            bits |= sdk.KICK_BITS_POWER
                    runner.set_raw(slot, bits)
                else:
                    gx = -pw * 0.65 - bx
                    gy = -by * 0.70
                    gd = _HYPOT(gx, gy)
                    nx, ny = (gx / gd, gy / gd) if gd > 1e-4 else (-1.0, 0.0)
                    tx = _clamp(bx + nx * 88.0, -pw + 110.0, pw - 110.0)
                    ty = _clamp(by + ny * 88.0, -ph + 60.0, ph - 60.0)
                    self._set_hold(runner, brain, slot, tx, ty, deadband=12.0)
                continue

            r = brain.role_of_slot[slot]
            rx, ry = brain.role_xs[r], brain.role_ys[r]

            if bx < -550.0 and r in (_ROLE_LCB, _ROLE_CCB, _ROLE_RCB, _ROLE_CDM):
                rx = min(rx, bx - 25.0)
            if in_possession and not exempt_now:
                rx = min(rx, onside_max)

            dist_a = _HYPOT(rx - p.x, ry - p.y)
            urgent_def = (
                not in_possession
                and p.stamina_ratio > 0.34
                and (
                    (bx < p.x - 90.0 and r in (_ROLE_LCB, _ROLE_CCB, _ROLE_RCB, _ROLE_CDM) and dist_a > 95.0)
                    or (bx < -320.0 and bx < p.x - 75.0 and r in (_ROLE_LM, _ROLE_RM, _ROLE_CAM) and dist_a > 105.0 and p.stamina_ratio > 0.40)
                )
            )
            urgent_att = (
                in_possession
                and (exempt_now or rx <= onside_max)
                and p.stamina_ratio > 0.48
                and (
                    (b.vx > 1.5 and bx > 80.0 and r in (_ROLE_LW, _ROLE_ST, _ROLE_RW) and dist_a > 110.0)
                    or (bx > 180.0 and rx > p.x + 80.0 and r in (_ROLE_LM, _ROLE_RM, _ROLE_CAM, _ROLE_LW, _ROLE_ST, _ROLE_RW) and dist_a > 100.0)
                )
            )

            # Opportunistic 1-touch volley/tap if ball rolls right to an off-ball player
            if sdk.can_kick(p.x, p.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown):
                if bx > 700.0 and (bx - p.x) > 2.0 and abs(by) < 235.0:
                    crv = -65 if by <= 0.0 else 65
                    runner.set_raw(slot, sdk.KICK_BITS_POWER, curve=crv)
                    continue
                if (bx - p.x) > 4.0 and abs(by) < ph - 85.0 and not in_possession:
                    runner.set_raw(slot, sdk.KICK_BITS_MEDIUM)
                    continue

            if p.is_offside_flagged or (rx > offside_line - 35.0):
                margin = 6.0 if bx > 620.0 else 14.0
                self._set_offside_run(
                    runner, brain, slot, rx, ry,
                    margin=margin, sprint=urgent_att, min_stam=0.58,
                )
            else:
                if in_possession and not exempt_now:
                    rx = min(rx, onside_max)
                sp_d = 120.0 if (urgent_def or urgent_att) else 0.0
                sp_min = 0.44 if urgent_def else 0.58
                self._set_hold(
                    runner, brain, slot, rx, ry,
                    deadband=16.0, sprint_dist=sp_d, min_stam=sp_min,
                )

    def _decide_set_piece_outfield(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        brain: MatchBrain,
        offside_line: float,
    ) -> None:
        kind = state.set_piece_kind
        sx, sy = state.set_piece_spot_x, state.set_piece_spot_y
        pw, ph = cfg.pitch_half_width, cfg.pitch_half_height

        if state.is_opp_set_piece:
            _compute_diamond_anchors(sx, sy, False, cfg, brain.role_xs, brain.role_ys)
            for p in state.my_players:
                if p.slot == 0:
                    continue
                r = brain.role_of_slot[p.slot]
                self._set_barrier_hold(runner, brain, p.slot, brain.role_xs[r], brain.role_ys[r])
            return

        # Our Set Piece
        taker_slot = -1
        if kind != sdk.SET_PIECE_GOAL_KICK:
            cur = brain.sp_taker_slot
            if cur > 0:
                cur_p = state.my_players[cur]
                cur_d = _HYPOT(cur_p.x - sx, cur_p.y - sy)
                cur_spd = _HYPOT(cur_p.vx, cur_p.vy)
                if cur_d < brain.sp_best_dist - 0.5:
                    brain.sp_best_dist = cur_d
                    brain.sp_stall_ticks = 0
                elif cur_spd < 1.1:
                    brain.sp_stall_ticks += 1
                else:
                    brain.sp_stall_ticks = max(0, brain.sp_stall_ticks - 1)
                cur_clr = sdk.lane_min_clearance(
                    cur_p.x, cur_p.y, sx, sy, state.opp_players, radius=22.0, pad=30.0
                )
                if (cur_d > 70.0 and cur_clr < 0.0 and cur_spd < 0.9) or brain.sp_stall_ticks > 45:
                    new_slot = _pick_unobstructed_taker(state, sx, sy)
                    if new_slot != cur:
                        brain.sp_taker_slot = new_slot
                        np = state.my_players[new_slot]
                        brain.sp_best_dist = _HYPOT(np.x - sx, np.y - sy)
                        brain.sp_stall_ticks = 0
                taker_slot = brain.sp_taker_slot
            else:
                taker_slot = _pick_unobstructed_taker(state, sx, sy)
                brain.sp_taker_slot = taker_slot
                tp = state.my_players[taker_slot]
                brain.sp_best_dist = _HYPOT(tp.x - sx, tp.y - sy)
                brain.sp_stall_ticks = 0

        elapsed_sp = state.tick - brain.sp_start_tick
        align_req = 0.65 if elapsed_sp > 150 else 0.82
        taker = state.my_players[taker_slot] if taker_slot > 0 else state.my_players[0]
        exempt = kind in (sdk.SET_PIECE_THROW_IN, sdk.SET_PIECE_CORNER_KICK, sdk.SET_PIECE_GOAL_KICK)

        if kind == sdk.SET_PIECE_CORNER_KICK and taker_slot > 0:
            tx, ty, tier, sc = _choose_best_pass(
                taker, state, cfg, offside_line, exempt_offside=True,
                allow_backward=True, min_gain_x=-340.0,
            )
            if sc < 55.0:
                # Aim corners into Zone 14 / penalty-spot edge away from deep GK
                tx, ty, tier = 935.0, (-65.0 if sy > 0.0 else 65.0), sdk.KICK_TIER_POWER
            if runner.active_name(taker_slot) != "CornerKick":
                runner.set_skill(
                    taker_slot,
                    sdk.CornerKickSkill(tx, ty, kick_tier=tier, curve=None, align_dot=align_req),
                )
            else:
                sk_c = runner.active[taker_slot]
                sk_c.target_x, sk_c.target_y, sk_c.kick_tier, sk_c.align_dot = tx, ty, tier, align_req

            corner_targets = (
                (500.0, -230.0),   # 0: LCB rest defense
                (510.0, 0.0),      # 1: CCB rest defense
                (700.0, 60.0),     # 2: CDM pivot
                (500.0, 230.0),    # 3: RCB rest defense
                (920.0, -175.0),   # 4: LM
                (895.0, 0.0),      # 5: CAM Zone 14
                (920.0, 175.0),    # 6: RM
                (1080.0, -90.0),   # 7: LW near/far post
                (1055.0, 0.0),     # 8: ST 6-yard box
                (1080.0, 90.0),    # 9: RW near/far post
            )
            for p in state.my_players:
                if p.slot == 0 or p.slot == taker_slot:
                    continue
                r = brain.role_of_slot[p.slot]
                rx, ry = corner_targets[r]
                self._set_hold(runner, brain, p.slot, rx, ry, deadband=15.0)
            return

        if kind == sdk.SET_PIECE_THROW_IN and taker_slot > 0:
            def_third = sx < -320.0
            tx, ty, tier, sc = _choose_best_pass(
                taker, state, cfg, offside_line, exempt_offside=True,
                allow_backward=not def_third,
                min_gain_x=(50.0 if def_third else -220.0),
            )
            if sc < -1e6:
                if def_third:
                    tx = _clamp(sx + 280.0, -pw + 120.0, pw - 140.0)
                    ty = sy * 0.68
                    tier = sdk.KICK_TIER_STANDARD
                else:
                    tx = _clamp(sx + 200.0, -pw + 120.0, pw - 120.0)
                    ty = 0.0 if abs(sy) > 300.0 else -sy * 0.45
                    tier = sdk.KICK_TIER_MEDIUM

            dist_t = _HYPOT(taker.x - sx, taker.y - sy)
            clr_t = sdk.lane_min_clearance(
                taker.x, taker.y, sx, sy, state.opp_players, radius=22.0, pad=30.0
            )
            side_t = 1.0 if sy >= 0.0 else -1.0
            on_apron = (taker.y * side_t) >= (ph + 6.0)
            use_sp = taker.stamina_ratio > 0.30 and dist_t > 85.0
            # Diagonal approach to sideline apron when far in X, or barrier detour when blocked;
            # hand over to ThrowInSkill once within 65u X-range or on the outer apron!
            if not on_apron and abs(taker.x - sx) >= 65.0:
                if dist_t > 75.0 and clr_t < 0.0:
                    wp_x = _clamp(sx + (175.0 if taker.x >= sx else -175.0), -pw + 40.0, pw - 40.0)
                    wp_y = sy - side_t * 185.0
                else:
                    wp_x = sx
                    wp_y = sy + side_t * 42.0
                bits = sdk.steer_around_circle(
                    taker.x, taker.y, taker.vx, taker.vy, wp_x, wp_y, sx, sy,
                    avoid_radius=44.0, margin=14.0, sprint=use_sp,
                )
                runner.set_raw(taker_slot, bits)
            else:
                if runner.active_name(taker_slot) != "ThrowIn":
                    runner.set_skill(
                        taker_slot,
                        sdk.ThrowInSkill(tx, ty, kick_tier=tier, align_dot=align_req),
                    )
                else:
                    sk_ti = runner.active[taker_slot]
                    sk_ti.target_x, sk_ti.target_y, sk_ti.kick_tier, sk_ti.align_dot = tx, ty, tier, align_req

        elif kind == sdk.SET_PIECE_OFFSIDE_FREE_KICK and taker_slot > 0:
            tx, ty, tier, sc = _choose_best_pass(
                taker, state, cfg, offside_line, exempt_offside=False,
                allow_backward=True, min_gain_x=-150.0,
            )
            if sc < -1e6:
                tx = _clamp(sx + 260.0, -pw + 150.0, pw - 150.0)
                ty = _clamp(sy * 0.5, -ph + 120.0, ph - 120.0)
                tier = sdk.KICK_TIER_STANDARD
            if runner.active_name(taker_slot) != "SetPieceApproach":
                runner.set_skill(
                    taker_slot,
                    sdk.SetPieceApproachSkill(tx, ty, kick_tier=tier, align_dot=align_req),
                )
            else:
                sk_fk = runner.active[taker_slot]
                sk_fk.target_x, sk_fk.target_y, sk_fk.kick_tier, sk_fk.align_dot = tx, ty, tier, align_req

        # Remaining outfielders take Total Football support positions
        base_x = sx if kind != sdk.SET_PIECE_GOAL_KICK else -780.0
        _compute_diamond_anchors(base_x, sy, True, cfg, brain.role_xs, brain.role_ys)
        for p in state.my_players:
            if p.slot == 0 or p.slot == taker_slot:
                continue
            r = brain.role_of_slot[p.slot]
            rx, ry = brain.role_xs[r], brain.role_ys[r]
            if kind == sdk.SET_PIECE_GOAL_KICK:
                if r == _ROLE_LCB:
                    rx, ry = -870.0, -170.0
                elif r == _ROLE_RCB:
                    rx, ry = -870.0, 170.0
                elif r == _ROLE_CCB:
                    rx, ry = -910.0, 0.0
                elif r == _ROLE_CDM:
                    rx, ry = -690.0, (-80.0 if sy < 0.0 else 80.0)
                elif r == _ROLE_LM:
                    rx, ry = -810.0, -420.0
                elif r == _ROLE_RM:
                    rx, ry = -810.0, 420.0
            elif kind == sdk.SET_PIECE_THROW_IN and r in (_ROLE_LM, _ROLE_RM, _ROLE_CAM, _ROLE_LW, _ROLE_ST, _ROLE_RW):
                if r in (_ROLE_LW, _ROLE_RW):
                    rx = _clamp(sx + 225.0, -380.0, pw - 135.0)
                    ry = _clamp(sy * 0.65 + (145.0 if sy < 0.0 else -145.0), -ph + 90.0, ph - 90.0)
                elif r == _ROLE_ST:
                    rx = _clamp(sx + 330.0, -180.0, pw - 135.0)
                    ry = _clamp(sy * 0.30, -210.0, 210.0)
            if not exempt:
                self._set_offside_run(runner, brain, p.slot, rx, ry, margin=18.0, sprint=False)
            else:
                self._set_hold(runner, brain, p.slot, rx, ry, deadband=16.0)

    def _decide_primary_open_play(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        pred: sdk.BallPredictor,
        brain: MatchBrain,
        primary_slot: int,
        offside_line: float,
        opp_has_ctrl: bool,
        in_possession: bool,
        closest_opp_dist: float,
        best_out_tti: int,
        min_opp_tti: int,
    ) -> None:
        p1 = state.my_players[primary_slot]
        b = state.ball
        bx, by = b.x, b.y
        pw, ph, gh = cfg.pitch_half_width, cfg.pitch_half_height, cfg.goal_half_height
        dist_p1_ball = _HYPOT(p1.x - bx, p1.y - by)
        can_k1 = sdk.can_kick(p1.x, p1.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=p1.kick_cooldown)

        g_dx, g_dy = -pw - bx, -by
        g_d = _HYPOT(g_dx, g_dy)
        gnx, gny = (g_dx / g_d, g_dy / g_d) if g_d > 1e-4 else (-1.0, 0.0)

        if can_k1:
            kdx, kdy = bx - p1.x, by - p1.y
            kd = _HYPOT(kdx, kdy)
            knx, kny = (kdx / kd, kdy / kd) if kd > 1e-4 else (1.0, 0.0)

            # A. Defensive tackle/clearance (never kick toward own goal)
            if not in_possession:
                would_hit_own_goal = kdx < -0.1 and abs(by + (kdy / kdx) * (-pw - bx)) < (gh + 75.0)
                if not would_hit_own_goal and (opp_has_ctrl or closest_opp_dist < 48.0 or bx < -320.0):
                    runner.set_raw(primary_slot, sdk.KICK_BITS_POWER if knx > 0.0 else sdk.KICK_BITS_STANDARD)
                    return
                if would_hit_own_goal:
                    # Physical goal-side body block (tight 15u seal, never backing off 42u)
                    blk_x = _clamp(bx + b.vx * 2.0 + gnx * 15.0, -pw + 35.0, pw - 40.0)
                    blk_y = _clamp(by + b.vy * 2.0 + gny * 15.0, -ph + 25.0, ph - 25.0)
                    bits = sdk.steer_to_point(
                        p1.x, p1.y, p1.vx, p1.vy, blk_x, blk_y,
                        arrive_radius=1.5, sprint=(p1.stamina_ratio > 0.22),
                    )
                    runner.set_raw(primary_slot, bits)
                    return

            # B. Outdoor Curved Finishing (via BallPredictor.predict_outdoor_shot)
            opp_gk_obj = None
            opp_gk_x = -1e9
            for o in state.opp_players:
                if o.x > opp_gk_x:
                    opp_gk_x = o.x
                    opp_gk_obj = o
            if opp_gk_x < (pw - 135.0):
                shot_min_x = 300.0
            elif opp_gk_x < (pw - 46.0):
                shot_min_x = 430.0
            else:
                shot_min_x = 540.0

            if bx > shot_min_x and cfg.batch_elapsed_ms() < 1.9:
                shot_tier = sdk.KICK_TIER_POWER if p1.stamina_ratio > 0.24 else sdk.KICK_TIER_STANDARD
                if knx > 0.15:
                    found, curve, _, _ = _eval_outdoor_shot(p1, state, cfg, pred, shot_tier)
                    if found:
                        runner.set_raw(primary_slot, sdk.make_input(sdk.INPUT_KICK, shot_tier), curve=curve)
                        return
                    if bx > 850.0 and abs(by) < 230.0 and knx > 0.35:
                        proj_y = by + (kny / knx) * (pw - bx)
                        if abs(proj_y) < gh - 14.0:
                            gk_clr = (
                                sdk.segment_circle_clearance(bx, by, pw, proj_y, opp_gk_obj.x, opp_gk_obj.y, 22.0)
                                if opp_gk_obj is not None else 99.0
                            )
                            if gk_clr > 6.0:
                                gk_y = opp_gk_obj.y if opp_gk_obj is not None else 0.0
                                crv = -85 if proj_y <= gk_y else 85
                                runner.set_raw(primary_slot, sdk.make_input(sdk.INPUT_KICK, shot_tier), curve=crv)
                                return

                # Stage into curled corner shot if defender-free in final third
                if bx > 660.0 and abs(by) < 310.0 and closest_opp_dist > 34.0:
                    gk_y = opp_gk_obj.y if opp_gk_obj is not None else 0.0
                    c_top, c_bot = -gh + 26.0, gh - 26.0
                    clr_top = sdk.lane_min_clearance(bx, by, pw, c_top, state.opp_players, radius=18.0, pad=16.0)
                    clr_bot = sdk.lane_min_clearance(bx, by, pw, c_bot, state.opp_players, radius=18.0, pad=16.0)
                    if gk_y > 18.0:
                        best_ty, best_clr = (c_top, clr_top) if clr_top >= 4.0 else (c_bot, clr_bot)
                    elif gk_y < -18.0:
                        best_ty, best_clr = (c_bot, clr_bot) if clr_bot >= 4.0 else (c_top, clr_top)
                    else:
                        best_ty, best_clr = (c_top, clr_top) if clr_top >= clr_bot else (c_bot, clr_bot)
                    if best_clr > 5.0:
                        dx_s, dy_s = pw - bx, best_ty - by
                        d_s = _HYPOT(dx_s, dy_s)
                        ax, ay = (dx_s / d_s, dy_s / d_s) if d_s > 1e-4 else (1.0, 0.0)
                        bits, ready = _aimed_kick_steer(p1, bx, by, ax, ay, stage_dist=18.0, align_thresh=0.78)
                        crv = 0
                        if ready:
                            bits |= sdk.make_input(sdk.INPUT_KICK, shot_tier)
                            crv = -85 if best_ty <= gk_y else 85
                        runner.set_raw(primary_slot, bits, curve=crv)
                        return

            # C. Total Football Triangle Passing
            allow_back = (bx > -720.0) and (closest_opp_dist < 90.0 or bx > 200.0)
            tx, ty, ptier, pscore = _choose_best_pass(
                p1, state, cfg, offside_line,
                exempt_offside=state.is_offside_exempt_restart,
                allow_backward=allow_back,
                min_gain_x=(-180.0 if allow_back else 40.0),
            )
            ahead_opp_d = 999.0
            for o in state.opp_players:
                if o.x > bx - 15.0 and abs(o.y - by) < 115.0:
                    d_o = _HYPOT(o.x - bx, o.y - by)
                    if d_o < ahead_opp_d:
                        ahead_opp_d = d_o

            under_pressure = closest_opp_dist < 82.0
            open_lane_ahead = ahead_opp_d > 140.0 and bx < 940.0 and abs(by) < ph - 90.0
            pass_thresh = 112.0 if (bx > 740.0 and not under_pressure) else 86.0
            should_pass = (
                (pscore > pass_thresh and (under_pressure or not open_lane_ahead or tx > bx + 120.0))
                or (bx < -740.0 and pscore > 10.0)
                or (bx > 800.0 and abs(by) > 195.0 and pscore > 38.0)
                or (bx > 700.0 and tx > 850.0 and abs(ty) < 175.0 and pscore > 42.0)
                or (bx > 820.0 and closest_opp_dist < 68.0 and tx > 780.0 and abs(ty) < 200.0 and pscore > 30.0)
            )
            if should_pass:
                dx, dy = tx - bx, ty - by
                d = _HYPOT(dx, dy)
                ax, ay = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
                dot_now = knx * ax + kny * ay
                if dot_now >= 0.70 or (under_pressure and dot_now >= 0.40 and knx > 0.12):
                    runner.set_raw(primary_slot, sdk.make_input(sdk.INPUT_KICK, ptier))
                else:
                    bits, ready = _aimed_kick_steer(p1, bx, by, ax, ay, stage_dist=18.0, align_thresh=0.72)
                    if ready:
                        bits |= sdk.make_input(sdk.INPUT_KICK, ptier)
                    runner.set_raw(primary_slot, bits)
                return

            if under_pressure and bx < 220.0 and knx > 0.15:
                # Under pressure in own/mid third when facing forward: fast progressive clearance into channels
                runner.set_raw(primary_slot, sdk.KICK_BITS_POWER)
                return

            # Under pressure inside opponent box with no clean pass: force curved rebound/shot away from GK
            if bx > 880.0 and abs(by) < 210.0 and closest_opp_dist < 52.0 and knx > 0.25:
                gk_y = opp_gk_obj.y if opp_gk_obj is not None else 0.0
                crv = -85 if by <= gk_y else 85
                runner.set_raw(primary_slot, sdk.KICK_BITS_POWER, curve=crv)
                return

            # D. Inward Cut-Inside & Cruise Dribbling (strict sideline safety!)
            if bx > 760.0 and abs(by) > 190.0:
                carry_x, carry_y = pw - 180.0, _clamp(by * 0.22, -65.0, 65.0)
            elif bx > 820.0:
                carry_x, carry_y = pw, _clamp(by * 0.30, -80.0, 80.0)
            elif abs(by) > 340.0:
                # Never dribble parallel near sideline; angle cleanly inside toward half-space
                carry_x = min(pw - 110.0, bx + 160.0)
                carry_y = by * 0.52
            else:
                carry_x = min(pw - 80.0, bx + 160.0)
                carry_y = _clamp(by, -ph + 180.0, ph - 180.0)
            dx, dy = carry_x - bx, carry_y - by
            d = _HYPOT(dx, dy)
            ax, ay = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
            dot_carry = knx * ax + kny * ay
            if b.speed < 4.2 and dot_carry > 0.65:
                bits = sdk.steer_to_point(
                    p1.x, p1.y, p1.vx, p1.vy, bx + b.vx * 2.0, by + b.vy * 2.0,
                    tvx=b.vx, tvy=b.vy, sprint=False,
                ) | sdk.KICK_BITS_SOFT
            elif dot_carry > 0.30:
                bits = sdk.steer_to_point(
                    p1.x, p1.y, p1.vx, p1.vy,
                    bx - ax * 12.0 + b.vx * 2.0, by - ay * 12.0 + b.vy * 2.0,
                    tvx=b.vx * 0.5, tvy=b.vy * 0.5, sprint=False,
                )
            else:
                bits, _ = _aimed_kick_steer(p1, bx, by, ax, ay, sprint=False, stage_dist=17.0)
            runner.set_raw(primary_slot, bits)
            return

        # Out of kick range: ShotLineJockeySkill (tight goal-side seal) vs aligned intercept
        if not in_possession and (opp_has_ctrl or (p1.x >= bx - 4.0 and bx < -100.0) or (bx < -250.0 and best_out_tti >= min_opp_tti - 2)):
            sk_j = brain.jockey_skills[primary_slot]
            # Tight 18u close-down when goal-side; 26u recovery when slightly ahead
            sk_j.offset = 26.0 if p1.x >= bx - 4.0 else 18.0
            sk_j.sprint = p1.stamina_ratio > (0.16 if bx < -820.0 else 0.30) and dist_p1_ball > 28.0
            if runner.active[primary_slot] is not sk_j:
                runner.set_skill(primary_slot, sk_j)
            return

        need_sprint = (
            p1.stamina_ratio > 0.34
            and dist_p1_ball > 38.0
            and (
                (abs(best_out_tti - min_opp_tti) <= 10 and min_opp_tti < 45)
                or (bx > 480.0 and in_possession and p1.stamina_ratio > 0.42)
                or (p1.stamina_ratio > 0.56 and dist_p1_ball > 75.0)
                or (not in_possession and bx < -260.0 and p1.stamina_ratio > 0.42)
            )
        )
        # Pre-align behind ball on close approach in possession so we strike in 1 touch
        if in_possession and dist_p1_ball < 68.0 and (p1.x > bx - 8.0 or abs(by) > 360.0):
            aim_tx = pw if bx > 680.0 else min(pw - 90.0, bx + 200.0)
            aim_ty = 0.0 if bx > 680.0 else (by * 0.50 if abs(by) > 340.0 else _clamp(by, -ph + 140.0, ph - 140.0))
            dx, dy = aim_tx - bx, aim_ty - by
            d = _HYPOT(dx, dy)
            ax, ay = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
            bits, _ = _aimed_kick_steer(p1, bx, by, ax, ay, sprint=need_sprint, stage_dist=18.0)
            runner.set_raw(primary_slot, bits)
            return

        sk_int = brain.intercept_skills[primary_slot]
        sk_int.sprint = need_sprint
        sk_int.kick_on_reach = False
        if runner.active[primary_slot] is not sk_int:
            runner.set_skill(primary_slot, sk_int)


if __name__ == "__main__":
    sdk.validate_roster(ROSTER, team_size=11)
    sdk.run_team_agent(OranjeDiamondAgent())
