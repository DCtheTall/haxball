#!/usr/bin/env python3
"""
CurvaTempoFC (team_01, tournament_v5 — Full Physics Edition: Stamina + 4-Tier Kick + 2D Magnus Curve + 6-Stat Zero-Sum + 60 FPS)
Pure Python 3 stdlib 5v5 HaxBall Bot for `huge` stadium (`1500x640`, `--timeout-ms 16 --batch-size 10`).

Tactical & Stat-Allocation Identity:
  **Positional Playmaking, Curved Through-Balls & Banana-Shot Finishing**
  - Exact 2D Magnus + Wall-English Trajectory Predictor (`ballOmega` mirrored on Blue) for GK, Fixo & TTI.
  - Curve-Fan Shot Solver (`curves` in `-100..=100`) that bends shots around defenders & straight-line GKs.
  - Curved Through-Balls & Inswinging Wing Crosses with stamina-priority deduction awareness.
  - 1-2-1 Diamond with Half-Space Overloads, Aggregate-Safe Trailing Fixo, and Mourinho `LOCKDOWN_LATE` `SOFT` corner-pinning.
  - Ultra-fast O(1) octant steering, `gc.disable()`, and squared-distance hot loops (0 IPC faults at 16ms).
"""

from __future__ import annotations

import gc
import json
import math
import sys

# Action bitmask constants (1-byte 0..=255)
NONE = 0
UP = 1 << 0
DOWN = 1 << 1
LEFT = 1 << 2
RIGHT = 1 << 3
KICK = 1 << 4
SPRINT = 1 << 5

# 2-bit kick power tiers (bits 6..=7)
TIER_STANDARD = 0 << 6  # 0   (1.00x impulse, 0.12 stamina)
TIER_SOFT = 1 << 6      # 64  (0.40x impulse, 0.04 stamina)
TIER_MEDIUM = 2 << 6    # 128 (0.70x impulse, 0.08 stamina)
TIER_POWER = 3 << 6     # 192 (1.30x impulse, 0.22 stamina)

KICK_STANDARD = KICK | TIER_STANDARD
KICK_SOFT = KICK | TIER_SOFT
KICK_MEDIUM = KICK | TIER_MEDIUM
KICK_POWER = KICK | TIER_POWER

MULT_STANDARD = 1.00
MULT_SOFT = 0.40
MULT_MEDIUM = 0.70
MULT_POWER = 1.30

COST_STANDARD = 0.12
COST_SOFT = 0.04
COST_MEDIUM = 0.08
COST_POWER = 0.22

# Base physics constants (huge stadium: 1500x640, goal 210, kickoff_radius 100)
BASE_PLAYER_ACCEL = 0.100
PLAYER_DAMPING = 0.96
INV_PLAYER_DAMPING = 1.0 / PLAYER_DAMPING
INV_ONE_MINUS_DAMP = 1.0 / (1.0 - PLAYER_DAMPING)  # 25.0
BALL_DAMPING = 0.99
BALL_WALL_RESTITUTION = 0.5
MAGNUS_COEF = 0.015
SPIN_DAMPING = 0.985
WALL_SPIN_RETENTION = 0.50
WALL_ENGLISH_COEF = 0.08
KICK_SPIN_CARRYOVER = 0.25
MAX_CURVE_STAM_COST = 0.10
BASE_KICK_STRENGTH = 5.0
BASE_MAX_SPIN = 0.65
GOALPOST_RADIUS = 8.0
BASE_MAX_PLAYER_SPEED = BASE_PLAYER_ACCEL * INV_ONE_MINUS_DAMP  # 2.5
BASE_SPRINT_MULT = 1.35
BASE_REGEN_MAX = 0.0055
MATCH_TICKS = 10800

# 6-Stat Zero-Sum 5-Player Roster (each vector sums to 0.0 in [-1.0, +1.0]^6)
ROSTER: list[dict[str, float]] = [
    # Slot 0: Reflex Libero Cannon GK (0.125 cruise, 0.195 max-cap dive, 7.20 kick, dump finesse)
    {"cruise": 1.0, "sprint": 0.84, "kick": 1.0, "stamina": -1.0, "regen": -0.84, "finesse": -1.0},
    # Slot 1: Iron-Tank Cannon Fixo (0.125 cruise, 7.20 kick, 1.25 max stamina tank, dump finesse)
    {"cruise": 1.0, "sprint": -1.0, "kick": 1.0, "stamina": 1.0, "regen": -1.0, "finesse": -1.0},
    # Slot 2: Tank Curva Pivot (0.125 cruise, 7.20 kick, 1.00 stamina tank, 0.65 spin)
    {"cruise": 1.0, "sprint": -1.0, "kick": 1.0, "stamina": 0.0, "regen": -1.0, "finesse": 0.0},
    # Slot 3: Endurance Curva Finisher Top (0.125 cruise, 7.20 kick, 1.00 stamina tank, 0.65 spin)
    {"cruise": 1.0, "sprint": -1.0, "kick": 1.0, "stamina": 0.0, "regen": -1.0, "finesse": 0.0},
    # Slot 4: Curva Finisher Bot (0.125 cruise, 7.20 kick, 0.88 stamina, 0.86 spin @ 0.082 cost)
    {"cruise": 1.0, "sprint": -1.0, "kick": 1.0, "stamina": -0.6, "regen": -1.0, "finesse": 0.6},
]

INV_SQRT2 = 0.7071067811865475
TAN_67_5 = 2.414213562373095  # sqrt(2) + 1

_sqrt = math.sqrt
_hypot = math.hypot

# Precomputed base player kinematics tables for t = 0..65 ticks (at 0.100 accel)
MAX_PRED_TICKS = 65
TRAJ_TICKS = 64
DRIFT_FACTOR = [0.0] * (MAX_PRED_TICKS + 1)
REACH_RADIUS = [0.0] * (MAX_PRED_TICKS + 1)
_d = 1.0
for _t in range(1, MAX_PRED_TICKS + 1):
    _d *= PLAYER_DAMPING
    DRIFT_FACTOR[_t] = (1.0 - _d) * INV_ONE_MINUS_DAMP * PLAYER_DAMPING
    REACH_RADIUS[_t] = BASE_MAX_PLAYER_SPEED * (_t - (1.0 - _d) * INV_ONE_MINUS_DAMP)

SHOT_CURVE_CANDS = (0, -45, 45, -80, 80, -100, 100)
STD_CURVE_CANDS = (-100, 100, -60, 60)
PASS_CURVE_CANDS = (0, -55, 55, -90, 90)


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def steer_to_point(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    arrive_tau: float,
    stam_ratio: float,
    stamina_abs: float,
    cruise_accel: float,
    sprint_mult: float,
    want_sprint: bool,
    idle_deadband: float,
    _sqrt=_sqrt,
) -> int:
    """O(1) exact attribute-aware 8-way PD steering controller."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    v2 = pvx * pvx + pvy * pvy

    if idle_deadband > 0.0 and d2 <= idle_deadband * idle_deadband and v2 < 0.48:
        return NONE
    if d2 < 1.69 and v2 < 0.025:
        return NONE

    can_sprint = want_sprint and (stamina_abs > 0.06) and (d2 > 100.0 or (arrive_tau <= 2.4 and d2 > 25.0))
    accel = cruise_accel * (0.65 + 0.35 * stam_ratio)
    if can_sprint:
        accel *= sprint_mult
    max_speed = accel * INV_ONE_MINUS_DAMP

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

    tax = vdx * INV_PLAYER_DAMPING - pvx
    tay = vdy * INV_PLAYER_DAMPING - pvy
    atx = tax if tax >= 0.0 else -tax
    aty = tay if tay >= 0.0 else -tay

    half_acc = 0.5 * accel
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


def predict_ball_trajectory(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    bomega: float,
    br: float,
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
    ticks: int = TRAJ_TICKS,
    _bdamp: float = BALL_DAMPING,
    _rest: float = BALL_WALL_RESTITUTION,
    _magnus: float = MAGNUS_COEF,
    _sdamp: float = SPIN_DAMPING,
    _wret: float = WALL_SPIN_RETENTION,
    _weng: float = WALL_ENGLISH_COEF,
    _hypot=_hypot,
) -> list[tuple[float, float, float, float]]:
    """Simulate ball forward with exact 2D Magnus curve, wall english, and damping."""
    traj: list[tuple[float, float, float, float]] = [(bx, by, bvx, bvy)]
    x, y, vx, vy = bx, by, bvx, bvy
    max_x = pitch_hw - br
    neg_max_x = -max_x
    max_y = pitch_hh - br
    neg_max_y = -max_y
    goal_open_y = goal_hh - br * 0.5
    neg_goal_open_y = -goal_open_y
    append = traj.append

    if -1e-4 < bomega < 1e-4:
        for _ in range(ticks):
            x += vx
            y += vy
            if y > max_y:
                y = max_y
                if vy > 0.0:
                    vy = -vy * _rest
            elif y < neg_max_y:
                y = neg_max_y
                if vy < 0.0:
                    vy = -vy * _rest
            if y > goal_open_y or y < neg_goal_open_y:
                if x > max_x:
                    x = max_x
                    if vx > 0.0:
                        vx = -vx * _rest
                elif x < neg_max_x:
                    x = neg_max_x
                    if vx < 0.0:
                        vx = -vx * _rest
            vx *= _bdamp
            vy *= _bdamp
            append((x, y, vx, vy))
        return traj

    om = bomega
    for _ in range(ticks):
        if om != 0.0:
            m_om = _magnus * om
            nvx = vx - m_om * vy
            nvy = vy + m_om * vx
            vx, vy = nvx, nvy
        x += vx
        y += vy

        if y > max_y:
            y = max_y
            if vy > 0.0:
                if om != 0.0:
                    spd = _hypot(vx, vy)
                    vy = -vy * _rest
                    vx += _weng * om * spd
                    om *= _wret
                else:
                    vy = -vy * _rest
        elif y < neg_max_y:
            y = neg_max_y
            if vy < 0.0:
                if om != 0.0:
                    spd = _hypot(vx, vy)
                    vy = -vy * _rest
                    vx -= _weng * om * spd
                    om *= _wret
                else:
                    vy = -vy * _rest

        if y > goal_open_y or y < neg_goal_open_y:
            if x > max_x:
                x = max_x
                if vx > 0.0:
                    if om != 0.0:
                        spd = _hypot(vx, vy)
                        vx = -vx * _rest
                        vy -= _weng * om * spd
                        om *= _wret
                    else:
                        vx = -vx * _rest
            elif x < neg_max_x:
                x = neg_max_x
                if vx < 0.0:
                    if om != 0.0:
                        spd = _hypot(vx, vy)
                        vx = -vx * _rest
                        vy += _weng * om * spd
                        om *= _wret
                    else:
                        vx = -vx * _rest

        vx *= _bdamp
        vy *= _bdamp
        if om != 0.0:
            om *= _sdamp
            if -1e-5 < om < 1e-5:
                om = 0.0
        append((x, y, vx, vy))
    return traj


def compute_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    traj: list[tuple[float, float, float, float]],
    reach_bonus: float,
    accel_scale: float,
    _drift=DRIFT_FACTOR,
    _reach=REACH_RADIUS,
    _hypot=_hypot,
) -> tuple[int, float, float, float, float]:
    """Coarse-to-fine (step 4 -> refine) earliest tick t where player can reach traj[t]."""
    n = len(traj)
    b0x, b0y, b0vx, b0vy = traj[0]
    dx0 = b0x - px
    dy0 = b0y - py
    if dx0 * dx0 + dy0 * dy0 <= reach_bonus * reach_bonus:
        return 0, b0x, b0y, b0vx, b0vy

    for t in range(4, n, 4):
        bx, by, bvx, bvy = traj[t]
        df = _drift[t]
        ex = bx - (px + pvx * df)
        ey = by - (py + pvy * df)
        r = _reach[t] * accel_scale + reach_bonus
        if ex * ex + ey * ey <= r * r:
            for tm in range(t - 3, t):
                bmx, bmy, bmvx, bmvy = traj[tm]
                dfm = _drift[tm]
                emx = bmx - (px + pvx * dfm)
                emy = bmy - (py + pvy * dfm)
                rm = _reach[tm] * accel_scale + reach_bonus
                if emx * emx + emy * emy <= rm * rm:
                    return tm, bmx, bmy, bmvx, bmvy
            return t, bx, by, bvx, bvy

    # Check tail ticks if n-1 wasn't a multiple of 4
    rem_start = ((n - 1) // 4) * 4 + 1
    for tm in range(rem_start, n):
        bmx, bmy, bmvx, bmvy = traj[tm]
        dfm = _drift[tm]
        emx = bmx - (px + pvx * dfm)
        emy = bmy - (py + pvy * dfm)
        rm = _reach[tm] * accel_scale + reach_bonus
        if emx * emx + emy * emy <= rm * rm:
            return tm, bmx, bmy, bmvx, bmvy

    last_x, last_y, last_vx, last_vy = traj[-1]
    dist = _hypot(last_x - px, last_y - py)
    est = int(dist / (2.25 * accel_scale if 2.25 * accel_scale > 1.3 else 1.3)) + 4
    return (n if n > est else est), last_x, last_y, last_vx, last_vy


def compute_opp_tti_capped(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    traj: list[tuple[float, float, float, float]],
    reach_bonus: float,
    accel_scale: float,
    cap_t: int,
    _drift=DRIFT_FACTOR,
    _reach=REACH_RADIUS,
) -> int:
    """Fast early-exit opponent TTI capped at cap_t."""
    b0x, b0y, _, _ = traj[0]
    dx0 = b0x - px
    dy0 = b0y - py
    if dx0 * dx0 + dy0 * dy0 <= reach_bonus * reach_bonus:
        return 0
    lim = len(traj)
    if cap_t < lim:
        lim = cap_t
    for t in range(4, lim, 4):
        bx, by, _, _ = traj[t]
        df = _drift[t]
        ex = bx - (px + pvx * df)
        ey = by - (py + pvy * df)
        r = _reach[t] * accel_scale + reach_bonus
        if ex * ex + ey * ey <= r * r:
            for tm in range(t - 3, t):
                bmx, bmy, _, _ = traj[tm]
                dfm = _drift[tm]
                emx = bmx - (px + pvx * dfm)
                emy = bmy - (py + pvy * dfm)
                rm = _reach[tm] * accel_scale + reach_bonus
                if emx * emx + emy * emy <= rm * rm:
                    return tm
            return t
    rem_start = ((lim - 1) // 4) * 4 + 1
    for tm in range(rem_start, lim):
        bmx, bmy, _, _ = traj[tm]
        dfm = _drift[tm]
        emx = bmx - (px + pvx * dfm)
        emy = bmy - (py + pvy * dfm)
        rm = _reach[tm] * accel_scale + reach_bonus
        if emx * emx + emy * emy <= rm * rm:
            return tm
    return cap_t


def compute_eff_omega(
    carry_omega: float,
    curve_int: int,
    rem_stam_after_kick: float,
    max_spin: float,
    curve_cost_mult: float,
) -> float:
    """Exact mirror of Rust Stage 2 curve spin resolution with stamina priority deduction."""
    base = carry_omega * KICK_SPIN_CARRYOVER
    if curve_int == 0:
        return clamp(base, -1.0, 1.0)
    req_mag = (curve_int if curve_int > 0 else -curve_int) * 0.01
    eff_cost = MAX_CURVE_STAM_COST * curve_cost_mult
    if eff_cost > 1e-6:
        affordable = rem_stam_after_kick / eff_cost
        if affordable < 0.0:
            affordable = 0.0
        elif affordable > 1.0:
            affordable = 1.0
        actual_mag = req_mag if req_mag < affordable else affordable
    else:
        actual_mag = req_mag
    delta = actual_mag * max_spin
    if curve_int < 0:
        delta = -delta
    res = base + delta
    return -1.0 if res < -1.0 else (1.0 if res > 1.0 else res)


def ray_crosses_x_curved(
    x0: float,
    y0: float,
    vx: float,
    vy: float,
    omega: float,
    target_x: float,
    pitch_hh: float,
    br: float = 10.0,
    max_ticks: int = 66,
    _hypot=_hypot,
) -> tuple[bool, float, int, float, float, float, float, float, float]:
    """Simulate curved ball (Magnus + wall english) to check if it crosses target_x.
    Also returns 3 arc sample points (s1x, s1y, s2x, s2y, s3x, s3y) for fast curved blockage checks."""
    going_right = target_x > x0
    if -1e-4 < omega < 1e-4:
        if (going_right and vx <= 0.1) or ((not going_right) and vx >= -0.1):
            return False, y0, max_ticks, x0, y0, x0, y0, x0, y0
    x, y, cvx, cvy, om = x0, y0, vx, vy, omega
    max_y = pitch_hh - br
    neg_max_y = -max_y
    s1x = s2x = s3x = x0
    s1y = s2y = s3y = y0

    for t in range(1, max_ticks + 1):
        if om != 0.0:
            m_om = MAGNUS_COEF * om
            nvx = cvx - m_om * cvy
            nvy = cvy + m_om * cvx
            cvx, cvy = nvx, nvy
        x += cvx
        y += cvy
        if y > max_y:
            y = max_y
            if cvy > 0.0:
                if om != 0.0:
                    spd = _hypot(cvx, cvy)
                    cvy = -cvy * BALL_WALL_RESTITUTION
                    cvx += WALL_ENGLISH_COEF * om * spd
                    om *= WALL_SPIN_RETENTION
                else:
                    cvy = -cvy * BALL_WALL_RESTITUTION
        elif y < neg_max_y:
            y = neg_max_y
            if cvy < 0.0:
                if om != 0.0:
                    spd = _hypot(cvx, cvy)
                    cvy = -cvy * BALL_WALL_RESTITUTION
                    cvx -= WALL_ENGLISH_COEF * om * spd
                    om *= WALL_SPIN_RETENTION
                else:
                    cvy = -cvy * BALL_WALL_RESTITUTION

        cvx *= BALL_DAMPING
        cvy *= BALL_DAMPING
        if om != 0.0:
            om *= SPIN_DAMPING

        if t == 8:
            s1x, s1y = x, y
        elif t == 18:
            s2x, s2y = x, y
        elif t == 30:
            s3x, s3y = x, y

        if (going_right and x >= target_x) or ((not going_right) and x <= target_x):
            if t < 8:
                s1x, s1y = (x0 + x) * 0.5, (y0 + y) * 0.5
                s2x, s2y = s1x, s1y
                s3x, s3y = x, y
            elif t < 18:
                s2x, s2y = (s1x + x) * 0.5, (s1y + y) * 0.5
                s3x, s3y = x, y
            elif t < 30:
                s3x, s3y = (s2x + x) * 0.5, (s2y + y) * 0.5
            return True, y, t, s1x, s1y, s2x, s2y, s3x, s3y
        if going_right and cvx < -0.5 and t > 12:
            break
    return False, y, max_ticks, s1x, s1y, s2x, s2y, s3x, s3y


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
    """Return True if post-kick velocity + spin sends ball dangerously toward own goal."""
    if vx_after >= -0.15 and abs(omega_after) < 0.15:
        return False
    if bx < -pitch_hw + 250.0 and vx_after < -1.0 and abs(by) < goal_hh + 85.0:
        return True
    if vx_after < -0.15:
        hits, y_cross, _, _, _, _, _, _, _ = ray_crosses_x_curved(
            bx, by, vx_after, vy_after, omega_after, -pitch_hw + 12.0, pitch_hh, 10.0, 58
        )
        return hits and abs(y_cross) <= goal_hh + 44.0
    return False


def lane_blocked_score(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opps_pred: list[tuple[float, float, float]],
    corridor_r: float = 24.0,
    skip_idx: int = -1,
    _sqrt=_sqrt,
) -> float:
    """Fast inlined blockage score using precomputed opponent predicted positions (pox, poy, r_slope)."""
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 1e-6:
        return 0.0
    inv_ab = 1.0 / ab_len_sq
    block = 0.0
    for idx, (pox, poy, r_slope) in enumerate(opps_pred):
        if idx == skip_idx:
            continue
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_ab
        if 0.04 < t < 0.98:
            dx = pox - (ax + abx * t)
            dy = poy - (ay + aby * t)
            d2 = dx * dx + dy * dy
            eff_r = corridor_r + t * r_slope
            if d2 < eff_r * eff_r:
                block += 1.0 - _sqrt(d2) / eff_r
    return block


def arc_blocked_score(
    ax: float,
    ay: float,
    s1x: float,
    s1y: float,
    s2x: float,
    s2y: float,
    s3x: float,
    s3y: float,
    gx: float,
    gy: float,
    opps_pred: list[tuple[float, float, float]],
    skip_idx: int,
    corridor_r: float = 21.0,
) -> float:
    """Piecewise-linear blockage along a curved shot arc (bends around Fixos/defenders)."""
    b = lane_blocked_score(ax, ay, s1x, s1y, opps_pred, corridor_r, skip_idx)
    if b > 1.2:
        return b
    b += lane_blocked_score(s1x, s1y, s2x, s2y, opps_pred, corridor_r, skip_idx)
    if b > 1.2:
        return b
    b += lane_blocked_score(s2x, s2y, s3x, s3y, opps_pred, corridor_r, skip_idx)
    if b > 1.2:
        return b
    b += lane_blocked_score(s3x, s3y, gx, gy, opps_pred, corridor_r, skip_idx)
    return b


def evaluate_curved_pass(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    ball_omega: float,
    nx: float,
    ny: float,
    k_str: float,
    rem_stam_after_kick: float,
    max_spin: float,
    curve_cost_mult: float,
    tx: float,
    ty: float,
    opps_pred: list[tuple[float, float, float]],
    pitch_hh: float,
    br: float,
    _hypot=_hypot,
    _sqrt=_sqrt,
) -> tuple[int, float]:
    """Choose best curve in PASS_CURVE_CANDS to bend a pass/cross to (tx, ty) around defenders."""
    vx0 = bvx + k_str * nx
    vy0 = bvy + k_str * ny
    v_mag = _hypot(vx0, vy0)
    if v_mag < 1.2:
        return 0, 999.0
    dist = _hypot(tx - bx, ty - by)
    sim_t = int(clamp(dist / max(2.8, v_mag * 0.88) + 5.0, 10.0, 36.0))
    max_y = pitch_hh - br
    neg_max_y = -max_y

    best_c = 0
    best_cost = 1e9
    best_min_d = 999.0

    for c in PASS_CURVE_CANDS:
        om = compute_eff_omega(ball_omega, c, rem_stam_after_kick, max_spin, curve_cost_mult)
        x, y, cvx, cvy = bx, by, vx0, vy0
        min_d2 = 1e18
        blk = 0.0
        for t in range(1, sim_t + 1):
            if om != 0.0:
                m_om = MAGNUS_COEF * om
                nvx = cvx - m_om * cvy
                nvy = cvy + m_om * cvx
                cvx, cvy = nvx, nvy
            x += cvx
            y += cvy
            if y > max_y:
                y = max_y
                if cvy > 0.0:
                    cvy = -cvy * BALL_WALL_RESTITUTION
                    if om != 0.0:
                        cvx += WALL_ENGLISH_COEF * om * _hypot(cvx, cvy)
                        om *= WALL_SPIN_RETENTION
            elif y < neg_max_y:
                y = neg_max_y
                if cvy < 0.0:
                    cvy = -cvy * BALL_WALL_RESTITUTION
                    if om != 0.0:
                        cvx -= WALL_ENGLISH_COEF * om * _hypot(cvx, cvy)
                        om *= WALL_SPIN_RETENTION
            cvx *= BALL_DAMPING
            cvy *= BALL_DAMPING
            if om != 0.0:
                om *= SPIN_DAMPING

            dx = tx - x
            dy = ty - y
            d2 = dx * dx + dy * dy
            if d2 < min_d2:
                min_d2 = d2
            # Check defender collision every 4 ticks
            if (t & 3) == 0 and blk < 1.5:
                for pox, poy, _ in opps_pred:
                    odx = pox - x
                    ody = poy - y
                    if odx * odx + ody * ody < 676.0:  # 26^2
                        blk += 0.65

        min_d = _sqrt(min_d2)
        cost = min_d + blk * 52.0 + (7.5 if c != 0 else 0.0)
        if cost < best_cost:
            best_cost = cost
            best_c = c
            best_min_d = min_d

    return best_c, best_min_d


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

    u_par = _sqrt(max(0.01, 1.0 - u_perp_mag * u_perp_mag))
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
    protect_mode: bool = False,
) -> tuple[float, float]:
    """Futsal Portero angle-bisector position cutting the shooting triangle + curve anticipation."""
    p1x, p1y = -pitch_hw, -goal_hh + 10.0
    p2x, p2y = -pitch_hw, goal_hh - 10.0
    d1x, d1y = p1x - bx, p1y - by
    d2x, d2y = p2x - bx, p2y - by
    l1 = max(1.0, _hypot(d1x, d1y))
    l2 = max(1.0, _hypot(d2x, d2y))
    bis_x = d1x / l1 + d2x / l2
    bis_y = d1y / l1 + d2y / l2
    bl = max(1e-4, _hypot(bis_x, bis_y))
    bis_x /= bl
    bis_y /= bl

    ball_dist = _hypot(bx + pitch_hw, by)
    if bx < -260.0:
        max_d = 38.0 if protect_mode else 48.0
        depth = clamp(21.0 + (ball_dist - 110.0) * 0.074, 18.0, max_d)
    else:
        max_d = 52.0 if protect_mode else 68.0
        depth = clamp(28.0 + (ball_dist - 240.0) * 0.054, 24.0, max_d)

    if bvx < -3.5:
        depth = max(15.0, depth - 15.0)
    elif bvx < -1.8:
        depth = max(17.0, depth - 11.0)

    target_x = -pitch_hw + depth
    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    # Anticipate Magnus bend on incoming spinning ball
    curve_shift = 0.0
    if bvx < -0.8 and abs(bomega) > 0.10:
        curve_shift = 0.015 * bomega * bvx * 18.0
    target_y = clamp(target_y + bvy * 4.8 + curve_shift, -goal_hh + 15.5, goal_hh - 15.5)
    return target_x, target_y


def best_goal_shot(
    ix: float,
    iy: float,
    opps_pred: list[tuple[float, float, float]],
    opp_gk: tuple[float, float, float, float, float],
    opp_gk_idx: int,
    pitch_hw: float,
    safe_goal_y: float,
    shooter_power_speed: float,
    opp_gk_speed_scale: float,
    rebound_bias: bool = False,
) -> tuple[float, float, float]:
    """Scan 5 post-safe goal-mouth targets accounting for custom POWER speed and inferred opp_gk mobility."""
    c_far = safe_goal_y - 5.2
    c_mid = safe_goal_y * 0.56
    cands = (-c_far, -c_mid, 0.0, c_mid, c_far)

    gk_y = opp_gk[1]
    gk_vy = opp_gk[3]
    gk_stam_r = opp_gk[4]
    gk_mobility = opp_gk_speed_scale * (0.65 + 0.35 * gk_stam_r) * (1.08 if gk_stam_r > 0.40 else 1.0)

    dist_to_goal = pitch_hw - ix
    if dist_to_goal < 35.0:
        dist_to_goal = 35.0
    denom = shooter_power_speed * 0.90
    if denom < 4.2:
        denom = 4.2
    t_flight = int(clamp(dist_to_goal / denom, 3.0, 55.0))
    pred_gk_y = clamp(gk_y + gk_vy * DRIFT_FACTOR[t_flight if t_flight < 14 else 14], -safe_goal_y, safe_goal_y)
    gk_reach = REACH_RADIUS[t_flight if t_flight < MAX_PRED_TICKS else MAX_PRED_TICKS] * 0.68 * gk_mobility + 18.0

    best_y = 0.0
    best_cost = 1e9
    best_blk = 1e9
    best_margin = -999.0
    inv_sgy = 1.0 / (safe_goal_y if safe_goal_y > 1.0 else 1.0)

    for cy in cands:
        blk = lane_blocked_score(ix, iy, pitch_hw, cy, opps_pred, 22.0, opp_gk_idx)
        gk_dist = abs(cy - pred_gk_y)
        margin = gk_dist - gk_reach
        gk_pen = ((72.0 - gk_dist) / 72.0) * 1.04 if gk_dist < 72.0 else 0.0
        unsaveable_bonus = -0.60 if margin > 5.0 else 0.0
        corner_bonus = -0.15 * (abs(cy) * inv_sgy)
        far_post_reb = -0.18 if (rebound_bias and iy * cy < 0.0 and abs(cy) > 25.0) else 0.0
        cost = blk + gk_pen + corner_bonus + unsaveable_bonus + far_post_reb
        if cost < best_cost:
            best_cost = cost
            best_y = cy
            best_blk = blk
            best_margin = margin

    return best_y, best_blk, best_margin


def find_bank_pass_point(
    bx: float,
    by: float,
    tx: float,
    ty: float,
    opps_pred: list[tuple[float, float, float]],
    pitch_hh: float,
    br: float,
) -> tuple[float, float, float] | None:
    """1-bounce indoor wall bank pass off top/bottom wall (exact 0.5 restitution)."""
    max_y = pitch_hh - br
    best = None
    best_blk = 0.45

    for wall_y in (-max_y, max_y):
        d1 = abs(wall_y - by)
        d2 = abs(wall_y - ty)
        if d1 < 24.0 or d2 < 24.0 or (d1 + d2) > 440.0:
            continue
        frac = d1 / (d1 + 2.0 * d2)
        wx = bx + (tx - bx) * frac
        blk1 = lane_blocked_score(bx, by, wx, wall_y, opps_pred, 21.0)
        if blk1 >= best_blk:
            continue
        blk2 = lane_blocked_score(wx, wall_y, tx, ty, opps_pred, 21.0)
        tot = blk1 + blk2
        if tot < best_blk:
            best_blk = tot
            best = (wx, wall_y, tot)
    return best


class MatchMemory:
    __slots__ = (
        "gk_slot",
        "primary_slot",
        "fixo_slot",
        "last_tick",
        "last_phase",
        "kickoff_count",
        "kickoff_ticks",
        "post_kickoff_ticks",
        "post_kickoff_routine",
        "camp_ticks",
        "opp_max_stam",
        "opp_peak_spd_sq",
        "opp_peak_spd",
        "own_attrs_cached",
    )

    def __init__(self, team_size: int = 5) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 3 if team_size >= 4 else 1
        self.fixo_slot: int = 1
        self.last_tick: int = -1
        self.last_phase: int = -1
        self.kickoff_count: int = 0
        self.kickoff_ticks: int = 0
        self.post_kickoff_ticks: int = 0
        self.post_kickoff_routine: int = 0
        self.camp_ticks: int = 0
        self.opp_max_stam: list[float] = [1.0] * team_size
        self.opp_peak_spd_sq: list[float] = [6.25] * team_size
        self.opp_peak_spd: list[float] = [2.5] * team_size
        # (cruise, sprint_mult, max_kick, max_stam, regen_max, max_spin, curve_cost_mult)
        self.own_attrs_cached: list[tuple[float, float, float, float, float, float, float]] | None = None


class CurvaTempoBot:
    def __init__(self) -> None:
        self.team: int = 0
        self.team_size: int = 5
        self.pitch_hw: float = 750.0
        self.pitch_hh: float = 320.0
        self.goal_hh: float = 105.0
        self.kick_margin: float = 4.0
        self.curve_shots: bool = True
        self.player_stats: bool = True
        self.memories: dict[int, MatchMemory] = {}

    def on_init(self, msg: dict) -> dict:
        self.team = int(msg["team"])
        self.team_size = int(msg["teamSize"])
        self.pitch_hw = float(msg["pitchHalfWidth"])
        self.pitch_hh = float(msg.get("pitchHalfHeight", 320.0))
        self.goal_hh = float(msg["goalHalfHeight"])
        self.kick_margin = float(msg["kickMargin"])
        self.curve_shots = bool(msg.get("curveShotsEnabled", True))
        self.player_stats = bool(msg.get("playerStatsEnabled", True))
        self.memories.clear()
        return {
            "type": "ready",
            "teamName": "CurvaTempoFC",
            "roster": ROSTER[: self.team_size],
        }

    def on_reset_matches(self, msg: dict) -> None:
        for mid in msg.get("matchIds", []):
            self.memories.pop(int(mid), None)

    def _get_mem(self, match_id: int, tick: int) -> MatchMemory:
        mem = self.memories.get(match_id)
        if mem is None or tick < mem.last_tick:
            mem = MatchMemory(self.team_size)
            self.memories[match_id] = mem
        mem.last_tick = tick
        return mem

    def act_for_match(self, state: dict) -> tuple[list[int], list[int]]:
        team = self.team
        team_size = self.team_size
        pitch_hw = self.pitch_hw
        pitch_hh = self.pitch_hh
        goal_hh = self.goal_hh
        kick_margin = self.kick_margin
        attack_dir = 1.0 if team == 0 else -1.0

        match_id = int(state["matchId"])
        tick = int(state.get("tick", 0))
        phase = int(state.get("phase", 2))
        mem = self._get_mem(match_id, tick)

        # =========================================================
        # SCORELINE & CLOCK-ADAPTIVE GAME-STATE MANAGER
        # =========================================================
        scores = state.get("scores")
        score_diff = 0
        if scores is not None:
            if isinstance(scores, (list, tuple)):
                score_diff = int(scores[team]) - int(scores[1 - team])
            elif isinstance(scores, dict):
                score_diff = int(scores.get("red" if team == 0 else "blue", 0)) - int(
                    scores.get("blue" if team == 0 else "red", 0)
                )
        rem_ticks = MATCH_TICKS - tick
        if rem_ticks < 0:
            rem_ticks = 0

        lockdown_late = (score_diff >= 1) and (rem_ticks < 2400)
        protect_lead = (score_diff >= 1) and (rem_ticks < 4800 or score_diff >= 2)
        chase_trail = (score_diff <= -1) and (rem_ticks < 5400)
        desperate_chase = (score_diff <= -1) and (rem_ticks < 2400)

        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy
        # Mirror ballOmega when flipping X for Blue!
        raw_omega = float(state.get("ballOmega", 0.0))
        bomega = raw_omega * attack_dir
        bspeed = _hypot(bvx, bvy)

        if bx > 280.0:
            mem.camp_ticks += 1
        else:
            mem.camp_ticks = 0

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.3
        aim_corner_y = safe_goal_y - 4.0

        players = state["players"]
        own_base = 0 if team == 0 else team_size
        opp_base = team_size if team == 0 else 0

        # Cache own custom 6-stat attributes once per match
        own_attrs = mem.own_attrs_cached
        if own_attrs is None:
            own_attrs = []
            for i in range(team_size):
                p = players[own_base + i]
                a = p.get("attributes")
                if a is not None:
                    own_attrs.append(
                        (
                            float(a.get("cruiseAccel", BASE_PLAYER_ACCEL)),
                            float(a.get("sprintMult", BASE_SPRINT_MULT)),
                            float(a.get("maxKickStrength", BASE_KICK_STRENGTH)),
                            float(a.get("maxStamina", p.get("maxStamina", 1.0))),
                            float(a.get("staminaRegenMax", BASE_REGEN_MAX)),
                            float(a.get("maxSpinImpulse", BASE_MAX_SPIN)),
                            float(a.get("curveStaminaCostMult", 1.0)),
                        )
                    )
                else:
                    own_attrs.append(
                        (
                            BASE_PLAYER_ACCEL,
                            BASE_SPRINT_MULT,
                            BASE_KICK_STRENGTH,
                            float(p.get("maxStamina", 1.0)),
                            BASE_REGEN_MAX,
                            BASE_MAX_SPIN,
                            1.0,
                        )
                    )
            mem.own_attrs_cached = own_attrs

        # mates: (x, y, vx, vy, radius, kick_cd, stam_abs, stam_ratio)
        mates: list[tuple[float, float, float, float, float, int, float, float]] = []
        own_stam_sum = 0.0
        for i in range(team_size):
            p = players[own_base + i]
            stam_abs = float(p.get("stamina", 1.0))
            max_st = own_attrs[i][3]
            stam_r = stam_abs / max_st if max_st > 1e-6 else 1.0
            if stam_r > 1.0:
                stam_r = 1.0
            elif stam_r < 0.0:
                stam_r = 0.0
            own_stam_sum += stam_r
            mates.append(
                (
                    p["x"] * attack_dir,
                    p["y"],
                    p["vx"] * attack_dir,
                    p["vy"],
                    p["radius"],
                    int(p["kickCooldown"]),
                    stam_abs,
                    stam_r,
                )
            )

        # opps: (x, y, vx, vy, inferred_stam_ratio) + precomputed opps_pred
        opps: list[tuple[float, float, float, float, float]] = []
        opps_pred: list[tuple[float, float, float]] = []
        opp_max_stam = mem.opp_max_stam
        opp_peak_spd_sq = mem.opp_peak_spd_sq
        opp_peak_spd = mem.opp_peak_spd
        opp_stam_sum = 0.0
        opp_gk_idx = 0
        best_ogk_d2 = 1e18
        danger_opp = (pitch_hw, 0.0, 0.0, 0.0, 1.0)
        best_danger_sc = 1e18
        opp_ball_d2_min = 1e18

        for i in range(team_size):
            p = players[opp_base + i]
            ox = p["x"] * attack_dir
            oy = p["y"]
            ovx = p["vx"] * attack_dir
            ovy = p["vy"]
            ostam = float(p.get("stamina", 1.0))
            if tick <= 1:
                opp_max_stam[i] = ostam if ostam > 0.80 else 0.80
            elif ostam > opp_max_stam[i]:
                opp_max_stam[i] = ostam
            ostam_r = ostam / opp_max_stam[i]
            if ostam_r > 1.0:
                ostam_r = 1.0
            elif ostam_r < 0.0:
                ostam_r = 0.0
            opp_stam_sum += ostam_r
            spd_sq = ovx * ovx + ovy * ovy
            if spd_sq > opp_peak_spd_sq[i]:
                opp_peak_spd_sq[i] = spd_sq
                opp_peak_spd[i] = _sqrt(spd_sq)
            otup = (ox, oy, ovx, ovy, ostam_r)
            opps.append(otup)
            opps_pred.append((ox + ovx * 4.5, oy + ovy * 4.5, 16.0 + 7.5 * ostam_r))

            ogk_d2 = (ox - pitch_hw) * (ox - pitch_hw) + oy * oy
            if ogk_d2 < best_ogk_d2:
                best_ogk_d2 = ogk_d2
                opp_gk_idx = i
            dsc = ox + (oy if oy >= 0.0 else -oy) * 0.25
            if dsc < best_danger_sc:
                best_danger_sc = dsc
                danger_opp = otup
            bd2 = (ox - bx) * (ox - bx) + (oy - by) * (oy - by)
            if bd2 < opp_ball_d2_min:
                opp_ball_d2_min = bd2

        opp_ball_dist = _sqrt(opp_ball_d2_min) if opp_ball_d2_min < 1e17 else 999.0
        opp_gk = opps[opp_gk_idx]
        opp_gk_spd_scale = clamp(opp_peak_spd[opp_gk_idx] * 0.2962963, 0.90, 1.45)

        inv_ts = 1.0 / team_size
        own_avg_stam = own_stam_sum * inv_ts
        opp_avg_stam = opp_stam_sum * inv_ts
        stam_adv = own_avg_stam - opp_avg_stam

        fatigue_exploit = (stam_adv > 0.12) and (own_avg_stam > 0.54) and (not protect_lead)
        recovery_conserve = (own_avg_stam < 0.46) and (score_diff >= 0) and (not chase_trail)

        top_s = 0.0
        top_n = 0
        bot_s = 0.0
        bot_n = 0
        for i in range(team_size):
            if i == opp_gk_idx:
                continue
            if opps[i][1] < 0.0:
                top_s += opps[i][4]
                top_n += 1
            else:
                bot_s += opps[i][4]
                bot_n += 1
        top_opp_stam = (top_s / top_n) if top_n else 1.0
        bot_opp_stam = (bot_s / bot_n) if bot_n else 1.0
        fatigued_flank = -1.0 if (top_opp_stam + 0.10 < bot_opp_stam) else (1.0 if (bot_opp_stam + 0.10 < top_opp_stam) else 0.0)

        # Kickoff phase tracking (phase 0=KickoffRed, 1=KickoffBlue, 2=Playing)
        our_kickoff = (phase == 0 and team == 0) or (phase == 1 and team == 1)
        opp_kickoff = (phase == 1 and team == 0) or (phase == 0 and team == 1)
        if our_kickoff:
            if mem.last_phase != phase:
                mem.kickoff_count += 1
                mem.kickoff_ticks = 0
                if mem.kickoff_count > 1 and fatigued_flank != 0.0:
                    mem.post_kickoff_routine = 0 if fatigued_flank < 0.0 else 1
                else:
                    p0_y = float(players[own_base]["y"])
                    mem.post_kickoff_routine = (
                        mem.kickoff_count + match_id + int(abs(raw_by * 10.0) + abs(p0_y))
                    ) % 3
            else:
                mem.kickoff_ticks += 1
            mem.post_kickoff_ticks = 0
        else:
            if mem.last_phase == (0 if team == 0 else 1) and phase == 2:
                mem.post_kickoff_ticks = 22
            elif mem.post_kickoff_ticks > 0:
                mem.post_kickoff_ticks -= 1
            mem.kickoff_ticks = 0
        mem.last_phase = phase

        # Exact 2D Magnus + Wall-English ball trajectory
        traj = predict_ball_trajectory(bx, by, bvx, bvy, bomega, br, pitch_hw, pitch_hh, goal_hh, TRAJ_TICKS)

        # Attribute-aware TTI computation
        mate_tti = []
        best_mate_tti = 99
        for i in range(team_size):
            m = mates[i]
            r = m[7]
            a_scale = (own_attrs[i][0] * 10.0) * (0.65 + 0.35 * r) * (1.06 if r > 0.65 else 1.0)
            mt = compute_tti(m[0], m[1], m[2], m[3], traj, m[4] + br + 2.0, a_scale)
            mate_tti.append(mt)
            if mt[0] < best_mate_tti:
                best_mate_tti = mt[0]

        best_opp_tti = 99
        opp_cap = best_mate_tti + 14
        if opp_cap > TRAJ_TICKS:
            opp_cap = TRAJ_TICKS
        for i in range(team_size):
            o = opps[i]
            o_spd_fac = opp_peak_spd[i] * 0.3125
            if o_spd_fac < 0.92:
                o_spd_fac = 0.92
            elif o_spd_fac > 1.25:
                o_spd_fac = 1.25
            cap_now = best_opp_tti if best_opp_tti < opp_cap else opp_cap
            ot = compute_opp_tti_capped(o[0], o[1], o[2], o[3], traj, 15.0 + br + 2.0, o_spd_fac * (0.65 + 0.35 * o[4]), cap_now)
            if ot < best_opp_tti:
                best_opp_tti = ot

        we_have_control = best_mate_tti <= best_opp_tti + 2

        # Detect incoming shot on our goal (now Magnus-curve exact!)
        shot_threat = False
        shot_t = 99
        if bvx < -0.15 or bx < -150.0 or (abs(bomega) > 0.15 and bx < 100.0):
            neg_hw_36 = -pitch_hw + 36.0
            ghh_36 = goal_hh + 36.0
            for t in range(1, len(traj)):
                tx_b, ty_b, tvx_b, _ = traj[t]
                if tx_b <= neg_hw_36 and tvx_b < -0.15 and -ghh_36 <= ty_b <= ghh_36:
                    shot_threat = True
                    shot_t = t
                    break

        attack_shot_live = (bvx > 1.50) and (bx > 130.0) and (abs(by) < goal_hh + 148.0)

        # =========================================================
        # STAT-AWARE 1-2-1 DIAMOND ROLE ASSIGNMENT
        # =========================================================
        best_gk = 0
        best_gk_score = 1e18
        gk_ref_x = -pitch_hw + 35.0
        for i in range(team_size):
            sc = _hypot(mates[i][0] - gk_ref_x, mates[i][1] * 1.15)
            if i == mem.gk_slot:
                sc -= 175.0
            if i == 0:
                sc -= 140.0
            if sc < best_gk_score:
                best_gk_score = sc
                best_gk = i
        mem.gk_slot = best_gk

        outfield = [i for i in range(team_size) if i != best_gk]

        prim_hyst = 1.4 if (bvx > 2.2 and bx > 100.0) else 2.5
        best_prim = outfield[0] if outfield else 0
        best_prim_score = 1e18
        for i in outfield:
            tti = mate_tti[i][0]
            mx = mates[i][0]
            sc = float(tti) + (3.8 if mx > bx + 20.0 else 0.0) + (1.0 - mates[i][7]) * 1.5
            if bx > 160.0 and own_attrs[i][2] > 6.0:
                sc -= 1.6
            if bx > 200.0 and own_attrs[i][5] >= 0.75:
                sc -= 0.7  # Prefer high-finesse finisher in shooting zone
            if i == mem.primary_slot:
                sc -= prim_hyst
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        fixo_slot = -1
        if others:
            fixo_anchor_x = clamp(bx - 215.0, -pitch_hw + 145.0, 120.0)
            fixo_anchor_y = clamp(by * 0.42, -120.0, 120.0)
            best_f_sc = 1e18
            for i in others:
                fsc = _hypot(mates[i][0] - fixo_anchor_x, mates[i][1] - fixo_anchor_y)
                if i == mem.fixo_slot:
                    fsc -= 36.0
                if own_attrs[i][3] > 1.05:
                    fsc -= 75.0
                if i == 1:
                    fsc -= 25.0
                if fsc < best_f_sc:
                    best_f_sc = fsc
                    fixo_slot = i
            mem.fixo_slot = fixo_slot
            others = [i for i in others if i != fixo_slot]

        ala_top = -1
        ala_bot = -1
        if len(others) >= 2:
            if mates[others[0]][1] <= mates[others[1]][1]:
                ala_top, ala_bot = others[0], others[1]
            else:
                ala_top, ala_bot = others[1], others[0]
        elif len(others) == 1:
            ala_top = others[0]

        is_kickoff = our_kickoff or opp_kickoff or (abs(bx) < 1.5 and abs(by) < 1.5 and bspeed < 0.1)
        in_attack_corner = (bx > pitch_hw - 185.0) and (abs(by) > goal_hh + 8.0)

        trap_active = (
            (not we_have_control)
            and (bx < (180.0 if chase_trail else 120.0))
            and (bx > -pitch_hw + 155.0)
            and (abs(by) > 155.0)
            and (opp_ball_dist < 58.0)
        )

        box_crashers = 0
        if bx > 350.0:
            for i in outfield:
                if i != best_prim and mates[i][0] > 450.0 and abs(mates[i][1]) < goal_hh + 75.0:
                    box_crashers += 1
        rebound_ready = (box_crashers >= 1) and (bx > 350.0)

        # =========================================================
        # FAST PASS, CURVED THROUGH-BALL, CUTBACK & BANK-PASS FINDER
        # =========================================================
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        pass_target_dist = 300.0
        best_pass_val = 0.0
        cross_box_tapin = False
        is_bank_pass = False

        prim_base_kick = own_attrs[best_prim][2]
        prim_max_spin = own_attrs[best_prim][5]
        prim_stam_r = mates[best_prim][7]
        prim_kick_fat = 0.70 + 0.30 * prim_stam_r

        if bx > -pitch_hw * 0.72 and not opp_kickoff:
            min_dx = -180.0 if in_attack_corner else (-45.0 if bx > 480.0 else (-20.0 if bx > 340.0 else 45.0))
            min_mx = bx + min_dx
            # High-finesse passers can bend through-balls around partially blocking defenders
            max_pass_blk = 0.78 if prim_max_spin >= 0.75 else 0.56
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _, _, mstam_r = mates[i]
                if mx < min_mx:
                    continue
                rdx = mx - bx
                rdy = my - by
                rd2 = rdx * rdx + rdy * rdy
                if rd2 < 6084.0 or rd2 > 435600.0:  # 78^2 .. 660^2
                    continue
                raw_dist = _sqrt(rd2)

                pass_mult = MULT_MEDIUM if raw_dist < (330.0 if prim_base_kick >= 6.4 else 235.0) else MULT_STANDARD
                est_speed = prim_base_kick * pass_mult * prim_kick_fat * 0.90
                if est_speed < 2.8:
                    est_speed = 2.8
                t_lead = clamp(raw_dist / est_speed, 2.8, 15.5)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 32.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 32.0, pitch_hh - 32.0)

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps_pred, 22.5)
                used_bank = False
                aim_pt = (lead_x, lead_y)

                if blk >= max_pass_blk:
                    if raw_dist < 490.0 and lead_x > bx + 65.0:
                        bank = find_bank_pass_point(bx, by, lead_x, lead_y, opps_pred, pitch_hh, br)
                        if bank is not None:
                            aim_pt = (bank[0], bank[1])
                            blk = bank[2] + 0.14
                            used_bank = True
                        else:
                            continue
                    else:
                        continue

                gb1 = lane_blocked_score(lead_x, lead_y, pitch_hw, -aim_corner_y, opps_pred, 22.0, opp_gk_idx)
                gb2 = lane_blocked_score(lead_x, lead_y, pitch_hw, aim_corner_y, opps_pred, 22.0, opp_gk_idx)
                min_gblk = gb1 if gb1 < gb2 else gb2

                recv_d2 = 90000.0
                for ox, oy, _, _, _ in opps:
                    dd = (ox - lead_x) * (ox - lead_x) + (oy - lead_y) * (oy - lead_y)
                    if dd < recv_d2:
                        recv_d2 = dd
                recv_space = _sqrt(recv_d2)
                space_bonus = (recv_space if recv_space < 150.0 else 150.0) * 0.0095

                flank_fatigue_bonus = 0.45 if (fatigued_flank != 0.0 and (lead_y * fatigued_flank > 30.0)) else 0.0
                fresh_recv_bonus = (mstam_r - 0.5) * 0.35
                finisher_bonus = (own_attrs[i][2] - 5.0) * 0.35 if (lead_x > 240.0 and own_attrs[i][2] > 5.5) else 0.0

                val = (
                    (lead_x - bx) * 0.0118
                    - blk * 2.15
                    - min_gblk * 0.95
                    + space_bonus
                    + flank_fatigue_bonus
                    + fresh_recv_bonus
                    + finisher_bonus
                )
                is_tapin = False
                if in_attack_corner and lead_x > pitch_hw - 290.0 and abs(lead_y) < goal_hh + 42.0:
                    val += 4.5
                    is_tapin = True
                elif lead_x > 335.0 and abs(lead_y) < goal_hh + 40.0 and abs(lead_y - opp_gk[1]) > 52.0:
                    val += 3.8 + (1.7 if opp_gk[0] < pitch_hw - 95.0 else 0.0) + (0.9 if lead_x > 460.0 else 0.0)
                    is_tapin = True
                elif (
                    bx > 450.0
                    and abs(by) > 95.0
                    and lead_x > 360.0
                    and abs(lead_y) < 75.0
                    and min_gblk < 0.45
                ):
                    val += 3.4
                    is_tapin = True
                elif lead_x > 300.0 and abs(lead_y) < goal_hh + 55.0:
                    val += 1.65

                if bx < 130.0 and lead_x > bx + 150.0 and recv_space > 80.0:
                    val += 1.45
                if bx < 260.0 and (lead_y * by < -2000.0) and recv_space > 85.0 and lead_x > bx + 55.0:
                    val += 1.15

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = aim_pt
                    pass_target_dist = raw_dist
                    cross_box_tapin = is_tapin
                    is_bank_pass = used_bank

        # =========================================================
        # COMPUTE ACTIONS & CURVES PER PLAYER
        # =========================================================
        out: list[int] = [NONE] * team_size
        curves: list[int] = [0] * team_size

        for slot in range(team_size):
            px, py, pvx, pvy, pr, kick_cd, pstam_abs, pstam_r = mates[slot]
            p_cruise, p_sprint_m, p_base_kick, p_max_stam, p_regen, p_max_spin, p_curve_cost = own_attrs[slot]
            p_kick_fat = 0.70 + 0.30 * pstam_r
            kick_range = pr + br + kick_margin
            dx_ball = bx - px
            dy_ball = by - py
            dist_ball = _hypot(dx_ball, dy_ball)
            can_kick = (dist_ball <= kick_range) and (kick_cd == 0)

            tx, ty = px, py
            arrive_tau = 8.0
            want_sprint = False
            idle_deadband = 0.0
            kick_cmd = NONE
            curve_cmd = 0

            # =====================================================
            # ROLE 1: ANTI-CURVE REFLEX LIBERO CANNON GK
            # =====================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_box = (bx < -pitch_hw + 225.0) and (abs(by) < goal_hh + 75.0)
                gk_is_fastest = gk_tti <= best_mate_tti + 1 and gk_tti <= best_opp_tti + 2

                if shot_threat:
                    save_t = shot_t if shot_t < gk_tti else gk_tti
                    if save_t < 1:
                        save_t = 1
                    sx, sy, _, _ = traj[save_t if save_t < len(traj) else len(traj) - 1]
                    tx = clamp(sx - 6.0, -pitch_hw + 16.0, -pitch_hw + 145.0)
                    ty = clamp(sy, -goal_hh + 14.0, goal_hh - 14.0)
                    arrive_tau = 1.9
                    want_sprint = (pstam_abs > 0.07)
                elif in_box and gk_is_fastest and bx < -pitch_hw + 185.0:
                    open_y_bias = 0.0
                    if best_opp_tti > 4:
                        top_blk = lane_blocked_score(bx, by, bx + 260.0, -175.0, opps_pred, 28.0)
                        bot_blk = lane_blocked_score(bx, by, bx + 260.0, 175.0, opps_pred, 28.0)
                        open_y_bias = 6.0 if top_blk < bot_blk else -6.0
                    tx = gk_ix - 12.0
                    ty = gk_iy + open_y_bias
                    arrive_tau = 2.5
                    want_sprint = (best_opp_tti <= gk_tti + 4) and (pstam_r > 0.50)
                else:
                    tx, ty = gk_angle_bisector_pos(
                        bx, by, bvx, bvy, bomega, pitch_hw, goal_hh, protect_mode=(protect_lead or lockdown_late)
                    )
                    arrive_tau = 5.0
                    if bx < -150.0 and abs(ty - py) > 46.0 and pstam_r > 0.45:
                        want_sprint = True
                    elif pstam_r < 0.96 and bx > -220.0:
                        idle_deadband = 18.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    # Libero Cannon GK: preserve stamina (7.20 STANDARD is already a cannon; only burn POWER when full!)
                    is_libero_cannon = p_base_kick >= 6.4
                    use_pow = (
                        (best_opp_tti <= 3 and opp_ball_dist < 56.0 and pstam_r > 0.78)
                        or (is_libero_cannon and pstam_r > 0.86 and bx < -pitch_hw + 95.0 and opp_ball_dist > 130.0 and nx > 0.75 and abs(ny) < 0.50)
                    )
                    k_str = p_base_kick * (MULT_POWER if use_pow else MULT_STANDARD) * p_kick_fat
                    vx_a = bvx + k_str * nx
                    vy_a = bvy + k_str * ny
                    om_a = bomega * KICK_SPIN_CARRYOVER
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, om_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.85:
                        kick_cmd = KICK_POWER if use_pow else KICK_STANDARD

            # =====================================================
            # ROLE 2: PRIMARY (CURVA PLAYMAKER / BANANA FINISHER)
            # =====================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = opp_ball_dist
                contested_race = (best_opp_tti <= p_tti + 5)

                in_def_danger = (bx < -pitch_hw * 0.42) and (best_opp_tti <= p_tti + 10)
                opp_gk_off_line = (opp_gk[0] < pitch_hw - 92.0)
                opp_gk_rushing = (opp_gk[0] < pitch_hw - 92.0)
                is_cannon = p_base_kick >= 6.4
                in_shoot_zone = (
                    ((bx > (100.0 if (chase_trail or is_cannon) else 155.0)) or (opp_gk_off_line and bx > (-20.0 if is_cannon else 10.0)))
                    and (abs(by) < goal_hh + 175.0)
                    and (not in_attack_corner)
                )

                pow_str = p_base_kick * MULT_POWER * p_kick_fat
                std_str = p_base_kick * MULT_STANDARD * p_kick_fat
                if bx > 0.0 and not opp_kickoff:
                    shot_y, shot_blk, gk_margin = best_goal_shot(
                        ix,
                        iy,
                        opps_pred,
                        opp_gk,
                        opp_gk_idx,
                        pitch_hw,
                        safe_goal_y,
                        pow_str + (bvx * 0.4 if bvx > 0.0 else 0.0),
                        opp_gk_spd_scale,
                        rebound_ready,
                    )
                else:
                    shot_y, shot_blk, gk_margin = 0.0, 1.0, -999.0

                want_pass = False
                desired_kick_mult = MULT_STANDARD
                desired_kick_cmd = KICK_STANDARD
                desired_lin_cost = COST_STANDARD

                if our_kickoff:
                    routine = mem.post_kickoff_routine
                    if routine == 0:
                        aim_x, aim_y = 360.0, -145.0
                    elif routine == 1:
                        aim_x, aim_y = 360.0, 145.0
                    else:
                        aim_x, aim_y = 115.0, -(pitch_hh - br)
                    if is_cannon and routine != 2:
                        desired_kick_mult, desired_kick_cmd, desired_lin_cost = MULT_MEDIUM, KICK_MEDIUM, COST_MEDIUM
                    else:
                        desired_kick_mult, desired_kick_cmd, desired_lin_cost = MULT_STANDARD, KICK_STANDARD, COST_STANDARD
                    want_pass = True
                elif opp_kickoff:
                    aim_x, aim_y = pitch_hw, 0.0
                elif lockdown_late and bx > 180.0 and abs(by) > 95.0 and opp_close < 130.0:
                    aim_x = pitch_hw - 55.0
                    aim_y = (pitch_hh - 40.0) if by >= 0.0 else -(pitch_hh - 40.0)
                    desired_kick_mult, desired_kick_cmd, desired_lin_cost = MULT_SOFT, KICK_SOFT, COST_SOFT
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 100.0:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        desired_kick_mult, desired_kick_cmd, desired_lin_cost = MULT_STANDARD, KICK_STANDARD, COST_STANDARD
                    else:
                        top_c_blk = lane_blocked_score(bx, by, bx + 340.0, -pitch_hh + 45.0, opps_pred, 25.0)
                        bot_c_blk = lane_blocked_score(bx, by, bx + 340.0, pitch_hh - 45.0, opps_pred, 25.0)
                        aim_x = bx + 380.0
                        if top_c_blk + 0.25 < bot_c_blk:
                            aim_y = -pitch_hh + 45.0
                        elif bot_c_blk + 0.25 < top_c_blk:
                            aim_y = pitch_hh - 45.0
                        else:
                            aim_y = clamp(
                                by * 1.15 if abs(by) > 35.0 else (185.0 if by >= 0.0 else -185.0),
                                -pitch_hh + 45.0,
                                pitch_hh - 45.0,
                            )
                        use_pow_clr = (bx < -430.0 and opp_close < 68.0 and pstam_r > 0.62)
                        desired_kick_mult = MULT_POWER if use_pow_clr else MULT_STANDARD
                        desired_kick_cmd = KICK_POWER if use_pow_clr else KICK_STANDARD
                        desired_lin_cost = COST_POWER if use_pow_clr else COST_STANDARD
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        if is_cannon and pass_target_dist < 140.0:
                            desired_kick_mult, desired_kick_cmd, desired_lin_cost = MULT_SOFT, KICK_SOFT, COST_SOFT
                        elif pass_target_dist < (335.0 if is_cannon else 245.0):
                            desired_kick_mult, desired_kick_cmd, desired_lin_cost = MULT_MEDIUM, KICK_MEDIUM, COST_MEDIUM
                        else:
                            desired_kick_mult, desired_kick_cmd, desired_lin_cost = MULT_STANDARD, KICK_STANDARD, COST_STANDARD
                    else:
                        aim_x = pitch_hw - 135.0
                        aim_y = -32.0 if by > 0.0 else 32.0
                        desired_kick_mult, desired_kick_cmd, desired_lin_cost = MULT_MEDIUM, KICK_MEDIUM, COST_MEDIUM
                elif in_shoot_zone:
                    aim_x, aim_y = pitch_hw, shot_y
                    desired_kick_mult, desired_kick_cmd, desired_lin_cost = MULT_STANDARD, KICK_STANDARD, COST_STANDARD
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and abs(by) > (42.0 if opp_gk_rushing else 52.0)
                        and not (bx > 460.0 and shot_blk < 0.30 and gk_margin > 3.0)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        if is_cannon and pass_target_dist < 135.0:
                            desired_kick_mult, desired_kick_cmd, desired_lin_cost = MULT_SOFT, KICK_SOFT, COST_SOFT
                        elif pass_target_dist < (330.0 if is_cannon else 240.0):
                            desired_kick_mult, desired_kick_cmd, desired_lin_cost = MULT_MEDIUM, KICK_MEDIUM, COST_MEDIUM
                    elif (
                        shot_blk > (0.68 if p_max_spin >= 0.75 else (0.62 if box_crashers >= 1 else 0.54))
                        and pass_target_slot != -1
                        and best_pass_val > 1.25
                        and not (rebound_ready and bx > 440.0 and shot_blk < 0.85)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        if pass_target_dist < (275.0 if is_cannon else 240.0):
                            desired_kick_mult, desired_kick_cmd, desired_lin_cost = MULT_MEDIUM, KICK_MEDIUM, COST_MEDIUM
                    elif (
                        bx > 365.0
                        and abs(by) > 95.0
                        and shot_blk > 0.52
                        and box_crashers >= 1
                        and pass_target_slot == -1
                    ):
                        aim_x = pitch_hw - 10.0
                        aim_y = (goal_hh + 34.0) if by > 0.0 else -(goal_hh + 34.0)
                elif pass_target_slot != -1 and bx > -340.0 and (opp_close < 135.0 or best_pass_val > 1.55 or is_bank_pass):
                    aim_x, aim_y = pass_target_pt
                    want_pass = True
                    if (not is_bank_pass) and pass_target_dist < (335.0 if is_cannon else 245.0) and (bx > 80.0 or opp_close > 40.0):
                        desired_kick_mult, desired_kick_cmd, desired_lin_cost = MULT_MEDIUM, KICK_MEDIUM, COST_MEDIUM
                    elif (not is_bank_pass) and (not is_cannon) and pass_target_dist > 370.0 and pstam_r > 0.72:
                        desired_kick_mult, desired_kick_cmd, desired_lin_cost = MULT_POWER, KICK_POWER, COST_POWER
                    else:
                        desired_kick_mult, desired_kick_cmd, desired_lin_cost = MULT_STANDARD, KICK_STANDARD, COST_STANDARD
                elif 100.0 < bx < 520.0 and shot_blk > 0.38 and opp_close > 65.0:
                    hs_tx = pitch_hw - 110.0 if ix + 240.0 > pitch_hw - 110.0 else ix + 240.0
                    top_blk = lane_blocked_score(ix, iy, hs_tx, -145.0, opps_pred, 26.0)
                    bot_blk = lane_blocked_score(ix, iy, hs_tx, 145.0, opps_pred, 26.0)
                    if fatigued_flank < 0.0:
                        top_blk -= 0.18
                    elif fatigued_flank > 0.0:
                        bot_blk -= 0.18
                    hs_sign = -1.0 if top_blk <= bot_blk else 1.0
                    aim_x = pitch_hw - 95.0 if ix + 250.0 > pitch_hw - 95.0 else ix + 250.0
                    aim_y = hs_sign * 145.0
                else:
                    aim_x, aim_y = pitch_hw, shot_y * 0.60

                if opp_kickoff:
                    tx, ty = -114.0, clamp(by * 0.35, -28.0, 28.0)
                    arrive_tau = 2.0
                else:
                    gx = aim_x - ix
                    gy = aim_y - iy
                    g_len = _hypot(gx, gy)
                    if g_len < 1e-4:
                        g_len = 1e-4
                    aim_nx, aim_ny = gx / g_len, gy / g_len

                    align_mult = MULT_POWER if (in_shoot_zone and not want_pass) else desired_kick_mult
                    align_k_str = p_base_kick * align_mult * p_kick_fat
                    eff_k_str = p_base_kick * desired_kick_mult * p_kick_fat
                    if not we_have_control and bx < 220.0 and abs(by) > 60.0:
                        shadow_y = -0.18 if by > 0.0 else 0.18
                        sn_x = aim_nx
                        sn_y = aim_ny + shadow_y
                        sl = _hypot(sn_x, sn_y)
                        if sl < 1e-4:
                            sl = 1e-4
                        strike_nx, strike_ny = sn_x / sl, sn_y / sl
                    else:
                        strike_nx, strike_ny = velocity_compensated_kick_dir(aim_nx, aim_ny, ivx, ivy, align_k_str)

                    strike_dist = pr + br * 0.68
                    app_x = ix - strike_nx * strike_dist
                    app_y = iy - strike_ny * strike_dist

                    behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
                    perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

                    if behind_ball > -4.0:
                        if perp_err < 15.5 and dist_ball < 88.0:
                            tx, ty = ix + strike_nx * 5.5, iy + strike_ny * 5.5
                            arrive_tau = 1.9 if contested_race else 2.5
                        else:
                            tx, ty = app_x, app_y
                            arrive_tau = 2.5 if contested_race else 3.4
                    else:
                        side_sign = -1.0 if py < iy else 1.0
                        if abs(py - iy) < 8.0:
                            side_sign = -1.0 if iy > 0.0 else 1.0
                        arc_r = pr + br + 18.0
                        tx = ix - strike_nx * (strike_dist + 12.0) - strike_ny * (side_sign * arc_r)
                        ty = iy - strike_ny * (strike_dist + 12.0) + strike_nx * (side_sign * arc_r)
                        arrive_tau = 3.4

                    tx = clamp(tx, -pitch_hw - 35.0, pitch_hw + 35.0)
                    ty = clamp(ty, -pitch_hh - 25.0, pitch_hh + 25.0)

                    # Aggregate-safe Golden Band sprint floor
                    sprint_floor = 0.66 if desperate_chase else (0.76 if fatigue_exploit else (0.86 if recovery_conserve else (0.84 if p_sprint_m <= 1.25 else 0.76)))
                    tight_race = abs(best_opp_tti - p_tti) <= 3
                    if (not we_have_control) and bx < -320.0 and dist_ball > 32.0 and pstam_r > 0.25:
                        want_sprint = True
                    elif (
                        (not our_kickoff)
                        and we_have_control
                        and bx > 200.0
                        and opp_close > 65.0
                        and behind_ball > 0.0
                        and perp_err < 18.0
                        and pstam_r > (0.80 if p_sprint_m <= 1.25 else 0.74)
                        and (not protect_lead)
                    ):
                        want_sprint = True
                    elif (not our_kickoff) and tight_race and dist_ball > 42.0 and pstam_r > sprint_floor and (not lockdown_late):
                        want_sprint = True
                    elif desperate_chase and dist_ball > 40.0 and pstam_r > 0.50:
                        want_sprint = True

                    # --- Physics-Exact 4-Tier + 2D Magnus Curve Kick Decision ---
                    if can_kick and dist_ball > 1e-4:
                        nx = dx_ball / dist_ball
                        ny = dy_ball / dist_ball

                        vx_p = bvx + pow_str * nx
                        vy_p = bvy + pow_str * ny
                        v_mag_p = _hypot(vx_p, vy_p)

                        # 1. CURVE-FAN GOAL SHOT SOLVER (Tests straight + banana bends around defenders & GK!)
                        if (
                            vx_p > 1.25
                            and (bx > 10.0 or (opp_gk_off_line and is_cannon and bx > -20.0))
                            and not (lockdown_late and bx > 180.0 and abs(by) > 95.0)
                        ):
                            gk_mob = opp_gk_spd_scale * (0.65 + 0.35 * opp_gk[4]) * (1.08 if opp_gk[4] > 0.40 else 1.0)
                            # Straight reference landing Y (for curve-deception bonus)
                            _, y_straight_ref, _, _, _, _, _, _, _ = ray_crosses_x_curved(
                                bx, by, vx_p, vy_p, bomega * KICK_SPIN_CARRYOVER, pitch_hw, pitch_hh, br, 66
                            )
                            best_shot_score = -1e9
                            best_shot_cmd = NONE
                            best_shot_curve = 0

                            rem_pow = pstam_abs - COST_POWER
                            if rem_pow < 0.0:
                                rem_pow = 0.0
                            for c_cand in SHOT_CURVE_CANDS:
                                om_c = compute_eff_omega(bomega, c_cand, rem_pow, p_max_spin, p_curve_cost)
                                hits_g, y_g, t_g, s1x, s1y, s2x, s2y, s3x, s3y = ray_crosses_x_curved(
                                    bx, by, vx_p, vy_p, om_c, pitch_hw, pitch_hh, br, 66
                                )
                                if not hits_g or abs(y_g) > safe_goal_y:
                                    continue
                                a_blk = arc_blocked_score(
                                    bx, by, s1x, s1y, s2x, s2y, s3x, s3y, pitch_hw, y_g, opps_pred, opp_gk_idx, 20.5
                                )
                                if a_blk > 0.72:
                                    continue
                                pred_gk_y = clamp(
                                    opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[t_g if t_g < 12 else 12],
                                    -safe_goal_y,
                                    safe_goal_y,
                                )
                                gk_reach_now = REACH_RADIUS[t_g if t_g < MAX_PRED_TICKS else MAX_PRED_TICKS] * 0.68 * gk_mob + 18.0
                                gk_gap = abs(y_g - pred_gk_y)
                                margin = gk_gap - gk_reach_now
                                deception = abs(y_g - y_straight_ref) if c_cand != 0 else 0.0

                                sweeper_exposed = opp_gk_off_line and a_blk < 0.34
                                unsaveable_rocket = (margin > 0.0) and (bx > (145.0 if is_cannon else 185.0))
                                curved_banger = (
                                    c_cand != 0
                                    and deception > 20.0
                                    and a_blk < 0.36
                                    and margin > -14.0
                                    and bx > 165.0
                                    and v_mag_p > 5.2
                                )
                                power_corner = (bx > (280.0 if is_cannon else 310.0)) and (v_mag_p >= 5.7) and (abs(y_g) > 34.0) and a_blk < 0.42
                                close_rocket = ((bx > 430.0 and v_mag_p > 5.3) or (bx > 500.0 and v_mag_p > 4.4)) and a_blk < 0.48
                                rebound_shot = (
                                    rebound_ready
                                    and bx > 315.0
                                    and abs(y_g) > 30.0
                                    and v_mag_p > 4.8
                                    and gk_gap > gk_reach_now * 0.40
                                )
                                pressured_shot = (bx > 325.0) and (opp_close < 66.0) and (gk_gap > 28.0) and a_blk < 0.48

                                if sweeper_exposed or unsaveable_rocket or curved_banger or power_corner or close_rocket or rebound_shot or pressured_shot:
                                    sc = (
                                        margin * 0.036
                                        - a_blk * 2.4
                                        + (abs(y_g) / safe_goal_y) * 0.42
                                        + (deception if deception < 90.0 else 90.0) * 0.015
                                        - (0.12 if c_cand != 0 else 0.0)
                                    )
                                    if sc > best_shot_score:
                                        best_shot_score = sc
                                        if is_cannon and pstam_r < 0.45 and bx > 460.0 and gk_gap > 38.0 and c_cand == 0:
                                            best_shot_cmd = KICK_STANDARD
                                        else:
                                            best_shot_cmd = KICK_POWER
                                        best_shot_curve = c_cand

                            # If stamina is tight (<0.30), STANDARD kick preserves +0.10 stamina for FULL banana curve!
                            if best_shot_cmd == NONE and pstam_abs < 0.30 and pstam_abs > 0.14 and is_cannon and bx > 240.0:
                                vx_s = bvx + std_str * nx
                                vy_s = bvy + std_str * ny
                                if vx_s > 1.4:
                                    rem_std = pstam_abs - COST_STANDARD
                                    for c_cand in STD_CURVE_CANDS:
                                        om_c = compute_eff_omega(bomega, c_cand, rem_std, p_max_spin, p_curve_cost)
                                        hits_g, y_g, t_g, s1x, s1y, s2x, s2y, s3x, s3y = ray_crosses_x_curved(
                                            bx, by, vx_s, vy_s, om_c, pitch_hw, pitch_hh, br, 64
                                        )
                                        if not hits_g or abs(y_g) > safe_goal_y:
                                            continue
                                        a_blk = arc_blocked_score(
                                            bx, by, s1x, s1y, s2x, s2y, s3x, s3y, pitch_hw, y_g, opps_pred, opp_gk_idx, 20.5
                                        )
                                        if a_blk > 0.38:
                                            continue
                                        pred_gk_y = clamp(
                                            opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[t_g if t_g < 12 else 12],
                                            -safe_goal_y,
                                            safe_goal_y,
                                        )
                                        gk_reach_now = REACH_RADIUS[t_g if t_g < MAX_PRED_TICKS else MAX_PRED_TICKS] * 0.68 * gk_mob + 18.0
                                        margin = abs(y_g - pred_gk_y) - gk_reach_now
                                        if margin > -5.0:
                                            sc = margin * 0.036 - a_blk * 2.4 + (abs(y_g) / safe_goal_y) * 0.42
                                            if sc > best_shot_score:
                                                best_shot_score = sc
                                                best_shot_cmd = KICK_STANDARD
                                                best_shot_curve = c_cand

                            if best_shot_cmd != NONE:
                                kick_cmd = best_shot_cmd
                                curve_cmd = best_shot_curve

                        # 2. PASS / CURVED THROUGH-BALL / WHIPPED CROSS / CLEARANCE / CORNER-PIN
                        if kick_cmd == NONE:
                            vx_a = bvx + eff_k_str * nx
                            vy_a = bvy + eff_k_str * ny
                            v_mag = _hypot(vx_a, vy_a)
                            om_base = bomega * KICK_SPIN_CARRYOVER
                            if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, om_base, pitch_hw, pitch_hh, goal_hh):
                                if in_def_danger and vx_a > 1.05:
                                    kick_cmd = desired_kick_cmd
                                elif opp_close < 44.0 and bspeed < 0.75 and vx_a > 0.60:
                                    kick_cmd = KICK_STANDARD
                                elif lockdown_late and bx > 180.0 and abs(by) > 95.0 and opp_close < 130.0 and v_mag > 0.6:
                                    cos_a = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                                    if cos_a > 0.78:
                                        kick_cmd = KICK_SOFT
                                elif v_mag > 0.8:
                                    cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                                    high_press = (best_opp_tti <= 5) or (opp_close < 66.0)
                                    if our_kickoff and cos_align > 0.84:
                                        kick_cmd = desired_kick_cmd
                                    elif in_attack_corner and cos_align > (0.70 if high_press else 0.76):
                                        kick_cmd = desired_kick_cmd
                                        if not is_bank_pass and pstam_abs > desired_lin_cost + 0.08:
                                            curve_cmd, _ = evaluate_curved_pass(
                                                bx, by, bvx, bvy, bomega, nx, ny, eff_k_str,
                                                pstam_abs - desired_lin_cost, p_max_spin, p_curve_cost,
                                                aim_x, aim_y, opps_pred, pitch_hh, br,
                                            )
                                    elif want_pass and cross_box_tapin and cos_align > (0.68 if high_press else 0.74):
                                        kick_cmd = desired_kick_cmd
                                        if not is_bank_pass and pstam_abs > desired_lin_cost + 0.08:
                                            curve_cmd, _ = evaluate_curved_pass(
                                                bx, by, bvx, bvy, bomega, nx, ny, eff_k_str,
                                                pstam_abs - desired_lin_cost, p_max_spin, p_curve_cost,
                                                aim_x, aim_y, opps_pred, pitch_hh, br,
                                            )
                                    elif want_pass and cos_align > (
                                        0.89 if is_bank_pass else (0.74 if high_press else 0.82)
                                    ):
                                        kick_cmd = desired_kick_cmd
                                        if not is_bank_pass and pstam_abs > desired_lin_cost + 0.10:
                                            curve_cmd, _ = evaluate_curved_pass(
                                                bx, by, bvx, bvy, bomega, nx, ny, eff_k_str,
                                                pstam_abs - desired_lin_cost, p_max_spin, p_curve_cost,
                                                aim_x, aim_y, opps_pred, pitch_hh, br,
                                            )
                                    elif bx > 240.0 and cos_align > (0.84 if high_press else 0.91) and opp_close < 96.0:
                                        kick_cmd = desired_kick_cmd
                                    elif opp_close < 76.0 and cos_align > 0.75 and vx_a > 0.75:
                                        kick_cmd = KICK_STANDARD

            # =====================================================
            # ROLE 3: FIXO (AGGREGATE-SAFE IRON-TANK REST-DEFENSE)
            # =====================================================
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                prim_beaten = (not we_have_control) and (bx < 0.0) and (mates[best_prim][0] > bx + 25.0)
                f_int_win = 14 if prim_beaten else 10

                if our_kickoff:
                    tx, ty = -215.0, 0.0
                    arrive_tau = 6.5
                elif opp_kickoff:
                    tx, ty = -245.0, 0.0
                    arrive_tau = 5.5
                elif f_tti <= f_int_win and f_tti <= best_opp_tti + 1 and bx < (210.0 if chase_trail else 160.0):
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 2.9
                    want_sprint = (f_tti <= best_opp_tti + 1) and (pstam_r > 0.60)
                elif we_have_control:
                    # Aggregate-safe trailing caps (from v4 postmortem lessons: prevent 0-2 counter collapses)
                    if lockdown_late:
                        fixo_cap = -85.0
                    elif protect_lead:
                        fixo_cap = 45.0
                    elif desperate_chase:
                        fixo_cap = 185.0
                    elif chase_trail:
                        fixo_cap = 155.0
                    elif mem.camp_ticks > 65:
                        fixo_cap = 95.0
                    else:
                        fixo_cap = 115.0

                    tx = clamp(bx - (185.0 if chase_trail else 222.0), -pitch_hw + 150.0, fixo_cap)
                    ty = clamp(by * 0.42, -140.0, 140.0)
                    if bx > 180.0 and danger_opp[0] < bx - 70.0 and danger_opp[0] < 160.0:
                        tx = min(tx, max(-pitch_hw + 145.0, danger_opp[0] - 32.0))
                        ty = ty * 0.55 + clamp(danger_opp[1], -140.0, 140.0) * 0.45
                    arrive_tau = 6.6
                    if desperate_chase and ((tx - px) * (tx - px) + (ty - py) * (ty - py) > 7225.0) and pstam_r > 0.55:
                        want_sprint = True
                    elif pstam_r < (0.85 if p_regen > 0.0058 else 0.78) and bx > 40.0:
                        idle_deadband = 20.0 if (protect_lead or lockdown_late) else 15.0
                else:
                    deep_shift = -45.0 if (protect_lead or lockdown_late) else (25.0 if chase_trail else 0.0)
                    if bx < -245.0 and abs(by) > 165.0:
                        tx = clamp(bx - 95.0, -pitch_hw + 115.0, -230.0)
                        ty = clamp(by * 0.42, -95.0, 95.0)
                    elif bx < -340.0:
                        tx = clamp(bx - 125.0, -pitch_hw + 115.0, -200.0)
                        ty = clamp(by * 0.54, -115.0, 115.0)
                    else:
                        tx = clamp(bx * 0.62 + (-pitch_hw) * 0.38 + deep_shift, -pitch_hw + 135.0, 65.0 + deep_shift)
                        ty = clamp(by * 0.52, -145.0, 145.0)
                    if danger_opp[0] < bx - 30.0 and danger_opp[0] < -60.0 and abs(danger_opp[1]) < 175.0:
                        tx = min(tx, danger_opp[0] - 28.0)
                        ty = ty * 0.45 + danger_opp[1] * 0.55
                    arrive_tau = 5.0
                    if (prim_beaten and bx < -120.0 and pstam_r > 0.45) or (
                        bx < -300.0 and ((tx - px) * (tx - px) + (ty - py) * (ty - py) > 3025.0) and pstam_r > 0.25
                    ):
                        want_sprint = True
                    elif pstam_r < 0.78 and bx > 120.0:
                        idle_deadband = 14.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    pow_str_f = p_base_kick * MULT_POWER * p_kick_fat
                    vx_p = bvx + pow_str_f * nx
                    vy_p = bvy + pow_str_f * ny
                    om_f = bomega * KICK_SPIN_CARRYOVER
                    if not is_kick_own_goal_risk(bx, by, vx_p, vy_p, om_f, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _, _, _, _, _, _, _ = ray_crosses_x_curved(
                            bx, by, vx_p, vy_p, om_f, pitch_hw, pitch_hh, br, 64
                        )
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_p > 1.4:
                            kick_cmd = KICK_POWER
                        elif vx_p > 1.05:
                            kick_cmd = KICK_POWER if (bx < -420.0 and opp_ball_dist < 65.0 and pstam_r > 0.65) else KICK_STANDARD

            # =====================================================
            # ROLE 4 & 5: ALAS (HALF-SPACE CURVA FINISHERS & POACHERS)
            # =====================================================
            else:
                is_top = (slot == ala_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                if our_kickoff:
                    routine = mem.post_kickoff_routine
                    if routine == 0:
                        tx = -15.0 if is_top else -55.0
                        ty = -145.0 if is_top else 115.0
                    elif routine == 1:
                        tx = -55.0 if is_top else -15.0
                        ty = -115.0 if is_top else 145.0
                    else:
                        tx = -18.0 if is_top else -55.0
                        ty = -215.0 if is_top else 110.0
                    arrive_tau = 3.6
                elif opp_kickoff:
                    tx = -122.0
                    ty = lane_sign * 122.0
                    arrive_tau = 4.0
                elif mem.post_kickoff_ticks > 0 and we_have_control and (not ball_on_my_side) and bx > 10.0:
                    tx = clamp(bx + 270.0, 120.0, pitch_hw - 90.0)
                    ty = lane_sign * 108.0
                    arrive_tau = 3.0
                    want_sprint = pstam_r > 0.64
                elif w_tti <= 14 and w_tti <= best_opp_tti + 1 and bx > 90.0:
                    open_cy = -aim_corner_y if opp_gk[1] >= 0.0 else aim_corner_y
                    gdx = pitch_hw - w_ix
                    gdy = open_cy - w_iy
                    gdl = max(1e-4, _hypot(gdx, gdy))
                    pow_str_w = p_base_kick * MULT_POWER * p_kick_fat
                    snx, sny = velocity_compensated_kick_dir(gdx / gdl, gdy / gdl, w_ivx, w_ivy, pow_str_w)
                    tx = w_ix - snx * (pr + br * 0.66)
                    ty = w_iy - sny * (pr + br * 0.66)
                    arrive_tau = 2.3
                    want_sprint = pstam_r > 0.52
                elif attack_shot_live and (not lockdown_late):
                    if not ball_on_my_side:
                        tx = pitch_hw - 95.0
                        ty = lane_sign * 52.0
                    else:
                        tx = pitch_hw - 148.0
                        ty = lane_sign * 24.0
                    arrive_tau = 3.2
                    want_sprint = ((tx - px) * (tx - px) + (ty - py) * (ty - py) > 1600.0) and (pstam_r > 0.55)
                elif we_have_control:
                    if lockdown_late:
                        tx = clamp(bx - 110.0, -pitch_hw + 210.0, 120.0) if not ball_on_my_side else clamp(bx + 60.0, -180.0, pitch_hw - 120.0)
                        ty = lane_sign * (95.0 if not ball_on_my_side else 185.0)
                        arrive_tau = 6.0
                        if pstam_r < 0.85:
                            idle_deadband = 22.0
                    elif not ball_on_my_side:
                        if bx > 140.0:
                            tx = clamp(bx + 205.0, 425.0, pitch_hw - 86.0)
                            ty = lane_sign * clamp(98.0 - max(0.0, (bx - 200.0) * 0.22), 45.0, 105.0)
                            arrive_tau = 4.4
                            if ((tx - px) * (tx - px) + (ty - py) * (ty - py) > 5625.0) and pstam_r > (0.58 if (fatigue_exploit or chase_trail) else 0.72) and (not protect_lead):
                                want_sprint = True
                        else:
                            push_x = 325.0 if chase_trail else 295.0
                            tx = clamp(bx + push_x, 20.0, pitch_hw - 90.0)
                            ty = lane_sign * 142.0
                            arrive_tau = 5.4
                            if pstam_r < 0.78:
                                idle_deadband = 16.0
                    else:
                        if in_attack_corner:
                            tx = pitch_hw - 148.0
                            ty = -lane_sign * 22.0
                            arrive_tau = 4.6
                        elif bx > 410.0 and abs(by) > 125.0 and best_mate_tti <= best_opp_tti:
                            tx = pitch_hw - 155.0
                            ty = clamp(by * 0.25, -45.0, 45.0)
                            arrive_tau = 4.8
                        else:
                            tx = clamp(bx + 95.0, -210.0, pitch_hw - 150.0)
                            ty = lane_sign * 190.0
                            arrive_tau = 6.0
                            if pstam_r < 0.78:
                                idle_deadband = 16.0
                else:
                    if ball_on_my_side:
                        if trap_active:
                            tx = clamp(bx - 52.0, -pitch_hw + 165.0, 195.0)
                            ty = clamp(by - lane_sign * 40.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                            arrive_tau = 4.2
                            want_sprint = ((tx - px) * (tx - px) + (ty - py) * (ty - py) > 4225.0) and (pstam_r > 0.70) and (not recovery_conserve)
                        else:
                            drop_x = -145.0 if (protect_lead or lockdown_late) else -115.0
                            tx = clamp(bx + drop_x, -pitch_hw + 180.0, 220.0)
                            ty = clamp(by * 0.72 + lane_sign * 40.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                            arrive_tau = 5.8
                            if bx < -280.0 and ((tx - px) * (tx - px) + (ty - py) * (ty - py) > 7225.0) and pstam_r > 0.55:
                                want_sprint = True
                    else:
                        fp_threat = None
                        if bx < -85.0:
                            best_fpx = 1e9
                            for ox, oy, _, _, _ in opps:
                                if ox < -140.0 and oy * lane_sign > 22.0 and ox < best_fpx:
                                    best_fpx = ox
                                    fp_threat = (ox, oy)
                        if fp_threat is not None:
                            tx = clamp(fp_threat[0] - 28.0, -pitch_hw + 130.0, 120.0)
                            ty = clamp(fp_threat[1] * 0.85, -pitch_hh + 55.0, pitch_hh - 55.0)
                            arrive_tau = 4.5
                            want_sprint = ((tx - px) * (tx - px) + (ty - py) * (ty - py) > 3600.0) and (pstam_r > 0.55)
                        elif bx < -180.0 and (not lockdown_late):
                            tx = clamp(bx + (260.0 if chase_trail else 235.0), -250.0, 165.0)
                            ty = lane_sign * 110.0
                            arrive_tau = 6.2
                        else:
                            tuck_y = 78.0 if (protect_lead or lockdown_late) else 92.0
                            tx = clamp(bx - (110.0 if lockdown_late else 75.0), -pitch_hw + 205.0, 235.0)
                            ty = lane_sign * tuck_y
                            arrive_tau = 6.2
                            if pstam_r < 0.76 and bx > 80.0:
                                idle_deadband = 14.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    pow_str_a = p_base_kick * MULT_POWER * p_kick_fat
                    vx_p = bvx + pow_str_a * nx
                    vy_p = bvy + pow_str_a * ny
                    om_a = bomega * KICK_SPIN_CARRYOVER
                    if not is_kick_own_goal_risk(bx, by, vx_p, vy_p, om_a, pitch_hw, pitch_hh, goal_hh):
                        # Ala curve-shot check (can bend one-timers around GK!)
                        if vx_p > 1.2 and bx > 120.0:
                            rem_a = pstam_abs - COST_POWER
                            if rem_a < 0.0:
                                rem_a = 0.0
                            best_ala_sc = -1e9
                            best_ala_c = 0
                            for c_cand in (0, -70, 70, -100, 100):
                                om_c = compute_eff_omega(bomega, c_cand, rem_a, p_max_spin, p_curve_cost)
                                hits_g, y_g, t_g, s1x, s1y, s2x, s2y, s3x, s3y = ray_crosses_x_curved(
                                    bx, by, vx_p, vy_p, om_c, pitch_hw, pitch_hh, br, 62
                                )
                                if hits_g and abs(y_g) <= safe_goal_y:
                                    a_blk = arc_blocked_score(
                                        bx, by, s1x, s1y, s2x, s2y, s3x, s3y, pitch_hw, y_g, opps_pred, opp_gk_idx, 20.5
                                    )
                                    if a_blk < 0.55:
                                        sc = abs(y_g - opp_gk[1]) * 0.03 - a_blk * 2.0 - (0.12 if c_cand != 0 else 0.0)
                                        if sc > best_ala_sc:
                                            best_ala_sc = sc
                                            best_ala_c = c_cand
                            if best_ala_sc > -1e8:
                                kick_cmd = KICK_POWER
                                curve_cmd = best_ala_c

                        if kick_cmd == NONE and vx_p > 1.45 and bx < -120.0:
                            kick_cmd = KICK_STANDARD
                        elif kick_cmd == NONE and bx > 180.0 and not lockdown_late:
                            med_str_a = p_base_kick * MULT_MEDIUM * p_kick_fat
                            vx_m = bvx + med_str_a * nx
                            vy_m = bvy + med_str_a * ny
                            v_mag = _hypot(vx_m, vy_m)
                            if v_mag > 1.4:
                                vn_x = vx_m / v_mag
                                vn_y = vy_m / v_mag
                                for j in outfield:
                                    if j == slot:
                                        continue
                                    mx, my = mates[j][0], mates[j][1]
                                    if mx > 350.0 and abs(my) < goal_hh + 50.0 and abs(my - by) > 55.0:
                                        tdx = mx - bx
                                        tdy = my - by
                                        td2 = tdx * tdx + tdy * tdy
                                        if 4225.0 < td2 < 129600.0:
                                            td = _sqrt(td2)
                                            if (vn_x * tdx + vn_y * tdy) / td > 0.86:
                                                if lane_blocked_score(bx, by, mx, my, opps_pred, 22.0) < 0.45:
                                                    if p_base_kick >= 6.4 and td < 115.0:
                                                        kick_cmd = KICK_SOFT
                                                    elif td < (220.0 if p_base_kick >= 6.4 else 175.0):
                                                        kick_cmd = KICK_MEDIUM
                                                    else:
                                                        kick_cmd = KICK_STANDARD
                                                    break

            # --- Anti-Clumping Teammate Separation ---
            if slot != best_gk and not is_kickoff:
                sep_x = 0.0
                sep_y = 0.0
                min_sep = 48.0 if slot != best_prim else 34.0
                min_sep_sq = min_sep * min_sep
                for j in range(team_size):
                    if j == slot:
                        continue
                    sdx = px - mates[j][0]
                    sdy = py - mates[j][1]
                    sd2 = sdx * sdx + sdy * sdy
                    if 1e-6 < sd2 < min_sep_sq:
                        sd = _sqrt(sd2)
                        push = (min_sep - sd) * 1.1 / sd
                        sep_x += sdx * push
                        sep_y += sdy * push
                tx += sep_x
                ty += sep_y

            move_bits = steer_to_point(
                px,
                py,
                pvx,
                pvy,
                tx,
                ty,
                arrive_tau,
                pstam_r,
                pstam_abs,
                p_cruise,
                p_sprint_m,
                want_sprint,
                idle_deadband,
            )
            action = move_bits | kick_cmd

            # Mirror LEFT/RIGHT and negate curve when playing as Blue (team == 1)
            if team == 1:
                has_l = action & LEFT
                has_r = action & RIGHT
                if has_l != (has_r >> 1):
                    action &= ~(LEFT | RIGHT)
                    if has_l:
                        action |= RIGHT
                    if has_r:
                        action |= LEFT
                curve_cmd = -curve_cmd

            out[slot] = action
            curves[slot] = curve_cmd

        return out, curves


def main() -> None:
    gc.disable()
    bot = CurvaTempoBot()
    write = sys.stdout.write
    flush = sys.stdout.flush
    loads = json.loads
    dumps = json.dumps

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        msg = loads(line)
        mtype = msg.get("type")
        if mtype == "init":
            resp = bot.on_init(msg)
            write(dumps(resp, separators=(",", ":")) + "\n")
            flush()
        elif mtype == "step_batch":
            actions = []
            append_act = actions.append
            act_fn = bot.act_for_match
            use_curves = bot.curve_shots
            for st in msg["states"]:
                inputs, crv = act_fn(st)
                if use_curves:
                    append_act({"matchId": st["matchId"], "inputs": inputs, "curves": crv})
                else:
                    append_act({"matchId": st["matchId"], "inputs": inputs})
            resp = {
                "type": "act_batch",
                "batchSeq": msg["batchSeq"],
                "actions": actions,
            }
            write(dumps(resp, separators=(",", ":")) + "\n")
            flush()
        elif mtype == "reset_matches":
            bot.on_reset_matches(msg)
        elif mtype == "shutdown":
            break


if __name__ == "__main__":
    main()
