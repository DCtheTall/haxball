#!/usr/bin/env python3
"""
GingaFutsal v3 (team_11) — Pure heuristic 5v5 HaxBall controller for `huge` stadium.
Tactical Identity: Brazilian Futsal 3-1 Diamond (GK + Fixo + 2 Alas + Pivot),
Tabelinha 3v2 box overloads, persistent rebound-crashing, velocity-compensated
one-timers, Pressão Alta high-press traps, exact bank-shot geometry, and sweeper-keeper.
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
    """Physics-exact 8-way PD steering minimizing next-tick velocity error."""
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
    if vx_after >= -0.15:
        return False
    hits, y_cross, _ = ray_crosses_x(bx, by, vx_after, vy_after, -pitch_hw + 12.0, pitch_hh, 10.0, 62)
    if hits and abs(y_cross) <= goal_hh + 40.0:
        return True
    if bx < -pitch_hw + 240.0 and vx_after < -1.0 and abs(by) < goal_hh + 80.0:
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
    block = 0.0
    for ox, oy, ovx, ovy in opps:
        pox = ox + ovx * 4.5
        poy = oy + ovy * 4.5
        d2, t = segment_point_dist_sq(ax, ay, bx, by, pox, poy)
        if 0.04 < t < 0.98:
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
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny

    u_perp_x = -v_perp_x / KICK_STRENGTH
    u_perp_y = -v_perp_y / KICK_STRENGTH
    u_perp_mag = math.hypot(u_perp_x, u_perp_y)
    if u_perp_mag > 0.72:
        scale = 0.72 / u_perp_mag
        u_perp_x *= scale
        u_perp_y *= scale
        u_perp_mag = 0.72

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
    if bx < -340.0:
        if abs(by) > goal_hh + 28.0:
            depth = clamp(20.0 + (ball_dist - 110.0) * 0.05, 19.0, 40.0)
        else:
            depth = clamp(25.0 + (ball_dist - 100.0) * 0.08, 22.0, 52.0)
    elif bx < 120.0:
        depth = clamp(36.0 + (ball_dist - 250.0) * 0.06, 30.0, 78.0)
    else:
        depth = clamp(65.0 + (bx - 120.0) * 0.08, 62.0, 110.0)

    target_x = -pitch_hw + depth
    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    lead_y = bvy * (5.5 if bvx < -0.5 else 3.5)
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
    goal_hh: float,
    br: float,
) -> tuple[float, float, float, float]:
    """
    Evaluate direct shots + wall bank shots.
    Returns (aim_x, aim_y, quality_score, best_gk_margin).
    """
    safe_y = goal_hh - GOALPOST_RADIUS - br - 5.0  # ~82
    gk_x, gk_y, gk_vx, gk_vy = opp_gk

    best_ax = pitch_hw
    best_ay = -safe_y if gk_y >= 0.0 else safe_y
    best_score = -1e9
    best_gk_margin = -999.0

    candidates = (-safe_y, -safe_y * 0.65, -safe_y * 0.28, 0.0, safe_y * 0.28, safe_y * 0.65, safe_y)
    for cy in candidates:
        dx = pitch_hw - ix
        dy = cy - iy
        dist = max(1.0, math.hypot(dx, dy))
        anx, any_ = dx / dist, dy / dist
        ux, uy = velocity_compensated_kick_dir(anx, any_, ivx, ivy)
        vx_a = ivx + KICK_STRENGTH * ux
        vy_a = ivy + KICK_STRENGTH * uy
        hits, y_g, t_g = ray_crosses_x(ix, iy, vx_a, vy_a, pitch_hw, pitch_hh, br, 70)
        if not hits or abs(y_g) > safe_y + 3.0:
            continue

        blk = lane_blocked_score(ix, iy, pitch_hw, cy, opps, 23.0)
        gk_pred_y = gk_y + gk_vy * min(t_g, 12) * 0.65
        gk_dist_y = abs(y_g - gk_pred_y)
        gk_max_reach = min(t_g, 48) * 2.15 + 24.0
        gk_margin = gk_dist_y - gk_max_reach

        score = gk_margin * 0.032 - blk * 2.3 - t_g * 0.025 + abs(cy) * 0.005
        if score > best_score:
            best_score = score
            best_ax = pitch_hw
            best_ay = cy
            best_gk_margin = gk_margin

    # Bank shot candidates when in attacking third
    if ix > 180.0:
        wall_y = pitch_hh - br
        for sign_w in (-1.0, 1.0):
            yw = sign_w * wall_y
            for target_gy in (-safe_y * 0.72, 0.0, safe_y * 0.72):
                dy1 = yw - iy
                dy2 = target_gy - yw
                if abs(dy1) < 25.0 or (dy1 * dy2 >= 0.0):
                    continue
                frac_x = abs(dy1) / (abs(dy1) + 2.0 * abs(dy2))
                bounce_x = ix + (pitch_hw - ix) * frac_x
                if bounce_x > pitch_hw - 35.0 or bounce_x < ix + 30.0:
                    continue
                dx = bounce_x - ix
                dy = yw - iy
                dist = max(1.0, math.hypot(dx, dy))
                anx, any_ = dx / dist, dy / dist
                ux, uy = velocity_compensated_kick_dir(anx, any_, ivx, ivy)
                vx_a = ivx + KICK_STRENGTH * ux
                vy_a = ivy + KICK_STRENGTH * uy
                hits, y_g, t_g = ray_crosses_x(ix, iy, vx_a, vy_a, pitch_hw, pitch_hh, br, 72)
                if not hits or abs(y_g) > safe_y + 2.0:
                    continue

                blk1 = lane_blocked_score(ix, iy, bounce_x, yw, opps, 22.0)
                blk2 = lane_blocked_score(bounce_x, yw, pitch_hw, y_g, opps, 22.0)
                blk = blk1 + blk2
                if blk > 0.70:
                    continue

                gk_pred_y = gk_y + gk_vy * min(t_g, 14) * 0.55
                gk_dist_y = abs(y_g - gk_pred_y)
                gk_max_reach = min(t_g, 48) * 2.05 + 24.0
                gk_margin = gk_dist_y - gk_max_reach
                score = gk_margin * 0.028 - blk * 2.0 - t_g * 0.028 - 0.28
                if score > best_score:
                    best_score = score
                    best_ax = bounce_x
                    best_ay = yw
                    best_gk_margin = gk_margin

    return best_ax, best_ay, best_score, best_gk_margin


class MatchMemory:
    __slots__ = ("gk_slot", "primary_slot", "fixo_slot", "last_tick", "rebound_timer")

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.fixo_slot: int = 2
        self.last_tick: int = -1
        self.rebound_timer: int = 0


class GingaFutsalBot:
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
        return {"type": "ready", "teamName": "GingaFutsal"}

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

        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.5  # ~85.5
        aim_corner_y = goal_hh - GOALPOST_RADIUS - br - 7.0  # ~80.0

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
        open_corner_y = -aim_corner_y if opp_gk[1] >= 0.0 else aim_corner_y

        # Detect incoming shot on our goal
        shot_threat = False
        shot_t = 99
        shot_y_line = by
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= -pitch_hw + 36.0 and tvx_b < -0.15 and abs(ty_b) <= goal_hh + 32.0:
                shot_threat = True
                shot_t = t
                shot_y_line = ty_b
                break

        # Persistent rebound-crash timer when an attacking shot is fired!
        if (bvx > 1.7) and (bx > 160.0) and (abs(by) < goal_hh + 135.0):
            mem.rebound_timer = 35
        elif mem.rebound_timer > 0:
            if bx < 220.0:
                mem.rebound_timer = 0
            else:
                mem.rebound_timer -= 1
        attack_shot_live = mem.rebound_timer > 0

        is_kickoff = (abs(bx) < 1.5 and abs(by) < 1.5 and (bvx * bvx + bvy * bvy) < 0.01)
        in_attack_corner = (bx > pitch_hw - 185.0) and (abs(by) > goal_hh + 6.0)

        # =========================================================
        # DYNAMIC 3-1 DIAMOND ROLE ASSIGNMENT
        # =========================================================
        best_gk = 0
        best_gk_score = 1e18
        for i in range(team_size):
            mx, my = mates[i][0], mates[i][1]
            sc = math.hypot(mx - (-pitch_hw + 38.0), my * 1.15)
            if i == mem.gk_slot:
                sc -= 160.0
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
            wrong_side_pen = 4.0 if mx > bx + 18.0 else 0.0
            sc = float(tti) + wrong_side_pen
            if i == mem.primary_slot:
                sc -= 2.8
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        fixo_slot = -1
        if others:
            fixo_ax = clamp(bx - 215.0, -pitch_hw + 145.0, 155.0)
            fixo_ay = clamp(by * 0.44, -135.0, 135.0)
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

        wing_top = -1
        wing_bot = -1
        if len(others) >= 2:
            if mates[others[0]][1] <= mates[others[1]][1]:
                wing_top, wing_bot = others[0], others[1]
            else:
                wing_top, wing_bot = others[1], others[0]
        elif len(others) == 1:
            wing_top = others[0]

        # =========================================================
        # TABELINHA PASS TARGET FINDER
        # =========================================================
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, open_corner_y)
        best_pass_val = 0.0
        cross_box_tapin = False

        if bx > -pitch_hw * 0.65:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _ = mates[i]
                min_dx = -195.0 if in_attack_corner else (-55.0 if bx > 340.0 else 42.0)
                if mx < bx + min_dx:
                    continue
                raw_dist = math.hypot(mx - bx, my - by)
                if raw_dist < 82.0 or raw_dist > 600.0:
                    continue
                t_lead = clamp(raw_dist / 4.4, 3.5, 15.0)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 35.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 35.0, pitch_hh - 35.0)

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps, 23.0)
                if blk >= 0.58:
                    continue

                gblk_top = lane_blocked_score(lead_x, lead_y, pitch_hw, -aim_corner_y, opps, 22.0)
                gblk_bot = lane_blocked_score(lead_x, lead_y, pitch_hw, aim_corner_y, opps, 22.0)
                min_gblk = min(gblk_top, gblk_bot)

                recv_space = min((math.hypot(ox - lead_x, oy - lead_y) for ox, oy, _, _ in opps), default=300.0)
                if recv_space < 36.0:
                    continue

                val = (lead_x - bx) * 0.011 + min(recv_space, 140.0) * 0.008 - blk * 2.5 - min_gblk * 1.1
                is_tapin = False
                if in_attack_corner and lead_x > pitch_hw - 285.0 and abs(lead_y) < goal_hh + 40.0:
                    val += 4.3
                    is_tapin = True
                elif lead_x > 370.0 and abs(lead_y) < goal_hh + 36.0 and abs(lead_y - opp_gk[1]) > 55.0:
                    val += 3.5
                    is_tapin = True
                elif lead_x > 310.0 and abs(lead_y) < goal_hh + 55.0:
                    val += 1.7

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = (lead_x, lead_y)
                    cross_box_tapin = is_tapin

        # =========================================================
        # COMPUTE ACTIONS PER PLAYER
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
            # ROLE 1: SWEEPER-KEEPER (GK)
            # ---------------------------------------------------------
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_box = (bx < -pitch_hw + 230.0) and (abs(by) < goal_hh + 78.0)
                gk_is_fastest = gk_tti <= best_mate_tti + 1 and gk_tti <= best_opp_tti + 2

                if shot_threat:
                    save_t = max(1, min(shot_t, gk_tti))
                    sx, sy, _, _ = traj[min(save_t, len(traj) - 1)]
                    if gk_tti <= shot_t and sx < -pitch_hw + 165.0 and px <= sx + 12.0:
                        tx = clamp(sx - 6.0, -pitch_hw + 16.0, -pitch_hw + 150.0)
                        ty = clamp(sy, -goal_hh + 14.0, goal_hh - 14.0)
                    else:
                        tx = -pitch_hw + 20.0
                        ty = clamp(shot_y_line, -goal_hh + 15.0, goal_hh - 15.0)
                    arrive_tau = 3.0
                elif in_box and gk_is_fastest and bx < -pitch_hw + 195.0:
                    tx = gk_ix - 13.0
                    ty = gk_iy
                    if px > gk_ix + 5.0:
                        tx = max(-pitch_hw + 18.0, gk_ix - 26.0)
                        ty = gk_iy + (25.0 if py >= gk_iy else -25.0)
                    arrive_tau = 3.6
                else:
                    tx, ty = gk_angle_bisector_pos(bx, by, bvx, bvy, pitch_hw, goal_hh)
                    arrive_tau = 6.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.85:
                        want_kick = True

            # ---------------------------------------------------------
            # ROLE 2: PRIMARY (BALL-CARRIER / PRESS LEADER / FINISHER)
            # ---------------------------------------------------------
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = min(
                    (math.hypot(ox - bx, oy - by) for ox, oy, _, _ in opps),
                    default=999.0,
                )
                in_def_danger = (bx < -pitch_hw * 0.42) and (best_opp_tti <= p_tti + 10)
                in_shoot_zone = (bx > 180.0) and (abs(by) < goal_hh + 165.0) and (not in_attack_corner)

                shot_ax, shot_ay, shot_q, shot_gk_margin = (pitch_hw, open_corner_y, -5.0, -999.0)
                if in_shoot_zone or bx > 140.0:
                    shot_ax, shot_ay, shot_q, shot_gk_margin = evaluate_best_shot(
                        ix, iy, ivx, ivy, opps, opp_gk, pitch_hw, pitch_hh, goal_hh, br
                    )

                want_dribble = False
                gk_off_line = opp_gk[0] < pitch_hw - 125.0

                if is_kickoff:
                    # Fast angled kickoff burst toward open flank/channel
                    aim_x, aim_y = pitch_hw, (aim_corner_y * 0.55 if opp_gk[1] < 0 else -aim_corner_y * 0.55)
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 100.0:
                        aim_x, aim_y = pass_target_pt
                    else:
                        aim_x = bx + 440.0
                        aim_y = clamp(by * 1.05, -pitch_hh + 45.0, pitch_hh - 45.0)
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                    else:
                        # Cutback cross to penalty spot / far post
                        aim_x = pitch_hw - 135.0
                        aim_y = -48.0 if by > 0.0 else 48.0
                elif in_shoot_zone:
                    # 1. Cross-box square pass to wide-open far-post Pivot!
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and abs(by) > 62.0
                        and not (bx > 530.0 and shot_gk_margin > -8.0)
                    ):
                        aim_x, aim_y = pass_target_pt
                    # 2. Don't waste long shots into GK's hands — pass or carry deeper!
                    elif (
                        bx < 425.0
                        and shot_gk_margin < -20.0
                        and not gk_off_line
                        and opp_close > 85.0
                    ):
                        if pass_target_slot != -1 and best_pass_val > 1.4:
                            aim_x, aim_y = pass_target_pt
                        else:
                            want_dribble = True
                            stretch_y = -120.0 if by <= 0.0 else 120.0
                            aim_x = min(pitch_hw - 90.0, bx + 220.0)
                            aim_y = clamp(by * 0.52 + stretch_y * 0.48, -180.0, 180.0)
                    elif shot_q < -0.95 and pass_target_slot != -1 and best_pass_val > 1.1:
                        aim_x, aim_y = pass_target_pt
                    else:
                        aim_x, aim_y = shot_ax, shot_ay
                elif pass_target_slot != -1 and bx > -280.0 and (opp_close < 130.0 or best_pass_val > 1.6):
                    aim_x, aim_y = pass_target_pt
                elif we_have_control and opp_close > 105.0 and bx < 340.0:
                    want_dribble = True
                    nearest_opp = min(opps, key=lambda o: (o[0] - bx) ** 2 + (o[1] - by) ** 2)
                    evade_y = -125.0 if nearest_opp[1] > by else 125.0
                    aim_x = min(pitch_hw - 90.0, bx + 260.0)
                    aim_y = clamp(by * 0.50 + evade_y * 0.50, -pitch_hh + 65.0, pitch_hh - 65.0)
                else:
                    aim_x, aim_y = shot_ax, shot_ay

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

                if is_kickoff:
                    # Full-speed kickoff sprint directly through the strike point
                    tx, ty = ix, iy
                    arrive_tau = 2.0
                elif behind_ball > -4.0:
                    if perp_err < 14.0 and dist_ball < 82.0:
                        tx, ty = ix, iy
                        arrive_tau = 3.2 if not want_dribble else 4.0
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
                    arrive_tau = 4.4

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
                        # 1. Direct OR Bank shot into opponent goal mouth — gated by GK saveability!
                        hits_goal, y_goal, t_goal = ray_crosses_x(
                            bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 70
                        )
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.4:
                            gk_pred_y = opp_gk[1] + opp_gk[3] * min(t_goal, 12) * 0.65
                            gk_reach = min(t_goal, 48) * 2.15 + 24.0
                            shot_beats_gk = abs(y_goal - gk_pred_y) > gk_reach - 18.0
                            if bx > 405.0 or shot_beats_gk or gk_off_line or (opp_close < 75.0 and bx > 200.0):
                                want_kick = True

                        # 2. Defensive emergency clear
                        if not want_kick and in_def_danger and vx_a > 1.1:
                            want_kick = True

                        # 3. Scrum / wall-pin escape
                        if (
                            not want_kick
                            and opp_close < 42.0
                            and (bvx * bvx + bvy * bvy) < 0.55
                            and vx_a > 0.65
                        ):
                            want_kick = True

                        # 4. Aligned Pass / Cutback / Pressured drive
                        if not want_kick and not want_dribble and v_mag > 1.0:
                            cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                            if in_attack_corner and cos_align > 0.85:
                                want_kick = True
                            elif pass_target_slot != -1 and cos_align > 0.90:
                                want_kick = True
                            elif bx > 350.0 and cos_align > 0.92 and opp_close < 100.0:
                                want_kick = True
                            elif opp_close < 75.0 and cos_align > 0.80 and vx_a > 0.8:
                                want_kick = True
                            elif is_kickoff and cos_align > 0.82:
                                want_kick = True

            # ---------------------------------------------------------
            # ROLE 3: FIXO (REST-DEFENSE ANCHOR & SHOT BLOCKER)
            # ---------------------------------------------------------
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                if is_kickoff:
                    tx, ty = -215.0, 0.0
                    arrive_tau = 7.5
                elif f_tti <= 9 and f_tti <= best_opp_tti + 1 and bx < 160.0:
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 3.6
                elif we_have_control:
                    tx = clamp(bx - 205.0, -pitch_hw + 145.0, 185.0)
                    ty = clamp(by * 0.44, -150.0, 150.0)
                    arrive_tau = 7.8
                else:
                    if bx < -200.0:
                        frac = 0.52
                        tx = clamp(bx * (1.0 - frac) + (-pitch_hw) * frac, -pitch_hw + 118.0, -210.0)
                        ty = clamp(by * (1.0 - frac), -goal_hh - 35.0, goal_hh + 35.0)
                    else:
                        tx = clamp(bx * 0.64 + (-pitch_hw) * 0.36, -pitch_hw + 135.0, 95.0)
                        ty = clamp(by * 0.58, -170.0, 170.0)
                    for ox, oy, _, _ in opps:
                        if ox < bx - 35.0 and ox < -80.0 and abs(oy) < 175.0:
                            tx = min(tx, ox - 30.0)
                            ty = ty * 0.45 + oy * 0.55
                            break
                    arrive_tau = 6.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.95:
                        want_kick = True

            # ---------------------------------------------------------
            # ROLE 4 & 5: ALAS & PIVOT (3v2 BOX OVERLOAD + ONE-TIMERS + PRESSÃO ALTA)
            # ---------------------------------------------------------
            else:
                is_top = (slot == wing_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                if is_kickoff:
                    tx = 50.0
                    ty = lane_sign * 145.0
                    arrive_tau = 6.5
                elif (w_tti <= 13 and w_tti <= best_opp_tti + 2 and bx > 120.0) or (
                    bx > 450.0 and abs(by) < 160.0 and w_tti <= best_opp_tti + 3
                ):
                    # Velocity-compensated ONE-TIMER / REBOUND finish toward open corner!
                    gx_w = pitch_hw - w_ix
                    gy_w = open_corner_y - w_iy
                    gl_w = max(1e-4, math.hypot(gx_w, gy_w))
                    snx, sny = velocity_compensated_kick_dir(gx_w / gl_w, gy_w / gl_w, w_ivx, w_ivy)
                    tx = w_ix - snx * (pr + br * 0.65)
                    ty = w_iy - sny * (pr + br * 0.65)
                    arrive_tau = 3.0
                elif attack_shot_live:
                    # Persistent rebound-crash inside the box!
                    tx = pitch_hw - 120.0
                    ty = lane_sign * 56.0
                    arrive_tau = 4.4
                elif we_have_control:
                    if not ball_on_my_side:
                        # PIVOT: high far-post target striker!
                        if bx > 150.0:
                            tx = clamp(bx + 175.0, 380.0, pitch_hw - 95.0)
                            ty = lane_sign * clamp(112.0 - max(0.0, (bx - 190.0) * 0.25), 48.0, 118.0)
                        else:
                            tx = clamp(bx + 235.0, -60.0, pitch_hw - 105.0)
                            ty = lane_sign * 142.0
                    else:
                        # SUPPORT ALA: dangerous half-space / near-post 3v2 overload!
                        if in_attack_corner:
                            tx = pitch_hw - 160.0
                            ty = lane_sign * 34.0
                        elif bx > 280.0:
                            tx = clamp(bx + 110.0, 380.0, pitch_hw - 130.0)
                            ty = lane_sign * 122.0
                        else:
                            tx = clamp(bx + 90.0, -200.0, pitch_hw - 145.0)
                            ty = lane_sign * 182.0
                    arrive_tau = 7.2
                else:
                    if ball_on_my_side:
                        if bx > 240.0:
                            # PRESSÃO ALTA: trap opponent deep in their own third!
                            tx = clamp(bx - 42.0, 160.0, pitch_hw - 140.0)
                            ty = clamp(by - lane_sign * 68.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                        else:
                            tx = clamp(bx - 100.0, -pitch_hw + 185.0, 240.0)
                            ty = clamp(
                                by - lane_sign * 55.0 if abs(by) > 190.0 else by + lane_sign * 42.0,
                                -pitch_hh + 55.0,
                                pitch_hh - 55.0,
                            )
                    else:
                        if bx < -220.0:
                            tx = -pitch_hw + 215.0
                            ty = lane_sign * 92.0
                        else:
                            tx = clamp(bx - 85.0, -pitch_hw + 210.0, 250.0)
                            ty = lane_sign * 110.0
                    arrive_tau = 6.5

                # One-timer finish or forward clear
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2:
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
                    min_sep = 50.0 if slot != best_prim else 34.0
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
    bot = GingaFutsalBot()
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
