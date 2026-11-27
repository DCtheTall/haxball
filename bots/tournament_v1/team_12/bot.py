#!/usr/bin/env python3
"""
SpecialOneFC (team_12) — Pure Heuristic 5v5 HaxBall Bot for `huge` stadium.

Tactical Philosophy (Mourinho Pragmatic Mid-Block + Futsal 1-2-1 Diamond):
1. Angle-Bisector Sweeper-Keeper with quick counter-attack outlet distribution.
2. Compact Mid-Block & Fixo ("House" Shield) denying central lanes and baiting over-commitment.
3. Instant Vertical Transition: GK/Fixo -> Pivot/Ala vertical outlets on ball recovery.
4. Overload-to-Isolate & Far-Post Tap-In: Weak-side Ala crashes the far post for one-timers;
   wall-bounce passes and velocity-compensated precision shooting.
5. Smart Kickoff Blocker + Collector geometry and strict own-goal prevention.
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

# Precomputed exact kinematics tables for player reach over t = 0..56 ticks
MAX_PRED_TICKS = 56
DRIFT_FACTOR = [0.0] * (MAX_PRED_TICKS + 1)
REACH_RADIUS = [0.0] * (MAX_PRED_TICKS + 1)
_d = 1.0
for _t in range(1, MAX_PRED_TICKS + 1):
    _d *= PLAYER_DAMPING
    DRIFT_FACTOR[_t] = ((1.0 - _d) / (1.0 - PLAYER_DAMPING)) * PLAYER_DAMPING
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
    """Physics-exact 9-action PD steering controller."""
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
    """Simulate ball trajectory with damping and wall bounces."""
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
    """Simulate a damped ball (with sideline bounces) to see if it reaches target_x."""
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
    """Return True if post-kick velocity sends ball dangerously toward own goal."""
    if vx_after >= -0.15:
        return False
    hits, y_cross, _ = ray_crosses_x(bx, by, vx_after, vy_after, -pitch_hw + 12.0, pitch_hh, 10.0, 65)
    if hits and abs(y_cross) <= goal_hh + 42.0:
        return True
    if bx < -pitch_hw + 250.0 and vx_after < -0.9 and abs(by) < goal_hh + 85.0:
        return True
    return False


def segment_point_dist_sq(
    ax: float, ay: float, bx: float, by: float, px: float, py: float
) -> tuple[float, float]:
    """Return (squared distance from P to segment AB, projection t in [0,1])."""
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
    """0.0 = completely clear, >= 1.0 = blocked by opponent."""
    block = 0.0
    for ox, oy, ovx, ovy in opps:
        pox = ox + ovx * 4.0
        poy = oy + ovy * 4.0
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
    """Unit kick normal u so (bvel + KICK_STRENGTH * u) aligns with (aim_nx, aim_ny)."""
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
    bvy: float,
    pitch_hw: float,
    goal_hh: float,
) -> tuple[float, float]:
    """Exact angle-bisector GK position between own goalposts (-pitch_hw, +-goal_hh)."""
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
    if bx < -320.0:
        depth = clamp(22.0 + (ball_dist - 110.0) * 0.085, 20.0, 56.0)
    else:
        depth = clamp(34.0 + (ball_dist - 240.0) * 0.065, 28.0, 92.0)
    target_x = -pitch_hw + depth

    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    target_y = clamp(target_y + bvy * 4.2, -goal_hh + 16.0, goal_hh - 16.0)
    return target_x, target_y


def best_shot_target(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    opps: list[tuple[float, float, float, float]],
    opp_gk: tuple[float, float, float, float],
    pitch_hw: float,
    pitch_hh: float,
    safe_goal_y: float,
) -> tuple[float, float, float, float]:
    """
    Evaluate 9 target points across the opponent goal mouth.
    Returns (best_y, best_score, best_block, best_gk_gap).
    """
    best_y = 0.0
    best_score = -1e9
    best_block = 99.0
    best_gk_gap = 0.0
    gx = pitch_hw
    gkx, gky, gkvx, gkvy = opp_gk

    for i in range(9):
        frac = -1.0 + 0.25 * i
        cy = frac * (safe_goal_y - 4.0)
        dx = gx - bx
        dy = cy - by
        dist = max(1.0, math.hypot(dx, dy))
        nx, ny = dx / dist, dy / dist

        # Exact post-kick velocity along shot line
        ux, uy = velocity_compensated_kick_dir(nx, ny, bvx, bvy)
        svx = bvx + KICK_STRENGTH * ux
        svy = bvy + KICK_STRENGTH * uy
        spd = max(1.5, math.hypot(svx, svy))
        # Damped travel time estimate
        t_arr = dist / (spd * 0.82)

        # GK lateral position considering momentum (harder to reverse direction!)
        gk_drift_y = gky + gkvy * min(10.0, t_arr * 0.45)
        gk_gap = abs(cy - gk_drift_y)
        # Bonus if shooting against the GK's current lateral movement
        against_grain = 18.0 if (cy - gky) * gkvy < -0.15 else 0.0
        # Realistic GK coverage with reaction & acceleration lag
        gk_cover = 1.95 * max(0.0, t_arr - 8.0) + 20.0
        gk_beat = gk_gap + against_grain - gk_cover * 0.42

        blk = lane_blocked_score(bx, by, gx, cy, opps, corridor_r=21.0)

        score = gk_beat * 1.4 - blk * 145.0 + abs(cy) * 0.16 - dist * 0.04
        if score > best_score:
            best_score = score
            best_y = cy
            best_block = blk
            best_gk_gap = gk_gap

    return best_y, best_score, best_block, best_gk_gap


def best_pass_or_switch(
    shooter_slot: int,
    gk_slot: int,
    bx: float,
    by: float,
    mates: list[tuple[float, float, float, float, float, int]],
    opps: list[tuple[float, float, float, float]],
    pitch_hw: float,
    pitch_hh: float,
) -> tuple[float, float, float, bool] | None:
    """
    Find best Mourinho vertical transition pass, far-post tap-in cross,
    or overload-to-isolate weak-side switch (including wall-bounce check).
    Returns (target_x, target_y, score, is_cross) or None.
    """
    best = None
    best_score = 0.0

    for j, m in enumerate(mates):
        if j == shooter_slot or j == gk_slot:
            continue
        mx, my, mvx, mvy, _, _ = m

        # Lead the runner into space
        lead_t = clamp(math.hypot(mx - bx, my - by) / 38.0, 5.0, 15.0)
        tx = clamp(mx + mvx * lead_t + 16.0, -pitch_hw + 90.0, pitch_hw - 42.0)
        ty = clamp(my + mvy * lead_t * 0.85, -pitch_hh + 36.0, pitch_hh - 36.0)

        dx = tx - bx
        dy = ty - by
        dist = math.hypot(dx, dy)
        if dist < 95.0 or dist > 560.0:
            continue

        # Must advance forward unless it's a sharp far-post cross in the final third
        is_cross = (bx > 360.0 and tx > 430.0 and (by * ty <= 0.0 or abs(by - ty) > 110.0))
        if not is_cross and dx < 45.0:
            continue

        blk = lane_blocked_score(bx, by, tx, ty, opps, corridor_r=24.0)
        if blk > 0.72:
            # Try wall-bounce pass off nearest sideline if in midfield/wing!
            wall_y = -pitch_hh + 12.0 if (by + ty) < 0.0 else (pitch_hh - 12.0)
            mir_ty = 2.0 * wall_y - ty
            w_dy = mir_ty - by
            if abs(w_dy) > 1e-3:
                s = (wall_y - by) / w_dy
                if 0.15 < s < 0.85:
                    bounce_x = bx + dx * s
                    blk1 = lane_blocked_score(bx, by, bounce_x, wall_y, opps, corridor_r=22.0)
                    blk2 = lane_blocked_score(bounce_x, wall_y, tx, ty, opps, corridor_r=22.0)
                    if blk1 < 0.45 and blk2 < 0.45 and dist < 440.0:
                        # Aim at the wall bounce point!
                        tx = bounce_x
                        ty = wall_y
                        blk = (blk1 + blk2) * 0.6
                    else:
                        continue
            else:
                continue

        # Openness around receiver
        min_opp_d = 999.0
        for ox, oy, _, _ in opps:
            d = math.hypot(ox - mx, oy - my)
            if d < min_opp_d:
                min_opp_d = d
        if min_opp_d < 46.0 and not is_cross:
            continue

        # Score: vertical gain + openness + far-post bonus + weak-side isolation bonus
        score = dx * 0.65 + min(min_opp_d, 170.0) * 0.95 - blk * 120.0
        if is_cross and abs(ty) < 125.0:
            score += 145.0  # Golden futsal far-post tap-in / cutback!
        if (by * my < 0.0) and abs(my - by) > 155.0 and tx > bx + 40.0:
            score += 65.0  # Overload-to-isolate weak-side switch!
        if tx > 360.0 and abs(ty) < 130.0:
            score += 48.0  # Central attacking zone bonus

        if score > best_score:
            best_score = score
            best = (tx, ty, score, is_cross)

    return best


class MatchMemory:
    __slots__ = ("gk_slot", "primary_slot", "fixo_slot", "last_tick")

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.fixo_slot: int = 2
        self.last_tick: int = -1


class SpecialOneFCBot:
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
        return {"type": "ready", "teamName": "SpecialOneFC"}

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

        # Adaptive Mourinho pragmatism based on scoreline if available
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

        # Shift block deeper when defending a lead, higher when chasing
        pragmatic_shift = -55.0 if score_diff >= 1 else (55.0 if score_diff <= -1 else 0.0)

        # Canonical coordinates: own team ALWAYS attacks +X, defends -X
        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy
        b_speed = math.hypot(bvx, bvy)

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.0  # 86.0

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

        opp_gk = min(opps, key=lambda o: (o[0] - pitch_hw) ** 2 + o[1] ** 2)
        most_advanced_opp = min(opps, key=lambda o: o[0])  # Closest opponent to our goal

        # Detect kickoff state
        is_kickoff = (abs(bx) < 6.0 and abs(by) < 6.0 and b_speed < 0.05)

        # Detect live shot threat on our goal
        shot_threat = False
        shot_t = 99
        shot_y = by
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= -pitch_hw + 36.0 and tvx_b < -0.18 and abs(ty_b) <= goal_hh + 34.0:
                shot_threat = True
                shot_t = t
                shot_y = ty_b
                break

        # Detect live attacking shot toward opponent goal (for rebound poachers)
        attack_shot_live = False
        if bx > 180.0 and bvx > 1.8:
            hits_og, y_og, _ = ray_crosses_x(bx, by, bvx, bvy, pitch_hw, pitch_hh, br, 55)
            if hits_og and abs(y_og) <= goal_hh + 35.0:
                attack_shot_live = True

        # =====================================================================
        # DYNAMIC ROLE ASSIGNMENT (1 GK + 1 Primary + 1 Fixo + 2 Alas/Pivot)
        # =====================================================================
        # 1. Goalkeeper (closest to own goal center with strong hysteresis)
        gk_scores = []
        for i, m in enumerate(mates):
            d_goal = math.hypot(m[0] - (-pitch_hw + 28.0), m[1] * 1.15)
            if i == mem.gk_slot:
                d_goal -= 95.0
            gk_scores.append((d_goal, i))
        gk_scores.sort()
        gk_slot = gk_scores[0][1]
        mem.gk_slot = gk_slot

        outfield = [i for i in range(team_size) if i != gk_slot]

        # 2. Primary Ball-Chaser / Carrier (lowest TTI among outfield with hysteresis)
        prim_scores = []
        for i in outfield:
            t_val = float(mate_tti[i][0])
            if i == mem.primary_slot:
                t_val -= 2.2
            # Small bonus for being goal-side of ball when defending
            if not we_have_control and mates[i][0] < bx + 10.0:
                t_val -= 1.2
            prim_scores.append((t_val, i))
        prim_scores.sort()
        primary_slot = prim_scores[0][1]
        mem.primary_slot = primary_slot

        rem = [i for i in outfield if i != primary_slot]

        # 3. Fixo (Deep Mid-Block Anchor — deepest remaining player with hysteresis)
        fixo_scores = []
        for i in rem:
            sc = mates[i][0] + abs(mates[i][1]) * 0.22
            if i == mem.fixo_slot:
                sc -= 65.0
            fixo_scores.append((sc, i))
        fixo_scores.sort()
        fixo_slot = fixo_scores[0][1]
        mem.fixo_slot = fixo_slot

        rem2 = [i for i in rem if i != fixo_slot]
        # 4 & 5. Top Ala and Bottom Ala (assigned by Y to minimize crossing)
        if len(rem2) >= 2:
            if mates[rem2[0]][1] <= mates[rem2[1]][1]:
                ala_top, ala_bot = rem2[0], rem2[1]
            else:
                ala_top, ala_bot = rem2[1], rem2[0]
        elif len(rem2) == 1:
            ala_top, ala_bot = rem2[0], -1
        else:
            ala_top, ala_bot = -1, -1

        in_attack_corner = (bx > pitch_hw - 165.0 and abs(by) > goal_hh + 35.0)
        in_own_box = (bx < -pitch_hw + 210.0 and abs(by) < goal_hh + 85.0)

        out = [NONE] * team_size

        for slot in range(team_size):
            px, py, pvx, pvy, pr, kick_cd = mates[slot]
            dx_ball = bx - px
            dy_ball = by - py
            dist_ball = math.hypot(dx_ball, dy_ball)
            can_kick = (kick_cd == 0) and (dist_ball <= pr + br + kick_margin - 0.15)
            want_kick = False
            tx, ty = px, py
            arrive_tau = 7.5

            # =================================================================
            # ROLE 1: GOALKEEPER (Angle Bisector + Sweeper + Counter Launcher)
            # =================================================================
            if slot == gk_slot:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                prim_tti = mate_tti[primary_slot][0]

                if shot_threat:
                    # Intercept incoming shot at earliest reachable point on trajectory
                    best_save = None
                    for t in range(1, min(shot_t + 1, len(traj))):
                        sx, sy, _, _ = traj[t]
                        if sx > -pitch_hw + 185.0:
                            continue
                        df = DRIFT_FACTOR[t]
                        ex = sx - (px + pvx * df)
                        ey = sy - (py + pvy * df)
                        r = REACH_RADIUS[t] + pr + br - 2.0
                        if ex * ex + ey * ey <= r * r:
                            best_save = (sx - 4.0, sy)
                            break
                    if best_save is not None:
                        tx, ty = best_save
                    else:
                        tx = -pitch_hw + 22.0
                        ty = clamp(shot_y, -goal_hh + 15.0, goal_hh - 15.0)
                    arrive_tau = 3.2
                elif (
                    bx < -pitch_hw + 185.0
                    and abs(by) < goal_hh + 45.0
                    and gk_tti <= best_opp_tti - 2
                    and gk_tti <= prim_tti
                ):
                    # Disciplined Sweeper-Keeper rush: only leave line when strictly winning a central box ball
                    tx = clamp(gk_ix - 12.0, -pitch_hw + 18.0, -pitch_hw + 175.0)
                    ty = clamp(gk_iy, -goal_hh - 25.0, goal_hh + 25.0)
                    arrive_tau = 4.0
                else:
                    # Standard Angle-Bisector positioning
                    tx, ty = gk_angle_bisector_pos(bx, by, bvy, pitch_hw, goal_hh)
                    # Lock down near post tightly when ball is in defensive corner
                    if bx < -pitch_hw + 190.0 and abs(by) > goal_hh + 20.0:
                        tx = -pitch_hw + 22.0
                        ty = clamp(math.copysign(goal_hh - 24.0, by), -goal_hh + 15.0, goal_hh - 15.0)
                    arrive_tau = 5.2

                # GK Quick Outlet / Safe Angled Clearance
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        if vx_a > 1.0 or (bx < -pitch_hw + 115.0 and vx_a > 0.25):
                            want_kick = True

            # =================================================================
            # ROLE 2: PRIMARY BALL-CARRIER / PRESSER
            # =================================================================
            elif slot == primary_slot:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]

                if is_kickoff:
                    # Slight vertical offset on kickoff to angle ball cleanly past blocker
                    tx = -8.0
                    ty = 12.0 if (slot % 2 == 0) else -12.0
                    arrive_tau = 3.5
                    if can_kick and dist_ball > 1e-4:
                        nx = dx_ball / dist_ball
                        ny = dy_ball / dist_ball
                        if nx > 0.35:
                            want_kick = True
                else:
                    # Decide desired aim target (Shot vs Pass/Cross/Switch vs Clear vs Dribble)
                    aim_x = pitch_hw
                    aim_y = 0.0
                    mode = "dribble"  # "shoot", "pass", "clear", "dribble"

                    # 1. Evaluate Direct Shot when in attacking half
                    shot_y_t, shot_score, shot_blk, shot_gk_gap = best_shot_target(
                        bx, by, bvx, bvy, opps, opp_gk, pitch_hw, pitch_hh, safe_goal_y
                    )
                    in_shoot_zone = (bx > 180.0 and abs(by) < 255.0) or (bx > 360.0 and abs(by) < 290.0)

                    # 2. Evaluate Mourinho Transition Pass / Far-Post Cross / Switch
                    pass_opt = best_pass_or_switch(slot, gk_slot, bx, by, mates, opps, pitch_hw, pitch_hh)

                    # Determine if direct shot is high-value (clinical finish without choking shot volume)
                    good_shot = in_shoot_zone and (
                        (shot_blk < 0.55 and (shot_score > -16.0 or (bx > 410.0 and shot_gk_gap > 40.0)))
                        or (bx > 475.0 and abs(by) < 185.0 and shot_blk < 0.85)
                        or (bx > 330.0 and best_opp_tti <= 5 and shot_blk < 0.60)
                    )

                    if in_own_box or (bx < -360.0 and not we_have_control):
                        # Emergency or pressured defensive clearance: launch to open flank or outlet!
                        mode = "clear"
                        if pass_opt is not None and pass_opt[2] > 85.0:
                            aim_x, aim_y = pass_opt[0], pass_opt[1]
                        else:
                            aim_x = bx + 320.0
                            aim_y = -210.0 if by < 0.0 else 210.0
                    elif in_attack_corner:
                        # Attacking corner: ALWAYS prioritize cutback / far-post cross over bad-angle shot!
                        mode = "pass"
                        if pass_opt is not None and pass_opt[2] > 65.0:
                            aim_x, aim_y = pass_opt[0], pass_opt[1]
                        else:
                            aim_x = pitch_hw - 115.0
                            aim_y = -62.0 if by > 0.0 else 62.0
                    elif good_shot:
                        # Draw-and-Lay 2v1 vs GK: lay to wide-open far-post runner if direct shot is contested
                        if (
                            pass_opt is not None
                            and pass_opt[3]
                            and pass_opt[2] > 215.0
                            and (shot_gk_gap < 60.0 or shot_blk > 0.30 or abs(by) > 120.0)
                        ):
                            mode = "pass"
                            aim_x, aim_y = pass_opt[0], pass_opt[1]
                        else:
                            mode = "shoot"
                            aim_x, aim_y = pitch_hw, shot_y_t
                    elif pass_opt is not None and (
                        (pass_opt[3] and pass_opt[2] > 175.0)
                        or pass_opt[2] > 135.0
                        or (bx < 100.0 and pass_opt[2] > 85.0)
                    ):
                        # Mourinho instant vertical transition pass / weak-side switch!
                        mode = "pass"
                        aim_x, aim_y = pass_opt[0], pass_opt[1]
                    else:
                        # Controlled vertical dribble: sidestep blocking defender toward open lane!
                        mode = "dribble"
                        aim_x = pitch_hw - 25.0
                        aim_y = clamp(by * 0.56, -140.0, 140.0)
                        for ox, oy, _, _ in opps:
                            if bx < ox < bx + 150.0 and abs(oy - by) < 48.0:
                                # Juke slightly away from immediate frontal defender
                                juke = -65.0 if oy >= by else 65.0
                                aim_y = clamp(by + juke, -pitch_hh + 65.0, pitch_hh - 65.0)
                                break

                    # Compute exact velocity-compensated kick direction
                    adx = aim_x - ix
                    ady = aim_y - iy
                    ad = max(1.0, math.hypot(adx, ady))
                    anx, any_ = adx / ad, ady / ad
                    ux, uy = velocity_compensated_kick_dir(anx, any_, ivx, ivy)

                    # Check if we are on the wrong side of the ball (ahead of ball toward opp goal)
                    wrong_side = (px > ix + 10.0) and (bx < pitch_hw - 90.0)
                    if wrong_side:
                        orbit_dir = 1.0 if (py >= iy) else -1.0
                        if iy > pitch_hh - 75.0:
                            orbit_dir = -1.0
                        elif iy < -pitch_hh + 75.0:
                            orbit_dir = 1.0
                        tx = ix - 28.0
                        ty = clamp(iy + orbit_dir * 38.0, -pitch_hh + 26.0, pitch_hh - 26.0)
                        arrive_tau = 4.2
                    elif not we_have_control and best_opp_tti <= p_tti - 2 and bx < 280.0:
                        # Mid-block containment press: position goal-side to block shot/central lane
                        tx = ix - 24.0
                        ty = iy - (iy * 0.08)
                        arrive_tau = 4.3
                    else:
                        # Clean non-bumping approach: stay just outside contact (25.8) inside kick range (29.0)
                        # when shooting/passing so we never body-bump the ball off-line!
                        if mode in ("shoot", "pass", "clear"):
                            offset = pr + br + 0.8
                            arrive_tau = 3.5 if p_tti <= 10 else 4.8
                        else:
                            offset = pr + br - 1.8
                            arrive_tau = 3.8 if p_tti <= 10 else 5.0
                        tx = ix - ux * offset
                        ty = iy - uy * offset

                    # Kick decision with exact post-kick trajectory check
                    if can_kick and dist_ball > 1e-4:
                        knx = dx_ball / dist_ball
                        kny = dy_ball / dist_ball
                        vx_a = bvx + KICK_STRENGTH * knx
                        vy_a = bvy + KICK_STRENGTH * kny

                        if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                            align = knx * ux + kny * uy
                            if mode == "shoot":
                                hits_g, y_g, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                                if hits_g and abs(y_g) <= safe_goal_y and vx_a > 1.2:
                                    # Fire decisively when aligned, close-range, or under pressure!
                                    min_align = 0.76 if bx > 500.0 else 0.83
                                    if align > min_align or best_opp_tti <= 5:
                                        want_kick = True
                            elif mode == "pass":
                                if align > 0.82 and (vx_a > 0.15 or bx > 360.0):
                                    want_kick = True
                            elif mode == "clear":
                                if vx_a > 1.05 or (bx < -420.0 and vx_a > 0.35 and abs(vy_a) > 1.5):
                                    want_kick = True
                            else:
                                # Dribble: burst past close defender or take clean opportunistic shot
                                opp_close = any(
                                    (ox - bx) ** 2 + (oy - by) ** 2 < 72.0 ** 2 and ox > bx - 15.0
                                    for ox, oy, _, _ in opps
                                )
                                if opp_close and align > 0.78 and vx_a > 1.5:
                                    want_kick = True
                                elif bx > 240.0 and align > 0.90:
                                    hits_g, y_g, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                                    if hits_g and abs(y_g) <= safe_goal_y and vx_a > 1.5:
                                        want_kick = True

            # =================================================================
            # ROLE 3: FIXO / DEEP ANCHOR (Mourinho's Central Shield)
            # =================================================================
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]

                if is_kickoff:
                    # Kickoff Blocker / Collector directly protecting central counter lane!
                    tx = -165.0
                    ty = 0.0
                    arrive_tau = 5.5
                elif f_tti <= 8 and f_tti <= best_opp_tti + 1 and bx < -120.0:
                    # Step up decisively to intercept loose ball in defensive half
                    tx = f_ix - 16.0
                    ty = f_iy
                    arrive_tau = 4.0
                elif we_have_control:
                    # Rock-solid Mourinho Rest-Defense: NEVER get caught on the counter!
                    tx = clamp(bx - 260.0 + pragmatic_shift * 0.5, -pitch_hw + 170.0, 185.0)
                    ty = clamp(by * 0.40, -130.0, 130.0)
                    arrive_tau = 7.0
                else:
                    # Compact Mid-Block Shield: sit between ball and own goal, screening central lane
                    # Also track the most dangerous forward opponent if they lurk behind us
                    shield_x = clamp(bx - 195.0 + pragmatic_shift, -pitch_hw + 145.0, 130.0)
                    if most_advanced_opp[0] < shield_x - 35.0 and most_advanced_opp[0] > -pitch_hw + 120.0:
                        shield_x = clamp((shield_x + most_advanced_opp[0]) * 0.5, -pitch_hw + 140.0, 130.0)
                    # Blend between ball-to-goal line and dangerous runner
                    goal_line_y = by * clamp((shield_x + pitch_hw) / max(80.0, bx + pitch_hw), 0.15, 0.85)
                    tx = shield_x
                    ty = clamp(goal_line_y * 0.72 + most_advanced_opp[1] * 0.28, -155.0, 155.0)
                    arrive_tau = 6.0

                # Safe clearance / vertical launch if ball arrives at Fixo's feet
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 1.0:
                        want_kick = True

            # =================================================================
            # ROLE 4 & 5: ALAS (Overload-to-Isolate Wingers / Far-Post Poachers)
            # =================================================================
            else:
                is_top = (slot == ala_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, _, _ = mate_tti[slot]

                if is_kickoff:
                    # Aggressive kickoff support runners to turn 50/50 wins into fast breaks
                    tx = -28.0 if is_top else -22.0
                    ty = lane_sign * 132.0
                    arrive_tau = 6.0
                elif w_tti <= 13 and w_tti <= best_opp_tti + 2 and bx > 140.0:
                    # Clinical one-timer setup: align behind intercept toward open corner away from GK!
                    open_gy = -68.0 if opp_gk[1] >= 0.0 else 68.0
                    odx = pitch_hw - w_ix
                    ody = open_gy - w_iy
                    od = max(1.0, math.hypot(odx, ody))
                    oux, ouy = velocity_compensated_kick_dir(odx / od, ody / od, bvx, bvy)
                    tx = w_ix - oux * (pr + br - 4.0)
                    ty = w_iy - ouy * (pr + br - 4.0)
                    arrive_tau = 3.0
                elif attack_shot_live:
                    # Crash the box on live shots for GK rebounds!
                    tx = pitch_hw - 115.0
                    ty = lane_sign * 52.0
                    arrive_tau = 4.2
                elif we_have_control:
                    if not ball_on_my_side:
                        # FUTSAL GOLDEN RULE + MOURINHO ISOLATION:
                        # Weak-side Ala sprints to the FAR POST / isolated weak-side channel!
                        if bx > 140.0:
                            tx = clamp(bx + 155.0, 390.0, pitch_hw - 92.0)
                            ty = lane_sign * clamp(112.0 - max(0.0, (bx - 210.0) * 0.22), 45.0, 118.0)
                        else:
                            # Vertical counter-attack spearhead stretching opponent backline!
                            tx = clamp(bx + 265.0, -30.0, pitch_hw - 110.0)
                            ty = lane_sign * 150.0
                    else:
                        # Ball-side Ala: penalty-spot cutback pocket in final third, wall-pass triangle in mid
                        if in_attack_corner:
                            tx = pitch_hw - 185.0
                            ty = lane_sign * 48.0
                        elif bx > 240.0 and abs(by) > 115.0:
                            # Cut inside to penalty-spot cutback lane!
                            tx = clamp(bx - 50.0, 320.0, pitch_hw - 185.0)
                            ty = lane_sign * 76.0
                        elif bx < 50.0:
                            tx = clamp(bx + 195.0, -170.0, pitch_hw - 160.0)
                            ty = lane_sign * 210.0
                        else:
                            tx = clamp(bx + 90.0, -170.0, pitch_hw - 160.0)
                            ty = lane_sign * 180.0
                    arrive_tau = 6.8
                else:
                    # Out of Possession: Compact Mid-Block with Counter-Attack Poise!
                    if ball_on_my_side:
                        # Ball-side Ala drops tighter in our defensive third to double-team cutbacks
                        min_x = -pitch_hw + 145.0 if bx < -280.0 else -pitch_hw + 195.0
                        tx = clamp(bx - 95.0 + pragmatic_shift * 0.6, min_x, 210.0)
                        ty = clamp(by + lane_sign * 42.0, -pitch_hh + 48.0, pitch_hh - 48.0)
                    else:
                        # Weak-side Ala tucks inside to protect the central "house"
                        # while staying poised as our instant Mourinho vertical counter outlet!
                        tx = clamp(bx - 25.0 + pragmatic_shift * 0.4, -pitch_hw + 290.0, 265.0)
                        ty = lane_sign * 105.0
                    arrive_tau = 6.5

                # Clinical one-timer finish or safe forward clear
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2:
                            want_kick = True
                        elif vx_a > 1.4 and bx < -120.0:
                            want_kick = True

            # =================================================================
            # ANTI-CLUMPING SEPARATION (Keep 1-2-1 spacing crisp)
            # =================================================================
            if slot != gk_slot:
                sep_x = 0.0
                sep_y = 0.0
                min_sep = 54.0 if slot != primary_slot else 34.0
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

            # Clamp target within playable pitch
            tx = clamp(tx, -pitch_hw + 16.0, pitch_hw - 16.0)
            ty = clamp(ty, -pitch_hh + 16.0, pitch_hh - 16.0)

            bits = steer_to_point(px, py, pvx, pvy, tx, ty, arrive_tau=arrive_tau)
            if want_kick:
                bits |= KICK

            if team == 1:
                bits = mirror_bits_x(bits)

            out[slot] = bits

        return out


def main() -> None:
    bot = SpecialOneFCBot()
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
