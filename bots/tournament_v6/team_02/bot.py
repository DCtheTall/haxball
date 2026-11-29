#!/usr/bin/env python3
"""
AtleticoVertigo (team_02, tournament_v6) — Pure Heuristic 5v5 HaxBall Bot
(`huge`, `--stamina --variable-kick --curve-shots --player-stats --timeout-ms 16 --jitter 15`).

Tactical & 6-Stat Zero-Sum Identity:
  Proactive Magnus-Curve Counter-Attacking System + Wall-English Artillery + Stamina Tank.
  Pure Python 3 stdlib only. 100% symmetric for Red (team=0) and Blue (team=1),
  including exact sign inversion of `ballOmega` and `curves` under X-mirroring.
  Engineered for 0 IPC faults at --timeout-ms 16 --batch-size 10.
"""

from __future__ import annotations

import gc
import json
import math
import sys

# Action bitmask constants (1-byte PlayerInput)
NONE = 0
UP = 1 << 0          # 1
DOWN = 1 << 1        # 2
LEFT = 1 << 2        # 4
RIGHT = 1 << 3       # 8
KICK = 1 << 4        # 16
SPRINT = 1 << 5      # 32

# 2-bit Kick Power Tiers (bits 6..7, OR with KICK)
KICK_STD = 0         # 1.00x impulse, 0.12 stam
KICK_SOFT = 1 << 6   # 64:  0.40x impulse, 0.04 stam
KICK_MED = 2 << 6    # 128: 0.70x impulse, 0.08 stam
KICK_PWR = 3 << 6    # 192: 1.30x impulse, 0.22 stam

# Base physics constants (`huge` stadium: 1500x640, 210 goal mouth)
BASE_PLAYER_ACCEL = 0.100
PLAYER_DAMPING = 0.96
INV_PLAYER_DAMPING = 1.0 / PLAYER_DAMPING
INV_ONE_MINUS_DAMP = 1.0 / (1.0 - PLAYER_DAMPING)  # 25.0
GOALPOST_RADIUS = 8.0
BASE_MAX_SPEED = BASE_PLAYER_ACCEL * INV_ONE_MINUS_DAMP  # 2.5

# Curve / Magnus physics constants (matching crates/haxball-core)
MAGNUS_COEF = 0.015
SPIN_DAMPING = 0.985
WALL_SPIN_RETENTION = 0.50
WALL_ENGLISH_COEF = 0.08
KICK_SPIN_CARRYOVER = 0.25
BASE_CURVE_STAM_COST = 0.10

MULT_SOFT = 0.40
MULT_MED = 0.70
MULT_STD = 1.00
MULT_PWR = 1.30

INV_SQRT2 = 0.7071067811865475
TAN_67_5 = 2.414213562373095

# Bespoke 5-player 6-stat zero-sum roster (each slot sums to exactly 0.0)
# Validated via Pre-Season Roster Ladder (0.195/7.20 Cannon GK + 4.550 Outfield Stamina Tank)
ROSTER_WEIGHTS = [
    # Slot 0: 0.195-cap Dive + 7.20 CANNON GK (exploits finesse=-1.00)
    {"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -1.00, "regen": -0.84, "finesse": -1.00},
    # Slot 1: 1.25-Stamina 7.20-Kick Cannon-Fixo (exploits finesse=-1.00)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 1.00, "regen": -1.00, "finesse": -1.00},
    # Slot 2: 1.10-Stamina Vertigo Midfield Engine (0.53 spin)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
    # Slot 3: 1.10-Stamina Vertigo Wing Finisher (Top)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
    # Slot 4: 1.10-Stamina Vertigo Wing Finisher (Bot)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
]

# Precomputed base player kinematics tables for t = 0..66 ticks (at accel = 0.100)
MAX_PRED_TICKS = 66
TRAJ_TICKS = 64
DRIFT_FACTOR = [0.0] * (MAX_PRED_TICKS + 1)
REACH_RADIUS = [0.0] * (MAX_PRED_TICKS + 1)
_d = 1.0
for _t in range(1, MAX_PRED_TICKS + 1):
    _d *= PLAYER_DAMPING
    DRIFT_FACTOR[_t] = (1.0 - _d) * INV_ONE_MINUS_DAMP * PLAYER_DAMPING
    REACH_RADIUS[_t] = BASE_MAX_SPEED * (_t - (1.0 - _d) * INV_ONE_MINUS_DAMP)

# Precomputed mirror lookup table for all 256 1-byte PlayerInput values
MIRROR_LUT = [0] * 256
for _b in range(256):
    _out = _b & ~(LEFT | RIGHT)
    if _b & LEFT:
        _out |= RIGHT
    if _b & RIGHT:
        _out |= LEFT
    MIRROR_LUT[_b] = _out

_sqrt = math.sqrt
_hypot = math.hypot
_log = math.log
_INV_LOG_099 = 1.0 / math.log(0.99)


def steer_to_point(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    cruise_accel: float,
    sprint_mult: float,
    stam_ratio: float,
    stam_abs: float,
    use_sprint: bool = False,
    idle_deadband: float = 1.3,
    arrive_tau: float = 8.0,
    _sqrt=_sqrt,
) -> int:
    """O(1) exact attribute-aware 8-way PD steering with idle-recovery deadband."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    v2 = pvx * pvx + pvy * pvy

    if d2 <= idle_deadband * idle_deadband:
        if idle_deadband >= 7.0 or v2 < 0.03:
            return NONE

    can_sprint = use_sprint and (stam_abs > 0.06) and (stam_ratio > 0.12) and (d2 > 49.0)
    eff_accel = cruise_accel * (0.65 + 0.35 * stam_ratio)
    if can_sprint:
        eff_accel *= sprint_mult
    max_speed = eff_accel * 24.8  # (eff_accel / 0.04) * 0.992

    dist = _sqrt(d2)
    speed = dist / arrive_tau
    if speed > max_speed:
        speed = max_speed
    if dist > 1e-6:
        inv_d = speed / dist
        vdx = dx * inv_d
        vdy = dy * inv_d
    else:
        vdx = 0.0
        vdy = 0.0

    # Target acceleration in pre-damping velocity space:
    tax = vdx * INV_PLAYER_DAMPING - pvx
    tay = vdy * INV_PLAYER_DAMPING - pvy
    atx = tax if tax >= 0.0 else -tax
    aty = tay if tay >= 0.0 else -tay

    half_acc = 0.5 * eff_accel
    if atx >= aty * TAN_67_5:
        if atx < half_acc:
            return NONE
        bits = RIGHT if tax > 0.0 else LEFT
    elif aty >= atx * TAN_67_5:
        if aty < half_acc:
            return NONE
        bits = DOWN if tay > 0.0 else UP
    else:
        if (atx + aty) * INV_SQRT2 < half_acc:
            return NONE
        bits = (RIGHT if tax > 0.0 else LEFT) | (DOWN if tay > 0.0 else UP)

    return (bits | SPRINT) if can_sprint else bits


def compute_mate_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    cruise_accel: float,
    sprint_mult: float,
    stam_ratio: float,
    traj_x: list[float],
    traj_y: list[float],
    traj_vx: list[float],
    traj_vy: list[float],
    reach_bonus: float,
    _df=DRIFT_FACTOR,
    _rr=REACH_RADIUS,
    _hypot=_hypot,
) -> tuple[int, float, float, float, float]:
    """Fast step-4 + 1-tick refined attribute-aware TTI using flat trajectory buffers."""
    b0x = traj_x[0]
    b0y = traj_y[0]
    dx0 = b0x - px
    dy0 = b0y - py
    if dx0 * dx0 + dy0 * dy0 <= reach_bonus * reach_bonus:
        return 0, b0x, b0y, traj_vx[0], traj_vy[0]

    base_mult = (cruise_accel * 10.0) * (0.65 + 0.35 * stam_ratio)
    rmult = base_mult * (1.0 + (sprint_mult - 1.0) * 0.28) if stam_ratio > 0.72 else base_mult

    for t in range(4, TRAJ_TICKS + 1, 4):
        df = _df[t]
        r = _rr[t] * rmult + reach_bonus
        ex = traj_x[t] - (px + pvx * df)
        if ex > r or ex < -r:
            continue
        ey = traj_y[t] - (py + pvy * df)
        if ey > r or ey < -r:
            continue
        if ex * ex + ey * ey <= r * r:
            for tr in range(t - 3, t):
                dfr = _df[tr]
                erx = traj_x[tr] - (px + pvx * dfr)
                ery = traj_y[tr] - (py + pvy * dfr)
                rr = _rr[tr] * rmult + reach_bonus
                if erx * erx + ery * ery <= rr * rr:
                    return tr, traj_x[tr], traj_y[tr], traj_vx[tr], traj_vy[tr]
            return t, traj_x[t], traj_y[t], traj_vx[t], traj_vy[t]

    lx = traj_x[TRAJ_TICKS]
    ly = traj_y[TRAJ_TICKS]
    dist = _hypot(lx - px, ly - py)
    denom = 2.25 * rmult
    est = int(dist / (denom if denom > 1.4 else 1.4)) + 4
    return (TRAJ_TICKS if TRAJ_TICKS > est else est), lx, ly, traj_vx[TRAJ_TICKS], traj_vy[TRAJ_TICKS]


def compute_opp_min_tti(
    opps: list[tuple[float, float, float, float, float, float]],
    traj_x: list[float],
    traj_y: list[float],
    reach_bonus: float,
    _df=DRIFT_FACTOR,
    _rr=REACH_RADIUS,
    _hypot=_hypot,
) -> int:
    """Fast early-exit minimum opponent TTI across all 5 opponents."""
    best_t = 99
    rb2 = reach_bonus * reach_bonus
    b0x = traj_x[0]
    b0y = traj_y[0]

    for ox, oy, ovx, ovy, oratio, spd_scale in opps:
        dx0 = b0x - ox
        dy0 = b0y - oy
        if dx0 * dx0 + dy0 * dy0 <= rb2:
            return 0
        rmult = spd_scale * (0.65 + 0.35 * oratio) * (1.098 if oratio > 0.72 else 1.0)
        limit = best_t if best_t <= TRAJ_TICKS else TRAJ_TICKS
        found = False
        for t in range(4, limit + 1, 4):
            df = _df[t]
            r = _rr[t] * rmult + reach_bonus
            ex = traj_x[t] - (ox + ovx * df)
            if ex > r or ex < -r:
                continue
            ey = traj_y[t] - (oy + ovy * df)
            if ey > r or ey < -r:
                continue
            if ex * ex + ey * ey <= r * r:
                found = True
                for tr in range(t - 3, t):
                    if tr >= best_t:
                        break
                    dfr = _df[tr]
                    erx = traj_x[tr] - (ox + ovx * dfr)
                    ery = traj_y[tr] - (oy + ovy * dfr)
                    rr = _rr[tr] * rmult + reach_bonus
                    if erx * erx + ery * ery <= rr * rr:
                        best_t = tr
                        break
                else:
                    if t < best_t:
                        best_t = t
                break
        if not found and best_t > TRAJ_TICKS:
            dist = _hypot(traj_x[TRAJ_TICKS] - ox, traj_y[TRAJ_TICKS] - oy)
            denom = 2.25 * rmult
            est = int(dist / (denom if denom > 1.4 else 1.4)) + 4
            if est < TRAJ_TICKS:
                est = TRAJ_TICKS
            if est < best_t:
                best_t = est
    return best_t


def ray_crosses_x_curved(
    x0: float,
    y0: float,
    vx: float,
    vy: float,
    omega: float,
    target_x: float,
    pitch_hh: float,
    br: float = 10.0,
    max_ticks: int = 72,
    _hypot=_hypot,
) -> tuple[bool, float, int, float, float]:
    """
    Simulate 2D Magnus-curved damped ball (with sideline bounce + spin english)
    matching crates/haxball-core Stages 3-5 exactly.
    Returns (hits, y_cross, ticks, mid_x, mid_y).
    """
    going_right = target_x > x0
    if (going_right and vx <= 0.1) or ((not going_right) and vx >= -0.1):
        return False, y0, max_ticks, x0, y0
    x, y, cvx, cvy, om = x0, y0, vx, vy, omega
    max_y = pitch_hh - br
    neg_max_y = -max_y
    mid_x, mid_y = x0, y0
    half_x = 0.5 * (x0 + target_x)
    mid_captured = False

    if om == 0.0:
        # O(1) closed-form fast path when uncurved ray does not hit top/bottom walls!
        dx_tot = target_x - x0
        y_lin = y0 + (vy / vx) * dx_tot
        if neg_max_y <= y_lin <= max_y:
            ratio = 0.01 * dx_tot / vx
            if ratio >= 0.999:
                return False, y_lin, max_ticks, 0.5 * (x0 + target_x), 0.5 * (y0 + y_lin)
            t_est = int(_log(1.0 - ratio) * _INV_LOG_099) + 1
            if t_est <= max_ticks:
                return True, y_lin, (t_est if t_est > 1 else 1), 0.5 * (x0 + target_x), 0.5 * (y0 + y_lin)
            return False, y_lin, max_ticks, 0.5 * (x0 + target_x), 0.5 * (y0 + y_lin)
        for t in range(1, max_ticks + 1):
            x += cvx
            y += cvy
            if y > max_y:
                y = max_y - (y - max_y) * 0.5
                if cvy > 0.0:
                    cvy = -cvy * 0.5
            elif y < neg_max_y:
                y = neg_max_y + (neg_max_y - y) * 0.5
                if cvy < 0.0:
                    cvy = -cvy * 0.5
            cvx *= 0.99
            cvy *= 0.99
            if (not mid_captured) and ((going_right and x >= half_x) or ((not going_right) and x <= half_x)):
                mid_x, mid_y = x, y
                mid_captured = True
            if (going_right and x >= target_x) or ((not going_right) and x <= target_x):
                return True, y, t, mid_x, mid_y
        return False, y, max_ticks, mid_x, mid_y

    for t in range(1, max_ticks + 1):
        # Stage 3: Magnus lateral acceleration + position integration
        m_om = MAGNUS_COEF * om
        nvx = cvx - m_om * cvy
        nvy = cvy + m_om * cvx
        cvx, cvy = nvx, nvy
        x += cvx
        y += cvy
        # Stage 4: Sideline collision + spin english
        if y > max_y:
            y = max_y - (y - max_y) * 0.5
            if cvy > 0.0:
                pre_spd = _hypot(cvx, cvy)
                cvy = -cvy * 0.5
                cvx += WALL_ENGLISH_COEF * om * pre_spd
                om *= WALL_SPIN_RETENTION
        elif y < neg_max_y:
            y = neg_max_y + (neg_max_y - y) * 0.5
            if cvy < 0.0:
                pre_spd = _hypot(cvx, cvy)
                cvy = -cvy * 0.5
                cvx -= WALL_ENGLISH_COEF * om * pre_spd
                om *= WALL_SPIN_RETENTION
        # Stage 5: Exponential velocity & spin damping
        cvx *= 0.99
        cvy *= 0.99
        om *= SPIN_DAMPING
        if (not mid_captured) and ((going_right and x >= half_x) or ((not going_right) and x <= half_x)):
            mid_x, mid_y = x, y
            mid_captured = True
        if (going_right and x >= target_x) or ((not going_right) and x <= target_x):
            return True, y, t, mid_x, mid_y
        if (going_right and cvx <= 0.05) or ((not going_right) and cvx >= -0.05):
            break
    return False, y, max_ticks, mid_x, mid_y


def is_kick_own_goal_risk(
    bx: float,
    by: float,
    vx_after: float,
    vy_after: float,
    omega_after: float,
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
) -> bool:
    """Return True if post-kick velocity (including spin) sends ball dangerously toward own goal."""
    if vx_after >= -0.15:
        return False
    hits, y_cross, _, _, _ = ray_crosses_x_curved(
        bx, by, vx_after, vy_after, omega_after, -pitch_hw + 12.0, pitch_hh, 10.0, 62
    )
    if hits and abs(y_cross) <= goal_hh + 42.0:
        return True
    if bx < -pitch_hw + 250.0 and vx_after < -1.0 and abs(by) < goal_hh + 85.0:
        return True
    return False


def lane_blocked_score(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opp_pred: list[tuple[float, float]],
    corridor_r: float = 24.0,
    _sqrt=_sqrt,
) -> float:
    """Fast inlined blockage score using pre-predicted opponent positions."""
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 1e-6:
        return 0.0
    inv_ab = 1.0 / ab_len_sq
    block = 0.0
    for pox, poy in opp_pred:
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_ab
        if 0.04 < t < 0.98:
            eff_r = corridor_r + t * 21.0
            dx = pox - (ax + abx * t)
            if dx >= eff_r or dx <= -eff_r:
                continue
            dy = poy - (ay + aby * t)
            if dy >= eff_r or dy <= -eff_r:
                continue
            d2 = dx * dx + dy * dy
            if d2 < eff_r * eff_r:
                block += 1.0 - _sqrt(d2) / eff_r
    return block


def curved_arc_blocked_score(
    ax: float,
    ay: float,
    mx: float,
    my: float,
    bx: float,
    by: float,
    opp_pred: list[tuple[float, float]],
    corridor_r: float = 21.0,
) -> float:
    """2-segment blockage approximation along a Magnus-curved shot arc (start->mid->goal)."""
    b1 = lane_blocked_score(ax, ay, mx, my, opp_pred, corridor_r)
    b2 = lane_blocked_score(mx, my, bx, by, opp_pred, corridor_r)
    return b1 + b2


def pass_bend_curve(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opp_pred: list[tuple[float, float]],
    pratio: float,
    max_spin: float,
    _sqrt=_sqrt,
) -> int:
    """Choose a subtle curve (-55..+55) to bend a pass away from a pinching defender."""
    if pratio < 0.58 or max_spin < 0.45:
        return 0
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 12100.0:  # < 110u
        return 0
    inv_ab = 1.0 / ab_len_sq
    ab_len = _sqrt(ab_len_sq)
    closest_d = 54.0
    pinch_side = 0.0
    for pox, poy in opp_pred:
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_ab
        if 0.14 < t < 0.86:
            cross = (abx * (poy - ay) - aby * (pox - ax)) / ab_len
            ac = cross if cross >= 0.0 else -cross
            if ac < closest_d:
                closest_d = ac
                pinch_side = cross
    if closest_d < 48.0:
        return -55 if pinch_side > 0.0 else 55
    return 0


def choose_trivela_shot(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    bomega: float,
    nx: float,
    ny: float,
    m_kick: float,
    fatigue_kick: float,
    pstam: float,
    max_spin: float,
    curve_cost_mult: float,
    use_pwr_shot: bool,
    opp_pred: list[tuple[float, float]],
    opp_gk: tuple[float, float, float, float, float, float],
    opp_gk_off_line: bool,
    box_poachers: int,
    opp_close: float,
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
    safe_goal_y: float,
    br: float,
) -> tuple[bool, int, int]:
    """
    Evaluate straight & Magnus-curved Trivela shots on contact (`can_kick == True`).
    Tests candidate curves (0, -100, +100, -55, +55) with exact linear-first stamina priority.
    Also checks STD + full curve if POWER would starve curve stamina and miss/get saved!
    Returns (should_shoot, kick_tier, curve_req_canon).
    """
    eff_curve_cost = BASE_CURVE_STAM_COST * curve_cost_mult
    inv_curve_cost = 1.0 / eff_curve_cost if eff_curve_cost > 1e-6 else 100.0
    carry_om = bomega * KICK_SPIN_CARRYOVER

    tiers = (
        ((MULT_PWR, KICK_PWR, 0.22), (MULT_STD, KICK_STD, 0.12))
        if use_pwr_shot
        else ((MULT_STD, KICK_STD, 0.12),)
    )

    best_score = -1e9
    best_tier = KICK_STD
    best_curve = 0
    found_valid = False

    # Precompute straight tangent y-crossing for deception bonus
    gk_y = opp_gk[1]
    gk_vy = opp_gk[3]
    gk_ratio = opp_gk[4]
    gk_spd = opp_gk[5]
    gk_acc = gk_spd * (0.65 + 0.35 * gk_ratio)

    for tier_idx, (k_mult, k_tier, k_cost) in enumerate(tiers):
        # Skip fallback STD check if POWER already found an unsaveable rocket!
        if tier_idx > 0 and best_score > 22.0:
            break
        s_str = m_kick * k_mult * fatigue_kick
        vx_s = bvx + s_str * nx
        vy_s = bvy + s_str * ny
        if vx_s <= 1.15:
            continue
        v_mag_s = _hypot(vx_s, vy_s)
        rem_stam = pstam - k_cost
        if rem_stam < 0.0:
            rem_stam = 0.0
        max_aff = rem_stam * inv_curve_cost
        if max_aff > 1.0:
            max_aff = 1.0

        # Straight-line tangent reference at pitch_hw (what a non-Magnus GK predicts)
        y_tan = by + (vy_s / vx_s) * (pitch_hw - bx)
        # O(1) early reject if way too wide even for maximum Magnus bend
        if y_tan > safe_goal_y + 165.0 or y_tan < -safe_goal_y - 165.0:
            continue

        # Sign-pruned curve candidates: skip wrong-way curves when straight tangent is wide
        if y_tan > safe_goal_y + 18.0:
            c_cands = (-60, -100)
        elif y_tan < -safe_goal_y - 18.0:
            c_cands = (60, 100)
        else:
            c_cands = (0, -60, 60, -100, 100)

        for c_idx, c_req in enumerate(c_cands):
            if c_idx >= 3 and best_score > 38.0:
                break
            if c_req != 0:
                if max_aff < 0.18:
                    continue
                req_mag = (c_req if c_req > 0 else -c_req) * 0.01
                actual_mag = req_mag if req_mag <= max_aff else max_aff
                delta_om = actual_mag * max_spin if c_req > 0 else -actual_mag * max_spin
                om_after = carry_om + delta_om
                if om_after > 1.0:
                    om_after = 1.0
                elif om_after < -1.0:
                    om_after = -1.0
                stam_pen = actual_mag * eff_curve_cost * 10.0
            else:
                om_after = carry_om
                stam_pen = 0.0

            hits_goal, y_goal, t_goal, mid_x, mid_y = ray_crosses_x_curved(
                bx, by, vx_s, vy_s, om_after, pitch_hw, pitch_hh, br, 66
            )
            if not hits_goal or abs(y_goal) > safe_goal_y:
                continue

            t_gk = t_goal if t_goal < 12 else 12
            pred_gk_y = gk_y + gk_vy * DRIFT_FACTOR[t_gk]
            if pred_gk_y < -safe_goal_y:
                pred_gk_y = -safe_goal_y
            elif pred_gk_y > safe_goal_y:
                pred_gk_y = safe_goal_y

            t_clamp = t_goal if t_goal < MAX_PRED_TICKS else MAX_PRED_TICKS
            gk_reach_t = REACH_RADIUS[t_clamp] * 0.78 * gk_acc + 18.0
            gk_sep = abs(y_goal - pred_gk_y)
            margin = gk_sep - gk_reach_t

            # Check blockage along curved arc (or straight line if c_req==0)
            if c_req == 0 and abs(om_after) < 0.08:
                blk = lane_blocked_score(bx, by, pitch_hw, y_goal, opp_pred, 21.0)
                # Fast early-exit if straight rocket is already wide open and unsaveable!
                if margin > 14.0 and blk < 0.15 and v_mag_s >= 6.0:
                    return True, k_tier, 0
            else:
                blk = curved_arc_blocked_score(bx, by, mid_x, mid_y, pitch_hw, y_goal, opp_pred, 20.0)

            # Never waste POWER+CURVE stamina firing straight into a defender or from midfield!
            if c_req != 0:
                if (bx < 180.0 and not opp_gk_off_line) or blk > 0.42:
                    continue
            else:
                if (bx < 340.0 and not opp_gk_off_line) and blk > 0.52:
                    continue

            unsaveable = margin > 2.0
            sweeper_exposed = opp_gk_off_line and blk < 0.28
            momentum_rocket = (v_mag_s >= 6.45) and (bx > 260.0) and (gk_sep > 32.0) and (blk < 0.42)
            rebound_gen = (bx > 340.0) and (box_poachers >= 1) and (gk_sep > 24.0) and (blk < 0.45)
            gk_chest = (bx < 425.0) and (gk_sep < 40.0) and (opp_close > 65.0)

            if c_req != 0:
                # Curved shots must genuinely beat the GK or punish an open angle
                if not (unsaveable or sweeper_exposed or (bx > 240.0 and gk_sep > 30.0)):
                    continue
            else:
                if not (unsaveable or sweeper_exposed or momentum_rocket or rebound_gen or (not gk_chest)):
                    continue

            # Score this shot candidate: favor unsaveable margin, low block, corner placement, speed, and GK deception
            bend_deception = 0.0
            if c_req != 0:
                # Deception: tangent fooled GK toward one spot while ball bends away from GK!
                tan_sep = abs(y_tan - pred_gk_y)
                bend_shift = abs(y_goal - y_tan)
                if bend_shift > 12.0 and gk_sep > tan_sep:
                    bend_deception = min(bend_shift, 90.0) * 0.30
                elif bend_shift > 18.0:
                    bend_deception = min(bend_shift, 65.0) * 0.12

            sc = (
                margin * 1.15
                + gk_sep * 0.22
                + (18.0 if unsaveable else 0.0)
                + (v_mag_s * 1.8)
                + abs(y_goal) * 0.08
                + bend_deception
                - blk * 34.0
                - stam_pen
                - (tier_idx * 4.5)
            )
            if sc > best_score:
                best_score = sc
                best_tier = k_tier
                best_curve = c_req
                found_valid = True

    if found_valid:
        return True, best_tier, best_curve
    return False, KICK_STD, 0


def velocity_compensated_kick_dir(
    aim_nx: float,
    aim_ny: float,
    bvx: float,
    bvy: float,
    kick_str: float,
) -> tuple[float, float]:
    """Compute unit kick normal u so (bvel + kick_str * u) aligns with (aim_nx, aim_ny)."""
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny

    denom = kick_str if kick_str > 1.5 else 1.5
    u_perp_x = -v_perp_x / denom
    u_perp_y = -v_perp_y / denom
    u_perp_mag = _hypot(u_perp_x, u_perp_y)
    if u_perp_mag > 0.72:
        scale = 0.72 / u_perp_mag
        u_perp_x *= scale
        u_perp_y *= scale
        u_perp_mag = 0.72

    rem = 1.0 - u_perp_mag * u_perp_mag
    u_par = _sqrt(rem if rem > 0.01 else 0.01)
    ux = u_par * aim_nx + u_perp_x
    uy = u_par * aim_ny + u_perp_y
    ul = _hypot(ux, uy)
    if ul < 1e-6:
        return aim_nx, aim_ny
    return ux / ul, uy / ul


def gk_angle_bisector_pos(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    bomega: float,
    pitch_hw: float,
    goal_hh: float,
    protect_lead: bool = False,
) -> tuple[float, float]:
    """Futsal Portero angle-bisector position with Magnus spin lead bias."""
    d1x = -pitch_hw - bx
    d1y = (-goal_hh + 10.0) - by
    d2x = d1x
    d2y = (goal_hh - 10.0) - by
    l1 = _hypot(d1x, d1y)
    if l1 < 1.0:
        l1 = 1.0
    l2 = _hypot(d2x, d2y)
    if l2 < 1.0:
        l2 = 1.0
    bis_x = d1x / l1 + d2x / l2
    bis_y = d1y / l1 + d2y / l2
    bl = _hypot(bis_x, bis_y)
    if bl < 1e-4:
        bl = 1e-4
    bis_x /= bl
    bis_y /= bl

    ball_dist = _hypot(bx + pitch_hw, by)
    deep_cap = 44.0 if protect_lead else 50.0
    mid_cap = 58.0 if protect_lead else 68.0
    if bx < -260.0:
        depth = 21.0 + (ball_dist - 110.0) * 0.074
        if depth < 18.0:
            depth = 18.0
        elif depth > deep_cap:
            depth = deep_cap
    else:
        depth = 29.0 + (ball_dist - 240.0) * 0.054
        if depth < 24.0:
            depth = 24.0
        elif depth > mid_cap:
            depth = mid_cap

    if bvx < -1.75:
        depth = depth - 10.0 if depth > 28.0 else 18.0

    target_x = -pitch_hw + depth
    if bis_x < -1e-3 and bx > target_x:
        target_y = by + bis_y * ((target_x - bx) / bis_x)
    else:
        target_y = by * (depth / (ball_dist if ball_dist > 40.0 else 40.0))

    # Include subtle Magnus bend lead when ball is moving toward our goal with spin
    magnus_y_lead = (bomega * bvx * 6.5) if (bvx < -0.5 and bomega != 0.0) else 0.0
    target_y += bvy * 4.8 + magnus_y_lead
    lim_y = goal_hh - 15.5
    if target_y < -lim_y:
        target_y = -lim_y
    elif target_y > lim_y:
        target_y = lim_y
    return target_x, target_y


def best_goal_shot(
    ix: float,
    iy: float,
    ivx: float,
    max_kick: float,
    shooter_ratio: float,
    shooter_stam: float,
    shooter_spin: float,
    opp_pred: list[tuple[float, float]],
    opp_gk: tuple[float, float, float, float, float, float],
    pitch_hw: float,
    pitch_hh: float,
    safe_goal_y: float,
) -> tuple[float, float, float]:
    """Scan 5 straight goal-mouth targets + proactive banana-approach offsets around blockers/GK."""
    c_far = safe_goal_y - 5.5
    c_mid = safe_goal_y * 0.58
    cands = (-c_far, -c_mid, 0.0, c_mid, c_far)

    gk_y = opp_gk[1]
    gk_vy = opp_gk[3]
    gk_ratio = opp_gk[4]
    gk_spd_scale = opp_gk[5]
    dist_to_goal = pitch_hw - ix
    if dist_to_goal < 35.0:
        dist_to_goal = 35.0

    pwr_str = max_kick * (MULT_PWR if shooter_stam >= 0.24 else MULT_STD) * (0.70 + 0.30 * shooter_ratio)
    est_speed = pwr_str + (ivx * 0.85 if ivx > 0.0 else 0.0)
    if est_speed < 4.8:
        est_speed = 4.8
    elif est_speed > 12.5:
        est_speed = 12.5
    t_flight = int(dist_to_goal / est_speed)
    if t_flight < 2:
        t_flight = 2
    elif t_flight > 56:
        t_flight = 56

    pred_gk_y = gk_y + gk_vy * DRIFT_FACTOR[t_flight if t_flight < 14 else 14]
    if pred_gk_y < -safe_goal_y:
        pred_gk_y = -safe_goal_y
    elif pred_gk_y > safe_goal_y:
        pred_gk_y = safe_goal_y
    gk_accel_factor = gk_spd_scale * (0.65 + 0.35 * gk_ratio) * (1.10 if gk_ratio > 0.50 else 1.0)
    gk_reach = REACH_RADIUS[t_flight] * 0.78 * gk_accel_factor + 19.0

    best_y = 0.0
    best_cost = 1e9
    best_blk = 1e9
    best_margin = -999.0
    inv_sgy = 0.15 / (safe_goal_y if safe_goal_y > 1.0 else 1.0)

    for cy in cands:
        blk = lane_blocked_score(ix, iy, pitch_hw, cy, opp_pred, 22.0)
        gk_dist = abs(cy - pred_gk_y)
        margin = gk_dist - gk_reach
        against_grain = -0.16 if (gk_vy * (cy - gk_y) < -15.0) else 0.0
        gk_pen = ((74.0 - gk_dist) * (1.05 / 74.0)) if gk_dist < 74.0 else 0.0
        unsaveable_bonus = -0.65 if margin > 5.0 else 0.0
        corner_bonus = -abs(cy) * inv_sgy
        cost = blk + gk_pen + corner_bonus + against_grain + unsaveable_bonus
        if cost < best_cost:
            best_cost = cost
            best_y = cy
            best_blk = blk
            best_margin = margin

    # Proactive Banana-Approach Aiming: if straight lanes are contested/saved, aim outside post
    # for an In-Swinger around blockers or inside post for an Out-Swinger bending away from GK!
    if shooter_spin >= 0.48 and shooter_stam >= 0.30 and 190.0 < ix < 580.0 and (best_blk > 0.25 or best_margin < 8.0):
        bend_off = dist_to_goal * 0.125 * shooter_spin
        if bend_off < 22.0:
            bend_off = 22.0
        elif bend_off > 74.0:
            bend_off = 74.0
        mid_x = 0.5 * (ix + pitch_hw)
        y_lim = pitch_hh - 36.0
        for corner_sign in (-1.0, 1.0):
            target_y = corner_sign * c_far
            # 1) In-Swinger: aim outside post and whip inward around blockers
            aim_out_y = target_y + corner_sign * bend_off
            if aim_out_y < -y_lim:
                aim_out_y = -y_lim
            elif aim_out_y > y_lim:
                aim_out_y = y_lim
            mid_y = 0.5 * (iy + aim_out_y)
            blk_arc = lane_blocked_score(ix, iy, mid_x, mid_y, opp_pred, 18.0) + lane_blocked_score(
                mid_x, mid_y, pitch_hw, target_y, opp_pred, 19.0
            )
            if blk_arc < 0.44:
                gk_dist = abs(target_y - pred_gk_y) + 22.0 * shooter_spin
                margin = gk_dist - gk_reach
                gk_pen = ((74.0 - gk_dist) * (1.05 / 74.0)) if gk_dist < 74.0 else 0.0
                unsaveable_bonus = -0.65 if margin > 5.0 else 0.0
                cost = blk_arc + gk_pen - abs(target_y) * inv_sgy + unsaveable_bonus - 0.12
                if cost < best_cost:
                    best_cost = cost
                    best_y = aim_out_y
                    best_blk = blk_arc
                    best_margin = margin

            # 2) Out-Swinger: aim inside open corner and whip away from GK
            if (target_y - pred_gk_y) * corner_sign > 24.0:
                aim_in_y = target_y - corner_sign * (bend_off * 0.52)
                blk_out = lane_blocked_score(ix, iy, pitch_hw, aim_in_y, opp_pred, 19.0)
                if blk_out < 0.36:
                    gk_dist = abs(target_y - pred_gk_y) + 26.0 * shooter_spin
                    margin = gk_dist - gk_reach
                    gk_pen = ((74.0 - gk_dist) * (1.05 / 74.0)) if gk_dist < 74.0 else 0.0
                    unsaveable_bonus = -0.65 if margin > 5.0 else 0.0
                    cost = blk_out + gk_pen - abs(target_y) * inv_sgy + unsaveable_bonus - 0.14
                    if cost < best_cost:
                        best_cost = cost
                        best_y = aim_in_y
                        best_blk = blk_out
                        best_margin = margin

    return best_y, best_blk, best_margin


def find_bank_pass_point(
    bx: float,
    by: float,
    tx: float,
    ty: float,
    opp_pred: list[tuple[float, float]],
    pitch_hh: float,
    br: float,
    max_blk: float = 0.46,
) -> tuple[float, float, float] | None:
    """1-bounce indoor wall bank pass off top/bottom wall accounting for e=0.5."""
    max_y = pitch_hh - br
    best = None
    best_blk = max_blk

    for wall_y in (-max_y, max_y):
        d1 = abs(wall_y - by)
        d2 = abs(wall_y - ty)
        if d1 < 22.0 or d2 < 22.0 or (d1 + d2) > 450.0:
            continue
        frac = d1 / (d1 + 2.0 * d2)
        wx = bx + (tx - bx) * frac
        blk1 = lane_blocked_score(bx, by, wx, wall_y, opp_pred, 21.0)
        if blk1 >= best_blk:
            continue
        blk2 = lane_blocked_score(wx, wall_y, tx, ty, opp_pred, 21.0)
        tot = blk1 + blk2
        if tot < best_blk:
            best_blk = tot
            best = (wx, wall_y, tot)
    return best


def find_bank_shot_point(
    bx: float,
    by: float,
    opp_pred: list[tuple[float, float]],
    opp_gk: tuple[float, float, float, float, float, float],
    pitch_hw: float,
    pitch_hh: float,
    safe_goal_y: float,
    br: float,
) -> tuple[float, float] | None:
    """1-bounce indoor sidewall bank shot into the far corner to crack a low block."""
    if bx < 310.0 or bx > pitch_hw - 75.0:
        return None
    max_y = pitch_hh - br
    best_pt = None
    best_score = 0.36
    gk_y = opp_gk[1]
    for wall_y in (-max_y, max_y):
        d1 = abs(wall_y - by)
        if d1 < 24.0 or d1 > 220.0:
            continue
        for target_y in (-safe_goal_y + 10.0, safe_goal_y - 10.0):
            if abs(target_y - gk_y) < 42.0:
                continue
            d2 = abs(wall_y - target_y)
            frac = d1 / (d1 + 2.18 * d2)
            wx = bx + (pitch_hw - bx) * frac
            if wx < bx + 35.0 or wx > pitch_hw - 20.0:
                continue
            blk1 = lane_blocked_score(bx, by, wx, wall_y, opp_pred, 20.0)
            if blk1 >= best_score:
                continue
            blk2 = lane_blocked_score(wx, wall_y, pitch_hw, target_y, opp_pred, 20.0)
            tot = blk1 + blk2
            if tot < best_score:
                best_score = tot
                best_pt = (wx, wall_y)
    return best_pt


class MatchMemory:
    __slots__ = (
        "primary_slot",
        "fixo_slot",
        "last_tick",
        "kickoff_side",
        "last_kickoff_tick",
        "rebound_until_tick",
        "transition_until_tick",
        "prev_ctrl",
        "opp_max_stam",
        "opp_max_spd",
    )

    def __init__(self, team_size: int = 5) -> None:
        self.primary_slot: int = 3 if team_size >= 4 else 1
        self.fixo_slot: int = 1 if team_size >= 2 else 0
        self.last_tick: int = -1
        self.kickoff_side: float = -1.0
        self.last_kickoff_tick: int = -100
        self.rebound_until_tick: int = -1
        self.transition_until_tick: int = -1
        self.prev_ctrl: bool = False
        self.opp_max_stam: list[float] = [1.0] * team_size
        self.opp_max_spd: list[float] = [2.5] * team_size


class AtleticoVertigoBot:
    def __init__(self) -> None:
        self.team: int = 0
        self.team_size: int = 5
        self.pitch_hw: float = 750.0
        self.pitch_hh: float = 320.0
        self.goal_hh: float = 105.0
        self.kick_margin: float = 4.0
        self.curve_enabled: bool = True
        self.memories: dict[int, MatchMemory] = {}
        # Cached own attributes: (maxStam, invMaxStam, cruiseAcc, sprintMult, maxKick, regenMax, maxSpin, curveCostMult)
        self.own_attrs: list[tuple[float, float, float, float, float, float, float, float]] | None = None
        # Pre-allocated reusable trajectory buffers (zero per-match allocation!)
        self._traj_x: list[float] = [0.0] * (TRAJ_TICKS + 1)
        self._traj_y: list[float] = [0.0] * (TRAJ_TICKS + 1)
        self._traj_vx: list[float] = [0.0] * (TRAJ_TICKS + 1)
        self._traj_vy: list[float] = [0.0] * (TRAJ_TICKS + 1)

    def on_init(self, msg: dict) -> dict:
        self.team = int(msg["team"])
        self.team_size = int(msg["teamSize"])
        self.pitch_hw = float(msg["pitchHalfWidth"])
        self.pitch_hh = float(msg.get("pitchHalfHeight", 320.0))
        self.goal_hh = float(msg["goalHalfHeight"])
        self.kick_margin = float(msg["kickMargin"])
        self.curve_enabled = bool(msg.get("curveShotsEnabled", True))
        self.memories.clear()
        self.own_attrs = None
        roster = ROSTER_WEIGHTS[: self.team_size]
        while len(roster) < self.team_size:
            roster.append({"cruise": 0.0, "sprint": 0.0, "kick": 0.0, "stamina": 0.0, "regen": 0.0, "finesse": 0.0})
        return {
            "type": "ready",
            "teamName": "AtleticoVertigo",
            "roster": roster,
        }

    def on_reset_matches(self, msg: dict) -> None:
        for mid in msg.get("matchIds", []):
            self.memories.pop(int(mid), None)
        gc.collect()

    def _get_mem(self, match_id: int, tick: int) -> MatchMemory:
        mem = self.memories.get(match_id)
        if mem is None or tick < mem.last_tick:
            mem = MatchMemory(self.team_size)
            mem.kickoff_side = -1.0 if (match_id % 2 == 0) else 1.0
            self.memories[match_id] = mem
        mem.last_tick = tick
        return mem

    def act_for_match(self, state: dict) -> tuple[list[int], list[int] | None]:
        team = self.team
        team_size = self.team_size
        pitch_hw = self.pitch_hw
        pitch_hh = self.pitch_hh
        goal_hh = self.goal_hh
        kick_margin = self.kick_margin
        attack_dir = 1.0 if team == 0 else -1.0

        match_id = state["matchId"]
        tick = state["tick"]
        mem = self._get_mem(match_id, tick)

        # Allegri "Corto Muso" scoreline & clock management
        scores = state["scores"]
        own_s = scores[0] if team == 0 else scores[1]
        opp_s = scores[1] if team == 0 else scores[0]
        score_diff = own_s - opp_s
        total_goals = own_s + opp_s

        late_game = tick >= 6600
        lockdown_late = (score_diff >= 1) and (tick >= 8400)
        protect_lead = (score_diff >= 1)
        lockdown_mode = (score_diff >= 2) or (score_diff >= 1 and late_game)
        chase_mode = (score_diff <= -1) and (tick >= 7200)

        ball = state["ball"]
        bx = ball[0] * attack_dir
        by = ball[1]
        bvx = ball[2] * attack_dir
        bvy = ball[3]
        br = ball[4]
        bspeed = _hypot(bvx, bvy)
        # Canonical ballOmega: sign-inverted under X-mirroring for Blue!
        raw_omega = state.get("ballOmega", 0.0)
        bomega = (float(raw_omega) * attack_dir) if raw_omega else 0.0

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.5
        aim_corner_y = safe_goal_y - 4.0

        players = state["players"]
        own_base = 0 if team == 0 else team_size
        opp_base = team_size if team == 0 else 0

        # Cache constant own attributes once
        own_attrs = self.own_attrs
        if own_attrs is None:
            own_attrs = []
            for i in range(team_size):
                p = players[own_base + i]
                ms = float(p.get("maxStamina", 1.0))
                attrs = p.get("attributes")
                if attrs is not None:
                    own_attrs.append((
                        ms,
                        1.0 / ms if ms > 0.01 else 1.0,
                        float(attrs["cruiseAccel"]),
                        float(attrs["sprintMult"]),
                        float(attrs["maxKickStrength"]),
                        float(attrs["staminaRegenMax"]),
                        float(attrs.get("maxSpinImpulse", 0.65)),
                        float(attrs.get("curveStaminaCostMult", 1.0)),
                    ))
                else:
                    own_attrs.append((1.0, 1.0, BASE_PLAYER_ACCEL, 1.35, 5.0, 0.0055, 0.65, 1.0))
            self.own_attrs = own_attrs

        # mates: (x, y, vx, vy, radius, kickCd, stam, stamRatio, cruiseAcc, sprintMult, maxKick, maxSpin, curveCostMult)
        mates = []
        for i in range(team_size):
            p = players[own_base + i]
            stam = p["stamina"]
            _, inv_ms, c_acc, s_mult, m_kick, _, m_spin, c_cost = own_attrs[i]
            sr = stam * inv_ms
            if sr > 1.0:
                sr = 1.0
            elif sr < 0.0:
                sr = 0.0
            mates.append((
                p["x"] * attack_dir,
                p["y"],
                p["vx"] * attack_dir,
                p["vy"],
                p["radius"],
                p["kickCooldown"],
                stam,
                sr,
                c_acc,
                s_mult,
                m_kick,
                m_spin,
                c_cost,
            ))

        # opps + pre-predicted positions for fast lane_blocked_score
        opps = []
        opp_pred = []
        opps_in_def_third = 0
        opp_max_stam = mem.opp_max_stam
        opp_max_spd = mem.opp_max_spd
        opp_ball_d2 = 999999.0
        opp_gk = None
        opp_gk_d2 = 1e18
        danger_opp = None
        danger_sc = 1e18

        for i in range(team_size):
            p = players[opp_base + i]
            ox = p["x"] * attack_dir
            oy = p["y"]
            ovx = p["vx"] * attack_dir
            ovy = p["vy"]
            ostam = p["stamina"]
            if tick == 0:
                opp_max_stam[i] = ostam if ostam > 0.80 else 0.80
            elif ostam > opp_max_stam[i]:
                opp_max_stam[i] = ostam
            oratio = ostam / opp_max_stam[i]
            if oratio > 1.0:
                oratio = 1.0
            ospd = _hypot(ovx, ovy)
            if ospd > opp_max_spd[i]:
                opp_max_spd[i] = ospd
            spd_scale = opp_max_spd[i] / 3.35
            if spd_scale < 0.90:
                spd_scale = 0.90
            elif spd_scale > 1.24:
                spd_scale = 1.24

            if ox < -180.0:
                opps_in_def_third += 1
            obdx = ox - bx
            obdy = oy - by
            obd2 = obdx * obdx + obdy * obdy
            if obd2 < opp_ball_d2:
                opp_ball_d2 = obd2

            otup = (ox, oy, ovx, ovy, oratio, spd_scale)
            opps.append(otup)
            opp_pred.append((ox + ovx * 4.5, oy + ovy * 4.5))

            gd2 = (ox - pitch_hw) * (ox - pitch_hw) + oy * oy
            if gd2 < opp_gk_d2:
                opp_gk_d2 = gd2
                opp_gk = otup
            dsc = ox + abs(oy) * 0.25
            if dsc < danger_sc:
                danger_sc = dsc
                danger_opp = otup
        opp_ball_dist = _sqrt(opp_ball_d2)

        # Predict 2D Magnus + Wall-English ball trajectory in-place + detect shot_threat in ONE pass!
        traj_x = self._traj_x
        traj_y = self._traj_y
        traj_vx = self._traj_vx
        traj_vy = self._traj_vy
        traj_x[0] = bx
        traj_y[0] = by
        traj_vx[0] = bvx
        traj_vy[0] = bvy
        tx_c, ty_c, vx_c, vy_c, om_c = bx, by, bvx, bvy, bomega
        max_x = pitch_hw - br
        max_y = pitch_hh - br
        neg_max_x = -max_x
        neg_max_y = -max_y
        goal_open_y = goal_hh - br * 0.5
        shot_x_lim = -pitch_hw + 38.0
        shot_y_lim = goal_hh + 36.0
        shot_threat = False
        shot_t = 99

        if om_c == 0.0:
            for t in range(1, TRAJ_TICKS + 1):
                tx_c += vx_c
                ty_c += vy_c
                if ty_c > max_y:
                    ty_c = max_y - (ty_c - max_y) * 0.5
                    if vy_c > 0.0:
                        vy_c = -vy_c * 0.5
                elif ty_c < neg_max_y:
                    ty_c = neg_max_y + (neg_max_y - ty_c) * 0.5
                    if vy_c < 0.0:
                        vy_c = -vy_c * 0.5
                if ty_c > goal_open_y or ty_c < -goal_open_y:
                    if tx_c > max_x:
                        tx_c = max_x - (tx_c - max_x) * 0.5
                        if vx_c > 0.0:
                            vx_c = -vx_c * 0.5
                    elif tx_c < neg_max_x:
                        tx_c = neg_max_x + (neg_max_x - tx_c) * 0.5
                        if vx_c < 0.0:
                            vx_c = -vx_c * 0.5
                vx_c *= 0.99
                vy_c *= 0.99
                traj_x[t] = tx_c
                traj_y[t] = ty_c
                traj_vx[t] = vx_c
                traj_vy[t] = vy_c
                if (not shot_threat) and tx_c <= shot_x_lim and vx_c < -0.15 and abs(ty_c) <= shot_y_lim:
                    shot_threat = True
                    shot_t = t
        else:
            for t in range(1, TRAJ_TICKS + 1):
                # Stage 3: Magnus force + position update
                m_om = MAGNUS_COEF * om_c
                nvx = vx_c - m_om * vy_c
                nvy = vy_c + m_om * vx_c
                vx_c, vy_c = nvx, nvy
                tx_c += vx_c
                ty_c += vy_c
                # Stage 4: Wall bounce + spin english
                if ty_c > max_y:
                    ty_c = max_y - (ty_c - max_y) * 0.5
                    if vy_c > 0.0:
                        ps = _hypot(vx_c, vy_c)
                        vy_c = -vy_c * 0.5
                        vx_c += WALL_ENGLISH_COEF * om_c * ps
                        om_c *= WALL_SPIN_RETENTION
                elif ty_c < neg_max_y:
                    ty_c = neg_max_y + (neg_max_y - ty_c) * 0.5
                    if vy_c < 0.0:
                        ps = _hypot(vx_c, vy_c)
                        vy_c = -vy_c * 0.5
                        vx_c -= WALL_ENGLISH_COEF * om_c * ps
                        om_c *= WALL_SPIN_RETENTION
                if ty_c > goal_open_y or ty_c < -goal_open_y:
                    if tx_c > max_x:
                        tx_c = max_x - (tx_c - max_x) * 0.5
                        if vx_c > 0.0:
                            ps = _hypot(vx_c, vy_c)
                            vx_c = -vx_c * 0.5
                            vy_c -= WALL_ENGLISH_COEF * om_c * ps
                            om_c *= WALL_SPIN_RETENTION
                    elif tx_c < neg_max_x:
                        tx_c = neg_max_x + (neg_max_x - tx_c) * 0.5
                        if vx_c < 0.0:
                            ps = _hypot(vx_c, vy_c)
                            vx_c = -vx_c * 0.5
                            vy_c += WALL_ENGLISH_COEF * om_c * ps
                            om_c *= WALL_SPIN_RETENTION
                # Stage 5: Damping
                vx_c *= 0.99
                vy_c *= 0.99
                om_c *= SPIN_DAMPING
                traj_x[t] = tx_c
                traj_y[t] = ty_c
                traj_vx[t] = vx_c
                traj_vy[t] = vy_c
                if (not shot_threat) and tx_c <= shot_x_lim and vx_c < -0.15 and abs(ty_c) <= shot_y_lim:
                    shot_threat = True
                    shot_t = t

        mate_tti = [
            compute_mate_tti(m[0], m[1], m[2], m[3], m[8], m[9], m[7], traj_x, traj_y, traj_vx, traj_vy, m[4] + br + 2.0)
            for m in mates
        ]
        best_mate_tti = 99
        for mt in mate_tti:
            if mt[0] < best_mate_tti:
                best_mate_tti = mt[0]
        best_opp_tti = compute_opp_min_tti(opps, traj_x, traj_y, 15.0 + br + 2.0)
        we_have_control = best_mate_tti <= best_opp_tti + 2

        # Rebound-crashing & Scatto transition windows
        live_vx_thresh = 1.48 if chase_mode else 1.62
        attack_shot_live = (bvx > live_vx_thresh) and (bx > 150.0) and (abs(by) < goal_hh + 140.0)
        if attack_shot_live and bx > 330.0:
            mem.rebound_until_tick = tick + 36
        rebound_hunt = (tick <= mem.rebound_until_tick) and (bx > 410.0) and (abs(by) < goal_hh + 135.0)

        if we_have_control and (not mem.prev_ctrl) and bx < 180.0:
            mem.transition_until_tick = tick + 48
        in_transition = we_have_control and (tick <= mem.transition_until_tick) and (not lockdown_mode)
        mem.prev_ctrl = we_have_control

        # =========================================================
        # STAT-ALIGNED 1-2-1 DIAMOND ROLE ASSIGNMENT
        # =========================================================
        best_gk = 0
        outfield = (1, 2, 3, 4) if team_size == 5 else tuple(range(1, team_size))

        is_kickoff = (abs(bx) < 1.5 and abs(by) < 1.5 and bspeed < 0.1)
        if is_kickoff:
            if tick > mem.last_kickoff_tick + 15:
                top_block = 0
                bot_block = 0
                for ox, oy, _, _, _, _ in opps:
                    if 0.0 < ox < 340.0:
                        if oy < -20.0:
                            top_block += 1
                        elif oy > 20.0:
                            bot_block += 1
                if top_block < bot_block:
                    mem.kickoff_side = -1.0
                elif bot_block < top_block:
                    mem.kickoff_side = 1.0
                else:
                    mem.kickoff_side = -1.0 if ((match_id + total_goals) % 2 == 0) else 1.0
            mem.last_kickoff_tick = tick

        best_prim = outfield[0] if outfield else 0
        best_prim_score = 1e18
        attacking_pass_flight = we_have_control and (bvx > 1.35) and (bx > 120.0)
        for i in outfield:
            tti = mate_tti[i][0]
            m = mates[i]
            wrong_side_pen = 0.0 if attacking_pass_flight else (3.6 if m[0] > bx + 20.0 else 0.0)
            stam_pen = (1.0 - m[7]) * 2.8
            # Favor our high-finesse Trivela attackers in the final third
            role_bias = -1.8 if (bx > 100.0 and m[11] >= 0.48) else 0.0
            sc = float(tti) + wrong_side_pen + stam_pen + role_bias
            if i == mem.primary_slot:
                sc -= 1.8 if attacking_pass_flight else 2.6
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        # Fixo selection: strongly favor our 1.25-stamina Cannon-Fixo specialist (Slot 1)
        fixo_anchor_x = bx - 215.0
        lo_fx = -pitch_hw + 145.0
        if fixo_anchor_x < lo_fx:
            fixo_anchor_x = lo_fx
        elif fixo_anchor_x > 115.0:
            fixo_anchor_x = 115.0
        fixo_anchor_y = by * 0.42
        if fixo_anchor_y < -120.0:
            fixo_anchor_y = -120.0
        elif fixo_anchor_y > 120.0:
            fixo_anchor_y = 120.0

        fixo_slot = -1
        best_f_sc = 1e18
        for i in outfield:
            if i == best_prim:
                continue
            fsc = _hypot(mates[i][0] - fixo_anchor_x, mates[i][1] - fixo_anchor_y)
            if i == 1:
                fsc -= 125.0
            elif i == 2:
                fsc -= 25.0
            if i == mem.fixo_slot:
                fsc -= 42.0
            if fsc < best_f_sc:
                best_f_sc = fsc
                fixo_slot = i
        mem.fixo_slot = fixo_slot

        ala_top = -1
        ala_bot = -1
        for i in outfield:
            if i == best_prim or i == fixo_slot:
                continue
            if ala_top == -1:
                ala_top = i
            else:
                if mates[i][1] < mates[ala_top][1]:
                    ala_bot = ala_top
                    ala_top = i
                else:
                    ala_bot = i

        in_attack_corner = (bx > pitch_hw - 180.0) and (abs(by) > goal_hh + 8.0)

        box_poachers = 0
        for i in outfield:
            if i != best_prim and mates[i][0] > 460.0 and abs(mates[i][1]) < 155.0:
                box_poachers += 1

        trap_max_x = 60.0 if lockdown_mode else 120.0
        trap_active = (
            (not we_have_control)
            and (bx < trap_max_x)
            and (bx > -pitch_hw + 155.0)
            and (abs(by) > 155.0)
            and (opp_ball_dist < 55.0)
        )

        # =========================================================
        # FAST PASS, SWITCH & WALL-BANK TARGET FINDER
        # =========================================================
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        pass_target_dist = 200.0
        pass_target_blk = 1.0
        best_pass_val = 0.0
        cross_box_tapin = False
        is_bank_pass = False

        if bx > -pitch_hw * 0.90:
            min_dx = -180.0 if in_attack_corner else (-35.0 if bx > 330.0 else 42.0)
            lx_min = -pitch_hw + 45.0
            lx_max = pitch_hw - 32.0
            ly_max = pitch_hh - 32.0
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _, _, m_ratio, _, _, m_kick, m_spin, _ = mates[i]
                if mx < bx + min_dx:
                    continue
                raw_dist = _hypot(mx - bx, my - by)
                if raw_dist < 78.0 or raw_dist > 680.0:
                    continue

                t_lead = raw_dist / 4.9
                if t_lead < 3.5:
                    t_lead = 3.5
                elif t_lead > 16.0:
                    t_lead = 16.0
                lead_x = mx + mvx * t_lead
                if lead_x < lx_min:
                    lead_x = lx_min
                elif lead_x > lx_max:
                    lead_x = lx_max
                lead_y = my + mvy * t_lead
                if lead_y < -ly_max:
                    lead_y = -ly_max
                elif lead_y > ly_max:
                    lead_y = ly_max

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opp_pred, 23.0)
                used_bank = False
                aim_pt = (lead_x, lead_y)

                if blk >= 0.54:
                    bank = find_bank_pass_point(bx, by, lead_x, lead_y, opp_pred, pitch_hh, br)
                    if bank is not None and raw_dist < 490.0 and lead_x > bx + 65.0:
                        aim_pt = (bank[0], bank[1])
                        blk = bank[2] + 0.14
                        used_bank = True
                    else:
                        continue

                gb1 = lane_blocked_score(lead_x, lead_y, pitch_hw, -aim_corner_y, opp_pred, 23.0)
                gb2 = lane_blocked_score(lead_x, lead_y, pitch_hw, aim_corner_y, opp_pred, 23.0)
                min_gblk = gb1 if gb1 < gb2 else gb2

                recv_space_d2 = 90000.0
                nearest_opp_ratio = 1.0
                for ox, oy, _, _, oratio, _ in opps:
                    odx = ox - lead_x
                    ody = oy - lead_y
                    d2_o = odx * odx + ody * ody
                    if d2_o < recv_space_d2:
                        recv_space_d2 = d2_o
                        nearest_opp_ratio = oratio
                recv_space = _sqrt(recv_space_d2)

                space_bonus = (recv_space if recv_space < 145.0 else 145.0) * 0.009
                stam_mismatch = (m_ratio - nearest_opp_ratio) * 0.75
                if stam_mismatch < -0.25:
                    stam_mismatch = -0.25
                elif stam_mismatch > 0.60:
                    stam_mismatch = 0.60
                finisher_bonus = (0.50 if (lead_x > 220.0 and m_kick > 6.5) else 0.0) + (0.20 if (lead_x > 260.0 and m_spin >= 0.48) else 0.0)

                val = (
                    (lead_x - bx) * 0.012
                    - blk * 2.35
                    - min_gblk * 0.95
                    + space_bonus
                    + stam_mismatch
                    + finisher_bonus
                )
                is_tapin = False
                if in_attack_corner and lead_x > pitch_hw - 285.0 and abs(lead_y) < goal_hh + 38.0:
                    val += 4.5
                    is_tapin = True
                elif (
                    lead_x > 330.0
                    and abs(lead_y) < goal_hh + 42.0
                    and abs(lead_y - opp_gk[1]) > 50.0
                ):
                    gk_disp_bonus = 1.75 if opp_gk[0] < pitch_hw - 92.0 else 0.0
                    if abs(by - lead_y) > 92.0 and (by * lead_y <= 0.0):
                        gk_disp_bonus += 0.90
                    val += 3.8 + gk_disp_bonus
                    is_tapin = True
                elif (
                    bx > 445.0
                    and abs(by) > 92.0
                    and lead_x > 360.0
                    and abs(lead_y) < 82.0
                    and min_gblk < 0.45
                ):
                    val += 3.45
                    is_tapin = True
                elif lead_x > 300.0 and abs(lead_y) < goal_hh + 55.0:
                    val += 1.65

                if bx < 140.0 and lead_x > bx + 145.0 and recv_space > 75.0:
                    val += 2.35 if in_transition else 1.35
                if bx < 240.0 and (lead_y * by < -1800.0) and recv_space > 85.0 and lead_x > bx + 55.0:
                    val += 1.20
                if bx < -300.0 and lead_x > bx + 110.0 and abs(lead_y) > 120.0 and recv_space > 75.0:
                    val += 1.45

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = aim_pt
                    pass_target_dist = raw_dist
                    pass_target_blk = blk
                    cross_box_tapin = is_tapin
                    is_bank_pass = used_bank

        # =========================================================
        # COMPUTE ACTIONS & CURVES PER PLAYER
        # =========================================================
        out = [NONE] * team_size
        curves = [0] * team_size
        has_curve = False
        mirror_lut = MIRROR_LUT
        opp_gk_off_line = (opp_gk[0] < pitch_hw - 92.0)

        for slot in range(team_size):
            px, py, pvx, pvy, pr, kick_cd, pstam, pratio, c_acc, s_mult, m_kick, m_spin, c_cost = mates[slot]
            kick_range = pr + br + kick_margin
            dx_ball = bx - px
            dy_ball = by - py
            dist_ball = _hypot(dx_ball, dy_ball)
            can_kick = (dist_ball <= kick_range) and (kick_cd == 0)

            tx, ty = px, py
            arrive_tau = 8.0
            use_sprint = False
            idle_deadband = 2.0
            want_kick = False
            kick_tier = KICK_STD
            kick_curve = 0
            fatigue_kick = 0.70 + 0.30 * pratio

            # =====================================================
            # ROLE 1: ANCHORED PORTERO (SLOT 0 — 0.195 DIVE + +1.00 REGEN)
            # =====================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_box = (bx < -pitch_hw + 225.0) and (abs(by) < goal_hh + 75.0)
                gk_is_fastest = gk_tti <= best_mate_tti + 1 and gk_tti <= best_opp_tti + 2

                if shot_threat:
                    save_t = shot_t if shot_t < gk_tti else gk_tti
                    if save_t < 1:
                        save_t = 1
                    elif save_t > TRAJ_TICKS:
                        save_t = TRAJ_TICKS
                    sx = traj_x[save_t] - 6.0
                    lo_sx = -pitch_hw + 16.0
                    hi_sx = -pitch_hw + 145.0
                    tx = lo_sx if sx < lo_sx else (hi_sx if sx > hi_sx else sx)
                    sy = traj_y[save_t]
                    lim_sy = goal_hh - 14.0
                    ty = -lim_sy if sy < -lim_sy else (lim_sy if sy > lim_sy else sy)
                    arrive_tau = 1.6
                    use_sprint = (pratio > 0.12) and (shot_t <= 50 or abs(ty - py) > 30.0)
                    idle_deadband = 1.2
                elif in_box and gk_is_fastest and bx < -pitch_hw + 185.0:
                    flank_off = 0.0
                    if opp_ball_dist > 55.0:
                        flank_off = -7.0 if gk_iy >= 0.0 else 7.0
                    tx = gk_ix - 12.0
                    ty = gk_iy + flank_off
                    arrive_tau = 2.6
                    use_sprint = (pratio > 0.72) and (best_opp_tti <= gk_tti + 4)
                    idle_deadband = 1.3
                else:
                    tx, ty = gk_angle_bisector_pos(
                        bx, by, bvx, bvy, bomega, pitch_hw, goal_hh, protect_lead=lockdown_mode
                    )
                    arrive_tau = 5.0
                    idle_deadband = 13.0 if (bx > -180.0 and pratio < 0.96) else 1.8

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    if opp_ball_dist < 75.0 and pratio >= 0.80 and pstam >= 0.30:
                        k_mult, k_tier = MULT_PWR, KICK_PWR
                    else:
                        k_mult, k_tier = MULT_STD, KICK_STD
                    k_str = m_kick * k_mult * fatigue_kick
                    vx_a = bvx + k_str * nx
                    vy_a = bvy + k_str * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, bomega * KICK_SPIN_CARRYOVER, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.85:
                        want_kick = True
                        kick_tier = k_tier

            # =====================================================
            # ROLE 2: PRIMARY (BALL-WINNER / TRIVELA FINISHER)
            # =====================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = opp_ball_dist
                contested_race = (best_opp_tti <= p_tti + 6)
                tight_pressure = (opp_close < 62.0) or (best_opp_tti <= p_tti + 2)

                in_def_danger = (bx < -pitch_hw * 0.42) and (best_opp_tti <= p_tti + 10)
                in_shoot_zone = (
                    ((bx > 165.0) or (opp_gk_off_line and bx > -20.0))
                    and (abs(by) < goal_hh + 165.0)
                    and (not in_attack_corner)
                )

                if in_shoot_zone or bx > 120.0:
                    shot_y, shot_blk, gk_margin = best_goal_shot(
                        ix, iy, ivx, m_kick, pratio, pstam, m_spin, opp_pred, opp_gk, pitch_hw, pitch_hh, safe_goal_y
                    )
                else:
                    shot_y, shot_blk, gk_margin = 0.0, 1.0, -99.0

                want_pass = False
                want_bank_shot = False
                want_corner_pin = False

                use_pwr_shot = (pstam >= 0.26 and pratio >= 0.42) or (bx > 350.0 and pstam >= 0.23 and pratio >= 0.26)
                desired_kick_mult = MULT_PWR if use_pwr_shot else MULT_STD
                desired_kick_tier = KICK_PWR if use_pwr_shot else KICK_STD

                if is_kickoff:
                    aim_x = pitch_hw * 0.52
                    aim_y = mem.kickoff_side * 145.0
                    desired_kick_mult, desired_kick_tier = MULT_STD, KICK_STD
                elif lockdown_late and bx > 260.0 and we_have_control:
                    aim_x = pitch_hw - 36.0
                    aim_y = (pitch_hh - 36.0) if by >= 0.0 else (-pitch_hh + 36.0)
                    desired_kick_mult, desired_kick_tier = MULT_SOFT, KICK_SOFT
                    want_corner_pin = True
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 100.0:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    else:
                        aim_x = bx + 420.0
                        ay_r = by * 1.15 if abs(by) > 35.0 else (180.0 if by >= 0.0 else -180.0)
                        lim_ay = pitch_hh - 50.0
                        aim_y = -lim_ay if ay_r < -lim_ay else (lim_ay if ay_r > lim_ay else ay_r)
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    else:
                        aim_x = pitch_hw - 118.0
                        aim_y = -34.0 if by > 0.0 else 34.0
                        desired_kick_mult, desired_kick_tier = MULT_STD, KICK_STD
                elif in_shoot_zone:
                    aim_x, aim_y = pitch_hw, shot_y
                    tapin_min_y = 46.0 if abs(opp_gk[1]) > 26.0 else 54.0
                    clear_power_shot = (bx > 420.0 and shot_blk < 0.30 and gk_margin > 2.0) or (bx > 510.0 and shot_blk < 0.28)
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and abs(by) > tapin_min_y
                        and not clear_power_shot
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    elif shot_blk > 0.52:
                        if pass_target_slot != -1 and best_pass_val > 1.15:
                            aim_x, aim_y = pass_target_pt
                            want_pass = True
                        else:
                            bshot = find_bank_shot_point(bx, by, opp_pred, opp_gk, pitch_hw, pitch_hh, safe_goal_y, br)
                            if bshot is not None:
                                aim_x, aim_y = bshot
                                want_bank_shot = True
                            elif bx < 520.0 and opp_close > 58.0:
                                drag_sign = -1.0 if by < 0.0 else 1.0
                                if abs(by) < 30.0:
                                    drag_sign = 1.0 if opp_gk[1] < 0.0 else -1.0
                                aim_x = bx + 160.0
                                if aim_x > pitch_hw - 80.0:
                                    aim_x = pitch_hw - 80.0
                                aim_y = drag_sign * 145.0
                elif pass_target_slot != -1 and bx > -320.0 and (
                    opp_close < 130.0
                    or best_pass_val > (1.50 if lockdown_mode else 1.62)
                    or is_bank_pass
                ):
                    aim_x, aim_y = pass_target_pt
                    want_pass = True
                else:
                    aim_x, aim_y = pitch_hw, shot_y * 0.60

                if want_pass:
                    # True 7.20-kick MEDIUM pass economy (saves 0.04 stam per pass -> fuels POWER+CURVE shots!)
                    med_max_dist = 395.0 if m_kick >= 6.5 else (285.0 if m_kick >= 5.6 else 245.0)
                    if is_bank_pass:
                        desired_kick_mult, desired_kick_tier = (MULT_MED, KICK_MED) if (m_kick >= 6.5 and pass_target_dist < 320.0) else (MULT_STD, KICK_STD)
                    elif in_attack_corner and pass_target_blk < 0.22 and pass_target_dist < 115.0:
                        desired_kick_mult, desired_kick_tier = MULT_SOFT, KICK_SOFT
                    elif in_attack_corner and pass_target_blk < 0.34 and pass_target_dist < 250.0:
                        desired_kick_mult, desired_kick_tier = MULT_MED, KICK_MED
                    elif (
                        (not cross_box_tapin)
                        and pass_target_blk < 0.48
                        and 72.0 <= pass_target_dist <= med_max_dist
                    ):
                        desired_kick_mult, desired_kick_tier = MULT_MED, KICK_MED
                    elif cross_box_tapin and m_kick >= 6.5 and pass_target_dist < 275.0 and pass_target_blk < 0.38:
                        desired_kick_mult, desired_kick_tier = MULT_MED, KICK_MED
                    elif pass_target_dist > 390.0 and in_transition and pratio >= 0.70 and pstam >= 0.26 and m_kick < 6.5:
                        desired_kick_mult, desired_kick_tier = MULT_PWR, KICK_PWR
                    else:
                        desired_kick_mult, desired_kick_tier = MULT_STD, KICK_STD

                gx = aim_x - ix
                gy = aim_y - iy
                g_len = _hypot(gx, gy)
                if g_len < 1e-4:
                    g_len = 1e-4
                aim_nx, aim_ny = gx / g_len, gy / g_len

                eff_str_aim = m_kick * desired_kick_mult * fatigue_kick
                if not we_have_control and bx < 220.0 and abs(by) > 60.0:
                    sn_x = aim_nx
                    sn_y = aim_ny + (-0.18 if by > 0.0 else 0.18)
                    sl = _hypot(sn_x, sn_y)
                    if sl < 1e-4:
                        sl = 1e-4
                    strike_nx, strike_ny = sn_x / sl, sn_y / sl
                else:
                    strike_nx, strike_ny = velocity_compensated_kick_dir(aim_nx, aim_ny, ivx, ivy, eff_str_aim)

                strike_dist = pr + br * 0.70
                app_x = ix - strike_nx * strike_dist
                app_y = iy - strike_ny * strike_dist

                behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
                perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

                if behind_ball > -4.0:
                    if perp_err < 14.0 and dist_ball < 85.0:
                        drive_ahead = 10.0 if (we_have_control and bx > 240.0 and perp_err < 10.0 and opp_close > 60.0) else 4.0
                        tx, ty = ix + strike_nx * drive_ahead, iy + strike_ny * drive_ahead
                        arrive_tau = 1.8 if contested_race else 2.5
                    else:
                        tx, ty = app_x, app_y
                        arrive_tau = 2.3 if contested_race else 3.2
                else:
                    side_sign = -1.0 if py < iy else 1.0
                    if abs(py - iy) < 8.0:
                        side_sign = -1.0 if iy > 0.0 else 1.0
                    arc_r = pr + br + 18.0
                    tx = ix - strike_nx * (strike_dist + 12.0) - strike_ny * (side_sign * arc_r)
                    ty = iy - strike_ny * (strike_dist + 12.0) + strike_nx * (side_sign * arc_r)
                    arrive_tau = 3.2

                lim_tx = pitch_hw + 35.0
                if tx < -lim_tx:
                    tx = -lim_tx
                elif tx > lim_tx:
                    tx = lim_tx
                lim_ty = pitch_hh + 25.0
                if ty < -lim_ty:
                    ty = -lim_ty
                elif ty > lim_ty:
                    ty = lim_ty

                # Championship sprint discipline (target ~8.0-9.0% team sprint to keep 1.10 tanks at 90%+ ratio!)
                prim_band = (0.91 if protect_lead else 0.86) if s_mult >= 1.32 else 0.90
                tight_race = (best_opp_tti <= p_tti + 3)
                if we_have_control and bx > 395.0 and behind_ball > 0.0 and perp_err < 16.0 and pratio > 0.66:
                    use_sprint = True
                elif in_def_danger and bx < -440.0 and pratio > 0.72:
                    use_sprint = True
                elif in_transition and we_have_control and pratio > (0.90 if protect_lead else 0.85):
                    use_sprint = True
                elif (tight_race or is_kickoff) and pratio > prim_band:
                    use_sprint = True

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball

                    if want_corner_pin:
                        s_str = m_kick * MULT_SOFT * fatigue_kick
                        vx_p = bvx + s_str * nx
                        vy_p = bvy + s_str * ny
                        v_mag_p = _hypot(vx_p, vy_p)
                        if v_mag_p > 0.5 and (vx_p * aim_nx + vy_p * aim_ny) / v_mag_p > 0.75:
                            if not is_kick_own_goal_risk(bx, by, vx_p, vy_p, bomega * KICK_SPIN_CARRYOVER, pitch_hw, pitch_hh, goal_hh):
                                want_kick = True
                                kick_tier = KICK_SOFT

                    # TRIVELA CURVE SHOT SOLVER (straight + Magnus curlers!)
                    if not want_kick and (bx > 140.0 or (opp_gk_off_line and bx > -30.0)):
                        ok_shot, stier, scurve = choose_trivela_shot(
                            bx, by, bvx, bvy, bomega, nx, ny,
                            m_kick, fatigue_kick, pstam, m_spin, c_cost,
                            use_pwr_shot, opp_pred, opp_gk, opp_gk_off_line,
                            box_poachers, opp_close,
                            pitch_hw, pitch_hh, goal_hh, safe_goal_y, br,
                        )
                        if ok_shot:
                            want_kick = True
                            kick_tier = stier
                            kick_curve = scurve

                    if not want_kick and in_def_danger:
                        s_str = m_kick * MULT_STD * fatigue_kick
                        vx_s = bvx + s_str * nx
                        vy_s = bvy + s_str * ny
                        if vx_s > 1.1 and not is_kick_own_goal_risk(bx, by, vx_s, vy_s, bomega * KICK_SPIN_CARRYOVER, pitch_hw, pitch_hh, goal_hh):
                            want_kick = True
                            kick_tier = KICK_PWR if (bx < -450.0 and pratio >= 0.75 and pstam >= 0.25 and opp_close < 70.0) else KICK_STD

                    if not want_kick and opp_close < 42.0 and bspeed < 0.7:
                        pop_str = m_kick * MULT_STD * fatigue_kick
                        vx_p = bvx + pop_str * nx
                        vy_p = bvy + pop_str * ny
                        if vx_p > 0.65 and not is_kick_own_goal_risk(bx, by, vx_p, vy_p, bomega * KICK_SPIN_CARRYOVER, pitch_hw, pitch_hh, goal_hh):
                            want_kick = True
                            kick_tier = KICK_STD

                    if not want_kick:
                        k_str = m_kick * desired_kick_mult * fatigue_kick
                        vx_a = bvx + k_str * nx
                        vy_a = bvy + k_str * ny
                        v_mag = _hypot(vx_a, vy_a)
                        if v_mag > 1.0 and not is_kick_own_goal_risk(bx, by, vx_a, vy_a, bomega * KICK_SPIN_CARRYOVER, pitch_hw, pitch_hh, goal_hh):
                            cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                            pass_cos = 0.80 if tight_pressure else (0.89 if is_bank_pass else 0.85)
                            if in_attack_corner and cos_align > 0.78:
                                want_kick = True
                                kick_tier = desired_kick_tier
                            elif want_bank_shot and cos_align > 0.89:
                                want_kick = True
                                kick_tier = KICK_PWR if (pratio >= 0.45 and pstam >= 0.25) else KICK_STD
                                if pstam >= 0.34 and m_spin >= 0.45:
                                    # Forward-english on sidewall bounce: +100 bottom wall, -100 top wall!
                                    kick_curve = 100 if aim_y > 0.0 else -100
                            elif want_pass and cos_align > pass_cos:
                                want_kick = True
                                kick_tier = desired_kick_tier
                                if (not is_bank_pass) and (not in_attack_corner):
                                    kick_curve = pass_bend_curve(
                                        bx, by, aim_x, aim_y, opp_pred, pratio, m_spin
                                    )
                            elif bx > 230.0 and cos_align > 0.89 and opp_close < 105.0:
                                want_kick = True
                                kick_tier = KICK_PWR if (pratio >= 0.48 and pstam >= 0.25) else KICK_STD
                            elif opp_close < 75.0 and cos_align > 0.80 and vx_a > 0.80:
                                want_kick = True
                                kick_tier = KICK_STD
                            elif is_kickoff and cos_align > 0.82:
                                want_kick = True
                                kick_tier = KICK_STD

            # =====================================================
            # ROLE 3: FIXO (1.25-STAMINA CANNON-FIXO WALL)
            # =====================================================
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                # Anti-0.195-counter Fixo ceiling (keeps our 1.25-stam Fixo goal-side of 4.875 u/t sprinters!)
                fixo_max_x = 50.0 if lockdown_mode else (78.0 if protect_lead else 108.0)

                if is_kickoff:
                    tx, ty = -225.0, 0.0
                    arrive_tau = 6.5
                    idle_deadband = 8.0
                elif f_tti <= 10 and f_tti <= best_opp_tti + 1 and bx < 165.0:
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 2.8
                    use_sprint = (pratio > 0.80) and (best_opp_tti <= f_tti + 3)
                    idle_deadband = 1.3
                elif we_have_control:
                    tx = bx - 225.0
                    lo_x = -pitch_hw + 150.0
                    tx = lo_x if tx < lo_x else (fixo_max_x if tx > fixo_max_x else tx)
                    ty = by * 0.42
                    ty = -140.0 if ty < -140.0 else (140.0 if ty > 140.0 else ty)
                    if bx > 90.0 and danger_opp[0] < 160.0 and danger_opp[0] < bx - 85.0:
                        dtx = danger_opp[0] - 34.0
                        if dtx < lo_x:
                            dtx = lo_x
                        if dtx < tx:
                            tx = dtx
                        dy_d = danger_opp[1]
                        dy_d = -140.0 if dy_d < -140.0 else (140.0 if dy_d > 140.0 else dy_d)
                        ty = ty * 0.55 + dy_d * 0.45
                    arrive_tau = 6.2
                    idle_deadband = 12.0 if (pratio < 0.92 and bx > -120.0) else 2.0
                else:
                    if bx < -255.0 and abs(by) > 165.0:
                        tx = bx - 95.0
                        lo_x = -pitch_hw + 115.0
                        tx = lo_x if tx < lo_x else (-240.0 if tx > -240.0 else tx)
                        ty = by * 0.42
                        ty = -95.0 if ty < -95.0 else (95.0 if ty > 95.0 else ty)
                    elif bx < -340.0:
                        tx = bx - 125.0
                        lo_x = -pitch_hw + 115.0
                        tx = lo_x if tx < lo_x else (-200.0 if tx > -200.0 else tx)
                        ty = by * 0.54
                        ty = -115.0 if ty < -115.0 else (115.0 if ty > 115.0 else ty)
                    else:
                        def_cap = 20.0 if lockdown_mode else (45.0 if protect_lead else 65.0)
                        tx = bx * 0.62 - pitch_hw * 0.38
                        lo_x = -pitch_hw + 135.0
                        tx = lo_x if tx < lo_x else (def_cap if tx > def_cap else tx)
                        ty = by * 0.52
                        ty = -145.0 if ty < -145.0 else (145.0 if ty > 145.0 else ty)
                    if danger_opp[0] < bx - 30.0 and danger_opp[0] < -55.0 and abs(danger_opp[1]) < 175.0:
                        dtx = danger_opp[0] - 28.0
                        if dtx < tx:
                            tx = dtx
                        ty = ty * 0.45 + danger_opp[1] * 0.55
                    arrive_tau = 4.8
                    if (px > tx + 95.0 and bx < -110.0) and pratio > 0.62:
                        use_sprint = True
                        idle_deadband = 1.8
                    else:
                        idle_deadband = 10.0 if (bx > -140.0 and pratio < 0.92) else 2.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    use_pwr_f = (bx > 160.0 and pratio >= 0.42 and pstam >= 0.25)
                    if bx > 160.0 or (opp_gk_off_line and bx > -30.0):
                        ok_shot, stier, scurve = choose_trivela_shot(
                            bx, by, bvx, bvy, bomega, nx, ny,
                            m_kick, fatigue_kick, pstam, m_spin, c_cost,
                            use_pwr_f, opp_pred, opp_gk, opp_gk_off_line,
                            box_poachers, opp_ball_dist,
                            pitch_hw, pitch_hh, goal_hh, safe_goal_y, br,
                        )
                        if ok_shot:
                            want_kick = True
                            kick_tier = stier
                            kick_curve = scurve
                    if not want_kick:
                        k_mult, k_tier = (MULT_PWR, KICK_PWR) if use_pwr_f else (MULT_STD, KICK_STD)
                        k_str = m_kick * k_mult * fatigue_kick
                        vx_a = bvx + k_str * nx
                        vy_a = bvy + k_str * ny
                        if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, bomega * KICK_SPIN_CARRYOVER, pitch_hw, pitch_hh, goal_hh):
                            if vx_a > 0.92:
                                want_kick = True
                                kick_tier = KICK_STD

            # =====================================================
            # ROLE 4 & 5: ALAS (TRIVELA COUNTER WINGERS!)
            # =====================================================
            else:
                is_top = (slot == ala_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                if is_kickoff:
                    is_burst_ala = (lane_sign == mem.kickoff_side)
                    tx = 55.0 if is_burst_ala else -58.0
                    ty = lane_sign * (162.0 if is_burst_ala else 142.0)
                    arrive_tau = 4.4 if is_burst_ala else 5.8
                    use_sprint = is_burst_ala and (pratio > 0.80)
                    idle_deadband = 2.0 if is_burst_ala else 10.0
                elif w_tti <= 12 and w_tti <= best_opp_tti + 2 and bx > 80.0:
                    if w_ix > 210.0:
                        open_corner_y = aim_corner_y if opp_gk[1] < 0.0 else -aim_corner_y
                        agx = pitch_hw - w_ix
                        agy = open_corner_y - w_iy
                        agl = _hypot(agx, agy)
                        if agl < 1e-4:
                            agl = 1e-4
                        one_t_str = m_kick * (MULT_PWR if (pratio >= 0.34 and pstam >= 0.24) else MULT_STD) * fatigue_kick
                        snx, sny = velocity_compensated_kick_dir(agx / agl, agy / agl, w_ivx, w_ivy, one_t_str)
                        tx = w_ix - snx * (pr + br * 0.55)
                        ty = w_iy - sny * (pr + br * 0.55)
                    else:
                        tx = w_ix - 13.0
                        wy_off = w_iy * 0.10
                        wy_off = -8.0 if wy_off < -8.0 else (8.0 if wy_off > 8.0 else wy_off)
                        ty = w_iy - wy_off
                    arrive_tau = 2.3
                    use_sprint = (pratio > (0.60 if bx > 300.0 else 0.74))
                    idle_deadband = 1.3
                elif attack_shot_live or rebound_hunt:
                    if not ball_on_my_side:
                        tx = pitch_hw - 92.0
                        ty = lane_sign * 56.0
                    else:
                        tx = pitch_hw - 138.0
                        ty = lane_sign * 26.0
                    arrive_tau = 2.6
                    use_sprint = (pratio > 0.64)
                    idle_deadband = 2.0
                elif we_have_control:
                    if not ball_on_my_side:
                        if bx > 130.0:
                            tx = bx + 210.0
                            hi_x = pitch_hw - 84.0
                            tx = 420.0 if tx < 420.0 else (hi_x if tx > hi_x else tx)
                            dy_w = 100.0 - ((bx - 200.0) * 0.22 if bx > 200.0 else 0.0)
                            dy_w = 46.0 if dy_w < 46.0 else (110.0 if dy_w > 110.0 else dy_w)
                            ty = lane_sign * dy_w
                            use_sprint = (pratio > 0.78) and (tx - px > 85.0)
                        else:
                            trans_push = 250.0 if lockdown_mode else (345.0 if (chase_mode or in_transition) else 305.0)
                            tx = bx + trans_push
                            hi_x = pitch_hw - 86.0
                            tx = 20.0 if tx < 20.0 else (hi_x if tx > hi_x else tx)
                            ty = lane_sign * 138.0
                            use_sprint = in_transition and (pratio > 0.80) and (tx - px > 85.0)
                    else:
                        if in_attack_corner:
                            tx = pitch_hw - 148.0
                            ty = -lane_sign * 24.0
                            use_sprint = (pratio > 0.78) and (_hypot(tx - px, ty - py) > 85.0)
                        else:
                            tx = bx + 95.0
                            hi_x = pitch_hw - 148.0
                            tx = -210.0 if tx < -210.0 else (hi_x if tx > hi_x else tx)
                            ty = lane_sign * 190.0
                            use_sprint = False
                    arrive_tau = 3.8 if (in_transition or use_sprint) else 5.8
                    idle_deadband = 2.0 if use_sprint else (14.0 if pratio < 0.94 else 2.5)
                else:
                    if ball_on_my_side:
                        if trap_active:
                            tx = bx - 52.0
                            lo_x = -pitch_hw + 165.0
                            tx = lo_x if tx < lo_x else (195.0 if tx > 195.0 else tx)
                            ty = by - lane_sign * 40.0
                            lim_y = pitch_hh - 50.0
                            ty = -lim_y if ty < -lim_y else (lim_y if ty > lim_y else ty)
                            arrive_tau = 3.8
                            use_sprint = (pratio > 0.86) and (_hypot(tx - px, ty - py) > 75.0)
                            idle_deadband = 2.5
                        else:
                            deep_bias = -145.0 if lockdown_mode else -115.0
                            tx = bx + deep_bias
                            lo_x = -pitch_hw + 185.0
                            hi_x = 180.0 if lockdown_mode else 220.0
                            tx = lo_x if tx < lo_x else (hi_x if tx > hi_x else tx)
                            ty = by * 0.72 + lane_sign * 40.0
                            lim_y = pitch_hh - 55.0
                            ty = -lim_y if ty < -lim_y else (lim_y if ty > lim_y else ty)
                            arrive_tau = 5.8
                            idle_deadband = 14.0 if (pratio < 0.94 and bx > -200.0) else 2.5
                    else:
                        fp_threat = None
                        if bx < -160.0:
                            for ox, oy, _, _, _, _ in opps:
                                if ox < bx + 20.0 and ox < -240.0 and (oy * lane_sign > 10.0) and abs(oy) < 175.0:
                                    if fp_threat is None or ox < fp_threat[0]:
                                        fp_threat = (ox, oy)
                        if fp_threat is not None:
                            tx = fp_threat[0] - 24.0
                            lo_x = -pitch_hw + 125.0
                            tx = lo_x if tx < lo_x else (-180.0 if tx > -180.0 else tx)
                            ty = fp_threat[1] * 0.85
                            lim_y = goal_hh + 25.0
                            ty = -lim_y if ty < -lim_y else (lim_y if ty > lim_y else ty)
                            arrive_tau = 4.0
                            use_sprint = (pratio > 0.68) and (_hypot(tx - px, ty - py) > 75.0)
                            idle_deadband = 2.0
                        elif bx < -180.0 and opps_in_def_third <= 1:
                            outlet_push = 190.0 if lockdown_mode else (275.0 if chase_mode else 245.0)
                            tx = bx + outlet_push
                            hi_x = 150.0 if lockdown_mode else 185.0
                            tx = -240.0 if tx < -240.0 else (hi_x if tx > hi_x else tx)
                            ty = lane_sign * (98.0 if lockdown_mode else 112.0)
                            arrive_tau = 6.0
                            idle_deadband = 14.0 if pratio < 0.94 else 3.0
                        else:
                            tuck_y = 84.0 if lockdown_mode else 92.0
                            tx = bx - (105.0 if lockdown_mode else 78.0)
                            lo_x = -pitch_hw + 210.0
                            hi_x = 210.0 if lockdown_mode else 235.0
                            tx = lo_x if tx < lo_x else (hi_x if tx > hi_x else tx)
                            ty = lane_sign * tuck_y
                            arrive_tau = 6.0
                            idle_deadband = 14.0 if (pratio < 0.94 and bx > -240.0) else 3.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    use_pwr_w = (pratio >= 0.25 and pstam >= 0.23)
                    # Wingers also use Trivela Curve Shot Solver for one-timer curlers!
                    if bx > 150.0 or (opp_gk_off_line and bx > -20.0):
                        ok_shot, stier, scurve = choose_trivela_shot(
                            bx, by, bvx, bvy, bomega, nx, ny,
                            m_kick, fatigue_kick, pstam, m_spin, c_cost,
                            use_pwr_w, opp_pred, opp_gk, opp_gk_off_line,
                            box_poachers, opp_ball_dist,
                            pitch_hw, pitch_hh, goal_hh, safe_goal_y, br,
                        )
                        if ok_shot:
                            want_kick = True
                            kick_tier = stier
                            kick_curve = scurve

                    if not want_kick:
                        s_mult_k, s_tier = (MULT_PWR, KICK_PWR) if use_pwr_w else (MULT_STD, KICK_STD)
                        s_str = m_kick * s_mult_k * fatigue_kick
                        vx_s = bvx + s_str * nx
                        vy_s = bvy + s_str * ny
                        if not is_kick_own_goal_risk(bx, by, vx_s, vy_s, bomega * KICK_SPIN_CARRYOVER, pitch_hw, pitch_hh, goal_hh):
                            if vx_s > 1.35 and bx < -120.0:
                                want_kick = True
                                kick_tier = KICK_STD
                            elif bx > 310.0 and abs(by) > 55.0:
                                l_str = m_kick * MULT_STD * fatigue_kick
                                vx_l = bvx + l_str * nx
                                vy_l = bvy + l_str * ny
                                v_mag = _hypot(vx_l, vy_l)
                                if v_mag > 1.5 and not is_kick_own_goal_risk(bx, by, vx_l, vy_l, bomega * KICK_SPIN_CARRYOVER, pitch_hw, pitch_hh, goal_hh):
                                    for j in outfield:
                                        if j == slot:
                                            continue
                                        mx, my = mates[j][0], mates[j][1]
                                        if mx > 380.0 and (my * by < -800.0) and abs(my) < goal_hh + 35.0:
                                            ldx, ldy = mx - bx, my - by
                                            ld = _hypot(ldx, ldy)
                                            if ld > 1e-4 and (vx_l * ldx + vy_l * ldy) / (v_mag * ld) > 0.86:
                                                want_kick = True
                                                kick_tier = KICK_MED if ld < 220.0 else KICK_STD
                                                break

            # --- Anti-Clumping Teammate Separation ---
            if slot != best_gk:
                sep_x = 0.0
                sep_y = 0.0
                min_sep = 48.0 if slot != best_prim else 34.0
                min_sep2 = min_sep * min_sep
                for j in range(team_size):
                    if j == slot:
                        continue
                    sdx = px - mates[j][0]
                    sdy = py - mates[j][1]
                    sd2 = sdx * sdx + sdy * sdy
                    if 1e-6 < sd2 < min_sep2:
                        sd = _sqrt(sd2)
                        push = (min_sep - sd) * 1.1
                        sep_x += (sdx / sd) * push
                        sep_y += (sdy / sd) * push
                tx += sep_x
                ty += sep_y

            bits = steer_to_point(
                px, py, pvx, pvy, tx, ty,
                cruise_accel=c_acc,
                sprint_mult=s_mult,
                stam_ratio=pratio,
                stam_abs=pstam,
                use_sprint=use_sprint,
                idle_deadband=idle_deadband,
                arrive_tau=arrive_tau,
            )
            if want_kick:
                bits = (bits & ~SPRINT) | KICK | kick_tier
                if kick_curve != 0 and self.curve_enabled:
                    # Invert curve sign for Blue team (X-mirror symmetry)
                    curves[slot] = -kick_curve if team == 1 else kick_curve
                    has_curve = True

            if team == 1:
                bits = mirror_lut[bits]

            out[slot] = bits

        return out, (curves if has_curve else None)


def main() -> None:
    gc.disable()
    bot = AtleticoVertigoBot()
    stdin = sys.stdin
    stdout = sys.stdout
    loads = json.loads
    dumps = json.dumps
    act = bot.act_for_match

    for raw in stdin:
        if not raw or raw == "\n":
            continue
        msg = loads(raw)
        mtype = msg["type"]

        if mtype == "step_batch":
            actions = []
            for st in msg["states"]:
                inps, crvs = act(st)
                if crvs is not None:
                    actions.append({"matchId": st["matchId"], "inputs": inps, "curves": crvs})
                else:
                    actions.append({"matchId": st["matchId"], "inputs": inps})
            stdout.write(
                dumps({"type": "act_batch", "batchSeq": msg["batchSeq"], "actions": actions}, separators=(",", ":")) + "\n"
            )
            stdout.flush()
        elif mtype == "init":
            resp = bot.on_init(msg)
            stdout.write(dumps(resp, separators=(",", ":")) + "\n")
            stdout.flush()
        elif mtype == "reset_matches":
            bot.on_reset_matches(msg)
        elif mtype == "shutdown":
            break


if __name__ == "__main__":
    main()
