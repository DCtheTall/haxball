#!/usr/bin/env python3
"""
BilliardsPrime (team_07, tournament_v4 — Zero-Sum Player Stats & 60 FPS Edition).

Tactical Identity: Bank-Shot Artillery & Backboard Cutback Specialists.
  1. Custom 5-Player Zero-Sum Roster (`--player-stats`):
     - Slot 0 (Portero): Reflex Rocket-Stopper (max compound 0.195 sprint accel to save 9.36 rockets).
     - Slot 1 (Fixo): Rest-Defense Interceptor (0.125 cruise + 0.184 sprint counter-snuffer).
     - Slot 2 (Pivot/Mid): High-Cruise Carom Playmaker (0.125 cruise + 6.76 kick bank-passer).
     - Slots 3 & 4 (Twin Artillery Alas): 7.20-kick Bank-Shot Cannons (9.36 POWER rockets &
       blistering 0.5-restitution dasherboard caroms, plus cheap 5.04 MED / 2.88 SOFT passes).
  2. Attribute-Aware Kinematics & 4-Tier Kick Matrix:
     - Every TTI, PD steer, kick compensation, shot scan, and fatigue ratio uses each own
       player's exact `attributes` (`cruiseAccel`, `sprintMult`, `maxKickStrength`, `maxStamina`).
     - Distance-calibrated kick tiers scaled by player's `maxKickStrength` so 7.2 shooters use
       SOFT (2.88, 0.04 stam) and MEDIUM (5.04, 0.08 stam) for crisp low-cost combination play.
  3. Championship Game Management & Blind Scouting:
     - Forward-territory kickoff blitzes + Anti-Kickoff Wall.
     - True `scores`-aware LOCKDOWN_LATE Mourinho SOFT corner-pinning.
     - Asymmetric rest-defense counter-screen against deep blocks + 64-tick wall-bounce GK.
     - Real-time blind scouting of opponent observed kick speeds & sprint speeds.

Pure Python 3 stdlib only. Symmetric for Red (team=0) and Blue (team=1).
"""

from __future__ import annotations

import gc
import json
import math
import sys

# 1-byte PlayerInput bitmask constants
NONE = 0
UP = 1 << 0
DOWN = 1 << 1
LEFT = 1 << 2
RIGHT = 1 << 3
KICK = 1 << 4
SPRINT = 1 << 5

# 2-bit kick power tiers (OR with KICK)
TIER_STD = 0 << 6     # 0   -> 1.00x impulse, 0.12 stamina
TIER_SOFT = 1 << 6    # 64  -> 0.40x impulse, 0.04 stamina
TIER_MED = 2 << 6     # 128 -> 0.70x impulse, 0.08 stamina
TIER_POW = 3 << 6     # 192 -> 1.30x impulse, 0.22 stamina

# Base physics constants (`huge` stadium: 1500x640, 210 goal mouth)
BASE_ACCEL = 0.100
PLAYER_DAMPING = 0.96
BALL_DAMPING = 0.99
BALL_WALL_RESTITUTION = 0.5
BASE_KICK_STRENGTH = 5.0
GOALPOST_RADIUS = 8.0
BASE_MAX_SPEED = BASE_ACCEL / (1.0 - PLAYER_DAMPING)  # 2.5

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

# Zero-sum 5-player roster weights (each sums to exactly 0.0)
ROSTER_WEIGHTS = [
    # Slot 0: Portero — Reflex Rocket-Stopper (cruise=0.125, sprint=1.56x -> 0.195 cap, kick=4.76)
    {"cruise": 1.00, "sprint": 0.84, "kick": -0.24, "stamina": -1.00, "regen": -0.60},
    # Slot 1: Fixo — Rest-Defense Counter Snuffer (cruise=0.125, sprint=1.475x -> 0.184, kick=4.50)
    {"cruise": 1.00, "sprint": 0.50, "kick": -0.50, "stamina": -1.00, "regen": 0.00},
    # Slot 2: Pivot/Mid — Turbo Artillery Playmaker (cruise=0.125, sprint=1.35x -> 0.169, kick=7.20)
    {"cruise": 1.00, "sprint": 0.00, "kick": 1.00, "stamina": -1.00, "regen": -1.00},
    # Slot 3: Top Artillery Ala — Bank-Shot Cannon (cruise=0.125, sprint=1.20x -> 0.150, kick=7.20)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": -1.00, "regen": 0.00},
    # Slot 4: Bot Artillery Ala — Bank-Shot Cannon (cruise=0.125, sprint=1.20x -> 0.150, kick=7.20)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": -1.00, "regen": 0.00},
]

# Precomputed player kinematics tables for t = 0..64 ticks (at nominal 0.100 accel)
MAX_PRED_TICKS = 64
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


def eff_kick_impulse(max_kick: float, tier_mult: float, stam_ratio: float) -> float:
    """Exact post-fatigue kick impulse for a player's custom max_kick_strength."""
    return max_kick * tier_mult * (0.70 + 0.30 * stam_ratio)


def steer_to_point(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    stam_ratio: float = 1.0,
    use_sprint: bool = False,
    idle_radius: float = 1.3,
    arrive_tau: float = 8.0,
    cruise_accel: float = BASE_ACCEL,
    sprint_mult: float = 1.35,
    _damp: float = PLAYER_DAMPING,
    _sqrt=_sqrt,
) -> int:
    """O(1) closed-form attribute- & stamina-aware exact 8-way PD steering."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    v2 = pvx * pvx + pvy * pvy
    if d2 <= idle_radius * idle_radius and v2 < (0.04 if idle_radius <= 2.0 else 0.16):
        return NONE

    can_sprint = use_sprint and (stam_ratio > 0.08)
    accel = cruise_accel * (0.65 + 0.35 * stam_ratio) * (sprint_mult if can_sprint else 1.0)
    max_speed = accel * 24.8  # (accel / 0.04) * 0.992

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

    # Minimizing ||(pv + a*accel)*0.96 - vd||^2 is exact nearest-neighbor to r = vd/0.96 - pv
    rx = vdx * 1.0416666666666667 - pvx
    ry = vdy * 1.0416666666666667 - pvy
    r2 = rx * rx + ry * ry
    if r2 <= 0.25 * accel * accel:
        return NONE

    arx = rx if rx >= 0.0 else -rx
    ary = ry if ry >= 0.0 else -ry
    # Octant boundaries: tan(22.5 deg) = 0.41421356237309503, tan(67.5 deg) = 2.414213562373095
    if arx > ary * 2.414213562373095:
        bits = RIGHT if rx > 0.0 else LEFT
    elif ary > arx * 2.414213562373095:
        bits = DOWN if ry > 0.0 else UP
    else:
        bits = (RIGHT if rx > 0.0 else LEFT) | (DOWN if ry > 0.0 else UP)

    if can_sprint:
        bits |= SPRINT
    return bits


def predict_ball_trajectory(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    br: float,
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
    traj_x: list[float],
    traj_y: list[float],
    traj_vx: list[float],
    traj_vy: list[float],
    ticks: int = TRAJ_TICKS,
    _bdamp: float = BALL_DAMPING,
    _rest: float = BALL_WALL_RESTITUTION,
) -> tuple[bool, int]:
    """Simulate ball forward in-place into preallocated arrays; also detect incoming shot threat."""
    x, y, vx, vy = bx, by, bvx, bvy
    traj_x[0] = x
    traj_y[0] = y
    traj_vx[0] = vx
    traj_vy[0] = vy
    max_x = pitch_hw - br
    max_y = pitch_hh - br
    goal_open_y = goal_hh - br * 0.5
    shot_x_thr = -pitch_hw + 38.0
    shot_y_thr = goal_hh + 38.0
    shot_threat = False
    shot_t = 99

    for t in range(1, ticks + 1):
        x += vx
        y += vy
        vx *= _bdamp
        vy *= _bdamp

        if y > max_y:
            y = max_y - (y - max_y) * _rest
            vy = (-vy if vy > 0.0 else vy) * _rest
        elif y < -max_y:
            y = -max_y + (-max_y - y) * _rest
            vy = (-vy if vy < 0.0 else vy) * _rest

        if x > max_x:
            if y > goal_open_y or y < -goal_open_y:
                x = max_x - (x - max_x) * _rest
                vx = (-vx if vx > 0.0 else vx) * _rest
        elif x < -max_x:
            if y > goal_open_y or y < -goal_open_y:
                x = -max_x + (-max_x - x) * _rest
                vx = (-vx if vx < 0.0 else vx) * _rest

        traj_x[t] = x
        traj_y[t] = y
        traj_vx[t] = vx
        traj_vy[t] = vy

        if (not shot_threat) and x <= shot_x_thr and vx < -0.15 and -shot_y_thr <= y <= shot_y_thr:
            shot_threat = True
            shot_t = t

    return shot_threat, shot_t


def compute_tti_fast(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    traj_x: list[float],
    traj_y: list[float],
    traj_vx: list[float],
    traj_vy: list[float],
    reach_bonus: float = 24.0,
    speed_scale: float = 1.0,
    max_t: int = TRAJ_TICKS,
    _drift=DRIFT_FACTOR,
    _reach=REACH_RADIUS,
    _hypot=_hypot,
) -> tuple[int, float, float, float, float]:
    """Earliest tick t where player can reach traj[t] (step-8 coarse + binary search)."""
    dx0 = traj_x[0] - px
    dy0 = traj_y[0] - py
    if dx0 * dx0 + dy0 * dy0 <= reach_bonus * reach_bonus:
        return 0, traj_x[0], traj_y[0], traj_vx[0], traj_vy[0]

    t = 8
    while t <= max_t:
        df = _drift[t]
        ex = traj_x[t] - (px + pvx * df)
        ey = traj_y[t] - (py + pvy * df)
        r = _reach[t] * speed_scale + reach_bonus
        if ex * ex + ey * ey <= r * r:
            lo = t - 7
            hi = t
            while lo < hi:
                mid = (lo + hi) >> 1
                mdf = _drift[mid]
                mex = traj_x[mid] - (px + pvx * mdf)
                mey = traj_y[mid] - (py + pvy * mdf)
                mr = _reach[mid] * speed_scale + reach_bonus
                if mex * mex + mey * mey <= mr * mr:
                    hi = mid
                else:
                    lo = mid + 1
            return lo, traj_x[lo], traj_y[lo], traj_vx[lo], traj_vy[lo]
        t += 8

    if max_t < TRAJ_TICKS:
        return max_t + 1, traj_x[max_t], traj_y[max_t], traj_vx[max_t], traj_vy[max_t]

    last_x = traj_x[TRAJ_TICKS]
    last_y = traj_y[TRAJ_TICKS]
    dist = _hypot(last_x - px, last_y - py)
    est = int(dist / max(1.4, 2.25 * speed_scale)) + 4
    return (est if est > TRAJ_TICKS else TRAJ_TICKS + 1), last_x, last_y, traj_vx[TRAJ_TICKS], traj_vy[TRAJ_TICKS]


def compute_best_opp_tti(
    opps: list[tuple[float, float, float, float, float]],
    traj_x: list[float],
    traj_y: list[float],
    reach_bonus: float,
    opp_max_spd: list[float],
    _drift=DRIFT_FACTOR,
    _reach=REACH_RADIUS,
    _hypot=_hypot,
) -> int:
    """Fast early-stopping minimum TTI across all opponents (blind-scouting speed-aware!)."""
    best = 99
    rb2 = reach_bonus * reach_bonus
    tx0 = traj_x[0]
    ty0 = traj_y[0]
    for idx, (ox, oy, ovx, ovy, ostam) in enumerate(opps):
        dx0 = tx0 - ox
        dy0 = ty0 - oy
        if dx0 * dx0 + dy0 * dy0 <= rb2:
            return 0
        # Blind scouting: if opponent observed > 2.65 u/tick, scale their cruise speed estimate!
        cruise_est = 1.18 if (idx < 5 and opp_max_spd[idx] > 2.65) else 1.0
        s_scale = cruise_est * (0.65 + 0.35 * (ostam if ostam <= 1.0 else 1.0))
        limit = best - 1 if best <= TRAJ_TICKS else TRAJ_TICKS
        t = 8
        found = False
        while t <= limit:
            df = _drift[t]
            ex = traj_x[t] - (ox + ovx * df)
            ey = traj_y[t] - (oy + ovy * df)
            r = _reach[t] * s_scale + reach_bonus
            if ex * ex + ey * ey <= r * r:
                lo = t - 7
                hi = t
                while lo < hi:
                    mid = (lo + hi) >> 1
                    mdf = _drift[mid]
                    mex = traj_x[mid] - (ox + ovx * mdf)
                    mey = traj_y[mid] - (oy + ovy * mdf)
                    mr = _reach[mid] * s_scale + reach_bonus
                    if mex * mex + mey * mey <= mr * mr:
                        hi = mid
                    else:
                        lo = mid + 1
                if lo < best:
                    best = lo
                found = True
                break
            t += 8
        if (not found) and limit < TRAJ_TICKS and limit > 0:
            # Check exact `limit` if it wasn't a multiple of 8
            df = _drift[limit]
            ex = traj_x[limit] - (ox + ovx * df)
            ey = traj_y[limit] - (oy + ovy * df)
            r = _reach[limit] * s_scale + reach_bonus
            if ex * ex + ey * ey <= r * r:
                lo = ((limit - 1) // 8) * 8 + 1
                hi = limit
                while lo < hi:
                    mid = (lo + hi) >> 1
                    mdf = _drift[mid]
                    mex = traj_x[mid] - (ox + ovx * mdf)
                    mey = traj_y[mid] - (oy + ovy * mdf)
                    mr = _reach[mid] * s_scale + reach_bonus
                    if mex * mex + mey * mey <= mr * mr:
                        hi = mid
                    else:
                        lo = mid + 1
                if lo < best:
                    best = lo
                found = True
        if (not found) and best > TRAJ_TICKS:
            dist = _hypot(traj_x[TRAJ_TICKS] - ox, traj_y[TRAJ_TICKS] - oy)
            est = int(dist / max(1.4, 2.25 * s_scale)) + 4
            if est < best:
                best = est
    return best


def ray_crosses_x(
    x0: float,
    y0: float,
    vx: float,
    vy: float,
    target_x: float,
    pitch_hh: float,
    br: float = 10.0,
    max_ticks: int = 68,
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
    if vx_after >= -0.15:
        return False
    hits, y_cross, _ = ray_crosses_x(bx, by, vx_after, vy_after, -pitch_hw + 12.0, pitch_hh, 10.0, 62)
    if hits and abs(y_cross) <= goal_hh + 42.0:
        return True
    if bx < -pitch_hw + 245.0 and vx_after < -0.95 and abs(by) < goal_hh + 82.0:
        return True
    return False


def lane_blocked_score(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opps: list[tuple[float, float, float, float, float]],
    corridor_r: float = 24.0,
) -> float:
    """Fast sqrt-free blockage score (0.0 = clear, >=1.0 = blocked by opponent)."""
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 1e-8:
        return 0.0
    inv_len_sq = 1.0 / ab_len_sq
    block = 0.0
    for ox, oy, ovx, ovy, _ in opps:
        pox = ox + ovx * 4.5
        poy = oy + ovy * 4.5
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_len_sq
        if 0.04 < t < 0.98:
            dx = pox - (ax + abx * t)
            dy = poy - (ay + aby * t)
            d2 = dx * dx + dy * dy
            eff_r = corridor_r + t * 21.0
            eff_r2 = eff_r * eff_r
            if d2 < eff_r2:
                block += 1.0 - d2 / eff_r2
    return block


def velocity_compensated_kick_dir(
    aim_nx: float,
    aim_ny: float,
    bvx: float,
    bvy: float,
    kick_imp: float = BASE_KICK_STRENGTH,
) -> tuple[float, float]:
    """Compute exact unit kick normal u so (bvel + kick_imp * u) aligns with (aim_nx, aim_ny)."""
    imp = max(1.6, kick_imp)
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny

    u_perp_x = -v_perp_x / imp
    u_perp_y = -v_perp_y / imp
    u_perp_mag = _hypot(u_perp_x, u_perp_y)
    if u_perp_mag > 0.72:
        scale = 0.72 / u_perp_mag
        u_perp_x *= scale
        u_perp_y *= scale
        u_perp_mag = 0.72

    u_par = _sqrt(max(0.01, 1.0 - u_perp_mag * u_perp_mag))
    ux = u_par * aim_nx + u_perp_x
    uy = u_par * aim_ny + u_perp_y
    ul = max(1e-6, _hypot(ux, uy))
    return ux / ul, uy / ul


def compute_sideline_bank_point(
    bx: float,
    by: float,
    tx: float,
    ty: float,
    wall_y: float,
) -> tuple[float, float]:
    """Exact 0.5-restitution MASL dasherboard bank point on y = wall_y."""
    d_in = abs(wall_y - by)
    d_out = abs(wall_y - ty)
    denom = d_in + 2.0 * d_out
    if denom < 1e-4:
        return (bx + tx) * 0.5, wall_y
    return bx + (tx - bx) * (d_in / denom), wall_y


def compute_endwall_carom_point(
    bx: float,
    by: float,
    tx: float,
    ty: float,
    end_x: float,
) -> tuple[float, float]:
    """Exact 0.5-restitution backboard / end-wall carom point on x = end_x."""
    d_in = abs(end_x - bx)
    d_out = abs(end_x - tx)
    denom = d_in + 2.0 * d_out
    if denom < 1e-4:
        return end_x, (by + ty) * 0.5
    return end_x, by + (ty - by) * (d_in / denom)


def find_sideline_bank_pass(
    bx: float,
    by: float,
    tx: float,
    ty: float,
    opps: list[tuple[float, float, float, float, float]],
    pitch_hw: float,
    pitch_hh: float,
    br: float,
) -> tuple[float, float, float] | None:
    """Find cleanest 0.5-restitution sideline bank pass around pressing defenders."""
    max_y = pitch_hh - br
    best: tuple[float, float, float] | None = None
    best_blk = 0.58
    for wall_y in (-max_y, max_y):
        d1 = abs(wall_y - by)
        d2 = abs(wall_y - ty)
        if d1 < 14.0 or d2 < 14.0 or (d1 + d2) > 490.0:
            continue
        wx, wy = compute_sideline_bank_point(bx, by, tx, ty, wall_y)
        if wx < -pitch_hw + 35.0 or wx > pitch_hw - 35.0:
            continue
        blk1 = lane_blocked_score(bx, by, wx, wy, opps, 20.0)
        if blk1 >= best_blk:
            continue
        blk2 = lane_blocked_score(wx, wy, tx, ty, opps, 21.0)
        tot = blk1 + blk2
        if tot < best_blk:
            best_blk = tot
            best = (wx, wy, tot)
    return best


def select_best_shot_target(
    bx: float,
    by: float,
    opps: list[tuple[float, float, float, float, float]],
    opp_gk: tuple[float, float, float, float, float],
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
    br: float,
    box_attackers: int,
    kicker_max_kick: float,
    kicker_stam_ratio: float,
) -> tuple[float, float, float, bool]:
    """
    Scan 5 direct goalmouth pockets + 0.5-restitution POWER Artillery bank-shots.
    Uses exact player `max_kick_strength` (7.2 -> 9.36 POWER rockets!).
    """
    aim_edge = goal_hh - GOALPOST_RADIUS - br - 5.0  # ~82.0
    candidates = (
        -aim_edge,
        -aim_edge * 0.55,
        0.0,
        aim_edge * 0.55,
        aim_edge,
    )
    gx = pitch_hw
    gk_x, gk_y, gk_vx, gk_vy, gk_stam = opp_gk
    gk_spd_scale = 0.65 + 0.35 * min(1.0, gk_stam)
    est_shot_speed = max(5.2, eff_kick_impulse(kicker_max_kick, 1.30, kicker_stam_ratio) + 0.6)

    best_x = gx
    best_y = 0.0
    best_score = -1e9
    best_is_bank = False

    for cy in candidates:
        blk = lane_blocked_score(bx, by, gx, cy, opps, 22.0)
        dist = _hypot(gx - bx, cy - by)
        t_flight = dist / est_shot_speed
        gk_proj_y = clamp(gk_y + gk_vy * min(8.5, t_flight * 0.5), -goal_hh, goal_hh)
        gk_gap = abs(cy - gk_proj_y)
        gk_reach = 22.5 + t_flight * 1.30 * gk_spd_scale
        beat_gk = clamp((gk_gap - gk_reach) * 0.06, -1.7, 2.8)
        wrong_foot = 0.38 if (cy - gk_y) * gk_vy < -16.0 else 0.0
        rebound_bonus = 0.48 if (box_attackers >= 1 and bx > 355.0 and (cy * by <= 0.0)) else 0.0
        corner_bonus = abs(cy) * 0.0058
        score = 2.0 - blk * 2.45 + beat_gk + wrong_foot + rebound_bonus + corner_bonus - (dist * 0.00042)
        if score > best_score:
            best_score = score
            best_x = gx
            best_y = cy
            best_is_bank = False

    # Artillery POWER Sideline Bank-Shot on Goal:
    # With max_kick >= 6.5 (9.36 POWER), bank shots retain 7.0-8.5 u/tick after 0.5 wall bounce!
    bank_min_x = 240.0 if kicker_max_kick >= 6.4 else 330.0
    bank_max_dist = 610.0 if kicker_max_kick >= 6.4 else 510.0
    if best_score < 1.52 and bx > bank_min_x and abs(by) > 98.0 and kicker_stam_ratio > 0.25:
        wall_y = (pitch_hh - br) if by > 0.0 else -(pitch_hh - br)
        for far_y in (-aim_edge * 0.78, aim_edge * 0.78):
            xb, yb = compute_sideline_bank_point(bx, by, gx, far_y, wall_y)
            if bx + 26.0 < xb < pitch_hw - 26.0:
                bank_dist = _hypot(xb - bx, yb - by) + _hypot(gx - xb, far_y - yb)
                if bank_dist < bank_max_dist:
                    blk1 = lane_blocked_score(bx, by, xb, yb, opps, 19.0)
                    blk2 = lane_blocked_score(xb, yb, gx, far_y, opps, 20.0)
                    if blk1 < 0.28 and blk2 < 0.34:
                        gk_bank_gap = abs(far_y - gk_y)
                        artillery_bonus = 0.35 if kicker_max_kick >= 6.5 else 0.0
                        bank_score = (
                            1.70
                            + artillery_bonus
                            + clamp((gk_bank_gap - 42.0) * 0.014, -0.4, 0.7)
                            - (blk1 + blk2) * 2.0
                        )
                        if bank_score > best_score:
                            best_score = bank_score
                            best_x = xb
                            best_y = yb
                            best_is_bank = True

    return best_x, best_y, best_score, best_is_bank


def gk_angle_bisector_pos(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    pitch_hw: float,
    goal_hh: float,
    lead_tighten: float = 0.0,
) -> tuple[float, float]:
    """Velocity- and distance-scaled angle-bisector Portero."""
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
    if bx < -220.0:
        depth = clamp(18.0 + (ball_dist - 110.0) * 0.065 - lead_tighten, 16.0, 42.0 - lead_tighten)
    else:
        depth = clamp(28.0 + (ball_dist - 240.0) * 0.048 - lead_tighten, 22.0, 62.0 - lead_tighten)

    if bvx < -1.8 and bx < 220.0:
        depth = max(16.0, depth - 10.0)

    target_x = -pitch_hw + depth
    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    target_y = clamp(target_y + bvy * 4.6, -goal_hh + 15.0, goal_hh - 15.0)
    return target_x, target_y


class MatchMemory:
    __slots__ = (
        "gk_slot",
        "primary_slot",
        "fixo_slot",
        "last_tick",
        "attack_posture_ticks",
        "rebound_hunt_ticks",
        "transition_ticks",
        "had_control",
        "kickoff_count",
        "kickoff_routine",
        "was_our_kickoff",
        "prev_bvx",
        "prev_bvy",
        "opp_max_kick_obs",
        "opp_max_spd_obs",
    )

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 3
        self.fixo_slot: int = 1
        self.last_tick: int = -1
        self.attack_posture_ticks: int = 0
        self.rebound_hunt_ticks: int = 0
        self.transition_ticks: int = 0
        self.had_control: bool = False
        self.kickoff_count: int = 0
        self.kickoff_routine: int = 0
        self.was_our_kickoff: bool = False
        self.prev_bvx: float = 0.0
        self.prev_bvy: float = 0.0
        self.opp_max_kick_obs: list[float] = [5.0, 5.0, 5.0, 5.0, 5.0]
        self.opp_max_spd_obs: list[float] = [2.5, 2.5, 2.5, 2.5, 2.5]


class BilliardsPrimeBot:
    def __init__(self) -> None:
        self.team: int = 0
        self.team_size: int = 5
        self.pitch_hw: float = 750.0
        self.pitch_hh: float = 320.0
        self.goal_hh: float = 105.0
        self.kick_margin: float = 4.0
        self.stamina_enabled: bool = True
        self.sprint_mult: float = 1.35
        self.tier_mults: tuple[float, float, float, float] = (1.00, 0.40, 0.70, 1.30)
        self.memories: dict[int, MatchMemory] = {}
        self.own_attrs: list[tuple[float, float, float, float]] | None = None
        self.traj_x: list[float] = [0.0] * (TRAJ_TICKS + 1)
        self.traj_y: list[float] = [0.0] * (TRAJ_TICKS + 1)
        self.traj_vx: list[float] = [0.0] * (TRAJ_TICKS + 1)
        self.traj_vy: list[float] = [0.0] * (TRAJ_TICKS + 1)

    def on_init(self, msg: dict) -> dict:
        self.team = int(msg["team"])
        self.team_size = int(msg["teamSize"])
        self.pitch_hw = float(msg["pitchHalfWidth"])
        self.pitch_hh = float(msg.get("pitchHalfHeight", 320.0))
        self.goal_hh = float(msg["goalHalfHeight"])
        self.kick_margin = float(msg["kickMargin"])
        self.stamina_enabled = bool(msg.get("staminaKickEnabled", True))
        self.sprint_mult = float(msg.get("sprintAccelMult", 1.35))
        kpm = msg.get("kickPowerMults")
        if isinstance(kpm, (list, tuple)) and len(kpm) == 4:
            self.tier_mults = (float(kpm[0]), float(kpm[1]), float(kpm[2]), float(kpm[3]))
        else:
            self.tier_mults = (1.00, 0.40, 0.70, 1.30)
        self.memories.clear()
        self.own_attrs = None
        roster = ROSTER_WEIGHTS[: self.team_size]
        return {"type": "ready", "teamName": "BilliardsPrime", "roster": roster}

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
        default_sprint_mult = self.sprint_mult
        m_std, m_soft, m_med, m_pow = self.tier_mults
        attack_dir = 1.0 if team == 0 else -1.0

        match_id = int(state["matchId"])
        tick = int(state.get("tick", 0))
        phase = int(state.get("phase", 2))
        mem = self._get_mem(match_id, tick)

        # True scoreline & clock-aware game management (`scores` = [red, blue])
        scores = state.get("scores")
        score_diff = 0
        if isinstance(scores, (list, tuple)) and len(scores) >= 2:
            own_s = int(scores[0] if team == 0 else scores[1])
            opp_s = int(scores[1] if team == 0 else scores[0])
            score_diff = own_s - opp_s

        lockdown_late = (score_diff >= 1) and (tick > 8700)
        protect_lead = lockdown_late or (score_diff >= 1 and tick > 5400) or (score_diff >= 2)
        chase_late = (score_diff <= -1) and (tick > 7600)

        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy
        bspeed = _hypot(bvx, bvy)

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.4  # ~85.6
        aim_corner_y = safe_goal_y - 4.0  # ~81.6

        players = state["players"]
        own_base = 0 if team == 0 else team_size
        opp_base = team_size if team == 0 else 0

        # Cache static own attributes once per process (never change during a match!)
        own_attrs = self.own_attrs
        if own_attrs is None:
            own_attrs = []
            for i in range(team_size):
                p = players[own_base + i]
                attrs = p.get("attributes")
                if attrs is not None:
                    own_attrs.append(
                        (
                            float(attrs["cruiseAccel"]),
                            float(attrs["sprintMult"]),
                            float(attrs["maxKickStrength"]),
                            float(attrs["maxStamina"]),
                        )
                    )
                else:
                    own_attrs.append((BASE_ACCEL, default_sprint_mult, BASE_KICK_STRENGTH, float(p.get("maxStamina", 1.0))))
            self.own_attrs = own_attrs

        # Own players with exact custom attributes:
        # (x, y, vx, vy, radius, kick_cd, stam_ratio, cruise_accel, sprint_mult, max_kick, max_stam)
        mates: list[tuple[float, float, float, float, float, int, float, float, float, float, float]] = []
        for i in range(team_size):
            p = players[own_base + i]
            c_acc, s_mul, m_kick, m_stam = own_attrs[i]
            raw_stam = p.get("stamina", m_stam)
            s_ratio = raw_stam / m_stam if m_stam > 1e-4 else 1.0
            if s_ratio < 0.0:
                s_ratio = 0.0
            elif s_ratio > 1.0:
                s_ratio = 1.0
            mates.append(
                (
                    p["x"] * attack_dir,
                    p["y"],
                    p["vx"] * attack_dir,
                    p["vy"],
                    p["radius"],
                    p["kickCooldown"],
                    s_ratio,
                    c_acc,
                    s_mul,
                    m_kick,
                    m_stam,
                )
            )

        # Opponents (fogOfStats=true -> no attributes, only stamina & kinematics)
        opps: list[tuple[float, float, float, float, float]] = []
        dvx_ball = bvx - mem.prev_bvx
        dvy_ball = bvy - mem.prev_bvy
        ball_dv = _hypot(dvx_ball, dvy_ball)
        for i in range(team_size):
            p = players[opp_base + i]
            ox = p["x"] * attack_dir
            oy = p["y"]
            ovx = p["vx"] * attack_dir
            ovy = p["vy"]
            ostam = float(p.get("stamina", 1.0))
            opps.append((ox, oy, ovx, ovy, ostam))
            # Blind Scouting: track observed speed & kick-impulse spikes
            ospd = _hypot(ovx, ovy)
            if i < 5:
                if ospd > mem.opp_max_spd_obs[i]:
                    mem.opp_max_spd_obs[i] = ospd
                if ball_dv > 4.2 and (ox - bx) ** 2 + (oy - by) ** 2 < 1225.0:
                    if ball_dv > mem.opp_max_kick_obs[i]:
                        mem.opp_max_kick_obs[i] = ball_dv
        mem.prev_bvx = bvx
        mem.prev_bvy = bvy

        # Kickoff phase tracking (0 = KickoffRed, 1 = KickoffBlue, 2 = Playing)
        our_kickoff = (phase == 0 and team == 0) or (phase == 1 and team == 1)
        opp_kickoff = (phase == 1 and team == 0) or (phase == 0 and team == 1)
        if our_kickoff:
            if not mem.was_our_kickoff:
                mem.kickoff_count += 1
                # Rotate 3 forward-territory blitz routines (top half-space, bot half-space, bank-blitz)
                top_stam = sum(o[4] for o in opps if o[1] < -10.0)
                bot_stam = sum(o[4] for o in opps if o[1] > 10.0)
                if mem.kickoff_count > 1 and abs(top_stam - bot_stam) > 0.25:
                    mem.kickoff_routine = 0 if top_stam < bot_stam else 1
                else:
                    mem.kickoff_routine = (mem.kickoff_count + match_id) % 3
            mem.was_our_kickoff = True
        else:
            mem.was_our_kickoff = False

        traj_x = self.traj_x
        traj_y = self.traj_y
        traj_vx = self.traj_vx
        traj_vy = self.traj_vy
        shot_threat, shot_t = predict_ball_trajectory(
            bx, by, bvx, bvy, br, pitch_hw, pitch_hh, goal_hh, traj_x, traj_y, traj_vx, traj_vy, TRAJ_TICKS
        )

        # Attribute-exact TTI for own players (cruise_accel / 0.100 * fatigue!)
        # Fast-path: skip GK (slot 0) TTI scan when ball is in opponent half and no shot threat!
        mate_tti = []
        for idx_m, m in enumerate(mates):
            if idx_m == 0 and bx > 120.0 and not shot_threat:
                mate_tti.append((99, bx, by, bvx, bvy))
            else:
                mate_tti.append(
                    compute_tti_fast(
                        m[0],
                        m[1],
                        m[2],
                        m[3],
                        traj_x,
                        traj_y,
                        traj_vx,
                        traj_vy,
                        m[4] + br + 2.0,
                        (m[7] / BASE_ACCEL) * (0.65 + 0.35 * m[6]),
                    )
                )
        best_opp_tti = compute_best_opp_tti(opps, traj_x, traj_y, 15.0 + br + 2.0, mem.opp_max_spd_obs)
        best_mate_tti = 99
        for t in mate_tti:
            if t[0] < best_mate_tti:
                best_mate_tti = t[0]
        we_have_control = best_mate_tti <= best_opp_tti + 2

        if we_have_control:
            mem.attack_posture_ticks = min(18, mem.attack_posture_ticks + 4)
            if (not mem.had_control) and bx < 120.0:
                mem.transition_ticks = 30
            elif mem.transition_ticks > 0:
                mem.transition_ticks -= 1
        else:
            mem.attack_posture_ticks = max(0, mem.attack_posture_ticks - 2)
            mem.transition_ticks = 0
        mem.had_control = we_have_control
        in_transition = mem.transition_ticks > 0
        attack_posture = we_have_control or (mem.attack_posture_ticks > 6 and bx > 180.0)

        opp_gk = opps[0]
        best_gk_d2 = 1e18
        danger_opp = opps[0]
        best_d_sc = 1e18
        deep_opps_count = 0
        opp_ball_d2 = 1e18
        for o in opps:
            ox, oy = o[0], o[1]
            gd2 = (ox - pitch_hw) * (ox - pitch_hw) + oy * oy
            if gd2 < best_gk_d2:
                best_gk_d2 = gd2
                opp_gk = o
            dsc = ox + (oy if oy >= 0.0 else -oy) * 0.25
            if dsc < best_d_sc:
                best_d_sc = dsc
                danger_opp = o
            if ox > 220.0:
                deep_opps_count += 1
            bd2 = (ox - bx) * (ox - bx) + (oy - by) * (oy - by)
            if bd2 < opp_ball_d2:
                opp_ball_d2 = bd2
        opp_gk_off_line = opp_gk[0] < pitch_hw - 98.0
        opp_ball_dist = _sqrt(opp_ball_d2) if opp_ball_d2 < 1e17 else 999.0

        # Check if opponent has a scouted high-kick artillery threat near ball in our half
        opp_artillery_danger = False
        if not we_have_control and bx < 100.0:
            for idx, (ox, oy, _, _, _) in enumerate(opps):
                if idx < 5 and mem.opp_max_kick_obs[idx] > 7.2 and (ox - bx) ** 2 + (oy - by) ** 2 < 6400.0:
                    opp_artillery_danger = True
                    break

        attack_shot_live = (bvx > 1.55) and (bx > 130.0) and (abs(by) < goal_hh + 150.0)
        if attack_shot_live:
            mem.rebound_hunt_ticks = 32
        elif mem.rebound_hunt_ticks > 0:
            mem.rebound_hunt_ticks = (mem.rebound_hunt_ticks - 1) if bx > 300.0 else 0
        rebound_hunt = attack_shot_live or (mem.rebound_hunt_ticks > 0 and bx > 320.0)

        # =========================================================
        # ATTRIBUTE-AWARE 1-2-1 DIAMOND ROLE ASSIGNMENT
        # =========================================================
        # 1. Portero: strongly anchored to Slot 0 (custom 0.195-sprint GK!)
        best_gk = 0
        best_gk_score = 1e18
        for i in range(team_size):
            mx, my = mates[i][0], mates[i][1]
            sc = _hypot(mx - (-pitch_hw + 34.0), my * 1.15)
            if i == 0:
                sc -= 450.0
            elif i == mem.gk_slot:
                sc -= 140.0
            if sc < best_gk_score:
                best_gk_score = sc
                best_gk = i
        mem.gk_slot = best_gk

        outfield = [i for i in range(team_size) if i != best_gk]

        # 2. Primary ball-carrier / presser
        best_prim = outfield[0] if outfield else 0
        best_prim_score = 1e18
        fwd_attack_pass = we_have_control and bvx > 1.35 and bx > 120.0
        for i in outfield:
            tti = mate_tti[i][0]
            mx = mates[i][0]
            wrong_side_pen = 0.0 if fwd_attack_pass else (3.5 if mx > bx + 20.0 else 0.0)
            # In attacking third, slightly prefer high-kick artillery shooters as Primary!
            artillery_pref = -1.6 if (bx > 260.0 and mates[i][9] >= 6.5) else 0.0
            # Avoid pulling Slot 1 Fixo forward as Primary when ball is deep in opp half
            fixo_hold_pen = 2.5 if (i == 1 and bx > 240.0 and tti > 5) else 0.0
            sc = float(tti) + wrong_side_pen + artillery_pref + fixo_hold_pen
            if i == mem.primary_slot:
                sc -= 1.4 if fwd_attack_pass else 2.5
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        # 3. Fixo: strongly prefer Slot 1 (custom 0.184-sprint Rest-Defense specialist!)
        fixo_slot = -1
        if others:
            fixo_anchor_x = clamp(bx - 215.0, -pitch_hw + 145.0, 95.0)
            fixo_anchor_y = clamp(by * 0.42, -120.0, 120.0)
            best_f_sc = 1e18
            for i in others:
                fsc = _hypot(mates[i][0] - fixo_anchor_x, mates[i][1] - fixo_anchor_y)
                if i == 1:
                    fsc -= 130.0
                elif mates[i][9] >= 6.8:
                    # Keep 7.2 artillery cannons forward instead of parking them at Fixo!
                    fsc += 95.0
                if i == mem.fixo_slot:
                    fsc -= 35.0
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

        box_attackers = 0
        for s_idx in (ala_top, ala_bot):
            if s_idx != -1 and mates[s_idx][0] > 450.0 and abs(mates[s_idx][1]) < 180.0:
                box_attackers += 1

        # Asymmetric Rest-Defense Counter-Screen trigger (fixes v3 MD7 Red counter-trap!)
        high_terr_screen = we_have_control and (bx > 350.0) and (deep_opps_count >= 3)

        trap_active = (
            (not we_have_control)
            and (bx < 120.0)
            and (bx > -pitch_hw + 155.0)
            and (abs(by) > 155.0)
            and (opp_ball_dist < 58.0)
        )

        far_post_threat: tuple[float, float] | None = None
        if not we_have_control and bx < -85.0:
            best_fpt = 1e9
            for ox, oy, _, _, _ in opps:
                if ox < bx + 30.0 and ox < -150.0 and (oy * by < -900.0) and abs(oy) < goal_hh + 95.0:
                    if ox < best_fpt:
                        best_fpt = ox
                        far_post_threat = (ox, oy)

        # =========================================================
        # ATTRIBUTE-SCALED 4-TIER PASS, BANK-PASS & CAROM FINDER
        # =========================================================
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        pass_tier_bits = TIER_MED
        pass_tier_mult = m_med
        best_pass_val = 0.0
        cross_box_tapin = False
        is_bank_pass = False
        in_def_relief_zone = (bx < -165.0)

        prim_stam = mates[best_prim][6]
        prim_mk = mates[best_prim][9]
        prim_ball_d2 = (bx - mates[best_prim][0]) ** 2 + (by - mates[best_prim][1]) ** 2

        if bx > -pitch_hw * 0.90 and (not is_kickoff) and (we_have_control or prim_ball_d2 < 16900.0):
            # Scale distance thresholds proportionally to kicker's max_kick_strength!
            # For 7.2 cannon: SOFT=2.88 (<155px), MED=5.04 (<315px), STD=7.20 (<490px), POW=9.36
            soft_max_d = 110.0 * (prim_mk / BASE_KICK_STRENGTH)
            med_max_d = 230.0 * (prim_mk / BASE_KICK_STRENGTH)
            pow_min_d = 430.0 * (prim_mk / BASE_KICK_STRENGTH)

            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _, _, _, _, r_mk, _ = mates[i]
                dist_m = _hypot(mx - bx, my - by)
                if dist_m < 80.0 or dist_m > 720.0:
                    continue

                dx_raw = mx - bx
                if in_def_relief_zone and dx_raw < 55.0:
                    continue
                min_dx = -175.0 if in_attack_corner else (-45.0 if bx > 460.0 else (-20.0 if bx > 350.0 else 36.0))
                if dx_raw < min_dx:
                    continue

                # Exact attribute-calibrated kick tier selection!
                if bx > 380.0 and dist_m < soft_max_d:
                    cand_tier, cand_mult = TIER_SOFT, m_soft
                    est_spd = max(2.2, eff_kick_impulse(prim_mk, m_soft, prim_stam) + 0.3)
                elif bx > 180.0 and dist_m < med_max_d:
                    cand_tier, cand_mult = TIER_MED, m_med
                    est_spd = max(3.5, eff_kick_impulse(prim_mk, m_med, prim_stam) + 0.4)
                elif dist_m > pow_min_d and prim_stam > 0.84:
                    cand_tier, cand_mult = TIER_POW, m_pow
                    est_spd = max(6.0, eff_kick_impulse(prim_mk, m_pow, prim_stam) + 0.5)
                else:
                    cand_tier, cand_mult = TIER_STD, m_std
                    est_spd = max(4.6, eff_kick_impulse(prim_mk, m_std, prim_stam) + 0.5)

                lead_t = clamp(dist_m / est_spd, 3.0, 17.0)
                lead_x = clamp(mx + mvx * lead_t, -pitch_hw + 48.0, pitch_hw - 34.0)
                lead_y = clamp(my + mvy * lead_t, -pitch_hh + 30.0, pitch_hh - 30.0)
                dx_p = lead_x - bx

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps, 22.5)
                aim_x, aim_y = lead_x, lead_y
                used_bank = False

                # 1. Exact 0.5-restitution End-Wall Backboard Carom from Deep Wing / Corner
                if blk >= 0.38 and bx > pitch_hw - 225.0 and abs(by) > goal_hh - 5.0 and lead_x > pitch_hw - 275.0 and abs(lead_y) < goal_hh + 48.0:
                    end_x = pitch_hw - br
                    cx, cy = compute_endwall_carom_point(bx, by, lead_x, lead_y, end_x)
                    if abs(cy) > goal_hh + br + 5.0 and abs(cy) < pitch_hh - br - 8.0:
                        b1 = lane_blocked_score(bx, by, cx, cy, opps, 19.0)
                        b2 = lane_blocked_score(cx, cy, lead_x, lead_y, opps, 20.0)
                        if (b1 + b2) < min(blk, 0.54):
                            aim_x, aim_y = cx, cy
                            blk = (b1 + b2) * 0.85
                            used_bank = True
                            # 7.2 cannon uses MED (5.04 -> ~2.52 off glass); standard player uses STD
                            if prim_mk >= 6.4:
                                cand_tier, cand_mult = TIER_MED, m_med
                            else:
                                cand_tier, cand_mult = TIER_STD, m_std

                # 2. Exact 0.5-restitution Sideline Dasherboard Bank-Pass
                if (not used_bank) and blk >= 0.46 and dist_m < 560.0:
                    bank = find_sideline_bank_pass(bx, by, lead_x, lead_y, opps, pitch_hw, pitch_hh, br)
                    if bank is not None and bank[2] < blk - 0.10:
                        aim_x, aim_y, blk = bank[0], bank[1], bank[2]
                        used_bank = True
                        if dist_m > 280.0 and prim_stam > 0.74 and prim_mk < 6.4:
                            cand_tier, cand_mult = TIER_POW, m_pow
                        else:
                            cand_tier, cand_mult = TIER_STD, m_std

                if blk > 0.60:
                    continue

                recv_d2 = 90000.0
                for ox, oy, _, _, _ in opps:
                    rd2 = (ox - lead_x) * (ox - lead_x) + (oy - lead_y) * (oy - lead_y)
                    if rd2 < recv_d2:
                        recv_d2 = rd2
                recv_space = _sqrt(recv_d2)
                if recv_space < 42.0 and not (lead_x > 360.0 and abs(lead_y) < 125.0):
                    continue

                val = (
                    (dx_p / 205.0)
                    + min(recv_space, 185.0) / 115.0
                    - blk * 2.30
                    - (dist_m / 940.0)
                )

                # Feed our 7.2 Artillery Shooters in the attacking half!
                if lead_x > 220.0 and r_mk >= 6.5:
                    val += 0.45

                if in_def_relief_zone:
                    if lead_y * by < -1600.0 and recv_space > 75.0 and dx_p > 75.0:
                        val += 1.65
                    elif used_bank and dx_p > 95.0:
                        val += 1.35
                    elif dx_p > 145.0 and recv_space > 85.0:
                        val += 1.00

                if in_transition and dx_p > 150.0 and recv_space > 75.0 and blk < 0.38:
                    val += 2.05
                    if dx_p > 190.0 and prim_stam > 0.72 and not used_bank:
                        cand_tier, cand_mult = (TIER_STD, m_std) if prim_mk >= 6.4 else (TIER_POW, m_pow)

                if (-165.0 <= bx < 230.0) and (lead_y * by < -2000.0) and recv_space > 80.0 and dx_p > 60.0:
                    val += 1.20

                is_tapin = (
                    lead_x > 335.0
                    and abs(lead_y) < goal_hh + 30.0
                    and abs(lead_y - opp_gk[1]) > 54.0
                    and abs(by - lead_y) > 84.0
                    and blk < 0.36
                )
                if is_tapin:
                    val += 3.7
                    if opp_gk[0] < pitch_hw - 98.0:
                        val += 1.6

                if in_attack_corner and lead_x > pitch_hw - 275.0 and abs(lead_y) < goal_hh + 25.0 and blk < 0.40:
                    val += 4.4
                    is_tapin = True

                if (
                    (not is_tapin)
                    and bx > 450.0
                    and abs(by) > 95.0
                    and lead_x > 365.0
                    and abs(lead_y) < 75.0
                    and blk < 0.35
                ):
                    val += 3.3
                    is_tapin = True

                if used_bank:
                    val += 0.28

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = (aim_x, aim_y)
                    pass_tier_bits = cand_tier
                    pass_tier_mult = cand_mult
                    cross_box_tapin = is_tapin
                    is_bank_pass = used_bank

        prim_beaten = (mates[best_prim][0] > bx + 26.0) and (not we_have_control) and (bx < 40.0)

        # =========================================================
        # PER-PLAYER DECISION LOOP
        # =========================================================
        out = [NONE] * team_size
        lead_gk_tighten = 5.0 if lockdown_late else (3.5 if protect_lead else 0.0)
        fixo_off_cap = -35.0 if lockdown_late else (55.0 if protect_lead else (115.0 if chase_late else 92.0))

        for slot in range(team_size):
            px, py, pvx, pvy, pr, kick_cd, stam, c_acc, s_mul, m_kick, _ = mates[slot]
            dx_ball = bx - px
            dy_ball = by - py
            dist_ball = _hypot(dx_ball, dy_ball)
            can_kick = (kick_cd == 0) and (dist_ball <= pr + br + kick_margin)

            tx = px
            ty = py
            arrive_tau = 7.0
            use_sprint = False
            idle_r = 1.5
            want_kick = False
            kick_tier = TIER_STD

            # =====================================================
            # ROLE 1: PORTERO (0.195-SPRINT ROCKET-STOPPER GK)
            # =====================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                gk_sweep = (
                    (bx < -pitch_hw + 185.0)
                    and (abs(by) < goal_hh + 75.0)
                    and (gk_tti <= best_mate_tti + 1)
                    and (gk_tti <= best_opp_tti + 2)
                    and (not shot_threat)
                )

                if shot_threat:
                    inter_t = min(shot_t, max(1, gk_tti))
                    sx = traj_x[inter_t]
                    sy = traj_y[inter_t]
                    if sx > -pitch_hw + 95.0:
                        sx = traj_x[shot_t]
                        sy = traj_y[shot_t]
                    tx = clamp(sx - 6.0, -pitch_hw + 16.0, -pitch_hw + 125.0)
                    ty = clamp(sy, -goal_hh + 14.0, goal_hh - 14.0)
                    arrive_tau = 2.2
                    # Always sprint on incoming shot_threat (0.195 cap GK stops 9.36 rockets!)
                    use_sprint = stam > 0.08
                elif gk_sweep:
                    flank_off = 0.0
                    if opp_ball_dist > 55.0:
                        flank_off = -7.0 if gk_iy >= 0.0 else 7.0
                    tx = clamp(gk_ix - 12.0, -pitch_hw + 16.0, -pitch_hw + 185.0)
                    ty = clamp(gk_iy + flank_off, -goal_hh - 55.0, goal_hh + 55.0)
                    arrive_tau = 2.8
                    use_sprint = (best_opp_tti <= gk_tti + 3) and (stam > 0.55)
                else:
                    tx, ty = gk_angle_bisector_pos(bx, by, bvx, bvy, pitch_hw, goal_hh, lead_gk_tighten)
                    arrive_tau = 4.6
                    idle_r = 9.0 if (bx > -80.0 and stam < 0.95) else 1.8
                    if bx < -340.0 and _hypot(tx - px, ty - py) > 55.0 and stam > 0.72:
                        use_sprint = True

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    gk_t_bits, gk_t_mult = (TIER_POW, m_pow) if (stam > 0.75 and shot_threat) else (TIER_STD, m_std)
                    imp = eff_kick_impulse(m_kick, gk_t_mult, stam)
                    vx_a = bvx + imp * nx
                    vy_a = bvy + imp * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        if vx_a > 0.70 or opp_ball_dist < 72.0 or shot_threat:
                            want_kick = True
                            kick_tier = gk_t_bits

            # =====================================================
            # ROLE 2: PRIMARY (ARTILLERY CAROM PLAYMAKER / FINISHER)
            # =====================================================
            elif slot == best_prim:
                p_tti, p_ix, p_iy, p_ivx, p_ivy = mate_tti[slot]
                opp_close = opp_ball_dist
                contested_race = best_opp_tti <= p_tti + 6

                shot_x, shot_y, shot_openness, is_bank_shot = pitch_hw, 0.0, 0.0, False
                sweeper_exposed = False
                in_shoot_zone = False
                plan_tier_bits = TIER_STD
                plan_tier_mult = m_std

                if our_kickoff:
                    # Forward-Territory Blitz Kickoff Engine (3 rotating routines)
                    routine = mem.kickoff_routine
                    if routine == 0:
                        aim_x, aim_y = 360.0, -145.0
                    elif routine == 1:
                        aim_x, aim_y = 360.0, 145.0
                    else:
                        aim_x, aim_y = 125.0, -(pitch_hh - br) if (match_id % 2 == 0) else (pitch_hh - br)
                    mode = "kickoff"
                    # 7.2 cannon uses MED (5.04) for crisp forward blitz at 0.08 stam; others STD
                    if m_kick >= 6.4 and routine != 2:
                        plan_tier_bits, plan_tier_mult = TIER_MED, m_med
                    else:
                        plan_tier_bits, plan_tier_mult = TIER_STD, m_std
                elif opp_kickoff:
                    # Anti-Kickoff Wall: sit just outside center circle ready to block/counter!
                    aim_x, aim_y = pitch_hw, 0.0
                    mode = "opp_kickoff"
                elif lockdown_late and bx > 180.0 and abs(by) > 95.0 and opp_close < 130.0:
                    # Mourinho LOCKDOWN_LATE SOFT corner-pinning (0.04 stamina!)
                    aim_x = pitch_hw - 55.0
                    aim_y = (pitch_hh - 38.0) if by >= 0.0 else -(pitch_hh - 38.0)
                    mode = "cutback"
                    plan_tier_bits, plan_tier_mult = TIER_SOFT, m_soft
                else:
                    shoot_min_x = 120.0 if m_kick >= 6.5 else 175.0
                    sweeper_min_x = -120.0 if m_kick >= 6.5 else -20.0
                    if (dist_ball < 175.0 or p_tti <= 13) and ((bx > shoot_min_x and abs(by) < goal_hh + 185.0) or (opp_gk_off_line and bx > sweeper_min_x)):
                        shot_x, shot_y, shot_openness, is_bank_shot = select_best_shot_target(
                            p_ix, p_iy, opps, opp_gk, pitch_hw, pitch_hh, goal_hh, br, box_attackers, m_kick, stam
                        )
                        sweeper_exposed = (
                            opp_gk_off_line
                            and bx > sweeper_min_x
                            and lane_blocked_score(bx, by, pitch_hw, shot_y, opps, 22.0) < 0.30
                        )
                        in_shoot_zone = (
                            (bx > (150.0 if m_kick >= 6.5 else 190.0) and abs(by) < goal_hh + 150.0 and not in_attack_corner)
                            or (bx > (240.0 if m_kick >= 6.4 else 330.0) and is_bank_shot)
                            or sweeper_exposed
                        )

                    choose_pass = False
                    if pass_target_slot != -1:
                        if in_def_relief_zone and (best_pass_val > 1.00 or opp_close < 95.0):
                            choose_pass = True
                        elif cross_box_tapin and (shot_openness < 2.05 or in_attack_corner):
                            choose_pass = True
                        elif in_shoot_zone:
                            if shot_openness < 0.55 and best_pass_val > 1.20 and not sweeper_exposed:
                                choose_pass = True
                        elif best_pass_val > 1.48 or (opp_close < 118.0 and best_pass_val > 1.12) or (is_bank_pass and best_pass_val > 1.22):
                            choose_pass = True

                    if in_shoot_zone and not choose_pass:
                        aim_x, aim_y = shot_x, shot_y
                        mode = "shoot"
                        if stam > 0.22 or is_bank_shot:
                            plan_tier_bits, plan_tier_mult = TIER_POW, m_pow
                        else:
                            plan_tier_bits, plan_tier_mult = TIER_STD, m_std
                    elif choose_pass:
                        aim_x, aim_y = pass_target_pt
                        mode = "pass"
                        plan_tier_bits, plan_tier_mult = pass_tier_bits, pass_tier_mult
                    elif in_def_relief_zone:
                        open_side = -1.0 if by >= 0.0 else 1.0
                        aim_x = bx + 420.0
                        aim_y = clamp(
                            by * 1.10 if abs(by) > 40.0 else open_side * 190.0,
                            -pitch_hh + 48.0,
                            pitch_hh - 48.0,
                        )
                        mode = "relief"
                        if stam > 0.84 and opp_close < 54.0 and m_kick < 6.4:
                            plan_tier_bits, plan_tier_mult = TIER_POW, m_pow
                        else:
                            plan_tier_bits, plan_tier_mult = TIER_STD, m_std
                    elif in_attack_corner:
                        slot_x = pitch_hw - 125.0
                        slot_y = -32.0 if by > 0.0 else 32.0
                        slot_dist = _hypot(slot_x - bx, slot_y - by)
                        soft_thr = 155.0 if m_kick >= 6.4 else 110.0
                        med_thr = 300.0 if m_kick >= 6.4 else 230.0
                        if lane_blocked_score(bx, by, slot_x, slot_y, opps, 20.0) > 0.44:
                            end_x = pitch_hw - br
                            cx, cy = compute_endwall_carom_point(bx, by, pitch_hw - 115.0, -44.0 if by > 0.0 else 44.0, end_x)
                            if abs(cy) > goal_hh + br + 5.0 and abs(cy) < pitch_hh - br - 8.0:
                                aim_x, aim_y = cx, cy
                                plan_tier_bits, plan_tier_mult = (TIER_MED, m_med) if m_kick >= 6.4 else (TIER_STD, m_std)
                            else:
                                aim_x, aim_y = slot_x, slot_y
                                plan_tier_bits, plan_tier_mult = (TIER_MED, m_med) if slot_dist < med_thr else (TIER_STD, m_std)
                        else:
                            aim_x, aim_y = slot_x, slot_y
                            if slot_dist < soft_thr:
                                plan_tier_bits, plan_tier_mult = TIER_SOFT, m_soft
                            elif slot_dist < med_thr:
                                plan_tier_bits, plan_tier_mult = TIER_MED, m_med
                            else:
                                plan_tier_bits, plan_tier_mult = TIER_STD, m_std
                        mode = "cutback"
                    elif 100.0 < bx < 500.0 and opp_close > 65.0 and lane_blocked_score(p_ix, p_iy, pitch_hw, 0.0, opps, 24.0) > 0.42:
                        top_b = lane_blocked_score(p_ix, p_iy, min(pitch_hw - 110.0, p_ix + 230.0), -145.0, opps, 25.0)
                        bot_b = lane_blocked_score(p_ix, p_iy, min(pitch_hw - 110.0, p_ix + 230.0), 145.0, opps, 25.0)
                        hs_sign = -1.0 if top_b <= bot_b else 1.0
                        aim_x = min(pitch_hw - 95.0, p_ix + 240.0)
                        aim_y = hs_sign * 145.0
                        mode = "carry"
                        plan_tier_bits, plan_tier_mult = TIER_STD, m_std
                    else:
                        aim_x = pitch_hw
                        aim_y = clamp(by * 0.55, -safe_goal_y, safe_goal_y)
                        mode = "carry"
                        plan_tier_bits, plan_tier_mult = TIER_STD, m_std

                if mode == "opp_kickoff":
                    tx = -128.0
                    ty = clamp(by * 0.5, -60.0, 60.0)
                    arrive_tau = 4.5
                    idle_r = 8.0
                else:
                    adx = aim_x - p_ix
                    ady = aim_y - p_iy
                    al = max(1e-6, _hypot(adx, ady))
                    aim_nx, aim_ny = adx / al, ady / al

                    plan_imp = eff_kick_impulse(m_kick, plan_tier_mult, stam)

                    if (not we_have_control) and bx < 220.0 and abs(by) > 60.0 and mode != "kickoff":
                        shadow_y = -0.18 if by > 0.0 else 0.18
                        sn_x = aim_nx
                        sn_y = aim_ny + shadow_y
                        sl = max(1e-4, _hypot(sn_x, sn_y))
                        ux, uy = sn_x / sl, sn_y / sl
                    else:
                        ux, uy = velocity_compensated_kick_dir(aim_nx, aim_ny, p_ivx, p_ivy, plan_imp)

                    strike_dist = pr + br * 0.70
                    app_x = p_ix - ux * strike_dist
                    app_y = p_iy - uy * strike_dist

                    behind_ball = (p_ix - px) * ux + (p_iy - py) * uy
                    perp_err = abs((px - p_ix) * (-uy) + (py - p_iy) * ux)

                    if behind_ball > -4.0:
                        if perp_err < 15.0 and dist_ball < 88.0:
                            tx, ty = p_ix + ux * 5.0, p_iy + uy * 5.0
                            arrive_tau = 1.9 if contested_race else 2.5
                        else:
                            tx, ty = app_x, app_y
                            arrive_tau = 2.5 if contested_race else 3.4
                    else:
                        side_sign = -1.0 if py < p_iy else 1.0
                        if abs(py - p_iy) < 8.0:
                            side_sign = -1.0 if p_iy > 0.0 else 1.0
                        arc_r = pr + br + 18.0
                        tx = p_ix - ux * (strike_dist + 12.0) - uy * (side_sign * arc_r)
                        ty = p_iy - uy * (strike_dist + 12.0) + ux * (side_sign * arc_r)
                        arrive_tau = 3.4

                    tx = clamp(tx, -pitch_hw - 35.0, pitch_hw + 35.0)
                    ty = clamp(ty, -pitch_hh - 25.0, pitch_hh + 25.0)

                    # Primary Precision Sprint Economy
                    if our_kickoff and stam > 0.78:
                        use_sprint = True
                    elif (best_opp_tti <= p_tti + 3) and (dist_ball < 145.0) and (not is_kickoff) and stam > 0.80:
                        use_sprint = True
                    elif we_have_control and bx > 370.0 and behind_ball > 0.0 and dist_ball < 85.0 and stam > 0.52 and (not lockdown_late):
                        use_sprint = True
                    elif (not we_have_control) and bx < -340.0 and dist_ball > 42.0 and stam > 0.70:
                        use_sprint = True

                    # --- Physics-Exact Attribute-Scaled 4-Tier Kick Execution ---
                    if can_kick and dist_ball > 1e-4:
                        nx = dx_ball / dist_ball
                        ny = dy_ball / dist_ball
                        urgent = (opp_close < 64.0) or (best_opp_tti <= p_tti + 2)

                        # 1. Direct Shot Check with POWER (1.30x) impulse!
                        shot_t_bits, shot_t_mult = (TIER_POW, m_pow) if stam > 0.22 else (TIER_STD, m_std)
                        pow_imp = eff_kick_impulse(m_kick, shot_t_mult, stam)
                        pvx_a = bvx + pow_imp * nx
                        pvy_a = bvy + pow_imp * ny
                        pv_mag = _hypot(pvx_a, pvy_a)
                        if mode != "pass" and mode != "kickoff" and (not lockdown_late) and not is_kick_own_goal_risk(bx, by, pvx_a, pvy_a, pitch_hw, pitch_hh, goal_hh):
                            hits_g, yg, tg = ray_crosses_x(bx, by, pvx_a, pvy_a, pitch_hw, pitch_hh, br, 68)
                            if hits_g and abs(yg) <= safe_goal_y + 1.2 and pvx_a > 1.45:
                                gk_spd_s = 0.65 + 0.35 * min(1.0, opp_gk[4])
                                pred_gk_y = clamp(
                                    opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[min(tg, 12)],
                                    -safe_goal_y,
                                    safe_goal_y,
                                )
                                gk_reach_t = REACH_RADIUS[min(tg, MAX_PRED_TICKS)] * 0.80 * gk_spd_s + 21.0
                                gk_gap = abs(yg - pred_gk_y)
                                unsaveable = (gk_gap > gk_reach_t) and (bx > (190.0 if m_kick >= 6.5 else 255.0))
                                close_rocket = (bx > 420.0 and pv_mag > 6.4) or (bx > 505.0 and pv_mag > 5.0)
                                rebound_setup = (
                                    (bx > 375.0)
                                    and (pv_mag >= 6.10)
                                    and (
                                        (box_attackers >= 2)
                                        or (box_attackers >= 1 and (yg * by <= 0.0) and gk_gap > gk_reach_t * 0.50)
                                    )
                                )
                                pressured_shot = (bx > 330.0) and (opp_close < 62.0) and (gk_gap > 34.0)
                                if sweeper_exposed or unsaveable or close_rocket or rebound_setup or pressured_shot:
                                    want_kick = True
                                    kick_tier = shot_t_bits

                        # 2. Planned Mode Execution
                        if not want_kick:
                            vx_a = bvx + plan_imp * nx
                            vy_a = bvy + plan_imp * ny
                            v_mag = _hypot(vx_a, vy_a)
                            if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                                cos_align = ((vx_a * aim_nx + vy_a * aim_ny) / v_mag) if v_mag > 1e-4 else 0.0

                                if opp_close < 42.0 and bspeed < 0.72 and vx_a > 0.65 and mode != "kickoff":
                                    want_kick = True
                                    kick_tier = TIER_SOFT if (bx > 380.0 and m_kick >= 6.4) else (TIER_MED if bx > 340.0 else TIER_STD)
                                elif v_mag > 1.0:
                                    if mode == "kickoff":
                                        if cos_align > 0.80:
                                            want_kick = True
                                            kick_tier = plan_tier_bits
                                    elif mode == "shoot" and is_bank_shot:
                                        if cos_align > 0.86 and vx_a > 1.8:
                                            want_kick = True
                                            kick_tier = TIER_POW if stam > 0.25 else TIER_STD
                                    elif mode == "pass":
                                        pass_thr = 0.80 if (urgent or cross_box_tapin) else (0.88 if is_bank_pass else 0.85)
                                        if cos_align > pass_thr:
                                            want_kick = True
                                            kick_tier = plan_tier_bits
                                    elif mode == "relief":
                                        if (cos_align > 0.78 and vx_a > 1.35) or (opp_close < 62.0 and vx_a > 1.1):
                                            want_kick = True
                                            kick_tier = plan_tier_bits
                                    elif mode == "cutback":
                                        if cos_align > 0.78:
                                            want_kick = True
                                            kick_tier = plan_tier_bits
                                    else:
                                        if opp_close < 76.0 and cos_align > 0.78 and vx_a > 0.85:
                                            want_kick = True
                                            kick_tier = TIER_MED if (m_kick >= 6.4 and bx > 180.0) else TIER_STD
                                        elif bx > 240.0 and cos_align > 0.90 and opp_close < 88.0 and vx_a > 1.7:
                                            want_kick = True
                                            kick_tier = TIER_MED if m_kick >= 6.4 else TIER_STD

            # =====================================================
            # ROLE 3: FIXO (0.184-SPRINT REST-DEFENSE INTERCEPTOR)
            # =====================================================
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                if is_kickoff:
                    tx = -225.0
                    ty = 0.0
                    arrive_tau = 6.5
                    idle_r = 12.0
                elif shot_threat:
                    tx = -pitch_hw + 96.0
                    ty = clamp(by * 0.35, -72.0, 72.0)
                    arrive_tau = 2.8
                    use_sprint = stam > 0.28
                elif f_tti <= 10 and f_tti <= best_opp_tti + 1 and bx < 160.0 and not (bx < -390.0 and abs(by) > 155.0):
                    tx = f_ix - 10.0
                    ty = f_iy
                    arrive_tau = 2.8
                    use_sprint = (best_opp_tti <= f_tti + 3) and (stam > 0.80)
                elif prim_beaten and f_tti <= 16 and bx < -120.0:
                    tx = f_ix - 18.0
                    ty = f_iy
                    arrive_tau = 3.0
                    use_sprint = stam > 0.52
                elif (not we_have_control) and bx < -255.0 and abs(by) > 160.0:
                    tx = clamp(bx - 92.0, -pitch_hw + 112.0, -230.0)
                    ty = clamp(by * 0.42, -92.0, 92.0)
                    arrive_tau = 4.0
                elif (not we_have_control) and (bx < -335.0 or opp_artillery_danger):
                    tx = clamp(bx - 95.0, -pitch_hw + 115.0, -240.0)
                    ty = clamp(by * 0.48, -90.0, 90.0)
                    arrive_tau = 4.2
                elif (not we_have_control) and danger_opp[0] < bx - 25.0 and danger_opp[0] < -75.0 and abs(danger_opp[1]) < 195.0:
                    tx = clamp(danger_opp[0] - 28.0, -pitch_hw + 125.0, 55.0)
                    ty = clamp(danger_opp[1] * 0.82, -145.0, 145.0)
                    arrive_tau = 4.4
                elif not we_have_control:
                    tx = clamp(bx * 0.62 + (-pitch_hw) * 0.38, -pitch_hw + 125.0, 55.0)
                    ty = clamp(by * 0.50, -135.0, 135.0)
                    arrive_tau = 4.5
                    use_sprint = (px > tx + 80.0) and (bx < -100.0) and (stam > 0.78)
                else:
                    tx = clamp(bx - 215.0, -pitch_hw + 140.0, fixo_off_cap)
                    ty = clamp(by * 0.40, -125.0, 125.0)
                    if we_have_control and bx > 165.0:
                        lurker_x = 1e9
                        lurker_y = 0.0
                        for ox, oy, _, _, _ in opps:
                            if ox < bx - 60.0 and ox < 175.0 and ox < lurker_x:
                                lurker_x = ox
                                lurker_y = oy
                        if lurker_x < 1e8:
                            tx = min(tx, max(-pitch_hw + 140.0, lurker_x - 32.0))
                            ty = clamp(ty * 0.55 + lurker_y * 0.45, -160.0, 160.0)
                    arrive_tau = 6.2
                    idle_r = 14.0 if stam < 0.92 else 4.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    f_bits, f_mult = TIER_STD, m_std
                    imp = eff_kick_impulse(m_kick, f_mult, stam)
                    vx_a = bvx + imp * nx
                    vy_a = bvy + imp * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2:
                            want_kick = True
                            kick_tier = TIER_POW if stam > 0.25 else TIER_STD
                        elif vx_a > 1.05 or (bx < -220.0 and vx_a > 0.65):
                            want_kick = True
                            kick_tier = f_bits

            # =====================================================
            # ROLES 4 & 5: TWIN ARTILLERY ALAS (7.2 CANNON POACHERS)
            # =====================================================
            else:
                is_top = (slot == ala_top)
                lane_sign = -1.0 if is_top else 1.0
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]
                ball_on_my_side = (by * lane_sign) >= 0.0

                ball_coming_to_me = (
                    attack_posture
                    and (w_tti <= 15)
                    and (w_tti <= best_opp_tti + 2)
                    and (bx > 100.0)
                    and (w_ix > 230.0)
                )

                if our_kickoff:
                    routine = mem.kickoff_routine
                    burst_top = (routine == 0) or (routine == 2 and match_id % 2 == 0)
                    burst_me = (is_top and burst_top) or ((not is_top) and (not burst_top))
                    tx = 120.0 if burst_me else -55.0
                    ty = lane_sign * (155.0 if burst_me else 130.0)
                    arrive_tau = 4.8
                    use_sprint = burst_me and (stam > 0.78)
                    idle_r = 8.0 if not burst_me else 2.0
                elif opp_kickoff:
                    tx = -165.0
                    ty = lane_sign * 115.0
                    arrive_tau = 5.0
                    idle_r = 10.0
                elif ball_coming_to_me:
                    one_y = -aim_corner_y if opp_gk[1] >= 0.0 else aim_corner_y
                    odx = pitch_hw - w_ix
                    ody = one_y - w_iy
                    ol = max(1e-6, _hypot(odx, ody))
                    one_imp = eff_kick_impulse(m_kick, m_pow if stam > 0.22 else m_std, stam)
                    oux, ouy = velocity_compensated_kick_dir(odx / ol, ody / ol, w_ivx, w_ivy, one_imp)
                    tx = w_ix - oux * (pr + br * 0.65)
                    ty = w_iy - ouy * (pr + br * 0.65)
                    arrive_tau = 2.5
                    use_sprint = stam > 0.48
                elif rebound_hunt:
                    if not ball_on_my_side:
                        tx = pitch_hw - 96.0
                        ty = lane_sign * 52.0
                    else:
                        tx = pitch_hw - 142.0
                        ty = lane_sign * 28.0
                    arrive_tau = 2.9
                    use_sprint = (_hypot(tx - px, ty - py) > 30.0) and (stam > 0.48)
                elif attack_posture:
                    if not ball_on_my_side:
                        if bx > 140.0:
                            tx = clamp(bx + 190.0, 435.0, pitch_hw - 86.0)
                            ty = lane_sign * clamp(96.0 - max(0.0, (bx - 215.0) * 0.20), 42.0, 98.0)
                        else:
                            tx = clamp(bx + 295.0, 15.0, pitch_hw - 88.0)
                            ty = lane_sign * 140.0
                            if in_transition and stam > 0.68 and _hypot(tx - px, ty - py) > 65.0:
                                use_sprint = True
                        idle_r = 12.0 if (stam < 0.92 and not use_sprint) else 2.0
                    else:
                        if high_terr_screen and not in_attack_corner:
                            # Asymmetric Rest-Defense Counter-Screen against deep blocks!
                            tx = clamp(bx - 160.0, 190.0, 355.0)
                            ty = lane_sign * 95.0
                            idle_r = 12.0 if stam < 0.92 else 2.0
                        elif in_attack_corner:
                            tx = pitch_hw - 148.0
                            ty = -lane_sign * 22.0
                            use_sprint = (_hypot(tx - px, ty - py) > 50.0) and (stam > 0.76)
                        elif bx > 350.0:
                            tx = clamp(bx - 38.0, 380.0, pitch_hw - 152.0)
                            ty = lane_sign * 74.0
                            idle_r = 12.0 if stam < 0.92 else 2.0
                        else:
                            tx = clamp(bx + 98.0, -205.0, pitch_hw - 150.0)
                            ty = lane_sign * 190.0
                            idle_r = 12.0 if stam < 0.92 else 2.0
                    arrive_tau = 5.4
                else:
                    if ball_on_my_side:
                        if trap_active:
                            tx = clamp(bx - 52.0, -pitch_hw + 165.0, 195.0)
                            ty = clamp(by - lane_sign * 42.0, -pitch_hh + 48.0, pitch_hh - 48.0)
                            arrive_tau = 4.2
                        else:
                            tx = clamp(bx - 110.0, -pitch_hw + 180.0, 220.0)
                            ty = clamp(by * 0.72 + lane_sign * 38.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                            arrive_tau = 6.0
                            idle_r = 12.0 if stam < 0.92 else 2.0
                    else:
                        if far_post_threat is not None and (far_post_threat[1] * lane_sign) > 0.0:
                            tx = clamp(far_post_threat[0] - 26.0, -pitch_hw + 125.0, -140.0)
                            ty = clamp(far_post_threat[1] * 0.85, -goal_hh - 40.0, goal_hh + 40.0)
                            arrive_tau = 4.4
                            use_sprint = (_hypot(tx - px, ty - py) > 48.0) and (stam > 0.74)
                        elif bx < -180.0:
                            tx = clamp(bx + 245.0, -230.0, 175.0)
                            ty = lane_sign * (82.0 if lockdown_late else 116.0)
                            arrive_tau = 6.2
                            idle_r = 14.0 if stam < 0.90 else 3.0
                        else:
                            tx = clamp(bx - 75.0, -pitch_hw + 205.0, 235.0)
                            ty = lane_sign * (76.0 if lockdown_late else 92.0)
                            arrive_tau = 6.2
                            idle_r = 12.0 if stam < 0.90 else 3.0

                # Opportunistic 9.36 POWER one-timer finish / SOFT third-man layoff / counter clear
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    ala_shot_bits, ala_shot_mult = (TIER_POW, m_pow) if stam > 0.30 else (TIER_STD, m_std)
                    pow_imp = eff_kick_impulse(m_kick, ala_shot_mult, stam)
                    vx_a = bvx + pow_imp * nx
                    vy_a = bvy + pow_imp * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                        if hits_goal and abs(y_goal) <= safe_goal_y + 3.0 and vx_a > 1.1:
                            want_kick = True
                            kick_tier = ala_shot_bits
                        elif bx > 430.0:
                            other_ala = ala_bot if is_top else ala_top
                            if other_ala != -1:
                                omx, omy = mates[other_ala][0], mates[other_ala][1]
                                if omx > 450.0 and abs(omy - opp_gk[1]) > 48.0:
                                    ldx, ldy = omx - bx, omy - by
                                    ld = _hypot(ldx, ldy)
                                    s_thr = 155.0 if m_kick >= 6.4 else 110.0
                                    m_thr = 290.0 if m_kick >= 6.4 else 225.0
                                    l_bits, l_mult = (TIER_SOFT, m_soft) if ld < s_thr else ((TIER_MED, m_med) if ld < m_thr else (TIER_STD, m_std))
                                    l_imp = eff_kick_impulse(m_kick, l_mult, stam)
                                    lvx = bvx + l_imp * nx
                                    lvy = bvy + l_imp * ny
                                    lvm = _hypot(lvx, lvy)
                                    if 55.0 < ld < 310.0 and lvm > 1.2:
                                        if (lvx * ldx + lvy * ldy) / (lvm * ld) > 0.87:
                                            want_kick = True
                                            kick_tier = l_bits
                        elif vx_a > 1.35 and bx < -120.0:
                            want_kick = True
                            kick_tier = TIER_MED if m_kick >= 6.4 else TIER_STD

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
                        sd = _sqrt(sd2)
                        push = (min_sep - sd) * 1.1
                        sep_x += (sdx / sd) * push
                        sep_y += (sdy / sd) * push
                tx += sep_x
                ty += sep_y

            bits = steer_to_point(
                px, py, pvx, pvy, tx, ty,
                stam_ratio=stam,
                use_sprint=use_sprint,
                idle_radius=idle_r,
                arrive_tau=arrive_tau,
                cruise_accel=c_acc,
                sprint_mult=s_mul,
            )
            if want_kick:
                bits = (bits & ~SPRINT) | KICK | kick_tier

            if team == 1:
                bits = mirror_bits_x(bits)

            out[slot] = bits

        return out


def main() -> None:
    gc.disable()
    bot = BilliardsPrimeBot()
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
            stdout.write(dumps(resp, separators=(",", ":")) + "\n")
            stdout.flush()
        elif mtype == "reset_matches":
            bot.on_reset_matches(msg)
        elif mtype == "step_batch":
            act = bot.act_for_match
            actions = [
                {"matchId": st["matchId"], "inputs": act(st)}
                for st in msg["states"]
            ]
            stdout.write(
                dumps({"type": "act_batch", "batchSeq": msg["batchSeq"], "actions": actions}, separators=(",", ":")) + "\n"
            )
            stdout.flush()
        elif mtype == "shutdown":
            break


if __name__ == "__main__":
    main()
