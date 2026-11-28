#!/usr/bin/env python3
"""
LiberoCurvaFC (team_06, tournament_v5 — Full Physics: Stamina + 4-Tier Kick + 2D Magnus Curve + 6-Stat)
Pure Python 3 stdlib 5v5 HaxBall Bot (`huge` 1500x640, `--stamina --variable-kick --curve-shots --player-stats --timeout-ms 16`).

Tactical & 6-Stat Zero-Sum Identity:
  **Sweeper-Keeper Cannon Playmaker & Magnus Curva Wingers**
  - Slot 0 (Libero Cannon GK): +1.0 cruise, +0.4 sprint (0.18125 dive), +1.0 kick (7.20 / 9.36 PWR),
    -1.0 stamina (0.80), -0.4 regen (0.0049), -1.0 finesse (0.35). Dumps finesse to gain +1.0 free stat weight!
  - Slot 1 (Kaiser Tank Fixo): +1.0 cruise, -1.0 sprint (0.150), +1.0 kick (7.20 / 9.36 PWR),
    +1.0 stamina (1.25 MAX tank!), -1.0 regen, -1.0 finesse. Ironclad Restverteidigung + cannon switches.
  - Slot 2 (Kimmich Curva Pivot): +1.0 cruise, -1.0 sprint (0.150), +1.0 kick (7.20), +0.6 stamina (1.15 tank!),
    -1.0 regen, -0.6 finesse (0.47 spin). Box-to-box controller with 1.15 stamina tank & edge-of-box curlers.
  - Slots 3 & 4 (Curva Cannon Wingers): +1.0 cruise, -1.0 sprint (0.150), +1.0 kick (7.20 / 9.36 PWR),
    0.0 stamina (1.00), -1.0 regen, 0.0 finesse (0.65 spin). Bend shots around central blocks & linear GKs!

Full v5 Physics & 60 FPS Zero-Fault Engineering:
  - Exact 2D Magnus trajectory solver (`v += 0.015 * omega * (-vy, vx)`, `omega *= 0.985`, wall `0.50x` + `0.08` english)
    with zero-overhead straight-line fast path when `omega == 0.0`.
  - Canonical Red/Blue symmetry: mirrors `ballOmega` and output `curves` by `attack_dir` (`+1` Red, `-1` Blue).
  - Multi-tier curved shot solver (`eval_curved_shot`) scanning `curves in (0, -100, 100, -60, 60)` across
    `POWER` and `STANDARD` with exact stamina-priority deduction and curved-corridor blockage checks.
  - O(1) geometric 8-way PD steering, coarse-to-fine TTI, `gc.disable()`, and cached attributes -> < 2ms/batch-10.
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

# Zero-Sum 6-Stat 5-Player Roster (`cruise + sprint + kick + stamina + regen + finesse == 0.0`)
ROSTER: list[dict[str, float]] = [
    # Slot 0: Apex Max-Dive Ultra-Regen GK (0.125 cruise, 0.195 MAX dive!, 4.00 kick, 0.832 stam, 0.0085 MAX regen!)
    {"cruise": 1.0, "sprint": 0.84, "kick": -1.0, "stamina": -0.84, "regen": 1.0, "finesse": -1.0},
    # Slot 1: Kaiser Tank Fixo (0.125 cruise, 0.150 sprint, 7.20 kick, 1.25 MAX stamina tank!)
    {"cruise": 1.0, "sprint": -1.0, "kick": 1.0, "stamina": 1.0, "regen": -1.0, "finesse": -1.0},
    # Slot 2: Kimmich Curva Pivot (0.125 cruise, 0.150 sprint, 7.20 kick, 1.15 stamina tank, 0.47 spin)
    {"cruise": 1.0, "sprint": -1.0, "kick": 1.0, "stamina": 0.6, "regen": -1.0, "finesse": -0.6},
    # Slot 3: Curva Tank Winger Top (0.125 cruise, 0.150 sprint, 7.20 kick, 1.10 stam tank!, 0.53 spin)
    {"cruise": 1.0, "sprint": -1.0, "kick": 1.0, "stamina": 0.4, "regen": -1.0, "finesse": -0.4},
    # Slot 4: Curva Tank Winger Bot (0.125 cruise, 0.150 sprint, 7.20 kick, 1.10 stam tank!, 0.53 spin)
    {"cruise": 1.0, "sprint": -1.0, "kick": 1.0, "stamina": 0.4, "regen": -1.0, "finesse": -0.4},
]

# Baseline physics constants (huge stadium: 1500x640, goal 210, kickoff_radius 100)
BASE_ACCEL = 0.100
PLAYER_DAMPING = 0.96
INV_PLAYER_DAMPING = 1.0 / PLAYER_DAMPING
INV_ONE_MINUS_DAMP = 1.0 / (1.0 - PLAYER_DAMPING)  # 25.0
BALL_DAMPING = 0.99
BALL_WALL_RESTITUTION = 0.5
BASE_KICK_STRENGTH = 5.0
GOALPOST_RADIUS = 8.0
BASE_MAX_SPEED = BASE_ACCEL * INV_ONE_MINUS_DAMP  # 2.5
BASE_SPRINT_MULT = 1.35
MATCH_TICKS = 10800

# 2D Magnus Curve Physics Constants
MAGNUS_COEF = 0.015
SPIN_DAMPING = 0.985
KICK_SPIN_CARRYOVER = 0.25
WALL_SPIN_RETENTION = 0.50
WALL_ENGLISH_COEF = 0.08
MAX_CURVE_STAM_COST = 0.10
BASE_MAX_SPIN = 0.65

INV_SQRT2 = 0.7071067811865475
TAN_67_5 = 2.414213562373095  # sqrt(2) + 1

_sqrt = math.sqrt
_hypot = math.hypot

# Precomputed unit-scale player kinematics tables for t = 0..65 ticks (at BASE_ACCEL = 0.100)
MAX_PRED_TICKS = 65
TRAJ_TICKS = 62
DRIFT_FACTOR = [0.0] * (MAX_PRED_TICKS + 1)
REACH_RADIUS = [0.0] * (MAX_PRED_TICKS + 1)
_d = 1.0
for _t in range(1, MAX_PRED_TICKS + 1):
    _d *= PLAYER_DAMPING
    DRIFT_FACTOR[_t] = (1.0 - _d) * INV_ONE_MINUS_DAMP * PLAYER_DAMPING
    REACH_RADIUS[_t] = BASE_MAX_SPEED * (_t - (1.0 - _d) * INV_ONE_MINUS_DAMP)

CURVE_CANDS = (0, -100, 100, -60, 60)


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


def eff_kick_strength(max_kick: float, tier_mult: float, stam_ratio: float) -> float:
    return max_kick * tier_mult * (0.70 + 0.30 * stam_ratio)


def compute_post_kick_omega(
    bomega: float,
    curve_req: int,
    stam_raw: float,
    linear_stam_cost: float,
    max_spin: float,
    curve_cost_mult: float,
) -> float:
    """Exact engine stamina-priority curve resolution after linear kick deduction."""
    base_omega = bomega * KICK_SPIN_CARRYOVER
    if curve_req == 0:
        return base_omega
    req_mag = abs(curve_req) * 0.01
    rem_stam = stam_raw - linear_stam_cost
    if rem_stam <= 0.0:
        return base_omega
    eff_cost = MAX_CURVE_STAM_COST * curve_cost_mult
    if eff_cost > 1e-6:
        affordable = rem_stam / eff_cost
        if affordable > 1.0:
            affordable = 1.0
        actual_mag = req_mag if req_mag < affordable else affordable
    else:
        actual_mag = req_mag
    delta = actual_mag * max_spin if curve_req > 0 else -actual_mag * max_spin
    res = base_omega + delta
    if res > 1.0:
        return 1.0
    if res < -1.0:
        return -1.0
    return res


def steer_to_point(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    arrive_tau: float = 8.0,
    stam_raw: float = 1.0,
    stam_ratio: float = 1.0,
    cruise_accel: float = BASE_ACCEL,
    sprint_mult: float = BASE_SPRINT_MULT,
    want_sprint: bool = False,
    idle_deadband: float = 0.0,
    _sqrt=_sqrt,
) -> int:
    """O(1) exact attribute-aware 8-way PD steering controller (mathematically identical to 9-dir search)."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    v2 = pvx * pvx + pvy * pvy

    if idle_deadband > 0.0 and d2 <= idle_deadband * idle_deadband and v2 < 0.45:
        return NONE
    if d2 < 1.69 and v2 < 0.025:
        return NONE

    can_sprint = want_sprint and (stam_raw > 0.06) and (d2 > 100.0 or (arrive_tau <= 2.6 and d2 > 25.0))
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
    _sqrt=_sqrt,
) -> list[tuple[float, float, float, float]]:
    """Exact v5 ball trajectory solver with 2D Magnus force, 0.985 spin damping, and 0.50x/0.08 wall english."""
    max_y = pitch_hh - br
    neg_max_y = -max_y
    max_x = pitch_hw - br
    neg_max_x = -max_x
    ghh_m = goal_hh - br
    x, y, vx, vy = bx, by, bvx, bvy
    traj: list[tuple[float, float, float, float]] = [(x, y, vx, vy)]
    append = traj.append

    if bomega == 0.0:
        # Zero-overhead straight-line fast path
        for _ in range(ticks):
            x += vx
            y += vy
            if y > max_y:
                y = max_y - (y - max_y) * 0.5
                if vy > 0.0:
                    vy = -vy * 0.5
            elif y < neg_max_y:
                y = neg_max_y + (neg_max_y - y) * 0.5
                if vy < 0.0:
                    vy = -vy * 0.5
            if y > ghh_m or y < -ghh_m:
                if x > max_x:
                    x = max_x - (x - max_x) * 0.5
                    if vx > 0.0:
                        vx = -vx * 0.5
                elif x < neg_max_x:
                    x = neg_max_x + (neg_max_x - x) * 0.5
                    if vx < 0.0:
                        vx = -vx * 0.5
            vx *= 0.99
            vy *= 0.99
            append((x, y, vx, vy))
        return traj

    omega = bomega
    for _ in range(ticks):
        # Stage 3: Magnus lateral acceleration + position integration
        if omega != 0.0:
            mo = MAGNUS_COEF * omega
            nvx = vx - mo * vy
            nvy = vy + mo * vx
            vx, vy = nvx, nvy
        x += vx
        y += vy

        # Stage 4: Wall bounces with 0.50x spin retention & 0.08 tangential english
        if y > max_y:
            y = max_y - (y - max_y) * 0.5
            if vy > 0.0:
                if omega != 0.0:
                    spd = _sqrt(vx * vx + vy * vy)
                    vy = -vy * 0.5
                    vx += WALL_ENGLISH_COEF * omega * spd
                    omega *= WALL_SPIN_RETENTION
                else:
                    vy = -vy * 0.5
        elif y < neg_max_y:
            y = neg_max_y + (neg_max_y - y) * 0.5
            if vy < 0.0:
                if omega != 0.0:
                    spd = _sqrt(vx * vx + vy * vy)
                    vy = -vy * 0.5
                    vx -= WALL_ENGLISH_COEF * omega * spd
                    omega *= WALL_SPIN_RETENTION
                else:
                    vy = -vy * 0.5

        if y > ghh_m or y < -ghh_m:
            if x > max_x:
                x = max_x - (x - max_x) * 0.5
                if vx > 0.0:
                    if omega != 0.0:
                        spd = _sqrt(vx * vx + vy * vy)
                        vx = -vx * 0.5
                        vy -= WALL_ENGLISH_COEF * omega * spd
                        omega *= WALL_SPIN_RETENTION
                    else:
                        vx = -vx * 0.5
            elif x < neg_max_x:
                x = neg_max_x + (neg_max_x - x) * 0.5
                if vx < 0.0:
                    if omega != 0.0:
                        spd = _sqrt(vx * vx + vy * vy)
                        vx = -vx * 0.5
                        vy += WALL_ENGLISH_COEF * omega * spd
                        omega *= WALL_SPIN_RETENTION
                    else:
                        vx = -vx * 0.5

        # Stage 5: Exponential velocity & spin damping
        vx *= 0.99
        vy *= 0.99
        if omega != 0.0:
            omega *= SPIN_DAMPING
            if -1e-6 < omega < 1e-6:
                omega = 0.0
        append((x, y, vx, vy))
    return traj


def compute_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    traj: list[tuple[float, float, float, float]],
    reach_bonus: float = 24.0,
    accel_scale: float = 1.0,
    _drift=DRIFT_FACTOR,
    _reach=REACH_RADIUS,
    _sqrt=_sqrt,
) -> tuple[int, float, float, float, float]:
    """Fast coarse-to-fine earliest tick t where player reaches traj[t]."""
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

    t_last = n - 1
    if t_last % 4 != 0:
        for tm in range(t_last - (t_last % 4) + 1, n):
            bmx, bmy, bmvx, bmvy = traj[tm]
            dfm = _drift[tm]
            emx = bmx - (px + pvx * dfm)
            emy = bmy - (py + pvy * dfm)
            rm = _reach[tm] * accel_scale + reach_bonus
            if emx * emx + emy * emy <= rm * rm:
                return tm, bmx, bmy, bmvx, bmvy

    last_x, last_y, last_vx, last_vy = traj[-1]
    lx = last_x - px
    ly = last_y - py
    dist = _sqrt(lx * lx + ly * ly)
    est = int(dist / max(1.3, 2.25 * accel_scale)) + 4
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
    _sqrt=_sqrt,
) -> int:
    """Fast early-exit TTI for opponents (aborts immediately once t >= cap_t)."""
    b0x, b0y, _, _ = traj[0]
    dx0 = b0x - px
    dy0 = b0y - py
    if dx0 * dx0 + dy0 * dy0 <= reach_bonus * reach_bonus:
        return 0

    n = len(traj)
    limit = cap_t + 1 if cap_t + 1 < n else n
    for t in range(4, limit, 4):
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

    if limit < n:
        rem_start = ((limit - 1) // 4) * 4 + 1
        for tm in range(rem_start, limit):
            bmx, bmy, _, _ = traj[tm]
            dfm = _drift[tm]
            emx = bmx - (px + pvx * dfm)
            emy = bmy - (py + pvy * dfm)
            rm = _reach[tm] * accel_scale + reach_bonus
            if emx * emx + emy * emy <= rm * rm:
                return tm
        return cap_t

    last_x, last_y, _, _ = traj[-1]
    lx = last_x - px
    ly = last_y - py
    dist = _sqrt(lx * lx + ly * ly)
    est = int(dist / max(1.3, 2.25 * accel_scale)) + 4
    return n if n > est else est


def ray_crosses_x_curved(
    x0: float,
    y0: float,
    vx: float,
    vy: float,
    omega0: float,
    target_x: float,
    pitch_hh: float,
    br: float = 10.0,
    max_ticks: int = 68,
    _sqrt=_sqrt,
) -> tuple[bool, float, int, float, float]:
    """Simulate a damped+curved ball (with sideline bounce/english) to check crossing target_x.
    Returns (hits, y_cross, t_cross, mid_x, mid_y) where (mid_x, mid_y) is midpoint for curved block checks."""
    if (target_x > x0 and vx <= 0.1) or (target_x < x0 and vx >= -0.1):
        return False, y0, max_ticks, x0, y0
    x, y, cvx, cvy, omega = x0, y0, vx, vy, omega0
    going_right = target_x > x0
    max_y = pitch_hh - br
    neg_max_y = -max_y
    mid_x = x0
    mid_y = y0
    mid_t = 0
    # Approximate midpoint tick
    est_t = int(abs(target_x - x0) / max(1.5, abs(vx)))
    half_est = est_t >> 1
    if half_est < 2:
        half_est = 2

    if omega == 0.0:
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
            if t == half_est:
                mid_x, mid_y = x, y
                mid_t = t
            if (going_right and x >= target_x) or ((not going_right) and x <= target_x):
                if mid_t == 0:
                    mid_x, mid_y = (x0 + x) * 0.5, (y0 + y) * 0.5
                return True, y, t, mid_x, mid_y
        return False, y, max_ticks, mid_x, mid_y

    for t in range(1, max_ticks + 1):
        if omega != 0.0:
            mo = MAGNUS_COEF * omega
            nvx = cvx - mo * cvy
            nvy = cvy + mo * cvx
            cvx, cvy = nvx, nvy
        x += cvx
        y += cvy
        if y > max_y:
            y = max_y - (y - max_y) * 0.5
            if cvy > 0.0:
                if omega != 0.0:
                    spd = _sqrt(cvx * cvx + cvy * cvy)
                    cvy = -cvy * 0.5
                    cvx += WALL_ENGLISH_COEF * omega * spd
                    omega *= WALL_SPIN_RETENTION
                else:
                    cvy = -cvy * 0.5
        elif y < neg_max_y:
            y = neg_max_y + (neg_max_y - y) * 0.5
            if cvy < 0.0:
                if omega != 0.0:
                    spd = _sqrt(cvx * cvx + cvy * cvy)
                    cvy = -cvy * 0.5
                    cvx -= WALL_ENGLISH_COEF * omega * spd
                    omega *= WALL_SPIN_RETENTION
                else:
                    cvy = -cvy * 0.5
        cvx *= 0.99
        cvy *= 0.99
        if omega != 0.0:
            omega *= SPIN_DAMPING
            if -1e-6 < omega < 1e-6:
                omega = 0.0
        if t == half_est:
            mid_x, mid_y = x, y
            mid_t = t
        if (going_right and x >= target_x) or ((not going_right) and x <= target_x):
            if mid_t == 0:
                mid_x, mid_y = (x0 + x) * 0.5, (y0 + y) * 0.5
            return True, y, t, mid_x, mid_y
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
    """Return True if post-kick velocity + spin carryover sends ball dangerously toward own goal."""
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
    opps_pred: list[tuple[float, float, float]],
    corridor_r: float = 24.0,
    _sqrt=_sqrt,
) -> float:
    """Ultra-fast inlined blockage score using precomputed opponent lookaheads."""
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 1e-6:
        return 0.0
    inv_ab = 1.0 / ab_len_sq
    block = 0.0
    for pox, poy, ostam_c in opps_pred:
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_ab
        if 0.04 < t < 0.98:
            dx = pox - (ax + abx * t)
            dy = poy - (ay + aby * t)
            d2 = dx * dx + dy * dy
            eff_r = corridor_r + t * ostam_c
            if d2 < eff_r * eff_r:
                block += 1.0 - _sqrt(d2) / eff_r
    return block


def curved_lane_blocked(
    ax: float,
    ay: float,
    mx: float,
    my: float,
    bx: float,
    by: float,
    opps_pred: list[tuple[float, float, float]],
    corridor_r: float = 21.0,
) -> float:
    """2-segment piecewise blockage check for a curved shot trajectory."""
    b1 = lane_blocked_score(ax, ay, mx, my, opps_pred, corridor_r)
    b2 = lane_blocked_score(mx, my, bx, by, opps_pred, corridor_r)
    return b1 + b2


def velocity_compensated_kick_dir(
    aim_nx: float,
    aim_ny: float,
    bvx: float,
    bvy: float,
    kick_str: float = BASE_KICK_STRENGTH,
    _sqrt=_sqrt,
) -> tuple[float, float]:
    """Compute unit kick normal u so (bvel + kick_str * u) aligns with (aim_nx, aim_ny)."""
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny

    denom = kick_str if kick_str > 1.5 else 1.5
    u_perp_x = -v_perp_x / denom
    u_perp_y = -v_perp_y / denom
    u_perp_sq = u_perp_x * u_perp_x + u_perp_y * u_perp_y
    if u_perp_sq > 0.5184:  # 0.72^2
        scale = 0.72 / _sqrt(u_perp_sq)
        u_perp_x *= scale
        u_perp_y *= scale
        u_perp_sq = 0.5184

    u_par = _sqrt(1.0 - u_perp_sq if u_perp_sq < 0.99 else 0.01)
    ux = u_par * aim_nx + u_perp_x
    uy = u_par * aim_ny + u_perp_y
    ul = _sqrt(ux * ux + uy * uy)
    if ul < 1e-6:
        return aim_nx, aim_ny
    return ux / ul, uy / ul


def libero_gk_pos(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    bomega: float,
    pitch_hw: float,
    goal_hh: float,
    protect_mode: bool = False,
    opp_cannon_seen: bool = False,
) -> tuple[float, float]:
    """Sightline-safe angle-bisector Libero GK positioning with anti-cannon & anti-curve anticipation."""
    p1x, p1y = -pitch_hw, -goal_hh + 10.0
    p2x, p2y = -pitch_hw, goal_hh - 10.0
    d1x, d1y = p1x - bx, p1y - by
    d2x, d2y = p2x - bx, p2y - by
    l1 = max(1.0, _sqrt(d1x * d1x + d1y * d1y))
    l2 = max(1.0, _sqrt(d2x * d2x + d2y * d2y))
    bis_x = d1x / l1 + d2x / l2
    bis_y = d1y / l1 + d2y / l2
    bl = max(1e-4, _sqrt(bis_x * bis_x + bis_y * bis_y))
    bis_x /= bl
    bis_y /= bl

    ball_dist = _sqrt((bx + pitch_hw) * (bx + pitch_hw) + by * by)
    cannon_pull = -5.0 if opp_cannon_seen else 0.0
    if bx < -260.0:
        max_d = (36.0 if protect_mode else 40.0) + cannon_pull
        depth = clamp(18.0 + (ball_dist - 110.0) * 0.065, 16.0, max_d)
    else:
        max_d = (48.0 if protect_mode else 56.0) + cannon_pull
        depth = clamp(24.0 + (ball_dist - 240.0) * 0.048, 20.0, max_d)

    if bvx < -3.0 and bx < 220.0:
        depth = max(18.0, depth - 15.0)
    elif bvx < -1.8:
        depth = max(18.0, depth - 11.0)

    target_x = -pitch_hw + depth
    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    # Anticipate lateral Magnus bend on incoming spinning shots
    curve_shift = 0.0
    if bvx < -1.5 and bomega != 0.0:
        # Moving toward -X (bvx < 0): vy_next = vy + 0.015 * omega * bvx (opposite sign of omega!)
        curve_shift = clamp(bomega * bvx * 8.5, -30.0, 30.0)

    target_y = clamp(target_y + bvy * 4.8 + curve_shift, -goal_hh + 15.5, goal_hh - 15.5)
    return target_x, target_y


def best_goal_shot(
    ix: float,
    iy: float,
    opps_pred: list[tuple[float, float, float]],
    opp_gk: tuple[float, float, float, float, float],
    pitch_hw: float,
    safe_goal_y: float,
    shooter_power_speed: float = 7.5,
    rebound_bias: bool = False,
    opp_gk_speed_scale: float = 1.0,
) -> tuple[float, float, float]:
    """Scan 5 post-safe goal-mouth targets using shooter's custom POWER speed & inferred opp GK mobility."""
    c_far = safe_goal_y - 5.2
    c_mid = safe_goal_y * 0.56
    cands = (-c_far, -c_mid, 0.0, c_mid, c_far)

    gk_y = opp_gk[1]
    gk_vy = opp_gk[3]
    gk_stam = opp_gk[4] if opp_gk[4] < 1.0 else 1.0
    gk_mobility = (0.65 + 0.35 * gk_stam) * (1.06 if gk_stam > 0.40 else 1.0) * opp_gk_speed_scale

    dist_to_goal = max(35.0, pitch_hw - ix)
    t_flight = int(clamp(dist_to_goal / max(4.2, shooter_power_speed * 0.90), 3.0, 55.0))
    pred_gk_y = clamp(gk_y + gk_vy * DRIFT_FACTOR[min(t_flight, 14)], -safe_goal_y, safe_goal_y)
    gk_reach = REACH_RADIUS[min(t_flight, MAX_PRED_TICKS)] * 0.68 * gk_mobility + 18.0

    best_y = 0.0
    best_cost = 1e9
    best_blk = 1e9
    best_margin = -999.0

    for cy in cands:
        blk = lane_blocked_score(ix, iy, pitch_hw, cy, opps_pred, 22.0)
        gk_dist = abs(cy - pred_gk_y)
        margin = gk_dist - gk_reach
        gk_pen = max(0.0, (70.0 - gk_dist) / 70.0) * 1.02
        unsaveable_bonus = -0.58 if margin > 5.0 else 0.0
        corner_bonus = -0.14 * (abs(cy) / max(1.0, safe_goal_y))
        far_post_reb = -0.18 if (rebound_bias and iy * cy < 0.0 and abs(cy) > 25.0) else 0.0
        cost = blk + gk_pen + corner_bonus + unsaveable_bonus + far_post_reb
        if cost < best_cost:
            best_cost = cost
            best_y = cy
            best_blk = blk
            best_margin = margin

    return best_y, best_blk, best_margin


def eval_curved_shot(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    bomega: float,
    nx: float,
    ny: float,
    p_max_kick: float,
    pstam_raw: float,
    pstam: float,
    p_max_spin: float,
    p_curve_cost_mult: float,
    opps_pred: list[tuple[float, float, float]],
    opp_gk: tuple[float, float, float, float, float],
    opp_gk_off_line: bool,
    opp_gk_speed_scale: float,
    opp_close: float,
    rebound_ready: bool,
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
    safe_goal_y: float,
    br: float,
    allow_standard_curler: bool = True,
) -> tuple[int, int]:
    """Ultra-fast pruned curved shot solver (1-3 rollouts max) across POWER and STANDARD tiers.
    Returns (kick_cmd, curve_canon) or (NONE, 0) if no high-value shot exists."""
    if bx < 0.0 and not opp_gk_off_line:
        return NONE, 0

    os_gk = opp_gk[4] if opp_gk[4] < 1.0 else 1.0
    gk_mob = (0.65 + 0.35 * os_gk) * (1.06 if os_gk > 0.40 else 1.0) * opp_gk_speed_scale
    omega_carry = bomega * KICK_SPIN_CARRYOVER

    best_cmd = NONE
    best_curve = 0
    best_score = -1e9
    found_unsaveable = False

    # Evaluate POWER first; only evaluate STANDARD if POWER didn't find a clean unsaveable shot or low stamina
    tiers = (
        (KICK_POWER, MULT_POWER, COST_POWER),
        (KICK_STANDARD, MULT_STANDARD, COST_STANDARD),
    ) if allow_standard_curler else (
        (KICK_POWER, MULT_POWER, COST_POWER),
    )

    for k_cmd, k_mult, k_cost in tiers:
        if found_unsaveable and k_cmd == KICK_STANDARD and bx <= 605.0:
            break
        k_str = eff_kick_strength(p_max_kick, k_mult, pstam)
        vx_k = bvx + k_str * nx
        vy_k = bvy + k_str * ny
        if vx_k <= 1.25:
            continue
        v_mag = _sqrt(vx_k * vx_k + vy_k * vy_k)

        # 1. Straight shot (c = 0) rollout first to prune curve signs!
        hits0, y0, t0, mx0, my0 = ray_crosses_x_curved(
            bx, by, vx_k, vy_k, omega_carry, pitch_hw, pitch_hh, br, 64
        )
        # Choose at most 2 smart curve candidates based on straight miss / GK position
        if not hits0:
            cands: tuple[int, ...] = ()
        elif y0 > safe_goal_y:
            # Going wide below (+Y): only negative curve (-Y) can bend it back in!
            cands = (-100, -55) if (y0 < safe_goal_y + 135.0 and (pstam_raw - k_cost) >= 0.025) else ()
        elif y0 < -safe_goal_y:
            # Going wide above (-Y): only positive curve (+Y) can bend it back in!
            cands = (100, 55) if (y0 > -safe_goal_y - 135.0 and (pstam_raw - k_cost) >= 0.025) else ()
        else:
            # Straight shot is already on target! Evaluate it immediately.
            pred_gk_y0 = clamp(opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[min(t0, 12)], -safe_goal_y, safe_goal_y)
            gk_reach0 = REACH_RADIUS[min(t0, MAX_PRED_TICKS)] * 0.68 * gk_mob + 18.0
            gk_gap0 = abs(y0 - pred_gk_y0)
            blk0 = (
                lane_blocked_score(bx, by, pitch_hw, y0, opps_pred, 21.0)
                if omega_carry == 0.0
                else curved_lane_blocked(bx, by, mx0, my0, pitch_hw, y0, opps_pred, 20.5)
            )
            if blk0 <= 0.72:
                sweeper_ex = opp_gk_off_line and blk0 < 0.30
                unsav = (gk_gap0 > gk_reach0) and (bx > 155.0)
                c_snipe = (bx > 225.0) and (v_mag >= 7.20) and (gk_gap0 > gk_reach0 * 0.84) and (blk0 < 0.25)
                p_cor = (bx > 300.0) and (v_mag >= 6.20) and (abs(y0) > 34.0) and (blk0 < 0.42)
                c_rock = (bx > 435.0 and v_mag > 5.6) or (bx > 505.0 and v_mag > 4.6)
                reb = rebound_ready and bx > 315.0 and abs(y0) > 32.0 and v_mag > 5.0 and gk_gap0 > gk_reach0 * 0.42
                press = (bx > 330.0) and (opp_close < 66.0) and (gk_gap0 > 29.0)
                if sweeper_ex or unsav or c_snipe or p_cor or c_rock or reb or press:
                    margin0 = gk_gap0 - gk_reach0
                    sc0 = (
                        margin0 * 0.045
                        + (1.4 if margin0 > 4.0 else 0.0)
                        + (abs(y0) / max(1.0, safe_goal_y)) * 0.55
                        + v_mag * 0.14
                        - blk0 * 2.6
                        - (0.28 if k_cmd == KICK_POWER else 0.06)
                    )
                    if k_cmd == KICK_STANDARD and ((bx > 520.0 and gk_gap0 > 32.0) or pstam < 0.50):
                        sc0 += 0.48
                    if sc0 > best_score:
                        best_score = sc0
                        best_cmd = k_cmd
                        best_curve = 0
                    # Fast exit: only skip curve check if straight shot is a wide-open unsaveable net!
                    if unsav and blk0 < 0.14 and margin0 > 14.0:
                        if bx > 520.0 and gk_gap0 > 32.0:
                            return KICK_STANDARD, 0
                        return k_cmd, 0
                    if unsav and blk0 < 0.22 and margin0 > 8.0:
                        found_unsaveable = True

            # Test both curves if straight shot is blocked; else test full & half-curve AWAY from GK (so near-corner shots stay inside post!)
            if (pstam_raw - k_cost) >= 0.025 and bx > 140.0:
                if blk0 > 0.20:
                    cands = (-100, 100, -55, 55)
                else:
                    away_c = -100 if pred_gk_y0 >= 0.0 else 100
                    cands = (away_c, -55 if away_c < 0 else 55)
            else:
                cands = ()

        for c_req in cands:
            omega_a = compute_post_kick_omega(bomega, c_req, pstam_raw, k_cost, p_max_spin, p_curve_cost_mult)
            hits_goal, y_goal, t_goal, mid_x, mid_y = ray_crosses_x_curved(
                bx, by, vx_k, vy_k, omega_a, pitch_hw, pitch_hh, br, 64
            )
            if not hits_goal or abs(y_goal) > safe_goal_y:
                continue

            pred_gk_y = clamp(
                opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[min(t_goal, 12)],
                -safe_goal_y,
                safe_goal_y,
            )
            gk_reach_now = REACH_RADIUS[min(t_goal, MAX_PRED_TICKS)] * 0.68 * gk_mob + 18.0
            gk_gap = abs(y_goal - pred_gk_y)
            blk = curved_lane_blocked(bx, by, mid_x, mid_y, pitch_hw, y_goal, opps_pred, 20.5)
            if blk > 0.72:
                continue

            abs_om = abs(omega_a)
            sweeper_exposed = opp_gk_off_line and blk < 0.30
            unsaveable_rocket = (gk_gap > gk_reach_now) and (bx > 155.0)
            cannon_snipe = (bx > 225.0) and (v_mag >= 7.20) and (gk_gap > gk_reach_now * 0.84) and (blk < 0.25)
            curve_snipe = (
                (abs_om >= 0.35)
                and (bx > 180.0)
                and (v_mag >= 5.80)
                and (blk < 0.28)
                and (gk_gap > gk_reach_now * 0.68)
            )
            power_corner = (bx > 300.0) and (v_mag >= 6.20) and (abs(y_goal) > 34.0) and (blk < 0.42)
            close_rocket = (bx > 435.0 and v_mag > 5.6) or (bx > 505.0 and v_mag > 4.6)
            rebound_shot = (
                rebound_ready
                and bx > 315.0
                and abs(y_goal) > 32.0
                and v_mag > 5.0
                and gk_gap > gk_reach_now * 0.42
            )
            pressured_shot = (bx > 330.0) and (opp_close < 66.0) and (gk_gap > 29.0)

            if not (
                sweeper_exposed
                or unsaveable_rocket
                or cannon_snipe
                or curve_snipe
                or power_corner
                or close_rocket
                or rebound_shot
                or pressured_shot
            ):
                continue

            margin = gk_gap - gk_reach_now
            score = (
                margin * 0.048
                + (1.5 if margin > 3.0 else 0.0)
                + (abs(y_goal) / max(1.0, safe_goal_y)) * 0.58
                + v_mag * 0.14
                - blk * 2.6
                - (0.20 if k_cmd == KICK_POWER else 0.06)
                + abs_om * 0.72
                - (abs(c_req) * 0.0018 * p_curve_cost_mult)
            )
            if score > best_score:
                best_score = score
                best_cmd = k_cmd
                best_curve = c_req
            if unsaveable_rocket and blk < 0.25:
                found_unsaveable = True

    return best_cmd, best_curve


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
        "primary_slot",
        "fixo_slot",
        "last_tick",
        "last_phase",
        "kickoff_count",
        "kickoff_ticks",
        "post_kickoff_ticks",
        "post_kickoff_routine",
        "camp_ticks",
        "libero_launch_tick",
        "libero_launch_y",
        "opp_cannon_seen",
        "opp_gk_speed_scale",
        "opp_max_stam",
    )

    def __init__(self) -> None:
        self.primary_slot: int = 3
        self.fixo_slot: int = 1
        self.last_tick: int = -1
        self.last_phase: int = -1
        self.kickoff_count: int = 0
        self.kickoff_ticks: int = 0
        self.post_kickoff_ticks: int = 0
        self.post_kickoff_routine: int = 0
        self.camp_ticks: int = 0
        self.libero_launch_tick: int = -999
        self.libero_launch_y: float = 0.0
        self.opp_cannon_seen: bool = False
        self.opp_gk_speed_scale: float = 1.25
        self.opp_max_stam: list[float] = [1.0, 1.0, 1.0, 1.0, 1.0]


class LiberoCurvaBot:
    def __init__(self) -> None:
        self.team: int = 0
        self.team_size: int = 5
        self.pitch_hw: float = 750.0
        self.pitch_hh: float = 320.0
        self.goal_hh: float = 105.0
        self.kick_margin: float = 4.0
        self.curve_enabled: bool = True
        self.memories: dict[int, MatchMemory] = {}
        # Cached own attrs: (cruise, sprint_mult, max_kick, max_stamina, inv_max_stam, max_spin, curve_cost_mult)
        self.own_attrs: list[tuple[float, float, float, float, float, float, float]] | None = None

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
        return {
            "type": "ready",
            "teamName": "LiberoCurvaFC",
            "roster": ROSTER[: self.team_size],
        }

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

    def act_for_match(self, state: dict) -> tuple[list[int], list[int]]:
        team = self.team
        team_size = self.team_size
        pitch_hw = self.pitch_hw
        pitch_hh = self.pitch_hh
        goal_hh = self.goal_hh
        kick_margin = self.kick_margin
        attack_dir = 1.0 if team == 0 else -1.0
        curve_sign = 1 if team == 0 else -1

        match_id = int(state["matchId"])
        tick = int(state.get("tick", 0))
        phase = int(state.get("phase", 2))
        mem = self._get_mem(match_id, tick)

        # Scoreline & clock-adaptive game-state manager
        scores = state.get("scores")
        if scores is None:
            scores = state.get("score")
        score_diff = 0
        if isinstance(scores, (list, tuple)) and len(scores) >= 2:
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
        raw_omega = float(state.get("ballOmega", 0.0) or 0.0)
        # Canonical omega: mirror by attack_dir so +omega always bends toward +Y when moving +X!
        bomega = raw_omega * attack_dir if self.curve_enabled else 0.0
        bspeed = _sqrt(bvx * bvx + bvy * bvy)

        if bvx < -6.8:
            mem.opp_cannon_seen = True

        if bx > 280.0:
            mem.camp_ticks += 1
        else:
            mem.camp_ticks = 0

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.3  # ~85.7
        aim_corner_y = safe_goal_y - 4.0  # ~81.7

        players = state["players"]
        own_base = 0 if team == 0 else team_size
        opp_base = team_size if team == 0 else 0

        # Cache constant own attributes once per process
        own_attrs = self.own_attrs
        if own_attrs is None:
            own_attrs = []
            for i in range(team_size):
                p = players[own_base + i]
                attrs = p.get("attributes")
                if attrs is not None:
                    c_acc = float(attrs.get("cruiseAccel", BASE_ACCEL))
                    s_mul = float(attrs.get("sprintMult", BASE_SPRINT_MULT))
                    m_kick = float(attrs.get("maxKickStrength", BASE_KICK_STRENGTH))
                    m_stam = float(attrs.get("maxStamina", p.get("maxStamina", 1.0)))
                    m_spin = float(attrs.get("maxSpinImpulse", BASE_MAX_SPIN))
                    c_cost = float(attrs.get("curveStaminaCostMult", 1.0))
                else:
                    c_acc = BASE_ACCEL
                    s_mul = BASE_SPRINT_MULT
                    m_kick = BASE_KICK_STRENGTH
                    m_stam = float(p.get("maxStamina", 1.0))
                    m_spin = BASE_MAX_SPIN
                    c_cost = 1.0
                own_attrs.append((c_acc, s_mul, m_kick, m_stam, 1.0 / max(1e-6, m_stam), m_spin, c_cost))
            self.own_attrs = own_attrs

        # mates tuple: (x, y, vx, vy, radius, kick_cd, stam_raw, stam_ratio, cruise, sprint_m, max_kick, max_spin, curve_cost)
        mates: list[tuple[float, float, float, float, float, int, float, float, float, float, float, float, float]] = []
        own_stam_sum = 0.0
        for i in range(team_size):
            p = players[own_base + i]
            c_acc, s_mul, m_kick, m_stam, inv_ms, m_spin, c_cost = own_attrs[i]
            s_raw = float(p.get("stamina", m_stam))
            s_rat = s_raw * inv_ms
            if s_rat > 1.0:
                s_rat = 1.0
            elif s_rat < 0.0:
                s_rat = 0.0
            own_stam_sum += s_rat
            mates.append(
                (
                    p["x"] * attack_dir,
                    p["y"],
                    p["vx"] * attack_dir,
                    p["vy"],
                    p["radius"],
                    int(p["kickCooldown"]),
                    s_raw,
                    s_rat,
                    c_acc,
                    s_mul,
                    m_kick,
                    m_spin,
                    c_cost,
                )
            )

        # Blind-scouting opponent max_stamina & speed inference
        opp_max_stam = mem.opp_max_stam
        opps: list[tuple[float, float, float, float, float]] = []
        opps_pred: list[tuple[float, float, float]] = []
        opp_stam_sum = 0.0
        opp_gk = None
        best_ogk_d2 = 1e18
        danger_opp = None
        best_dopp = 1e18
        opp_ball_d2 = 1e18

        for i in range(team_size):
            p = players[opp_base + i]
            ox = p["x"] * attack_dir
            oy = p["y"]
            ovx = p["vx"] * attack_dir
            ovy = p["vy"]
            ost_raw = float(p.get("stamina", 1.0))
            if tick <= 1 and ost_raw > 0.5:
                opp_max_stam[i] = ost_raw
            elif ost_raw > opp_max_stam[i]:
                opp_max_stam[i] = ost_raw
            ost_rat = ost_raw / opp_max_stam[i]
            if ost_rat > 1.0:
                ost_rat = 1.0
            opp_stam_sum += ost_rat
            tup = (ox, oy, ovx, ovy, ost_rat)
            opps.append(tup)
            opps_pred.append((ox + ovx * 4.5, oy + ovy * 4.5, 16.0 + 7.0 * ost_rat))

            gk_d2 = (ox - pitch_hw) * (ox - pitch_hw) + oy * oy
            if gk_d2 < best_ogk_d2:
                best_ogk_d2 = gk_d2
                opp_gk = tup
            d_sc = ox + abs(oy) * 0.25
            if d_sc < best_dopp:
                best_dopp = d_sc
                danger_opp = tup
            bd2 = (ox - bx) * (ox - bx) + (oy - by) * (oy - by)
            if bd2 < opp_ball_d2:
                opp_ball_d2 = bd2

        opp_ball_dist = _sqrt(opp_ball_d2)
        opp_gk_spd2 = opp_gk[2] * opp_gk[2] + opp_gk[3] * opp_gk[3]
        if opp_gk_spd2 > 8.1225:  # 2.85^2
            sc_est = _sqrt(opp_gk_spd2) * 0.40
            if sc_est > mem.opp_gk_speed_scale:
                mem.opp_gk_speed_scale = 1.45 if sc_est > 1.45 else sc_est

        inv_ts = 1.0 / max(1, team_size)
        own_avg_stam = own_stam_sum * inv_ts
        opp_avg_stam = opp_stam_sum * inv_ts
        stam_adv = own_avg_stam - opp_avg_stam

        fatigue_exploit = (stam_adv > 0.14) and (own_avg_stam > 0.52) and (not protect_lead)
        recovery_conserve = (own_avg_stam < 0.44) and (score_diff >= 0) and (not chase_trail)

        top_sum = 0.0
        top_cnt = 0
        bot_sum = 0.0
        bot_cnt = 0
        for o in opps:
            if o is opp_gk:
                continue
            if o[1] < 0.0:
                top_sum += o[4]
                top_cnt += 1
            else:
                bot_sum += o[4]
                bot_cnt += 1
        top_opp_stam = (top_sum / top_cnt) if top_cnt else 1.0
        bot_opp_stam = (bot_sum / bot_cnt) if bot_cnt else 1.0
        fatigued_flank = 0.0
        if top_opp_stam + 0.10 < bot_opp_stam:
            fatigued_flank = -1.0
        elif bot_opp_stam + 0.10 < top_opp_stam:
            fatigued_flank = 1.0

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

        # Exact v5 Magnus trajectory prediction
        traj = predict_ball_trajectory(bx, by, bvx, bvy, bomega, br, pitch_hw, pitch_hh, goal_hh, TRAJ_TICKS)

        # Attribute-exact TTI computation
        mate_tti = [
            compute_tti(
                m[0],
                m[1],
                m[2],
                m[3],
                traj,
                m[4] + br + 2.0,
                (m[8] * 10.0) * (0.65 + 0.35 * m[7]) * (1.06 if m[7] > 0.65 else 1.0),
            )
            for m in mates
        ]
        best_mate_tti = 99
        for t in mate_tti:
            if t[0] < best_mate_tti:
                best_mate_tti = t[0]

        best_opp_tti = 99
        opp_rb = 15.0 + br + 2.0
        for o in opps:
            ot = compute_opp_tti_capped(o[0], o[1], o[2], o[3], traj, opp_rb, 0.65 + 0.35 * o[4], best_opp_tti)
            if ot < best_opp_tti:
                best_opp_tti = ot

        we_have_control = best_mate_tti <= best_opp_tti + 2

        # Detect incoming shot on our goal (includes curved shots bending into our goal!)
        shot_threat = False
        shot_t = 99
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= -pitch_hw + 44.0 and tvx_b < -0.15 and abs(ty_b) <= goal_hh + 38.0:
                shot_threat = True
                shot_t = t
                break

        attack_shot_live = (bvx > 1.50) and (bx > 130.0) and (abs(by) < goal_hh + 148.0)
        libero_launch_live = (tick - mem.libero_launch_tick) <= 34 and (bvx > 2.0)

        # =========================================================
        # ROLE ASSIGNMENT (FIXED LIBERO GK SLOT 0 + SPECIALIST BIAS)
        # =========================================================
        best_gk = 0
        outfield = [i for i in range(team_size) if i != best_gk]

        prim_hyst = 1.4 if (bvx > 2.2 and bx > 100.0) else 2.5
        best_prim = outfield[0] if outfield else 0
        best_prim_score = 1e18
        for i in outfield:
            tti = mate_tti[i][0]
            mx = mates[i][0]
            wrong_side_pen = 3.8 if mx > bx + 20.0 else 0.0
            stam_pen = (1.0 - mates[i][7]) * 1.5
            role_bias = -0.6 if (bx > 120.0 and i >= 3) else 0.0
            sc = float(tti) + wrong_side_pen + stam_pen + role_bias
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
                fdx = mates[i][0] - fixo_anchor_x
                fdy = mates[i][1] - fixo_anchor_y
                fsc = _sqrt(fdx * fdx + fdy * fdy)
                if i == mem.fixo_slot:
                    fsc -= 36.0
                if i == 1:
                    fsc -= 45.0
                elif i == 2:
                    fsc -= 18.0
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

        gk_tti_0 = mate_tti[0][0]
        gk_in_box_ctrl = (
            (bx < -pitch_hw + 240.0)
            and (abs(by) < goal_hh + 85.0)
            and (gk_tti_0 <= best_mate_tti + 1)
            and (gk_tti_0 <= best_opp_tti + 2)
        )

        box_crashers = 0
        for i in outfield:
            if i != best_prim and mates[i][0] > 450.0 and abs(mates[i][1]) < goal_hh + 75.0:
                box_crashers += 1
        rebound_ready = (box_crashers >= 1) and (bx > 350.0)

        # =========================================================
        # FAST PASS, CUTBACK, BANK-PASS & FATIGUE-TARGETING FINDER
        # =========================================================
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        pass_target_dist = 300.0
        best_pass_val = 0.0
        cross_box_tapin = False
        is_bank_pass = False

        prim_max_kick = mates[best_prim][10]
        if bx > -pitch_hw * 0.72:
            kick_scale = prim_max_kick * 0.20
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _, _, mstam_r, _, _, _, _, _ = mates[i]
                min_dx = -180.0 if in_attack_corner else (-45.0 if bx > 480.0 else (-20.0 if bx > 340.0 else 45.0))
                if mx < bx + min_dx:
                    continue
                rdx = mx - bx
                rdy = my - by
                rd2 = rdx * rdx + rdy * rdy
                if rd2 < 6084.0 or rd2 > 462400.0:  # 78^2 .. 680^2
                    continue
                raw_dist = _sqrt(rd2)

                est_speed = (4.0 if raw_dist < 240.0 else 5.0) * kick_scale
                t_lead = clamp(raw_dist / max(3.2, est_speed), 3.0, 15.0)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 32.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 32.0, pitch_hh - 32.0)

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps_pred, 22.5)
                used_bank = False
                aim_pt = (lead_x, lead_y)

                if blk >= 0.54:
                    bank = find_bank_pass_point(bx, by, lead_x, lead_y, opps_pred, pitch_hh, br)
                    if bank is not None and raw_dist < 510.0 and lead_x > bx + 65.0:
                        aim_pt = (bank[0], bank[1])
                        blk = bank[2] + 0.14
                        used_bank = True
                    else:
                        continue

                gb1 = lane_blocked_score(lead_x, lead_y, pitch_hw, -aim_corner_y, opps_pred, 22.0)
                gb2 = lane_blocked_score(lead_x, lead_y, pitch_hw, aim_corner_y, opps_pred, 22.0)
                min_gblk = gb1 if gb1 < gb2 else gb2

                rs_d2 = 90000.0
                for ox, oy, _, _, _ in opps:
                    dd2 = (ox - lead_x) * (ox - lead_x) + (oy - lead_y) * (oy - lead_y)
                    if dd2 < rs_d2:
                        rs_d2 = dd2
                recv_space = _sqrt(rs_d2)
                space_bonus = (recv_space if recv_space < 150.0 else 150.0) * 0.0095

                flank_fatigue_bonus = 0.45 if (fatigued_flank != 0.0 and lead_y * fatigued_flank > 30.0) else 0.0
                fresh_recv_bonus = (mstam_r - 0.5) * 0.35
                winger_bonus = 0.25 if (i >= 3 and recv_space > 75.0) else 0.0

                val = (
                    (lead_x - bx) * 0.0118
                    - blk * 2.38
                    - min_gblk * 0.95
                    + space_bonus
                    + flank_fatigue_bonus
                    + fresh_recv_bonus
                    + winger_bonus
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
        omega_carry = bomega * KICK_SPIN_CARRYOVER

        for slot in range(team_size):
            (
                px,
                py,
                pvx,
                pvy,
                pr,
                kick_cd,
                pstam_raw,
                pstam,
                p_cruise,
                p_sprint_m,
                p_max_kick,
                p_max_spin,
                p_curve_cost,
            ) = mates[slot]
            kick_range = pr + br + kick_margin
            dx_ball = bx - px
            dy_ball = by - py
            d2_ball = dx_ball * dx_ball + dy_ball * dy_ball
            dist_ball = _sqrt(d2_ball)
            can_kick = (d2_ball <= kick_range * kick_range) and (kick_cd == 0)

            tx, ty = px, py
            arrive_tau = 8.0
            want_sprint = False
            idle_deadband = 0.0
            kick_cmd = NONE
            curve_canon = 0

            # =====================================================
            # ROLE 1: LIBERO CANNON GK (SLOT 0, 7.2 KICK PLAYMAKER)
            # =====================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]

                outlet_pt = None
                outlet_dist = 0.0
                if gk_in_box_ctrl:
                    best_out_val = -1e9
                    for j in outfield:
                        mx, my, mvx, mvy, _, _, _, _, _, _, _, _, _ = mates[j]
                        if mx < bx + 110.0:
                            continue
                        od = _sqrt((mx - bx) * (mx - bx) + (my - by) * (my - by))
                        if od < 130.0 or od > 560.0:
                            continue
                        t_l = clamp(od / max(4.2, p_max_kick * 1.05), 4.0, 20.0)
                        lx = clamp(mx + mvx * t_l, -100.0, pitch_hw - 70.0)
                        ly = clamp(my + mvy * t_l, -pitch_hh + 45.0, pitch_hh - 45.0)
                        oblk = lane_blocked_score(bx, by, lx, ly, opps_pred, 23.0)
                        if oblk < 0.48:
                            r_d2 = 90000.0
                            for ox, oy, _, _, _ in opps:
                                dd2 = (ox - lx) * (ox - lx) + (oy - ly) * (oy - ly)
                                if dd2 < r_d2:
                                    r_d2 = dd2
                            r_spc = _sqrt(r_d2)
                            ov = (lx - bx) * 0.012 - oblk * 2.2 + min(r_spc, 160.0) * 0.01 + (0.65 if j >= 3 else 0.0)
                            if ov > best_out_val:
                                best_out_val = ov
                                outlet_pt = (lx, ly)
                                outlet_dist = od

                if shot_threat:
                    # CRITICAL: Always target the exact curved goal-line crossing point unless intercepting inside our box!
                    if gk_tti < shot_t and traj[min(gk_tti, len(traj) - 1)][0] < -pitch_hw + 135.0:
                        sx, sy, _, _ = traj[min(gk_tti, len(traj) - 1)]
                        tx = clamp(sx - 6.0, -pitch_hw + 16.0, -pitch_hw + 130.0)
                        ty = clamp(sy, -goal_hh + 13.0, goal_hh - 13.0)
                    else:
                        sx, sy, _, _ = traj[min(shot_t, len(traj) - 1)]
                        tx = clamp(sx + 10.0, -pitch_hw + 16.0, -pitch_hw + 36.0)
                        ty = clamp(sy, -goal_hh + 13.0, goal_hh - 13.0)
                    arrive_tau = 1.6
                    want_sprint = (pstam > 0.08) and (shot_t <= 52 or abs(ty - py) > 24.0)
                elif gk_in_box_ctrl and bx < -pitch_hw + 205.0:
                    if outlet_pt is not None and best_opp_tti > 4:
                        ogx = outlet_pt[0] - gk_ix
                        ogy = outlet_pt[1] - gk_iy
                        ogl = max(1e-4, _sqrt(ogx * ogx + ogy * ogy))
                        onx, ony = ogx / ogl, ogy / ogl
                        tx = gk_ix - onx * (pr + br * 0.65)
                        ty = gk_iy - ony * (pr + br * 0.65)
                    else:
                        open_y_bias = 0.0
                        if best_opp_tti > 4:
                            top_blk = lane_blocked_score(bx, by, bx + 280.0, -175.0, opps_pred, 28.0)
                            bot_blk = lane_blocked_score(bx, by, bx + 280.0, 175.0, opps_pred, 28.0)
                            open_y_bias = 6.0 if top_blk < bot_blk else -6.0
                        tx = gk_ix - 12.0
                        ty = gk_iy + open_y_bias
                    arrive_tau = 2.6
                    want_sprint = (best_opp_tti <= gk_tti + 4) and (pstam > 0.50)
                else:
                    tx, ty = libero_gk_pos(
                        bx,
                        by,
                        bvx,
                        bvy,
                        bomega,
                        pitch_hw,
                        goal_hh,
                        protect_mode=(protect_lead or lockdown_late),
                        opp_cannon_seen=mem.opp_cannon_seen,
                    )
                    arrive_tau = 4.5
                    if bx < -150.0 and abs(ty - py) > 54.0 and pstam > 0.55:
                        want_sprint = True
                    elif pstam < 0.96 and bx > -100.0:
                        idle_deadband = 18.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    is_aligned_outlet = False
                    if outlet_pt is not None:
                        ogx = outlet_pt[0] - bx
                        ogy = outlet_pt[1] - by
                        ogl = max(1e-4, _sqrt(ogx * ogx + ogy * ogy))
                        if (nx * ogx + ny * ogy) / ogl > 0.86:
                            is_aligned_outlet = True
                    use_pow = (
                        (is_aligned_outlet and outlet_dist > 340.0 and pstam > 0.75)
                        or (best_opp_tti <= 3 and opp_ball_dist < 56.0 and pstam > 0.72)
                    )
                    k_mult = MULT_POWER if use_pow else MULT_STANDARD
                    k_str = eff_kick_strength(p_max_kick, k_mult, pstam)
                    vx_a = bvx + k_str * nx
                    vy_a = bvy + k_str * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, omega_carry, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.90:
                        kick_cmd = KICK_POWER if use_pow else KICK_STANDARD
                        if vx_a > 4.5:
                            mem.libero_launch_tick = tick
                            mem.libero_launch_y = vy_a

            # =====================================================
            # ROLE 2: PRIMARY (TEMPO CARRIER / CURVA CANNON FINISHER)
            # =====================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = opp_ball_dist
                contested_race = (best_opp_tti <= p_tti + 5)

                in_def_danger = (bx < -pitch_hw * 0.42) and (best_opp_tti <= p_tti + 10)
                opp_gk_off_line = (opp_gk[0] < pitch_hw - 104.0)
                opp_gk_rushing = (opp_gk[0] < pitch_hw - 92.0)
                in_shoot_zone = (
                    ((bx > (110.0 if chase_trail else 145.0)) or (opp_gk_off_line and bx > 0.0))
                    and (abs(by) < goal_hh + 165.0)
                    and (not in_attack_corner)
                )

                pow_str = eff_kick_strength(p_max_kick, MULT_POWER, pstam)
                shot_y, shot_blk, gk_margin = best_goal_shot(
                    ix,
                    iy,
                    opps_pred,
                    opp_gk,
                    pitch_hw,
                    safe_goal_y,
                    pow_str + max(0.0, bvx * 0.4),
                    rebound_ready,
                    mem.opp_gk_speed_scale,
                )

                want_pass = False
                desired_kick_mult = MULT_STANDARD
                desired_kick_cmd = KICK_STANDARD
                med_pass_max_dist = 245.0 * (p_max_kick * 0.20)

                if our_kickoff:
                    routine = mem.post_kickoff_routine
                    if routine == 0:
                        aim_x, aim_y = 360.0, -145.0
                    elif routine == 1:
                        aim_x, aim_y = 360.0, 145.0
                    else:
                        aim_x, aim_y = 115.0, -(pitch_hh - br)
                    if p_max_kick >= 6.0:
                        desired_kick_mult, desired_kick_cmd = MULT_MEDIUM, KICK_MEDIUM
                    else:
                        desired_kick_mult, desired_kick_cmd = MULT_STANDARD, KICK_STANDARD
                    want_pass = True
                elif opp_kickoff:
                    aim_x, aim_y = pitch_hw, 0.0
                elif lockdown_late and bx > 180.0 and abs(by) > 95.0 and opp_close < 130.0:
                    aim_x = pitch_hw - 55.0
                    aim_y = (pitch_hh - 40.0) if by >= 0.0 else -(pitch_hh - 40.0)
                    desired_kick_mult = MULT_SOFT
                    desired_kick_cmd = KICK_SOFT
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 100.0:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        if pass_target_dist < med_pass_max_dist and not is_bank_pass:
                            desired_kick_mult, desired_kick_cmd = MULT_MEDIUM, KICK_MEDIUM
                        else:
                            desired_kick_mult, desired_kick_cmd = MULT_STANDARD, KICK_STANDARD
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
                        use_pow_clr = (bx < -430.0 and opp_close < 68.0 and pstam > 0.65)
                        desired_kick_mult = MULT_POWER if use_pow_clr else MULT_STANDARD
                        desired_kick_cmd = KICK_POWER if use_pow_clr else KICK_STANDARD
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        if pass_target_dist < med_pass_max_dist:
                            desired_kick_mult, desired_kick_cmd = MULT_MEDIUM, KICK_MEDIUM
                        else:
                            desired_kick_mult, desired_kick_cmd = MULT_STANDARD, KICK_STANDARD
                    else:
                        aim_x = pitch_hw - 135.0
                        aim_y = -32.0 if by > 0.0 else 32.0
                        desired_kick_mult, desired_kick_cmd = MULT_MEDIUM, KICK_MEDIUM
                elif in_shoot_zone:
                    aim_x, aim_y = pitch_hw, shot_y
                    desired_kick_mult, desired_kick_cmd = MULT_STANDARD, KICK_STANDARD
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and abs(by) > (42.0 if opp_gk_rushing else 52.0)
                        and not (bx > 480.0 and shot_blk < 0.30 and gk_margin > 3.0)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        if pass_target_dist < med_pass_max_dist:
                            desired_kick_mult, desired_kick_cmd = MULT_MEDIUM, KICK_MEDIUM
                    elif (
                        shot_blk > (0.62 if box_crashers >= 1 else 0.54)
                        and pass_target_slot != -1
                        and best_pass_val > 1.18
                        and not (rebound_ready and bx > 440.0 and shot_blk < 0.80)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        if pass_target_dist < med_pass_max_dist:
                            desired_kick_mult, desired_kick_cmd = MULT_MEDIUM, KICK_MEDIUM
                    elif (
                        bx > 365.0
                        and abs(by) > 95.0
                        and shot_blk > 0.48
                        and box_crashers >= 1
                        and pass_target_slot == -1
                    ):
                        aim_x = pitch_hw - 10.0
                        aim_y = (goal_hh + 34.0) if by > 0.0 else -(goal_hh + 34.0)
                elif pass_target_slot != -1 and bx > -340.0 and (opp_close < 135.0 or best_pass_val > 1.55 or is_bank_pass):
                    aim_x, aim_y = pass_target_pt
                    want_pass = True
                    if (not is_bank_pass) and pass_target_dist < med_pass_max_dist and (bx > 120.0 or opp_close > 44.0):
                        desired_kick_mult, desired_kick_cmd = MULT_MEDIUM, KICK_MEDIUM
                    elif (not is_bank_pass) and pass_target_dist > 440.0 and pstam > 0.74:
                        desired_kick_mult, desired_kick_cmd = MULT_POWER, KICK_POWER
                    else:
                        desired_kick_mult, desired_kick_cmd = MULT_STANDARD, KICK_STANDARD
                elif 100.0 < bx < 520.0 and shot_blk > 0.38 and opp_close > 65.0:
                    top_blk = lane_blocked_score(ix, iy, min(pitch_hw - 110.0, ix + 240.0), -145.0, opps_pred, 26.0)
                    bot_blk = lane_blocked_score(ix, iy, min(pitch_hw - 110.0, ix + 240.0), 145.0, opps_pred, 26.0)
                    if fatigued_flank < 0.0:
                        top_blk -= 0.18
                    elif fatigued_flank > 0.0:
                        bot_blk -= 0.18
                    hs_sign = -1.0 if top_blk <= bot_blk else 1.0
                    aim_x = min(pitch_hw - 95.0, ix + 250.0)
                    aim_y = hs_sign * 145.0
                else:
                    aim_x, aim_y = pitch_hw, shot_y * 0.60

                if opp_kickoff:
                    tx, ty = -114.0, clamp(by * 0.35, -28.0, 28.0)
                    arrive_tau = 2.0
                else:
                    gx = aim_x - ix
                    gy = aim_y - iy
                    g_len = max(1e-4, _sqrt(gx * gx + gy * gy))
                    aim_nx, aim_ny = gx / g_len, gy / g_len

                    align_mult = MULT_POWER if (in_shoot_zone and not want_pass) else desired_kick_mult
                    align_k_str = eff_kick_strength(p_max_kick, align_mult, pstam)
                    eff_k_str = eff_kick_strength(p_max_kick, desired_kick_mult, pstam)
                    if not we_have_control and bx < 220.0 and abs(by) > 60.0:
                        shadow_y = -0.18 if by > 0.0 else 0.18
                        sn_x = aim_nx
                        sn_y = aim_ny + shadow_y
                        sl = max(1e-4, _sqrt(sn_x * sn_x + sn_y * sn_y))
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

                    # Golden Stamina Band (8-9% sprint discipline!)
                    sprint_floor = 0.68 if desperate_chase else (0.72 if fatigue_exploit else (0.84 if recovery_conserve else 0.80))
                    tight_race = abs(best_opp_tti - p_tti) <= 3
                    if (not we_have_control) and bx < -320.0 and dist_ball > 32.0 and pstam > 0.25:
                        want_sprint = True
                    elif (
                        libero_launch_live
                        and we_have_control
                        and dist_ball > 36.0
                        and pstam > 0.64
                        and (not lockdown_late)
                    ):
                        want_sprint = True
                    elif (
                        (not our_kickoff)
                        and we_have_control
                        and bx > 200.0
                        and opp_close > 65.0
                        and behind_ball > 0.0
                        and perp_err < 18.0
                        and pstam > 0.76
                        and (not protect_lead)
                    ):
                        want_sprint = True
                    elif (not our_kickoff) and tight_race and dist_ball > 42.0 and pstam > sprint_floor and (not lockdown_late):
                        want_sprint = True
                    elif desperate_chase and dist_ball > 40.0 and pstam > 0.50:
                        want_sprint = True

                    # --- Attribute-Aware 4-Tier + Magnus Curve Kick Decision ---
                    if can_kick and dist_ball > 1e-4:
                        nx = dx_ball / dist_ball
                        ny = dy_ball / dist_ball

                        vx_p = bvx + pow_str * nx
                        vy_p = bvy + pow_str * ny

                        if (
                            (not is_kick_own_goal_risk(bx, by, vx_p, vy_p, omega_carry, pitch_hw, pitch_hh, goal_hh))
                            and (bx > 0.0 or opp_gk_off_line)
                        ):
                            kick_cmd, curve_canon = eval_curved_shot(
                                bx,
                                by,
                                bvx,
                                bvy,
                                bomega,
                                nx,
                                ny,
                                p_max_kick,
                                pstam_raw,
                                pstam,
                                p_max_spin,
                                p_curve_cost,
                                opps_pred,
                                opp_gk,
                                opp_gk_off_line,
                                mem.opp_gk_speed_scale,
                                opp_close,
                                rebound_ready,
                                pitch_hw,
                                pitch_hh,
                                goal_hh,
                                safe_goal_y,
                                br,
                                allow_standard_curler=self.curve_enabled,
                            )

                        if kick_cmd == NONE:
                            vx_a = bvx + eff_k_str * nx
                            vy_a = bvy + eff_k_str * ny
                            v_mag = _sqrt(vx_a * vx_a + vy_a * vy_a)
                            if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, omega_carry, pitch_hw, pitch_hh, goal_hh):
                                if in_def_danger and vx_a > 1.05:
                                    kick_cmd = desired_kick_cmd
                                elif opp_close < 44.0 and bspeed < 0.75 and vx_a > 0.60:
                                    kick_cmd = KICK_MEDIUM if p_max_kick >= 6.4 else KICK_STANDARD
                                elif lockdown_late and bx > 180.0 and abs(by) > 95.0 and opp_close < 130.0 and v_mag > 0.6:
                                    cos_a = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                                    if cos_a > 0.78:
                                        kick_cmd = KICK_SOFT
                                elif v_mag > 0.8:
                                    cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                                    high_press = (best_opp_tti <= 5) or (opp_close < 66.0)
                                    if our_kickoff and cos_align > 0.84:
                                        kick_cmd = desired_kick_cmd
                                    elif in_attack_corner and cos_align > (0.74 if high_press else 0.80):
                                        kick_cmd = desired_kick_cmd
                                    elif want_pass and cross_box_tapin and cos_align > (0.72 if high_press else 0.78):
                                        kick_cmd = desired_kick_cmd
                                    elif want_pass and cos_align > (
                                        0.89 if is_bank_pass else (0.78 if high_press else 0.86)
                                    ):
                                        kick_cmd = desired_kick_cmd
                                    elif bx > 240.0 and cos_align > (0.84 if high_press else 0.91) and opp_close < 96.0:
                                        kick_cmd = desired_kick_cmd
                                    elif opp_close < 76.0 and cos_align > 0.75 and vx_a > 0.75:
                                        kick_cmd = KICK_STANDARD

            # =====================================================
            # ROLE 3: FIXO (KAISER RESTVERTEIDIGUNG ANCHOR)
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
                elif f_tti <= f_int_win and f_tti <= best_opp_tti + 1 and bx < (240.0 if chase_trail else 160.0):
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 2.9
                    want_sprint = (f_tti <= best_opp_tti + 1) and (pstam > 0.64)
                elif we_have_control:
                    if lockdown_late:
                        fixo_cap = -45.0
                    elif protect_lead:
                        fixo_cap = 45.0
                    elif desperate_chase:
                        fixo_cap = 185.0
                    elif chase_trail:
                        fixo_cap = 155.0
                    elif mem.camp_ticks > 75:
                        fixo_cap = 105.0
                    else:
                        fixo_cap = 130.0

                    tx = clamp(bx - (195.0 if chase_trail else 222.0), -pitch_hw + 150.0, fixo_cap)
                    ty = clamp(by * 0.42, -140.0, 140.0)
                    if bx > 180.0 and danger_opp[0] < bx - 70.0 and danger_opp[0] < 160.0:
                        tx = min(tx, max(-pitch_hw + 145.0, danger_opp[0] - 32.0))
                        ty = ty * 0.55 + clamp(danger_opp[1], -140.0, 140.0) * 0.45
                    arrive_tau = 6.6
                    if desperate_chase and ((tx - px) * (tx - px) + (ty - py) * (ty - py) > 7225.0) and pstam > 0.55:
                        want_sprint = True
                    elif pstam < 0.86 and bx > 40.0:
                        idle_deadband = 22.0 if (protect_lead or lockdown_late) else 18.0
                else:
                    deep_shift = -45.0 if (protect_lead or lockdown_late) else (35.0 if chase_trail else 0.0)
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
                    if (prim_beaten and bx < -120.0 and pstam > 0.45) or (
                        bx < -300.0 and ((tx - px) * (tx - px) + (ty - py) * (ty - py) > 3025.0) and pstam > 0.25
                    ):
                        want_sprint = True
                    elif pstam < 0.78 and bx > 120.0:
                        idle_deadband = 14.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    pow_str_f = eff_kick_strength(p_max_kick, MULT_POWER, pstam)
                    vx_p = bvx + pow_str_f * nx
                    vy_p = bvy + pow_str_f * ny
                    if not is_kick_own_goal_risk(bx, by, vx_p, vy_p, omega_carry, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _, _, _ = ray_crosses_x_curved(
                            bx, by, vx_p, vy_p, omega_carry, pitch_hw, pitch_hh, br, 65
                        )
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_p > 1.4:
                            kick_cmd = KICK_POWER if (pstam > 0.50 and bx < 520.0) else KICK_STANDARD
                        elif vx_p > 1.05:
                            kick_cmd = KICK_POWER if (bx < -420.0 and opp_ball_dist < 60.0 and pstam > 0.72) else KICK_STANDARD

            # =====================================================
            # ROLE 4 & 5: CURVA BREAKAWAY WINGERS / ALAS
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
                elif libero_launch_live and (not lockdown_late):
                    if ball_on_my_side:
                        tx = clamp(bx + 180.0, -40.0, pitch_hw - 85.0)
                        ty = clamp(by + lane_sign * 35.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                    else:
                        tx = clamp(bx + 260.0, 120.0, pitch_hw - 85.0)
                        ty = lane_sign * 105.0
                    arrive_tau = 2.8
                    want_sprint = pstam > 0.60
                elif gk_in_box_ctrl and (not lockdown_late):
                    tx = clamp(bx + 420.0, -160.0, 240.0)
                    ty = lane_sign * 165.0
                    arrive_tau = 4.8
                elif mem.post_kickoff_ticks > 0 and we_have_control and (not ball_on_my_side) and bx > 10.0:
                    tx = clamp(bx + 270.0, 120.0, pitch_hw - 90.0)
                    ty = lane_sign * 108.0
                    arrive_tau = 3.0
                    want_sprint = pstam > 0.64
                elif w_tti <= 14 and w_tti <= best_opp_tti + 1 and bx > 90.0:
                    open_cy = -aim_corner_y if opp_gk[1] >= 0.0 else aim_corner_y
                    gdx = pitch_hw - w_ix
                    gdy = open_cy - w_iy
                    gdl = max(1e-4, _sqrt(gdx * gdx + gdy * gdy))
                    pow_str_w = eff_kick_strength(p_max_kick, MULT_POWER, pstam)
                    snx, sny = velocity_compensated_kick_dir(gdx / gdl, gdy / gdl, w_ivx, w_ivy, pow_str_w)
                    tx = w_ix - snx * (pr + br * 0.66)
                    ty = w_iy - sny * (pr + br * 0.66)
                    arrive_tau = 2.3
                    want_sprint = pstam > 0.68
                elif attack_shot_live and (not lockdown_late):
                    if not ball_on_my_side:
                        tx = pitch_hw - 95.0
                        ty = lane_sign * 52.0
                    else:
                        tx = pitch_hw - 148.0
                        ty = lane_sign * 24.0
                    arrive_tau = 3.2
                    want_sprint = ((tx - px) * (tx - px) + (ty - py) * (ty - py) > 2500.0) and (pstam > 0.72)
                elif we_have_control:
                    if lockdown_late:
                        tx = clamp(bx - 110.0, -pitch_hw + 210.0, 120.0) if not ball_on_my_side else clamp(bx + 60.0, -180.0, pitch_hw - 120.0)
                        ty = lane_sign * (95.0 if not ball_on_my_side else 185.0)
                        arrive_tau = 6.0
                        if pstam < 0.85:
                            idle_deadband = 22.0
                    elif not ball_on_my_side:
                        if bx > 140.0:
                            tx = clamp(bx + 205.0, 425.0, pitch_hw - 86.0)
                            ty = lane_sign * clamp(98.0 - max(0.0, (bx - 200.0) * 0.22), 45.0, 105.0)
                            arrive_tau = 4.4
                            if ((tx - px) * (tx - px) + (ty - py) * (ty - py) > 6400.0) and pstam > (0.68 if (fatigue_exploit or chase_trail) else 0.78) and (not protect_lead):
                                want_sprint = True
                        else:
                            push_x = 325.0 if chase_trail else 295.0
                            tx = clamp(bx + push_x, 20.0, pitch_hw - 90.0)
                            ty = lane_sign * 142.0
                            arrive_tau = 5.4
                            if pstam < 0.86:
                                idle_deadband = 20.0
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
                            if pstam < 0.86:
                                idle_deadband = 20.0
                else:
                    if ball_on_my_side:
                        if trap_active:
                            tx = clamp(bx - 52.0, -pitch_hw + 165.0, 195.0)
                            ty = clamp(by - lane_sign * 40.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                            arrive_tau = 4.2
                            want_sprint = ((tx - px) * (tx - px) + (ty - py) * (ty - py) > 4225.0) and (pstam > 0.72) and (not recovery_conserve)
                        else:
                            drop_x = -145.0 if (protect_lead or lockdown_late) else -115.0
                            tx = clamp(bx + drop_x, -pitch_hw + 180.0, 220.0)
                            ty = clamp(by * 0.72 + lane_sign * 40.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                            arrive_tau = 5.8
                            if bx < -280.0 and ((tx - px) * (tx - px) + (ty - py) * (ty - py) > 7225.0) and pstam > 0.56:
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
                            want_sprint = ((tx - px) * (tx - px) + (ty - py) * (ty - py) > 3600.0) and (pstam > 0.56)
                        elif bx < -180.0 and (not lockdown_late):
                            tx = clamp(bx + (280.0 if chase_trail else 255.0), -220.0, 190.0)
                            ty = lane_sign * 118.0
                            arrive_tau = 6.0
                            if pstam < 0.88:
                                idle_deadband = 18.0
                        else:
                            tuck_y = 78.0 if (protect_lead or lockdown_late) else 92.0
                            tx = clamp(bx - (110.0 if lockdown_late else 75.0), -pitch_hw + 205.0, 235.0)
                            ty = lane_sign * tuck_y
                            arrive_tau = 6.2
                            if pstam < 0.84 and bx > 80.0:
                                idle_deadband = 18.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    pow_str_a = eff_kick_strength(p_max_kick, MULT_POWER, pstam)
                    vx_p = bvx + pow_str_a * nx
                    vy_p = bvy + pow_str_a * ny
                    if not is_kick_own_goal_risk(bx, by, vx_p, vy_p, omega_carry, pitch_hw, pitch_hh, goal_hh):
                        # First-time curved or straight shot for wingers!
                        if bx > 120.0:
                            kick_cmd, curve_canon = eval_curved_shot(
                                bx,
                                by,
                                bvx,
                                bvy,
                                bomega,
                                nx,
                                ny,
                                p_max_kick,
                                pstam_raw,
                                pstam,
                                p_max_spin,
                                p_curve_cost,
                                opps_pred,
                                opp_gk,
                                opp_gk[0] < pitch_hw - 104.0,
                                mem.opp_gk_speed_scale,
                                opp_ball_dist,
                                rebound_ready,
                                pitch_hw,
                                pitch_hh,
                                goal_hh,
                                safe_goal_y,
                                br,
                                allow_standard_curler=self.curve_enabled,
                            )
                        if kick_cmd == NONE:
                            if vx_p > 1.45 and bx < -120.0:
                                kick_cmd = KICK_STANDARD
                            elif bx > 180.0 and not lockdown_late:
                                med_str_a = eff_kick_strength(p_max_kick, MULT_MEDIUM, pstam)
                                vx_m = bvx + med_str_a * nx
                                vy_m = bvy + med_str_a * ny
                                v_mag = _sqrt(vx_m * vx_m + vy_m * vy_m)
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
                                                        kick_cmd = KICK_MEDIUM if td < 210.0 else KICK_STANDARD
                                                        break

            # --- Anti-Clumping Teammate Separation ---
            if slot != best_gk and not is_kickoff:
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
                px,
                py,
                pvx,
                pvy,
                tx,
                ty,
                arrive_tau=arrive_tau,
                stam_raw=pstam_raw,
                stam_ratio=pstam,
                cruise_accel=p_cruise,
                sprint_mult=p_sprint_m,
                want_sprint=want_sprint,
                idle_deadband=idle_deadband,
            )
            if kick_cmd != NONE:
                bits = (bits & ~SPRINT) | kick_cmd

            if team == 1:
                bits = mirror_bits_x(bits)

            out[slot] = bits
            curves[slot] = curve_canon * curve_sign if kick_cmd != NONE else 0

        return out, curves


def main() -> None:
    gc.disable()
    bot = LiberoCurvaBot()
    stdin = sys.stdin
    stdout = sys.stdout
    loads = json.loads
    dumps = json.dumps

    for raw_line in stdin:
        line = raw_line.strip()
        if not line:
            continue
        msg = loads(line)
        mtype = msg.get("type")
        if mtype == "init":
            resp = bot.on_init(msg)
            stdout.write(dumps(resp, separators=(",", ":")) + "\n")
            stdout.flush()
        elif mtype == "step_batch":
            actions = []
            for st in msg["states"]:
                inp, crv = bot.act_for_match(st)
                if any(crv):
                    actions.append({"matchId": st["matchId"], "inputs": inp, "curves": crv})
                else:
                    actions.append({"matchId": st["matchId"], "inputs": inp})
            stdout.write(
                dumps(
                    {"type": "act_batch", "batchSeq": msg["batchSeq"], "actions": actions},
                    separators=(",", ":"),
                )
                + "\n"
            )
            stdout.flush()
        elif mtype == "reset_matches":
            bot.on_reset_matches(msg)
        elif mtype == "shutdown":
            break


if __name__ == "__main__":
    main()
