#!/usr/bin/env python3
"""
BavariaSweeperFC (team_06) — Pure Heuristic 5v5 HaxBall Controller (`huge` stadium).
Tactical Identity: Guardiola/Neuer Sweeper-Keeper + Futsal 5v4 Flying-Keeper Power Play
+ 1-2-1 Diamond Passing Triangles + Rebound-Crash Corner Rockets & Far-Post One-Timers.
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
    """Physics-aware 8-way PD steering controller."""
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
    """Simulate ball forward with exact damping, sideline bounces, and endline wall bounces."""
    traj: list[tuple[float, float, float, float]] = [(bx, by, bvx, bvy)]
    x, y, vx, vy = bx, by, bvx, bvy
    max_x = pitch_hw - br
    max_y = pitch_hh - br
    goal_open_y = goal_hh - br * 0.45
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
    max_ticks: int = 68,
) -> tuple[bool, float, int]:
    """Simulate damped ball (including sideline bounces) to see if it crosses target_x."""
    if (target_x > x0 and vx <= 0.08) or (target_x < x0 and vx >= -0.08):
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
    """Return True if post-kick velocity threatens our own goal (including via wall bounce)."""
    if vx_after >= -0.15:
        return False
    hits, y_cross, _ = ray_crosses_x(bx, by, vx_after, vy_after, -pitch_hw + 12.0, pitch_hh, 10.0, 62)
    if hits and abs(y_cross) <= goal_hh + 42.0:
        return True
    if bx < -pitch_hw + 240.0 and vx_after < -0.9 and abs(by) < goal_hh + 80.0:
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
    """Return blockage score (0.0 = wide open, >=1.0 = blocked)."""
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


def sweeper_gk_pos(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    pitch_hw: float,
    goal_hh: float,
    we_have_control: bool,
    best_opp_tti: int,
) -> tuple[float, float]:
    """
    Guardiola/Neuer Sweeper-Keeper positioning (anti-counter hardened for QF):
    - Exact angle-bisector when defending own half or under threat.
    - High sweeper-midfield line (safely behind max kick range) only during deep sustained attack.
    """
    max_back_travel = 570.0 + max(0.0, -bvx) * 65.0
    safe_high_x = bx - max_back_travel

    if bx > 380.0 and we_have_control and best_opp_tti > 16 and bvx > -0.3:
        target_x = clamp(safe_high_x, -pitch_hw + 95.0, -410.0)
        target_y = clamp(by * 0.24, -goal_hh * 0.74, goal_hh * 0.74)
        return target_x, target_y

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
        depth = clamp(24.0 + (ball_dist - 110.0) * 0.085, 22.0, 58.0)
    elif bx < 120.0:
        depth = clamp(38.0 + (bx + 260.0) * 0.19, 34.0, 112.0)
    else:
        depth = clamp(72.0 + (bx - 120.0) * 0.14, 62.0, 145.0)
        if best_opp_tti <= 7:
            depth = min(depth, 88.0)

    target_x = -pitch_hw + depth
    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    target_y = clamp(target_y + bvy * 4.5, -goal_hh + 16.0, goal_hh - 16.0)
    return target_x, target_y


class MatchMemory:
    __slots__ = ("gk_slot", "primary_slot", "fixo_slot", "last_tick")

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.fixo_slot: int = 2
        self.last_tick: int = -1


class BavariaSweeperBot:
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
        return {"type": "ready", "teamName": "BavariaSweeperFC"}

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

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.5  # 85.5
        aim_corner_y = goal_hh - GOALPOST_RADIUS - br - 5.5  # 81.5 (tighter corner rockets!)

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
        we_have_control = best_mate_tti <= best_opp_tti + 3

        opp_gk = min(opps, key=lambda o: (o[0] - pitch_hw) ** 2 + o[1] ** 2)
        opp_close_ball = min((math.hypot(ox - bx, oy - by) for ox, oy, _, _ in opps), default=999.0)

        # Detect incoming shot on our goal
        shot_threat = False
        shot_t = 99
        shot_y_line = 0.0
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= -pitch_hw + 36.0 and tvx_b < -0.15 and abs(ty_b) <= goal_hh + 32.0:
                shot_threat = True
                shot_t = t
                shot_y_line = ty_b
                break

        # Detect live attacking shot in flight (triggers rebound-crash!)
        attack_shot_live = (bvx > 1.70) and (bx > 155.0) and (abs(by) < goal_hh + 135.0)

        # --- Dynamic Role Assignment with Hysteresis ---
        best_gk = 0
        best_gk_score = 1e18
        for i in range(team_size):
            mx, my = mates[i][0], mates[i][1]
            sc = math.hypot(mx - (-pitch_hw + 40.0), my * 1.15)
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
            wrong_side_pen = 4.0 if mx > bx + 20.0 else 0.0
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
            fixo_ax = clamp(bx - 210.0, -pitch_hw + 145.0, 175.0)
            fixo_ay = clamp(by * 0.45, -135.0, 135.0)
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

        is_kickoff = (abs(bx) < 1.5 and abs(by) < 1.5 and (bvx * bvx + bvy * bvy) < 0.01)
        open_goal_y = -aim_corner_y if opp_gk[1] >= 0.0 else aim_corner_y
        in_attack_corner = (bx > pitch_hw - 185.0) and (abs(by) > goal_hh + 8.0)

        # --- Fast 3-Point Best Shot Target Scan ---
        def find_best_shot_y(sx: float, sy: float) -> tuple[float, float]:
            best_y = open_goal_y
            best_sc = 1e9
            best_blk = 1e9
            for cy in (-aim_corner_y, 0.0, aim_corner_y):
                blk = lane_blocked_score(sx, sy, pitch_hw, cy, opps, 23.0)
                gk_d = abs(cy - opp_gk[1])
                gk_pen = max(0.0, (78.0 - gk_d) / 78.0) * 1.15
                sc = blk + gk_pen - (0.14 if cy != 0.0 else 0.0)
                if sc < best_sc:
                    best_sc = sc
                    best_y = cy
                    best_blk = blk
            return best_y, best_blk

        # --- Triangle Pass & Far-Post Tap-In Finder ---
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, open_goal_y)
        best_pass_val = 0.0
        cross_box_tapin = False

        if bx > -pitch_hw * 0.65:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _ = mates[i]
                min_dx = -210.0 if in_attack_corner else (-25.0 if bx > 350.0 else 50.0)
                if mx < bx + min_dx:
                    continue
                raw_dist = math.hypot(mx - bx, my - by)
                if raw_dist < 88.0 or raw_dist > 600.0:
                    continue
                t_lead = clamp(raw_dist / 4.5, 3.5, 14.5)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 35.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 35.0, pitch_hh - 35.0)

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps, 23.0)
                if blk >= 0.56:
                    continue

                goal_blk_top = lane_blocked_score(lead_x, lead_y, pitch_hw, -aim_corner_y, opps, 22.0)
                goal_blk_bot = lane_blocked_score(lead_x, lead_y, pitch_hw, aim_corner_y, opps, 22.0)
                min_gblk = min(goal_blk_top, goal_blk_bot)

                recv_opp_d = min((math.hypot(ox - lead_x, oy - lead_y) for ox, oy, _, _ in opps), default=999.0)
                open_bonus = clamp((recv_opp_d - 52.0) * 0.014, -0.7, 1.4)

                val = (lead_x - bx) * 0.012 + open_bonus - blk * 2.5 - min_gblk * 1.1
                # Counter-attack breakaway bonus: punish high 4-0 rotations on turnover!
                if bx < 120.0 and lead_x > bx + 180.0 and recv_opp_d > 95.0:
                    val += 1.25
                is_tapin = False
                if in_attack_corner and lead_x > pitch_hw - 285.0 and abs(lead_y) < goal_hh + 38.0:
                    val += 4.4
                    is_tapin = True
                elif lead_x > 385.0 and abs(lead_y) < goal_hh + 35.0 and abs(lead_y - opp_gk[1]) > 60.0:
                    val += 3.4
                    is_tapin = True
                elif lead_x > 325.0 and abs(lead_y) < goal_hh + 55.0:
                    val += 1.65

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = (lead_x, lead_y)
                    cross_box_tapin = is_tapin

        # --- Compute Action per Player ---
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
            # ROLE 1: SWEEPER-KEEPER (Neuer / High-Line Anchor)
            # =========================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_sweep_zone = (
                    (bx < -pitch_hw + 240.0 and abs(by) < goal_hh + 85.0)
                    or (bx < -240.0 and gk_tti + 3 < best_opp_tti and gk_tti <= best_mate_tti)
                )
                gk_is_fastest = gk_tti <= best_mate_tti + 1 and gk_tti <= best_opp_tti + 2

                if shot_threat:
                    save_t = max(1, min(shot_t, gk_tti))
                    sx, sy, _, _ = traj[min(save_t, len(traj) - 1)]
                    if gk_tti < shot_t and sx > -pitch_hw + 18.0 and px <= sx + 10.0:
                        tx = clamp(sx - 8.0, -pitch_hw + 16.0, -pitch_hw + 155.0)
                        ty = clamp(sy, -goal_hh + 12.0, goal_hh - 12.0)
                    else:
                        tx = -pitch_hw + 22.0
                        ty = clamp(shot_y_line, -goal_hh + 13.0, goal_hh - 13.0)
                    arrive_tau = 3.0
                elif in_sweep_zone and gk_is_fastest:
                    # +1 Spare Man distribution: line up behind ball aiming toward open flank!
                    best_out_y = 180.0 if by < 0.0 else -180.0
                    best_out_sc = -1e9
                    for oi in outfield:
                        omx, omy = mates[oi][0], mates[oi][1]
                        if omx > gk_ix + 80.0:
                            od = min((math.hypot(ox - omx, oy - omy) for ox, oy, _, _ in opps), default=200.0)
                            osc = od + (omx - gk_ix) * 0.15
                            if osc > best_out_sc:
                                best_out_sc = osc
                                best_out_y = omy
                    gdx = (gk_ix + 320.0) - gk_ix
                    gdy = best_out_y - gk_iy
                    gl = max(1e-4, math.hypot(gdx, gdy))
                    tx = gk_ix - (gdx / gl) * 14.0
                    ty = gk_iy - (gdy / gl) * 14.0
                    if px > gk_ix + 5.0:
                        tx = max(-pitch_hw + 18.0, gk_ix - 26.0)
                        ty = gk_iy + (26.0 if py >= gk_iy else -26.0)
                    arrive_tau = 3.5
                else:
                    tx, ty = sweeper_gk_pos(
                        bx, by, bvx, bvy, pitch_hw, goal_hh,
                        we_have_control, best_opp_tti
                    )
                    arrive_tau = 3.6 if (bx < 0.0 and not we_have_control) else 5.6

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.85:
                        want_kick = True

            # =========================================================
            # ROLE 2: PRIMARY (BALL-WINNER / PIVOT / CORNER ROCKET SHOOTER)
            # =========================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = opp_close_ball

                in_def_danger = (bx < -pitch_hw * 0.44) and (best_opp_tti <= p_tti + 10)
                in_shoot_zone = (bx > 210.0) and (abs(by) < goal_hh + 150.0) and (not in_attack_corner)
                free_dribble_space = (opp_close > 92.0) and (-200.0 < bx < 310.0) and (not in_def_danger)

                if is_kickoff:
                    aim_x, aim_y = pitch_hw, open_goal_y * 0.38
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 100.0:
                        aim_x, aim_y = pass_target_pt
                    else:
                        aim_x = bx + 420.0
                        aim_y = clamp(by * 0.92, -pitch_hh + 55.0, pitch_hh - 55.0)
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                    else:
                        aim_x = pitch_hw - 170.0
                        aim_y = -46.0 if by > 0.0 else 46.0
                elif in_shoot_zone:
                    shot_y, shot_blk = find_best_shot_y(ix, iy)
                    aim_x, aim_y = pitch_hw, shot_y

                    # Guardiola vs Simeone low block: prioritize low cut-back / cross-box tap-in when shot lane is crowded!
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and abs(by) > 58.0
                        and not (bx > 530.0 and shot_blk < 0.24)
                    ):
                        aim_x, aim_y = pass_target_pt
                    elif shot_blk > 0.38 and pass_target_slot != -1 and best_pass_val > 1.10:
                        aim_x, aim_y = pass_target_pt
                elif pass_target_slot != -1 and bx > -280.0 and (
                    (opp_close < 105.0 and best_pass_val > 1.15)
                    or opp_close < 140.0
                    or best_pass_val > 1.50
                ):
                    aim_x, aim_y = pass_target_pt
                else:
                    aim_x, aim_y = pitch_hw, open_goal_y * 0.52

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
                    tx, ty = 0.0, 0.0
                    arrive_tau = 1.5
                elif behind_ball > -4.0:
                    if perp_err < 14.0 and dist_ball < 82.0:
                        tx, ty = ix, iy
                        arrive_tau = 2.6 if not we_have_control else 2.8
                    else:
                        tx, ty = app_x, app_y
                        arrive_tau = 3.2 if not we_have_control else 3.9
                else:
                    side_sign = -1.0 if py < iy else 1.0
                    if abs(py - iy) < 8.0:
                        side_sign = -1.0 if iy > 0.0 else 1.0
                    test_y = iy + side_sign * 42.0
                    if abs(test_y) > pitch_hh - 20.0:
                        side_sign = -side_sign
                    arc_r = pr + br + 18.0
                    tx = ix - strike_nx * (strike_dist + 12.0) - strike_ny * (side_sign * arc_r)
                    ty = iy - strike_ny * (strike_dist + 12.0) + strike_nx * (side_sign * arc_r)
                    arrive_tau = 4.1

                tx = clamp(tx, -pitch_hw - 30.0, pitch_hw + 30.0)
                ty = clamp(ty, -pitch_hh - 22.0, pitch_hh + 22.0)

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    v_mag = math.hypot(vx_a, vy_a)

                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        # 1. Corner rocket / rebound-generating shot on opponent goal!
                        hits_goal, y_goal, t_goal = ray_crosses_x(
                            bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68
                        )
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.5 and t_goal <= 64:
                            gk_straight_in_way = (
                                (bx < 430.0)
                                and (abs(y_goal - opp_gk[1]) < 40.0)
                                and (opp_close > 65.0)
                            )
                            if not gk_straight_in_way:
                                # Prefer far-post tap-in if ball is wide and teammate is wide open
                                if not (cross_box_tapin and abs(by) > 76.0 and abs(y_goal - opp_gk[1]) < 62.0):
                                    want_kick = True

                        # 2. Defensive emergency clear
                        if not want_kick and in_def_danger and vx_a > 1.15:
                            want_kick = True

                        # 3. Scrum / wall-pin pop-out
                        if (
                            not want_kick
                            and opp_close < 44.0
                            and (bvx * bvx + bvy * bvy) < 0.55
                            and vx_a > 0.65
                        ):
                            want_kick = True

                        # 4. Crisp 1-2 pass / cut-back / press-beating drive
                        if not want_kick and v_mag > 1.0:
                            cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                            if in_attack_corner and cos_align > 0.82:
                                want_kick = True
                            elif pass_target_slot != -1 and cos_align > 0.88 and (
                                not free_dribble_space
                                or best_pass_val > 1.55
                                or cross_box_tapin
                                or (opp_close < 95.0 and best_pass_val > 1.15)
                            ):
                                want_kick = True
                            elif bx > 300.0 and cos_align > 0.92 and opp_close < 92.0:
                                want_kick = True
                            elif opp_close < 74.0 and cos_align > 0.80 and vx_a > 0.8:
                                want_kick = True
                            elif is_kickoff and cos_align > 0.82:
                                want_kick = True

            # =========================================================
            # ROLE 3: FIXO (HIGH-LINE ANCHOR / PENALTY-SPOT TRAILER)
            # =========================================================
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                if is_kickoff:
                    tx, ty = -205.0, 0.0
                    arrive_tau = 7.5
                elif f_tti <= 10 and f_tti <= best_opp_tti + 1 and bx < 220.0:
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 3.5
                elif we_have_control:
                    if bx > 390.0:
                        # Third-Man late surge into penalty-spot gap for cut-back & rebound rockets!
                        tx = clamp(bx - 135.0, 345.0, 540.0)
                        ty = clamp(-by * 0.30, -82.0, 82.0)
                        arrive_tau = 4.8
                    else:
                        tx = clamp(bx - 195.0, -pitch_hw + 160.0, 260.0)
                        ty = clamp(by * 0.42, -145.0, 145.0)
                        arrive_tau = 6.8
                else:
                    tx = clamp(bx * 0.64 + (-pitch_hw) * 0.36, -pitch_hw + 135.0, 85.0)
                    ty = clamp(by * 0.58, -175.0, 175.0)
                    for ox, oy, _, _ in opps:
                        if ox < bx - 30.0 and ox < -40.0 and abs(oy) < 185.0:
                            tx = min(tx, ox - 28.0)
                            ty = ty * 0.45 + oy * 0.55
                            break
                    arrive_tau = 5.4

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 66)
                        if (hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.3) or vx_a > 0.95:
                            want_kick = True

            # =========================================================
            # ROLE 4 & 5: ALAS (FAR-POST ONE-TIMER POACHERS / SIDELINE TRAP)
            # =========================================================
            else:
                is_top = (slot == ala_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                if is_kickoff:
                    tx = -14.0
                    ty = lane_sign * 148.0
                    arrive_tau = 5.8
                elif w_tti <= 15 and w_tti <= best_opp_tti + 2 and bx > 120.0:
                    # Active one-timer setup! Align behind intercept point toward open goal corner!
                    shot_y, _ = find_best_shot_y(w_ix, w_iy)
                    gx = pitch_hw - w_ix
                    gy = shot_y - w_iy
                    glen = max(1e-4, math.hypot(gx, gy))
                    snx, sny = velocity_compensated_kick_dir(gx / glen, gy / glen, w_ivx, w_ivy)
                    tx = w_ix - snx * (pr + br * 0.65)
                    ty = w_iy - sny * (pr + br * 0.65)
                    arrive_tau = 2.9
                elif attack_shot_live:
                    # Crash the 6-yard box on live shots to bury any GK rebound!
                    tx = pitch_hw - 118.0
                    ty = lane_sign * 54.0
                    arrive_tau = 4.2
                elif we_have_control:
                    if not ball_on_my_side:
                        # Weak-side Ala: Explosive Third-Man blind-side far-post sprint!
                        if bx > 170.0:
                            tx = clamp(bx + 190.0, 410.0, pitch_hw - 88.0)
                            ty = lane_sign * clamp(98.0 - max(0.0, (bx - 220.0) * 0.22), 46.0, 106.0)
                            arrive_tau = 4.4
                        else:
                            tx = clamp(bx + 235.0, -45.0, pitch_hw - 105.0)
                            ty = lane_sign * 152.0
                            arrive_tau = 6.2
                    else:
                        if in_attack_corner:
                            tx = pitch_hw - 180.0
                            ty = lane_sign * 32.0
                            arrive_tau = 5.0
                        else:
                            # Half-space width to stretch compact low block & instant counter-press!
                            tx = clamp(bx + 70.0, -195.0, pitch_hw - 150.0)
                            ty = lane_sign * 185.0
                            arrive_tau = 6.2
                else:
                    # Solid 4-defender shape out of possession (futsal sideline trap + central tuck)
                    if ball_on_my_side:
                        if bx > 120.0 and abs(by) > 210.0 and w_tti <= 18:
                            tx = clamp(bx - 42.0, -pitch_hw + 185.0, pitch_hw - 80.0)
                            ty = clamp(by * 0.72, -pitch_hh + 52.0, pitch_hh - 52.0)
                        else:
                            tx = clamp(bx - 98.0, -pitch_hw + 185.0, 245.0)
                            ty = clamp(by * 0.78 + lane_sign * 34.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                    else:
                        # Staggered cover shadow (flotar) vs 4-0 back-door cuts!
                        tx = clamp(bx - 110.0, -pitch_hw + 195.0, 240.0)
                        ty = lane_sign * 104.0
                        for ox, oy, _, _ in opps:
                            if ox < bx - 25.0 and ox < 180.0 and (oy * lane_sign > 15.0):
                                tx = min(tx, max(-pitch_hw + 165.0, ox - 24.0))
                                ty = ty * 0.45 + oy * 0.55
                                break
                    arrive_tau = 5.8

                # One-timer finish or defensive clear
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, t_goal = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2 and t_goal <= 65:
                            want_kick = True
                        elif vx_a > 1.35 and bx < -130.0:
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
    bot = BavariaSweeperBot()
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
