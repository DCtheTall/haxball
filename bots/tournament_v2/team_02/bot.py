#!/usr/bin/env python3
"""
Atletico CortoMuso (team_02) — Pure Heuristic 5v5 HaxBall Bot for `huge` stadium.

Tactical Philosophy (Cholismo 2.0 + Allegri "Corto Muso"):
  1. Championship Defensive Floor (<= 0.05 GA/match):
     - Exact 58-tick wall-bounce Portero (GK) angle-bisector & fast-shot retreat
     - Disciplined Fixo counter-prevention cap, anti-board slot guard & deep runner shadow
     - Compact 1-2-1 mid/low block with triggered touchline pressing traps & half-space tuck
  2. Allegri "Corto Muso" Scoreline & Clock-Aware Game Management:
     - PROTECT_LEAD: ultra-compact low-block lockdown when leading (tightening late)
     - NEUTRAL: balanced Cholismo 2.0 counter-block with explosive vertical transitions
     - CHASE_EQUALIZER: progressive Fixo unlock & high box-crashing when trailing late
  3. Lethal GK-Displacement & Rebound-Generating Finishing:
     - 7-lane goal-mouth scanner modeling flight time, ball speed & GK lateral reach
     - Speed-stacked carry-and-drag to displace GK before cross-box segundo palo cutbacks
     - Velocity-compensated one-timer pre-alignment & one-touch layoffs for both Alas
     - Deliberate 1-bounce wall bank-passes and bank-shots to crack parked low blocks
     - Dual-zone rebound crashing (far post + central spill zone) on live shots
  4. Anti-Deep-Pin Relief & Adaptive Kickoff Set-Pieces:
     - Lane-aware flank relief & sidewall bank clearances when pinned deep
     - Opponent-reading asymmetric kickoff burst into the open half-space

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
    _dirs=MOVE_DIRS,
    _sqrt=math.sqrt,
) -> int:
    """Physics-exact 8-way PD steering controller with zero overshoot."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    if d2 < 1.69 and (pvx * pvx + pvy * pvy) < 0.025:
        return NONE

    dist = _sqrt(d2)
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
    for bits, ax, ay in _dirs:
        nvx = (pvx + ax * 0.1) * 0.96
        nvy = (pvy + ay * 0.1) * 0.96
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
    neg_max_x = -max_x
    neg_max_y = -max_y
    goal_open_y = goal_hh - br * 0.5
    append = traj.append
    for _ in range(ticks):
        x += vx
        y += vy
        vx *= 0.99
        vy *= 0.99

        if y > max_y:
            y = max_y - (y - max_y) * 0.5
            vy = -vy * 0.5 if vy > 0.0 else vy * 0.5
        elif y < neg_max_y:
            y = neg_max_y + (neg_max_y - y) * 0.5
            vy = -vy * 0.5 if vy < 0.0 else vy * 0.5

        if y > goal_open_y or y < -goal_open_y:
            if x > max_x:
                x = max_x - (x - max_x) * 0.5
                vx = -vx * 0.5 if vx > 0.0 else vx * 0.5
            elif x < neg_max_x:
                x = neg_max_x + (neg_max_x - x) * 0.5
                vx = -vx * 0.5 if vx < 0.0 else vx * 0.5

        append((x, y, vx, vy))
    return traj


def compute_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    traj: list[tuple[float, float, float, float]],
    reach_bonus: float = 24.0,
    _df=DRIFT_FACTOR,
    _rr=REACH_RADIUS,
    _hypot=math.hypot,
) -> tuple[int, float, float, float, float]:
    """Earliest tick t where player can reach traj[t] (step-3 with exact 1-tick refinement)."""
    n = len(traj)
    b0x, b0y, b0vx, b0vy = traj[0]
    if (b0x - px) ** 2 + (b0y - py) ** 2 <= reach_bonus * reach_bonus:
        return 0, b0x, b0y, b0vx, b0vy

    for t in range(3, n, 3):
        bx, by, bvx, bvy = traj[t]
        df = _df[t]
        ex = bx - (px + pvx * df)
        ey = by - (py + pvy * df)
        r = _rr[t] + reach_bonus
        if ex * ex + ey * ey <= r * r:
            t1 = t - 2
            b1x, b1y, b1vx, b1vy = traj[t1]
            df1 = _df[t1]
            e1x = b1x - (px + pvx * df1)
            e1y = b1y - (py + pvy * df1)
            r1 = _rr[t1] + reach_bonus
            if e1x * e1x + e1y * e1y <= r1 * r1:
                return t1, b1x, b1y, b1vx, b1vy
            t2 = t - 1
            b2x, b2y, b2vx, b2vy = traj[t2]
            df2 = _df[t2]
            e2x = b2x - (px + pvx * df2)
            e2y = b2y - (py + pvy * df2)
            r2 = _rr[t2] + reach_bonus
            if e2x * e2x + e2y * e2y <= r2 * r2:
                return t2, b2x, b2y, b2vx, b2vy
            return t, bx, by, bvx, bvy

    # Check final 1-2 ticks if n-1 wasn't hit by step-3
    for t in range(((n - 1) // 3) * 3 + 1, n):
        bx, by, bvx, bvy = traj[t]
        df = _df[t]
        ex = bx - (px + pvx * df)
        ey = by - (py + pvy * df)
        r = _rr[t] + reach_bonus
        if ex * ex + ey * ey <= r * r:
            return t, bx, by, bvx, bvy

    last_x, last_y, last_vx, last_vy = traj[-1]
    dist = _hypot(last_x - px, last_y - py)
    est = int(dist / 2.25) + 4
    return (n if n > est else est), last_x, last_y, last_vx, last_vy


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
    protect_lead: bool = False,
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
    # Anti-dasherboard & Allegri Corto Muso depth discipline
    deep_cap = 45.0 if protect_lead else 50.0
    mid_cap = 62.0 if protect_lead else 72.0
    if bx < -260.0:
        depth = clamp(22.0 + (ball_dist - 110.0) * 0.075, 19.0, deep_cap)
    else:
        depth = clamp(30.0 + (ball_dist - 240.0) * 0.055, 25.0, mid_cap)

    if bvx < -1.75:
        depth = max(19.0, depth - 10.0)

    target_x = -pitch_hw + depth
    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    target_y = clamp(target_y + bvy * 4.8, -goal_hh + 15.5, goal_hh - 15.5)
    return target_x, target_y


def best_goal_shot(
    ix: float,
    iy: float,
    ivx: float,
    opps: list[tuple[float, float, float, float]],
    opp_gk: tuple[float, float, float, float],
    pitch_hw: float,
    safe_goal_y: float,
) -> tuple[float, float, float]:
    """Scan 5 goal-mouth targets modeling shot speed and GK reach.
    Returns (best_y, best_block_score, gk_beat_margin)."""
    c_far = safe_goal_y - 3.5
    c_mid = safe_goal_y * 0.52
    cands = (-c_far, -c_mid, 0.0, c_mid, c_far)
    gk_y = opp_gk[1]
    gk_vy = opp_gk[3]
    dist_to_goal = max(35.0, pitch_hw - ix)
    est_speed = clamp(5.0 + max(0.0, ivx * 0.85), 4.8, 7.6)
    t_flight = int(clamp(dist_to_goal / est_speed, 3.0, 58.0))
    pred_gk_y = clamp(gk_y + gk_vy * DRIFT_FACTOR[min(t_flight, 14)], -safe_goal_y, safe_goal_y)
    gk_reach = REACH_RADIUS[min(t_flight, MAX_PRED_TICKS)] * 0.78 + 20.0

    best_y = 0.0
    best_cost = 1e9
    best_blk = 1e9
    best_margin = -999.0

    for cy in cands:
        blk = lane_blocked_score(ix, iy, pitch_hw, cy, opps, 22.5)
        gk_dist = abs(cy - pred_gk_y)
        margin = gk_dist - gk_reach
        # Against-the-grain bonus if GK is moving away from target corner
        against_grain = -0.14 if (gk_vy * (cy - gk_y) < -15.0) else 0.0
        gk_pen = max(0.0, (70.0 - gk_dist) / 70.0) * 1.05
        unsaveable_bonus = -0.55 if margin > 6.0 else 0.0
        corner_bonus = -0.12 * (abs(cy) / max(1.0, safe_goal_y))
        cost = blk + gk_pen + corner_bonus + against_grain + unsaveable_bonus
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
    max_blk: float = 0.46,
) -> tuple[float, float, float] | None:
    """1-bounce indoor wall bank pass off top/bottom wall accounting for e=0.5."""
    max_y = pitch_hh - br
    best = None
    best_blk = max_blk

    for wall_y in (-max_y, max_y):
        d1 = abs(wall_y - by)
        d2 = abs(wall_y - ty)
        if d1 < 22.0 or d2 < 22.0 or (d1 + d2) > 450.0:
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


def find_bank_shot_point(
    bx: float,
    by: float,
    opps: list[tuple[float, float, float, float]],
    opp_gk: tuple[float, float, float, float],
    pitch_hw: float,
    pitch_hh: float,
    safe_goal_y: float,
    br: float,
) -> tuple[float, float] | None:
    """1-bounce indoor sidewall bank shot into the far corner to crack a low block."""
    if bx < 310.0 or bx > pitch_hw - 75.0:
        return None
    max_y = pitch_hh - br
    best_pt = None
    best_score = 0.36
    # Prefer bouncing off the nearer sidewall toward the opposite/open corner
    for wall_y in (-max_y, max_y):
        d1 = abs(wall_y - by)
        if d1 < 24.0 or d1 > 220.0:
            continue
        for target_y in (-safe_goal_y + 10.0, safe_goal_y - 10.0):
            # Must avoid GK's current side for high value
            if abs(target_y - opp_gk[1]) < 42.0:
                continue
            d2 = abs(wall_y - target_y)
            frac = d1 / (d1 + 2.0 * d2)
            wx = bx + (pitch_hw - bx) * frac
            if wx < bx + 35.0 or wx > pitch_hw - 20.0:
                continue
            blk1 = lane_blocked_score(bx, by, wx, wall_y, opps, 20.0)
            if blk1 >= best_score:
                continue
            blk2 = lane_blocked_score(wx, wall_y, pitch_hw, target_y, opps, 20.0)
            tot = blk1 + blk2
            if tot < best_score:
                best_score = tot
                best_pt = (wx, wall_y)
    return best_pt


def parse_score_diff(state: dict, team: int) -> tuple[int, int]:
    """Safely extract (score_diff, total_goals) across all possible IPC state schemas."""
    score_raw = state.get("score")
    own_s = 0
    opp_s = 0
    if isinstance(score_raw, (list, tuple)) and len(score_raw) >= 2:
        own_s = int(score_raw[0] if team == 0 else score_raw[1])
        opp_s = int(score_raw[1] if team == 0 else score_raw[0])
    elif isinstance(score_raw, dict):
        own_s = int(score_raw.get("red" if team == 0 else "blue", 0))
        opp_s = int(score_raw.get("blue" if team == 0 else "red", 0))
    elif "redScore" in state or "blueScore" in state:
        rs = int(state.get("redScore", 0))
        bs = int(state.get("blueScore", 0))
        own_s, opp_s = (rs, bs) if team == 0 else (bs, rs)
    elif "scoreRed" in state or "scoreBlue" in state:
        rs = int(state.get("scoreRed", 0))
        bs = int(state.get("scoreBlue", 0))
        own_s, opp_s = (rs, bs) if team == 0 else (bs, rs)
    return own_s - opp_s, own_s + opp_s


class MatchMemory:
    __slots__ = (
        "gk_slot",
        "primary_slot",
        "last_tick",
        "kickoff_side",
        "last_kickoff_tick",
        "rebound_until_tick",
        "transition_until_tick",
        "prev_ctrl",
    )

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.last_tick: int = -1
        self.kickoff_side: float = -1.0
        self.last_kickoff_tick: int = -100
        self.rebound_until_tick: int = -1
        self.transition_until_tick: int = -1
        self.prev_ctrl: bool = False


class AtleticoCortoMusoBot:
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
        return {"type": "ready", "teamName": "Atletico CortoMuso"}

    def on_reset_matches(self, msg: dict) -> None:
        for mid in msg.get("matchIds", []):
            self.memories.pop(int(mid), None)

    def _get_mem(self, match_id: int, tick: int) -> MatchMemory:
        mem = self.memories.get(match_id)
        if mem is None or tick < mem.last_tick:
            mem = MatchMemory()
            mem.kickoff_side = -1.0 if (match_id % 2 == 0) else 1.0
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

        # =========================================================
        # ALLEGRI "CORTO MUSO" SCORELINE & CLOCK GAME MANAGEMENT
        # =========================================================
        score_diff, total_goals = parse_score_diff(state, team)
        late_game = tick >= 6600      # Final 70 seconds of 180s half
        very_late = tick >= 9300      # Final 25 seconds of 180s half

        protect_lead = (score_diff >= 1)
        lockdown_mode = (score_diff >= 2) or (score_diff >= 1 and late_game)
        chase_mode = (score_diff <= -1) and (tick >= 7200)
        desperation_chase = (score_diff <= -1) and very_late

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

        # Rebound-crashing trigger + 35-tick post-shot rebound hunt window!
        live_vx_thresh = 1.50 if chase_mode else 1.65
        attack_shot_live = (bvx > live_vx_thresh) and (bx > 150.0) and (abs(by) < goal_hh + 140.0)
        if attack_shot_live and bx > 340.0:
            mem.rebound_until_tick = tick + 35
        rebound_hunt = (tick <= mem.rebound_until_tick) and (bx > 420.0) and (abs(by) < goal_hh + 135.0)

        # Simeone 30-tick vertical counter-attack transition window on possession win!
        if we_have_control and (not mem.prev_ctrl) and bx < 160.0:
            mem.transition_until_tick = tick + 30
        in_transition = we_have_control and (tick <= mem.transition_until_tick) and (not lockdown_mode)
        mem.prev_ctrl = we_have_control

        # =========================================================
        # DYNAMIC CHOLISMO 2.0 1-2-1 DIAMOND ROLE ASSIGNMENT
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

        best_prim = outfield[0] if outfield else 0
        best_prim_score = 1e18
        attacking_pass_flight = we_have_control and (bvx > 1.35) and (bx > 120.0)
        for i in outfield:
            tti = mate_tti[i][0]
            mx = mates[i][0]
            # Do NOT penalize forward receivers ahead of an attacking pass as "wrong-side"!
            wrong_side_pen = 0.0 if attacking_pass_flight else (3.8 if mx > bx + 20.0 else 0.0)
            sc = float(tti) + wrong_side_pen
            if i == mem.primary_slot:
                sc -= 1.8 if attacking_pass_flight else 2.6
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        fixo_slot = -1
        if others:
            fixo_anchor_x = clamp(bx - 215.0, -pitch_hw + 145.0, 115.0)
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
        if is_kickoff:
            # Lock kickoff flank ONCE per kickoff (no mid-run oscillation!)
            if tick > mem.last_kickoff_tick + 15:
                top_block = sum(1 for ox, oy, _, _ in opps if 0.0 < ox < 340.0 and oy < -20.0)
                bot_block = sum(1 for ox, oy, _, _ in opps if 0.0 < ox < 340.0 and oy > 20.0)
                if top_block < bot_block:
                    mem.kickoff_side = -1.0
                elif bot_block < top_block:
                    mem.kickoff_side = 1.0
                else:
                    mem.kickoff_side = -1.0 if ((match_id + total_goals) % 2 == 0) else 1.0
            mem.last_kickoff_tick = tick

        in_attack_corner = (bx > pitch_hw - 180.0) and (abs(by) > goal_hh + 8.0)
        opp_ball_dist = min((math.hypot(ox - bx, oy - by) for ox, oy, _, _ in opps), default=999.0)

        # Count our teammates already positioned in the attacking box for rebound-generation shots
        box_poachers = 0
        for i in outfield:
            if i != best_prim and mates[i][0] > 465.0 and abs(mates[i][1]) < 155.0:
                box_poachers += 1

        # Simeone touchline pressing trap (tighter trigger when protecting a lead)
        trap_max_x = 60.0 if lockdown_mode else 120.0
        trap_active = (
            (not we_have_control)
            and (bx < trap_max_x)
            and (bx > -pitch_hw + 155.0)
            and (abs(by) > 155.0)
            and (opp_ball_dist < 55.0)
        )

        # =========================================================
        # FAST PASS, SWITCH & WALL-BANK TARGET FINDER
        # =========================================================
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        best_pass_val = 0.0
        cross_box_tapin = False
        is_bank_pass = False

        if bx > -pitch_hw * 0.90:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _ = mates[i]
                min_dx = -180.0 if in_attack_corner else (-30.0 if bx > 330.0 else 42.0)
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
                        blk = bank[2] + 0.14
                        used_bank = True
                    else:
                        continue

                # Fast 2-corner goal openness check for receiver
                gb1 = lane_blocked_score(lead_x, lead_y, pitch_hw, -aim_corner_y, opps, 23.0)
                gb2 = lane_blocked_score(lead_x, lead_y, pitch_hw, aim_corner_y, opps, 23.0)
                min_gblk = gb1 if gb1 < gb2 else gb2

                recv_space = min((math.hypot(ox - lead_x, oy - lead_y) for ox, oy, _, _ in opps), default=300.0)
                space_bonus = min(recv_space, 145.0) * 0.009

                val = (lead_x - bx) * 0.012 - blk * 2.35 - min_gblk * 0.95 + space_bonus
                is_tapin = False
                if in_attack_corner and lead_x > pitch_hw - 285.0 and abs(lead_y) < goal_hh + 38.0:
                    val += 4.4
                    is_tapin = True
                elif (
                    lead_x > 330.0
                    and abs(lead_y) < goal_hh + 42.0
                    and abs(lead_y - opp_gk[1]) > 52.0
                ):
                    # Huge GK-displacement reward when squaring across the keeper's sightline!
                    gk_disp_bonus = 1.6 if opp_gk[0] < pitch_hw - 105.0 else 0.0
                    if abs(by - lead_y) > 95.0 and (by * lead_y <= 0.0):
                        gk_disp_bonus += 0.85
                    val += 3.6 + gk_disp_bonus
                    is_tapin = True
                elif lead_x > 300.0 and abs(lead_y) < goal_hh + 55.0:
                    val += 1.6

                # Fast vertical breakaway outlet (supercharged during Simeone 30-tick transition window!)
                if bx < 120.0 and lead_x > bx + 150.0 and recv_space > 80.0:
                    val += 2.15 if in_transition else 1.35
                # Weak-side diagonal switch to break counter-presses
                if bx < 240.0 and (lead_y * by < -1800.0) and recv_space > 85.0 and lead_x > bx + 55.0:
                    val += 1.15
                # Deep-pin escape bonus: reward safe wide outlet when pinned in own defensive third!
                if bx < -300.0 and lead_x > bx + 110.0 and abs(lead_y) > 120.0 and recv_space > 75.0:
                    val += 1.4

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
            # ROLE 1: PORTERO (ANGLE-BISECTOR SWEEPER-KEEPER)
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
                    arrive_tau = 2.0
                elif in_box and gk_is_fastest and bx < -pitch_hw + 185.0:
                    tx = gk_ix - 12.0
                    ty = gk_iy
                    arrive_tau = 3.2
                else:
                    tx, ty = gk_angle_bisector_pos(
                        bx, by, bvx, bvy, pitch_hw, goal_hh, protect_lead=lockdown_mode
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
            # ROLE 2: PRIMARY (BALL-WINNER / GK-DISPLACEMENT FINISHER)
            # =====================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = opp_ball_dist
                contested_race = (best_opp_tti <= p_tti + 5)
                tight_pressure = (opp_close < 62.0) or (best_opp_tti <= p_tti + 2)

                in_def_danger = (bx < -pitch_hw * 0.42) and (best_opp_tti <= p_tti + 10)
                opp_gk_off_line = (opp_gk[0] < pitch_hw - 120.0)
                in_shoot_zone = (
                    ((bx > 175.0) or (opp_gk_off_line and bx > -20.0))
                    and (abs(by) < goal_hh + 160.0)
                    and (not in_attack_corner)
                )

                shot_y, shot_blk, gk_margin = best_goal_shot(ix, iy, ivx, opps, opp_gk, pitch_hw, safe_goal_y)

                want_pass = False
                want_bank_shot = False

                if is_kickoff:
                    aim_x = pitch_hw * 0.68
                    aim_y = mem.kickoff_side * 100.0
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 100.0:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    else:
                        aim_x = bx + 420.0
                        aim_y = clamp(
                            by * 1.15 if abs(by) > 35.0 else (180.0 if by >= 0.0 else -180.0),
                            -pitch_hh + 50.0,
                            pitch_hh - 50.0,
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
                    # 1. Cross-box far-post tap-in takes top priority when GK is displaced!
                    tapin_min_y = 48.0 if abs(opp_gk[1]) > 28.0 else 54.0
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and abs(by) > tapin_min_y
                        and not (bx > 520.0 and shot_blk < 0.28)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    # 2. If direct shot is blocked by low block, look for pass or deliberate 1-bounce bank shot!
                    elif shot_blk > 0.55:
                        if pass_target_slot != -1 and best_pass_val > 1.2:
                            aim_x, aim_y = pass_target_pt
                            want_pass = True
                        else:
                            bshot = find_bank_shot_point(bx, by, opps, opp_gk, pitch_hw, pitch_hh, safe_goal_y, br)
                            if bshot is not None:
                                aim_x, aim_y = bshot
                                want_bank_shot = True
                elif pass_target_slot != -1 and bx > -320.0 and (
                    opp_close < 130.0
                    or best_pass_val > (1.50 if lockdown_mode else 1.62)
                    or is_bank_pass
                ):
                    aim_x, aim_y = pass_target_pt
                    want_pass = True
                else:
                    aim_x, aim_y = pitch_hw, shot_y * 0.60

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

                strike_dist = pr + br * 0.70
                app_x = ix - strike_nx * strike_dist
                app_y = iy - strike_ny * strike_dist

                behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
                perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

                if behind_ball > -4.0:
                    if perp_err < 14.0 and dist_ball < 85.0:
                        tx, ty = ix + strike_nx * 4.0, iy + strike_ny * 4.0
                        arrive_tau = 2.0 if contested_race else 2.8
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
                    arrive_tau = 3.5

                tx = clamp(tx, -pitch_hw - 35.0, pitch_hw + 35.0)
                ty = clamp(ty, -pitch_hh - 25.0, pitch_hh + 25.0)

                # --- Physics-Exact Rocket, Rebound-Gen & Pressure-Adaptive Kick Decision ---
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    v_mag = math.hypot(vx_a, vy_a)

                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        # 1. Direct corner rocket / rebound-generator / sweeper-keeper punishment
                        hits_goal, y_goal, t_goal = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 70)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.35:
                            pred_gk_y = clamp(
                                opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[min(t_goal, 12)],
                                -safe_goal_y,
                                safe_goal_y,
                            )
                            sweeper_exposed = (
                                opp_gk_off_line
                                and lane_blocked_score(bx, by, pitch_hw, y_goal, [opp_gk], 24.0) < 0.26
                            )
                            momentum_rocket = (v_mag >= 6.25) and (bx > 290.0) and (abs(y_goal - pred_gk_y) > 32.0)
                            rebound_gen = (bx > 340.0) and (box_poachers >= 1) and (abs(y_goal - pred_gk_y) > 26.0)
                            gk_chest = (bx < 425.0) and (abs(y_goal - pred_gk_y) < 40.0) and (opp_close > 65.0)
                            if sweeper_exposed or momentum_rocket or rebound_gen or (not gk_chest):
                                want_kick = True

                        # 2. Defensive emergency clear
                        if not want_kick and in_def_danger and vx_a > 1.1:
                            want_kick = True

                        # 3. Scrum / pin pop-out
                        if not want_kick and opp_close < 42.0 and bspeed < 0.7 and vx_a > 0.65:
                            want_kick = True

                        # 4. Crisp pass / bank pass / bank shot / cutback / pressure-adaptive drive
                        if not want_kick and v_mag > 1.0:
                            cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                            pass_cos = 0.81 if tight_pressure else (0.90 if is_bank_pass else 0.87)
                            if in_attack_corner and cos_align > 0.79:
                                want_kick = True
                            elif want_bank_shot and cos_align > 0.90:
                                want_kick = True
                            elif want_pass and cos_align > pass_cos:
                                want_kick = True
                            elif bx > 240.0 and cos_align > 0.91 and opp_close < 95.0:
                                want_kick = True
                            elif opp_close < 75.0 and cos_align > 0.80 and vx_a > 0.80:
                                want_kick = True
                            elif is_kickoff and cos_align > 0.82:
                                want_kick = True

            # =====================================================
            # ROLE 3: FIXO (CHOLISMO CENTRAL ANCHOR — ALLEGRI ADAPTIVE)
            # =====================================================
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                # Allegri Corto Muso Fixo offensive cap (NEVER abandon rest-defense in aggregate!)
                if lockdown_mode:
                    fixo_max_x = 65.0
                elif protect_lead:
                    fixo_max_x = 95.0
                else:
                    fixo_max_x = 145.0

                if is_kickoff:
                    tx, ty = -225.0, 0.0
                    arrive_tau = 7.0
                elif f_tti <= 10 and f_tti <= best_opp_tti + 1 and bx < 165.0:
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 3.2
                elif we_have_control:
                    tx = clamp(bx - 225.0, -pitch_hw + 150.0, fixo_max_x)
                    ty = clamp(by * 0.42, -140.0, 140.0)
                    # Anti-counter lurker guard: never let an opposing cherry-picker sit behind our Fixo!
                    if bx > 100.0 and danger_opp[0] < 160.0 and danger_opp[0] < bx - 90.0:
                        tx = min(tx, max(-pitch_hw + 150.0, danger_opp[0] - 32.0))
                        ty = ty * 0.55 + clamp(danger_opp[1], -140.0, 140.0) * 0.45
                    arrive_tau = 6.6
                else:
                    if bx < -280.0 and abs(by) > 175.0:
                        # Anti-dasherboard slot guard
                        tx = clamp(bx - 95.0, -pitch_hw + 115.0, -240.0)
                        ty = clamp(by * 0.42, -95.0, 95.0)
                    elif bx < -340.0:
                        # Deep low-block central shooting corridor shield
                        tx = clamp(bx - 125.0, -pitch_hw + 115.0, -200.0)
                        ty = clamp(by * 0.54, -115.0, 115.0)
                    else:
                        def_cap = 20.0 if lockdown_mode else (45.0 if protect_lead else 65.0)
                        tx = clamp(bx * 0.62 + (-pitch_hw) * 0.38, -pitch_hw + 135.0, def_cap)
                        ty = clamp(by * 0.52, -145.0, 145.0)
                    if danger_opp[0] < bx - 30.0 and danger_opp[0] < -55.0 and abs(danger_opp[1]) < 175.0:
                        tx = min(tx, danger_opp[0] - 28.0)
                        ty = ty * 0.45 + danger_opp[1] * 0.55
                    arrive_tau = 5.3

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2:
                            want_kick = True
                        elif vx_a > 0.92:
                            want_kick = True

            # =====================================================
            # ROLE 4 & 5: ALAS (PRESSING TRAP WINGERS & SEGUNDO PALO POACHERS)
            # =====================================================
            else:
                is_top = (slot == ala_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                if is_kickoff:
                    # Asymmetric kickoff: target-flank Ala bursts into open half-space; opposite holds mid-block
                    is_burst_ala = (lane_sign == mem.kickoff_side)
                    tx = 58.0 if is_burst_ala else -58.0
                    ty = lane_sign * 145.0
                    arrive_tau = 5.2
                elif w_tti <= 11 and w_tti <= best_opp_tti + 1 and bx > 80.0:
                    if w_ix > 220.0:
                        # Velocity-compensated one-timer pre-alignment aimed at the open corner away from opp_gk!
                        open_corner_y = aim_corner_y if opp_gk[1] < 0.0 else -aim_corner_y
                        agx = pitch_hw - w_ix
                        agy = open_corner_y - w_iy
                        agl = max(1e-4, math.hypot(agx, agy))
                        snx, sny = velocity_compensated_kick_dir(agx / agl, agy / agl, w_ivx, w_ivy)
                        tx = w_ix - snx * (pr + br * 0.55)
                        ty = w_iy - sny * (pr + br * 0.55)
                    else:
                        tx = w_ix - 13.0
                        ty = w_iy - clamp(w_iy * 0.10, -8.0, 8.0)
                    arrive_tau = 2.6
                elif attack_shot_live or rebound_hunt:
                    # Dual-zone rebound crash: weak-side crashes far post, ball-side crashes central spill zone!
                    if not ball_on_my_side:
                        tx = pitch_hw - 94.0
                        ty = lane_sign * 56.0
                    else:
                        tx = pitch_hw - 140.0
                        ty = lane_sign * 26.0
                    arrive_tau = 3.2
                elif we_have_control:
                    if not ball_on_my_side:
                        # Weak-side Ala: lock onto FAR POST sweet spot for unsaveable tap-in!
                        if bx > 130.0:
                            tx = clamp(bx + 205.0, 420.0, pitch_hw - 86.0)
                            ty = lane_sign * clamp(100.0 - max(0.0, (bx - 200.0) * 0.22), 46.0, 110.0)
                        else:
                            # Vertical transition channel run behind high wing-backs
                            trans_push = 250.0 if lockdown_mode else (320.0 if (chase_mode or in_transition) else 295.0)
                            tx = clamp(bx + trans_push, 20.0, pitch_hw - 90.0)
                            ty = lane_sign * 140.0
                    else:
                        if in_attack_corner:
                            # Penalty-spot cutback pocket
                            tx = pitch_hw - 148.0
                            ty = -lane_sign * 24.0
                        else:
                            tx = clamp(bx + 95.0, -210.0, pitch_hw - 148.0)
                            ty = lane_sign * 192.0
                    arrive_tau = 4.6 if in_transition else 6.0
                else:
                    if ball_on_my_side:
                        if trap_active:
                            tx = clamp(bx - 52.0, -pitch_hw + 165.0, 195.0)
                            ty = clamp(by - lane_sign * 40.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                            arrive_tau = 4.4
                        else:
                            deep_bias = -145.0 if lockdown_mode else -115.0
                            tx = clamp(bx + deep_bias, -pitch_hw + 185.0, 180.0 if lockdown_mode else 220.0)
                            ty = clamp(by * 0.72 + lane_sign * 40.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                            arrive_tau = 6.0
                    else:
                        # Check for an unmarked far-post threat in our defensive third!
                        fp_threat = None
                        if bx < -220.0:
                            for ox, oy, _, _ in opps:
                                if ox < -340.0 and (oy * lane_sign > 12.0) and abs(oy) < goal_hh + 75.0:
                                    if fp_threat is None or ox < fp_threat[0]:
                                        fp_threat = (ox, oy)
                        if fp_threat is not None:
                            tx = clamp(fp_threat[0] - 24.0, -pitch_hw + 125.0, -220.0)
                            ty = clamp(fp_threat[1] * 0.85, -goal_hh - 25.0, goal_hh + 25.0)
                            arrive_tau = 4.4
                        elif bx < -180.0:
                            outlet_push = 185.0 if lockdown_mode else (265.0 if chase_mode else 235.0)
                            tx = clamp(bx + outlet_push, -250.0, 145.0 if lockdown_mode else 175.0)
                            ty = lane_sign * (98.0 if lockdown_mode else 112.0)
                            arrive_tau = 6.4
                        else:
                            # Tuck narrow into opposite half-space to deny central #10s!
                            tuck_y = 84.0 if lockdown_mode else 92.0
                            tx = clamp(bx - (105.0 if lockdown_mode else 75.0), -pitch_hw + 210.0, 210.0 if lockdown_mode else 235.0)
                            ty = lane_sign * tuck_y
                            arrive_tau = 6.4

                # Opportunistic one-timer finish, 1-touch cross-box layoff, or instant counter clear
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.1:
                            want_kick = True
                        elif vx_a > 1.35 and bx < -120.0:
                            want_kick = True
                        elif bx > 310.0 and abs(by) > 55.0:
                            # 1-touch cross-box layoff if kicking toward an open opposite-post teammate!
                            v_mag = math.hypot(vx_a, vy_a)
                            if v_mag > 1.5:
                                for j in outfield:
                                    if j == slot:
                                        continue
                                    mx, my = mates[j][0], mates[j][1]
                                    if mx > 380.0 and (my * by < -800.0) and abs(my) < goal_hh + 35.0:
                                        ldx, ldy = mx - bx, my - by
                                        ld = max(1e-4, math.hypot(ldx, ldy))
                                        if (vx_a * ldx + vy_a * ldy) / (v_mag * ld) > 0.86:
                                            want_kick = True
                                            break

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
    bot = AtleticoCortoMusoBot()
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
