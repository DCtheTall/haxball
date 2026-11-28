#!/usr/bin/env python3
"""
EffetBlitz03 (team_03, tournament_v5) — Pure Heuristic 5v5 HaxBall Bot
(`huge`, `--stamina --variable-kick --curve-shots --player-stats --timeout-ms 16`).

Tactical & 6-Stat Zero-Sum Identity:
  German Gegenpress + Whipped-Cross / 0.25x Spin-Carryover Banana-Cannon System
  - Slot 0 (Portero-Wall Ultra-Regen GK): -1.00 finesse funds BOTH 0.195 max-dive (4.68 u/t)
    AND +1.00 max regen (0.0085/t) simultaneously!
  - Slot 1 (Tank Cannon-Fixo): -1.00 finesse funds 7.20 kick + 1.25 MAX stamina tank!
  - Slot 2 (Gegenpress Midfield Engine): 7.20 kick + high stamina tank for relentless Wave-1/2 press.
  - Slots 3 & 4 (Effet-Cannon Strikers): 7.20 kick + positive finesse for banana corner shots,
    whipped crosses, and 0.25x spin-carryover 1-touch volleys.

Pure Python 3 stdlib only, gc.disable(), flat-array Magnus trajectory, 6-probe TTI, O(1) steering
for < 1.5ms/batch latency and 0 IPC faults at --timeout-ms 16 --batch-size 10.
Symmetric for Red (team=0) and Blue (team=1), including exact X-mirror sign flip on ballOmega & curves.
"""

from __future__ import annotations

import gc
import json
import math
import sys

# Action bitmask constants
NONE = 0
UP = 1 << 0
DOWN = 1 << 1
LEFT = 1 << 2
RIGHT = 1 << 3
KICK = 1 << 4
SPRINT = 1 << 5

# 2-bit Kick Power Tiers (OR with KICK)
KICK_STANDARD = 0 << 6  # 1.00x impulse, 0.12 stamina
KICK_SOFT = 1 << 6      # 0.40x impulse, 0.04 stamina
KICK_MEDIUM = 2 << 6    # 0.70x impulse, 0.08 stamina
KICK_POWER = 3 << 6     # 1.30x impulse, 0.22 stamina

TIER_MULT_STANDARD = 1.00
TIER_MULT_SOFT = 0.40
TIER_MULT_MEDIUM = 0.70
TIER_MULT_POWER = 1.30

TIER_COST_STANDARD = 0.12
TIER_COST_SOFT = 0.04
TIER_COST_MEDIUM = 0.08
TIER_COST_POWER = 0.22

# Base physics constants (exact match to haxball-core)
BASE_ACCEL = 0.100
PLAYER_DAMPING = 0.96
INV_DAMPING = 1.0 / PLAYER_DAMPING
BALL_DAMPING = 0.99
BALL_WALL_RESTITUTION = 0.5
BASE_KICK_STRENGTH = 5.0
GOALPOST_RADIUS = 8.0
MAX_COMPOUND_SPRINT_ACCEL = 0.195
BASE_MAX_SPEED = BASE_ACCEL / (1.0 - PLAYER_DAMPING)  # 2.5
TAN_67_5 = 2.414213562373095

# v5 Magnus / Curve Shot physics constants (exact match to haxball-core)
MAGNUS_COEF = 0.015
SPIN_DAMPING = 0.985
WALL_SPIN_RETENTION = 0.50
WALL_ENGLISH_COEF = 0.08
KICK_SPIN_CARRYOVER = 0.25
BASE_MAX_SPIN = 0.65
BASE_CURVE_STAM_COST = 0.10

# 6-Stat Zero-Sum 5-Player Roster (each dict sums to exact 0.0)
# Slot 0: Max-Dive Ultra-Regen GK (0.195 dive + 0.0085 regen + 0.832 stam; -1.00 finesse)
# Slot 1: Tank Cannon-Fixo (0.125 cruise, 0.150 sprint, 7.20 kick, 1.25 MAX stam; -1.00 finesse)
# Slot 2: Tank Gegenpress Midfielder (0.125 cruise, 0.150 sprint, 7.20 kick, 1.25 MAX stam; -1.00 finesse)
# Slot 3: Effet-Cannon Striker Top (0.125 cruise, 0.150 sprint, 7.20 kick, 1.00 stam, 0.65 spin)
# Slot 4: Effet-Cannon Striker Bot (0.125 cruise, 0.150 sprint, 7.20 kick, 1.00 stam, 0.65 spin)
ROSTER_WEIGHTS = [
    {"cruise": 1.00, "sprint": 0.84, "kick": -1.00, "stamina": -0.84, "regen": 1.00, "finesse": -1.00},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 1.00, "regen": -1.00, "finesse": -1.00},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 1.00, "regen": -1.00, "finesse": -1.00},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.35, "regen": -1.00, "finesse": -0.35},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.35, "regen": -1.00, "finesse": -0.35},
]

# Precomputed player kinematic tables for t = 0..65 ticks (unit accel_mult = 1.0 -> 0.100 accel)
MAX_PRED_TICKS = 65
TRAJ_TICKS = 60
TTI_PROBES = (4, 10, 18, 28, 42, 60)
DRIFT_FACTOR = [0.0] * (MAX_PRED_TICKS + 1)
REACH_RADIUS = [0.0] * (MAX_PRED_TICKS + 1)
_d = 1.0
for _t in range(1, MAX_PRED_TICKS + 1):
    _d *= PLAYER_DAMPING
    DRIFT_FACTOR[_t] = (1.0 - _d) / (1.0 - PLAYER_DAMPING) * PLAYER_DAMPING
    REACH_RADIUS[_t] = BASE_MAX_SPEED * (_t - (1.0 - _d) / (1.0 - PLAYER_DAMPING))

_sqrt = math.sqrt
_hypot = math.hypot
_log = math.log


def clamp(v: float, lo: float, hi: float) -> float:
    if v < lo:
        return lo
    if v > hi:
        return hi
    return v


def mirror_bits_x(bits: int) -> int:
    has_l = bits & LEFT
    has_r = bits & RIGHT
    out = bits & ~(LEFT | RIGHT)
    if has_l:
        out |= RIGHT
    if has_r:
        out |= LEFT
    return out


def eff_kick_impulse(max_kick: float, tier_mult: float, stam_ratio: float) -> float:
    return max_kick * tier_mult * (0.70 + 0.30 * stam_ratio)


def post_kick_omega(
    curr_omega: float,
    curve_req: int,
    max_spin: float,
    curve_cost: float,
    rem_stam_abs: float,
    stamina_on: bool = True,
) -> float:
    """Exact haxball-core curve spin resolution after linear kick stamina deduction."""
    if curve_req == 0:
        om = curr_omega * KICK_SPIN_CARRYOVER
        return clamp(om, -1.0, 1.0)
    c_req = curve_req * 0.01
    req_mag = -c_req if c_req < 0.0 else c_req
    if stamina_on and curve_cost > 1e-6:
        affordable = rem_stam_abs / curve_cost
        if affordable > 1.0:
            affordable = 1.0
        elif affordable < 0.0:
            affordable = 0.0
        actual_mag = req_mag if req_mag < affordable else affordable
    else:
        actual_mag = req_mag
    delta_om = actual_mag * max_spin if c_req > 0.0 else -actual_mag * max_spin
    return clamp(curr_omega * KICK_SPIN_CARRYOVER + delta_om, -1.0, 1.0)


def steer_to_point(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    arrive_tau: float = 8.0,
    eff_accel: float = BASE_ACCEL,
    idle_radius: float = 1.3,
    _inv_damp: float = INV_DAMPING,
    _tan67: float = TAN_67_5,
    _sqrt=_sqrt,
) -> int:
    """Exact O(1) 8-way PD steering controller (mathematically equivalent to 9-dir argmin)."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    v2 = pvx * pvx + pvy * pvy
    if d2 <= idle_radius * idle_radius and (v2 < 0.05 or (idle_radius > 5.0 and v2 < 0.28)):
        return NONE

    max_speed = eff_accel * 24.8
    if d2 > 1e-12:
        dist = _sqrt(d2)
        speed = dist / arrive_tau
        if speed > max_speed:
            speed = max_speed
        inv_d = speed / dist
        vdx = dx * inv_d
        vdy = dy * inv_d
    else:
        vdx = 0.0
        vdy = 0.0

    ax = vdx * _inv_damp - pvx
    ay = vdy * _inv_damp - pvy
    half_a = 0.5 * eff_accel
    if ax * ax + ay * ay <= half_a * half_a:
        return NONE

    abx = -ax if ax < 0.0 else ax
    aby = -ay if ay < 0.0 else ay
    if abx > aby * _tan67:
        return RIGHT if ax > 0.0 else LEFT
    if aby > abx * _tan67:
        return DOWN if ay > 0.0 else UP
    return (RIGHT if ax > 0.0 else LEFT) | (DOWN if ay > 0.0 else UP)


def predict_ball_trajectory(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    b_omega: float,
    br: float,
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
    ticks: int = TRAJ_TICKS,
    _hypot=_hypot,
) -> tuple[list[float], list[float], list[float], list[float]]:
    """Zero-tuple-allocation flat-array ball trajectory with exact Magnus + 0.50x/0.08 wall english."""
    n = ticks + 1
    if bvx * bvx + bvy * bvy < 0.0004:
        return [bx] * n, [by] * n, [0.0] * n, [0.0] * n

    xs = [bx] * n
    ys = [by] * n
    vxs = [bvx] * n
    vys = [bvy] * n
    x, y, vx, vy = bx, by, bvx, bvy
    max_x = pitch_hw - br
    max_y = pitch_hh - br
    neg_max_x = -max_x
    neg_max_y = -max_y
    goal_open_y = goal_hh - br * 0.5

    if -0.015 < b_omega < 0.015:
        # Fast straight-ball loop (zero Magnus overhead when |omega| < 0.015 -> <1u bend)
        for t in range(1, n):
            x += vx
            y += vy
            if y > max_y:
                y = max_y - (y - max_y) * 0.5
                vy = (-vy if vy > 0.0 else vy) * 0.5
            elif y < neg_max_y:
                y = neg_max_y + (neg_max_y - y) * 0.5
                vy = (vy if vy > 0.0 else -vy) * 0.5

            if y > goal_open_y or y < -goal_open_y:
                if x > max_x:
                    x = max_x - (x - max_x) * 0.5
                    vx = (-vx if vx > 0.0 else vx) * 0.5
                elif x < neg_max_x:
                    x = neg_max_x + (neg_max_x - x) * 0.5
                    vx = (vx if vx > 0.0 else -vx) * 0.5

            vx *= 0.99
            vy *= 0.99
            xs[t] = x
            ys[t] = y
            vxs[t] = vx
            vys[t] = vy
        return xs, ys, vxs, vys

    # Full v5 Magnus + Wall English trajectory (exact stage order of haxball-core)
    om = b_omega
    for t in range(1, n):
        if om != 0.0:
            m = 0.015 * om
            nvx = vx - m * vy
            nvy = vy + m * vx
            vx, vy = nvx, nvy
        x += vx
        y += vy

        if y > max_y:
            y = max_y - (y - max_y) * 0.5
            if vy > 0.0:
                spd = _hypot(vx, vy)
                vy = -vy * 0.5
                if om != 0.0:
                    vx += 0.08 * om * spd
                    om *= 0.50
        elif y < neg_max_y:
            y = neg_max_y + (neg_max_y - y) * 0.5
            if vy < 0.0:
                spd = _hypot(vx, vy)
                vy = -vy * 0.5
                if om != 0.0:
                    vx -= 0.08 * om * spd
                    om *= 0.50

        if y > goal_open_y or y < -goal_open_y:
            if x > max_x:
                x = max_x - (x - max_x) * 0.5
                if vx > 0.0:
                    spd = _hypot(vx, vy)
                    vx = -vx * 0.5
                    if om != 0.0:
                        vy -= 0.08 * om * spd
                        om *= 0.50
            elif x < neg_max_x:
                x = neg_max_x + (neg_max_x - x) * 0.5
                if vx < 0.0:
                    spd = _hypot(vx, vy)
                    vx = -vx * 0.5
                    if om != 0.0:
                        vy += 0.08 * om * spd
                        om *= 0.50

        vx *= 0.99
        vy *= 0.99
        om *= 0.985
        xs[t] = x
        ys[t] = y
        vxs[t] = vx
        vys[t] = vy
    return xs, ys, vxs, vys


def compute_tti_fast(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    txs: list[float],
    tys: list[float],
    reach_bonus: float,
    accel_mult: float,
    max_t: int = TRAJ_TICKS,
    _probes=TTI_PROBES,
    _drift=DRIFT_FACTOR,
    _reach=REACH_RADIUS,
    _hypot=_hypot,
) -> int:
    """Ultra-fast 6-probe + binary-refine TTI (<= 9 checks vs 30, bounce-safe)."""
    dx0 = txs[0] - px
    dy0 = tys[0] - py
    if dx0 * dx0 + dy0 * dy0 <= reach_bonus * reach_bonus:
        return 0

    prev_t = 0
    for pt in _probes:
        if pt > max_t:
            pt = max_t
        df = _drift[pt]
        ex = txs[pt] - (px + pvx * df)
        ey = tys[pt] - (py + pvy * df)
        r = _reach[pt] * accel_mult + reach_bonus
        if ex * ex + ey * ey <= r * r:
            lo = prev_t + 1
            hi = pt
            while lo < hi:
                mid = (lo + hi) >> 1
                dfm = _drift[mid]
                emx = txs[mid] - (px + pvx * dfm)
                emy = tys[mid] - (py + pvy * dfm)
                rm = _reach[mid] * accel_mult + reach_bonus
                if emx * emx + emy * emy <= rm * rm:
                    hi = mid
                else:
                    lo = mid + 1
            return lo
        if pt == max_t:
            break
        prev_t = pt

    if max_t < TRAJ_TICKS:
        return max_t + 1
    dist = _hypot(txs[TRAJ_TICKS] - px, tys[TRAJ_TICKS] - py)
    est = int(dist / max(1.2, 2.25 * accel_mult)) + 4
    return TRAJ_TICKS + 1 if TRAJ_TICKS + 1 > est else est


def ray_crosses_x(
    x0: float,
    y0: float,
    vx: float,
    vy: float,
    target_x: float,
    pitch_hh: float,
    br: float = 10.0,
    max_ticks: int = 64,
    omega0: float = 0.0,
    _hypot=_hypot,
) -> tuple[bool, float, int]:
    """Simulate a damped ball (with exact Magnus curve & sideline english) to check if it crosses target_x."""
    if (target_x > x0 and vx <= 0.1) or (target_x < x0 and vx >= -0.1):
        return False, y0, max_ticks
    x, y, cvx, cvy = x0, y0, vx, vy
    going_right = target_x > x0
    max_y = pitch_hh - br
    neg_max_y = -max_y
    if -1e-5 < omega0 < 1e-5:
        for t in range(1, max_ticks + 1):
            x += cvx
            y += cvy
            if y > max_y:
                y = max_y - (y - max_y) * 0.5
                cvy = (-cvy if cvy > 0.0 else cvy) * 0.5
            elif y < neg_max_y:
                y = neg_max_y + (neg_max_y - y) * 0.5
                cvy = (cvy if cvy > 0.0 else -cvy) * 0.5
            cvx *= 0.99
            cvy *= 0.99
            if (going_right and x >= target_x) or ((not going_right) and x <= target_x):
                return True, y, t
        return False, y, max_ticks

    om = omega0
    for t in range(1, max_ticks + 1):
        m = 0.015 * om
        nvx = cvx - m * cvy
        nvy = cvy + m * cvx
        cvx, cvy = nvx, nvy
        x += cvx
        y += cvy
        if y > max_y:
            y = max_y - (y - max_y) * 0.5
            if cvy > 0.0:
                spd = _hypot(cvx, cvy)
                cvy = -cvy * 0.5
                cvx += 0.08 * om * spd
                om *= 0.50
        elif y < neg_max_y:
            y = neg_max_y + (neg_max_y - y) * 0.5
            if cvy < 0.0:
                spd = _hypot(cvx, cvy)
                cvy = -cvy * 0.5
                cvx -= 0.08 * om * spd
                om *= 0.50
        cvx *= 0.99
        cvy *= 0.99
        om *= 0.985
        if (going_right and x >= target_x) or ((not going_right) and x <= target_x):
            return True, y, t
    return False, y, max_ticks


def ray_crosses_x_and_block(
    x0: float,
    y0: float,
    vx: float,
    vy: float,
    target_x: float,
    pitch_hh: float,
    opp_pred: list[tuple[float, float]],
    br: float = 10.0,
    max_ticks: int = 64,
    omega0: float = 0.0,
    corridor_r: float = 20.0,
    _sqrt=_sqrt,
    _hypot=_hypot,
) -> tuple[bool, float, int, float]:
    """Single-pass fused Magnus trajectory + 6-sample path blockage check."""
    if vx <= 0.25:
        return False, y0, max_ticks, 99.0
    x, y, cvx, cvy = x0, y0, vx, vy
    max_y = pitch_hh - br
    neg_max_y = -max_y
    block = 0.0
    if -0.015 < omega0 < 0.015:
        for t in range(1, max_ticks + 1):
            x += cvx
            y += cvy
            if y > max_y:
                y = max_y - (y - max_y) * 0.5
                cvy = (-cvy if cvy > 0.0 else cvy) * 0.5
            elif y < neg_max_y:
                y = neg_max_y + (neg_max_y - y) * 0.5
                cvy = (cvy if cvy > 0.0 else -cvy) * 0.5
            cvx *= 0.99
            cvy *= 0.99
            if x >= target_x:
                blk = lane_blocked_score(x0, y0, target_x, y, opp_pred, corridor_r)
                return True, y, t, blk
        return False, y, max_ticks, 99.0

    om = omega0
    for t in range(1, max_ticks + 1):
        m = 0.015 * om
        nvx = cvx - m * cvy
        nvy = cvy + m * cvx
        cvx, cvy = nvx, nvy
        x += cvx
        y += cvy
        if y > max_y:
            y = max_y - (y - max_y) * 0.5
            if cvy > 0.0:
                spd = _hypot(cvx, cvy)
                cvy = -cvy * 0.5
                cvx += 0.08 * om * spd
                om *= 0.50
        elif y < neg_max_y:
            y = neg_max_y + (neg_max_y - y) * 0.5
            if cvy < 0.0:
                spd = _hypot(cvx, cvy)
                cvy = -cvy * 0.5
                cvx -= 0.08 * om * spd
                om *= 0.50
        cvx *= 0.99
        cvy *= 0.99
        om *= 0.985
        if (t & 7) == 0:
            eff_r = corridor_r + t * 0.42
            eff_r2 = eff_r * eff_r
            for pox, poy in opp_pred:
                dx = pox - x
                dy = poy - y
                d2 = dx * dx + dy * dy
                if d2 < eff_r2:
                    b = 1.0 - _sqrt(d2) / eff_r
                    if b > block:
                        block = b
        if x >= target_x:
            return True, y, t, block
    return False, y, max_ticks, 99.0


def is_kick_own_goal_risk(
    bx: float,
    by: float,
    vx_after: float,
    vy_after: float,
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
    omega_after: float = 0.0,
) -> bool:
    """Return True if post-kick velocity (including spin) sends ball dangerously toward own goal."""
    if vx_after >= -0.15:
        return False
    if bx < -pitch_hw + 250.0 and vx_after < -0.9 and abs(by) < goal_hh + 85.0:
        return True
    hits, y_cross, _ = ray_crosses_x(bx, by, vx_after, vy_after, -pitch_hw + 12.0, pitch_hh, 10.0, 56, omega_after)
    return hits and abs(y_cross) <= goal_hh + 44.0


def lane_blocked_score(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opp_pred: list[tuple[float, float]],
    corridor_r: float = 24.0,
    _sqrt=_sqrt,
) -> float:
    """Fast inlined blockage score using pre-predicted opponent coordinates."""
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
            dx = pox - (ax + abx * t)
            dy = poy - (ay + aby * t)
            d2 = dx * dx + dy * dy
            eff_r = corridor_r + t * 21.0
            if d2 < eff_r * eff_r:
                block += 1.0 - _sqrt(d2) / eff_r
    return block


def velocity_compensated_kick_dir(
    aim_nx: float,
    aim_ny: float,
    bvx: float,
    bvy: float,
    kick_imp: float = BASE_KICK_STRENGTH,
) -> tuple[float, float]:
    """Compute unit kick normal u so (bvel + kick_imp * u) aligns with (aim_nx, aim_ny)."""
    eff_k = kick_imp if kick_imp > 1.5 else 1.5
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny

    inv_k = -1.0 / eff_k
    u_perp_x = v_perp_x * inv_k
    u_perp_y = v_perp_y * inv_k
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


def best_goal_aim(
    bx: float,
    by: float,
    bvx: float,
    opp_pred: list[tuple[float, float]],
    opp_gk: tuple[float, float, float, float, float],
    pitch_hw: float,
    aim_corner_y: float,
    shot_imp: float,
    opp_gk_speed_scale: float = 1.0,
) -> tuple[float, float, float, bool]:
    """Scan 5 targets across opponent goal mouth with exact damped flight-time & inferred GK reach."""
    gx = pitch_hw
    dist = gx - bx
    if dist < 25.0:
        dist = 25.0
    v_est = clamp(shot_imp + (bvx * 0.72 if bvx > 0.0 else 0.0), 4.2, 12.2)
    ratio = dist / (100.0 * v_est)
    if ratio < 0.92:
        t_flight = int(-_log(1.0 - ratio) * 100.0)
    else:
        t_flight = 120
    if t_flight < 3:
        t_flight = 3
    elif t_flight > 120:
        t_flight = 120

    gk_stam = clamp(opp_gk[4], 0.0, 1.0)
    gk_accel_mult = (0.65 + 0.35 * gk_stam) * (1.22 if gk_stam > 0.25 else 1.0) * opp_gk_speed_scale
    t_drift = t_flight if t_flight < 14 else 14
    gk_y_pred = clamp(opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[t_drift], -aim_corner_y, aim_corner_y)
    if t_flight <= MAX_PRED_TICKS:
        gk_reach = REACH_RADIUS[t_flight] * gk_accel_mult * 0.80 + 21.0
    else:
        gk_reach = (
            REACH_RADIUS[MAX_PRED_TICKS] * gk_accel_mult * 0.80
            + (t_flight - MAX_PRED_TICKS) * (2.1 * gk_accel_mult)
            + 21.0
        )

    c_mid = aim_corner_y * 0.54
    cands = (-aim_corner_y, -c_mid, 0.0, c_mid, aim_corner_y)

    best_y = 0.0
    best_score = -1e9
    best_block = 99.0
    best_gk_gap = 0.0
    best_unsaveable = False

    gk_vy = opp_gk[3]
    inv_cy = 1.0 / (aim_corner_y if aim_corner_y > 1.0 else 1.0)
    for cy in cands:
        blk = lane_blocked_score(bx, by, gx, cy, opp_pred, 22.5)
        gk_gap = cy - gk_y_pred
        if gk_gap < 0.0:
            gk_gap = -gk_gap
        unsaveable = (gk_gap > gk_reach) and (blk < 0.35)
        frac = (cy if cy > 0.0 else -cy) * inv_cy
        wrong_foot = 0.38 if ((gk_vy > 0.55 or gk_vy < -0.55) and cy * gk_vy < 0.0) else 0.0
        score = (
            (gk_gap if gk_gap < 152.0 else 152.0) * 0.025
            - blk * 2.25
            + frac * 0.30
            + wrong_foot
            + (2.4 if unsaveable else 0.0)
        )
        if score > best_score:
            best_score = score
            best_y = cy
            best_block = blk
            best_gk_gap = gk_gap
            best_unsaveable = unsaveable
    return best_y, best_block, best_gk_gap, best_unsaveable


def evaluate_curved_shot(
    bx: float,
    by: float,
    vx_s: float,
    vy_s: float,
    b_omega: float,
    max_spin: float,
    curve_cost: float,
    rem_stam_abs: float,
    pitch_hw: float,
    pitch_hh: float,
    br: float,
    safe_goal_y: float,
    opp_gk: tuple[float, float, float, float, float],
    opp_pred: list[tuple[float, float]],
    opp_gk_speed_scale: float,
    stamina_on: bool,
    curve_enabled: bool,
) -> tuple[bool, int, float, float, float, bool, int]:
    """
    Evaluate straight (0) vs banana curves (+100, -100, +55, -55) for an imminent shot.
    Returns (valid_shot, best_curve, best_y_goal, best_gk_gap, best_blk, best_unsaveable, best_t_goal).
    Only called when can_kick is True in shooting range -> negligible CPU cost!
    """
    gk_stam = clamp(opp_gk[4], 0.0, 1.0)
    gk_am = (0.65 + 0.35 * gk_stam) * (1.16 if gk_stam > 0.30 else 1.0) * opp_gk_speed_scale

    # First evaluate straight (curve = 0)
    om0 = clamp(b_omega * KICK_SPIN_CARRYOVER, -1.0, 1.0) if curve_enabled else 0.0
    hits0, y0, t0, blk0 = ray_crosses_x_and_block(bx, by, vx_s, vy_s, pitch_hw, pitch_hh, opp_pred, br, 64, om0, 20.0)
    best_valid = False
    best_curve = 0
    best_y = y0
    best_gap = 0.0
    best_blk = 99.0
    best_unsav = False
    best_t = t0
    best_score = -1e9

    if hits0 and abs(y0) <= safe_goal_y and vx_s > 1.35:
        pred_gk_y = clamp(opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[min(t0, 14)], -safe_goal_y, safe_goal_y)
        gap0 = abs(y0 - pred_gk_y)
        reach0 = REACH_RADIUS[min(t0, MAX_PRED_TICKS)] * gk_am * 0.79 + 20.5
        unsav0 = (gap0 > reach0) and (blk0 < 0.42)
        best_valid = True
        best_curve = 0
        best_y = y0
        best_gap = gap0
        best_blk = blk0
        best_unsav = unsav0
        best_t = t0
        best_score = gap0 * 0.032 - blk0 * 2.1 + (2.5 if unsav0 else 0.0)
        # Early exit: if straight shot is already wide-open unsaveable, save CPU & stamina!
        if unsav0 and blk0 < 0.12 and gap0 > reach0 + 18.0:
            return best_valid, best_curve, best_y, best_gap, best_blk, best_unsav, best_t

    if (not curve_enabled) or (stamina_on and rem_stam_abs < curve_cost * 0.35):
        return best_valid, best_curve, best_y, best_gap, best_blk, best_unsav, best_t

    # Smart 2-candidate pruning: pick curve direction that bends inside post / away from GK!
    if y0 > safe_goal_y - 12.0:
        cands = (-100, -55)
    elif y0 < -safe_goal_y + 12.0:
        cands = (100, 55)
    elif opp_gk[1] >= y0:
        cands = (-100, -55)
    else:
        cands = (100, 55)

    for c_req in cands:
        om_c = post_kick_omega(b_omega, c_req, max_spin, curve_cost, rem_stam_abs, stamina_on)
        if abs(om_c - om0) < 0.08:
            continue
        hits_c, y_c, t_c, blk_c = ray_crosses_x_and_block(
            bx, by, vx_s, vy_s, pitch_hw, pitch_hh, opp_pred, br, 56, om_c, 20.0
        )
        if not (hits_c and abs(y_c) <= safe_goal_y and vx_s > 1.35):
            continue
        pred_gk_y = clamp(opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[min(t_c, 14)], -safe_goal_y, safe_goal_y)
        gap_c = abs(y_c - pred_gk_y)
        reach_c = REACH_RADIUS[min(t_c, MAX_PRED_TICKS)] * gk_am * 0.79 + 20.5
        unsav_c = (gap_c > reach_c) and (blk_c < 0.42)
        decept = 0.25 if abs(y_c - y0) > 22.0 else 0.0
        stam_pen = 0.40 if (c_req == 100 or c_req == -100) else 0.24
        sc = gap_c * 0.032 - blk_c * 2.1 + (2.5 if unsav_c else 0.0) + decept - stam_pen
        if sc > best_score:
            best_score = sc
            best_valid = True
            best_curve = c_req
            best_y = y_c
            best_gap = gap_c
            best_blk = blk_c
            best_unsav = unsav_c
            best_t = t_c

    return best_valid, best_curve, best_y, best_gap, best_blk, best_unsav, best_t


def find_bank_pass_point(
    bx: float,
    by: float,
    tx: float,
    ty: float,
    opp_pred: list[tuple[float, float]],
    pitch_hh: float,
    br: float,
) -> tuple[float, float, float] | None:
    """1-bounce indoor wall bank pass/shot off top/bottom wall accounting for 0.5 restitution."""
    max_y = pitch_hh - br
    best = None
    best_blk = 0.46

    for wall_y in (-max_y, max_y):
        d1 = abs(wall_y - by)
        d2 = abs(wall_y - ty)
        if d1 < 22.0 or d2 < 22.0 or (d1 + d2) > 440.0:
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


def best_relief_lane(
    bx: float,
    by: float,
    opp_pred: list[tuple[float, float]],
    pitch_hh: float,
) -> tuple[float, float]:
    """Evaluate 3 escape corridors (top flank, mid-channel, bottom flank) to break deep pin-ins."""
    tx = bx + 420.0
    cands = (
        clamp(-pitch_hh + 62.0, -pitch_hh + 45.0, -140.0),
        clamp(by * 0.35, -90.0, 90.0),
        clamp(pitch_hh - 62.0, 140.0, pitch_hh - 45.0),
    )
    best_y = cands[0]
    best_cost = 1e9
    for cy in cands:
        blk = lane_blocked_score(bx, by, tx, cy, opp_pred, 25.0)
        center_pen = 0.22 if (-110.0 < cy < 110.0) else 0.0
        cost = blk + center_pen
        if cost < best_cost:
            best_cost = cost
            best_y = cy
    return tx, best_y


def gk_angle_bisector_pos(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    b_omega: float,
    pitch_hw: float,
    goal_hh: float,
    protect_lead: bool = False,
) -> tuple[float, float]:
    """Futsal Portero angle-bisector position with anti-rocket depth & Magnus spin anticipation."""
    p1x, p1y = -pitch_hw, -goal_hh + 10.0
    p2x, p2y = -pitch_hw, goal_hh - 10.0
    d1x, d1y = p1x - bx, p1y - by
    d2x, d2y = p2x - bx, p2y - by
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
    if bx < -260.0:
        depth = clamp(20.0 + (ball_dist - 110.0) * 0.070, 18.0, 44.0)
    else:
        max_mid_depth = 56.0 if protect_lead else 66.0
        depth = clamp(26.0 + (ball_dist - 240.0) * 0.048, 22.0, max_mid_depth)

    if bvx < -2.2:
        depth = max(16.0, depth - 13.0)
    elif bvx < -1.6:
        depth = max(17.0, depth - 10.0)

    target_x = -pitch_hw + depth
    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / (ball_dist if ball_dist > 40.0 else 40.0))

    # Anticipate Magnus curve bend on incoming spinning balls (for bvx < 0, +omega bends -Y!)
    spin_shift = 0.0
    if bvx < -0.5 and abs(b_omega) > 0.12:
        spin_shift = clamp(b_omega * bvx * 6.5, -24.0, 24.0)

    target_y = clamp(target_y + bvy * 4.8 + spin_shift, -goal_hh + 15.5, goal_hh - 15.5)
    return target_x, target_y


class MatchMemory:
    __slots__ = (
        "gk_slot",
        "primary_slot",
        "fixo_slot",
        "last_tick",
        "prev_control",
        "lost_control_tick",
        "opp_gk_avg_depth",
        "opp_avg_x",
        "opp_gk_max_spd",
        "opp_max_spd",
        "opp_max_stam",
        "camp_ticks",
    )

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 3
        self.fixo_slot: int = 1
        self.last_tick: int = -1
        self.prev_control: bool = False
        self.lost_control_tick: int = -999
        self.opp_gk_avg_depth: float = 45.0
        self.opp_avg_x: float = 0.0
        self.opp_gk_max_spd: float = 2.95
        self.opp_max_spd: list[float] = [2.85, 2.85, 2.85, 2.85, 2.85]
        self.opp_max_stam: list[float] = [1.0, 1.0, 1.0, 1.0, 1.0]
        self.camp_ticks: int = 0


class EffetBlitzBot:
    def __init__(self) -> None:
        self.team: int = 0
        self.team_size: int = 5
        self.pitch_hw: float = 750.0
        self.pitch_hh: float = 320.0
        self.goal_hh: float = 105.0
        self.kick_margin: float = 4.0
        self.stamina_enabled: bool = True
        self.curve_enabled: bool = True
        self.memories: dict[int, MatchMemory] = {}
        # (cruise_accel, sprint_accel, max_kick, max_stam, inv_max_stam, max_spin, curve_cost)
        self.own_attrs: list[tuple[float, float, float, float, float, float, float]] | None = None

    def on_init(self, msg: dict) -> dict:
        self.team = int(msg["team"])
        self.team_size = int(msg["teamSize"])
        self.pitch_hw = float(msg["pitchHalfWidth"])
        self.pitch_hh = float(msg.get("pitchHalfHeight", 320.0))
        self.goal_hh = float(msg["goalHalfHeight"])
        self.kick_margin = float(msg["kickMargin"])
        self.stamina_enabled = bool(msg.get("staminaEnabled", msg.get("staminaKickEnabled", True)))
        self.curve_enabled = bool(msg.get("curveShotsEnabled", True))
        self.memories.clear()
        self.own_attrs = None
        roster = ROSTER_WEIGHTS[: self.team_size]
        return {"type": "ready", "teamName": "EffetBlitz03", "roster": roster}

    def on_reset_matches(self, msg: dict) -> None:
        for mid in msg.get("matchIds", []):
            self.memories.pop(int(mid), None)

    def _get_mem(self, match_id: int, tick: int) -> MatchMemory:
        mem = self.memories.get(match_id)
        if mem is None or tick < mem.last_tick:
            mem = MatchMemory()
            self.memories[match_id] = mem
        mem.last_tick = tick
        return mem

    def _cache_own_attrs(
        self, players: list[dict], own_base: int
    ) -> list[tuple[float, float, float, float, float, float, float]]:
        cached: list[tuple[float, float, float, float, float, float, float]] = []
        for i in range(self.team_size):
            p = players[own_base + i]
            attrs = p.get("attributes")
            if attrs is not None:
                c_acc = float(attrs.get("cruiseAccel", BASE_ACCEL))
                s_mult = float(attrs.get("sprintMult", 1.35))
                m_kick = float(attrs.get("maxKickStrength", BASE_KICK_STRENGTH))
                m_stam = float(attrs.get("maxStamina", p.get("maxStamina", 1.0)))
                m_spin = float(attrs.get("maxSpinImpulse", BASE_MAX_SPIN))
                c_mult = float(attrs.get("curveStaminaCostMult", 1.0))
            else:
                c_acc = BASE_ACCEL
                s_mult = 1.35
                m_kick = BASE_KICK_STRENGTH
                m_stam = float(p.get("maxStamina", 1.0))
                m_spin = BASE_MAX_SPIN
                c_mult = 1.0
            s_acc = min(MAX_COMPOUND_SPRINT_ACCEL, c_acc * s_mult)
            cached.append((c_acc, s_acc, m_kick, m_stam, 1.0 / max(0.1, m_stam), m_spin, BASE_CURVE_STAM_COST * c_mult))
        self.own_attrs = cached
        return cached

    def act_for_match(self, state: dict) -> tuple[list[int], list[int]]:
        team = self.team
        team_size = self.team_size
        pitch_hw = self.pitch_hw
        pitch_hh = self.pitch_hh
        goal_hh = self.goal_hh
        kick_margin = self.kick_margin
        attack_dir = 1.0 if team == 0 else -1.0

        match_id = state["matchId"]
        tick = state["tick"]
        phase = state["phase"]
        mem = self._get_mem(match_id, tick)

        score_raw = state.get("scores")
        score_diff = 0
        if score_raw is not None:
            own_s = score_raw[0] if team == 0 else score_raw[1]
            opp_s = score_raw[1] if team == 0 else score_raw[0]
            score_diff = own_s - opp_s

        protect_lead = (score_diff >= 1) and (tick > 5200)
        lockdown_late = (score_diff >= 1) and (tick > 8500)
        chase_deficit = (score_diff <= -1) and (tick > 8600)

        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy
        bspeed = _hypot(bvx, bvy)
        # Exact X-mirror sign flip for angular velocity omega!
        b_omega = float(state.get("ballOmega", 0.0)) * attack_dir if self.curve_enabled else 0.0

        if bx > 280.0:
            mem.camp_ticks += 1
        else:
            mem.camp_ticks = 0

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.2
        aim_corner_y = safe_goal_y - 5.5

        players = state["players"]
        own_base = 0 if team == 0 else team_size
        opp_base = team_size if team == 0 else 0

        own_attrs = self.own_attrs
        if own_attrs is None:
            own_attrs = self._cache_own_attrs(players, own_base)

        mates = []
        for i in range(team_size):
            p = players[own_base + i]
            c_acc, s_acc, m_kick, m_stam, inv_ms, m_spin, c_cost = own_attrs[i]
            s_abs = float(p.get("stamina", m_stam))
            sr = s_abs * inv_ms
            if sr > 1.0:
                sr = 1.0
            elif sr < 0.0:
                sr = 0.0
            mates.append(
                (
                    p["x"] * attack_dir,
                    p["y"],
                    p["vx"] * attack_dir,
                    p["vy"],
                    p["radius"],
                    p["kickCooldown"],
                    sr,
                    c_acc,
                    s_acc,
                    m_kick,
                    s_abs,
                    m_spin,
                    c_cost,
                )
            )

        opps = []
        opp_pred = []
        opp_x_sum = 0.0
        opp_max_spd = mem.opp_max_spd
        opp_max_stam = mem.opp_max_stam
        for i in range(team_size):
            p = players[opp_base + i]
            ox = p["x"] * attack_dir
            oy = p["y"]
            ovx = p["vx"] * attack_dir
            ovy = p["vy"]
            ostam = float(p.get("stamina", 1.0))
            if i < 5:
                if tick <= 1 and ostam >= 0.78:
                    opp_max_stam[i] = ostam
                elif ostam > opp_max_stam[i]:
                    opp_max_stam[i] = ostam
                ostam_r = ostam / opp_max_stam[i]
                if ostam_r > 1.0:
                    ostam_r = 1.0
            else:
                ostam_r = 1.0 if ostam > 1.0 else ostam
            opp_x_sum += ox
            opps.append((ox, oy, ovx, ovy, ostam_r))
            opp_pred.append((ox + ovx * 4.4, oy + ovy * 4.4))
            spd = _hypot(ovx, ovy)
            if i < 5 and spd > opp_max_spd[i]:
                opp_max_spd[i] = opp_max_spd[i] * 0.88 + spd * 0.12
        mem.opp_avg_x = mem.opp_avg_x * 0.992 + (opp_x_sum / team_size) * 0.008

        txs, tys, tvxs, tvys = predict_ball_trajectory(
            bx, by, bvx, bvy, b_omega, br, pitch_hw, pitch_hh, goal_hh, TRAJ_TICKS
        )

        # Ultra-fast 6-probe TTI for own mates
        mate_tti = []
        best_mate_tti = 99
        for m in mates:
            sr = m[6]
            am = (m[7] * 10.0) * (0.65 + 0.35 * sr) * (1.06 if sr > 0.74 else 1.0)
            t = compute_tti_fast(m[0], m[1], m[2], m[3], txs, tys, m[4] + br + 2.0, am, TRAJ_TICKS)
            mate_tti.append(t)
            if t < best_mate_tti:
                best_mate_tti = t

        # Early-exit TTI for opponents using real-time inferred opponent speeds!
        best_opp_tti = TRAJ_TICKS + 1
        opp_reach_b = 17.0 + br
        for idx, o in enumerate(opps):
            st = o[4]
            inferred_scale = clamp(opp_max_spd[idx] * 0.4, 1.0, 1.75) if idx < 5 else 1.10
            am = inferred_scale * (0.65 + 0.35 * st)
            cap = best_opp_tti if best_opp_tti < TRAJ_TICKS else TRAJ_TICKS
            t = compute_tti_fast(o[0], o[1], o[2], o[3], txs, tys, opp_reach_b, am, cap)
            if t < best_opp_tti:
                best_opp_tti = t

        we_have_control = best_mate_tti <= best_opp_tti + 2

        if mem.prev_control and (not we_have_control) and bx > -160.0:
            mem.lost_control_tick = tick
        mem.prev_control = we_have_control
        gegenpress_active = (not we_have_control) and ((tick - mem.lost_control_tick) <= 210) and (bx > -200.0)

        opp_gk = opps[0]
        best_gk_d2 = 1e18
        danger_opp = opps[0]
        best_d_sc = 1e18
        closest_opp_dist = 999.0
        closest_opp_stam = 1.0
        for o in opps:
            ox, oy, ovx, ovy, ost = o
            gd2 = (ox - pitch_hw) * (ox - pitch_hw) + oy * oy
            if gd2 < best_gk_d2:
                best_gk_d2 = gd2
                opp_gk = o
            dsc = ox + (oy if oy > 0.0 else -oy) * 0.25
            if dsc < best_d_sc:
                best_d_sc = dsc
                danger_opp = o
            d = _hypot(ox - bx, oy - by)
            if d < closest_opp_dist:
                closest_opp_dist = d
                closest_opp_stam = ost
        opp_ball_dist = closest_opp_dist

        opp_gk_depth = pitch_hw - opp_gk[0]
        mem.opp_gk_avg_depth = mem.opp_gk_avg_depth * 0.992 + opp_gk_depth * 0.008
        gk_spd = _hypot(opp_gk[2], opp_gk[3])
        if gk_spd > mem.opp_gk_max_spd:
            mem.opp_gk_max_spd = mem.opp_gk_max_spd * 0.85 + gk_spd * 0.15
        opp_gk_speed_scale = clamp(mem.opp_gk_max_spd / 2.85, 0.95, 1.45)
        sweeper_thresh = 96.0 if mem.opp_gk_avg_depth > 76.0 else 118.0
        opp_gk_off_line = opp_gk_depth > sweeper_thresh

        shot_threat = False
        shot_t = 99
        if bvx < -0.15 or bx < -200.0:
            lim_x = -pitch_hw + 44.0
            lim_y = goal_hh + 36.0
            for t in range(1, TRAJ_TICKS + 1):
                if txs[t] <= lim_x and tvxs[t] < -0.15 and -lim_y <= tys[t] <= lim_y:
                    shot_threat = True
                    shot_t = t
                    break

        attack_shot_live = (bvx > 1.55) and (bx > 130.0) and (abs(by) < goal_hh + 145.0)

        our_kickoff = (phase == 0 and team == 0) or (phase == 1 and team == 1)
        opp_kickoff = (phase == 1 and team == 0) or (phase == 0 and team == 1)
        ko_var = (match_id + tick // 300) % 4
        kickoff_side = -1.0 if (ko_var & 1) == 0 else 1.0
        in_attack_corner = (bx > pitch_hw - 185.0) and (abs(by) > goal_hh + 8.0)

        # =========================================================
        # ATTRIBUTE-AWARE GEGENPRESS + EFFET-CANNON ROLE ASSIGNMENT
        # =========================================================
        best_gk = 0
        mem.gk_slot = 0
        outfield = (1, 2, 3, 4) if team_size == 5 else tuple(range(1, team_size))

        best_prim = outfield[0] if outfield else 0
        best_prim_score = 1e18
        prim_curr_stam = mates[mem.primary_slot][6] if mem.primary_slot in outfield else 1.0
        if we_have_control and bvx > 1.8 and bx > 80.0:
            prim_hyst = 1.4
        elif (not we_have_control) and prim_curr_stam < 0.72:
            prim_hyst = 1.1
        else:
            prim_hyst = 2.6

        stam_weight = 3.0 if gegenpress_active else (2.2 if not we_have_control else 1.0)
        for i in outfield:
            tti = mate_tti[i]
            mx = mates[i][0]
            sr = mates[i][6]
            mk = mates[i][9]
            mspin = mates[i][11]
            wrong_side_pen = 3.6 if mx > bx + 20.0 else 0.0
            stam_pen = (1.0 - sr) * stam_weight
            # Prefer high-finesse Cannon strikers in the attacking third!
            cannon_bonus = -2.2 if (bx > 200.0 and mk >= 6.8 and mspin >= 0.60) else (
                -1.4 if (bx > 180.0 and mk >= 6.8) else 0.0
            )
            sc = float(tti) + wrong_side_pen + stam_pen + cannon_bonus
            if i == mem.primary_slot:
                sc -= prim_hyst
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        fixo_slot = -1
        if others:
            fixo_anchor_x = clamp(bx - 222.0, -pitch_hw + 145.0, 95.0)
            fixo_anchor_y = clamp(by * 0.42, -120.0, 120.0)
            best_f_sc = 1e18
            for i in others:
                fsc = _hypot(mates[i][0] - fixo_anchor_x, mates[i][1] - fixo_anchor_y)
                if bx > -220.0:
                    fsc -= (1.0 - mates[i][6]) * 24.0
                # Strongly keep high-finesse strikers forward & Tank Fixo (slot 1, low spin) back!
                if mates[i][11] >= 0.60 and bx > -280.0:
                    fsc += 110.0
                elif i == 1 and bx > -320.0:
                    fsc -= 45.0
                if i == mem.fixo_slot:
                    fsc -= 38.0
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

        trap_active = (
            (not we_have_control)
            and (bx < 150.0)
            and (bx > -pitch_hw + 155.0)
            and (abs(by) > 150.0)
            and (opp_ball_dist < 60.0)
        )
        prim_beaten = mates[best_prim][0] > bx + 28.0

        far_post_threat = None
        if (not we_have_control) and bx < -50.0:
            best_tx = -110.0
            for ox, oy, ovx, ovy, _ in opps:
                if ox < best_tx and _hypot(ox - bx, oy - by) > 75.0:
                    if (oy * by <= 0.0) or abs(oy) < goal_hh + 30.0:
                        best_tx = ox
                        far_post_threat = (ox, oy, ovx, ovy)

        mates_in_box = 0
        for i in outfield:
            if i != best_prim and mates[i][0] > 460.0 and abs(mates[i][1]) < 165.0:
                mates_in_box += 1

        # =========================================================
        # CANNON-FEEDING PASS / WHIPPED CROSS / WALL-BANK FINDER
        # =========================================================
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        best_pass_val = 0.0
        best_pass_dist = 200.0
        cross_box_tapin = False
        is_bank_pass = False

        prim_max_kick = mates[best_prim][9]
        if (not our_kickoff) and (not opp_kickoff) and bx > -pitch_hw * 0.72:
            k_scale = prim_max_kick * 0.2
            min_dx = -180.0 if in_attack_corner else (-40.0 if bx > 460.0 else (-20.0 if bx > 330.0 else 45.0))
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _, mstam, _, _, mkick, _, mspin, _ = mates[i]
                if mx < bx + min_dx:
                    continue
                raw_dist = _hypot(mx - bx, my - by)
                if raw_dist < 80.0 or raw_dist > 640.0:
                    continue

                if (in_attack_corner or bx > 350.0) and raw_dist < 165.0:
                    pass_spd_est = 2.5 * k_scale
                elif raw_dist < 275.0:
                    pass_spd_est = 3.6 * k_scale
                else:
                    pass_spd_est = 4.7 * k_scale
                t_lead = clamp(raw_dist / max(2.0, pass_spd_est), 2.5, 16.0)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 32.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 32.0, pitch_hh - 32.0)

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opp_pred, 22.5)
                used_bank = False
                aim_pt = (lead_x, lead_y)

                if blk >= 0.54:
                    if best_pass_val > 2.5:
                        continue
                    bank = find_bank_pass_point(bx, by, lead_x, lead_y, opp_pred, pitch_hh, br)
                    if bank is not None and raw_dist < 480.0 and lead_x > bx + 65.0:
                        aim_pt = (bank[0], bank[1])
                        blk = bank[2] + 0.14
                        used_bank = True
                    else:
                        continue

                if lead_x > 140.0:
                    gb1 = lane_blocked_score(lead_x, lead_y, pitch_hw, -aim_corner_y, opp_pred, 22.5)
                    gb2 = lane_blocked_score(lead_x, lead_y, pitch_hw, aim_corner_y, opp_pred, 22.5)
                    min_gblk = gb1 if gb1 < gb2 else gb2
                else:
                    min_gblk = 0.5

                recv_space = 300.0
                for ox, oy, _, _, _ in opps:
                    rd = _hypot(ox - lead_x, oy - lead_y)
                    if rd < recv_space:
                        recv_space = rd
                space_bonus = min(recv_space, 150.0) * 0.0095
                fresh_bonus = (mstam - 0.5) * 0.35
                cannon_feed_bonus = 0.85 if (lead_x > 210.0 and mkick >= 6.8 and mspin >= 0.60) else (
                    0.65 if (lead_x > 210.0 and mkick >= 6.8) else 0.0
                )

                val = (
                    (lead_x - bx) * 0.012
                    - blk * 2.35
                    - min_gblk * 0.95
                    + space_bonus
                    + fresh_bonus
                    + cannon_feed_bonus
                )
                is_tapin = False

                if not used_bank:
                    if in_attack_corner and lead_x > pitch_hw - 290.0 and abs(lead_y) < goal_hh + 40.0:
                        val += 4.5
                        is_tapin = True
                    elif (
                        lead_x > 335.0
                        and abs(lead_y) < goal_hh + 40.0
                        and abs(lead_y - opp_gk[1]) > 52.0
                    ):
                        val += 3.7 + (1.6 if opp_gk_off_line else 0.0)
                        is_tapin = True
                    elif (
                        bx > 450.0
                        and abs(by) > 95.0
                        and lead_x > 360.0
                        and abs(lead_y) < 75.0
                        and min_gblk < 0.45
                    ):
                        val += 3.3
                        is_tapin = True
                    elif lead_x > 300.0 and abs(lead_y) < goal_hh + 55.0:
                        val += 1.65
                else:
                    val += 0.30

                if bx < 130.0 and lead_x > bx + 155.0 and recv_space > 80.0 and blk < 0.38:
                    val += 1.55
                if bx < 240.0 and (lead_y * by < -1800.0) and recv_space > 85.0 and lead_x > bx + 55.0:
                    val += 1.25
                if (
                    bx >= 200.0
                    and (lead_y * by < -1600.0)
                    and abs(lead_y - by) > 125.0
                    and blk < 0.40
                    and recv_space > 68.0
                ):
                    val += 1.25

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = aim_pt
                    best_pass_dist = raw_dist
                    cross_box_tapin = is_tapin
                    is_bank_pass = used_bank

        dyn_fixo_cap = 90.0 if mem.opp_avg_x < -15.0 else (112.0 if mem.opp_avg_x > 30.0 else 100.0)
        if mem.camp_ticks > 65:
            dyn_fixo_cap = min(dyn_fixo_cap, 90.0)

        # =========================================================
        # COMPUTE ACTIONS + CURVES PER PLAYER
        # =========================================================
        out = [NONE] * team_size
        curves = [0] * team_size

        for slot in range(team_size):
            px, py, pvx, pvy, pr, kick_cd, pstam, p_cruise, p_sacc, p_mkick, p_sabs, p_mspin, p_ccost = mates[slot]
            kick_range = pr + br + kick_margin
            dx_ball = bx - px
            dy_ball = by - py
            dist_ball = _hypot(dx_ball, dy_ball)
            can_kick = (dist_ball <= kick_range) and (kick_cd == 0)

            tx, ty = px, py
            arrive_tau = 8.0
            idle_radius = 1.5
            want_sprint = False
            want_kick = False
            kick_tier = KICK_STANDARD
            kick_curve = 0

            # =====================================================
            # ROLE 1: PORTERO-WALL ULTRA-REGEN GK (0.195 DIVE + 0.0085 REGEN!)
            # =====================================================
            if slot == best_gk:
                gk_tti = mate_tti[slot]
                gk_ti = gk_tti if gk_tti <= TRAJ_TICKS else TRAJ_TICKS
                gk_ix, gk_iy = txs[gk_ti], tys[gk_ti]
                in_box = (bx < -pitch_hw + 225.0) and (abs(by) < goal_hh + 75.0)
                gk_is_fastest = gk_tti <= best_mate_tti + 1 and gk_tti <= best_opp_tti + 2

                if shot_threat:
                    save_t = shot_t if shot_t < gk_tti else gk_tti
                    if save_t < 1:
                        save_t = 1
                    elif save_t > TRAJ_TICKS:
                        save_t = TRAJ_TICKS
                    sx, sy = txs[save_t], tys[save_t]
                    tx = clamp(sx - 5.0, -pitch_hw + 16.0, -pitch_hw + 145.0)
                    ty = clamp(sy, -goal_hh + 14.0, goal_hh - 14.0)
                    arrive_tau = 1.8
                    if pstam > 0.08 and (shot_t <= 42 or (shot_t <= 54 and abs(ty - py) > 28.0)):
                        want_sprint = True
                elif in_box and gk_is_fastest and bx < -pitch_hw + 185.0:
                    if opp_ball_dist >= 60.0:
                        rel_x, rel_y = best_relief_lane(gk_ix, gk_iy, opp_pred, pitch_hh)
                        dgx = rel_x - gk_ix
                        dgy = rel_y - gk_iy
                        dgl = max(1e-4, _hypot(dgx, dgy))
                        tx = gk_ix - (dgx / dgl) * 14.0
                        ty = gk_iy - (dgy / dgl) * 14.0
                    else:
                        tx = gk_ix - 12.0
                        ty = gk_iy
                    arrive_tau = 2.6
                    if pstam > 0.58 and opp_ball_dist < 95.0:
                        want_sprint = True
                else:
                    tx, ty = gk_angle_bisector_pos(bx, by, bvx, bvy, b_omega, pitch_hw, goal_hh, protect_lead)
                    arrive_tau = 4.8
                    if bx > -120.0 and pstam < 0.96:
                        idle_radius = 8.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    use_pwr = pstam >= 0.72
                    t_mult = TIER_MULT_POWER if use_pwr else TIER_MULT_STANDARD
                    imp = eff_kick_impulse(p_mkick, t_mult, pstam)
                    vx_a = bvx + imp * nx
                    vy_a = bvy + imp * ny
                    om_a = b_omega * KICK_SPIN_CARRYOVER if self.curve_enabled else 0.0
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh, om_a)) and vx_a > 0.85:
                        want_kick = True
                        kick_tier = KICK_POWER if use_pwr else KICK_STANDARD
                        kick_curve = 0

            # =====================================================
            # ROLE 2: PRIMARY (WAVE-1 GEGENPRESSER / EFFET-CANNON FINISHER)
            # =====================================================
            elif slot == best_prim:
                p_tti = mate_tti[slot]
                p_ti = p_tti if p_tti <= TRAJ_TICKS else TRAJ_TICKS
                ix, iy, ivx, ivy = txs[p_ti], tys[p_ti], tvxs[p_ti], tvys[p_ti]
                opp_close = opp_ball_dist
                contested_race = best_opp_tti <= p_tti + 5
                high_urgency = (opp_close < 58.0) or (best_opp_tti <= p_tti + 3)

                in_def_danger = (bx < -pitch_hw * 0.42) and (best_opp_tti <= p_tti + 10)
                shoot_min_x = 105.0 if p_mkick >= 6.8 else 155.0
                in_shoot_zone = (
                    ((bx > shoot_min_x) or (opp_gk_off_line and bx > -20.0))
                    and (abs(by) < goal_hh + 165.0)
                    and (not in_attack_corner)
                )

                shot_tier = KICK_POWER if pstam >= 0.44 else KICK_STANDARD
                shot_mult = TIER_MULT_POWER if shot_tier == KICK_POWER else TIER_MULT_STANDARD
                shot_cost = TIER_COST_POWER if shot_tier == KICK_POWER else TIER_COST_STANDARD
                shot_imp = eff_kick_impulse(p_mkick, shot_mult, pstam)

                if bx > -40.0 or opp_gk_off_line:
                    shot_y, shot_blk, shot_gk_gap, shot_unsaveable = best_goal_aim(
                        ix, iy, ivx, opp_pred, opp_gk, pitch_hw, aim_corner_y, shot_imp, opp_gk_speed_scale
                    )
                else:
                    shot_y, shot_blk, shot_gk_gap, shot_unsaveable = 0.0, 1.0, 0.0, False

                want_pass = False
                planned_tier = KICK_STANDARD
                planned_imp = eff_kick_impulse(p_mkick, TIER_MULT_STANDARD, pstam)

                if our_kickoff:
                    aim_x = 360.0 if ko_var < 2 else 280.0
                    aim_y = kickoff_side * (145.0 if ko_var < 2 else 205.0)
                elif opp_kickoff:
                    aim_x, aim_y = pitch_hw, 0.0
                elif lockdown_late and bx > 180.0 and abs(by) > 95.0 and opp_close < 135.0:
                    aim_x = pitch_hw - 55.0
                    aim_y = (pitch_hh - 40.0) if by >= 0.0 else -(pitch_hh - 40.0)
                    planned_tier = KICK_SOFT
                    planned_imp = eff_kick_impulse(p_mkick, TIER_MULT_SOFT, pstam)
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 95.0:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    else:
                        aim_x, aim_y = best_relief_lane(ix, iy, opp_pred, pitch_hh)
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    else:
                        cut_x = pitch_hw - 125.0
                        cut_y = -34.0 if by > 0.0 else 34.0
                        if lane_blocked_score(ix, iy, cut_x, cut_y, opp_pred, 21.0) > 0.55:
                            aim_x = pitch_hw - br
                            aim_y = (goal_hh + 26.0) if by > 0.0 else -(goal_hh + 26.0)
                        else:
                            aim_x, aim_y = cut_x, cut_y
                            planned_tier = KICK_MEDIUM
                            planned_imp = eff_kick_impulse(p_mkick, TIER_MULT_MEDIUM, pstam)
                elif in_shoot_zone:
                    aim_x, aim_y = pitch_hw, shot_y
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and abs(by) > 48.0
                        and (not shot_unsaveable)
                        and not (bx > 525.0 and shot_blk < 0.28)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    elif (
                        (not shot_unsaveable)
                        and shot_blk > 0.52
                        and pass_target_slot != -1
                        and best_pass_val > 1.15
                        and not (mates_in_box >= 1 and bx > 460.0 and shot_blk < 0.78)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    else:
                        if (not shot_unsaveable) and shot_blk > 0.58 and bx > 390.0:
                            bshot = find_bank_pass_point(ix, iy, pitch_hw, shot_y, opp_pred, pitch_hh, br)
                            if bshot is not None and bshot[2] < 0.38:
                                aim_x, aim_y = bshot[0], bshot[1]
                        planned_tier = shot_tier
                        planned_imp = shot_imp
                elif pass_target_slot != -1 and bx > -330.0 and (
                    opp_close < 130.0 or best_pass_val > 1.45 or is_bank_pass
                ):
                    aim_x, aim_y = pass_target_pt
                    want_pass = True
                elif 100.0 < bx < 525.0 and shot_blk > 0.38 and opp_close > 65.0:
                    top_blk = lane_blocked_score(ix, iy, min(pitch_hw - 110.0, ix + 240.0), -145.0, opp_pred, 26.0)
                    bot_blk = lane_blocked_score(ix, iy, min(pitch_hw - 110.0, ix + 240.0), 145.0, opp_pred, 26.0)
                    hs_sign = -1.0 if top_blk <= bot_blk else 1.0
                    aim_x = min(pitch_hw - 95.0, ix + 250.0)
                    aim_y = hs_sign * 145.0
                    planned_tier = KICK_MEDIUM
                    planned_imp = eff_kick_impulse(p_mkick, TIER_MULT_MEDIUM, pstam)
                else:
                    aim_x, aim_y = pitch_hw, shot_y * 0.58

                if want_pass:
                    if is_bank_pass and pstam >= 0.78 and p_mkick < 6.5:
                        planned_tier = KICK_POWER
                    elif (in_attack_corner or cross_box_tapin) and best_pass_dist < 165.0:
                        planned_tier = KICK_SOFT
                    elif best_pass_dist < (335.0 if p_mkick >= 6.8 else (290.0 if p_mkick >= 5.5 else 255.0)):
                        planned_tier = KICK_MEDIUM
                    else:
                        planned_tier = KICK_STANDARD
                    pmult = (
                        TIER_MULT_POWER if planned_tier == KICK_POWER
                        else (TIER_MULT_SOFT if planned_tier == KICK_SOFT
                              else (TIER_MULT_MEDIUM if planned_tier == KICK_MEDIUM else TIER_MULT_STANDARD))
                    )
                    planned_imp = eff_kick_impulse(p_mkick, pmult, pstam)

                gx = aim_x - ix
                gy = aim_y - iy
                g_len = max(1e-4, _hypot(gx, gy))
                aim_nx, aim_ny = gx / g_len, gy / g_len

                if not we_have_control and bx < 220.0 and abs(by) > 60.0:
                    shadow_y = -0.18 if by > 0.0 else 0.18
                    sn_x = aim_nx
                    sn_y = aim_ny + shadow_y
                    sl = max(1e-4, _hypot(sn_x, sn_y))
                    strike_nx, strike_ny = sn_x / sl, sn_y / sl
                else:
                    strike_nx, strike_ny = velocity_compensated_kick_dir(aim_nx, aim_ny, ivx, ivy, planned_imp)

                strike_dist = pr + br * 0.70
                app_x = ix - strike_nx * strike_dist
                app_y = iy - strike_ny * strike_dist

                behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
                perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

                if opp_kickoff:
                    tx, ty = -115.0, clamp(by * 0.4, -40.0, 40.0)
                    arrive_tau = 4.0
                elif behind_ball > -4.0:
                    if perp_err < 15.0 and dist_ball < 88.0:
                        tx, ty = ix + strike_nx * 5.0, iy + strike_ny * 5.0
                        arrive_tau = 1.9 if contested_race else (2.3 if not we_have_control else 2.5)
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

                dist_to_t = _hypot(tx - px, ty - py)
                if dist_to_t > 22.0 and not opp_kickoff:
                    if our_kickoff and pstam > 0.80:
                        want_sprint = True
                    elif abs(best_opp_tti - p_tti) <= 2 and bx > -160.0 and dist_ball > 28.0 and pstam > 0.84:
                        want_sprint = True
                    elif (not we_have_control) and bx < -380.0 and pstam > 0.48:
                        want_sprint = True
                    elif gegenpress_active and opp_close < 54.0 and dist_ball < 145.0 and (pstam - closest_opp_stam > 0.14) and pstam > 0.80:
                        want_sprint = True
                    elif we_have_control and bx > 360.0 and behind_ball > 0.0 and perp_err < 14.0 and pstam > 0.76:
                        want_sprint = True

                # --- Physics-Exact 4-Tier + Banana Curve Kick Decision ---
                if can_kick and dist_ball > 1e-4 and not opp_kickoff:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball

                    vx_s = bvx + shot_imp * nx
                    vy_s = bvy + shot_imp * ny
                    v_mag_s = _hypot(vx_s, vy_s)

                    if (bx > 100.0 or opp_gk_off_line) and not is_kick_own_goal_risk(
                        bx, by, vx_s, vy_s, pitch_hw, pitch_hh, goal_hh, b_omega * KICK_SPIN_CARRYOVER
                    ):
                        rem_s = p_sabs - shot_cost
                        valid_s, best_c, y_goal, gk_gap_shot, shot_lane_blk, is_true_unsaveable, t_goal = (
                            evaluate_curved_shot(
                                bx, by, vx_s, vy_s, b_omega, p_mspin, p_ccost, rem_s,
                                pitch_hw, pitch_hh, br, safe_goal_y,
                                opp_gk, opp_pred, opp_gk_speed_scale,
                                self.stamina_enabled, self.curve_enabled,
                            )
                        )
                        if valid_s:
                            sweeper_exposed = opp_gk_off_line and (shot_lane_blk < 0.30)
                            cannon_rocket = (
                                (shot_lane_blk < 0.54)
                                and (
                                    (v_mag_s > 7.1 and bx > 195.0 and gk_gap_shot > 19.0)
                                    or (v_mag_s > 6.4 and bx > 270.0 and gk_gap_shot > 15.0)
                                    or (v_mag_s > 5.8 and bx > 340.0 and gk_gap_shot > 13.0)
                                )
                            )
                            kill_zone_shot = (
                                (bx > (375.0 if p_mkick >= 6.8 else 430.0))
                                and (shot_lane_blk < 0.52)
                                and (gk_gap_shot > 20.0 or v_mag_s > 6.2)
                            )
                            rebound_shot_ok = (
                                ((bx > 345.0) and (mates_in_box >= 1) and (abs(y_goal) > 22.0))
                                or ((bx > 320.0) and (mates_in_box >= 2) and (abs(y_goal) > 18.0))
                            )
                            pressured_shot = (bx > 240.0) and (opp_close < 70.0) and (gk_gap_shot > 18.0)
                            if (
                                is_true_unsaveable
                                or sweeper_exposed
                                or cannon_rocket
                                or kill_zone_shot
                                or rebound_shot_ok
                                or pressured_shot
                                or (chase_deficit and bx > 260.0)
                            ):
                                want_kick = True
                                if bx > 625.0 and shot_lane_blk < 0.20 and p_mkick >= 6.5:
                                    kick_tier = KICK_STANDARD
                                    kick_curve = best_c if best_c != 0 and p_sabs - TIER_COST_STANDARD >= p_ccost else 0
                                else:
                                    kick_tier = shot_tier
                                    kick_curve = best_c

                    if not want_kick and in_def_danger:
                        clr_imp = eff_kick_impulse(p_mkick, TIER_MULT_STANDARD, pstam)
                        vx_c = bvx + clr_imp * nx
                        vy_c = bvy + clr_imp * ny
                        if (not is_kick_own_goal_risk(bx, by, vx_c, vy_c, pitch_hw, pitch_hh, goal_hh)) and vx_c > 1.1:
                            vm_c = _hypot(vx_c, vy_c)
                            cos_c = (vx_c * aim_nx + vy_c * aim_ny) / max(1e-4, vm_c)
                            if cos_c > 0.60 or opp_close < 48.0:
                                want_kick = True
                                kick_tier = KICK_STANDARD

                    if not want_kick and opp_close < 44.0 and bspeed < 0.72:
                        sc_tier = KICK_SOFT if pstam < 0.65 else KICK_MEDIUM
                        sc_imp = eff_kick_impulse(
                            p_mkick, TIER_MULT_SOFT if sc_tier == KICK_SOFT else TIER_MULT_MEDIUM, pstam
                        )
                        vx_sc = bvx + sc_imp * nx
                        vy_sc = bvy + sc_imp * ny
                        if (not is_kick_own_goal_risk(bx, by, vx_sc, vy_sc, pitch_hw, pitch_hh, goal_hh)) and vx_sc > 0.65:
                            want_kick = True
                            kick_tier = sc_tier

                    if not want_kick:
                        drive_tier = KICK_STANDARD if planned_tier == KICK_POWER else planned_tier
                        dmult = (
                            TIER_MULT_SOFT if drive_tier == KICK_SOFT
                            else (TIER_MULT_MEDIUM if drive_tier == KICK_MEDIUM else TIER_MULT_STANDARD)
                        )
                        drive_imp = eff_kick_impulse(p_mkick, dmult, pstam)
                        vx_p = bvx + drive_imp * nx
                        vy_p = bvy + drive_imp * ny
                        v_mag_p = _hypot(vx_p, vy_p)
                        if (
                            v_mag_p > 0.85
                            and not is_kick_own_goal_risk(bx, by, vx_p, vy_p, pitch_hw, pitch_hh, goal_hh)
                        ):
                            micro_carry = (
                                (not want_pass)
                                and (not in_attack_corner)
                                and (not lockdown_late)
                                and (350.0 < bx < 465.0)
                                and (opp_close > 92.0)
                                and (best_opp_tti > p_tti + 5)
                                and (v_mag_s < 6.4)
                                and we_have_control
                            )
                            if not micro_carry:
                                cos_align = (vx_p * aim_nx + vy_p * aim_ny) / v_mag_p
                                pass_thresh = (
                                    0.74 if high_urgency else (0.85 if is_bank_pass else 0.77)
                                )
                                if lockdown_late and bx > 180.0 and abs(by) > 95.0 and cos_align > 0.72:
                                    want_kick = True
                                    kick_tier = KICK_SOFT
                                elif in_attack_corner and cos_align > (0.75 if high_urgency else 0.79):
                                    want_kick = True
                                    kick_tier = drive_tier
                                    # Whipped outswinging corner cross away from opp GK!
                                    if self.curve_enabled and p_mspin >= 0.50 and pstam >= 0.62 and (not is_bank_pass):
                                        kick_curve = -75 if by > 0.0 else 75
                                elif want_pass and cos_align > pass_thresh:
                                    want_kick = True
                                    kick_tier = planned_tier
                                    # Whipped cross-box pass away from GK!
                                    if self.curve_enabled and cross_box_tapin and abs(by) > 105.0 and p_mspin >= 0.50 and pstam >= 0.62:
                                        kick_curve = -70 if by > 0.0 else 70
                                elif bx > 240.0 and cos_align > (0.84 if high_urgency else 0.90) and opp_close < 92.0:
                                    want_kick = True
                                    kick_tier = drive_tier
                                elif opp_close < 75.0 and cos_align > 0.78 and vx_p > 0.8:
                                    want_kick = True
                                    kick_tier = drive_tier
                                elif our_kickoff and cos_align > 0.82:
                                    want_kick = True
                                    kick_tier = KICK_STANDARD

            # =====================================================
            # ROLE 3: FIXO (TANK CANNON-FIXO & RESTVERTEIDIGUNG)
            # =====================================================
            elif slot == fixo_slot:
                f_tti = mate_tti[slot]
                f_ti = f_tti if f_tti <= TRAJ_TICKS else TRAJ_TICKS
                f_ix, f_iy = txs[f_ti], tys[f_ti]
                if opp_kickoff:
                    tx, ty = -255.0, 0.0
                    arrive_tau = 5.0
                elif our_kickoff:
                    tx, ty = -225.0, 0.0
                    arrive_tau = 7.0
                    idle_radius = 12.0
                elif (f_tti <= 10 and f_tti <= best_opp_tti + 1 and bx < 160.0) or (
                    (not we_have_control) and prim_beaten and bx < -180.0 and f_tti <= 15
                ):
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 3.0
                    if pstam > 0.45 and (prim_beaten or bx < -240.0):
                        want_sprint = True
                elif we_have_control:
                    fixo_max_x = (
                        -35.0 if lockdown_late
                        else (60.0 if protect_lead else (140.0 if chase_deficit else dyn_fixo_cap))
                    )
                    tx = clamp(bx - 222.0, -pitch_hw + 150.0, fixo_max_x)
                    ty = clamp(by * 0.42, -138.0, 138.0)
                    if bx > 110.0:
                        lurker = None
                        best_lx = 180.0
                        for ox, oy, _, _, _ in opps:
                            if ox < bx - 65.0 and ox < best_lx:
                                best_lx = ox
                                lurker = (ox, oy)
                        if lurker is not None:
                            tx = min(tx, max(-pitch_hw + 145.0, lurker[0] - 32.0))
                            ty = ty * 0.55 + clamp(lurker[1], -150.0, 150.0) * 0.45
                    arrive_tau = 6.8
                    if pstam < 0.88 and bx > -60.0:
                        idle_radius = 12.0
                else:
                    if bx < -240.0 and abs(by) > 158.0:
                        tx = clamp(bx - 95.0, -pitch_hw + 115.0, -230.0)
                        ty = clamp(by * 0.42, -95.0, 95.0)
                    elif bx < -340.0:
                        tx = clamp(bx - 125.0, -pitch_hw + 115.0, -200.0)
                        ty = clamp(by * 0.54, -115.0, 115.0)
                    else:
                        shift = -55.0 if lockdown_late else (-38.0 if protect_lead else 0.0)
                        tx = clamp(bx * 0.62 + (-pitch_hw) * 0.38 + shift, -pitch_hw + 135.0, 65.0)
                        ty = clamp(by * 0.52, -145.0, 145.0)
                    if danger_opp[0] < bx - 30.0 and danger_opp[0] < -60.0 and abs(danger_opp[1]) < 175.0:
                        tx = min(tx, danger_opp[0] - 28.0)
                        ty = ty * 0.45 + danger_opp[1] * 0.55
                        if _hypot(tx - px, ty - py) > 75.0 and pstam > 0.55 and bx < -180.0:
                            want_sprint = True
                    arrive_tau = 5.2
                    if bx > 80.0 and pstam < 0.82:
                        idle_radius = 11.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    f_imp_std = eff_kick_impulse(p_mkick, TIER_MULT_STANDARD, pstam)
                    vx_a = bvx + f_imp_std * nx
                    vy_a = bvy + f_imp_std * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        if bx > 80.0:
                            f_tier = KICK_POWER if pstam >= 0.48 else KICK_STANDARD
                            f_imp = eff_kick_impulse(
                                p_mkick, TIER_MULT_POWER if f_tier == KICK_POWER else TIER_MULT_STANDARD, pstam
                            )
                            vx_f = bvx + f_imp * nx
                            vy_f = bvy + f_imp * ny
                            hits_goal, y_goal, _ = ray_crosses_x(
                                bx, by, vx_f, vy_f, pitch_hw, pitch_hh, br, 60, b_omega * KICK_SPIN_CARRYOVER
                            )
                        else:
                            hits_goal, y_goal = False, 0.0
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2:
                            want_kick = True
                            kick_tier = KICK_POWER if pstam >= 0.48 else KICK_STANDARD
                        elif vx_a > 0.95:
                            if bx < -280.0 and opp_ball_dist > 52.0:
                                rel_x, rel_y = best_relief_lane(bx, by, opp_pred, pitch_hh)
                                rdx, rdy = rel_x - bx, rel_y - by
                                rl = max(1e-4, _hypot(rdx, rdy))
                                vm = max(1e-4, _hypot(vx_a, vy_a))
                                if (vx_a * rdx + vy_a * rdy) / (vm * rl) > 0.65:
                                    want_kick = True
                                    kick_tier = KICK_STANDARD
                            else:
                                want_kick = True
                                kick_tier = KICK_STANDARD

            # =====================================================
            # ROLE 4 & 5: ALAS (EFFET-CANNON STRIKERS & WAVE-2 PRESS)
            # =====================================================
            else:
                is_top = slot == ala_top
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti = mate_tti[slot]
                w_ti = w_tti if w_tti <= TRAJ_TICKS else TRAJ_TICKS
                w_ix, w_iy, w_ivx, w_ivy = txs[w_ti], tys[w_ti], tvxs[w_ti], tvys[w_ti]

                if opp_kickoff:
                    tx = -205.0
                    ty = lane_sign * 145.0
                    arrive_tau = 5.0
                elif our_kickoff:
                    burst_me = lane_sign == kickoff_side
                    tx = 110.0 if burst_me else -50.0
                    ty = lane_sign * 145.0
                    arrive_tau = 4.6
                    if burst_me and pstam > 0.78:
                        want_sprint = True
                elif (
                    w_tti <= (18 if (we_have_control or bvx > 0.4) else 12)
                    and w_tti <= best_opp_tti + 2
                    and bx > 85.0
                ):
                    w_shot_tier = KICK_POWER if pstam >= 0.48 else KICK_STANDARD
                    w_shot_imp = eff_kick_impulse(
                        p_mkick, TIER_MULT_POWER if w_shot_tier == KICK_POWER else TIER_MULT_STANDARD, pstam
                    )
                    shot_y, _, _, _ = best_goal_aim(
                        w_ix, w_iy, w_ivx, opp_pred, opp_gk, pitch_hw, aim_corner_y, w_shot_imp, opp_gk_speed_scale
                    )
                    gx = pitch_hw - w_ix
                    gy = shot_y - w_iy
                    gl = max(1e-4, _hypot(gx, gy))
                    snx, sny = velocity_compensated_kick_dir(gx / gl, gy / gl, w_ivx, w_ivy, w_shot_imp)
                    sdist = pr + br * 0.68
                    tx = w_ix - snx * sdist
                    ty = w_iy - sny * sdist
                    arrive_tau = 2.4
                    if pstam > 0.66 and bx > 180.0 and _hypot(tx - px, ty - py) > 22.0:
                        want_sprint = True
                elif attack_shot_live:
                    if not ball_on_my_side:
                        tx = pitch_hw - 96.0
                        ty = lane_sign * 48.0
                    else:
                        tx = pitch_hw - 144.0
                        ty = lane_sign * 24.0
                    arrive_tau = 3.2
                    if pstam > 0.50 and _hypot(tx - px, ty - py) > 28.0:
                        want_sprint = True
                elif we_have_control:
                    if not ball_on_my_side:
                        if bx > 140.0:
                            tx = clamp(bx + 188.0, 445.0, pitch_hw - 76.0)
                            ty = lane_sign * clamp(94.0 - max(0.0, (bx - 220.0) * 0.21), 42.0, 96.0)
                        else:
                            tx = clamp(bx + 295.0, 18.0, pitch_hw - 88.0)
                            ty = lane_sign * 144.0
                        arrive_tau = 5.6
                        if pstam > 0.84 and bx > 220.0 and _hypot(tx - px, ty - py) > 110.0:
                            want_sprint = True
                        elif pstam < 0.88:
                            idle_radius = 12.0
                    else:
                        if in_attack_corner:
                            tx = pitch_hw - 148.0
                            ty = -lane_sign * 24.0
                        elif bx > 360.0:
                            tx = clamp(bx - 40.0, 355.0, pitch_hw - 158.0)
                            ty = lane_sign * 82.0
                        else:
                            tx = clamp(bx + 94.0, -210.0, pitch_hw - 150.0)
                            ty = lane_sign * 190.0
                        arrive_tau = 5.8
                        if pstam < 0.86 and bx < 220.0:
                            idle_radius = 10.5
                else:
                    if ball_on_my_side:
                        if trap_active or (gegenpress_active and pstam > 0.80 and (pstam - closest_opp_stam > 0.10)):
                            tx = clamp(bx - 46.0, -pitch_hw + 165.0, 210.0)
                            ty = clamp(by - lane_sign * 38.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                            arrive_tau = 4.0
                            if pstam > 0.80 and _hypot(tx - px, ty - py) > 40.0:
                                want_sprint = True
                        else:
                            tx = clamp(bx - 112.0, -pitch_hw + 185.0, 220.0)
                            ty = clamp(by * 0.72 + lane_sign * 40.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                            arrive_tau = 6.0
                    else:
                        if far_post_threat is not None and (far_post_threat[1] * lane_sign > -25.0):
                            tx = clamp(far_post_threat[0] - 26.0, -pitch_hw + 125.0, 180.0)
                            ty = clamp(far_post_threat[1] * 0.88, -goal_hh - 55.0, goal_hh + 55.0)
                            arrive_tau = 5.0
                            if pstam > 0.48 and bx < -220.0 and _hypot(tx - px, ty - py) > 55.0:
                                want_sprint = True
                        elif bx < -180.0 and (not protect_lead):
                            tx = clamp(bx + 120.0, -pitch_hw + 210.0, 95.0)
                            ty = lane_sign * 102.0
                            arrive_tau = 6.2
                        else:
                            tuck_y = 78.0 if lockdown_late else 92.0
                            tx = clamp(bx - 78.0, -pitch_hw + 210.0, 235.0)
                            ty = lane_sign * tuck_y
                            arrive_tau = 6.2
                            if pstam < 0.86:
                                idle_radius = 12.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    w_tier = KICK_POWER if pstam >= 0.44 else KICK_STANDARD
                    w_cost = TIER_COST_POWER if w_tier == KICK_POWER else TIER_COST_STANDARD
                    w_imp = eff_kick_impulse(
                        p_mkick, TIER_MULT_POWER if w_tier == KICK_POWER else TIER_MULT_STANDARD, pstam
                    )
                    vx_a = bvx + w_imp * nx
                    vy_a = bvy + w_imp * ny
                    if not is_kick_own_goal_risk(
                        bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh, b_omega * KICK_SPIN_CARRYOVER
                    ):
                        if bx > 80.0:
                            rem_w = p_sabs - w_cost
                            valid_w, best_wc, y_goal, _, _, _, _ = evaluate_curved_shot(
                                bx, by, vx_a, vy_a, b_omega, p_mspin, p_ccost, rem_w,
                                pitch_hw, pitch_hh, br, safe_goal_y,
                                opp_gk, opp_pred, opp_gk_speed_scale,
                                self.stamina_enabled, self.curve_enabled,
                            )
                        else:
                            valid_w, best_wc, y_goal = False, 0, 0.0
                        if valid_w and vx_a > 1.1:
                            want_kick = True
                            kick_tier = w_tier
                            kick_curve = best_wc
                        elif vx_a > 1.35 and bx < -120.0:
                            want_kick = True
                            kick_tier = KICK_STANDARD
                        elif bx > 260.0:
                            for j in outfield:
                                if j == slot:
                                    continue
                                jmx, jmy = mates[j][0], mates[j][1]
                                if jmx > 370.0 and abs(jmy) < goal_hh + 45.0 and abs(jmy - by) > 65.0:
                                    ldx = jmx - bx
                                    ldy = jmy - by
                                    ld = _hypot(ldx, ldy)
                                    if 60.0 < ld < 330.0:
                                        l_tier = KICK_SOFT if ld < 170.0 else KICK_MEDIUM
                                        l_imp = eff_kick_impulse(
                                            p_mkick,
                                            TIER_MULT_SOFT if l_tier == KICK_SOFT else TIER_MULT_MEDIUM,
                                            pstam,
                                        )
                                        vx_l = bvx + l_imp * nx
                                        vy_l = bvy + l_imp * ny
                                        vm_l = _hypot(vx_l, vy_l)
                                        if vm_l > 0.9 and vx_l > 0.2:
                                            cos_l = (vx_l * ldx + vy_l * ldy) / (vm_l * ld)
                                            if cos_l > 0.85 and lane_blocked_score(bx, by, jmx, jmy, opp_pred, 21.0) < 0.45:
                                                want_kick = True
                                                kick_tier = l_tier
                                                if self.curve_enabled and abs(by) > 105.0 and p_mspin >= 0.50 and pstam >= 0.62:
                                                    kick_curve = -65 if by > 0.0 else 65
                                                break

            # --- Anti-Clumping Teammate Separation ---
            if slot != best_gk:
                sep_x = 0.0
                sep_y = 0.0
                min_sep = 48.0 if slot != best_prim else 34.0
                min_sep_sq = min_sep * min_sep
                for j in range(team_size):
                    if j == slot:
                        continue
                    mx, my = mates[j][0], mates[j][1]
                    sdx = px - mx
                    sdy = py - my
                    sd2 = sdx * sdx + sdy * sdy
                    if 1e-6 < sd2 < min_sep_sq:
                        sd = _sqrt(sd2)
                        push = (min_sep - sd) * 1.1
                        sep_x += (sdx / sd) * push
                        sep_y += (sdy / sd) * push
                tx += sep_x
                ty += sep_y

            can_sprint_now = want_sprint and (not want_kick) and (pstam > 0.06) and self.stamina_enabled
            base_a = p_sacc if can_sprint_now else p_cruise
            eff_accel = base_a * (0.65 + 0.35 * pstam)
            bits = steer_to_point(
                px, py, pvx, pvy, tx, ty,
                arrive_tau=arrive_tau,
                eff_accel=eff_accel,
                idle_radius=idle_radius,
            )

            if want_kick:
                bits |= KICK | kick_tier
            elif can_sprint_now and (bits & (UP | DOWN | LEFT | RIGHT)):
                bits |= SPRINT

            if team == 1:
                bits = mirror_bits_x(bits)
                kick_curve = -kick_curve

            out[slot] = bits
            curves[slot] = kick_curve if want_kick else 0

        return out, curves


def main() -> None:
    gc.disable()
    bot = EffetBlitzBot()
    stdin = sys.stdin
    stdout = sys.stdout
    loads = json.loads
    dumps = json.dumps

    for raw in stdin:
        raw = raw.strip()
        if not raw:
            continue
        msg = loads(raw)
        mtype = msg.get("type")

        if mtype == "step_batch":
            actions = []
            for st in msg["states"]:
                inp, crv = bot.act_for_match(st)
                actions.append({"matchId": st["matchId"], "inputs": inp, "curves": crv})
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
