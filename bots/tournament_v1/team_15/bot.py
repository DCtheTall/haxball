#!/usr/bin/env python3
"""
Lisboa Cinco FC (team_15, v3) — Pure Algorithmic 5v5 HaxBall Controller (`huge` stadium).

Tactical Philosophy: Jorge Braz's Portuguese Futsal Hybrid System
- Fluid 4-0 Build-Up <-> 1-2-1 Diamond Penetration
- High Counter-Press Trap (Pressao Alta) in Opponent's Defensive Third
- Power-Shot Momentum Carry + Dual Cutback Box Attack (Penalty Spot + Second Post)
- Futsal Defensive Block: Front-Foot Pressing + Tight Cover + Weak-Side Balance
- Sweeper-Keeper (Portero) with Ellipse Angle-Bisector Positioning & Long-Outlet Distribution

Implements the batched NDJSON stdio protocol (`init` -> `step_batch` -> `reset_matches` -> `shutdown`).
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

# Physics constants (`huge` stadium)
PLAYER_ACCEL = 0.1
PLAYER_DAMPING = 0.96
BALL_DAMPING = 0.99
BALL_WALL_RESTITUTION = 0.5  # ball_b_coef (0.5) * wall_b_coef (1.0)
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

# Precomputed exact damped player kinematics tables for t = 0..56 ticks
MAX_PRED_TICKS = 56
DRIFT_FACTOR = [0.0] * (MAX_PRED_TICKS + 1)
REACH_RADIUS = [0.0] * (MAX_PRED_TICKS + 1)
_d = 1.0
for _t in range(1, MAX_PRED_TICKS + 1):
    _d *= PLAYER_DAMPING
    _geom = (1.0 - _d) / (1.0 - PLAYER_DAMPING)
    DRIFT_FACTOR[_t] = _geom * PLAYER_DAMPING
    REACH_RADIUS[_t] = MAX_PLAYER_SPEED * (_t - _geom)


def clamp(v: float, lo: float, hi: float) -> float:
    if v < lo:
        return lo
    if v > hi:
        return hi
    return v


def mirror_bits_x(bits: int) -> int:
    """Swap LEFT and RIGHT bits when converting canonical (+X attack) to Blue (-X attack)."""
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
    """Physics-exact 1-tick optimal 8-way PD steering controller."""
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
    reach_bonus: float = 26.0,
) -> tuple[int, float, float, float, float]:
    """Earliest tick t where player can reach ball trajectory. Returns (t, bx, by, bvx, bvy)."""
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


def ray_crosses_x(
    x0: float,
    y0: float,
    vx: float,
    vy: float,
    target_x: float,
    pitch_hh: float,
    br: float = 10.0,
    max_ticks: int = 70,
) -> tuple[bool, float, int]:
    """Simulate a damped ball with sideline bounces to see if it crosses target_x."""
    if (target_x > x0 and vx <= 0.12) or (target_x < x0 and vx >= -0.12):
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
    """Strict own-goal guard including wall deflections."""
    if vx_after >= -0.15:
        return False
    hits, y_cross, _ = ray_crosses_x(bx, by, vx_after, vy_after, -pitch_hw + 12.0, pitch_hh, 10.0, 68)
    if hits and abs(y_cross) <= goal_hh + 42.0:
        return True
    if bx < -pitch_hw + 250.0 and vx_after < -0.9 and abs(by) < goal_hh + 85.0:
        return True
    return False


def segment_point_dist_sq(
    ax: float, ay: float, bx: float, by: float, px: float, py: float
) -> tuple[float, float]:
    """Return (squared distance from P to segment AB, projection t in [0, 1])."""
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
    """Return blockage score (0.0 = completely clear, >=1.0 = strongly blocked)."""
    block = 0.0
    for ox, oy, ovx, ovy in opps:
        pox = ox + ovx * 4.5
        poy = oy + ovy * 4.5
        d2, t = segment_point_dist_sq(ax, ay, bx, by, pox, poy)
        if 0.03 < t < 0.98:
            eff_r = corridor_r + t * 23.0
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


def scan_best_goal_target(
    bx: float,
    by: float,
    opps: list[tuple[float, float, float, float]],
    opp_gk: tuple[float, float, float, float],
    pitch_hw: float,
    aim_corner_y: float,
) -> tuple[float, float]:
    """Scan 7 goal-mouth targets for lowest blockage + highest separation from opp GK."""
    gk_py = opp_gk[1] + opp_gk[3] * 6.0
    candidates = (
        -aim_corner_y,
        -aim_corner_y * 0.66,
        -aim_corner_y * 0.33,
        0.0,
        aim_corner_y * 0.33,
        aim_corner_y * 0.66,
        aim_corner_y,
    )
    best_y = -aim_corner_y if gk_py >= 0.0 else aim_corner_y
    best_cost = 1e18
    best_blk = 2.0
    for cy in candidates:
        blk = lane_blocked_score(bx, by, pitch_hw, cy, opps, 24.0)
        gk_dist = abs(cy - gk_py)
        gk_pen = max(0.0, (58.0 - gk_dist) / 58.0) * 0.90
        corner_bonus = -0.07 if abs(cy) > aim_corner_y * 0.55 else 0.0
        cost = blk + gk_pen + corner_bonus
        if cost < best_cost:
            best_cost = cost
            best_y = cy
            best_blk = blk
    return best_y, best_blk


def portero_ellipse_pos(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    pitch_hw: float,
    goal_hh: float,
    under_1v1: bool,
) -> tuple[float, float]:
    """Futsal Portero ellipse & angle-bisector positioning."""
    p1x, p1y = -pitch_hw, -goal_hh + 11.0
    p2x, p2y = -pitch_hw, goal_hh - 11.0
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
    if under_1v1 and bx < -160.0:
        depth = clamp(34.0 + (ball_dist - 100.0) * 0.14, 28.0, 86.0)
    elif bx < -260.0:
        depth = clamp(24.0 + (ball_dist - 120.0) * 0.09, 22.0, 62.0)
    else:
        depth = clamp(40.0 + (ball_dist - 240.0) * 0.07, 34.0, 96.0)
    target_x = -pitch_hw + depth

    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    lead_y = bvy * (5.5 if bvx < -0.5 else 3.5)
    target_y = clamp(target_y + lead_y, -goal_hh + 16.0, goal_hh - 16.0)
    return target_x, target_y


class MatchMemory:
    """Lightweight per-match hysteresis and kickoff variation state."""

    __slots__ = ("gk_slot", "primary_slot", "fixo_slot", "last_tick", "kickoff_side")

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.fixo_slot: int = 2
        self.last_tick: int = -1
        self.kickoff_side: float = 1.0


class LisboaCincoBot:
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
        return {"type": "ready", "teamName": "LisboaCincoFC"}

    def on_reset_matches(self, msg: dict) -> None:
        for mid in msg.get("matchIds", []):
            self.memories.pop(int(mid), None)

    def _get_mem(self, match_id: int, tick: int) -> MatchMemory:
        mem = self.memories.get(match_id)
        if mem is None or tick < mem.last_tick:
            mem = MatchMemory()
            mem.kickoff_side = 1.0 if (match_id % 2 == 0) else -1.0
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
        aim_corner_y = goal_hh - GOALPOST_RADIUS - br - 8.5  # 78.5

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

        # 1. Exact ball trajectory prediction & TTI for all 10 players
        traj = predict_ball_trajectory(bx, by, bvx, bvy, br, pitch_hw, pitch_hh, goal_hh, MAX_PRED_TICKS)
        mate_tti = [compute_tti(m[0], m[1], m[2], m[3], traj, m[4] + br + 2.0) for m in mates]
        opp_tti = [compute_tti(o[0], o[1], o[2], o[3], traj, 15.0 + br + 2.0) for o in opps]
        best_opp_tti = min((t[0] for t in opp_tti), default=99)
        best_mate_tti = min((t[0] for t in mate_tti), default=99)
        we_have_control = best_mate_tti <= best_opp_tti + 2

        opp_gk = min(opps, key=lambda o: (o[0] - pitch_hw) ** 2 + o[1] ** 2)

        # Detect incoming shot on our goal
        shot_threat = False
        shot_t = 99
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= -pitch_hw + 42.0 and tvx_b < -0.15 and abs(ty_b) <= goal_hh + 34.0:
                shot_threat = True
                shot_t = t
                break

        attack_shot_live = (bvx > 1.7) and (bx > 150.0) and (abs(by) < goal_hh + 135.0)
        is_kickoff = (abs(bx) < 1.5 and abs(by) < 1.5 and (bvx * bvx + bvy * bvy) < 0.01)
        if is_kickoff and tick > 10:
            mem.kickoff_side = -1.0 if ((tick // 60) % 2 == 1) else 1.0

        in_attack_corner = (bx > pitch_hw - 175.0) and (abs(by) > goal_hh + 6.0)

        # =========================================================
        # 2. FLUID FUTSAL ROLE ASSIGNMENT (Portero + 4-0 / 1-2-1)
        # =========================================================
        best_gk = 0
        best_gk_score = 1e18
        for i in range(team_size):
            mx, my = mates[i][0], mates[i][1]
            sc = math.hypot(mx - (-pitch_hw + 35.0), my * 1.15)
            if i == mem.gk_slot:
                sc -= 170.0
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
            wrong_side_pen = 4.0 if mx > bx + 22.0 else 0.0
            sc = float(tti) + wrong_side_pen
            if i == mem.primary_slot:
                sc -= 3.0
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        fixo_slot = -1
        if others:
            if we_have_control:
                fixo_ax = clamp(bx - 220.0, -pitch_hw + 150.0, 195.0)
                fixo_ay = clamp(by * 0.38, -135.0, 135.0)
            else:
                fixo_ax = clamp(bx - 140.0, -pitch_hw + 145.0, 90.0)
                fixo_ay = clamp(by * 0.58, -150.0, 150.0)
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

        ala_top = -1
        ala_bot = -1
        if len(others) >= 2:
            if mates[others[0]][1] <= mates[others[1]][1]:
                ala_top, ala_bot = others[0], others[1]
            else:
                ala_top, ala_bot = others[1], others[0]
        elif len(others) == 1:
            ala_top = others[0]

        # =========================================================
        # 3. PASSING TRIANGLE & DUAL CUTBACK ENGINE
        # =========================================================
        best_shot_y, best_shot_blk = scan_best_goal_target(bx, by, opps, opp_gk, pitch_hw, aim_corner_y)

        pass_target_slot = -1
        pass_target_pt = (pitch_hw, best_shot_y)
        best_pass_val = 0.0
        is_second_post_cutback = False

        if bx > -pitch_hw * 0.65:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _ = mates[i]
                min_dx = -195.0 if in_attack_corner else (-30.0 if bx > 340.0 else 45.0)
                if mx < bx + min_dx:
                    continue
                raw_dist = math.hypot(mx - bx, my - by)
                if raw_dist < 85.0 or raw_dist > 600.0:
                    continue

                t_lead = clamp(raw_dist / 4.5, 3.0, 15.0)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 35.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 35.0, pitch_hh - 35.0)

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps, 24.0)
                if blk >= 0.58:
                    continue

                recv_opp_d = min(
                    (math.hypot(ox + ovx * 6.0 - lead_x, oy + ovy * 6.0 - lead_y) for ox, oy, ovx, ovy in opps),
                    default=999.0,
                )
                if recv_opp_d < 44.0:
                    continue

                _, recv_shot_blk = scan_best_goal_target(lead_x, lead_y, opps, opp_gk, pitch_hw, aim_corner_y)
                val = (lead_x - bx) * 0.011 + min(recv_opp_d, 140.0) * 0.010 - blk * 2.6 - recv_shot_blk * 1.1

                cutback_flag = False
                if in_attack_corner and lead_x > pitch_hw - 290.0 and abs(lead_y) < goal_hh + 38.0:
                    val += 4.0
                    cutback_flag = True
                elif (
                    lead_x > 395.0
                    and abs(lead_y) < goal_hh + 32.0
                    and (lead_y * by < 0.0 or abs(lead_y - opp_gk[1]) > 72.0)
                ):
                    val += 3.2
                    cutback_flag = True
                elif (
                    bx > 80.0
                    and lead_x > 200.0
                    and lead_y * by < 0.0
                    and abs(lead_y - by) > 150.0
                    and recv_opp_d > 80.0
                    and blk < 0.45
                ):
                    # Rapid cross-court diagonal switch to break aggressive ball-side press!
                    val += 1.6
                elif lead_x > 300.0 and abs(lead_y) < goal_hh + 60.0:
                    val += 1.5

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = (lead_x, lead_y)
                    is_second_post_cutback = cutback_flag

        # Long-throw outlet target for Portero (Sweeper-Keeper distribution)
        gk_outlet_pt: tuple[float, float] | None = None
        if bx < -pitch_hw + 240.0:
            best_out_sc = -1e9
            for i in outfield:
                mx, my, mvx, mvy, _, _ = mates[i]
                if mx < bx + 110.0:
                    continue
                lx = clamp(mx + mvx * 10.0, -pitch_hw + 120.0, pitch_hw - 60.0)
                ly = clamp(my + mvy * 10.0, -pitch_hh + 45.0, pitch_hh - 45.0)
                blk = lane_blocked_score(bx, by, lx, ly, opps, 24.0)
                if blk > 0.55:
                    continue
                sc = (lx - bx) * 0.01 - blk * 2.5 + (0.4 if abs(ly) > 100.0 else 0.0)
                if sc > best_out_sc:
                    best_out_sc = sc
                    gk_outlet_pt = (lx, ly)

        defs_behind = sum(1 for i in outfield if mates[i][0] < bx - 15.0)
        portero_1v1 = (defs_behind == 0) and (not we_have_control)

        # =========================================================
        # 4. COMPUTE ACTION PER PLAYER
        # =========================================================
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

            # ---------------------------------------------------------
            # ROLE 1: PORTERO (SWEEPER-KEEPER & COUNTER LAUNCHER)
            # ---------------------------------------------------------
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_box = (bx < -pitch_hw + 225.0) and (abs(by) < goal_hh + 80.0)
                gk_is_fastest = gk_tti <= best_mate_tti + 1 and gk_tti <= best_opp_tti + 2

                if shot_threat:
                    save_t = max(1, min(shot_t, gk_tti))
                    sx, sy, _, _ = traj[min(save_t, len(traj) - 1)]
                    tx = clamp(sx, -pitch_hw + 16.0, -pitch_hw + 150.0)
                    ty = clamp(sy, -goal_hh + 14.0, goal_hh - 14.0)
                    arrive_tau = 3.0
                elif in_box and gk_is_fastest and bx < -pitch_hw + 195.0:
                    if gk_outlet_pt is not None:
                        odx = gk_outlet_pt[0] - gk_ix
                        ody = gk_outlet_pt[1] - gk_iy
                        ol = max(1.0, math.hypot(odx, ody))
                        tx = gk_ix - (odx / ol) * 16.0
                        ty = gk_iy - (ody / ol) * 16.0
                    else:
                        tx = gk_ix - 14.0
                        ty = gk_iy
                    arrive_tau = 3.6
                else:
                    tx, ty = portero_ellipse_pos(bx, by, bvx, bvy, pitch_hw, goal_hh, portero_1v1)
                    arrive_tau = 6.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        if shot_threat and (vx_a > 0.1 or abs(vy_a) > 2.2):
                            want_kick = True
                        elif vx_a > 1.0:
                            if gk_outlet_pt is not None:
                                odx = gk_outlet_pt[0] - bx
                                ody = gk_outlet_pt[1] - by
                                ol = max(1.0, math.hypot(odx, ody))
                                vm = max(1e-4, math.hypot(vx_a, vy_a))
                                if (vx_a * odx + vy_a * ody) / (vm * ol) > 0.72:
                                    want_kick = True
                            if not want_kick and (best_opp_tti <= 9 or (vx_a > 1.4 and lane_blocked_score(bx, by, bx + vx_a * 28.0, by + vy_a * 28.0, opps, 22.0) < 0.75)):
                                want_kick = True

            # ---------------------------------------------------------
            # ROLE 2: PRIMARY (1ST ATTACKER / 1ST PRESSER)
            # ---------------------------------------------------------
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = min(
                    (math.hypot(ox - bx, oy - by) for ox, oy, _, _ in opps),
                    default=999.0,
                )

                in_def_danger = (bx < -pitch_hw * 0.44) and (best_opp_tti <= p_tti + 10)
                in_shoot_zone = (bx > 180.0) and (abs(by) < goal_hh + 150.0) and (not in_attack_corner)
                want_pass_now = False

                if is_kickoff:
                    aim_x, aim_y = pitch_hw * 0.55, mem.kickoff_side * 120.0
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 110.0:
                        aim_x, aim_y = pass_target_pt
                        want_pass_now = True
                    else:
                        clear_side = -1.0 if by < 0.0 else 1.0
                        aim_x = bx + 420.0
                        aim_y = clamp(clear_side * max(abs(by), 145.0), -pitch_hh + 45.0, pitch_hh - 45.0)
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                        want_pass_now = True
                    else:
                        aim_x = pitch_hw - 150.0
                        aim_y = -42.0 if by > 0.0 else 42.0
                elif in_shoot_zone:
                    aim_x, aim_y = pitch_hw, best_shot_y
                    if (
                        pass_target_slot != -1
                        and is_second_post_cutback
                        and abs(by) > 70.0
                        and not (bx > 535.0 and best_shot_blk < 0.30)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass_now = True
                    elif best_shot_blk > 0.55 and pass_target_slot != -1 and best_pass_val > 1.25:
                        aim_x, aim_y = pass_target_pt
                        want_pass_now = True
                elif pass_target_slot != -1 and bx > -280.0 and (opp_close < 130.0 or best_pass_val > 1.75):
                    aim_x, aim_y = pass_target_pt
                    want_pass_now = True
                else:
                    aim_x, aim_y = pitch_hw, best_shot_y * 0.50

                gx = aim_x - ix
                gy = aim_y - iy
                g_len = max(1e-4, math.hypot(gx, gy))
                aim_nx, aim_ny = gx / g_len, gy / g_len

                # Always contest/strike through the ball (no passive hovering!)
                strike_nx, strike_ny = velocity_compensated_kick_dir(aim_nx, aim_ny, ivx, ivy)
                strike_dist = pr + br * 0.72
                app_x = ix - strike_nx * strike_dist
                app_y = iy - strike_ny * strike_dist

                behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
                perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

                if behind_ball > -4.0:
                    if perp_err < 14.5 and dist_ball < 80.0:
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

                # --- Physics-Verified Kick Decision ---
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    v_mag = math.hypot(vx_a, vy_a)

                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        # 1. Direct or bank-shot on opponent goal
                        hits_goal, y_goal, _ = ray_crosses_x(
                            bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68
                        )
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.45:
                            gk_pred_y = opp_gk[1] + opp_gk[3] * 6.0
                            gk_straight_in_way = (
                                (bx < 430.0)
                                and (abs(y_goal - gk_pred_y) < 44.0)
                                and (opp_close > 65.0)
                            )
                            # Power-shot carry: if far out, unpressured, and ball is slow, carry 1-2 ticks for 7+ speed!
                            wait_for_power = (
                                (bx < 380.0)
                                and (opp_close > 78.0)
                                and (bvx < 1.1)
                                and (abs(y_goal - gk_pred_y) < 62.0)
                            )
                            if (not gk_straight_in_way) and (not wait_for_power):
                                want_kick = True

                        # 2. Defensive emergency clear
                        if not want_kick and in_def_danger and vx_a > 1.15:
                            want_kick = True

                        # 3. Scrum / wall-pin pop-out
                        if (
                            not want_kick
                            and opp_close < 45.0
                            and (bvx * bvx + bvy * bvy) < 0.65
                            and vx_a > 0.60
                        ):
                            if abs(by) < 255.0 or (vy_a * by <= 0.4):
                                want_kick = True

                        # 4. Cutback / Pass / Kickoff / Pressured drive
                        if not want_kick and v_mag > 1.0:
                            cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                            if in_attack_corner and cos_align > 0.82:
                                want_kick = True
                            elif want_pass_now and cos_align > 0.87:
                                want_kick = True
                            elif bx > 270.0 and cos_align > 0.93 and opp_close < 95.0:
                                want_kick = True
                            elif opp_close < 72.0 and cos_align > 0.80 and vx_a > 0.8:
                                want_kick = True
                            elif is_kickoff and cos_align > 0.84:
                                want_kick = True

            # ---------------------------------------------------------
            # ROLE 3: FIXO (DEFENSIVE COVER / RECYCLE ANCHOR)
            # ---------------------------------------------------------
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                if is_kickoff:
                    tx, ty = -235.0, 0.0
                    arrive_tau = 8.0
                elif f_tti <= 9 and f_tti <= best_opp_tti + 1 and bx < 160.0:
                    tx, ty = f_ix - 12.0, f_iy
                    arrive_tau = 3.6
                elif we_have_control:
                    tx = clamp(bx - 220.0, -pitch_hw + 155.0, 200.0)
                    ty = clamp(by * 0.40, -145.0, 145.0)
                    arrive_tau = 7.5
                else:
                    tx = clamp(bx * 0.64 + (-pitch_hw) * 0.36, -pitch_hw + 135.0, 95.0)
                    ty = clamp(by * 0.58, -170.0, 170.0)
                    for ox, oy, _, _ in opps:
                        if ox < bx - 35.0 and ox < -75.0 and abs(oy) < 165.0:
                            tx = min(tx, ox - 34.0)
                            ty = ty * 0.45 + oy * 0.55
                            break
                    arrive_tau = 6.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68)
                        if (hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.4) or vx_a > 1.1:
                            want_kick = True

            # ---------------------------------------------------------
            # ROLE 4 & 5: ALAS & HYBRID PIVÔ (4-0 <-> 1-2-1 ROTATION)
            # ---------------------------------------------------------
            else:
                is_top = (slot == ala_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                if is_kickoff:
                    if lane_sign * mem.kickoff_side > 0.0:
                        tx = -16.0
                        ty = lane_sign * 135.0
                    else:
                        tx = -55.0
                        ty = lane_sign * 175.0
                    arrive_tau = 6.5
                elif w_tti <= 10 and w_tti <= best_opp_tti + 1 and bx > 100.0:
                    # Precision one-timer / rebound finish aimed at open goal corner!
                    wgx = pitch_hw - w_ix
                    wgy = best_shot_y - w_iy
                    wgl = max(1e-4, math.hypot(wgx, wgy))
                    wsnx, wsny = velocity_compensated_kick_dir(wgx / wgl, wgy / wgl, w_ivx, w_ivy)
                    tx = w_ix - wsnx * (pr + br * 0.65)
                    ty = w_iy - wsny * (pr + br * 0.65)
                    arrive_tau = 3.0
                elif attack_shot_live:
                    # Crash both posts on live shots to bury GK rebounds!
                    tx = pitch_hw - 120.0
                    ty = lane_sign * 54.0
                    arrive_tau = 4.6
                elif we_have_control:
                    if bx < 120.0:
                        # PHASE A: 4-0 Build-Up -> stretch width + high Hybrid Pivô outlet
                        if not ball_on_my_side:
                            tx = clamp(bx + 255.0, -40.0, pitch_hw - 140.0)
                            ty = lane_sign * 125.0
                        else:
                            tx = clamp(bx + 125.0, -240.0, pitch_hw - 180.0)
                            ty = lane_sign * 215.0
                    else:
                        # PHASE B: 1-2-1 Diamond Penetration & Dual Cutback Attack!
                        if not ball_on_my_side:
                            # Far-post striker attacks the Second Post!
                            tx = clamp(bx + 175.0, 380.0, pitch_hw - 108.0)
                            ty = lane_sign * clamp(104.0 - max(0.0, (bx - 220.0) * 0.24), 46.0, 114.0)
                        else:
                            if in_attack_corner or (bx > 480.0 and abs(by) > 95.0):
                                # Dual cutback target: penalty spot finisher!
                                tx = pitch_hw - 170.0
                                ty = lane_sign * 18.0
                            else:
                                tx = clamp(bx + 65.0, 60.0, pitch_hw - 165.0)
                                ty = lane_sign * 195.0
                    arrive_tau = 7.4
                else:
                    # PHASE C: High Counter-Press Trap (Pressao Alta) OR Defensive Balance
                    if ball_on_my_side:
                        if bx > 280.0:
                            # Pressao Alta: pinch opponent's wide clearance lane in their own third!
                            tx = clamp(bx - 45.0, 220.0, pitch_hw - 150.0)
                            ty = clamp(by * 0.72, -230.0, 230.0)
                        else:
                            tx = clamp(bx - 105.0, -pitch_hw + 185.0, 220.0)
                            ty = clamp(by + lane_sign * 45.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                    else:
                        if bx < -340.0:
                            danger_opp = None
                            for ox, oy, _, _ in opps:
                                if ox < -180.0 and oy * lane_sign > 20.0:
                                    if danger_opp is None or ox < danger_opp[0]:
                                        danger_opp = (ox, oy)
                            if danger_opp is not None:
                                tx = clamp(danger_opp[0] - 28.0, -pitch_hw + 160.0, -100.0)
                                ty = clamp(danger_opp[1] * 0.85, -180.0, 180.0)
                            else:
                                tx = clamp(bx - 50.0, -pitch_hw + 210.0, 100.0)
                                ty = lane_sign * 105.0
                        else:
                            # Counter-Velasco spring-loaded weak-side outlet behind high press!
                            tx = clamp(bx + 65.0, -150.0, 265.0)
                            ty = lane_sign * 150.0
                    arrive_tau = 6.8

                # One-timer finish or safe defensive clearance
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2:
                            want_kick = True
                        elif vx_a > 1.35 and bx < -140.0:
                            want_kick = True

            # ---------------------------------------------------------
            # ANTI-CLUMPING TEAMMATE SEPARATION
            # ---------------------------------------------------------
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
                    min_sep = 50.0 if slot != best_prim else 34.0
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
    bot = LisboaCincoBot()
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
