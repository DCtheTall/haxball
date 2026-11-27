#!/usr/bin/env python3
"""
Dasherboard Dynamo (team_16, v4) — Pure Heuristic 5v5 HaxBall Bot for `huge` stadium.
Tactical Philosophy: MASL Indoor Arena Soccer Boards-Play (restitution-exact sideline
bank passes, bank-shot goal geometry, end-wall cutbacks, dasherboard pressing traps)
+ Futsal 1-2-1 Diamond (Sweeper-Keeper, Balanced High-Pivot/Box-Guard Fixo, Primary
Carrier, Near-Post Ala Screener, Weak-Side Back-Post One-Timer Poacher) + 5-Second
Counter-Pressing.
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
    """Physics-exact 8-way PD steering controller with zero overshoot."""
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
    """Simulate ball forward with exact damping and dasherboard restitution."""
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
    max_ticks: int = 68,
) -> tuple[bool, float, int]:
    """Simulate a damped ball (including sideline bounces) to check if it crosses target_x."""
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
    """Return True if post-kick ball velocity sends the ball dangerously toward own goal."""
    if vx_after >= -0.18:
        return False
    hits, y_cross, _ = ray_crosses_x(bx, by, vx_after, vy_after, -pitch_hw + 12.0, pitch_hh, 10.0, 62)
    if hits and abs(y_cross) <= goal_hh + 42.0:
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
    """Compute exact unit kick normal u so (bvel + KICK_STRENGTH * u) aligns with (aim_nx, aim_ny)."""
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


def compute_sideline_bank_point(
    bx: float,
    by: float,
    tx: float,
    ty: float,
    wall_y: float,
) -> tuple[float, float]:
    """
    Exact restitution-corrected MASL dasherboard bank point on y = wall_y.
    Since vy_out = -e * vy_in (e = 0.5):
      x_bounce = bx + (tx - bx) * d_in / (d_in + d_out / e)
    """
    d_in = abs(wall_y - by)
    d_out = abs(wall_y - ty)
    denom = d_in + d_out / BALL_WALL_RESTITUTION
    if denom < 1e-4:
        return (bx + tx) * 0.5, wall_y
    frac = d_in / denom
    xb = bx + (tx - bx) * frac
    return xb, wall_y


def select_best_shot_target(
    bx: float,
    by: float,
    opps: list[tuple[float, float, float, float]],
    opp_gk: tuple[float, float, float, float],
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
    br: float,
) -> tuple[float, float, float, bool]:
    """
    Scan 7 direct goalmouth targets + optional MASL sideline bank-shot when wide.
    Returns (target_x, target_y, best_openness_score, is_bank_shot).
    """
    aim_edge = goal_hh - GOALPOST_RADIUS - br - 5.5  # ~81.5
    candidates = (
        -aim_edge,
        -aim_edge * 0.70,
        -aim_edge * 0.35,
        0.0,
        aim_edge * 0.35,
        aim_edge * 0.70,
        aim_edge,
    )
    gx = pitch_hw
    gk_x, gk_y, gk_vx, gk_vy = opp_gk
    best_x = gx
    best_y = 0.0
    best_score = -1e9
    best_is_bank = False

    for cy in candidates:
        blk = lane_blocked_score(bx, by, gx, cy, opps, 23.0)
        dist = math.hypot(gx - bx, cy - by)
        t_flight = dist / 4.7
        gk_proj_y = clamp(gk_y + gk_vy * min(8.0, t_flight * 0.5), -goal_hh, goal_hh)
        gk_gap = abs(cy - gk_proj_y)
        gk_reach = 25.0 + t_flight * 1.40
        beat_gk = clamp((gk_gap - gk_reach) * 0.052, -1.8, 2.3)
        corner_bonus = abs(cy) * 0.005
        score = 2.0 - blk * 2.5 + beat_gk + corner_bonus - (dist * 0.0005)
        if score > best_score:
            best_score = score
            best_x = gx
            best_y = cy
            best_is_bank = False

    # MASL Sideline Bank-Shot on Goal (when wide in attacking third & direct shot is blocked!)
    if best_score < 0.65 and bx > 320.0 and abs(by) > 145.0:
        wall_y = (pitch_hh - br) if by > 0.0 else -(pitch_hh - br)
        far_y = -aim_edge * 0.75 if gk_y >= 0.0 else aim_edge * 0.75
        xb, yb = compute_sideline_bank_point(bx, by, gx, far_y, wall_y)
        if bx + 35.0 < xb < pitch_hw - 35.0:
            blk1 = lane_blocked_score(bx, by, xb, yb, opps, 20.0)
            blk2 = lane_blocked_score(xb, yb, gx, far_y, opps, 21.0)
            if blk1 < 0.25 and blk2 < 0.35:
                bank_score = 1.65 - (blk1 + blk2) * 2.0
                if bank_score > best_score:
                    best_score = bank_score
                    best_x = xb
                    best_y = yb
                    best_is_bank = True

    return best_x, best_y, best_score, best_is_bank


def gk_angle_bisector_pos(
    bx: float,
    by: float,
    bvy: float,
    pitch_hw: float,
    goal_hh: float,
) -> tuple[float, float]:
    """Futsal GK ellipse-depth + exact angle-bisector positioning."""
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
    wide_factor = clamp(abs(by) / 260.0, 0.0, 1.0)
    if bx < -240.0:
        base_depth = clamp(22.0 + (ball_dist - 110.0) * 0.10, 20.0, 58.0)
        depth = base_depth * (1.0 - 0.36 * wide_factor)
    else:
        depth = clamp(36.0 + (ball_dist - 250.0) * 0.06, 28.0, 88.0)
    target_x = -pitch_hw + depth

    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    target_y = clamp(target_y + bvy * 4.8, -goal_hh + 16.0, goal_hh - 16.0)
    return target_x, target_y


class MatchMemory:
    """Per-match lightweight role hysteresis & transition tracking."""

    __slots__ = ("gk_slot", "primary_slot", "last_tick", "had_control_ticks")

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.last_tick: int = -1
        self.had_control_ticks: int = 0


class DasherboardDynamoBot:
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
        return {"type": "ready", "teamName": "DasherboardDynamo"}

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

        # Canonical coordinates: own team always attacks +X
        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.5  # ~85.5
        wall_max_y = pitch_hh - br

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

        # Track 5-second counter-press window after losing control in attacking half
        if we_have_control:
            mem.had_control_ticks = 36
        elif mem.had_control_ticks > 0:
            mem.had_control_ticks -= 1
        counter_press_active = (not we_have_control) and (mem.had_control_ticks > 0) and (bx > -120.0)

        opp_gk = min(opps, key=lambda o: (o[0] - pitch_hw) ** 2 + o[1] ** 2)

        # Detect incoming shot on our goal
        shot_threat = False
        shot_t = 99
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= -pitch_hw + 40.0 and tvx_b < -0.15 and abs(ty_b) <= goal_hh + 34.0:
                shot_threat = True
                shot_t = t
                break

        # Detect live attacking shot in flight (triggers rebound-crash by Alas!)
        attack_shot_live = (bvx > 1.55) and (bx > 150.0) and (abs(by) < goal_hh + 140.0)

        # --- Dynamic 1-2-1 Diamond Role Assignment ---
        # 1. GK (sticky closest to own goal)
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

        # 2. Primary Ball-Winner / Carrier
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

        # 3. Fixo (Balanced High-Pivot / Box-Guard Anchor)
        fixo_slot = -1
        if others:
            fixo_anchor_x = clamp(bx - 210.0, -pitch_hw + 145.0, 220.0)
            fixo_anchor_y = clamp(by * 0.42, -125.0, 125.0)
            fixo_slot = min(
                others,
                key=lambda i: math.hypot(mates[i][0] - fixo_anchor_x, mates[i][1] - fixo_anchor_y),
            )
            others = [i for i in others if i != fixo_slot]

        # 4. Two Alas (Top & Bottom Wingers / Back-Post Poacher)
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
        in_attack_corner = (bx > pitch_hw - 175.0) and (abs(by) > goal_hh + 10.0)
        opp_pinned_boards = (not we_have_control) and (abs(by) > pitch_hh - 95.0) and (bx > -250.0)

        # Precompute best shot target (direct or MASL sideline bank shot)
        shot_gx, shot_gy, shot_openness, shot_is_bank = select_best_shot_target(
            bx, by, opps, opp_gk, pitch_hw, pitch_hh, goal_hh, br
        )

        # --- Pass & MASL Sideline Bank-Pass Target Finder ---
        pass_target_slot = -1
        pass_target_pt = (shot_gx, shot_gy)
        best_pass_val = 0.0
        cross_box_tapin = False
        pass_is_bank = False

        if bx > -pitch_hw * 0.65:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _ = mates[i]
                min_dx = -260.0 if in_attack_corner else (-40.0 if bx > 340.0 else 45.0)
                if mx < bx + min_dx:
                    continue
                raw_dist = math.hypot(mx - bx, my - by)
                if raw_dist < 85.0 or raw_dist > 590.0:
                    continue

                t_lead = clamp(raw_dist / 4.4, 4.0, 15.0)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 35.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 35.0, pitch_hh - 35.0)

                # Direct pass evaluation
                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps, 24.0)
                if blk < 0.58:
                    _, _, mate_shot_open, _ = select_best_shot_target(
                        lead_x, lead_y, opps, opp_gk, pitch_hw, pitch_hh, goal_hh, br
                    )
                    val = (lead_x - bx) * 0.011 - blk * 2.4 + mate_shot_open * 0.52
                    is_tapin = False
                    if in_attack_corner and lead_x > pitch_hw - 300.0 and abs(lead_y) < goal_hh + 42.0:
                        val += 4.4
                        is_tapin = True
                    elif (
                        lead_x > 335.0
                        and abs(lead_y) < goal_hh + 40.0
                        and abs(lead_y - opp_gk[1]) > 60.0
                        and (by * lead_y < 0.0 or abs(by - lead_y) > 90.0)
                    ):
                        val += 3.5
                        is_tapin = True
                    elif lead_x > 320.0 and abs(lead_y) < goal_hh + 55.0:
                        val += 1.5

                    if val > best_pass_val:
                        best_pass_val = val
                        pass_target_slot = i
                        pass_target_pt = (lead_x, lead_y)
                        cross_box_tapin = is_tapin
                        pass_is_bank = False

                # MASL Sideline Bank Pass (around pressing defenders!)
                if blk >= 0.42 and lead_x > bx + 80.0 and raw_dist < 490.0:
                    wall_y = -wall_max_y if (by + lead_y) < 0.0 else wall_max_y
                    if abs(wall_y - by) < 235.0 and abs(wall_y - lead_y) < 225.0:
                        xb, yb = compute_sideline_bank_point(bx, by, lead_x, lead_y, wall_y)
                        if bx + 25.0 < xb < lead_x - 25.0:
                            blk1 = lane_blocked_score(bx, by, xb, yb, opps, 22.0)
                            blk2 = lane_blocked_score(xb, yb, lead_x, lead_y, opps, 22.0)
                            if blk1 < 0.35 and blk2 < 0.40:
                                val = (lead_x - bx) * 0.010 - (blk1 + blk2) * 2.0 + 0.65
                                if val > best_pass_val:
                                    best_pass_val = val
                                    pass_target_slot = i
                                    pass_target_pt = (xb, yb)
                                    cross_box_tapin = False
                                    pass_is_bank = True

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
            # ROLE 1: SWEEPER-KEEPER (GK)
            # =========================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_box = (bx < -pitch_hw + 215.0) and (abs(by) < goal_hh + 62.0)
                gk_is_fastest = gk_tti <= best_mate_tti + 1 and gk_tti <= best_opp_tti + 2

                if shot_threat:
                    save_t = shot_t
                    if gk_tti < shot_t:
                        save_t = max(1, gk_tti)
                    sx, sy, _, _ = traj[min(save_t, len(traj) - 1)]
                    tx = clamp(sx - 6.0, -pitch_hw + 16.0, -pitch_hw + 140.0)
                    ty = clamp(sy, -goal_hh + 14.0, goal_hh - 14.0)
                    arrive_tau = 3.0
                elif in_box and gk_is_fastest and bx < -pitch_hw + 178.0:
                    if px > gk_ix + 4.0:
                        tx = max(-pitch_hw + 18.0, gk_ix - 26.0)
                        ty = gk_iy + (24.0 if py >= gk_iy else -24.0)
                    else:
                        tx = gk_ix - 12.0
                        ty = gk_iy
                    arrive_tau = 3.6
                else:
                    tx, ty = gk_angle_bisector_pos(bx, by, bvy, pitch_hw, goal_hh)
                    arrive_tau = 6.0

                # Immediate zero-hesitation safe clear in own box
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.85:
                        want_kick = True

            # =========================================================
            # ROLE 2: PRIMARY (BALL-WINNER / CARRIER / SHOOTER)
            # =========================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = min(
                    (math.hypot(ox - bx, oy - by) for ox, oy, _, _ in opps),
                    default=999.0,
                )

                in_def_danger = (bx < -pitch_hw * 0.42) and (best_opp_tti <= p_tti + 10)
                in_shoot_zone = (bx > 175.0) and (abs(by) < goal_hh + 155.0) and (not in_attack_corner)

                if is_kickoff:
                    # Slight diagonal kickoff strike toward wing to break symmetry
                    kick_sign = -1.0 if ((match_id + (tick // 300)) & 1) == 0 else 1.0
                    aim_x, aim_y = pitch_hw, kick_sign * 95.0
                elif in_def_danger:
                    if pass_target_slot != -1 and (pass_target_pt[0] > bx + 95.0 or pass_is_bank):
                        aim_x, aim_y = pass_target_pt
                    else:
                        aim_x = bx + 420.0
                        aim_y = clamp(by * 1.15, -pitch_hh + 45.0, pitch_hh - 45.0)
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                    else:
                        aim_x = pitch_hw - 155.0
                        aim_y = -48.0 if by > 0.0 else 48.0
                elif in_shoot_zone:
                    aim_x, aim_y = shot_gx, shot_gy

                    # Against compact low-blocks: pull GK/block to one side and whip cross-box pass!
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and abs(by) > 52.0
                        and not (bx > 505.0 and shot_openness > 1.35 and not shot_is_bank)
                    ):
                        aim_x, aim_y = pass_target_pt
                    elif (
                        bx < 460.0
                        and shot_openness < 0.72
                        and pass_target_slot != -1
                        and best_pass_val > 1.12
                    ):
                        aim_x, aim_y = pass_target_pt
                    elif shot_openness < 0.42 and pass_target_slot != -1 and best_pass_val > 1.18:
                        aim_x, aim_y = pass_target_pt
                elif pass_target_slot != -1 and bx > -290.0 and (opp_close < 135.0 or best_pass_val > 1.70):
                    aim_x, aim_y = pass_target_pt
                else:
                    aim_x, aim_y = pitch_hw, shot_gy * 0.55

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
                    if perp_err < 15.0 and dist_ball < 84.0:
                        tx, ty = ix + strike_nx * 3.0, iy + strike_ny * 3.0
                        arrive_tau = 2.8
                    else:
                        tx, ty = app_x, app_y
                        arrive_tau = 3.9
                else:
                    side_sign = -1.0 if py < iy else 1.0
                    if abs(py - iy) < 8.0:
                        side_sign = -1.0 if iy > 0.0 else 1.0
                    arc_r = pr + br + 18.0
                    cand_y = iy - strike_ny * (strike_dist + 12.0) + strike_nx * (side_sign * arc_r)
                    if abs(cand_y) > pitch_hh - 18.0:
                        side_sign = -side_sign
                    tx = ix - strike_nx * (strike_dist + 12.0) - strike_ny * (side_sign * arc_r)
                    ty = iy - strike_ny * (strike_dist + 12.0) + strike_nx * (side_sign * arc_r)
                    arrive_tau = 4.3

                tx = clamp(tx, -pitch_hw - 35.0, pitch_hw + 35.0)
                ty = clamp(ty, -pitch_hh - 22.0, pitch_hh + 22.0)

                # --- Physics-Based Kick Decision ---
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    v_mag = math.hypot(vx_a, vy_a)

                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        # 1. Direct OR bank shot on opponent goal
                        hits_goal, y_goal, _ = ray_crosses_x(
                            bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68
                        )
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.45:
                            gk_straight_in_way = (
                                (bx < 385.0)
                                and (abs(y_goal - opp_gk[1]) < 43.0)
                                and (opp_close > 66.0)
                            )
                            if not gk_straight_in_way:
                                want_kick = True

                        # 2. Defensive emergency clear
                        if not want_kick and in_def_danger and vx_a > 1.15:
                            want_kick = True

                        # 3. Scrum / wall-pin pop-out
                        if (
                            not want_kick
                            and opp_close < 42.0
                            and (bvx * bvx + bvy * bvy) < 0.55
                            and vx_a > 0.65
                        ):
                            want_kick = True

                        # 4. Cutback / Pass / Bank-Pass / Pressured forward drive
                        if not want_kick and v_mag > 1.0:
                            cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                            if in_attack_corner and cos_align > 0.83:
                                want_kick = True
                            elif pass_target_slot != -1 and cos_align > (0.90 if pass_is_bank else 0.88):
                                want_kick = True
                            elif bx > 265.0 and cos_align > 0.93 and opp_close < 90.0:
                                want_kick = True
                            elif opp_close < 62.0 and cos_align > 0.80 and vx_a > 0.84:
                                want_kick = True
                            elif is_kickoff and cos_align > 0.85:
                                want_kick = True

            # =========================================================
            # ROLE 3: FIXO (BALANCED HIGH-PIVOT / BOX-GUARD ANCHOR)
            # =========================================================
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                if is_kickoff:
                    tx, ty = -208.0, 0.0
                    arrive_tau = 7.5
                elif f_tti <= 9 and f_tti <= best_opp_tti + 1 and bx < 180.0:
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 3.5
                elif we_have_control:
                    # Balanced High-Pivot: supports box siege up to x=305 while guarding counters
                    if bx > 440.0:
                        tx = clamp(bx - 210.0, 210.0, 305.0)
                        ty = clamp(-by * 0.20, -85.0, 85.0)
                    else:
                        tx = clamp(bx - 205.0, -pitch_hw + 150.0, 210.0)
                        ty = clamp(by * 0.40, -142.0, 142.0)
                    arrive_tau = 7.4
                elif counter_press_active:
                    tx = clamp(bx - 160.0, -pitch_hw + 155.0, 160.0)
                    ty = clamp(by * 0.48, -135.0, 135.0)
                    arrive_tau = 5.6
                else:
                    tx = clamp(bx * 0.65 + (-pitch_hw) * 0.35, -pitch_hw + 135.0, 80.0)
                    ty = clamp(by * 0.60, -175.0, 175.0)
                    # Box-Guard: actively mark the deepest opponent striker in our half (anti-counter)!
                    best_threat = None
                    best_threat_x = 9999.0
                    for ox, oy, _, _ in opps:
                        if ox < bx - 30.0 and ox < -75.0 and abs(oy) < 190.0:
                            if ox < best_threat_x:
                                best_threat_x = ox
                                best_threat = (ox, oy)
                    if best_threat is not None:
                        tx = clamp(min(tx, best_threat[0] - 28.0), -pitch_hw + 115.0, 80.0)
                        ty = ty * 0.35 + best_threat[1] * 0.65
                    arrive_tau = 5.8

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68)
                        if (hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.25) or vx_a > 0.95:
                            want_kick = True

            # =========================================================
            # ROLE 4 & 5: ALAS (BACK-POST POACHER & SCREENER/PRESSER)
            # =========================================================
            else:
                is_top = (slot == ala_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                ball_coming_to_me = (
                    (bx > 100.0)
                    and (w_tti <= 18)
                    and (w_tti <= best_opp_tti + 1)
                    and (
                        (w_tti <= 11)
                        or (bvx > 0.8 and (w_iy * lane_sign > -25.0))
                    )
                )

                if is_kickoff:
                    tx = -28.0
                    ty = lane_sign * 128.0
                    arrive_tau = 6.2
                elif ball_coming_to_me:
                    # Precision One-Timer Alignment behind intercept point aimed at open goal corner!
                    ogx, ogy, _, _ = select_best_shot_target(
                        w_ix, w_iy, opps, opp_gk, pitch_hw, pitch_hh, goal_hh, br
                    )
                    sdx = ogx - w_ix
                    sdy = ogy - w_iy
                    slen = max(1e-4, math.hypot(sdx, sdy))
                    snx, sny = velocity_compensated_kick_dir(sdx / slen, sdy / slen, w_ivx, w_ivy)
                    tx = w_ix - snx * (pr + br * 0.65)
                    ty = w_iy - sny * (pr + br * 0.65)
                    arrive_tau = 2.8
                elif attack_shot_live:
                    # MASL/Futsal Rebound Crash: bury any GK parry!
                    tx = pitch_hw - 118.0
                    ty = lane_sign * 52.0
                    arrive_tau = 4.2
                elif we_have_control:
                    if not ball_on_my_side:
                        # Weak-Side Ala: Back-Post Poacher blind-side run!
                        if in_attack_corner:
                            tx = pitch_hw - 125.0
                            ty = lane_sign * 62.0
                        elif bx > 120.0:
                            tx = clamp(bx + 170.0, 360.0, pitch_hw - 102.0)
                            ty = lane_sign * clamp(108.0 - max(0.0, (bx - 210.0) * 0.25), 46.0, 118.0)
                        else:
                            tx = clamp(bx + 230.0, -60.0, pitch_hw - 108.0)
                            ty = lane_sign * 148.0
                    else:
                        # Ball-Side Ala: Penalty-spot cutback / wall-pass outlet
                        if in_attack_corner:
                            tx = pitch_hw - 205.0
                            ty = lane_sign * 26.0
                        elif bx > 330.0:
                            tx = clamp(bx + 85.0, 385.0, pitch_hw - 122.0)
                            ty = lane_sign * clamp(abs(by) * 0.42, 42.0, 112.0)
                        else:
                            tx = clamp(bx + 125.0, -195.0, pitch_hw - 145.0)
                            ty = lane_sign * 212.0
                    arrive_tau = 7.2
                elif opp_pinned_boards and ball_on_my_side:
                    # MASL Dasherboard Trap: seal the sideline escape route!
                    tx = clamp(bx - 65.0, -pitch_hw + 175.0, pitch_hw - 140.0)
                    ty = clamp(by - lane_sign * 35.0, -pitch_hh + 40.0, pitch_hh - 40.0)
                    arrive_tau = 5.2
                elif counter_press_active and ball_on_my_side and bx > -80.0:
                    tx = clamp(bx - 55.0, -pitch_hw + 180.0, pitch_hw - 140.0)
                    ty = clamp(by + lane_sign * 42.0, -pitch_hh + 45.0, pitch_hh - 45.0)
                    arrive_tau = 5.2
                else:
                    if ball_on_my_side:
                        tx = clamp(bx - 110.0, -pitch_hw + 185.0, 230.0)
                        ty = clamp(by + lane_sign * 44.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                    else:
                        tx = clamp(bx - 85.0, -pitch_hw + 215.0, 250.0)
                        ty = lane_sign * 116.0
                    arrive_tau = 6.6

                # One-timer finish or clear
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.15:
                            want_kick = True
                        elif bx > 420.0 and hits_goal and abs(y_goal) <= safe_goal_y + 10.0 and vx_a > 1.65:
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
    bot = DasherboardDynamoBot()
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
