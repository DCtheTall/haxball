"""CarambolaFS (team_01) — Tournament v7 Head Coach Bot (v4.0).

Built from scratch on `bots/tournament_v7/haxball_sdk.py`.
Synthesizes:
  1. Futsal 4-0 Fluid Rotation (half-space +/-115 lanes, top-of-box cutback
     pivot, Segundo Palo far-post runs, attacking-half carrier hysteresis).
  2. High-Press Gegenpressing & Stamina Waves (2-wave turnover press led by
     a 0.195 Max-Sprint Pivot, idle-regen active rest on off-ball anchors).
  3. Hockey Dump-and-Chase & Wall-English Billiards (0.5-restitution +
     forward-english compensated sideline bank shots & box rebound rockets).
  4. Magnus Curve-Shot Artillery (distance-scaled banana-approach aiming +
     physics-exact PD velocity controller + 2-tick curved solver).
"""

from __future__ import annotations

import gc
import math
import sys
from pathlib import Path

_V7_DIR = Path(__file__).resolve().parent.parent
if str(_V7_DIR) not in sys.path:
    sys.path.insert(0, str(_V7_DIR))

import haxball_sdk as sdk  # noqa: E402

TEAM_NAME = "CarambolaFS"

# Roster R0: 0.195/7.20 Cannon GK + 1.25 Titan Fixo + 3x 1.10/0.53 Tank Curlers
ROSTER: list[dict[str, float]] = [
    # Slot 0: Max-Cap Cannon GK (0.195 dive, 7.20 kick, 0.80 stam, 0.00424 regen)
    {"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -1.00, "regen": -0.84, "finesse": -1.00},
    # Slot 1: 1.25-Stamina Titan Cannon Fixo
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 1.00, "regen": -1.00, "finesse": -1.00},
    # Slot 2: Fluid Pivot / Midfield Engine (1.10 stam, 7.20 kick, 0.53 spin)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
    # Slot 3: Wing Finisher Top (1.10 stam, 7.20 kick, 0.53 spin)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
    # Slot 4: Wing Finisher Bot (1.10 stam, 7.20 kick, 0.53 spin)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
]

_BALL_PRED: sdk.BallPredictor | None = None
_BRAINS: dict[int, "MatchBrain"] = {}

_DAMP_POW = tuple(0.96 ** t for t in range(65))
_COAST_TABLE = tuple(24.0 * (1.0 - _DAMP_POW[t]) for t in range(65))
_SAMPLE_TICKS = (1, 2, 3, 4, 6, 8, 10, 13, 16, 20, 25, 30, 36, 44, 52, 60)
_CURVE_CANDIDATES = (0, -60, 60, -100, 100)
_MAGNUS_2 = sdk.MAGNUS_COEF * 2.0
_BDAMP_2 = sdk.BALL_DAMPING * sdk.BALL_DAMPING
_SDAMP_2 = sdk.SPIN_DAMPING * sdk.SPIN_DAMPING


class MatchBrain:
    """Lightweight per-match state for carrier hysteresis, Gegenpress, and pass cuts."""

    __slots__ = (
        "own_attrs",
        "gegenpress_ticks",
        "pass_target_slot",
        "pass_cut_ticks",
        "last_passer_slot",
        "sticky_carrier",
        "prev_my_kick_cd",
        "prev_opp_kick_cd",
    )

    def __init__(self) -> None:
        self.own_attrs: list[sdk.PlayerAttributes] = []
        self.gegenpress_ticks: int = 0
        self.pass_target_slot: int = -1
        self.pass_cut_ticks: int = 0
        self.last_passer_slot: int = -1
        self.sticky_carrier: int = 2
        self.prev_my_kick_cd: list[int] = [0, 0, 0, 0, 0]
        self.prev_opp_kick_cd: list[int] = [0, 0, 0, 0, 0]


def _get_brain(match_id: int, state: sdk.CanonicalState) -> MatchBrain:
    brain = _BRAINS.get(match_id)
    if brain is None:
        brain = MatchBrain()
        _BRAINS[match_id] = brain
    if not brain.own_attrs:
        brain.own_attrs = [
            p.attributes if p.attributes is not None else sdk.resolve_player_stats(ROSTER[i])
            for i, p in enumerate(state.my_players)
        ]
    return brain


def _pd_steer(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    accel: float,
    arrive_tau: float = 3.0,
    sprint: bool = False,
    sprint_mult: float = 1.20,
    deadband: float = 1.6,
) -> int:
    """O(1) octant PD velocity controller (zero loop allocation)."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    if d2 <= deadband * deadband and (pvx * pvx + pvy * pvy) < 0.04:
        return sdk.INPUT_NONE

    eff_a = accel * (sprint_mult if sprint else 1.0)
    max_spd = eff_a * 24.0
    dist = math.sqrt(d2)
    speed = dist / arrive_tau
    if speed > max_spd:
        speed = max_spd
    inv_d = speed / dist if dist > 1e-6 else 0.0
    ex = dx * inv_d - pvx * 0.96
    ey = dy * inv_d - pvy * 0.96
    if ex * ex + ey * ey < 1e-6:
        return sdk.INPUT_NONE

    ax = abs(ex)
    ay = abs(ey)
    bits = 0
    if ax > ay * 0.41421356237309503:
        bits |= sdk.INPUT_RIGHT if ex > 0.0 else sdk.INPUT_LEFT
    if ay > ax * 0.41421356237309503:
        bits |= sdk.INPUT_DOWN if ey > 0.0 else sdk.INPUT_UP
    if sprint and bits:
        bits |= sdk.INPUT_SPRINT
    return bits


def _fast_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    accel: float,
    reach_r: float,
    pred_xs: list[float],
    pred_ys: list[float],
    pred_n: int,
    out_point: list[float] | None = None,
) -> int:
    """Estimate earliest tick `t in 0..pred_n` a disc can reach `(pred_xs[t], pred_ys[t])`."""
    dx0 = pred_xs[0] - px
    dy0 = pred_ys[0] - py
    if dx0 * dx0 + dy0 * dy0 <= reach_r * reach_r:
        if out_point is not None:
            out_point[0] = pred_xs[0]
            out_point[1] = pred_ys[0]
        return 0

    for t in _SAMPLE_TICKS:
        if t > pred_n:
            break
        bx = pred_xs[t]
        by = pred_ys[t]
        coast = _COAST_TABLE[t]
        cx = px + pvx * coast
        cy = py + pvy * coast
        max_disp = accel * (t - coast) * 25.0 + reach_r
        ex = bx - cx
        ey = by - cy
        if ex * ex + ey * ey <= max_disp * max_disp:
            if out_point is not None:
                out_point[0] = bx
                out_point[1] = by
            return t

    bx = pred_xs[pred_n]
    by = pred_ys[pred_n]
    if out_point is not None:
        out_point[0] = bx
        out_point[1] = by
    dist = math.hypot(bx - px, by - py) - reach_r
    if dist <= 0.0:
        return pred_n
    return pred_n + int(dist / max(accel * 24.0, 1.0)) + 4


def _point_tti(
    px: float, py: float, pvx: float, pvy: float, tx: float, ty: float, accel: float, reach_r: float
) -> int:
    """Fast closed-form ticks to reach static point `(tx, ty)`."""
    dx = tx - px
    dy = ty - py
    dist = math.hypot(dx, dy) - reach_r
    if dist <= 0.0:
        return 0
    for t in _SAMPLE_TICKS:
        coast = _COAST_TABLE[t]
        cx = px + pvx * coast
        cy = py + pvy * coast
        max_disp = accel * (t - coast) * 25.0 + reach_r
        ex = tx - cx
        ey = ty - cy
        if ex * ex + ey * ey <= max_disp * max_disp:
            return t
    return 64 + int(dist / max(accel * 24.0, 1.0))


def _fast_curve_trace_goal(
    bx: float,
    by: float,
    vx0: float,
    vy0: float,
    omega0: float,
    pw: float,
    ph: float,
    gh: float,
    opp_players: list[sdk.PlayerView],
    opp_gk_slot: int,
) -> tuple[bool, float, int, float]:
    """Ultra-fast 2-tick step curved raycast with wall bounces & english."""
    if vx0 <= 0.25:
        return False, by, 60, -999.0

    x, y, vx, vy, w = bx, by, vx0, vy0, omega0
    max_y = ph - 10.0
    goal_x = pw + 10.0
    min_clr = 999.0

    for step in range(1, 31):
        t = step * 2
        if w != 0.0:
            k = _MAGNUS_2 * w
            nvx = vx - k * vy
            nvy = vy + k * vx
            vx, vy = nvx, nvy
        x += vx * 2.0
        y += vy * 2.0

        if y > max_y:
            pre_spd = math.hypot(vx, vy)
            y = max_y - (y - max_y) * 0.5
            vy = -abs(vy) * 0.5
            if w != 0.0:
                vx += 0.08 * w * pre_spd
                w *= 0.50
        elif y < -max_y:
            pre_spd = math.hypot(vx, vy)
            y = -max_y + (-max_y - y) * 0.5
            vy = abs(vy) * 0.5
            if w != 0.0:
                vx -= 0.08 * w * pre_spd
                w *= 0.50

        vx *= _BDAMP_2
        vy *= _BDAMP_2
        w *= _SDAMP_2

        if t <= 26:
            for op in opp_players:
                if op.slot == opp_gk_slot:
                    continue
                clr = math.hypot(op.x + op.vx * min(t, 8) * 0.4 - x, op.y + op.vy * min(t, 8) * 0.4 - y) - 25.0
                if clr < min_clr:
                    min_clr = clr
                if clr < -2.5:
                    return False, y, t, clr

        if x >= goal_x:
            if abs(y) <= gh - 3.0:
                return True, y, t, min_clr
            return False, y, t, min_clr

        if vx <= 0.25:
            return False, y, t, min_clr

    return False, y, 60, min_clr


def _lane_block_score(
    ax: float, ay: float, bx: float, by: float, opp_players: list[sdk.PlayerView], opp_gk_slot: int = -1
) -> float:
    """O(1) segment blockage metric (0.0 = wide open, >=1.0 = blocked)."""
    abx = bx - ax
    aby = by - ay
    ab_sq = abx * abx + aby * aby
    if ab_sq < 1e-6:
        return 0.0
    inv_ab = 1.0 / ab_sq
    blk = 0.0
    for op in opp_players:
        if op.slot == opp_gk_slot:
            continue
        px = op.x + op.vx * 4.0
        py = op.y + op.vy * 4.0
        t = ((px - ax) * abx + (py - ay) * aby) * inv_ab
        if 0.04 < t < 0.96:
            cx = ax + abx * t
            cy = ay + aby * t
            d2 = (px - cx) ** 2 + (py - cy) ** 2
            eff_r = 22.0 + t * 18.0
            if d2 < eff_r * eff_r:
                blk += 1.0 - math.sqrt(d2) / eff_r
    return blk


def _velocity_comp_dir(aim_nx: float, aim_ny: float, bvx: float, bvy: float, kick_str: float) -> tuple[float, float]:
    """Compute unit kick normal u so `(bvel + kick_str * u)` aligns with `(aim_nx, aim_ny)`."""
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny

    ux_p = -v_perp_x / max(kick_str, 1.0)
    uy_p = -v_perp_y / max(kick_str, 1.0)
    pmag = math.hypot(ux_p, uy_p)
    if pmag > 0.72:
        sc = 0.72 / pmag
        ux_p *= sc
        uy_p *= sc
        pmag = 0.72
    u_par = math.sqrt(max(0.01, 1.0 - pmag * pmag))
    ux = u_par * aim_nx + ux_p
    uy = u_par * aim_ny + uy_p
    ul = max(1e-6, math.hypot(ux, uy))
    return ux / ul, uy / ul


def _evaluate_contact_kick(
    p: sdk.PlayerView,
    attrs: sdk.PlayerAttributes,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    brain: MatchBrain,
    opp_gk: sdk.PlayerView,
    my_slots_open: list[tuple[int, float, float]],
) -> tuple[int, int]:
    """O(1) ultra-fast contact kick decision: returns `(tier, curve)` or `(-1, 0)`."""
    b = state.ball
    bx, by = b.x, b.y
    dx = bx - p.x
    dy = by - p.y
    dist = math.hypot(dx, dy)
    if dist > 1e-6:
        dir_x = dx / dist
        dir_y = dy / dist
    else:
        dir_x = 1.0
        dir_y = 0.0

    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    stam = p.stamina
    max_stam = attrs.max_stamina
    s_ratio = stam / max(max_stam, 1e-6)
    opp_players = state.opp_players

    min_opp_d = 999.0
    for op in opp_players:
        d = math.hypot(op.x - bx, op.y - by)
        if d < min_opp_d:
            min_opp_d = d

    # 1. Own-goal safety guard
    test_vx = b.vx + attrs.max_kick_strength * dir_x
    if bx < -320.0 and test_vx < -0.6 and abs(by) < gh + 95.0:
        return -1, 0

    # 2. GK Cannon Clearance / Outlet
    if p.slot == 0:
        safe_forward = dir_x > 0.12
        safe_corner_wall = dir_x > -0.02 and abs(by) > 75.0 and dir_y * by > 0.35
        if safe_forward or safe_corner_wall:
            for tm_slot, tx, ty in my_slots_open:
                if tx > -280.0:
                    pdx = tx - bx
                    pdy = ty - by
                    plen = math.hypot(pdx, pdy)
                    if plen > 150.0 and (dir_x * pdx + dir_y * pdy) / plen > 0.84:
                        if _lane_block_score(bx, by, tx, ty, opp_players) < 0.32:
                            brain.pass_target_slot = tm_slot
                            brain.last_passer_slot = 0
                            brain.pass_cut_ticks = 45
                            return sdk.KICK_TIER_STANDARD, 0
            if min_opp_d < 85.0 and s_ratio >= 0.65 and attrs.max_kick_strength >= 5.5 and dir_x > 0.22:
                return sdk.KICK_TIER_POWER, 0
            return sdk.KICK_TIER_STANDARD, 0
        return -1, 0

    # 3. Shooting, Banana Curlers & Verified Wall-English Bank Shots
    if bx > 90.0 and dir_x > 0.14:
        best_score = -1e9
        best_tier = -1
        best_curve = 0

        if s_ratio >= 0.36:
            tiers = (sdk.KICK_TIER_POWER, sdk.KICK_TIER_STANDARD)
        elif s_ratio >= 0.16:
            tiers = (sdk.KICK_TIER_STANDARD, sdk.KICK_TIER_MEDIUM)
        else:
            tiers = (sdk.KICK_TIER_STANDARD,)

        gk_accel = 0.142
        gk_reach = opp_gk.radius + b.radius - 2.0
        allow_curve = attrs.max_spin_impulse >= 0.45

        for tier in tiers:
            if tier == sdk.KICK_TIER_POWER and s_ratio < 0.36 and bx < 420.0:
                continue
            cands = _CURVE_CANDIDATES if allow_curve else (0,)
            for curve in cands:
                if curve != 0:
                    if bx < 150.0 or s_ratio < 0.34:
                        continue
                    if tier == sdk.KICK_TIER_POWER and s_ratio < 0.44 and bx < 340.0:
                        continue

                nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
                    p.x, p.y, bx, by, b.vx, b.vy, b.omega,
                    tier=tier, curve=curve, stamina=stam, attrs=attrs,
                )
                hits, end_y, cross_t, min_clr = _fast_curve_trace_goal(
                    bx, by, nvx, nvy, nomega, pw, ph, gh, opp_players, opp_gk.slot
                )
                if not hits:
                    continue

                gk_tti = _point_tti(
                    opp_gk.x, opp_gk.y, opp_gk.vx, opp_gk.vy,
                    pw - 18.0, end_y, gk_accel, gk_reach,
                )
                gk_margin = gk_tti - cross_t
                corner_dist = abs(end_y)

                if bx < 240.0 and gk_margin < -10 and corner_dist < 45.0:
                    continue

                power_bonus = 20.0 if tier == sdk.KICK_TIER_POWER else 0.0
                score = (
                    120.0
                    + gk_margin * 7.5
                    + min(min_clr, 35.0) * 0.7
                    + min(corner_dist, gh - 6.0) * 0.25
                    + power_bonus
                    - (2.5 if curve != 0 else 0.0)
                )

                if curve == 0 and gk_margin >= 4 and min_clr > 10.0 and tier == sdk.KICK_TIER_POWER:
                    return tier, 0

                if score > best_score:
                    best_score = score
                    best_tier = tier
                    best_curve = curve

        if best_tier >= 0 and best_score > 45.0:
            return best_tier, best_curve

    # 4. Futsal 4-0 Progressive Passing Triangles & Box Cutbacks
    if my_slots_open:
        best_pass_score = -1e9
        best_pass_tier = -1
        best_pass_curve = 0
        best_tm = -1

        for tm_slot, tx, ty in my_slots_open:
            if tm_slot == p.slot or tm_slot == 0:
                continue
            pdx = tx - bx
            pdy = ty - by
            plen = math.hypot(pdx, pdy)
            if plen < 55.0 or plen > 620.0:
                continue
            progress = tx - bx
            in_box_cutback = bx > 420.0 and tx > 280.0 and abs(ty) < 120.0
            min_prog = 0.0 if bx > 80.0 else 35.0
            if progress < min_prog and not in_box_cutback and not (bx < -420.0 and abs(ty - by) > 130.0):
                continue

            ux = pdx / plen
            uy = pdy / plen
            dot = dir_x * ux + dir_y * uy
            if dot < 0.74:
                continue

            blk = _lane_block_score(bx, by, tx, ty, opp_players)
            if blk < 0.28 and dot > 0.84:
                tier = (
                    sdk.KICK_TIER_SOFT if (plen < 185.0 and bx > 80.0)
                    else (sdk.KICK_TIER_MEDIUM if plen < 370.0 else sdk.KICK_TIER_STANDARD)
                )
                sc = progress * 0.30 + (1.0 - blk) * 34.0 + dot * 24.0 + (65.0 if in_box_cutback else 0.0)
                if sc > best_pass_score:
                    best_pass_score = sc
                    best_pass_tier = tier
                    best_pass_curve = 0
                    best_tm = tm_slot
            elif blk < 0.62 and attrs.max_spin_impulse >= 0.45 and s_ratio >= 0.58 and plen > 150.0 and bx > 20.0 and (progress > 40.0 or in_box_cutback):
                cross_z = 0.0
                for op in opp_players:
                    if math.hypot(op.x - (bx + tx) * 0.5, op.y - (by + ty) * 0.5) < plen * 0.45:
                        cross_z += ux * (op.y - by) - uy * (op.x - bx)
                bend_c = -60 if cross_z > 0.0 else 60
                sc = progress * 0.25 + (1.0 - blk) * 22.0 + 16.0 + (45.0 if in_box_cutback else 0.0)
                if sc > best_pass_score:
                    best_pass_score = sc
                    best_pass_tier = sdk.KICK_TIER_MEDIUM
                    best_pass_curve = bend_c
                    best_tm = tm_slot

        if best_pass_tier >= 0 and best_pass_score > 20.0:
            brain.pass_target_slot = best_tm
            brain.last_passer_slot = p.slot
            brain.pass_cut_ticks = 45
            return best_pass_tier, best_pass_curve

    # 5. Defensive Half Progressive Exit & Box / Corner Escape
    if bx < -400.0:
        if abs(by) > 95.0:
            if (dir_x > 0.08 or (dir_x > -0.02 and dir_y * by > 0.42)) and min_opp_d < 130.0:
                if min_opp_d < 72.0 and s_ratio >= 0.55 and dir_x > 0.14:
                    return sdk.KICK_TIER_POWER, 0
                return sdk.KICK_TIER_STANDARD, 0
        elif dir_x > 0.18 and min_opp_d < 135.0:
            if min_opp_d < 80.0 and s_ratio >= 0.52 and dir_x > 0.24:
                return sdk.KICK_TIER_POWER, 0
            return sdk.KICK_TIER_STANDARD, 0
    if bx < 80.0 and dir_x > 0.32:
        if min_opp_d < 145.0 or (bx < -90.0 and dir_x > 0.52):
            if min_opp_d < 68.0 and s_ratio >= 0.68 and bx < -280.0:
                return sdk.KICK_TIER_POWER, 0
            return sdk.KICK_TIER_STANDARD, 0

    # 6. Anti-Freeze Box Rebound Rockets (final third only)
    if bx >= 330.0 and min_opp_d < 60.0 and dir_x > 0.42 and abs(by) < gh + 105.0:
        tier = sdk.KICK_TIER_POWER if s_ratio >= 0.42 else sdk.KICK_TIER_STANDARD
        c = 0
        if attrs.max_spin_impulse >= 0.45 and s_ratio >= 0.48 and abs(by) > 40.0:
            c = 55 if by < 0.0 else -55
        return tier, c

    # 7. Deep wing cutback across penalty spot when pinned wide
    if bx > pw - 220.0 and abs(by) > gh + 25.0 and dir_y * by < -0.25:
        c = (55 if by < 0.0 else -55) if (s_ratio >= 0.55 and attrs.max_spin_impulse >= 0.45) else 0
        return sdk.KICK_TIER_MEDIUM, c

    # 8. Close-range scramble / tap-in finish
    if bx > pw - 260.0 and abs(by) < gh + 80.0 and dir_x > 0.12:
        tier = sdk.KICK_TIER_POWER if s_ratio >= 0.40 else sdk.KICK_TIER_STANDARD
        return tier, 0

    return -1, 0


def _compute_approach_point(
    p: sdk.PlayerView,
    attrs: sdk.PlayerAttributes,
    tx_ball: float,
    ty_ball: float,
    bvx: float,
    bvy: float,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    opp_gk: sdk.PlayerView,
    my_slots_open: list[tuple[int, float, float]],
    contested: bool,
) -> tuple[float, float, bool, float]:
    """Compute velocity-compensated approach target + arrive_tau for PD steering."""
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    opp_players = state.opp_players

    best_aim_x = pw
    best_aim_y = 0.0
    best_score = -1e9

    in_corner = tx_ball > pw - 240.0 and abs(ty_ball) > gh + 25.0

    if in_corner:
        best_aim_x = pw - 165.0
        best_aim_y = -25.0 if ty_ball > 0.0 else 25.0
        for tm_slot, mx, my in my_slots_open:
            if tm_slot != p.slot and tm_slot != 0 and mx > 300.0 and abs(my) < 130.0:
                best_aim_x = mx
                best_aim_y = my
                break
    elif tx_ball <= -40.0:
        deep_own = tx_ball < -340.0
        for tm_slot, mx, my in my_slots_open:
            if tm_slot == p.slot or tm_slot == 0 or mx < tx_ball + 80.0:
                continue
            blk = _lane_block_score(tx_ball, ty_ball, mx, my, opp_players)
            cross_pen = 16.0 if (deep_own and ty_ball * my < -1200.0 and blk > 0.10) else 0.0
            sc = (mx - tx_ball) * 0.28 + (1.0 - blk) * 35.0 - cross_pen
            if sc > best_score:
                best_score = sc
                best_aim_x = mx
                best_aim_y = my
        if deep_own:
            sgn_y = 1.0 if ty_ball >= 0.0 else -1.0
            clear_cands = (
                (sgn_y * 230.0, 8.0),
                (sgn_y * 155.0, 4.0),
                (-sgn_y * 175.0, -10.0),
            )
            ax = min(140.0, tx_ball + 400.0)
            for cand_y, bonus in clear_cands:
                blk = _lane_block_score(tx_ball, ty_ball, ax, cand_y, opp_players)
                sc = (1.0 - blk) * 38.0 + bonus
                if sc > best_score:
                    best_score = sc
                    best_aim_x = ax
                    best_aim_y = cand_y
        else:
            for cand_y in (-145.0, 0.0, 145.0):
                ax = min(300.0, tx_ball + 380.0)
                blk = _lane_block_score(tx_ball, ty_ball, ax, cand_y, opp_players)
                sc = (1.0 - blk) * 38.0 + (4.0 if abs(cand_y) > 90.0 else 0.0)
                if sc > best_score:
                    best_score = sc
                    best_aim_x = ax
                    best_aim_y = cand_y
    else:
        spin_scale = attrs.max_spin_impulse / 0.53
        banana_y = gh + 26.0 * spin_scale * max(0.35, min(1.15, (pw - tx_ball) / 400.0))
        candidates = [
            (pw, -gh * 0.80),
            (pw, gh * 0.80),
            (pw, -gh * 0.45),
            (pw, gh * 0.45),
            (pw, 0.0),
            (pw, -banana_y),
            (pw, banana_y),
        ]
        if 250.0 < tx_ball < 550.0 and abs(ty_ball) < 165.0:
            candidates.append((pw, -2.65 * ph))
            candidates.append((pw, 2.65 * ph))

        best_shot_blk = 9.0
        for idx, (ax, ay) in enumerate(candidates):
            blk = _lane_block_score(tx_ball, ty_ball, ax, ay, opp_players, opp_gk.slot)
            if blk < best_shot_blk:
                best_shot_blk = blk
            is_bank = idx >= 7
            is_banana = 5 <= idx <= 6
            gk_y_err = abs(ay - opp_gk.y) if abs(ay) <= gh else abs((ay * 0.45) - opp_gk.y)
            sc = (1.0 - blk) * 48.0 + min(gk_y_err, 120.0) * 0.45 - (15.0 if is_bank else (5.0 if is_banana else 0.0))
            if sc > best_score:
                best_score = sc
                best_aim_x = ax
                best_aim_y = ay

        if tx_ball < 460.0:
            for tm_slot, mx, my in my_slots_open:
                if tm_slot == p.slot or tm_slot == 0 or mx < tx_ball + 15.0:
                    continue
                if abs(my) > 200.0 and mx > 200.0:
                    continue
                blk = _lane_block_score(tx_ball, ty_ball, mx, my, opp_players)
                if blk < 0.30:
                    block_bonus = 42.0 if best_shot_blk > 0.32 else 10.0
                    sc = (mx - tx_ball) * 0.24 + (1.0 - blk) * 34.0 + block_bonus
                    if sc > best_score:
                        best_score = sc
                        best_aim_x = mx
                        best_aim_y = my

        if abs(ty_ball) > 155.0 and tx_ball < 520.0:
            best_aim_x = pw
            best_aim_y = -gh * 0.75 if ty_ball < 0.0 else gh * 0.75
        elif 40.0 < tx_ball < 420.0 and best_shot_blk > 0.45 and best_score < 32.0:
            top_blk = _lane_block_score(tx_ball, ty_ball, pw, -gh * 1.10, opp_players)
            bot_blk = _lane_block_score(tx_ball, ty_ball, pw, gh * 1.10, opp_players)
            best_aim_x = pw
            best_aim_y = -gh * 1.10 if top_blk <= bot_blk else gh * 1.10

    gx = best_aim_x - tx_ball
    gy = best_aim_y - ty_ball
    glen = math.hypot(gx, gy)
    if glen > 1e-6:
        aim_nx, aim_ny = gx / glen, gy / glen
    else:
        aim_nx, aim_ny = 1.0, 0.0

    strike_nx, strike_ny = _velocity_comp_dir(aim_nx, aim_ny, bvx, bvy, attrs.max_kick_strength)

    behind_ball = (tx_ball - p.x) * strike_nx + (ty_ball - p.y) * strike_ny
    perp_err = abs((p.x - tx_ball) * (-strike_ny) + (p.y - ty_ball) * strike_nx)
    dist_pb = math.hypot(p.x - tx_ball, p.y - ty_ball)

    if behind_ball > -4.0:
        if perp_err < 11.5 and dist_pb < 88.0:
            ap_x = tx_ball + strike_nx * 6.0
            ap_y = ty_ball + strike_ny * 6.0
            tau = 1.8 if contested else 2.2
        else:
            ap_x = tx_ball - strike_nx * 22.0
            ap_y = ty_ball - strike_ny * 22.0
            tau = 2.2 if contested else 3.0
    else:
        side_sign = -1.0 if p.y < ty_ball else 1.0
        if abs(p.y - ty_ball) < 8.0:
            side_sign = -1.0 if ty_ball > 0.0 else 1.0
        arc_r = 40.0
        ap_x = tx_ball - strike_nx * 32.0 - strike_ny * (side_sign * arc_r)
        ap_y = ty_ball - strike_ny * 32.0 + strike_nx * (side_sign * arc_r)
        tau = 3.2

    ap_x = max(-pw - 25.0, min(pw + 25.0, ap_x))
    ap_y = max(-ph - 15.0, min(ph + 15.0, ap_y))
    return ap_x, ap_y, dist_pb > 40.0, tau


def step_fn(state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
    """Main 60 FPS decision function."""
    global _BALL_PRED
    if _BALL_PRED is None:
        _BALL_PRED = sdk.BallPredictor(cfg, max_ticks=64)

    inputs = [0, 0, 0, 0, 0]
    curves = [0, 0, 0, 0, 0]

    if state.is_goal_scored or state.is_finished:
        return inputs, curves

    brain = _get_brain(state.match_id, state)
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    b = state.ball
    bx, by, bvx, bvy = b.x, b.y, b.vx, b.vy
    my_players = state.my_players
    opp_players = state.opp_players
    attrs_list = brain.own_attrs
    kick_reach = cfg.kick_margin + 15.0 + 10.0

    opp_gk = opp_players[0]
    max_ox = -1e9
    for op in opp_players:
        if op.x > max_ox:
            max_ox = op.x
            opp_gk = op

    opp_kicked = False
    my_kicked = False
    for p in my_players:
        if brain.prev_my_kick_cd[p.slot] == 0 and p.kick_cooldown > 0:
            my_kicked = True
        brain.prev_my_kick_cd[p.slot] = p.kick_cooldown
    for op in opp_players:
        if brain.prev_opp_kick_cd[op.slot] == 0 and op.kick_cooldown > 0:
            opp_kicked = True
        brain.prev_opp_kick_cd[op.slot] = op.kick_cooldown

    if opp_kicked:
        brain.gegenpress_ticks = 95
        brain.pass_cut_ticks = 0
        brain.pass_target_slot = -1
    elif my_kicked:
        brain.gegenpress_ticks = 0
    elif brain.gegenpress_ticks > 0:
        brain.gegenpress_ticks -= 1

    if brain.pass_cut_ticks > 0:
        brain.pass_cut_ticks -= 1
    else:
        brain.pass_target_slot = -1
        brain.last_passer_slot = -1

    if state.is_opp_kickoff:
        ko_targets = (
            (-pw + 26.0, 0.0),
            (-360.0, 0.0),
            (-126.0, 0.0),
            (-150.0, -140.0),
            (-150.0, 140.0),
        )
        for p in my_players:
            tx, ty = ko_targets[p.slot]
            if math.hypot(tx - p.x, ty - p.y) > 10.0:
                inputs[p.slot] = _pd_steer(
                    p.x, p.y, p.vx, p.vy, tx, ty, attrs_list[p.slot].cruise_accel, arrive_tau=6.0
                )
        return inputs, curves

    pred = _BALL_PRED
    assert pred is not None
    pred_n = pred.predict(bx, by, bvx, bvy, b.omega, 64, stop_on_goal=True)
    pxs = pred.xs
    pys = pred.ys

    if state.is_our_kickoff:
        d3 = math.hypot(my_players[3].x - bx, my_players[3].y - by)
        d4 = math.hypot(my_players[4].x - bx, my_players[4].y - by)
        taker = my_players[3] if d3 <= d4 else my_players[4]
        other_fwd = my_players[4] if taker.slot == 3 else my_players[3]

        aim_y = 115.0 if taker.y <= by else -115.0
        aim_x = 240.0
        vdx = aim_x - bx
        vdy = aim_y - by
        vlen = math.hypot(vdx, vdy)
        ap_x = bx - (vdx / vlen) * 16.0
        ap_y = by - (vdy / vlen) * 16.0
        ta = attrs_list[taker.slot]

        if sdk.can_kick(taker.x, taker.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=taker.kick_cooldown):
            if bx > taker.x - 4.0:
                steer_b = _pd_steer(
                    taker.x, taker.y, taker.vx, taker.vy, bx, by, ta.cruise_accel, arrive_tau=2.0
                )
                inputs[taker.slot] = sdk.make_input(steer_b | sdk.INPUT_KICK, sdk.KICK_TIER_STANDARD)
                brain.pass_target_slot = other_fwd.slot
                brain.last_passer_slot = taker.slot
                brain.pass_cut_ticks = 45
            else:
                inputs[taker.slot] = _pd_steer(
                    taker.x, taker.y, taker.vx, taker.vy, ap_x, ap_y, ta.cruise_accel,
                    arrive_tau=2.2, sprint=True, sprint_mult=ta.sprint_mult,
                )
        else:
            inputs[taker.slot] = _pd_steer(
                taker.x, taker.y, taker.vx, taker.vy, ap_x, ap_y, ta.cruise_accel,
                arrive_tau=2.2, sprint=True, sprint_mult=ta.sprint_mult,
            )

        ko_pos = {
            0: (-pw + 26.0, 0.0),
            1: (-380.0, 0.0),
            2: (-175.0, -120.0 if aim_y > 0.0 else 120.0),
            other_fwd.slot: (-28.0, aim_y),
        }
        for s_idx, (tx, ty) in ko_pos.items():
            pl = my_players[s_idx]
            if math.hypot(tx - pl.x, ty - pl.y) > 10.0:
                inputs[s_idx] = _pd_steer(
                    pl.x, pl.y, pl.vx, pl.vy, tx, ty, attrs_list[s_idx].cruise_accel, arrive_tau=5.0
                )
        return inputs, curves

    # --- Normal Playing State ---
    my_ttis = [64] * 5
    my_int_pts = [[bx, by], [bx, by], [bx, by], [bx, by], [bx, by]]
    min_my_out_t = 999
    min_my_out_slot = 2

    for i, p in enumerate(my_players):
        a = attrs_list[i]
        eff_accel = a.cruise_accel * (a.sprint_mult if p.stamina_ratio > 0.60 else 1.0)
        t = _fast_tti(p.x, p.y, p.vx, p.vy, eff_accel, kick_reach, pxs, pys, pred_n, my_int_pts[i])
        my_ttis[i] = t
        if i != 0 and t < min_my_out_t:
            min_my_out_t = t
            min_my_out_slot = i

    min_opp_t = 999
    for op in opp_players:
        t = _fast_tti(op.x, op.y, op.vx, op.vy, 0.145, kick_reach, pxs, pys, pred_n, None)
        if t < min_opp_t:
            min_opp_t = t

    we_have_edge = min_my_out_t <= min_opp_t + 5
    deep_defense = bx < -180.0 and (min_opp_t + 5 < min_my_out_t)
    box_lock = deep_defense or (bx < -360.0 and min_opp_t <= 28)

    my_slots_open: list[tuple[int, float, float]] = [
        (i, my_players[i].x + my_players[i].vx * 6.0, my_players[i].y + my_players[i].vy * 6.0)
        for i in range(1, 5)
    ]

    # --- 2. Goalkeeper (Slot 0) ---
    gk = my_players[0]
    gk_attrs = attrs_list[0]
    if sdk.can_kick(gk.x, gk.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=gk.kick_cooldown):
        tier, curve = _evaluate_contact_kick(gk, gk_attrs, state, cfg, brain, opp_gk, my_slots_open)
        if tier >= 0:
            steer_bits = _pd_steer(gk.x, gk.y, gk.vx, gk.vy, bx, by, gk_attrs.cruise_accel, arrive_tau=2.0)
            inputs[0] = sdk.make_input(steer_bits | sdk.INPUT_KICK, tier)
            curves[0] = curve
        else:
            # Never kick blindly when goal-side angle is unsafe; reposition behind ball
            inputs[0] = sdk.steer_to_point(
                gk.x, gk.y, gk.vx, gk.vy,
                max(-pw + 18.0, bx - 18.0), max(-gh + 14.0, min(gh - 14.0, by)),
                arrive_radius=1.5, brake_lead=0.25, sprint=False,
            )
    else:
        shot_t = -1
        line_t = -1
        line_x = -pw + 22.0
        for t in range(1, pred_n + 1):
            if line_t < 0 and pxs[t] <= line_x:
                line_t = t
            if pxs[t] <= -pw + b.radius + 8.0 and abs(pys[t]) <= gh + 16.0:
                shot_t = t
                break

        if shot_t > 0:
            gk_fatigue = 0.65 + 0.35 * gk.stamina_ratio
            gk_eff_a = gk_attrs.cruise_accel * (gk_attrs.sprint_mult if gk.stamina_ratio > 0.14 else 1.0) * gk_fatigue
            gk_reach = gk.radius + b.radius - 1.0
            save_t = shot_t
            for t in range(1, shot_t):
                if pxs[t] <= -pw + 110.0:
                    if _point_tti(gk.x, gk.y, gk.vx, gk.vy, pxs[t], pys[t], gk_eff_a, gk_reach) <= t:
                        save_t = t
                        break
            if pxs[save_t] > -pw + 95.0 or save_t == shot_t:
                ref_t = line_t if line_t > 0 else shot_t
                sx = line_x
                sy = max(-gh + 13.0, min(gh - 13.0, pys[ref_t]))
            else:
                sx = max(-pw + 18.0, min(-pw + 80.0, pxs[save_t]))
                sy = max(-gh + 13.0, min(gh - 13.0, pys[save_t]))
            dist_save = math.hypot(sx - gk.x, sy - gk.y)
            on_frame_urgent = abs(pys[shot_t]) <= gh + 8.0 and shot_t <= 26
            spr_floor = 0.14 if on_frame_urgent else 0.32
            use_sprint = dist_save > 12.0 and gk.stamina_ratio > spr_floor
            inputs[0] = sdk.steer_to_point(
                gk.x, gk.y, gk.vx, gk.vy, sx, sy, arrive_radius=1.5, brake_lead=0.20, sprint=use_sprint
            )
        elif (
            my_ttis[0] <= min_opp_t - 4
            and bx < -pw + 145.0
            and abs(by) < gh + 32.0
            and min_my_out_t > my_ttis[0] + 4
            and gk.stamina_ratio > 0.40
        ):
            tx, ty = my_int_pts[0]
            use_sprint = math.hypot(tx - gk.x, ty - gk.y) > 25.0 and gk.stamina_ratio > 0.45
            inputs[0] = sdk.steer_to_point(
                gk.x, gk.y, gk.vx, gk.vy, tx - 14.0, ty, arrive_radius=1.0, brake_lead=0.0, sprint=use_sprint
            )
        else:
            look_t = min(10, pred_n)
            ref_x = 0.65 * bx + 0.35 * pxs[look_t]
            ref_y = 0.65 * by + 0.35 * pys[look_t]
            closeness = max(0.0, min(1.0, (-ref_x - 100.0) / 550.0))
            y_scale = 0.34 + 0.30 * closeness
            gk_tx = -pw + 24.0 + max(0.0, min(22.0, (ref_x + pw) * 0.026))
            gk_ty = max(-(gh - 13.0), min(gh - 13.0, ref_y * y_scale))
            dist_home = math.hypot(gk_tx - gk.x, gk_ty - gk.y)
            home_db = 12.0 if ref_x > 80.0 else (6.5 if ref_x > -320.0 else 4.5)
            if dist_home <= home_db:
                inputs[0] = sdk.INPUT_NONE
            else:
                use_sprint = ref_x < -220.0 and dist_home > 42.0 and gk.stamina_ratio > 0.48
                inputs[0] = sdk.steer_to_point(
                    gk.x, gk.y, gk.vx, gk.vy, gk_tx, gk_ty, arrive_radius=4.0, brake_lead=0.80, sprint=use_sprint
                )

    # --- 3. Futsal 4-0 Fluid Role Assignment (Attacking Hysteresis) ---
    fixo_slot = 1
    if min_my_out_slot == 1 and bx < 80.0 and not (bx < -420.0 and abs(by) > 140.0):
        deepest_x = 1e9
        for s_idx in (2, 3, 4):
            if my_players[s_idx].x < deepest_x:
                deepest_x = my_players[s_idx].x
                fixo_slot = s_idx

    sc = brain.sticky_carrier
    if we_have_edge and bx > -120.0 and sc in (1, 2, 3, 4) and sc != fixo_slot and my_ttis[sc] <= min_my_out_t + 4:
        carrier_slot = sc
    else:
        carrier_slot = min_my_out_slot
        if carrier_slot == fixo_slot and (bx > 120.0 or (bx < -420.0 and abs(by) > 140.0)):
            best_alt_t = 999
            for s_idx in (2, 3, 4):
                if s_idx != fixo_slot and my_ttis[s_idx] < best_alt_t:
                    best_alt_t = my_ttis[s_idx]
                    carrier_slot = s_idx
    brain.sticky_carrier = carrier_slot

    rotators = [s for s in (1, 2, 3, 4) if s != fixo_slot and s != carrier_slot]
    if len(rotators) == 2:
        r0, r1 = rotators[0], rotators[1]
        if my_players[r0].y <= my_players[r1].y:
            top_rot, bot_rot = r0, r1
        else:
            top_rot, bot_rot = r1, r0
    else:
        top_rot = rotators[0] if rotators else carrier_slot
        bot_rot = rotators[-1] if rotators else carrier_slot

    score_diff = state.my_score - state.opp_score
    if score_diff > 0 and state.tick > 7200:
        fixo_max_x = 32.0
    elif score_diff < 0 and state.tick > 7500:
        fixo_max_x = 88.0
    else:
        fixo_max_x = 48.0

    # --- 4. Execute Outfield Roles ---
    cp = my_players[carrier_slot]
    cp_attrs = attrs_list[carrier_slot]
    contested = min_opp_t <= my_ttis[carrier_slot] + 6

    if sdk.can_kick(cp.x, cp.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=cp.kick_cooldown):
        tier, curve = _evaluate_contact_kick(cp, cp_attrs, state, cfg, brain, opp_gk, my_slots_open)
        if tier >= 0:
            steer_bits = _pd_steer(cp.x, cp.y, cp.vx, cp.vy, bx, by, cp_attrs.cruise_accel, arrive_tau=1.8)
            inputs[carrier_slot] = sdk.make_input(steer_bits | sdk.INPUT_KICK, tier)
            curves[carrier_slot] = curve
        else:
            ap_x, ap_y, want_sprint, tau = _compute_approach_point(
                cp, cp_attrs, bx, by, bvx, bvy, state, cfg, opp_gk, my_slots_open, contested
            )
            use_sprint = want_sprint and contested and cp.stamina_ratio > 0.64
            inputs[carrier_slot] = _pd_steer(
                cp.x, cp.y, cp.vx, cp.vy, ap_x, ap_y, cp_attrs.cruise_accel,
                arrive_tau=tau, sprint=use_sprint, sprint_mult=cp_attrs.sprint_mult,
            )
    else:
        int_x, int_y = my_int_pts[carrier_slot]
        if we_have_edge or my_ttis[carrier_slot] <= min_opp_t + 12:
            ap_x, ap_y, want_sprint, tau = _compute_approach_point(
                cp, cp_attrs, int_x, int_y, bvx, bvy, state, cfg, opp_gk, my_slots_open, contested
            )
            gp_active = brain.gegenpress_ticks > 0 and bx > -60.0 and contested
            sprint_floor = 0.58 if (contested or gp_active) else 0.74
            use_sprint = want_sprint and (contested or bx > 340.0) and cp.stamina_ratio > sprint_floor
            inputs[carrier_slot] = _pd_steer(
                cp.x, cp.y, cp.vx, cp.vy, ap_x, ap_y, cp_attrs.cruise_accel,
                arrive_tau=tau, sprint=use_sprint, sprint_mult=cp_attrs.sprint_mult,
            )
        else:
            if cp.x <= int_x + 15.0:
                press_x = int_x - 8.0
                press_y = int_y
                use_sprint = cp.stamina_ratio > 0.62 and (bx < -120.0 or brain.gegenpress_ticks > 60)
                inputs[carrier_slot] = _pd_steer(
                    cp.x, cp.y, cp.vx, cp.vy, press_x, press_y, cp_attrs.cruise_accel,
                    arrive_tau=2.2, sprint=use_sprint, sprint_mult=cp_attrs.sprint_mult,
                )
            else:
                rec_x = max(-pw + 110.0, int_x - 55.0)
                rec_y = int_y * 0.85
                use_sprint = bx < -40.0 and cp.stamina_ratio > 0.54
                inputs[carrier_slot] = _pd_steer(
                    cp.x, cp.y, cp.vx, cp.vy, rec_x, rec_y, cp_attrs.cruise_accel,
                    arrive_tau=2.5, sprint=use_sprint, sprint_mult=cp_attrs.sprint_mult,
                )

    # 4b. Fixo Rest-Defense Anchor
    if fixo_slot != carrier_slot:
        fp = my_players[fixo_slot]
        fa = attrs_list[fixo_slot]
        tier_set = False
        if sdk.can_kick(fp.x, fp.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=fp.kick_cooldown):
            tier, curve = _evaluate_contact_kick(fp, fa, state, cfg, brain, opp_gk, my_slots_open)
            if tier >= 0:
                steer_bits = _pd_steer(fp.x, fp.y, fp.vx, fp.vy, bx, by, fa.cruise_accel, arrive_tau=1.8)
                inputs[fixo_slot] = sdk.make_input(steer_bits | sdk.INPUT_KICK, tier)
                curves[fixo_slot] = curve
                tier_set = True

        if not tier_set:
            if bx < -420.0 and abs(by) > 125.0:
                fx = max(-pw + 100.0, min(-pw + 195.0, bx + 48.0))
                fy = max(-96.0, min(96.0, by * 0.44))
            elif not deep_defense and not box_lock:
                fx = max(-pw + 135.0, min(fixo_max_x, bx - 205.0))
                fy = max(-145.0, min(145.0, by * 0.44))
            else:
                fx = max(-pw + 92.0, min(fixo_max_x - 20.0, bx - 115.0))
                fy = max(-110.0, min(110.0, by * 0.46))

            dist_f = math.hypot(fx - fp.x, fy - fp.y)
            if dist_f <= 12.0 and bx > -120.0:
                inputs[fixo_slot] = sdk.INPUT_NONE
            else:
                urgent_f = (box_lock and fp.x > bx + 15.0 and fp.stamina_ratio > 0.36)
                inputs[fixo_slot] = sdk.steer_to_point(
                    fp.x, fp.y, fp.vx, fp.vy, fx, fy, arrive_radius=6.0, brake_lead=0.72, sprint=urgent_f and dist_f > 42.0
                )

    # 4c. Two Fluid 4-0 Rotators
    for is_top, r_slot in ((True, top_rot), (False, bot_rot)):
        if r_slot == carrier_slot or r_slot == fixo_slot:
            continue
        rp = my_players[r_slot]
        ra = attrs_list[r_slot]
        side_y = -1.0 if is_top else 1.0

        if sdk.can_kick(rp.x, rp.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=rp.kick_cooldown):
            tier, curve = _evaluate_contact_kick(rp, ra, state, cfg, brain, opp_gk, my_slots_open)
            if tier >= 0:
                steer_bits = _pd_steer(rp.x, rp.y, rp.vx, rp.vy, bx, by, ra.cruise_accel, arrive_tau=1.8)
                inputs[r_slot] = sdk.make_input(steer_bits | sdk.INPUT_KICK, tier)
                curves[r_slot] = curve
                continue

        if r_slot == brain.pass_target_slot and brain.pass_cut_ticks > 0:
            ix, iy = my_int_pts[r_slot]
            ap_x, ap_y, want_s, tau = _compute_approach_point(
                rp, ra, ix, iy, bvx, bvy, state, cfg, opp_gk, my_slots_open, True
            )
            inputs[r_slot] = _pd_steer(
                rp.x, rp.y, rp.vx, rp.vy, ap_x, ap_y, ra.cruise_accel,
                arrive_tau=tau, sprint=want_s and rp.stamina_ratio > 0.64, sprint_mult=ra.sprint_mult,
            )
            continue

        ball_on_my_side = (by < 0.0) if is_top else (by >= 0.0)

        if not box_lock:
            if ball_on_my_side:
                if bx > 240.0:
                    rx = max(230.0, min(515.0, bx - 65.0))
                    ry = side_y * (38.0 if abs(by) > 125.0 else 108.0)
                else:
                    rx = max(-60.0, min(460.0, bx + 95.0))
                    ry = side_y * max(95.0, min(145.0, abs(by) + 60.0))
            else:
                if bx > 160.0:
                    rx = max(320.0, min(pw - 115.0, bx + 145.0))
                    ry = side_y * 82.0
                else:
                    rx = max(-20.0, min(pw - 140.0, bx + 185.0))
                    ry = side_y * 115.0

            dist_r = math.hypot(rx - rp.x, ry - rp.y)
            if dist_r <= 13.0:
                inputs[r_slot] = sdk.INPUT_NONE
            else:
                breakaway = (bx > 180.0 and rx > rp.x + 110.0 and rp.stamina_ratio > 0.72)
                inputs[r_slot] = sdk.steer_to_point(
                    rp.x, rp.y, rp.vx, rp.vy, rx, ry, arrive_radius=6.0, brake_lead=0.70, sprint=breakaway
                )
        else:
            if not ball_on_my_side:
                if bx < -420.0:
                    # Far-post / penalty-spot anchor sealing back-door cutbacks
                    rx = max(-pw + 88.0, min(-430.0, bx + 80.0))
                    ry = side_y * 56.0
                else:
                    rx = max(-420.0, bx + 120.0) if bx < -260.0 else max(-220.0, bx + 180.0)
                    ry = side_y * 82.0
            elif brain.gegenpress_ticks > 40 and bx > -260.0:
                rx = max(-380.0, bx - 70.0)
                ry = side_y * 85.0
            elif bx < -440.0:
                # Ball-side outlet / second-ball screen ready for wall clear
                rx = max(-380.0, min(-210.0, bx + 260.0))
                ry = side_y * 135.0
            else:
                rx = max(-pw + 220.0, bx - 60.0)
                ry = max(-185.0, min(185.0, by * 0.45 + side_y * 105.0))

            dist_r = math.hypot(rx - rp.x, ry - rp.y)
            if dist_r <= 12.0 and bx > -200.0:
                inputs[r_slot] = sdk.INPUT_NONE
            else:
                urgent_r = (bx < -150.0 and rp.x > bx + 120.0 and rp.stamina_ratio > 0.56 and dist_r > 70.0)
                inputs[r_slot] = sdk.steer_to_point(
                    rp.x, rp.y, rp.vx, rp.vy, rx, ry, arrive_radius=6.0, brake_lead=0.70, sprint=urgent_r
                )

    return inputs, curves


def reset_fn(match_ids: list[int], cfg: sdk.InitConfig) -> None:
    """Clean up per-match state and run GC between batches."""
    for mid in match_ids:
        _BRAINS.pop(mid, None)
    gc.collect()


if __name__ == "__main__":
    sdk.run_bot(TEAM_NAME, ROSTER, step_fn, reset_fn=reset_fn)
