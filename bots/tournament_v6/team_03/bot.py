#!/usr/bin/env python3
"""
Sporting Mistral (team_03, tournament_v6) — 5v5 HaxBall Championship Bot
(`huge` 1500x640, `--stamina --variable-kick --curve-shots --player-stats --timeout-ms 16 --jitter 15`).

Tactical & Physics Architecture (v2 — Forensic Replay-Hardened):
  1. 6-Stat Zero-Sum Roster (sum == 0.0 per player):
     - Slot 0 (Portero): 0.195 Max-Cap Dive + 0.0085/tick Max-Regen Curve-Reading GK (finesse=-1.0).
     - Slot 1 (Cierre / Fixo): 0.125 Cruise + 7.20 Cannon + 1.25 Max-Stamina Tank Anchor (finesse=-1.0).
     - Slots 2 & 3 (Mistral Tank Engines): 0.125 Cruise + 7.20 Cannon + 1.10 Stamina + 0.53 Spin (+0.40/-0.40).
     - Slot 4 (Segundo Palo Tank Finisher): 0.125 Cruise + 7.20 Cannon + 1.10 Stamina + 0.53 Spin (+0.40/-0.40).
  2. Engine-Exact 2D Magnus + Wall-English Trajectory & Exact GK Contact-Plane Intercept:
     - Exact Stage 3 Magnus (`0.015 * omega * (-vy, vx)`), Stage 4 wall/endline bounce (`0.50` restitution,
       `0.08 * omega * speed` english, `0.50` spin retention), Stage 5 damping (`0.99` vel, `0.985` spin).
     - GK intercepts curved shots at exact contact plane (`x = -pitch_hw + 42`), preserves 90%+ dive stamina,
       never chases wide corner balls outside goalposts, and forbids across-own-box centering clearances.
  3. On-Frame Curve-Disguise Approach + Sign-Pruned Multi-Tier Contact Shot Solver:
     - Keeps approach tangents post-safe (zero end-wall rebound giveaways!) while pre-setting inside-post
       Out-Swinger / around-blocker angles and evaluating `POWER` & `STANDARD` across `(0, +-60, +-100)`.
  4. Phase-Exact `--jitter 15` Kickoff Playbook & O(5)/Tick Kinematic Blind Scouting (`fogOfStats = true`).
  5. Hardened 60 FPS (`--timeout-ms 16 --batch-size 10`) Zero-Fault Runtime (`~1.1 ms` batch-10).
"""

from __future__ import annotations

import gc
import json
import math
import sys

# 1-byte PlayerInput bitmask constants
NONE = 0
UP = 1 << 0          # 1
DOWN = 1 << 1        # 2
LEFT = 1 << 2        # 4
RIGHT = 1 << 3       # 8
KICK = 1 << 4        # 16
SPRINT = 1 << 5      # 32

# 2-bit Kick Power Tiers (bits 6..7)
KICK_STD = 0         # 1.00x impulse, 0.12 stam
KICK_SOFT = 1 << 6   # 64:  0.40x impulse, 0.04 stam
KICK_MED = 2 << 6    # 128: 0.70x impulse, 0.08 stam
KICK_PWR = 3 << 6    # 192: 1.30x impulse, 0.22 stam

MULT_STD = 1.00
MULT_SOFT = 0.40
MULT_MED = 0.70
MULT_PWR = 1.30

COST_STD = 0.12
COST_SOFT = 0.04
COST_MED = 0.08
COST_PWR = 0.22

# Base physics constants (`huge` stadium: 1500x640, goal mouth 210, kickoff_radius 100)
BASE_PLAYER_ACCEL = 0.100
PLAYER_DAMPING = 0.96
INV_PLAYER_DAMPING = 1.0 / PLAYER_DAMPING
INV_ONE_MINUS_DAMP = 1.0 / (1.0 - PLAYER_DAMPING)  # 25.0
BALL_DAMPING = 0.99
INV_BALL_DAMPING = 1.0 / BALL_DAMPING
BALL_WALL_RESTITUTION = 0.50
BASE_KICK_STRENGTH = 5.0
GOALPOST_RADIUS = 8.0
BASE_MAX_SPEED = BASE_PLAYER_ACCEL * INV_ONE_MINUS_DAMP  # 2.5

# 2D Magnus & Wall-English constants (exact match to crates/haxball-core)
MAGNUS_COEF = 0.015
SPIN_DAMPING = 0.985
WALL_SPIN_RETENTION = 0.50
WALL_ENGLISH_COEF = 0.08
KICK_SPIN_CARRYOVER = 0.25
BASE_CURVE_STAM_COST = 0.10
BASE_MAX_SPIN = 0.65

INV_SQRT2 = 0.7071067811865475
TAN_67_5 = 2.414213562373095

TEAM_NAME = "SportingMistralFS"

# Zero-sum 5-player 6-stat roster (each vector sums strictly to 0.0 in [-1.0, +1.0]^6)
ROSTER_WEIGHTS: list[dict[str, float]] = [
    # Slot 0: 0.195-Cap Dive + 0.0085 Max-Regen Portero GK (dumps finesse=-1.00 & kick=-1.00)
    {"cruise": 1.00, "sprint": 0.84, "kick": -1.00, "stamina": -0.84, "regen": 1.00, "finesse": -1.00},
    # Slot 1: 1.25-Stamina 7.20-Kick Iron Fixo (dumps finesse=-1.00)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 1.00, "regen": -1.00, "finesse": -1.00},
    # Slot 2: 1.10-Stamina 7.20-Kick Mistral Midfield Engine (0.53 spin)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
    # Slot 3: 0.195 Max-Cap Sprint + 7.20-Kick Mistral Spearhead (4.68 spd breakaway finisher & anti-sprinter hound)
    {"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -0.84, "regen": -1.00, "finesse": -1.00},
    # Slot 4: 1.00-Stamina 7.20-Kick Segundo Palo Specialist Bot (0.65 kink-optimal spin @ 1.00x cost)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
]

# Precomputed player kinematics tables for t = 0..66 ticks (at nominal accel = 0.100)
MAX_PRED_TICKS = 66
TRAJ_TICKS = 64
DRIFT_FACTOR = [0.0] * (MAX_PRED_TICKS + 1)
REACH_RADIUS = [0.0] * (MAX_PRED_TICKS + 1)
_d = 1.0
for _t in range(1, MAX_PRED_TICKS + 1):
    _d *= PLAYER_DAMPING
    DRIFT_FACTOR[_t] = (1.0 - _d) * INV_ONE_MINUS_DAMP * PLAYER_DAMPING
    REACH_RADIUS[_t] = BASE_MAX_SPEED * (_t - (1.0 - _d) * INV_ONE_MINUS_DAMP)

# Precomputed X-mirror lookup table for all 256 1-byte PlayerInput values
MIRROR_LUT = [0] * 256
for _b in range(256):
    _out = _b & ~(LEFT | RIGHT)
    if _b & LEFT:
        _out |= RIGHT
    if _b & RIGHT:
        _out |= LEFT
    MIRROR_LUT[_b] = _out

_sqrt = math.sqrt
_hypot = math.hypot
_log = math.log
_INV_LOG_099 = 1.0 / math.log(0.99)


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def steer_to_point(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    cruise_accel: float,
    sprint_mult: float,
    stam_ratio: float,
    stam_abs: float,
    use_sprint: bool = False,
    idle_deadband: float = 1.3,
    arrive_tau: float = 8.0,
    _sqrt=_sqrt,
) -> int:
    """O(1) exact attribute-aware 8-way PD steering controller with active-rest deadband."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    v2 = pvx * pvx + pvy * pvy

    if d2 <= idle_deadband * idle_deadband:
        if idle_deadband >= 7.0 and v2 < 0.42:
            return NONE
        if v2 < 0.03:
            return NONE

    can_sprint = use_sprint and (stam_abs > 0.06) and (stam_ratio > 0.12) and (d2 > 49.0)
    eff_accel = cruise_accel * (0.65 + 0.35 * stam_ratio)
    if can_sprint:
        eff_accel *= sprint_mult
    max_speed = eff_accel * 24.8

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

    tax = vdx * INV_PLAYER_DAMPING - pvx
    tay = vdy * INV_PLAYER_DAMPING - pvy
    atx = tax if tax >= 0.0 else -tax
    aty = tay if tay >= 0.0 else -tay

    half_acc = 0.5 * eff_accel
    if atx >= aty * TAN_67_5:
        if atx < half_acc:
            return NONE
        bits = RIGHT if tax > 0.0 else LEFT
    elif aty >= atx * TAN_67_5:
        if aty < half_acc:
            return NONE
        bits = DOWN if tay > 0.0 else UP
    else:
        if (atx + aty) * INV_SQRT2 < half_acc:
            return NONE
        bits = (RIGHT if tax > 0.0 else LEFT) | (DOWN if tay > 0.0 else UP)

    return (bits | SPRINT) if can_sprint else bits


def compute_mate_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    cruise_accel: float,
    sprint_mult: float,
    stam_ratio: float,
    traj_x: list[float],
    traj_y: list[float],
    traj_vx: list[float],
    traj_vy: list[float],
    reach_bonus: float,
    _df=DRIFT_FACTOR,
    _rr=REACH_RADIUS,
    _hypot=_hypot,
) -> tuple[int, float, float, float, float]:
    """Stride-4 + 1-tick refined attribute-aware TTI using flat trajectory buffers."""
    b0x = traj_x[0]
    b0y = traj_y[0]
    dx0 = b0x - px
    dy0 = b0y - py
    if dx0 * dx0 + dy0 * dy0 <= reach_bonus * reach_bonus:
        return 0, b0x, b0y, traj_vx[0], traj_vy[0]

    base_mult = (cruise_accel * 10.0) * (0.65 + 0.35 * stam_ratio)
    rmult = base_mult * (1.0 + (sprint_mult - 1.0) * 0.28) if stam_ratio > 0.72 else base_mult

    for t in range(4, TRAJ_TICKS + 1, 4):
        df = _df[t]
        r = _rr[t] * rmult + reach_bonus
        ex = traj_x[t] - (px + pvx * df)
        if ex > r or ex < -r:
            continue
        ey = traj_y[t] - (py + pvy * df)
        if ey > r or ey < -r:
            continue
        if ex * ex + ey * ey <= r * r:
            for tr in range(t - 3, t):
                dfr = _df[tr]
                erx = traj_x[tr] - (px + pvx * dfr)
                ery = traj_y[tr] - (py + pvy * dfr)
                rr = _rr[tr] * rmult + reach_bonus
                if erx * erx + ery * ery <= rr * rr:
                    return tr, traj_x[tr], traj_y[tr], traj_vx[tr], traj_vy[tr]
            return t, traj_x[t], traj_y[t], traj_vx[t], traj_vy[t]

    lx = traj_x[TRAJ_TICKS]
    ly = traj_y[TRAJ_TICKS]
    dist = _hypot(lx - px, ly - py)
    denom = 2.25 * rmult
    est = int(dist / (denom if denom > 1.4 else 1.4)) + 4
    return (TRAJ_TICKS + 1 if TRAJ_TICKS + 1 > est else est), lx, ly, traj_vx[TRAJ_TICKS], traj_vy[TRAJ_TICKS]


def compute_opp_min_tti(
    opps: list[tuple[float, float, float, float, float, float, float]],
    traj_x: list[float],
    traj_y: list[float],
    reach_bonus: float,
    _df=DRIFT_FACTOR,
    _rr=REACH_RADIUS,
    _hypot=_hypot,
) -> int:
    """Early-exit minimum opponent TTI with burst-decay sprint cap."""
    best_t = 99
    rb2 = reach_bonus * reach_bonus
    b0x = traj_x[0]
    b0y = traj_y[0]

    for ox, oy, ovx, ovy, oratio, cruise_sc, spr_est in opps:
        dx0 = b0x - ox
        dy0 = b0y - oy
        if dx0 * dx0 + dy0 * dy0 <= rb2:
            return 0
        base_m = cruise_sc * (0.65 + 0.35 * oratio)
        burst_m = base_m * (1.13 if (oratio > 0.65 and spr_est > 1.44) else (1.08 if oratio > 0.72 else 1.0))
        limit = best_t if best_t <= TRAJ_TICKS else TRAJ_TICKS
        found = False
        for t in range(4, limit + 1, 4):
            df = _df[t]
            rmult = burst_m if t <= 20 else base_m
            r = _rr[t] * rmult + reach_bonus
            ex = traj_x[t] - (ox + ovx * df)
            if ex > r or ex < -r:
                continue
            ey = traj_y[t] - (oy + ovy * df)
            if ey > r or ey < -r:
                continue
            if ex * ex + ey * ey <= r * r:
                found = True
                for tr in range(t - 3, t):
                    if tr >= best_t:
                        break
                    dfr = _df[tr]
                    rm_r = burst_m if tr <= 20 else base_m
                    erx = traj_x[tr] - (ox + ovx * dfr)
                    ery = traj_y[tr] - (oy + ovy * dfr)
                    rr = _rr[tr] * rm_r + reach_bonus
                    if erx * erx + ery * ery <= rr * rr:
                        best_t = tr
                        break
                else:
                    if t < best_t:
                        best_t = t
                break
        if not found and best_t > TRAJ_TICKS:
            dist = _hypot(traj_x[TRAJ_TICKS] - ox, traj_y[TRAJ_TICKS] - oy)
            denom = 2.25 * base_m
            est = int(dist / (denom if denom > 1.4 else 1.4)) + 4
            if est <= TRAJ_TICKS:
                est = TRAJ_TICKS + 1
            if est < best_t:
                best_t = est
    return best_t


def ray_crosses_x_curved(
    x0: float,
    y0: float,
    vx: float,
    vy: float,
    omega: float,
    target_x: float,
    pitch_hh: float,
    br: float = 10.0,
    max_ticks: int = 70,
    _hypot=_hypot,
) -> tuple[bool, float, int, bool, float, float]:
    """
    Simulate 2D Magnus-curved damped ball (with sideline bounce + spin english)
    matching crates/haxball-core Stages 3-5 exactly.
    Returns (hits, y_cross, ticks, bounced, mid_x, mid_y).
    """
    going_right = target_x > x0
    if (going_right and vx <= 0.1) or ((not going_right) and vx >= -0.1):
        return False, y0, max_ticks, False, x0, y0
    x, y, cvx, cvy, om = x0, y0, vx, vy, omega
    max_y = pitch_hh - br
    neg_max_y = -max_y
    mid_x, mid_y = x0, y0
    half_x = 0.5 * (x0 + target_x)
    mid_captured = False
    bounced = False

    if -1e-5 < om < 1e-5:
        dx_tot = target_x - x0
        y_lin = y0 + (vy / vx) * dx_tot
        if neg_max_y <= y_lin <= max_y:
            ratio = 0.01 * dx_tot / vx
            if ratio >= 0.999:
                return False, y_lin, max_ticks, False, 0.5 * (x0 + target_x), 0.5 * (y0 + y_lin)
            t_est = int(_log(1.0 - ratio) * _INV_LOG_099) + 1
            if t_est <= max_ticks:
                return True, y_lin, (t_est if t_est > 1 else 1), False, 0.5 * (x0 + target_x), 0.5 * (y0 + y_lin)
            return False, y_lin, max_ticks, False, 0.5 * (x0 + target_x), 0.5 * (y0 + y_lin)

        for t in range(1, max_ticks + 1):
            x += cvx
            y += cvy
            if y > max_y:
                y = max_y - (y - max_y) * 0.5
                if cvy > 0.0:
                    cvy = -cvy * 0.5
                bounced = True
            elif y < neg_max_y:
                y = neg_max_y + (neg_max_y - y) * 0.5
                if cvy < 0.0:
                    cvy = -cvy * 0.5
                bounced = True
            cvx *= 0.99
            cvy *= 0.99
            if (not mid_captured) and ((going_right and x >= half_x) or ((not going_right) and x <= half_x)):
                mid_x, mid_y = x, y
                mid_captured = True
            if (going_right and x >= target_x) or ((not going_right) and x <= target_x):
                return True, y, t, bounced, mid_x, mid_y
        return False, y, max_ticks, bounced, mid_x, mid_y

    for t in range(2, max_ticks + 1, 2):
        px_prev, py_prev = x, y
        m_om = 0.029775 * om
        nvx = cvx - m_om * cvy
        nvy = cvy + m_om * cvx
        cvx, cvy = nvx, nvy
        x += cvx * 1.99
        y += cvy * 1.99
        if y > max_y:
            y = max_y - (y - max_y) * 0.5
            if cvy > 0.0:
                pre_spd = _hypot(cvx, cvy)
                cvy = -cvy * 0.5
                cvx += WALL_ENGLISH_COEF * om * pre_spd
                om *= WALL_SPIN_RETENTION
            bounced = True
        elif y < neg_max_y:
            y = neg_max_y + (neg_max_y - y) * 0.5
            if cvy < 0.0:
                pre_spd = _hypot(cvx, cvy)
                cvy = -cvy * 0.5
                cvx -= WALL_ENGLISH_COEF * om * pre_spd
                om *= WALL_SPIN_RETENTION
            bounced = True
        cvx *= 0.9801
        cvy *= 0.9801
        om *= 0.970225
        if (not mid_captured) and ((going_right and x >= half_x) or ((not going_right) and x <= half_x)):
            mid_x, mid_y = x, y
            mid_captured = True
        if (going_right and x >= target_x) or ((not going_right) and x <= target_x):
            dx_s = x - px_prev
            frac = (target_x - px_prev) / dx_s if (dx_s > 1e-4 or dx_s < -1e-4) else 1.0
            return True, py_prev + (y - py_prev) * frac, (t - 1 if frac < 0.5 else t), bounced, mid_x, mid_y
        if (going_right and cvx <= 0.05) or ((not going_right) and cvx >= -0.05):
            break
    return False, y, max_ticks, bounced, mid_x, mid_y


def is_kick_own_goal_or_slot_risk(
    bx: float,
    by: float,
    vx_after: float,
    vy_after: float,
    omega_after: float,
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
    allow_emergency_across: bool = False,
) -> bool:
    """
    Return True if post-kick velocity (+ spin) either:
      1) threatens our own goal (`vx_after < -0.15`), OR
      2) centers the ball across our own penalty spot (`bx < -410`, `|by| > 42`, crossing `y = 0` inside `x < -350`)!
    """
    if vx_after < -0.15:
        if bx < -pitch_hw + 250.0 and vx_after < -1.0 and abs(by) < goal_hh + 85.0:
            return True
        hits, y_cross, _, _, _, _ = ray_crosses_x_curved(
            bx, by, vx_after, vy_after, omega_after, -pitch_hw + 12.0, pitch_hh, 10.0, 62
        )
        if hits and abs(y_cross) <= goal_hh + 44.0:
            return True
    elif (not allow_emergency_across) and bx < -410.0 and abs(by) > 42.0 and (by * vy_after < 0.0) and vx_after < 4.8:
        vy_abs = -vy_after if vy_after < 0.0 else vy_after
        if vy_abs > 0.8:
            x_at_center = bx + vx_after * (abs(by) / vy_abs)
            if x_at_center < -350.0:
                return True
    return False


def lane_blocked_score(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opp_pred: list[tuple[float, float]],
    corridor_r: float = 24.0,
    _sqrt=_sqrt,
) -> float:
    """Fast inlined blockage score using pre-predicted opponent positions."""
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 1e-6:
        return 0.0
    inv_ab = 1.0 / ab_len_sq
    block = 0.0
    for pox, poy in opp_pred:
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_ab
        if 0.04 < t < 0.98:
            eff_r = corridor_r + t * 20.5
            dx = pox - (ax + abx * t)
            if dx >= eff_r or dx <= -eff_r:
                continue
            dy = poy - (ay + aby * t)
            if dy >= eff_r or dy <= -eff_r:
                continue
            d2 = dx * dx + dy * dy
            if d2 < eff_r * eff_r:
                block += 1.0 - _sqrt(d2) / eff_r
    return block


def curved_arc_blocked_score(
    ax: float,
    ay: float,
    mx: float,
    my: float,
    bx: float,
    by: float,
    opp_pred: list[tuple[float, float]],
    corridor_r: float = 20.5,
) -> float:
    """2-chord blockage approximation along a Magnus-curved shot arc (start->mid->goal)."""
    b1 = lane_blocked_score(ax, ay, mx, my, opp_pred, corridor_r)
    if b1 > 1.1:
        return b1
    return b1 + lane_blocked_score(mx, my, bx, by, opp_pred, corridor_r)


def pass_bend_curve(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opp_pred: list[tuple[float, float]],
    stam_ratio: float,
    stam_rem: float,
    max_spin: float,
    curve_cost_mult: float,
) -> int:
    """O(5) subtle curve (-52..+52) to bend ground passes around pinching midfield defenders."""
    if stam_ratio < 0.52 or max_spin < 0.48:
        return 0
    if stam_rem < BASE_CURVE_STAM_COST * curve_cost_mult * 0.95:
        return 0
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 9000.0:
        return 0
    inv_ab = 1.0 / ab_len_sq
    ab_len = _sqrt(ab_len_sq)
    closest_d = 48.0
    pinch_side = 0.0
    for pox, poy in opp_pred:
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_ab
        if 0.14 < t < 0.86:
            cross = (abx * (poy - ay) - aby * (pox - ax)) / ab_len
            ac = cross if cross >= 0.0 else -cross
            if ac < closest_d:
                closest_d = ac
                pinch_side = cross
    if closest_d < 46.0 and pinch_side != 0.0:
        return -52 if pinch_side > 0.0 else 52
    return 0


def choose_mistral_shot(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    bomega: float,
    nx: float,
    ny: float,
    m_kick: float,
    fatigue_kick: float,
    pstam: float,
    pratio: float,
    max_spin: float,
    curve_cost_mult: float,
    use_pwr_shot: bool,
    opp_pred: list[tuple[float, float]],
    opp_gk: tuple[float, float, float, float, float, float, float],
    opp_gk_off_line: bool,
    box_poachers: int,
    opp_close: float,
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
    safe_goal_y: float,
    br: float,
) -> tuple[bool, int, int]:
    """
    Evaluate straight, Magnus-curved, and forward-english bank shots on contact (`can_kick == True`).
    Tests POWER (1.30x) and STANDARD (1.00x + full curve fallback) with exact linear-first stamina priority.
    """
    eff_curve_cost = BASE_CURVE_STAM_COST * curve_cost_mult
    inv_curve_cost = 1.0 / eff_curve_cost if eff_curve_cost > 1e-6 else 100.0
    carry_om = bomega * KICK_SPIN_CARRYOVER
    goal_check_x = pitch_hw + 3.0

    tiers = (
        ((MULT_PWR, KICK_PWR, COST_PWR), (MULT_STD, KICK_STD, COST_STD))
        if use_pwr_shot
        else ((MULT_STD, KICK_STD, COST_STD),)
    )

    best_score = -1e9
    best_tier = KICK_STD
    best_curve = 0
    found_valid = False

    gk_y = opp_gk[1]
    gk_vy = opp_gk[3]
    gk_ratio = opp_gk[4]
    gk_cruise_sc = opp_gk[5]
    gk_spr_est = opp_gk[6]
    gk_acc = gk_cruise_sc * (0.65 + 0.35 * gk_ratio) * (1.12 if (gk_ratio > 0.35 and gk_spr_est > 1.42) else 1.04)
    if gk_acc > 1.26:
        gk_acc = 1.26

    for tier_idx, (k_mult, k_tier, k_cost) in enumerate(tiers):
        if tier_idx > 0 and best_score > 20.0:
            break
        s_str = m_kick * k_mult * fatigue_kick
        vx_s = bvx + s_str * nx
        vy_s = bvy + s_str * ny
        if vx_s <= 1.15:
            continue
        v_mag_s = _hypot(vx_s, vy_s)
        rem_stam = pstam - k_cost
        if rem_stam < 0.0:
            rem_stam = 0.0
        max_aff = rem_stam * inv_curve_cost
        if max_aff > 1.0:
            max_aff = 1.0

        y_tan = by + (vy_s / vx_s) * (pitch_hw - bx)
        if max_aff >= 0.18:
            if y_tan > 125.0:
                c_cands = (-60, -100, 100)
            elif y_tan < -125.0:
                c_cands = (60, 100, -100)
            else:
                c_cands = (0, -60, 60, -100, 100)
        else:
            if y_tan > safe_goal_y + 150.0 or y_tan < -safe_goal_y - 150.0:
                continue
            c_cands = (0,)

        for c_idx, c_req in enumerate(c_cands):
            if c_idx >= 3 and best_score > 36.0:
                break
            if c_req != 0:
                req_mag = (c_req if c_req > 0 else -c_req) * 0.01
                actual_mag = req_mag if req_mag <= max_aff else max_aff
                if actual_mag < 0.16:
                    continue
                delta_om = actual_mag * max_spin if c_req > 0 else -actual_mag * max_spin
                om_after = carry_om + delta_om
                if om_after > 1.0:
                    om_after = 1.0
                elif om_after < -1.0:
                    om_after = -1.0
                stam_pen = actual_mag * eff_curve_cost * 9.5
            else:
                om_after = carry_om
                stam_pen = 0.0

            hits_goal, y_goal, t_goal, bounced, mid_x, mid_y = ray_crosses_x_curved(
                bx, by, vx_s, vy_s, om_after, goal_check_x, pitch_hh, br, 70
            )
            if not hits_goal or abs(y_goal) > safe_goal_y:
                continue

            t_gk = t_goal if t_goal < 12 else 12
            pred_gk_y = gk_y + gk_vy * DRIFT_FACTOR[t_gk]
            if pred_gk_y < -safe_goal_y:
                pred_gk_y = -safe_goal_y
            elif pred_gk_y > safe_goal_y:
                pred_gk_y = safe_goal_y

            t_clamp = t_goal if t_goal < MAX_PRED_TICKS else MAX_PRED_TICKS
            gk_reach_t = REACH_RADIUS[t_clamp] * 0.76 * gk_acc + 18.0
            gk_sep = abs(y_goal - pred_gk_y)
            margin = gk_sep - gk_reach_t

            if c_req == 0 and (not bounced) and abs(om_after) < 0.08:
                blk = lane_blocked_score(bx, by, pitch_hw, y_goal, opp_pred, 21.0)
            else:
                blk = curved_arc_blocked_score(bx, by, mid_x, mid_y, pitch_hw, y_goal, opp_pred, 20.0)

            if c_req != 0:
                if (bx < 175.0 and not opp_gk_off_line) or blk > 0.44:
                    continue
            else:
                if (bx < 330.0 and not opp_gk_off_line) and blk > 0.52:
                    continue

            unsaveable = margin > 1.5
            sweeper_exposed = opp_gk_off_line and blk < 0.30
            momentum_rocket = (v_mag_s >= 6.45) and (bx > 315.0) and (gk_sep > 35.0) and (blk < 0.40)
            rebound_gen = (bx > 350.0) and (box_poachers >= 1) and (gk_sep > 25.0) and (blk < 0.44)
            bank_winner = bounced and (bx > 210.0) and (margin > -6.0) and (blk < 0.38)
            gk_chest = (bx < 435.0) and (gk_sep < 40.0) and (opp_close > 65.0)

            if c_req != 0:
                if not (unsaveable or sweeper_exposed or bank_winner or (bx > 295.0 and gk_sep > 34.0)):
                    continue
            else:
                if not (unsaveable or sweeper_exposed or momentum_rocket or rebound_gen or (not gk_chest)):
                    continue

            bend_deception = 0.0
            if c_req != 0:
                tan_sep = abs(y_tan - pred_gk_y)
                bend_shift = abs(y_goal - y_tan)
                if bend_shift > 12.0 and gk_sep > tan_sep:
                    bend_deception = (bend_shift if bend_shift < 90.0 else 90.0) * 0.30
                elif bend_shift > 18.0:
                    bend_deception = (bend_shift if bend_shift < 65.0 else 65.0) * 0.13

            close_std_bonus = 6.0 if (tier_idx == 1 and bx > 540.0 and margin > 18.0 and pratio < 0.50) else 0.0

            sc = (
                margin * 1.15
                + gk_sep * 0.22
                + (18.0 if unsaveable else 0.0)
                + (v_mag_s * 1.75)
                + abs(y_goal) * 0.085
                + bend_deception
                + (4.0 if bank_winner else 0.0)
                + close_std_bonus
                - blk * 34.0
                - stam_pen
                - (tier_idx * 4.2)
            )
            if sc > best_score:
                best_score = sc
                best_tier = k_tier
                best_curve = c_req
                found_valid = True
                if tier_idx == 0 and c_req == 0 and blk < 0.05 and margin > 22.0 and not (bx > 540.0 and pratio < 0.50):
                    return True, best_tier, 0

    if found_valid:
        return True, best_tier, best_curve
    return False, KICK_STD, 0


def velocity_compensated_kick_dir(
    aim_nx: float,
    aim_ny: float,
    bvx: float,
    bvy: float,
    kick_str: float,
) -> tuple[float, float]:
    """Compute unit kick normal u so (bvel + kick_str * u) aligns with (aim_nx, aim_ny)."""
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

    rem = 1.0 - u_perp_mag * u_perp_mag
    u_par = _sqrt(rem if rem > 0.01 else 0.01)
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
    protect_lead: bool = False,
) -> tuple[float, float]:
    """Futsal Portero angle-bisector position with Magnus spin anticipation."""
    d1x = -pitch_hw - bx
    d1y = (-goal_hh + 10.0) - by
    d2x = d1x
    d2y = (goal_hh - 10.0) - by
    l1 = _hypot(d1x, d1y)
    if l1 < 1.0:
        l1 = 1.0
    l2 = _hypot(d2x, d2y)
    if l2 < 1.0:
        l2 = 1.0
    bis_x = d1x / l1 + d2x / l2
    bis_y = d1y / l1 + d2y / l2
    bl = _hypot(bis_x, bis_y)
    if bl < 1e-4:
        bl = 1e-4
    bis_x /= bl
    bis_y /= bl

    ball_dist = _hypot(bx + pitch_hw, by)
    deep_cap = 42.0 if protect_lead else 48.0
    mid_cap = 55.0 if protect_lead else 65.0
    if bx < -260.0:
        depth = clamp(20.0 + (ball_dist - 110.0) * 0.072, 17.0, deep_cap)
    else:
        depth = clamp(28.0 + (ball_dist - 240.0) * 0.052, 23.0, mid_cap)

    if bvx < -2.6:
        depth = depth - 12.0 if depth > 29.0 else 17.0
    elif bvx < -1.7:
        depth = depth - 9.0 if depth > 26.0 else 17.0

    target_x = -pitch_hw + depth
    if bis_x < -1e-3 and bx > target_x:
        target_y = by + bis_y * ((target_x - bx) / bis_x)
    else:
        target_y = by * (depth / (ball_dist if ball_dist > 40.0 else 40.0))

    magnus_y_lead = (bomega * bvx * 6.5) if (bvx < -0.5 and bomega != 0.0) else 0.0
    target_y = clamp(target_y + bvy * 4.8 + magnus_y_lead, -goal_hh + 15.0, goal_hh - 15.0)
    return target_x, target_y


def select_shot_approach(
    ix: float,
    iy: float,
    ivx: float,
    max_kick: float,
    shooter_ratio: float,
    shooter_stam: float,
    shooter_spin: float,
    opp_pred: list[tuple[float, float]],
    opp_gk: tuple[float, float, float, float, float, float, float],
    pitch_hw: float,
    pitch_hh: float,
    safe_goal_y: float,
    br: float,
    rebound_bias: bool = False,
) -> tuple[float, float, float, float, bool]:
    """
    Post-Safe Shot Approach Planner:
    1) Scans 5 direct goalmouth pockets (-c_far, -c_mid, 0, c_mid, c_far).
    2) Checks post-safe Out-Swinger / Around-Blocker inside tangents (`aim_in_y` inside `[-c_far, +c_far]`),
       so even if curve is skipped, the straight shot is ALWAYS on frame (zero end-wall counter rebounds!).
    3) Checks forward-english sideline bank-shots ONLY when all direct pockets are blocked (`best_blk > 0.52`).
    """
    c_far = safe_goal_y - 5.2
    c_mid = safe_goal_y * 0.56
    cands = (-c_far, -c_mid, 0.0, c_mid, c_far)

    gk_y = opp_gk[1]
    gk_vy = opp_gk[3]
    gk_ratio = opp_gk[4]
    gk_cruise_sc = opp_gk[5]
    gk_spr_est = opp_gk[6]
    dist_to_goal = pitch_hw - ix
    if dist_to_goal < 35.0:
        dist_to_goal = 35.0

    pwr_str = max_kick * (MULT_PWR if shooter_stam >= 0.24 else MULT_STD) * (0.70 + 0.30 * shooter_ratio)
    est_speed = clamp(pwr_str + (ivx * 0.85 if ivx > 0.0 else 0.0), 4.8, 12.5)
    t_flight = int(clamp(dist_to_goal / est_speed, 2.0, 56.0))

    pred_gk_y = clamp(gk_y + gk_vy * DRIFT_FACTOR[t_flight if t_flight < 14 else 14], -safe_goal_y, safe_goal_y)
    gk_acc = clamp(
        gk_cruise_sc * (0.65 + 0.35 * gk_ratio) * (1.12 if (gk_ratio > 0.40 and gk_spr_est > 1.42) else 1.04),
        0.85,
        1.26,
    )
    gk_reach = REACH_RADIUS[t_flight] * 0.76 * gk_acc + 18.5

    best_aim_x = pitch_hw
    best_aim_y = 0.0
    best_cost = 1e9
    best_blk = 1e9
    best_margin = -999.0
    inv_sgy = 0.15 / (safe_goal_y if safe_goal_y > 1.0 else 1.0)

    for cy in cands:
        blk = lane_blocked_score(ix, iy, pitch_hw, cy, opp_pred, 22.0)
        gk_dist = abs(cy - pred_gk_y)
        margin = gk_dist - gk_reach
        against_grain = -0.16 if (gk_vy * (cy - gk_y) < -15.0) else 0.0
        gk_pen = ((74.0 - gk_dist) * (1.05 / 74.0)) if gk_dist < 74.0 else 0.0
        unsaveable_bonus = -0.65 if margin > 4.5 else 0.0
        corner_bonus = -abs(cy) * inv_sgy
        far_reb = -0.16 if (rebound_bias and iy * cy < 0.0 and abs(cy) > 25.0) else 0.0
        cost = blk + gk_pen + corner_bonus + against_grain + unsaveable_bonus + far_reb
        if cost < best_cost:
            best_cost = cost
            best_aim_y = cy
            best_blk = blk
            best_margin = margin

    # Post-Safe Out-Swinger Disguise (aim inside [-c_far, +c_far] so straight is ON FRAME and curve bends into corner!)
    if shooter_spin >= 0.50 and shooter_stam >= 0.34 and 200.0 < ix < 580.0:
        bend = clamp(dist_to_goal * 0.095 * shooter_spin, 16.0, 42.0)
        for corner_sign in (-1.0, 1.0):
            target_y = corner_sign * c_far
            if (target_y - pred_gk_y) * corner_sign > 28.0:
                aim_in_y = target_y - corner_sign * (0.60 * bend)
                blk_in = lane_blocked_score(ix, iy, pitch_hw, aim_in_y, opp_pred, 20.0)
                if blk_in + 0.12 < best_blk and blk_in < 0.28:
                    gk_dist = abs(target_y - pred_gk_y) + 16.0 * shooter_spin
                    margin = gk_dist - gk_reach
                    gk_pen = ((74.0 - gk_dist) * (1.05 / 74.0)) if gk_dist < 74.0 else 0.0
                    cost_out = blk_in + gk_pen + (-0.65 if margin > 4.5 else 0.0) - 0.18
                    if cost_out + 0.06 < best_cost:
                        best_cost = cost_out
                        best_aim_y = aim_in_y
                        best_blk = blk_in
                        best_margin = margin

    # Forward-english sideline bank-shot approach if all direct pockets are blocked (`best_blk > 0.52`)
    if best_blk > 0.52 and 285.0 < ix < pitch_hw - 75.0 and abs(iy) > 92.0 and shooter_stam >= 0.28:
        max_y = pitch_hh - br
        wall_y = max_y if iy > 0.0 else -max_y
        d_in = abs(wall_y - iy)
        if 24.0 < d_in < 215.0:
            out_ratio = 2.20 if shooter_spin >= 0.50 else 2.0
            for ty_g in (-c_far + 8.0, c_far - 8.0):
                if abs(ty_g - pred_gk_y) < 42.0:
                    continue
                d_out = abs(wall_y - ty_g)
                wx = ix + (pitch_hw - ix) * (d_in / (d_in + out_ratio * d_out))
                if ix + 35.0 < wx < pitch_hw - 22.0:
                    b1 = lane_blocked_score(ix, iy, wx, wall_y, opp_pred, 19.5)
                    if b1 < 0.28:
                        b2 = lane_blocked_score(wx, wall_y, pitch_hw, ty_g, opp_pred, 20.0)
                        if b1 + b2 < 0.36:
                            return wx, wall_y, b1 + b2, 6.0, True

    return best_aim_x, best_aim_y, best_blk, best_margin, False


def find_bank_pass_point(
    bx: float,
    by: float,
    tx: float,
    ty: float,
    opp_pred: list[tuple[float, float]],
    pitch_hh: float,
    br: float,
    max_blk: float = 0.46,
) -> tuple[float, float, float, float] | None:
    """1-bounce indoor wall bank pass off top/bottom wall accounting for e=0.5."""
    max_y = pitch_hh - br
    best = None
    best_blk = max_blk

    for wall_y in (-max_y, max_y):
        d1 = abs(wall_y - by)
        d2 = abs(wall_y - ty)
        if d1 < 22.0 or d2 < 22.0 or (d1 + d2) > 455.0:
            continue
        frac = d1 / (d1 + 2.0 * d2)
        wx = bx + (tx - bx) * frac
        blk1 = lane_blocked_score(bx, by, wx, wall_y, opp_pred, 21.0)
        if blk1 >= best_blk:
            continue
        blk2 = lane_blocked_score(wx, wall_y, tx, ty, opp_pred, 21.0)
        tot = blk1 + blk2
        if tot < best_blk:
            best_blk = tot
            best = (wx, wall_y, tot, wall_y)
    return best


class MatchMemory:
    __slots__ = (
        "primary_slot",
        "fixo_slot",
        "last_tick",
        "last_phase",
        "kickoff_count",
        "kickoff_side",
        "kickoff_routine",
        "post_kickoff_ticks",
        "rebound_until_tick",
        "transition_until_tick",
        "prev_ctrl",
        "prev_bvx",
        "prev_bvy",
        "opp_prev_vx",
        "opp_prev_vy",
        "opp_prev_stam",
        "opp_prev_kcd",
        "opp_max_stam",
        "opp_est_cruise",
        "opp_est_sprint",
        "opp_est_kick",
    )

    def __init__(self, team_size: int = 5) -> None:
        self.primary_slot: int = 3 if team_size >= 4 else 1
        self.fixo_slot: int = 1 if team_size >= 2 else 0
        self.last_tick: int = -1
        self.last_phase: int = -1
        self.kickoff_count: int = 0
        self.kickoff_side: float = -1.0
        self.kickoff_routine: int = 0
        self.post_kickoff_ticks: int = 0
        self.rebound_until_tick: int = -1
        self.transition_until_tick: int = -1
        self.prev_ctrl: bool = False
        self.prev_bvx: float = 0.0
        self.prev_bvy: float = 0.0
        self.opp_prev_vx: list[float] = [0.0] * team_size
        self.opp_prev_vy: list[float] = [0.0] * team_size
        self.opp_prev_stam: list[float] = [1.0] * team_size
        self.opp_prev_kcd: list[int] = [0] * team_size
        self.opp_max_stam: list[float] = [1.0] * team_size
        self.opp_est_cruise: list[float] = [0.105] * team_size
        self.opp_est_sprint: list[float] = [1.35] * team_size
        self.opp_est_kick: list[float] = [5.5] * team_size


class SportingMistralBot:
    def __init__(self) -> None:
        self.team: int = 0
        self.team_size: int = 5
        self.pitch_hw: float = 750.0
        self.pitch_hh: float = 320.0
        self.goal_hh: float = 105.0
        self.kick_margin: float = 4.0
        self.curve_enabled: bool = True
        self.memories: dict[int, MatchMemory] = {}
        self.own_attrs: list[tuple[float, float, float, float, float, float, float, float]] | None = None
        self._traj_x: list[float] = [0.0] * (TRAJ_TICKS + 1)
        self._traj_y: list[float] = [0.0] * (TRAJ_TICKS + 1)
        self._traj_vx: list[float] = [0.0] * (TRAJ_TICKS + 1)
        self._traj_vy: list[float] = [0.0] * (TRAJ_TICKS + 1)

    def on_init(self, msg: dict) -> dict:
        self.team = int(msg["team"])
        self.team_size = int(msg["teamSize"])
        self.pitch_hw = float(msg["pitchHalfWidth"])
        self.pitch_hh = float(msg.get("pitchHalfHeight", 320.0))
        self.goal_hh = float(msg["goalHalfHeight"])
        self.kick_margin = float(msg["kickMargin"])
        self.curve_enabled = bool(msg.get("curveShotsEnabled", True))
        self.memories.clear()
        self.own_attrs = None
        roster = ROSTER_WEIGHTS[: self.team_size]
        while len(roster) < self.team_size:
            roster.append({"cruise": 0.0, "sprint": 0.0, "kick": 0.0, "stamina": 0.0, "regen": 0.0, "finesse": 0.0})
        return {
            "type": "ready",
            "teamName": TEAM_NAME,
            "roster": roster,
        }

    def on_reset_matches(self, msg: dict) -> None:
        for mid in msg.get("matchIds", []):
            self.memories.pop(int(mid), None)

    def _get_mem(self, match_id: int, tick: int) -> tuple[MatchMemory, bool]:
        mem = self.memories.get(match_id)
        if mem is None or tick < mem.last_tick:
            mem = MatchMemory(self.team_size)
            mem.kickoff_side = -1.0 if (match_id % 2 == 0) else 1.0
            self.memories[match_id] = mem
            consecutive = False
        else:
            consecutive = (tick == mem.last_tick + 1)
        mem.last_tick = tick
        return mem, consecutive

    def act_for_match(self, state: dict) -> tuple[list[int], list[int] | None]:
        team = self.team
        team_size = self.team_size
        pitch_hw = self.pitch_hw
        pitch_hh = self.pitch_hh
        goal_hh = self.goal_hh
        kick_margin = self.kick_margin
        attack_dir = 1.0 if team == 0 else -1.0

        match_id = state["matchId"]
        tick = state["tick"]
        phase = state.get("phase", 2)
        mem, consecutive_tick = self._get_mem(match_id, tick)

        scores = state["scores"]
        own_s = scores[0] if team == 0 else scores[1]
        opp_s = scores[1] if team == 0 else scores[0]
        score_diff = own_s - opp_s
        total_goals = own_s + opp_s

        late_game = tick >= 6600
        lockdown_late = (score_diff >= 1) and (tick >= 8400)
        protect_lead = (score_diff >= 1)
        lockdown_mode = (score_diff >= 2) or (score_diff >= 1 and late_game)
        chase_mode = (score_diff <= -1) and (tick >= 6600)

        ball = state["ball"]
        bx = ball[0] * attack_dir
        by = ball[1]
        bvx = ball[2] * attack_dir
        bvy = ball[3]
        br = ball[4]
        bspeed = _hypot(bvx, bvy)
        raw_omega = state.get("ballOmega", 0.0)
        bomega = (float(raw_omega) * attack_dir) if raw_omega else 0.0

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.5
        aim_corner_y = safe_goal_y - 4.0

        players = state["players"]
        own_base = 0 if team == 0 else team_size
        opp_base = team_size if team == 0 else 0

        own_attrs = self.own_attrs
        if own_attrs is None:
            own_attrs = []
            for i in range(team_size):
                p = players[own_base + i]
                ms = float(p.get("maxStamina", 1.0))
                attrs = p.get("attributes")
                if attrs is not None:
                    own_attrs.append((
                        ms,
                        1.0 / ms if ms > 0.01 else 1.0,
                        float(attrs["cruiseAccel"]),
                        float(attrs["sprintMult"]),
                        float(attrs["maxKickStrength"]),
                        float(attrs["staminaRegenMax"]),
                        float(attrs.get("maxSpinImpulse", BASE_MAX_SPIN)),
                        float(attrs.get("curveStaminaCostMult", 1.0)),
                    ))
                else:
                    own_attrs.append((1.0, 1.0, BASE_PLAYER_ACCEL, 1.35, 5.0, 0.0055, BASE_MAX_SPIN, 1.0))
            self.own_attrs = own_attrs

        mates = []
        for i in range(team_size):
            p = players[own_base + i]
            stam = p["stamina"]
            _, inv_ms, c_acc, s_mult, m_kick, _, m_spin, c_cost = own_attrs[i]
            sr = stam * inv_ms
            if sr > 1.0:
                sr = 1.0
            elif sr < 0.0:
                sr = 0.0
            mates.append((
                p["x"] * attack_dir,
                p["y"],
                p["vx"] * attack_dir,
                p["vy"],
                p["radius"],
                p["kickCooldown"],
                stam,
                sr,
                c_acc,
                s_mult,
                m_kick,
                m_spin,
                c_cost,
            ))

        # O(5)/tick Kinematic Opponent Blind Scouting (`fogOfStats = true`)
        opps = []
        opp_pred = []
        opps_in_def_third = 0
        opp_max_stam = mem.opp_max_stam
        opp_est_cruise = mem.opp_est_cruise
        opp_est_sprint = mem.opp_est_sprint
        opp_est_kick = mem.opp_est_kick
        opp_prev_vx = mem.opp_prev_vx
        opp_prev_vy = mem.opp_prev_vy
        opp_prev_stam = mem.opp_prev_stam
        opp_prev_kcd = mem.opp_prev_kcd

        ball_kicked_tick = False
        ball_dv = 0.0
        if consecutive_tick and tick > 1:
            dbvx = bvx * INV_BALL_DAMPING - mem.prev_bvx
            dbvy = bvy * INV_BALL_DAMPING - mem.prev_bvy
            d2_bv = dbvx * dbvx + dbvy * dbvy
            if d2_bv > 1.6:
                ball_kicked_tick = True
                ball_dv = _sqrt(d2_bv)

        opp_ball_d2 = 999999.0
        opp_gk = None
        opp_gk_d2 = 1e18
        danger_opp = None
        danger_sc = 1e18

        for i in range(team_size):
            p = players[opp_base + i]
            ox = p["x"] * attack_dir
            oy = p["y"]
            ovx = p["vx"] * attack_dir
            ovy = p["vy"]
            ostam = p["stamina"]
            okcd = p["kickCooldown"]

            if tick == 0:
                opp_max_stam[i] = clamp(ostam, 0.78, 1.27)
            elif ostam > opp_max_stam[i]:
                opp_max_stam[i] = clamp(ostam, 0.78, 1.27)

            est_ms = opp_max_stam[i]
            prev_st = opp_prev_stam[i]
            prev_r = clamp(prev_st / est_ms, 0.0, 1.0)

            if consecutive_tick and phase == 2:
                dstam = ostam - prev_st
                if okcd > 0 and opp_prev_kcd[i] == 0 and ball_kicked_tick:
                    if ball_dv > opp_est_kick[i] * 0.9:
                        opp_est_kick[i] = clamp(ball_dv / (0.70 + 0.30 * prev_r), 4.0, 7.2)
                elif okcd == 0:
                    ax = ovx * INV_PLAYER_DAMPING - opp_prev_vx[i]
                    ay = ovy * INV_PLAYER_DAMPING - opp_prev_vy[i]
                    amag = _hypot(ax, ay)
                    fat_f = 0.65 + 0.35 * prev_r
                    if -0.0052 < dstam < -0.0038 and 0.07 <= amag <= 0.205:
                        obs_sm = (amag / fat_f) / max(0.080, opp_est_cruise[i])
                        if 1.18 <= obs_sm <= 1.62:
                            opp_est_sprint[i] = opp_est_sprint[i] * 0.76 + obs_sm * 0.24
                    elif 0.055 < amag < 0.134 and dstam > -0.0005:
                        obs_c = amag / fat_f
                        if 0.078 <= obs_c <= 0.128:
                            opp_est_cruise[i] = opp_est_cruise[i] * 0.78 + obs_c * 0.22

            opp_prev_vx[i] = ovx
            opp_prev_vy[i] = ovy
            opp_prev_stam[i] = ostam
            opp_prev_kcd[i] = okcd

            oratio = clamp(ostam / est_ms, 0.0, 1.0)
            cruise_sc = opp_est_cruise[i] * 10.0

            if ox < -180.0:
                opps_in_def_third += 1
            obdx = ox - bx
            obdy = oy - by
            obd2 = obdx * obdx + obdy * obdy
            if obd2 < opp_ball_d2:
                opp_ball_d2 = obd2

            otup = (ox, oy, ovx, ovy, oratio, cruise_sc, opp_est_sprint[i])
            opps.append(otup)
            opp_pred.append((ox + ovx * 4.5, oy + ovy * 4.5))

            gd2 = (ox - pitch_hw) * (ox - pitch_hw) + oy * oy
            if gd2 < opp_gk_d2:
                opp_gk_d2 = gd2
                opp_gk = otup
            dsc = ox + abs(oy) * 0.25
            if dsc < danger_sc:
                danger_sc = dsc
                danger_opp = otup

        mem.prev_bvx = bvx
        mem.prev_bvy = bvy
        opp_ball_dist = _sqrt(opp_ball_d2)

        # Phase-exact Kickoff Tracking
        our_kickoff = (phase == 0 and team == 0) or (phase == 1 and team == 1)
        opp_kickoff = (phase == 1 and team == 0) or (phase == 0 and team == 1)
        if our_kickoff:
            if mem.last_phase != phase:
                mem.kickoff_count += 1
                top_def = 0.0
                bot_def = 0.0
                for ox, oy, _, _, oratio, _, _ in opps:
                    if ox < pitch_hw - 190.0:
                        if oy < -15.0:
                            top_def += 0.6 + 0.4 * oratio
                        elif oy > 15.0:
                            bot_def += 0.6 + 0.4 * oratio
                if top_def + 0.15 < bot_def:
                    mem.kickoff_side = -1.0
                elif bot_def + 0.15 < top_def:
                    mem.kickoff_side = 1.0
                else:
                    mem.kickoff_side = -1.0 if ((match_id + total_goals) % 2 == 0) else 1.0
                mem.kickoff_routine = (mem.kickoff_count + match_id) % 4
            mem.post_kickoff_ticks = 0
        else:
            if mem.last_phase == (0 if team == 0 else 1) and phase == 2:
                mem.post_kickoff_ticks = 22
            elif mem.post_kickoff_ticks > 0:
                mem.post_kickoff_ticks -= 1
        mem.last_phase = phase

        # Predict 2D Magnus + Wall-English ball trajectory in-place + exact GK contact-plane threat!
        traj_x = self._traj_x
        traj_y = self._traj_y
        traj_vx = self._traj_vx
        traj_vy = self._traj_vy
        traj_x[0] = bx
        traj_y[0] = by
        traj_vx[0] = bvx
        traj_vy[0] = bvy
        tx_c, ty_c, vx_c, vy_c, om_c = bx, by, bvx, bvy, bomega
        max_x = pitch_hw - br
        max_y = pitch_hh - br
        neg_max_x = -max_x
        neg_max_y = -max_y
        goal_open_y = goal_hh - br * 0.5
        shot_x_lim = -pitch_hw + 40.0
        shot_y_lim = goal_hh + 34.0
        shot_threat = False
        shot_t = 99

        if -1e-5 < om_c < 1e-5:
            if -0.02 < vx_c < 0.02 and -0.02 < vy_c < 0.02:
                for t in range(1, TRAJ_TICKS + 1):
                    traj_x[t] = tx_c
                    traj_y[t] = ty_c
                    traj_vx[t] = 0.0
                    traj_vy[t] = 0.0
            elif (
                shot_x_lim < tx_c + vx_c * 47.6 < max_x
                and shot_x_lim < tx_c < max_x
                and neg_max_y < ty_c + vy_c * 47.6 < max_y
                and neg_max_y < ty_c < max_y
            ):
                for t in range(1, TRAJ_TICKS + 1):
                    tx_c += vx_c
                    ty_c += vy_c
                    vx_c *= 0.99
                    vy_c *= 0.99
                    traj_x[t] = tx_c
                    traj_y[t] = ty_c
                    traj_vx[t] = vx_c
                    traj_vy[t] = vy_c
            else:
                for t in range(1, TRAJ_TICKS + 1):
                    tx_c += vx_c
                    ty_c += vy_c
                    if ty_c > max_y:
                        ty_c = max_y - (ty_c - max_y) * 0.5
                        if vy_c > 0.0:
                            vy_c = -vy_c * 0.5
                    elif ty_c < neg_max_y:
                        ty_c = neg_max_y + (neg_max_y - ty_c) * 0.5
                        if vy_c < 0.0:
                            vy_c = -vy_c * 0.5
                    if ty_c > goal_open_y or ty_c < -goal_open_y:
                        if tx_c > max_x:
                            tx_c = max_x - (tx_c - max_x) * 0.5
                            if vx_c > 0.0:
                                vx_c = -vx_c * 0.5
                        elif tx_c < neg_max_x:
                            tx_c = neg_max_x + (neg_max_x - tx_c) * 0.5
                            if vx_c < 0.0:
                                vx_c = -vx_c * 0.5
                    vx_c *= 0.99
                    vy_c *= 0.99
                    traj_x[t] = tx_c
                    traj_y[t] = ty_c
                    traj_vx[t] = vx_c
                    traj_vy[t] = vy_c
                    if (not shot_threat) and tx_c <= shot_x_lim and vx_c < -0.15 and abs(ty_c) <= shot_y_lim:
                        shot_threat = True
                        shot_t = t
        else:
            for t in range(1, TRAJ_TICKS + 1):
                m_om = MAGNUS_COEF * om_c
                nvx = vx_c - m_om * vy_c
                nvy = vy_c + m_om * vx_c
                vx_c, vy_c = nvx, nvy
                tx_c += vx_c
                ty_c += vy_c
                if ty_c > max_y:
                    ty_c = max_y - (ty_c - max_y) * 0.5
                    if vy_c > 0.0:
                        ps = _hypot(vx_c, vy_c)
                        vy_c = -vy_c * 0.5
                        vx_c += WALL_ENGLISH_COEF * om_c * ps
                        om_c *= WALL_SPIN_RETENTION
                elif ty_c < neg_max_y:
                    ty_c = neg_max_y + (neg_max_y - ty_c) * 0.5
                    if vy_c < 0.0:
                        ps = _hypot(vx_c, vy_c)
                        vy_c = -vy_c * 0.5
                        vx_c -= WALL_ENGLISH_COEF * om_c * ps
                        om_c *= WALL_SPIN_RETENTION
                if ty_c > goal_open_y or ty_c < -goal_open_y:
                    if tx_c > max_x:
                        tx_c = max_x - (tx_c - max_x) * 0.5
                        if vx_c > 0.0:
                            ps = _hypot(vx_c, vy_c)
                            vx_c = -vx_c * 0.5
                            vy_c -= WALL_ENGLISH_COEF * om_c * ps
                            om_c *= WALL_SPIN_RETENTION
                    elif tx_c < neg_max_x:
                        tx_c = neg_max_x + (neg_max_x - tx_c) * 0.5
                        if vx_c < 0.0:
                            ps = _hypot(vx_c, vy_c)
                            vx_c = -vx_c * 0.5
                            vy_c += WALL_ENGLISH_COEF * om_c * ps
                            om_c *= WALL_SPIN_RETENTION
                vx_c *= 0.99
                vy_c *= 0.99
                om_c *= SPIN_DAMPING
                traj_x[t] = tx_c
                traj_y[t] = ty_c
                traj_vx[t] = vx_c
                traj_vy[t] = vy_c
                if (not shot_threat) and tx_c <= shot_x_lim and vx_c < -0.15 and abs(ty_c) <= shot_y_lim:
                    shot_threat = True
                    shot_t = t

        mate_tti = [
            compute_mate_tti(m[0], m[1], m[2], m[3], m[8], m[9], m[7], traj_x, traj_y, traj_vx, traj_vy, m[4] + br + 2.0)
            for m in mates
        ]
        best_mate_tti = 99
        for mt in mate_tti:
            if mt[0] < best_mate_tti:
                best_mate_tti = mt[0]
        best_opp_tti = compute_opp_min_tti(opps, traj_x, traj_y, 15.0 + br + 2.0)
        we_have_control = best_mate_tti <= best_opp_tti + 2

        live_vx_thresh = 1.48 if chase_mode else 1.62
        attack_shot_live = (bvx > live_vx_thresh) and (bx > 150.0) and (abs(by) < goal_hh + 140.0)
        if attack_shot_live and bx > 330.0:
            mem.rebound_until_tick = tick + 36
        rebound_hunt = (tick <= mem.rebound_until_tick) and (bx > 410.0) and (abs(by) < goal_hh + 135.0)

        if we_have_control and (not mem.prev_ctrl) and bx < 180.0:
            mem.transition_until_tick = tick + 48
        in_transition = we_have_control and (tick <= mem.transition_until_tick) and (not lockdown_mode)
        mem.prev_ctrl = we_have_control

        # =========================================================
        # STAT-ALIGNED 1-2-1 DIAMOND ROLE ASSIGNMENT
        # =========================================================
        best_gk = 0
        outfield = (1, 2, 3, 4) if team_size == 5 else tuple(range(1, team_size))
        is_kickoff = our_kickoff or opp_kickoff

        best_prim = outfield[0] if outfield else 0
        best_prim_score = 1e18
        attacking_pass_flight = we_have_control and (bvx > 1.35) and (bx > 120.0)
        for i in outfield:
            tti = mate_tti[i][0]
            m = mates[i]
            wrong_side_pen = 0.0 if attacking_pass_flight else (3.6 if m[0] > bx + 20.0 else 0.0)
            stam_pen = (1.0 - m[7]) * 2.6
            role_bias = -2.1 if (m[9] >= 1.48 and m[7] >= 0.52 and (in_transition or not we_have_control or bx > 80.0)) else (-1.6 if (bx > 110.0 and m[11] >= 0.48) else 0.0)
            sc = float(tti) + wrong_side_pen + stam_pen + role_bias
            if i == mem.primary_slot:
                sc -= 1.8 if attacking_pass_flight else 2.5
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        fixo_anchor_x = clamp(bx - 215.0, -pitch_hw + 145.0, 110.0)
        fixo_anchor_y = clamp(by * 0.42, -120.0, 120.0)
        fixo_slot = -1
        best_f_sc = 1e18
        for i in outfield:
            if i == best_prim:
                continue
            fsc = _hypot(mates[i][0] - fixo_anchor_x, mates[i][1] - fixo_anchor_y)
            if i == 1:
                fsc -= 135.0
            elif i == 2:
                fsc -= 25.0
            elif mates[i][11] >= 0.60:
                fsc += 45.0
            if i == mem.fixo_slot:
                fsc -= 42.0
            if fsc < best_f_sc:
                best_f_sc = fsc
                fixo_slot = i
        mem.fixo_slot = fixo_slot

        ala_top = -1
        ala_bot = -1
        for i in outfield:
            if i == best_prim or i == fixo_slot:
                continue
            if ala_top == -1:
                ala_top = i
            else:
                if mates[i][1] < mates[ala_top][1]:
                    ala_bot = ala_top
                    ala_top = i
                else:
                    ala_bot = i

        in_attack_corner = (bx > pitch_hw - 180.0) and (abs(by) > goal_hh + 8.0)

        box_poachers = 0
        for i in outfield:
            if i != best_prim and mates[i][0] > 460.0 and abs(mates[i][1]) < 155.0:
                box_poachers += 1

        trap_max_x = 60.0 if lockdown_mode else 120.0
        trap_active = (
            (not we_have_control)
            and (bx < trap_max_x)
            and (bx > -pitch_hw + 155.0)
            and (abs(by) > 155.0)
            and (opp_ball_dist < 55.0)
        )

        # =========================================================
        # PASS, CUTBACK, SWITCH & FORWARD-ENGLISH BANK-PASS FINDER
        # =========================================================
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        pass_target_dist = 200.0
        pass_target_blk = 1.0
        pass_bank_wall_y = 0.0
        best_pass_val = 0.0
        cross_box_tapin = False
        is_bank_pass = False

        if bx > -pitch_hw * 0.90 and not opp_kickoff:
            min_dx = -180.0 if in_attack_corner else (-35.0 if bx > 330.0 else 42.0)
            lx_min = -pitch_hw + 45.0
            lx_max = pitch_hw - 32.0
            ly_max = pitch_hh - 32.0
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _, _, m_ratio, _, _, m_kick, m_spin, _ = mates[i]
                if mx < bx + min_dx:
                    continue
                raw_dist = _hypot(mx - bx, my - by)
                if raw_dist < 76.0 or raw_dist > 680.0:
                    continue

                t_lead = clamp(raw_dist / 4.9, 3.4, 15.8)
                lead_x = clamp(mx + mvx * t_lead, lx_min, lx_max)
                lead_y = clamp(my + mvy * t_lead, -ly_max, ly_max)

                # Never pass across our own penalty spot!
                if bx < -380.0 and (by * lead_y < 0.0) and lead_x < -280.0:
                    continue

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opp_pred, 23.0)
                used_bank = False
                b_wall_y = 0.0
                aim_pt = (lead_x, lead_y)

                if blk >= 0.52:
                    bank = find_bank_pass_point(bx, by, lead_x, lead_y, opp_pred, pitch_hh, br)
                    if bank is not None and raw_dist < 500.0 and lead_x > bx + 60.0:
                        aim_pt = (bank[0], bank[1])
                        blk = bank[2] + 0.13
                        b_wall_y = bank[3]
                        used_bank = True
                    else:
                        continue

                gb1 = lane_blocked_score(lead_x, lead_y, pitch_hw, -aim_corner_y, opp_pred, 23.0)
                gb2 = lane_blocked_score(lead_x, lead_y, pitch_hw, aim_corner_y, opp_pred, 23.0)
                min_gblk = gb1 if gb1 < gb2 else gb2

                recv_space_d2 = 90000.0
                nearest_opp_ratio = 1.0
                for ox, oy, _, _, oratio, _, _ in opps:
                    odx = ox - lead_x
                    ody = oy - lead_y
                    d2_o = odx * odx + ody * ody
                    if d2_o < recv_space_d2:
                        recv_space_d2 = d2_o
                        nearest_opp_ratio = oratio
                recv_space = _sqrt(recv_space_d2)

                space_bonus = (recv_space if recv_space < 148.0 else 148.0) * 0.0092
                stam_mismatch = clamp((m_ratio - nearest_opp_ratio) * 0.72, -0.25, 0.60)
                finisher_bonus = (0.50 if (lead_x > 220.0 and m_kick > 6.5) else 0.0) + (
                    0.30 if (lead_x > 250.0 and m_spin >= 0.60) else (0.18 if (lead_x > 260.0 and m_spin >= 0.48) else 0.0)
                )

                val = (
                    (lead_x - bx) * 0.012
                    - blk * 2.35
                    - min_gblk * 0.95
                    + space_bonus
                    + stam_mismatch
                    + finisher_bonus
                )
                is_tapin = False
                if in_attack_corner and lead_x > pitch_hw - 285.0 and abs(lead_y) < goal_hh + 38.0:
                    val += 4.5
                    is_tapin = True
                elif (
                    lead_x > 330.0
                    and abs(lead_y) < goal_hh + 42.0
                    and abs(lead_y - opp_gk[1]) > 50.0
                ):
                    gk_disp_bonus = 1.75 if opp_gk[0] < pitch_hw - 92.0 else 0.0
                    if abs(by - lead_y) > 90.0 and (by * lead_y <= 0.0):
                        gk_disp_bonus += 0.95
                    val += 3.85 + gk_disp_bonus
                    is_tapin = True
                elif (
                    bx > 445.0
                    and abs(by) > 92.0
                    and lead_x > 360.0
                    and abs(lead_y) < 82.0
                    and min_gblk < 0.45
                ):
                    val += 3.45
                    is_tapin = True
                elif lead_x > 300.0 and abs(lead_y) < goal_hh + 55.0:
                    val += 1.65

                if bx < 140.0 and lead_x > bx + 145.0 and recv_space > 75.0:
                    val += 2.35 if in_transition else 1.35
                if bx < 240.0 and (lead_y * by < -1800.0) and recv_space > 85.0 and lead_x > bx + 55.0:
                    val += 1.20
                if bx < -300.0 and lead_x > bx + 110.0 and abs(lead_y) > 120.0 and recv_space > 75.0:
                    val += 1.45

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = aim_pt
                    pass_target_dist = raw_dist
                    pass_target_blk = blk
                    pass_bank_wall_y = b_wall_y
                    cross_box_tapin = is_tapin
                    is_bank_pass = used_bank

        # =========================================================
        # COMPUTE ACTIONS & CURVES PER PLAYER
        # =========================================================
        out = [NONE] * team_size
        curves = [0] * team_size
        has_curve = False
        mirror_lut = MIRROR_LUT
        opp_gk_off_line = (opp_gk[0] < pitch_hw - 92.0)

        for slot in range(team_size):
            px, py, pvx, pvy, pr, kick_cd, pstam, pratio, c_acc, s_mult, m_kick, m_spin, c_cost = mates[slot]
            kick_range = pr + br + kick_margin - 0.02
            dx_ball = bx - px
            dy_ball = by - py
            dist_ball = _hypot(dx_ball, dy_ball)
            can_kick = (dist_ball <= kick_range) and (kick_cd == 0)

            tx, ty = px, py
            arrive_tau = 8.0
            use_sprint = False
            idle_deadband = 2.0
            want_kick = False
            kick_tier = KICK_STD
            kick_curve = 0
            fatigue_kick = 0.70 + 0.30 * pratio

            # =====================================================
            # ROLE 1: ANCHORED PORTERO (EXACT CONTACT-PLANE + STAMINA DISCIPLINE)
            # =====================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                # Tight goal-mouth box only (never abandon goal for wide corner balls at |y|>132!)
                in_box = (bx < -pitch_hw + 160.0) and (abs(by) < goal_hh + 27.0)
                gk_is_fastest = gk_tti <= best_mate_tti + 1 and gk_tti <= best_opp_tti + 2

                if shot_threat:
                    # Exact Curved Save Plane (`shot_t` is where ball reaches `-pitch_hw + 40 = -710`):
                    # Only step forward inside `-685` if `gk_tti < shot_t`; otherwise dive on `-726` to exact `traj_y[shot_t]`!
                    if gk_tti < shot_t and gk_tti >= 1 and traj_x[gk_tti] <= -pitch_hw + 68.0:
                        tx = clamp(traj_x[gk_tti] - 6.0, -pitch_hw + 18.0, -pitch_hw + 62.0)
                        ty = clamp(traj_y[gk_tti], -goal_hh + 13.5, goal_hh - 13.5)
                    else:
                        st_idx = shot_t if shot_t <= TRAJ_TICKS else TRAJ_TICKS
                        tx = -pitch_hw + 22.0
                        ty = clamp(traj_y[st_idx], -goal_hh + 13.5, goal_hh - 13.5)
                    arrive_tau = 1.55
                    use_sprint = (pratio > 0.12) and (shot_t <= 52 or abs(ty - py) > 28.0)
                    idle_deadband = 1.1
                elif in_box and gk_is_fastest and not is_kickoff:
                    flank_off = 0.0
                    if opp_ball_dist > 55.0:
                        flank_off = -7.0 if gk_iy >= 0.0 else 7.0
                    tx = gk_ix - 12.0
                    ty = gk_iy + flank_off
                    arrive_tau = 2.5
                    use_sprint = (pratio > 0.65) and (best_opp_tti <= gk_tti + 4)
                    idle_deadband = 1.3
                else:
                    tx, ty = gk_angle_bisector_pos(
                        bx, by, bvx, bvy, bomega, pitch_hw, goal_hh, protect_lead=lockdown_mode
                    )
                    arrive_tau = 4.8
                    # Preserve 95%+ GK stamina for shot dives — NEVER waste sprint during normal tracking!
                    idle_deadband = 12.0 if (bx > -140.0 and pratio < 0.96) else 1.8

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    if m_kick >= 6.5:
                        # 7.20 Cannon GK: STD (7.20, -0.12 stam) is already stronger than 4.0 PWR (5.20)!
                        k_mult, k_tier = (MULT_PWR, KICK_PWR) if (opp_ball_dist < 70.0 and pratio >= 0.78 and pstam >= 0.26) else (MULT_STD, KICK_STD)
                    else:
                        k_mult, k_tier = (MULT_PWR, KICK_PWR) if (opp_ball_dist < 58.0 and pratio >= 0.84 and pstam >= 0.68) else (MULT_STD, KICK_STD)
                    k_str = m_kick * k_mult * fatigue_kick
                    vx_a = bvx + k_str * nx
                    vy_a = bvy + k_str * ny
                    if (
                        not is_kick_own_goal_or_slot_risk(
                            bx, by, vx_a, vy_a, bomega * KICK_SPIN_CARRYOVER,
                            pitch_hw, pitch_hh, goal_hh, allow_emergency_across=shot_threat,
                        )
                        and vx_a > 0.80
                    ):
                        want_kick = True
                        kick_tier = k_tier

            # =====================================================
            # ROLE 2: PRIMARY (BALL-WINNER / POST-SAFE BANANA FINISHER)
            # =====================================================
            elif slot == best_prim:
                if opp_kickoff:
                    tx = -117.0
                    ty = clamp(by * 0.45, -26.0, 26.0)
                    arrive_tau = 2.4
                    idle_deadband = 3.0
                else:
                    p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                    opp_close = opp_ball_dist
                    contested_race = (best_opp_tti <= p_tti + 6)
                    tight_pressure = (opp_close < 62.0) or (best_opp_tti <= p_tti + 2)

                    in_def_danger = (bx < -pitch_hw * 0.42) and (best_opp_tti <= p_tti + 10)
                    shoot_min_x = 145.0 if chase_mode else 165.0
                    in_shoot_zone = (
                        ((bx > shoot_min_x) or (opp_gk_off_line and bx > -20.0))
                        and (abs(by) < goal_hh + 165.0)
                        and (not in_attack_corner)
                    )

                    if in_shoot_zone or bx > 120.0:
                        shot_ax, shot_ay, shot_blk, gk_margin, want_bank_shot = select_shot_approach(
                            ix, iy, ivx, m_kick, pratio, pstam, m_spin,
                            opp_pred, opp_gk, pitch_hw, pitch_hh, safe_goal_y, br,
                            rebound_bias=(box_poachers >= 1),
                        )
                    else:
                        shot_ax, shot_ay, shot_blk, gk_margin, want_bank_shot = pitch_hw, 0.0, 1.0, -99.0, False

                    want_pass = False
                    want_corner_pin = False
                    ko_bank_curve = 0

                    use_pwr_shot = (pstam >= 0.26 and pratio >= 0.42) or (bx > 350.0 and pstam >= 0.23 and pratio >= 0.26)
                    desired_kick_mult = MULT_PWR if use_pwr_shot else MULT_STD
                    desired_kick_tier = KICK_PWR if use_pwr_shot else KICK_STD

                    if our_kickoff:
                        if mem.kickoff_routine == 3:
                            aim_x = 125.0
                            aim_y = mem.kickoff_side * (pitch_hh - br)
                            desired_kick_mult, desired_kick_tier = MULT_STD, KICK_STD
                            ko_bank_curve = 85 if mem.kickoff_side > 0.0 else -85
                        else:
                            aim_x = 365.0
                            aim_y = mem.kickoff_side * 146.0
                            desired_kick_mult, desired_kick_tier = MULT_STD, KICK_STD
                    elif lockdown_late and bx > 240.0 and we_have_control:
                        aim_x = pitch_hw - 36.0
                        aim_y = (pitch_hh - 36.0) if by >= 0.0 else (-pitch_hh + 36.0)
                        desired_kick_mult, desired_kick_tier = MULT_SOFT, KICK_SOFT
                        want_corner_pin = True
                    elif in_def_danger:
                        if pass_target_slot != -1 and pass_target_pt[0] > bx + 100.0:
                            aim_x, aim_y = pass_target_pt
                            want_pass = True
                        else:
                            # Clear down the SAME-SIDE touchline (never across our own penalty box!)
                            aim_x = bx + 420.0
                            ay_r = by * 1.18 if abs(by) > 30.0 else (185.0 if by >= 0.0 else -185.0)
                            aim_y = clamp(ay_r, -pitch_hh + 48.0, pitch_hh - 48.0)
                    elif in_attack_corner:
                        if pass_target_slot != -1:
                            aim_x, aim_y = pass_target_pt
                            want_pass = True
                        else:
                            aim_x = pitch_hw - 118.0
                            aim_y = -34.0 if by > 0.0 else 34.0
                            desired_kick_mult, desired_kick_tier = (MULT_MED, KICK_MED) if m_kick >= 6.5 else (MULT_STD, KICK_STD)
                    elif in_shoot_zone:
                        aim_x, aim_y = shot_ax, shot_ay
                        tapin_min_y = 46.0 if abs(opp_gk[1]) > 26.0 else 54.0
                        clear_power_shot = (bx > 420.0 and shot_blk < 0.30 and gk_margin > 2.0) or (bx > 510.0 and shot_blk < 0.28)
                        if (
                            pass_target_slot != -1
                            and cross_box_tapin
                            and abs(by) > tapin_min_y
                            and not clear_power_shot
                        ):
                            aim_x, aim_y = pass_target_pt
                            want_pass = True
                        elif shot_blk > 0.52 and not want_bank_shot:
                            if pass_target_slot != -1 and best_pass_val > 1.15:
                                aim_x, aim_y = pass_target_pt
                                want_pass = True
                            elif bx < 520.0 and opp_close > 58.0:
                                drag_sign = -1.0 if by < 0.0 else 1.0
                                if abs(by) < 30.0:
                                    drag_sign = 1.0 if opp_gk[1] < 0.0 else -1.0
                                aim_x = min(pitch_hw - 80.0, bx + 165.0)
                                aim_y = drag_sign * 145.0
                    elif pass_target_slot != -1 and bx > -320.0 and (
                        opp_close < 130.0
                        or best_pass_val > (1.50 if lockdown_mode else 1.60)
                        or is_bank_pass
                    ):
                        aim_x, aim_y = pass_target_pt
                        want_pass = True
                    else:
                        aim_x, aim_y = pitch_hw, clamp(shot_ay * 0.60, -safe_goal_y, safe_goal_y)

                    if want_pass:
                        med_max_dist = 390.0 if m_kick >= 6.5 else (285.0 if m_kick >= 5.6 else 245.0)
                        if is_bank_pass:
                            desired_kick_mult, desired_kick_tier = (MULT_MED, KICK_MED) if (m_kick >= 6.5 and pass_target_dist < 305.0) else (MULT_STD, KICK_STD)
                        elif in_attack_corner and pass_target_blk < 0.22 and pass_target_dist < 120.0:
                            desired_kick_mult, desired_kick_tier = MULT_SOFT, KICK_SOFT
                        elif in_attack_corner and pass_target_blk < 0.35 and pass_target_dist < 260.0:
                            desired_kick_mult, desired_kick_tier = MULT_MED, KICK_MED
                        elif (not cross_box_tapin) and pass_target_blk < 0.48 and 72.0 <= pass_target_dist <= med_max_dist:
                            desired_kick_mult, desired_kick_tier = MULT_MED, KICK_MED
                        elif cross_box_tapin and m_kick >= 6.5 and pass_target_dist < 275.0 and pass_target_blk < 0.38:
                            desired_kick_mult, desired_kick_tier = MULT_MED, KICK_MED
                        else:
                            desired_kick_mult, desired_kick_tier = MULT_STD, KICK_STD

                    gx = aim_x - ix
                    gy = aim_y - iy
                    g_len = _hypot(gx, gy)
                    if g_len < 1e-4:
                        g_len = 1e-4
                    aim_nx, aim_ny = gx / g_len, gy / g_len

                    eff_str_aim = m_kick * desired_kick_mult * fatigue_kick
                    if (not we_have_control) and bx < 220.0 and abs(by) > 60.0 and not our_kickoff:
                        sn_x = aim_nx
                        sn_y = aim_ny + (-0.18 if by > 0.0 else 0.18)
                        sl = _hypot(sn_x, sn_y)
                        if sl < 1e-4:
                            sl = 1e-4
                        strike_nx, strike_ny = sn_x / sl, sn_y / sl
                    else:
                        strike_nx, strike_ny = velocity_compensated_kick_dir(aim_nx, aim_ny, ivx, ivy, eff_str_aim)

                    strike_dist = pr + br * 0.70
                    app_x = ix - strike_nx * strike_dist
                    app_y = iy - strike_ny * strike_dist

                    behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
                    perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

                    if behind_ball > -4.0:
                        if perp_err < 14.0 and dist_ball < 85.0:
                            drive_ahead = 10.0 if (we_have_control and bx > 240.0 and perp_err < 10.0 and opp_close > 62.0) else 4.0
                            tx, ty = ix + strike_nx * drive_ahead, iy + strike_ny * drive_ahead
                            arrive_tau = 1.85 if contested_race else 2.5
                        else:
                            tx, ty = app_x, app_y
                            arrive_tau = 2.3 if contested_race else 3.2
                    else:
                        side_sign = -1.0 if py < iy else 1.0
                        if abs(py - iy) < 8.0:
                            side_sign = -1.0 if iy > 0.0 else 1.0
                        arc_r = pr + br + 18.0
                        tx = ix - strike_nx * (strike_dist + 12.0) - strike_ny * (side_sign * arc_r)
                        ty = iy - strike_ny * (strike_dist + 12.0) + strike_nx * (side_sign * arc_r)
                        arrive_tau = 3.2

                    tx = clamp(tx, -pitch_hw - 35.0, pitch_hw + 35.0)
                    ty = clamp(ty, -pitch_hh - 25.0, pitch_hh + 25.0)

                    # Golden-Band Sprint (~8.8% team sprint)
                    prim_band = (0.92 if protect_lead else 0.89) if s_mult >= 1.48 else (0.91 if protect_lead else (0.85 if chase_mode else 0.88))
                    tight_race = (best_opp_tti <= p_tti + 3)
                    b_break_x = 315.0 if s_mult >= 1.48 else 395.0
                    b_break_r = 0.58 if s_mult >= 1.48 else 0.66
                    if we_have_control and bx > b_break_x and behind_ball > 0.0 and perp_err < 16.0 and pratio > b_break_r and not lockdown_late:
                        use_sprint = True
                    elif in_def_danger and bx < -440.0 and pratio > 0.72:
                        use_sprint = True
                    elif in_transition and we_have_control and pratio > (0.90 if protect_lead else 0.85):
                        use_sprint = True
                    elif (tight_race or our_kickoff) and pratio > prim_band:
                        use_sprint = True

                    if can_kick and dist_ball > 1e-4:
                        nx = dx_ball / dist_ball
                        ny = dy_ball / dist_ball

                        if want_corner_pin:
                            s_str = m_kick * MULT_SOFT * fatigue_kick
                            vx_p = bvx + s_str * nx
                            vy_p = bvy + s_str * ny
                            v_mag_p = _hypot(vx_p, vy_p)
                            if v_mag_p > 0.5 and (vx_p * aim_nx + vy_p * aim_ny) / v_mag_p > 0.75:
                                if not is_kick_own_goal_or_slot_risk(bx, by, vx_p, vy_p, bomega * KICK_SPIN_CARRYOVER, pitch_hw, pitch_hh, goal_hh):
                                    want_kick = True
                                    kick_tier = KICK_SOFT

                        if (not want_kick) and (not our_kickoff) and (bx > 140.0 or (opp_gk_off_line and bx > -30.0)):
                            ok_shot, stier, scurve = choose_mistral_shot(
                                bx, by, bvx, bvy, bomega, nx, ny,
                                m_kick, fatigue_kick, pstam, pratio, m_spin, c_cost,
                                use_pwr_shot, opp_pred, opp_gk, opp_gk_off_line,
                                box_poachers, opp_close,
                                pitch_hw, pitch_hh, goal_hh, safe_goal_y, br,
                            )
                            if ok_shot:
                                want_kick = True
                                kick_tier = stier
                                kick_curve = scurve

                        if not want_kick and in_def_danger:
                            s_str = m_kick * MULT_STD * fatigue_kick
                            vx_s = bvx + s_str * nx
                            vy_s = bvy + s_str * ny
                            if vx_s > 1.1 and not is_kick_own_goal_or_slot_risk(bx, by, vx_s, vy_s, bomega * KICK_SPIN_CARRYOVER, pitch_hw, pitch_hh, goal_hh):
                                want_kick = True
                                kick_tier = KICK_PWR if (bx < -450.0 and pratio >= 0.75 and pstam >= 0.25 and opp_close < 70.0) else KICK_STD

                        if not want_kick and (not our_kickoff) and opp_close < 42.0 and bspeed < 0.72:
                            pop_str = m_kick * MULT_STD * fatigue_kick
                            vx_p = bvx + pop_str * nx
                            vy_p = bvy + pop_str * ny
                            if vx_p > 0.65 and not is_kick_own_goal_or_slot_risk(bx, by, vx_p, vy_p, bomega * KICK_SPIN_CARRYOVER, pitch_hw, pitch_hh, goal_hh):
                                want_kick = True
                                kick_tier = KICK_MED if (bx > 340.0 and m_kick >= 6.5) else KICK_STD

                        if not want_kick:
                            k_str = m_kick * desired_kick_mult * fatigue_kick
                            vx_a = bvx + k_str * nx
                            vy_a = bvy + k_str * ny
                            v_mag = _hypot(vx_a, vy_a)
                            if v_mag > 1.0 and not is_kick_own_goal_or_slot_risk(bx, by, vx_a, vy_a, bomega * KICK_SPIN_CARRYOVER, pitch_hw, pitch_hh, goal_hh):
                                cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                                pass_cos = 0.80 if tight_pressure else (0.89 if is_bank_pass else 0.85)
                                if our_kickoff and cos_align > 0.83:
                                    want_kick = True
                                    kick_tier = desired_kick_tier
                                    kick_curve = ko_bank_curve
                                elif in_attack_corner and cos_align > 0.78:
                                    want_kick = True
                                    kick_tier = desired_kick_tier
                                elif want_bank_shot and cos_align > 0.89:
                                    want_kick = True
                                    kick_tier = KICK_PWR if (pratio >= 0.45 and pstam >= 0.25) else KICK_STD
                                    kick_curve = 100 if aim_y > 0.0 else -100
                                elif want_pass and cos_align > pass_cos:
                                    want_kick = True
                                    kick_tier = desired_kick_tier
                                    p_cost = COST_MED if desired_kick_tier == KICK_MED else (COST_SOFT if desired_kick_tier == KICK_SOFT else COST_STD)
                                    if is_bank_pass and m_spin >= 0.48 and pstam - p_cost > 0.08 and pass_target_pt[0] > bx + 45.0:
                                        kick_curve = 65 if pass_bank_wall_y > 0.0 else -65
                                    elif not is_bank_pass:
                                        kick_curve = pass_bend_curve(bx, by, aim_x, aim_y, opp_pred, pratio, pstam - p_cost, m_spin, c_cost)
                                elif bx > 235.0 and abs(aim_y) <= safe_goal_y and cos_align > 0.89 and opp_close < 102.0:
                                    want_kick = True
                                    kick_tier = KICK_PWR if (pratio >= 0.48 and pstam >= 0.25) else KICK_STD
                                elif opp_close < 75.0 and cos_align > 0.80 and vx_a > 0.80:
                                    want_kick = True
                                    kick_tier = KICK_STD

            # =====================================================
            # ROLE 3: FIXO (1.25-STAMINA CANNON-FIXO REST-DEFENSE WALL)
            # =====================================================
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                fixo_max_x = -40.0 if lockdown_late else (20.0 if lockdown_mode else (42.0 if protect_lead else (95.0 if chase_mode else 58.0)))

                if our_kickoff:
                    tx, ty = -225.0, 0.0
                    arrive_tau = 6.2
                    idle_deadband = 10.0
                elif opp_kickoff:
                    tx, ty = -250.0, 0.0
                    arrive_tau = 5.2
                    idle_deadband = 10.0
                elif f_tti <= 10 and f_tti <= best_opp_tti + 1 and bx < 165.0:
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 2.7
                    use_sprint = (pratio > 0.78) and (best_opp_tti <= f_tti + 3)
                    idle_deadband = 1.3
                elif we_have_control:
                    tx = clamp(bx - 225.0, -pitch_hw + 150.0, fixo_max_x)
                    ty = clamp(by * 0.42, -140.0, 140.0)
                    if bx > 90.0 and danger_opp[0] < 225.0 and danger_opp[0] < bx - 80.0:
                        dtx = max(-pitch_hw + 145.0, danger_opp[0] - 34.0)
                        if dtx < tx:
                            tx = dtx
                        ty = ty * 0.55 + clamp(danger_opp[1], -140.0, 140.0) * 0.45
                    arrive_tau = 6.2
                    idle_deadband = 14.0 if (pratio < 0.93 and bx > -100.0) else 2.0
                else:
                    if bx < -255.0 and abs(by) > 165.0:
                        tx = clamp(bx - 95.0, -pitch_hw + 115.0, -235.0)
                        ty = clamp(by * 0.42, -95.0, 95.0)
                    elif bx < -340.0:
                        tx = clamp(bx - 125.0, -pitch_hw + 115.0, -200.0)
                        ty = clamp(by * 0.54, -115.0, 115.0)
                    else:
                        def_cap = 15.0 if lockdown_mode else (45.0 if protect_lead else 62.0)
                        tx = clamp(bx * 0.62 - pitch_hw * 0.38, -pitch_hw + 135.0, def_cap)
                        ty = clamp(by * 0.52, -145.0, 145.0)
                    if danger_opp[0] < bx - 30.0 and danger_opp[0] < -55.0 and abs(danger_opp[1]) < 175.0:
                        dtx = danger_opp[0] - 28.0
                        if dtx < tx:
                            tx = dtx
                        ty = ty * 0.45 + danger_opp[1] * 0.55
                    arrive_tau = 4.7
                    if (px > tx + 78.0 and (bx < 65.0 or bvx < -2.0)) and pratio > 0.62:
                        use_sprint = True
                        idle_deadband = 1.8
                    else:
                        idle_deadband = 12.0 if (bx > -120.0 and pratio < 0.93) else 2.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    use_pwr_f = (bx > 160.0 and pratio >= 0.42 and pstam >= 0.25)
                    if bx > 160.0 or (opp_gk_off_line and bx > -30.0):
                        ok_shot, stier, scurve = choose_mistral_shot(
                            bx, by, bvx, bvy, bomega, nx, ny,
                            m_kick, fatigue_kick, pstam, pratio, m_spin, c_cost,
                            use_pwr_f, opp_pred, opp_gk, opp_gk_off_line,
                            box_poachers, opp_ball_dist,
                            pitch_hw, pitch_hh, goal_hh, safe_goal_y, br,
                        )
                        if ok_shot:
                            want_kick = True
                            kick_tier = stier
                            kick_curve = scurve
                    if not want_kick:
                        k_str = m_kick * MULT_STD * fatigue_kick
                        vx_a = bvx + k_str * nx
                        vy_a = bvy + k_str * ny
                        if not is_kick_own_goal_or_slot_risk(bx, by, vx_a, vy_a, bomega * KICK_SPIN_CARRYOVER, pitch_hw, pitch_hh, goal_hh):
                            if vx_a > 0.92:
                                want_kick = True
                                kick_tier = KICK_PWR if (bx < -430.0 and opp_ball_dist < 65.0 and pratio > 0.68) else KICK_STD

            # =====================================================
            # ROLES 4 & 5: ALAS (MISTRAL COUNTER WINGERS & POACHERS)
            # =====================================================
            else:
                is_top = (slot == ala_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                if our_kickoff:
                    is_burst_ala = (lane_sign == mem.kickoff_side)
                    tx = -16.0 if is_burst_ala else -58.0
                    ty = lane_sign * (154.0 if is_burst_ala else 132.0)
                    arrive_tau = 3.8 if is_burst_ala else 5.6
                    use_sprint = is_burst_ala and (pratio > 0.80)
                    idle_deadband = 2.0 if is_burst_ala else 10.0
                elif opp_kickoff:
                    tx = -118.0
                    ty = lane_sign * 132.0
                    arrive_tau = 4.2
                    idle_deadband = 8.0
                elif mem.post_kickoff_ticks > 0 and we_have_control and (lane_sign == mem.kickoff_side) and bx > -10.0:
                    tx = clamp(bx + 265.0, 125.0, pitch_hw - 88.0)
                    ty = lane_sign * 116.0
                    arrive_tau = 3.0
                    use_sprint = pratio > 0.75
                    idle_deadband = 1.5
                elif w_tti <= 12 and w_tti <= best_opp_tti + 2 and bx > 80.0:
                    if w_ix > 205.0:
                        open_corner_y = aim_corner_y if opp_gk[1] < 0.0 else -aim_corner_y
                        agx = pitch_hw - w_ix
                        agy = open_corner_y - w_iy
                        agl = _hypot(agx, agy)
                        if agl < 1e-4:
                            agl = 1e-4
                        one_t_str = m_kick * (MULT_PWR if (pratio >= 0.34 and pstam >= 0.24) else MULT_STD) * fatigue_kick
                        snx, sny = velocity_compensated_kick_dir(agx / agl, agy / agl, w_ivx, w_ivy, one_t_str)
                        tx = w_ix - snx * (pr + br * 0.56)
                        ty = w_iy - sny * (pr + br * 0.56)
                    else:
                        tx = w_ix - 13.0
                        ty = w_iy - clamp(w_iy * 0.10, -8.0, 8.0)
                    arrive_tau = 2.3
                    use_sprint = (pratio > (0.60 if bx > 300.0 else 0.76))
                    idle_deadband = 1.3
                elif (attack_shot_live or rebound_hunt) and not lockdown_late:
                    if not ball_on_my_side:
                        tx = pitch_hw - 92.0
                        ty = lane_sign * 54.0
                    else:
                        tx = pitch_hw - 138.0
                        ty = lane_sign * 26.0
                    arrive_tau = 2.6
                    use_sprint = (pratio > 0.64) and (_hypot(tx - px, ty - py) > 35.0)
                    idle_deadband = 2.0
                elif we_have_control:
                    if lockdown_late:
                        tx = clamp(bx - 110.0, -pitch_hw + 210.0, 120.0) if not ball_on_my_side else clamp(bx + 60.0, -180.0, pitch_hw - 120.0)
                        ty = lane_sign * (92.0 if not ball_on_my_side else 185.0)
                        arrive_tau = 6.0
                        idle_deadband = 18.0 if pratio < 0.92 else 3.0
                    elif not ball_on_my_side:
                        if bx > 130.0:
                            tx = clamp(bx + 210.0, 425.0, pitch_hw - 84.0)
                            dy_w = clamp(100.0 - ((bx - 200.0) * 0.22 if bx > 200.0 else 0.0), 46.0, 110.0)
                            ty = lane_sign * dy_w
                            use_sprint = (pratio > 0.78) and (tx - px > 90.0) and (not protect_lead)
                        else:
                            trans_push = 250.0 if lockdown_mode else (345.0 if (chase_mode or in_transition) else 305.0)
                            tx = clamp(bx + trans_push, 20.0, pitch_hw - 86.0)
                            ty = lane_sign * 138.0
                            use_sprint = in_transition and (pratio > 0.80) and (tx - px > 90.0)
                    else:
                        if in_attack_corner:
                            tx = pitch_hw - 148.0
                            ty = -lane_sign * 24.0
                            use_sprint = (pratio > 0.78) and (_hypot(tx - px, ty - py) > 85.0)
                        else:
                            tx = clamp(bx + 95.0, -210.0, pitch_hw - 148.0)
                            ty = lane_sign * 190.0
                    arrive_tau = 3.8 if (in_transition or use_sprint) else 5.8
                    idle_deadband = 2.0 if use_sprint else (14.0 if pratio < 0.94 else 2.5)
                else:
                    if ball_on_my_side:
                        if trap_active:
                            tx = clamp(bx - 52.0, -pitch_hw + 165.0, 195.0)
                            ty = clamp(by - lane_sign * 40.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                            arrive_tau = 3.8
                            use_sprint = (pratio > 0.86) and (_hypot(tx - px, ty - py) > 78.0)
                            idle_deadband = 2.5
                        else:
                            deep_bias = -145.0 if lockdown_mode else -115.0
                            tx = clamp(bx + deep_bias, -pitch_hw + 185.0, (180.0 if lockdown_mode else 220.0))
                            ty = clamp(by * 0.72 + lane_sign * 40.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                            arrive_tau = 5.8
                            idle_deadband = 14.0 if (pratio < 0.94 and bx > -200.0) else 2.5
                    else:
                        fp_threat = None
                        if bx < -150.0:
                            for ox, oy, _, _, _, _, _ in opps:
                                if ox < bx + 20.0 and ox < -230.0 and (oy * lane_sign > 12.0) and abs(oy) < 175.0:
                                    if fp_threat is None or ox < fp_threat[0]:
                                        fp_threat = (ox, oy)
                        if fp_threat is not None:
                            tx = clamp(fp_threat[0] - 25.0, -pitch_hw + 125.0, -175.0)
                            ty = clamp(fp_threat[1] * 0.85, -goal_hh - 25.0, goal_hh + 25.0)
                            arrive_tau = 4.0
                            use_sprint = (pratio > 0.68) and (_hypot(tx - px, ty - py) > 75.0)
                            idle_deadband = 2.0
                        elif bx < -180.0 and opps_in_def_third <= 1 and not lockdown_late:
                            outlet_push = 190.0 if lockdown_mode else (275.0 if chase_mode else 245.0)
                            tx = clamp(bx + outlet_push, -240.0, (150.0 if lockdown_mode else 185.0))
                            ty = lane_sign * (98.0 if lockdown_mode else 112.0)
                            arrive_tau = 6.0
                            idle_deadband = 14.0 if pratio < 0.94 else 3.0
                        else:
                            tuck_y = 82.0 if lockdown_mode else 92.0
                            tx = clamp(bx - (105.0 if lockdown_mode else 78.0), -pitch_hw + 210.0, (210.0 if lockdown_mode else 235.0))
                            ty = lane_sign * tuck_y
                            arrive_tau = 6.0
                            idle_deadband = 14.0 if (pratio < 0.94 and bx > -240.0) else 3.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    use_pwr_w = (pratio >= 0.25 and pstam >= 0.23)
                    if (not lockdown_late) and (bx > 145.0 or (opp_gk_off_line and bx > -20.0)):
                        ok_shot, stier, scurve = choose_mistral_shot(
                            bx, by, bvx, bvy, bomega, nx, ny,
                            m_kick, fatigue_kick, pstam, pratio, m_spin, c_cost,
                            use_pwr_w, opp_pred, opp_gk, opp_gk_off_line,
                            box_poachers, opp_ball_dist,
                            pitch_hw, pitch_hh, goal_hh, safe_goal_y, br,
                        )
                        if ok_shot:
                            want_kick = True
                            kick_tier = stier
                            kick_curve = scurve

                    if not want_kick:
                        s_mult_k = MULT_PWR if use_pwr_w else MULT_STD
                        s_str = m_kick * s_mult_k * fatigue_kick
                        vx_s = bvx + s_str * nx
                        vy_s = bvy + s_str * ny
                        if not is_kick_own_goal_or_slot_risk(bx, by, vx_s, vy_s, bomega * KICK_SPIN_CARRYOVER, pitch_hw, pitch_hh, goal_hh):
                            if vx_s > 1.35 and bx < -120.0:
                                want_kick = True
                                kick_tier = KICK_STD
                            elif bx > 300.0 and abs(by) > 55.0 and not lockdown_late:
                                l_str = m_kick * MULT_MED * fatigue_kick
                                vx_l = bvx + l_str * nx
                                vy_l = bvy + l_str * ny
                                v_mag = _hypot(vx_l, vy_l)
                                if v_mag > 1.4 and not is_kick_own_goal_or_slot_risk(bx, by, vx_l, vy_l, bomega * KICK_SPIN_CARRYOVER, pitch_hw, pitch_hh, goal_hh):
                                    for j in outfield:
                                        if j == slot:
                                            continue
                                        mx, my = mates[j][0], mates[j][1]
                                        if mx > 375.0 and (my * by < -800.0) and abs(my) < goal_hh + 38.0:
                                            ldx, ldy = mx - bx, my - by
                                            ld = _hypot(ldx, ldy)
                                            if ld > 1e-4 and (vx_l * ldx + vy_l * ldy) / (v_mag * ld) > 0.86:
                                                if lane_blocked_score(bx, by, mx, my, opp_pred, 22.0) < 0.44:
                                                    want_kick = True
                                                    kick_tier = KICK_SOFT if ld < 125.0 else (KICK_MED if ld < 275.0 else KICK_STD)
                                                    break

            # Anti-Clumping Teammate Separation
            if slot != best_gk and not is_kickoff:
                sep_x = 0.0
                sep_y = 0.0
                min_sep = 48.0 if slot != best_prim else 34.0
                min_sep2 = min_sep * min_sep
                for j in range(team_size):
                    if j == slot:
                        continue
                    sdx = px - mates[j][0]
                    sdy = py - mates[j][1]
                    sd2 = sdx * sdx + sdy * sdy
                    if 1e-6 < sd2 < min_sep2:
                        sd = _sqrt(sd2)
                        push = (min_sep - sd) * 1.1
                        sep_x += (sdx / sd) * push
                        sep_y += (sdy / sd) * push
                tx += sep_x
                ty += sep_y

            bits = steer_to_point(
                px, py, pvx, pvy, tx, ty,
                cruise_accel=c_acc,
                sprint_mult=s_mult,
                stam_ratio=pratio,
                stam_abs=pstam,
                use_sprint=use_sprint,
                idle_deadband=idle_deadband,
                arrive_tau=arrive_tau,
            )
            if want_kick:
                bits = (bits & ~SPRINT) | KICK | kick_tier
                if kick_curve != 0 and self.curve_enabled:
                    curves[slot] = -kick_curve if team == 1 else kick_curve
                    has_curve = True

            if team == 1:
                bits = mirror_lut[bits]

            out[slot] = bits

        return out, (curves if has_curve else None)


def main() -> None:
    gc.disable()
    bot = SportingMistralBot()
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
        mtype = msg["type"]

        if mtype == "step_batch":
            parts = []
            for st in msg["states"]:
                inps, crvs = act(st)
                mid = st["matchId"]
                if len(inps) == 5:
                    if crvs is not None:
                        parts.append(
                            f'{{"matchId":{mid},"inputs":[{inps[0]},{inps[1]},{inps[2]},{inps[3]},{inps[4]}],"curves":[{crvs[0]},{crvs[1]},{crvs[2]},{crvs[3]},{crvs[4]}]}}'
                        )
                    else:
                        parts.append(
                            f'{{"matchId":{mid},"inputs":[{inps[0]},{inps[1]},{inps[2]},{inps[3]},{inps[4]}]}}'
                        )
                else:
                    if crvs is not None:
                        parts.append(dumps({"matchId": mid, "inputs": inps, "curves": crvs}, separators=(",", ":")))
                    else:
                        parts.append(dumps({"matchId": mid, "inputs": inps}, separators=(",", ":")))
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
