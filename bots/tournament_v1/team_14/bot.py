#!/usr/bin/env python3
"""
DeaBergamoFC — 5v5 HaxBall Pure Heuristic Bot for `huge` stadium.
Tactical Identity: Gian Piero Gasperini's Atalanta ("La Dea") meets 5v5 Futsal.
  - Aggressive Man-Oriented High Press + Passing-Lane Shadowing
  - Asymmetric Wingback Overloads & Weak-Side Far-Post Box Crashing
  - Vertical Transitions, Cross-Box Cutbacks & Rebound Farming
  - Exact Velocity-Compensated Aiming & Unsaveable-Shot Detection
  - Sweeper-Keeper (Portero-Jugador) with Trajectory Interception & Bisector Positioning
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
    """Physics-aware 8-way PD steering controller with zero overshoot."""
    dx = tx - px
    dy = ty - py
    dist = math.hypot(dx, dy)
    if dist < 1.3 and (pvx * pvx + pvy * pvy) < 0.03:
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
    max_ticks: int = 70,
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
    if vx_after >= -0.15:
        return False
    hits, y_cross, _ = ray_crosses_x(bx, by, vx_after, vy_after, -pitch_hw + 12.0, pitch_hh, 10.0, 65)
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
    corridor_r: float = 26.0,
) -> float:
    """Return blockage score (0.0 = clear, >=1.0 = blocked by opponent)."""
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
    """Compute exact unit kick normal u so that (bvel + KICK_STRENGTH * u) aligns with (aim_nx, aim_ny)."""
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
    """Angle-bisector GK position with dynamic depth (sweeper-keeper when safe, tight on line in box)."""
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
    if bx < -350.0:
        # Tight box protection; step slightly out on central breakaways, stay tight on wide angles
        if abs(by) > goal_hh + 20.0:
            depth = 22.0
        else:
            depth = clamp(24.0 + (ball_dist - 100.0) * 0.11, 22.0, 62.0)
    elif bx > 120.0:
        # Portero-Jugador: step up slightly as sweeper-keeper when we press high
        depth = clamp(65.0 + (bx - 120.0) * 0.08, 60.0, 115.0)
    else:
        depth = clamp(36.0 + (ball_dist - 240.0) * 0.06, 30.0, 82.0)

    target_x = -pitch_hw + depth

    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    lead_y = bvy * (5.0 if bvx < -0.5 else 3.5)
    target_y = clamp(target_y + lead_y, -goal_hh + 16.0, goal_hh - 16.0)
    return target_x, target_y


def best_shot_aim_y(
    ix: float,
    iy: float,
    opps: list[tuple[float, float, float, float]],
    opp_gk: tuple[float, float, float, float],
    pitch_hw: float,
    aim_corner_y: float,
) -> tuple[float, float]:
    """Scan 5 goal-mouth targets and pick the cleanest corner away from opp GK and blockers."""
    candidates = (-aim_corner_y, -aim_corner_y * 0.55, 0.0, aim_corner_y * 0.55, aim_corner_y)
    best_y = -aim_corner_y if opp_gk[1] >= 0.0 else aim_corner_y
    best_score = -1e9
    best_blk = 1.0
    for cy in candidates:
        blk = lane_blocked_score(ix, iy, pitch_hw, cy, opps, 24.0)
        gk_dist = abs(cy - opp_gk[1])
        # Favor corners away from GK and clear lanes
        corner_bonus = abs(cy) / max(1.0, aim_corner_y) * 0.25
        score = -blk * 2.2 + min(gk_dist, 130.0) * 0.014 + corner_bonus
        if score > best_score:
            best_score = score
            best_y = cy
            best_blk = blk
    return best_y, best_blk


class MatchMemory:
    """Per-match hysteresis & counter-press memory."""

    __slots__ = ("gk_slot", "primary_slot", "last_tick", "last_control_tick")

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.last_tick: int = -1
        self.last_control_tick: int = -100


class DeaBergamoBot:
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
        return {"type": "ready", "teamName": "DeaBergamoFC"}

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

        # Canonical ball state (attacking +X)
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
        we_have_control = best_mate_tti <= best_opp_tti + 2
        if we_have_control:
            mem.last_control_tick = tick
        counter_press_active = (not we_have_control) and (tick - mem.last_control_tick <= 32) and (bx > -180.0)

        opp_gk_idx = min(range(len(opps)), key=lambda idx: (opps[idx][0] - pitch_hw) ** 2 + opps[idx][1] ** 2)
        opp_gk = opps[opp_gk_idx]
        opp_carrier_idx = min(range(len(opps)), key=lambda idx: opp_tti[idx][0])

        # Detect incoming shot on our goal
        shot_threat = False
        shot_t = 99
        shot_y = 0.0
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= -pitch_hw + 36.0 and tvx_b < -0.15 and abs(ty_b) <= goal_hh + 28.0:
                shot_threat = True
                shot_t = t
                shot_y = ty_b
                break

        # Detect live attacking shot in flight (triggers box-crashing rebound hunters!)
        attack_shot_live = (bvx > 1.7) and (bx > 150.0) and (abs(by) < goal_hh + 135.0)

        # --- Dynamic Role Assignment ---
        # 1. GK: sticky closest to own goal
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

        # 2. Primary (Ball-Winner / High Presser / Carrier)
        best_prim = outfield[0] if outfield else 0
        best_prim_score = 1e18
        for i in outfield:
            tti = mate_tti[i][0]
            mx = mates[i][0]
            wrong_side_pen = 4.0 if mx > bx + 20.0 else 0.0
            sc = float(tti) + wrong_side_pen
            if i == mem.primary_slot:
                sc -= 2.6
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        # 3. Libero / Central Sweeper (Fixo)
        cb_slot = -1
        if others:
            cb_anchor_x = clamp(bx - 210.0, -pitch_hw + 145.0, 170.0)
            cb_anchor_y = clamp(by * 0.42, -125.0, 125.0)
            cb_slot = min(
                others,
                key=lambda i: math.hypot(mates[i][0] - cb_anchor_x, mates[i][1] - cb_anchor_y),
            )
            others = [i for i in others if i != cb_slot]

        # 4. Wingbacks (Top & Bottom — Gasperini's engine!)
        wb_top = -1
        wb_bot = -1
        if len(others) >= 2:
            if mates[others[0]][1] <= mates[others[1]][1]:
                wb_top, wb_bot = others[0], others[1]
            else:
                wb_top, wb_bot = others[1], others[0]
        elif len(others) == 1:
            if mates[others[0]][1] <= 0.0:
                wb_top = others[0]
            else:
                wb_bot = others[0]

        # Gasperini Man-to-Man Assignments for Wingbacks when defending
        # Pick the 2 most dangerous non-GK, non-carrier opponents (furthest toward our goal)
        dangerous_opps = [
            idx for idx in range(len(opps)) if idx != opp_gk_idx and idx != opp_carrier_idx
        ]
        dangerous_opps.sort(key=lambda idx: opps[idx][0])  # smallest x = closest to our goal
        mark_for_top: tuple[float, float, float, float] | None = None
        mark_for_bot: tuple[float, float, float, float] | None = None
        if len(dangerous_opps) >= 2:
            o1 = opps[dangerous_opps[0]]
            o2 = opps[dangerous_opps[1]]
            if o1[1] <= o2[1]:
                mark_for_top, mark_for_bot = o1, o2
            else:
                mark_for_top, mark_for_bot = o2, o1
        elif len(dangerous_opps) == 1:
            o1 = opps[dangerous_opps[0]]
            if o1[1] <= 0.0:
                mark_for_top = o1
            else:
                mark_for_bot = o1

        is_kickoff = (abs(bx) < 1.5 and abs(by) < 1.5 and (bvx * bvx + bvy * bvy) < 0.01)
        open_goal_y = -aim_corner_y if opp_gk[1] >= 0.0 else aim_corner_y
        in_attack_corner = (bx > pitch_hw - 175.0) and (abs(by) > goal_hh + 8.0)
        opp_gk_off_line = opp_gk[0] < (pitch_hw - 88.0)
        opp_def_line_x = sorted((o[0] for o in opps), reverse=True)[1] if len(opps) >= 2 else pitch_hw - 180.0

        # --- Vertical Pass & Cross-Box Tap-In Finder ---
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, open_goal_y)
        best_pass_val = 0.0
        cross_box_tapin = False

        if bx > -pitch_hw * 0.65:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _ = mates[i]
                min_dx = -170.0 if in_attack_corner else (-20.0 if bx > 340.0 else 45.0)
                if mx < bx + min_dx:
                    continue
                raw_dist = math.hypot(mx - bx, my - by)
                if raw_dist < 90.0 or raw_dist > 600.0:
                    continue
                t_lead = clamp(raw_dist / 4.3, 4.0, 17.0)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 35.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 35.0, pitch_hh - 35.0)

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps, 25.0)
                if blk >= 0.58:
                    continue

                goal_blk_top = lane_blocked_score(lead_x, lead_y, pitch_hw, -aim_corner_y, opps, 24.0)
                goal_blk_bot = lane_blocked_score(lead_x, lead_y, pitch_hw, aim_corner_y, opps, 24.0)
                min_gblk = min(goal_blk_top, goal_blk_bot)

                # Receiver openness
                recv_opp_d = min((math.hypot(ox - lead_x, oy - lead_y) for ox, oy, _, _ in opps), default=999.0)
                open_bonus = min(recv_opp_d, 150.0) * 0.008

                # Bonus for breaking behind a high defensive line (anti-BavariaSweeperFC vertical counter!)
                behind_line_bonus = 1.15 if (lead_x > opp_def_line_x - 25.0 and lead_x > 60.0 and blk < 0.35) else 0.0

                val = (lead_x - bx) * 0.013 - blk * 2.6 - min_gblk * 1.1 + open_bonus + behind_line_bonus
                is_tapin = False
                if in_attack_corner and lead_x > pitch_hw - 270.0 and abs(lead_y) < goal_hh + 32.0:
                    val += 3.8
                    is_tapin = True
                elif lead_x > 370.0 and abs(lead_y) < goal_hh + 38.0 and abs(lead_y - opp_gk[1]) > 65.0:
                    val += 2.8
                    is_tapin = True
                elif lead_x > 310.0 and abs(lead_y) < goal_hh + 60.0:
                    val += 1.5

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
            # ROLE 1: SWEEPER-KEEPER (PORTERO-JUGADOR)
            # =========================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_box = (bx < -pitch_hw + 225.0) and (abs(by) < goal_hh + 75.0)
                gk_is_fastest = gk_tti <= best_mate_tti + 1 and gk_tti <= best_opp_tti + 2

                if shot_threat:
                    # Intercept shot before it crosses goal line!
                    save_t = max(1, min(shot_t, gk_tti))
                    sx, sy, _, _ = traj[min(save_t, len(traj) - 1)]
                    tx = clamp(sx - 6.0, -pitch_hw + 14.0, -pitch_hw + 145.0)
                    ty = clamp(sy, -goal_hh + 13.0, goal_hh - 13.0)
                    if gk_tti > shot_t:
                        # Sprint straight to the goal-line crossing point
                        tx = -pitch_hw + 16.0
                        ty = clamp(shot_y, -goal_hh + 13.0, goal_hh - 13.0)
                    arrive_tau = 3.0
                elif in_box and gk_is_fastest and bx < -pitch_hw + 190.0:
                    # Rush out cleanly from goal-side to sweep loose ball
                    if px <= gk_ix + 4.0:
                        tx = gk_ix - 12.0
                        ty = gk_iy
                    else:
                        tx = max(-pitch_hw + 18.0, gk_ix - 26.0)
                        ty = gk_iy + (24.0 if py >= gk_iy else -24.0)
                    arrive_tau = 3.6
                else:
                    tx, ty = gk_angle_bisector_pos(bx, by, bvx, bvy, pitch_hw, goal_hh)
                    arrive_tau = 6.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    gk_opp_close = min((math.hypot(ox - bx, oy - by) for ox, oy, _, _ in opps), default=999.0)
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        if vx_a > 0.85 or (gk_opp_close < 72.0 and vx_a > 0.42):
                            want_kick = True

            # =========================================================
            # ROLE 2: PRIMARY (HIGH PRESSER / CARRIER / FINISHER)
            # =========================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = min(
                    (math.hypot(ox - bx, oy - by) for ox, oy, _, _ in opps),
                    default=999.0,
                )

                in_def_danger = (bx < -pitch_hw * 0.44) and (best_opp_tti <= p_tti + 11)
                in_shoot_zone = (bx > 165.0) and (abs(by) < goal_hh + 155.0) and (not in_attack_corner)

                if is_kickoff:
                    # Slight angled kickoff toward open corner/wingback to avoid dead center pin
                    aim_x, aim_y = pitch_hw, open_goal_y * 0.42
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 100.0:
                        aim_x, aim_y = pass_target_pt
                    else:
                        # Clear wide down the flank away from central traffic
                        aim_x = bx + 440.0
                        aim_y = clamp(by * 1.15 + (60.0 if by >= 0.0 else -60.0), -pitch_hh + 45.0, pitch_hh - 45.0)
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                    else:
                        # Cutback across the 6-yard box toward the far post
                        aim_x = pitch_hw - 145.0
                        aim_y = -42.0 if by > 0.0 else 42.0
                elif in_shoot_zone:
                    shot_y_aim, shot_blk = best_shot_aim_y(ix, iy, opps, opp_gk, pitch_hw, aim_corner_y)
                    aim_x, aim_y = pitch_hw, shot_y_aim

                    # Prioritize Gasperini cross-box square tap-in to wide-open far-post wingback!
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and abs(by) > 58.0
                        and not (bx > 520.0 and shot_blk < 0.30)
                    ):
                        aim_x, aim_y = pass_target_pt
                    elif shot_blk > 0.55 and pass_target_slot != -1 and best_pass_val > 1.2:
                        aim_x, aim_y = pass_target_pt
                elif pass_target_slot != -1 and bx > -300.0 and (opp_close < 135.0 or best_pass_val > 1.75):
                    aim_x, aim_y = pass_target_pt
                else:
                    aim_x, aim_y = pitch_hw, open_goal_y * 0.52

                gx = aim_x - ix
                gy = aim_y - iy
                g_len = max(1e-4, math.hypot(gx, gy))
                aim_nx, aim_ny = gx / g_len, gy / g_len

                # Velocity-compensated kick normal
                strike_nx, strike_ny = velocity_compensated_kick_dir(aim_nx, aim_ny, ivx, ivy)

                strike_dist = pr + br * 0.72
                app_x = ix - strike_nx * strike_dist
                app_y = iy - strike_ny * strike_dist

                behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
                perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

                if behind_ball > -4.0:
                    if perp_err < 14.0 and dist_ball < 80.0:
                        tx, ty = ix, iy
                        arrive_tau = 3.0
                    else:
                        tx, ty = app_x, app_y
                        arrive_tau = 4.0
                else:
                    # Wrap around cleanly without knocking ball backward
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
                        # 1. Direct shot on opponent goal
                        hits_goal, y_goal, t_goal = ray_crosses_x(
                            bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68
                        )
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.4:
                            # Check if opp GK can actually save it in t_goal ticks!
                            gk_t = min(t_goal, MAX_PRED_TICKS)
                            gk_reach = REACH_RADIUS[gk_t] + 28.0
                            gk_dist_to_shot = math.hypot(
                                (pitch_hw - 15.0) - (opp_gk[0] + opp_gk[2] * DRIFT_FACTOR[gk_t]),
                                y_goal - (opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[gk_t]),
                            )
                            unsaveable = gk_dist_to_shot > gk_reach
                            early_sweeper_punish = (
                                opp_gk_off_line
                                and bx > 90.0
                                and lane_blocked_score(bx, by, pitch_hw, y_goal, opps, 22.0) < 0.35
                            )
                            gk_straight_in_way = (bx < 420.0) and (abs(y_goal - opp_gk[1]) < 44.0) and (opp_close > 65.0)
                            if unsaveable or early_sweeper_punish or (not gk_straight_in_way):
                                want_kick = True

                        # 2. Defensive emergency clear
                        if not want_kick and in_def_danger and vx_a > 1.1:
                            want_kick = True

                        # 3. Scrum / wall-pin pop-out
                        if (
                            not want_kick
                            and opp_close < 42.0
                            and (bvx * bvx + bvy * bvy) < 0.55
                            and vx_a > 0.65
                        ):
                            want_kick = True

                        # 4. Vertical pass / Cutback / Forward drive under pressure
                        if not want_kick and v_mag > 1.0:
                            cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                            if in_attack_corner and cos_align > 0.84:
                                want_kick = True
                            elif pass_target_slot != -1 and cos_align > 0.89:
                                want_kick = True
                            elif bx > 240.0 and cos_align > 0.92 and opp_close < 95.0:
                                want_kick = True
                            elif opp_close < 78.0 and cos_align > 0.78 and vx_a > 0.75:
                                want_kick = True
                            elif is_kickoff and cos_align > 0.84:
                                want_kick = True

            # =========================================================
            # ROLE 3: LIBERO / CENTRAL SWEEPER (FIXO)
            # =========================================================
            elif slot == cb_slot:
                cb_tti, cb_ix, cb_iy, _, _ = mate_tti[slot]
                if is_kickoff:
                    tx, ty = -215.0, 0.0
                    arrive_tau = 7.5
                elif cb_tti <= 10 and cb_tti <= best_opp_tti + 1 and bx < 180.0:
                    # Step up aggressively to win loose balls (Gasperini outer-CB aggression!)
                    tx, ty = cb_ix - 10.0, cb_iy
                    arrive_tau = 3.6
                elif attack_shot_live:
                    # Edge-of-box second-ball / rebound screener
                    tx = clamp(bx - 135.0, 120.0, 440.0)
                    ty = clamp(by * 0.35, -90.0, 90.0)
                    arrive_tau = 5.5
                elif we_have_control:
                    # High midfield anchor & backpass reset valve
                    tx = clamp(bx - 195.0, -pitch_hw + 150.0, 210.0)
                    ty = clamp(by * 0.42, -145.0, 145.0)
                    arrive_tau = 7.5
                else:
                    # Central defensive screen + track deepest central opponent threat
                    tx = clamp(bx * 0.64 + (-pitch_hw) * 0.36, -pitch_hw + 135.0, 95.0)
                    ty = clamp(by * 0.58, -170.0, 170.0)
                    for ox, oy, _, _ in opps:
                        if ox < bx - 35.0 and ox < -70.0 and abs(oy) < 175.0:
                            tx = min(tx, ox - 34.0)
                            ty = ty * 0.48 + oy * 0.52
                            break
                    arrive_tau = 6.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.9:
                        want_kick = True

            # =========================================================
            # ROLE 4 & 5: GASPERINI WINGBACKS (MAN-PRESS / OVERLOAD / FAR-POST CRASH)
            # =========================================================
            else:
                is_top = (slot == wb_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, _, _ = mate_tti[slot]
                my_mark = mark_for_top if is_top else mark_for_bot

                if is_kickoff:
                    tx = -18.0
                    ty = lane_sign * 140.0
                    arrive_tau = 7.0
                elif attack_shot_live:
                    # CRASH THE BOX! Staggered near-post + far-post rebound hunters
                    if ball_on_my_side:
                        tx = clamp(pitch_hw - 125.0, 450.0, pitch_hw - 95.0)
                        ty = lane_sign * 65.0
                    else:
                        tx = clamp(pitch_hw - 84.0, 480.0, pitch_hw - 66.0)
                        ty = lane_sign * 78.0
                    arrive_tau = 3.8
                elif counter_press_active and ball_on_my_side and w_tti <= 18:
                    # GASPERINI GEGENPRESS: Second-wave press on ball-side after turnover!
                    tx = w_ix - 18.0
                    ty = w_iy + lane_sign * 14.0
                    arrive_tau = 4.2
                elif we_have_control:
                    if bx > 240.0:
                        if ball_on_my_side:
                            # Ball-side wingback: wide support / cutback triangle
                            tx = clamp(bx + 70.0, 320.0, pitch_hw - 110.0)
                            ty = clamp(lane_sign * 195.0, -pitch_hh + 45.0, pitch_hh - 45.0)
                        else:
                            # Weak-side wingback: GASPERINI INVERTED FAR-POST RUN!
                            tx = clamp(bx + 150.0, 430.0, pitch_hw - 88.0)
                            ty = lane_sign * 78.0
                        arrive_tau = 5.2
                    else:
                        # Vertical transition surge into wide half-spaces ahead of the ball!
                        tx = clamp(bx + 235.0, -200.0, pitch_hw - 115.0)
                        ty = lane_sign * (185.0 if ball_on_my_side else 155.0)
                        arrive_tau = 6.2
                else:
                    # GASPERINI MAN-ORIENTED DEFENSIVE PRESSING!
                    if my_mark is not None and my_mark[0] < pitch_hw - 220.0:
                        ox, oy, ovx, ovy = my_mark
                        # Goal-side + passing-lane shadow toward the ball
                        # Position 32px goal-side of opponent, shaded 22% toward the ball
                        mx_pred = ox + ovx * 5.0
                        my_pred = oy + ovy * 5.0
                        tx = clamp(mx_pred * 0.78 + bx * 0.22 - 30.0, -pitch_hw + 115.0, pitch_hw - 140.0)
                        ty = clamp(my_pred * 0.78 + by * 0.22, -pitch_hh + 35.0, pitch_hh - 35.0)
                        # If ball is deep in our half and we are weak-side, keep a slight counter-outlet bias
                        if bx < -240.0 and not ball_on_my_side:
                            tx = max(tx, -240.0)
                        arrive_tau = 5.5
                    else:
                        # Fallback zonal half-space press
                        if bx < -200.0:
                            if ball_on_my_side:
                                tx = clamp(bx + 65.0, -pitch_hw + 165.0, -90.0)
                                ty = lane_sign * 140.0
                            else:
                                tx = clamp(bx + 280.0, -250.0, 140.0)
                                ty = lane_sign * 150.0
                        else:
                            tx = clamp(bx - 20.0, -400.0, 340.0)
                            ty = lane_sign * 168.0
                        arrive_tau = 6.5

                # Light teammate anti-clump repulsion (skip when crashing box on live shot)
                if not attack_shot_live:
                    for j in range(team_size):
                        if j == slot:
                            continue
                        rx = px - mates[j][0]
                        ry = py - mates[j][1]
                        rd = math.hypot(rx, ry)
                        if 1e-3 < rd < 88.0:
                            push = (88.0 - rd) * 0.55
                            tx += (rx / rd) * push
                            ty += (ry / rd) * push

                tx = clamp(tx, -pitch_hw + 55.0, pitch_hw - 45.0)
                ty = clamp(ty, -pitch_hh + 28.0, pitch_hh - 28.0)

                # Opportunistic one-timer finish / vertical deflection!
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(
                            bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65
                        )
                        if hits_goal and abs(y_goal) <= safe_goal_y and (vx_a > 1.3 or (bx > 480.0 and vx_a > 0.9)):
                            want_kick = True
                        elif bx > 340.0 and vx_a > 1.7 and abs(by) < goal_hh + 62.0:
                            want_kick = True
                        elif bx < -200.0 and vx_a > 1.35:
                            want_kick = True

            bits = steer_to_point(px, py, pvx, pvy, tx, ty, arrive_tau)
            if want_kick:
                bits |= KICK

            if team == 1:
                bits = mirror_bits_x(bits)
            out[slot] = bits

        return out


def main() -> None:
    bot = DeaBergamoBot()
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
                {
                    "matchId": st["matchId"],
                    "inputs": bot.act_for_match(st),
                }
                for st in msg["states"]
            ]
            stdout.write(
                dumps({"type": "act_batch", "batchSeq": msg["batchSeq"], "actions": actions})
                + "\n"
            )
            stdout.flush()
        elif mtype == "shutdown":
            break


if __name__ == "__main__":
    main()
