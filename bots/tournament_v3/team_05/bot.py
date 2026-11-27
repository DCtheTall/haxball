#!/usr/bin/env python3
"""
BayerVolt05 (team_05 — tournament_v3) — Pure Heuristic 5v5 HaxBall Bot.

Tactical Philosophy (Xabi Alonso Half-Space Pinning & Stamina-Gap Exploitation):
  1. Real-Time Stamina-Gap Wingback Overloads:
     - Continuously reads opposing players' stamina (`p["stamina"]`) to identify
       the most fatigued opposing flank and funnel half-space carries, switches,
       and fresh SPRINT (1.35x) wingback bursts into >2x acceleration mismatches.
  2. 4-Tier Variable Kick Power Mastery:
     - POWER (192, 1.30x, 6.5 base): Thunderous box rockets that beat angle-bisector
       keepers, violent rebound-engineering drives, and emergency box clearances.
     - MEDIUM (128, 0.70x, 3.5 base): Controlled half-space switches, diagonal
       through-balls, and calm GK distribution with low stamina cost (-0.08).
     - SOFT (64, 0.40x, 2.0 base): Crisp short layoffs, kickoff set-piece drop-passes,
       and tight attacking-corner cutbacks (-0.04 stamina).
     - STANDARD (0, 1.00x, 5.0 base): Long breakaway switches, 0.5-restitution
       wall-bank passes, and contested 50/50 clearances.
  3. Fresh Restverteidigung & Angle-Bisector Goleiro:
     - Idle-regen deadzones (+0.0055/tick) keep Fixo and Goleiro near 100% stamina
       for emergency SPRINT shot-saves and transition counter-choking.
"""

from __future__ import annotations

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

# 2-bit Kick Power Tier bitmasks (bits 6..=7)
KICK_TIER_STD = 0 << 6   # 0   -> 1.00x impulse (5.0), -0.12 stamina
KICK_TIER_SOFT = 1 << 6  # 64  -> 0.40x impulse (2.0), -0.04 stamina
KICK_TIER_MED = 2 << 6   # 128 -> 0.70x impulse (3.5), -0.08 stamina
KICK_TIER_POW = 3 << 6   # 192 -> 1.30x impulse (6.5), -0.22 stamina

# Physics constants (huge stadium + stamina-kick)
PLAYER_ACCEL = 0.1
PLAYER_DAMPING = 0.96
BALL_DAMPING = 0.99
BALL_WALL_RESTITUTION = 0.5
KICK_STRENGTH = 5.0
GOALPOST_RADIUS = 8.0
SPRINT_ACCEL_MULT = 1.35
MIN_FATIGUE_ACCEL = 0.65
MIN_FATIGUE_KICK = 0.70
MAX_PLAYER_SPEED = PLAYER_ACCEL / (1.0 - PLAYER_DAMPING)  # 2.5

# 9 canonical movement options: (bits, ax, ay)
INV_SQRT2 = 0.7071067811865475
MOVE_DIRS = (
    (NONE, 0.0, 0.0),
    (UP, 0.0, -1.0),
    (DOWN, 0.0, 1.0),
    (LEFT, -1.0, 0.0),
    (RIGHT, 1.0, 0.0),
    (UP | LEFT, -INV_SQRT2, -INV_SQRT2),
    (UP | RIGHT, INV_SQRT2, -INV_SQRT2),
    (DOWN | LEFT, -INV_SQRT2, INV_SQRT2),
    (DOWN | RIGHT, INV_SQRT2, INV_SQRT2),
)

# Precomputed player kinematics tables for t = 0..62 ticks
MAX_PRED_TICKS = 62
DRIFT_FACTOR = [0.0] * (MAX_PRED_TICKS + 1)
REACH_RADIUS = [0.0] * (MAX_PRED_TICKS + 1)
_d = 1.0
for _t in range(1, MAX_PRED_TICKS + 1):
    _d *= PLAYER_DAMPING
    DRIFT_FACTOR[_t] = (1.0 - _d) / (1.0 - PLAYER_DAMPING) * PLAYER_DAMPING
    REACH_RADIUS[_t] = MAX_PLAYER_SPEED * (_t - (1.0 - _d) / (1.0 - PLAYER_DAMPING))

# 5 sweet-spot goal-mouth target fractions (post-safe corners + wide-of-GK pockets)
SHOT_Y_FRACS = (-0.97, -0.62, 0.0, 0.62, 0.97)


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


def eff_kick_impulse(tier_bits: int, stamina: float, stamina_kick: bool = True) -> float:
    """Exact post-fatigue kick impulse magnitude for a given tier and player stamina."""
    if not stamina_kick:
        return KICK_STRENGTH
    if tier_bits == KICK_TIER_POW:
        mult = 1.30
    elif tier_bits == KICK_TIER_MED:
        mult = 0.70
    elif tier_bits == KICK_TIER_SOFT:
        mult = 0.40
    else:
        mult = 1.00
    return KICK_STRENGTH * mult * (MIN_FATIGUE_KICK + (1.0 - MIN_FATIGUE_KICK) * stamina)


def steer_to_point(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    stamina: float = 1.0,
    arrive_tau: float = 8.0,
    want_sprint: bool = False,
    idle_deadzone: float = 1.4,
    stamina_kick: bool = True,
    _move_dirs=MOVE_DIRS,
    _hypot=math.hypot,
) -> int:
    """Stamina-aware physics-exact 1-step velocity-matching 8-way steering controller."""
    dx = tx - px
    dy = ty - py
    dist = _hypot(dx, dy)
    spd_sq = pvx * pvx + pvy * pvy

    # Fast idle stamina regen (+0.0055/tick vs +0.0010/tick jogging) whenever stamina < 0.90
    eff_deadzone = idle_deadzone if (stamina_kick and stamina < 0.90) else 1.4
    if dist < eff_deadzone and (spd_sq < (0.28 if eff_deadzone > 4.0 else 0.025)):
        return NONE

    fatigue_mult = (MIN_FATIGUE_ACCEL + (1.0 - MIN_FATIGUE_ACCEL) * stamina) if stamina_kick else 1.0
    use_sprint = stamina_kick and want_sprint and (stamina > 0.08) and (dist > 14.0)
    sprint_mult = SPRINT_ACCEL_MULT if use_sprint else 1.0
    eff_accel = PLAYER_ACCEL * fatigue_mult * sprint_mult
    max_speed = (eff_accel / (1.0 - PLAYER_DAMPING)) * 0.992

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

    best_bits = NONE
    best_err = 1e18
    for bits, ax, ay in _move_dirs:
        nvx = (pvx + ax * eff_accel) * PLAYER_DAMPING
        nvy = (pvy + ay * eff_accel) * PLAYER_DAMPING
        ex = nvx - vdx
        ey = nvy - vdy
        err = ex * ex + ey * ey
        if err < best_err:
            best_err = err
            best_bits = bits

    if use_sprint and best_bits != NONE:
        best_bits |= SPRINT
    return best_bits


def predict_ball_trajectory(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    br: float,
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
    ticks: int = MAX_PRED_TICKS,
) -> list[tuple[float, float, float, float]]:
    """Simulate ball motion forward with damping and pitch wall bounces."""
    traj: list[tuple[float, float, float, float]] = [(bx, by, bvx, bvy)]
    x, y, vx, vy = bx, by, bvx, bvy
    max_x = pitch_hw - br
    max_y = pitch_hh - br
    goal_open_y = goal_hh - br * 0.5
    for _ in range(ticks):
        x += vx
        y += vy
        vx *= BALL_DAMPING
        vy *= BALL_DAMPING

        if y > max_y:
            y = max_y - (y - max_y) * BALL_WALL_RESTITUTION
            vy = -abs(vy) * BALL_WALL_RESTITUTION
        elif y < -max_y:
            y = -max_y + (-max_y - y) * BALL_WALL_RESTITUTION
            vy = abs(vy) * BALL_WALL_RESTITUTION

        if abs(y) > goal_open_y:
            if x > max_x:
                x = max_x - (x - max_x) * BALL_WALL_RESTITUTION
                vx = -abs(vx) * BALL_WALL_RESTITUTION
            elif x < -max_x:
                x = -max_x + (-max_x - x) * BALL_WALL_RESTITUTION
                vx = abs(vx) * BALL_WALL_RESTITUTION

        traj.append((x, y, vx, vy))
    return traj


def compute_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    traj: list[tuple[float, float, float, float]],
    reach_bonus: float = 22.0,
    reach_scale: float = 1.0,
    _drift=DRIFT_FACTOR,
    _reach=REACH_RADIUS,
    _hypot=math.hypot,
) -> tuple[int, float, float, float, float]:
    """Earliest tick t in [0..MAX_PRED_TICKS] where player can reach traj[t]."""
    n = len(traj)
    b0x, b0y, b0vx, b0vy = traj[0]
    if (b0x - px) ** 2 + (b0y - py) ** 2 <= reach_bonus * reach_bonus:
        return 0, b0x, b0y, b0vx, b0vy

    for t in range(2, n, 2):
        bx, by, bvx, bvy = traj[t]
        df = _drift[t]
        ex = bx - (px + pvx * df)
        ey = by - (py + pvy * df)
        r = _reach[t] * reach_scale + reach_bonus
        if ex * ex + ey * ey <= r * r:
            tm = t - 1
            bmx, bmy, bmvx, bmvy = traj[tm]
            dfm = _drift[tm]
            emx = bmx - (px + pvx * dfm)
            emy = bmy - (py + pvy * dfm)
            rm = _reach[tm] * reach_scale + reach_bonus
            if emx * emx + emy * emy <= rm * rm:
                return tm, bmx, bmy, bmvx, bmvy
            return t, bx, by, bvx, bvy

    last_x, last_y, last_vx, last_vy = traj[-1]
    dist = _hypot(last_x - px, last_y - py)
    est = int(dist / (2.25 * max(0.65, reach_scale))) + 4
    return max(n, est), last_x, last_y, last_vx, last_vy


def ray_crosses_x(
    x0: float,
    y0: float,
    vx: float,
    vy: float,
    target_x: float,
    pitch_hh: float,
    br: float = 10.0,
    max_ticks: int = 72,
) -> tuple[bool, float, int]:
    """Simulate a damped ball (including sideline bounces) to see if it crosses target_x."""
    if (target_x > x0 and vx <= 0.1) or (target_x < x0 and vx >= -0.1):
        return False, y0, max_ticks
    x, y, cvx, cvy = x0, y0, vx, vy
    going_right = target_x > x0
    max_y = pitch_hh - br
    for t in range(1, max_ticks + 1):
        x += cvx
        y += cvy
        cvx *= BALL_DAMPING
        cvy *= BALL_DAMPING
        if y > max_y:
            y = max_y - (y - max_y) * BALL_WALL_RESTITUTION
            cvy = -abs(cvy) * BALL_WALL_RESTITUTION
        elif y < -max_y:
            y = -max_y + (-max_y - y) * BALL_WALL_RESTITUTION
            cvy = abs(cvy) * BALL_WALL_RESTITUTION
        if (going_right and x >= target_x) or ((not going_right) and x <= target_x):
            return True, y, t
    return False, y, max_ticks


def is_kick_own_goal_risk(
    bx: float,
    by: float,
    vx_after: float,
    vy_after: float,
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
) -> bool:
    """Return True if post-kick velocity sends ball dangerously toward own goal."""
    if vx_after >= -0.18:
        return False
    hits, y_cross, _ = ray_crosses_x(bx, by, vx_after, vy_after, -pitch_hw + 12.0, pitch_hh, 10.0, 62)
    if hits and abs(y_cross) <= goal_hh + 40.0:
        return True
    if bx < -pitch_hw + 240.0 and vx_after < -1.0 and abs(by) < goal_hh + 80.0:
        return True
    return False


def lane_blocked_score(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opps: list[tuple[float, float, float, float, float]],
    corridor_r: float = 24.0,
    _sqrt=math.sqrt,
) -> float:
    """Return blockage score (0.0 = wide open, >= 1.0 = blocked). Inlined for speed."""
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 1e-8:
        return 0.0
    inv_len_sq = 1.0 / ab_len_sq
    block = 0.0
    for ox, oy, ovx, ovy, _ in opps:
        pox = ox + ovx * 4.2
        poy = oy + ovy * 4.2
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_len_sq
        if 0.04 < t < 0.98:
            cx = ax + abx * t
            cy = ay + aby * t
            d2 = (pox - cx) ** 2 + (poy - cy) ** 2
            eff_r = corridor_r + t * 21.0
            if d2 < eff_r * eff_r:
                block += 1.0 - _sqrt(d2) / eff_r
    return block


def find_bank_pass_point(
    bx: float,
    by: float,
    tx: float,
    ty: float,
    pitch_hh: float,
    br: float,
    opps: list[tuple[float, float, float, float, float]],
) -> tuple[float, float, float] | None:
    """Solve exact 1-bounce sidewall bank pass accounting for BALL_WALL_RESTITUTION = 0.5."""
    if tx <= bx + 45.0:
        return None
    max_y = pitch_hh - br
    best = None
    best_blk = 0.50
    for wall_y in (-max_y, max_y):
        d1 = abs(wall_y - by)
        d2 = abs(wall_y - ty)
        if d1 < 20.0 or d2 < 20.0 or (d1 + d2) > 450.0:
            continue
        frac = d1 / (d1 + 2.0 * d2)
        wall_x = bx + (tx - bx) * frac
        blk1 = lane_blocked_score(bx, by, wall_x, wall_y, opps, 21.0)
        if blk1 >= best_blk:
            continue
        blk2 = lane_blocked_score(wall_x, wall_y, tx, ty, opps, 21.0)
        tot = blk1 + blk2 * 0.90
        if tot < best_blk:
            best_blk = tot
            best = (wall_x, wall_y, tot)
    return best


def velocity_compensated_kick_dir(
    aim_nx: float,
    aim_ny: float,
    bvx: float,
    bvy: float,
    kick_impulse: float = KICK_STRENGTH,
) -> tuple[float, float]:
    """Compute exact unit kick normal u so (bvel + kick_impulse * u) aligns with (aim_nx, aim_ny)."""
    imp = max(1.8, kick_impulse)
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny

    u_perp_x = -v_perp_x / imp
    u_perp_y = -v_perp_y / imp
    u_perp_mag = math.hypot(u_perp_x, u_perp_y)
    if u_perp_mag > 0.74:
        scale = 0.74 / u_perp_mag
        u_perp_x *= scale
        u_perp_y *= scale
        u_perp_mag = 0.74

    u_par = math.sqrt(max(0.01, 1.0 - u_perp_mag * u_perp_mag))
    ux = u_par * aim_nx + u_perp_x
    uy = u_par * aim_ny + u_perp_y
    ul = max(1e-6, math.hypot(ux, uy))
    return ux / ul, uy / ul


def approach_ball_for_strike(
    px: float,
    py: float,
    pr: float,
    br: float,
    ix: float,
    iy: float,
    ivx: float,
    ivy: float,
    aim_x: float,
    aim_y: float,
    dist_ball: float,
    kick_impulse: float = KICK_STRENGTH,
    contested: bool = False,
    cover_shadow_y: float = 0.0,
) -> tuple[float, float, float, float, float, bool]:
    """Compute velocity-compensated approach point (tx, ty, arrive_tau, aim_nx, aim_ny, aligned_drive)."""
    gx = aim_x - ix
    gy = aim_y - iy
    g_len = max(1e-4, math.hypot(gx, gy))
    aim_nx, aim_ny = gx / g_len, gy / g_len

    if cover_shadow_y != 0.0:
        sn_x = aim_nx
        sn_y = aim_ny + cover_shadow_y
        sl = max(1e-4, math.hypot(sn_x, sn_y))
        strike_nx, strike_ny = sn_x / sl, sn_y / sl
    else:
        strike_nx, strike_ny = velocity_compensated_kick_dir(aim_nx, aim_ny, ivx, ivy, kick_impulse)

    strike_dist = pr + br * 0.70
    app_x = ix - strike_nx * strike_dist
    app_y = iy - strike_ny * strike_dist

    behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
    perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

    if behind_ball > -4.0:
        if perp_err < 15.5 and dist_ball < 88.0:
            aligned_drive = (behind_ball > 2.0) and (perp_err < 13.5)
            if contested:
                return ix + strike_nx * 6.0, iy + strike_ny * 6.0, 1.9, aim_nx, aim_ny, aligned_drive
            return ix + strike_nx * 6.0, iy + strike_ny * 6.0, 2.3, aim_nx, aim_ny, aligned_drive
        return app_x, app_y, (2.5 if contested else 3.4), aim_nx, aim_ny, False
    else:
        side_sign = -1.0 if py < iy else 1.0
        if abs(py - iy) < 8.0:
            side_sign = -1.0 if iy > 0.0 else 1.0
        arc_r = pr + br + 18.0
        tx = ix - strike_nx * (strike_dist + 12.0) - strike_ny * (side_sign * arc_r)
        ty = iy - strike_ny * (strike_dist + 12.0) + strike_nx * (side_sign * arc_r)
        return tx, ty, (3.2 if contested else 3.6), aim_nx, aim_ny, False


def evaluate_best_shot(
    ix: float,
    iy: float,
    bvx: float,
    opps: list[tuple[float, float, float, float, float]],
    opp_gk: tuple[float, float, float, float, float],
    pitch_hw: float,
    aim_corner_y: float,
    shot_impulse: float = 6.5,
    rebound_bias: bool = False,
) -> tuple[float, float, float]:
    """Scan 5 sweet-spot goal-mouth targets accounting for POWER shot speed & GK stamina."""
    gk_x, gk_y, _, gk_vy, gk_stam = opp_gk
    dx_g = max(35.0, pitch_hw - ix)

    eff_speed = clamp(shot_impulse * 0.92 + max(0.0, bvx) * 0.72, 4.5, 8.8)
    est_t = clamp((gk_x - ix) / eff_speed, 2.5, float(MAX_PRED_TICKS))
    t_int = int(min(est_t, MAX_PRED_TICKS))
    gk_pred_y = clamp(gk_y + gk_vy * DRIFT_FACTOR[min(t_int, 14)], -100.0, 100.0)
    gk_fatigue = MIN_FATIGUE_ACCEL + (1.0 - MIN_FATIGUE_ACCEL) * gk_stam
    gk_reach = REACH_RADIUS[t_int] * 0.72 * gk_fatigue + 20.0

    best_y = 0.0
    best_cost = 1e9
    best_blk = 1e9
    best_margin = -999.0

    for frac in SHOT_Y_FRACS:
        ty = frac * aim_corner_y
        blk = lane_blocked_score(ix, iy, pitch_hw, ty, opps, 22.0)
        frac_gk = clamp((gk_x - ix) / dx_g, 0.0, 1.0)
        line_y_at_gk = iy + (ty - iy) * frac_gk
        gk_dist = abs(line_y_at_gk - gk_pred_y)
        margin = gk_dist - gk_reach
        gk_pen = max(0.0, (gk_reach + 20.0 - gk_dist) / (gk_reach + 20.0)) * 1.08
        unsaveable_bonus = -0.55 if margin > 5.0 else 0.0
        corner_bonus = -0.14 * abs(frac)
        far_post_reb = -0.18 if (rebound_bias and iy * ty < 0.0 and abs(ty) > 25.0) else 0.0
        cost = blk + gk_pen + corner_bonus + unsaveable_bonus + far_post_reb
        if cost < best_cost:
            best_cost = cost
            best_y = ty
            best_blk = blk
            best_margin = margin
    return best_y, best_blk, best_margin


def fast_open_goal_y(
    ix: float,
    iy: float,
    opps: list[tuple[float, float, float, float, float]],
    opp_gk: tuple[float, float, float, float, float],
    pitch_hw: float,
    aim_corner_y: float,
) -> tuple[float, float]:
    """Fast 3-point open-corner scanner from an Ala's actual intercept point (ix, iy)."""
    gk_y = opp_gk[1]
    best_y = -aim_corner_y if gk_y >= 0.0 else aim_corner_y
    best_cost = 1e9
    best_blk = 1.0
    for ty in (-aim_corner_y, 0.0, aim_corner_y):
        blk = lane_blocked_score(ix, iy, pitch_hw, ty, opps, 21.5)
        gk_pen = max(0.0, 92.0 - abs(ty - gk_y)) * 0.0105
        corner_bonus = -0.12 if ty != 0.0 else 0.0
        cost = blk + gk_pen + corner_bonus
        if cost < best_cost:
            best_cost = cost
            best_y = ty
            best_blk = blk
    return best_y, best_blk


def gk_angle_bisector_pos(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    pitch_hw: float,
    goal_hh: float,
) -> tuple[float, float]:
    """Futsal angle-cutting Goleiro positioning hardened against 1.30x POWER rockets."""
    p1x, p1y = -pitch_hw, -goal_hh + 10.0
    p2x, p2y = -pitch_hw, goal_hh - 10.0
    d1x, d1y = p1x - bx, p1y - by
    d2x, d2y = p2x - bx, p2y - by
    l1 = max(1.0, math.hypot(d1x, d1y))
    l2 = max(1.0, math.hypot(d2x, d2y))
    bis_x = d1x / l1 + d2x / l2
    bis_y = d1y / l1 + d2y / l2
    bl = max(1e-4, math.hypot(bis_x, bis_y))
    bis_x /= bl
    bis_y /= bl

    ball_dist = math.hypot(bx + pitch_hw, by)
    if bx < -260.0:
        depth = clamp(20.0 + (ball_dist - 110.0) * 0.072, 18.0, 48.0)
    else:
        depth = clamp(29.0 + (ball_dist - 240.0) * 0.052, 25.0, 70.0)
    # Fast-shot retreat (critical vs 1.30x POWER rockets!)
    if bvx < -1.75:
        depth = min(depth, 22.0)
    target_x = -pitch_hw + depth

    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    lead_y = bvy * (5.4 if bvx < -0.5 else 3.8)
    target_y = clamp(target_y + lead_y, -goal_hh + 15.5, goal_hh - 15.5)
    return target_x, target_y


class MatchMemory:
    """Per-match lightweight role hysteresis, give-and-go & possession tracking."""

    __slots__ = (
        "gk_slot",
        "primary_slot",
        "fixo_slot",
        "last_tick",
        "had_control_ticks",
        "opp_gk_depth_ema",
        "last_pass_tick",
        "passer_slot",
    )

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.fixo_slot: int = 2
        self.last_tick: int = -1
        self.had_control_ticks: int = 0
        self.opp_gk_depth_ema: float = 48.0
        self.last_pass_tick: int = -100
        self.passer_slot: int = -1


class BayerVolt05Bot:
    def __init__(self) -> None:
        self.team: int = 0
        self.team_size: int = 5
        self.pitch_hw: float = 750.0
        self.pitch_hh: float = 320.0
        self.goal_hh: float = 105.0
        self.kick_margin: float = 4.0
        self.stamina_kick: bool = True
        self.memories: dict[int, MatchMemory] = {}

    def on_init(self, msg: dict) -> dict:
        self.team = int(msg["team"])
        self.team_size = int(msg["teamSize"])
        self.pitch_hw = float(msg["pitchHalfWidth"])
        self.pitch_hh = float(msg.get("pitchHalfHeight", 320.0))
        self.goal_hh = float(msg["goalHalfHeight"])
        self.kick_margin = float(msg["kickMargin"])
        self.stamina_kick = bool(msg.get("staminaKickEnabled", True))
        self.memories.clear()
        return {"type": "ready", "teamName": "BayerVolt05"}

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

    def act_for_match(self, state: dict) -> list[int]:
        team = self.team
        team_size = self.team_size
        pitch_hw = self.pitch_hw
        pitch_hh = self.pitch_hh
        goal_hh = self.goal_hh
        kick_margin = self.kick_margin
        stamina_kick = self.stamina_kick
        attack_dir = 1.0 if team == 0 else -1.0

        match_id = int(state["matchId"])
        tick = int(state.get("tick", 0))
        mem = self._get_mem(match_id, tick)

        # Scoreline & clock-aware game management
        score_raw = state.get("score")
        score_diff = 0
        score_sum = 0
        if isinstance(score_raw, (list, tuple)) and len(score_raw) >= 2:
            own_s = int(score_raw[0] if team == 0 else score_raw[1])
            opp_s = int(score_raw[1] if team == 0 else score_raw[0])
            score_diff = own_s - opp_s
            score_sum = own_s + opp_s
        elif isinstance(score_raw, dict):
            own_s = int(score_raw.get("red" if team == 0 else "blue", 0))
            opp_s = int(score_raw.get("blue" if team == 0 else "red", 0))
            score_diff = own_s - opp_s
            score_sum = own_s + opp_s

        protect_lead = (score_diff >= 1) and (tick > 5200)
        chase_late = (score_diff <= -1) and (tick > 5000)

        # Canonical coordinates: attack +X, own goal at -pitch_hw, opp goal at +pitch_hw
        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy
        bspeed = math.hypot(bvx, bvy)

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.2  # ~85.8
        aim_corner_y = safe_goal_y - 4.8                    # ~81.0

        players = state["players"]
        own_base = 0 if team == 0 else team_size
        opp_base = team_size if team == 0 else 0

        mates: list[tuple[float, float, float, float, float, int, float]] = []
        for i in range(team_size):
            p = players[own_base + i]
            mates.append(
                (
                    p["x"] * attack_dir,
                    p["y"],
                    p["vx"] * attack_dir,
                    p["vy"],
                    p["radius"],
                    int(p["kickCooldown"]),
                    float(p.get("stamina", 1.0)),
                )
            )

        opps: list[tuple[float, float, float, float, float]] = []
        for i in range(team_size):
            p = players[opp_base + i]
            opps.append(
                (
                    p["x"] * attack_dir,
                    p["y"],
                    p["vx"] * attack_dir,
                    p["vy"],
                    float(p.get("stamina", 1.0)),
                )
            )

        traj = predict_ball_trajectory(bx, by, bvx, bvy, br, pitch_hw, pitch_hh, goal_hh, MAX_PRED_TICKS)

        # Stamina-aware TTI computation (exact fatigue scaling, no overconfident control bias)
        mate_tti = []
        for m in mates:
            m_fat = MIN_FATIGUE_ACCEL + (1.0 - MIN_FATIGUE_ACCEL) * m[6]
            mate_tti.append(compute_tti(m[0], m[1], m[2], m[3], traj, m[4] + br + 2.0, m_fat))

        opp_tti = []
        for o in opps:
            o_fat = MIN_FATIGUE_ACCEL + (1.0 - MIN_FATIGUE_ACCEL) * o[4]
            opp_tti.append(compute_tti(o[0], o[1], o[2], o[3], traj, 15.0 + br + 2.0, o_fat))

        best_opp_tti = min((t[0] for t in opp_tti), default=99)
        best_mate_tti = min((t[0] for t in mate_tti), default=99)
        we_have_control = best_mate_tti <= best_opp_tti + 2

        if we_have_control:
            mem.had_control_ticks = 30
        elif mem.had_control_ticks > 0:
            mem.had_control_ticks -= 1

        opp_gk = min(opps, key=lambda o: (o[0] - pitch_hw) ** 2 + o[1] ** 2)
        opp_gk_depth_now = pitch_hw - opp_gk[0]
        mem.opp_gk_depth_ema = mem.opp_gk_depth_ema * 0.985 + opp_gk_depth_now * 0.015
        # Opponent-aware sweeper-keeper calibration (lesson from v2 HalfSpaceCityFC!)
        sweeper_thresh = 108.0 if mem.opp_gk_depth_ema > 82.0 else 124.0
        opp_gk_off_line = opp_gk_depth_now > sweeper_thresh
        opp_gk_rushing = opp_gk_depth_now > 96.0

        # =====================================================================
        # REAL-TIME OPPONENT FLANK STAMINA ANALYZER (XABI ALONSO OVERLOAD TARGET)
        # =====================================================================
        top_opp_stams = [o[4] for o in opps if o is not opp_gk and o[1] < -25.0]
        bot_opp_stams = [o[4] for o in opps if o is not opp_gk and o[1] > 25.0]
        top_flank_stam = (sum(top_opp_stams) / len(top_opp_stams)) if top_opp_stams else 1.0
        bot_flank_stam = (sum(bot_opp_stams) / len(bot_opp_stams)) if bot_opp_stams else 1.0
        # fatigued_flank_sign: -1.0 if top flank is more fatigued, +1.0 if bottom, 0.0 if balanced
        flank_stam_diff = bot_flank_stam - top_flank_stam
        if flank_stam_diff > 0.07:
            fatigued_flank_sign = -1.0
        elif flank_stam_diff < -0.07:
            fatigued_flank_sign = 1.0
        else:
            fatigued_flank_sign = 0.0

        # Detect incoming shot on our goal
        shot_threat = False
        shot_t = 99
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= -pitch_hw + 42.0 and tvx_b < -0.15 and abs(ty_b) <= goal_hh + 36.0:
                shot_threat = True
                shot_t = t
                break

        attack_shot_live = (bvx > 1.48) and (bx > 150.0) and (abs(by) < goal_hh + 145.0)
        is_kickoff = (abs(bx) < 1.5 and abs(by) < 1.5 and bspeed < 0.1)
        in_attack_corner = (bx > pitch_hw - 185.0) and (abs(by) > goal_hh + 6.0)
        ko_sign = 1.0 if ((match_id + score_sum) & 1) == 0 else -1.0
        opp_ball_dist = min((math.hypot(ox - bx, oy - by) for ox, oy, _, _, _ in opps), default=999.0)

        # =====================================================================
        # DYNAMIC ROLE ASSIGNMENT (1-2-1 DIAMOND + ANGLE-BISECTING GOLEIRO)
        # =====================================================================
        best_gk = 0
        best_gk_score = 1e18
        for i in range(team_size):
            mx, my = mates[i][0], mates[i][1]
            sc = math.hypot(mx - (-pitch_hw + 35.0), my * 1.15)
            if i == mem.gk_slot:
                sc -= 165.0
            if sc < best_gk_score:
                best_gk_score = sc
                best_gk = i
        mem.gk_slot = best_gk

        outfield = [i for i in range(team_size) if i != best_gk]

        best_prim = outfield[0] if outfield else 0
        best_prim_score = 1e18
        for i in outfield:
            tti = mate_tti[i][0]
            mx = mates[i][0]
            wrong_side_pen = 3.6 if mx > bx + 20.0 else 0.0
            sc = float(tti) + wrong_side_pen
            if i == mem.primary_slot:
                sc -= 1.6 if (we_have_control and bvx > 1.8 and bx > 120.0) else 2.6
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        fixo_cap_x = 78.0 if protect_lead else (235.0 if chase_late else 112.0)
        fixo_slot = -1
        if others:
            fixo_ax = clamp(bx - 225.0, -pitch_hw + 145.0, fixo_cap_x)
            fixo_ay = clamp(by * 0.42, -130.0, 130.0)
            best_f_sc = 1e18
            for i in others:
                sc = math.hypot(mates[i][0] - fixo_ax, mates[i][1] - fixo_ay)
                if i == mem.fixo_slot:
                    sc -= 45.0
                if sc < best_f_sc:
                    best_f_sc = sc
                    fixo_slot = i
            mem.fixo_slot = fixo_slot
            others = [i for i in others if i != fixo_slot]

        ball_side_sign = -1.0 if by < 0.0 else 1.0
        ala_overload = -1
        ala_crasher = -1
        if len(others) >= 2:
            y0, y1 = mates[others[0]][1], mates[others[1]][1]
            if (y0 * ball_side_sign) >= (y1 * ball_side_sign):
                ala_overload, ala_crasher = others[0], others[1]
            else:
                ala_overload, ala_crasher = others[1], others[0]
        elif len(others) == 1:
            ala_crasher = others[0]

        # Count box poachers for Rebound Engineering ("Shot-for-Rebound")
        box_poachers = 0
        for s_idx in (ala_overload, ala_crasher):
            if s_idx != -1 and mates[s_idx][0] > 435.0 and abs(mates[s_idx][1]) < goal_hh + 85.0:
                box_poachers += 1
        rebound_ready = (box_poachers >= 1) and (bx > 320.0)

        # Conditional Flotar: track unmarked weak-side back-door runner in our defensive half
        far_post_threat: tuple[float, float] | None = None
        if not we_have_control and bx < -90.0:
            for ox, oy, _, _, _ in opps:
                if ox < bx + 30.0 and ox < -140.0 and (oy * by < 0.0) and abs(oy) < 185.0:
                    if far_post_threat is None or ox < far_post_threat[0]:
                        far_post_threat = (ox, oy)

        # =====================================================================
        # PASS / CUTBACK / WALL-BANK / STAMINA-MISMATCH EVALUATION
        # =====================================================================
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        best_pass_val = 0.0
        is_cutback_or_tapin = False
        pass_is_bank = False
        pass_dist_chosen = 260.0

        if bx > -pitch_hw * 0.72:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _, m_stam = mates[i]
                min_dx = -195.0 if in_attack_corner else (-48.0 if bx > 460.0 else (-18.0 if bx > 350.0 else 40.0))
                if mx < bx + min_dx:
                    continue
                raw_dist = math.hypot(mx - bx, my - by)
                if raw_dist < 80.0 or raw_dist > 630.0:
                    continue

                # Lead time scales with damping-calibrated pass speed (SOFT/MED/STD/POW)
                exp_spd = 2.6 if raw_dist < 115.0 else (3.6 if raw_dist < 225.0 else (4.8 if raw_dist < 385.0 else 5.8))
                t_lead = clamp(raw_dist / exp_spd, 2.8, 15.0)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 32.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 32.0, pitch_hh - 32.0)

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps, 22.5)
                aim_pt_x, aim_pt_y = lead_x, lead_y
                used_bank = False
                if blk >= 0.54:
                    bank = find_bank_pass_point(bx, by, lead_x, lead_y, pitch_hh, br, opps)
                    if bank is not None and raw_dist < 480.0 and lead_x > bx + 65.0:
                        aim_pt_x, aim_pt_y, blk = bank
                        blk += 0.14
                        used_bank = True
                    else:
                        continue

                gb_top = lane_blocked_score(lead_x, lead_y, pitch_hw, -aim_corner_y, opps, 22.0)
                gb_bot = lane_blocked_score(lead_x, lead_y, pitch_hw, aim_corner_y, opps, 22.0)
                rec_shot_blk = gb_top if gb_top < gb_bot else gb_bot

                # Nearest defender distance AND stamina for Stamina-Gap Exploitation!
                rec_opp_dist = 999.0
                nearest_opp_stam = 1.0
                for ox, oy, _, _, ostam in opps:
                    od = math.hypot(ox - lead_x, oy - lead_y)
                    if od < rec_opp_dist:
                        rec_opp_dist = od
                        nearest_opp_stam = ostam

                space_bonus = min(rec_opp_dist, 150.0) * 0.0095
                val = (lead_x - bx) * 0.0115 - blk * 2.35 - rec_shot_blk * 0.95 + space_bonus

                # STAMINA-GAP OVERLOAD BONUS: feed fresh wingbacks vs fatigued defenders!
                if stamina_kick:
                    stam_adv = m_stam - nearest_opp_stam
                    if stam_adv > 0.14 and m_stam > 0.50:
                        val += min(stam_adv * 2.2, 1.35)
                    if fatigued_flank_sign != 0.0 and (lead_y * fatigued_flank_sign > 45.0) and m_stam > 0.52:
                        val += 0.45

                if bx < 130.0 and (lead_x - bx) > 150.0 and rec_opp_dist > 85.0 and blk < 0.36:
                    val += 1.65
                if bx > 190.0 and (lead_y * by < -1600.0) and abs(lead_y - by) > 125.0 and rec_opp_dist > 75.0:
                    val += 1.15
                if opp_gk_rushing and lead_x > 300.0 and abs(lead_y - opp_gk[1]) > 55.0:
                    val += 1.50

                tapin = False
                if in_attack_corner and lead_x > pitch_hw - 295.0 and abs(lead_y) < goal_hh + 45.0:
                    val += 4.6
                    tapin = True
                elif (
                    lead_x > 340.0
                    and abs(lead_y) < goal_hh + 40.0
                    and abs(lead_y - opp_gk[1]) > 52.0
                    and rec_shot_blk < 0.58
                ):
                    val += 3.9
                    tapin = True
                elif (
                    bx > 450.0
                    and abs(by) > 95.0
                    and lead_x > 360.0
                    and abs(lead_y) < 75.0
                    and rec_shot_blk < 0.46
                ):
                    val += 3.4
                    tapin = True
                elif lead_x > 290.0 and abs(lead_y) < goal_hh + 60.0:
                    val += 1.70

                # 2-Touch Give-and-Go (Pared) / Third-Man Bonus:
                # Immediately after receiving a pass, reward quick 1-touch square/return to the 3rd runner!
                if (tick - mem.last_pass_tick) <= 30 and bx > 180.0 and i != mem.passer_slot and lead_x > 330.0:
                    val += 0.85

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = (aim_pt_x, aim_pt_y)
                    is_cutback_or_tapin = tapin
                    pass_is_bank = used_bank
                    pass_dist_chosen = raw_dist

        # =====================================================================
        # PER-PLAYER ACTION COMPUTATION (STAMINA + 4-TIER KICK POWER)
        # =====================================================================
        out: list[int] = [NONE] * team_size
        danger_opp = min(opps, key=lambda o: o[0] + abs(o[1]) * 0.25)

        for slot in range(team_size):
            px, py, pvx, pvy, pr, kick_cd, p_stam = mates[slot]
            kick_range = pr + br + kick_margin
            dx_ball = bx - px
            dy_ball = by - py
            dist_ball = math.hypot(dx_ball, dy_ball)
            can_kick = (dist_ball <= kick_range) and (kick_cd == 0)

            tx, ty = px, py
            arrive_tau = 8.0
            want_kick = False
            kick_tier = KICK_TIER_STD
            want_sprint = False
            idle_deadzone = 1.4

            # -----------------------------------------------------------------
            # ROLE 1: GOLEIRO (FRESH ANGLE-BISECTOR + SPRINT SAVES)
            # -----------------------------------------------------------------
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_box = (bx < -pitch_hw + 225.0) and (abs(by) < goal_hh + 75.0)
                gk_is_fastest = (gk_tti <= best_mate_tti + 1) and (gk_tti <= best_opp_tti + 2)

                if shot_threat:
                    save_t = max(1, min(shot_t, gk_tti))
                    sx, sy, _, _ = traj[min(save_t, len(traj) - 1)]
                    tx = clamp(sx - 6.0, -pitch_hw + 16.0, -pitch_hw + 142.0)
                    ty = clamp(sy, -goal_hh + 14.0, goal_hh - 14.0)
                    arrive_tau = 2.4
                    want_sprint = p_stam > 0.08  # Full emergency sprint to save POWER rockets!
                elif in_box and gk_is_fastest and bx < -pitch_hw + 185.0:
                    flank_off = 0.0
                    if opp_ball_dist > 55.0:
                        flank_off = -7.0 if gk_iy >= 0.0 else 7.0
                    tx = clamp(gk_ix - 12.0, -pitch_hw + 14.0, -pitch_hw + 185.0)
                    ty = clamp(gk_iy + flank_off, -pitch_hh + 25.0, pitch_hh - 25.0)
                    arrive_tau = 2.9
                    want_sprint = (opp_ball_dist < 95.0) and (dist_ball > 55.0) and (p_stam > 0.50)
                else:
                    tx, ty = gk_angle_bisector_pos(bx, by, bvx, bvy, pitch_hw, goal_hh)
                    arrive_tau = 5.4
                    idle_deadzone = 10.0 if bx > -200.0 else 3.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    # Emergency POWER clear under heavy pressure, STD otherwise (never weak clears!)
                    if opp_ball_dist < 85.0 and p_stam > 0.40:
                        gk_tier = KICK_TIER_POW
                    else:
                        gk_tier = KICK_TIER_STD
                    imp = eff_kick_impulse(gk_tier, p_stam, stamina_kick)
                    vx_a = bvx + imp * nx
                    vy_a = bvy + imp * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.85:
                        want_kick = True
                        kick_tier = gk_tier

            # -----------------------------------------------------------------
            # ROLE 2: PRIMARY (CARRIER / HALF-SPACE DRAGGER / POWER FINISHER)
            # -----------------------------------------------------------------
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = opp_ball_dist
                contested_race = best_opp_tti <= p_tti + 5

                in_def_danger = (bx < -pitch_hw * 0.42) and (best_opp_tti <= p_tti + 10)
                in_shoot_zone = (
                    ((bx > 180.0) or (opp_gk_off_line and bx > 10.0))
                    and (abs(by) < goal_hh + 160.0)
                    and (not in_attack_corner)
                )

                # Evaluate shots using actual POWER rocket impulse for this player's stamina!
                pow_imp = eff_kick_impulse(KICK_TIER_POW, p_stam, stamina_kick)
                shot_y, shot_blk, gk_margin = evaluate_best_shot(
                    ix, iy, bvx, opps, opp_gk, pitch_hw, aim_corner_y,
                    shot_impulse=pow_imp, rebound_bias=rebound_ready
                )

                want_pass = False
                intended_tier = KICK_TIER_STD

                if is_kickoff:
                    # Turbo half-space laser switch on kickoff!
                    aim_x, aim_y = pitch_hw * 0.64, ko_sign * 132.0
                    intended_tier = KICK_TIER_POW if p_stam > 0.60 else KICK_TIER_STD
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 100.0:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        intended_tier = KICK_TIER_POW if (pass_dist_chosen > 390.0 and p_stam > 0.55) else KICK_TIER_STD
                    else:
                        # Angled flank/wall relief clear instead of central clearance
                        aim_x = bx + 420.0
                        flank_sign = 1.0 if by >= 0.0 else -1.0
                        if abs(by) < 40.0:
                            top_cnt = sum(1 for ox, oy, _, _, _ in opps if ox < 100.0 and oy < 0.0)
                            bot_cnt = sum(1 for ox, oy, _, _, _ in opps if ox < 100.0 and oy >= 0.0)
                            flank_sign = -1.0 if top_cnt <= bot_cnt else 1.0
                        aim_y = clamp(flank_sign * max(abs(by) * 1.15, 195.0), -pitch_hh + 42.0, pitch_hh - 42.0)
                        intended_tier = KICK_TIER_POW if p_stam > 0.45 else KICK_TIER_STD
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        intended_tier = KICK_TIER_SOFT if pass_dist_chosen < 115.0 else (KICK_TIER_MED if pass_dist_chosen < 225.0 else KICK_TIER_STD)
                    else:
                        aim_x = pitch_hw - 145.0
                        aim_y = -28.0 if by > 0.0 else 28.0
                        intended_tier = KICK_TIER_MED
                elif in_shoot_zone:
                    aim_x, aim_y = pitch_hw, shot_y
                    intended_tier = KICK_TIER_POW if p_stam > 0.35 else KICK_TIER_STD
                    if (
                        pass_target_slot != -1
                        and is_cutback_or_tapin
                        and abs(by) > 48.0
                        and not (bx > 505.0 and shot_blk < 0.28 and gk_margin > 4.0)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        intended_tier = KICK_TIER_SOFT if pass_dist_chosen < 115.0 else (KICK_TIER_MED if pass_dist_chosen < 225.0 else KICK_TIER_STD)
                    elif (
                        shot_blk > 0.54
                        and pass_target_slot != -1
                        and best_pass_val > 1.20
                        and not (rebound_ready and bx > 450.0 and shot_blk < 0.80)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        intended_tier = KICK_TIER_MED if (not pass_is_bank and pass_dist_chosen < 225.0) else KICK_TIER_STD
                elif pass_target_slot != -1 and bx > -320.0 and (opp_close < 130.0 or best_pass_val > 1.52 or pass_is_bank):
                    aim_x, aim_y = pass_target_pt
                    want_pass = True
                    if pass_is_bank:
                        intended_tier = KICK_TIER_STD
                    elif pass_dist_chosen > 385.0 and p_stam > 0.58:
                        intended_tier = KICK_TIER_POW
                    elif pass_dist_chosen > 225.0:
                        intended_tier = KICK_TIER_STD
                    elif pass_dist_chosen < 115.0:
                        intended_tier = KICK_TIER_SOFT
                    else:
                        intended_tier = KICK_TIER_MED
                elif 100.0 < bx < 520.0 and shot_blk > 0.36 and opp_close > 62.0:
                    # Xabi Alonso Half-Space Drag biased toward the MOST FATIGUED OPPONENT FLANK!
                    top_blk = lane_blocked_score(ix, iy, min(pitch_hw - 110.0, ix + 240.0), -145.0, opps, 26.0)
                    bot_blk = lane_blocked_score(ix, iy, min(pitch_hw - 110.0, ix + 240.0), 145.0, opps, 26.0)
                    top_cost = top_blk - (0.28 if fatigued_flank_sign < 0.0 else 0.0)
                    bot_cost = bot_blk - (0.28 if fatigued_flank_sign > 0.0 else 0.0)
                    hs_sign = -1.0 if top_cost <= bot_cost else 1.0
                    aim_x = min(pitch_hw - 95.0, ix + 250.0)
                    aim_y = hs_sign * 145.0
                    intended_tier = KICK_TIER_STD
                else:
                    aim_x, aim_y = pitch_hw, shot_y * 0.65
                    intended_tier = KICK_TIER_POW if (bx > 260.0 and p_stam > 0.38) else KICK_TIER_STD

                cover_shadow_y = 0.0
                if (not we_have_control) and bx < 220.0 and abs(by) > 60.0:
                    cover_shadow_y = -0.18 if by > 0.0 else 0.18

                intended_imp = eff_kick_impulse(intended_tier, p_stam, stamina_kick)
                tx, ty, arrive_tau, aim_nx, aim_ny, aligned_drive = approach_ball_for_strike(
                    px, py, pr, br, ix, iy, ivx, ivy,
                    aim_x, aim_y, dist_ball,
                    kick_impulse=intended_imp,
                    contested=contested_race,
                    cover_shadow_y=cover_shadow_y,
                )
                tx = clamp(tx, -pitch_hw - 35.0, pitch_hw + 35.0)
                ty = clamp(ty, -pitch_hh - 25.0, pitch_hh + 25.0)

                # Disciplined SPRINT budgeting:
                # 1) TURBO-DRIBBLE CARRY-TO-ROCKET when laser-aligned behind ball in attacking half!
                # 2) Contested 50/50 races & deep transition recovery when dist_ball > 58
                if aligned_drive and we_have_control and bx > 95.0 and p_stam > 0.36:
                    want_sprint = True
                elif dist_ball > 58.0:
                    if contested_race and p_tti > 4 and p_tti <= 22 and p_stam > 0.48:
                        want_sprint = True
                    elif we_have_control and opp_close > 85.0 and bx > 85.0 and p_stam > 0.56:
                        want_sprint = True
                    elif (not we_have_control) and ((bx < -220.0 and p_stam > 0.44) or (bx < 80.0 and px > bx + 38.0 and p_stam > 0.58)):
                        want_sprint = True

                # --- Physics-Exact 4-Tier Kick Decision ---
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball

                    # 1. POWER ROCKET Shot Gate (1.30x impulse beats angle-bisector keepers!)
                    shot_tier = KICK_TIER_POW if p_stam > 0.34 else KICK_TIER_STD
                    s_imp = eff_kick_impulse(shot_tier, p_stam, stamina_kick)
                    svx = bvx + s_imp * nx
                    svy = bvy + s_imp * ny
                    sv_mag = math.hypot(svx, svy)

                    if not is_kick_own_goal_risk(bx, by, svx, svy, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, t_goal = ray_crosses_x(bx, by, svx, svy, pitch_hw, pitch_hh, br, 68)
                        if hits_goal and abs(y_goal) <= safe_goal_y and svx > 1.5:
                            pred_gk_y = clamp(
                                opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[min(t_goal, 12)],
                                -safe_goal_y, safe_goal_y
                            )
                            gk_fat = MIN_FATIGUE_ACCEL + (1.0 - MIN_FATIGUE_ACCEL) * opp_gk[4]
                            gk_reach_t = REACH_RADIUS[min(t_goal, MAX_PRED_TICKS)] * 0.72 * gk_fat + 20.0
                            gk_gap = abs(y_goal - pred_gk_y)
                            sweeper_exposed = (
                                opp_gk_off_line
                                and lane_blocked_score(bx, by, pitch_hw, y_goal, opps, 21.0) < 0.30
                            )
                            unsaveable_shot = (gk_gap > gk_reach_t) and (bx > 235.0)
                            # Velocity-stacked POWER rocket beats GK even from edge of box / forces violent parries!
                            power_rocket = (
                                (bx > 280.0 and sv_mag > 6.30 and gk_gap > 32.0 and shot_blk < 0.28)
                                or (bx > 340.0 and sv_mag > 6.15 and gk_gap > 30.0 and shot_blk < 0.38)
                                or (bx > 375.0 and sv_mag > 6.35 and gk_gap > gk_reach_t * 0.68)
                                or (bx > 405.0 and sv_mag > 5.85 and gk_gap > 25.0)
                                or (bx > 490.0 and sv_mag > 4.9)
                            )
                            fatigued_gk_shot = (opp_gk[4] < 0.78) and (bx > 270.0) and (sv_mag > 5.9) and (gk_gap > 32.0)
                            rebound_shot_ok = (
                                rebound_ready
                                and bx > 285.0
                                and sv_mag > 5.7
                                and gk_gap > 24.0
                            )
                            pressured_shot = (bx > 335.0) and (opp_close < 64.0) and (gk_gap > 32.0)
                            if sweeper_exposed or unsaveable_shot or power_rocket or fatigued_gk_shot or rebound_shot_ok or pressured_shot:
                                want_kick = True
                                kick_tier = shot_tier

                    # 2. Defensive emergency clear (POWER when pressured deep & fresh)
                    if not want_kick and in_def_danger:
                        clr_tier = KICK_TIER_POW if p_stam > 0.45 else KICK_TIER_STD
                        c_imp = eff_kick_impulse(clr_tier, p_stam, stamina_kick)
                        cvx = bvx + c_imp * nx
                        cvy = bvy + c_imp * ny
                        if (not is_kick_own_goal_risk(bx, by, cvx, cvy, pitch_hw, pitch_hh, goal_hh)) and cvx > 1.05:
                            want_kick = True
                            kick_tier = clr_tier

                    # 3. Scrum / pin pop-out
                    if not want_kick and opp_close < 44.0 and bspeed < 0.75:
                        p_imp = eff_kick_impulse(KICK_TIER_STD, p_stam, stamina_kick)
                        pvx_a = bvx + p_imp * nx
                        pvy_a = bvy + p_imp * ny
                        if (not is_kick_own_goal_risk(bx, by, pvx_a, pvy_a, pitch_hw, pitch_hh, goal_hh)) and pvx_a > 0.65:
                            want_kick = True
                            kick_tier = KICK_TIER_STD

                    # 4. Pressure-Adaptive Pass / Cutback / Kickoff / Progressive Drive
                    if not want_kick:
                        t_use = intended_tier if (intended_tier != KICK_TIER_POW or want_pass) else KICK_TIER_STD
                        imp_u = eff_kick_impulse(t_use, p_stam, stamina_kick)
                        vx_a = bvx + imp_u * nx
                        vy_a = bvy + imp_u * ny
                        v_mag = math.hypot(vx_a, vy_a)
                        if v_mag > 1.0 and not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                            cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                            urgent = (opp_close < 62.0) or (best_opp_tti <= p_tti + 3)
                            if in_attack_corner and cos_align > (0.76 if urgent else 0.80):
                                want_kick = True
                                kick_tier = t_use
                                mem.last_pass_tick = tick
                                mem.passer_slot = slot
                            elif want_pass and cos_align > (0.80 if urgent else (0.90 if pass_is_bank else 0.85)):
                                want_kick = True
                                kick_tier = t_use
                                mem.last_pass_tick = tick
                                mem.passer_slot = slot
                            elif is_kickoff and cos_align > 0.82:
                                want_kick = True
                                kick_tier = intended_tier
                            elif bx > 220.0 and cos_align > (0.80 if urgent else 0.88) and opp_close < 96.0:
                                want_kick = True
                                kick_tier = KICK_TIER_STD
                            elif opp_close < 92.0 and cos_align > 0.76 and vx_a > 0.8:
                                want_kick = True
                                kick_tier = KICK_TIER_STD

            # -----------------------------------------------------------------
            # ROLE 3: FIXO (FRESH RESTVERTEIDIGUNG PIVOT & SLOT GUARD)
            # -----------------------------------------------------------------
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                if is_kickoff:
                    tx, ty = -225.0, 0.0
                    arrive_tau = 7.0
                    idle_deadzone = 14.0
                elif f_tti <= 11 and f_tti <= best_opp_tti + 1 and bx < 175.0:
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 3.0
                    want_sprint = (best_opp_tti <= f_tti + 4) and (dist_ball > 60.0) and (p_stam > 0.55)
                elif we_have_control:
                    tx = clamp(bx - 225.0, -pitch_hw + 148.0, fixo_cap_x)
                    ty = clamp(by * 0.42, -135.0, 135.0)
                    arrive_tau = 6.8
                    idle_deadzone = 14.0
                else:
                    if bx < -255.0 and abs(by) > 165.0:
                        tx = clamp(bx - 95.0, -pitch_hw + 115.0, -230.0)
                        ty = clamp(by * 0.42, -95.0, 95.0)
                        want_sprint = (p_stam > 0.52) and (bx < -380.0)
                    elif bx < -340.0:
                        tx = clamp(bx - 125.0, -pitch_hw + 115.0, -200.0)
                        ty = clamp(by * 0.54, -115.0, 115.0)
                        want_sprint = (p_stam > 0.48) and (best_opp_tti < 14)
                    else:
                        shift = -38.0 if protect_lead else 0.0
                        tx = clamp(bx * 0.62 + (-pitch_hw) * 0.38 + shift, -pitch_hw + 135.0, 68.0)
                        ty = clamp(by * 0.52, -145.0, 145.0)
                        if danger_opp[0] < bx - 30.0 and danger_opp[0] < 65.0 and abs(danger_opp[1]) < 185.0:
                            tx = min(tx, max(-pitch_hw + 125.0, danger_opp[0] - 28.0))
                            ty = ty * 0.45 + danger_opp[1] * 0.55
                            if danger_opp[0] < -140.0 and p_stam > 0.50:
                                want_sprint = True
                        idle_deadzone = 12.0 if bx > -100.0 else 3.0
                    arrive_tau = 5.2

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    # Shot -> POWER; Deep clear -> POWER if fresh; Midfield outlet -> STD (never weak!)
                    f_tier = KICK_TIER_POW if ((bx > 260.0 and p_stam > 0.35) or (bx < -380.0 and p_stam > 0.45)) else KICK_TIER_STD
                    f_imp = eff_kick_impulse(f_tier, p_stam, stamina_kick)
                    vx_a = bvx + f_imp * nx
                    vy_a = bvy + f_imp * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.3:
                            want_kick = True
                            kick_tier = KICK_TIER_POW if p_stam > 0.34 else KICK_TIER_STD
                        elif vx_a > 0.95:
                            want_kick = True
                            kick_tier = f_tier

            # -----------------------------------------------------------------
            # ROLE 4: BALL-SIDE ALA (HALF-SPACE PINNER & 3RD-MAN LAYOFF)
            # -----------------------------------------------------------------
            elif slot == ala_overload:
                a_tti, a_ix, a_iy, a_ivx, a_ivy = mate_tti[slot]
                layoff_active = False
                layoff_aim_nx = 1.0
                layoff_aim_ny = 0.0
                layoff_dist = 200.0

                if is_kickoff:
                    tx = 52.0
                    ty = ko_sign * 136.0
                    arrive_tau = 4.8
                elif a_tti <= 15 and a_tti <= best_opp_tti + 2 and bx > 140.0:
                    ala_shot_y, ala_shot_blk = fast_open_goal_y(a_ix, a_iy, opps, opp_gk, pitch_hw, aim_corner_y)
                    strike_x, strike_y = pitch_hw, ala_shot_y
                    strike_imp = eff_kick_impulse(KICK_TIER_POW if p_stam > 0.34 else KICK_TIER_STD, p_stam, stamina_kick)
                    if ala_crasher != -1:
                        cx, cy, cvx, cvy, _, _, _ = mates[ala_crasher]
                        c_lead_x = clamp(cx + cvx * 6.0, 260.0, pitch_hw - 38.0)
                        c_lead_y = clamp(cy + cvy * 6.0, -goal_hh - 35.0, goal_hh + 35.0)
                        gk_shades_us = (abs(opp_gk[1] - a_iy) < 44.0) and (abs(c_lead_y - opp_gk[1]) > 72.0) and (c_lead_x > 410.0)
                        if (
                            (ala_shot_blk > 0.44 or gk_shades_us)
                            and c_lead_x > 340.0
                            and abs(c_lead_y - a_iy) > 68.0
                            and lane_blocked_score(a_ix, a_iy, c_lead_x, c_lead_y, opps, 21.0) < 0.46
                        ):
                            strike_x, strike_y = c_lead_x, c_lead_y
                            layoff_active = True
                            layoff_dist = math.hypot(c_lead_x - a_ix, c_lead_y - a_iy)
                            l_t = KICK_TIER_SOFT if layoff_dist < 115.0 else (KICK_TIER_MED if layoff_dist < 225.0 else KICK_TIER_STD)
                            strike_imp = eff_kick_impulse(l_t, p_stam, stamina_kick)
                    tx, ty, arrive_tau, layoff_aim_nx, layoff_aim_ny, a_aligned = approach_ball_for_strike(
                        px, py, pr, br, a_ix, a_iy, a_ivx, a_ivy,
                        strike_x, strike_y, dist_ball,
                        kick_impulse=strike_imp, contested=True
                    )
                    want_sprint = (a_aligned or dist_ball > 34.0) and (p_stam > 0.40)
                elif attack_shot_live:
                    tx = pitch_hw - 142.0
                    ty = ball_side_sign * 30.0
                    arrive_tau = 3.5
                    want_sprint = p_stam > 0.48
                elif we_have_control:
                    if in_attack_corner:
                        tx = pitch_hw - 150.0
                        ty = -ball_side_sign * 20.0
                    elif abs(by) > 120.0 and bx > 65.0:
                        tx = clamp(bx + 98.0, 245.0, pitch_hw - 135.0)
                        ty = ball_side_sign * 52.0
                    elif bx > 350.0:
                        tx = clamp(bx - 30.0, 390.0, pitch_hw - 150.0)
                        ty = ball_side_sign * 74.0
                    else:
                        tx = clamp(bx + 110.0, -185.0, pitch_hw - 140.0)
                        ty = ball_side_sign * clamp(abs(by) + 82.0, 138.0, 220.0)
                    arrive_tau = 5.4
                    if fatigued_flank_sign == ball_side_sign and bx > 100.0 and p_stam > 0.50:
                        want_sprint = True
                    elif bx > 220.0 and px < bx + 35.0 and p_stam > 0.54:
                        want_sprint = True
                    idle_deadzone = 15.0
                else:
                    if bx < 120.0 and bx > -pitch_hw + 155.0 and abs(by) > 155.0 and opp_ball_dist < 56.0:
                        tx = clamp(bx - 52.0, -pitch_hw + 170.0, 185.0)
                        ty = clamp(by - ball_side_sign * 40.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                        arrive_tau = 4.6
                    else:
                        shift_back = 122.0 if protect_lead else 108.0
                        tx = clamp(bx - shift_back, -pitch_hw + 185.0, 185.0 if protect_lead else 225.0)
                        ty = clamp(by * 0.78 + ball_side_sign * 38.0, -pitch_hh + 52.0, pitch_hh - 52.0)
                        arrive_tau = 6.0
                        idle_deadzone = 14.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    a_stier = KICK_TIER_POW if p_stam > 0.34 else KICK_TIER_STD
                    s_imp = eff_kick_impulse(a_stier, p_stam, stamina_kick)
                    svx = bvx + s_imp * nx
                    svy = bvy + s_imp * ny
                    if not is_kick_own_goal_risk(bx, by, svx, svy, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, svx, svy, pitch_hw, pitch_hh, br, 68)
                        if hits_goal and abs(y_goal) <= safe_goal_y and svx > 1.15:
                            want_kick = True
                            kick_tier = a_stier
                        elif layoff_active:
                            l_tier = KICK_TIER_SOFT if layoff_dist < 115.0 else (KICK_TIER_MED if layoff_dist < 225.0 else KICK_TIER_STD)
                            l_imp = eff_kick_impulse(l_tier, p_stam, stamina_kick)
                            lvx = bvx + l_imp * nx
                            lvy = bvy + l_imp * ny
                            vm = math.hypot(lvx, lvy)
                            if vm > 1.0 and (lvx * layoff_aim_nx + lvy * layoff_aim_ny) / vm > 0.84:
                                want_kick = True
                                kick_tier = l_tier
                        elif svx > 1.35 and bx < -120.0:
                            want_kick = True
                            kick_tier = KICK_TIER_STD

            # -----------------------------------------------------------------
            # ROLE 5: WEAK-SIDE ALA (FRIMPONG TURBO OVERLOAD & SEGUNDO PALO)
            # -----------------------------------------------------------------
            else:
                weak_sign = -ball_side_sign
                c_tti, c_ix, c_iy, c_ivx, c_ivy = mate_tti[slot]
                if is_kickoff:
                    tx = -52.0
                    ty = -ko_sign * 142.0
                    arrive_tau = 5.6
                elif c_tti <= 16 and c_tti <= best_opp_tti + 2 and bx > 110.0:
                    crash_shot_y, _ = fast_open_goal_y(c_ix, c_iy, opps, opp_gk, pitch_hw, aim_corner_y)
                    pow_imp = eff_kick_impulse(KICK_TIER_POW if p_stam > 0.34 else KICK_TIER_STD, p_stam, stamina_kick)
                    tx, ty, arrive_tau, _, _, c_aligned = approach_ball_for_strike(
                        px, py, pr, br, c_ix, c_iy, c_ivx, c_ivy,
                        pitch_hw, crash_shot_y, dist_ball,
                        kick_impulse=pow_imp, contested=True
                    )
                    want_sprint = (c_aligned or dist_ball > 34.0) and (p_stam > 0.38)
                elif attack_shot_live:
                    tx = pitch_hw - 98.0
                    ty = weak_sign * 48.0
                    arrive_tau = 3.2
                    want_sprint = p_stam > 0.45
                elif we_have_control:
                    if bx > 140.0:
                        tx = clamp(bx + 190.0, 445.0, pitch_hw - 84.0)
                        ty = weak_sign * clamp(96.0 - max(0.0, (bx - 220.0) * 0.20), 42.0, 100.0)
                        arrive_tau = 4.8
                    else:
                        tx = clamp(bx + 295.0, 20.0, pitch_hw - 92.0)
                        ty = weak_sign * 142.0
                        arrive_tau = 4.6
                    # FRIMPONG STAMINA-GAP OVERLOAD: sprint down the weak flank when fresh vs fatigued!
                    if fatigued_flank_sign == weak_sign and p_stam > 0.46:
                        want_sprint = True
                    elif bx > 180.0 and px < bx + 85.0 and p_stam > 0.50:
                        want_sprint = True
                    idle_deadzone = 15.0
                else:
                    if far_post_threat is not None and (far_post_threat[1] * weak_sign > 0.0):
                        tx = clamp(far_post_threat[0] - 28.0, -pitch_hw + 145.0, 160.0)
                        ty = clamp(far_post_threat[1] * 0.85, -165.0, 165.0)
                        arrive_tau = 4.8
                        want_sprint = (bx < -250.0) and (p_stam > 0.50)
                    elif bx < -180.0:
                        tx = clamp(bx + 235.0, -250.0, 165.0)
                        ty = weak_sign * 110.0
                        arrive_tau = 6.0
                        idle_deadzone = 14.0
                    else:
                        tx = clamp(bx - (125.0 if (protect_lead or bx > 150.0) else 90.0), -pitch_hw + 190.0, 170.0 if protect_lead else 215.0)
                        ty = weak_sign * 88.0
                        # Early counter-runner cover shadow (stops low-block counters like Atletico CortoMuso!)
                        for ox, oy, _, _, _ in opps:
                            if ox < bx - 25.0 and ox < 140.0 and oy * weak_sign > 20.0:
                                tx = min(tx, clamp(ox - 28.0, -pitch_hw + 160.0, 175.0))
                                ty = ty * 0.45 + oy * 0.55
                                break
                        arrive_tau = 5.4 if bx > 150.0 else 6.0
                        idle_deadzone = 14.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    c_stier = KICK_TIER_POW if p_stam > 0.34 else KICK_TIER_STD
                    s_imp = eff_kick_impulse(c_stier, p_stam, stamina_kick)
                    svx = bvx + s_imp * nx
                    svy = bvy + s_imp * ny
                    if not is_kick_own_goal_risk(bx, by, svx, svy, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, svx, svy, pitch_hw, pitch_hh, br, 68)
                        if hits_goal and abs(y_goal) <= safe_goal_y and svx > 1.05:
                            want_kick = True
                            kick_tier = c_stier
                        elif svx > 1.35 and bx < -120.0:
                            want_kick = True
                            kick_tier = KICK_TIER_STD

            # --- Anti-Clumping Teammate Separation ---
            if slot != best_gk:
                sep_x = 0.0
                sep_y = 0.0
                for j in range(team_size):
                    if j == slot:
                        continue
                    mx, my = mates[j][0], mates[j][1]
                    sdx = px - mx
                    sdy = py - my
                    sd2 = sdx * sdx + sdy * sdy
                    min_sep = 48.0 if slot != best_prim else 34.0
                    if 1e-6 < sd2 < min_sep * min_sep:
                        sd = math.sqrt(sd2)
                        push = (min_sep - sd) * 1.1
                        sep_x += (sdx / sd) * push
                        sep_y += (sdy / sd) * push
                tx += sep_x
                ty += sep_y

            bits = steer_to_point(
                px, py, pvx, pvy, tx, ty,
                stamina=p_stam,
                arrive_tau=arrive_tau,
                want_sprint=want_sprint,
                idle_deadzone=idle_deadzone,
                stamina_kick=stamina_kick,
            )
            if want_kick:
                # Clear SPRINT when kicking (physics ignores sprint while kicking) and set power tier
                bits = (bits & ~SPRINT) | KICK | (kick_tier if stamina_kick else 0)

            if team == 1:
                bits = mirror_bits_x(bits)

            out[slot] = bits

        return out


def main() -> None:
    bot = BayerVolt05Bot()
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

        if mtype == "init":
            resp = bot.on_init(msg)
            stdout.write(dumps(resp) + "\n")
            stdout.flush()
        elif mtype == "reset_matches":
            bot.on_reset_matches(msg)
        elif mtype == "step_batch":
            actions = [
                {"matchId": st["matchId"], "inputs": bot.act_for_match(st)}
                for st in msg["states"]
            ]
            stdout.write(
                dumps({"type": "act_batch", "batchSeq": msg["batchSeq"], "actions": actions}) + "\n"
            )
            stdout.flush()
        elif mtype == "shutdown":
            break


if __name__ == "__main__":
    main()
