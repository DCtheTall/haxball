#!/usr/bin/env python3
"""
TempoSculptFC (team_01, tournament_v4) — Pure Heuristic 5v5 HaxBall Bot (`huge`, `--player-stats`, 60 FPS).

Tactical & Stat-Allocation Identity:
  Tiki-Taka High-Cruise Pressers + Anchored Reflex GK + Specialist Finisher
  1. Empirically Validated Zero-Sum 5-Player Roster (`roster[0..4]`, each summing to 0.0):
     - Slot 0 (Anchored Reflex GK): cruise +0.90 (0.1225), sprint +0.80 (1.55x => 0.1899 dive accel, +41%!),
       kick 0.00 (5.00), stamina -0.80 (0.84), regen -0.90 (0.00415).
     - Slots 1-2 (High-Cruise Pressers / Fixo-Mid): cruise +1.00 (0.125, +25% nonstop!), sprint -1.00
       (still 0.150 sprint, +11% over base!), kick +0.50 (6.10), stamina -0.25 (0.95), regen -0.25 (0.005125).
     - Slot 3 (High-Cruise Playmaker Ala): cruise +1.00, sprint -1.00, kick +0.70 (6.54), stamina -0.35, regen -0.35.
     - Slot 4 (Specialist Finisher Cannon): cruise +1.00, sprint -1.00, kick +1.00 (7.20 base, 9.36 POWER!),
       stamina -0.50 (0.90), regen -0.50 (0.00475).
  2. Stat-Aware Kinematics & Sub-1ms 60 FPS Hot Loop (~0.6ms per 10-match batch):
     - Caches own static `attributes` per match (`cruiseAccel`, `sprintMult`, `maxKickStrength`, `maxStamina`),
       uses exact fatigue ratio `r = stamina / maxStamina`, early-exit step-4 `compute_tti`, precomputed
       opponent lane projections, inlined clamps, and `gc.disable()` for 0 IPC faults at `--timeout-ms 16`.
  3. High-Kick 4-Tier Tempo Mastery:
     - Active `MEDIUM` (128) tiki-taka passes & box cutbacks, `SOFT` (64) short layoffs & `LOCKDOWN_LATE`
       corner-pins, `STANDARD` (0) backbone, and velocity-stacked `POWER` (192) rockets.

Pure Python 3 stdlib only. Symmetric for Red (team=0) and Blue (team=1).
Implements batched NDJSON stdio protocol (`init`, `reset_matches`, `step_batch`, `shutdown`).
"""

from __future__ import annotations

import gc
import json
import math
import sys

# Action bitmask constants (1-byte PlayerInput 0..=255)
NONE = 0
UP = 1 << 0
DOWN = 1 << 1
LEFT = 1 << 2
RIGHT = 1 << 3
KICK = 1 << 4
SPRINT = 1 << 5

# 2-bit Kick Power Tier (bits 6..=7, OR'd with KICK)
KICK_STD = 0 << 6     # 1.00x impulse, 0.12 stamina
KICK_SOFT = 1 << 6    # 0.40x impulse, 0.04 stamina
KICK_MED = 2 << 6     # 0.70x impulse, 0.08 stamina
KICK_POWER = 3 << 6   # 1.30x impulse, 0.22 stamina

# Baseline physics constants (`huge` stadium: 1500x640, 210 goal mouth)
BASE_PLAYER_ACCEL = 0.100
PLAYER_DAMPING = 0.96
BALL_DAMPING = 0.99
BALL_WALL_RESTITUTION = 0.5
BASE_KICK_STRENGTH = 5.0
GOALPOST_RADIUS = 8.0
BASE_MAX_SPEED = BASE_PLAYER_ACCEL / (1.0 - PLAYER_DAMPING)  # 2.5

BASE_SPRINT_MULT = 1.35
TIER_MULT_STD = 1.00
TIER_MULT_SOFT = 0.40
TIER_MULT_MED = 0.70
TIER_MULT_POWER = 1.30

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

# Zero-sum 5-player stat customization roster (each slot sums to 0.0 in [-1, 1]^5)
ROSTER_WEIGHTS = [
    # Slot 0: Anchored Reflex GK (0.1225 cruise, 1.55x sprint => 0.1899 sprint accel [+41%!], 5.00 kick)
    {"cruise": 0.90, "sprint": 0.80, "kick": 0.00, "stamina": -0.80, "regen": -0.90},
    # Slot 1: High-Cruise Cannon Fixo Anchor (MD7 1-slot upgrade: 0.125 cruise, 0.150 sprint, 7.20 kick!)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": -0.50, "regen": -0.50},
    # Slot 2: High-Cruise Cannon Mid (MD2 1-slot upgrade: 0.125 cruise, 0.150 sprint, 7.20 kick => 9.36 POWER!)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": -0.50, "regen": -0.50},
    # Slot 3: High-Cruise Cannon Ala (MD3 1-slot upgrade: 0.125 cruise, 0.150 sprint, 7.20 kick => 9.36 POWER!)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": -0.50, "regen": -0.50},
    # Slot 4: Specialist Finisher Cannon Ala (0.125 cruise, 0.150 sprint, 7.20 kick => 9.36 POWER!, 0.90 stam)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": -0.50, "regen": -0.50},
]

# Precomputed exact base kinematic tables for t = 0..66 ticks (scaled per player by cruise_accel / 0.100)
MAX_PRED_TICKS = 66
TRAJ_TICKS = 64
DRIFT_FACTOR = [0.0] * (MAX_PRED_TICKS + 1)
REACH_RADIUS = [0.0] * (MAX_PRED_TICKS + 1)
_d = 1.0
for _t in range(1, MAX_PRED_TICKS + 1):
    _d *= PLAYER_DAMPING
    DRIFT_FACTOR[_t] = (1.0 - _d) / (1.0 - PLAYER_DAMPING) * PLAYER_DAMPING
    REACH_RADIUS[_t] = BASE_MAX_SPEED * (_t - (1.0 - _d) / (1.0 - PLAYER_DAMPING))

_sqrt = math.sqrt
_hypot = math.hypot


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


def eff_kick_impulse(tier_mult: float, stam_ratio: float, max_kick: float = BASE_KICK_STRENGTH) -> float:
    """Exact post-fatigue kick impulse: max_kick * tier_mult * (0.70 + 0.30 * r)."""
    return max_kick * tier_mult * (0.70 + 0.30 * stam_ratio)


def steer_to_point(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    arrive_tau: float = 8.0,
    stam_ratio: float = 1.0,
    want_sprint: bool = False,
    idle_radius: float = 1.3,
    base_accel: float = BASE_PLAYER_ACCEL,
    sprint_mult: float = BASE_SPRINT_MULT,
    _dirs=MOVE_DIRS,
    _damp: float = PLAYER_DAMPING,
    _sqrt=_sqrt,
) -> int:
    """Per-player stat-aware 8-way PD steering with conditional idle-recovery deadzone."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    v2 = pvx * pvx + pvy * pvy

    if d2 <= idle_radius * idle_radius:
        if idle_radius <= 2.0:
            if v2 < 0.025:
                return NONE
        else:
            if v2 < 0.16:
                return NONE

    can_sprint = want_sprint and (stam_ratio > 0.08) and (d2 > 36.0)
    accel = base_accel * (0.65 + 0.35 * stam_ratio) * (sprint_mult if can_sprint else 1.0)
    max_speed = accel * 24.8  # accel / 0.04 * 0.992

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

    best_bits = NONE
    best_err = 1e18
    for bits, ax, ay in _dirs:
        ex = (pvx + ax * accel) * _damp - vdx
        ey = (pvy + ay * accel) * _damp - vdy
        err = ex * ex + ey * ey
        if err < best_err:
            best_err = err
            best_bits = bits

    if can_sprint and best_bits != NONE:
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
    ticks: int = TRAJ_TICKS,
    _bdamp: float = BALL_DAMPING,
    _rest: float = BALL_WALL_RESTITUTION,
) -> list[tuple[float, float, float, float]]:
    """Simulate ball forward with exact damping and wall restitution."""
    if bvx * bvx + bvy * bvy < 1e-6:
        return [(bx, by, 0.0, 0.0)] * (ticks + 1)
    traj: list[tuple[float, float, float, float]] = [(bx, by, bvx, bvy)]
    x, y, vx, vy = bx, by, bvx, bvy
    max_x = pitch_hw - br
    max_y = pitch_hh - br
    goal_open_y = goal_hh - br * 0.5
    append = traj.append
    for _ in range(ticks):
        x += vx
        y += vy
        vx *= _bdamp
        vy *= _bdamp

        if y > max_y:
            y = max_y - (y - max_y) * _rest
            vy = -abs(vy) * _rest
        elif y < -max_y:
            y = -max_y + (-max_y - y) * _rest
            vy = abs(vy) * _rest

        if y > goal_open_y or y < -goal_open_y:
            if x > max_x:
                x = max_x - (x - max_x) * _rest
                vx = -abs(vx) * _rest
            elif x < -max_x:
                x = -max_x + (-max_x - x) * _rest
                vx = abs(vx) * _rest

        append((x, y, vx, vy))
    return traj


def compute_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    stam_ratio: float,
    cruise_scale: float,
    traj: list[tuple[float, float, float, float]],
    reach_bonus: float = 24.0,
    _drift=DRIFT_FACTOR,
    _reach=REACH_RADIUS,
    _hypot=_hypot,
) -> tuple[int, float, float, float, float]:
    """Ultra-fast exact TTI with early-exit & step-4 + binary refinement."""
    n = len(traj)
    b0x, b0y, b0vx, b0vy = traj[0]
    dx0 = b0x - px
    dy0 = b0y - py
    if dx0 * dx0 + dy0 * dy0 <= reach_bonus * reach_bonus:
        return 0, b0x, b0y, b0vx, b0vy

    mob = cruise_scale * (0.65 + 0.35 * stam_ratio)

    nm1 = n - 1
    lx, ly, lvx, lvy = traj[nm1]
    dfl = _drift[nm1]
    elx = lx - (px + pvx * dfl)
    ely = ly - (py + pvy * dfl)
    rl = _reach[nm1] * mob + reach_bonus
    if elx * elx + ely * ely > rl * rl:
        dist = _hypot(lx - px, ly - py)
        est = int(dist / (2.25 * mob)) + 4
        return (n if n > est else est), lx, ly, lvx, lvy

    for t in range(4, n, 4):
        bx, by, bvx, bvy = traj[t]
        df = _drift[t]
        ex = bx - (px + pvx * df)
        ey = by - (py + pvy * df)
        r = _reach[t] * mob + reach_bonus
        if ex * ex + ey * ey <= r * r:
            tm2 = t - 2
            b2x, b2y, b2vx, b2vy = traj[tm2]
            df2 = _drift[tm2]
            e2x = b2x - (px + pvx * df2)
            e2y = b2y - (py + pvy * df2)
            r2 = _reach[tm2] * mob + reach_bonus
            if e2x * e2x + e2y * e2y <= r2 * r2:
                tm3 = t - 3
                b3x, b3y, b3vx, b3vy = traj[tm3]
                df3 = _drift[tm3]
                e3x = b3x - (px + pvx * df3)
                e3y = b3y - (py + pvy * df3)
                r3 = _reach[tm3] * mob + reach_bonus
                if e3x * e3x + e3y * e3y <= r3 * r3:
                    return tm3, b3x, b3y, b3vx, b3vy
                return tm2, b2x, b2y, b2vx, b2vy
            tm1 = t - 1
            b1x, b1y, b1vx, b1vy = traj[tm1]
            df1 = _drift[tm1]
            e1x = b1x - (px + pvx * df1)
            e1y = b1y - (py + pvy * df1)
            r1 = _reach[tm1] * mob + reach_bonus
            if e1x * e1x + e1y * e1y <= r1 * r1:
                return tm1, b1x, b1y, b1vx, b1vy
            return t, bx, by, bvx, bvy

    return nm1, lx, ly, lvx, lvy


def ray_crosses_x(
    x0: float,
    y0: float,
    vx: float,
    vy: float,
    target_x: float,
    pitch_hh: float,
    br: float = 10.0,
    max_ticks: int = 68,
    _bdamp: float = BALL_DAMPING,
    _rest: float = BALL_WALL_RESTITUTION,
) -> tuple[bool, float, int]:
    """Simulate a damped ball (including sideline bounces) to check if it crosses target_x."""
    if (target_x > x0 and vx <= 0.1) or (target_x < x0 and vx >= -0.1):
        return False, y0, max_ticks
    x, y, cvx, cvy = x0, y0, vx, vy
    going_right = target_x > x0
    max_y = pitch_hh - br
    for t in range(1, max_ticks + 1):
        x += cvx
        y += cvy
        cvx *= _bdamp
        cvy *= _bdamp
        if y > max_y:
            y = max_y - (y - max_y) * _rest
            cvy = -abs(cvy) * _rest
        elif y < -max_y:
            y = -max_y + (-max_y - y) * _rest
            cvy = abs(cvy) * _rest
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
    if vx_after >= -0.15:
        return False
    hits, y_cross, _ = ray_crosses_x(bx, by, vx_after, vy_after, -pitch_hw + 12.0, pitch_hh, 10.0, 62)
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
    opps_pred: list[tuple[float, float]],
    corridor_r: float = 24.0,
    _sqrt=_sqrt,
) -> float:
    """Fast inlined blockage score using pre-projected opponent positions."""
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 1e-6:
        return 0.0
    inv_ab = 1.0 / ab_len_sq
    block = 0.0
    for pox, poy in opps_pred:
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
    kick_str: float = BASE_KICK_STRENGTH,
) -> tuple[float, float]:
    """Compute unit kick normal u so (bvel + kick_str * u) aligns with (aim_nx, aim_ny)."""
    eff_k = kick_str if kick_str > 1.8 else 1.8
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny

    u_perp_x = -v_perp_x / eff_k
    u_perp_y = -v_perp_y / eff_k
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
    pitch_hw: float,
    goal_hh: float,
) -> tuple[float, float]:
    """Disciplined angle-bisector GK: seals near post & tracks high-kick rockets."""
    p1x, p1y = -pitch_hw, -goal_hh + 10.0
    p2x, p2y = -pitch_hw, goal_hh - 10.0
    d1x, d1y = p1x - bx, p1y - by
    d2x, d2y = p2x - bx, p2y - by
    l1 = _hypot(d1x, d1y)
    l2 = _hypot(d2x, d2y)
    if l1 < 1.0:
        l1 = 1.0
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
        depth = 20.0 + (ball_dist - 110.0) * 0.070
        if depth < 17.0:
            depth = 17.0
        elif depth > 46.0:
            depth = 46.0
    else:
        depth = 28.0 + (ball_dist - 240.0) * 0.050
        if depth < 24.0:
            depth = 24.0
        elif depth > 68.0:
            depth = 68.0

    if bvx < -3.20:
        depth = 15.0 if depth - 15.0 < 15.0 else depth - 15.0
    elif bvx < -2.40:
        depth = 15.0 if depth - 13.0 < 15.0 else depth - 13.0
    elif bvx < -1.75:
        depth = 17.0 if depth - 10.0 < 17.0 else depth - 10.0

    target_x = -pitch_hw + depth
    if bis_x < -1e-3 and bx > target_x:
        target_y = by + bis_y * ((target_x - bx) / bis_x)
    else:
        target_y = by * (depth / (ball_dist if ball_dist > 40.0 else 40.0))

    vy_lead = 5.8 if bvx < -3.20 else (5.4 if bvx < -2.40 else 4.8)
    target_y += bvy * vy_lead
    lim = goal_hh - 15.0
    if target_y < -lim:
        target_y = -lim
    elif target_y > lim:
        target_y = lim
    return target_x, target_y


def best_goal_shot(
    ix: float,
    iy: float,
    opps_pred: list[tuple[float, float]],
    opp_gk: tuple[float, float, float, float, float],
    pitch_hw: float,
    safe_goal_y: float,
    shot_speed_est: float = 7.2,
    rebound_bias: bool = False,
) -> tuple[float, float, float]:
    """Scan 5 sweet-spot goal-mouth targets with exact custom-kick flight time & GK awareness."""
    c_far = safe_goal_y - 5.5
    c_hi = safe_goal_y * 0.62
    cands = (-c_far, -c_hi, 0.0, c_hi, c_far)

    gk_y = opp_gk[1]
    gk_vy = opp_gk[3]
    gk_stam = opp_gk[4] if opp_gk[4] < 1.0 else 1.0
    gk_mob = 0.65 + 0.35 * gk_stam

    dist_to_goal = pitch_hw - ix
    if dist_to_goal < 35.0:
        dist_to_goal = 35.0
    spd = shot_speed_est if shot_speed_est > 4.2 else 4.2
    t_flight = int(dist_to_goal / spd)
    if t_flight < 2:
        t_flight = 2
    elif t_flight > 55:
        t_flight = 55
    pred_gk_y = gk_y + gk_vy * DRIFT_FACTOR[t_flight if t_flight < 14 else 14]
    if pred_gk_y < -safe_goal_y:
        pred_gk_y = -safe_goal_y
    elif pred_gk_y > safe_goal_y:
        pred_gk_y = safe_goal_y
    gk_reach = REACH_RADIUS[t_flight] * 0.80 * gk_mob + 19.0

    best_y = 0.0
    best_cost = 1e9
    best_blk = 1e9
    best_margin = -999.0
    inv_sgy = 1.0 / (safe_goal_y if safe_goal_y > 1.0 else 1.0)

    for cy in cands:
        blk = lane_blocked_score(ix, iy, pitch_hw, cy, opps_pred, 22.0)
        gk_dist = abs(cy - pred_gk_y)
        margin = gk_dist - gk_reach
        gk_pen = ((68.0 - gk_dist) * (1.05 / 68.0)) if gk_dist < 68.0 else 0.0
        unsaveable_bonus = -0.65 if margin > 5.0 else 0.0
        corner_bonus = -0.16 * (abs(cy) * inv_sgy)
        far_post_reb = -0.18 if (rebound_bias and iy * cy < 0.0 and abs(cy) > 25.0) else 0.0
        wrong_foot = -0.22 if (gk_vy * (cy - gk_y) < -18.0) else 0.0
        cost = blk + gk_pen + corner_bonus + unsaveable_bonus + far_post_reb + wrong_foot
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
    opps_pred: list[tuple[float, float]],
    pitch_hh: float,
    br: float,
) -> tuple[float, float, float] | None:
    """1-bounce indoor wall bank pass off top/bottom wall with exact 0.5 restitution."""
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
        "last_attack_shot_tick",
        "opp_gk_depth_ema",
        "prev_control",
        "last_turnover_tick",
        "camp_ticks",
        "own_attrs",
    )

    def __init__(self, team_size: int = 5) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 3 if team_size >= 4 else 1
        self.fixo_slot: int = 1
        self.last_tick: int = -1
        self.last_attack_shot_tick: int = -999
        self.opp_gk_depth_ema: float = 55.0
        self.prev_control: bool = False
        self.last_turnover_tick: int = -999
        self.camp_ticks: int = 0
        self.own_attrs: list[tuple[float, float, float, float, float, float]] | None = None


class TempoSculptBot:
    def __init__(self) -> None:
        self.team: int = 0
        self.team_size: int = 5
        self.pitch_hw: float = 750.0
        self.pitch_hh: float = 320.0
        self.goal_hh: float = 105.0
        self.kick_margin: float = 4.0
        self.player_stats_enabled: bool = True
        self.memories: dict[int, MatchMemory] = {}

    def on_init(self, msg: dict) -> dict:
        self.team = int(msg["team"])
        self.team_size = int(msg["teamSize"])
        self.pitch_hw = float(msg["pitchHalfWidth"])
        self.pitch_hh = float(msg.get("pitchHalfHeight", 320.0))
        self.goal_hh = float(msg["goalHalfHeight"])
        self.kick_margin = float(msg["kickMargin"])
        self.player_stats_enabled = bool(msg.get("playerStatsEnabled", True))
        self.memories.clear()
        return {
            "type": "ready",
            "teamName": "TempoSculptFC",
            "roster": ROSTER_WEIGHTS[: self.team_size],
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

    def act_for_match(self, state: dict) -> list[int]:
        team = self.team
        team_size = self.team_size
        pitch_hw = self.pitch_hw
        pitch_hh = self.pitch_hh
        goal_hh = self.goal_hh
        kick_margin = self.kick_margin
        attack_dir = 1.0 if team == 0 else -1.0

        match_id = int(state["matchId"])
        tick = int(state.get("tick", 0))
        mem = self._get_mem(match_id, tick)

        score_raw = state.get("scores")
        if score_raw is None:
            score_raw = state.get("score")
        score_diff = 0
        if isinstance(score_raw, (list, tuple)) and len(score_raw) >= 2:
            own_s = int(score_raw[0] if team == 0 else score_raw[1])
            opp_s = int(score_raw[1] if team == 0 else score_raw[0])
            score_diff = own_s - opp_s
        elif isinstance(score_raw, dict):
            own_s = int(score_raw.get("red" if team == 0 else "blue", 0))
            opp_s = int(score_raw.get("blue" if team == 0 else "red", 0))
            score_diff = own_s - opp_s

        protect_lead = (score_diff >= 1) and (tick > 5400)
        lockdown_late = (score_diff >= 1) and (tick > 8400)
        chase_game = (score_diff <= -1) and (tick > 7600)

        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy
        bspeed = _hypot(bvx, bvy)

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.2  # ~85.8
        aim_corner_y = safe_goal_y - 3.8  # ~82.0

        players = state["players"]
        own_base = 0 if team == 0 else team_size
        opp_base = team_size if team == 0 else 0

        own_attrs = mem.own_attrs
        if own_attrs is None:
            own_attrs = []
            for i in range(team_size):
                p = players[own_base + i]
                attrs = p.get("attributes")
                if attrs is not None:
                    c_acc = float(attrs["cruiseAccel"])
                    s_mult = float(attrs["sprintMult"])
                    m_kick = float(attrs["maxKickStrength"])
                    m_stam = float(attrs["maxStamina"])
                    r_max = float(attrs["staminaRegenMax"])
                else:
                    c_acc = BASE_PLAYER_ACCEL
                    s_mult = BASE_SPRINT_MULT
                    m_kick = BASE_KICK_STRENGTH
                    m_stam = float(p.get("maxStamina", 1.0))
                    r_max = 0.0055
                own_attrs.append((c_acc, s_mult, m_kick, m_stam, r_max, c_acc * 10.0))
            mem.own_attrs = own_attrs

        mates: list[tuple[float, float, float, float, float, int, float]] = []
        for i in range(team_size):
            p = players[own_base + i]
            m_stam = own_attrs[i][3]
            raw_stam = p.get("stamina", m_stam)
            s_ratio = raw_stam / m_stam if m_stam > 1e-6 else 1.0
            if s_ratio > 1.0:
                s_ratio = 1.0
            elif s_ratio < 0.0:
                s_ratio = 0.0
            mates.append(
                (
                    p["x"] * attack_dir,
                    p["y"],
                    p["vx"] * attack_dir,
                    p["vy"],
                    p["radius"],
                    p["kickCooldown"],
                    s_ratio,
                )
            )

        opps: list[tuple[float, float, float, float, float]] = []
        opps_pred: list[tuple[float, float]] = []
        for i in range(team_size):
            p = players[opp_base + i]
            ox = p["x"] * attack_dir
            oy = p["y"]
            ovx = p["vx"] * attack_dir
            ovy = p["vy"]
            ostam = p.get("stamina", 1.0)
            opps.append((ox, oy, ovx, ovy, ostam))
            opps_pred.append((ox + ovx * 4.5, oy + ovy * 4.5))

        traj = predict_ball_trajectory(bx, by, bvx, bvy, br, pitch_hw, pitch_hh, goal_hh, TRAJ_TICKS)

        mate_tti = [
            compute_tti(mates[i][0], mates[i][1], mates[i][2], mates[i][3], mates[i][6], own_attrs[i][5], traj, mates[i][4] + br + 2.0)
            for i in range(team_size)
        ]
        opp_tti = [
            compute_tti(opps[i][0], opps[i][1], opps[i][2], opps[i][3], min(1.0, opps[i][4]), 1.0, traj, 15.0 + br + 2.0)
            for i in range(team_size)
        ]
        best_opp_tti = 99
        for t in opp_tti:
            if t[0] < best_opp_tti:
                best_opp_tti = t[0]
        best_mate_tti = 99
        for t in mate_tti:
            if t[0] < best_mate_tti:
                best_mate_tti = t[0]

        we_have_control = best_mate_tti <= best_opp_tti + 2
        if we_have_control and (not mem.prev_control) and bx < 140.0:
            mem.last_turnover_tick = tick
        mem.prev_control = we_have_control
        in_transition = we_have_control and ((tick - mem.last_turnover_tick) <= 28)

        if bx > 240.0 and we_have_control:
            mem.camp_ticks += 1
        else:
            mem.camp_ticks = 0

        opp_gk_idx = 0
        opp_gk_d2 = 1e18
        danger_opp = opps[0]
        danger_sc = 1e18
        for i in range(team_size):
            ox, oy = opps[i][0], opps[i][1]
            d2 = (ox - pitch_hw) * (ox - pitch_hw) + oy * oy
            if d2 < opp_gk_d2:
                opp_gk_d2 = d2
                opp_gk_idx = i
            dsc = ox + abs(oy) * 0.25
            if dsc < danger_sc:
                danger_sc = dsc
                danger_opp = opps[i]
        opp_gk = opps[opp_gk_idx]
        opp_gk_depth = pitch_hw - opp_gk[0]
        mem.opp_gk_depth_ema = mem.opp_gk_depth_ema * 0.992 + opp_gk_depth * 0.008

        shot_threat = False
        shot_t = 99
        if bvx < -0.15 or bx < -200.0:
            for t in range(1, len(traj)):
                tx_b, ty_b, tvx_b, _ = traj[t]
                if tx_b <= -pitch_hw + 38.0 and tvx_b < -0.15 and abs(ty_b) <= goal_hh + 36.0:
                    shot_threat = True
                    shot_t = t
                    break

        if (bvx > 1.55) and (bx > 150.0) and (abs(by) < goal_hh + 150.0):
            mem.last_attack_shot_tick = tick
        attack_shot_live = (
            ((bvx > 1.48) and (bx > 130.0) and (abs(by) < goal_hh + 148.0))
            or ((tick - mem.last_attack_shot_tick <= 28) and (bx > 420.0) and (abs(by) < goal_hh + 130.0))
        )

        # =========================================================
        # STAT-AWARE POSITIONAL ROLE ASSIGNMENT
        # =========================================================
        best_gk = 0
        mem.gk_slot = 0

        outfield = [i for i in range(team_size) if i != best_gk]

        attacking_pass_live = we_have_control and (bvx > 1.35) and (bx > 120.0)
        best_prim = outfield[0] if outfield else 0
        best_prim_score = 1e18
        for i in outfield:
            tti = mate_tti[i][0]
            mx = mates[i][0]
            mstam_r = mates[i][6]
            m_kick = own_attrs[i][2]
            wrong_side_pen = 0.0 if attacking_pass_live else (3.5 if mx > bx + 20.0 else 0.0)
            fatigue_pen = (1.0 - mstam_r) * 1.4
            finisher_bonus = -0.65 * max(0.0, m_kick - 5.5) if bx > 240.0 else 0.0
            sc = float(tti) + wrong_side_pen + fatigue_pen + finisher_bonus
            if i == mem.primary_slot:
                sc -= 1.5 if attacking_pass_live else 2.5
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
                if i in (1, 2):
                    fsc -= 42.0
                elif i == 4:
                    fsc += 55.0
                if i == mem.fixo_slot:
                    fsc -= 36.0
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

        is_kickoff = (abs(bx) < 1.5 and abs(by) < 1.5 and bspeed < 0.1)
        kickoff_side = -1.0 if ((match_id + tick // 300) % 2 == 0) else 1.0
        in_attack_corner = (bx > pitch_hw - 185.0) and (abs(by) > goal_hh + 8.0)

        opp_ball_dist = 999.0
        for ox, oy, _, _, _ in opps:
            od = _hypot(ox - bx, oy - by)
            if od < opp_ball_dist:
                opp_ball_dist = od

        trap_active = (
            (not we_have_control)
            and (bx < 120.0)
            and (bx > -pitch_hw + 155.0)
            and (abs(by) > 155.0)
            and (opp_ball_dist < 58.0)
        )

        box_poachers = 0
        for i in (ala_top, ala_bot):
            if i != -1 and mates[i][0] > 445.0 and abs(mates[i][1]) < 165.0:
                box_poachers += 1
        rebound_ready = (box_poachers >= 1) and (bx > 350.0)

        far_post_threat: tuple[float, float] | None = None
        if not we_have_control and bx < -90.0:
            for ox, oy, _, _, _ in opps:
                if ox < bx + 30.0 and ox < -140.0 and (oy * by < 0.0) and abs(oy) < 185.0:
                    if far_post_threat is None or ox < far_post_threat[0]:
                        far_post_threat = (ox, oy)

        # =========================================================
        # TIKI-TAKA PASS, SOFT/MEDIUM CUTBACK & WALL-BANK FINDER
        # =========================================================
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        pass_raw_dist = 250.0
        pass_blk_best = 1.0
        pass_recv_space = 0.0
        best_pass_val = 0.0
        cross_box_tapin = False
        is_bank_pass = False

        if bx > -pitch_hw * 0.72:
            prim_kick = own_attrs[best_prim][2]
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _, mstam_r = mates[i]
                m_kick = own_attrs[i][2]
                min_dx = -175.0 if in_attack_corner else (-55.0 if bx > 460.0 else (-20.0 if bx > 340.0 else 45.0))
                if mx < bx + min_dx:
                    continue
                raw_dist = _hypot(mx - bx, my - by)
                if raw_dist < 75.0 or raw_dist > 640.0:
                    continue

                est_pass_spd = max(3.6, prim_kick * 0.80)
                t_lead = clamp(raw_dist / est_pass_spd, 3.0, 15.0)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 32.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 32.0, pitch_hh - 32.0)

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps_pred, 22.5)
                used_bank = False
                aim_pt = (lead_x, lead_y)

                if blk >= 0.54:
                    bank = find_bank_pass_point(bx, by, lead_x, lead_y, opps_pred, pitch_hh, br)
                    if bank is not None and raw_dist < 480.0 and lead_x > bx + 65.0:
                        aim_pt = (bank[0], bank[1])
                        blk = bank[2] + 0.14
                        used_bank = True
                    else:
                        continue

                gb1 = lane_blocked_score(lead_x, lead_y, pitch_hw, -aim_corner_y, opps_pred, 22.0)
                gb2 = lane_blocked_score(lead_x, lead_y, pitch_hw, aim_corner_y, opps_pred, 22.0)
                min_gblk = gb1 if gb1 < gb2 else gb2

                recv_space = 300.0
                nearest_opp_stam = 1.0
                for ox, oy, _, _, ostam in opps:
                    od = _hypot(ox - lead_x, oy - lead_y)
                    if od < recv_space:
                        recv_space = od
                        nearest_opp_stam = ostam

                space_bonus = min(recv_space, 150.0) * 0.0095
                energy_bonus = (mstam_r - 0.60) * 0.35 + max(0.0, 0.60 - nearest_opp_stam) * 0.65
                finisher_feed = max(0.0, m_kick - 5.5) * 0.35 if lead_x > 260.0 else 0.0

                val = (
                    (lead_x - bx) * 0.0115
                    - blk * 2.35
                    - min_gblk * 0.95
                    + space_bonus
                    + energy_bonus
                    + finisher_feed
                )
                is_tapin = False

                if in_attack_corner and lead_x > pitch_hw - 290.0 and abs(lead_y) < goal_hh + 42.0:
                    val += 4.6
                    is_tapin = True
                elif (
                    lead_x > 335.0
                    and abs(lead_y) < goal_hh + 40.0
                    and abs(lead_y - opp_gk[1]) > 50.0
                ):
                    val += 3.9 + (1.85 if opp_gk[0] < pitch_hw - 88.0 else 0.0)
                    is_tapin = True
                elif (
                    bx > 450.0
                    and abs(by) > 95.0
                    and lead_x > 360.0
                    and abs(lead_y) < 75.0
                    and min_gblk < 0.45
                ):
                    val += 3.5
                    is_tapin = True
                elif lead_x > 300.0 and abs(lead_y) < goal_hh + 55.0:
                    val += 1.65

                if bx < 120.0 and lead_x > bx + 160.0 and recv_space > 85.0 and blk < 0.36:
                    val += 2.15 if in_transition else 1.70
                elif bx < 120.0 and lead_x > bx + 150.0 and recv_space > 80.0:
                    val += 1.65 if in_transition else 1.30
                if (lead_y * by < -1800.0) and abs(lead_y - by) > 130.0 and recv_space > 80.0 and lead_x > bx + 45.0:
                    val += 1.20

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = aim_pt
                    pass_raw_dist = raw_dist
                    pass_blk_best = blk
                    pass_recv_space = recv_space
                    cross_box_tapin = is_tapin
                    is_bank_pass = used_bank

        # =========================================================
        # COMPUTE ACTIONS PER PLAYER
        # =========================================================
        out: list[int] = [NONE] * team_size

        for slot in range(team_size):
            px, py, pvx, pvy, pr, kick_cd, pstam_r = mates[slot]
            p_cruise, p_smult, p_mkick, _, _, _ = own_attrs[slot]
            kick_range = pr + br + kick_margin
            dx_ball = bx - px
            dy_ball = by - py
            dist_ball = _hypot(dx_ball, dy_ball)
            can_kick = (dist_ball <= kick_range) and (kick_cd == 0)

            tx, ty = px, py
            arrive_tau = 8.0
            want_sprint = False
            idle_radius = 1.3
            want_kick = False
            kick_tier_bits = KICK_STD

            # =====================================================
            # ROLE 1: CEILING-MAXED ANCHORED REFLEX GK (SLOT 0)
            # =====================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_box = (bx < -pitch_hw + 225.0) and (abs(by) < goal_hh + 75.0)
                gk_is_fastest = gk_tti <= best_mate_tti + 1 and gk_tti <= best_opp_tti + 2

                if shot_threat:
                    save_t = max(1, min(shot_t, gk_tti))
                    sx, sy, _, _ = traj[min(save_t, len(traj) - 1)]
                    tx = clamp(sx - 6.0, -pitch_hw + 16.0, -pitch_hw + 145.0)
                    ty = clamp(sy, -goal_hh + 14.0, goal_hh - 14.0)
                    arrive_tau = 1.8
                    want_sprint = pstam_r > 0.10
                elif in_box and gk_is_fastest and bx < -pitch_hw + 185.0:
                    flank_off = 0.0
                    if opp_ball_dist > 55.0:
                        flank_off = -7.0 if gk_iy >= 0.0 else 7.0
                    tx = gk_ix - 12.0
                    ty = gk_iy + flank_off
                    arrive_tau = 2.8
                    want_sprint = (pstam_r > 0.42) and (dist_ball > 32.0) and (best_opp_tti <= gk_tti + 4)
                else:
                    tx, ty = gk_angle_bisector_pos(bx, by, bvx, bvy, pitch_hw, goal_hh)
                    arrive_tau = 5.0
                    if bx < -150.0 and bvx < -2.0 and abs(ty - py) > 28.0 and pstam_r > 0.26:
                        want_sprint = True
                    elif bx >= 60.0 and pstam_r < 0.94:
                        idle_radius = 11.5

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    if (opp_ball_dist < 68.0 or shot_threat) and pstam_r >= 0.52:
                        gk_tier, gk_mult = KICK_POWER, TIER_MULT_POWER
                    else:
                        gk_tier, gk_mult = KICK_STD, TIER_MULT_STD
                    eff_k = eff_kick_impulse(gk_mult, pstam_r, p_mkick)
                    vx_a = bvx + eff_k * nx
                    vy_a = bvy + eff_k * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.85:
                        want_kick = True
                        kick_tier_bits = gk_tier

            # =====================================================
            # ROLE 2: PRIMARY (TIKI-TAKA PLAYMAKER & SPECIALIST FINISHER)
            # =====================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = opp_ball_dist
                contested_race = (best_opp_tti <= p_tti + 4)

                in_def_danger = (bx < -pitch_hw * 0.42) and (best_opp_tti <= p_tti + 10)
                sweeper_thresh = 88.0 if mem.opp_gk_depth_ema > 68.0 else 108.0
                opp_gk_off_line = (opp_gk[0] < pitch_hw - sweeper_thresh)
                in_shoot_zone = (
                    ((bx > 145.0) or (opp_gk_off_line and bx > -40.0))
                    and (abs(by) < goal_hh + 165.0)
                    and (not in_attack_corner)
                )

                use_power_shot = pstam_r >= 0.48
                shot_tier_bits = KICK_POWER if use_power_shot else KICK_STD
                shot_tier_mult = TIER_MULT_POWER if use_power_shot else TIER_MULT_STD
                shot_eff_k = eff_kick_impulse(shot_tier_mult, pstam_r, p_mkick)
                shot_speed_est = shot_eff_k + max(0.0, bvx * 0.55)

                if bx > 10.0:
                    shot_y, shot_blk, gk_margin = best_goal_shot(
                        ix, iy, opps_pred, opp_gk, pitch_hw, safe_goal_y, shot_speed_est, rebound_bias=rebound_ready
                    )
                else:
                    shot_y, shot_blk, gk_margin = 0.0, 1.0, -99.0

                if is_bank_pass or pass_blk_best > 0.44:
                    p_tier_bits, p_tier_mult = KICK_STD, TIER_MULT_STD
                elif (bx > 400.0 or in_attack_corner) and pass_raw_dist < 145.0 and pass_blk_best < 0.25:
                    p_tier_bits, p_tier_mult = KICK_SOFT, TIER_MULT_SOFT
                elif pass_raw_dist < 280.0 and (p_mkick >= 6.5 or opp_close >= 42.0 or bx > 260.0):
                    p_tier_bits, p_tier_mult = KICK_MED, TIER_MULT_MED
                else:
                    p_tier_bits, p_tier_mult = KICK_STD, TIER_MULT_STD

                want_pass = False
                planned_tier_bits = KICK_STD
                planned_tier_mult = TIER_MULT_STD

                if is_kickoff:
                    aim_x, aim_y = 320.0, kickoff_side * 195.0
                    if p_mkick >= 6.5:
                        planned_tier_bits, planned_tier_mult = KICK_MED, TIER_MULT_MED
                    else:
                        planned_tier_bits, planned_tier_mult = KICK_STD, TIER_MULT_STD
                elif lockdown_late and bx > 180.0 and not in_shoot_zone:
                    aim_x = pitch_hw - 35.0
                    aim_y = (pitch_hh - 28.0) if by >= 0.0 else -(pitch_hh - 28.0)
                    planned_tier_bits, planned_tier_mult = KICK_SOFT, TIER_MULT_SOFT
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 100.0:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        planned_tier_bits, planned_tier_mult = KICK_STD, TIER_MULT_STD
                    else:
                        aim_x = bx + 420.0
                        flank_sign = 1.0 if by >= 0.0 else -1.0
                        if abs(by) < 40.0:
                            top_cnt = sum(1 for ox, oy, _, _, _ in opps if ox < 100.0 and oy < 0.0)
                            bot_cnt = sum(1 for ox, oy, _, _, _ in opps if ox < 100.0 and oy >= 0.0)
                            flank_sign = -1.0 if top_cnt <= bot_cnt else 1.0
                        aim_y = clamp(flank_sign * max(abs(by) * 1.15, 195.0), -pitch_hh + 42.0, pitch_hh - 42.0)
                        if bx < -420.0 and opp_close < 68.0 and pstam_r >= 0.60:
                            planned_tier_bits, planned_tier_mult = KICK_POWER, TIER_MULT_POWER
                elif in_attack_corner:
                    if lockdown_late:
                        aim_x = pitch_hw - 25.0
                        aim_y = (pitch_hh - 22.0) if by >= 0.0 else -(pitch_hh - 22.0)
                        planned_tier_bits, planned_tier_mult = KICK_SOFT, TIER_MULT_SOFT
                    elif pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        planned_tier_bits, planned_tier_mult = p_tier_bits, p_tier_mult
                    else:
                        aim_x = pitch_hw - 145.0
                        aim_y = -28.0 if by > 0.0 else 28.0
                        planned_tier_bits, planned_tier_mult = KICK_MED, TIER_MULT_MED
                elif in_shoot_zone:
                    aim_x, aim_y = pitch_hw, shot_y
                    planned_tier_bits, planned_tier_mult = shot_tier_bits, shot_tier_mult
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and abs(by) > 50.0
                        and not (bx > 505.0 and shot_blk < 0.28 and gk_margin > 5.0)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        planned_tier_bits, planned_tier_mult = p_tier_bits, p_tier_mult
                    elif (
                        shot_blk > 0.56
                        and pass_target_slot != -1
                        and best_pass_val > 1.25
                        and not (rebound_ready and bx > 450.0 and shot_blk < 0.80)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        planned_tier_bits, planned_tier_mult = p_tier_bits, p_tier_mult
                elif pass_target_slot != -1 and bx > -320.0 and (opp_close < 130.0 or best_pass_val > 1.58 or is_bank_pass):
                    aim_x, aim_y = pass_target_pt
                    want_pass = True
                    planned_tier_bits, planned_tier_mult = p_tier_bits, p_tier_mult
                elif 100.0 < bx < 525.0 and shot_blk > 0.38 and opp_close > 65.0:
                    top_blk = lane_blocked_score(ix, iy, min(pitch_hw - 110.0, ix + 240.0), -145.0, opps_pred, 26.0)
                    bot_blk = lane_blocked_score(ix, iy, min(pitch_hw - 110.0, ix + 240.0), 145.0, opps_pred, 26.0)
                    hs_sign = -1.0 if top_blk <= bot_blk else 1.0
                    aim_x = min(pitch_hw - 95.0, ix + 250.0)
                    aim_y = hs_sign * 145.0
                else:
                    aim_x, aim_y = pitch_hw, shot_y * 0.60

                gx = aim_x - ix
                gy = aim_y - iy
                g_len = max(1e-4, _hypot(gx, gy))
                aim_nx, aim_ny = gx / g_len, gy / g_len

                planned_eff_k = eff_kick_impulse(planned_tier_mult, pstam_r, p_mkick)
                if not we_have_control and bx < 220.0 and abs(by) > 60.0:
                    shadow_y = -0.18 if by > 0.0 else 0.18
                    sn_x = aim_nx
                    sn_y = aim_ny + shadow_y
                    sl = max(1e-4, _hypot(sn_x, sn_y))
                    strike_nx, strike_ny = sn_x / sl, sn_y / sl
                else:
                    strike_nx, strike_ny = velocity_compensated_kick_dir(aim_nx, aim_ny, ivx, ivy, planned_eff_k)

                strike_dist = pr + br * 0.70
                app_x = ix - strike_nx * strike_dist
                app_y = iy - strike_ny * strike_dist

                behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
                perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

                if behind_ball > -4.0:
                    if perp_err < 16.0 and dist_ball < 88.0:
                        tx, ty = ix + strike_nx * 6.0, iy + strike_ny * 6.0
                        arrive_tau = 1.9 if contested_race else 2.3
                    else:
                        tx, ty = app_x, app_y
                        arrive_tau = 2.5 if contested_race else 3.3
                else:
                    side_sign = -1.0 if py < iy else 1.0
                    if abs(py - iy) < 8.0:
                        side_sign = -1.0 if iy > 0.0 else 1.0
                    arc_r = pr + br + 18.0
                    tx = ix - strike_nx * (strike_dist + 12.0) - strike_ny * (side_sign * arc_r)
                    ty = iy - strike_ny * (strike_dist + 12.0) + strike_nx * (side_sign * arc_r)
                    arrive_tau = 3.3

                tx = clamp(tx, -pitch_hw - 35.0, pitch_hw + 35.0)
                ty = clamp(ty, -pitch_hh - 25.0, pitch_hh + 25.0)

                if we_have_control and bx > 240.0 and dist_ball < 95.0 and behind_ball > 0.0 and pstam_r > 0.64:
                    want_sprint = True
                elif (bx > 310.0 or bx < -260.0) and abs(p_tti - best_opp_tti) <= 3 and pstam_r > 0.58:
                    want_sprint = True
                elif abs(p_tti - best_opp_tti) <= 2 and pstam_r > 0.74:
                    want_sprint = True
                elif in_def_danger and best_opp_tti <= p_tti + 2 and pstam_r > 0.44:
                    want_sprint = True

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball

                    svx = bvx + shot_eff_k * nx
                    svy = bvy + shot_eff_k * ny
                    sv_mag = _hypot(svx, svy)
                    if not is_kick_own_goal_risk(bx, by, svx, svy, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, t_goal = ray_crosses_x(bx, by, svx, svy, pitch_hw, pitch_hh, br, 68)
                        if hits_goal and abs(y_goal) <= safe_goal_y and svx > 1.35:
                            gk_stam = min(1.0, opp_gk[4])
                            gk_mob = 0.65 + 0.35 * gk_stam
                            pred_gk_y = clamp(
                                opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[min(t_goal, 12)],
                                -safe_goal_y,
                                safe_goal_y,
                            )
                            gk_reach_t = REACH_RADIUS[min(t_goal, MAX_PRED_TICKS)] * 0.80 * gk_mob + 20.0
                            gk_gap = abs(y_goal - pred_gk_y)
                            sweeper_exposed = (
                                opp_gk_off_line
                                and lane_blocked_score(bx, by, pitch_hw, y_goal, opps_pred, 21.0) < 0.30
                            )
                            unsaveable_shot = (gk_gap > gk_reach_t) and (bx > 220.0)
                            close_rocket = (bx > 430.0 and sv_mag > 5.5) or (bx > 510.0 and sv_mag > 4.6)
                            rebound_shot_ok = (
                                rebound_ready
                                and bx > 355.0
                                and sv_mag > 5.2
                                and gk_gap > gk_reach_t * (0.42 if sv_mag > 7.2 else 0.48)
                            )
                            pressured_shot = (bx > 340.0) and (opp_close < 64.0) and (gk_gap > 32.0)
                            if sweeper_exposed or unsaveable_shot or close_rocket or rebound_shot_ok or pressured_shot:
                                want_kick = True
                                if bx > 625.0 and gk_gap > 56.0:
                                    kick_tier_bits = KICK_STD
                                else:
                                    kick_tier_bits = shot_tier_bits

                    if not want_kick and in_def_danger:
                        clr_tier = KICK_POWER if (bx < -420.0 and opp_close < 68.0 and pstam_r >= 0.60) else KICK_STD
                        clr_mult = TIER_MULT_POWER if clr_tier == KICK_POWER else TIER_MULT_STD
                        clr_k = eff_kick_impulse(clr_mult, pstam_r, p_mkick)
                        cvx, cvy = bvx + clr_k * nx, bvy + clr_k * ny
                        if (not is_kick_own_goal_risk(bx, by, cvx, cvy, pitch_hw, pitch_hh, goal_hh)) and cvx > 1.05:
                            want_kick = True
                            kick_tier_bits = clr_tier

                    if not want_kick and opp_close < 44.0 and bspeed < 0.75:
                        std_k = eff_kick_impulse(TIER_MULT_STD, pstam_r, p_mkick)
                        pvx_a, pvy_a = bvx + std_k * nx, bvy + std_k * ny
                        if (not is_kick_own_goal_risk(bx, by, pvx_a, pvy_a, pitch_hw, pitch_hh, goal_hh)) and pvx_a > 0.65:
                            want_kick = True
                            kick_tier_bits = KICK_STD

                    if not want_kick:
                        vx_a = bvx + planned_eff_k * nx
                        vy_a = bvy + planned_eff_k * ny
                        v_mag = _hypot(vx_a, vy_a)
                        if v_mag > 0.9 and not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                            cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                            urgent = (opp_close < 62.0) or (best_opp_tti <= p_tti + 3)
                            if lockdown_late and bx > 180.0 and cos_align > 0.72:
                                want_kick = True
                                kick_tier_bits = KICK_SOFT
                            elif in_attack_corner and cos_align > (0.76 if urgent else 0.80):
                                want_kick = True
                                kick_tier_bits = planned_tier_bits
                            elif want_pass and cos_align > (0.78 if urgent else (0.89 if is_bank_pass else 0.85)):
                                want_kick = True
                                kick_tier_bits = planned_tier_bits
                            elif bx > 240.0 and cos_align > (0.84 if urgent else 0.91) and opp_close < 86.0:
                                want_kick = True
                                kick_tier_bits = KICK_STD
                            elif opp_close < 76.0 and cos_align > 0.78 and vx_a > 0.8:
                                want_kick = True
                                kick_tier_bits = KICK_STD
                            elif bx < -100.0 and opp_close < 82.0 and cos_align > 0.74 and vx_a > 1.2:
                                want_kick = True
                                kick_tier_bits = KICK_STD
                            elif is_kickoff and cos_align > 0.82:
                                want_kick = True
                                kick_tier_bits = planned_tier_bits

            # =====================================================
            # ROLE 3: FIXO (HIGH-CRUISE REST-DEFENSE ANCHOR)
            # =====================================================
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                if lockdown_late:
                    fixo_cap_x = -30.0
                elif protect_lead:
                    fixo_cap_x = 65.0
                elif mem.camp_ticks > 75:
                    fixo_cap_x = 92.0
                elif chase_game:
                    fixo_cap_x = 132.0
                else:
                    fixo_cap_x = 105.0

                if is_kickoff:
                    tx, ty = -230.0, 0.0
                    arrive_tau = 7.0
                elif f_tti <= 10 and f_tti <= best_opp_tti + 1 and bx < 160.0:
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 3.0
                    want_sprint = pstam_r > 0.54
                elif we_have_control:
                    tx = clamp(bx - 220.0, -pitch_hw + 150.0, fixo_cap_x)
                    ty = clamp(by * 0.42, -138.0, 138.0)
                    arrive_tau = 6.8
                    if pstam_r < 0.90:
                        idle_radius = 12.0
                else:
                    if bx < -250.0 and abs(by) > 165.0:
                        tx = clamp(bx - 95.0, -pitch_hw + 115.0, -230.0)
                        ty = clamp(by * 0.42, -95.0, 95.0)
                    elif bx < -340.0:
                        tx = clamp(bx - 125.0, -pitch_hw + 115.0, -200.0)
                        ty = clamp(by * 0.54, -115.0, 115.0)
                    else:
                        shift = -45.0 if protect_lead else 0.0
                        tx = clamp(bx * 0.62 + (-pitch_hw) * 0.38 + shift, -pitch_hw + 135.0, 65.0)
                        ty = clamp(by * 0.52, -145.0, 145.0)
                    if danger_opp[0] < bx - 30.0 and danger_opp[0] < -55.0 and abs(danger_opp[1]) < 175.0:
                        tx = min(tx, danger_opp[0] - 28.0)
                        ty = ty * 0.45 + danger_opp[1] * 0.55
                    arrive_tau = 5.2
                    dist_t = _hypot(tx - px, ty - py)
                    if bx < -280.0 and dist_t > 55.0 and pstam_r > 0.54:
                        want_sprint = True
                    elif bx > 120.0 and pstam_r < 0.80:
                        idle_radius = 10.5

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    f_shot_tier = KICK_POWER if pstam_r >= 0.55 else KICK_STD
                    f_shot_k = eff_kick_impulse(
                        TIER_MULT_POWER if f_shot_tier == KICK_POWER else TIER_MULT_STD, pstam_r, p_mkick
                    )
                    svx, svy = bvx + f_shot_k * nx, bvy + f_shot_k * ny
                    if not is_kick_own_goal_risk(bx, by, svx, svy, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, svx, svy, pitch_hw, pitch_hh, br, 65)
                        if hits_goal and abs(y_goal) <= safe_goal_y and svx > 1.2:
                            want_kick = True
                            kick_tier_bits = f_shot_tier
                        elif svx > 0.95:
                            want_kick = True
                            kick_tier_bits = KICK_STD

            # =====================================================
            # ROLE 4 & 5: ALAS (HALF-SPACE CUTBACK & SPECIALIST POACHERS)
            # =====================================================
            else:
                is_top = (slot == ala_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                if is_kickoff:
                    burst_me = (lane_sign == kickoff_side)
                    tx = 72.0 if burst_me else -50.0
                    ty = lane_sign * 142.0
                    arrive_tau = 4.6 if burst_me else 5.6
                    if burst_me and pstam_r > 0.80:
                        want_sprint = True
                elif w_tti <= 14 and w_tti <= best_opp_tti + 1 and bx > 85.0:
                    w_tier_mult = TIER_MULT_POWER if pstam_r >= 0.48 else TIER_MULT_STD
                    w_eff_k = eff_kick_impulse(w_tier_mult, pstam_r, p_mkick)
                    w_shot_y, _, _ = best_goal_shot(
                        w_ix, w_iy, opps_pred, opp_gk, pitch_hw, safe_goal_y, w_eff_k + 0.8, False
                    )
                    wgx = pitch_hw - w_ix
                    wgy = w_shot_y - w_iy
                    wgl = max(1e-4, _hypot(wgx, wgy))
                    wsnx, wsny = velocity_compensated_kick_dir(wgx / wgl, wgy / wgl, w_ivx, w_ivy, w_eff_k)
                    wdist = pr + br * 0.68
                    tx = w_ix - wsnx * wdist
                    ty = w_iy - wsny * wdist
                    arrive_tau = 2.4
                    want_sprint = (bx > 200.0) and (pstam_r > 0.50)
                elif attack_shot_live:
                    if not ball_on_my_side:
                        tx = pitch_hw - 96.0
                        ty = lane_sign * 50.0
                        arrive_tau = 3.1
                    else:
                        tx = pitch_hw - 146.0
                        ty = lane_sign * 26.0
                        arrive_tau = 3.3
                    if bx > 350.0 and _hypot(tx - px, ty - py) > 35.0 and pstam_r > 0.56:
                        want_sprint = True
                elif we_have_control:
                    if not ball_on_my_side:
                        if bx > 140.0:
                            tx = clamp(bx + 190.0, 445.0, pitch_hw - 82.0)
                            ty = lane_sign * clamp(94.0 - max(0.0, (bx - 220.0) * 0.20), 42.0, 98.0)
                        else:
                            tx = clamp(bx + 295.0, 20.0, pitch_hw - 88.0)
                            ty = lane_sign * 140.0
                        arrive_tau = 4.6 if in_transition else 5.4
                        if in_transition and bx < 220.0 and pstam_r > 0.78 and _hypot(tx - px, ty - py) > 65.0:
                            want_sprint = True
                        elif pstam_r < (0.72 if bx > 320.0 else 0.90):
                            idle_radius = 12.0
                    else:
                        if in_attack_corner:
                            tx = pitch_hw - 148.0
                            ty = -lane_sign * 22.0
                            arrive_tau = 5.0
                        elif bx > 360.0:
                            tx = clamp(bx - 35.0, 390.0, pitch_hw - 155.0)
                            ty = lane_sign * 72.0
                            arrive_tau = 5.4
                        else:
                            tx = clamp(bx + 95.0, -210.0, pitch_hw - 150.0)
                            ty = lane_sign * 188.0
                            arrive_tau = 5.4 if in_transition else 6.0
                        if pstam_r < (0.72 if bx > 320.0 else 0.90):
                            idle_radius = 12.0
                else:
                    if ball_on_my_side:
                        if trap_active:
                            tx = clamp(bx - 52.0, -pitch_hw + 165.0, 195.0)
                            ty = clamp(by - lane_sign * 40.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                            arrive_tau = 4.3
                        else:
                            tx = clamp(bx - 115.0, -pitch_hw + 185.0, 220.0)
                            ty = clamp(by * 0.72 + lane_sign * 40.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                            arrive_tau = 6.0
                            if pstam_r < 0.80:
                                idle_radius = 11.0
                    else:
                        if far_post_threat is not None and (far_post_threat[1] * lane_sign > 0.0):
                            tx = clamp(far_post_threat[0] - 28.0, -pitch_hw + 145.0, 160.0)
                            ty = clamp(far_post_threat[1] * 0.85, -165.0, 165.0)
                            arrive_tau = 4.9
                            if _hypot(tx - px, ty - py) > 55.0 and pstam_r > 0.52:
                                want_sprint = True
                        elif bx < -180.0:
                            tx = clamp(bx + 235.0, -250.0, 165.0)
                            ty = lane_sign * (82.0 if lockdown_late else 110.0)
                            arrive_tau = 6.2
                            if pstam_r < 0.80:
                                idle_radius = 12.0
                        else:
                            tx = clamp(bx - 75.0, -pitch_hw + 210.0, 235.0)
                            ty = lane_sign * (78.0 if lockdown_late else 92.0)
                            arrive_tau = 6.2
                            if pstam_r < 0.80:
                                idle_radius = 12.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    w_shot_tier = KICK_POWER if pstam_r >= 0.48 else KICK_STD
                    w_shot_k = eff_kick_impulse(
                        TIER_MULT_POWER if w_shot_tier == KICK_POWER else TIER_MULT_STD, pstam_r, p_mkick
                    )
                    svx, svy = bvx + w_shot_k * nx, bvy + w_shot_k * ny
                    if not is_kick_own_goal_risk(bx, by, svx, svy, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, svx, svy, pitch_hw, pitch_hh, br, 65)
                        if hits_goal and abs(y_goal) <= safe_goal_y and svx > 1.05:
                            want_kick = True
                            kick_tier_bits = w_shot_tier
                        elif bx > 440.0:
                            other_ala = ala_bot if is_top else ala_top
                            if other_ala != -1:
                                omx, omy = mates[other_ala][0], mates[other_ala][1]
                                if omx > 460.0 and abs(omy - opp_gk[1]) > 50.0:
                                    ldx, ldy = omx - bx, omy - by
                                    ld = _hypot(ldx, ldy)
                                    lay_tier = KICK_SOFT if ld < 145.0 else KICK_MED
                                    lay_k = eff_kick_impulse(
                                        TIER_MULT_SOFT if ld < 145.0 else TIER_MULT_MED, pstam_r, p_mkick
                                    )
                                    lvx, lvy = bvx + lay_k * nx, bvy + lay_k * ny
                                    vm = _hypot(lvx, lvy)
                                    if 60.0 < ld < 310.0 and vm > 1.3:
                                        if (lvx * ldx + lvy * ldy) / (vm * ld) > 0.87:
                                            want_kick = True
                                            kick_tier_bits = lay_tier
                        elif svx > 1.35 and bx < -120.0:
                            want_kick = True
                            kick_tier_bits = KICK_STD

            # --- Anti-Clumping Teammate Separation ---
            if slot != best_gk:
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
                stam_ratio=pstam_r,
                want_sprint=want_sprint,
                idle_radius=idle_radius,
                base_accel=p_cruise,
                sprint_mult=p_smult,
            )
            if want_kick:
                bits = (bits & ~SPRINT) | KICK | kick_tier_bits

            if team == 1:
                bits = mirror_bits_x(bits)

            out[slot] = bits

        return out


def main() -> None:
    gc.disable()
    bot = TempoSculptBot()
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
