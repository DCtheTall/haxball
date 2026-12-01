"""VortexCaromFC (team_08) — HaxBall Tournament v7 Head Coach Bot (v2.0).

Built from scratch on `bots/tournament_v7/haxball_sdk.py`.
Synthesizes four tactical pillars:
  1. Magnus Curve-Shot Artillery (banana-approach + multi-curve shot solver)
  2. Hockey Dump-and-Chase & Wall-English Billiards (sideline banks + corner caroms)
  3. High-Press Gegenpressing & Stamina Waves (40-tick turnover traps + idle recovery shifts)
  4. Tempo Control & Fatigue-Exploit Possession (half-space drag, kick-tier economy, late pinning)
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

_V7_DIR = str(Path(__file__).resolve().parent.parent)
if _V7_DIR not in sys.path:
    sys.path.insert(0, _V7_DIR)

import haxball_sdk as sdk  # noqa: E402

TEAM_NAME = "VortexCaromFC"

# R_CannonTank: 0.195/7.20 Max-Cap Cannon GK + 1.25 Titan Fixo + 3x 1.10/0.53 Stamina-Tank Artillery
ROSTER: list[dict[str, float]] = [
    {"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -1.00, "regen": -0.84, "finesse": -1.00},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 1.00, "regen": -1.00, "finesse": -1.00},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
]

_OWN_ATTRS = [sdk.resolve_player_stats(row) for row in ROSTER]

# Localized constants for zero-overhead hot loop
_INPUT_NONE = sdk.INPUT_NONE
_INPUT_UP = sdk.INPUT_UP
_INPUT_DOWN = sdk.INPUT_DOWN
_INPUT_LEFT = sdk.INPUT_LEFT
_INPUT_RIGHT = sdk.INPUT_RIGHT
_INPUT_SPRINT = sdk.INPUT_SPRINT

_TIER_STD = sdk.KICK_TIER_STANDARD
_TIER_SOFT = sdk.KICK_TIER_SOFT
_TIER_MED = sdk.KICK_TIER_MEDIUM
_TIER_PWR = sdk.KICK_TIER_POWER

_KICK_STD = sdk.KICK_BITS_STANDARD
_KICK_SOFT = sdk.KICK_BITS_SOFT
_KICK_MED = sdk.KICK_BITS_MEDIUM
_KICK_PWR = sdk.KICK_BITS_POWER

_TIER_BITS = (_KICK_STD, _KICK_SOFT, _KICK_MED, _KICK_PWR)
_POWER_MULTS = sdk.KICK_POWER_MULTS
_STAM_COSTS = sdk.KICK_STAMINA_COSTS

_BALL_R = sdk.BALL_RADIUS
_PLAYER_R = sdk.PLAYER_RADIUS
_KICK_DIST = _PLAYER_R + _BALL_R + sdk.KICK_MARGIN
_KICK_DIST_SQ = _KICK_DIST * _KICK_DIST

_MAGNUS = sdk.MAGNUS_COEF
_BALL_DAMP = sdk.BALL_DAMPING
_SPIN_DAMP = sdk.SPIN_DAMPING
_WALL_RET = sdk.WALL_SPIN_RETENTION
_WALL_ENG = sdk.WALL_ENGLISH_COEF
_CARRYOVER = sdk.KICK_SPIN_CARRYOVER
_MAX_CURVE_COST = sdk.MAX_CURVE_STAMINA_COST
_MIN_FAT_KICK = sdk.MIN_FATIGUE_KICK_MULT
_PLAYER_DAMP = sdk.PLAYER_DAMPING
_COAST = _PLAYER_DAMP / (1.0 - _PLAYER_DAMP)  # 24.0
_TAN_22_5 = 0.41421356237309503

_CURVE_CANDS = (0, -60, 60, -100, 100)

# Precomputed kinematic tables for base accel = 0.100 (scale linearly by accel / 0.100)
_MAX_TRAJ = 64
_DRIFT = [0.0] * (_MAX_TRAJ + 1)
_REACH_BASE = [0.0] * (_MAX_TRAJ + 1)
_d_pow = 1.0
for _t in range(1, _MAX_TRAJ + 1):
    _d_pow *= _PLAYER_DAMP
    _sum_d = (1.0 - _d_pow) / (1.0 - _PLAYER_DAMP)
    _DRIFT[_t] = _sum_d * _PLAYER_DAMP
    _REACH_BASE[_t] = 2.5 * (_t - _sum_d)

# Preallocated trajectory buffers (index 0..64)
_TX = [0.0] * (_MAX_TRAJ + 1)
_TY = [0.0] * (_MAX_TRAJ + 1)
_TVX = [0.0] * (_MAX_TRAJ + 1)
_TVY = [0.0] * (_MAX_TRAJ + 1)
_TOM = [0.0] * (_MAX_TRAJ + 1)


class MatchMem:
    """Compact per-match memory."""

    __slots__ = (
        "last_tick",
        "last_phase",
        "prev_bvx",
        "prev_bvy",
        "last_touch_team",
        "turnover_tick",
        "opp_gk_fast",
        "opp_gk_cannon",
        "kickoff_variant",
    )

    def __init__(self) -> None:
        self.last_tick = -1
        self.last_phase = -1
        self.prev_bvx = 0.0
        self.prev_bvy = 0.0
        self.last_touch_team = -1
        self.turnover_tick = -999
        self.opp_gk_fast = False
        self.opp_gk_cannon = False
        self.kickoff_variant = 0


_MEMS: dict[int, MatchMem] = {}


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _steer_fast(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    arrive_r_sq: float,
    brake_lead: float,
    sprint: bool,
) -> int:
    """Fast 8-way PD steering with capped velocity lead so runners don't brake 50u early."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    if d2 <= arrive_r_sq:
        if pvx * pvx + pvy * pvy < 0.08:
            return _INPUT_NONE
    if brake_lead > 0.0:
        lead = min(_COAST * brake_lead, 9.0 if d2 > 400.0 else _COAST * brake_lead)
        ex = dx - pvx * lead
        ey = dy - pvy * lead
        if ex * ex + ey * ey <= arrive_r_sq and d2 <= arrive_r_sq * 1.4:
            return _INPUT_NONE
    else:
        ex = dx
        ey = dy

    ax = ex if ex >= 0.0 else -ex
    ay = ey if ey >= 0.0 else -ey
    bits = 0
    if ax > ay * _TAN_22_5:
        bits |= _INPUT_RIGHT if ex > 0.0 else _INPUT_LEFT
    if ay > ax * _TAN_22_5:
        bits |= _INPUT_DOWN if ey > 0.0 else _INPUT_UP
    if sprint and bits:
        bits |= _INPUT_SPRINT
    return bits


def _predict_ball_fast(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    bomega: float,
    pw: float,
    ph: float,
    gh: float,
) -> tuple[int, int, float]:
    """Simulate 64 ticks of Magnus + wall-english into preallocated buffers.

    Returns `(n_ticks, shot_t, shot_cross_y)`.
    """
    tx = _TX
    ty = _TY
    tvx = _TVX
    tvy = _TVY
    tom = _TOM

    x, y, vx, vy, om = bx, by, bvx, bvy, bomega
    tx[0], ty[0], tvx[0], tvy[0], tom[0] = x, y, vx, vy, om

    if vx * vx + vy * vy < 0.01 and -1e-4 < om < 1e-4:
        for t in range(1, _MAX_TRAJ + 1):
            tx[t], ty[t], tvx[t], tvy[t], tom[t] = x, y, 0.0, 0.0, 0.0
        return (_MAX_TRAJ, -1, y)

    y_lim = ph - _BALL_R
    x_lim = pw - _BALL_R
    goal_open = gh - 2.0
    shot_t = -1
    shot_y = y
    _sqrt = math.sqrt
    has_spin = (om > 1e-5 or om < -1e-5)

    for t in range(1, _MAX_TRAJ + 1):
        if has_spin:
            k = _MAGNUS * om
            vx, vy = vx - k * vy, vy + k * vx
        x += vx
        y += vy

        if y < -y_lim:
            y = -y_lim + (-y_lim - y) * 0.5
            if vy < 0.0:
                if has_spin:
                    pre = _sqrt(vx * vx + vy * vy)
                    vx -= _WALL_ENG * om * pre
                    om *= _WALL_RET
                vy = -vy * 0.5
        elif y > y_lim:
            y = y_lim - (y - y_lim) * 0.5
            if vy > 0.0:
                if has_spin:
                    pre = _sqrt(vx * vx + vy * vy)
                    vx += _WALL_ENG * om * pre
                    om *= _WALL_RET
                vy = -vy * 0.5

        if x <= -pw + 12.0 and -gh - 12.0 <= y <= gh + 12.0 and shot_t < 0:
            shot_t = t
            shot_y = y

        if x < -x_lim and (y < -goal_open or y > goal_open):
            x = -x_lim + (-x_lim - x) * 0.5
            if vx < 0.0:
                if has_spin:
                    pre = _sqrt(vx * vx + vy * vy)
                    vy += _WALL_ENG * om * pre
                    om *= _WALL_RET
                vx = -vx * 0.5
        elif x > x_lim and (y < -goal_open or y > goal_open):
            x = x_lim - (x - x_lim) * 0.5
            if vx > 0.0:
                if has_spin:
                    pre = _sqrt(vx * vx + vy * vy)
                    vy -= _WALL_ENG * om * pre
                    om *= _WALL_RET
                vx = -vx * 0.5

        vx *= _BALL_DAMP
        vy *= _BALL_DAMP
        if has_spin:
            om *= _SPIN_DAMP
            if -1e-5 < om < 1e-5:
                om = 0.0
                has_spin = False

        tx[t], ty[t], tvx[t], tvy[t], tom[t] = x, y, vx, vy, om

    return (_MAX_TRAJ, shot_t, shot_y)


def _tti_traj(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    accel: float,
    reach_bonus: float = 25.0,
) -> tuple[int, float, float, float, float]:
    """Earliest tick t in 0..64 where player intercepts predicted ball trajectory."""
    tx = _TX
    ty = _TY
    b0x, b0y = tx[0], ty[0]
    if (b0x - px) ** 2 + (b0y - py) ** 2 <= reach_bonus * reach_bonus:
        return (0, b0x, b0y, _TVX[0], _TVY[0])

    acc_scale = accel * 10.0  # accel / 0.100
    drift = _DRIFT
    rbase = _REACH_BASE
    for t in range(2, _MAX_TRAJ + 1, 2):
        df = drift[t]
        ex = tx[t] - (px + pvx * df)
        ey = ty[t] - (py + pvy * df)
        r = rbase[t] * acc_scale + reach_bonus
        if ex * ex + ey * ey <= r * r:
            tm = t - 1
            dfm = drift[tm]
            emx = tx[tm] - (px + pvx * dfm)
            emy = ty[tm] - (py + pvy * dfm)
            rm = rbase[tm] * acc_scale + reach_bonus
            if emx * emx + emy * emy <= rm * rm:
                return (tm, tx[tm], ty[tm], _TVX[tm], _TVY[tm])
            return (t, tx[t], ty[t], _TVX[t], _TVY[t])

    lx, ly = tx[_MAX_TRAJ], ty[_MAX_TRAJ]
    dist = math.hypot(lx - px, ly - py)
    est = int(dist / (2.4 * acc_scale + 1e-6)) + 5
    return (max(_MAX_TRAJ, est), lx, ly, _TVX[_MAX_TRAJ], _TVY[_MAX_TRAJ])


def _tti_point_o1(px: float, py: float, pvx: float, pvy: float, tx: float, ty: float, accel: float, cap: int = 80) -> int:
    dx = tx - px
    dy = ty - py
    d = math.hypot(dx, dy)
    if d <= 24.0:
        return 0
    v_along = (pvx * dx + pvy * dy) / d
    vmax = accel * 24.0
    rem = d - 24.0 - v_along * 4.5
    if rem <= 0.0:
        return 1
    ramp = max(0.0, 8.5 * (1.0 - v_along / (vmax + 1e-6)))
    t = int(rem / (vmax * 0.88 + 1e-6) + ramp) + 1
    return cap if t > cap else t


def _lane_blocked(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opps: list[tuple[float, float, float, float]],
    rad: float = 21.0,
) -> float:
    """Return 0.0 if completely open, >0..1+ based on worst occlusion."""
    abx = bx - ax
    aby = by - ay
    ab_sq = abx * abx + aby * aby
    if ab_sq <= 1e-9:
        return 0.0
    worst = 0.0
    for ox, oy, _, _ in opps:
        u = ((ox - ax) * abx + (oy - ay) * aby) / ab_sq
        if u <= 0.02 or u >= 0.98:
            continue
        px = ax + abx * u
        py = ay + aby * u
        d = math.hypot(ox - px, oy - py)
        if d < rad:
            pen = (rad - d) / rad
            if pen > worst:
                worst = pen
    return worst


def _trace_shot_fast(
    bx: float,
    by: float,
    nvx: float,
    nvy: float,
    nomega: float,
    blockers: list[tuple[float, float, float, float]],
    gk_info: tuple[float, float, float, float] | None,
    opp_gk_fast: bool,
    pw: float,
    ph: float,
    gh: float,
) -> tuple[bool, int, float, float, float, bool]:
    """2-tick stride Magnus + wall-english shot tracer.

    Returns `(hits_goal, goal_tick, goal_y, min_def_clr, gk_tick_margin, bounced)`.
    """
    x, y, vx, vy, omega = bx, by, nvx, nvy, nomega
    y_lim = ph - _BALL_R
    post_y = gh - 8.0
    _sqrt = math.sqrt
    min_clr_sq = 999999.0
    bounced = False
    has_spin = (omega > 1e-4 or omega < -1e-4)
    damp2 = _BALL_DAMP * _BALL_DAMP
    sdamp2 = _SPIN_DAMP * _SPIN_DAMP

    for t in range(4, 53, 4):
        for _ in (0, 1, 2, 3):
            if has_spin:
                k = _MAGNUS * omega
                vx, vy = vx - k * vy, vy + k * vx
            x += vx
            y += vy
            if y < -y_lim:
                y = -y_lim + (-y_lim - y) * 0.5
                if vy < 0.0:
                    if has_spin:
                        pre = _sqrt(vx * vx + vy * vy)
                        vx -= _WALL_ENG * omega * pre
                        omega *= _WALL_RET
                    vy = -vy * 0.5
                    bounced = True
            elif y > y_lim:
                y = y_lim - (y - y_lim) * 0.5
                if vy > 0.0:
                    if has_spin:
                        pre = _sqrt(vx * vx + vy * vy)
                        vx += _WALL_ENG * omega * pre
                        omega *= _WALL_RET
                    vy = -vy * 0.5
                    bounced = True

        if x >= pw - 2.0:
            if -post_y <= y <= post_y:
                gk_margin = 20.0
                if gk_info is not None:
                    # Calibrated GK speed cap (1.24x scale so edge-of-box rockets/curlers aren't overly suppressed)
                    gk_acc = 0.155 if opp_gk_fast else 0.138
                    gk_tti = _tti_point_o1(gk_info[0], gk_info[1], gk_info[2], gk_info[3], pw - 20.0, y, gk_acc, cap=t + 16)
                    gk_margin = float(gk_tti - t)
                min_clr = _sqrt(min_clr_sq) - 23.0 if min_clr_sq < 999999.0 else 50.0
                return (True, t, y, min_clr, gk_margin, bounced)
            if x >= pw - _BALL_R:
                return (False, t, y, -99.0, -99.0, bounced)

        if x < pw - 24.0:
            lt_h = (t if t < 10 else 10) * 0.5
            for ox, oy, ovx, ovy in blockers:
                dx = x - (ox + ovx * lt_h)
                dy = y - (oy + ovy * lt_h)
                d2 = dx * dx + dy * dy
                if d2 < min_clr_sq:
                    min_clr_sq = d2
                    if d2 < 256.0:
                        return (False, t, y, -8.0, -99.0, bounced)

        vx *= damp2 * damp2
        vy *= damp2 * damp2
        if has_spin:
            omega *= sdamp2 * sdamp2
            if -1e-5 < omega < 1e-5:
                omega = 0.0
                has_spin = False
        if vx < 0.25 and not bounced:
            break

    return (False, 63, y, -99.0, -99.0, bounced)


def _trace_corner_carom(
    bx: float,
    by: float,
    nvx: float,
    nvy: float,
    nomega: float,
    my_players: list[sdk.PlayerView],
    opps: list[tuple[float, float, float, float]],
    pw: float,
    ph: float,
    gh: float,
) -> float:
    """Evaluate a Hockey Dump-and-Chase wall-english carom into the slot."""
    x, y, vx, vy, omega = bx, by, nvx, nvy, nomega
    x_lim = pw - _BALL_R
    y_lim = ph - _BALL_R
    _hypot = math.hypot
    bounced_end = False
    slot_score = -999.0
    for _ in range(1, 52, 2):
        for _ in (0, 1):
            if omega != 0.0:
                k = _MAGNUS * omega
                vx, vy = vx - k * vy, vy + k * vx
            x += vx
            y += vy
            if y < -y_lim:
                y = -y_lim
                if vy < 0.0:
                    pre = _hypot(vx, vy)
                    vx -= _WALL_ENG * omega * pre
                    omega *= _WALL_RET
                    vy = -vy * 0.5
            elif y > y_lim:
                y = y_lim
                if vy > 0.0:
                    pre = _hypot(vx, vy)
                    vx += _WALL_ENG * omega * pre
                    omega *= _WALL_RET
                    vy = -vy * 0.5
            if x > x_lim and (y < -gh - 6.0 or y > gh + 6.0):
                x = x_lim
                if vx > 0.0:
                    pre = _hypot(vx, vy)
                    vy -= _WALL_ENG * omega * pre
                    omega *= _WALL_RET
                    vx = -vx * 0.5
                    bounced_end = True
        if bounced_end and x > pw - 235.0 and -115.0 <= y <= 115.0:
            best_me = 999.0
            for m in my_players:
                if m.slot != 0:
                    d = _hypot(m.x - x, m.y - y)
                    if d < best_me:
                        best_me = d
            best_opp = 999.0
            for ox, oy, _, _ in opps:
                d = _hypot(ox - x, oy - y)
                if d < best_opp:
                    best_opp = d
            s = (best_opp - best_me) + (115.0 - abs(y)) * 0.4
            if s > slot_score:
                slot_score = s
        vx *= _BALL_DAMP * _BALL_DAMP
        vy *= _BALL_DAMP * _BALL_DAMP
        omega *= _SPIN_DAMP * _SPIN_DAMP
    return slot_score


def _evaluate_kick(
    p: sdk.PlayerView,
    attrs: sdk.PlayerAttributes,
    state: sdk.CanonicalState,
    mem: MatchMem,
    in_def_danger: bool,
    rebound_ready: bool,
    pass_target_slot: int,
    pass_target_pt: tuple[float, float],
    pass_val: float,
    cross_box_tapin: bool,
    pw: float,
    ph: float,
    gh: float,
) -> tuple[int, int]:
    """Choose optimal (kick_bits, curve) on contact tick."""
    bx, by = state.ball.x, state.ball.y
    bvx, bvy, bomega = state.ball.vx, state.ball.vy, state.ball.omega
    opps = state.opp_players

    dx = bx - p.x
    dy = by - p.y
    dsq = dx * dx + dy * dy
    if dsq <= 1e-12:
        return (_INPUT_NONE, 0)
    inv_d = 1.0 / math.sqrt(dsq)
    dir_x = dx * inv_d
    dir_y = dy * inv_d

    max_stam = attrs.max_stamina
    stam = p.stamina
    s_ratio = stam / max_stam if max_stam > 1e-6 else 1.0
    kick_fat = _MIN_FAT_KICK + (1.0 - _MIN_FAT_KICK) * s_ratio
    base_k = attrs.max_kick_strength * kick_fat
    max_spin = attrs.max_spin_impulse
    curve_eff_cost = _MAX_CURVE_COST * attrs.curve_stamina_cost_mult

    # Never own-goal kick!
    vx_std = bvx + dir_x * base_k
    vy_std = bvy + dir_y * base_k
    if bx < -pw + 260.0 and vx_std < -0.5:
        proj_y = by + (vy_std / min(vx_std, -0.1)) * (-pw - bx)
        if abs(proj_y) < gh + 32.0:
            return (_INPUT_NONE, 0)

    # 1. Late lead tempo-control corner-pin
    if state.tick > 8400 and state.my_score > state.opp_score and bx > 380.0 and abs(by) > 150.0:
        if dir_x > 0.15:
            return (_KICK_SOFT, 0)

    # Pre-filter opp GK & forward blockers
    gk_opp = None
    max_ox = -9999.0
    for o in opps:
        if o.x > max_ox:
            max_ox = o.x
            gk_opp = o
    gk_info = (gk_opp.x, gk_opp.y, gk_opp.vx, gk_opp.vy) if gk_opp is not None else None
    blockers: list[tuple[float, float, float, float]] = []
    opp_near_d2 = 999999.0
    for o in opps:
        d2 = (o.x - bx) ** 2 + (o.y - by) ** 2
        if d2 < opp_near_d2:
            opp_near_d2 = d2
        if o is not gk_opp and o.x > bx - 25.0:
            blockers.append((o.x, o.y, o.vx, o.vy))

    # 2. Shooting evaluation (only shoot when unsaveable / close rocket / rebound / bank!)
    best_score = -1e9
    best_bits = 0
    best_curve = 0
    best_gkm = -99.0

    if bx > 200.0 and dir_x > 0.25:
        # Fast straight POWER check first
        if s_ratio >= 0.36:
            imp_p = base_k * 1.30
            hits, gt, gy, mclr, gkm, bounced = _trace_shot_fast(
                bx, by, bvx + dir_x * imp_p, bvy + dir_y * imp_p, bomega * _CARRYOVER,
                blockers, gk_info, mem.opp_gk_fast, pw, ph, gh,
            )
            if hits and not bounced and mclr > 12.0 and gkm >= 1.5:
                return (_KICK_PWR, 0)

        tiers = (_TIER_PWR,) if s_ratio >= 0.42 else (_TIER_STD,)
        for tier in tiers:
            t_cost = _STAM_COSTS[tier]
            rem_stam = max(0.0, stam - t_cost)
            imp = base_k * _POWER_MULTS[tier]
            nvx = bvx + dir_x * imp
            nvy = bvy + dir_y * imp
            y_proj = by + (nvy / (nvx + 1e-6)) * (pw - bx) if nvx > 0.5 else 0.0
            for curve in _CURVE_CANDS:
                if y_proj > 175.0 and curve == 60:
                    continue
                if y_proj < -175.0 and curve == -60:
                    continue
                if curve == 0:
                    nomega = bomega * _CARRYOVER
                    c_cost = 0.0
                else:
                    req = abs(curve) * 0.01
                    aff = rem_stam / curve_eff_cost if curve_eff_cost > 1e-6 else 1.0
                    act = req if req < aff else aff
                    if act < 0.22:
                        continue
                    c_cost = act * curve_eff_cost
                    d_om = act * max_spin if curve > 0 else -act * max_spin
                    nomega = _clamp(bomega * _CARRYOVER + d_om, -1.0, 1.0)

                hits, gt, gy, mclr, gkm, bounced = _trace_shot_fast(
                    bx, by, nvx, nvy, nomega, blockers, gk_info, mem.opp_gk_fast, pw, ph, gh
                )
                if hits and mclr >= -1.0:
                    decep_bonus = 0.0
                    if curve != 0 and nvx > 1.0:
                        y_str = by + (nvy / nvx) * (pw - bx)
                        bend = abs(gy - y_str)
                        if bend >= 22.0:
                            decep_bonus = min(5.5, (bend - 14.0) * 0.16)
                    eff_gkm = gkm + decep_bonus
                    close_rocket = (bx > 430.0 and mclr > 0.0) or (bx > 500.0)
                    rebound_ok = rebound_ready and bx > 300.0 and eff_gkm >= -7.5
                    artillery_ok = (bx > 260.0 and eff_gkm >= -6.0 and (tier == _TIER_PWR or curve != 0))
                    good_shot = (eff_gkm >= -3.5) or (bounced and eff_gkm >= -4.5) or close_rocket or rebound_ok or artillery_ok
                    if not good_shot:
                        continue
                    sc = 35.0 + max(-8.0, min(eff_gkm, 18.0)) * 7.0 + min(mclr, 35.0) * 1.4 - (t_cost + c_cost) * 22.0
                    if curve != 0:
                        sc += 10.0 + decep_bonus * 2.0
                    if bounced:
                        sc += 18.0
                    if sc > best_score:
                        best_score = sc
                        best_bits = _TIER_BITS[tier]
                        best_curve = curve
                        best_gkm = eff_gkm
            if best_score > 36.0:
                break

    # Cross-box tap-in pass takes priority over tight shot unless shot is wide open!
    if cross_box_tapin and pass_target_slot != -1 and pass_target_slot != p.slot and not (best_score > 38.0 and best_gkm >= 2.0):
        tx_p, ty_p = pass_target_pt
        pdx, pdy = tx_p - bx, ty_p - by
        pd = math.hypot(pdx, pdy) + 1e-6
        align = (dir_x * pdx + dir_y * pdy) / pd
        if align > 0.78:
            c_bend = 0
            if s_ratio >= 0.48 and _lane_blocked(bx, by, tx_p, ty_p, blockers, 24.0) > 0.15:
                c_bend = -55 if by > ty_p else 55
            return (_KICK_MED if pd < 340.0 else _KICK_STD, c_bend)

    if best_score > 12.0:
        return (best_bits, best_curve)

    # 3. Progressive Pass / Cutback when aimed well at pass_target
    if pass_target_slot != -1 and pass_target_slot != p.slot and bx > -420.0:
        tx_p, ty_p = pass_target_pt
        pdx, pdy = tx_p - bx, ty_p - by
        pd = math.hypot(pdx, pdy) + 1e-6
        align = (dir_x * pdx + dir_y * pdy) / pd
        urgent = opp_near_d2 < 110.0 * 110.0
        if align > (0.72 if urgent else 0.80) and (urgent or pass_val > 0.95 or bx > 440.0):
            tier_bits = _KICK_MED if pd < 350.0 else _KICK_STD
            c_bend = 0
            if s_ratio >= 0.50 and _lane_blocked(bx, by, tx_p, ty_p, blockers, 24.0) > 0.16:
                c_bend = -55 if by > ty_p else 55
            return (tier_bits, c_bend)

    # 4. Hockey Dump-and-Chase Corner Carom when wide in attacking zone & no shot/pass
    if bx > 260.0 and abs(by) > 105.0 and dir_x > 0.18 and (opp_near_d2 < 145.0 * 145.0 or bx > 520.0):
        carom_curve = -100 if by < 0.0 else 100
        tier = _TIER_STD if s_ratio >= 0.42 else _TIER_MED
        imp = base_k * _POWER_MULTS[tier]
        rem_stam = max(0.0, stam - _STAM_COSTS[tier])
        aff = rem_stam / curve_eff_cost if curve_eff_cost > 1e-6 else 1.0
        act = min(1.0, aff)
        if act >= 0.35:
            d_om = act * max_spin if carom_curve > 0 else -act * max_spin
            nomega = _clamp(bomega * _CARRYOVER + d_om, -1.0, 1.0)
            csc = _trace_corner_carom(
                bx, by, bvx + dir_x * imp, bvy + dir_y * imp, nomega,
                state.my_players, blockers, pw, ph, gh,
            )
            if csc > -30.0:
                return (_TIER_BITS[tier], carom_curve)

    # 5. Defensive danger clearance (our half under threat)
    if in_def_danger and vx_std > 0.90:
        if opp_near_d2 < 85.0 * 85.0 and s_ratio >= 0.65 and dir_x > 0.35:
            return (_KICK_PWR, 0)
        return (_KICK_STD, 0)

    # 6. Midfield flank progression when pressed (< 88u in bx < 280), or box scrum relief (< 50u)
    if dir_x > 0.25:
        if bx < 280.0 and opp_near_d2 < 88.0 * 88.0:
            return (_KICK_STD if bx < 100.0 else _KICK_MED, 0)
        if opp_near_d2 < 50.0 * 50.0 and bvx * bvx + bvy * bvy < 1.5:
            return (_KICK_MED, 0)

    return (_INPUT_NONE, 0)


def step(state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height

    mid = state.match_id
    mem = _MEMS.get(mid)
    if mem is None:
        mem = MatchMem()
        _MEMS[mid] = mem

    inputs = [_INPUT_NONE] * cfg.team_size
    curves = [0] * cfg.team_size

    if state.is_finished or state.is_goal_scored:
        mem.last_phase = state.phase
        return (inputs, curves)

    ball = state.ball
    bx, by, bvx, bvy, bomega = ball.x, ball.y, ball.vx, ball.vy, ball.omega
    my_players = state.my_players
    opp_players = state.opp_players

    # 1. Live fog_of_stats scouting & turnover tracker
    if mem.last_tick >= 0 and state.is_playing:
        dvx = bvx - mem.prev_bvx
        dvy = bvy - mem.prev_bvy
        dv_sq = dvx * dvx + dvy * dvy
        if dv_sq > 9.0:
            best_t = -1
            best_d2 = 9999.0
            for p in state.all_players:
                d2 = (p.x - bx) ** 2 + (p.y - by) ** 2
                if d2 < best_d2:
                    best_d2 = d2
                    best_t = 0 if p.is_mine else 1
            if best_d2 < 3600.0:
                if mem.last_touch_team == 0 and best_t == 1:
                    mem.turnover_tick = state.tick
                mem.last_touch_team = best_t
                if best_t == 1 and bx > pw - 220.0 and dv_sq > 38.0:
                    mem.opp_gk_cannon = True

        gk_opp_s = max(opp_players, key=lambda o: o.x)
        if math.hypot(gk_opp_s.vx, gk_opp_s.vy) > 3.95:
            mem.opp_gk_fast = True

    if mem.last_phase != state.phase and (state.is_our_kickoff or state.is_opp_kickoff):
        mem.kickoff_variant = (mem.kickoff_variant + 1) % 3

    mem.last_tick = state.tick
    mem.last_phase = state.phase
    mem.prev_bvx = bvx
    mem.prev_bvy = bvy

    # 2. Kickoffs
    if state.is_our_kickoff:
        p0 = my_players[0]
        inputs[0] = _steer_fast(p0.x, p0.y, p0.vx, p0.vy, -pw + 25.0, 0.0, 144.0, 0.45, False)
        p1 = my_players[1]
        inputs[1] = _steer_fast(p1.x, p1.y, p1.vx, p1.vy, -245.0, 0.0, 100.0, 0.40, False)
        p2 = my_players[2]
        inputs[2] = _steer_fast(p2.x, p2.y, p2.vx, p2.vy, -110.0, 48.0, 100.0, 0.40, False)
        p4 = my_players[4]
        inputs[4] = _steer_fast(p4.x, p4.y, p4.vx, p4.vy, -45.0, 170.0, 100.0, 0.40, False)

        p3 = my_players[3]
        ko_off_y = 6.0 if mem.kickoff_variant == 0 else (-6.0 if mem.kickoff_variant == 1 else 0.0)
        ko_dist = math.hypot(bx - p3.x, by - p3.y)
        ko_move = _steer_fast(p3.x, p3.y, p3.vx, p3.vy, bx - 22.0, by + ko_off_y, 4.0, 0.0, ko_dist > 135.0)
        if sdk.can_kick(p3.x, p3.y, bx, by, kick_cooldown=p3.kick_cooldown) and (bx - p3.x) > 19.0:
            dy_ko = by - p3.y
            if mem.kickoff_variant == 0:
                inputs[3] = ko_move | _KICK_STD
                curves[3] = -80 if dy_ko >= 0.0 else 80
            elif mem.kickoff_variant == 1:
                inputs[3] = ko_move | _KICK_STD
                curves[3] = 80 if dy_ko >= 0.0 else -80
            else:
                inputs[3] = ko_move | _KICK_MED
                curves[3] = -50 if dy_ko >= 0.0 else 50
        else:
            inputs[3] = ko_move
        return (inputs, curves)

    if state.is_opp_kickoff:
        targets = (
            (-pw + 25.0, 0.0),
            (-310.0, 0.0),
            (-190.0, 0.0),
            (-130.0, -58.0),
            (-130.0, 58.0),
        )
        for i in range(5):
            p = my_players[i]
            tx, ty = targets[i]
            inputs[i] = _steer_fast(p.x, p.y, p.vx, p.vy, tx, ty, 144.0, 0.45, False)
        return (inputs, curves)

    # 3. Fast 64-tick Ball Trajectory & Intercept Table
    _, shot_t, shot_cross_y = _predict_ball_fast(bx, by, bvx, bvy, bomega, pw, ph, gh)

    opp_list = [(o.x, o.y, o.vx, o.vy) for o in opp_players]
    opp_gk = max(opp_list, key=lambda o: o[0])
    best_opp_tti = 999
    opp_ball_dist_sq = 999999.0
    pb_ox = _clamp(bx + bvx * 4.0, -pw + 14.0, pw - 14.0)
    pb_oy = _clamp(by + bvy * 4.0, -ph + 14.0, ph - 14.0)
    for ox, oy, ovx, ovy in opp_list:
        d2 = (ox - bx) ** 2 + (oy - by) ** 2
        if d2 < opp_ball_dist_sq:
            opp_ball_dist_sq = d2
        otti = _tti_point_o1(ox, oy, ovx, ovy, pb_ox, pb_oy, 0.125, cap=75)
        if otti < best_opp_tti:
            best_opp_tti = otti
    opp_ball_dist = math.sqrt(opp_ball_dist_sq)

    mate_ttis = [None] * 5
    best_out_tti = 999
    ball_fast = (bvx * bvx + bvy * bvy > 0.36)
    for idx in range(5):
        mp = my_players[idx]
        ma = _OWN_ATTRS[idx]
        eff_acc = ma.cruise_accel * (0.65 + 0.35 * mp.stamina_ratio)
        if ball_fast and idx >= 2:
            mt = _tti_traj(mp.x, mp.y, mp.vx, mp.vy, eff_acc, 25.0)
        else:
            t_o1 = _tti_point_o1(mp.x, mp.y, mp.vx, mp.vy, pb_ox, pb_oy, eff_acc, cap=75)
            mt = (t_o1, pb_ox, pb_oy, bvx, bvy)
        mate_ttis[idx] = mt
        if idx != 0 and mt[0] < best_out_tti:
            best_out_tti = mt[0]

    # Pick Wave 1 (best primary), Wave 2, Wave 3 among slots {2, 3, 4}
    scores_w1 = []
    for idx in (2, 3, 4):
        mp = my_players[idx]
        tti_v = mate_ttis[idx][0]
        scores_w1.append((tti_v - 8.0 * mp.stamina_ratio, idx))
    scores_w1.sort()
    w1_idx = scores_w1[0][1]
    rem_a, rem_b = scores_w1[1][1], scores_w1[2][1]
    if mate_ttis[rem_a][0] <= mate_ttis[rem_b][0]:
        w2_idx, w3_idx = rem_a, rem_b
    else:
        w2_idx, w3_idx = rem_b, rem_a

    p1_tti, ix, iy, ivx, ivy = mate_ttis[w1_idx]
    we_have_control = (p1_tti <= best_opp_tti + 2) and (shot_t <= 0) and not (bx < -100.0 and bvx < -2.0)
    att_support = we_have_control or (bx > 360.0 and p1_tti <= best_opp_tti + 12 and bvx > -3.0 and shot_t <= 0)
    gegenpress_active = (state.tick - mem.turnover_tick) <= 45

    # 4. Precompute Pass / Cutback Finder for Primary Carrier
    in_attack_corner = (bx > pw - 235.0) and (abs(by) > gh + 18.0)
    box_poachers = 0
    for idx in (2, 3, 4):
        if idx != w1_idx and my_players[idx].x > 440.0 and abs(my_players[idx].y) < 160.0:
            box_poachers += 1
    rebound_ready = (box_poachers >= 1) and (bx > 360.0)

    pass_target_slot = -1
    pass_target_pt = (pw, 0.0)
    best_pass_val = 0.0
    cross_box_tapin = False

    if bx > -pw * 0.70:
        for idx in (1, 2, 3, 4):
            if idx == w1_idx:
                continue
            mp = my_players[idx]
            min_dx = -280.0 if in_attack_corner else (-90.0 if bx > 480.0 else (20.0 if bx > 200.0 else 55.0))
            if mp.x < bx + min_dx:
                continue
            rdist = math.hypot(mp.x - bx, mp.y - by)
            if rdist < 85.0 or rdist > 600.0:
                continue
            t_lead = _clamp(rdist / 5.2, 3.0, 14.0)
            lx = _clamp(mp.x + mp.vx * t_lead, -pw + 50.0, pw - 35.0)
            ly = _clamp(mp.y + mp.vy * t_lead, -ph + 35.0, ph - 35.0)
            blk = _lane_blocked(bx, by, lx, ly, opp_list, 22.0)
            if blk >= 0.58:
                continue
            recv_space = min((math.hypot(ox - lx, oy - ly) for ox, oy, _, _ in opp_list), default=300.0)
            val = (lx - bx) * 0.011 - blk * 2.2 + min(recv_space, 140.0) * 0.010
            if recv_space > 95.0 and blk < 0.18:
                val += 0.35
            is_tapin = False
            if in_attack_corner and lx > pw - 270.0 and abs(ly) < gh + 40.0:
                val += 4.5
                is_tapin = True
            elif lx > 360.0 and abs(ly) < gh + 35.0 and abs(ly - opp_gk[1]) > 55.0:
                val += 3.8
                is_tapin = True
            elif bx > 450.0 and abs(by) > 95.0 and lx > 360.0 and abs(ly) < 75.0:
                val += 3.2
                is_tapin = True
            if val > best_pass_val:
                best_pass_val = val
                pass_target_slot = idx
                pass_target_pt = (lx, ly)
                cross_box_tapin = is_tapin

    # 5. Slot 0: Portero (GK) with Curved Goal-Line Clamp & Angle-Bisector
    gk = my_players[0]
    gk_attrs = _OWN_ATTRS[0]
    gk_ratio = gk.stamina_ratio
    gk_tti, gk_ix, gk_iy, _, _ = mate_ttis[0]
    gk_kb = 0
    if sdk.can_kick(gk.x, gk.y, bx, by, kick_cooldown=gk.kick_cooldown):
        gdx, gdy = bx - gk.x, by - gk.y
        if gdx > 0.15 * abs(gdy):
            if opp_ball_dist < 68.0 and gk_ratio >= 0.78:
                gk_kb = _KICK_PWR
            else:
                gk_kb = _KICK_STD

    if gk.x < -pw - 2.0 and abs(gk.y) > gh - 4.0:
        # Behind-net escape: steer +X around goalpost first, never diagonally into back of net!
        esc_y = (gh + 26.0) if gk.y >= 0.0 else -(gh + 26.0)
        gk_move = _steer_fast(gk.x, gk.y, gk.vx, gk.vy, -pw + 30.0, esc_y, 9.0, 0.0, gk_ratio > 0.35)
    elif shot_t > 0:
        # Prioritize pure vertical goal-line dive on fast/close shots (shot_t <= 22)
        gk_acc_scale = (gk_attrs.cruise_accel * gk_attrs.sprint_mult * (0.65 + 0.35 * gk_ratio)) * 10.0
        save_t = shot_t
        if shot_t > 22:
            for tt in range(4, shot_t + 1, 3):
                tx_tt, ty_tt = _TX[tt], _TY[tt]
                if tx_tt > -pw + 42.0 or abs(ty_tt) > gh - 12.0:
                    continue
                df = _DRIFT[tt]
                ex = tx_tt - (gk.x + gk.vx * df)
                ey = ty_tt - (gk.y + gk.vy * df)
                r_gk = _REACH_BASE[tt] * gk_acc_scale + 22.0
                if ex * ex + ey * ey <= r_gk * r_gk:
                    save_t = tt
                    break
        sx, sy = _TX[save_t], _TY[save_t]
        if sx > -pw + 42.0 or abs(sy) > gh - 10.0:
            sx = _clamp(_TX[shot_t], -pw + 18.0, -pw + 26.0)
            sy = _clamp(shot_cross_y, -gh + 20.0, gh - 20.0)
        else:
            sx = _clamp(sx, -pw + 18.0, -pw + 42.0)
            sy = _clamp(sy, -gh + 20.0, gh - 20.0)
        sp_gk = gk_ratio > 0.30 and shot_t <= 36 and abs(gk.y - sy) > 10.0
        gk_move = _steer_fast(gk.x, gk.y, gk.vx, gk.vy, sx, sy, 9.0, 0.0, sp_gk)
    elif bx < -pw + 155.0 and abs(by) < gh - 15.0:
        # Only sweep strictly INSIDE the goalposts (never chase outside ±90u!)
        goal_side_out_tti = 999
        for idx in (1, 2, 3, 4):
            mp = my_players[idx]
            if mp.x < bx + 10.0 and mate_ttis[idx][0] < goal_side_out_tti:
                goal_side_out_tti = mate_ttis[idx][0]
        if gk_tti <= best_opp_tti + 1 and gk_tti <= goal_side_out_tti:
            if gk.x > bx + 2.0:
                tx_g = _clamp(bx - 18.0, -pw + 14.0, -pw + 60.0)
                ty_g = _clamp(by + (20.0 if gk.y >= by else -20.0), -gh + 20.0, gh - 20.0)
            else:
                tx_g = _clamp(gk_ix - 12.0, -pw + 16.0, -pw + 68.0)
                ty_g = _clamp(gk_iy, -gh + 20.0, gh - 20.0)
            gk_move = _steer_fast(gk.x, gk.y, gk.vx, gk.vy, tx_g, ty_g, 9.0, 0.0, gk_ratio > 0.50 and opp_ball_dist < 130.0)
        else:
            tx_g = -pw + 23.0
            ty_g = _clamp(by * 0.50, -72.0, 72.0)
            gk_move = _steer_fast(gk.x, gk.y, gk.vx, gk.vy, tx_g, ty_g, 25.0, 0.30, False)
    else:
        # Goal-angle positioning: cover near post inside box (±72u), compact central bisector when outside
        tx_g = -pw + 23.0
        if bx < -pw + 240.0:
            ty_g = _clamp(by * 0.50, -72.0, 72.0)
            dead_g = 25.0
        else:
            ty_g = _clamp(by * 0.34, -56.0, 56.0)
            dead_g = 169.0 if bx > 0.0 else 49.0
        sp_pos = bx < -pw + 190.0 and gk_ratio > 0.72 and abs(gk.y - ty_g) > 42.0
        gk_move = _steer_fast(gk.x, gk.y, gk.vx, gk.vy, tx_g, ty_g, dead_g, 0.40, sp_pos)
    inputs[0] = gk_move | gk_kb

    # 6. Slot 1: Titan Fixo (Rest-Defense & Contain Anchor)
    fixo = my_players[1]
    fixo_attrs = _OWN_ATTRS[1]
    fixo_ratio = fixo.stamina_ratio
    fixo_tti = mate_ttis[1][0]
    fixo_kb = 0
    in_def_danger = (bx < -pw * 0.40) and (best_opp_tti <= p1_tti + 8)
    if sdk.can_kick(fixo.x, fixo.y, bx, by, kick_cooldown=fixo.kick_cooldown):
        fixo_kb, curves[1] = _evaluate_kick(
            fixo, fixo_attrs, state, mem, True, False, pass_target_slot, pass_target_pt, best_pass_val, False, pw, ph, gh
        )

    if state.tick > 8400 and state.my_score > state.opp_score:
        fixo_max_x = -50.0
    elif mem.opp_gk_cannon:
        fixo_max_x = 25.0
    elif state.my_score < state.opp_score and state.tick > 7200:
        fixo_max_x = 72.0
    else:
        fixo_max_x = 40.0

    deepest_ox = 999.0
    deepest_oy = 0.0
    for ox, oy, _, _ in opp_list:
        if ox < deepest_ox:
            deepest_ox = ox
            deepest_oy = oy

    # Step up to tackle inside our box if Fixo is closest goal-side defender (or W1 is stuck behind ball!)
    w1_behind = my_players[w1_idx].x > bx + 15.0
    if bx < -280.0 and abs(by) < gh + 55.0 and (fixo_tti <= best_out_tti + 1 or w1_behind) and bx > -pw + 85.0 and fixo.x < bx + 10.0:
        fix_tx = _clamp(mate_ttis[1][1] - 12.0, -pw + 60.0, -140.0)
        fix_ty = mate_ttis[1][2]
        sp_f = fixo_ratio > 0.50 and (shot_t > 0 or bx < -420.0)
        fixo_move = _steer_fast(fixo.x, fixo.y, fixo.vx, fixo.vy, fix_tx, fix_ty, 9.0, 0.0, sp_f)
    else:
        if bx < -280.0 and abs(by) > gh + 10.0:
            # Guard central slot & front post against cutbacks (stay central, don't screen GK!)
            desired_x = -pw + 135.0
            desired_y = _clamp(by * 0.32, -68.0, 68.0)
            dead_f = 64.0
        else:
            desired_x = _clamp(bx - 135.0, -pw + 125.0, fixo_max_x)
            desired_y = _clamp(by * 0.38, -110.0, 110.0)
            if deepest_ox < bx - 35.0 and deepest_ox < 120.0:
                desired_x = min(desired_x, max(-pw + 120.0, deepest_ox - 35.0))
                desired_y = 0.55 * desired_y + 0.45 * _clamp(deepest_oy, -120.0, 120.0)
            dead_f = 196.0 if (bx > -200.0 or fixo_ratio < 0.80) else 100.0
        sp_f = fixo_ratio > 0.62 and fixo.x > desired_x + 65.0 and bx < -80.0 and deepest_ox < fixo.x - 5.0
        fixo_move = _steer_fast(fixo.x, fixo.y, fixo.vx, fixo.vy, desired_x, desired_y, dead_f, 0.30, sp_f)
    inputs[1] = fixo_move | fixo_kb

    # 7. Wave 1 (w1_idx): Velocity-Compensated Interception, Half-Space Drag & Finishing
    p1 = my_players[w1_idx]
    a1 = _OWN_ATTRS[w1_idx]
    r1 = p1.stamina_ratio
    kb1 = 0
    if sdk.can_kick(p1.x, p1.y, bx, by, kick_cooldown=p1.kick_cooldown):
        kb1, curves[w1_idx] = _evaluate_kick(
            p1, a1, state, mem, in_def_danger, rebound_ready,
            pass_target_slot, pass_target_pt, best_pass_val, cross_box_tapin, pw, ph, gh,
        )

    # Determine strategic aim point for Wave 1 approach vector
    if in_def_danger:
        if pass_target_slot != -1 and pass_target_pt[0] > bx + 85.0:
            aim_x, aim_y = pass_target_pt
        else:
            aim_x = bx + 420.0
            flank = 1.0 if by >= 0.0 else -1.0
            if abs(by) < 40.0:
                top_c = sum(1 for ox, oy, _, _ in opp_list if ox < 100.0 and oy < 0.0)
                bot_c = sum(1 for ox, oy, _, _ in opp_list if ox < 100.0 and oy >= 0.0)
                flank = -1.0 if top_c <= bot_c else 1.0
            aim_y = _clamp(flank * max(abs(by) * 1.15, 195.0), -ph + 42.0, ph - 42.0)
    elif in_attack_corner:
        if pass_target_slot != -1:
            aim_x, aim_y = pass_target_pt
        else:
            aim_x, aim_y = pw - 135.0, (-28.0 if by > 0.0 else 28.0)
    elif cross_box_tapin and pass_target_slot != -1:
        aim_x, aim_y = pass_target_pt
    elif bx > 140.0:
        # Pick open goal corner or half-space drag if central lane is blocked
        cy_top, cy_bot = -74.0, 74.0
        blk_top = _lane_blocked(ix, iy, pw, cy_top, opp_list, 22.0)
        blk_bot = _lane_blocked(ix, iy, pw, cy_bot, opp_list, 22.0)
        best_cy = cy_top if (blk_top - abs(cy_top - opp_gk[1]) * 0.002) <= (blk_bot - abs(cy_bot - opp_gk[1]) * 0.002) else cy_bot
        best_blk = min(blk_top, blk_bot)
        if best_blk > 0.35 and opp_ball_dist > 68.0 and bx < 490.0:
            # Drag into ±85 half-space shooting pocket (not out to ±300 sideline!)
            hs_top = _lane_blocked(ix, iy, min(pw - 130.0, ix + 190.0), -85.0, opp_list, 24.0)
            hs_bot = _lane_blocked(ix, iy, min(pw - 130.0, ix + 190.0), 85.0, opp_list, 24.0)
            aim_x = min(pw - 110.0, ix + 210.0)
            aim_y = -85.0 if hs_top <= hs_bot else 85.0
        else:
            aim_x, aim_y = pw, best_cy
            # Bank-shot mirror if wide and blocked, else banana-approach offset
            if best_blk > 0.45 and bx > 200.0 and abs(by) > 95.0:
                aim_y = (-2.0 * (ph - _BALL_R) - best_cy * 0.6) if by < 0.0 else (2.0 * (ph - _BALL_R) - best_cy * 0.6)
            elif best_blk > 0.14 and bx < 520.0:
                aim_y = best_cy + (30.0 if best_cy <= 0.0 else -30.0)
    elif pass_target_slot != -1 and opp_ball_dist < 135.0:
        aim_x, aim_y = pass_target_pt
    elif opp_ball_dist < 120.0 and bx < 140.0:
        # Under pressure in midfield without open pass -> drive into open flank!
        top_c = sum(1 for ox, oy, _, _ in opp_list if ox > bx - 20.0 and oy < 0.0)
        bot_c = sum(1 for ox, oy, _, _ in opp_list if ox > bx - 20.0 and oy >= 0.0)
        aim_x, aim_y = bx + 320.0, (-185.0 if top_c <= bot_c else 185.0)
    else:
        aim_x, aim_y = pw, (-50.0 if opp_gk[1] > 0.0 else 50.0)

    gx = aim_x - ix
    gy = aim_y - iy
    glen = math.hypot(gx, gy) + 1e-6
    aim_nx, aim_ny = gx / glen, gy / glen

    # Velocity-compensated strike vector (subtract ball velocity along aim!)
    k_est = a1.max_kick_strength
    sx_v = aim_nx * k_est - ivx * 0.65
    sy_v = aim_ny * k_est - ivy * 0.65
    slen = math.hypot(sx_v, sy_v) + 1e-6
    strike_nx, strike_ny = sx_v / slen, sy_v / slen

    behind = (ix - p1.x) * strike_nx + (iy - p1.y) * strike_ny
    perp_err = abs((p1.x - ix) * (-strike_ny) + (p1.y - iy) * strike_nx)
    dist_b = math.hypot(bx - p1.x, by - p1.y)
    if not we_have_control and bx < 80.0:
        # Defensive pressing: close down carrier directly without wide non-touching orbit!
        if p1.x <= bx + 4.0:
            tx1, ty1 = _clamp(ix - 8.0, -pw + 20.0, pw - 20.0), _clamp(iy, -ph + 18.0, ph - 18.0)
        else:
            # Chasing from behind: sprint straight into goal-side blocking lane!
            tx1 = _clamp(ix - 28.0, -pw + 35.0, pw - 25.0)
            ty1 = _clamp(iy * 0.85, -ph + 20.0, ph - 20.0)
    elif behind > -4.0:
        if perp_err < 16.0 and dist_b < 88.0:
            tx1, ty1 = ix + strike_nx * 7.0, iy + strike_ny * 7.0
        else:
            tx1, ty1 = ix - strike_nx * 20.0, iy - strike_ny * 20.0
    else:
        # Orbit cleanly around ball without touching it backward!
        side = -1.0 if p1.y < iy else 1.0
        if abs(p1.y - iy) < 8.0:
            side = -1.0 if iy > 0.0 else 1.0
        tx1 = _clamp(ix - strike_nx * 30.0 - strike_ny * (side * 42.0), -pw + 18.0, pw - 18.0)
        ty1 = _clamp(iy - strike_ny * 30.0 + strike_nx * (side * 42.0), -ph + 18.0, ph - 18.0)

    race_close = abs(p1_tti - best_opp_tti) <= 7 and p1_tti <= 36
    breakaway = we_have_control and bx > 140.0 and best_opp_tti > p1_tti + 4
    sp1 = False
    if dist_b > 34.0 and r1 > 0.68:
        if (gegenpress_active and dist_b < 130.0) or race_close or breakaway:
            sp1 = True
        elif not we_have_control and bx < -140.0 and dist_b < 185.0:
            # Close down uncontested dribblers in danger zone without burning stamina!
            sp1 = True
    inputs[w1_idx] = _steer_fast(p1.x, p1.y, p1.vx, p1.vy, tx1, ty1, 4.0, 0.0, sp1) | kb1

    # 8. Wave 2 (w2_idx): Half-Space Passing Triangle / Box-Edge Cover
    p2 = my_players[w2_idx]
    a2 = _OWN_ATTRS[w2_idx]
    r2 = p2.stamina_ratio
    kb2 = 0
    if sdk.can_kick(p2.x, p2.y, bx, by, kick_cooldown=p2.kick_cooldown):
        kb2, curves[w2_idx] = _evaluate_kick(
            p2, a2, state, mem, in_def_danger, rebound_ready,
            pass_target_slot, pass_target_pt, best_pass_val, cross_box_tapin, pw, ph, gh,
        )
    if att_support:
        if abs(by) > 90.0:
            min_x2 = 280.0 if bx > 320.0 else -60.0
            tx2 = _clamp(bx - 65.0 if bx > 500.0 else bx + 20.0, min_x2, pw - 150.0)
            ty2 = -22.0 if by > 0.0 else 22.0
        else:
            min_x2 = 260.0 if bx > 320.0 else -80.0
            tx2 = _clamp(bx + 55.0, min_x2, pw - 165.0)
            ty2 = 130.0 if by >= 0.0 else -130.0
        sp2 = (bx > 320.0 and r2 > 0.78 and math.hypot(p2.x - tx2, p2.y - ty2) > 160.0)
        dead2 = 256.0 if r2 < 0.78 else 121.0
    else:
        if bx < -120.0:
            # Guard top-of-box central shooting lane & cutbacks
            tx2 = _clamp(bx + 90.0, -pw + 175.0, -180.0)
            ty2 = _clamp(by * 0.32, -62.0, 62.0)
        else:
            tx2 = _clamp(bx - 65.0, -pw + 185.0, 260.0)
            ty2 = _clamp(by * 0.42, -125.0, 125.0)
        sp2 = (bx < -280.0 and r2 > 0.72 and math.hypot(p2.x - tx2, p2.y - ty2) > 135.0)
        dead2 = 324.0 if r2 < 0.80 else 144.0
    inputs[w2_idx] = _steer_fast(p2.x, p2.y, p2.vx, p2.vy, tx2, ty2, dead2, 0.25, sp2) | kb2

    # 9. Wave 3 (w3_idx): Far-Post Segundo Palo Poacher / Compact Cover
    p3 = my_players[w3_idx]
    a3 = _OWN_ATTRS[w3_idx]
    r3 = p3.stamina_ratio
    kb3 = 0
    if sdk.can_kick(p3.x, p3.y, bx, by, kick_cooldown=p3.kick_cooldown):
        kb3, curves[w3_idx] = _evaluate_kick(
            p3, a3, state, mem, in_def_danger, rebound_ready,
            pass_target_slot, pass_target_pt, best_pass_val, cross_box_tapin, pw, ph, gh,
        )
    if att_support:
        min_x3 = 340.0 if bx > 320.0 else 90.0
        tx3 = _clamp(bx + 130.0, min_x3, pw - 95.0)
        if abs(by) > 35.0:
            ty3 = -88.0 if by > 0.0 else 88.0
        else:
            ty3 = -108.0 if p3.y < 0.0 else 108.0
        dead3 = 324.0 if r3 < 0.78 else 144.0
    else:
        tx3 = _clamp(bx - 125.0, -pw + 215.0, 110.0)
        ty3 = _clamp(-by * 0.30, -90.0, 90.0)
        dead3 = 400.0 if r3 < 0.80 else 169.0
    sp3 = (
        (bx > 360.0 and att_support and r3 > 0.78 and math.hypot(p3.x - tx3, p3.y - ty3) > 155.0)
        or (not att_support and bx < -260.0 and p3.x > bx + 80.0 and r3 > 0.72)
    )
    inputs[w3_idx] = _steer_fast(p3.x, p3.y, p3.vx, p3.vy, tx3, ty3, dead3, 0.25, sp3) | kb3

    return (inputs, curves)


def reset_fn(match_ids: list[int], cfg: sdk.InitConfig) -> None:
    for mid in match_ids:
        _MEMS[mid] = MatchMem()


if __name__ == "__main__":
    sdk.run_bot(TEAM_NAME, ROSTER, step, reset_fn=reset_fn)
