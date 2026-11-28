#!/usr/bin/env python3
"""
MagnusScouter05 (team_05, tournament_v5 — Full Physics Edition: Stamina + 4-Tier Kick + 2D Magnus Curve + 6-Stat Zero-Sum + 60 FPS)
Pure Python 3 stdlib 5v5 HaxBall Bot for `huge` stadium (`1500x640`, `--stamina --variable-kick --curve-shots --player-stats --timeout-ms 16`).

Tactical & Engineering Architecture:
  1. Exact 2D Magnus + Wall-English Physics Predictor:
     - Zero-allocation 64-tick trajectory buffer with fast spinless path and exact Magnus path
       (v += 0.015 * omega * (-vy, vx), wall bounce 0.50x + 0.08 * omega * speed english, 0.985 spin damping).
     - Exact chirality-preserving Blue-side canonicalization (x -> -x, vx -> -vx, omega -> -omega, curve -> -curve).
  2. Real-Time Kinematic + Spin Opponent-Stat Estimator (defeating `fogOfStats = true`):
     - Reconstructs opponent max_stamina, cruise_accel, sprint_mult, max_kick_strength (accounting for
       dual linear+curve stamina deductions), stamina_regen_max, and max_spin_impulse in O(5)/tick.
  3. 6-Stat Zero-Sum "Ultra-Wall + Curve Cannons" Roster (R4_PureTank):
     - Slot 0 (GK):  cruise=+1.00, sprint=+0.84, kick=-1.00, stamina=-0.84, regen=+1.00, finesse=-1.00 (0.195 cap dive + 0.0085 MAX regen!)
     - Slot 1 (Fixo): cruise=+1.00, sprint=-1.00, kick=+1.00, stamina=+1.00, regen=-1.00, finesse=-1.00 (0.125 cruise + 7.20 cannon + 1.25 tank!)
     - Slots 2-4 (Curve Cannons): cruise=+1.00, sprint=-1.00, kick=+1.00, stamina=0.00, regen=-1.00, finesse=0.00 (7.20 cannon + 1.00 tank + 0.65 spin)
  4. Multi-Candidate Curved Finishing & Anti-Defender Curved Passing:
     - Evaluates straight + curved shots (-100/-60/0/+60/+100) along exact Magnus arcs for blocker clearance,
       GK reach margin, and linear-GK deception; bends passes around pinching defenders.
  5. 60 FPS (`--timeout-ms 16 --batch-size 10`) Zero-Fault Hot Loop:
     - O(1) compass-sector steering, gc.disable(), pre-allocated buffers, direct f-string IPC serialization.
"""

from __future__ import annotations

import gc
import json
import math
import sys

# Action bitmask constants (1-byte 0..=255)
NONE = 0
UP = 1 << 0
DOWN = 1 << 1
LEFT = 1 << 2
RIGHT = 1 << 3
KICK = 1 << 4
SPRINT = 1 << 5

# 2-bit kick power tiers (bits 6..=7)
TIER_STANDARD = 0 << 6  # 0   (1.00x impulse, 0.12 stamina)
TIER_SOFT = 1 << 6      # 64  (0.40x impulse, 0.04 stamina)
TIER_MEDIUM = 2 << 6    # 128 (0.70x impulse, 0.08 stamina)
TIER_POWER = 3 << 6     # 192 (1.30x impulse, 0.22 stamina)

KICK_STANDARD = KICK | TIER_STANDARD
KICK_SOFT = KICK | TIER_SOFT
KICK_MEDIUM = KICK | TIER_MEDIUM
KICK_POWER = KICK | TIER_POWER

MULT_STANDARD = 1.00
MULT_SOFT = 0.40
MULT_MEDIUM = 0.70
MULT_POWER = 1.30

COST_STANDARD = 0.12
COST_SOFT = 0.04
COST_MEDIUM = 0.08
COST_POWER = 0.22

# Base physics constants (huge stadium: 1500x640, goal 210, kickoff_radius 100)
BASE_PLAYER_ACCEL = 0.100
PLAYER_DAMPING = 0.96
INV_PLAYER_DAMPING = 1.0 / PLAYER_DAMPING
BALL_DAMPING = 0.99
INV_BALL_DAMPING = 1.0 / BALL_DAMPING
BALL_WALL_RESTITUTION = 0.5
BASE_KICK_STRENGTH = 5.0
GOALPOST_RADIUS = 8.0
BASE_MAX_SPEED = BASE_PLAYER_ACCEL / (1.0 - PLAYER_DAMPING)  # 2.5
MATCH_TICKS = 10800

# 2D Magnus curve physics constants (exact match to haxball-core)
MAGNUS_COEF = 0.015
SPIN_DAMPING = 0.985
INV_SPIN_DAMPING = 1.0 / SPIN_DAMPING
WALL_SPIN_RETENTION = 0.50
WALL_ENGLISH_COEF = 0.08
KICK_SPIN_CARRYOVER = 0.25
BASE_CURVE_STAM_COST = 0.10

# 6-stat zero-sum 5-player roster (each slot sums strictly to 0.0, values in [-1.0, +1.0])
# Validated via Pre-Season Self-Play Roster Ladder: R4_PureTank beat R0 (9-4), R1 (13-8 via R0), R5 (15-5)
ROSTER_WEIGHTS = [
    {"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -1.00, "regen": -0.84, "finesse": -1.00},  # Slot 0: Max-Cap Cannon GK (Pre-MD4 1-slot upgrade: 0.195 cap dive + 7.20 cannon!)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 1.00, "regen": -1.00, "finesse": -1.00},  # Slot 1: Titan Cannon Fixo (0.125 cruise + 7.20 kick + 1.25 tank)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.00, "regen": -1.00, "finesse": 0.00},   # Slot 2: Maestro Curve Cannon (7.20 kick + 1.00 tank + 0.65 spin)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.00, "regen": -1.00, "finesse": 0.00},   # Slot 3: Curve Cannon Top (7.20 kick + 1.00 tank + 0.65 spin)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.00, "regen": -1.00, "finesse": 0.00},   # Slot 4: Curve Cannon Bot (7.20 kick + 1.00 tank + 0.65 spin)
]

INV_SQRT2 = 0.7071067811865475
TAN_67_5 = 2.414213562373095
_TTI_STEPS = (4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64)
_CURVE_CANDS = (0, -100, 100, -58, 58)

_sqrt = math.sqrt
_hypot = math.hypot

# Precomputed base player kinematics tables for t = 0..65 ticks (at 1.0x base accel = 0.100)
MAX_PRED_TICKS = 65
TRAJ_TICKS = 64
DRIFT_FACTOR = [0.0] * (MAX_PRED_TICKS + 1)
REACH_RADIUS = [0.0] * (MAX_PRED_TICKS + 1)
_d = 1.0
for _t in range(1, MAX_PRED_TICKS + 1):
    _d *= PLAYER_DAMPING
    DRIFT_FACTOR[_t] = (1.0 - _d) / (1.0 - PLAYER_DAMPING) * PLAYER_DAMPING
    REACH_RADIUS[_t] = BASE_MAX_SPEED * (_t - (1.0 - _d) / (1.0 - PLAYER_DAMPING))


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
    arrive_tau: float,
    stamina: float,
    stam_ratio: float,
    cruise_accel: float,
    sprint_mult: float,
    want_sprint: bool,
    idle_deadband: float,
    _sqrt=_sqrt,
) -> int:
    """O(1) exact geometric 8-way PD steering controller with stamina, sprint & active-rest deadband."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    v2 = pvx * pvx + pvy * pvy

    if idle_deadband > 0.0 and d2 <= idle_deadband * idle_deadband and v2 < 0.45:
        return NONE
    if d2 < 1.69 and v2 < 0.025:
        return NONE

    can_sprint = want_sprint and (stamina > 0.06) and (d2 > 144.0)
    accel = cruise_accel * (0.65 + 0.35 * stam_ratio)
    if can_sprint:
        accel *= sprint_mult
    max_speed = accel * 25.0

    dist = _sqrt(d2)
    speed = dist / arrive_tau
    if speed > max_speed:
        speed = max_speed
    inv_d = speed / dist if dist > 1e-6 else 0.0
    vdx = dx * inv_d
    vdy = dy * inv_d

    # Exact O(1) compass-sector quantization in pre-damping acceleration space
    tvx = vdx * INV_PLAYER_DAMPING - pvx
    tvy = vdy * INV_PLAYER_DAMPING - pvy
    atx = tvx if tvx >= 0.0 else -tvx
    aty = tvy if tvy >= 0.0 else -tvy

    if atx > TAN_67_5 * aty:
        dot = atx
        best_bits = RIGHT if tvx > 0.0 else LEFT
    elif aty > TAN_67_5 * atx:
        dot = aty
        best_bits = DOWN if tvy > 0.0 else UP
    else:
        dot = (atx + aty) * INV_SQRT2
        best_bits = (RIGHT if tvx > 0.0 else LEFT) | (DOWN if tvy > 0.0 else UP)

    if dot <= 0.5 * accel:
        return NONE
    if can_sprint:
        return best_bits | SPRINT
    return best_bits


def fill_ball_trajectory(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    bomega: float,
    br: float,
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
    tx_l: list[float],
    ty_l: list[float],
    tvx_l: list[float],
    tvy_l: list[float],
    ticks: int = TRAJ_TICKS,
    _bdamp: float = BALL_DAMPING,
    _rest: float = BALL_WALL_RESTITUTION,
    _mcoef: float = MAGNUS_COEF,
    _sdamp: float = SPIN_DAMPING,
    _wret: float = WALL_SPIN_RETENTION,
    _weng: float = WALL_ENGLISH_COEF,
    _hypot=_hypot,
) -> None:
    """Fill pre-allocated trajectory buffers with exact Magnus curve, wall english & damping."""
    tx_l[0] = bx
    ty_l[0] = by
    tvx_l[0] = bvx
    tvy_l[0] = bvy
    x, y, vx, vy = bx, by, bvx, bvy
    max_x = pitch_hw - br
    max_y = pitch_hh - br
    neg_max_x = -max_x
    neg_max_y = -max_y
    goal_open_y = goal_hh - br * 0.5

    if -1e-5 < bomega < 1e-5:
        if -0.02 < vx < 0.02 and -0.02 < vy < 0.02:
            for t in range(1, ticks + 1):
                tx_l[t] = x
                ty_l[t] = y
                tvx_l[t] = 0.0
                tvy_l[t] = 0.0
            return
        for t in range(1, ticks + 1):
            x += vx
            y += vy
            if y > max_y:
                y = max_y - (y - max_y) * _rest
                vy = -abs(vy) * _rest
            elif y < neg_max_y:
                y = neg_max_y + (neg_max_y - y) * _rest
                vy = abs(vy) * _rest

            if y > goal_open_y or y < -goal_open_y:
                if x > max_x:
                    x = max_x - (x - max_x) * _rest
                    vx = -abs(vx) * _rest
                elif x < neg_max_x:
                    x = neg_max_x + (neg_max_x - x) * _rest
                    vx = abs(vx) * _rest

            vx *= _bdamp
            vy *= _bdamp
            tx_l[t] = x
            ty_l[t] = y
            tvx_l[t] = vx
            tvy_l[t] = vy
    else:
        om = bomega
        for t in range(1, ticks + 1):
            if om != 0.0:
                m = _mcoef * om
                nvx = vx - m * vy
                nvy = vy + m * vx
                vx = nvx
                vy = nvy

            x += vx
            y += vy

            if y > max_y:
                pre_spd = _hypot(vx, vy)
                y = max_y - (y - max_y) * _rest
                vy = -abs(vy) * _rest
                if om != 0.0:
                    vx += _weng * om * pre_spd
                    om *= _wret
            elif y < neg_max_y:
                pre_spd = _hypot(vx, vy)
                y = neg_max_y + (neg_max_y - y) * _rest
                vy = abs(vy) * _rest
                if om != 0.0:
                    vx -= _weng * om * pre_spd
                    om *= _wret

            if y > goal_open_y or y < -goal_open_y:
                if x > max_x:
                    pre_spd = _hypot(vx, vy)
                    x = max_x - (x - max_x) * _rest
                    vx = -abs(vx) * _rest
                    if om != 0.0:
                        vy -= _weng * om * pre_spd
                        om *= _wret
                elif x < neg_max_x:
                    pre_spd = _hypot(vx, vy)
                    x = neg_max_x + (neg_max_x - x) * _rest
                    vx = abs(vx) * _rest
                    if om != 0.0:
                        vy += _weng * om * pre_spd
                        om *= _wret

            vx *= _bdamp
            vy *= _bdamp
            if om != 0.0:
                om *= _sdamp
                if -1e-6 < om < 1e-6:
                    om = 0.0
            tx_l[t] = x
            ty_l[t] = y
            tvx_l[t] = vx
            tvy_l[t] = vy


def compute_tti_fast(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx_l: list[float],
    ty_l: list[float],
    tvx_l: list[float],
    tvy_l: list[float],
    reach_bonus: float,
    accel_scale: float,
    ball_travel_bound: float,
    _drift=DRIFT_FACTOR,
    _reach=REACH_RADIUS,
    _steps=_TTI_STEPS,
    _sqrt=_sqrt,
) -> tuple[int, float, float, float, float]:
    """Exact stride-4 TTI scan + 1-tick refinement with mathematically exact distant early-exit."""
    b0x = tx_l[0]
    b0y = ty_l[0]
    dx0 = b0x - px
    dy0 = b0y - py
    d0_sq = dx0 * dx0 + dy0 * dy0
    if d0_sq <= reach_bonus * reach_bonus:
        return 0, b0x, b0y, tvx_l[0], tvy_l[0]

    max_poss = _reach[64] * accel_scale + reach_bonus + ball_travel_bound + 95.0
    if d0_sq > max_poss * max_poss:
        last_x = tx_l[64]
        last_y = ty_l[64]
        lx = last_x - px
        ly = last_y - py
        est = int(_sqrt(lx * lx + ly * ly) / max(1.3, 2.25 * accel_scale)) + 4
        return (65 if 65 > est else est), last_x, last_y, tvx_l[64], tvy_l[64]

    for t in _steps:
        df = _drift[t]
        ex = tx_l[t] - (px + pvx * df)
        ey = ty_l[t] - (py + pvy * df)
        r = _reach[t] * accel_scale + reach_bonus
        if ex * ex + ey * ey <= r * r:
            for tm in range(t - 3, t):
                dfm = _drift[tm]
                emx = tx_l[tm] - (px + pvx * dfm)
                emy = ty_l[tm] - (py + pvy * dfm)
                rm = _reach[tm] * accel_scale + reach_bonus
                if emx * emx + emy * emy <= rm * rm:
                    return tm, tx_l[tm], ty_l[tm], tvx_l[tm], tvy_l[tm]
            return t, tx_l[t], ty_l[t], tvx_l[t], tvy_l[t]

    last_x = tx_l[64]
    last_y = ty_l[64]
    lx = last_x - px
    ly = last_y - py
    dist = _sqrt(lx * lx + ly * ly)
    est = int(dist / max(1.3, 2.25 * accel_scale)) + 4
    return (65 if 65 > est else est), last_x, last_y, tvx_l[64], tvy_l[64]


def ray_crosses_x_magnus(
    x0: float,
    y0: float,
    vx: float,
    vy: float,
    omega: float,
    target_x: float,
    pitch_hh: float,
    br: float = 10.0,
    max_ticks: int = 68,
    _hypot=_hypot,
) -> tuple[bool, float, int]:
    """Exact Magnus-aware ray crosser to target_x (with wall bounce & wall english)."""
    going_right = target_x > x0
    if (going_right and vx <= 0.1) or ((not going_right) and vx >= -0.1):
        return False, y0, max_ticks
    x, y, cvx, cvy, om = x0, y0, vx, vy, omega
    max_y = pitch_hh - br
    neg_max_y = -max_y
    has_spin = not (-1e-5 < om < 1e-5)
    for t in range(1, max_ticks + 1):
        if has_spin:
            m = MAGNUS_COEF * om
            nvx = cvx - m * cvy
            nvy = cvy + m * cvx
            cvx = nvx
            cvy = nvy
        x += cvx
        y += cvy
        if y > max_y:
            if has_spin:
                pre_spd = _hypot(cvx, cvy)
                y = max_y - (y - max_y) * BALL_WALL_RESTITUTION
                cvy = -abs(cvy) * BALL_WALL_RESTITUTION
                cvx += WALL_ENGLISH_COEF * om * pre_spd
                om *= WALL_SPIN_RETENTION
            else:
                y = max_y - (y - max_y) * BALL_WALL_RESTITUTION
                cvy = -abs(cvy) * BALL_WALL_RESTITUTION
        elif y < neg_max_y:
            if has_spin:
                pre_spd = _hypot(cvx, cvy)
                y = neg_max_y + (neg_max_y - y) * BALL_WALL_RESTITUTION
                cvy = abs(cvy) * BALL_WALL_RESTITUTION
                cvx -= WALL_ENGLISH_COEF * om * pre_spd
                om *= WALL_SPIN_RETENTION
            else:
                y = neg_max_y + (neg_max_y - y) * BALL_WALL_RESTITUTION
                cvy = abs(cvy) * BALL_WALL_RESTITUTION
        if (going_right and x >= target_x) or ((not going_right) and x <= target_x):
            return True, y, t
        cvx *= BALL_DAMPING
        cvy *= BALL_DAMPING
        if has_spin:
            om *= SPIN_DAMPING
            if -1e-6 < om < 1e-6:
                om = 0.0
                has_spin = False
    return False, y, max_ticks


def trace_curved_shot(
    x0: float,
    y0: float,
    vx: float,
    vy: float,
    omega: float,
    pitch_hw: float,
    pitch_hh: float,
    br: float,
    opps_pred: list[tuple[float, float, float]],
    opp_gk_idx: int,
    max_ticks: int = 66,
    _bdamp: float = BALL_DAMPING,
    _rest: float = BALL_WALL_RESTITUTION,
    _mcoef: float = MAGNUS_COEF,
    _sdamp: float = SPIN_DAMPING,
    _wret: float = WALL_SPIN_RETENTION,
    _weng: float = WALL_ENGLISH_COEF,
    _hypot=_hypot,
    _sqrt=_sqrt,
) -> tuple[bool, float, int, float]:
    """Trace a curved shot to x >= pitch_hw and compute curved-arc defender blocking."""
    if vx <= 0.15:
        return False, y0, max_ticks, 9.0
    x, y, cvx, cvy, om = x0, y0, vx, vy, omega
    max_y = pitch_hh - br
    neg_max_y = -max_y
    has_spin = not (-1e-5 < om < 1e-5)
    arc_blk = 0.0
    n_opps = len(opps_pred)

    for t in range(1, max_ticks + 1):
        if has_spin:
            m = _mcoef * om
            nvx = cvx - m * cvy
            nvy = cvy + m * cvx
            cvx = nvx
            cvy = nvy
        x += cvx
        y += cvy
        if y > max_y:
            if has_spin:
                pre_spd = _hypot(cvx, cvy)
                y = max_y - (y - max_y) * _rest
                cvy = -abs(cvy) * _rest
                cvx += _weng * om * pre_spd
                om *= _wret
            else:
                y = max_y - (y - max_y) * _rest
                cvy = -abs(cvy) * _rest
        elif y < neg_max_y:
            if has_spin:
                pre_spd = _hypot(cvx, cvy)
                y = neg_max_y + (neg_max_y - y) * _rest
                cvy = abs(cvy) * _rest
                cvx -= _weng * om * pre_spd
                om *= _wret
            else:
                y = neg_max_y + (neg_max_y - y) * _rest
                cvy = abs(cvy) * _rest

        if x >= pitch_hw:
            return True, y, t, arc_blk
        if cvx <= 0.08:
            return False, y, t, arc_blk

        # Sample outfield opponent interception along the curved arc every 6 ticks
        if (t % 6) == 0 and x < pitch_hw - 35.0:
            t_cap = 22 if t > 22 else t
            for oi in range(n_opps):
                if oi == opp_gk_idx:
                    continue
                pox, poy, omob = opps_pred[oi]
                dx = x - pox
                dy = y - poy
                eff_r = 22.0 + t_cap * (0.35 + 0.20 * omob)
                d2 = dx * dx + dy * dy
                if d2 < eff_r * eff_r:
                    b = 1.0 - _sqrt(d2) / eff_r
                    if b > arc_blk:
                        arc_blk = b

        cvx *= _bdamp
        cvy *= _bdamp
        if has_spin:
            om *= _sdamp
            if -1e-6 < om < 1e-6:
                om = 0.0
                has_spin = False

    return False, y, max_ticks, arc_blk


def is_kick_own_goal_risk(
    bx: float,
    by: float,
    vx_after: float,
    vy_after: float,
    omega_after: float,
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
) -> bool:
    if vx_after >= -0.15:
        return False
    hits, y_cross, _ = ray_crosses_x_magnus(
        bx, by, vx_after, vy_after, omega_after, -pitch_hw + 12.0, pitch_hh, 10.0, 62
    )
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
    opps_pred: list[tuple[float, float, float]],
    corridor_r: float = 24.0,
    _sqrt=_sqrt,
) -> float:
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 1e-6:
        return 0.0
    inv_ab = 1.0 / ab_len_sq
    block = 0.0
    for pox, poy, omob in opps_pred:
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_ab
        if 0.04 < t < 0.98:
            dx = pox - (ax + abx * t)
            dy = poy - (ay + aby * t)
            d2 = dx * dx + dy * dy
            eff_r = corridor_r + t * (14.5 + 8.5 * omob)
            if d2 < eff_r * eff_r:
                block += 1.0 - _sqrt(d2) / eff_r
    return block


def pass_bend_curve(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opps_pred: list[tuple[float, float, float]],
    psr: float,
    max_spin: float,
) -> int:
    """Choose a subtle curve (-55..+55) to bend a pass away from a pinching defender."""
    if psr < 0.52 or max_spin < 0.40:
        return 0
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 6400.0:
        return 0
    inv_ab = 1.0 / ab_len_sq
    ab_len = _sqrt(ab_len_sq)
    closest_d = 64.0
    pinch_side = 0.0
    for pox, poy, _ in opps_pred:
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_ab
        if 0.14 < t < 0.86:
            cross = (abx * (poy - ay) - aby * (pox - ax)) / ab_len
            ac = abs(cross)
            if ac < closest_d:
                closest_d = ac
                pinch_side = cross
    if closest_d < 52.0:
        return -55 if pinch_side > 0.0 else 55
    return 0


def velocity_compensated_kick_dir(
    aim_nx: float,
    aim_ny: float,
    bvx: float,
    bvy: float,
    kick_str: float,
) -> tuple[float, float]:
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny

    denom = kick_str if kick_str > 1.5 else 1.5
    u_perp_x = -v_perp_x / denom
    u_perp_y = -v_perp_y / denom
    u_perp_mag = _hypot(u_perp_x, u_perp_y)
    if u_perp_mag > 0.72:
        scale = 0.72 / u_perp_mag
        u_perp_x *= scale
        u_perp_y *= scale
        u_perp_mag = 0.72

    u_par = _sqrt(max(0.01, 1.0 - u_perp_mag * u_perp_mag))
    ux = u_par * aim_nx + u_perp_x
    uy = u_par * aim_ny + u_perp_y
    ul = _hypot(ux, uy)
    if ul < 1e-6:
        return aim_nx, aim_ny
    return ux / ul, uy / ul


def gk_angle_bisector_pos(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    bomega: float,
    pitch_hw: float,
    goal_hh: float,
    protect_mode: bool = False,
    cannon_threat_near: bool = False,
) -> tuple[float, float]:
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
        max_d = 43.0 if (protect_mode or cannon_threat_near) else 49.0
        depth = clamp(21.0 + (ball_dist - 110.0) * 0.074, 17.0, max_d)
    else:
        max_d = 57.0 if (protect_mode or cannon_threat_near) else 69.0
        depth = clamp(28.0 + (ball_dist - 240.0) * 0.054, 22.0, max_d)

    if bvx < -2.8:
        depth = max(16.0, depth - 13.0)
    elif bvx < -1.8 or (cannon_threat_near and bx < -100.0):
        depth = max(17.0, depth - 10.0)

    target_x = -pitch_hw + depth
    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    # Account for live Magnus lateral bend on incoming balls
    magnus_y_shift = (bomega * bvx * 6.0) if (bvx < -0.8 and abs(bomega) > 0.15) else 0.0
    target_y = clamp(target_y + bvy * 4.8 + magnus_y_shift, -goal_hh + 15.5, goal_hh - 15.5)
    return target_x, target_y


def best_goal_shot(
    ix: float,
    iy: float,
    opps_pred: list[tuple[float, float, float]],
    opp_gk: tuple[float, float, float, float, float, float],
    opp_gk_sprint_est: float,
    pitch_hw: float,
    safe_goal_y: float,
    shooter_power_speed: float,
    rebound_bias: bool = False,
) -> tuple[float, float, float]:
    c_far = safe_goal_y - 5.0
    c_mid = safe_goal_y * 0.56
    cands = (-c_far, -c_mid, 0.0, c_mid, c_far)

    gk_y = opp_gk[1]
    gk_vy = opp_gk[3]
    gk_stam_r = opp_gk[4]
    gk_mob = opp_gk[5] * (1.06 + max(0.0, (opp_gk_sprint_est - 1.35) * 0.25) if gk_stam_r > 0.35 else 1.0)

    dist_to_goal = max(35.0, pitch_hw - ix)
    t_flight = int(clamp(dist_to_goal / max(4.2, shooter_power_speed * 0.90), 3.0, 55.0))
    pred_gk_y = clamp(gk_y + gk_vy * DRIFT_FACTOR[min(t_flight, 14)], -safe_goal_y, safe_goal_y)
    gk_reach = REACH_RADIUS[min(t_flight, MAX_PRED_TICKS)] * 0.68 * gk_mob + 18.0

    best_y = 0.0
    best_cost = 1e9
    best_blk = 1e9
    best_margin = -999.0

    for cy in cands:
        blk = lane_blocked_score(ix, iy, pitch_hw, cy, opps_pred, 22.0)
        gk_dist = abs(cy - pred_gk_y)
        margin = gk_dist - gk_reach
        gk_pen = max(0.0, (70.0 - gk_dist) / 70.0) * 1.02
        unsaveable_bonus = -0.62 if margin > 4.0 else 0.0
        corner_bonus = -0.15 * (abs(cy) / max(1.0, safe_goal_y))
        far_post_reb = -0.18 if (rebound_bias and iy * cy < 0.0 and abs(cy) > 25.0) else 0.0
        cost = blk + gk_pen + corner_bonus + unsaveable_bonus + far_post_reb
        if cost < best_cost:
            best_cost = cost
            best_y = cy
            best_blk = blk
            best_margin = margin

    return best_y, best_blk, best_margin


def evaluate_curved_shot_candidates(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    bomega: float,
    nx: float,
    ny: float,
    pkstr: float,
    k_fat: float,
    pstam: float,
    psr: float,
    pspin: float,
    pcurve_cost: float,
    opps_pred: list[tuple[float, float, float]],
    opp_gk: tuple[float, float, float, float, float, float],
    opp_gk_idx: int,
    opp_gk_sprint: float,
    opp_gk_off_line: bool,
    slow_opp_gk: bool,
    reflex_opp_gk: bool,
    rebound_ready: bool,
    opp_close: float,
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
    safe_goal_y: float,
    br: float,
    curve_enabled: bool,
    first_time_ala: bool = False,
) -> tuple[int, int]:
    """Evaluate straight + curved POWER/STANDARD shots and return (kick_cmd, curve_int)."""
    # Choose POWER normally, or STANDARD when fatigued in close range so full curve remains affordable!
    use_std_tier = (pstam < 0.27) and (pstam > 0.16) and (bx > 300.0) and (pkstr >= 6.5) and curve_enabled
    shot_str = pkstr * (MULT_STANDARD if use_std_tier else MULT_POWER) * k_fat
    lin_cost = COST_STANDARD if use_std_tier else COST_POWER
    vx_p = bvx + shot_str * nx
    vy_p = bvy + shot_str * ny
    v_mag_p = _hypot(vx_p, vy_p)
    if vx_p <= 1.20 or is_kick_own_goal_risk(bx, by, vx_p, vy_p, 0.0, pitch_hw, pitch_hh, goal_hh):
        return NONE, 0

    gk_mob = opp_gk[5] * (
        1.06 + max(0.0, (opp_gk_sprint - 1.35) * 0.25) if opp_gk[4] > 0.35 else 1.0
    )
    eff_curve_cost = BASE_CURVE_STAM_COST * pcurve_cost
    stam_rem_pow = pstam - lin_cost
    if stam_rem_pow < 0.0:
        stam_rem_pow = 0.0

    y_linear = by + (vy_p / max(0.2, vx_p)) * (pitch_hw - bx)

    cands = _CURVE_CANDS if (curve_enabled and stam_rem_pow > 0.025) else (0,)
    best_score = -1e9
    best_curve = 0
    best_qualifies = False
    best_gk_gap = 0.0

    for c in cands:
        if c == 0:
            om_after = clamp(bomega * KICK_SPIN_CARRYOVER, -1.0, 1.0)
            stam_used = 0.0
        else:
            req_mag = abs(c) * 0.01
            afford = stam_rem_pow / eff_curve_cost if eff_curve_cost > 1e-6 else 1.0
            if afford > 1.0:
                afford = 1.0
            act_mag = req_mag if req_mag < afford else afford
            if act_mag < 0.15:
                continue
            dom = act_mag * pspin if c > 0 else -act_mag * pspin
            om_after = clamp(bomega * KICK_SPIN_CARRYOVER + dom, -1.0, 1.0)
            stam_used = act_mag * eff_curve_cost

        hits, y_goal, t_goal, arc_blk = trace_curved_shot(
            bx, by, vx_p, vy_p, om_after, pitch_hw, pitch_hh, br, opps_pred, opp_gk_idx, 66
        )
        if (not hits) or abs(y_goal) > safe_goal_y:
            continue

        pred_gk_y = clamp(
            opp_gk[1] + opp_gk[3] * DRIFT_FACTOR[min(t_goal, 12)],
            -safe_goal_y,
            safe_goal_y,
        )
        gk_reach_now = REACH_RADIUS[min(t_goal, MAX_PRED_TICKS)] * 0.68 * gk_mob + 18.0
        gk_gap = abs(y_goal - pred_gk_y)
        bend_dev = abs(y_goal - y_linear)
        deception_gain = min(40.0, bend_dev * 0.45) if c != 0 else 0.0
        eff_gap = gk_gap + deception_gain

        if first_time_ala:
            qualifies = True
        else:
            sweeper_exposed = opp_gk_off_line and (arc_blk < 0.34)
            unsaveable_rocket = (eff_gap > gk_reach_now) and (bx > (150.0 if pkstr >= 6.8 else 190.0))
            power_corner = (
                (bx > (285.0 if reflex_opp_gk else (255.0 if (slow_opp_gk or pkstr >= 6.8) else 305.0)))
                and (v_mag_p >= (5.90 if reflex_opp_gk else 5.75))
                and (abs(y_goal) > 30.0)
            )
            close_rocket = (bx > 410.0 and v_mag_p > 5.3) or (bx > 495.0 and v_mag_p > 4.4)
            curved_banger = (
                c != 0
                and bend_dev > 22.0
                and bx > 220.0
                and abs(y_goal) > 26.0
                and eff_gap > gk_reach_now * 0.82
                and arc_blk < 0.45
            )
            rebound_shot = (
                rebound_ready
                and bx > 300.0
                and abs(y_goal) > 28.0
                and v_mag_p > 4.9
                and eff_gap > gk_reach_now * 0.36
            )
            pressured_shot = (bx > 315.0) and (opp_close < 70.0) and (eff_gap > 26.0)
            qualifies = (
                sweeper_exposed
                or unsaveable_rocket
                or power_corner
                or close_rocket
                or curved_banger
                or rebound_shot
                or pressured_shot
            )

        if not qualifies:
            continue

        sc = (
            (eff_gap - gk_reach_now) * 0.048
            + (abs(y_goal) / max(1.0, safe_goal_y)) * 0.58
            - arc_blk * 2.15
            + (0.50 if (c != 0 and bend_dev > 18.0) else 0.0)
            - stam_used * 1.9
        )
        if sc > best_score:
            best_score = sc
            best_curve = c
            best_qualifies = True
            best_gk_gap = gk_gap

    if not best_qualifies:
        return NONE, 0

    if use_std_tier:
        return KICK_STANDARD, best_curve
    if pkstr >= 6.4 and best_curve == 0 and ((bx > 615.0 and best_gk_gap > 42.0) or (psr < 0.45 and bx > 460.0 and best_gk_gap > 38.0)):
        return KICK_STANDARD, 0
    return KICK_POWER, best_curve


def find_bank_pass_point(
    bx: float,
    by: float,
    tx: float,
    ty: float,
    opps_pred: list[tuple[float, float, float]],
    pitch_hh: float,
    br: float,
) -> tuple[float, float, float] | None:
    max_y = pitch_hh - br
    best = None
    best_blk = 0.45

    for wall_y in (-max_y, max_y):
        d1 = abs(wall_y - by)
        d2 = abs(wall_y - ty)
        if d1 < 24.0 or d2 < 24.0 or (d1 + d2) > 440.0:
            continue
        frac = d1 / (d1 + 2.0 * d2)
        wx = bx + (tx - bx) * frac
        blk1 = lane_blocked_score(bx, by, wx, wall_y, opps_pred, 21.0)
        if blk1 >= best_blk:
            continue
        blk2 = lane_blocked_score(wx, wall_y, tx, ty, opps_pred, 21.0)
        tot = blk1 + blk2
        if tot < best_blk:
            best_blk = tot
            best = (wx, wall_y, tot)
    return best


class MatchMemory:
    __slots__ = (
        "gk_slot",
        "primary_slot",
        "fixo_slot",
        "last_tick",
        "last_phase",
        "kickoff_count",
        "post_kickoff_ticks",
        "post_kickoff_routine",
        "camp_ticks",
        "prev_bvx",
        "prev_bvy",
        "prev_bomega",
        "prev_has_ball",
        "opp_prev_vx",
        "opp_prev_vy",
        "opp_prev_stam",
        "opp_prev_kcd",
        "opp_est_max_stam",
        "opp_est_cruise",
        "opp_est_sprint",
        "opp_est_kick",
        "opp_est_regen",
        "opp_est_spin",
        "opp_cruise_n",
        "opp_kick_n",
        "own_attrs_cached",
        "own_cruise",
        "own_sprint",
        "own_kick",
        "own_max_stam",
        "own_regen",
        "own_spin",
        "own_curve_cost",
    )

    def __init__(self, team_size: int = 5) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 3 if team_size >= 4 else 1
        self.fixo_slot: int = 1 if team_size >= 2 else 0
        self.last_tick: int = -1
        self.last_phase: int = -1
        self.kickoff_count: int = 0
        self.post_kickoff_ticks: int = 0
        self.post_kickoff_routine: int = 0
        self.camp_ticks: int = 0
        self.prev_bvx: float = 0.0
        self.prev_bvy: float = 0.0
        self.prev_bomega: float = 0.0
        self.prev_has_ball: bool = False
        self.opp_prev_vx: list[float] = [0.0] * team_size
        self.opp_prev_vy: list[float] = [0.0] * team_size
        self.opp_prev_stam: list[float] = [1.0] * team_size
        self.opp_prev_kcd: list[int] = [0] * team_size
        self.opp_est_max_stam: list[float] = [1.0] * team_size
        self.opp_est_cruise: list[float] = [0.100] * team_size
        self.opp_est_sprint: list[float] = [1.35] * team_size
        self.opp_est_kick: list[float] = [5.0] * team_size
        self.opp_est_regen: list[float] = [0.0055] * team_size
        self.opp_est_spin: list[float] = [0.65] * team_size
        self.opp_cruise_n: list[int] = [0] * team_size
        self.opp_kick_n: list[int] = [0] * team_size
        self.own_attrs_cached: bool = False
        self.own_cruise: list[float] = [BASE_PLAYER_ACCEL] * team_size
        self.own_sprint: list[float] = [1.35] * team_size
        self.own_kick: list[float] = [BASE_KICK_STRENGTH] * team_size
        self.own_max_stam: list[float] = [1.0] * team_size
        self.own_regen: list[float] = [0.0055] * team_size
        self.own_spin: list[float] = [0.65] * team_size
        self.own_curve_cost: list[float] = [1.0] * team_size


class MagnusScouterBot:
    def __init__(self) -> None:
        self.team: int = 0
        self.team_size: int = 5
        self.pitch_hw: float = 750.0
        self.pitch_hh: float = 320.0
        self.goal_hh: float = 105.0
        self.kick_margin: float = 4.0
        self.stamina_kick: bool = True
        self.curve_shots: bool = True
        self.player_stats: bool = True
        self.memories: dict[int, MatchMemory] = {}
        # Pre-allocated trajectory scratch buffers (zero allocations per tick!)
        self._tx: list[float] = [0.0] * (TRAJ_TICKS + 1)
        self._ty: list[float] = [0.0] * (TRAJ_TICKS + 1)
        self._tvx: list[float] = [0.0] * (TRAJ_TICKS + 1)
        self._tvy: list[float] = [0.0] * (TRAJ_TICKS + 1)

    def on_init(self, msg: dict) -> dict:
        self.team = int(msg["team"])
        self.team_size = int(msg["teamSize"])
        self.pitch_hw = float(msg["pitchHalfWidth"])
        self.pitch_hh = float(msg.get("pitchHalfHeight", 320.0))
        self.goal_hh = float(msg["goalHalfHeight"])
        self.kick_margin = float(msg["kickMargin"])
        self.stamina_kick = bool(msg.get("staminaEnabled", msg.get("staminaKickEnabled", True)))
        self.curve_shots = bool(msg.get("curveShotsEnabled", True))
        self.player_stats = bool(msg.get("playerStatsEnabled", True))
        self.memories.clear()
        roster = ROSTER_WEIGHTS[: self.team_size]
        return {"type": "ready", "teamName": "MagnusScouter05", "roster": roster}

    def on_reset_matches(self, msg: dict) -> None:
        for mid in msg.get("matchIds", []):
            self.memories.pop(int(mid), None)

    def _get_mem(self, match_id: int, tick: int) -> MatchMemory:
        mem = self.memories.get(match_id)
        if mem is None or tick < mem.last_tick:
            mem = MatchMemory(self.team_size)
            self.memories[match_id] = mem
        return mem

    def act_for_match(self, state: dict) -> tuple[list[int], list[int]]:
        team = self.team
        team_size = self.team_size
        pitch_hw = self.pitch_hw
        pitch_hh = self.pitch_hh
        goal_hh = self.goal_hh
        kick_margin = self.kick_margin
        attack_dir = 1.0 if team == 0 else -1.0
        curve_enabled = self.curve_shots

        match_id = state["matchId"]
        tick = state["tick"]
        phase = state["phase"]
        mem = self._get_mem(match_id, tick)
        consecutive_tick = (tick == mem.last_tick + 1)
        mem.last_tick = tick

        scores = state["scores"]
        score_diff = scores[team] - scores[1 - team]
        rem_ticks = MATCH_TICKS - tick
        if rem_ticks < 0:
            rem_ticks = 0

        lockdown_late = (score_diff >= 1) and (rem_ticks < 2400)
        protect_lead = (score_diff >= 1) and (rem_ticks < 4800 or score_diff >= 2)
        chase_trail = (score_diff <= -1) and (rem_ticks < 5400)
        desperate_chase = (score_diff <= -1) and (rem_ticks < 2400)

        ball = state["ball"]
        bx = ball[0] * attack_dir
        by = ball[1]
        bvx = ball[2] * attack_dir
        bvy = ball[3]
        br = ball[4]
        bomega = float(state.get("ballOmega", 0.0)) * attack_dir
        bspeed = _hypot(bvx, bvy)

        if bx > 280.0:
            mem.camp_ticks += 1
        else:
            mem.camp_ticks = 0

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.3
        aim_corner_y = safe_goal_y - 4.0

        players = state["players"]
        own_base = 0 if team == 0 else team_size
        opp_base = team_size if team == 0 else 0

        if not mem.own_attrs_cached:
            for i in range(team_size):
                p = players[own_base + i]
                attrs = p.get("attributes")
                if attrs is not None:
                    mem.own_cruise[i] = attrs["cruiseAccel"]
                    mem.own_sprint[i] = attrs["sprintMult"]
                    mem.own_kick[i] = attrs["maxKickStrength"]
                    mem.own_max_stam[i] = attrs["maxStamina"]
                    mem.own_regen[i] = attrs["staminaRegenMax"]
                    mem.own_spin[i] = attrs.get("maxSpinImpulse", 0.65)
                    mem.own_curve_cost[i] = attrs.get("curveStaminaCostMult", 1.0)
                else:
                    mem.own_max_stam[i] = p.get("maxStamina", 1.0)
            mem.own_attrs_cached = True

        own_cruise = mem.own_cruise
        own_sprint = mem.own_sprint
        own_kick = mem.own_kick
        own_max_stam = mem.own_max_stam
        own_regen = mem.own_regen
        own_spin = mem.own_spin
        own_curve_cost = mem.own_curve_cost

        mates = []
        own_r_sum = 0.0
        for i in range(team_size):
            p = players[own_base + i]
            stam = p.get("stamina", 1.0)
            m_stm = own_max_stam[i]
            sr = stam / m_stm if m_stm > 1e-6 else 1.0
            if sr > 1.0:
                sr = 1.0
            elif sr < 0.0:
                sr = 0.0
            own_r_sum += sr
            mates.append(
                (
                    p["x"] * attack_dir,
                    p["y"],
                    p["vx"] * attack_dir,
                    p["vy"],
                    p["radius"],
                    p["kickCooldown"],
                    stam,
                    m_stm,
                    sr,
                    own_cruise[i],
                    own_sprint[i],
                    own_kick[i],
                    own_regen[i],
                    own_spin[i],
                    own_curve_cost[i],
                )
            )

        # =========================================================
        # REAL-TIME KINEMATIC + SPIN OPPONENT-STAT ESTIMATOR (O(5)/tick)
        # =========================================================
        opps: list[tuple[float, float, float, float, float, float]] = []
        opps_pred: list[tuple[float, float, float]] = []
        opp_r_sum = 0.0
        ball_dv_sq = 0.0
        ball_kicked_this_tick = False
        obs_domega = 0.0
        if consecutive_tick and mem.prev_has_ball:
            dbvx = bvx * INV_BALL_DAMPING - mem.prev_bvx
            dbvy = bvy * INV_BALL_DAMPING - mem.prev_bvy
            ball_dv_sq = dbvx * dbvx + dbvy * dbvy
            ball_kicked_this_tick = ball_dv_sq > 1.44
            if ball_kicked_this_tick and curve_enabled:
                obs_domega = bomega * INV_SPIN_DAMPING - mem.prev_bomega * KICK_SPIN_CARRYOVER

        opp_ball_d2_min = 1e18
        opp_gk_idx = 0
        best_ogk_d2 = 1e18
        danger_opp_idx = 0
        best_danger_sc = 1e18
        cannon_threat_near = False
        cannon_opp_idx = -1

        est_max_stams = mem.opp_est_max_stam
        est_cruises = mem.opp_est_cruise
        est_sprints = mem.opp_est_sprint
        est_kicks = mem.opp_est_kick
        est_regens = mem.opp_est_regen
        est_spins = mem.opp_est_spin
        prev_vxs = mem.opp_prev_vx
        prev_vys = mem.opp_prev_vy
        prev_stams = mem.opp_prev_stam
        prev_kcds = mem.opp_prev_kcd
        cruise_ns = mem.opp_cruise_n
        kick_ns = mem.opp_kick_n

        for i in range(team_size):
            p = players[opp_base + i]
            ox = p["x"] * attack_dir
            oy = p["y"]
            ovx = p["vx"] * attack_dir
            ovy = p["vy"]
            ostam = p.get("stamina", 1.0)
            okcd = p["kickCooldown"]

            if tick == 0:
                est_max_stams[i] = clamp(ostam, 0.78, 1.27)
            elif ostam > est_max_stams[i]:
                est_max_stams[i] = clamp(ostam, 0.78, 1.27)

            est_mstm = est_max_stams[i]
            prev_st = prev_stams[i]
            prev_r = prev_st / est_mstm
            if prev_r > 1.0:
                prev_r = 1.0
            elif prev_r < 0.0:
                prev_r = 0.0

            if consecutive_tick and phase == 2:
                dstam = ostam - prev_st
                prev_kcd = prev_kcds[i]

                if okcd > 0 and prev_kcd == 0 and ball_kicked_this_tick:
                    a_dom = abs(obs_domega)
                    if a_dom > 0.06 and a_dom <= 1.05:
                        if a_dom > est_spins[i]:
                            est_spins[i] = min(1.0, a_dom)
                    # Subtract estimated curve stamina surcharge before classifying linear kick tier
                    k_drop = -dstam - (0.085 * min(1.0, a_dom) if a_dom > 0.06 else 0.0)
                    if k_drop > 0.17:
                        t_mult = MULT_POWER
                    elif k_drop > 0.10:
                        t_mult = MULT_STANDARD
                    elif k_drop > 0.06:
                        t_mult = MULT_MEDIUM
                    else:
                        t_mult = MULT_SOFT
                    obs_k = _sqrt(ball_dv_sq) / (t_mult * (0.70 + 0.30 * prev_r))
                    if 3.7 <= obs_k <= 7.5:
                        kn = kick_ns[i]
                        alpha = 0.50 if kn < 3 else 0.20
                        est_kicks[i] = est_kicks[i] * (1.0 - alpha) + obs_k * alpha
                        kick_ns[i] = kn + 1
                elif okcd == 0:
                    ax = ovx * INV_PLAYER_DAMPING - prev_vxs[i]
                    ay = ovy * INV_PLAYER_DAMPING - prev_vys[i]
                    amag = _hypot(ax, ay)
                    fat_f = 0.65 + 0.35 * prev_r

                    if -0.0052 < dstam < -0.0038:
                        if 0.065 <= amag <= 0.205:
                            obs_sm = (amag / fat_f) / max(0.075, est_cruises[i])
                            if 1.15 <= obs_sm <= 1.65:
                                est_sprints[i] = est_sprints[i] * 0.78 + obs_sm * 0.22
                    elif 0.055 < amag < 0.135 and dstam > -0.0005:
                        obs_c = amag / fat_f
                        if 0.076 <= obs_c <= 0.129:
                            cn = cruise_ns[i]
                            alpha = 0.45 if cn < 4 else 0.15
                            est_cruises[i] = est_cruises[i] * (1.0 - alpha) + obs_c * alpha
                            cruise_ns[i] = cn + 1
                    elif amag < 0.015 and 0.0035 <= dstam <= 0.0090 and ostam < est_mstm - 0.002:
                        est_regens[i] = est_regens[i] * 0.75 + dstam * 0.25

            prev_vxs[i] = ovx
            prev_vys[i] = ovy
            prev_stams[i] = ostam
            prev_kcds[i] = okcd

            oratio = ostam / est_mstm
            if oratio > 1.0:
                oratio = 1.0
            elif oratio < 0.0:
                oratio = 0.0
            opp_r_sum += oratio
            omob = (est_cruises[i] * 10.0) * (0.65 + 0.35 * oratio)
            opps.append((ox, oy, ovx, ovy, oratio, omob))
            opps_pred.append((ox + ovx * 4.5, oy + ovy * 4.5, omob))

            dbx_o = ox - bx
            dby_o = oy - by
            ob_d2 = dbx_o * dbx_o + dby_o * dby_o
            if ob_d2 < opp_ball_d2_min:
                opp_ball_d2_min = ob_d2
            d2g = (ox - pitch_hw) * (ox - pitch_hw) + oy * oy
            if d2g < best_ogk_d2:
                best_ogk_d2 = d2g
                opp_gk_idx = i
            dsc = ox + abs(oy) * 0.25
            if dsc < best_danger_sc:
                best_danger_sc = dsc
                danger_opp_idx = i
            if est_kicks[i] > 5.75:
                if ob_d2 < 22500.0:
                    cannon_threat_near = True
                if ox < -40.0 and (cannon_opp_idx == -1 or ox < opps[cannon_opp_idx][0]):
                    cannon_opp_idx = i

        mem.prev_bvx = bvx
        mem.prev_bvy = bvy
        mem.prev_bomega = bomega
        mem.prev_has_ball = True

        opp_ball_dist = _sqrt(opp_ball_d2_min) if opp_ball_d2_min < 1e17 else 999.0
        opp_gk = opps[opp_gk_idx]
        danger_opp = opps[danger_opp_idx]
        opp_gk_cruise = est_cruises[opp_gk_idx]
        opp_gk_sprint = est_sprints[opp_gk_idx]
        slow_opp_gk = (opp_gk_cruise < 0.096) or (opp_gk[4] < 0.55)
        reflex_opp_gk = (opp_gk_cruise > 0.114) and (opp_gk_sprint > 1.40) and (opp_gk[4] > 0.45)

        own_avg_r = own_r_sum / team_size
        opp_avg_r = opp_r_sum / team_size
        stam_adv = own_avg_r - opp_avg_r

        fatigue_exploit = (stam_adv > 0.14) and (own_avg_r > 0.55) and (not protect_lead)
        recovery_conserve = (own_avg_r < 0.48) and (score_diff >= 0) and (not chase_trail)

        top_mob_sum = 0.0
        top_cnt = 0
        bot_mob_sum = 0.0
        bot_cnt = 0
        for i in range(team_size):
            if i == opp_gk_idx:
                continue
            if opps[i][1] < 0.0:
                top_mob_sum += opps[i][5]
                top_cnt += 1
            else:
                bot_mob_sum += opps[i][5]
                bot_cnt += 1
        top_mob = (top_mob_sum / top_cnt) if top_cnt > 0 else 1.0
        bot_mob = (bot_mob_sum / bot_cnt) if bot_cnt > 0 else 1.0
        weak_flank = 0.0
        if top_mob + 0.08 < bot_mob:
            weak_flank = -1.0
        elif bot_mob + 0.08 < top_mob:
            weak_flank = 1.0

        # Kickoff phase tracking
        our_kickoff = (phase == 0 and team == 0) or (phase == 1 and team == 1)
        opp_kickoff = (phase == 1 and team == 0) or (phase == 0 and team == 1)
        if our_kickoff:
            if mem.last_phase != phase:
                mem.kickoff_count += 1
                if mem.kickoff_count > 1 and weak_flank != 0.0:
                    mem.post_kickoff_routine = 0 if weak_flank < 0.0 else 1
                else:
                    p0_y = players[own_base]["y"]
                    mem.post_kickoff_routine = (
                        mem.kickoff_count + match_id + int(abs(ball[1] * 10.0) + abs(p0_y))
                    ) % 3
            mem.post_kickoff_ticks = 0
        else:
            if mem.last_phase == (0 if team == 0 else 1) and phase == 2:
                mem.post_kickoff_ticks = 22
            elif mem.post_kickoff_ticks > 0:
                mem.post_kickoff_ticks -= 1
        mem.last_phase = phase

        # Zero-allocation Magnus-exact trajectory fill
        tx_l = self._tx
        ty_l = self._ty
        tvx_l = self._tvx
        tvy_l = self._tvy
        fill_ball_trajectory(bx, by, bvx, bvy, bomega, br, pitch_hw, pitch_hh, goal_hh, tx_l, ty_l, tvx_l, tvy_l)

        # Fast attribute-exact TTI computation
        ball_travel_bound = bspeed * 50.0
        mate_tti: list[tuple[int, float, float, float, float]] = []
        best_mate_tti = 99
        for i in range(team_size):
            m = mates[i]
            res = compute_tti_fast(
                m[0],
                m[1],
                m[2],
                m[3],
                tx_l,
                ty_l,
                tvx_l,
                tvy_l,
                m[4] + br + 2.0,
                (m[9] * 10.0) * (0.65 + 0.35 * m[8]) * (1.05 if m[8] > 0.68 else 1.0),
                ball_travel_bound,
            )
            mate_tti.append(res)
            if res[0] < best_mate_tti:
                best_mate_tti = res[0]

        best_opp_tti = 99
        for i in range(team_size):
            o = opps[i]
            res = compute_tti_fast(
                o[0],
                o[1],
                o[2],
                o[3],
                tx_l,
                ty_l,
                tvx_l,
                tvy_l,
                15.0 + br + 2.0,
                o[5],
                ball_travel_bound,
            )
            if res[0] < best_opp_tti:
                best_opp_tti = res[0]

        we_have_control = best_mate_tti <= best_opp_tti + 2

        # Detect incoming shot on our goal (automatically Magnus-curved aware!)
        shot_threat = False
        shot_t = 99
        shot_x_lim = -pitch_hw + 38.0
        shot_y_lim = goal_hh + 36.0
        for t in range(1, TRAJ_TICKS + 1):
            if tx_l[t] <= shot_x_lim and tvx_l[t] < -0.15 and abs(ty_l[t]) <= shot_y_lim:
                shot_threat = True
                shot_t = t
                break

        attack_shot_live = (bvx > 1.50) and (bx > 130.0) and (abs(by) < goal_hh + 148.0)

        # =========================================================
        # SPECIALIST-AWARE 1-2-1 DIAMOND ROLE ASSIGNMENT
        # =========================================================
        best_gk = 0
        best_gk_score = 1e18
        for i in range(team_size):
            mx, my = mates[i][0], mates[i][1]
            sc = _hypot(mx - (-pitch_hw + 35.0), my * 1.15)
            if i == 0:
                sc -= 160.0
            if i == mem.gk_slot:
                sc -= 150.0
            if sc < best_gk_score:
                best_gk_score = sc
                best_gk = i
        mem.gk_slot = best_gk

        outfield = [i for i in range(team_size) if i != best_gk]

        prim_hyst = 1.4 if (bvx > 2.2 and bx > 100.0) else 2.5
        best_prim = outfield[0] if outfield else 0
        best_prim_score = 1e18
        for i in outfield:
            tti = mate_tti[i][0]
            mx = mates[i][0]
            wrong_side_pen = 3.8 if mx > bx + 20.0 else 0.0
            stam_pen = (1.0 - mates[i][8]) * 1.6
            # Prefer 0.65-spin curve cannons over 0.35-spin Fixo in attacking zone
            fin_bonus = -0.8 if (bx > 200.0 and mates[i][13] >= 0.60) else (-0.4 if (bx > 200.0 and mates[i][11] >= 6.8) else 0.0)
            sc = float(tti) + wrong_side_pen + stam_pen + fin_bonus
            if i == mem.primary_slot:
                sc -= prim_hyst
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        fixo_slot = -1
        if others:
            fixo_anchor_x = clamp(bx - 215.0, -pitch_hw + 145.0, 120.0)
            fixo_anchor_y = clamp(by * 0.42, -120.0, 120.0)
            best_f_sc = 1e18
            for i in others:
                fsc = _hypot(mates[i][0] - fixo_anchor_x, mates[i][1] - fixo_anchor_y)
                if i == 1:
                    fsc -= 50.0
                if i == mem.fixo_slot:
                    fsc -= 36.0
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

        is_kickoff = our_kickoff or opp_kickoff or (abs(bx) < 1.5 and abs(by) < 1.5 and bspeed < 0.1)
        in_attack_corner = (bx > pitch_hw - 185.0) and (abs(by) > goal_hh + 8.0)

        trap_active = (
            (not we_have_control)
            and (bx < (180.0 if chase_trail else 120.0))
            and (bx > -pitch_hw + 155.0)
            and (abs(by) > 155.0)
            and (opp_ball_dist < 58.0)
        )

        box_crashers = 0
        for i in outfield:
            if i != best_prim and mates[i][0] > 450.0 and abs(mates[i][1]) < goal_hh + 75.0:
                box_crashers += 1
        rebound_ready = (box_crashers >= 1) and (bx > 350.0)

        # =========================================================
        # FAST PASS, CUTBACK, BANK-PASS & WEAK-FLANK FINDER
        # =========================================================
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        pass_target_dist = 300.0
        best_pass_val = 0.0
        cross_box_tapin = False
        is_bank_pass = False

        prim_k_base = mates[best_prim][11]
        if bx > -pitch_hw * 0.72:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _, _, _, m_sr, _, _, m_kstr, _, m_spin, _ = mates[i]
                min_dx = -180.0 if in_attack_corner else (-45.0 if bx > 480.0 else (-20.0 if bx > 340.0 else 45.0))
                if mx < bx + min_dx:
                    continue
                raw_dist = _hypot(mx - bx, my - by)
                if raw_dist < 76.0 or raw_dist > 680.0:
                    continue

                est_speed = (prim_k_base * 0.68) if raw_dist < 340.0 else (prim_k_base * 0.92)
                t_lead = clamp(raw_dist / max(3.6, est_speed), 2.8, 15.0)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 32.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 32.0, pitch_hh - 32.0)

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps_pred, 22.5)
                used_bank = False
                aim_pt = (lead_x, lead_y)

                if blk >= 0.54:
                    if raw_dist < 490.0 and lead_x > bx + 65.0:
                        bank = find_bank_pass_point(bx, by, lead_x, lead_y, opps_pred, pitch_hh, br)
                        if bank is not None:
                            aim_pt = (bank[0], bank[1])
                            blk = bank[2] + 0.14
                            used_bank = True
                        else:
                            continue
                    else:
                        continue

                gb1 = lane_blocked_score(lead_x, lead_y, pitch_hw, -aim_corner_y, opps_pred, 22.0)
                gb2 = lane_blocked_score(lead_x, lead_y, pitch_hw, aim_corner_y, opps_pred, 22.0)
                min_gblk = gb1 if gb1 < gb2 else gb2

                recv_d2_min = 90000.0
                for ox, oy, _, _, _, _ in opps:
                    rdx = ox - lead_x
                    rdy = oy - lead_y
                    rd2 = rdx * rdx + rdy * rdy
                    if rd2 < recv_d2_min:
                        recv_d2_min = rd2
                recv_space = _sqrt(recv_d2_min)
                space_bonus = (150.0 if recv_space > 150.0 else recv_space) * 0.0095

                flank_weak_bonus = 0.50 if (weak_flank != 0.0 and lead_y * weak_flank > 30.0) else 0.0
                fresh_recv_bonus = (m_sr - 0.5) * 0.35
                cannon_recv_bonus = 0.40 if (lead_x > 260.0 and m_spin >= 0.75) else (0.30 if (lead_x > 280.0 and m_kstr >= 6.8) else 0.0)

                val = (
                    (lead_x - bx) * 0.0118
                    - blk * 2.38
                    - min_gblk * 0.95
                    + space_bonus
                    + flank_weak_bonus
                    + fresh_recv_bonus
                    + cannon_recv_bonus
                )
                is_tapin = False
                if in_attack_corner and lead_x > pitch_hw - 290.0 and abs(lead_y) < goal_hh + 42.0:
                    val += 4.5
                    is_tapin = True
                elif lead_x > 335.0 and abs(lead_y) < goal_hh + 40.0 and abs(lead_y - opp_gk[1]) > 52.0:
                    val += 3.8 + (0.65 if reflex_opp_gk else 0.0) + (1.7 if opp_gk[0] < pitch_hw - 95.0 else 0.0) + (0.9 if lead_x > 460.0 else 0.0)
                    is_tapin = True
                elif (
                    bx > 450.0
                    and abs(by) > 95.0
                    and lead_x > 360.0
                    and abs(lead_y) < 75.0
                    and min_gblk < 0.45
                ):
                    val += 3.5
                    is_tapin = True
                elif lead_x > 300.0 and abs(lead_y) < goal_hh + 55.0:
                    val += 1.65

                if bx < 130.0 and lead_x > bx + 150.0 and recv_space > 80.0:
                    val += 1.45
                if bx < 260.0 and (lead_y * by < -2000.0) and recv_space > 85.0 and lead_x > bx + 55.0:
                    val += 1.15

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = aim_pt
                    pass_target_dist = raw_dist
                    cross_box_tapin = is_tapin
                    is_bank_pass = used_bank

        # =========================================================
        # COMPUTE ACTIONS & CURVES PER PLAYER
        # =========================================================
        out_bits: list[int] = [NONE] * team_size
        out_curves: list[int] = [0] * team_size

        for slot in range(team_size):
            px, py, pvx, pvy, pr, kick_cd, pstam, pmstam, psr, pcruise, psprint, pkstr, _, pspin, pcurve_cost = mates[slot]
            kick_range = pr + br + kick_margin
            dx_ball = bx - px
            dy_ball = by - py
            dist_ball = _hypot(dx_ball, dy_ball)
            can_kick = (dist_ball <= kick_range) and (kick_cd == 0)
            k_fat = 0.70 + 0.30 * psr

            tx, ty = px, py
            arrive_tau = 8.0
            want_sprint = False
            idle_deadband = 0.0
            kick_cmd = NONE
            curve_cmd = 0

            # =====================================================
            # ROLE 1: PORTERO (ULTRA-WALL MAX-CAP + MAX-REGEN GK)
            # =====================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_box = (bx < -pitch_hw + 225.0) and (abs(by) < goal_hh + 75.0)
                gk_is_fastest = gk_tti <= best_mate_tti + 1 and gk_tti <= best_opp_tti + 2

                if shot_threat:
                    save_t = shot_t if shot_t < gk_tti else gk_tti
                    if save_t < 1:
                        save_t = 1
                    elif save_t > TRAJ_TICKS:
                        save_t = TRAJ_TICKS
                    tx = clamp(tx_l[save_t] - 6.0, -pitch_hw + 16.0, -pitch_hw + 145.0)
                    ty = clamp(ty_l[save_t], -goal_hh + 14.0, goal_hh - 14.0)
                    arrive_tau = 1.65
                    want_sprint = pstam > 0.08
                elif in_box and gk_is_fastest and bx < -pitch_hw + 185.0:
                    open_y_bias = 0.0
                    if best_opp_tti > 4:
                        top_blk = lane_blocked_score(bx, by, bx + 260.0, -175.0, opps_pred, 28.0)
                        bot_blk = lane_blocked_score(bx, by, bx + 260.0, 175.0, opps_pred, 28.0)
                        open_y_bias = 6.0 if top_blk < bot_blk else -6.0
                    tx = gk_ix - 12.0
                    ty = gk_iy + open_y_bias
                    arrive_tau = 2.6
                    want_sprint = (best_opp_tti <= gk_tti + 4) and (psr > 0.50)
                else:
                    tx, ty = gk_angle_bisector_pos(
                        bx,
                        by,
                        bvx,
                        bvy,
                        bomega,
                        pitch_hw,
                        goal_hh,
                        protect_mode=(protect_lead or lockdown_late),
                        cannon_threat_near=cannon_threat_near,
                    )
                    arrive_tau = 5.0
                    if bx < -150.0 and abs(ty - py) > (38.0 if cannon_threat_near else 48.0) and psr > 0.42:
                        want_sprint = True
                    elif psr < 0.94 and bx > -80.0:
                        idle_deadband = 15.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    use_pow = (best_opp_tti <= 4 and opp_ball_dist < 64.0 and psr > 0.62)
                    k_str = pkstr * (MULT_POWER if use_pow else MULT_STANDARD) * k_fat
                    vx_a = bvx + k_str * nx
                    vy_a = bvy + k_str * ny
                    om_a = bomega * KICK_SPIN_CARRYOVER
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, om_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.85:
                        kick_cmd = KICK_POWER if use_pow else KICK_STANDARD

            # =====================================================
            # ROLE 2: PRIMARY (CURVE CANNON FINISHER / TEMPO CARRIER)
            # =====================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = opp_ball_dist
                contested_race = (best_opp_tti <= p_tti + 5)

                in_def_danger = (bx < -pitch_hw * 0.42) and (best_opp_tti <= p_tti + 10)
                opp_gk_off_line = (opp_gk[0] < pitch_hw - 96.0)
                opp_gk_rushing = (opp_gk[0] < pitch_hw - 88.0)
                shoot_x_min = 95.0 if (chase_trail or slow_opp_gk or pkstr >= 6.8) else 145.0
                in_shoot_zone = (
                    ((bx > shoot_x_min) or (opp_gk_off_line and bx > 0.0))
                    and (abs(by) < goal_hh + 175.0)
                    and (not in_attack_corner)
                )

                pow_str = pkstr * MULT_POWER * k_fat
                if bx > 0.0 and not opp_kickoff:
                    shot_y, shot_blk, gk_margin = best_goal_shot(
                        ix,
                        iy,
                        opps_pred,
                        opp_gk,
                        opp_gk_sprint,
                        pitch_hw,
                        safe_goal_y,
                        pow_str + (bvx * 0.4 if bvx > 0.0 else 0.0),
                        rebound_ready,
                    )
                else:
                    shot_y, shot_blk, gk_margin = 0.0, 1.0, -999.0

                want_pass = False
                desired_kick_mult = MULT_STANDARD
                desired_kick_cmd = KICK_STANDARD
                # High-kick 7.20 players deliver MEDIUM at 5.04 impulse (v3 STANDARD speed!)
                med_pass_max = 340.0 if pkstr >= 6.8 else (290.0 if pkstr >= 6.2 else 245.0)

                if our_kickoff:
                    routine = mem.post_kickoff_routine
                    if routine == 0:
                        aim_x, aim_y = 360.0, -145.0
                    elif routine == 1:
                        aim_x, aim_y = 360.0, 145.0
                    else:
                        aim_x, aim_y = 115.0, -(pitch_hh - br)
                    if pkstr >= 6.6:
                        desired_kick_mult, desired_kick_cmd = MULT_MEDIUM, KICK_MEDIUM
                    else:
                        desired_kick_mult, desired_kick_cmd = MULT_STANDARD, KICK_STANDARD
                    want_pass = True
                elif opp_kickoff:
                    aim_x, aim_y = pitch_hw, 0.0
                elif lockdown_late and bx > 180.0 and abs(by) > 95.0 and opp_close < 130.0:
                    aim_x = pitch_hw - 55.0
                    aim_y = (pitch_hh - 40.0) if by >= 0.0 else -(pitch_hh - 40.0)
                    desired_kick_mult, desired_kick_cmd = MULT_SOFT, KICK_SOFT
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 100.0:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        if (not is_bank_pass) and pass_target_dist < med_pass_max and opp_close > 48.0:
                            desired_kick_mult, desired_kick_cmd = MULT_MEDIUM, KICK_MEDIUM
                        else:
                            desired_kick_mult, desired_kick_cmd = MULT_STANDARD, KICK_STANDARD
                    else:
                        top_c_blk = lane_blocked_score(bx, by, bx + 340.0, -pitch_hh + 45.0, opps_pred, 25.0)
                        bot_c_blk = lane_blocked_score(bx, by, bx + 340.0, pitch_hh - 45.0, opps_pred, 25.0)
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
                        use_pow_clr = (bx < -430.0 and opp_close < 68.0 and psr > 0.65)
                        desired_kick_mult = MULT_POWER if use_pow_clr else MULT_STANDARD
                        desired_kick_cmd = KICK_POWER if use_pow_clr else KICK_STANDARD
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        if pass_target_dist < 120.0 and pkstr >= 6.4:
                            desired_kick_mult, desired_kick_cmd = MULT_SOFT, KICK_SOFT
                        elif pass_target_dist < med_pass_max:
                            desired_kick_mult, desired_kick_cmd = MULT_MEDIUM, KICK_MEDIUM
                        else:
                            desired_kick_mult, desired_kick_cmd = MULT_STANDARD, KICK_STANDARD
                    else:
                        aim_x = pitch_hw - 135.0
                        aim_y = -32.0 if by > 0.0 else 32.0
                        desired_kick_mult, desired_kick_cmd = MULT_MEDIUM, KICK_MEDIUM
                elif in_shoot_zone:
                    aim_x, aim_y = pitch_hw, shot_y
                    # Proactive Banana-Approach Aiming: aim slightly inside or outside blocker so curve bends into corner!
                    if curve_enabled and pspin >= 0.55 and pstam > 0.34 and 190.0 < bx < 610.0 and abs(shot_y) > 35.0:
                        bend = clamp((pitch_hw - ix) * 0.105 * pspin, 16.0, 38.0)
                        aim_in_y = shot_y - bend if shot_y > 0.0 else shot_y + bend
                        blk_in = lane_blocked_score(ix, iy, pitch_hw, aim_in_y, opps_pred, 20.0)
                        if blk_in + 0.10 < shot_blk or (shot_blk < 0.25 and blk_in < 0.25 and bx < 520.0):
                            aim_y = aim_in_y
                        elif shot_blk > 0.28:
                            aim_out_y = shot_y + bend if shot_y > 0.0 else shot_y - bend
                            if lane_blocked_score(ix, iy, pitch_hw, aim_out_y, opps_pred, 20.0) + 0.14 < shot_blk:
                                aim_y = aim_out_y
                    desired_kick_mult, desired_kick_cmd = MULT_STANDARD, KICK_STANDARD
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and abs(by) > (42.0 if opp_gk_rushing else 52.0)
                        and not (bx > 460.0 and shot_blk < 0.30 and gk_margin > 3.0)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        if pass_target_dist < 115.0 and pkstr >= 6.4:
                            desired_kick_mult, desired_kick_cmd = MULT_SOFT, KICK_SOFT
                        elif pass_target_dist < med_pass_max:
                            desired_kick_mult, desired_kick_cmd = MULT_MEDIUM, KICK_MEDIUM
                    elif (
                        shot_blk > (0.62 if box_crashers >= 1 else 0.54)
                        and pass_target_slot != -1
                        and best_pass_val > 1.18
                        and not (rebound_ready and bx > 440.0 and shot_blk < 0.80)
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                        if pass_target_dist < med_pass_max:
                            desired_kick_mult, desired_kick_cmd = MULT_MEDIUM, KICK_MEDIUM
                    elif (
                        bx > 365.0
                        and abs(by) > 95.0
                        and shot_blk > 0.48
                        and box_crashers >= 1
                        and pass_target_slot == -1
                    ):
                        aim_x = pitch_hw - 10.0
                        aim_y = (goal_hh + 34.0) if by > 0.0 else -(goal_hh + 34.0)
                elif pass_target_slot != -1 and bx > -340.0 and (opp_close < 135.0 or best_pass_val > 1.55 or is_bank_pass):
                    aim_x, aim_y = pass_target_pt
                    want_pass = True
                    if (not is_bank_pass) and pass_target_dist < med_pass_max and (bx > -180.0 or opp_close > 42.0):
                        desired_kick_mult, desired_kick_cmd = MULT_MEDIUM, KICK_MEDIUM
                    elif (not is_bank_pass) and pass_target_dist > 410.0 and psr > 0.74 and pkstr < 6.4:
                        desired_kick_mult, desired_kick_cmd = MULT_POWER, KICK_POWER
                    else:
                        desired_kick_mult, desired_kick_cmd = MULT_STANDARD, KICK_STANDARD
                elif 100.0 < bx < 520.0 and shot_blk > 0.38 and opp_close > 65.0:
                    top_blk = lane_blocked_score(ix, iy, min(pitch_hw - 110.0, ix + 240.0), -145.0, opps_pred, 26.0)
                    bot_blk = lane_blocked_score(ix, iy, min(pitch_hw - 110.0, ix + 240.0), 145.0, opps_pred, 26.0)
                    if weak_flank < 0.0:
                        top_blk -= 0.22
                    elif weak_flank > 0.0:
                        bot_blk -= 0.22
                    hs_sign = -1.0 if top_blk <= bot_blk else 1.0
                    aim_x = min(pitch_hw - 95.0, ix + 250.0)
                    aim_y = hs_sign * 145.0
                else:
                    aim_x, aim_y = pitch_hw, shot_y * 0.60

                if opp_kickoff:
                    tx, ty = -114.0, clamp(by * 0.35, -28.0, 28.0)
                    arrive_tau = 2.0
                else:
                    gx = aim_x - ix
                    gy = aim_y - iy
                    g_len = max(1e-4, _hypot(gx, gy))
                    aim_nx, aim_ny = gx / g_len, gy / g_len

                    align_mult = MULT_POWER if (in_shoot_zone and not want_pass) else desired_kick_mult
                    align_k_str = pkstr * align_mult * k_fat
                    eff_k_str = pkstr * desired_kick_mult * k_fat
                    if not we_have_control and bx < 220.0 and abs(by) > 60.0:
                        shadow_y = -0.18 if by > 0.0 else 0.18
                        sn_x = aim_nx
                        sn_y = aim_ny + shadow_y
                        sl = max(1e-4, _hypot(sn_x, sn_y))
                        strike_nx, strike_ny = sn_x / sl, sn_y / sl
                    else:
                        strike_nx, strike_ny = velocity_compensated_kick_dir(aim_nx, aim_ny, ivx, ivy, align_k_str)

                    strike_dist = pr + br * 0.68
                    app_x = ix - strike_nx * strike_dist
                    app_y = iy - strike_ny * strike_dist

                    behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
                    perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

                    if behind_ball > -4.0:
                        if perp_err < 15.5 and dist_ball < 88.0:
                            tx, ty = ix + strike_nx * 5.5, iy + strike_ny * 5.5
                            arrive_tau = 1.9 if contested_race else 2.5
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

                    # Disciplined Marathon Sprint Economy (v4 Champion Lesson: 0.50 chase floor, 0.74 fatigue floor)
                    sprint_floor = 0.74 if (desperate_chase or fatigue_exploit) else (0.86 if recovery_conserve else 0.80)
                    tight_race = abs(best_opp_tti - p_tti) <= 2
                    if (not we_have_control) and bx < -340.0 and dist_ball > 40.0 and psr > 0.28:
                        want_sprint = True
                    elif (
                        (not our_kickoff)
                        and we_have_control
                        and bx > 240.0
                        and opp_close > 65.0
                        and behind_ball > 0.0
                        and perp_err < 16.0
                        and psr > 0.80
                        and (not protect_lead)
                    ):
                        want_sprint = True
                    elif (not our_kickoff) and tight_race and dist_ball > 52.0 and psr > sprint_floor and (not lockdown_late):
                        want_sprint = True
                    elif desperate_chase and dist_ball > 48.0 and psr > 0.50:
                        want_sprint = True

                    if can_kick and dist_ball > 1e-4:
                        nx = dx_ball / dist_ball
                        ny = dy_ball / dist_ball

                        # 1. Multi-candidate straight + curved shot evaluation!
                        if bx > 10.0 or (opp_gk_off_line and bx > -20.0):
                            kick_cmd, curve_cmd = evaluate_curved_shot_candidates(
                                bx,
                                by,
                                bvx,
                                bvy,
                                bomega,
                                nx,
                                ny,
                                pkstr,
                                k_fat,
                                pstam,
                                psr,
                                pspin,
                                pcurve_cost,
                                opps_pred,
                                opp_gk,
                                opp_gk_idx,
                                opp_gk_sprint,
                                opp_gk_off_line,
                                slow_opp_gk,
                                reflex_opp_gk,
                                rebound_ready,
                                opp_close,
                                pitch_hw,
                                pitch_hh,
                                goal_hh,
                                safe_goal_y,
                                br,
                                curve_enabled,
                                False,
                            )

                        # 2. Passes, clearances, corner-pins, and tempo kicks
                        if kick_cmd == NONE:
                            vx_a = bvx + eff_k_str * nx
                            vy_a = bvy + eff_k_str * ny
                            v_mag = _hypot(vx_a, vy_a)
                            om_a = bomega * KICK_SPIN_CARRYOVER
                            if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, om_a, pitch_hw, pitch_hh, goal_hh):
                                if in_def_danger and vx_a > 1.05:
                                    kick_cmd = desired_kick_cmd
                                elif opp_close < 44.0 and bspeed < 0.75 and vx_a > 0.60:
                                    kick_cmd = KICK_STANDARD
                                elif lockdown_late and bx > 180.0 and abs(by) > 95.0 and opp_close < 130.0 and v_mag > 0.6:
                                    cos_a = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                                    if cos_a > 0.78:
                                        kick_cmd = KICK_SOFT
                                elif v_mag > 0.8:
                                    cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                                    high_press = (best_opp_tti <= 5) or (opp_close < 66.0)
                                    if our_kickoff and cos_align > 0.84:
                                        kick_cmd = desired_kick_cmd
                                    elif in_attack_corner and cos_align > (0.74 if high_press else 0.80):
                                        kick_cmd = desired_kick_cmd
                                    elif want_pass and cross_box_tapin and cos_align > (0.72 if high_press else 0.78):
                                        kick_cmd = desired_kick_cmd
                                    elif want_pass and cos_align > (
                                        0.89 if is_bank_pass else (0.78 if high_press else 0.86)
                                    ):
                                        kick_cmd = desired_kick_cmd
                                        if curve_enabled and (not is_bank_pass):
                                            curve_cmd = pass_bend_curve(bx, by, aim_x, aim_y, opps_pred, psr, pspin)
                                    elif bx > 240.0 and cos_align > (0.84 if high_press else 0.91) and opp_close < 96.0:
                                        kick_cmd = desired_kick_cmd
                                    elif opp_close < 76.0 and cos_align > 0.75 and vx_a > 0.75:
                                        kick_cmd = KICK_STANDARD

            # =====================================================
            # ROLE 3: FIXO (TITAN CANNON REST-DEFENSE ANCHOR)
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
                    arrive_tau = 2.9
                    want_sprint = (f_tti <= best_opp_tti + 1) and (psr > 0.66)
                elif we_have_control:
                    # Aggregate-safe trailing Fixo caps (v4 Champion Lesson: <= 185 even in desperate_chase)
                    if lockdown_late:
                        fixo_cap = -45.0
                    elif protect_lead:
                        fixo_cap = 45.0
                    elif desperate_chase:
                        fixo_cap = 185.0
                    elif chase_trail:
                        fixo_cap = 155.0
                    elif mem.camp_ticks > 70:
                        fixo_cap = 98.0
                    else:
                        fixo_cap = 115.0

                    tx = clamp(bx - (175.0 if chase_trail else 222.0), -pitch_hw + 150.0, fixo_cap)
                    ty = clamp(by * 0.42, -140.0, 140.0)
                    if bx > 180.0 and danger_opp[0] < bx - 70.0 and danger_opp[0] < 160.0:
                        tx = min(tx, max(-pitch_hw + 145.0, danger_opp[0] - 32.0))
                        ty = ty * 0.55 + clamp(danger_opp[1], -140.0, 140.0) * 0.45
                    arrive_tau = 6.6
                    if desperate_chase and _hypot(tx - px, ty - py) > 85.0 and psr > 0.64:
                        want_sprint = True
                    elif psr < 0.88 and bx > 20.0:
                        idle_deadband = 20.0 if (protect_lead or lockdown_late) else 16.0
                else:
                    deep_shift = -45.0 if (protect_lead or lockdown_late) else (30.0 if chase_trail else 0.0)
                    if bx < -245.0 and abs(by) > 165.0:
                        tx = clamp(bx - 95.0, -pitch_hw + 115.0, -230.0)
                        ty = clamp(by * 0.42, -95.0, 95.0)
                    elif bx < -340.0:
                        tx = clamp(bx - 125.0, -pitch_hw + 115.0, -200.0)
                        ty = clamp(by * 0.54, -115.0, 115.0)
                    else:
                        tx = clamp(bx * 0.62 + (-pitch_hw) * 0.38 + deep_shift, -pitch_hw + 135.0, 65.0 + deep_shift)
                        ty = clamp(by * 0.52, -145.0, 145.0)
                    mark_opp = opps[cannon_opp_idx] if cannon_opp_idx != -1 else danger_opp
                    if mark_opp[0] < bx - 25.0 and mark_opp[0] < -55.0 and abs(mark_opp[1]) < 175.0:
                        tx = min(tx, mark_opp[0] - 28.0)
                        ty = ty * 0.45 + mark_opp[1] * 0.55
                    arrive_tau = 5.0
                    if (prim_beaten and bx < -120.0 and psr > 0.48) or (
                        bx < -300.0 and _hypot(tx - px, ty - py) > 55.0 and psr > 0.28
                    ):
                        want_sprint = True
                    elif psr < 0.80 and bx > 120.0:
                        idle_deadband = 15.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    pow_str_f = pkstr * MULT_POWER * k_fat
                    vx_p = bvx + pow_str_f * nx
                    vy_p = bvy + pow_str_f * ny
                    om_a = bomega * KICK_SPIN_CARRYOVER
                    if not is_kick_own_goal_risk(bx, by, vx_p, vy_p, om_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x_magnus(bx, by, vx_p, vy_p, om_a, pitch_hw, pitch_hh, br, 65)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_p > 1.4:
                            kick_cmd = KICK_POWER
                        elif vx_p > 1.05:
                            kick_cmd = KICK_POWER if (bx < -420.0 and opp_ball_dist < 65.0 and psr > 0.65) else KICK_STANDARD

            # =====================================================
            # ROLE 4 & 5: ALAS (CURVE CANNON POACHERS / OVERLOADS)
            # =====================================================
            else:
                is_top = (slot == ala_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                if our_kickoff:
                    routine = mem.post_kickoff_routine
                    if routine == 0:
                        tx = -15.0 if is_top else -55.0
                        ty = -145.0 if is_top else 115.0
                    elif routine == 1:
                        tx = -55.0 if is_top else -15.0
                        ty = -115.0 if is_top else 145.0
                    else:
                        tx = -18.0 if is_top else -55.0
                        ty = -215.0 if is_top else 110.0
                    arrive_tau = 3.6
                elif opp_kickoff:
                    tx = -122.0
                    ty = lane_sign * 122.0
                    arrive_tau = 4.0
                elif mem.post_kickoff_ticks > 0 and we_have_control and (not ball_on_my_side) and bx > 10.0:
                    tx = clamp(bx + 270.0, 120.0, pitch_hw - 90.0)
                    ty = lane_sign * 108.0
                    arrive_tau = 3.0
                    want_sprint = psr > 0.68
                elif w_tti <= 14 and w_tti <= best_opp_tti + 1 and bx > 90.0:
                    open_cy = -aim_corner_y if opp_gk[1] >= 0.0 else aim_corner_y
                    gdx = pitch_hw - w_ix
                    gdy = open_cy - w_iy
                    gdl = max(1e-4, _hypot(gdx, gdy))
                    pow_str_w = pkstr * MULT_POWER * k_fat
                    snx, sny = velocity_compensated_kick_dir(gdx / gdl, gdy / gdl, w_ivx, w_ivy, pow_str_w)
                    tx = w_ix - snx * (pr + br * 0.66)
                    ty = w_iy - sny * (pr + br * 0.66)
                    arrive_tau = 2.3
                    want_sprint = psr > 0.56
                elif attack_shot_live and (not lockdown_late):
                    if not ball_on_my_side:
                        tx = pitch_hw - 95.0
                        ty = lane_sign * 52.0
                    else:
                        tx = pitch_hw - 148.0
                        ty = lane_sign * 24.0
                    arrive_tau = 3.2
                    want_sprint = (_hypot(tx - px, ty - py) > 45.0) and (psr > 0.58)
                elif we_have_control:
                    if lockdown_late:
                        tx = (
                            clamp(bx - 110.0, -pitch_hw + 210.0, 120.0)
                            if not ball_on_my_side
                            else clamp(bx + 60.0, -180.0, pitch_hw - 120.0)
                        )
                        ty = lane_sign * (95.0 if not ball_on_my_side else 185.0)
                        arrive_tau = 6.0
                        if psr < 0.88:
                            idle_deadband = 22.0
                    elif not ball_on_my_side:
                        if bx > 140.0:
                            tx = clamp(bx + 205.0, 425.0, pitch_hw - 86.0)
                            ty = lane_sign * clamp(98.0 - max(0.0, (bx - 200.0) * 0.22), 45.0, 105.0)
                            arrive_tau = 4.4
                            if (
                                _hypot(tx - px, ty - py) > 100.0
                                and psr > (0.64 if (fatigue_exploit or chase_trail) else 0.78)
                                and (not protect_lead)
                            ):
                                want_sprint = True
                        else:
                            push_x = 325.0 if chase_trail else 305.0
                            tx = clamp(bx + push_x, 20.0, pitch_hw - 90.0)
                            ty = lane_sign * 142.0
                            arrive_tau = 5.4
                            if psr < 0.88:
                                idle_deadband = 17.0
                    else:
                        if in_attack_corner:
                            tx = pitch_hw - 148.0
                            ty = -lane_sign * 22.0
                            arrive_tau = 4.6
                        elif bx > 410.0 and abs(by) > 125.0 and best_mate_tti <= best_opp_tti:
                            tx = pitch_hw - 155.0
                            ty = clamp(by * 0.25, -45.0, 45.0)
                            arrive_tau = 4.8
                        else:
                            tx = clamp(bx + 95.0, -210.0, pitch_hw - 150.0)
                            ty = lane_sign * 190.0
                            arrive_tau = 6.0
                            if psr < 0.88:
                                idle_deadband = 17.0
                else:
                    if ball_on_my_side:
                        if trap_active:
                            tx = clamp(bx - 52.0, -pitch_hw + 165.0, 195.0)
                            ty = clamp(by - lane_sign * 40.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                            arrive_tau = 4.2
                            want_sprint = (_hypot(tx - px, ty - py) > 78.0) and (psr > 0.80) and (not recovery_conserve)
                        else:
                            drop_x = -145.0 if (protect_lead or lockdown_late) else -115.0
                            tx = clamp(bx + drop_x, -pitch_hw + 180.0, 220.0)
                            ty = clamp(by * 0.72 + lane_sign * 40.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                            arrive_tau = 5.8
                            if bx < -280.0 and _hypot(tx - px, ty - py) > 90.0 and psr > 0.58:
                                want_sprint = True
                    else:
                        fp_threat = None
                        if bx < -85.0:
                            best_fpx = 1e9
                            for ox, oy, _, _, _, _ in opps:
                                if ox < -140.0 and oy * lane_sign > 22.0 and ox < best_fpx:
                                    best_fpx = ox
                                    fp_threat = (ox, oy)
                        if fp_threat is not None:
                            tx = clamp(fp_threat[0] - 28.0, -pitch_hw + 130.0, 120.0)
                            ty = clamp(fp_threat[1] * 0.85, -pitch_hh + 55.0, pitch_hh - 55.0)
                            arrive_tau = 4.5
                            want_sprint = (_hypot(tx - px, ty - py) > 65.0) and (psr > 0.60)
                        elif bx < -180.0 and (not lockdown_late):
                            tx = clamp(bx + (260.0 if chase_trail else 235.0), -250.0, 165.0)
                            ty = lane_sign * 110.0
                            arrive_tau = 6.2
                        else:
                            tuck_y = 78.0 if (protect_lead or lockdown_late) else 92.0
                            tx = clamp(bx - (110.0 if lockdown_late else 75.0), -pitch_hw + 205.0, 235.0)
                            ty = lane_sign * tuck_y
                            arrive_tau = 6.2
                            if psr < 0.82 and bx > 80.0:
                                idle_deadband = 15.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    # Alas can also unleash curved first-time finishes!
                    if bx > 120.0:
                        kick_cmd, curve_cmd = evaluate_curved_shot_candidates(
                            bx,
                            by,
                            bvx,
                            bvy,
                            bomega,
                            nx,
                            ny,
                            pkstr,
                            k_fat,
                            pstam,
                            psr,
                            pspin,
                            pcurve_cost,
                            opps_pred,
                            opp_gk,
                            opp_gk_idx,
                            opp_gk_sprint,
                            (opp_gk[0] < pitch_hw - 96.0),
                            slow_opp_gk,
                            reflex_opp_gk,
                            rebound_ready,
                            opp_ball_dist,
                            pitch_hw,
                            pitch_hh,
                            goal_hh,
                            safe_goal_y,
                            br,
                            curve_enabled,
                            True,
                        )
                    if kick_cmd == NONE:
                        pow_str_a = pkstr * MULT_POWER * k_fat
                        vx_p = bvx + pow_str_a * nx
                        vy_p = bvy + pow_str_a * ny
                        om_a = bomega * KICK_SPIN_CARRYOVER
                        if not is_kick_own_goal_risk(bx, by, vx_p, vy_p, om_a, pitch_hw, pitch_hh, goal_hh):
                            if vx_p > 1.45 and bx < -120.0:
                                kick_cmd = KICK_STANDARD
                            elif bx > 180.0 and not lockdown_late:
                                med_str_a = pkstr * MULT_MEDIUM * k_fat
                                vx_m = bvx + med_str_a * nx
                                vy_m = bvy + med_str_a * ny
                                v_mag = _hypot(vx_m, vy_m)
                                if v_mag > 1.4:
                                    vn_x = vx_m / v_mag
                                    vn_y = vy_m / v_mag
                                    for j in outfield:
                                        if j == slot:
                                            continue
                                        mx, my = mates[j][0], mates[j][1]
                                        if mx > 350.0 and abs(my) < goal_hh + 50.0 and abs(my - by) > 55.0:
                                            tdx = mx - bx
                                            tdy = my - by
                                            td = _hypot(tdx, tdy)
                                            if 65.0 < td < 360.0:
                                                if (vn_x * tdx + vn_y * tdy) / td > 0.86:
                                                    if lane_blocked_score(bx, by, mx, my, opps_pred, 22.0) < 0.45:
                                                        kick_cmd = KICK_MEDIUM if td < 290.0 else KICK_STANDARD
                                                        break

            # Anti-clumping teammate separation
            if slot != best_gk and not is_kickoff:
                sep_x = 0.0
                sep_y = 0.0
                min_sep = 48.0 if slot != best_prim else 34.0
                min_sep_sq = min_sep * min_sep
                for j in range(team_size):
                    if j == slot:
                        continue
                    sdx = px - mates[j][0]
                    sdy = py - mates[j][1]
                    sd2 = sdx * sdx + sdy * sdy
                    if 1e-6 < sd2 < min_sep_sq:
                        sd = _sqrt(sd2)
                        push = (min_sep - sd) * 1.1
                        sep_x += (sdx / sd) * push
                        sep_y += (sdy / sd) * push
                tx += sep_x
                ty += sep_y

            bits = steer_to_point(
                px,
                py,
                pvx,
                pvy,
                tx,
                ty,
                arrive_tau,
                pstam,
                psr,
                pcruise,
                psprint,
                want_sprint,
                idle_deadband,
            )
            if kick_cmd != NONE:
                bits = (bits & ~SPRINT) | kick_cmd
            else:
                curve_cmd = 0

            if team == 1:
                bits = mirror_bits_x(bits)
                curve_cmd = -curve_cmd

            out_bits[slot] = bits
            out_curves[slot] = curve_cmd

        return out_bits, out_curves


def main() -> None:
    gc.disable()
    bot = MagnusScouterBot()
    readline = sys.stdin.buffer.readline
    write = sys.stdout.buffer.write
    flush = sys.stdout.buffer.flush
    loads = json.loads
    dumps = json.dumps
    act = bot.act_for_match

    while True:
        raw = readline()
        if not raw:
            break
        if raw == b"\n":
            continue
        msg = loads(raw)
        mtype = msg.get("type")

        if mtype == "step_batch":
            parts = []
            for st in msg["states"]:
                inp, crv = act(st)
                if len(inp) == 5:
                    parts.append(
                        f'{{"matchId":{st["matchId"]},"inputs":[{inp[0]},{inp[1]},{inp[2]},{inp[3]},{inp[4]}],"curves":[{crv[0]},{crv[1]},{crv[2]},{crv[3]},{crv[4]}]}}'
                    )
                else:
                    parts.append(dumps({"matchId": st["matchId"], "inputs": inp, "curves": crv}, separators=(",", ":")))
            write(f'{{"type":"act_batch","batchSeq":{msg["batchSeq"]},"actions":[{",".join(parts)}]}}\n'.encode("ascii"))
            flush()
        elif mtype == "init":
            resp = bot.on_init(msg)
            write((dumps(resp, separators=(",", ":")) + "\n").encode("utf-8"))
            flush()
        elif mtype == "reset_matches":
            bot.on_reset_matches(msg)
        elif mtype == "shutdown":
            break


if __name__ == "__main__":
    main()
