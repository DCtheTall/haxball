#!/usr/bin/env python3
"""
SegundoPaloFS (team_04, tournament_v3) — Iberian Futsal Segundo Palo, Soft-Cutback & Power-Rocket Machine.
Pure Python stdlib heuristic 5v5 HaxBall bot for the `huge` stadium (1500x640) with `--stamina-kick`.

Tactical Blueprint (Jesús Velasco / Jorge Braz Iberian Futsal + Stamina-Kick Mastery):
  1. Disciplined Stamina Economy & Active Rest ("Parking"):
     - Exploits +0.0055/tick standing regen (5.5x jogging) via smart parking deadzones for GK, Fixo,
       and off-ball Alas, keeping team stamina high (~0.80-1.00) while reserving SPRINT (32, 1.35x)
       strictly for high-ROI bursts (GK rocket saves, Segundo Palo darts, one-timer arrivals,
       rebound crashes, and critical 50/50 duels).
     - Strict stamina floors prevent fatigue traps (never oversprinting below 0.55 on routine plays).
  2. Physics-Exact 4-Tier Variable Kick Power Matrix (calibrated to 0.99 ball damping):
     - SOFT (64, 0.40x, 0.04 stam): Ultra-short (<92u) close-range cutbacks ("pase suave"),
       byline tap-backs, and box third-man layoffs that sit up dead-flat for POWER one-timers.
     - MEDIUM (128, 0.70x, 0.08 stam): Weighted 92-210u Segundo Palo cutbacks, crisp futsal
       progression triangles, and clean flank GK distribution (33% cheaper than STANDARD).
     - STANDARD (0, 1.00x, 0.12 stam): 210-370u progressive passes, 0.5-restitution sidewall
       bank passes (tabla), kickoff drives, and routine clears.
     - POWER (192, 1.30x, 0.22 stam): Thunderous 6.5-impulse rockets (7.5-8.5+ with momentum)
       that beat angle-bisector keepers, clear-lane rebound drives, and long counter switches.
  3. Explosive Weak-Side Segundo Palo & Dual-Zone Rebound Crashing:
     - Weak-side Ala rests in build-up, then explodes with SPRINT into the blind-side far post
       for velocity-compensated POWER one-timers.
     - Ball-side Ala occupies the penalty-spot cutback / spill pocket with 1-touch soft layoffs.
  4. Championship Rest-Defense & Sprint-Save Portero:
     - Sticky angle-bisector Portero (62-tick wall-bounce solver) parks to stay at ~1.00 stamina,
       then sprints perpendicularly to save incoming POWER rockets.
     - Sticky Cierre/Fixo anchor (x <= 135) with anti-board slot guard, lurker shadowing, and
       deep central shot screen.

Implements batched NDJSON stdio IPC (`init`, `reset_matches`, `step_batch`, `shutdown`).
Symmetric for Red (team=0) and Blue (team=1). Optimized for >5,500 ticks/sec & 0 faults.
"""

from __future__ import annotations

import json
import math
import sys

_sqrt = math.sqrt

# 1-Byte Action bitmask constants (`--stamina-kick`)
NONE = 0
UP = 1 << 0
DOWN = 1 << 1
LEFT = 1 << 2
RIGHT = 1 << 3
KICK = 1 << 4
SPRINT = 1 << 5

# 2-bit Kick Power Tiers (OR with KICK)
KICK_STD = 0         # 1.00x impulse (5.0), 0.12 stamina
KICK_SOFT = 1 << 6   # 0.40x impulse (2.0), 0.04 stamina
KICK_MED = 2 << 6    # 0.70x impulse (3.5), 0.08 stamina
KICK_POWER = 3 << 6  # 1.30x impulse (6.5), 0.22 stamina

# Exact HaxBall physics constants (`huge` stadium)
PLAYER_ACCEL = 0.1
PLAYER_DAMPING = 0.96
SPRINT_MULT = 1.35
BALL_DAMPING = 0.99
BALL_WALL_RESTITUTION = 0.5
KICK_STRENGTH = 5.0
GOALPOST_RADIUS = 8.0
MAX_PLAYER_SPEED = PLAYER_ACCEL / (1.0 - PLAYER_DAMPING)  # 2.5

INV_SQRT2 = 0.7071067811865475
UNIT_DIRS = (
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

# Precomputed baseline player kinematic tables for t = 0..64 ticks
MAX_PRED_TICKS = 64
TRAJ_TICKS = 62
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
    """Swap LEFT and RIGHT bits when converting canonical (+X) to Blue (-X). Preserves SPRINT & KICK TIER."""
    has_l = bits & LEFT
    has_r = bits & RIGHT
    out = bits & ~(LEFT | RIGHT)
    if has_l:
        out |= RIGHT
    if has_r:
        out |= LEFT
    return out


def eff_kick_impulse(tier_bits: int, stamina: float) -> float:
    """Exact post-fatigue kick impulse for a given power tier bitmask."""
    if tier_bits == KICK_POWER:
        tm = 1.30
    elif tier_bits == KICK_MED:
        tm = 0.70
    elif tier_bits == KICK_SOFT:
        tm = 0.40
    else:
        tm = 1.00
    return KICK_STRENGTH * tm * (0.70 + 0.30 * stamina)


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
    park_dist: float = 1.3,
    _dirs=UNIT_DIRS,
    _base_accel: float = PLAYER_ACCEL,
    _damp: float = PLAYER_DAMPING,
    _sq=_sqrt,
) -> int:
    """Stamina-aware 8-way PD steering with active-rest parking and conditional SPRINT."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    v2 = pvx * pvx + pvy * pvy
    if d2 < park_dist * park_dist and v2 < (0.045 if park_dist > 3.0 else 0.025):
        return NONE

    dist = _sq(d2)
    use_sprint = want_sprint and (stamina > 0.06) and (dist > 14.0)
    accel = _base_accel * (0.65 + 0.35 * stamina) * (SPRINT_MULT if use_sprint else 1.0)
    max_speed = accel * 24.8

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
    for bits, ux, uy in _dirs:
        ex = (pvx + ux * accel) * _damp - vdx
        ey = (pvy + uy * accel) * _damp - vdy
        err = ex * ex + ey * ey
        if err < best_err:
            best_err = err
            best_bits = bits

    if use_sprint and best_bits != NONE:
        return best_bits | SPRINT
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
    _bd: float = BALL_DAMPING,
    _bwr: float = BALL_WALL_RESTITUTION,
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
        vx *= _bd
        vy *= _bd

        if y > max_y:
            y = max_y - (y - max_y) * _bwr
            vy = -abs(vy) * _bwr
        elif y < neg_max_y:
            y = neg_max_y + (neg_max_y - y) * _bwr
            vy = abs(vy) * _bwr

        if y > goal_open_y or y < -goal_open_y:
            if x > max_x:
                x = max_x - (x - max_x) * _bwr
                vx = -abs(vx) * _bwr
            elif x < neg_max_x:
                x = neg_max_x + (neg_max_x - x) * _bwr
                vx = abs(vx) * _bwr

        append((x, y, vx, vy))
    return traj


def compute_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    traj: list[tuple[float, float, float, float]],
    reach_bonus: float = 24.0,
    stamina: float = 1.0,
    _df=DRIFT_FACTOR,
    _rr=REACH_RADIUS,
    _sq=_sqrt,
) -> tuple[int, float, float, float, float]:
    """Stamina-aware earliest tick t where player can reach traj[t]."""
    n = len(traj)
    b0x, b0y, b0vx, b0vy = traj[0]
    dx0 = b0x - px
    dy0 = b0y - py
    if dx0 * dx0 + dy0 * dy0 <= reach_bonus * reach_bonus:
        return 0, b0x, b0y, b0vx, b0vy

    reach_scale = 0.65 + 0.35 * stamina

    for t in range(2, n, 2):
        bx, by, bvx, bvy = traj[t]
        df = _df[t]
        ex = bx - (px + pvx * df)
        ey = by - (py + pvy * df)
        r = _rr[t] * reach_scale + reach_bonus
        if ex * ex + ey * ey <= r * r:
            tm = t - 1
            bmx, bmy, bmvx, bmvy = traj[tm]
            dfm = _df[tm]
            emx = bmx - (px + pvx * dfm)
            emy = bmy - (py + pvy * dfm)
            rm = _rr[tm] * reach_scale + reach_bonus
            if emx * emx + emy * emy <= rm * rm:
                return tm, bmx, bmy, bmvx, bmvy
            return t, bx, by, bvx, bvy

    last_x, last_y, last_vx, last_vy = traj[-1]
    lx = last_x - px
    ly = last_y - py
    dist = _sq(lx * lx + ly * ly)
    est = int(dist / (2.25 * reach_scale)) + 4
    return (n if n > est else est), last_x, last_y, last_vx, last_vy


def ray_crosses_x(
    x0: float,
    y0: float,
    vx: float,
    vy: float,
    target_x: float,
    pitch_hh: float,
    br: float = 10.0,
    max_ticks: int = 70,
    _bd: float = BALL_DAMPING,
    _bwr: float = BALL_WALL_RESTITUTION,
) -> tuple[bool, float, int]:
    """Simulate a damped ball (with sideline bounces) to check if it crosses target_x."""
    going_right = target_x > x0
    if (going_right and vx <= 0.12) or ((not going_right) and vx >= -0.12):
        return False, y0, max_ticks
    x, y, cvx, cvy = x0, y0, vx, vy
    max_y = pitch_hh - br
    neg_max_y = -max_y
    for t in range(1, max_ticks + 1):
        x += cvx
        y += cvy
        cvx *= _bd
        cvy *= _bd
        if y > max_y:
            y = max_y - (y - max_y) * _bwr
            cvy = -abs(cvy) * _bwr
        elif y < neg_max_y:
            y = neg_max_y + (neg_max_y - y) * _bwr
            cvy = abs(cvy) * _bwr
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
    """Return True if post-kick velocity threatens our own goal (including wall bounces)."""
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
    opps: list[tuple[float, float, float, float, float]],
    corridor_r: float = 24.0,
    _sq=_sqrt,
) -> float:
    """Fast inlined blockage score along segment AB (0.0 = wide open, >=1.0 = blocked)."""
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 1e-6:
        return 0.0
    inv_len_sq = 1.0 / ab_len_sq
    block = 0.0
    for ox, oy, ovx, ovy, _ in opps:
        pox = ox + ovx * 4.5
        poy = oy + ovy * 4.5
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_len_sq
        if 0.04 < t < 0.98:
            cx = ax + abx * t
            cy = ay + aby * t
            dx = pox - cx
            dy = poy - cy
            d2 = dx * dx + dy * dy
            eff_r = corridor_r + t * 20.0
            if d2 < eff_r * eff_r:
                block += 1.0 - _sq(d2) / eff_r
                if block >= 1.25:
                    return block
    return block


def find_bank_pass_point(
    bx: float,
    by: float,
    tx: float,
    ty: float,
    opps: list[tuple[float, float, float, float, float]],
    pitch_hh: float,
    br: float = 10.0,
) -> tuple[float, float, float] | None:
    """Solve exact 1-bounce sidewall bank-pass point accounting for 0.5 wall restitution."""
    max_y = pitch_hh - br
    wall_y = -max_y if (by + ty) < 0.0 else max_y
    d1 = abs(wall_y - by)
    d2 = abs(wall_y - ty)
    if d1 < 20.0 or d2 < 20.0 or (d1 + d2) > 420.0:
        return None
    frac = d1 / (d1 + 2.0 * d2)
    if frac < 0.14 or frac > 0.86:
        return None
    bank_x = bx + (tx - bx) * frac
    bank_y = wall_y
    blk1 = lane_blocked_score(bx, by, bank_x, bank_y, opps, 21.0)
    if blk1 >= 0.42:
        return None
    blk2 = lane_blocked_score(bank_x, bank_y, tx, ty, opps, 21.0)
    if blk2 >= 0.42:
        return None
    return bank_x, bank_y, (blk1 + blk2) * 0.55


def velocity_compensated_kick_dir(
    aim_nx: float,
    aim_ny: float,
    bvx: float,
    bvy: float,
    kick_impulse: float = KICK_STRENGTH,
    _sq=_sqrt,
) -> tuple[float, float]:
    """Unit kick normal u so (bvel + kick_impulse * u) aligns with (aim_nx, aim_ny)."""
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny

    inv_imp = 1.0 / max(1.5, kick_impulse)
    u_perp_x = -v_perp_x * inv_imp
    u_perp_y = -v_perp_y * inv_imp
    u_perp_mag = _sq(u_perp_x * u_perp_x + u_perp_y * u_perp_y)
    if u_perp_mag > 0.72:
        scale = 0.72 / u_perp_mag
        u_perp_x *= scale
        u_perp_y *= scale
        u_perp_mag = 0.72

    u_par = _sq(max(0.01, 1.0 - u_perp_mag * u_perp_mag))
    ux = u_par * aim_nx + u_perp_x
    uy = u_par * aim_ny + u_perp_y
    ul = _sq(ux * ux + uy * uy)
    if ul < 1e-6:
        return aim_nx, aim_ny
    inv_ul = 1.0 / ul
    return ux * inv_ul, uy * inv_ul


def evaluate_best_shot_corner(
    ix: float,
    iy: float,
    opps: list[tuple[float, float, float, float, float]],
    opp_gk: tuple[float, float, float, float, float],
    pitch_hw: float,
    aim_corner_y: float,
    shot_impulse: float = 6.2,
    ball_vx: float = 0.0,
    rebound_bias: bool = False,
    fast: bool = False,
    _sq=_sqrt,
) -> tuple[float, float, float]:
    """Scan 5 (or fast 3) goal-mouth targets accounting for velocity-stacked POWER/STD shot impulse."""
    if fast:
        candidates = (-aim_corner_y, 0.0, aim_corner_y)
    else:
        candidates = (
            -aim_corner_y,
            -aim_corner_y * 0.60,
            0.0,
            aim_corner_y * 0.60,
            aim_corner_y,
        )
    _, gky, _, gkvy, gk_stam = opp_gk
    dist_g = max(30.0, pitch_hw - ix)
    eff_spd = max(3.8, (shot_impulse + (ball_vx if ball_vx > 0.0 else 0.0)) * 0.88)
    t_flight = int(clamp(dist_g / eff_spd, 3.0, 55.0))
    pgky = clamp(gky + gkvy * DRIFT_FACTOR[min(t_flight, 14)], -aim_corner_y, aim_corner_y)
    gk_reach = REACH_RADIUS[min(t_flight, MAX_PRED_TICKS)] * 0.76 * (0.65 + 0.35 * gk_stam) + 19.0

    best_y = -aim_corner_y if pgky >= 0.0 else aim_corner_y
    best_cost = 1e9
    best_blk = 1.0
    best_margin = -99.0
    inv_cy = 1.0 / max(1.0, aim_corner_y)

    for cy in candidates:
        blk = lane_blocked_score(ix, iy, pitch_hw, cy, opps, 22.0)
        gk_dist = abs(cy - pgky)
        margin = gk_dist - gk_reach
        gk_pen = max(0.0, (68.0 - gk_dist) / 68.0) * 1.02
        unsaveable_bonus = -0.55 if margin > 5.0 else 0.0
        far_post_reb = -0.18 if (rebound_bias and iy * cy < 0.0 and abs(cy) > 25.0) else 0.0
        cost = blk + gk_pen + unsaveable_bonus - 0.13 * (abs(cy) * inv_cy) + far_post_reb
        if cost < best_cost:
            best_cost = cost
            best_y = cy
            best_blk = blk
            best_margin = margin

    return best_y, best_blk, best_margin


def gk_angle_bisector_pos(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    pitch_hw: float,
    goal_hh: float,
    _sq=_sqrt,
) -> tuple[float, float]:
    """Tight Futsal angle-bisector GK positioning; retreats deeper on incoming POWER rockets."""
    d1x = -pitch_hw - bx
    d1y = (-goal_hh + 10.0) - by
    d2x = d1x
    d2y = (goal_hh - 10.0) - by
    l1 = max(1.0, _sq(d1x * d1x + d1y * d1y))
    l2 = max(1.0, _sq(d2x * d2x + d2y * d2y))
    bis_x = d1x / l1 + d2x / l2
    bis_y = d1y / l1 + d2y / l2
    bl = max(1e-4, _sq(bis_x * bis_x + bis_y * bis_y))
    bis_x /= bl
    bis_y /= bl

    ball_dist = _sq((bx + pitch_hw) ** 2 + by * by)
    if bx < -260.0:
        depth = clamp(21.0 + (ball_dist - 110.0) * 0.072, 18.0, 48.0)
    else:
        depth = clamp(29.0 + (ball_dist - 240.0) * 0.050, 25.0, 70.0)

    if bvx < -2.2:
        depth = min(depth, 28.0)
    elif bvx < -1.6:
        depth = max(18.0, depth - 10.0)

    target_x = -pitch_hw + depth

    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    target_y = clamp(target_y + bvy * 4.8, -goal_hh + 15.5, goal_hh - 15.5)
    return target_x, target_y


def extract_score_diff(state: dict, team: int) -> int:
    score_raw = state.get("score")
    if isinstance(score_raw, (list, tuple)) and len(score_raw) >= 2:
        own_s = int(score_raw[0] if team == 0 else score_raw[1])
        opp_s = int(score_raw[1] if team == 0 else score_raw[0])
        return own_s - opp_s
    if isinstance(score_raw, dict):
        own_s = int(score_raw.get("red" if team == 0 else "blue", 0))
        opp_s = int(score_raw.get("blue" if team == 0 else "red", 0))
        return own_s - opp_s
    if "scoreRed" in state and "scoreBlue" in state:
        sr = int(state["scoreRed"])
        sb = int(state["scoreBlue"])
        return (sr - sb) if team == 0 else (sb - sr)
    return 0


class MatchMemory:
    """Per-match tactical state: role hysteresis, 1-2 pared memory, and opponent GK depth EMA."""

    __slots__ = (
        "gk_slot",
        "primary_slot",
        "cierre_slot",
        "last_tick",
        "kickoff_dir",
        "last_passer_slot",
        "last_pass_target",
        "last_pass_tick",
        "opp_gk_depth_ema",
    )

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.cierre_slot: int = 2
        self.last_tick: int = -1
        self.kickoff_dir: float = 1.0
        self.last_passer_slot: int = -1
        self.last_pass_target: int = -1
        self.last_pass_tick: int = -999
        self.opp_gk_depth_ema: float = 45.0


class SegundoPaloBot:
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
        return {"type": "ready", "teamName": "SegundoPaloFS"}

    def on_reset_matches(self, msg: dict) -> None:
        for mid in msg.get("matchIds", []):
            self.memories.pop(int(mid), None)

    def _get_mem(self, match_id: int, tick: int) -> MatchMemory:
        mem = self.memories.get(match_id)
        if mem is None or tick < mem.last_tick:
            mem = MatchMemory()
            mem.kickoff_dir = 1.0 if (match_id % 2 == 0) else -1.0
            self.memories[match_id] = mem
        mem.last_tick = tick
        return mem

    def act_for_match(self, state: dict) -> list[int]:
        sq = _sqrt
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

        score_diff = extract_score_diff(state, team)
        protect_lead = (score_diff >= 1) and (tick > 5400)
        chase_goal = (score_diff <= -1) and (tick > 7000)

        # Canonical ball state: always attack +X, defend -X
        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy
        bspeed2 = bvx * bvx + bvy * bvy

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.2  # ~85.8
        aim_corner_y = safe_goal_y - 3.8  # ~82.0

        players = state["players"]
        own_base = 0 if team == 0 else team_size
        opp_base = team_size if team == 0 else 0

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

        mate_tti = [
            compute_tti(m[0], m[1], m[2], m[3], traj, m[4] + br + 2.0, m[6])
            for m in mates
        ]
        opp_tti = [
            compute_tti(o[0], o[1], o[2], o[3], traj, 15.0 + br + 2.0, o[4])
            for o in opps
        ]
        best_opp_tti = min((t[0] for t in opp_tti), default=99)
        best_mate_tti = min((t[0] for t in mate_tti), default=99)
        we_have_control = best_mate_tti <= best_opp_tti + 2

        opp_gk = min(opps, key=lambda o: (o[0] - pitch_hw) ** 2 + o[1] ** 2)
        danger_opp = min(opps, key=lambda o: o[0] + abs(o[1]) * 0.25)

        gk_depth_now = pitch_hw - opp_gk[0]
        mem.opp_gk_depth_ema = mem.opp_gk_depth_ema * 0.992 + gk_depth_now * 0.008
        sweeper_gk_thresh = 104.0 if mem.opp_gk_depth_ema > 82.0 else 122.0
        opp_gk_off_line = (gk_depth_now > sweeper_gk_thresh) or (abs(opp_gk[1]) > goal_hh - 10.0)
        opp_gk_rushing = gk_depth_now > 92.0

        # Detect incoming shot on our goal
        shot_threat = False
        shot_t = 99
        shot_y_at_line = by
        lim_x = -pitch_hw + 38.0
        lim_y = goal_hh + 34.0
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= lim_x and tvx_b < -0.15 and abs(ty_b) <= lim_y:
                shot_threat = True
                shot_t = t
                shot_y_at_line = ty_b
                break

        attack_shot_live = (bvx > 1.48) and (bx > 130.0) and (abs(by) < goal_hh + 148.0)

        # --- Dynamic Role Assignment (1 Portero + 1 Portador + 1 Sticky Cierre + 2 Alas) ---
        best_gk = 0
        best_gk_score = 1e18
        gk_ref_x = -pitch_hw + 35.0
        for i in range(team_size):
            mx, my = mates[i][0], mates[i][1]
            dx_g = mx - gk_ref_x
            dy_g = my * 1.15
            sc = sq(dx_g * dx_g + dy_g * dy_g)
            if i == mem.gk_slot:
                sc -= 165.0
            if sc < best_gk_score:
                best_gk_score = sc
                best_gk = i
        mem.gk_slot = best_gk

        outfield = [i for i in range(team_size) if i != best_gk]

        hyst = 0.9 if (we_have_control and bx > 110.0 and (bvx > 1.65 or (bx > 330.0 and abs(bvy) > 1.30))) else 2.6
        recent_pass_recv = mem.last_pass_target if (tick - mem.last_pass_tick <= 22) else -1
        best_prim = outfield[0] if outfield else 0
        best_prim_score = 1e18
        for i in outfield:
            tti = mate_tti[i][0]
            mx = mates[i][0]
            sc = float(tti) + (3.6 if mx > bx + 20.0 else 0.0) - mates[i][6] * 0.8
            if i == recent_pass_recv and bx > 240.0:
                sc -= 1.8
            if i == mem.primary_slot:
                sc -= hyst
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        cierre_max_x = 80.0 if protect_lead else (235.0 if chase_goal else 125.0)
        cb_slot = -1
        if others:
            cb_anchor_x = clamp(bx - 215.0, -pitch_hw + 145.0, cierre_max_x)
            cb_anchor_y = clamp(by * 0.42, -125.0, 125.0)
            best_cb_sc = 1e18
            for i in others:
                dx_c = mates[i][0] - cb_anchor_x
                dy_c = mates[i][1] - cb_anchor_y
                sc = sq(dx_c * dx_c + dy_c * dy_c)
                if i == mem.cierre_slot:
                    sc -= 42.0
                if sc < best_cb_sc:
                    best_cb_sc = sc
                    cb_slot = i
            mem.cierre_slot = cb_slot
            others = [i for i in others if i != cb_slot]

        wing_top = -1
        wing_bot = -1
        if len(others) >= 2:
            if mates[others[0]][1] <= mates[others[1]][1]:
                wing_top, wing_bot = others[0], others[1]
            else:
                wing_top, wing_bot = others[1], others[0]
        elif len(others) == 1:
            wing_top = others[0]

        pared_active = (
            (tick - mem.last_pass_tick <= 26)
            and (mem.last_pass_target == best_prim)
            and (mem.last_passer_slot != -1)
            and (mem.last_passer_slot != best_prim)
        )

        nearest_opp_ball = min(opps, key=lambda o: (o[0] - bx) ** 2 + (o[1] - by) ** 2)
        opp_ball_dist = sq((nearest_opp_ball[0] - bx) ** 2 + (nearest_opp_ball[1] - by) ** 2)
        trap_active = (
            (not we_have_control)
            and (bx < 120.0)
            and (bx > -pitch_hw + 155.0)
            and (abs(by) > 155.0)
            and (opp_ball_dist < 58.0)
        )

        is_kickoff = (abs(bx) < 1.5 and abs(by) < 1.5 and bspeed2 < 0.01)
        if is_kickoff and tick % 180 == 0:
            mem.kickoff_dir = -mem.kickoff_dir

        in_attack_corner = (bx > pitch_hw - 185.0) and (abs(by) > goal_hh + 6.0)

        box_crashers = 0
        for i in (wing_top, wing_bot):
            if i != -1 and mates[i][0] > 445.0 and abs(mates[i][1]) < 165.0:
                box_crashers += 1
        rebound_ready = (box_crashers >= 1) and (bx > 355.0)

        far_post_threat: tuple[float, float] | None = None
        if not we_have_control and bx < -95.0:
            for ox, oy, _, _, _ in opps:
                if ox < bx + 30.0 and ox < -140.0 and (oy * by < 0.0) and abs(oy) < 185.0:
                    if far_post_threat is None or ox < far_post_threat[0]:
                        far_post_threat = (ox, oy)

        # =========================================================
        # IBERIAN FUTSAL PASS, WEIGHTED CUTBACK & WALL-BANK FINDER
        # =========================================================
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        pass_dist = 200.0
        best_pass_val = 0.0
        cross_box_tapin = False
        is_bank_pass = False

        if bx > -pitch_hw * 0.70:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _, mstam = mates[i]
                min_dx = -180.0 if in_attack_corner else (-45.0 if bx > 480.0 else (-15.0 if bx > 350.0 else 44.0))
                if mx < bx + min_dx:
                    continue
                dx_m = mx - bx
                dy_m = my - by
                raw_d2 = dx_m * dx_m + dy_m * dy_m
                if raw_d2 < 4900.0 or raw_d2 > 409600.0:  # 70^2 .. 640^2
                    continue
                raw_dist = sq(raw_d2)
                # Physics-calibrated lead time matching our 4-tier pass speeds
                exp_spd = 2.1 if raw_dist < 92.0 else (3.4 if raw_dist < 210.0 else 4.8)
                t_lead = clamp(raw_dist / exp_spd, 3.0, 15.0)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 32.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 32.0, pitch_hh - 32.0)

                aim_px, aim_py = lead_x, lead_y
                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps, 22.5)
                used_bank = False
                if blk >= 0.54:
                    if bx < pitch_hw - 160.0 and lead_x > bx + 65.0 and raw_dist < 480.0:
                        bank = find_bank_pass_point(bx, by, lead_x, lead_y, opps, pitch_hh, br)
                        if bank is not None:
                            aim_px, aim_py, blk = bank
                            used_bank = True
                        else:
                            continue
                    else:
                        continue

                gb1 = lane_blocked_score(lead_x, lead_y, pitch_hw, -aim_corner_y, opps, 22.0)
                gb2 = lane_blocked_score(lead_x, lead_y, pitch_hw, aim_corner_y, opps, 22.0)
                min_gblk = gb1 if gb1 < gb2 else gb2

                recv_opp_d2 = 90000.0
                for ox, oy, _, _, _ in opps:
                    d2o = (ox - lead_x) ** 2 + (oy - lead_y) ** 2
                    if d2o < recv_opp_d2:
                        recv_opp_d2 = d2o
                recv_space = sq(recv_opp_d2)
                if recv_space < 34.0:
                    continue

                val = (
                    (lead_x - bx) * 0.0115
                    - blk * 2.35
                    - min_gblk * 0.95
                    + (150.0 if recv_space > 150.0 else recv_space) * 0.0095
                    + mstam * 0.20
                    - (0.20 if used_bank else 0.0)
                )
                is_tapin = False

                # 1. Deep corner / byline weighted cutback into penalty spot or far post
                if in_attack_corner and lead_x > pitch_hw - 295.0 and abs(lead_y) < goal_hh + 44.0:
                    val += 4.6
                    is_tapin = True
                # 2. Segundo Palo cross-box tap-in (lateral GK displacement!)
                elif (
                    lead_x > 335.0
                    and abs(lead_y) < goal_hh + 42.0
                    and abs(lead_y - opp_gk[1]) > 50.0
                ):
                    val += 4.0 + (1.60 if opp_gk_rushing else 0.0)
                    is_tapin = True
                # 3. Half-space cutback to central penalty spot
                elif (
                    bx > 445.0
                    and abs(by) > 94.0
                    and lead_x > 360.0
                    and abs(lead_y) < 76.0
                    and min_gblk < 0.45
                ):
                    val += 3.5
                    is_tapin = True
                elif lead_x > 300.0 and abs(lead_y) < goal_hh + 56.0:
                    val += 1.65

                # 4. Stateful 1-2 Pared return / third-man bonus
                if pared_active and i == mem.last_passer_slot and lead_x > bx + 20.0 and blk < 0.34:
                    val += 1.25

                # 5. Fast vertical counter switch & accordion diagonal switch
                if bx < 120.0 and (lead_x - bx) > 155.0 and recv_space > 82.0 and blk < 0.36:
                    val += 1.70
                elif bx < 120.0 and (lead_x - bx) > 145.0 and recv_space > 78.0:
                    val += 1.30
                if (lead_y * by < -1800.0) and abs(lead_y - by) > 130.0 and recv_space > 80.0 and lead_x > bx + 45.0:
                    val += 1.20

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = (aim_px, aim_py)
                    pass_dist = raw_dist
                    cross_box_tapin = is_tapin
                    is_bank_pass = used_bank

        # =========================================================
        # COMPUTE ACTIONS PER PLAYER
        # =========================================================
        out: list[int] = [NONE] * team_size

        for slot in range(team_size):
            px, py, pvx, pvy, pr, kick_cd, pstam = mates[slot]
            kick_range = pr + br + kick_margin
            dx_ball = bx - px
            dy_ball = by - py
            dist_ball = sq(dx_ball * dx_ball + dy_ball * dy_ball)
            can_kick = (dist_ball <= kick_range) and (kick_cd == 0)

            tx, ty = px, py
            arrive_tau = 8.0
            want_sprint = False
            park_dist = 1.3
            want_kick = False
            kick_tier = KICK_STD

            # =========================================================
            # ROLE 1: PORTERO (ANGLE-BISECTOR GK + SPRINT SAVES + REST)
            # =========================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_box = (bx < -pitch_hw + 225.0) and (abs(by) < goal_hh + 75.0)
                gk_is_fastest = (gk_tti <= best_mate_tti + 1) and (gk_tti <= best_opp_tti + 2)

                if shot_threat:
                    save_t = max(1, min(shot_t, gk_tti))
                    sx, sy, _, _ = traj[min(save_t, len(traj) - 1)]
                    tx = clamp(sx - 5.0, -pitch_hw + 16.0, -pitch_hw + 140.0)
                    ty = clamp(sy, -goal_hh + 14.0, goal_hh - 14.0)
                    arrive_tau = 2.3
                    want_sprint = (pstam > 0.10) and (shot_t <= 36 or (shot_t <= 48 and abs(ty - py) > 36.0))
                elif in_box and gk_is_fastest and bx < -pitch_hw + 185.0:
                    flank_off = 0.0
                    if opp_ball_dist > 55.0:
                        flank_off = -7.0 if gk_iy >= 0.0 else 7.0
                    tx = gk_ix - 12.0
                    ty = gk_iy + flank_off
                    arrive_tau = 3.0
                    want_sprint = (pstam > 0.35) and (best_opp_tti <= gk_tti + 5)
                else:
                    tx, ty = gk_angle_bisector_pos(bx, by, bvx, bvy, pitch_hw, goal_hh)
                    arrive_tau = 5.4
                    park_dist = 8.0 if (bx > -200.0 and pstam < 0.96) else 2.2

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    gk_tier = KICK_POWER if (shot_threat and pstam >= 0.55) else KICK_STD
                    imp = eff_kick_impulse(gk_tier, pstam)
                    vx_a = bvx + imp * nx
                    vy_a = bvy + imp * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.85:
                        want_kick = True
                        kick_tier = gk_tier

            # =========================================================
            # ROLE 2: PORTADOR (PRIMARY BALL-WINNER / 4-TIER ORCHESTRATOR)
            # =========================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = opp_ball_dist
                contested_race = (best_opp_tti <= p_tti + 4)

                # Use POWER (192) for shots when fresh enough or close/lethal, else STD
                shot_tier_pref = KICK_POWER if (pstam >= 0.35 or bx > 450.0) else KICK_STD
                pref_shot_imp = eff_kick_impulse(shot_tier_pref, pstam)

                if bx > 90.0 or opp_gk_off_line:
                    shot_y, shot_blk, shot_gk_marg = evaluate_best_shot_corner(
                        ix, iy, opps, opp_gk, pitch_hw, aim_corner_y,
                        shot_impulse=pref_shot_imp,
                        ball_vx=ivx,
                        rebound_bias=rebound_ready,
                    )
                else:
                    shot_y = -aim_corner_y if opp_gk[1] >= 0.0 else aim_corner_y
                    shot_blk = 1.0
                    shot_gk_marg = -50.0

                in_def_danger = (bx < -pitch_hw * 0.42) and (best_opp_tti <= p_tti + 10)
                shoot_min_x = 10.0 if opp_gk_off_line else 155.0
                in_shoot_zone = (bx > shoot_min_x) and (abs(by) < goal_hh + 165.0) and (not in_attack_corner)

                aiming_at_pass = False
                want_drive_dribble = False
                planned_tier = KICK_STD

                if is_kickoff:
                    # Crisp sprint-to-kickoff STANDARD drive to bursting wing Ala!
                    aim_x = pitch_hw * 0.66
                    aim_y = mem.kickoff_dir * 112.0
                    planned_tier = KICK_STD
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 100.0:
                        aim_x, aim_y = pass_target_pt
                        aiming_at_pass = True
                        planned_tier = KICK_MED if pass_dist < 200.0 else KICK_STD
                    else:
                        aim_x = bx + 420.0
                        flank_sign = 1.0 if by >= 0.0 else -1.0
                        if abs(by) < 40.0:
                            flank_sign = 1.0 if nearest_opp_ball[1] < by else -1.0
                        aim_y = clamp(flank_sign * max(abs(by) * 1.15, 195.0), -pitch_hh + 42.0, pitch_hh - 42.0)
                        planned_tier = KICK_POWER if (bx < -520.0 and opp_close < 55.0 and pstam >= 0.55) else KICK_STD
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                        aiming_at_pass = True
                        planned_tier = KICK_SOFT if pass_dist < 92.0 else (KICK_MED if pass_dist < 215.0 else KICK_STD)
                    else:
                        aim_x = pitch_hw - 145.0
                        aim_y = -28.0 if by > 0.0 else 28.0
                        planned_tier = KICK_MED
                elif in_shoot_zone:
                    aim_x, aim_y = pitch_hw, shot_y
                    planned_tier = shot_tier_pref
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and abs(by) > (42.0 if opp_gk_rushing else 50.0)
                        and not (bx > 505.0 and shot_blk < 0.28 and shot_gk_marg > 5.0)
                    ):
                        aim_x, aim_y = pass_target_pt
                        aiming_at_pass = True
                        planned_tier = KICK_SOFT if pass_dist < 92.0 else (KICK_MED if pass_dist < 215.0 else KICK_STD)
                    elif (
                        shot_blk > 0.54
                        and pass_target_slot != -1
                        and best_pass_val > 1.25
                        and not (rebound_ready and bx > 450.0 and shot_blk < 0.75)
                    ):
                        aim_x, aim_y = pass_target_pt
                        aiming_at_pass = True
                        planned_tier = KICK_STD if is_bank_pass else (KICK_SOFT if pass_dist < 92.0 else (KICK_MED if pass_dist < 210.0 else KICK_STD))
                    elif bx > 395.0 and shot_blk > 0.52 and abs(by) > 75.0:
                        # 1-bounce POWER bank-shot off sideline into far corner around compact low block!
                        far_y = -aim_corner_y if by > 0.0 else aim_corner_y
                        bank_shot = find_bank_pass_point(ix, iy, pitch_hw, far_y, opps, pitch_hh, br)
                        if bank_shot is not None:
                            aim_x, aim_y = bank_shot[0], bank_shot[1]
                            planned_tier = KICK_POWER if pstam >= 0.32 else KICK_STD
                elif pass_target_slot != -1 and bx > -320.0 and (opp_close < 130.0 or best_pass_val > 1.60 or is_bank_pass):
                    aim_x, aim_y = pass_target_pt
                    aiming_at_pass = True
                    if is_bank_pass:
                        planned_tier = KICK_STD
                    elif pass_dist > 370.0 and pstam >= 0.65:
                        planned_tier = KICK_POWER
                    elif pass_dist >= 210.0:
                        planned_tier = KICK_STD
                    elif pass_dist < 92.0 and bx > 260.0:
                        planned_tier = KICK_SOFT
                    else:
                        planned_tier = KICK_MED
                elif 100.0 < bx < 520.0 and shot_blk > 0.38 and opp_close > 65.0:
                    # Half-Space Carry/Drag: dislocate Fixo & GK before POWER rocket or weighted cutback!
                    want_drive_dribble = True
                    top_blk = lane_blocked_score(ix, iy, min(pitch_hw - 110.0, ix + 240.0), -145.0, opps, 26.0)
                    bot_blk = lane_blocked_score(ix, iy, min(pitch_hw - 110.0, ix + 240.0), 145.0, opps, 26.0)
                    hs_sign = -1.0 if top_blk <= bot_blk else 1.0
                    aim_x = min(pitch_hw - 95.0, ix + 250.0)
                    aim_y = hs_sign * 145.0
                else:
                    aim_x, aim_y = pitch_hw, shot_y * 0.60

                gx = aim_x - ix
                gy = aim_y - iy
                g_len = max(1e-4, sq(gx * gx + gy * gy))
                aim_nx, aim_ny = gx / g_len, gy / g_len

                if (not we_have_control) and bx < 220.0 and abs(by) > 60.0:
                    shadow_y = -0.18 if by > 0.0 else 0.18
                    sn_x = aim_nx
                    sn_y = aim_ny + shadow_y
                    sl = max(1e-4, sq(sn_x * sn_x + sn_y * sn_y))
                    strike_nx, strike_ny = sn_x / sl, sn_y / sl
                else:
                    strike_nx, strike_ny = velocity_compensated_kick_dir(
                        aim_nx, aim_ny, ivx, ivy, eff_kick_impulse(planned_tier, pstam)
                    )

                strike_dist = pr + br * 0.70
                app_x = ix - strike_nx * strike_dist
                app_y = iy - strike_ny * strike_dist

                behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
                perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

                if behind_ball > -4.0:
                    if perp_err < 16.0 and dist_ball < 88.0:
                        tx = ix + strike_nx * 6.0
                        ty = iy + strike_ny * 6.0
                        arrive_tau = 1.9 if contested_race else 2.4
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

                # Disciplined Primary Sprint Policy: Kickoff first-touch + 50/50 duels + Carry-to-Rocket stacking!
                if is_kickoff and pstam > 0.72:
                    want_sprint = True
                elif contested_race and p_tti <= 14:
                    if pstam > 0.52 or ((bx < -220.0 or bx > 260.0) and pstam > 0.28):
                        want_sprint = True
                elif (
                    we_have_control
                    and behind_ball > -4.0
                    and perp_err < 16.0
                    and bx > 240.0
                    and pstam > 0.48
                ):
                    # Sprint-drive through the ball to stack +3.2 u/tick onto our POWER (6.5) rocket!
                    want_sprint = True
                elif want_drive_dribble and bx > 240.0 and pstam > 0.58:
                    want_sprint = True

                # --- Physics-Exact 4-Tier Kick & POWER Rocket Decision ---
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball

                    # 1. True Physics xG Shot Gate with POWER (6.5) / STD rocket impulse!
                    s_imp = eff_kick_impulse(shot_tier_pref, pstam)
                    svx = bvx + s_imp * nx
                    svy = bvy + s_imp * ny
                    sv_mag = sq(svx * svx + svy * svy)
                    if not is_kick_own_goal_risk(bx, by, svx, svy, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, t_goal = ray_crosses_x(
                            bx, by, svx, svy, pitch_hw, pitch_hh, br, 68
                        )
                        if hits_goal and abs(y_goal) <= safe_goal_y and svx > 1.35:
                            pred_gk_y = clamp(
                                opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[min(t_goal, 12)],
                                -safe_goal_y,
                                safe_goal_y,
                            )
                            gk_reach_t = REACH_RADIUS[min(t_goal, MAX_PRED_TICKS)] * 0.76 * (0.65 + 0.35 * opp_gk[4]) + 20.0
                            gk_gap = abs(y_goal - pred_gk_y)

                            sweeper_exposed = (
                                opp_gk_off_line
                                and lane_blocked_score(bx, by, pitch_hw, y_goal, opps, 21.0) < 0.30
                            )
                            unsaveable_shot = (gk_gap > gk_reach_t) and (bx > 230.0)
                            power_rocket = (
                                (bx > 330.0)
                                and (sv_mag > 6.1)
                                and (gk_gap > gk_reach_t * 0.56)
                                and (lane_blocked_score(bx, by, pitch_hw, y_goal, opps, 20.0) < 0.32)
                            )
                            close_rocket = (bx > 445.0 and sv_mag > 5.0) or (bx > 510.0 and sv_mag > 4.3)
                            rebound_shot_ok = (
                                rebound_ready
                                and bx > 350.0
                                and sv_mag > 5.2
                                and gk_gap > gk_reach_t * 0.48
                                and lane_blocked_score(bx, by, pitch_hw, y_goal, opps, 20.0) < 0.28
                            )
                            pressured_shot = (bx > 345.0) and (opp_close < 64.0) and (gk_gap > 32.0)

                            if (
                                (sweeper_exposed or unsaveable_shot or power_rocket or close_rocket or rebound_shot_ok or pressured_shot)
                                and not (aiming_at_pass and cross_box_tapin and not (unsaveable_shot and bx > 440.0))
                            ):
                                want_kick = True
                                kick_tier = shot_tier_pref

                    # 2. Non-shot kicks (SOFT / MED / STD / POWER)
                    if not want_kick:
                        p_imp = eff_kick_impulse(planned_tier, pstam)
                        vx_a = bvx + p_imp * nx
                        vy_a = bvy + p_imp * ny
                        v_mag = sq(vx_a * vx_a + vy_a * vy_a)

                        if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                            if in_def_danger and vx_a > 1.05:
                                want_kick = True
                                kick_tier = planned_tier
                            elif opp_close < 44.0 and bspeed2 < 0.56 and vx_a > 0.65:
                                want_kick = True
                                kick_tier = KICK_STD
                            elif v_mag > 0.90:
                                cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                                urgent = (opp_close < 62.0) or (best_opp_tti <= p_tti + 3)
                                if in_attack_corner and cos_align > (0.76 if urgent else 0.80):
                                    want_kick = True
                                    kick_tier = planned_tier
                                elif aiming_at_pass and cos_align > (0.78 if urgent else (0.90 if is_bank_pass else (0.83 if cross_box_tapin else 0.86))):
                                    want_kick = True
                                    kick_tier = planned_tier
                                    mem.last_passer_slot = slot
                                    mem.last_pass_target = pass_target_slot
                                    mem.last_pass_tick = tick
                                elif bx > 240.0 and cos_align > (0.84 if urgent else 0.91) and opp_close < 86.0:
                                    want_kick = True
                                    kick_tier = KICK_MED if bx < 360.0 else KICK_STD
                                elif opp_close < 76.0 and cos_align > 0.78 and vx_a > 0.80:
                                    want_kick = True
                                    kick_tier = KICK_MED if bx > -80.0 else KICK_STD
                                elif is_kickoff and cos_align > 0.82:
                                    want_kick = True
                                    kick_tier = KICK_STD

            # =========================================================
            # ROLE 3: CIERRE / FIXO (DISCIPLINED EQUILIBRIO ANCHOR)
            # =========================================================
            elif slot == cb_slot:
                cb_tti, cb_ix, cb_iy, _, _ = mate_tti[slot]
                if is_kickoff:
                    tx, ty = -230.0, 0.0
                    arrive_tau = 7.0
                    park_dist = 10.0
                elif cb_tti <= 10 and cb_tti <= best_opp_tti + 1 and bx < 160.0:
                    tx, ty = cb_ix - 10.0, cb_iy
                    arrive_tau = 3.1
                    want_sprint = (pstam > 0.45) and (best_opp_tti <= cb_tti + 4)
                elif we_have_control:
                    tx = clamp(bx - 220.0, -pitch_hw + 150.0, cierre_max_x)
                    ty = clamp(by * 0.42, -138.0, 138.0)
                    # Anti-counter lurker tracking in possession (neutralizes CortoMuso cherry-pickers!)
                    if bx > 140.0:
                        lurker = None
                        lurker_x = 1e9
                        for ox, oy, _, _, _ in opps:
                            if ox < bx - 50.0 and ox < 185.0 and ox < lurker_x:
                                lurker_x = ox
                                lurker = (ox, oy)
                        if lurker is not None:
                            tx = min(tx, max(-pitch_hw + 145.0, lurker[0] - 36.0))
                            ty = clamp(ty * 0.55 + lurker[1] * 0.45, -155.0, 155.0)
                    arrive_tau = 6.8
                    park_dist = 14.0 if pstam < 0.92 else 4.0
                else:
                    if bx < -255.0 and abs(by) > 165.0:
                        tx = clamp(bx - 95.0, -pitch_hw + 115.0, -230.0)
                        ty = clamp(by * 0.42, -95.0, 95.0)
                    elif bx < -340.0:
                        tx = clamp(bx - 125.0, -pitch_hw + 115.0, -200.0)
                        ty = clamp(by * 0.54, -115.0, 115.0)
                    else:
                        shift = -40.0 if protect_lead else 0.0
                        tx = clamp(bx * 0.62 + (-pitch_hw) * 0.38 + shift, -pitch_hw + 135.0, 65.0)
                        ty = clamp(by * 0.52, -145.0, 145.0)
                    if danger_opp[0] < bx - 30.0 and danger_opp[0] < -55.0 and abs(danger_opp[1]) < 175.0:
                        tx = min(tx, danger_opp[0] - 28.0)
                        ty = ty * 0.45 + danger_opp[1] * 0.55
                    arrive_tau = 5.0
                    # Urgent counter-recovery sprint if caught ahead of ball or deepest lurker!
                    want_sprint = (pstam > 0.28) and (
                        ((px > tx + 65.0) and (bx < 80.0))
                        or (danger_opp[0] < bx and px > danger_opp[0] - 15.0 and bx < 220.0)
                    )

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    imp = eff_kick_impulse(KICK_STD, pstam)
                    vx_a = bvx + imp * nx
                    vy_a = bvy + imp * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2:
                            want_kick = True
                            kick_tier = KICK_POWER if pstam >= 0.35 else KICK_STD
                        elif vx_a > 0.95:
                            want_kick = True
                            kick_tier = KICK_STD

            # =========================================================
            # ROLE 4 & 5: ALAS (EXPLOSIVE SEGUNDO PALO + CUTBACK POCKET)
            # =========================================================
            else:
                is_top = (slot == wing_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                if is_kickoff:
                    burst = (mem.kickoff_dir < 0.0 and is_top) or (mem.kickoff_dir > 0.0 and not is_top)
                    tx = 64.0 if burst else -55.0
                    ty = lane_sign * 142.0
                    arrive_tau = 5.2
                    want_sprint = burst and (pstam > 0.65)
                elif w_tti <= 18 and w_tti <= best_opp_tti + 2 and bx > 90.0:
                    # Velocity-compensated POWER one-timer redirection into open corner!
                    w_tier = KICK_POWER if pstam >= 0.22 else KICK_STD
                    w_imp = eff_kick_impulse(w_tier, pstam)
                    w_shot_y, _, _ = evaluate_best_shot_corner(
                        w_ix, w_iy, opps, opp_gk, pitch_hw, aim_corner_y,
                        shot_impulse=w_imp, fast=True,
                    )
                    wgx = pitch_hw - w_ix
                    wgy = w_shot_y - w_iy
                    wgl = max(1e-4, sq(wgx * wgx + wgy * wgy))
                    wsnx, wsny = velocity_compensated_kick_dir(wgx / wgl, wgy / wgl, w_ivx, w_ivy, w_imp)
                    tx = w_ix - wsnx * (pr + br * 0.68)
                    ty = w_iy - wsny * (pr + br * 0.68)
                    arrive_tau = 2.3
                    want_sprint = (pstam > 0.18)
                elif attack_shot_live:
                    # Dual-zone Rebound Engineering: sprint-crash far post & spill zone!
                    if not ball_on_my_side:
                        tx = pitch_hw - 98.0
                        ty = lane_sign * 50.0
                        arrive_tau = 3.1
                    else:
                        tx = pitch_hw - 148.0
                        ty = lane_sign * 26.0
                        arrive_tau = 3.4
                    want_sprint = (pstam > 0.35)
                elif we_have_control:
                    if not ball_on_my_side:
                        if bx > 140.0:
                            tx = clamp(bx + 205.0, 455.0, pitch_hw - 78.0)
                            ty = lane_sign * clamp(92.0 - max(0.0, (bx - 210.0) * 0.21), 40.0, 96.0)
                            arrive_tau = 4.8
                            # Coordinated Segundo Palo burst into the far post!
                            want_sprint = (bx > 180.0) and (pstam > 0.45) and ((tx - px) ** 2 + (ty - py) ** 2 > 2500.0)
                        else:
                            tx = clamp(bx + 295.0, 20.0, pitch_hw - 88.0)
                            ty = lane_sign * 140.0
                            arrive_tau = 6.0
                            park_dist = 16.0 if pstam < 0.92 else 4.0
                    else:
                        if in_attack_corner:
                            tx = pitch_hw - 148.0
                            ty = -lane_sign * 22.0
                            arrive_tau = 5.0
                        elif bx > 360.0:
                            tx = clamp(bx - 35.0, 390.0, pitch_hw - 155.0)
                            ty = lane_sign * 72.0
                            arrive_tau = 5.4
                        else:
                            tx = clamp(bx + 95.0, -210.0, pitch_hw - 150.0)
                            ty = lane_sign * 188.0
                            arrive_tau = 6.0
                            park_dist = 15.0 if pstam < 0.90 else 4.0
                else:
                    if ball_on_my_side:
                        if trap_active:
                            tx = clamp(bx - 52.0, -pitch_hw + 165.0, 195.0)
                            ty = clamp(by - lane_sign * 40.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                            arrive_tau = 4.3
                        else:
                            tx = clamp(bx - 115.0, -pitch_hw + 185.0, 220.0)
                            ty = clamp(by * 0.72 + lane_sign * 40.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                            arrive_tau = 6.0
                            park_dist = 14.0 if pstam < 0.88 else 4.0
                    else:
                        if far_post_threat is not None and (far_post_threat[1] * lane_sign > 0.0):
                            tx = clamp(far_post_threat[0] - 28.0, -pitch_hw + 145.0, 160.0)
                            ty = clamp(far_post_threat[1] * 0.85, -165.0, 165.0)
                            arrive_tau = 4.8
                            want_sprint = (pstam > 0.35) and ((tx - px) ** 2 + (ty - py) ** 2 > 3025.0)
                        elif bx < -180.0:
                            tx = clamp(bx + 235.0, -250.0, 165.0)
                            ty = lane_sign * 110.0
                            arrive_tau = 6.2
                            park_dist = 16.0 if pstam < 0.92 else 4.0
                        else:
                            tx = clamp(bx - 75.0, -pitch_hw + 210.0, 235.0)
                            ty = lane_sign * 92.0
                            arrive_tau = 6.2
                            park_dist = 14.0 if pstam < 0.88 else 4.0

                # Opportunistic POWER one-timer finish / SOFT-MED third-man layoff / clear
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    w_shot_tier = KICK_POWER if pstam >= 0.22 else KICK_STD
                    w_imp = eff_kick_impulse(w_shot_tier, pstam)
                    vx_a = bvx + w_imp * nx
                    vy_a = bvy + w_imp * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.05:
                            want_kick = True
                            kick_tier = w_shot_tier
                        elif bx > 430.0:
                            other_ala = wing_bot if is_top else wing_top
                            if other_ala != -1:
                                omx, omy = mates[other_ala][0], mates[other_ala][1]
                                if omx > 450.0 and abs(omy - opp_gk[1]) > 48.0:
                                    ldx, ldy = omx - bx, omy - by
                                    ld = sq(ldx * ldx + ldy * ldy)
                                    lay_tier = KICK_SOFT if ld < 92.0 else (KICK_MED if ld < 215.0 else KICK_STD)
                                    limp = eff_kick_impulse(lay_tier, pstam)
                                    lvx = bvx + limp * nx
                                    lvy = bvy + limp * ny
                                    lvm = sq(lvx * lvx + lvy * lvy)
                                    if 55.0 < ld < 310.0 and lvm > 1.2:
                                        if (lvx * ldx + lvy * ldy) / (lvm * ld) > 0.87:
                                            want_kick = True
                                            kick_tier = lay_tier
                        elif vx_a > 1.35 and bx < -120.0:
                            want_kick = True
                            kick_tier = KICK_STD

            # --- Anti-Clumping Teammate Separation ---
            if slot != best_gk:
                sep_x = 0.0
                sep_y = 0.0
                min_sep = 48.0 if slot != best_prim else 34.0
                min_sep2 = min_sep * min_sep
                for j in range(team_size):
                    if j == slot:
                        continue
                    mx, my = mates[j][0], mates[j][1]
                    sdx = px - mx
                    sdy = py - my
                    sd2 = sdx * sdx + sdy * sdy
                    if 1e-6 < sd2 < min_sep2:
                        sd = sq(sd2)
                        push = (min_sep - sd) * 1.1
                        sep_x += (sdx / sd) * push
                        sep_y += (sdy / sd) * push
                tx += sep_x
                ty += sep_y

            bits = steer_to_point(
                px, py, pvx, pvy, tx, ty,
                arrive_tau=arrive_tau,
                stamina=pstam,
                want_sprint=want_sprint,
                park_dist=park_dist,
            )
            if want_kick:
                bits = (bits & ~SPRINT) | KICK | kick_tier

            if team == 1:
                bits = mirror_bits_x(bits)

            out[slot] = bits

        return out


def main() -> None:
    bot = SegundoPaloBot()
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
