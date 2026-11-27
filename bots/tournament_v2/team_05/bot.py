#!/usr/bin/env python3
"""
BayerRheingold05 (team_05 — tournament_v2) — Pure Heuristic 5v5 HaxBall Bot.

Tactical Philosophy (Xabi Alonso Bayer Leverkusen 3-2-5 & Futsal 1-2-1):
  1. Ironclad Restverteidigung (Rest-Defense):
     - Hard-capped Fixo pivot (x <= 145) + conditional Gegenpress (only when no
       opponent lurker is behind) + anti-board slot guard against wall caroms.
     - Angle-bisecting Goleiro with Cholismo-proof depth caps (<= 52 deep, <= 82
       midfield), 58-tick wall-bounce shot interception, and lane-verified wide
       distribution to break sustained deep pins.
  2. Half-Space Asymmetric Overload & Low-Block Dismantling:
     - Ball-side Ala (Grimaldo/Wirtz) underlaps into the half-space, drops to the
       penalty spot for cutbacks, and executes two-touch third-man layoffs to the
       far-post runner when its own direct shot is blocked.
     - Weak-side Ala (Frimpong) pins the backline high, crashes the far post
       (segundo palo) for velocity-compensated one-timers, and poaches GK parries.
     - Restitution-exact 1-bounce sidewall bank-pass solver (0.5 restitution) to
       bypass touchline pressing traps and compact central blocks.
     - Deliberate rebound-generation shots when poachers are inside the box, plus
       anti-sweeper-keeper early punishment and scoreline/clock game management.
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

# Physics constants (matching huge stadium)
PLAYER_ACCEL = 0.1
PLAYER_DAMPING = 0.96
BALL_DAMPING = 0.99
BALL_WALL_RESTITUTION = 0.5
KICK_STRENGTH = 5.0
GOALPOST_RADIUS = 8.0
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

# Precomputed player kinematics tables for t = 0..58 ticks
MAX_PRED_TICKS = 58
DRIFT_FACTOR = [0.0] * (MAX_PRED_TICKS + 1)
REACH_RADIUS = [0.0] * (MAX_PRED_TICKS + 1)
_d = 1.0
for _t in range(1, MAX_PRED_TICKS + 1):
    _d *= PLAYER_DAMPING
    DRIFT_FACTOR[_t] = (1.0 - _d) / (1.0 - PLAYER_DAMPING) * PLAYER_DAMPING
    REACH_RADIUS[_t] = MAX_PLAYER_SPEED * (_t - (1.0 - _d) / (1.0 - PLAYER_DAMPING))

# Shot target Y fractions across safe goal mouth
SHOT_Y_FRACS = (-0.97, -0.70, -0.34, 0.0, 0.34, 0.70, 0.97)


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


def steer_to_point(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    arrive_tau: float = 8.0,
    max_speed: float = 2.48,
) -> int:
    """Physics-exact 1-step velocity-matching 8-way steering controller."""
    dx = tx - px
    dy = ty - py
    dist = math.hypot(dx, dy)
    if dist < 1.3 and (pvx * pvx + pvy * pvy) < 0.025:
        return NONE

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
    for bits, ax, ay in MOVE_DIRS:
        nvx = (pvx + ax * PLAYER_ACCEL) * PLAYER_DAMPING
        nvy = (pvy + ay * PLAYER_ACCEL) * PLAYER_DAMPING
        ex = nvx - vdx
        ey = nvy - vdy
        err = ex * ex + ey * ey
        if err < best_err:
            best_err = err
            best_bits = bits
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
) -> tuple[int, float, float, float, float]:
    """Earliest tick t in [0..MAX_PRED_TICKS] where player can reach traj[t]."""
    n = len(traj)
    b0x, b0y, b0vx, b0vy = traj[0]
    if (b0x - px) ** 2 + (b0y - py) ** 2 <= reach_bonus * reach_bonus:
        return 0, b0x, b0y, b0vx, b0vy

    for t in range(2, n, 2):
        bx, by, bvx, bvy = traj[t]
        df = DRIFT_FACTOR[t]
        ex = bx - (px + pvx * df)
        ey = by - (py + pvy * df)
        r = REACH_RADIUS[t] + reach_bonus
        if ex * ex + ey * ey <= r * r:
            tm = t - 1
            bmx, bmy, bmvx, bmvy = traj[tm]
            dfm = DRIFT_FACTOR[tm]
            emx = bmx - (px + pvx * dfm)
            emy = bmy - (py + pvy * dfm)
            rm = REACH_RADIUS[tm] + reach_bonus
            if emx * emx + emy * emy <= rm * rm:
                return tm, bmx, bmy, bmvx, bmvy
            return t, bx, by, bvx, bvy

    last_x, last_y, last_vx, last_vy = traj[-1]
    dist = math.hypot(last_x - px, last_y - py)
    est = int(dist / 2.25) + 4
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
    opps: list[tuple[float, float, float, float]],
    corridor_r: float = 24.0,
) -> float:
    """Return blockage score (0.0 = wide open, >= 1.0 = blocked). Inlined for speed."""
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 1e-8:
        return 0.0
    inv_len_sq = 1.0 / ab_len_sq
    block = 0.0
    for ox, oy, ovx, ovy in opps:
        pox = ox + ovx * 4.5
        poy = oy + ovy * 4.5
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_len_sq
        if 0.04 < t < 0.98:
            cx = ax + abx * t
            cy = ay + aby * t
            d2 = (pox - cx) ** 2 + (poy - cy) ** 2
            eff_r = corridor_r + t * 22.0
            if d2 < eff_r * eff_r:
                block += 1.0 - math.sqrt(d2) / eff_r
    return block


def find_bank_pass_point(
    bx: float,
    by: float,
    tx: float,
    ty: float,
    pitch_hh: float,
    br: float,
    opps: list[tuple[float, float, float, float]],
) -> tuple[float, float, float] | None:
    """Solve exact 1-bounce sidewall bank pass accounting for BALL_WALL_RESTITUTION = 0.5.
    Returns (wall_x, wall_y, total_blk) or None if blocked.
    """
    if tx <= bx + 45.0:
        return None
    max_y = pitch_hh - br
    # Pick nearer sidewall (or both if central)
    wall_y = max_y if (by + ty) >= 0.0 else -max_y
    d1 = abs(wall_y - by)
    d2 = abs(wall_y - ty)
    if d1 < 18.0 or d2 < 18.0:
        return None
    # With restitution r = 0.5, vy_after = 0.5 * vy_before, so time after bounce is 2x per unit y
    frac = d1 / (d1 + 2.0 * d2)
    wall_x = bx + (tx - bx) * frac
    blk1 = lane_blocked_score(bx, by, wall_x, wall_y, opps, 21.0)
    if blk1 >= 0.45:
        return None
    blk2 = lane_blocked_score(wall_x, wall_y, tx, ty, opps, 21.0)
    total_blk = blk1 + blk2 * 0.85
    if total_blk >= 0.58:
        return None
    return wall_x, wall_y, total_blk


def velocity_compensated_kick_dir(
    aim_nx: float,
    aim_ny: float,
    bvx: float,
    bvy: float,
) -> tuple[float, float]:
    """Compute exact unit kick normal u so (bvel + KICK_STRENGTH * u) aligns with (aim_nx, aim_ny)."""
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny

    u_perp_x = -v_perp_x / KICK_STRENGTH
    u_perp_y = -v_perp_y / KICK_STRENGTH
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
    contested: bool = False,
    cover_shadow_y: float = 0.0,
) -> tuple[float, float, float, float, float]:
    """Compute velocity-compensated approach point (tx, ty, arrive_tau, aim_nx, aim_ny)."""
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
        strike_nx, strike_ny = velocity_compensated_kick_dir(aim_nx, aim_ny, ivx, ivy)

    strike_dist = pr + br * 0.70
    app_x = ix - strike_nx * strike_dist
    app_y = iy - strike_ny * strike_dist

    behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
    perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

    if behind_ball > -4.0:
        if perp_err < 14.5 and dist_ball < 85.0:
            if contested:
                return ix + strike_nx * 4.0, iy + strike_ny * 4.0, 2.0, aim_nx, aim_ny
            return ix + strike_nx * 2.5, iy + strike_ny * 2.5, 2.7, aim_nx, aim_ny
        return app_x, app_y, (2.6 if contested else 3.5), aim_nx, aim_ny
    else:
        side_sign = -1.0 if py < iy else 1.0
        if abs(py - iy) < 8.0:
            side_sign = -1.0 if iy > 0.0 else 1.0
        arc_r = pr + br + 18.0
        tx = ix - strike_nx * (strike_dist + 12.0) - strike_ny * (side_sign * arc_r)
        ty = iy - strike_ny * (strike_dist + 12.0) + strike_nx * (side_sign * arc_r)
        return tx, ty, (3.4 if contested else 3.9), aim_nx, aim_ny


def evaluate_best_shot(
    bx: float,
    by: float,
    bvx: float,
    opps: list[tuple[float, float, float, float]],
    opp_gk: tuple[float, float, float, float],
    pitch_hw: float,
    aim_corner_y: float,
) -> tuple[float, float, float]:
    """Scan 7 goal-mouth targets accounting for momentum-stacked shot speed.
    Returns (best_y, best_block_score, gk_margin_px).
    """
    best_y = 0.0
    best_cost = 1e9
    best_blk = 1e9
    best_gk_margin = 0.0
    gk_x, gk_y, _, gk_vy = opp_gk
    dx_g = max(1.0, pitch_hw - bx)

    eff_speed = clamp(4.7 + max(0.0, bvx) * 0.78, 4.5, 6.8)
    est_t = clamp((gk_x - bx) / eff_speed, 3.0, float(MAX_PRED_TICKS))
    gk_pred_y = clamp(gk_y + gk_vy * min(est_t, 8.0), -100.0, 100.0)
    gk_reach = REACH_RADIUS[int(min(est_t, MAX_PRED_TICKS))] * 0.52 + 23.0

    for frac in SHOT_Y_FRACS:
        ty = frac * aim_corner_y
        blk = lane_blocked_score(bx, by, pitch_hw, ty, opps, 23.0)
        frac_gk = clamp((gk_x - bx) / dx_g, 0.0, 1.0)
        line_y_at_gk = by + (ty - by) * frac_gk
        gk_dist = abs(line_y_at_gk - gk_pred_y)
        margin = gk_dist - gk_reach
        gk_pen = max(0.0, (gk_reach + 18.0 - gk_dist) / (gk_reach + 18.0)) * 1.10
        corner_bonus = -0.12 * abs(frac)
        cost = blk + gk_pen + corner_bonus
        if cost < best_cost:
            best_cost = cost
            best_y = ty
            best_blk = blk
            best_gk_margin = margin
    return best_y, best_blk, best_gk_margin


def fast_open_goal_y(
    ix: float,
    iy: float,
    opps: list[tuple[float, float, float, float]],
    opp_gk: tuple[float, float, float, float],
    pitch_hw: float,
    aim_corner_y: float,
) -> tuple[float, float]:
    """Fast 3-point open-corner scanner from an Ala's actual intercept point (ix, iy).
    Returns (best_y, best_blk).
    """
    gk_y = opp_gk[1]
    best_y = -aim_corner_y if gk_y >= 0.0 else aim_corner_y
    best_cost = 1e9
    best_blk = 1.0
    for ty in (-aim_corner_y, 0.0, aim_corner_y):
        blk = lane_blocked_score(ix, iy, pitch_hw, ty, opps, 22.0)
        gk_pen = max(0.0, 90.0 - abs(ty - gk_y)) * 0.010
        corner_bonus = -0.10 if ty != 0.0 else 0.0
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
    """Futsal angle-cutting Goleiro positioning with Cholismo-proof depth caps & near-post seal."""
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

    ball_dist = math.hypot(bx - (-pitch_hw), by)
    if bx < -280.0:
        depth = clamp(22.0 + (ball_dist - 110.0) * 0.08, 19.0, 52.0)
    else:
        depth = clamp(34.0 + (ball_dist - 240.0) * 0.06, 28.0, 78.0)
    # Fast-shot retreat so we never get lobbed/chipped off the line
    if bvx < -1.8:
        depth = min(depth, 24.0)
    target_x = -pitch_hw + depth

    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    lead_y = bvy * (5.6 if bvx < -0.5 else 3.5)
    target_y = clamp(target_y + lead_y, -goal_hh + 16.0, goal_hh - 16.0)
    return target_x, target_y


class MatchMemory:
    """Per-match lightweight role hysteresis & possession tracking."""

    __slots__ = ("gk_slot", "primary_slot", "fixo_slot", "last_tick", "had_control_ticks")

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.fixo_slot: int = 2
        self.last_tick: int = -1
        self.had_control_ticks: int = 0


class BayerRheingold05Bot:
    def __init__(self) -> None:
        self.team: int = 0
        self.team_size: int = 5
        self.pitch_hw: float = 750.0
        self.pitch_hh: float = 320.0
        self.goal_hh: float = 105.0
        self.kick_margin: float = 4.0
        self.memories: dict[int, MatchMemory] = {}

    def on_init(self, msg: dict) -> dict:
        self.team = int(msg["team"])
        self.team_size = int(msg["teamSize"])
        self.pitch_hw = float(msg["pitchHalfWidth"])
        self.pitch_hh = float(msg.get("pitchHalfHeight", 320.0))
        self.goal_hh = float(msg["goalHalfHeight"])
        self.kick_margin = float(msg["kickMargin"])
        self.memories.clear()
        return {"type": "ready", "teamName": "BayerRheingold05"}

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
        chase_late = (score_diff <= -1) and (tick > 4800)

        # Canonical coordinates: attack +X, own goal at -pitch_hw, opp goal at +pitch_hw
        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.5  # 85.5
        aim_corner_y = goal_hh - GOALPOST_RADIUS - br - 6.0  # 81.0

        players = state["players"]
        own_base = 0 if team == 0 else team_size
        opp_base = team_size if team == 0 else 0

        mates: list[tuple[float, float, float, float, float, int]] = []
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
                )
            )

        opps: list[tuple[float, float, float, float]] = []
        for i in range(team_size):
            p = players[opp_base + i]
            opps.append(
                (
                    p["x"] * attack_dir,
                    p["y"],
                    p["vx"] * attack_dir,
                    p["vy"],
                )
            )

        traj = predict_ball_trajectory(bx, by, bvx, bvy, br, pitch_hw, pitch_hh, goal_hh, MAX_PRED_TICKS)
        mate_tti = [compute_tti(m[0], m[1], m[2], m[3], traj, m[4] + br + 2.0) for m in mates]
        opp_tti = [compute_tti(o[0], o[1], o[2], o[3], traj, 15.0 + br + 2.0) for o in opps]
        best_opp_tti = min((t[0] for t in opp_tti), default=99)
        best_mate_tti = min((t[0] for t in mate_tti), default=99)
        we_have_control = best_mate_tti <= best_opp_tti + 2

        # Track Gegenpress window (32 ticks after losing possession)
        if we_have_control:
            mem.had_control_ticks = 32
        elif mem.had_control_ticks > 0:
            mem.had_control_ticks -= 1

        opp_gk = min(opps, key=lambda o: (o[0] - pitch_hw) ** 2 + o[1] ** 2)
        opp_gk_off_line = opp_gk[0] < pitch_hw - 122.0
        opp_gk_rushing = opp_gk[0] < pitch_hw - 105.0

        # Detect incoming shot on our goal
        shot_threat = False
        shot_t = 99
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= -pitch_hw + 42.0 and tvx_b < -0.16 and abs(ty_b) <= goal_hh + 34.0:
                shot_threat = True
                shot_t = t
                break

        attack_shot_live = (bvx > 1.65) and (bx > 310.0) and (abs(by) < goal_hh + 130.0)
        is_kickoff = (abs(bx) < 1.5 and abs(by) < 1.5 and (bvx * bvx + bvy * bvy) < 0.01)
        in_attack_corner = (bx > pitch_hw - 185.0) and (abs(by) > goal_hh + 6.0)
        ko_sign = 1.0 if ((match_id + score_sum) & 1) == 0 else -1.0
        opp_ball_dist = min((math.hypot(ox - bx, oy - by) for ox, oy, _, _ in opps), default=999.0)

        # =====================================================================
        # DYNAMIC ROLE ASSIGNMENT (Futsal 1-2-1 + Werkself Asymmetric 3-2-5)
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
                sc -= 2.6
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        fixo_cap_x = 80.0 if protect_lead else (230.0 if chase_late else 115.0)
        fixo_slot = -1
        if others:
            fixo_ax = clamp(bx - 225.0, -pitch_hw + 145.0, fixo_cap_x)
            fixo_ay = clamp(by * 0.42, -135.0, 135.0)
            best_f_sc = 1e18
            for i in others:
                sc = math.hypot(mates[i][0] - fixo_ax, mates[i][1] - fixo_ay)
                if i == mem.fixo_slot:
                    sc -= 50.0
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

        # Conditional Gegenpress: only press if not protecting a lead and no opp lurker behind Fixo
        fixo_x_now = mates[fixo_slot][0] if fixo_slot != -1 else -300.0
        opp_lurking_behind = any(ox < fixo_x_now - 35.0 and ox < 60.0 for ox, _, _, _ in opps)
        gegenpress_active = (
            (not we_have_control)
            and (not protect_lead)
            and (not opp_lurking_behind)
            and (mem.had_control_ticks > 0)
            and (bx > -90.0)
        )

        # Count attackers already pinned inside the opponent's box for rebound-shot logic
        box_poachers = 0
        for s_idx in (ala_overload, ala_crasher):
            if s_idx != -1 and mates[s_idx][0] > 475.0 and abs(mates[s_idx][1]) < goal_hh + 80.0:
                box_poachers += 1

        # =====================================================================
        # SHOT & PASS / CUTBACK / WALL-BANK EVALUATION
        # =====================================================================
        best_shot_y, best_shot_blk, best_gk_margin = evaluate_best_shot(
            bx, by, bvx, opps, opp_gk, pitch_hw, aim_corner_y
        )

        pass_target_slot = -1
        pass_target_pt = (pitch_hw, best_shot_y)
        best_pass_val = 0.0
        is_cutback_or_tapin = False

        if bx > -pitch_hw * 0.72:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _ = mates[i]
                min_dx = -205.0 if in_attack_corner else (-50.0 if bx > 390.0 else 35.0)
                if mx < bx + min_dx:
                    continue
                raw_dist = math.hypot(mx - bx, my - by)
                if raw_dist < 85.0 or raw_dist > 610.0:
                    continue

                t_lead = clamp(raw_dist / 4.7, 2.8, 14.0)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 35.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 35.0, pitch_hh - 35.0)

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps, 23.0)
                aim_pt_x, aim_pt_y = lead_x, lead_y
                used_bank = False
                if blk >= 0.54:
                    # Try exact 1-bounce sidewall bank pass around pressing defender!
                    bank = find_bank_pass_point(bx, by, lead_x, lead_y, pitch_hh, br, opps)
                    if bank is None:
                        continue
                    aim_pt_x, aim_pt_y, blk = bank
                    used_bank = True

                # Fast 3-ray goal openness check for pass receivers (2x faster than 7-ray scan)
                gb_top = lane_blocked_score(lead_x, lead_y, pitch_hw, -aim_corner_y, opps, 23.0)
                gb_bot = lane_blocked_score(lead_x, lead_y, pitch_hw, aim_corner_y, opps, 23.0)
                gb_mid = lane_blocked_score(lead_x, lead_y, pitch_hw, 0.0, opps, 23.0)
                rec_shot_blk = gb_top if gb_top < gb_bot else gb_bot
                if gb_mid < rec_shot_blk:
                    rec_shot_blk = gb_mid
                rec_gk_far = max(abs(-aim_corner_y - opp_gk[1]), abs(aim_corner_y - opp_gk[1]))
                rec_opp_dist = min(
                    (math.hypot(ox - lead_x, oy - lead_y) for ox, oy, _, _ in opps),
                    default=999.0,
                )

                val = (lead_x - bx) * 0.011 - blk * 2.45 - rec_shot_blk * 1.0
                if used_bank:
                    val -= 0.25  # slight preference for crisp direct passes when both open
                if rec_opp_dist > 95.0:
                    val += 0.55
                # Fast-break vertical counter-attack switch
                if bx < 220.0 and (lead_x - bx) > 125.0 and blk < 0.34 and rec_opp_dist > 90.0:
                    val += 1.50
                # Low-block diagonal accordion switch across the shifting defense
                if bx > 200.0 and abs(lead_y - by) > 125.0 and blk < 0.38 and rec_shot_blk < 0.48:
                    val += 0.95
                # True cross-face-of-goal GK-displacement square ball (forces GK across y=0)
                if bx > 320.0 and lead_x > 380.0 and (lead_y * by < -1500.0) and abs(lead_y) < goal_hh + 35.0:
                    val += 1.15
                # Rushing sweeper-keeper punishment: square across the opposite post
                if opp_gk_rushing and lead_x > 300.0 and abs(lead_y - opp_gk[1]) > 55.0:
                    val += 1.40

                tapin = False
                if in_attack_corner and lead_x > pitch_hw - 295.0 and abs(lead_y) < goal_hh + 48.0:
                    val += 4.6
                    tapin = True
                elif (
                    lead_x > 360.0
                    and abs(lead_y) < goal_hh + 40.0
                    and abs(lead_y - opp_gk[1]) > 52.0
                    and rec_shot_blk < 0.56
                ):
                    val += 3.9 + (0.75 if rec_gk_far > 95.0 else 0.0)
                    tapin = True
                elif lead_x > 240.0 and abs(lead_y) < goal_hh + 85.0 and rec_shot_blk < 0.45:
                    val += 1.85

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = (aim_pt_x, aim_pt_y)
                    is_cutback_or_tapin = tapin

        # =====================================================================
        # PER-PLAYER ACTION COMPUTATION
        # =====================================================================
        out: list[int] = [NONE] * team_size

        for slot in range(team_size):
            px, py, pvx, pvy, pr, kick_cd = mates[slot]
            kick_range = pr + br + kick_margin
            dx_ball = bx - px
            dy_ball = by - py
            dist_ball = math.hypot(dx_ball, dy_ball)
            can_kick = (dist_ball <= kick_range) and (kick_cd == 0)

            tx, ty = px, py
            arrive_tau = 8.0
            want_kick = False

            # -----------------------------------------------------------------
            # ROLE 1: GOLEIRO (ANGLE-BISECTING SWEEPER-KEEPER + LANE DISTRIBUTION)
            # -----------------------------------------------------------------
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, gk_ivx, gk_ivy = mate_tti[slot]
                in_box = (bx < -pitch_hw + 225.0) and (abs(by) < goal_hh + 78.0)
                gk_is_fastest = (gk_tti <= best_mate_tti + 1) and (gk_tti <= best_opp_tti + 2)

                if shot_threat:
                    save_t = max(1, min(shot_t, gk_tti))
                    sx, sy, _, _ = traj[min(save_t, len(traj) - 1)]
                    tx = clamp(sx - 6.0, -pitch_hw + 16.0, -pitch_hw + 142.0)
                    ty = clamp(sy, -goal_hh + 14.0, goal_hh - 14.0)
                    arrive_tau = 2.7
                elif in_box and gk_is_fastest and bx < -pitch_hw + 185.0:
                    tx = clamp(gk_ix - 12.0, -pitch_hw + 14.0, -pitch_hw + 185.0)
                    ty = clamp(gk_iy, -pitch_hh + 25.0, pitch_hh - 25.0)
                    arrive_tau = 3.2
                else:
                    tx, ty = gk_angle_bisector_pos(bx, by, bvx, bvy, pitch_hw, goal_hh)
                    arrive_tau = 5.6

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.85:
                        want_kick = True

            # -----------------------------------------------------------------
            # ROLE 2: PRIMARY (BALL-WINNER / CARRIER / CLINICAL FINISHER)
            # -----------------------------------------------------------------
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = opp_ball_dist
                contested_race = best_opp_tti <= p_tti + 5

                in_def_danger = (bx < -pitch_hw * 0.42) and (best_opp_tti <= p_tti + 10)
                shoot_min_x = 0.0 if opp_gk_off_line else 265.0
                in_shoot_zone = (bx > shoot_min_x) and (abs(by) < goal_hh + 155.0) and (not in_attack_corner)
                near_sideline = abs(by) > pitch_hh - 72.0
                want_dribble = False
                pass_chosen = False

                if is_kickoff:
                    aim_x, aim_y = pitch_hw * 0.62, ko_sign * 115.0
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 100.0:
                        aim_x, aim_y = pass_target_pt
                        pass_chosen = True
                    else:
                        clear_y = clamp(
                            by * 1.15 if abs(by) > 35.0 else (180.0 if by >= 0.0 else -180.0),
                            -pitch_hh + 50.0,
                            pitch_hh - 50.0,
                        )
                        aim_x, aim_y = bx + 420.0, clear_y
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                        pass_chosen = True
                    else:
                        aim_x = pitch_hw - 125.0
                        aim_y = -34.0 if by > 0.0 else 34.0
                elif in_shoot_zone:
                    aim_x, aim_y = pitch_hw, best_shot_y
                    if (
                        pass_target_slot != -1
                        and is_cutback_or_tapin
                        and not (bx > 530.0 and best_shot_blk < 0.25 and best_gk_margin > 10.0)
                    ):
                        aim_x, aim_y = pass_target_pt
                        pass_chosen = True
                    elif (
                        best_shot_blk > 0.45
                        and pass_target_slot != -1
                        and best_pass_val > 1.08
                        and not (bx > 475.0 and box_poachers >= 2)
                    ):
                        aim_x, aim_y = pass_target_pt
                        pass_chosen = True
                    elif bx < 375.0 and opp_close > 88.0 and best_gk_margin < 8.0 and not opp_gk_off_line:
                        want_dribble = True
                        aim_x = pitch_hw - 130.0
                        aim_y = clamp(by * 0.60, -100.0, 100.0)
                elif pass_target_slot != -1 and bx > -300.0 and (opp_close < 135.0 or best_pass_val > 1.38):
                    aim_x, aim_y = pass_target_pt
                    pass_chosen = True
                elif near_sideline and opp_close < 85.0 and bx > -180.0 and bx < 360.0:
                    wall_y = pitch_hh if by > 0.0 else -pitch_hh
                    aim_x = clamp(bx + 165.0, -80.0, 480.0)
                    aim_y = wall_y
                else:
                    if opp_close > 86.0 and bx < 340.0:
                        want_dribble = True
                    hs_y = clamp(by * 0.72, -145.0, 145.0)
                    aim_x, aim_y = pitch_hw, hs_y if bx < 220.0 else best_shot_y

                cover_shadow_y = 0.0
                if (not we_have_control) and bx < 220.0 and abs(by) > 60.0:
                    cover_shadow_y = -0.18 if by > 0.0 else 0.18

                tx, ty, arrive_tau, aim_nx, aim_ny = approach_ball_for_strike(
                    px,
                    py,
                    pr,
                    br,
                    ix,
                    iy,
                    ivx,
                    ivy,
                    aim_x,
                    aim_y,
                    dist_ball,
                    contested=contested_race,
                    cover_shadow_y=cover_shadow_y,
                )
                tx = clamp(tx, -pitch_hw - 35.0, pitch_hw + 35.0)
                ty = clamp(ty, -pitch_hh - 25.0, pitch_hh + 25.0)

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    v_mag = math.hypot(vx_a, vy_a)

                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        # 1. High-xG Shot + Anti-Sweeper-Keeper + Close-Box Rebound Shot
                        hits_goal, y_goal, t_goal = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 70)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.5:
                            gk_pred_y = clamp(opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[min(t_goal, 12)], -100.0, 100.0)
                            gk_dist = abs(y_goal - gk_pred_y)
                            gk_reach = REACH_RADIUS[min(t_goal, MAX_PRED_TICKS)] * 0.46 + 21.0
                            sweeper_exposed = (
                                opp_gk_off_line
                                and bx > 0.0
                                and lane_blocked_score(bx, by, pitch_hw, y_goal, [opp_gk], 24.0) < 0.25
                            )
                            rebound_shot = (
                                bx > (385.0 if chase_late else 425.0)
                                and box_poachers >= 1
                                and v_mag >= 4.7
                                and gk_dist > 22.0
                            )
                            if (
                                gk_dist > gk_reach
                                or sweeper_exposed
                                or rebound_shot
                                or (bx > 445.0 and gk_dist > 25.0)
                                or (bx > 415.0 and v_mag > 5.65 and gk_dist > 30.0)
                                or (bx > 350.0 and opp_close < 66.0 and gk_dist > 31.0)
                                or (v_mag > 6.05 and bx > 330.0 and gk_dist > 35.0)
                            ):
                                want_kick = True

                        # 2. Defensive emergency clear
                        if not want_kick and in_def_danger and vx_a > 1.10:
                            want_kick = True

                        # 3. Scrum / wall-pin pop-out
                        if (
                            not want_kick
                            and opp_close < 43.0
                            and (bvx * bvx + bvy * bvy) < 0.55
                            and vx_a > 0.65
                        ):
                            want_kick = True

                        # 4. Pressure-Adaptive Pass / Cutback / Kickoff / Progressive Drive
                        if not want_kick and v_mag > 1.0:
                            cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                            pass_align_req = 0.80 if opp_close < 68.0 else 0.86
                            if in_attack_corner and cos_align > 0.80:
                                want_kick = True
                            elif pass_chosen and cos_align > pass_align_req:
                                want_kick = True
                            elif not want_dribble:
                                if bx > 240.0 and cos_align > 0.92 and opp_close < 95.0:
                                    want_kick = True
                                elif opp_close < 75.0 and cos_align > 0.80 and vx_a > 0.80:
                                    want_kick = True
                                elif is_kickoff and cos_align > 0.82:
                                    want_kick = True

            # -----------------------------------------------------------------
            # ROLE 3: FIXO (RESTVERTEIDIGUNG PIVOT / DEEP LOW-BLOCK & SLOT GUARD)
            # -----------------------------------------------------------------
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                if is_kickoff:
                    tx, ty = -225.0, 0.0
                    arrive_tau = 7.0
                elif f_tti <= 10 and f_tti <= best_opp_tti + 1 and bx < 185.0:
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 3.2
                elif we_have_control:
                    tx = clamp(bx - 230.0, -pitch_hw + 145.0, fixo_cap_x)
                    ty = clamp(by * 0.42, -138.0, 138.0)
                    arrive_tau = 6.8
                else:
                    if bx < -250.0 and abs(by) > 165.0:
                        # Anti-board slot guard: clear wall caroms before attackers arrive
                        tx = clamp(bx - 95.0, -pitch_hw + 115.0, -230.0)
                        ty = clamp(by * 0.42, -95.0, 95.0)
                    elif bx < -340.0:
                        # Deep low-block: seal central shooting corridor directly in front of GK
                        tx = clamp(bx - 125.0, -pitch_hw + 115.0, -200.0)
                        ty = clamp(by * 0.54, -115.0, 115.0)
                    else:
                        tx = clamp(bx * 0.64 + (-pitch_hw) * 0.36, -pitch_hw + 135.0, 75.0)
                        ty = clamp(by * 0.54, -148.0, 148.0)
                        danger_opp = min(opps, key=lambda o: o[0] + abs(o[1]) * 0.25)
                        if danger_opp[0] < bx - 30.0 and danger_opp[0] < 70.0 and abs(danger_opp[1]) < 185.0:
                            tx = min(tx, max(-pitch_hw + 125.0, danger_opp[0] - 28.0))
                            ty = ty * 0.45 + danger_opp[1] * 0.55
                    arrive_tau = 5.6

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 70)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.4:
                            want_kick = True
                        elif vx_a > 0.95:
                            want_kick = True

            # -----------------------------------------------------------------
            # ROLE 4: BALL-SIDE ALA (HALF-SPACE UNDERLAPPER & 3RD-MAN LAYOFF)
            # -----------------------------------------------------------------
            elif slot == ala_overload:
                a_tti, a_ix, a_iy, a_ivx, a_ivy = mate_tti[slot]
                layoff_active = False
                layoff_aim_nx = 1.0
                layoff_aim_ny = 0.0

                if is_kickoff:
                    tx = -12.0
                    ty = ko_sign * 125.0
                    arrive_tau = 4.6
                elif a_tti <= 15 and a_tti <= best_opp_tti + 2 and bx > 155.0:
                    # Compute exact open corner from THIS Ala's intercept point (a_ix, a_iy)!
                    ala_shot_y, ala_shot_blk = fast_open_goal_y(a_ix, a_iy, opps, opp_gk, pitch_hw, aim_corner_y)
                    strike_x, strike_y = pitch_hw, ala_shot_y
                    # Two-Touch Third-Man Layoff: if own direct shot is blocked OR GK shades our side
                    # and far-post crasher is wide open, one-touch across to the far-post crasher!
                    if ala_crasher != -1:
                        cx, cy, cvx, cvy, _, _ = mates[ala_crasher]
                        c_lead_x = clamp(cx + cvx * 6.0, 260.0, pitch_hw - 40.0)
                        c_lead_y = clamp(cy + cvy * 6.0, -goal_hh - 35.0, goal_hh + 35.0)
                        gk_shades_us = (abs(opp_gk[1] - a_iy) < 44.0) and (abs(c_lead_y - opp_gk[1]) > 75.0) and (c_lead_x > 420.0)
                        if (
                            (ala_shot_blk > 0.44 or gk_shades_us)
                            and c_lead_x > 340.0
                            and abs(c_lead_y - a_iy) > 70.0
                            and lane_blocked_score(a_ix, a_iy, c_lead_x, c_lead_y, opps, 21.0) < 0.45
                        ):
                            strike_x, strike_y = c_lead_x, c_lead_y
                            layoff_active = True
                    tx, ty, arrive_tau, layoff_aim_nx, layoff_aim_ny = approach_ball_for_strike(
                        px, py, pr, br, a_ix, a_iy, a_ivx, a_ivy, strike_x, strike_y, dist_ball, contested=True
                    )
                elif attack_shot_live:
                    tx = pitch_hw - 135.0
                    ty = ball_side_sign * 38.0
                    arrive_tau = 4.2
                elif we_have_control:
                    if in_attack_corner:
                        tx = pitch_hw - 155.0
                        ty = ball_side_sign * 22.0
                    elif abs(by) > 120.0 and bx > 65.0:
                        tx = clamp(bx + 98.0, 245.0, pitch_hw - 132.0)
                        ty = ball_side_sign * 50.0
                    elif bx > 280.0:
                        # Lethal inside half-space pocket inside the box angle
                        tx = clamp(bx + 110.0, 390.0, pitch_hw - 132.0)
                        ty = ball_side_sign * clamp(abs(by) + 72.0, 82.0, 125.0)
                    else:
                        tx = clamp(bx + 115.0, -180.0, pitch_hw - 138.0)
                        ty = ball_side_sign * clamp(abs(by) + 85.0, 140.0, 230.0)
                    arrive_tau = 5.4
                else:
                    # Touchline pressing trap only when opponent actually controls ball on touchline
                    if bx < 120.0 and bx > -pitch_hw + 155.0 and abs(by) > 155.0 and opp_ball_dist < 55.0:
                        tx = clamp(bx - 52.0, -pitch_hw + 175.0, 180.0)
                        ty = clamp(by - ball_side_sign * 40.0, -pitch_hh + 52.0, pitch_hh - 52.0)
                        arrive_tau = 5.4
                    else:
                        shift_back = 122.0 if protect_lead else 105.0
                        tx = clamp(bx - shift_back, -pitch_hw + 185.0, 185.0 if protect_lead else 225.0)
                        ty = clamp(by + ball_side_sign * 38.0, -pitch_hh + 52.0, pitch_hh - 52.0)
                        arrive_tau = 6.4

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    v_mag = math.hypot(vx_a, vy_a)
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 70)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.15:
                            want_kick = True
                        elif layoff_active and v_mag > 1.0:
                            cos_l = (vx_a * layoff_aim_nx + vy_a * layoff_aim_ny) / v_mag
                            if cos_l > 0.84:
                                want_kick = True
                        elif vx_a > 1.35 and bx < -120.0:
                            want_kick = True

            # -----------------------------------------------------------------
            # ROLE 5: WEAK-SIDE ALA (FRIMPONG FAR-POST BOX CRASHER & BACKDOOR COVER)
            # -----------------------------------------------------------------
            else:
                weak_sign = -ball_side_sign
                c_tti, c_ix, c_iy, c_ivx, c_ivy = mate_tti[slot]
                if is_kickoff:
                    tx = -22.0
                    ty = -ko_sign * 145.0
                    arrive_tau = 6.2
                elif c_tti <= 16 and c_tti <= best_opp_tti + 2 and bx > 155.0:
                    crash_shot_y, _ = fast_open_goal_y(c_ix, c_iy, opps, opp_gk, pitch_hw, aim_corner_y)
                    tx, ty, arrive_tau, _, _ = approach_ball_for_strike(
                        px, py, pr, br, c_ix, c_iy, c_ivx, c_ivy, pitch_hw, crash_shot_y, dist_ball, contested=True
                    )
                elif attack_shot_live:
                    tx = pitch_hw - 110.0
                    ty = weak_sign * 52.0
                    arrive_tau = 3.9
                elif we_have_control:
                    if bx > 140.0:
                        tx = clamp(bx + 180.0, 445.0, pitch_hw - 96.0)
                        ty = weak_sign * clamp(108.0 - max(0.0, (bx - 240.0) * 0.16), 52.0, 110.0)
                        arrive_tau = 5.2
                    else:
                        tx = clamp(bx + 295.0, 20.0, pitch_hw - 108.0)
                        ty = weak_sign * 148.0
                        arrive_tau = 4.8
                else:
                    tx = clamp(bx - (125.0 if (protect_lead or bx > 150.0) else 95.0), -pitch_hw + 185.0, 165.0 if protect_lead else 210.0)
                    ty = weak_sign * (82.0 if protect_lead else 88.0)
                    # Staggered cover shadow: track unmarked weak-side backdoor runner
                    for ox, oy, _, _ in opps:
                        if ox < bx - 25.0 and ox < 160.0 and oy * weak_sign > 20.0:
                            tx = min(tx, clamp(ox - 28.0, -pitch_hw + 165.0, 180.0))
                            ty = ty * 0.45 + oy * 0.55
                            break
                    arrive_tau = 5.4 if bx > 150.0 else 6.1

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 70)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.15:
                            want_kick = True
                        elif vx_a > 1.35 and bx < -120.0:
                            want_kick = True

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
                    sd = math.hypot(sdx, sdy)
                    min_sep = 48.0 if slot != best_prim else 34.0
                    if 1e-4 < sd < min_sep:
                        push = (min_sep - sd) * 1.1
                        sep_x += (sdx / sd) * push
                        sep_y += (sdy / sd) * push
                tx += sep_x
                ty += sep_y

            bits = steer_to_point(px, py, pvx, pvy, tx, ty, arrive_tau=arrive_tau)
            if want_kick:
                bits |= KICK

            if team == 1:
                bits = mirror_bits_x(bits)

            out[slot] = bits

        return out


def main() -> None:
    bot = BayerRheingold05Bot()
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
