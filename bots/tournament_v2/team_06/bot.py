#!/usr/bin/env python3
"""
KaiserSweepFC (team_06, tournament_v2) — Pure Heuristic 5v5 HaxBall Bot (`huge` stadium).

Tactical Identity: Modern Sweeper-Keeper & Conditional Gegenpress Trap
  - Sightline-Safe Neuer/Nagelsmann Sweeper-Keeper: angle-bisector goal-line seal,
    58-tick wall-bounce trajectory predictor, strict anti-long-shot midfield depth cap,
    and lane-aware +1 spare-man distribution when sweeping loose balls.
  - Conditional Gegenpress & Touchline Pressing Trap: 32-tick post-turnover counter-press
    ONLY when Restverteidigung (Fixo) is intact goal-side; otherwise instant compact 1-2-1.
    Sideline 2v1 traps + weak-side flotar cover shadow against back-door cuts & switches.
  - Anti-Passivity Low-Block Breaker: 5-point goal-mouth scanner with rebound-generating
    shot volume when poachers occupy the box, lateral GK-displacement far-post tap-ins,
    exact 0.5-restitution 1-bounce wall-bank passes, anti-sweeper-keeper long shots,
    alternating kickoff set-pieces, and scoreline/clock-aware game management.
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

# Precomputed player kinematics tables for t = 0..64 ticks
MAX_PRED_TICKS = 64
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


_sqrt = math.sqrt
_hypot = math.hypot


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
    _sqrt=_sqrt,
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
    """Simulate ball forward with exact damping, sideline bounces, and endline wall bounces."""
    traj: list[tuple[float, float, float, float]] = [(bx, by, bvx, bvy)]
    x, y, vx, vy = bx, by, bvx, bvy
    max_x = pitch_hw - br
    max_y = pitch_hh - br
    goal_open_y = goal_hh - br * 0.48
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
    _df=DRIFT_FACTOR,
    _rr=REACH_RADIUS,
    _hypot=_hypot,
) -> tuple[int, float, float, float, float]:
    """Earliest tick t in [0..TRAJ_TICKS] where player can reach traj[t]."""
    n = len(traj)
    b0x, b0y, b0vx, b0vy = traj[0]
    if (b0x - px) ** 2 + (b0y - py) ** 2 <= reach_bonus * reach_bonus:
        return 0, b0x, b0y, b0vx, b0vy

    for t in range(2, n, 2):
        bx, by, bvx, bvy = traj[t]
        df = _df[t]
        ex = bx - (px + pvx * df)
        ey = by - (py + pvy * df)
        r = _rr[t] + reach_bonus
        if ex * ex + ey * ey <= r * r:
            tm = t - 1
            bmx, bmy, bmvx, bmvy = traj[tm]
            dfm = _df[tm]
            emx = bmx - (px + pvx * dfm)
            emy = bmy - (py + pvy * dfm)
            rm = _rr[tm] + reach_bonus
            if emx * emx + emy * emy <= rm * rm:
                return tm, bmx, bmy, bmvx, bmvy
            return t, bx, by, bvx, bvy

    last_x, last_y, last_vx, last_vy = traj[-1]
    dist = _hypot(last_x - px, last_y - py)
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
    """Simulate damped ball (including sideline bounces) to check if it crosses target_x."""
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
    if bx < -pitch_hw + 250.0 and vx_after < -0.95 and abs(by) < goal_hh + 85.0:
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
    """Fast inlined blockage score (0.0 = wide open, >=1.0 = blocked)."""
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 1e-6:
        return 0.0
    inv_ab = 1.0 / ab_len_sq
    block = 0.0
    for ox, oy, ovx, ovy in opps:
        pox = ox + ovx * 4.2
        poy = oy + ovy * 4.2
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


def sightline_sweeper_gk_pos(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    pitch_hw: float,
    goal_hh: float,
    we_have_control: bool,
    best_opp_tti: int,
    protect_lead: bool,
    chase_deficit: bool,
) -> tuple[float, float]:
    """
    Modern Neuer/Nagelsmann Sightline-Safe Sweeper-Keeper positioning:
    - Strict anti-long-shot depth cap (<= 74 in midfield, <= 92 in attack) so opposing
      bots with anti-sweeper triggers (> 110-125 off line) NEVER get free long shots.
    - High sweeper line ONLY under strict 'seatbelt' conditions (deep sustained control,
      no immediate opponent TTI threat, ball not moving back, not protecting a lead).
    - Exact goalpost angle-bisector arc with anti-dasherboard depth discipline.
    """
    max_back_travel = 590.0 + max(0.0, -bvx) * 70.0
    safe_high_x = bx - max_back_travel

    if (
        (not protect_lead)
        and bx > 410.0
        and we_have_control
        and best_opp_tti > 18
        and bvx > -0.2
    ):
        high_cap = -465.0 if chase_deficit else -535.0
        target_x = clamp(safe_high_x, -pitch_hw + 82.0, high_cap)
        target_y = clamp(by * 0.22, -goal_hh * 0.70, goal_hh * 0.70)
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
        depth = clamp(20.0 + (ball_dist - 110.0) * 0.070, 18.0, 46.0)
    elif bx < 160.0:
        max_mid = 60.0 if protect_lead else 68.0
        depth = clamp(28.0 + (bx + 260.0) * 0.095, 25.0, max_mid)
    else:
        max_att = 66.0 if protect_lead else (100.0 if chase_deficit else 88.0)
        depth = clamp(46.0 + (bx - 160.0) * 0.08, 40.0, max_att)
        if (not we_have_control) or best_opp_tti <= 11:
            depth = min(depth, 68.0)

    if bvx < -1.55:
        depth = max(18.0, depth - 11.0)

    target_x = -pitch_hw + depth
    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    target_y = clamp(target_y + bvy * 4.6, -goal_hh + 16.0, goal_hh - 16.0)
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
    c_far = safe_goal_y - 4.0  # ~81.5
    c_mid = safe_goal_y * 0.48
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
        gk_pen = max(0.0, (70.0 - gk_dist) / 70.0) * 1.02
        corner_bonus = -0.14 * (abs(cy) / max(1.0, safe_goal_y))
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
    """Exact 1-bounce indoor wall bank pass off top/bottom wall (restitution = 0.5)."""
    max_y = pitch_hh - br
    best = None
    best_blk = 0.44

    for wall_y in (-max_y, max_y):
        d1 = abs(wall_y - by)
        d2 = abs(wall_y - ty)
        if d1 < 25.0 or d2 < 25.0 or (d1 + d2) > 430.0:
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
    ix: float,
    iy: float,
    opps: list[tuple[float, float, float, float]],
    pitch_hw: float,
    pitch_hh: float,
    aim_corner_y: float,
    br: float,
) -> tuple[float, float] | None:
    """Deliberate 1-bounce indoor wall bank-shot around a parked central low block."""
    max_y = pitch_hh - br
    best = None
    best_blk = 0.45
    for wall_y, gy in ((-max_y, -aim_corner_y * 0.65), (max_y, aim_corner_y * 0.65)):
        d1 = abs(wall_y - iy)
        d2 = abs(wall_y - gy)
        if d1 < 22.0 or (d1 + d2) > 380.0:
            continue
        frac = d1 / (d1 + 2.0 * d2)
        wx = ix + (pitch_hw - ix) * frac
        if wx >= pitch_hw - 20.0:
            continue
        blk1 = lane_blocked_score(ix, iy, wx, wall_y, opps, 21.0)
        if blk1 >= best_blk:
            continue
        blk2 = lane_blocked_score(wx, wall_y, pitch_hw, gy, opps, 21.0)
        tot = blk1 + blk2
        if tot < best_blk:
            best_blk = tot
            best = (wx, wall_y)
    return best


class MatchMemory:
    __slots__ = (
        "gk_slot",
        "primary_slot",
        "fixo_slot",
        "last_tick",
        "had_control_tick",
        "kickoff_sign",
        "was_kickoff",
        "last_own_score",
        "last_opp_score",
        "our_kickoff",
    )

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.fixo_slot: int = 2
        self.last_tick: int = -1
        self.had_control_tick: int = -999
        self.kickoff_sign: float = -1.0
        self.was_kickoff: bool = False
        self.last_own_score: int = 0
        self.last_opp_score: int = 0
        self.our_kickoff: bool = True


class KaiserSweepBot:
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
        return {"type": "ready", "teamName": "KaiserSweepFC"}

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

        # Scoreline & clock-aware game management + kickoff ownership tracking
        score_raw = state.get("score")
        own_s = 0
        opp_s = 0
        score_diff = 0
        if isinstance(score_raw, (list, tuple)) and len(score_raw) >= 2:
            own_s = int(score_raw[0] if team == 0 else score_raw[1])
            opp_s = int(score_raw[1] if team == 0 else score_raw[0])
            score_diff = own_s - opp_s
        elif isinstance(score_raw, dict):
            own_s = int(score_raw.get("red" if team == 0 else "blue", 0))
            opp_s = int(score_raw.get("blue" if team == 0 else "red", 0))
            score_diff = own_s - opp_s

        if tick <= 2:
            mem.our_kickoff = (team == 0)
            mem.last_own_score = own_s
            mem.last_opp_score = opp_s
        else:
            if opp_s > mem.last_opp_score:
                mem.our_kickoff = True
            elif own_s > mem.last_own_score:
                mem.our_kickoff = False
            mem.last_own_score = own_s
            mem.last_opp_score = opp_s

        protect_lead = (score_diff >= 1) and (tick > 5400)
        chase_deficit = (score_diff <= -1) and (tick > 6000)
        desperate_chase = (score_diff <= -1) and (tick > 8700)

        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy
        bspeed = math.hypot(bvx, bvy)

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.5  # 85.5
        aim_corner_y = safe_goal_y - 4.0  # 81.5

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

        mate_tti = [compute_tti(m[0], m[1], m[2], m[3], traj, m[4] + br + 2.2) for m in mates]
        opp_tti = [compute_tti(o[0], o[1], o[2], o[3], traj, 15.0 + br + 2.2) for o in opps]
        best_opp_tti = min((t[0] for t in opp_tti), default=99)
        best_mate_tti = min((t[0] for t in mate_tti), default=99)
        we_have_control = best_mate_tti <= best_opp_tti + 2

        if we_have_control:
            mem.had_control_tick = tick

        opp_gk = min(opps, key=lambda o: (o[0] - pitch_hw) ** 2 + o[1] ** 2)
        danger_opp = min(opps, key=lambda o: o[0] + abs(o[1]) * 0.25)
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

        # Detect live attacking shot in flight (triggers double box-crash!)
        crash_bvx = 1.35 if chase_deficit else 1.50
        attack_shot_live = (bvx > crash_bvx) and (bx > 135.0) and (abs(by) < goal_hh + 145.0)

        # =========================================================
        # DYNAMIC 1-2-1 DIAMOND + SWEEPER-KEEPER ROLE ASSIGNMENT
        # =========================================================
        best_gk = 0
        best_gk_score = 1e18
        for i in range(team_size):
            mx, my = mates[i][0], mates[i][1]
            sc = math.hypot(mx - (-pitch_hw + 36.0), my * 1.15)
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
                sc -= 2.8
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        fixo_slot = -1
        if others:
            fixo_ax = clamp(bx - 210.0, -pitch_hw + 145.0, 140.0)
            fixo_ay = clamp(by * 0.42, -130.0, 130.0)
            best_f_sc = 1e18
            for i in others:
                sc = math.hypot(mates[i][0] - fixo_ax, mates[i][1] - fixo_ay)
                if i == mem.fixo_slot:
                    sc -= 42.0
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

        is_kickoff = (abs(bx) < 1.5 and abs(by) < 1.5 and bspeed < 0.08)
        if is_kickoff and not mem.was_kickoff:
            mem.kickoff_sign = -mem.kickoff_sign
        mem.was_kickoff = is_kickoff

        in_attack_corner = (bx > pitch_hw - 185.0) and (abs(by) > goal_hh + 8.0)

        # Conditional Gegenpress & Touchline Pressing Trap Triggers
        rest_def_intact = False
        if fixo_slot != -1:
            fx = mates[fixo_slot][0]
            rest_def_intact = (fx < bx - 45.0) and (danger_opp[0] > fx - 35.0)

        in_gegenpress = (
            (not we_have_control)
            and (not protect_lead)
            and (tick - mem.had_control_tick <= 28)
            and (bx > 40.0)
            and rest_def_intact
            and (best_mate_tti <= best_opp_tti + 11)
        )

        trap_active = (
            (not we_have_control)
            and (bx > -pitch_hw + 150.0)
            and ((bx < 165.0) or (bx < 245.0 and rest_def_intact and (not protect_lead)))
            and (abs(by) > 152.0)
            and (opp_close_ball < 60.0)
        )

        # Count poachers in box (for rebound-generating shot volume!)
        poachers_in_box = 0
        for i in outfield:
            if i == best_prim:
                continue
            if mates[i][0] > 465.0 and abs(mates[i][1]) < goal_hh + 55.0:
                poachers_in_box += 1

        # =========================================================
        # TRIANGLE PASS, BANK-PASS & FAR-POST TAP-IN FINDER
        # =========================================================
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        best_pass_val = 0.0
        cross_box_tapin = False
        is_bank_pass = False

        if bx > -pitch_hw * 0.68:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _ = mates[i]
                min_dx = -195.0 if in_attack_corner else (-25.0 if bx > 340.0 else 45.0)
                if mx < bx + min_dx:
                    continue
                raw_dist = math.hypot(mx - bx, my - by)
                if raw_dist < 85.0 or raw_dist > 630.0:
                    continue

                t_lead = clamp(raw_dist / 4.6, 3.5, 15.5)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 32.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 32.0, pitch_hh - 32.0)

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps, 23.0)
                used_bank = False
                aim_pt = (lead_x, lead_y)

                if blk >= 0.56:
                    if raw_dist < 470.0 and lead_x > bx + 70.0:
                        bank = find_bank_pass_point(bx, by, lead_x, lead_y, opps, pitch_hh, br)
                        if bank is not None:
                            aim_pt = (bank[0], bank[1])
                            blk = bank[2] + 0.16
                            used_bank = True
                        else:
                            continue
                    else:
                        continue

                gb1 = lane_blocked_score(lead_x, lead_y, pitch_hw, -aim_corner_y, opps, 22.0)
                gb2 = lane_blocked_score(lead_x, lead_y, pitch_hw, aim_corner_y, opps, 22.0)
                min_gblk = gb1 if gb1 < gb2 else gb2

                recv_space = min((math.hypot(ox - lead_x, oy - lead_y) for ox, oy, _, _ in opps), default=300.0)
                space_bonus = clamp((recv_space - 48.0) * 0.012, -0.6, 1.4)

                val = (lead_x - bx) * 0.012 - blk * 2.4 - min_gblk * 1.0 + space_bonus
                is_tapin = False

                if in_attack_corner and lead_x > pitch_hw - 285.0 and abs(lead_y) < goal_hh + 38.0:
                    val += 4.3
                    is_tapin = True
                elif lead_x > 350.0 and abs(lead_y) < goal_hh + 38.0 and abs(lead_y - opp_gk[1]) > 55.0:
                    val += 3.5 + (1.5 if opp_gk[0] < pitch_hw - 105.0 else 0.0)
                    is_tapin = True
                elif lead_x > 310.0 and abs(lead_y) < goal_hh + 55.0:
                    val += 1.6

                # Vertical breakaway counter bonus
                if bx < 150.0 and lead_x > bx + 150.0 and recv_space > 80.0:
                    val += 1.50
                # Weak-side diagonal accordion switch bonus (punishes ball-side half-space overloads!)
                if bx < 260.0 and (lead_y * by < -2000.0) and recv_space > 85.0 and lead_x > bx + 50.0:
                    val += 1.35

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
            # ROLE 1: MODERN SWEEPER-KEEPER (SIGHTLINE-SAFE +1)
            # =====================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_sweep_zone = (
                    (bx < -pitch_hw + 230.0 and abs(by) < goal_hh + 80.0)
                    or (bx < -280.0 and gk_tti + 5 < best_opp_tti and gk_tti <= best_mate_tti)
                )
                gk_is_fastest = gk_tti <= best_mate_tti + 1 and gk_tti <= best_opp_tti + 2

                # Compute best lane-aware +1 distribution flank
                gk_dist_x = gk_ix + 340.0
                gk_dist_y = 180.0 if by < 0.0 else -180.0
                if in_sweep_zone and gk_is_fastest:
                    best_out_sc = -1e9
                    for oi in outfield:
                        omx, omy = mates[oi][0], mates[oi][1]
                        if omx > gk_ix + 75.0:
                            od = min((math.hypot(ox - omx, oy - omy) for ox, oy, _, _ in opps), default=220.0)
                            oblk = lane_blocked_score(gk_ix, gk_iy, omx, omy, opps, 23.0)
                            osc = od + (omx - gk_ix) * 0.14 - oblk * 165.0
                            if osc > best_out_sc:
                                best_out_sc = osc
                                gk_dist_x, gk_dist_y = omx, omy

                if shot_threat:
                    save_t = max(1, min(shot_t, gk_tti))
                    sx, sy, _, _ = traj[min(save_t, len(traj) - 1)]
                    if gk_tti < shot_t and sx > -pitch_hw + 18.0 and px <= sx + 10.0:
                        tx = clamp(sx - 7.0, -pitch_hw + 16.0, -pitch_hw + 150.0)
                        ty = clamp(sy, -goal_hh + 13.0, goal_hh - 13.0)
                    else:
                        tx = -pitch_hw + 20.0
                        ty = clamp(shot_y_line, -goal_hh + 13.0, goal_hh - 13.0)
                    arrive_tau = 2.8
                elif in_sweep_zone and gk_is_fastest:
                    gdx = gk_dist_x - gk_ix
                    gdy = gk_dist_y - gk_iy
                    gl = max(1e-4, math.hypot(gdx, gdy))
                    tx = gk_ix - (gdx / gl) * 14.0
                    ty = gk_iy - (gdy / gl) * 14.0
                    if px > gk_ix + 5.0:
                        tx = max(-pitch_hw + 18.0, gk_ix - 26.0)
                        ty = gk_iy + (26.0 if py >= gk_iy else -26.0)
                    arrive_tau = 3.2
                else:
                    tx, ty = sightline_sweeper_gk_pos(
                        bx, by, bvx, bvy, pitch_hw, goal_hh,
                        we_have_control, best_opp_tti, protect_lead, chase_deficit
                    )
                    arrive_tau = 3.4 if (bx < 0.0 and not we_have_control) else 5.6

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.85:
                        # Instant safe clear when threatened; lane-aware when unpressured
                        if shot_threat or opp_close_ball < 80.0 or vx_a > 1.35:
                            want_kick = True
                        else:
                            gdx = gk_dist_x - bx
                            gdy = gk_dist_y - by
                            gl = max(1e-4, math.hypot(gdx, gdy))
                            vm = max(1e-4, math.hypot(vx_a, vy_a))
                            if (vx_a * (gdx / gl) + vy_a * (gdy / gl)) / vm > 0.72:
                                want_kick = True

            # =====================================================
            # ROLE 2: PRIMARY (BALL-WINNER / PIVOT / REBOUND FINISHER)
            # =====================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = opp_close_ball
                contested_race = (best_opp_tti <= p_tti + 5)

                in_def_danger = (bx < -pitch_hw * 0.43) and (best_opp_tti <= p_tti + 10)
                opp_gk_off_line = (opp_gk[0] < pitch_hw - 120.0)
                in_shoot_zone = (
                    ((bx > 175.0) or (opp_gk_off_line and bx > -10.0))
                    and (abs(by) < goal_hh + 155.0)
                    and (not in_attack_corner)
                )

                shot_y, shot_blk, gk_margin = best_goal_shot(ix, iy, opps, opp_gk, pitch_hw, safe_goal_y)
                want_pass = False

                if is_kickoff:
                    # Alternating asymmetric kickoff set-piece into bursting Ala's stride!
                    aim_x, aim_y = pitch_hw * 0.68, mem.kickoff_sign * 95.0
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 100.0:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    else:
                        # Angled sidewall relief clear (avoid kicking straight back to center!)
                        aim_x = bx + 420.0
                        aim_y = clamp(
                            by * 1.18 if abs(by) > 35.0 else (185.0 if by >= 0.0 else -185.0),
                            -pitch_hh + 48.0,
                            pitch_hh - 48.0,
                        )
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    else:
                        aim_x = pitch_hw - 125.0
                        aim_y = -38.0 if by > 0.0 else 38.0
                elif in_shoot_zone:
                    aim_x, aim_y = pitch_hw, shot_y
                    # Lateral GK-displacement far-post tap-in takes priority from wide or blocked angles
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and (abs(by) > 56.0 or (abs(by) > 48.0 and shot_blk > 0.35))
                        and not (bx > 515.0 and shot_blk < 0.30)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    # Healthy shot_blk threshold (0.56) — NEVER abort into sterile passivity!
                    elif shot_blk > 0.56 and pass_target_slot != -1 and best_pass_val > 1.25 and poachers_in_box == 0:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    elif shot_blk > 0.52 and bx > 310.0:
                        # Try 1-bounce wall bank-shot around parked central low block!
                        bshot = find_bank_shot_point(ix, iy, opps, pitch_hw, pitch_hh, aim_corner_y, br)
                        if bshot is not None:
                            aim_x, aim_y = bshot
                elif pass_target_slot != -1 and bx > -310.0 and (
                    (opp_close < 105.0 and best_pass_val > 1.15)
                    or opp_close < 135.0
                    or best_pass_val > 1.55
                    or is_bank_pass
                ):
                    aim_x, aim_y = pass_target_pt
                    want_pass = True
                else:
                    aim_x, aim_y = pitch_hw, shot_y * 0.56

                gx = aim_x - ix
                gy = aim_y - iy
                g_len = max(1e-4, math.hypot(gx, gy))
                aim_nx, aim_ny = gx / g_len, gy / g_len

                # Cover-shadow inside-out approach when defending touchline or midfield
                if (not we_have_control) and bx < 220.0 and abs(by) > 58.0:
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

                if is_kickoff:
                    if mem.our_kickoff:
                        tx, ty = 0.0, 0.0
                        arrive_tau = 1.5
                    else:
                        # Defending kickoff: poise outside center circle, do NOT slam barrier!
                        tx, ty = -112.0, 0.0
                        arrive_tau = 3.5
                elif behind_ball > -4.0:
                    if perp_err < 14.0 and dist_ball < 85.0:
                        tx, ty = ix + strike_nx * 3.5, iy + strike_ny * 3.5
                        arrive_tau = 2.0 if (contested_race or in_gegenpress) else 2.7
                    else:
                        tx, ty = app_x, app_y
                        arrive_tau = 2.4 if in_gegenpress else (2.7 if contested_race else 3.6)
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
                    arrive_tau = 3.5

                tx = clamp(tx, -pitch_hw - 32.0, pitch_hw + 32.0)
                ty = clamp(ty, -pitch_hh - 24.0, pitch_hh + 24.0)

                # --- Physics-Exact Rocket, Rebound-Volume & Pass Kick Decision ---
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    v_mag = math.hypot(vx_a, vy_a)

                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        # 1. Corner rocket / rebound-generating shot / anti-sweeper-keeper shot!
                        hits_goal, y_goal, t_goal = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.4 and t_goal <= 65:
                            pred_gk_y = clamp(
                                opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[min(t_goal, 12)],
                                -safe_goal_y,
                                safe_goal_y,
                            )
                            sweeper_exposed = (
                                opp_gk_off_line
                                and lane_blocked_score(bx, by, pitch_hw, y_goal, [opp_gk], 24.0) < 0.26
                            )
                            # Rebound-generating shot volume: fire hard when poachers are in the box!
                            rebound_shot_ok = (bx > 340.0) and (poachers_in_box >= 1) and (v_mag > 5.0)
                            gk_chest = (bx < 420.0) and (abs(y_goal - pred_gk_y) < 38.0) and (opp_close > 65.0)
                            if sweeper_exposed or rebound_shot_ok or (not gk_chest):
                                if not (cross_box_tapin and abs(by) > 74.0 and abs(y_goal - pred_gk_y) < 58.0):
                                    want_kick = True

                        # 2. Defensive emergency clear
                        if not want_kick and in_def_danger and vx_a > 1.1:
                            want_kick = True

                        # 3. Scrum / wall-pin pop-out
                        if not want_kick and opp_close < 43.0 and bspeed < 0.72 and vx_a > 0.65:
                            want_kick = True

                        # 4. Crisp pass / bank pass / cutback / pressured drive
                        if not want_kick and v_mag > 1.0:
                            cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                            if in_attack_corner and cos_align > 0.80:
                                want_kick = True
                            elif want_pass and cos_align > (0.90 if is_bank_pass else 0.87):
                                want_kick = True
                            elif bx > 245.0 and cos_align > 0.91 and opp_close < 95.0:
                                want_kick = True
                            elif opp_close < 75.0 and cos_align > 0.80 and vx_a > 0.8:
                                want_kick = True
                            elif is_kickoff and cos_align > 0.82:
                                want_kick = True

            # =====================================================
            # ROLE 3: FIXO (RESTVERTEIDIGUNG & ANTI-BOARD SLOT GUARD)
            # =====================================================
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                if is_kickoff:
                    tx, ty = -220.0, 0.0
                    arrive_tau = 7.0
                elif f_tti <= 10 and f_tti <= best_opp_tti + 1 and bx < 180.0:
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 3.2
                elif we_have_control:
                    if desperate_chase and bx > 280.0:
                        # Final-minute 2nd-wave shooter unlock when trailing!
                        tx = clamp(bx - 145.0, 260.0, 460.0)
                        ty = clamp(-by * 0.30, -88.0, 88.0)
                        arrive_tau = 5.0
                    elif chase_deficit and bx > 320.0:
                        tx = clamp(bx - 185.0, -pitch_hw + 150.0, 310.0)
                        ty = clamp(-by * 0.25, -110.0, 110.0)
                        arrive_tau = 6.0
                    else:
                        # Ironclad Restverteidigung cap (x <= 145; <= 75 leading — zero transition exposure!)
                        fixo_cap = 75.0 if protect_lead else 145.0
                        tx = clamp(bx - 215.0, -pitch_hw + 150.0, fixo_cap)
                        ty = clamp(by * 0.42, -135.0, 135.0)
                        # Anti-counter lurker shadow when attacking deep!
                        if bx > 180.0 and danger_opp[0] < bx - 60.0 and danger_opp[0] < 160.0:
                            tx = min(tx, max(-pitch_hw + 145.0, danger_opp[0] - 34.0))
                            ty = ty * 0.55 + danger_opp[1] * 0.45
                        arrive_tau = 6.8
                else:
                    if bx < -240.0 and abs(by) > 160.0:
                        # Anti-dasherboard slot guard: seal central carom/rebound corridor!
                        tx = clamp(bx - 95.0, -pitch_hw + 115.0, -220.0)
                        ty = clamp(by * 0.42, -95.0, 95.0)
                    elif bx < -340.0:
                        tx = clamp(bx - 125.0, -pitch_hw + 115.0, -200.0)
                        ty = clamp(by * 0.54, -115.0, 115.0)
                    else:
                        tx = clamp(bx * 0.62 + (-pitch_hw) * 0.38, -pitch_hw + 135.0, 65.0)
                        ty = clamp(by * 0.52, -145.0, 145.0)
                    if danger_opp[0] < bx - 30.0 and danger_opp[0] < -50.0 and abs(danger_opp[1]) < 180.0:
                        tx = min(tx, danger_opp[0] - 28.0)
                        ty = ty * 0.45 + danger_opp[1] * 0.55
                    arrive_tau = 5.4

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                        if (hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2) or vx_a > 0.95:
                            want_kick = True

            # =====================================================
            # ROLE 4 & 5: ALAS (TRAP WINGERS, FLOTAR SHADOW & FAR-POST)
            # =====================================================
            else:
                is_top = (slot == ala_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                if is_kickoff:
                    if mem.our_kickoff:
                        # Alternating asymmetric kickoff: chosen Ala bursts into half-space!
                        is_burster = (lane_sign * mem.kickoff_sign > 0.0)
                        tx = 55.0 if is_burster else -55.0
                        ty = lane_sign * 145.0
                        arrive_tau = 5.2
                    else:
                        # Compact kickoff defense: hold half-spaces ready to trap!
                        tx = -92.0
                        ty = lane_sign * 132.0
                        arrive_tau = 5.0
                elif w_tti <= 15 and w_tti <= best_opp_tti + 2 and bx > 100.0:
                    # Active velocity-compensated one-timer setup toward open goal corner!
                    shot_y, _, _ = best_goal_shot(w_ix, w_iy, opps, opp_gk, pitch_hw, safe_goal_y)
                    gx = pitch_hw - w_ix
                    gy = shot_y - w_iy
                    glen = max(1e-4, math.hypot(gx, gy))
                    snx, sny = velocity_compensated_kick_dir(gx / glen, gy / glen, w_ivx, w_ivy)
                    tx = w_ix - snx * (pr + br * 0.65)
                    ty = w_iy - sny * (pr + br * 0.65)
                    arrive_tau = 2.7
                elif attack_shot_live:
                    # Dual box-crash on live shots to bury GK parries & rebounds!
                    tx = pitch_hw - 108.0
                    ty = lane_sign * 52.0
                    arrive_tau = 3.8
                elif we_have_control:
                    if not ball_on_my_side:
                        # Weak-side Ala: Explosive blind-side far-post poacher run!
                        if bx > 140.0:
                            tx = clamp(bx + 210.0, 435.0, pitch_hw - 82.0)
                            ty = lane_sign * clamp(100.0 - max(0.0, (bx - 200.0) * 0.22), 45.0, 108.0)
                            arrive_tau = 3.8
                        else:
                            tx = clamp(bx + 285.0, 10.0, pitch_hw - 92.0)
                            ty = lane_sign * 144.0
                            arrive_tau = 5.8
                    else:
                        if in_attack_corner:
                            tx = pitch_hw - 155.0
                            ty = -lane_sign * 24.0
                            arrive_tau = 4.8
                        elif bx > 385.0 and abs(by) > 108.0:
                            # Balanced half-space underlap into cutback & counter-press zone!
                            tx = clamp(bx - 95.0, 310.0, pitch_hw - 175.0)
                            ty = lane_sign * 56.0
                            arrive_tau = 5.2
                        else:
                            # Half-space overload & wall-pass triangle support
                            tx = clamp(bx + 90.0, -205.0, pitch_hw - 150.0)
                            ty = lane_sign * 190.0
                            arrive_tau = 6.2
                else:
                    if ball_on_my_side:
                        if trap_active or in_gegenpress:
                            # Disciplined Mid-Block Conditional Gegenpress / Touchline 2v1 Trap!
                            trap_max_x = 260.0 if (trap_active and rest_def_intact and not protect_lead) else 210.0
                            tx = clamp(bx - 52.0, -pitch_hw + 165.0, trap_max_x)
                            ty = clamp(by - lane_sign * 42.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                            arrive_tau = 4.2
                        else:
                            tx = clamp(bx - 110.0, -pitch_hw + 185.0, 225.0)
                            ty = clamp(by * 0.74 + lane_sign * 38.0, -pitch_hh + 52.0, pitch_hh - 52.0)
                            arrive_tau = 6.0
                    else:
                        # True Flotar weak-side cover shadow: ALWAYS stay goal-side & seal central half-space!
                        tx = clamp(bx - 102.0, -pitch_hw + 185.0, 230.0)
                        ty = lane_sign * (82.0 if protect_lead else 86.0)
                        for ox, oy, _, _ in opps:
                            if ox < bx - 25.0 and ox < 180.0 and (oy * lane_sign > 15.0):
                                tx = min(tx, max(-pitch_hw + 160.0, ox - 24.0))
                                ty = ty * 0.45 + oy * 0.55
                                break
                        arrive_tau = 5.8

                # One-timer finish, third-man cross-box layoff, or instant counter clear
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, t_goal = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.15 and t_goal <= 65:
                            want_kick = True
                        elif vx_a > 1.35 and bx < -120.0:
                            want_kick = True
                        elif bx > 320.0 and abs(by) > 60.0:
                            # One-touch cross-box square layoff to an open teammate in front of goal!
                            vm = math.hypot(vx_a, vy_a)
                            if vm > 1.0:
                                for oi in outfield:
                                    if oi == slot:
                                        continue
                                    omx, omy = mates[oi][0], mates[oi][1]
                                    if omx > 380.0 and abs(omy) < goal_hh + 35.0 and abs(omy - by) > 65.0:
                                        ldx = omx - bx
                                        ldy = omy - by
                                        ld = max(1e-4, math.hypot(ldx, ldy))
                                        if (vx_a * ldx + vy_a * ldy) / (vm * ld) > 0.87:
                                            if lane_blocked_score(bx, by, omx, omy, opps, 20.0) < 0.45:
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
    bot = KaiserSweepBot()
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
