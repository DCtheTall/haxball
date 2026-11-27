#!/usr/bin/env python3
"""
NeuerKraftFC (team_06, tournament_v3) — Pure Heuristic 5v5 HaxBall Bot (`huge`, `--stamina-kick`).

Tactical Identity: Modern Sweeper-Keeper & Power-Clear Long-Ball Transitions (Neuer / Nagelsmann)
  1. High-Stamina Neuer Sweeper-Keeper: Tight idle-regen discipline when ball is in opp half keeps
     GK at ~95-100% stamina for explosive SPRINT (32) emergency dives and booming POWER (192, 1.30x)
     long-ball outlet launches to fresh sprinting forwards, with strict sightline depth caps.
  2. Disciplined Stamina Economics + Physics-Exact 4-Tier Kick Power:
     - Maintain ~85-98% team stamina; reserve SPRINT (32) strictly for high-leverage bursts
       (GK shot saves, GK sweeps, box-crash rebounds, Power-Clear latches, urgent counter-recovery).
     - POWER (192, 1.30x): Finishing rockets, rebound-forcing drives, GK long-ball outlets (>320u),
       and deep box emergency booms.
     - STANDARD (0, 1.00x): Workhorse mid-long passes (>=200u), bank passes, kickoffs, scrums.
     - MEDIUM (128, 0.70x): Crisp short-medium passes & cutbacks (100..200u).
     - SOFT (64, 0.40x): Delicate tight box layoffs (<100u).
  3. Sightline-Safe Restverteidigung + Conditional Gegenpress & Touchline 2v1 Trap:
     Ironclad Fixo anchor with anti-dasherboard slot guard, weak-side Flotar cover shadow,
     half-space carry/drag, dual-zone box crashing, and exact 0.5-restitution wall geometry.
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
SPRINT = 1 << 5

# 2-bit Kick Power Tiers (bits 6..7, OR with KICK)
KICK_STANDARD = 0 << 6  # 0   (1.00x impulse, 0.12 stamina, max_dist ~500u)
KICK_SOFT = 1 << 6      # 64  (0.40x impulse, 0.04 stamina, max_dist ~200u)
KICK_MEDIUM = 2 << 6    # 128 (0.70x impulse, 0.08 stamina, max_dist ~350u)
KICK_POWER = 3 << 6     # 192 (1.30x impulse, 0.22 stamina, max_dist ~650u)

# Physics constants (`huge` stadium: 1500x640, 210 goal mouth)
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

# Precomputed player kinematic tables for t = 0..65 ticks (base accel = 0.1)
MAX_PRED_TICKS = 65
TRAJ_TICKS = 62
DRIFT_FACTOR = [0.0] * (MAX_PRED_TICKS + 1)
REACH_RADIUS = [0.0] * (MAX_PRED_TICKS + 1)
_d = 1.0
for _t in range(1, MAX_PRED_TICKS + 1):
    _d *= PLAYER_DAMPING
    DRIFT_FACTOR[_t] = (1.0 - _d) / (1.0 - PLAYER_DAMPING) * PLAYER_DAMPING
    REACH_RADIUS[_t] = MAX_PLAYER_SPEED * (_t - (1.0 - _d) / (1.0 - PLAYER_DAMPING))

_sqrt = math.sqrt
_hypot = math.hypot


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


def kick_impulse_for(tier_mult: float, stamina: float) -> float:
    return KICK_STRENGTH * tier_mult * (0.70 + 0.30 * stamina)


def steer_to_point(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    arrive_tau: float = 8.0,
    stamina: float = 1.0,
    want_sprint: bool = False,
    idle_deadband: float = 1.3,
    sprint_mult: float = 1.35,
    _dirs=MOVE_DIRS,
    _sqrt=_sqrt,
) -> int:
    """Stamina-exact 8-way PD steering with tight idle-regen deadband and disciplined SPRINT."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    v2 = pvx * pvx + pvy * pvy

    if d2 <= idle_deadband * idle_deadband:
        if idle_deadband >= 6.0 or v2 < 0.025:
            return NONE

    fatigue_mult = 0.65 + 0.35 * stamina
    use_sprint = want_sprint and (stamina > 0.08) and (d2 > 144.0 or (arrive_tau <= 2.8 and d2 > 25.0))
    eff_accel = PLAYER_ACCEL * fatigue_mult * (sprint_mult if use_sprint else 1.0)
    max_speed = eff_accel * 25.0 - 0.02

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
        nvx = (pvx + ax * eff_accel) * 0.96
        nvy = (pvy + ay * eff_accel) * 0.96
        ex = nvx - vdx
        ey = nvy - vdy
        err = ex * ex + ey * ey
        if err < best_err:
            best_err = err
            best_bits = bits

    if use_sprint and best_bits != NONE:
        best_bits |= SPRINT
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
    stamina: float,
    traj: list[tuple[float, float, float, float]],
    reach_bonus: float = 24.0,
    _df=DRIFT_FACTOR,
    _rr=REACH_RADIUS,
    _hypot=_hypot,
) -> tuple[int, float, float, float, float]:
    """Stamina-exact earliest tick t in [0..TRAJ_TICKS] where player can reach traj[t]."""
    n = len(traj)
    b0x, b0y, b0vx, b0vy = traj[0]
    if (b0x - px) ** 2 + (b0y - py) ** 2 <= reach_bonus * reach_bonus:
        return 0, b0x, b0y, b0vx, b0vy

    scale = 0.65 + 0.35 * stamina
    for t in range(2, n, 2):
        bx, by, bvx, bvy = traj[t]
        df = _df[t]
        ex = bx - (px + pvx * df)
        ey = by - (py + pvy * df)
        r = _rr[t] * scale + reach_bonus
        if ex * ex + ey * ey <= r * r:
            tm = t - 1
            bmx, bmy, bmvx, bmvy = traj[tm]
            dfm = _df[tm]
            emx = bmx - (px + pvx * dfm)
            emy = bmy - (py + pvy * dfm)
            rm = _rr[tm] * scale + reach_bonus
            if emx * emx + emy * emy <= rm * rm:
                return tm, bmx, bmy, bmvx, bmvy
            return t, bx, by, bvx, bvy

    last_x, last_y, last_vx, last_vy = traj[-1]
    dist = _hypot(last_x - px, last_y - py)
    est = int(dist / (2.25 * max(0.65, scale))) + 4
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
    opps: list[tuple[float, float, float, float, float]],
    corridor_r: float = 24.0,
    _sqrt=_sqrt,
) -> float:
    """Fast inlined blockage score (0.0 = wide open, >=1.0 = blocked)."""
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 1e-6:
        return 0.0
    inv_ab = 1.0 / ab_len_sq
    block = 0.0
    for ox, oy, ovx, ovy, _ in opps:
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
                block += 1.0 - _sqrt(d2) / eff_r
    return block


def velocity_compensated_kick_dir(
    aim_nx: float,
    aim_ny: float,
    bvx: float,
    bvy: float,
    kick_imp: float = KICK_STRENGTH,
) -> tuple[float, float]:
    """Compute exact unit kick normal u so (bvel + kick_imp * u) aligns with (aim_nx, aim_ny)."""
    inv_imp = 1.0 / max(1.5, kick_imp)
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny

    u_perp_x = -v_perp_x * inv_imp
    u_perp_y = -v_perp_y * inv_imp
    u_perp_mag = _hypot(u_perp_x, u_perp_y)
    if u_perp_mag > 0.74:
        scale = 0.74 / u_perp_mag
        u_perp_x *= scale
        u_perp_y *= scale
        u_perp_mag = 0.74

    u_par = _sqrt(max(0.01, 1.0 - u_perp_mag * u_perp_mag))
    ux = u_par * aim_nx + u_perp_x
    uy = u_par * aim_ny + u_perp_y
    ul = max(1e-6, _hypot(ux, uy))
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
    """Sightline-Safe Modern Sweeper-Keeper positioning with strict anti-long-shot depth caps."""
    max_back_travel = 620.0 + max(0.0, -bvx) * 75.0
    safe_high_x = bx - max_back_travel

    if (
        (not protect_lead)
        and bx > 420.0
        and we_have_control
        and best_opp_tti > 19
        and bvx > -0.2
    ):
        high_cap = -480.0 if chase_deficit else -545.0
        target_x = clamp(safe_high_x, -pitch_hw + 78.0, high_cap)
        target_y = clamp(by * 0.22, -goal_hh * 0.68, goal_hh * 0.68)
        return target_x, target_y

    p1x, p1y = -pitch_hw, -goal_hh + 10.0
    p2x, p2y = -pitch_hw, goal_hh - 10.0
    d1x, d1y = p1x - bx, p1y - by
    d2x, d2y = p2x - bx, p2y - by
    l1 = max(1.0, _hypot(d1x, d1y))
    l2 = max(1.0, _hypot(d2x, d2y))
    bis_x = d1x / l1 + d2x / l2
    bis_y = d1y / l1 + d2y / l2
    bl = max(1e-4, _hypot(bis_x, bis_y))
    bis_x /= bl
    bis_y /= bl

    ball_dist = _hypot(bx + pitch_hw, by)
    if bx < -260.0:
        depth = clamp(20.0 + (ball_dist - 110.0) * 0.068, 18.0, 45.0)
    elif bx < 160.0:
        max_mid = 58.0 if protect_lead else 66.0
        depth = clamp(27.0 + (bx + 260.0) * 0.092, 24.0, max_mid)
    else:
        max_att = 64.0 if protect_lead else (96.0 if chase_deficit else 84.0)
        depth = clamp(44.0 + (bx - 160.0) * 0.078, 38.0, max_att)
        if (not we_have_control) or best_opp_tti <= 12:
            depth = min(depth, 65.0)

    if bvx < -1.55:
        depth = max(18.0, depth - 12.0)

    target_x = -pitch_hw + depth
    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    target_y = clamp(target_y + bvy * 4.5, -goal_hh + 16.0, goal_hh - 16.0)
    return target_x, target_y


def best_goal_shot(
    ix: float,
    iy: float,
    opps: list[tuple[float, float, float, float, float]],
    opp_gk: tuple[float, float, float, float, float],
    pitch_hw: float,
    safe_goal_y: float,
    shooter_stamina: float = 1.0,
) -> tuple[float, float, float]:
    """Scan 5 goal-mouth targets using POWER-adjusted flight time & opp GK stamina."""
    c_far = safe_goal_y - 4.5  # ~81.0
    c_mid = safe_goal_y * 0.50
    cands = (-c_far, -c_mid, 0.0, c_mid, c_far)
    gk_y = opp_gk[1]
    gk_vy = opp_gk[3]
    gk_stam = opp_gk[4]
    dist_to_goal = max(35.0, pitch_hw - ix)

    eff_shot_speed = 6.3 if shooter_stamina >= 0.42 else 5.0
    t_flight = int(clamp(dist_to_goal / eff_shot_speed, 3.0, 52.0))
    pred_gk_y = clamp(gk_y + gk_vy * DRIFT_FACTOR[min(t_flight, 14)], -safe_goal_y, safe_goal_y)
    gk_scale = 0.65 + 0.35 * gk_stam
    gk_reach = REACH_RADIUS[min(t_flight, MAX_PRED_TICKS)] * 0.76 * gk_scale + 19.0

    best_y = 0.0
    best_cost = 1e9
    best_blk = 1e9
    best_margin = -999.0

    for cy in cands:
        blk = lane_blocked_score(ix, iy, pitch_hw, cy, opps, 23.0)
        gk_dist = abs(cy - pred_gk_y)
        margin = gk_dist - gk_reach
        gk_pen = max(0.0, (72.0 - gk_dist) / 72.0) * 1.04
        corner_bonus = -0.15 * (abs(cy) / max(1.0, safe_goal_y))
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
    opps: list[tuple[float, float, float, float, float]],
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
    opps: list[tuple[float, float, float, float, float]],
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
        "opp_gk_avg_depth",
        "gk_launch_tick",
        "gk_launch_target_slot",
        "kickoff_ticks",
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
        self.opp_gk_avg_depth: float = 55.0
        self.gk_launch_tick: int = -999
        self.gk_launch_target_slot: int = -1
        self.kickoff_ticks: int = 0


class NeuerKraftBot:
    def __init__(self) -> None:
        self.team: int = 0
        self.team_size: int = 5
        self.pitch_hw: float = 750.0
        self.pitch_hh: float = 320.0
        self.goal_hh: float = 105.0
        self.kick_margin: float = 4.0
        self.stamina_kick_enabled: bool = True
        self.sprint_accel_mult: float = 1.35
        self.kick_power_mults: tuple[float, float, float, float] = (1.0, 0.4, 0.7, 1.3)
        self.memories: dict[int, MatchMemory] = {}

    def on_init(self, msg: dict) -> dict:
        self.team = int(msg["team"])
        self.team_size = int(msg["teamSize"])
        self.pitch_hw = float(msg["pitchHalfWidth"])
        self.pitch_hh = float(msg.get("pitchHalfHeight", 320.0))
        self.goal_hh = float(msg["goalHalfHeight"])
        self.kick_margin = float(msg["kickMargin"])
        self.stamina_kick_enabled = bool(msg.get("staminaKickEnabled", True))
        self.sprint_accel_mult = float(msg.get("sprintAccelMult", 1.35))
        kpm = msg.get("kickPowerMults")
        if isinstance(kpm, list) and len(kpm) >= 4:
            self.kick_power_mults = (float(kpm[0]), float(kpm[1]), float(kpm[2]), float(kpm[3]))
        self.memories.clear()
        return {"type": "ready", "teamName": "NeuerKraftFC"}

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
        sprint_mult = self.sprint_accel_mult
        m_std, m_soft, m_med, m_pow = self.kick_power_mults
        attack_dir = 1.0 if team == 0 else -1.0

        match_id = int(state["matchId"])
        tick = int(state.get("tick", 0))
        mem = self._get_mem(match_id, tick)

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
            own_s = rs if team == 0 else bs
            opp_s = bs if team == 0 else rs
        elif "scoreRed" in state or "scoreBlue" in state:
            rs = int(state.get("scoreRed", 0))
            bs = int(state.get("scoreBlue", 0))
            own_s = rs if team == 0 else bs
            opp_s = bs if team == 0 else rs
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
        chase_deficit = (score_diff <= -1) and (tick > 5400)
        desperate_chase = (score_diff <= -1) and (tick > 8400)

        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy
        bspeed = _hypot(bvx, bvy)

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.5  # 85.5
        aim_corner_y = safe_goal_y - 4.5  # 81.0

        players = state["players"]
        own_base = 0 if team == 0 else team_size
        opp_base = team_size if team == 0 else 0

        # mates: (x, y, vx, vy, radius, kickCooldown, stamina)
        mates: list[tuple[float, float, float, float, float, int, float]] = []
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
                    float(p.get("stamina", 1.0)),
                )
            )

        # opps: (x, y, vx, vy, stamina)
        opps: list[tuple[float, float, float, float, float]] = []
        for i in range(team_size):
            p = players[opp_base + i]
            opps.append(
                (
                    p["x"] * attack_dir,
                    p["y"],
                    p["vx"] * attack_dir,
                    p["vy"],
                    float(p.get("stamina", 1.0)),
                )
            )

        traj = predict_ball_trajectory(bx, by, bvx, bvy, br, pitch_hw, pitch_hh, goal_hh, TRAJ_TICKS)

        mate_tti = [compute_tti(m[0], m[1], m[2], m[3], m[6], traj, m[4] + br + 2.2) for m in mates]
        opp_tti = [compute_tti(o[0], o[1], o[2], o[3], o[4], traj, 15.0 + br + 2.2) for o in opps]
        best_opp_tti = min((t[0] for t in opp_tti), default=99)
        best_mate_tti = min((t[0] for t in mate_tti), default=99)
        we_have_control = best_mate_tti <= best_opp_tti + 2

        if we_have_control:
            mem.had_control_tick = tick

        opp_gk = min(opps, key=lambda o: (o[0] - pitch_hw) ** 2 + o[1] ** 2)
        opp_gk_depth = pitch_hw - opp_gk[0]
        mem.opp_gk_avg_depth = mem.opp_gk_avg_depth * 0.992 + opp_gk_depth * 0.008

        danger_opp = min(opps, key=lambda o: o[0] + abs(o[1]) * 0.25)
        opp_close_ball = min((_hypot(ox - bx, oy - by) for ox, oy, _, _, _ in opps), default=999.0)

        # Detect incoming shot on our goal
        shot_threat = False
        shot_t = 99
        shot_y_line = 0.0
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= -pitch_hw + 36.0 and tvx_b < -0.15 and abs(ty_b) <= goal_hh + 34.0:
                shot_threat = True
                shot_t = t
                shot_y_line = ty_b
                break

        # Detect live attacking shot in flight (triggers double box-crash!)
        crash_bvx = 1.35 if chase_deficit else 1.50
        attack_shot_live = (bvx > crash_bvx) and (bx > 135.0) and (abs(by) < goal_hh + 145.0)

        # Detect booming Power-Clear long-ball transition in flight!
        power_clear_live = (
            (tick - mem.gk_launch_tick <= 65) and (bvx > 1.8) and (bx < 400.0)
        )

        # =========================================================
        # DYNAMIC 1-2-1 DIAMOND + SWEEPER-KEEPER ROLE ASSIGNMENT
        # =========================================================
        best_gk = 0
        best_gk_score = 1e18
        for i in range(team_size):
            mx, my = mates[i][0], mates[i][1]
            sc = _hypot(mx - (-pitch_hw + 36.0), my * 1.15)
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
            fixo_ax = clamp(bx - 210.0, -pitch_hw + 145.0, 138.0)
            fixo_ay = clamp(by * 0.42, -130.0, 130.0)
            best_f_sc = 1e18
            for i in others:
                sc = _hypot(mates[i][0] - fixo_ax, mates[i][1] - fixo_ay)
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
        if is_kickoff:
            if not mem.was_kickoff:
                mem.kickoff_sign = -mem.kickoff_sign
                mem.kickoff_ticks = 0
            mem.kickoff_ticks += 1
        else:
            mem.kickoff_ticks = 0
        mem.was_kickoff = is_kickoff
        force_kickoff_take = is_kickoff and (mem.our_kickoff or mem.kickoff_ticks > 38)

        in_attack_corner = (bx > pitch_hw - 185.0) and (abs(by) > goal_hh + 8.0)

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

        poachers_in_box = 0
        for i in outfield:
            if i == best_prim:
                continue
            if mates[i][0] > 455.0 and abs(mates[i][1]) < goal_hh + 58.0:
                poachers_in_box += 1

        # =========================================================
        # TRIANGLE PASS, BANK-PASS & FAR-POST TAP-IN FINDER
        # =========================================================
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        pass_target_dist = 250.0
        best_pass_val = 0.0
        cross_box_tapin = False
        is_bank_pass = False

        if bx > -pitch_hw * 0.70:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _, mstam = mates[i]
                min_dx = -195.0 if in_attack_corner else (-25.0 if bx > 340.0 else 45.0)
                if mx < bx + min_dx:
                    continue
                raw_dist = _hypot(mx - bx, my - by)
                if raw_dist < 82.0 or raw_dist > 640.0:
                    continue

                est_speed = 3.5 if raw_dist < 195.0 else 4.7
                t_lead = clamp(raw_dist / est_speed, 3.2, 15.5)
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

                recv_space = 300.0
                nearest_opp_stam = 1.0
                for ox, oy, _, _, ostam in opps:
                    od = _hypot(ox - lead_x, oy - lead_y)
                    if od < recv_space:
                        recv_space = od
                        nearest_opp_stam = ostam

                space_bonus = clamp((recv_space - 48.0) * 0.012, -0.6, 1.45)
                stam_bonus = (mstam - 0.65) * 0.45 + max(0.0, 0.55 - nearest_opp_stam) * 0.60

                val = (lead_x - bx) * 0.012 - blk * 2.4 - min_gblk * 1.0 + space_bonus + stam_bonus
                is_tapin = False

                if in_attack_corner and lead_x > pitch_hw - 285.0 and abs(lead_y) < goal_hh + 38.0:
                    val += 4.3
                    is_tapin = True
                elif lead_x > 350.0 and abs(lead_y) < goal_hh + 38.0 and abs(lead_y - opp_gk[1]) > 54.0:
                    val += 3.6 + (1.6 if opp_gk[0] < pitch_hw - 102.0 else 0.0)
                    is_tapin = True
                elif lead_x > 310.0 and abs(lead_y) < goal_hh + 55.0:
                    val += 1.6

                if bx < 160.0 and lead_x > bx + 150.0 and recv_space > 78.0:
                    val += 1.60
                if bx < 260.0 and (lead_y * by < -2000.0) and recv_space > 85.0 and lead_x > bx + 50.0:
                    val += 1.35

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = aim_pt
                    pass_target_dist = raw_dist
                    cross_box_tapin = is_tapin
                    is_bank_pass = used_bank

        # =========================================================
        # COMPUTE ACTIONS PER PLAYER
        # =========================================================
        out: list[int] = [NONE] * team_size

        for slot in range(team_size):
            px, py, pvx, pvy, pr, kick_cd, stam = mates[slot]
            kick_range = pr + br + kick_margin
            dx_ball = bx - px
            dy_ball = by - py
            dist_ball = _hypot(dx_ball, dy_ball)
            can_kick = (dist_ball <= kick_range) and (kick_cd == 0)

            tx, ty = px, py
            arrive_tau = 8.0
            want_sprint = False
            idle_deadband = 1.3
            want_kick = False
            kick_tier = KICK_STANDARD

            # =====================================================
            # ROLE 1: NEUER POWER-CLEAR SWEEPER-KEEPER
            # =====================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_sweep_zone = (
                    (bx < -pitch_hw + 235.0 and abs(by) < goal_hh + 82.0)
                    or (bx < -275.0 and gk_tti + 5 < best_opp_tti and gk_tti <= best_mate_tti)
                )
                gk_is_fastest = gk_tti <= best_mate_tti + 1 and gk_tti <= best_opp_tti + 2

                # Compute best POWER-CLEAR long-ball outlet target
                gk_dist_x = gk_ix + 460.0
                gk_dist_y = 185.0 if by < 0.0 else -185.0
                gk_target_slot = -1
                gk_target_dist = 480.0
                if in_sweep_zone or shot_threat or can_kick:
                    best_out_sc = -1e9
                    for oi in outfield:
                        omx, omy, omvx, omvy, _, _, omstam = mates[oi]
                        if omx > gk_ix + 105.0:
                            od = min((_hypot(ox - omx, oy - omy) for ox, oy, _, _, _ in opps), default=240.0)
                            oblk = lane_blocked_score(gk_ix, gk_iy, omx, omy, opps, 23.0)
                            osc = (
                                od * 1.15
                                + (omx - gk_ix) * 0.22
                                + omstam * 70.0
                                - oblk * 170.0
                            )
                            if osc > best_out_sc:
                                best_out_sc = osc
                                lead_x = clamp(omx + max(0.0, omvx) * 12.0 + 35.0, -pitch_hw + 120.0, pitch_hw - 70.0)
                                lead_y = clamp(omy + omvy * 8.0, -pitch_hh + 45.0, pitch_hh - 45.0)
                                gk_dist_x, gk_dist_y = lead_x, lead_y
                                gk_target_slot = oi
                                gk_target_dist = _hypot(lead_x - gk_ix, lead_y - gk_iy)

                if shot_threat:
                    save_t = max(1, min(shot_t, gk_tti))
                    sx, sy, _, _ = traj[min(save_t, len(traj) - 1)]
                    if gk_tti < shot_t and sx > -pitch_hw + 18.0 and px <= sx + 10.0:
                        tx = clamp(sx - 7.0, -pitch_hw + 16.0, -pitch_hw + 150.0)
                        ty = clamp(sy, -goal_hh + 13.0, goal_hh - 13.0)
                    else:
                        tx = -pitch_hw + 20.0
                        ty = clamp(shot_y_line, -goal_hh + 13.0, goal_hh - 13.0)
                    arrive_tau = 2.4
                    # Explosive Neuer SPRINT dive on real shot threats!
                    want_sprint = (stam > 0.14) and (abs(ty - py) > 7.0 or abs(tx - px) > 14.0)
                elif in_sweep_zone and gk_is_fastest:
                    gdx = gk_dist_x - gk_ix
                    gdy = gk_dist_y - gk_iy
                    gl = max(1e-4, _hypot(gdx, gdy))
                    tx = gk_ix - (gdx / gl) * 14.0
                    ty = gk_iy - (gdy / gl) * 14.0
                    if px > gk_ix + 5.0:
                        tx = max(-pitch_hw + 18.0, gk_ix - 26.0)
                        ty = gk_iy + (26.0 if py >= gk_iy else -26.0)
                    arrive_tau = 2.9
                    want_sprint = (stam > 0.52) and (best_opp_tti <= gk_tti + 12)
                else:
                    tx, ty = sightline_sweeper_gk_pos(
                        bx, by, bvx, bvy, pitch_hw, goal_hh,
                        we_have_control, best_opp_tti, protect_lead, chase_deficit
                    )
                    arrive_tau = 3.2 if (bx < 0.0 and not we_have_control) else 5.6
                    # Razor-sharp tracking in our half; idle-regen when ball is safely in opp half!
                    if bx > 150.0 and stam < 0.99:
                        idle_deadband = 13.0
                    elif bx > 40.0 and stam < 0.90:
                        idle_deadband = 7.0
                    # Sprint back only if caught far out of position
                    if bx < -20.0 and _hypot(tx - px, ty - py) > 78.0 and stam > 0.55:
                        want_sprint = True

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    # Fire booming POWER (1.30x) long-ball outlet when fresh!
                    if stam >= 0.44 and (shot_threat or opp_close_ball < 92.0 or gk_target_dist >= 260.0):
                        cand_tier = KICK_POWER
                        cand_imp = kick_impulse_for(m_pow, stam)
                    else:
                        cand_tier = KICK_STANDARD
                        cand_imp = kick_impulse_for(m_std, stam)

                    vx_a = bvx + cand_imp * nx
                    vy_a = bvy + cand_imp * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.85:
                        if shot_threat or opp_close_ball < 85.0 or vx_a > 1.40:
                            want_kick = True
                            kick_tier = cand_tier
                        else:
                            gdx = gk_dist_x - bx
                            gdy = gk_dist_y - by
                            gl = max(1e-4, _hypot(gdx, gdy))
                            vm = max(1e-4, _hypot(vx_a, vy_a))
                            if (vx_a * (gdx / gl) + vy_a * (gdy / gl)) / vm > 0.72:
                                want_kick = True
                                kick_tier = cand_tier
                        if want_kick and kick_tier == KICK_POWER:
                            mem.gk_launch_tick = tick
                            mem.gk_launch_target_slot = gk_target_slot

            # =====================================================
            # ROLE 2: PRIMARY (BALL-WINNER / HALF-SPACE / POWER FINISHER)
            # =====================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = opp_close_ball
                contested_race = (best_opp_tti <= p_tti + 5)

                in_def_danger = (bx < -pitch_hw * 0.43) and (best_opp_tti <= p_tti + 10)
                opp_gk_thresh = 108.0 if mem.opp_gk_avg_depth > 82.0 else 124.0
                opp_gk_off_line = (opp_gk[0] < pitch_hw - opp_gk_thresh)
                in_shoot_zone = (
                    ((bx > 175.0) or (opp_gk_off_line and bx > -10.0))
                    and (abs(by) < goal_hh + 155.0)
                    and (not in_attack_corner)
                )

                shot_y, shot_blk, gk_margin = best_goal_shot(ix, iy, opps, opp_gk, pitch_hw, safe_goal_y, stam)
                want_pass = False
                planned_imp = kick_impulse_for(m_pow if stam >= 0.44 else m_std, stam)

                if is_kickoff:
                    aim_x, aim_y = pitch_hw * 0.68, mem.kickoff_sign * 95.0
                    planned_imp = kick_impulse_for(m_std, stam)
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 100.0:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        planned_imp = kick_impulse_for(m_std, stam)
                    else:
                        aim_x = bx + 440.0
                        aim_y = clamp(
                            by * 1.18 if abs(by) > 35.0 else (185.0 if by >= 0.0 else -185.0),
                            -pitch_hh + 48.0,
                            pitch_hh - 48.0,
                        )
                        planned_imp = kick_impulse_for(m_pow if (stam >= 0.55 and bx < -340.0) else m_std, stam)
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        planned_imp = kick_impulse_for(m_med if pass_target_dist < 200.0 else m_std, stam)
                    else:
                        aim_x = pitch_hw - 125.0
                        aim_y = -38.0 if by > 0.0 else 38.0
                        planned_imp = kick_impulse_for(m_med, stam)
                elif in_shoot_zone:
                    aim_x, aim_y = pitch_hw, shot_y
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and (abs(by) > 54.0 or (abs(by) > 46.0 and shot_blk > 0.34))
                        and not (bx > 515.0 and shot_blk < 0.30)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        planned_imp = kick_impulse_for(
                            m_soft if pass_target_dist < 100.0 else (m_med if pass_target_dist < 200.0 else m_std),
                            stam,
                        )
                    elif shot_blk > 0.56 and pass_target_slot != -1 and best_pass_val > 1.25 and poachers_in_box == 0:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        planned_imp = kick_impulse_for(m_med if pass_target_dist < 200.0 else m_std, stam)
                    elif shot_blk > 0.52 and bx > 310.0:
                        bshot = find_bank_shot_point(ix, iy, opps, pitch_hw, pitch_hh, aim_corner_y, br)
                        if bshot is not None:
                            aim_x, aim_y = bshot
                            planned_imp = kick_impulse_for(m_pow if stam >= 0.48 else m_std, stam)
                        elif 185.0 < bx < 495.0 and abs(by) < 92.0 and opp_close > 56.0:
                            # Half-space carry/drag to dislocate compact central low block!
                            drag_sign = -1.0 if opp_gk[1] >= 0.0 else 1.0
                            aim_x, aim_y = min(pitch_hw - 95.0, bx + 175.0), drag_sign * 145.0
                            planned_imp = kick_impulse_for(m_std, stam)
                elif pass_target_slot != -1 and bx > -310.0 and (
                    (opp_close < 105.0 and best_pass_val > 1.15)
                    or opp_close < 135.0
                    or best_pass_val > 1.55
                    or is_bank_pass
                ):
                    aim_x, aim_y = pass_target_pt
                    want_pass = True
                    if pass_target_dist < 100.0 and (not is_bank_pass):
                        planned_imp = kick_impulse_for(m_soft, stam)
                    elif pass_target_dist < 200.0 and (not is_bank_pass):
                        planned_imp = kick_impulse_for(m_med, stam)
                    else:
                        planned_imp = kick_impulse_for(m_std, stam)
                else:
                    aim_x, aim_y = pitch_hw, shot_y * 0.56
                    planned_imp = kick_impulse_for(m_std, stam)

                gx = aim_x - ix
                gy = aim_y - iy
                g_len = max(1e-4, _hypot(gx, gy))
                aim_nx, aim_ny = gx / g_len, gy / g_len

                if (not we_have_control) and bx < 220.0 and abs(by) > 58.0:
                    shadow_y = -0.18 if by > 0.0 else 0.18
                    sn_x = aim_nx
                    sn_y = aim_ny + shadow_y
                    sl = max(1e-4, _hypot(sn_x, sn_y))
                    strike_nx, strike_ny = sn_x / sl, sn_y / sl
                else:
                    strike_nx, strike_ny = velocity_compensated_kick_dir(aim_nx, aim_ny, ivx, ivy, planned_imp)

                strike_dist = pr + br * 0.70
                app_x = ix - strike_nx * strike_dist
                app_y = iy - strike_ny * strike_dist

                behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
                perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

                if is_kickoff:
                    if force_kickoff_take:
                        tx, ty = 0.0, 0.0
                        arrive_tau = 1.5
                        want_sprint = (stam > 0.82)
                    else:
                        tx, ty = -108.0, 0.0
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

                # DISCIPLINED Primary SPRINT: Target ~6.5-7.5% team sprint to out-stamina heavy sprinters!
                if not is_kickoff:
                    if in_def_danger and stam > 0.60 and dist_ball > 34.0:
                        want_sprint = True
                    elif power_clear_live and stam > 0.62 and dist_ball > 28.0:
                        want_sprint = True
                    elif we_have_control and behind_ball > -4.0 and perp_err < 16.0 and dist_ball < 110.0 and (
                        (bx > 360.0 and stam > 0.72)
                        or (bx > 240.0 and opp_close > 82.0 and stam > 0.78)
                    ):
                        # Sprint-carry-to-rocket: stack 8.5+ POWER shot velocity while staying fresh!
                        want_sprint = True
                    elif contested_race and stam > 0.84 and dist_ball > 32.0 and (bx < -240.0 or bx > 260.0):
                        want_sprint = True

                tx = clamp(tx, -pitch_hw - 32.0, pitch_hw + 32.0)
                ty = clamp(ty, -pitch_hh - 24.0, pitch_hh + 24.0)

                # --- Physics-Exact 4-Tier Kick Power Decision ---
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball

                    # 1. Full-Volume POWER (1.30x) / STANDARD (1.00x) Rocket & Rebound Shot
                    shot_tiers = (
                        ((KICK_POWER, m_pow), (KICK_STANDARD, m_std))
                        if (stam >= 0.40 or (bx > 425.0 and stam >= 0.24))
                        else ((KICK_STANDARD, m_std),)
                    )
                    for stier, smult in shot_tiers:
                        simp = kick_impulse_for(smult, stam)
                        vx_s = bvx + simp * nx
                        vy_s = bvy + simp * ny
                        v_mag_s = _hypot(vx_s, vy_s)
                        if is_kick_own_goal_risk(bx, by, vx_s, vy_s, pitch_hw, pitch_hh, goal_hh):
                            continue
                        hits_goal, y_goal, t_goal = ray_crosses_x(bx, by, vx_s, vy_s, pitch_hw, pitch_hh, br, 68)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_s > 1.4 and t_goal <= 65:
                            pred_gk_y = clamp(
                                opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[min(t_goal, 12)],
                                -safe_goal_y,
                                safe_goal_y,
                            )
                            gk_scale = 0.65 + 0.35 * opp_gk[4]
                            gk_reach = REACH_RADIUS[min(t_goal, MAX_PRED_TICKS)] * 0.76 * gk_scale + 18.0
                            beats_gk = abs(y_goal - pred_gk_y) > gk_reach
                            sweeper_exposed = (
                                opp_gk_off_line
                                and lane_blocked_score(bx, by, pitch_hw, y_goal, [opp_gk], 24.0) < 0.26
                            )
                            rebound_shot_ok = (bx > 340.0) and (poachers_in_box >= 1) and (v_mag_s > 5.0)
                            gk_chest = (bx < 420.0) and (abs(y_goal - pred_gk_y) < 38.0) and (opp_close > 65.0) and (not beats_gk)
                            if beats_gk or sweeper_exposed or rebound_shot_ok or (not gk_chest):
                                if not (cross_box_tapin and abs(by) > 74.0 and abs(y_goal - pred_gk_y) < 58.0 and not beats_gk):
                                    want_kick = True
                                    kick_tier = stier
                                    break

                    # 2. Defensive emergency clear (POWER boom when deep & fresh!)
                    if not want_kick and in_def_danger:
                        ctier = KICK_POWER if (stam >= 0.55 and bx < -340.0) else KICK_STANDARD
                        cimp = kick_impulse_for(m_pow if ctier == KICK_POWER else m_std, stam)
                        vx_c = bvx + cimp * nx
                        vy_c = bvy + cimp * ny
                        if (not is_kick_own_goal_risk(bx, by, vx_c, vy_c, pitch_hw, pitch_hh, goal_hh)) and vx_c > 1.1:
                            want_kick = True
                            kick_tier = ctier

                    # 3. Scrum / wall-pin pop-out (STANDARD so it breaks cleanly out of tackle!)
                    if not want_kick and opp_close < 43.0 and bspeed < 0.72:
                        cimp = kick_impulse_for(m_std, stam)
                        vx_c = bvx + cimp * nx
                        vy_c = bvy + cimp * ny
                        if (not is_kick_own_goal_risk(bx, by, vx_c, vy_c, pitch_hw, pitch_hh, goal_hh)) and vx_c > 0.65:
                            want_kick = True
                            kick_tier = KICK_STANDARD

                    # 4. Physics-Calibrated Pass / Bank Pass / Cutback / Kickoff / Pressured Drive
                    if not want_kick:
                        if is_kickoff:
                            ptier, pmult = KICK_STANDARD, m_std
                        elif want_pass:
                            if pass_target_dist < 100.0 and (not is_bank_pass):
                                ptier, pmult = KICK_SOFT, m_soft
                            elif pass_target_dist < 200.0 and (not is_bank_pass):
                                ptier, pmult = KICK_MEDIUM, m_med
                            elif pass_target_dist >= 380.0 and stam >= 0.58:
                                ptier, pmult = KICK_POWER, m_pow
                            else:
                                ptier, pmult = KICK_STANDARD, m_std
                        elif in_attack_corner:
                            ptier, pmult = KICK_MEDIUM, m_med
                        elif bx > 260.0 and opp_close < 75.0 and stam >= 0.52:
                            ptier, pmult = KICK_POWER, m_pow
                        else:
                            ptier, pmult = KICK_STANDARD, m_std

                        pimp = kick_impulse_for(pmult, stam)
                        vx_p = bvx + pimp * nx
                        vy_p = bvy + pimp * ny
                        v_mag_p = _hypot(vx_p, vy_p)
                        if v_mag_p > 0.9 and (not is_kick_own_goal_risk(bx, by, vx_p, vy_p, pitch_hw, pitch_hh, goal_hh)):
                            cos_align = (vx_p * aim_nx + vy_p * aim_ny) / v_mag_p
                            if in_attack_corner and cos_align > 0.80:
                                want_kick = True
                                kick_tier = ptier
                            elif want_pass and cos_align > (0.90 if is_bank_pass else 0.87):
                                want_kick = True
                                kick_tier = ptier
                            elif bx > 245.0 and cos_align > 0.91 and opp_close < 95.0:
                                want_kick = True
                                kick_tier = ptier
                            elif opp_close < 75.0 and cos_align > 0.80 and vx_p > 0.8:
                                want_kick = True
                                kick_tier = ptier
                            elif is_kickoff and cos_align > 0.82:
                                want_kick = True
                                kick_tier = ptier

            # =====================================================
            # ROLE 3: FIXO (RESTVERTEIDIGUNG & ANTI-BOARD SLOT GUARD)
            # =====================================================
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                if is_kickoff:
                    tx, ty = -235.0, 0.0
                    arrive_tau = 7.0
                elif f_tti <= 10 and f_tti <= best_opp_tti + 1 and bx < 180.0:
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 3.2
                    want_sprint = (stam > 0.55)
                elif we_have_control:
                    if desperate_chase and bx > 280.0:
                        tx = clamp(bx - 145.0, 260.0, 460.0)
                        ty = clamp(-by * 0.30, -88.0, 88.0)
                        arrive_tau = 5.0
                    elif chase_deficit and bx > 320.0:
                        tx = clamp(bx - 185.0, -pitch_hw + 150.0, 310.0)
                        ty = clamp(-by * 0.25, -110.0, 110.0)
                        arrive_tau = 6.0
                    else:
                        fixo_cap = 75.0 if protect_lead else 115.0
                        tx = clamp(bx - 215.0, -pitch_hw + 150.0, fixo_cap)
                        ty = clamp(by * 0.42, -135.0, 135.0)
                        if bx > 180.0 and danger_opp[0] < bx - 60.0 and danger_opp[0] < 160.0:
                            tx = min(tx, max(-pitch_hw + 145.0, danger_opp[0] - 34.0))
                            ty = ty * 0.55 + danger_opp[1] * 0.45
                        arrive_tau = 6.8
                        if stam < 0.92:
                            idle_deadband = 14.0
                else:
                    if bx < -240.0 and abs(by) > 160.0:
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
                    if (bx < -140.0 or danger_opp[0] < px - 15.0) and _hypot(tx - px, ty - py) > 65.0 and stam > 0.60:
                        want_sprint = True
                    elif bx > 60.0 and stam < 0.94:
                        idle_deadband = 14.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    ctier = KICK_POWER if (stam >= 0.55 and (bx < -240.0 or bx > 260.0)) else KICK_STANDARD
                    cimp = kick_impulse_for(m_pow if ctier == KICK_POWER else m_std, stam)
                    vx_a = bvx + cimp * nx
                    vy_a = bvy + cimp * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                        if (hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2) or vx_a > 0.95:
                            want_kick = True
                            kick_tier = ctier
                            if ctier == KICK_POWER and bx < -180.0:
                                mem.gk_launch_tick = tick
                                mem.gk_launch_target_slot = -1

            # =====================================================
            # ROLE 4 & 5: ALAS (POWER-CLEAR SPRINTERS, FLOTAR & BOX)
            # =====================================================
            else:
                is_top = (slot == ala_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                if is_kickoff:
                    if mem.our_kickoff:
                        is_burster = (lane_sign * mem.kickoff_sign > 0.0)
                        tx = 60.0 if is_burster else -55.0
                        ty = lane_sign * 145.0
                        arrive_tau = 4.6 if is_burster else 5.8
                        want_sprint = is_burster and (stam > 0.72)
                    else:
                        tx = -105.0
                        ty = lane_sign * 118.0
                        arrive_tau = 5.0
                elif w_tti <= 15 and w_tti <= best_opp_tti + 2 and bx > 100.0:
                    shot_y, _, _ = best_goal_shot(w_ix, w_iy, opps, opp_gk, pitch_hw, safe_goal_y, stam)
                    gx = pitch_hw - w_ix
                    gy = shot_y - w_iy
                    glen = max(1e-4, _hypot(gx, gy))
                    simp = kick_impulse_for(m_pow if stam >= 0.35 else m_std, stam)
                    snx, sny = velocity_compensated_kick_dir(gx / glen, gy / glen, w_ivx, w_ivy, simp)
                    tx = w_ix - snx * (pr + br * 0.65)
                    ty = w_iy - sny * (pr + br * 0.65)
                    arrive_tau = 2.6
                    want_sprint = (stam > 0.36)
                elif attack_shot_live:
                    # Dual-zone box crash: weak-side crashes far post, ball-side crashes penalty-spot spill!
                    if not ball_on_my_side:
                        tx = pitch_hw - 96.0
                        ty = lane_sign * 52.0
                    else:
                        tx = pitch_hw - 165.0
                        ty = lane_sign * 36.0
                    arrive_tau = 3.2
                    want_sprint = (stam > 0.58)
                elif power_clear_live:
                    # SIGNATURE NEUER POWER-CLEAR LONG-BALL 2v1 TRANSITION SPRINT!
                    end_x, end_y, _, _ = traj[-1]
                    if slot == mem.gk_launch_target_slot or ball_on_my_side:
                        tx = clamp(max(end_x, bx + 200.0), 40.0, pitch_hw - 78.0)
                        ty = clamp(end_y * 0.65 + lane_sign * 58.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                    else:
                        tx = clamp(max(end_x + 80.0, bx + 240.0), 120.0, pitch_hw - 84.0)
                        ty = lane_sign * 78.0
                    arrive_tau = 3.2
                    want_sprint = (stam > 0.62)
                elif we_have_control:
                    if not ball_on_my_side:
                        if bx > 140.0:
                            tx = clamp(bx + 210.0, 435.0, pitch_hw - 82.0)
                            ty = lane_sign * clamp(100.0 - max(0.0, (bx - 200.0) * 0.22), 45.0, 108.0)
                            arrive_tau = 3.6
                            if bx > 340.0 and stam > 0.78 and _hypot(tx - px, ty - py) > 75.0:
                                want_sprint = True
                        else:
                            tx = clamp(bx + 285.0, 10.0, pitch_hw - 92.0)
                            ty = lane_sign * 144.0
                            arrive_tau = 5.8
                            if stam < 0.90:
                                idle_deadband = 14.0
                    else:
                        if in_attack_corner:
                            tx = pitch_hw - 155.0
                            ty = -lane_sign * 24.0
                            arrive_tau = 4.8
                        elif bx > 385.0 and abs(by) > 108.0:
                            tx = clamp(bx - 95.0, 310.0, pitch_hw - 175.0)
                            ty = lane_sign * 56.0
                            arrive_tau = 5.2
                        else:
                            tx = clamp(bx + 90.0, -205.0, pitch_hw - 150.0)
                            ty = lane_sign * 190.0
                            arrive_tau = 6.2
                            if stam < 0.90:
                                idle_deadband = 14.0
                else:
                    if ball_on_my_side:
                        if trap_active or in_gegenpress:
                            trap_max_x = 260.0 if (trap_active and rest_def_intact and not protect_lead) else 210.0
                            tx = clamp(bx - 52.0, -pitch_hw + 165.0, trap_max_x)
                            ty = clamp(by - lane_sign * 42.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                            arrive_tau = 4.2
                        else:
                            tx = clamp(bx - 110.0, -pitch_hw + 185.0, 225.0)
                            ty = clamp(by * 0.74 + lane_sign * 38.0, -pitch_hh + 52.0, pitch_hh - 52.0)
                            arrive_tau = 6.0
                            if stam < 0.88:
                                idle_deadband = 13.0
                    else:
                        tx = clamp(bx - 102.0, -pitch_hw + 185.0, 230.0)
                        ty = lane_sign * (82.0 if protect_lead else 86.0)
                        far_post_urgent = False
                        for ox, oy, _, _, _ in opps:
                            if oy * lane_sign > 12.0:
                                # True Segundo Palo far-post lock when ball is in our defensive half!
                                if bx < -80.0 and ox < -175.0:
                                    tx = min(tx, max(-pitch_hw + 125.0, ox - 26.0))
                                    ty = ty * 0.35 + oy * 0.65
                                    if ox < -310.0:
                                        far_post_urgent = True
                                    break
                                elif ox < bx - 25.0 and ox < 180.0:
                                    tx = min(tx, max(-pitch_hw + 160.0, ox - 24.0))
                                    ty = ty * 0.45 + oy * 0.55
                                    break
                        arrive_tau = 4.6 if far_post_urgent else 5.8
                        if far_post_urgent and _hypot(tx - px, ty - py) > 58.0 and stam > 0.58:
                            want_sprint = True
                        elif stam < 0.92 and bx > -60.0:
                            idle_deadband = 15.0

                # One-timer POWER finish, SOFT/MEDIUM cross-box layoff, or POWER counter clear
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball

                    # 1. POWER one-timer finish!
                    stier = KICK_POWER if stam >= 0.35 else KICK_STANDARD
                    simp = kick_impulse_for(m_pow if stier == KICK_POWER else m_std, stam)
                    vx_s = bvx + simp * nx
                    vy_s = bvy + simp * ny
                    if not is_kick_own_goal_risk(bx, by, vx_s, vy_s, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, t_goal = ray_crosses_x(bx, by, vx_s, vy_s, pitch_hw, pitch_hh, br, 68)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_s > 1.15 and t_goal <= 65:
                            want_kick = True
                            kick_tier = stier

                    # 2. Defensive counter-clear
                    if not want_kick and bx < -120.0:
                        ctier = KICK_POWER if (stam >= 0.55 and bx < -260.0) else KICK_STANDARD
                        cimp = kick_impulse_for(m_pow if ctier == KICK_POWER else m_std, stam)
                        vx_c = bvx + cimp * nx
                        vy_c = bvy + cimp * ny
                        if (not is_kick_own_goal_risk(bx, by, vx_c, vy_c, pitch_hw, pitch_hh, goal_hh)) and vx_c > 1.35:
                            want_kick = True
                            kick_tier = ctier

                    # 3. Crisp SOFT/MEDIUM one-touch cross-box square layoff / 1-2 box combination!
                    if not want_kick and bx > 265.0 and abs(by) > 52.0:
                        for oi in outfield:
                            if oi == slot:
                                continue
                            omx, omy = mates[oi][0], mates[oi][1]
                            if omx > 345.0 and abs(omy) < goal_hh + 42.0 and abs(omy - by) > 55.0:
                                ldx = omx - bx
                                ldy = omy - by
                                ld = max(1e-4, _hypot(ldx, ldy))
                                ltier = KICK_SOFT if ld < 105.0 else (KICK_MEDIUM if ld < 205.0 else KICK_STANDARD)
                                lmult = m_soft if ltier == KICK_SOFT else (m_med if ltier == KICK_MEDIUM else m_std)
                                limp = kick_impulse_for(lmult, stam)
                                vx_l = bvx + limp * nx
                                vy_l = bvy + limp * ny
                                vm = _hypot(vx_l, vy_l)
                                if vm > 0.9 and (not is_kick_own_goal_risk(bx, by, vx_l, vy_l, pitch_hw, pitch_hh, goal_hh)):
                                    if (vx_l * ldx + vy_l * ldy) / (vm * ld) > 0.86:
                                        if lane_blocked_score(bx, by, omx, omy, opps, 20.0) < 0.48:
                                            want_kick = True
                                            kick_tier = ltier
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
                        sd = _sqrt(sd2)
                        push = (min_sep - sd) * 1.1
                        sep_x += (sdx / sd) * push
                        sep_y += (sdy / sd) * push
                tx += sep_x
                ty += sep_y

            bits = steer_to_point(
                px, py, pvx, pvy, tx, ty,
                arrive_tau=arrive_tau,
                stamina=stam,
                want_sprint=(want_sprint and not want_kick),
                idle_deadband=idle_deadband,
                sprint_mult=sprint_mult,
            )
            if want_kick:
                bits = (bits & ~SPRINT) | KICK | kick_tier

            if team == 1:
                bits = mirror_bits_x(bits)

            out[slot] = bits

        return out


def main() -> None:
    bot = NeuerKraftBot()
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
