#!/usr/bin/env python3
"""
Real Specialismo v5 (team_08) — Pure Heuristic 5v5 HaxBall Bot for `huge` stadium.
Tactical Philosophy (Ancelotti / Mourinho Hybrid — Pragmatic Tournament Tactician & Set-Piece Specialist):
  - Championship-grade 1-2-1 Diamond + Angle-Bisector Portero defensive floor
  - Dedicated phase-aware Kickoff Set-Piece Engine (3 rotating routines + anti-kickoff wall)
  - True Scoreline & Clock-Adaptive Game-State Manager (scores[team], tick/10800):
    LOCKDOWN_LATE / PROTECT_LEAD (Mourinho low-block + corner pin) vs BALANCED vs CHASE_TRAIL (Ancelotti late box surge)
  - Pressure-adaptive 1-touch tempo, relational Ala one-touch box layoffs, wall-bounce bank passes,
    rebound-generating low-block shots, and lane-aware deep-pin escapes.

Implements the batched NDJSON stdio protocol (`init` -> `step_batch` -> `reset_matches` -> `shutdown`).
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

# Physics constants (huge stadium: 1500x640, goal 210, kickoff_radius 100)
PLAYER_ACCEL = 0.1
PLAYER_DAMPING = 0.96
BALL_DAMPING = 0.99
BALL_WALL_RESTITUTION = 0.5
KICK_STRENGTH = 5.0
GOALPOST_RADIUS = 8.0
MAX_PLAYER_SPEED = PLAYER_ACCEL / (1.0 - PLAYER_DAMPING)  # 2.5
MATCH_TICKS = 10800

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

# Precomputed player kinematics tables for t = 0..65 ticks
MAX_PRED_TICKS = 65
TRAJ_TICKS = 58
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
    """Simulate ball forward with exact damping and wall restitution."""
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
    """Earliest tick t where player can reach traj[t]."""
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
    if bx < -pitch_hw + 250.0 and vx_after < -1.0 and abs(by) < goal_hh + 85.0:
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
    """Fast inlined blockage score (0.0 = clear, >=1.0 = blocked)."""
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 1e-6:
        return 0.0
    inv_ab = 1.0 / ab_len_sq
    block = 0.0
    for ox, oy, ovx, ovy in opps:
        pox = ox + ovx * 4.5
        poy = oy + ovy * 4.5
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_ab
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
    """Compute unit kick normal u so (bvel + KICK_STRENGTH * u) aligns with (aim_nx, aim_ny)."""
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
    protect_mode: bool = False,
) -> tuple[float, float]:
    """Futsal Portero angle-bisector position cutting the shooting triangle."""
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
        max_d = 46.0 if protect_mode else 50.0
        depth = clamp(22.0 + (ball_dist - 110.0) * 0.075, 19.0, max_d)
    else:
        max_d = 64.0 if protect_mode else 72.0
        depth = clamp(30.0 + (ball_dist - 240.0) * 0.055, 25.0, max_d)

    if bvx < -1.8:
        depth = max(19.0, depth - 10.0)

    target_x = -pitch_hw + depth
    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    target_y = clamp(target_y + bvy * 4.8, -goal_hh + 16.0, goal_hh - 16.0)
    return target_x, target_y


def best_goal_shot(
    ix: float,
    iy: float,
    opps: list[tuple[float, float, float, float]],
    opp_gk: tuple[float, float, float, float],
    pitch_hw: float,
    safe_goal_y: float,
) -> tuple[float, float, float]:
    """Scan 5 goal-mouth targets and return (best_y, best_block_score, gk_beat_margin)."""
    c_far = safe_goal_y - 3.5
    c_mid = safe_goal_y * 0.50
    cands = (-c_far, -c_mid, 0.0, c_mid, c_far)
    gk_y = opp_gk[1]
    gk_vy = opp_gk[3]
    dist_to_goal = max(35.0, pitch_hw - ix)
    t_flight = int(clamp(dist_to_goal / 5.2, 3.0, 55.0))
    pred_gk_y = clamp(gk_y + gk_vy * DRIFT_FACTOR[min(t_flight, 14)], -safe_goal_y, safe_goal_y)
    gk_reach = REACH_RADIUS[min(t_flight, MAX_PRED_TICKS)] * 0.78 + 20.0

    best_y = 0.0
    best_cost = 1e9
    best_blk = 1e9
    best_margin = -999.0

    for cy in cands:
        blk = lane_blocked_score(ix, iy, pitch_hw, cy, opps, 23.0)
        gk_dist = abs(cy - pred_gk_y)
        margin = gk_dist - gk_reach
        gk_pen = max(0.0, (68.0 - gk_dist) / 68.0) * 0.98
        corner_bonus = -0.12 * (abs(cy) / max(1.0, safe_goal_y))
        cost = blk + gk_pen + corner_bonus
        if cost < best_cost:
            best_cost = cost
            best_y = cy
            best_blk = blk
            best_margin = margin

    return best_y, best_blk, best_margin


def find_bank_pass_point(
    bx: float,
    by: float,
    tx: float,
    ty: float,
    opps: list[tuple[float, float, float, float]],
    pitch_hh: float,
    br: float,
) -> tuple[float, float, float] | None:
    """1-bounce indoor wall bank pass off top/bottom wall."""
    max_y = pitch_hh - br
    best = None
    best_blk = 0.44

    for wall_y in (-max_y, max_y):
        d1 = abs(wall_y - by)
        d2 = abs(wall_y - ty)
        if d1 < 25.0 or d2 < 25.0 or (d1 + d2) > 440.0:
            continue
        frac = d1 / (d1 + 2.0 * d2)
        wx = bx + (tx - bx) * frac
        blk1 = lane_blocked_score(bx, by, wx, wall_y, opps, 21.0)
        if blk1 >= best_blk:
            continue
        blk2 = lane_blocked_score(wx, wall_y, tx, ty, opps, 21.0)
        tot = blk1 + blk2
        if tot < best_blk:
            best_blk = tot
            best = (wx, wall_y, tot)
    return best


class MatchMemory:
    __slots__ = (
        "gk_slot",
        "primary_slot",
        "last_tick",
        "last_phase",
        "kickoff_count",
        "kickoff_ticks",
        "post_kickoff_ticks",
        "post_kickoff_routine",
    )

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.last_tick: int = -1
        self.last_phase: int = -1
        self.kickoff_count: int = 0
        self.kickoff_ticks: int = 0
        self.post_kickoff_ticks: int = 0
        self.post_kickoff_routine: int = 0


class RealSpecialismoBot:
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
        return {"type": "ready", "teamName": "RealSpecialismo"}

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
        phase = int(state.get("phase", 2))
        mem = self._get_mem(match_id, tick)

        # =========================================================
        # SCORELINE & CLOCK-ADAPTIVE GAME-STATE MANAGER
        # =========================================================
        scores = state.get("scores")
        score_diff = 0
        if isinstance(scores, (list, tuple)) and len(scores) >= 2:
            own_s = int(scores[team])
            opp_s = int(scores[1 - team])
            score_diff = own_s - opp_s
        rem_ticks = max(0, MATCH_TICKS - tick)

        # Game state flags
        lockdown_late = (score_diff >= 1) and (rem_ticks < 1800)  # Final 30s protecting lead
        protect_lead = (score_diff >= 1) and (rem_ticks < 4800 or score_diff >= 2)
        chase_trail = (score_diff <= -1) and (rem_ticks < 5400)
        desperate_chase = (score_diff <= -1) and (rem_ticks < 2400)  # Final 40s trailing

        # Kickoff phase tracking (phase 0=KickoffRed, 1=KickoffBlue, 2=Playing)
        our_kickoff = (phase == 0 and team == 0) or (phase == 1 and team == 1)
        opp_kickoff = (phase == 1 and team == 0) or (phase == 0 and team == 1)
        if our_kickoff:
            if mem.last_phase != phase:
                mem.kickoff_count += 1
                mem.kickoff_ticks = 0
                raw_ball_y = float(state["ball"][1])
                p0_y = float(state["players"][0 if team == 0 else team_size]["y"])
                mem.post_kickoff_routine = (mem.kickoff_count + match_id + int(abs(raw_ball_y * 10.0) + abs(p0_y))) % 3
            else:
                mem.kickoff_ticks += 1
            mem.post_kickoff_ticks = 0
        else:
            if mem.last_phase == (0 if team == 0 else 1) and phase == 2:
                mem.post_kickoff_ticks = 35
            elif mem.post_kickoff_ticks > 0:
                mem.post_kickoff_ticks -= 1
            mem.kickoff_ticks = 0
        mem.last_phase = phase

        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy
        bspeed = math.hypot(bvx, bvy)

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.5  # ~85.5
        aim_corner_y = safe_goal_y - 4.0  # ~81.5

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

        opp_gk = min(opps, key=lambda o: (o[0] - pitch_hw) ** 2 + o[1] ** 2)
        danger_opp = min(opps, key=lambda o: o[0] + abs(o[1]) * 0.25)

        # Detect incoming shot on our goal
        shot_threat = False
        shot_t = 99
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= -pitch_hw + 36.0 and tvx_b < -0.15 and abs(ty_b) <= goal_hh + 32.0:
                shot_threat = True
                shot_t = t
                break

        attack_shot_live = (bvx > 1.55) and (bx > 130.0) and (abs(by) < goal_hh + 145.0)

        # =========================================================
        # DYNAMIC 1-2-1 DIAMOND ROLE ASSIGNMENT
        # =========================================================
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

        # Drop primary hysteresis slightly on fast forward balls for crisp receiver hand-offs
        prim_hyst = 1.4 if (bvx > 2.2 and bx > 100.0) else 2.6
        best_prim = outfield[0] if outfield else 0
        best_prim_score = 1e18
        for i in outfield:
            tti = mate_tti[i][0]
            mx = mates[i][0]
            wrong_side_pen = 3.8 if mx > bx + 20.0 else 0.0
            sc = float(tti) + wrong_side_pen
            if i == mem.primary_slot:
                sc -= prim_hyst
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        fixo_slot = -1
        if others:
            fixo_anchor_x = clamp(bx - 210.0, -pitch_hw + 145.0, 120.0)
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

        is_kickoff = our_kickoff or opp_kickoff or (abs(bx) < 1.5 and abs(by) < 1.5 and bspeed < 0.1)
        in_attack_corner = (bx > pitch_hw - 180.0) and (abs(by) > goal_hh + 8.0)

        opp_ball_dist = min((math.hypot(ox - bx, oy - by) for ox, oy, _, _ in opps), default=999.0)
        trap_active = (
            (not we_have_control)
            and (bx < (180.0 if chase_trail else 120.0))
            and (bx > -pitch_hw + 155.0)
            and (abs(by) > 155.0)
            and (opp_ball_dist < 58.0)
        )

        # Count attackers already in box for rebound-generating low-block shots
        box_crashers = 0
        for i in outfield:
            if i != best_prim and mates[i][0] > 460.0 and abs(mates[i][1]) < goal_hh + 75.0:
                box_crashers += 1

        # =========================================================
        # FAST PASS & BANK-PASS TARGET FINDER
        # =========================================================
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        best_pass_val = 0.0
        cross_box_tapin = False
        is_bank_pass = False

        if bx > -pitch_hw * 0.72:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _ = mates[i]
                min_dx = -180.0 if in_attack_corner else (-25.0 if bx > 340.0 else 45.0)
                if mx < bx + min_dx:
                    continue
                raw_dist = math.hypot(mx - bx, my - by)
                if raw_dist < 82.0 or raw_dist > 650.0:
                    continue

                t_lead = clamp(raw_dist / 4.6, 3.5, 16.0)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 32.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 32.0, pitch_hh - 32.0)

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps, 23.0)
                used_bank = False
                aim_pt = (lead_x, lead_y)

                if blk >= 0.54:
                    bank = find_bank_pass_point(bx, by, lead_x, lead_y, opps, pitch_hh, br)
                    if bank is not None and raw_dist < 490.0 and lead_x > bx + 65.0:
                        aim_pt = (bank[0], bank[1])
                        blk = bank[2] + 0.15
                        used_bank = True
                    else:
                        continue

                gb1 = lane_blocked_score(lead_x, lead_y, pitch_hw, -aim_corner_y, opps, 23.0)
                gb2 = lane_blocked_score(lead_x, lead_y, pitch_hw, aim_corner_y, opps, 23.0)
                min_gblk = gb1 if gb1 < gb2 else gb2

                recv_space = min((math.hypot(ox - lead_x, oy - lead_y) for ox, oy, _, _ in opps), default=300.0)
                space_bonus = min(recv_space, 145.0) * 0.009

                val = (lead_x - bx) * 0.012 - blk * 2.4 - min_gblk * 0.95 + space_bonus
                is_tapin = False
                if in_attack_corner and lead_x > pitch_hw - 280.0 and abs(lead_y) < goal_hh + 35.0:
                    val += 4.3
                    is_tapin = True
                elif lead_x > 340.0 and abs(lead_y) < goal_hh + 38.0 and abs(lead_y - opp_gk[1]) > 54.0:
                    val += 3.6 + (1.7 if opp_gk[0] < pitch_hw - 95.0 else 0.0) + (0.9 if lead_x > 460.0 else 0.0)
                    is_tapin = True
                elif lead_x > 300.0 and abs(lead_y) < goal_hh + 55.0:
                    val += 1.6

                # Fast vertical transition bonus (Ancelotti counter)
                if bx < 130.0 and lead_x > bx + 150.0 and recv_space > 80.0:
                    val += 1.35
                # Weak-side diagonal switch to break counter-presses & low blocks
                if bx < 260.0 and (lead_y * by < -2000.0) and recv_space > 85.0 and lead_x > bx + 55.0:
                    val += 1.15

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = aim_pt
                    cross_box_tapin = is_tapin
                    is_bank_pass = used_bank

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

            # =====================================================
            # ROLE 1: PORTERO (ANGLE-BISECTOR GK + LANE-AWARE ESCAPE)
            # =====================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_box = (bx < -pitch_hw + 225.0) and (abs(by) < goal_hh + 75.0)
                gk_is_fastest = gk_tti <= best_mate_tti + 1 and gk_tti <= best_opp_tti + 2

                if shot_threat:
                    save_t = max(1, min(shot_t, gk_tti))
                    sx, sy, _, _ = traj[min(save_t, len(traj) - 1)]
                    tx = clamp(sx - 6.0, -pitch_hw + 16.0, -pitch_hw + 145.0)
                    ty = clamp(sy, -goal_hh + 14.0, goal_hh - 14.0)
                    arrive_tau = 2.6
                elif in_box and gk_is_fastest and bx < -pitch_hw + 185.0:
                    # Lane-aware approach: angle clearance slightly toward open flank if unpressured
                    open_y_bias = 0.0
                    if best_opp_tti > 4:
                        top_blk = lane_blocked_score(bx, by, bx + 260.0, -175.0, opps, 28.0)
                        bot_blk = lane_blocked_score(bx, by, bx + 260.0, 175.0, opps, 28.0)
                        open_y_bias = 6.0 if top_blk < bot_blk else -6.0
                    tx = gk_ix - 12.0
                    ty = gk_iy + open_y_bias
                    arrive_tau = 3.0
                else:
                    tx, ty = gk_angle_bisector_pos(
                        bx, by, bvx, bvy, pitch_hw, goal_hh, protect_mode=(protect_lead or lockdown_late)
                    )
                    arrive_tau = 5.6

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.85:
                        want_kick = True

            # =====================================================
            # ROLE 2: PRIMARY (SET-PIECE KICKER / TEMPO CARRIER / FINISHER)
            # =====================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = opp_ball_dist
                contested_race = (best_opp_tti <= p_tti + 5)

                in_def_danger = (bx < -pitch_hw * 0.42) and (best_opp_tti <= p_tti + 10)
                opp_gk_off_line = (opp_gk[0] < pitch_hw - 108.0)
                opp_gk_rushing = (opp_gk[0] < pitch_hw - 95.0)
                in_shoot_zone = (
                    ((bx > (120.0 if chase_trail else 160.0)) or (opp_gk_off_line and bx > 10.0))
                    and (abs(by) < goal_hh + 160.0)
                    and (not in_attack_corner)
                )

                shot_y, shot_blk, gk_margin = best_goal_shot(ix, iy, opps, opp_gk, pitch_hw, safe_goal_y)

                want_pass = False

                if our_kickoff:
                    # Dedicated 3-routine Futsal Kickoff Set-Piece Engine!
                    # Routines 0/1: Crisp own-half short diagonal layoff (-15, ±135) — 100% unpressable!
                    # Routine 2: Sidewall bank-blitz off top wall into sprinting Ala's stride!
                    routine = mem.post_kickoff_routine
                    if routine == 0:
                        aim_x, aim_y = -15.0, -135.0
                    elif routine == 1:
                        aim_x, aim_y = -15.0, 135.0
                    else:
                        aim_x, aim_y = 115.0, -(pitch_hh - br)
                    want_pass = True
                elif opp_kickoff:
                    aim_x, aim_y = pitch_hw, 0.0
                elif lockdown_late and bx > 180.0 and abs(by) > 95.0 and opp_close < 130.0:
                    # Mourinho Corner-Pin in final 30s protecting a lead!
                    aim_x = pitch_hw - 55.0
                    aim_y = (pitch_hh - 40.0) if by >= 0.0 else -(pitch_hh - 40.0)
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 100.0:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    else:
                        # Deep-pin escape: check open sideline relief lane instead of kicking into central press!
                        top_c_blk = lane_blocked_score(bx, by, bx + 340.0, -pitch_hh + 45.0, opps, 25.0)
                        bot_c_blk = lane_blocked_score(bx, by, bx + 340.0, pitch_hh - 45.0, opps, 25.0)
                        aim_x = bx + 380.0
                        if top_c_blk + 0.25 < bot_c_blk:
                            aim_y = -pitch_hh + 45.0
                        elif bot_c_blk + 0.25 < top_c_blk:
                            aim_y = pitch_hh - 45.0
                        else:
                            aim_y = clamp(
                                by * 1.15 if abs(by) > 35.0 else (185.0 if by >= 0.0 else -185.0),
                                -pitch_hh + 45.0,
                                pitch_hh - 45.0,
                            )
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    else:
                        aim_x = pitch_hw - 118.0
                        aim_y = -34.0 if by > 0.0 else 34.0
                elif in_shoot_zone:
                    aim_x, aim_y = pitch_hw, shot_y
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and abs(by) > (42.0 if opp_gk_rushing else 52.0)
                        and not (bx > 520.0 and shot_blk < 0.30)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    elif (
                        shot_blk > (0.62 if box_crashers >= 1 else 0.54)
                        and pass_target_slot != -1
                        and best_pass_val > 1.18
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    elif (
                        bx > 365.0
                        and abs(by) > 95.0
                        and shot_blk > 0.48
                        and box_crashers >= 1
                        and pass_target_slot == -1
                    ):
                        # Indoor Arena Far-Post Wrap: carom off end-wall across the 6-yard box!
                        aim_x = pitch_hw - 10.0
                        aim_y = (goal_hh + 34.0) if by > 0.0 else -(goal_hh + 34.0)
                elif pass_target_slot != -1 and bx > -340.0 and (opp_close < 135.0 or best_pass_val > 1.55 or is_bank_pass):
                    aim_x, aim_y = pass_target_pt
                    want_pass = True
                else:
                    aim_x, aim_y = pitch_hw, shot_y * 0.60

                if opp_kickoff:
                    tx, ty = -114.0, clamp(by * 0.35, -28.0, 28.0)
                    arrive_tau = 2.0
                else:
                    gx = aim_x - ix
                    gy = aim_y - iy
                    g_len = max(1e-4, math.hypot(gx, gy))
                    aim_nx, aim_ny = gx / g_len, gy / g_len

                    if not we_have_control and bx < 220.0 and abs(by) > 60.0:
                        shadow_y = -0.18 if by > 0.0 else 0.18
                        sn_x = aim_nx
                        sn_y = aim_ny + shadow_y
                        sl = max(1e-4, math.hypot(sn_x, sn_y))
                        strike_nx, strike_ny = sn_x / sl, sn_y / sl
                    else:
                        strike_nx, strike_ny = velocity_compensated_kick_dir(aim_nx, aim_ny, ivx, ivy)

                    strike_dist = pr + br * 0.68
                    app_x = ix - strike_nx * strike_dist
                    app_y = iy - strike_ny * strike_dist

                    behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
                    perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

                    if behind_ball > -4.0:
                        if perp_err < 14.5 and dist_ball < 85.0:
                            tx, ty = ix + strike_nx * 4.5, iy + strike_ny * 4.5
                            arrive_tau = 1.9 if contested_race else 2.7
                        else:
                            tx, ty = app_x, app_y
                            arrive_tau = 2.5 if contested_race else 3.5
                    else:
                        side_sign = -1.0 if py < iy else 1.0
                        if abs(py - iy) < 8.0:
                            side_sign = -1.0 if iy > 0.0 else 1.0
                        arc_r = pr + br + 18.0
                        tx = ix - strike_nx * (strike_dist + 12.0) - strike_ny * (side_sign * arc_r)
                        ty = iy - strike_ny * (strike_dist + 12.0) + strike_nx * (side_sign * arc_r)
                        arrive_tau = 3.4

                    tx = clamp(tx, -pitch_hw - 35.0, pitch_hw + 35.0)
                    ty = clamp(ty, -pitch_hh - 25.0, pitch_hh + 25.0)

                    # --- Pressure-Adaptive 1-Touch Rocket & Pass Kick Decision ---
                    if can_kick and dist_ball > 1e-4:
                        nx = dx_ball / dist_ball
                        ny = dy_ball / dist_ball
                        vx_a = bvx + KICK_STRENGTH * nx
                        vy_a = bvy + KICK_STRENGTH * ny
                        v_mag = math.hypot(vx_a, vy_a)

                        if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                            # 1. Direct corner rocket on goal (plus sweeper-keeper punishment & rebound generation!)
                            hits_goal, y_goal, t_goal = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68)
                            if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.4:
                                pred_gk_y = clamp(
                                    opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[min(t_goal, 12)],
                                    -safe_goal_y,
                                    safe_goal_y,
                                )
                                sweeper_exposed = (
                                    opp_gk_off_line
                                    and lane_blocked_score(bx, by, pitch_hw, y_goal, [opp_gk], 24.0) < 0.28
                                )
                                # Rebound-generation shot: if crasher is in box, fire hard corner shots!
                                rebound_shot = (
                                    bx > 345.0
                                    and box_crashers >= 1
                                    and abs(y_goal) > 38.0
                                    and v_mag > 4.5
                                )
                                gk_reach_now = REACH_RADIUS[min(t_goal, MAX_PRED_TICKS)] * 0.68 + 18.0
                                rocket_corner = (bx > 370.0) and (v_mag >= 6.1) and (abs(y_goal) > 45.0)
                                gk_easy_save = (
                                    (bx < 445.0)
                                    and (abs(y_goal - pred_gk_y) < gk_reach_now)
                                    and (opp_close > 72.0)
                                    and (v_mag < 6.4)
                                    and (not rocket_corner)
                                )
                                if sweeper_exposed or rebound_shot or (not gk_easy_save):
                                    want_kick = True

                            # 2. Defensive emergency clear
                            if not want_kick and in_def_danger and vx_a > 1.05:
                                want_kick = True

                            # 3. Scrum / pin pop-out
                            if not want_kick and opp_close < 44.0 and bspeed < 0.75 and vx_a > 0.60:
                                want_kick = True

                            # 4. Pressure-adaptive 1-touch pass / bank pass / cutback / kickoff
                            if not want_kick and v_mag > 1.0:
                                cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                                high_press = (best_opp_tti <= 5) or (opp_close < 68.0)
                                if our_kickoff and cos_align > 0.84:
                                    want_kick = True
                                elif in_attack_corner and cos_align > (0.74 if high_press else 0.80):
                                    want_kick = True
                                elif want_pass and cross_box_tapin and cos_align > (0.72 if high_press else 0.78):
                                    want_kick = True
                                elif want_pass and cos_align > (
                                    0.89 if is_bank_pass else (0.78 if high_press else 0.86)
                                ):
                                    want_kick = True
                                elif bx > 240.0 and cos_align > (0.84 if high_press else 0.91) and opp_close < 100.0:
                                    want_kick = True
                                elif opp_close < 78.0 and cos_align > 0.74 and vx_a > 0.75:
                                    want_kick = True

            # =====================================================
            # ROLE 3: FIXO (PRAGMATIC ANCHOR / GAME-STATE SHIFTER)
            # =====================================================
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                prim_beaten = (not we_have_control) and (bx < 0.0) and (mates[best_prim][0] > bx + 25.0)
                f_int_win = 14 if prim_beaten else 10
                if our_kickoff:
                    tx, ty = -215.0, 0.0
                    arrive_tau = 6.5
                elif opp_kickoff:
                    tx, ty = -245.0, 0.0
                    arrive_tau = 5.5
                elif f_tti <= f_int_win and f_tti <= best_opp_tti + 1 and bx < (240.0 if chase_trail else 160.0):
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 3.0
                elif we_have_control:
                    # Game-state adaptive Rest-Defense Cap!
                    if lockdown_late:
                        fixo_cap = -45.0
                    elif protect_lead:
                        fixo_cap = 45.0
                    elif desperate_chase:
                        fixo_cap = 395.0
                    elif chase_trail:
                        fixo_cap = 265.0
                    else:
                        fixo_cap = 130.0

                    tx = clamp(bx - (175.0 if chase_trail else 225.0), -pitch_hw + 150.0, fixo_cap)
                    ty = clamp(by * 0.42, -140.0, 140.0)
                    # Anti-counter lurker guard when leading or balanced
                    if (not chase_trail) and bx > 180.0 and danger_opp[0] < bx - 70.0 and danger_opp[0] < 160.0:
                        tx = min(tx, max(-pitch_hw + 145.0, danger_opp[0] - 32.0))
                        ty = ty * 0.55 + clamp(danger_opp[1], -140.0, 140.0) * 0.45
                    arrive_tau = 6.6
                else:
                    deep_shift = -45.0 if (protect_lead or lockdown_late) else (35.0 if chase_trail else 0.0)
                    if bx < -280.0 and abs(by) > 175.0:
                        tx = clamp(bx - 95.0, -pitch_hw + 115.0, -240.0)
                        ty = clamp(by * 0.42, -95.0, 95.0)
                    elif bx < -340.0:
                        tx = clamp(bx - 125.0, -pitch_hw + 115.0, -200.0)
                        ty = clamp(by * 0.54, -115.0, 115.0)
                    else:
                        tx = clamp(bx * 0.62 + (-pitch_hw) * 0.38 + deep_shift, -pitch_hw + 135.0, 65.0 + deep_shift)
                        ty = clamp(by * 0.52, -145.0, 145.0)
                    if danger_opp[0] < bx - 30.0 and danger_opp[0] < -60.0 and abs(danger_opp[1]) < 175.0:
                        tx = min(tx, danger_opp[0] - 28.0)
                        ty = ty * 0.45 + danger_opp[1] * 0.55
                    arrive_tau = 5.2

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2:
                            want_kick = True
                        elif vx_a > 0.95:
                            want_kick = True

            # =====================================================
            # ROLE 4 & 5: ALAS (SET-PIECE RUNNERS / 1-TOUCH LAYOFFS / FAR-POST POACHERS)
            # =====================================================
            else:
                is_top = (slot == ala_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, _, _ = mate_tti[slot]

                if our_kickoff:
                    # Synchronized Futsal Kickoff Setup:
                    # Routines 0/1: receiver stays unpressable in own half (-45, ±135), weak-side Ala poised at half-line!
                    # Routine 2: Top Ala hugs touchline (-18, -215) for wall-bank stride, Bottom Ala holds midfield cover!
                    routine = mem.post_kickoff_routine
                    if routine == 0:
                        tx = -45.0 if is_top else -18.0
                        ty = -135.0 if is_top else 145.0
                    elif routine == 1:
                        tx = -18.0 if is_top else -45.0
                        ty = -145.0 if is_top else 135.0
                    else:
                        tx = -18.0 if is_top else -55.0
                        ty = -215.0 if is_top else 110.0
                    arrive_tau = 3.8
                elif opp_kickoff:
                    tx = -122.0
                    ty = lane_sign * 122.0
                    arrive_tau = 4.2
                elif mem.post_kickoff_ticks > 0 and we_have_control and (not ball_on_my_side) and bx > 20.0:
                    # Only weak-side Ala executes synchronized diagonal burst (never compromise midfield balance!)
                    tx = clamp(bx + 255.0, 120.0, pitch_hw - 95.0)
                    ty = lane_sign * 112.0
                    arrive_tau = 3.8
                elif w_tti <= 14 and w_tti <= best_opp_tti + 1 and bx > 95.0:
                    # Velocity-compensated one-timer alignment toward open goal corner away from opp_gk!
                    open_cy = -aim_corner_y if opp_gk[1] >= 0.0 else aim_corner_y
                    gdx = pitch_hw - w_ix
                    gdy = open_cy - w_iy
                    gdl = max(1e-4, math.hypot(gdx, gdy))
                    _, _, _, w_ivx, w_ivy = mate_tti[slot]
                    snx, sny = velocity_compensated_kick_dir(gdx / gdl, gdy / gdl, w_ivx, w_ivy)
                    tx = w_ix - snx * (pr + br * 0.65)
                    ty = w_iy - sny * (pr + br * 0.65)
                    arrive_tau = 2.4
                elif attack_shot_live and (not lockdown_late):
                    # Dual-zone rebound crash: weak-side attacks far post, ball-side attacks GK spill zone!
                    if not ball_on_my_side:
                        tx = pitch_hw - 98.0
                        ty = lane_sign * 54.0
                    else:
                        tx = pitch_hw - 152.0
                        ty = lane_sign * 22.0
                    arrive_tau = 3.6
                elif we_have_control:
                    if lockdown_late:
                        # Protect 1-0 lead in final 30s: keep one Ala compact as midfield shield!
                        tx = clamp(bx - 110.0, -pitch_hw + 210.0, 120.0) if not ball_on_my_side else clamp(bx + 60.0, -180.0, pitch_hw - 120.0)
                        ty = lane_sign * (95.0 if not ball_on_my_side else 185.0)
                        arrive_tau = 6.0
                    elif not ball_on_my_side:
                        # Weak-side Ala: rapid Ancelotti far-post box overload!
                        if bx > 140.0:
                            tx = clamp(bx + 205.0, 420.0, pitch_hw - 88.0)
                            ty = lane_sign * clamp(100.0 - max(0.0, (bx - 200.0) * 0.22), 48.0, 108.0)
                            arrive_tau = 4.6
                        else:
                            push_x = 325.0 if chase_trail else 295.0
                            tx = clamp(bx + push_x, 20.0, pitch_hw - 90.0)
                            ty = lane_sign * 142.0
                            arrive_tau = 5.4
                    else:
                        if in_attack_corner:
                            tx = pitch_hw - 150.0
                            ty = -lane_sign * 22.0
                            arrive_tau = 4.6
                        elif bx > 430.0 and abs(by) > 135.0 and best_mate_tti <= best_opp_tti:
                            # Ancelotti penalty-spot cutback pocket ONLY when deeply established with clear control!
                            tx = pitch_hw - 155.0
                            ty = clamp(by * 0.25, -45.0, 45.0)
                            arrive_tau = 4.8
                        else:
                            tx = clamp(bx + 95.0, -210.0, pitch_hw - 150.0)
                            ty = lane_sign * 192.0
                            arrive_tau = 6.0
                else:
                    if ball_on_my_side:
                        if trap_active:
                            tx = clamp(bx - 52.0, -pitch_hw + 165.0, 195.0)
                            ty = clamp(by - lane_sign * 40.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                            arrive_tau = 4.3
                        else:
                            drop_x = -145.0 if (protect_lead or lockdown_late) else -115.0
                            tx = clamp(bx + drop_x, -pitch_hw + 180.0, 220.0)
                            ty = clamp(by * 0.72 + lane_sign * 40.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                            arrive_tau = 6.0
                    else:
                        # Check for unmarked far-post runner in our defensive half!
                        fp_threat = None
                        if bx < -80.0:
                            best_fpx = 1e9
                            for ox, oy, _, _ in opps:
                                if ox < -140.0 and oy * lane_sign > 22.0 and ox < best_fpx:
                                    best_fpx = ox
                                    fp_threat = (ox, oy)
                        if fp_threat is not None:
                            tx = clamp(fp_threat[0] - 28.0, -pitch_hw + 130.0, 120.0)
                            ty = clamp(fp_threat[1] * 0.85, -pitch_hh + 55.0, pitch_hh - 55.0)
                            arrive_tau = 4.6
                        elif bx < -180.0 and (not lockdown_late):
                            tx = clamp(bx + (260.0 if chase_trail else 235.0), -250.0, 165.0)
                            ty = lane_sign * 110.0
                            arrive_tau = 6.2
                        else:
                            tuck_y = 78.0 if (protect_lead or lockdown_late) else 92.0
                            tx = clamp(bx - (110.0 if lockdown_late else 75.0), -pitch_hw + 205.0, 235.0)
                            ty = lane_sign * tuck_y
                            arrive_tau = 6.2

                # Opportunistic 1-timer finish, RELATIONAL 1-TOUCH BOX LAYOFF, or instant counter clear!
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.1:
                            want_kick = True
                        elif vx_a > 1.35 and bx < -120.0:
                            want_kick = True
                        elif bx > 180.0 and not lockdown_late:
                            # Relational 1-touch box layoff: check if current kick aligns with open far-post/box teammate!
                            v_mag = math.hypot(vx_a, vy_a)
                            if v_mag > 1.8:
                                vn_x = vx_a / v_mag
                                vn_y = vy_a / v_mag
                                for j in outfield:
                                    if j == slot:
                                        continue
                                    mx, my = mates[j][0], mates[j][1]
                                    if mx > 360.0 and abs(my) < goal_hh + 45.0 and abs(my - by) > 65.0:
                                        tdx = mx - bx
                                        tdy = my - by
                                        td = math.hypot(tdx, tdy)
                                        if 75.0 < td < 380.0:
                                            if (vn_x * tdx + vn_y * tdy) / td > 0.87:
                                                if lane_blocked_score(bx, by, mx, my, opps, 22.0) < 0.45:
                                                    want_kick = True
                                                    break

            # --- Anti-Clumping Teammate Separation ---
            if slot != best_gk and not is_kickoff:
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
    bot = RealSpecialismoBot()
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
