#!/usr/bin/env python3
"""
RicochetArenaFC (team_07, v1) — Pure Heuristic 5v5 HaxBall Bot for `huge` stadium.
Tactical Identity: Indoor Arena Bank-Shot & Pinball Carom Specialist.
  - Exact 0.5-restitution MASL dasherboard bank-passes, end-wall backboard caroms,
    and wide sideline bank-shots on goal
  - Box-lacrosse / indoor-hockey dual-post crease poaching (far-post + GK spill-zone
    rebound crashers) & intentional shot-for-rebound against packed low blocks
  - Vertical defensive-third relief valve (weak-side diagonal switches, board relief
    bank-clears, and open-channel clears) to eliminate sterile possession traps
  - Championship-grade rest defense (angle-bisector Portero with 60-tick trajectory
    solver + Fixo counter-prevention cap + anti-board slot guard + scoreline/clock
    adaptation)

Pure Python stdlib only. Symmetric for Red (team=0) and Blue (team=1).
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

# Precomputed player kinematics tables for t = 0..64 ticks
MAX_PRED_TICKS = 64
TRAJ_TICKS = 60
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
    d2 = dx * dx + dy * dy
    if d2 < 1.69 and (pvx * pvx + pvy * pvy) < 0.025:
        return NONE

    dist = math.sqrt(d2)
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
    ticks: int = TRAJ_TICKS,
) -> list[tuple[float, float, float, float]]:
    """Simulate ball forward with exact damping and 0.5 dasherboard restitution."""
    traj: list[tuple[float, float, float, float]] = [(bx, by, bvx, bvy)]
    x, y, vx, vy = bx, by, bvx, bvy
    max_x = pitch_hw - br
    max_y = pitch_hh - br
    goal_open_y = goal_hh - br * 0.5
    append = traj.append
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

        append((x, y, vx, vy))
    return traj


def compute_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    traj: list[tuple[float, float, float, float]],
    reach_bonus: float = 24.0,
) -> tuple[int, float, float, float, float]:
    """Earliest tick t where player can reach traj[t] (step-4 coarse + exact 1-tick refine)."""
    n = len(traj)
    b0x, b0y, b0vx, b0vy = traj[0]
    if (b0x - px) ** 2 + (b0y - py) ** 2 <= reach_bonus * reach_bonus:
        return 0, b0x, b0y, b0vx, b0vy

    df_tbl = DRIFT_FACTOR
    rr_tbl = REACH_RADIUS
    for t in range(4, n, 4):
        bx, by, bvx, bvy = traj[t]
        df = df_tbl[t]
        ex = bx - (px + pvx * df)
        ey = by - (py + pvy * df)
        r = rr_tbl[t] + reach_bonus
        if ex * ex + ey * ey <= r * r:
            # Exact 1-tick refinement in [t-3 .. t]
            start_t = t - 3
            for rt in range(start_t, t):
                rbx, rby, rbvx, rbvy = traj[rt]
                rdf = df_tbl[rt]
                rex = rbx - (px + pvx * rdf)
                rey = rby - (py + pvy * rdf)
                rr = rr_tbl[rt] + reach_bonus
                if rex * rex + rey * rey <= rr * rr:
                    return rt, rbx, rby, rbvx, rbvy
            return t, bx, by, bvx, bvy

    # Check tail ticks if (n - 1) wasn't a multiple of 4
    rem_start = ((n - 1) // 4) * 4 + 1
    for rt in range(rem_start, n):
        rbx, rby, rbvx, rbvy = traj[rt]
        rdf = df_tbl[rt]
        rex = rbx - (px + pvx * rdf)
        rey = rby - (py + pvy * rdf)
        rr = rr_tbl[rt] + reach_bonus
        if rex * rex + rey * rey <= rr * rr:
            return rt, rbx, rby, rbvx, rbvy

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
    opps: list[tuple[float, float, float, float]],
    corridor_r: float = 24.0,
) -> float:
    """Return blockage score (0.0 = clear, >=1.0 = blocked by opponent)."""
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
            dx = pox - cx
            dy = poy - cy
            d2 = dx * dx + dy * dy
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
    Exact 0.5-restitution MASL dasherboard bank point on y = wall_y.
    Since vy_out = -0.5 * vy_in:
      x_bounce = bx + (tx - bx) * d_in / (d_in + 2.0 * d_out)
    """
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
    """
    Exact 0.5-restitution backboard / end-wall carom point on x = end_x.
    Since vx_out = -0.5 * vx_in:
      y_bounce = by + (ty - by) * d_in / (d_in + 2.0 * d_out)
    """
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
    opps: list[tuple[float, float, float, float]],
    pitch_hw: float,
    pitch_hh: float,
    br: float,
) -> tuple[float, float, float] | None:
    """Find cleanest 0.5-restitution sideline bank pass around pressing defenders."""
    max_y = pitch_hh - br
    best: tuple[float, float, float] | None = None
    best_blk = 0.62
    for wall_y in (-max_y, max_y):
        d1 = abs(wall_y - by)
        d2 = abs(wall_y - ty)
        if d1 < 12.0 or d2 < 12.0 or (d1 + d2) > 430.0:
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
    opps: list[tuple[float, float, float, float]],
    opp_gk: tuple[float, float, float, float],
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
    br: float,
    box_attackers: int,
) -> tuple[float, float, float, bool]:
    """
    Scan 7 direct goalmouth targets + optional 0.5-restitution MASL sideline bank-shot.
    Rewards lateral GK displacement and shot-for-rebound when dual-post poachers are ready.
    """
    aim_edge = goal_hh - GOALPOST_RADIUS - br - 5.0  # ~82.0
    candidates = (
        -aim_edge,
        -aim_edge * 0.50,
        0.0,
        aim_edge * 0.50,
        aim_edge,
    )
    gx = pitch_hw
    gk_x, gk_y, gk_vx, gk_vy = opp_gk
    best_x = gx
    best_y = 0.0
    best_score = -1e9
    best_is_bank = False

    for cy in candidates:
        blk = lane_blocked_score(bx, by, gx, cy, opps, 22.5)
        dist = math.hypot(gx - bx, cy - by)
        t_flight = dist / 4.8
        gk_proj_y = clamp(gk_y + gk_vy * min(8.5, t_flight * 0.5), -goal_hh, goal_hh)
        gk_gap = abs(cy - gk_proj_y)
        gk_reach = 24.0 + t_flight * 1.32
        beat_gk = clamp((gk_gap - gk_reach) * 0.055, -1.7, 2.4)
        # Bonus if shooting opposite to GK's current lateral momentum (mid-displacement!)
        wrong_foot = 0.32 if (cy - gk_y) * gk_vy < -18.0 else 0.0
        # Shot-for-rebound bonus toward far post when dual-post poachers are in the box
        rebound_bonus = 0.45 if (box_attackers >= 2 and bx > 370.0 and (cy * by <= 0.0)) else 0.0
        corner_bonus = abs(cy) * 0.0055
        score = 2.0 - blk * 2.45 + beat_gk + wrong_foot + rebound_bonus + corner_bonus - (dist * 0.0005)
        if score > best_score:
            best_score = score
            best_x = gx
            best_y = cy
            best_is_bank = False

    # MASL Sideline Bank-Shot on Goal (when wide in attacking third & direct lane clogged)
    if best_score < 0.62 and bx > 350.0 and abs(by) > 145.0:
        wall_y = (pitch_hh - br) if by > 0.0 else -(pitch_hh - br)
        far_y = -aim_edge * 0.74 if gk_y >= 0.0 else aim_edge * 0.74
        xb, yb = compute_sideline_bank_point(bx, by, gx, far_y, wall_y)
        if bx + 30.0 < xb < pitch_hw - 30.0:
            bank_dist = math.hypot(xb - bx, yb - by) + math.hypot(gx - xb, far_y - yb)
            if bank_dist < 460.0:
                blk1 = lane_blocked_score(bx, by, xb, yb, opps, 19.5)
                blk2 = lane_blocked_score(xb, yb, gx, far_y, opps, 20.5)
                if blk1 < 0.24 and blk2 < 0.32:
                    bank_score = 1.60 - (blk1 + blk2) * 2.0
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
    lead_tighten: float = 0.0,
) -> tuple[float, float]:
    """Tight futsal/arena Portero ellipse-depth + exact goalpost angle-bisector."""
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
    wide_factor = clamp(abs(by) / 255.0, 0.0, 1.0)
    if bx < -230.0:
        base_depth = clamp(20.0 + (ball_dist - 105.0) * 0.095 - lead_tighten, 18.0, 50.0 - lead_tighten)
        depth = base_depth * (1.0 - 0.38 * wide_factor)
    else:
        depth = clamp(34.0 + (ball_dist - 250.0) * 0.055 - lead_tighten, 24.0, 72.0 - lead_tighten)
    target_x = -pitch_hw + depth

    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    target_y = clamp(target_y + bvy * 4.5, -goal_hh + 15.0, goal_hh - 15.0)
    return target_x, target_y


class MatchMemory:
    __slots__ = ("gk_slot", "primary_slot", "last_tick", "attack_posture_ticks")

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.last_tick: int = -1
        self.attack_posture_ticks: int = 0


class RicochetArenaBot:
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
        return {"type": "ready", "teamName": "RicochetArenaFC"}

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
        if isinstance(score_raw, (list, tuple)) and len(score_raw) >= 2:
            own_s = int(score_raw[0] if team == 0 else score_raw[1])
            opp_s = int(score_raw[1] if team == 0 else score_raw[0])
            score_diff = own_s - opp_s
        elif isinstance(score_raw, dict):
            own_s = int(score_raw.get("red" if team == 0 else "blue", 0))
            opp_s = int(score_raw.get("blue" if team == 0 else "red", 0))
            score_diff = own_s - opp_s

        protect_lead = (score_diff >= 1) and (tick > 6800)
        chase_late = (score_diff <= -1) and (tick > 8400)

        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy
        bspeed = math.hypot(bvx, bvy)

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.5  # ~85.5
        aim_corner_y = safe_goal_y - 4.5  # ~81.0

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

        traj = predict_ball_trajectory(bx, by, bvx, bvy, br, pitch_hw, pitch_hh, goal_hh, TRAJ_TICKS)

        mate_tti = [compute_tti(m[0], m[1], m[2], m[3], traj, m[4] + br + 2.0) for m in mates]
        opp_tti = [compute_tti(o[0], o[1], o[2], o[3], traj, 15.0 + br + 2.0) for o in opps]
        best_opp_tti = min((t[0] for t in opp_tti), default=99)
        best_mate_tti = min((t[0] for t in mate_tti), default=99)
        we_have_control = best_mate_tti <= best_opp_tti + 2

        # Smooth attack_posture hysteresis so Alas don't abandon dual-post positions on 50/50s
        if we_have_control:
            mem.attack_posture_ticks = min(18, mem.attack_posture_ticks + 4)
        else:
            mem.attack_posture_ticks = max(0, mem.attack_posture_ticks - 2)
        attack_posture = we_have_control or (mem.attack_posture_ticks > 6 and bx > 180.0)

        opp_gk = min(opps, key=lambda o: (o[0] - pitch_hw) ** 2 + o[1] ** 2)
        opp_gk_off_line = opp_gk[0] < pitch_hw - 108.0
        danger_opp = min(opps, key=lambda o: o[0] + abs(o[1]) * 0.25)

        # Detect incoming shot on our goal (60-tick horizon catches 1-bounce bank shots!)
        shot_threat = False
        shot_t = 99
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= -pitch_hw + 36.0 and tvx_b < -0.15 and abs(ty_b) <= goal_hh + 34.0:
                shot_threat = True
                shot_t = t
                break

        attack_shot_live = (bvx > 1.65) and (bx > 135.0) and (abs(by) < goal_hh + 145.0)

        # =========================================================
        # DYNAMIC 1-2-1 DIAMOND + DUAL-POST ROLE ASSIGNMENT
        # =========================================================
        best_gk = 0
        best_gk_score = 1e18
        for i in range(team_size):
            mx, my = mates[i][0], mates[i][1]
            sc = math.hypot(mx - (-pitch_hw + 34.0), my * 1.15)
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
            wrong_side_pen = 3.8 if mx > bx + 20.0 else 0.0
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
            fixo_anchor_x = clamp(bx - 210.0, -pitch_hw + 140.0, 115.0)
            fixo_anchor_y = clamp(by * 0.42, -120.0, 120.0)
            fixo_slot = min(
                others,
                key=lambda i: (mates[i][0] - fixo_anchor_x) ** 2 + (mates[i][1] - fixo_anchor_y) ** 2,
            )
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

        is_kickoff = (abs(bx) < 1.5 and abs(by) < 1.5 and bspeed < 0.1)
        in_attack_corner = (bx > pitch_hw - 185.0) and (abs(by) > goal_hh + 8.0)

        # Count dual-post box attackers ready for rebounds
        box_attackers = 0
        for s_idx in (ala_top, ala_bot):
            if s_idx != -1 and mates[s_idx][0] > 450.0 and abs(mates[s_idx][1]) < 195.0:
                box_attackers += 1

        opp_ball_dist = min((math.hypot(ox - bx, oy - by) for ox, oy, _, _ in opps), default=999.0)
        trap_active = (
            (not we_have_control)
            and (bx < 120.0)
            and (bx > -pitch_hw + 155.0)
            and (abs(by) > 155.0)
            and (opp_ball_dist < 58.0)
        )

        # Detect unmarked opponent far-post runner early when defending!
        far_post_threat: tuple[float, float] | None = None
        if not we_have_control and bx < 80.0:
            best_fpt = 1e9
            for ox, oy, _, _ in opps:
                if ox < -200.0 and (oy * by < -900.0) and abs(oy) < goal_hh + 100.0:
                    if ox < best_fpt:
                        best_fpt = ox
                        far_post_threat = (ox, oy)

        # =========================================================
        # MULTI-MODAL PASS, BANK-PASS, END-WALL CAROM & RELIEF FINDER
        # =========================================================
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        best_pass_val = 0.0
        cross_box_tapin = False
        is_bank_pass = False
        in_def_relief_zone = (bx < -165.0)

        if bx > -pitch_hw * 0.78:
            for i in range(team_size):
                if i == best_prim or i == best_gk:
                    continue
                mx, my, mvx, mvy, _, _ = mates[i]
                dist_m = math.hypot(mx - bx, my - by)
                if dist_m < 95.0 or dist_m > 690.0:
                    continue
                lead_t = min(22.0, dist_m / 4.8)
                lead_x = clamp(mx + mvx * lead_t, -pitch_hw + 50.0, pitch_hw - 35.0)
                lead_y = clamp(my + mvy * lead_t, -pitch_hh + 30.0, pitch_hh - 30.0)

                dx_p = lead_x - bx
                # Never recycle backward in defensive half!
                if in_def_relief_zone and dx_p < 55.0:
                    continue
                min_dx = -175.0 if in_attack_corner else (-25.0 if bx > 350.0 else 35.0)
                if dx_p < min_dx:
                    continue

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps, 23.0)
                aim_x, aim_y = lead_x, lead_y
                used_bank = False

                # 1. Exact 0.5-restitution End-Wall Backboard Carom from Deep Wing / Attacking Corner!
                if blk >= 0.40 and bx > pitch_hw - 220.0 and abs(by) > goal_hh - 5.0 and lead_x > pitch_hw - 270.0 and abs(lead_y) < goal_hh + 45.0:
                    end_x = pitch_hw - br
                    cx, cy = compute_endwall_carom_point(bx, by, lead_x, lead_y, end_x)
                    if abs(cy) > goal_hh + br + 5.0 and abs(cy) < pitch_hh - br - 8.0:
                        b1 = lane_blocked_score(bx, by, cx, cy, opps, 19.0)
                        b2 = lane_blocked_score(cx, cy, lead_x, lead_y, opps, 20.0)
                        if (b1 + b2) < min(blk, 0.54):
                            aim_x, aim_y = cx, cy
                            blk = (b1 + b2) * 0.85
                            used_bank = True

                # 2. Exact 0.5-restitution Sideline Dasherboard Bank-Pass!
                if (not used_bank) and blk >= 0.48 and dist_m < 510.0:
                    bank = find_sideline_bank_pass(bx, by, lead_x, lead_y, opps, pitch_hw, pitch_hh, br)
                    if bank is not None and bank[2] < blk - 0.12:
                        aim_x, aim_y, blk = bank[0], bank[1], bank[2]
                        used_bank = True

                if blk > 0.62:
                    continue

                recv_space = min((math.hypot(ox - lead_x, oy - lead_y) for ox, oy, _, _ in opps), default=300.0)
                if recv_space < 42.0 and not (lead_x > 360.0 and abs(lead_y) < 125.0):
                    continue

                val = (
                    (dx_p / 210.0)
                    + min(recv_space, 190.0) / 115.0
                    - blk * 2.25
                    - (dist_m / 920.0)
                )

                # Defensive-third vertical relief valve bonus (weak-side switch or board breakout!)
                if in_def_relief_zone:
                    if lead_y * by < -1600.0 and recv_space > 75.0 and dx_p > 75.0:
                        val += 1.65  # Break touchline press with diagonal switch!
                    elif used_bank and dx_p > 95.0:
                        val += 1.25  # MASL wall-clear relief breakout!
                    elif dx_p > 140.0 and recv_space > 85.0:
                        val += 0.90

                # Midfield weak-side diagonal switch to break counter-presses
                if (-165.0 <= bx < 230.0) and (lead_y * by < -2000.0) and recv_space > 85.0 and dx_p > 65.0:
                    val += 1.15

                # Golden cross-box tap-in (displacing GK laterally!)
                is_tapin = (
                    lead_x > 340.0
                    and abs(lead_y) < goal_hh + 18.0
                    and abs(lead_y - opp_gk[1]) > 56.0
                    and abs(by - lead_y) > 88.0
                    and blk < 0.34
                )
                if is_tapin:
                    val += 3.6
                    if opp_gk[0] < pitch_hw - 98.0:
                        val += 1.6  # Punish rushing sweeper-keeper!

                # Attacking corner cutback / end-wall carom to slot
                if in_attack_corner and lead_x > pitch_hw - 265.0 and abs(lead_y) < goal_hh + 12.0 and blk < 0.38:
                    val += 4.3
                    is_tapin = True

                if used_bank:
                    val += 0.20

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = (aim_x, aim_y)
                    cross_box_tapin = is_tapin
                    is_bank_pass = used_bank

        # Precompute Prim beaten flag for Fixo cover-step
        prim_beaten = (mates[best_prim][0] > bx + 26.0) and (not we_have_control) and (bx < 40.0)

        # =========================================================
        # PER-PLAYER DECISION LOOP
        # =========================================================
        out = [NONE] * team_size
        lead_gk_tighten = 4.0 if protect_lead else 0.0
        fixo_off_cap = 65.0 if protect_lead else (155.0 if chase_late else 90.0)

        for slot in range(team_size):
            px, py, pvx, pvy, pr, kick_cd = mates[slot]
            dx_ball = bx - px
            dy_ball = by - py
            dist_ball = math.hypot(dx_ball, dy_ball)
            can_kick = (kick_cd == 0) and (dist_ball <= pr + br + kick_margin)

            tx = px
            ty = py
            arrive_tau = 7.0
            want_kick = False

            # =====================================================
            # ROLE 1: PORTERO (ANGLE-BISECTOR SWEEPER-GK)
            # =====================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                opp_near_goal = min(
                    (math.hypot(ox - bx, oy - by) for ox, oy, _, _ in opps),
                    default=999.0,
                )
                gk_sweep = (
                    (bx < -pitch_hw + 215.0)
                    and (abs(by) < goal_hh + 75.0)
                    and (gk_tti <= best_opp_tti - 2)
                    and (gk_tti <= mate_tti[best_prim][0])
                    and (not shot_threat)
                )

                if shot_threat:
                    # Goal-line-first trajectory interception
                    inter_t = min(shot_t, max(1, gk_tti))
                    sx, sy, _, _ = traj[inter_t]
                    if sx > -pitch_hw + 82.0:
                        sx, sy, _, _ = traj[shot_t]
                    tx = clamp(sx - 6.0, -pitch_hw + 16.0, -pitch_hw + 75.0)
                    ty = clamp(sy, -goal_hh + 14.0, goal_hh - 14.0)
                    arrive_tau = 2.6
                elif gk_sweep:
                    tx = clamp(gk_ix - 12.0, -pitch_hw + 16.0, -pitch_hw + 205.0)
                    ty = clamp(gk_iy, -goal_hh - 55.0, goal_hh + 55.0)
                    arrive_tau = 3.2
                else:
                    tx, ty = gk_angle_bisector_pos(bx, by, bvy, pitch_hw, goal_hh, lead_gk_tighten)
                    # Retreat cleanly on fast incoming shots
                    if bvx < -1.8 and bx < 120.0:
                        tx = max(-pitch_hw + 18.0, tx - 16.0)
                    arrive_tau = 4.6

                # Zero-hesitation safe clearing (preferring open wing outlet over central traffic)
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        if vx_a > 0.65 or opp_near_goal < 72.0 or shot_threat:
                            want_kick = True

            # =====================================================
            # ROLE 2: PRIMARY (BALL-WINNER / CARRIER / FINISHER)
            # =====================================================
            elif slot == best_prim:
                p_tti, p_ix, p_iy, p_ivx, p_ivy = mate_tti[slot]
                opp_close = opp_ball_dist
                contested_race = best_opp_tti <= p_tti + 5

                shot_x, shot_y, shot_openness, is_bank_shot = pitch_hw, 0.0, 0.0, False
                sweeper_exposed = False
                in_shoot_zone = False

                if is_kickoff:
                    # Symmetric kickoff: drive diagonally away from denser opponent kickoff blockers
                    top_opps = sum(1 for ox, oy, _, _ in opps if ox < 260.0 and oy < -15.0)
                    bot_opps = sum(1 for ox, oy, _, _ in opps if ox < 260.0 and oy > 15.0)
                    if top_opps > bot_opps:
                        k_sign = 1.0
                    elif bot_opps > top_opps:
                        k_sign = -1.0
                    else:
                        k_sign = 1.0 if ((match_id % 2) == 0) else -1.0
                    aim_x, aim_y = pitch_hw * 0.68, k_sign * 105.0
                    mode = "kickoff"
                else:
                    # Only scan 7-ray shot targets when in attacking range or sweeper-GK exposed
                    if (bx > 180.0 and abs(by) < goal_hh + 175.0) or (opp_gk_off_line and bx > -30.0):
                        shot_x, shot_y, shot_openness, is_bank_shot = select_best_shot_target(
                            p_ix, p_iy, opps, opp_gk, pitch_hw, pitch_hh, goal_hh, br, box_attackers
                        )
                        sweeper_exposed = (
                            opp_gk_off_line
                            and bx > -30.0
                            and lane_blocked_score(bx, by, pitch_hw, shot_y, [opp_gk], 24.0) < 0.25
                        )
                        in_shoot_zone = (
                            (bx > 195.0 and abs(by) < goal_hh + 150.0 and not in_attack_corner)
                            or (bx > 350.0 and is_bank_shot)
                            or sweeper_exposed
                        )

                    # Decision mode: Shoot vs Cross-Box Tap-In / Pass / Relief Valve vs Carry
                    choose_pass = False
                    if pass_target_slot != -1:
                        if in_def_relief_zone and (best_pass_val > 1.05 or opp_close < 80.0):
                            choose_pass = True
                        elif cross_box_tapin and (shot_openness < 1.90 or in_attack_corner):
                            choose_pass = True
                        elif in_shoot_zone:
                            # Never fall into sterile pass-over-shot trap: only pass if shot is clogged
                            if shot_openness < 0.48 and best_pass_val > 1.20 and not sweeper_exposed:
                                choose_pass = True
                        elif best_pass_val > 1.48 or (opp_close < 82.0 and best_pass_val > 1.05) or (is_bank_pass and best_pass_val > 1.28):
                            choose_pass = True

                    if in_shoot_zone and not choose_pass:
                        aim_x, aim_y = shot_x, shot_y
                        mode = "shoot"
                    elif choose_pass:
                        aim_x, aim_y = pass_target_pt
                        mode = "pass"
                    elif in_def_relief_zone:
                        # Defensive-third vertical/diagonal relief channel clear (away from traps!)
                        open_side = -1.0 if by >= 0.0 else 1.0
                        aim_x = bx + 380.0
                        aim_y = clamp(
                            by * 1.10 if abs(by) > 40.0 else open_side * 185.0,
                            -pitch_hh + 50.0,
                            pitch_hh - 50.0,
                        )
                        mode = "relief"
                    elif in_attack_corner:
                        # Direct cutback or MASL Pinball Corner-Glass Carom around near-post blocker!
                        slot_x = pitch_hw - 115.0
                        slot_y = -36.0 if by > 0.0 else 36.0
                        if lane_blocked_score(bx, by, slot_x, slot_y, opps, 20.0) > 0.45:
                            end_x = pitch_hw - br
                            cx, cy = compute_endwall_carom_point(bx, by, pitch_hw - 108.0, -46.0 if by > 0.0 else 46.0, end_x)
                            if abs(cy) > goal_hh + br + 5.0 and abs(cy) < pitch_hh - br - 8.0:
                                aim_x, aim_y = cx, cy
                            else:
                                aim_x, aim_y = slot_x, slot_y
                        else:
                            aim_x, aim_y = slot_x, slot_y
                        mode = "cutback"
                    else:
                        # Progressive vertical carry toward goal
                        aim_x = pitch_hw
                        aim_y = clamp(by * 0.55, -safe_goal_y, safe_goal_y)
                        mode = "carry"

                adx = aim_x - p_ix
                ady = aim_y - p_iy
                al = max(1e-6, math.hypot(adx, ady))
                aim_nx, aim_ny = adx / al, ady / al

                if (not we_have_control) and bx < 220.0 and abs(by) > 60.0 and mode != "kickoff":
                    # Cover-shadow defensive approach: curve inside to deny central lane
                    shadow_y = -0.18 if by > 0.0 else 0.18
                    sn_x = aim_nx
                    sn_y = aim_ny + shadow_y
                    sl = max(1e-4, math.hypot(sn_x, sn_y))
                    ux, uy = sn_x / sl, sn_y / sl
                else:
                    ux, uy = velocity_compensated_kick_dir(aim_nx, aim_ny, p_ivx, p_ivy)

                # Physics-exact behind-ball / arc-around / drive-through approach!
                strike_dist = pr + br * 0.70
                app_x = p_ix - ux * strike_dist
                app_y = p_iy - uy * strike_dist

                behind_ball = (p_ix - px) * ux + (p_iy - py) * uy
                perp_err = abs((px - p_ix) * (-uy) + (py - p_iy) * ux)

                if behind_ball > -4.0:
                    if perp_err < 14.0 and dist_ball < 85.0:
                        tx, ty = p_ix + ux * 4.0, p_iy + uy * 4.0
                        arrive_tau = 2.0 if contested_race else 2.8
                    else:
                        tx, ty = app_x, app_y
                        arrive_tau = 2.6 if contested_race else 3.6
                else:
                    # Ahead of ball: cleanly arc around so we NEVER dribble backward toward own goal!
                    side_sign = -1.0 if py < p_iy else 1.0
                    if abs(py - p_iy) < 8.0:
                        side_sign = -1.0 if p_iy > 0.0 else 1.0
                    arc_r = pr + br + 18.0
                    tx = p_ix - ux * (strike_dist + 12.0) - uy * (side_sign * arc_r)
                    ty = p_iy - uy * (strike_dist + 12.0) + ux * (side_sign * arc_r)
                    arrive_tau = 3.5

                tx = clamp(tx, -pitch_hw - 35.0, pitch_hw + 35.0)
                ty = clamp(ty, -pitch_hh - 25.0, pitch_hh + 25.0)

                # Dynamic Kick-Urgency Scaling + Carry-to-Rocket Finishing
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    v_mag = math.hypot(vx_a, vy_a)
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        cos_align = ((vx_a * aim_nx + vy_a * aim_ny) / v_mag) if v_mag > 1e-4 else 0.0
                        urgent = (opp_close < 64.0) or (best_opp_tti <= p_tti + 2)

                        # 1. Clinical Direct Shot: Carry-to-Rocket + Dual-Post Rebound Shot!
                        hits_g, yg, tg = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68)
                        on_frame = hits_g and abs(yg) <= safe_goal_y + 1.5
                        if on_frame and vx_a > 1.45 and mode != "pass":
                            pred_gk_y = clamp(
                                opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[min(tg, 12)],
                                -safe_goal_y,
                                safe_goal_y,
                            )
                            unsaveable_dy = 50.0 + max(0.0, (470.0 - bx) * 0.13)
                            rebound_setup = (
                                (bx > 435.0)
                                and (v_mag >= 5.7)
                                and (
                                    (box_attackers >= 2)
                                    or (box_attackers >= 1 and (yg * by <= 0.0) and abs(yg - pred_gk_y) > 30.0)
                                )
                            )
                            gk_saves_easily = (
                                (not sweeper_exposed)
                                and (not rebound_setup)
                                and (bx < 470.0)
                                and (v_mag < 6.1)
                                and (abs(yg - pred_gk_y) < unsaveable_dy)
                                and (opp_close > 65.0)
                                and (tg > 18)
                            )
                            if not gk_saves_easily:
                                want_kick = True

                        # 2. Scrum / dasherboard-pin pop-out
                        if not want_kick and opp_close < 42.0 and bspeed < 0.72 and vx_a > 0.65:
                            want_kick = True

                        # 3. Mode-specific execution
                        if not want_kick and v_mag > 1.0:
                            if mode == "kickoff":
                                if cos_align > 0.80:
                                    want_kick = True
                            elif mode == "shoot" and is_bank_shot:
                                if cos_align > 0.86 and vx_a > 1.8:
                                    want_kick = True
                            elif mode == "pass":
                                pass_thr = 0.80 if (urgent or cross_box_tapin) else (0.89 if is_bank_pass else 0.87)
                                if cos_align > pass_thr:
                                    want_kick = True
                            elif mode == "relief":
                                if (cos_align > 0.78 and vx_a > 1.4) or (opp_close < 62.0 and vx_a > 1.15):
                                    want_kick = True
                            elif mode == "cutback":
                                if cos_align > 0.80:
                                    want_kick = True
                            else:
                                if urgent and cos_align > 0.80 and vx_a > 1.2:
                                    want_kick = True
                                elif bx > 265.0 and cos_align > 0.92 and opp_close < 90.0 and vx_a > 2.0:
                                    want_kick = True

            # =====================================================
            # ROLE 3: FIXO (REST-DEFENSE ANCHOR / ANTI-BOARD GUARD)
            # =====================================================
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                if is_kickoff:
                    tx = -220.0
                    ty = 0.0
                    arrive_tau = 7.0
                elif shot_threat:
                    # Drop immediately into 6-yard rebound zone to clear GK parries
                    tx = -pitch_hw + 96.0
                    ty = clamp(by * 0.35, -72.0, 72.0)
                    arrive_tau = 3.2
                elif f_tti <= 10 and f_tti <= best_opp_tti + 1 and bx < 160.0 and not (bx < -390.0 and abs(by) > 155.0):
                    # Quick-step loose-ball interception in central zone (never abandon slot for deep corner!)
                    tx = f_ix - 10.0
                    ty = f_iy
                    arrive_tau = 3.2
                elif prim_beaten and f_tti <= 15 and bx < -40.0:
                    # Emergency cover-step when Primary is beaten in our half
                    tx = f_ix - 18.0
                    ty = f_iy
                    arrive_tau = 3.4
                elif (not we_have_control) and bx < -275.0 and abs(by) > 170.0:
                    # Anti-board slot guard: deny opponent corner caroms & cutbacks!
                    tx = clamp(bx - 92.0, -pitch_hw + 112.0, -240.0)
                    ty = clamp(by * 0.42, -92.0, 92.0)
                    arrive_tau = 4.2
                elif (not we_have_control) and bx < -335.0:
                    # Compact central low-block shot screen
                    tx = clamp(bx - 88.0, -pitch_hw + 115.0, -265.0)
                    ty = clamp(by * 0.46, -88.0, 88.0)
                    arrive_tau = 4.5
                elif (not we_have_control) and danger_opp[0] < bx - 25.0 and danger_opp[0] < -80.0 and abs(danger_opp[1]) < 195.0:
                    # Shadow opponent's deepest striker
                    tx = clamp(danger_opp[0] - 28.0, -pitch_hw + 125.0, 55.0)
                    ty = clamp(danger_opp[1] * 0.82, -145.0, 145.0)
                    arrive_tau = 4.8
                elif not we_have_control:
                    # Instant deep transition drop: ALWAYS stay goal-side of counter-attacks!
                    tx = clamp(bx * 0.62 + (-pitch_hw) * 0.38, -pitch_hw + 125.0, 55.0)
                    ty = clamp(by * 0.50, -135.0, 135.0)
                    arrive_tau = 4.8
                else:
                    # Restverteidigung counter-prevention anchor + lurker shadowing!
                    tx = clamp(bx - 215.0, -pitch_hw + 135.0, fixo_off_cap)
                    ty = clamp(by * 0.40, -125.0, 125.0)
                    if we_have_control and bx > 165.0:
                        lurker_x = 1e9
                        lurker_y = 0.0
                        for ox, oy, _, _ in opps:
                            if ox < bx - 60.0 and ox < 175.0 and ox < lurker_x:
                                lurker_x = ox
                                lurker_y = oy
                        if lurker_x < 1e8:
                            tx = min(tx, max(-pitch_hw + 140.0, lurker_x - 32.0))
                            ty = clamp(ty * 0.55 + lurker_y * 0.45, -160.0, 160.0)
                    arrive_tau = 6.0

                # Safe Fixo clear / 2nd-wave shot
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        if vx_a > 1.05 or (bx < -220.0 and vx_a > 0.65):
                            want_kick = True

            # =====================================================
            # ROLES 4 & 5: DUAL ALAS (FAR-POST POACHER & SPILL CRASHER)
            # =====================================================
            else:
                lane_sign = -1.0 if slot == ala_top else 1.0
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]
                ball_on_my_side = (by * lane_sign) >= 0.0

                # Velocity-compensated one-timer alignment using EXACT intercept velocity!
                ball_coming_to_me = (
                    attack_posture
                    and (w_tti <= 15)
                    and (w_tti <= best_opp_tti + 2)
                    and (bx > 110.0)
                    and (w_ix > 240.0)
                )

                if is_kickoff:
                    tx = -20.0
                    ty = lane_sign * 138.0
                    arrive_tau = 6.2
                elif ball_coming_to_me:
                    # Aim directly at open corner for one-touch redirection!
                    one_y = -aim_corner_y if opp_gk[1] >= 0.0 else aim_corner_y
                    odx = pitch_hw - w_ix
                    ody = one_y - w_iy
                    ol = max(1e-6, math.hypot(odx, ody))
                    oux, ouy = velocity_compensated_kick_dir(odx / ol, ody / ol, w_ivx, w_ivy)
                    tx = w_ix - oux * (pr + br * 0.65)
                    ty = w_iy - ouy * (pr + br * 0.65)
                    arrive_tau = 3.0
                elif attack_shot_live:
                    # DUAL-POST REBOUND CRASH (Box Lacrosse Crease System!)
                    if not ball_on_my_side:
                        # Weak-side crashes back pipe (far post)
                        tx = pitch_hw - 105.0
                        ty = lane_sign * 52.0
                    else:
                        # Ball-side crashes GK spill zone right in front of goal!
                        tx = pitch_hw - 148.0
                        ty = lane_sign * 34.0
                    arrive_tau = 3.6
                elif attack_posture:
                    if not ball_on_my_side:
                        # Weak-side Ala: blind-side far-post poacher with wide finishing angle!
                        if bx > 140.0:
                            max_far_x = pitch_hw - 130.0 if bx > 520.0 else pitch_hw - 108.0
                            tx = clamp(bx + 175.0, 365.0, max_far_x)
                            ty = lane_sign * clamp(110.0 - max(0.0, (bx - 205.0) * 0.18), 54.0, 118.0)
                        else:
                            # Exploit weak-side channel on transition / relief switch
                            tx = clamp(bx + 295.0, 10.0, pitch_hw - 92.0)
                            ty = lane_sign * 148.0
                    else:
                        # Ball-side Ala: penalty-spot cutback pocket or wide board-pass outlet
                        if in_attack_corner:
                            # Penalty-spot / near-crease cutback & carom collector
                            tx = pitch_hw - 155.0
                            ty = -lane_sign * 20.0
                        elif bx > 350.0:
                            # Hold balanced penalty-spot cutback / rebound pocket
                            tx = clamp(bx - 55.0, 310.0, pitch_hw - 155.0)
                            ty = lane_sign * 105.0
                        else:
                            # Wide dasherboard bank-pass outlet
                            tx = clamp(bx + 105.0, -200.0, pitch_hw - 150.0)
                            ty = lane_sign * 200.0
                    arrive_tau = 6.0
                else:
                    # Out of possession: compact half-space block + touchline trap + far-post mark
                    if ball_on_my_side:
                        if trap_active:
                            tx = clamp(bx - 52.0, -pitch_hw + 165.0, 195.0)
                            ty = clamp(by - lane_sign * 42.0, -pitch_hh + 48.0, pitch_hh - 48.0)
                            arrive_tau = 4.2
                        else:
                            tx = clamp(bx - 110.0, -pitch_hw + 180.0, 220.0)
                            ty = clamp(by * 0.72 + lane_sign * 38.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                            arrive_tau = 6.0
                    else:
                        if far_post_threat is not None and (far_post_threat[1] * lane_sign) > 0.0:
                            # Mark unmarked far-post runner goal-side!
                            tx = clamp(far_post_threat[0] - 24.0, -pitch_hw + 115.0, -140.0)
                            ty = clamp(far_post_threat[1] * 0.85, -goal_hh - 40.0, goal_hh + 40.0)
                            arrive_tau = 4.6
                        elif bx < -180.0:
                            # Poised weak-side outlet for relief switch / counter
                            tx = clamp(bx + 245.0, -230.0, 175.0)
                            ty = lane_sign * 118.0
                            arrive_tau = 6.2
                        else:
                            # Tuck narrow into opposite half-space to deny central #10s
                            tx = clamp(bx - 75.0, -pitch_hw + 205.0, 235.0)
                            ty = lane_sign * 92.0
                            arrive_tau = 6.2

                # Opportunistic one-timer finish or instant counter clear
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                        if hits_goal and abs(y_goal) <= safe_goal_y + 4.0 and vx_a > 1.1:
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
                    sd2 = sdx * sdx + sdy * sdy
                    min_sep = 48.0 if slot != best_prim else 34.0
                    if 1e-6 < sd2 < min_sep * min_sep:
                        sd = math.sqrt(sd2)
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
    bot = RicochetArenaBot()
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
