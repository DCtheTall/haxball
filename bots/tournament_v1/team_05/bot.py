#!/usr/bin/env python3
"""
OranjeTotaalFC (v4) — Cruyffian Total Futsal (1-2-1 Fluid Diamond + Fast Diagonals + Breakaway Pivo)
Pure Python stdlib 5v5 HaxBall heuristic controller for `huge` stadium.
Implements batched NDJSON stdio protocol (`init` -> `step_batch` -> `reset_matches` -> `shutdown`).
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

# Physics constants (huge stadium)
PLAYER_ACCEL = 0.1
PLAYER_DAMPING = 0.96
BALL_DAMPING = 0.99
BALL_WALL_RESTITUTION = 0.5
KICK_STRENGTH = 5.0
GOALPOST_RADIUS = 8.0
MAX_PLAYER_SPEED = PLAYER_ACCEL / (1.0 - PLAYER_DAMPING)  # 2.5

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

# Precomputed player kinematics tables for t = 0..56 ticks
MAX_PRED_TICKS = 56
DRIFT_FACTOR = [0.0] * (MAX_PRED_TICKS + 1)
REACH_RADIUS = [0.0] * (MAX_PRED_TICKS + 1)
_d = 1.0
for _t in range(1, MAX_PRED_TICKS + 1):
    _d *= PLAYER_DAMPING
    DRIFT_FACTOR[_t] = (1.0 - _d) / (1.0 - PLAYER_DAMPING) * PLAYER_DAMPING
    REACH_RADIUS[_t] = MAX_PLAYER_SPEED * (_t - (1.0 - _d) / (1.0 - PLAYER_DAMPING))

PERMS_3 = (
    (0, 1, 2),
    (0, 2, 1),
    (1, 0, 2),
    (1, 2, 0),
    (2, 0, 1),
    (2, 1, 0),
)


def clamp(v: float, lo: float, hi: float) -> float:
    if v < lo:
        return lo
    if v > hi:
        return hi
    return v


def mirror_bits_x(bits: int) -> int:
    """Swap LEFT and RIGHT bits when mapping canonical (+X attack) to Blue (-X attack)."""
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
    """Physics-aware 8-way next-tick velocity PD steering with smooth arrival."""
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
    """Simulate ball forward with exact damping and wall restitution."""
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
    reach_bonus: float = 25.0,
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
    est = int(dist / 2.28) + 4
    return max(n, est), last_x, last_y, last_vx, last_vy


def player_can_reach_point_in_t(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    t: int,
    reach_bonus: float = 24.0,
) -> bool:
    """Check if player can reach (tx, ty) within t ticks using exact kinematics."""
    if t <= 0:
        return (tx - px) ** 2 + (ty - py) ** 2 <= reach_bonus * reach_bonus
    tt = min(t, MAX_PRED_TICKS)
    df = DRIFT_FACTOR[tt]
    ex = tx - (px + pvx * df)
    ey = ty - (py + pvy * df)
    r = REACH_RADIUS[tt] + reach_bonus
    if t > MAX_PRED_TICKS:
        r += (t - MAX_PRED_TICKS) * 2.35
    return ex * ex + ey * ey <= r * r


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
    """Return True if post-kick ball velocity sends the ball dangerously toward own goal."""
    if vx_after >= -0.18:
        return False
    hits, y_cross, _ = ray_crosses_x(bx, by, vx_after, vy_after, -pitch_hw + 12.0, pitch_hh, 10.0, 62)
    if hits and abs(y_cross) <= goal_hh + 40.0:
        return True
    if bx < -pitch_hw + 245.0 and vx_after < -0.95 and abs(by) < goal_hh + 82.0:
        return True
    return False


def segment_point_dist_sq(
    ax: float, ay: float, bx: float, by: float, px: float, py: float
) -> tuple[float, float]:
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 1e-8:
        return (px - ax) ** 2 + (py - ay) ** 2, 0.0
    t = ((px - ax) * abx + (py - ay) * aby) / ab_len_sq
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    cx = ax + abx * t
    cy = ay + aby * t
    return (px - cx) ** 2 + (py - cy) ** 2, t


def lane_blocked_score(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opps: list[tuple[float, float, float, float]],
    corridor_r: float = 25.0,
) -> float:
    """Return blockage score (0.0 = clear, >=1.0 = blocked by opponent)."""
    block = 0.0
    for ox, oy, ovx, ovy in opps:
        pox = ox + ovx * 4.0
        poy = oy + ovy * 4.0
        d2, t = segment_point_dist_sq(ax, ay, bx, by, pox, poy)
        if 0.03 < t < 0.99:
            eff_r = corridor_r + t * 21.0
            if d2 < eff_r * eff_r:
                block += 1.0 - math.sqrt(d2) / eff_r
    return block


def velocity_compensated_kick_dir(
    aim_nx: float,
    aim_ny: float,
    bvx: float,
    bvy: float,
) -> tuple[float, float]:
    """Compute exact unit kick normal u so that (bvel + KICK_STRENGTH * u) aligns with (aim_nx, aim_ny)."""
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


def gk_angle_bisector_pos(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    pitch_hw: float,
    goal_hh: float,
) -> tuple[float, float]:
    """Disciplined angle-bisector GK positioning."""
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
        depth = clamp(22.0 + (ball_dist - 120.0) * 0.08, 20.0, 56.0)
    else:
        depth = clamp(34.0 + (ball_dist - 240.0) * 0.05, 28.0, 74.0)
    target_x = -pitch_hw + depth

    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    lead_y = bvy * (5.0 if bvx < -0.5 else 3.8)
    target_y = clamp(target_y + lead_y, -goal_hh + 16.0, goal_hh - 16.0)
    return target_x, target_y


def evaluate_best_shot(
    ix: float,
    iy: float,
    ivx: float,
    ivy: float,
    opps: list[tuple[float, float, float, float]],
    opp_gk: tuple[float, float, float, float],
    pitch_hw: float,
    pitch_hh: float,
    aim_corner_y: float,
    br: float,
) -> tuple[float, float, float, float, bool]:
    """
    Evaluate 7 goal-mouth targets using exact GK reachability & defender blockage.
    Returns (aim_x, aim_y, quality_score, min_blockage, unsaveable).
    """
    candidates_y = (
        -aim_corner_y,
        -aim_corner_y * 0.68,
        -aim_corner_y * 0.34,
        0.0,
        aim_corner_y * 0.34,
        aim_corner_y * 0.68,
        aim_corner_y,
    )
    gkx, gky, gkvx, gkvy = opp_gk

    best_x = pitch_hw
    best_y = -aim_corner_y if gky >= 0.0 else aim_corner_y
    best_score = -1e9
    best_blk = 1.0
    best_unsaveable = False

    for cy in candidates_y:
        dx = pitch_hw - ix
        dy = cy - iy
        dist = max(1.0, math.hypot(dx, dy))
        nx, ny = dx / dist, dy / dist
        snx, sny = velocity_compensated_kick_dir(nx, ny, ivx, ivy)
        svx = ivx + KICK_STRENGTH * snx
        svy = ivy + KICK_STRENGTH * sny
        hits, y_cross, t_arr = ray_crosses_x(ix, iy, svx, svy, pitch_hw, pitch_hh, br, 68)
        if not hits or abs(y_cross) > aim_corner_y + 6.0:
            continue

        blk = lane_blocked_score(ix, iy, pitch_hw, cy, opps, 22.0)
        gk_can_save = player_can_reach_point_in_t(
            gkx, gky, gkvx, gkvy, pitch_hw - 26.0, y_cross, max(1, t_arr - 2), 23.0
        )
        gk_dist_y = abs(y_cross - (gky + gkvy * min(t_arr, 10) * 0.55))

        score = 2.0 - blk * 2.5 + min(gk_dist_y, 125.0) * 0.018
        if not gk_can_save:
            score += 2.2
        score += abs(cy) * 0.004
        if dist > 520.0:
            score -= (dist - 520.0) * 0.004

        if score > best_score:
            best_score = score
            best_x = pitch_hw
            best_y = cy
            best_blk = blk
            best_unsaveable = (not gk_can_save) and (blk < 0.30)

    return best_x, best_y, best_score, best_blk, best_unsaveable


def strike_approach_point(
    px: float,
    py: float,
    ix: float,
    iy: float,
    ivx: float,
    ivy: float,
    aim_x: float,
    aim_y: float,
    pr: float,
    br: float,
    dist_ball: float,
    pitch_hw: float,
    pitch_hh: float,
) -> tuple[float, float, float, float, float]:
    """Compute velocity-compensated strike approach target and aim unit vector."""
    gx = aim_x - ix
    gy = aim_y - iy
    g_len = max(1e-4, math.hypot(gx, gy))
    aim_nx, aim_ny = gx / g_len, gy / g_len

    strike_nx, strike_ny = velocity_compensated_kick_dir(aim_nx, aim_ny, ivx, ivy)
    strike_dist = pr + br * 0.72
    app_x = ix - strike_nx * strike_dist
    app_y = iy - strike_ny * strike_dist

    behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
    perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

    if behind_ball > -4.0:
        if perp_err < 14.0 and dist_ball < 82.0:
            tx, ty = ix, iy
            arrive_tau = 3.0
        else:
            tx, ty = app_x, app_y
            arrive_tau = 4.0
    else:
        side_sign = -1.0 if py < iy else 1.0
        if abs(py - iy) < 8.0:
            side_sign = -1.0 if iy > 0.0 else 1.0
        arc_r = pr + br + 18.0
        tx = ix - strike_nx * (strike_dist + 12.0) - strike_ny * (side_sign * arc_r)
        ty = iy - strike_ny * (strike_dist + 12.0) + strike_nx * (side_sign * arc_r)
        arrive_tau = 4.3

    tx = clamp(tx, -pitch_hw - 35.0, pitch_hw + 35.0)
    ty = clamp(ty, -pitch_hh - 25.0, pitch_hh + 25.0)
    return tx, ty, arrive_tau, aim_nx, aim_ny


class MatchMemory:
    """Per-match lightweight role hysteresis state."""

    __slots__ = ("gk_slot", "primary_slot", "fixo_slot", "pivo_slot", "last_tick")

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.fixo_slot: int = 2
        self.pivo_slot: int = 3
        self.last_tick: int = -1


class OranjeTotaalBot:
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
        return {"type": "ready", "teamName": "OranjeTotaalFC"}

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

        # Canonical ball state (attacking +X, own goal at -pitch_hw, opp goal at +pitch_hw)
        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.0  # 86.0
        aim_corner_y = goal_hh - GOALPOST_RADIUS - br - 7.5  # 79.5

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
        we_have_control = best_mate_tti <= best_opp_tti + 3

        opp_gk = min(opps, key=lambda o: (o[0] - pitch_hw) ** 2 + o[1] ** 2)

        # Detect incoming shot on our goal
        shot_threat = False
        shot_t = 99
        shot_y_goal = by
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= -pitch_hw + 36.0 and tvx_b < -0.15 and abs(ty_b) <= goal_hh + 32.0:
                shot_threat = True
                shot_t = t
                shot_y_goal = ty_b
                break

        attack_shot_live = (bvx > 1.75) and (bx > 160.0) and (abs(by) < goal_hh + 135.0)
        is_kickoff = (abs(bx) < 1.5 and abs(by) < 1.5 and (bvx * bvx + bvy * bvy) < 0.01)
        in_attack_corner = (bx > pitch_hw - 175.0) and (abs(by) > goal_hh + 6.0)

        # =========================================================
        # FLUID 1-2-1 DIAMOND ROLE ASSIGNMENT (Total Football)
        # =========================================================
        best_gk = 0
        best_gk_score = 1e18
        for i in range(team_size):
            mx, my = mates[i][0], mates[i][1]
            sc = math.hypot(mx - (-pitch_hw + 35.0), my * 1.15)
            if i == mem.gk_slot:
                sc -= 160.0
            if sc < best_gk_score:
                best_gk_score = sc
                best_gk = i
        mem.gk_slot = best_gk

        outfield = [i for i in range(team_size) if i != best_gk]

        # Primary Ball-Carrier / First Presser
        best_prim = outfield[0] if outfield else 0
        best_prim_score = 1e18
        for i in outfield:
            tti = mate_tti[i][0]
            mx = mates[i][0]
            wrong_side_pen = 3.5 if mx > bx + 20.0 else 0.0
            sc = float(tti) + wrong_side_pen
            if i == mem.primary_slot:
                sc -= 2.8
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        ball_sign = 1.0 if by >= 0.0 else -1.0
        far_sign = -ball_sign

        # Fixo (Anchor / Rest Defense / High Siege Recycling / Cover Shadow)
        if is_kickoff:
            fixo_anchor = (-225.0, 0.0)
        elif we_have_control:
            fixo_anchor = (
                clamp(bx - 210.0, -pitch_hw + 150.0, 235.0),
                clamp(by * 0.40, -140.0, 140.0),
            )
        else:
            fixo_anchor = (
                clamp(bx * 0.62 + (-pitch_hw) * 0.38, -pitch_hw + 128.0, 90.0),
                clamp(by * 0.56, -155.0, 155.0),
            )

        # Pivo (Far-Post Tap-In Finisher + Anti-Werkself Transition Outlet / Box Tracking)
        if is_kickoff:
            pivo_anchor = (-22.0, -140.0)
        elif attack_shot_live:
            pivo_anchor = (pitch_hw - 112.0, far_sign * 50.0)
        elif we_have_control:
            if bx > 160.0:
                pivo_anchor = (
                    clamp(bx + 170.0, 445.0, pitch_hw - 96.0),
                    far_sign * clamp(104.0 - max(0.0, (bx - 220.0) * 0.22), 44.0, 108.0),
                )
            else:
                pivo_anchor = (
                    clamp(bx + 265.0, -15.0, pitch_hw - 108.0),
                    far_sign * 136.0,
                )
        else:
            # Track far-post runners when ball is deep in our half; poise high for vertical counters otherwise!
            if bx > -200.0:
                pivo_anchor = (
                    clamp(bx + 135.0, -40.0, 330.0),
                    far_sign * 124.0,
                )
            else:
                pivo_anchor = (
                    clamp(bx + 85.0, -pitch_hw + 195.0, 40.0),
                    far_sign * 105.0,
                )

        # Ala Support (Wall-Pass / Penalty-Spot Cutback / 2nd Defender Pressing Trap)
        if is_kickoff:
            ala_anchor = (-22.0, 140.0)
        elif attack_shot_live:
            ala_anchor = (pitch_hw - 140.0, ball_sign * 56.0)
        elif we_have_control:
            if in_attack_corner:
                ala_anchor = (pitch_hw - 165.0, ball_sign * 26.0)
            elif bx > 320.0:
                ala_y = clamp(
                    by + (ball_sign * 120.0 if abs(by) < 95.0 else -ball_sign * 115.0),
                    -160.0,
                    160.0,
                )
                ala_anchor = (clamp(bx + 75.0, 385.0, pitch_hw - 135.0), ala_y)
            else:
                ala_y = clamp(
                    by + (ball_sign * 130.0 if abs(by) < 130.0 else -ball_sign * 120.0),
                    -pitch_hh + 50.0,
                    pitch_hh - 50.0,
                )
                ala_anchor = (clamp(bx + 150.0, -160.0, pitch_hw - 140.0), ala_y)
        else:
            ala_anchor = (
                clamp(bx - 95.0, -pitch_hw + 180.0, 220.0),
                clamp(by + ball_sign * 42.0, -pitch_hh + 55.0, pitch_hh - 55.0),
            )

        fixo_slot = -1
        pivo_slot = -1
        ala_slot = -1
        if len(others) == 3:
            anchors = (fixo_anchor, pivo_anchor, ala_anchor)
            best_perm = PERMS_3[0]
            best_cost = 1e18
            for perm in PERMS_3:
                cost = 0.0
                for role_idx in range(3):
                    s = others[perm[role_idx]]
                    ax, ay = anchors[role_idx]
                    c = math.hypot(mates[s][0] - ax, mates[s][1] - ay)
                    if role_idx == 0 and s == mem.fixo_slot:
                        c -= 45.0
                    elif role_idx == 1 and s == mem.pivo_slot:
                        c -= 35.0
                    cost += c
                if cost < best_cost:
                    best_cost = cost
                    best_perm = perm
            fixo_slot = others[best_perm[0]]
            pivo_slot = others[best_perm[1]]
            ala_slot = others[best_perm[2]]
            mem.fixo_slot = fixo_slot
            mem.pivo_slot = pivo_slot
        elif len(others) == 2:
            fixo_slot, pivo_slot = others[0], others[1]
        elif len(others) == 1:
            fixo_slot = others[0]

        # =========================================================
        # PASSING & COMBINATION SCANNER (Fast Diagonals & Tap-Ins)
        # =========================================================
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, -aim_corner_y if opp_gk[1] >= 0.0 else aim_corner_y)
        best_pass_val = 0.0
        cross_box_tapin = False

        if bx > -pitch_hw * 0.72:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _ = mates[i]
                min_dx = -175.0 if in_attack_corner else (-25.0 if bx > 350.0 else 45.0)
                if mx < bx + min_dx:
                    continue
                raw_dist = math.hypot(mx - bx, my - by)
                if raw_dist < 88.0 or raw_dist > 620.0:
                    continue
                t_lead = clamp(raw_dist / 4.35, 4.0, 17.5)
                ltx = clamp(mx + mvx * t_lead * 0.70, -pitch_hw + 80.0, pitch_hw - 38.0)
                lty = clamp(my + mvy * t_lead * 0.70, -pitch_hh + 34.0, pitch_hh - 34.0)
                blk = lane_blocked_score(bx, by, ltx, lty, opps, 24.0)
                if blk > 0.50:
                    continue

                opp_near_recv = min((math.hypot(ox - ltx, oy - lty) for ox, oy, _, _ in opps), default=999.0)
                is_tapin = (
                    (bx > 260.0)
                    and (ltx > 410.0)
                    and (abs(lty) < goal_hh + 48.0)
                    and (abs(lty - by) > 65.0)
                    and (opp_near_recv > 45.0)
                    and (blk < 0.32)
                )
                if (not is_tapin) and (not in_attack_corner) and opp_near_recv < 56.0:
                    continue
                val = (ltx - bx) * 0.0048 + min(opp_near_recv, 175.0) * 0.0115 - blk * 2.4
                if is_tapin:
                    val += 3.3
                if in_attack_corner and abs(lty) < goal_hh + 28.0 and ltx > 410.0:
                    val += 2.2
                if abs(lty - by) > 65.0 and (ltx - bx) > 55.0:
                    val += 0.50

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = (ltx, lty)
                    cross_box_tapin = is_tapin

        # =========================================================
        # COMPUTE ACTIONS FOR ALL 5 SLOTS
        # =========================================================
        out = [NONE] * team_size

        for slot in range(team_size):
            px, py, pvx, pvy, pr, kcd = mates[slot]
            dx_ball = bx - px
            dy_ball = by - py
            dist_ball = math.hypot(dx_ball, dy_ball)
            can_kick = (kcd == 0) and (dist_ball <= pr + br + kick_margin - 0.15)
            want_kick = False
            tx, ty = px, py
            arrive_tau = 7.5

            # =========================================================
            # ROLE 1: PORTERO (DISCIPLINED ANGLE-CUTTER + COUNTER LAUNCH)
            # =========================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                if shot_threat:
                    intercept_x = -pitch_hw + 22.0
                    intercept_y = clamp(shot_y_goal, -goal_hh + 15.0, goal_hh - 15.0)
                    for t in range(1, min(shot_t + 2, len(traj))):
                        tx_b, ty_b, _, _ = traj[t]
                        if tx_b < -pitch_hw + 115.0 and abs(ty_b) <= goal_hh + 25.0:
                            if player_can_reach_point_in_t(px, py, pvx, pvy, tx_b, ty_b, t, pr + br + 2.5):
                                intercept_x = clamp(tx_b, -pitch_hw + 16.0, -pitch_hw + 105.0)
                                intercept_y = clamp(ty_b, -goal_hh + 14.0, goal_hh - 14.0)
                                break
                    tx, ty = intercept_x, intercept_y
                    arrive_tau = 2.5
                elif (
                    bx < -pitch_hw + 260.0
                    and abs(by) < goal_hh + 85.0
                    and gk_tti <= best_opp_tti
                    and gk_tti <= 14
                    and (best_prim == slot or gk_tti < mate_tti[best_prim][0] - 2)
                ):
                    # Sweeper rush angled slightly to launch ball toward open flank!
                    out_y = -12.0 if (pivo_slot != -1 and mates[pivo_slot][1] > 0.0) else 12.0
                    tx = clamp(gk_ix - 12.0, -pitch_hw + 18.0, -pitch_hw + 230.0)
                    ty = clamp(gk_iy + out_y * 0.4, -goal_hh - 55.0, goal_hh + 55.0)
                    arrive_tau = 3.2
                else:
                    tx, ty = gk_angle_bisector_pos(bx, by, bvx, bvy, pitch_hw, goal_hh)
                    arrive_tau = 4.5

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        if vx_a > 0.70:
                            want_kick = True
                        elif shot_threat and (vx_a > -0.25 or abs(vy_a) > 2.2):
                            want_kick = True

            # =========================================================
            # ROLE 2: PRIMARY CARRIER / PLAYMAKER / GEGENPRESS
            # =========================================================
            elif slot == best_prim:
                prim_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = min((math.hypot(ox - bx, oy - by) for ox, oy, _, _ in opps), default=999.0)
                in_def_danger = bx < -pitch_hw + 290.0
                in_shoot_zone = (bx > 180.0) and (abs(by) < goal_hh + 150.0) and (not in_attack_corner)

                shot_x, shot_y, shot_val, shot_blk, shot_unsaveable = evaluate_best_shot(
                    ix, iy, ivx, ivy, opps, opp_gk, pitch_hw, pitch_hh, aim_corner_y, br
                )

                prefer_pass = False
                prefer_dribble = False

                if is_kickoff:
                    aim_x = pitch_hw * 0.6
                    aim_y = 22.0 if (match_id & 1) == 0 else -22.0
                elif in_def_danger:
                    if pass_target_slot != -1 and best_pass_val > 0.85:
                        aim_x, aim_y = pass_target_pt
                        prefer_pass = True
                    else:
                        aim_x = bx + 350.0
                        aim_y = -185.0 if by < 0.0 else 185.0
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                        prefer_pass = True
                    else:
                        aim_x = pitch_hw - 150.0
                        aim_y = -32.0 if by > 0.0 else 32.0
                elif in_shoot_zone:
                    # 1. Cross-box far-post tap-in beats a saveable/tight-angle shot!
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and (not shot_unsaveable)
                        and (abs(by) > 60.0 or bx < 500.0)
                    ):
                        aim_x, aim_y = pass_target_pt
                        prefer_pass = True
                    # 2. Fast diagonal pass beats dribbling into a wall!
                    elif (
                        (not shot_unsaveable)
                        and pass_target_slot != -1
                        and (shot_blk > 0.40 or (bx < 430.0 and best_pass_val > 1.35))
                    ):
                        aim_x, aim_y = pass_target_pt
                        prefer_pass = True
                    # 3. La Pausa dribble only if no open pass & unpressured outside close range
                    elif (not shot_unsaveable) and (bx < 435.0) and (opp_close > 68.0):
                        aim_x = pitch_hw - 110.0
                        aim_y = clamp(shot_y * 0.72, -135.0, 135.0)
                        prefer_dribble = True
                    else:
                        aim_x, aim_y = shot_x, shot_y
                elif pass_target_slot != -1 and bx > -320.0 and (opp_close < 86.0 or best_pass_val > 1.55):
                    # High-retention vertical/diagonal progression (avoid wasteful 50/50 boots!)
                    aim_x, aim_y = pass_target_pt
                    prefer_pass = True
                else:
                    aim_x = pitch_hw - 140.0
                    aim_y = shot_y * 0.55
                    if opp_close > 68.0 and bx > -160.0:
                        prefer_dribble = True

                tx, ty, arrive_tau, aim_nx, aim_ny = strike_approach_point(
                    px, py, ix, iy, ivx, ivy, aim_x, aim_y, pr, br, dist_ball, pitch_hw, pitch_hh
                )
                if is_kickoff:
                    tx, ty = bx - 8.0, (4.0 if (match_id & 1) == 0 else -4.0)
                    arrive_tau = 2.2

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    v_mag = math.hypot(vx_a, vy_a)

                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        # 1. Clinical Direct Shot on opponent goal
                        hits_goal, y_goal, t_goal = ray_crosses_x(
                            bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68
                        )
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.5 and (not prefer_pass):
                            gk_saves_this = player_can_reach_point_in_t(
                                opp_gk[0], opp_gk[1], opp_gk[2], opp_gk[3],
                                pitch_hw - 26.0, y_goal, max(1, t_goal - 2), 23.0
                            )
                            if not gk_saves_this:
                                want_kick = True
                            elif bx > 420.0 and abs(y_goal - opp_gk[1]) > 38.0:
                                want_kick = True
                            elif (not prefer_dribble) and (opp_close < 72.0 or bx > 515.0):
                                want_kick = True

                        # 2. Defensive emergency clear
                        if not want_kick and in_def_danger and vx_a > 1.15:
                            want_kick = True

                        # 3. Scrum / sideline wall-pin escape pop-out
                        if not want_kick and opp_close < 43.0 and (bvx * bvx + bvy * bvy) < 0.75:
                            if vx_a > 0.60:
                                want_kick = True
                            elif (abs(by) > pitch_hh - 68.0 or bx > pitch_hw - 165.0) and vx_a > -0.25:
                                # Pop ball away from sideline wall toward center
                                if (by > 0.0 and vy_a < -0.6) or (by < 0.0 and vy_a > 0.6):
                                    want_kick = True

                        # 4. Precision Pass / Corner Cutback / Pressured Drive / Kickoff
                        if not want_kick and v_mag > 1.0:
                            cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                            if in_attack_corner and cos_align > 0.84:
                                want_kick = True
                            elif prefer_pass and cos_align > 0.90:
                                want_kick = True
                            elif pass_target_slot != -1 and cos_align > 0.93 and (not prefer_dribble):
                                want_kick = True
                            elif opp_close < 62.0 and cos_align > 0.82 and vx_a > 0.85:
                                want_kick = True
                            elif is_kickoff and vx_a > 1.0:
                                want_kick = True

            # =========================================================
            # ROLE 3: FIXO (REST DEFENSE / COVER SHADOW / ANCHOR)
            # =========================================================
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, f_ivx, f_ivy = mate_tti[slot]
                if is_kickoff:
                    tx, ty = fixo_anchor
                    arrive_tau = 7.5
                elif f_tti <= 11 and f_tti <= best_opp_tti + 1 and bx < 190.0:
                    # Clear toward Pivo breakaway side if available!
                    clr_y = mates[pivo_slot][1] if pivo_slot != -1 else (-140.0 if f_iy < 0.0 else 140.0)
                    tx, ty, arrive_tau, _, _ = strike_approach_point(
                        px, py, f_ix, f_iy, f_ivx, f_ivy,
                        f_ix + 340.0, clr_y,
                        pr, br, dist_ball, pitch_hw, pitch_hh
                    )
                else:
                    tx, ty = fixo_anchor
                    if not we_have_control:
                        for ox, oy, _, _ in opps:
                            if ox < bx - 35.0 and ox < -75.0 and abs(oy) < 185.0:
                                tx = min(tx, ox - 32.0)
                                ty = ty * 0.45 + oy * 0.55
                                break
                        arrive_tau = 6.0
                    else:
                        arrive_tau = 7.8

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        fixo_opp_close = min((math.hypot(ox - bx, oy - by) for ox, oy, _, _ in opps), default=999.0)
                        if vx_a > 1.15 and (fixo_opp_close < 85.0 or bx < -260.0):
                            want_kick = True

            # =========================================================
            # ROLE 4 & 5: PIVO (FAR-POST FINISHER) & ALA (TRIANGLE SUPPORT)
            # =========================================================
            else:
                is_pivo = (slot == pivo_slot)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                if is_kickoff:
                    tx, ty = pivo_anchor if is_pivo else ala_anchor
                    arrive_tau = 7.0
                elif w_tti <= 14 and w_tti <= best_opp_tti + 2 and bx > 85.0:
                    wsx, wsy, _, _, _ = evaluate_best_shot(
                        w_ix, w_iy, w_ivx, w_ivy, opps, opp_gk, pitch_hw, pitch_hh, aim_corner_y, br
                    )
                    tx, ty, arrive_tau, _, _ = strike_approach_point(
                        px, py, w_ix, w_iy, w_ivx, w_ivy,
                        wsx, wsy, pr, br, dist_ball, pitch_hw, pitch_hh
                    )
                else:
                    tx, ty = pivo_anchor if is_pivo else ala_anchor
                    arrive_tau = 4.6 if attack_shot_live else (7.3 if we_have_control else 6.6)

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2:
                            want_kick = True
                        elif vx_a > 1.35 and bx < -100.0:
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
    bot = OranjeTotaalBot()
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
