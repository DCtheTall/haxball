#!/usr/bin/env python3
"""
Gegenblitz 03 (team_03, tournament_v3) — Pure Heuristic 5v5 HaxBall Bot (`huge`, `--stamina-kick`).

Tactical Identity:
  Klopp / Hansi Flick High-Octane Gegenpress Wave Rotation & Stamina-Aware Variable-Power Attack
  1. Stamina-Aware Gegenpress Wave Rotation:
     - Tracks possession-loss windows (`gegenpress_active`) and per-player stamina (`p["stamina"]`).
     - Rotates fresh pressers (`SPRINT=32`, 1.35x accel) into Wave 1/Wave 2 pressing bursts while
       fatigued teammates drop into Rest-Defense (`Fixo`) and bank fast idle recovery (+0.0055/tick).
     - Exploits fatigued opponents (`opp_stamina < 0.45`) with >2x sprint acceleration advantage.
  2. 4-Tier Variable Kick Power Mastery (`SOFT=64`, `MEDIUM=128`, `STANDARD=0`, `POWER=192`):
     - `POWER (192, 1.30x)` for velocity-stacked unsaveable rockets, one-timer finishes, booming
       lane-aware relief clearances, and high-energy sideline wall-banks.
     - `MEDIUM (128, 0.70x)` for crisp progressive passes, switches, and controlled kickoffs.
     - `SOFT (64, 0.40x)` for Flick's third-man layoffs, short corner cutbacks, and low-cost traps.
     - Exact tier-impulse velocity-compensated aiming (`velocity_compensated_kick_dir`).
  3. Ironclad Rest-Defense & Anti-Pin-In Clearances:
     - Stamina-conserving 62-tick angle-bisector Portero (sprints on shot threats, idles on bisector).
     - Lane-aware 3-corridor relief clearances for GK, Fixo, and pressured Primary.
     - Aggregate-aware game management (anti-spiral when down 0-1, lock down when leading late).

Pure Python 3 stdlib only. Symmetric for Red (team=0) and Blue (team=1).
Implements batched NDJSON stdio protocol (`init`, `reset_matches`, `step_batch`, `shutdown`).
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

# 2-bit Kick Power Tiers (OR with KICK)
KICK_STANDARD = 0 << 6  # 1.00x impulse, 0.12 stamina
KICK_SOFT = 1 << 6      # 0.40x impulse, 0.04 stamina
KICK_MEDIUM = 2 << 6    # 0.70x impulse, 0.08 stamina
KICK_POWER = 3 << 6     # 1.30x impulse, 0.22 stamina

TIER_MULT_STANDARD = 1.00
TIER_MULT_SOFT = 0.40
TIER_MULT_MEDIUM = 0.70
TIER_MULT_POWER = 1.30

# HaxBall `huge` + `--stamina-kick` physics constants
PLAYER_ACCEL = 0.1
PLAYER_DAMPING = 0.96
BALL_DAMPING = 0.99
BALL_WALL_RESTITUTION = 0.5
KICK_STRENGTH = 5.0
GOALPOST_RADIUS = 8.0
SPRINT_ACCEL_MULT = 1.35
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

# Precomputed player kinematic tables for t = 0..65 ticks (unit accel_mult = 1.0)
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
_log = math.log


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


def eff_kick_impulse(tier_mult: float, stamina: float) -> float:
    return KICK_STRENGTH * tier_mult * (0.70 + 0.30 * stamina)


def steer_to_point(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    arrive_tau: float = 8.0,
    eff_accel: float = PLAYER_ACCEL,
    idle_radius: float = 1.3,
    _dirs=MOVE_DIRS,
    _damp: float = PLAYER_DAMPING,
    _sqrt=_sqrt,
) -> int:
    """Physics-exact 8-way PD steering controller with stamina-aware idle recovery deadzone."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    v2 = pvx * pvx + pvy * pvy
    if d2 <= idle_radius * idle_radius and (v2 < 0.04 or (idle_radius > 5.0 and v2 < 0.25)):
        return NONE

    max_speed = (eff_accel / (1.0 - _damp)) * 0.992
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
        nvx = (pvx + ax * eff_accel) * _damp
        nvy = (pvy + ay * eff_accel) * _damp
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
    _bdamp: float = BALL_DAMPING,
    _rest: float = BALL_WALL_RESTITUTION,
) -> list[tuple[float, float, float, float]]:
    """Simulate ball forward with exact damping and 0.5-restitution wall bounces."""
    traj: list[tuple[float, float, float, float]] = [(bx, by, bvx, bvy)]
    x, y, vx, vy = bx, by, bvx, bvy
    max_x = pitch_hw - br
    max_y = pitch_hh - br
    goal_open_y = goal_hh - br * 0.5
    append = traj.append
    for _ in range(ticks):
        x += vx
        y += vy
        vx *= _bdamp
        vy *= _bdamp

        if y > max_y:
            y = max_y - (y - max_y) * _rest
            vy = -abs(vy) * _rest
        elif y < -max_y:
            y = -max_y + (-max_y - y) * _rest
            vy = abs(vy) * _rest

        if abs(y) > goal_open_y:
            if x > max_x:
                x = max_x - (x - max_x) * _rest
                vx = -abs(vx) * _rest
            elif x < -max_x:
                x = -max_x + (-max_x - x) * _rest
                vx = abs(vx) * _rest

        append((x, y, vx, vy))
    return traj


def compute_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    traj: list[tuple[float, float, float, float]],
    reach_bonus: float = 26.0,
    accel_mult: float = 1.0,
    _drift=DRIFT_FACTOR,
    _reach=REACH_RADIUS,
    _hypot=_hypot,
) -> tuple[int, float, float, float, float]:
    """Stamina- & sprint-aware earliest tick t where player can reach traj[t]."""
    n = len(traj)
    b0x, b0y, b0vx, b0vy = traj[0]
    dx0 = b0x - px
    dy0 = b0y - py
    if dx0 * dx0 + dy0 * dy0 <= reach_bonus * reach_bonus:
        return 0, b0x, b0y, b0vx, b0vy

    for t in range(2, n, 2):
        bx, by, bvx, bvy = traj[t]
        df = _drift[t]
        ex = bx - (px + pvx * df)
        ey = by - (py + pvy * df)
        r = _reach[t] * accel_mult + reach_bonus
        if ex * ex + ey * ey <= r * r:
            tm = t - 1
            bmx, bmy, bmvx, bmvy = traj[tm]
            dfm = _drift[tm]
            emx = bmx - (px + pvx * dfm)
            emy = bmy - (py + pvy * dfm)
            rm = _reach[tm] * accel_mult + reach_bonus
            if emx * emx + emy * emy <= rm * rm:
                return tm, bmx, bmy, bmvx, bmvy
            return t, bx, by, bvx, bvy

    last_x, last_y, last_vx, last_vy = traj[-1]
    dist = _hypot(last_x - px, last_y - py)
    est = int(dist / max(1.2, 2.25 * accel_mult)) + 4
    return (n if n > est else est), last_x, last_y, last_vx, last_vy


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
    if hits and abs(y_cross) <= goal_hh + 44.0:
        return True
    if bx < -pitch_hw + 250.0 and vx_after < -0.9 and abs(by) < goal_hh + 85.0:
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
    """Fast inlined blockage score (0.0 = clear, >=1.0 = blocked)."""
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 1e-6:
        return 0.0
    inv_ab = 1.0 / ab_len_sq
    block = 0.0
    for ox, oy, ovx, ovy, _ in opps:
        pox = ox + ovx * 4.4
        poy = oy + ovy * 4.4
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_ab
        if 0.04 < t < 0.98:
            dx = pox - (ax + abx * t)
            dy = poy - (ay + aby * t)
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
    """Compute unit kick normal u so (bvel + kick_imp * u) aligns with (aim_nx, aim_ny)."""
    eff_k = max(1.5, kick_imp)
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny

    u_perp_x = -v_perp_x / eff_k
    u_perp_y = -v_perp_y / eff_k
    u_perp_mag = _hypot(u_perp_x, u_perp_y)
    if u_perp_mag > 0.72:
        scale = 0.72 / u_perp_mag
        u_perp_x *= scale
        u_perp_y *= scale
        u_perp_mag = 0.72

    u_par = _sqrt(max(0.01, 1.0 - u_perp_mag * u_perp_mag))
    ux = u_par * aim_nx + u_perp_x
    uy = u_par * aim_ny + u_perp_y
    ul = max(1e-6, _hypot(ux, uy))
    return ux / ul, uy / ul


def best_goal_aim(
    bx: float,
    by: float,
    bvx: float,
    opps: list[tuple[float, float, float, float, float]],
    opp_gk: tuple[float, float, float, float, float],
    pitch_hw: float,
    aim_corner_y: float,
    shot_imp: float,
) -> tuple[float, float, float, bool]:
    """Scan 5 targets across opponent goal mouth with exact damped flight-time & stamina-aware GK reach."""
    gx = pitch_hw
    dist = max(25.0, gx - bx)
    v_est = clamp(shot_imp + max(0.0, bvx * 0.72), 4.2, 9.6)
    ratio = dist / (100.0 * v_est)
    if ratio < 0.92:
        t_flight = int(-_log(1.0 - ratio) * 100.0)
    else:
        t_flight = 120
    t_flight = max(3, min(120, t_flight))

    gk_stam = opp_gk[4]
    gk_accel_mult = (0.65 + 0.35 * gk_stam) * (1.22 if gk_stam > 0.25 else 1.0)
    t_drift = min(t_flight, 14)
    gk_y_pred = clamp(opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[t_drift], -aim_corner_y, aim_corner_y)
    if t_flight <= MAX_PRED_TICKS:
        gk_reach = REACH_RADIUS[t_flight] * gk_accel_mult * 0.80 + 21.0
    else:
        gk_reach = (
            REACH_RADIUS[MAX_PRED_TICKS] * gk_accel_mult * 0.80
            + (t_flight - MAX_PRED_TICKS) * (2.1 * gk_accel_mult)
            + 21.0
        )

    c_mid = aim_corner_y * 0.54
    cands = (-aim_corner_y, -c_mid, 0.0, c_mid, aim_corner_y)

    best_y = 0.0
    best_score = -1e9
    best_block = 99.0
    best_gk_gap = 0.0
    best_unsaveable = False

    gk_vy = opp_gk[3]
    for cy in cands:
        blk = lane_blocked_score(bx, by, gx, cy, opps, 22.5)
        gk_gap = abs(cy - gk_y_pred)
        unsaveable = (gk_gap > gk_reach) and (blk < 0.35)
        frac = abs(cy) / max(1.0, aim_corner_y)
        wrong_foot = 0.38 if (abs(gk_vy) > 0.55 and cy * gk_vy < 0.0) else 0.0
        score = (
            min(gk_gap, 148.0) * 0.025
            - blk * 2.25
            + frac * 0.30
            + wrong_foot
            + (2.3 if unsaveable else 0.0)
        )
        if score > best_score:
            best_score = score
            best_y = cy
            best_block = blk
            best_gk_gap = gk_gap
            best_unsaveable = unsaveable
    return best_y, best_block, best_gk_gap, best_unsaveable


def find_bank_pass_point(
    bx: float,
    by: float,
    tx: float,
    ty: float,
    opps: list[tuple[float, float, float, float, float]],
    pitch_hh: float,
    br: float,
) -> tuple[float, float, float] | None:
    """1-bounce indoor wall bank pass off top/bottom wall accounting for 0.5 restitution."""
    max_y = pitch_hh - br
    best = None
    best_blk = 0.46

    for wall_y in (-max_y, max_y):
        d1 = abs(wall_y - by)
        d2 = abs(wall_y - ty)
        if d1 < 22.0 or d2 < 22.0 or (d1 + d2) > 440.0:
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


def best_relief_lane(
    bx: float,
    by: float,
    opps: list[tuple[float, float, float, float, float]],
    pitch_hh: float,
) -> tuple[float, float]:
    """Evaluate 3 escape corridors (top flank, mid-channel, bottom flank) to break deep pin-ins."""
    tx = bx + 420.0
    cands = (
        clamp(-pitch_hh + 62.0, -pitch_hh + 45.0, -140.0),
        clamp(by * 0.35, -90.0, 90.0),
        clamp(pitch_hh - 62.0, 140.0, pitch_hh - 45.0),
    )
    best_y = cands[0]
    best_cost = 1e9
    for cy in cands:
        blk = lane_blocked_score(bx, by, tx, cy, opps, 25.0)
        # Prefer flanks slightly over clearing straight down the middle
        center_pen = 0.22 if abs(cy) < 110.0 else 0.0
        cost = blk + center_pen
        if cost < best_cost:
            best_cost = cost
            best_y = cy
    return tx, best_y


def gk_angle_bisector_pos(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    pitch_hw: float,
    goal_hh: float,
    protect_lead: bool = False,
) -> tuple[float, float]:
    """Futsal Portero angle-bisector position cutting the shooting triangle with anti-rocket depth."""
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
        depth = clamp(20.0 + (ball_dist - 110.0) * 0.072, 18.0, 46.0)
    else:
        max_mid_depth = 58.0 if protect_lead else 68.0
        depth = clamp(27.0 + (ball_dist - 240.0) * 0.050, 23.0, max_mid_depth)

    if bvx < -1.7:
        depth = max(18.0, depth - 10.0)

    target_x = -pitch_hw + depth
    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    target_y = clamp(target_y + bvy * 4.8, -goal_hh + 15.5, goal_hh - 15.5)
    return target_x, target_y


class MatchMemory:
    __slots__ = (
        "gk_slot",
        "primary_slot",
        "fixo_slot",
        "last_tick",
        "prev_control",
        "lost_control_tick",
        "opp_gk_avg_depth",
    )

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.fixo_slot: int = 2
        self.last_tick: int = -1
        self.prev_control: bool = False
        self.lost_control_tick: int = -999
        self.opp_gk_avg_depth: float = 45.0


class GegenblitzBot:
    def __init__(self) -> None:
        self.team: int = 0
        self.team_size: int = 5
        self.pitch_hw: float = 750.0
        self.pitch_hh: float = 320.0
        self.goal_hh: float = 105.0
        self.kick_margin: float = 4.0
        self.stamina_enabled: bool = True
        self.memories: dict[int, MatchMemory] = {}

    def on_init(self, msg: dict) -> dict:
        self.team = int(msg["team"])
        self.team_size = int(msg["teamSize"])
        self.pitch_hw = float(msg["pitchHalfWidth"])
        self.pitch_hh = float(msg.get("pitchHalfHeight", 320.0))
        self.goal_hh = float(msg["goalHalfHeight"])
        self.kick_margin = float(msg["kickMargin"])
        self.stamina_enabled = bool(msg.get("staminaKickEnabled", True))
        self.memories.clear()
        return {"type": "ready", "teamName": "Gegenblitz 03"}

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

        # Scoreline & clock-aware aggregate-safe game management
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

        protect_lead = (score_diff >= 1) and (tick > 4800)
        chase_deficit = (score_diff <= -1) and (tick > 9000)

        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy
        bspeed = _hypot(bvx, bvy)

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.2  # ~85.8
        aim_corner_y = safe_goal_y - 6.0  # ~79.8 (post-safe corner target)

        players = state["players"]
        own_base = 0 if team == 0 else team_size
        opp_base = team_size if team == 0 else 0

        # mates: (x, y, vx, vy, radius, kick_cd, stamina)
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

        # Stamina-aware TTI computation (calibrated for 0.75-1.00 micro-burst band)
        mate_tti = []
        for m in mates:
            st = m[6]
            am = (0.65 + 0.35 * st) * (1.07 if st > 0.74 else 1.0)
            mate_tti.append(compute_tti(m[0], m[1], m[2], m[3], traj, m[4] + br + 2.0, am))

        opp_tti = []
        for o in opps:
            st = o[4]
            am = (0.65 + 0.35 * st) * (1.05 if st > 0.74 else 1.0)
            opp_tti.append(compute_tti(o[0], o[1], o[2], o[3], traj, 15.0 + br + 2.0, am))

        best_opp_tti = min((t[0] for t in opp_tti), default=99)
        best_mate_tti = min((t[0] for t in mate_tti), default=99)
        we_have_control = best_mate_tti <= best_opp_tti + 2

        # Track Gegenpress window (immediate counter-press upon losing possession!)
        if mem.prev_control and (not we_have_control) and bx > -160.0:
            mem.lost_control_tick = tick
        mem.prev_control = we_have_control
        gegenpress_active = (not we_have_control) and ((tick - mem.lost_control_tick) <= 210) and (bx > -200.0)

        opp_gk = min(opps, key=lambda o: (o[0] - pitch_hw) ** 2 + o[1] ** 2)
        opp_gk_depth = pitch_hw - opp_gk[0]
        mem.opp_gk_avg_depth = mem.opp_gk_avg_depth * 0.992 + opp_gk_depth * 0.008
        sweeper_thresh = 108.0 if mem.opp_gk_avg_depth > 82.0 else 128.0
        opp_gk_off_line = opp_gk_depth > sweeper_thresh

        danger_opp = min(opps, key=lambda o: o[0] + abs(o[1]) * 0.25)

        # Closest opponent to ball & their stamina (to punish fatigued defenders!)
        closest_opp_dist = 999.0
        closest_opp_stam = 1.0
        for ox, oy, _, _, ost in opps:
            d = _hypot(ox - bx, oy - by)
            if d < closest_opp_dist:
                closest_opp_dist = d
                closest_opp_stam = ost
        opp_ball_dist = closest_opp_dist

        # Exact trajectory check for incoming shot threat on our goal
        shot_threat = False
        shot_t = 99
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= -pitch_hw + 38.0 and tvx_b < -0.15 and abs(ty_b) <= goal_hh + 34.0:
                shot_threat = True
                shot_t = t
                break

        attack_shot_live = (bvx > 1.55) and (bx > 130.0) and (abs(by) < goal_hh + 145.0)
        is_kickoff = (abs(bx) < 1.5 and abs(by) < 1.5 and bspeed < 0.1)
        kickoff_side = -1.0 if ((match_id + tick // 300) % 2 == 0) else 1.0
        in_attack_corner = (bx > pitch_hw - 185.0) and (abs(by) > goal_hh + 8.0)

        # =========================================================
        # STAMINA-AWARE GEGENPRESS WAVE ROLE ASSIGNMENT
        # =========================================================
        best_gk = 0
        best_gk_score = 1e18
        for i in range(team_size):
            mx, my = mates[i][0], mates[i][1]
            sc = _hypot(mx - (-pitch_hw + 35.0), my * 1.15)
            if i == mem.gk_slot:
                sc -= 165.0
            if sc < best_gk_score:
                best_gk_score = sc
                best_gk = i
        mem.gk_slot = best_gk

        outfield = [i for i in range(team_size) if i != best_gk]

        # Wave 1 Primary Hunter: blends TTI, goal-side positioning, and smooth 0.72+ STAMINA WAVE ROTATION
        best_prim = outfield[0] if outfield else 0
        best_prim_score = 1e18
        prim_curr_stam = mates[mem.primary_slot][6] if mem.primary_slot in outfield else 1.0
        if we_have_control and bvx > 1.8 and bx > 80.0:
            prim_hyst = 1.4
        elif (not we_have_control) and prim_curr_stam < 0.72:
            # Wave handoff when current presser dips below elite micro-burst stamina band
            prim_hyst = 1.1
        else:
            prim_hyst = 2.6

        stam_weight = 3.2 if gegenpress_active else (2.4 if not we_have_control else 1.0)
        for i in outfield:
            tti = mate_tti[i][0]
            mx = mates[i][0]
            st = mates[i][6]
            wrong_side_pen = 3.6 if mx > bx + 20.0 else 0.0
            stam_pen = (1.0 - st) * stam_weight
            sc = float(tti) + wrong_side_pen + stam_pen
            if i == mem.primary_slot:
                sc -= prim_hyst
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        # Fixo Rest-Defense Anchor: gently favors fatigued teammates so they recover in rest-defense
        fixo_slot = -1
        if others:
            fixo_anchor_x = clamp(bx - 222.0, -pitch_hw + 145.0, 95.0)
            fixo_anchor_y = clamp(by * 0.42, -120.0, 120.0)
            best_f_sc = 1e18
            for i in others:
                fsc = _hypot(mates[i][0] - fixo_anchor_x, mates[i][1] - fixo_anchor_y)
                if bx > -220.0:
                    fsc -= (1.0 - mates[i][6]) * 28.0
                if i == mem.fixo_slot:
                    fsc -= 38.0
                if fsc < best_f_sc:
                    best_f_sc = fsc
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

        trap_active = (
            (not we_have_control)
            and (bx < 150.0)
            and (bx > -pitch_hw + 155.0)
            and (abs(by) > 150.0)
            and (opp_ball_dist < 60.0)
        )
        prim_beaten = mates[best_prim][0] > bx + 28.0

        # Detect unmarked far-post (segundo palo) runner when defending our half
        far_post_threat = None
        if (not we_have_control) and bx < -50.0:
            best_tx = -110.0
            for ox, oy, ovx, ovy, _ in opps:
                if ox < best_tx and _hypot(ox - bx, oy - by) > 75.0:
                    if (oy * by <= 0.0) or abs(oy) < goal_hh + 30.0:
                        best_tx = ox
                        far_post_threat = (ox, oy, ovx, ovy)

        # Count teammates ready in the box for rebound-crashing shots
        mates_in_box = 0
        for i in outfield:
            if i != best_prim and mates[i][0] > 470.0 and abs(mates[i][1]) < 160.0:
                mates_in_box += 1

        # =========================================================
        # FLICK PASS / THIRD-MAN LAYOFF / SWITCH / WALL-BANK FINDER
        # =========================================================
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        best_pass_val = 0.0
        best_pass_dist = 200.0
        cross_box_tapin = False
        is_bank_pass = False

        if bx > -pitch_hw * 0.72:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _, mstam = mates[i]
                min_dx = -180.0 if in_attack_corner else (-40.0 if bx > 460.0 else (-20.0 if bx > 330.0 else 45.0))
                if mx < bx + min_dx:
                    continue
                raw_dist = _hypot(mx - bx, my - by)
                if raw_dist < 80.0 or raw_dist > 640.0:
                    continue

                # Calibrate lead time to actual kick-tier speed so SOFT/MEDIUM passes hit receivers in stride!
                if (in_attack_corner or bx > 350.0) and raw_dist < 165.0:
                    pass_spd_est = 2.5
                elif raw_dist < 260.0:
                    pass_spd_est = 3.6
                else:
                    pass_spd_est = 4.7
                t_lead = clamp(raw_dist / pass_spd_est, 3.0, 16.5)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 32.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 32.0, pitch_hh - 32.0)

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps, 22.5)
                used_bank = False
                aim_pt = (lead_x, lead_y)

                if blk >= 0.54:
                    bank = find_bank_pass_point(bx, by, lead_x, lead_y, opps, pitch_hh, br)
                    if bank is not None and raw_dist < 480.0 and lead_x > bx + 65.0:
                        aim_pt = (bank[0], bank[1])
                        blk = bank[2] + 0.14
                        used_bank = True
                    else:
                        continue

                gb1 = lane_blocked_score(lead_x, lead_y, pitch_hw, -aim_corner_y, opps, 22.5)
                gb2 = lane_blocked_score(lead_x, lead_y, pitch_hw, aim_corner_y, opps, 22.5)
                min_gblk = gb1 if gb1 < gb2 else gb2

                recv_space = min((_hypot(ox - lead_x, oy - lead_y) for ox, oy, _, _, _ in opps), default=300.0)
                space_bonus = min(recv_space, 150.0) * 0.0095
                # Slight bonus for passing to a fresher teammate who can sprint/power-shoot!
                fresh_bonus = (mstam - 0.5) * 0.35

                val = (lead_x - bx) * 0.012 - blk * 2.35 - min_gblk * 0.95 + space_bonus + fresh_bonus
                is_tapin = False

                if not used_bank:
                    if in_attack_corner and lead_x > pitch_hw - 290.0 and abs(lead_y) < goal_hh + 40.0:
                        val += 4.5
                        is_tapin = True
                    elif (
                        lead_x > 335.0
                        and abs(lead_y) < goal_hh + 40.0
                        and abs(lead_y - opp_gk[1]) > 54.0
                    ):
                        val += 3.7 + (1.6 if opp_gk_off_line else 0.0)
                        is_tapin = True
                    elif (
                        bx > 450.0
                        and abs(by) > 95.0
                        and lead_x > 360.0
                        and abs(lead_y) < 75.0
                        and min_gblk < 0.45
                    ):
                        val += 3.3
                        is_tapin = True
                    elif lead_x > 300.0 and abs(lead_y) < goal_hh + 55.0:
                        val += 1.65
                else:
                    val += 0.30

                # Vertical fast-break counter switch
                if bx < 130.0 and lead_x > bx + 155.0 and recv_space > 80.0 and blk < 0.38:
                    val += 1.55
                # Diagonal switch across press
                if bx < 240.0 and (lead_y * by < -1800.0) and recv_space > 85.0 and lead_x > bx + 55.0:
                    val += 1.25
                # Attacking-third accordion switch
                if (
                    bx >= 200.0
                    and (lead_y * by < -1600.0)
                    and abs(lead_y - by) > 125.0
                    and blk < 0.40
                    and recv_space > 68.0
                ):
                    val += 1.15

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = aim_pt
                    best_pass_dist = raw_dist
                    cross_box_tapin = is_tapin
                    is_bank_pass = used_bank

        # =========================================================
        # COMPUTE ACTIONS PER PLAYER (STAMINA + SPRINT + 4-TIER KICK)
        # =========================================================
        out: list[int] = [NONE] * team_size

        for slot in range(team_size):
            px, py, pvx, pvy, pr, kick_cd, pstam = mates[slot]
            kick_range = pr + br + kick_margin
            dx_ball = bx - px
            dy_ball = by - py
            dist_ball = _hypot(dx_ball, dy_ball)
            can_kick = (dist_ball <= kick_range) and (kick_cd == 0)

            tx, ty = px, py
            arrive_tau = 8.0
            idle_radius = 1.5
            want_sprint = False
            want_kick = False
            kick_tier = KICK_STANDARD

            # =====================================================
            # ROLE 1: PORTERO (STAMINA-CONSERVING ANGLE-BISECTOR GK)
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
                    arrive_tau = 2.4
                    # SPRINT to beat POWER (192) rockets!
                    if pstam > 0.10 and _hypot(tx - px, ty - py) > 8.0:
                        want_sprint = True
                elif in_box and gk_is_fastest and bx < -pitch_hw + 185.0:
                    if opp_ball_dist >= 60.0:
                        rel_x, rel_y = best_relief_lane(gk_ix, gk_iy, opps, pitch_hh)
                        dgx = rel_x - gk_ix
                        dgy = rel_y - gk_iy
                        dgl = max(1e-4, _hypot(dgx, dgy))
                        tx = gk_ix - (dgx / dgl) * 14.0
                        ty = gk_iy - (dgy / dgl) * 14.0
                    else:
                        tx = gk_ix - 12.0
                        ty = gk_iy
                    arrive_tau = 2.8
                    if pstam > 0.65 and opp_ball_dist < 95.0:
                        want_sprint = True
                else:
                    tx, ty = gk_angle_bisector_pos(bx, by, bvx, bvy, pitch_hw, goal_hh, protect_lead)
                    arrive_tau = 5.4
                    # Tight idle-recovery deadzone when ball is far so GK stays at ~1.0 stamina!
                    if bx > -80.0 and pstam < 0.94:
                        idle_radius = 6.5

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    # Use POWER clear when fresh (>= 0.78) to boom past opposing press!
                    use_pwr = pstam >= 0.78
                    t_mult = TIER_MULT_POWER if use_pwr else TIER_MULT_STANDARD
                    imp = eff_kick_impulse(t_mult, pstam)
                    vx_a = bvx + imp * nx
                    vy_a = bvy + imp * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.85:
                        want_kick = True
                        kick_tier = KICK_POWER if use_pwr else KICK_STANDARD

            # =====================================================
            # ROLE 2: PRIMARY (WAVE-1 GEGENPRESSER / POWER FINISHER)
            # =====================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = opp_ball_dist
                contested_race = best_opp_tti <= p_tti + 5
                high_urgency = (opp_close < 58.0) or (best_opp_tti <= p_tti + 3)

                in_def_danger = (bx < -pitch_hw * 0.42) and (best_opp_tti <= p_tti + 10)
                in_shoot_zone = (
                    ((bx > 155.0) or (opp_gk_off_line and bx > -10.0))
                    and (abs(by) < goal_hh + 165.0)
                    and (not in_attack_corner)
                )

                # Compute expected shot impulse (POWER if stamina >= 0.52, else STANDARD)
                shot_tier = KICK_POWER if pstam >= 0.52 else KICK_STANDARD
                shot_mult = TIER_MULT_POWER if shot_tier == KICK_POWER else TIER_MULT_STANDARD
                shot_imp = eff_kick_impulse(shot_mult, pstam)

                shot_y, shot_blk, shot_gk_gap, shot_unsaveable = best_goal_aim(
                    ix, iy, ivx, opps, opp_gk, pitch_hw, aim_corner_y, shot_imp
                )

                want_pass = False
                planned_tier = shot_tier
                planned_imp = shot_imp

                if is_kickoff:
                    aim_x, aim_y = pitch_hw * 0.68, kickoff_side * 98.0
                    planned_tier = KICK_STANDARD
                    planned_imp = eff_kick_impulse(TIER_MULT_STANDARD, pstam)
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 95.0:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    else:
                        aim_x, aim_y = best_relief_lane(ix, iy, opps, pitch_hh)
                        planned_tier = KICK_STANDARD
                        planned_imp = eff_kick_impulse(TIER_MULT_STANDARD, pstam)
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    else:
                        cut_x = pitch_hw - 125.0
                        cut_y = -34.0 if by > 0.0 else 34.0
                        if lane_blocked_score(ix, iy, cut_x, cut_y, opps, 21.0) > 0.55:
                            aim_x = pitch_hw - br
                            aim_y = (goal_hh + 26.0) if by > 0.0 else -(goal_hh + 26.0)
                            planned_tier = KICK_STANDARD
                            planned_imp = eff_kick_impulse(TIER_MULT_STANDARD, pstam)
                        else:
                            aim_x, aim_y = cut_x, cut_y
                            planned_tier = KICK_MEDIUM
                            planned_imp = eff_kick_impulse(TIER_MULT_MEDIUM, pstam)
                elif in_shoot_zone:
                    aim_x, aim_y = pitch_hw, shot_y
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and abs(by) > 48.0
                        and (not shot_unsaveable)
                        and not (bx > 525.0 and shot_blk < 0.28)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    elif (
                        (not shot_unsaveable)
                        and shot_blk > 0.52
                        and pass_target_slot != -1
                        and best_pass_val > 1.15
                        and not (mates_in_box >= 1 and bx > 460.0 and shot_blk < 0.78)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                elif pass_target_slot != -1 and bx > -330.0 and (
                    opp_close < 130.0 or best_pass_val > 1.55 or is_bank_pass
                ):
                    aim_x, aim_y = pass_target_pt
                    want_pass = True
                elif 100.0 < bx < 525.0 and shot_blk > 0.38 and opp_close > 65.0:
                    # Half-Space Carry/Drag into open lane
                    top_blk = lane_blocked_score(ix, iy, min(pitch_hw - 110.0, ix + 240.0), -145.0, opps, 26.0)
                    bot_blk = lane_blocked_score(ix, iy, min(pitch_hw - 110.0, ix + 240.0), 145.0, opps, 26.0)
                    hs_sign = -1.0 if top_blk <= bot_blk else 1.0
                    aim_x = min(pitch_hw - 95.0, ix + 250.0)
                    aim_y = hs_sign * 145.0
                else:
                    aim_x, aim_y = pitch_hw, shot_y * 0.58

                # Select optimal 4-tier kick power for passes (saves stamina vs v2!)
                if want_pass:
                    if is_bank_pass and pstam >= 0.76:
                        planned_tier = KICK_POWER
                    elif (in_attack_corner or cross_box_tapin) and best_pass_dist < 165.0:
                        # Flick SOFT third-man layoff / short corner cutback (0.40x, 0.04 stam!)
                        planned_tier = KICK_SOFT
                    elif best_pass_dist < 260.0:
                        # Crisp MEDIUM pass (0.70x, 0.08 stam — saves stamina vs STANDARD!)
                        planned_tier = KICK_MEDIUM
                    else:
                        planned_tier = KICK_STANDARD
                    pmult = (
                        TIER_MULT_POWER if planned_tier == KICK_POWER
                        else (TIER_MULT_SOFT if planned_tier == KICK_SOFT
                              else (TIER_MULT_MEDIUM if planned_tier == KICK_MEDIUM else TIER_MULT_STANDARD))
                    )
                    planned_imp = eff_kick_impulse(pmult, pstam)

                gx = aim_x - ix
                gy = aim_y - iy
                g_len = max(1e-4, _hypot(gx, gy))
                aim_nx, aim_ny = gx / g_len, gy / g_len

                if not we_have_control and bx < 220.0 and abs(by) > 60.0:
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

                if behind_ball > -4.0:
                    if perp_err < 15.0 and dist_ball < 88.0:
                        tx, ty = ix + strike_nx * 5.0, iy + strike_ny * 5.0
                        arrive_tau = 1.9 if contested_race else (2.3 if not we_have_control else 2.5)
                    else:
                        tx, ty = app_x, app_y
                        arrive_tau = 2.5 if contested_race else 3.4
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

                # Targeted Wave-1 Primary SPRINT micro-bursts (Quadratic-Law 0.74+ stamina band!)
                dist_to_t = _hypot(tx - px, ty - py)
                if dist_to_t > 18.0:
                    if is_kickoff and pstam > 0.78:
                        want_sprint = True
                    elif abs(best_opp_tti - p_tti) <= 4 and dist_ball > 24.0 and pstam > 0.78:
                        want_sprint = True
                    elif (not we_have_control) and bx < -380.0 and pstam > 0.44:
                        want_sprint = True
                    elif gegenpress_active and opp_close < 62.0 and dist_ball < 170.0 and pstam > 0.78:
                        want_sprint = True
                    elif (not we_have_control) and closest_opp_stam < 0.45 and pstam > 0.76 and dist_ball < 180.0:
                        want_sprint = True
                    elif we_have_control and bx > 320.0 and behind_ball > 0.0 and perp_err < 16.0 and pstam > 0.65:
                        # Final-third sprint-carry into POWER rocket!
                        want_sprint = True

                # --- Physics-Exact 4-Tier Kick Decision ---
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball

                    # 1. Evaluate POWER (192) Shot on Goal first!
                    vx_s = bvx + shot_imp * nx
                    vy_s = bvy + shot_imp * ny
                    v_mag_s = _hypot(vx_s, vy_s)

                    if not is_kick_own_goal_risk(bx, by, vx_s, vy_s, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, t_goal = ray_crosses_x(bx, by, vx_s, vy_s, pitch_hw, pitch_hh, br, 68)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_s > 1.4:
                            gk_stam = opp_gk[4]
                            gk_am = (0.65 + 0.35 * gk_stam) * (1.16 if gk_stam > 0.30 else 1.0)
                            pred_gk_y = clamp(
                                opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[min(t_goal, 14)],
                                -safe_goal_y,
                                safe_goal_y,
                            )
                            gk_gap_shot = abs(y_goal - pred_gk_y)
                            gk_reach_t = REACH_RADIUS[min(t_goal, MAX_PRED_TICKS)] * gk_am * 0.79 + 20.5
                            shot_lane_blk = lane_blocked_score(bx, by, pitch_hw, y_goal, opps, 20.0)

                            is_true_unsaveable = (gk_gap_shot > gk_reach_t) and (shot_lane_blk < 0.42)
                            sweeper_exposed = opp_gk_off_line and (shot_lane_blk < 0.30)
                            # Clear-lane POWER rockets (6.45+ from 290+, or 6.15+ clean lane from 360+)!
                            power_rocket = (
                                (shot_lane_blk < 0.38)
                                and (
                                    (v_mag_s > 6.45 and bx > 290.0 and gk_gap_shot > 30.0)
                                    or (v_mag_s > 6.15 and bx > 360.0 and gk_gap_shot > 24.0)
                                )
                            )
                            kill_zone_shot = (
                                (bx > 435.0)
                                and (shot_lane_blk < 0.50)
                                and (gk_gap_shot > 26.0 or v_mag_s > 6.25)
                            )
                            rebound_shot_ok = (
                                ((bx > 365.0) and (mates_in_box >= 1) and (abs(y_goal) > 26.0))
                                or ((bx > 340.0) and (mates_in_box >= 2) and (abs(y_goal) > 22.0))
                            )
                            pressured_shot = (bx > 260.0) and (opp_close < 68.0) and (gk_gap_shot > 28.0)
                            if (
                                is_true_unsaveable
                                or sweeper_exposed
                                or power_rocket
                                or kill_zone_shot
                                or rebound_shot_ok
                                or pressured_shot
                                or (chase_deficit and bx > 290.0)
                            ):
                                want_kick = True
                                kick_tier = shot_tier

                    # 2. Defensive emergency clear (lane-aware STANDARD clear to preserve stamina)
                    if not want_kick and in_def_danger:
                        clr_tier = KICK_STANDARD
                        clr_imp = eff_kick_impulse(TIER_MULT_STANDARD, pstam)
                        vx_c = bvx + clr_imp * nx
                        vy_c = bvy + clr_imp * ny
                        if (not is_kick_own_goal_risk(bx, by, vx_c, vy_c, pitch_hw, pitch_hh, goal_hh)) and vx_c > 1.1:
                            vm_c = _hypot(vx_c, vy_c)
                            cos_c = (vx_c * aim_nx + vy_c * aim_ny) / max(1e-4, vm_c)
                            if cos_c > 0.60 or opp_close < 48.0:
                                want_kick = True
                                kick_tier = clr_tier

                    # 3. Scrum / wall-pin pop-out (SOFT if stamina < 0.65 to conserve, STANDARD otherwise)
                    if not want_kick and opp_close < 44.0 and bspeed < 0.72:
                        sc_tier = KICK_SOFT if pstam < 0.65 else KICK_STANDARD
                        sc_imp = eff_kick_impulse(
                            TIER_MULT_SOFT if sc_tier == KICK_SOFT else TIER_MULT_STANDARD, pstam
                        )
                        vx_sc = bvx + sc_imp * nx
                        vy_sc = bvy + sc_imp * ny
                        if (not is_kick_own_goal_risk(bx, by, vx_sc, vy_sc, pitch_hw, pitch_hh, goal_hh)) and vx_sc > 0.65:
                            want_kick = True
                            kick_tier = sc_tier

                    # 4. Pressure-adaptive 4-tier pass / wall-bank / cutback / kickoff
                    if not want_kick:
                        vx_p = bvx + planned_imp * nx
                        vy_p = bvy + planned_imp * ny
                        v_mag_p = _hypot(vx_p, vy_p)
                        if (
                            v_mag_p > 0.85
                            and not is_kick_own_goal_risk(bx, by, vx_p, vy_p, pitch_hw, pitch_hh, goal_hh)
                        ):
                            micro_carry = (
                                (not want_pass)
                                and (not in_attack_corner)
                                and (350.0 < bx < 465.0)
                                and (opp_close > 92.0)
                                and (best_opp_tti > p_tti + 5)
                                and (v_mag_s < 6.8)
                                and we_have_control
                            )
                            if not micro_carry:
                                cos_align = (vx_p * aim_nx + vy_p * aim_ny) / v_mag_p
                                pass_thresh = (
                                    0.78 if high_urgency else (0.88 if is_bank_pass else 0.83)
                                )
                                if in_attack_corner and cos_align > (0.76 if high_urgency else 0.80):
                                    want_kick = True
                                    kick_tier = planned_tier
                                elif want_pass and cos_align > pass_thresh:
                                    want_kick = True
                                    kick_tier = planned_tier
                                elif bx > 240.0 and cos_align > (0.85 if high_urgency else 0.91) and opp_close < 92.0:
                                    want_kick = True
                                    kick_tier = planned_tier
                                elif opp_close < 75.0 and cos_align > 0.78 and vx_p > 0.8:
                                    want_kick = True
                                    kick_tier = planned_tier
                                elif is_kickoff and cos_align > 0.82:
                                    want_kick = True
                                    kick_tier = KICK_STANDARD

            # =====================================================
            # ROLE 3: FIXO (RESTVERTEIDIGUNG & IDLE-RECOVERY ANCHOR)
            # =====================================================
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                if is_kickoff:
                    tx, ty = -225.0, 0.0
                    arrive_tau = 7.0
                    idle_radius = 12.0
                elif (f_tti <= 10 and f_tti <= best_opp_tti + 1 and bx < 160.0) or (
                    (not we_have_control) and prim_beaten and bx < -180.0 and f_tti <= 15
                ):
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 3.0
                    if pstam > 0.45 and (prim_beaten or bx < -240.0):
                        want_sprint = True
                elif we_have_control:
                    fixo_max_x = 65.0 if protect_lead else (180.0 if chase_deficit else 95.0)
                    tx = clamp(bx - 222.0, -pitch_hw + 150.0, fixo_max_x)
                    ty = clamp(by * 0.42, -138.0, 138.0)
                    if bx > 110.0:
                        lurker = None
                        best_lx = 180.0
                        for ox, oy, _, _, _ in opps:
                            if ox < bx - 65.0 and ox < best_lx:
                                best_lx = ox
                                lurker = (ox, oy)
                        if lurker is not None:
                            tx = min(tx, max(-pitch_hw + 145.0, lurker[0] - 32.0))
                            ty = ty * 0.55 + clamp(lurker[1], -150.0, 150.0) * 0.45
                    arrive_tau = 6.8
                    # Tight idle-recovery deadzone while anchoring rest-defense
                    if pstam < 0.88 and bx > -60.0:
                        idle_radius = 12.0
                else:
                    if bx < -265.0 and abs(by) > 170.0:
                        tx = clamp(bx - 95.0, -pitch_hw + 115.0, -235.0)
                        ty = clamp(by * 0.42, -95.0, 95.0)
                    elif bx < -340.0:
                        tx = clamp(bx - 125.0, -pitch_hw + 115.0, -200.0)
                        ty = clamp(by * 0.54, -115.0, 115.0)
                    else:
                        shift = -38.0 if protect_lead else 0.0
                        tx = clamp(bx * 0.62 + (-pitch_hw) * 0.38 + shift, -pitch_hw + 135.0, 65.0)
                        ty = clamp(by * 0.52, -145.0, 145.0)
                    if danger_opp[0] < bx - 30.0 and danger_opp[0] < -60.0 and abs(danger_opp[1]) < 175.0:
                        tx = min(tx, danger_opp[0] - 28.0)
                        ty = ty * 0.45 + danger_opp[1] * 0.55
                        if _hypot(tx - px, ty - py) > 75.0 and pstam > 0.55 and bx < -180.0:
                            want_sprint = True
                    arrive_tau = 5.2
                    if bx > 80.0 and pstam < 0.82:
                        idle_radius = 11.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    # Save POWER for shots; use STANDARD for routine Fixo clears
                    f_imp_std = eff_kick_impulse(TIER_MULT_STANDARD, pstam)
                    vx_a = bvx + f_imp_std * nx
                    vy_a = bvy + f_imp_std * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2:
                            want_kick = True
                            kick_tier = KICK_POWER if pstam >= 0.45 else KICK_STANDARD
                        elif vx_a > 0.95:
                            if bx < -280.0 and opp_ball_dist > 52.0:
                                rel_x, rel_y = best_relief_lane(bx, by, opps, pitch_hh)
                                rdx, rdy = rel_x - bx, rel_y - by
                                rl = max(1e-4, _hypot(rdx, rdy))
                                vm = max(1e-4, _hypot(vx_a, vy_a))
                                if (vx_a * rdx + vy_a * rdy) / (vm * rl) > 0.65:
                                    want_kick = True
                                    kick_tier = KICK_STANDARD
                            else:
                                want_kick = True
                                kick_tier = KICK_STANDARD

            # =====================================================
            # ROLE 4 & 5: ALAS (WAVE-2 GEGENPRESSERS & POWER ONE-TIMERS)
            # =====================================================
            else:
                is_top = slot == ala_top
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                if is_kickoff:
                    burst_me = lane_sign == kickoff_side
                    tx = 58.0 if burst_me else -55.0
                    ty = lane_sign * 144.0
                    arrive_tau = 5.2
                    if burst_me and pstam > 0.76:
                        want_sprint = True
                elif (
                    w_tti <= (18 if (we_have_control or bvx > 0.4) else 12)
                    and w_tti <= best_opp_tti + 2
                    and bx > 85.0
                ):
                    # Hansi Flick velocity-compensated POWER one-timer!
                    w_shot_tier = KICK_POWER if pstam >= 0.52 else KICK_STANDARD
                    w_shot_imp = eff_kick_impulse(
                        TIER_MULT_POWER if w_shot_tier == KICK_POWER else TIER_MULT_STANDARD, pstam
                    )
                    shot_y, _, _, _ = best_goal_aim(
                        w_ix, w_iy, w_ivx, opps, opp_gk, pitch_hw, aim_corner_y, w_shot_imp
                    )
                    gx = pitch_hw - w_ix
                    gy = shot_y - w_iy
                    gl = max(1e-4, _hypot(gx, gy))
                    snx, sny = velocity_compensated_kick_dir(gx / gl, gy / gl, w_ivx, w_ivy, w_shot_imp)
                    sdist = pr + br * 0.68
                    tx = w_ix - snx * sdist
                    ty = w_iy - sny * sdist
                    arrive_tau = 2.4
                    if pstam > 0.56 and _hypot(tx - px, ty - py) > 18.0:
                        want_sprint = True
                elif attack_shot_live:
                    if not ball_on_my_side:
                        tx = pitch_hw - 96.0
                        ty = lane_sign * 48.0
                    else:
                        tx = pitch_hw - 144.0
                        ty = lane_sign * 24.0
                    arrive_tau = 3.2
                    if pstam > 0.54 and _hypot(tx - px, ty - py) > 30.0:
                        want_sprint = True
                elif we_have_control:
                    if not ball_on_my_side:
                        # Weak-side Ala: Third-Man Far-Post Poacher!
                        if bx > 140.0:
                            tx = clamp(bx + 188.0, 445.0, pitch_hw - 76.0)
                            ty = lane_sign * clamp(94.0 - max(0.0, (bx - 220.0) * 0.21), 42.0, 96.0)
                        else:
                            tx = clamp(bx + 295.0, 18.0, pitch_hw - 88.0)
                            ty = lane_sign * 144.0
                        arrive_tau = 5.6
                        if pstam > 0.78 and bx > 140.0 and _hypot(tx - px, ty - py) > 85.0:
                            want_sprint = True
                        elif pstam < 0.85:
                            idle_radius = 10.0
                    else:
                        if in_attack_corner:
                            tx = pitch_hw - 148.0
                            ty = -lane_sign * 24.0
                        elif bx > 360.0:
                            # Penalty-spot cutback & third-man layoff pocket
                            tx = clamp(bx - 40.0, 355.0, pitch_hw - 158.0)
                            ty = lane_sign * 82.0
                        else:
                            tx = clamp(bx + 94.0, -210.0, pitch_hw - 150.0)
                            ty = lane_sign * 190.0
                        arrive_tau = 5.8
                        if pstam < 0.85 and bx < 220.0:
                            idle_radius = 10.0
                else:
                    if ball_on_my_side:
                        if trap_active or (gegenpress_active and pstam > 0.78):
                            # Wave 2 Gegenpress / Touchline Trap Sniper (strictly fresh micro-burst!)
                            tx = clamp(bx - 46.0, -pitch_hw + 165.0, 210.0)
                            ty = clamp(by - lane_sign * 38.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                            arrive_tau = 4.0
                            if pstam > 0.78 and _hypot(tx - px, ty - py) > 38.0:
                                want_sprint = True
                        else:
                            tx = clamp(bx - 112.0, -pitch_hw + 185.0, 220.0)
                            ty = clamp(by * 0.72 + lane_sign * 40.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                            arrive_tau = 6.0
                    else:
                        if far_post_threat is not None and (far_post_threat[1] * lane_sign > -25.0):
                            tx = clamp(far_post_threat[0] - 26.0, -pitch_hw + 125.0, 180.0)
                            ty = clamp(far_post_threat[1] * 0.88, -goal_hh - 55.0, goal_hh + 55.0)
                            arrive_tau = 5.0
                            if pstam > 0.45 and bx < -220.0 and _hypot(tx - px, ty - py) > 55.0:
                                want_sprint = True
                        elif bx < -180.0 and (not protect_lead):
                            tx = clamp(bx + 120.0, -pitch_hw + 210.0, 95.0)
                            ty = lane_sign * 102.0
                            arrive_tau = 6.2
                        else:
                            # Half-space tuck + tight idle recovery for weak-side Ala!
                            tx = clamp(bx - 78.0, -pitch_hw + 210.0, 235.0)
                            ty = lane_sign * 92.0
                            arrive_tau = 6.2
                            if pstam < 0.85:
                                idle_radius = 12.0

                # POWER one-timer finish, SOFT/MEDIUM third-man layoff, or STANDARD counter clear
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    w_tier = KICK_POWER if pstam >= 0.42 else KICK_STANDARD
                    w_imp = eff_kick_impulse(
                        TIER_MULT_POWER if w_tier == KICK_POWER else TIER_MULT_STANDARD, pstam
                    )
                    vx_a = bvx + w_imp * nx
                    vy_a = bvy + w_imp * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.1:
                            want_kick = True
                            kick_tier = w_tier
                        elif hits_goal and bx > 465.0 and opp_ball_dist < 46.0 and abs(y_goal) <= safe_goal_y + 10.0 and vx_a > 1.4:
                            want_kick = True
                            kick_tier = w_tier
                        elif vx_a > 1.35 and bx < -120.0:
                            want_kick = True
                            kick_tier = KICK_STANDARD
                        elif bx > 260.0:
                            # True Third-Man SOFT/MEDIUM One-Touch Layoff across the box!
                            for j in outfield:
                                if j == slot:
                                    continue
                                jmx, jmy = mates[j][0], mates[j][1]
                                if jmx > 370.0 and abs(jmy) < goal_hh + 45.0 and abs(jmy - by) > 65.0:
                                    ldx = jmx - bx
                                    ldy = jmy - by
                                    ld = _hypot(ldx, ldy)
                                    if 60.0 < ld < 330.0:
                                        l_tier = KICK_SOFT if ld < 170.0 else KICK_MEDIUM
                                        l_imp = eff_kick_impulse(
                                            TIER_MULT_SOFT if l_tier == KICK_SOFT else TIER_MULT_MEDIUM, pstam
                                        )
                                        vx_l = bvx + l_imp * nx
                                        vy_l = bvy + l_imp * ny
                                        vm_l = _hypot(vx_l, vy_l)
                                        if vm_l > 0.9 and vx_l > 0.2:
                                            cos_l = (vx_l * ldx + vy_l * ldy) / (vm_l * ld)
                                            if cos_l > 0.86 and lane_blocked_score(bx, by, jmx, jmy, opps, 21.0) < 0.45:
                                                want_kick = True
                                                kick_tier = l_tier
                                                break

            # --- Anti-Clumping Teammate Separation ---
            if slot != best_gk:
                sep_x = 0.0
                sep_y = 0.0
                min_sep = 48.0 if slot != best_prim else 34.0
                min_sep_sq = min_sep * min_sep
                for j in range(team_size):
                    if j == slot:
                        continue
                    mx, my = mates[j][0], mates[j][1]
                    sdx = px - mx
                    sdy = py - my
                    sd2 = sdx * sdx + sdy * sdy
                    if 1e-6 < sd2 < min_sep_sq:
                        sd = _sqrt(sd2)
                        push = (min_sep - sd) * 1.1
                        sep_x += (sdx / sd) * push
                        sep_y += (sdy / sd) * push
                tx += sep_x
                ty += sep_y

            # Compute stamina-exact effective acceleration for steering
            can_sprint_now = want_sprint and (not want_kick) and (pstam > 0.06) and self.stamina_enabled
            eff_accel = PLAYER_ACCEL * (0.65 + 0.35 * pstam) * (SPRINT_ACCEL_MULT if can_sprint_now else 1.0)
            bits = steer_to_point(
                px, py, pvx, pvy, tx, ty,
                arrive_tau=arrive_tau,
                eff_accel=eff_accel,
                idle_radius=idle_radius,
            )

            if want_kick:
                bits |= KICK | kick_tier
            elif can_sprint_now and (bits & (UP | DOWN | LEFT | RIGHT)):
                bits |= SPRINT

            if team == 1:
                bits = mirror_bits_x(bits)

            out[slot] = bits

        return out


def main() -> None:
    bot = GegenblitzBot()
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
