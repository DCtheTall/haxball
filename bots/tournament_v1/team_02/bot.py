#!/usr/bin/env python3
"""
SturmPress FC (team_02) v3 — Pure Heuristic 5v5 HaxBall Bot for `huge` stadium.
Tactical Philosophy:
  - Klopp's Gegenpressing (high counter-press, cover-shadow lane cutting, board trapping, rest defense)
  - Futsal 1-2-1 Diamond (Fixo far-post shield, Ball-Side Ala presser/cutback, Far-Post Pivot, Sweeper-Keeper)
  - Physics-based Unsaveable Shots, Open-Net Detection, Half-Space Dribble Weaving & Smart GK Distribution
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


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def mirror_bits_x(bits: int) -> int:
    """Swap LEFT and RIGHT bits when converting canonical (+X) to Blue (-X)."""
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
    """Physics-aware 8-way PD steering minimizing next-tick velocity error."""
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
    """Simulate ball forward with damping and wall restitution."""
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
    reach_bonus: float = 24.0,
) -> tuple[int, float, float, float, float]:
    """Earliest tick t where player can reach traj[t]. Returns (t, bx, by, bvx, bvy)."""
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
    max_ticks: int = 85,
) -> tuple[bool, float, int]:
    """Simulate a damped ball (with sideline bounces) to check if it crosses target_x."""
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
    """Return True if post-kick velocity threatens own goal."""
    if vx_after >= -0.15:
        return False
    hits, y_cross, _ = ray_crosses_x(bx, by, vx_after, vy_after, -pitch_hw + 12.0, pitch_hh, 10.0, 68)
    if hits and abs(y_cross) <= goal_hh + 42.0:
        return True
    if bx < -pitch_hw + 245.0 and vx_after < -1.0 and abs(by) < goal_hh + 82.0:
        return True
    return False


def segment_point_dist_sq(
    ax: float, ay: float, bx: float, by: float, px: float, py: float
) -> tuple[float, float]:
    """Returns (squared distance from P to segment AB, projection t in [0,1])."""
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
    """Return blockage score (0.0 = clear, >=1.0 = blocked)."""
    block = 0.0
    for ox, oy, ovx, ovy in opps:
        pox = ox + ovx * 4.5
        poy = oy + ovy * 4.5
        d2, t = segment_point_dist_sq(ax, ay, bx, by, pox, poy)
        if 0.03 < t < 0.99:
            eff_r = corridor_r + t * 22.0
            if d2 < eff_r * eff_r:
                block += 1.0 - math.sqrt(d2) / eff_r
    return block


def velocity_compensated_kick_dir(
    aim_nx: float,
    aim_ny: float,
    bvx: float,
    bvy: float,
) -> tuple[float, float]:
    """Compute unit kick normal u so (bvel + KICK_STRENGTH * u) aligns with (aim_nx, aim_ny)."""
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


def best_goal_aim_y(
    sx: float,
    sy: float,
    opps: list[tuple[float, float, float, float]],
    opp_gk: tuple[float, float, float, float],
    pitch_hw: float,
    aim_corner_y: float,
) -> tuple[float, float]:
    """Scan 7 goal-mouth targets and pick the cleanest scoring angle.
    Returns (best_y, best_block_score).
    """
    candidates = (
        -aim_corner_y,
        -aim_corner_y * 0.66,
        -aim_corner_y * 0.32,
        0.0,
        aim_corner_y * 0.32,
        aim_corner_y * 0.66,
        aim_corner_y,
    )
    best_y = -aim_corner_y if opp_gk[1] >= 0.0 else aim_corner_y
    best_cost = 1e18
    best_blk = 1.0

    gk_py = opp_gk[1] + opp_gk[3] * 6.5
    gk_on_line = opp_gk[0] > pitch_hw - 180.0
    for cy in candidates:
        blk = lane_blocked_score(sx, sy, pitch_hw, cy, opps, 24.0)
        gk_dy = abs(cy - gk_py)
        gk_pen = (max(0.0, (62.0 - gk_dy) / 62.0) * 0.85) if gk_on_line else 0.0
        corner_bonus = -abs(cy) / max(1.0, aim_corner_y) * 0.16
        angle_pen = abs(cy - sy) * 0.00035
        cost = blk + gk_pen + corner_bonus + angle_pen
        if cost < best_cost:
            best_cost = cost
            best_y = cy
            best_blk = blk
    return best_y, best_blk


def is_shot_dangerous(
    bx: float,
    by: float,
    vx_a: float,
    vy_a: float,
    y_goal: float,
    t_goal: int,
    opp_gk: tuple[float, float, float, float],
    opp_close: float,
    pitch_hw: float,
    goal_hh: float,
) -> bool:
    """Physics check: will this shot beat the opponent GK or score on an open net?"""
    if vx_a < 1.45:
        return False
    # Open net (opponent GK pulled out of goal or non-existent)!
    opp_gk_away = (opp_gk[0] < pitch_hw - 165.0) or (abs(opp_gk[1]) > goal_hh + 14.0)
    if opp_gk_away and t_goal <= 82:
        return True
    # Close-range strike is always dangerous!
    if bx > pitch_hw - 265.0 and t_goal <= 56:
        return True
    # Check if GK can physically reach y_goal in t_goal ticks
    gk_y_proj = opp_gk[1] + opp_gk[3] * min(8.0, float(t_goal))
    gk_reach = max(0.0, float(t_goal - 7)) * 1.92 + 27.0
    if abs(y_goal - gk_y_proj) > gk_reach and t_goal <= 75:
        return True
    # Under pressure inside shooting half -> take the shot rather than getting tackled
    if opp_close < 66.0 and bx > 220.0 and t_goal <= 78:
        return True
    # High-velocity rocket from mid-range (> 5.8 speed) aimed away from GK
    if (vx_a * vx_a + vy_a * vy_a) > 33.0 and bx > 290.0 and abs(y_goal - gk_y_proj) > 45.0:
        return True
    return False


def gk_ellipse_bisector_pos(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    pitch_hw: float,
    goal_hh: float,
) -> tuple[float, float]:
    """Futsal goalkeeper ellipse angle-bisector positioning."""
    fbx = bx + bvx * 4.5
    fby = by + bvy * 4.5

    p1x, p1y = -pitch_hw, -goal_hh + 10.0
    p2x, p2y = -pitch_hw, goal_hh - 10.0
    d1x, d1y = p1x - fbx, p1y - fby
    d2x, d2y = p2x - fbx, p2y - fby
    l1 = max(1.0, math.hypot(d1x, d1y))
    l2 = max(1.0, math.hypot(d2x, d2y))
    bis_x = d1x / l1 + d2x / l2
    bis_y = d1y / l1 + d2y / l2
    bl = max(1e-4, math.hypot(bis_x, bis_y))
    bis_x /= bl
    bis_y /= bl

    ball_dist = math.hypot(fbx + pitch_hw, fby)
    wide_factor = clamp(abs(fby) / 260.0, 0.0, 1.0)
    if fbx < -280.0:
        base_depth = clamp(22.0 + (ball_dist - 95.0) * 0.11, 20.0, 64.0)
    else:
        base_depth = clamp(34.0 + (ball_dist - 220.0) * 0.07, 28.0, 90.0)
    depth = clamp(base_depth * (1.0 - 0.35 * wide_factor), 18.0, 90.0)
    target_x = -pitch_hw + depth

    if bis_x < -1e-3 and fbx > target_x:
        s = (target_x - fbx) / bis_x
        target_y = fby + bis_y * s
    else:
        target_y = fby * (depth / max(36.0, ball_dist))

    target_y = clamp(target_y, -goal_hh + 16.0, goal_hh - 16.0)
    return target_x, target_y


class MatchMemory:
    """Lightweight per-match role hysteresis & possession tracking."""

    __slots__ = ("gk_slot", "primary_slot", "fixo_slot", "last_tick", "had_control_ticks")

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.fixo_slot: int = 2
        self.last_tick: int = -1
        self.had_control_ticks: int = 0


class SturmPressBot:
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
        return {"type": "ready", "teamName": "SturmPress FC"}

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

        # Canonical coordinates: own team ALWAYS attacks +X, defends -X
        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.5  # 85.5
        aim_corner_y = goal_hh - GOALPOST_RADIUS - br - 7.0  # 80.0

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

        mate_tti = [compute_tti(m[0], m[1], m[2], m[3], traj, m[4] + br + 2.5) for m in mates]
        opp_tti = [compute_tti(o[0], o[1], o[2], o[3], traj, 15.0 + br + 2.5) for o in opps]
        best_opp_tti = min((t[0] for t in opp_tti), default=99)
        best_mate_tti = min((t[0] for t in mate_tti), default=99)

        we_have_control = best_mate_tti <= best_opp_tti + 2
        if we_have_control:
            mem.had_control_ticks = 30
        elif mem.had_control_ticks > 0:
            mem.had_control_ticks -= 1
        gegenpress_active = (not we_have_control) and (mem.had_control_ticks > 0 or bx > -100.0)

        opp_gk = min(opps, key=lambda o: (o[0] - pitch_hw) ** 2 + o[1] ** 2)

        # Detect incoming shot on our goal
        shot_threat = False
        shot_t = 99
        shot_y_cross = 0.0
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= -pitch_hw + 36.0 and tvx_b < -0.15 and abs(ty_b) <= goal_hh + 34.0:
                shot_threat = True
                shot_t = t
                shot_y_cross = ty_b
                break
        if (not shot_threat) and bvx < -1.8:
            hits_own, y_own, t_own = ray_crosses_x(bx, by, bvx, bvy, -pitch_hw + 22.0, pitch_hh, br, 85)
            if hits_own and abs(y_own) <= goal_hh + 30.0:
                shot_threat = True
                shot_t = t_own
                shot_y_cross = y_own

        attack_shot_live = (bvx > 1.7) and (bx > 150.0) and (abs(by) < goal_hh + 140.0)
        is_kickoff = (abs(bx) < 1.5 and abs(by) < 1.5 and (bvx * bvx + bvy * bvy) < 0.01)
        in_attack_corner = (bx > pitch_hw - 190.0) and (abs(by) > goal_hh + 8.0)

        # --- Dynamic Role Assignment (1-2-1 Diamond + Sweeper-Keeper) ---
        best_gk = 0
        best_gk_score = 1e18
        for i in range(team_size):
            mx, my = mates[i][0], mates[i][1]
            sc = math.hypot(mx - (-pitch_hw + 32.0), my * 1.15)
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
            wrong_side_pen = 4.2 if mx > bx + 22.0 else 0.0
            sc = float(tti) + wrong_side_pen
            if i == mem.primary_slot:
                sc -= 2.6
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        fixo_slot = -1
        if others:
            fixo_anchor_x = clamp(bx - 220.0, -pitch_hw + 145.0, 165.0)
            fixo_anchor_y = clamp(by * 0.42, -135.0, 135.0)
            best_f_sc = 1e18
            for i in others:
                sc = math.hypot(mates[i][0] - fixo_anchor_x, mates[i][1] - fixo_anchor_y)
                if i == mem.fixo_slot:
                    sc -= 48.0
                if sc < best_f_sc:
                    best_f_sc = sc
                    fixo_slot = i
            mem.fixo_slot = fixo_slot
            others = [i for i in others if i != fixo_slot]

        ala_ball_slot = -1
        pivot_far_slot = -1
        if len(others) >= 2:
            a, b = others[0], others[1]
            if abs(mates[a][1] - by) <= abs(mates[b][1] - by):
                ala_ball_slot, pivot_far_slot = a, b
            else:
                ala_ball_slot, pivot_far_slot = b, a
        elif len(others) == 1:
            pivot_far_slot = others[0]

        # --- Pass & Cross-Box Tap-In Finder ---
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        best_pass_val = 0.0
        cross_box_tapin = False

        if bx > -pitch_hw * 0.65:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _ = mates[i]
                min_dx = -205.0 if in_attack_corner else (-35.0 if bx > 360.0 else 45.0)
                if mx < bx + min_dx:
                    continue
                raw_dist = math.hypot(mx - bx, my - by)
                if raw_dist < 85.0 or raw_dist > 590.0:
                    continue
                t_lead = clamp(raw_dist / 4.6, 3.5, 14.5)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 35.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 35.0, pitch_hh - 35.0)

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps, 24.0)
                if blk >= 0.56:
                    continue

                _, min_gblk = best_goal_aim_y(lead_x, lead_y, opps, opp_gk, pitch_hw, aim_corner_y)

                val = (lead_x - bx) * 0.0125 - blk * 2.6 - min_gblk * 1.2
                is_tapin = False
                if in_attack_corner and lead_x > pitch_hw - 300.0 and abs(lead_y) < goal_hh + 45.0:
                    val += 4.2
                    is_tapin = True
                elif lead_x > 370.0 and abs(lead_y) < goal_hh + 38.0 and abs(lead_y - opp_gk[1]) > 62.0:
                    val += 3.4
                    is_tapin = True
                elif lead_x > 310.0 and abs(lead_y) < goal_hh + 58.0:
                    val += 1.6

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = (lead_x, lead_y)
                    cross_box_tapin = is_tapin

        prim_ix, prim_iy = mate_tti[best_prim][1], mate_tti[best_prim][2]
        shot_aim_y, shot_blk = best_goal_aim_y(prim_ix, prim_iy, opps, opp_gk, pitch_hw, aim_corner_y)

        opp_ball_carrier = min(opps, key=lambda o: (o[0] - bx) ** 2 + (o[1] - by) ** 2)
        dangerous_opp_outlet = None
        best_outlet_x = 1e9
        for o in opps:
            if o is opp_ball_carrier:
                continue
            if o[0] < bx + 55.0 and o[0] < best_outlet_x and math.hypot(o[0] - bx, o[1] - by) < 520.0:
                best_outlet_x = o[0]
                dangerous_opp_outlet = o

        # Find nearest opponent in front of our own box for Fixo far-post shielding
        box_opp_threat = None
        best_box_d = 1e9
        if bx < -260.0:
            for o in opps:
                if o is opp_ball_carrier:
                    continue
                if o[0] < -260.0 and abs(o[1]) < goal_hh + 85.0:
                    d = math.hypot(o[0] + pitch_hw, o[1])
                    if d < best_box_d:
                        best_box_d = d
                        box_opp_threat = o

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

            # =========================================================
            # ROLE 1: SWEEPER-KEEPER (GK) WITH SMART COUNTER-LAUNCH
            # =========================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_box = (bx < -pitch_hw + 235.0) and (abs(by) < goal_hh + 80.0)
                gk_is_fastest = (gk_tti <= best_mate_tti + 1) and (gk_tti <= best_opp_tti + 2)

                if shot_threat:
                    if shot_t < len(traj):
                        save_t = max(1, min(shot_t, gk_tti))
                        sx, sy, _, _ = traj[min(save_t, len(traj) - 1)]
                        tx = clamp(sx, -pitch_hw + 15.0, -pitch_hw + 145.0)
                        ty = clamp(sy, -goal_hh + 13.0, goal_hh - 13.0)
                    else:
                        tx = -pitch_hw + 24.0
                        ty = clamp(shot_y_cross, -goal_hh + 14.0, goal_hh - 14.0)
                    arrive_tau = 3.0
                elif in_box and gk_is_fastest and bx < -pitch_hw + 200.0:
                    # Angle approach to clear away from nearest opponent toward open flank!
                    near_opp = min(opps, key=lambda o: (o[0] - gk_ix) ** 2 + (o[1] - gk_iy) ** 2)
                    clear_y = 190.0 if near_opp[1] < gk_iy else -190.0
                    cdx = 420.0
                    cdy = clear_y - gk_iy
                    cl = max(1e-4, math.hypot(cdx, cdy))
                    tx = gk_ix - (cdx / cl) * 16.0
                    ty = gk_iy - (cdy / cl) * 16.0
                    if px > gk_ix + 4.0:
                        tx = max(-pitch_hw + 16.0, gk_ix - 26.0)
                        ty = gk_iy + (26.0 if py >= gk_iy else -26.0)
                    arrive_tau = 3.4
                else:
                    tx, ty = gk_ellipse_bisector_pos(bx, by, bvx, bvy, pitch_hw, goal_hh)
                    arrive_tau = 5.8

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.85:
                        want_kick = True

            # =========================================================
            # ROLE 2: PRIMARY PRESSER / DRIBBLE-ROCKET CARRIER
            # =========================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = min(
                    (math.hypot(ox - bx, oy - by) for ox, oy, _, _ in opps),
                    default=999.0,
                )

                in_def_danger = (bx < -pitch_hw * 0.44) and (best_opp_tti <= p_tti + 10)
                in_shoot_zone = (bx > 180.0) and (abs(by) < goal_hh + 155.0) and (not in_attack_corner)
                dribble_space = (opp_close > 78.0) and (bx < 460.0) and (not in_def_danger) and (not in_attack_corner)

                if is_kickoff:
                    aim_x, aim_y = pitch_hw, (-aim_corner_y if opp_gk[1] >= 0.0 else aim_corner_y) * 0.28
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 95.0:
                        aim_x, aim_y = pass_target_pt
                    else:
                        aim_x = bx + 450.0
                        aim_y = clamp(by * 1.05 + (85.0 if by >= 0.0 else -85.0), -pitch_hh + 45.0, pitch_hh - 45.0)
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                    else:
                        aim_x = pitch_hw - 165.0
                        aim_y = -42.0 if by > 0.0 else 42.0
                elif in_shoot_zone:
                    aim_x, aim_y = pitch_hw, shot_aim_y
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and abs(by) > 66.0
                        and not (bx > 530.0 and shot_blk < 0.28)
                    ):
                        aim_x, aim_y = pass_target_pt
                    elif shot_blk > 0.50 and pass_target_slot != -1 and best_pass_val > 1.15:
                        aim_x, aim_y = pass_target_pt
                    elif dribble_space and bx < 430.0:
                        # Half-space weave: if a defender is directly ahead, shift aim laterally around them!
                        weave_y = shot_aim_y * 0.72
                        if shot_blk > 0.42:
                            front_opps = [o for o in opps if o[0] > bx + 10.0 and o[0] < bx + 220.0]
                            if front_opps:
                                blocker = min(front_opps, key=lambda o: math.hypot(o[0] - bx, o[1] - by))
                                weave_y = clamp(by + (95.0 if blocker[1] <= by else -95.0), -pitch_hh + 70.0, pitch_hh - 70.0)
                        aim_x, aim_y = pitch_hw - 55.0, weave_y
                elif pass_target_slot != -1 and bx > -320.0 and (opp_close < 130.0 or best_pass_val > 1.85):
                    aim_x, aim_y = pass_target_pt
                else:
                    aim_x, aim_y = pitch_hw, shot_aim_y * 0.58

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
                    if perp_err < 14.0 and dist_ball < 84.0:
                        tx, ty = ix, iy
                        arrive_tau = 2.9
                    else:
                        tx, ty = app_x, app_y
                        arrive_tau = 3.9
                else:
                    side_sign = -1.0 if py < iy else 1.0
                    if abs(py - iy) < 8.0:
                        side_sign = -1.0 if iy > 0.0 else 1.0
                    arc_r = pr + br + 18.0
                    tx = ix - strike_nx * (strike_dist + 12.0) - strike_ny * (side_sign * arc_r)
                    ty = iy - strike_ny * (strike_dist + 12.0) + strike_nx * (side_sign * arc_r)
                    arrive_tau = 4.2

                tx = clamp(tx, -pitch_hw - 35.0, pitch_hw + 35.0)
                ty = clamp(ty, -pitch_hh - 25.0, pitch_hh + 25.0)

                # --- Physics-Based Kick Decision ---
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    v_mag = math.hypot(vx_a, vy_a)

                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        # 1. Dangerous / unsaveable / open-net shot on goal!
                        hits_goal, y_goal, t_goal = ray_crosses_x(
                            bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 82
                        )
                        if hits_goal and abs(y_goal) <= safe_goal_y:
                            if is_shot_dangerous(
                                bx, by, vx_a, vy_a, y_goal, t_goal, opp_gk, opp_close, pitch_hw, goal_hh
                            ):
                                want_kick = True

                        # 2. Defensive emergency clear
                        if not want_kick and in_def_danger and vx_a > 1.15:
                            want_kick = True

                        # 3. Scrum / board-pin pop-out
                        if (
                            not want_kick
                            and opp_close < 42.0
                            and (bvx * bvx + bvy * bvy) < 0.55
                            and vx_a > 0.65
                        ):
                            want_kick = True

                        # 4. Cutback / Cross-box tap-in / Vertical Pass / Pressured Strike
                        if not want_kick and v_mag > 1.0:
                            cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                            if in_attack_corner and cos_align > 0.84:
                                want_kick = True
                            elif pass_target_slot != -1 and cross_box_tapin and cos_align > 0.87:
                                want_kick = True
                            elif pass_target_slot != -1 and (opp_close < 115.0 or best_pass_val > 2.0) and cos_align > 0.90:
                                want_kick = True
                            elif bx > 320.0 and cos_align > 0.92 and opp_close < 92.0:
                                want_kick = True
                            elif opp_close < 72.0 and cos_align > 0.78 and vx_a > 0.8:
                                want_kick = True
                            elif is_kickoff and cos_align > 0.84:
                                want_kick = True

            # =========================================================
            # ROLE 3: FIXO (REST DEFENSE / FAR-POST SHIELD)
            # =========================================================
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                if is_kickoff:
                    tx, ty = -240.0, 0.0
                    arrive_tau = 7.5
                elif f_tti <= 11 and f_tti <= best_opp_tti + 1 and bx < 180.0:
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 3.5
                elif we_have_control:
                    tx = clamp(bx - 210.0, -pitch_hw + 150.0, 185.0)
                    ty = clamp(by * 0.44, -150.0, 150.0)
                    arrive_tau = 7.5
                elif box_opp_threat is not None:
                    # Shield the far-post tap-in lane inside our own box!
                    ox, oy = box_opp_threat[0], box_opp_threat[1]
                    tx = clamp(ox * 0.65 + bx * 0.35 - 24.0, -pitch_hw + 115.0, -190.0)
                    ty = clamp(oy * 0.65 + by * 0.35, -goal_hh - 35.0, goal_hh + 35.0)
                    arrive_tau = 5.2
                else:
                    tx = clamp(bx * 0.64 + (-pitch_hw) * 0.36, -pitch_hw + 135.0, 85.0)
                    ty = clamp(by * 0.58, -175.0, 175.0)
                    for ox, oy, _, _ in opps:
                        if ox < bx - 35.0 and ox < -80.0 and abs(oy) < 185.0:
                            tx = min(tx, ox - 34.0)
                            ty = ty * 0.48 + oy * 0.52
                            break
                    arrive_tau = 5.8

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 72)
                        if (hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2) or vx_a > 1.0:
                            want_kick = True

            # =========================================================
            # ROLE 4: BALL-SIDE ALA (COVER-SHADOW PRESSER / CUTBACK)
            # =========================================================
            elif slot == ala_ball_slot:
                a_tti, a_ix, a_iy, _, _ = mate_tti[slot]
                side_sign = -1.0 if by < 0.0 else 1.0

                if is_kickoff:
                    tx, ty = -105.0, -110.0
                    arrive_tau = 6.0
                elif a_tti <= 11 and a_tti <= best_opp_tti + 1 and bx > 90.0:
                    tx, ty = a_ix - 10.0, a_iy
                    arrive_tau = 3.2
                elif attack_shot_live:
                    tx = pitch_hw - 160.0
                    ty = side_sign * 46.0
                    arrive_tau = 4.6
                elif we_have_control:
                    if in_attack_corner:
                        tx = pitch_hw - 195.0
                        ty = side_sign * 24.0
                        arrive_tau = 5.2
                    else:
                        tx = clamp(bx + 90.0, -240.0, pitch_hw - 150.0)
                        ty = side_sign * clamp(abs(by) + 125.0, 120.0, pitch_hh - 55.0)
                        if abs(by) > 190.0:
                            ty = side_sign * 70.0
                        arrive_tau = 7.2
                elif gegenpress_active:
                    if bx > 180.0:
                        tx = clamp(bx - 95.0, 40.0, pitch_hw - 210.0)
                        ty = clamp(by * 0.45, -135.0, 135.0)
                    elif dangerous_opp_outlet is not None:
                        ox, oy = dangerous_opp_outlet[0], dangerous_opp_outlet[1]
                        tx = min(bx * 0.55 + ox * 0.45, bx - 45.0)
                        ty = by * 0.55 + oy * 0.45
                        tx = clamp(tx, -pitch_hw + 170.0, 290.0)
                        ty = clamp(ty, -pitch_hh + 45.0, pitch_hh - 45.0)
                    else:
                        tx = clamp(bx - 85.0, -pitch_hw + 180.0, 260.0)
                        ty = clamp(by * 0.72, -pitch_hh + 55.0, pitch_hh - 55.0)
                    arrive_tau = 5.2
                else:
                    tx = clamp(bx - 105.0, -pitch_hw + 185.0, 210.0)
                    ty = clamp(by + side_sign * 35.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                    arrive_tau = 6.5

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 72)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2:
                            want_kick = True
                        elif vx_a > 1.35 and bx < -120.0:
                            want_kick = True

            # =========================================================
            # ROLE 5: FAR-POST PIVOT / WEAK-SIDE STRIKER
            # =========================================================
            else:
                p2_tti, p2_ix, p2_iy, _, _ = mate_tti[slot]
                far_sign = 1.0 if by < 0.0 else -1.0
                if bx > 260.0 and abs(by) < 75.0:
                    far_sign = -1.0 if opp_gk[1] >= 0.0 else 1.0

                if is_kickoff:
                    tx, ty = 85.0, 145.0
                    arrive_tau = 6.0
                elif p2_tti <= 13 and p2_tti <= best_opp_tti + 1 and bx > 100.0:
                    tx, ty = p2_ix - 10.0, p2_iy
                    arrive_tau = 3.0
                elif attack_shot_live:
                    tx = pitch_hw - 108.0
                    ty = far_sign * 56.0
                    arrive_tau = 4.2
                elif we_have_control:
                    if bx > 140.0:
                        tx = clamp(bx + 170.0, 380.0, pitch_hw - 98.0)
                        ty = far_sign * clamp(108.0 - max(0.0, (bx - 210.0) * 0.24), 48.0, 118.0)
                    else:
                        tx = clamp(bx + 240.0, -50.0, pitch_hw - 105.0)
                        ty = far_sign * 145.0
                    arrive_tau = 6.8
                else:
                    if bx < -200.0:
                        tx = clamp(bx + 265.0, -240.0, 145.0)
                        ty = far_sign * 135.0
                    else:
                        tx = clamp(bx - 75.0, -pitch_hw + 210.0, 260.0)
                        ty = far_sign * 110.0
                    arrive_tau = 6.8

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 72)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2:
                            want_kick = True
                        elif vx_a > 1.35 and bx < -120.0:
                            want_kick = True

            # --- Anti-Clumping Separation ---
            if slot != best_gk:
                sep_x = 0.0
                sep_y = 0.0
                min_sep = 30.0 if slot == best_prim else 52.0
                for j in range(team_size):
                    if j == slot:
                        continue
                    mx, my = mates[j][0], mates[j][1]
                    sdx = px - mx
                    sdy = py - my
                    sd = math.hypot(sdx, sdy)
                    if 1e-4 < sd < min_sep:
                        push = (min_sep - sd) * 1.15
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
    bot = SturmPressBot()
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
