"""TorreCatenaFC — Tournament v7 Head Coach submission for team_09.

Built from scratch on top of `bots/tournament_v7/haxball_sdk.py`.
Synthesizes four tactical schools:
  1. Tempo Control & Fatigue-Exploit Possession (Golden Stamina Band, active-rest
     parking, 4-tier kick economy + Mourinho corner-pins, fatigued-flank targeting)
  2. Direct Verticality & Cannon-GK Twin-Tower (7.20 Cannon-GK vertical outlets,
     2-touch Pivot layoffs + Third-Man runs, dual-zone rebound crashing)
  3. Low-Block Catenaccio & Counter-Trap (1-2-1 Diamond shell, curved-crossing
     GK clamp, shot-line screening Fixo + full-box Ala pressing, corner dig-outs)
  4. Set-Piece Kickoff & Dead-Ball Specialist (3-play aligned non-colliding kickoff
     routines + Anti-Kickoff Wall)
  + Calibrated opp_gk_spd_scale (1.24x) edge-of-box POWER/Trivela finishing,
    O(1) PD steering, carry-to-rocket, Ala one-timers, and anti-clumping.
"""

from __future__ import annotations

import gc
import math
import sys
from pathlib import Path
from typing import Sequence

_V7_DIR = Path(__file__).resolve().parent.parent
if str(_V7_DIR) not in sys.path:
    sys.path.insert(0, str(_V7_DIR))

import haxball_sdk as sdk  # noqa: E402

TEAM_NAME = "TorreCatenaFC"

# Roster R_C_MidSeason (Cannon-GK + 1.10-Stam Fixo + Curved Cannon Pivot + 4.35-Sprint Alas)
ROSTER: list[dict[str, float]] = [
    {"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -1.00, "regen": -0.84, "finesse": -1.00},
    {"cruise": 1.00, "sprint": -0.40, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -1.00},
    {"cruise": 1.00, "sprint": 0.44, "kick": 1.00, "stamina": -0.84, "regen": -1.00, "finesse": -0.60},
    {"cruise": 1.00, "sprint": 0.40, "kick": 0.60, "stamina": 0.00, "regen": -1.00, "finesse": -1.00},
    {"cruise": 1.00, "sprint": 0.40, "kick": 0.60, "stamina": 0.00, "regen": -1.00, "finesse": -1.00},
]

_INPUT_NONE = sdk.INPUT_NONE
_INPUT_UP = sdk.INPUT_UP
_INPUT_DOWN = sdk.INPUT_DOWN
_INPUT_LEFT = sdk.INPUT_LEFT
_INPUT_RIGHT = sdk.INPUT_RIGHT
_INPUT_KICK = sdk.INPUT_KICK
_INPUT_SPRINT = sdk.INPUT_SPRINT
_KICK_POWER_SHIFT = sdk.KICK_POWER_SHIFT

_TIER_STD = sdk.KICK_TIER_STANDARD
_TIER_SOFT = sdk.KICK_TIER_SOFT
_TIER_MED = sdk.KICK_TIER_MEDIUM
_TIER_PWR = sdk.KICK_TIER_POWER

_POWER_MULTS = sdk.KICK_POWER_MULTS
_STAM_COSTS = sdk.KICK_STAMINA_COSTS
_PLAYER_RADIUS = sdk.PLAYER_RADIUS
_BALL_RADIUS = sdk.BALL_RADIUS
_KICK_MARGIN = sdk.KICK_MARGIN
_MAX_KICK_DIST = _PLAYER_RADIUS + _BALL_RADIUS + _KICK_MARGIN
_DAMPING = sdk.PLAYER_DAMPING
_BALL_DAMPING = sdk.BALL_DAMPING
_TAN22_5 = 0.41421356237309503
_MAGNUS_COEF = sdk.MAGNUS_COEF
_SPIN_DAMP = sdk.SPIN_DAMPING
_SPIN_CARRY = sdk.KICK_SPIN_CARRYOVER
_MAX_CURVE_COST = sdk.MAX_CURVE_STAMINA_COST
_MIN_FATIGUE_KICK = sdk.MIN_FATIGUE_KICK_MULT
_BALL_INV_MASS = sdk.BALL_INV_MASS

_hypot = math.hypot
_sqrt = math.sqrt

_GOAL_YS = (0.0, -78.0, 78.0, -52.0, 52.0)
_CURVE_CANDS = (0, -60, 60, -100, 100)


# Precompute exact lateral reach table for a 1.24x-scaled GK starting from rest (0..=64 ticks)
def _build_gk_reach(accel: float = 0.124, max_ticks: int = 64) -> tuple[float, ...]:
    table = [0.0] * (max_ticks + 1)
    pos = 0.0
    vel = 0.0
    for t in range(1, max_ticks + 1):
        vel = (vel + accel) * _DAMPING
        pos += vel
        table[t] = pos
    return tuple(table)


_GK_REACH = _build_gk_reach(0.124, 64)


class _MatchMem:
    """Preallocated per-match tactical memory (zero per-tick allocations)."""

    __slots__ = (
        "gk_slot",
        "fixo_slot",
        "prim_slot",
        "in_transition_ticks",
        "rebound_hunt_ticks",
        "post_kickoff_ticks",
        "camp_ticks",
        "last_pass_tick",
        "last_pass_to",
        "last_pass_from",
        "prev_our_ctrl",
        "prev_bvx",
        "prev_bvy",
        "opp_gk_avg_x",
        "opp_gk_samples",
        "kickoff_play",
        "was_kickoff",
        "inputs",
        "curves",
    )

    def __init__(self) -> None:
        self.gk_slot = 0
        self.fixo_slot = 1
        self.prim_slot = 2
        self.in_transition_ticks = 0
        self.rebound_hunt_ticks = 0
        self.post_kickoff_ticks = 0
        self.camp_ticks = 0
        self.last_pass_tick = -999
        self.last_pass_to = -1
        self.last_pass_from = -1
        self.prev_our_ctrl = False
        self.prev_bvx = 0.0
        self.prev_bvy = 0.0
        self.opp_gk_avg_x = 695.0
        self.opp_gk_samples = 0
        self.kickoff_play = 0
        self.was_kickoff = False
        self.inputs = [0, 0, 0, 0, 0]
        self.curves = [0, 0, 0, 0, 0]

    def reset(self) -> None:
        self.gk_slot = 0
        self.fixo_slot = 1
        self.prim_slot = 2
        self.in_transition_ticks = 0
        self.rebound_hunt_ticks = 0
        self.post_kickoff_ticks = 0
        self.camp_ticks = 0
        self.last_pass_tick = -999
        self.last_pass_to = -1
        self.last_pass_from = -1
        self.prev_our_ctrl = False
        self.prev_bvx = 0.0
        self.prev_bvy = 0.0
        self.opp_gk_avg_x = 695.0
        self.opp_gk_samples = 0
        self.kickoff_play = 0
        self.was_kickoff = False


_MEMS: dict[int, _MatchMem] = {}
_PRED: sdk.BallPredictor | None = None
_OWN_ATTRS: list[sdk.PlayerAttributes | None] = [None, None, None, None, None]


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _steer_pd(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    arrive_tau: float,
    max_spd: float,
    idle_deadband: float,
    sprint: bool,
) -> int:
    """O(1) physics-exact PD velocity-matching 8-way controller with active-rest."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    v2 = pvx * pvx + pvy * pvy
    if idle_deadband > 0.0:
        if d2 <= idle_deadband * idle_deadband and v2 <= 1.21:
            return _INPUT_NONE
    elif d2 <= 1.69 and v2 <= 0.025:
        return _INPUT_NONE

    d = _sqrt(d2)
    spd = d / arrive_tau
    if spd > max_spd:
        spd = max_spd
    if d > 1e-6:
        inv = spd / d
        vdx = dx * inv
        vdy = dy * inv
    else:
        vdx = 0.0
        vdy = 0.0

    ex = vdx - pvx * _DAMPING
    ey = vdy - pvy * _DAMPING
    if ex * ex + ey * ey <= 1e-4:
        return _INPUT_NONE

    ax = abs(ex)
    ay = abs(ey)
    bits = 0
    if ax > ay * _TAN22_5:
        bits |= _INPUT_RIGHT if ex > 0.0 else _INPUT_LEFT
    if ay > ax * _TAN22_5:
        bits |= _INPUT_DOWN if ey > 0.0 else _INPUT_UP
    if sprint and bits:
        bits |= _INPUT_SPRINT
    return bits


def _approx_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    max_v: float,
    radius: float = _MAX_KICK_DIST,
) -> float:
    """O(1) analytical time-to-intercept taking current velocity into account."""
    dx = tx - px
    dy = ty - py
    d = _hypot(dx, dy)
    if d <= radius:
        return 0.0
    rem = d - radius
    v_toward = (pvx * dx + pvy * dy) / d
    eff_v = max(0.55 * max_v + 0.45 * v_toward, 1.4)
    return rem / eff_v + (2.5 if v_toward < 0.0 else 0.0)


def _fast_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    accel: float,
    radius: float = _MAX_KICK_DIST,
    max_ticks: int = 64,
) -> int:
    """Exact disc TTI (used only for GK save horizon)."""
    dx = tx - px
    dy = ty - py
    r_sq = radius * radius
    if dx * dx + dy * dy <= r_sq:
        return 0
    x = px
    y = py
    vx = pvx
    vy = pvy
    for t in range(1, max_ticks + 1):
        ex = tx - x
        ey = ty - y
        dsq = ex * ex + ey * ey
        if dsq <= r_sq:
            return t - 1
        d = _sqrt(dsq)
        inv_d = 1.0 / d
        vx = (vx + ex * inv_d * accel) * _DAMPING
        vy = (vy + ey * inv_d * accel) * _DAMPING
        x += vx
        y += vy
        nx = tx - x
        ny = ty - y
        if nx * nx + ny * ny <= r_sq:
            return t
    return max_ticks + 1


def _seg_clearance_min(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opps: Sequence[sdk.PlayerView],
    radius: float = _PLAYER_RADIUS + _BALL_RADIUS,
    ignore_slot: int = -1,
) -> float:
    """Minimum clearance from segment AB to any opponent disc."""
    abx = bx - ax
    aby = by - ay
    ab_sq = abx * abx + aby * aby
    min_c = 9999.0
    if ab_sq <= 1e-9:
        for o in opps:
            if o.slot == ignore_slot:
                continue
            c = _hypot(o.x - ax, o.y - ay) - radius
            if c < min_c:
                min_c = c
        return min_c
    inv_ab_sq = 1.0 / ab_sq
    for o in opps:
        if o.slot == ignore_slot:
            continue
        t = ((o.x - ax) * abx + (o.y - ay) * aby) * inv_ab_sq
        if t < 0.0:
            t = 0.0
        elif t > 1.0:
            t = 1.0
        px = ax + abx * t
        py = ay + aby * t
        c = _hypot(o.x - px, o.y - py) - radius
        if c < min_c:
            min_c = c
    return min_c


def _eff_kick_mag(
    attrs: sdk.PlayerAttributes | None,
    stam: float,
    tier: int,
) -> float:
    base = attrs.max_kick_strength if attrs is not None else 5.0
    max_s = attrs.max_stamina if attrs is not None else 1.0
    sr = stam / max_s if max_s > 1e-6 else 1.0
    if sr < 0.0:
        sr = 0.0
    elif sr > 1.0:
        sr = 1.0
    fat = _MIN_FATIGUE_KICK + (1.0 - _MIN_FATIGUE_KICK) * sr
    return base * _POWER_MULTS[tier] * fat * _BALL_INV_MASS


def _sim_kick_vel(
    px: float,
    py: float,
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    b_omega: float,
    attrs: sdk.PlayerAttributes | None,
    stam: float,
    tier: int,
    curve: int,
) -> tuple[float, float, float]:
    """Fast scalar post-kick (vx, vy, omega) using exact state.rs Stage 2 priority."""
    dx = bx - px
    dy = by - py
    dsq = dx * dx + dy * dy
    if dsq > 1e-12:
        inv_d = 1.0 / _sqrt(dsq)
        ux = dx * inv_d
        uy = dy * inv_d
    else:
        ux = 1.0
        uy = 0.0

    max_s = attrs.max_stamina if attrs is not None else 1.0
    base = attrs.max_kick_strength if attrs is not None else 5.0
    sr = stam / max_s if max_s > 1e-6 else 1.0
    if sr < 0.0:
        sr = 0.0
    elif sr > 1.0:
        sr = 1.0
    fat = _MIN_FATIGUE_KICK + (1.0 - _MIN_FATIGUE_KICK) * sr
    imp = base * _POWER_MULTS[tier] * fat * _BALL_INV_MASS
    cur_s = stam - _STAM_COSTS[tier]
    if cur_s < 0.0:
        cur_s = 0.0

    nvx = bvx + ux * imp
    nvy = bvy + uy * imp

    if curve == 0:
        return nvx, nvy, b_omega * _SPIN_CARRY

    c_req = curve / 100.0
    req_mag = abs(c_req)
    max_spin = attrs.max_spin_impulse if attrs is not None else 0.65
    cost_mult = attrs.curve_stamina_cost_mult if attrs is not None else 1.0
    eff_cost = _MAX_CURVE_COST * cost_mult
    if eff_cost > 1e-6:
        affordable = cur_s / eff_cost
        if affordable < 0.0:
            affordable = 0.0
        elif affordable > 1.0:
            affordable = 1.0
        actual_mag = req_mag if req_mag < affordable else affordable
    else:
        actual_mag = req_mag

    d_omega = actual_mag * max_spin if c_req > 0.0 else -actual_mag * max_spin
    n_omega = b_omega * _SPIN_CARRY + d_omega
    if n_omega < -1.0:
        n_omega = -1.0
    elif n_omega > 1.0:
        n_omega = 1.0
    return nvx, nvy, n_omega


def _is_own_goal_risk(
    px: float,
    py: float,
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    imp: float,
    pw: float,
    gh: float,
) -> bool:
    """Return True if kicking from (px, py) sends ball toward own goal (-pw)."""
    dx = bx - px
    dy = by - py
    dsq = dx * dx + dy * dy
    if dsq <= 1e-12:
        return False
    inv_d = 1.0 / _sqrt(dsq)
    nvx = bvx + dx * inv_d * imp
    nvy = bvy + dy * inv_d * imp
    if nvx >= -0.4:
        return False
    dist_x = bx - (-pw)
    if dist_x <= 0.0:
        return abs(by) < gh + 18.0
    t = dist_x / (-nvx)
    if t > 55.0:
        return False
    pred_y = by + nvy * t * 0.85
    return abs(pred_y) < gh + 22.0


def _trace_curved_shot(
    bx: float,
    by: float,
    vx0: float,
    vy0: float,
    omega0: float,
    pw: float,
    ph: float,
    gh: float,
    opps: Sequence[sdk.PlayerView],
    opp_gk: sdk.PlayerView | None,
    opp_gk_stam: float,
) -> tuple[bool, float, int, float, float]:
    """Fast 2-tick stepped curved shot check with calibrated 1.24x GK reach."""
    x = bx
    y = by
    vx = vx0
    vy = vy0
    omega = omega0
    goal_x = pw + _BALL_RADIUS
    min_blk = 999.0
    opp_gk_slot = opp_gk.slot if opp_gk is not None else -1

    damp2 = _BALL_DAMPING * _BALL_DAMPING
    sdamp2 = _SPIN_DAMP * _SPIN_DAMP
    for step in range(1, 29):
        t = step * 2
        if vx <= 0.16:
            return False, y, t, min_blk, -99.0

        if omega != 0.0:
            k = _MAGNUS_COEF * omega * 2.0
            nvx = vx - k * vy
            nvy = vy + k * vx
            vx = nvx
            vy = nvy
        x += vx * 2.0
        y += vy * 2.0
        if y < -ph + _BALL_RADIUS:
            y = -ph + _BALL_RADIUS
            if vy < 0.0:
                pre = _hypot(vx, vy)
                vy = -vy * 0.5
                if omega != 0.0:
                    vx -= 0.08 * omega * pre
                    omega *= 0.5
        elif y > ph - _BALL_RADIUS:
            y = ph - _BALL_RADIUS
            if vy > 0.0:
                pre = _hypot(vx, vy)
                vy = -vy * 0.5
                if omega != 0.0:
                    vx += 0.08 * omega * pre
                    omega *= 0.5

        vx *= damp2
        vy *= damp2
        omega *= sdamp2

        if x < pw:
            for o in opps:
                if o.slot == opp_gk_slot:
                    continue
                if o.x < bx - 15.0 or o.x > pw + 10.0:
                    continue
                clr = _hypot(o.x - x, o.y - y) - (_PLAYER_RADIUS + _BALL_RADIUS)
                if clr < min_blk:
                    min_blk = clr
                    if min_blk < -4.0:
                        return False, y, t, min_blk, -99.0

        if x >= goal_x:
            if abs(y) <= gh - 5.0:
                if opp_gk is None:
                    return True, y, t, min_blk, 35.0
                # Calibrated 1.24x GK lateral reach
                t_idx = min(t, 64)
                drift = opp_gk.vy * min(t_idx, 12) * 0.65
                pred_gk_y = _clamp(opp_gk.y + drift, -gh + 8.0, gh - 8.0)
                gk_reach = _GK_REACH[t_idx] * (0.65 + 0.35 * opp_gk_stam) * 0.81 + 20.5
                gk_gap = abs(y - pred_gk_y) - gk_reach
                return True, y, t, min_blk, gk_gap
            return False, y, t, min_blk, -99.0

    return False, y, 56, min_blk, -99.0


def _choose_shot(
    p: sdk.PlayerView,
    attrs: sdk.PlayerAttributes | None,
    ball: sdk.BallView,
    pw: float,
    ph: float,
    gh: float,
    opps: Sequence[sdk.PlayerView],
    opp_gk: sdk.PlayerView | None,
    opp_gk_stam: float,
    opp_gk_off_line: bool,
    ala_in_box: bool,
    min_opp_ball_d: float,
) -> tuple[bool, int, int, float, float]:
    """Evaluate straight & banana-curve shots using calibrated GK reach gap."""
    bx, by, bvx, bvy, omega = ball.x, ball.y, ball.vx, ball.vy, ball.omega
    sr = p.stamina_ratio

    if bx < 185.0 and not (opp_gk is not None and opp_gk.x < pw - 155.0):
        return False, _TIER_STD, 0, -999.0, 0.0

    tier = _TIER_PWR if (sr >= 0.42 or (bx > 430.0 and sr >= 0.26)) else _TIER_STD

    # Fast early-exit only for truly wide-open uncontested center goals
    nvx0, nvy0, om0 = _sim_kick_vel(p.x, p.y, bx, by, bvx, bvy, omega, attrs, p.stamina, tier, 0)
    v_mag0 = _hypot(nvx0, nvy0)
    if nvx0 > 2.0:
        is_g, gy, tg, blk, gk_gap = _trace_curved_shot(
            bx, by, nvx0, nvy0, om0, pw, ph, gh, opps, opp_gk, opp_gk_stam
        )
        if is_g and blk > 14.0 and (gk_gap > 11.0 or (opp_gk_off_line and bx > 220.0)):
            return True, tier, 0, 100.0 + gk_gap, gy

    best_score = -999.0
    best_tier = tier
    best_curve = 0
    best_aim_y = 0.0

    allow_curve = bx > 205.0 and sr >= 0.32
    for c in _CURVE_CANDS:
        if c != 0 and not allow_curve:
            continue
        if abs(c) == 100 and bx < 245.0:
            continue
        nvx, nvy, nom = _sim_kick_vel(p.x, p.y, bx, by, bvx, bvy, omega, attrs, p.stamina, tier, c)
        v_mag = _hypot(nvx, nvy)
        if nvx <= 1.6:
            continue
        is_g, gy, tg, blk, gk_gap = _trace_curved_shot(
            bx, by, nvx, nvy, nom, pw, ph, gh, opps, opp_gk, opp_gk_stam
        )
        if not is_g or blk < -1.0:
            continue

        # Unlock mid/close rockets, bending post-curlers, rebounds & pressured shots
        unsaveable = gk_gap > -2.5 and bx > 245.0
        close_rocket = (bx > 420.0 and v_mag > 6.0) or (bx > 495.0 and v_mag > 4.6)
        mid_rocket = bx > 310.0 and abs(by) < 175.0 and v_mag > 6.5 and gk_gap > -11.0 and (ala_in_box or min_opp_ball_d < 90.0)
        curved_post = c != 0 and bx > 245.0 and blk > 0.5 and gk_gap > -8.5 and v_mag > 5.8
        rebound_ok = ala_in_box and bx > 345.0 and v_mag > 5.2 and gk_gap > -24.0
        pressured_ok = bx > 320.0 and min_opp_ball_d < 70.0 and gk_gap > -22.0
        sweeper_ok = opp_gk_off_line and bx > 185.0 and blk > 4.0

        if not (unsaveable or close_rocket or mid_rocket or curved_post or rebound_ok or pressured_ok or sweeper_ok):
            continue

        corner_bonus = min(abs(gy) / max(gh, 1.0), 1.0) * 5.5
        blk_bonus = min(max(blk, 0.0), 26.0) * 0.30
        stam_pen = 0.0 if c == 0 else (1.0 if abs(c) <= 60 else 2.2)
        curve_edge = 3.5 if (c != 0 and gk_gap > -4.0) else 0.0
        sc = gk_gap * 0.6 + blk_bonus + corner_bonus + curve_edge - stam_pen
        if sweeper_ok:
            sc += 18.0
        if close_rocket:
            sc += 12.0
        if sc > best_score:
            best_score = sc
            best_tier = tier
            best_curve = c
            best_aim_y = gy

    if best_score < 0.0 and tier == _TIER_PWR and bx > 320.0:
        for c in (0, -60, 60):
            if c != 0 and sr < 0.30:
                continue
            nvx, nvy, nom = _sim_kick_vel(p.x, p.y, bx, by, bvx, bvy, omega, attrs, p.stamina, _TIER_STD, c)
            v_mag = _hypot(nvx, nvy)
            if nvx <= 1.6:
                continue
            is_g, gy, tg, blk, gk_gap = _trace_curved_shot(
                bx, by, nvx, nvy, nom, pw, ph, gh, opps, opp_gk, opp_gk_stam
            )
            if is_g and blk >= 0.0 and (gk_gap > -4.0 or bx > 460.0):
                sc = gk_gap * 0.5 + min(max(blk, 0.0), 24.0) * 0.25 + min(abs(gy) / gh, 1.0) * 4.0
                if sc > best_score:
                    best_score = sc
                    best_tier = _TIER_STD
                    best_curve = c
                    best_aim_y = gy

    if best_score > -900.0:
        return True, best_tier, best_curve, best_score, best_aim_y
    return False, tier, 0, -999.0, 0.0


def _best_approach_aim(
    bx: float,
    by: float,
    pw: float,
    gh: float,
    opps: Sequence[sdk.PlayerView],
    opp_gk: sdk.PlayerView | None,
    fatigued_flank_y: float,
) -> tuple[float, float]:
    """Pick optimal half-space drive, box cut-in, or open goal corner target."""
    if bx < 230.0:
        mid_tx = min(pw - 135.0, bx + 230.0)
        cen_clr = _seg_clearance_min(bx, by, mid_tx, 0.0, opps)
        top_clr = _seg_clearance_min(bx, by, mid_tx, -76.0, opps)
        bot_clr = _seg_clearance_min(bx, by, mid_tx, 76.0, opps)
        if fatigued_flank_y < 0.0:
            top_clr += 8.0
        elif fatigued_flank_y > 0.0:
            bot_clr += 8.0
        if cen_clr > max(top_clr, bot_clr) + 6.0 and cen_clr > 22.0:
            return mid_tx, 0.0
        hy = -76.0 if top_clr >= bot_clr else 76.0
        return mid_tx, hy

    # Wide in final third -> open top-of-box lane / far-post cross instead of dead corner
    if bx > 350.0 and abs(by) > 155.0:
        cut_x = min(pw - 140.0, bx + 30.0)
        cut_y = 95.0 if by > 0.0 else -95.0
        if _seg_clearance_min(bx, by, cut_x, cut_y, opps) > 10.0:
            return cut_x, cut_y

    opp_gk_slot = opp_gk.slot if opp_gk is not None else -1
    best_y = 0.0
    best_s = -999.0
    for gy in _GOAL_YS:
        clr = _seg_clearance_min(bx, by, pw, gy, opps, ignore_slot=opp_gk_slot)
        gk_dist = abs(gy - opp_gk.y) if opp_gk is not None else 40.0
        s = min(clr, 35.0) * 1.4 + min(gk_dist, 95.0) * 0.48
        if s > best_s:
            best_s = s
            best_y = gy

    if best_s < 18.0 and opp_gk is not None:
        best_y = -gh + 12.0 if opp_gk.y >= 0.0 else gh - 12.0
    return pw, best_y


def _strike_dir_vel_comp(
    bvx: float,
    bvy: float,
    aim_nx: float,
    aim_ny: float,
    imp: float,
) -> tuple[float, float]:
    """Return unit kick direction compensating for ball velocity."""
    v_dot = bvx * aim_nx + bvy * aim_ny
    vpx = bvx - v_dot * aim_nx
    vpy = bvy - v_dot * aim_ny
    vp_sq = vpx * vpx + vpy * vpy
    max_vp = imp * 0.85
    if vp_sq > max_vp * max_vp:
        scale = max_vp / _sqrt(vp_sq)
        vpx *= scale
        vpy *= scale
        vp_sq = max_vp * max_vp
    along = _sqrt(max(imp * imp - vp_sq, 0.0))
    dx = aim_nx * along - vpx
    dy = aim_ny * along - vpy
    dn = _hypot(dx, dy)
    if dn > 1e-6:
        return dx / dn, dy / dn
    return aim_nx, aim_ny


def _drive_approach(
    px: float,
    py: float,
    ix: float,
    iy: float,
    ivx: float,
    ivy: float,
    aim_x: float,
    aim_y: float,
    imp: float,
    pw: float,
    ph: float,
    contested: bool,
) -> tuple[float, float, float]:
    """Compute (tx, ty, arrive_tau) using carry-through-ball & arc-around recovery."""
    gx = aim_x - ix
    gy = aim_y - iy
    gl = _hypot(gx, gy)
    if gl < 1e-6:
        aim_nx, aim_ny = 1.0, 0.0
    else:
        aim_nx, aim_ny = gx / gl, gy / gl

    snx, sny = _strike_dir_vel_comp(ivx, ivy, aim_nx, aim_ny, imp)
    strike_dist = _PLAYER_RADIUS + _BALL_RADIUS * 0.70
    behind_ball = (ix - px) * snx + (iy - py) * sny
    perp_err = abs((px - ix) * (-sny) + (py - iy) * snx)
    dist_ball = _hypot(ix - px, iy - py)

    if behind_ball > -4.0:
        if perp_err < 16.0 and dist_ball < 88.0:
            tx = ix + snx * 6.0
            ty = iy + sny * 6.0
            tau = 1.9 if contested else 2.4
        else:
            tx = ix - snx * strike_dist
            ty = iy - sny * strike_dist
            tau = 2.5 if contested else 3.4
    else:
        side_sign = -1.0 if py < iy else 1.0
        if abs(py - iy) < 8.0 or ix < -pw + 75.0:
            side_sign = -1.0 if iy > 0.0 else 1.0
        arc_r = _PLAYER_RADIUS + _BALL_RADIUS + 18.0
        tx = ix - snx * (strike_dist + 12.0) - sny * (side_sign * arc_r)
        ty = iy - sny * (strike_dist + 12.0) + snx * (side_sign * arc_r)
        tau = 3.4

    min_x = -pw + 18.0 if ix < -pw + 95.0 else -pw - 25.0
    return _clamp(tx, min_x, pw + 25.0), _clamp(ty, -ph + 14.0, ph - 14.0), tau


def _gk_angle_bisector(bx: float, by: float, pw: float, gh: float, max_depth: float) -> tuple[float, float]:
    """Compute exact goalpost angle-bisector target for our GK."""
    gx = -pw
    d1 = _hypot(gx - bx, -gh - by)
    d2 = _hypot(gx - bx, gh - by)
    if d1 < 1e-6 or d2 < 1e-6:
        return gx + 34.0, 0.0
    y_goal = (-gh * d2 + gh * d1) / (d1 + d2)
    depth = _clamp((bx - gx) * 0.14, 28.0, max_depth)
    target_x = gx + depth
    frac = (target_x - gx) / max(bx - gx, 1.0)
    target_y = y_goal + (by - y_goal) * frac
    return target_x, _clamp(target_y, -gh + 12.0, gh - 12.0)


def init_fn(cfg: sdk.InitConfig) -> None:
    global _PRED
    _PRED = sdk.BallPredictor(cfg, max_ticks=64)
    for i in range(cfg.team_size):
        _OWN_ATTRS[i] = sdk.resolve_player_stats(
            ROSTER[i],
            stamina_enabled=cfg.stamina_enabled,
            variable_kick_enabled=cfg.variable_kick_enabled,
            curve_shots_enabled=cfg.curve_shots_enabled,
        )
    gc.disable()


def reset_fn(match_ids: list[int], cfg: sdk.InitConfig) -> None:
    for mid in match_ids:
        mem = _MEMS.get(mid)
        if mem is None:
            _MEMS[mid] = _MatchMem()
        else:
            mem.reset()
    gc.collect()


def step_fn(state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
    global _PRED
    if _PRED is None:
        init_fn(cfg)
    pred = _PRED
    assert pred is not None

    mid = state.match_id
    mem = _MEMS.get(mid)
    if mem is None:
        mem = _MatchMem()
        _MEMS[mid] = mem

    inputs = mem.inputs
    curves = mem.curves
    for i in range(5):
        inputs[i] = 0
        curves[i] = 0

    if state.is_goal_scored or state.is_finished:
        mem.was_kickoff = False
        return inputs, curves

    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    ball = state.ball
    bx, by, bvx, bvy, b_omega = ball.x, ball.y, ball.vx, ball.vy, ball.omega
    bspeed = _hypot(bvx, bvy)
    my_p = state.my_players
    opp_p = state.opp_players

    for i in range(5):
        if _OWN_ATTRS[i] is None and my_p[i].attributes is not None:
            _OWN_ATTRS[i] = my_p[i].attributes

    # Live opponent scouting & fatigue metrics (O(5))
    opp_gk: sdk.PlayerView | None = None
    opp_gk_x_max = -9999.0
    opp_stam_sum = 0.0
    opp_top_stam = 0.0
    opp_top_cnt = 0
    opp_bot_stam = 0.0
    opp_bot_cnt = 0
    top_def_cnt = 0
    bot_def_cnt = 0
    min_opp_ball_d = 9999.0
    opp_ball_tti = 999.0
    lurker_x = 9999.0

    for o in opp_p:
        opp_stam_sum += o.stamina_ratio
        if o.y < -20.0:
            opp_top_stam += o.stamina_ratio
            opp_top_cnt += 1
        elif o.y > 20.0:
            opp_bot_stam += o.stamina_ratio
            opp_bot_cnt += 1
        if o.x < 120.0:
            if o.y < 0.0:
                top_def_cnt += 1
            else:
                bot_def_cnt += 1
        if o.x > opp_gk_x_max:
            opp_gk_x_max = o.x
            opp_gk = o
        if o.x < lurker_x:
            lurker_x = o.x
        d_ob = _hypot(o.x - bx, o.y - by)
        if d_ob < min_opp_ball_d:
            min_opp_ball_d = d_ob
            opp_ball_tti = _approx_tti(o.x, o.y, o.vx, o.vy, bx, by, 3.8)

    if opp_gk is not None:
        mem.opp_gk_samples += 1
        a = 1.0 / min(mem.opp_gk_samples, 60)
        mem.opp_gk_avg_x = mem.opp_gk_avg_x * (1.0 - a) + opp_gk.x * a

    opp_avg_stam = opp_stam_sum * 0.2
    my_stam_sum = 0.0
    for p in my_p:
        my_stam_sum += p.stamina_ratio
    my_avg_stam = my_stam_sum * 0.2
    stam_adv = my_avg_stam - opp_avg_stam

    top_avg = opp_top_stam / opp_top_cnt if opp_top_cnt > 0 else opp_avg_stam
    bot_avg = opp_bot_stam / opp_bot_cnt if opp_bot_cnt > 0 else opp_avg_stam
    fatigued_flank_y = -135.0 if top_avg < bot_avg - 0.04 else (135.0 if bot_avg < top_avg - 0.04 else 0.0)
    open_clear_y = -195.0 if top_def_cnt <= bot_def_cnt else 195.0

    opp_gk_stam = opp_gk.stamina_ratio if opp_gk is not None else 1.0
    opp_gk_off_line = opp_gk is not None and (opp_gk.x < pw - 112.0 or abs(opp_gk.y) > gh + 28.0)

    score_diff = state.my_score - state.opp_score
    rem_ticks = 10800 - state.tick
    protect_lead = (score_diff >= 1 and rem_ticks <= 4200) or (score_diff >= 2)
    lockdown_late = score_diff >= 1 and rem_ticks <= 2400
    chase_trail = score_diff < 0 and rem_ticks <= 3200
    fatigue_surge = stam_adv > 0.12 and my_avg_stam > 0.60

    base_sprint_floor = 0.68 if fatigue_surge else 0.72
    if my_avg_stam < 0.50:
        base_sprint_floor = 0.80

    # -----------------------------------------------------------------------
    # SET-PIECE KICKOFF ENGINE (Seed 4 — Aligned Wide/Wall Blitz + Wall)
    # -----------------------------------------------------------------------
    if state.is_our_kickoff or state.is_opp_kickoff:
        if not mem.was_kickoff:
            mem.kickoff_play = (mid + state.my_score + state.opp_score) % 3
            mem.was_kickoff = True
        mem.post_kickoff_ticks = 18
        mem.in_transition_ticks = 0
        mem.rebound_hunt_ticks = 0
        mem.camp_ticks = 0

        p0 = my_p[0]
        inputs[0] = _steer_pd(p0.x, p0.y, p0.vx, p0.vy, -pw + 38.0, 0.0, 5.0, 3.0, 8.0, False)
        p1 = my_p[1]
        inputs[1] = _steer_pd(p1.x, p1.y, p1.vx, p1.vy, -245.0, 0.0, 5.5, 3.0, 8.0, False)

        if state.is_our_kickoff:
            kicker_slot = 3
            best_d = 9999.0
            for s in (2, 3, 4):
                ps = my_p[s]
                d = _hypot(ps.x - bx, ps.y - by)
                if d < best_d:
                    best_d = d
                    kicker_slot = s
            other_slots = [s for s in (2, 3, 4) if s != kicker_slot]
            s_top = other_slots[0] if my_p[other_slots[0]].y <= my_p[other_slots[1]].y else other_slots[1]
            s_bot = other_slots[1] if s_top == other_slots[0] else other_slots[0]

            pk = my_p[kicker_slot]
            pt = my_p[s_top]
            pb = my_p[s_bot]
            play = mem.kickoff_play

            if play == 0:
                aim_x, aim_y = 215.0, -105.0
                ko_curve = 22
                inputs[s_top] = _steer_pd(pt.x, pt.y, pt.vx, pt.vy, -14.0, -118.0, 4.5, 3.0, 4.0, False)
                inputs[s_bot] = _steer_pd(pb.x, pb.y, pb.vx, pb.vy, -80.0, 100.0, 5.5, 3.0, 4.0, False)
            elif play == 1:
                aim_x, aim_y = 215.0, 105.0
                ko_curve = -22
                inputs[s_bot] = _steer_pd(pb.x, pb.y, pb.vx, pb.vy, -14.0, 118.0, 4.5, 3.0, 4.0, False)
                inputs[s_top] = _steer_pd(pt.x, pt.y, pt.vx, pt.vy, -80.0, -100.0, 5.5, 3.0, 4.0, False)
            else:
                aim_x, aim_y = 185.0, -145.0
                ko_curve = 30
                inputs[s_top] = _steer_pd(pt.x, pt.y, pt.vx, pt.vy, -16.0, -155.0, 4.5, 3.0, 4.0, False)
                inputs[s_bot] = _steer_pd(pb.x, pb.y, pb.vx, pb.vy, -85.0, 95.0, 5.5, 3.0, 4.0, False)

            ax, ay, tau = _drive_approach(pk.x, pk.y, bx, by, 0.0, 0.0, aim_x, aim_y, 7.2, pw, ph, False)
            kdx = bx - pk.x
            kdy = by - pk.y
            kd = _hypot(kdx, kdy)
            adx = aim_x - bx
            ady = aim_y - by
            ad = _hypot(adx, ady)
            cos_ko = ((kdx * adx + kdy * ady) / (kd * ad)) if (kd > 1e-6 and ad > 1e-6) else 0.0
            if sdk.can_kick(pk.x, pk.y, bx, by, kick_cooldown=pk.kick_cooldown) and cos_ko >= 0.88:
                inputs[kicker_slot] = _steer_pd(pk.x, pk.y, pk.vx, pk.vy, ax, ay, 2.0, 3.5, 0.0, True) | _INPUT_KICK | (_TIER_STD << _KICK_POWER_SHIFT)
                curves[kicker_slot] = ko_curve
            else:
                inputs[kicker_slot] = _steer_pd(pk.x, pk.y, pk.vx, pk.vy, ax, ay, tau, 3.4, 0.0, pk.stamina_ratio > 0.78)

            mem.prev_bvx = bvx
            mem.prev_bvy = bvy
            return inputs, curves
        else:
            wall_slot = 3
            best_d = 9999.0
            for s in (2, 3, 4):
                d = _hypot(my_p[s].x - bx, my_p[s].y - by)
                if d < best_d:
                    best_d = d
                    wall_slot = s
            other = [s for s in (2, 3, 4) if s != wall_slot]
            s_top = other[0] if my_p[other[0]].y <= my_p[other[1]].y else other[1]
            s_bot = other[1] if s_top == other[0] else other[0]
            pw_p = my_p[wall_slot]
            pt = my_p[s_top]
            pb = my_p[s_bot]
            inputs[wall_slot] = _steer_pd(pw_p.x, pw_p.y, pw_p.vx, pw_p.vy, -118.0, _clamp(by * 0.35, -26.0, 26.0), 3.0, 3.0, 4.0, False)
            inputs[s_top] = _steer_pd(pt.x, pt.y, pt.vx, pt.vy, -132.0, -122.0, 4.5, 3.0, 6.0, False)
            inputs[s_bot] = _steer_pd(pb.x, pb.y, pb.vx, pb.vy, -132.0, 122.0, 4.5, 3.0, 6.0, False)
            mem.prev_bvx = bvx
            mem.prev_bvy = bvy
            return inputs, curves

    mem.was_kickoff = False
    if mem.post_kickoff_ticks > 0:
        mem.post_kickoff_ticks -= 1

    # -----------------------------------------------------------------------
    # LIVE BALL TRAJECTORY PREDICTION
    # -----------------------------------------------------------------------
    need_full_pred = bx < -180.0 or bvx < -1.0 or (bx < 40.0 and abs(b_omega) > 0.04)
    pred_horizon = 58 if need_full_pred else 22
    n_traj = pred.predict(bx, by, bvx, bvy, b_omega, ticks=pred_horizon, stop_on_goal=True)
    txs = pred.xs
    tys = pred.ys
    tvxs = pred.vxs
    tvys = pred.vys

    shot_t = -1
    if need_full_pred:
        for t in range(1, n_traj + 1):
            if txs[t] <= -pw + 16.0 and abs(tys[t]) <= gh + 22.0:
                shot_t = t
                break

    if bx > 200.0 and bvx > 1.45 and mem.prev_bvx <= 1.45:
        mem.rebound_hunt_ticks = 30
    elif mem.rebound_hunt_ticks > 0:
        mem.rebound_hunt_ticks -= 1

    if bx > 240.0:
        mem.camp_ticks += 1
    else:
        mem.camp_ticks = 0

    # -----------------------------------------------------------------------
    # ROLE ASSIGNMENT (Specialized GK=0, Anchor Fixo=1, Dynamic 2/3/4)
    # -----------------------------------------------------------------------
    gk_slot = 0
    if my_p[0].x > -280.0:
        for s in (1, 2, 3, 4):
            if my_p[s].x < -460.0 and abs(my_p[s].y) < gh + 40.0:
                gk_slot = s
                break
    mem.gk_slot = gk_slot

    out_slots = [s for s in range(5) if s != gk_slot]

    best_tti = [999.0] * 5
    best_tx = [bx] * 5
    best_ty = [by] * 5
    best_tvx = [bvx] * 5
    best_tvy = [bvy] * 5
    best_my_tti = 999.0
    min_my_ball_d = 9999.0
    min_out_ball_d = 9999.0
    for p in my_p:
        d = _hypot(p.x - bx, p.y - by)
        if d < min_my_ball_d:
            min_my_ball_d = d
        if p.slot != gk_slot and d < min_out_ball_d:
            min_out_ball_d = d

    for s in out_slots:
        ps = my_p[s]
        at = _OWN_ATTRS[s]
        max_v = at.max_cruise_speed if at is not None else 2.8
        bt = 999.0
        btx = bx
        bty = by
        btvx = bvx
        btvy = bvy
        for k_t in (0, 4, 9, 15, 21):
            if k_t > n_traj:
                break
            px_t = txs[k_t]
            py_t = tys[k_t]
            tti = _approx_tti(ps.x, ps.y, ps.vx, ps.vy, px_t, py_t, max_v)
            if tti <= k_t + 2.0:
                bt = float(k_t)
                btx = px_t
                bty = py_t
                btvx = tvxs[k_t]
                btvy = tvys[k_t]
                break
        if bt > 900.0:
            ht = 6 if n_traj >= 6 else n_traj
            bt = _approx_tti(ps.x, ps.y, ps.vx, ps.vy, txs[ht], tys[ht], max_v) + 4.0
            btx = txs[ht]
            bty = tys[ht]
            btvx = tvxs[ht]
            btvy = tvys[ht]
        best_tti[s] = bt
        best_tx[s] = btx
        best_ty[s] = bty
        best_tvx[s] = btvx
        best_tvy[s] = btvy
        if bt < best_my_tti:
            best_my_tti = bt

    we_have_ctrl = (best_my_tti <= opp_ball_tti + 2.0) or (min_my_ball_d <= min_opp_ball_d + 8.0 and bvx >= -0.3)
    if we_have_ctrl and not mem.prev_our_ctrl and bx < 120.0:
        mem.in_transition_ticks = 18
    elif mem.in_transition_ticks > 0:
        mem.in_transition_ticks -= 1
    mem.prev_our_ctrl = we_have_ctrl

    fixo_slot = 1 if 1 in out_slots else out_slots[0]
    prim_slot = -1
    prim_val = 9999.0
    for s in out_slots:
        if s == fixo_slot:
            continue
        val = best_tti[s] - (1.5 if s == mem.prim_slot else 0.0)
        if val < prim_val:
            prim_val = val
            prim_slot = s

    # Allow Fixo to step out onto loose central balls while deepest midfielder covers slot
    if (
        bx < -200.0
        and best_tti[fixo_slot] + 2.5 < best_tti[prim_slot]
        and (abs(by) < 160.0 or best_tti[fixo_slot] <= opp_ball_tti + 1.0)
    ):
        old_fixo = fixo_slot
        deep_s = -1
        deep_x = 9999.0
        for s in out_slots:
            if s == old_fixo:
                continue
            ps = my_p[s]
            if ps.x < deep_x:
                deep_x = ps.x
                deep_s = s
        if deep_s >= 0:
            prim_slot = old_fixo
            fixo_slot = deep_s

    mem.prim_slot = prim_slot
    mem.fixo_slot = fixo_slot

    ala_slots = [s for s in out_slots if s != fixo_slot and s != prim_slot]
    if len(ala_slots) == 2:
        if my_p[ala_slots[0]].y <= my_p[ala_slots[1]].y:
            ala_top, ala_bot = ala_slots[0], ala_slots[1]
        else:
            ala_top, ala_bot = ala_slots[1], ala_slots[0]
    else:
        ala_top = ala_slots[0]
        ala_bot = ala_slots[0]

    ala_in_box = (my_p[ala_top].x > 330.0) or (my_p[ala_bot].x > 330.0)

    # Precompute anti-clumping separation offsets per slot
    sep_xs = [0.0, 0.0, 0.0, 0.0, 0.0]
    sep_ys = [0.0, 0.0, 0.0, 0.0, 0.0]
    for i in range(5):
        if i == gk_slot:
            continue
        pi = my_p[i]
        min_sep = 34.0 if i == prim_slot else 46.0
        ms2 = min_sep * min_sep
        sx_sum = 0.0
        sy_sum = 0.0
        for j in range(5):
            if j == i:
                continue
            pj = my_p[j]
            sdx = pi.x - pj.x
            sdy = pi.y - pj.y
            sd2 = sdx * sdx + sdy * sdy
            if 1e-6 < sd2 < ms2:
                sd = _sqrt(sd2)
                push = (min_sep - sd) * 1.1
                sx_sum += (sdx / sd) * push
                sy_sum += (sdy / sd) * push
        sep_xs[i] = sx_sum
        sep_ys[i] = sy_sum

    # -----------------------------------------------------------------------
    # 1. PORTERO (GK) — Snappy Save Dive + Post Guard + Cannon Outlets
    # -----------------------------------------------------------------------
    gk = my_p[gk_slot]
    gk_attrs = _OWN_ATTRS[gk_slot]
    gk_acc = gk_attrs.cruise_accel if gk_attrs is not None else 0.125
    gk_sp_acc = gk_acc * (gk_attrs.sprint_mult if gk_attrs is not None else 1.56)
    gk_max_v = gk_attrs.max_cruise_speed if gk_attrs is not None else 3.0

    gk_kicking = False
    if sdk.can_kick(gk.x, gk.y, bx, by, kick_cooldown=gk.kick_cooldown):
        imp_std = _eff_kick_mag(gk_attrs, gk.stamina, _TIER_STD)
        imp_pwr = _eff_kick_mag(gk_attrs, gk.stamina, _TIER_PWR)
        use_pwr = min_opp_ball_d < 78.0 and gk.stamina_ratio >= 0.78
        tier_gk = _TIER_PWR if use_pwr else _TIER_STD
        imp_gk = imp_pwr if use_pwr else imp_std

        kdx = bx - gk.x
        kdy = by - gk.y
        kd = _hypot(kdx, kdy)
        if kd > 1e-6 and not _is_own_goal_risk(gk.x, gk.y, bx, by, bvx, bvy, imp_gk, pw, gh):
            ukx = kdx / kd
            nvx = bvx + ukx * imp_gk
            if nvx > 0.7 or (bx < -pw + 115.0 and (shot_t > 0 or min_opp_ball_d < 105.0)):
                best_out_x = pw * 0.45
                best_out_y = open_clear_y
                best_out_score = -999.0
                for s in out_slots:
                    if s == fixo_slot:
                        continue
                    tm = my_p[s]
                    if tm.x < bx + 110.0:
                        continue
                    clr = _seg_clearance_min(bx, by, tm.x + 40.0, tm.y, opp_p)
                    wide_b = 18.0 if abs(tm.y) > 95.0 else 0.0
                    sc = min(clr, 50.0) * 1.5 + (tm.x - bx) * 0.12 + wide_b
                    if sc > best_out_score:
                        best_out_score = sc
                        best_out_x = tm.x + 50.0
                        best_out_y = tm.y

                inputs[gk_slot] = _steer_pd(gk.x, gk.y, gk.vx, gk.vy, best_out_x, best_out_y, 2.2, gk_max_v, 0.0, False) | _INPUT_KICK | (tier_gk << _KICK_POWER_SHIFT)
                gk_kicking = True

    if not gk_kicking:
        gk_max_depth = 42.0 if protect_lead else (46.0 if bx < -220.0 else 62.0)
        d_gk_ball = _hypot(gk.x - bx, gk.y - by)
        if shot_t > 0:
            gk_tti = _fast_tti(gk.x, gk.y, gk.vx, gk.vy, txs[shot_t], tys[shot_t], gk_sp_acc, radius=_MAX_KICK_DIST, max_ticks=58)
            save_t = shot_t if shot_t < gk_tti else gk_tti
            if save_t > n_traj:
                save_t = n_traj
            sx = txs[save_t]
            sy = tys[save_t]
            if sx > -pw + 95.0:
                sx = txs[shot_t]
                sy = tys[shot_t]
            sy = _clamp(sy, -gh + 6.0, gh - 6.0)
            sx = _clamp(sx, -pw + 26.0, -pw + 92.0)
            gk_sprint = gk.stamina_ratio > 0.15
            inputs[gk_slot] = _steer_pd(gk.x, gk.y, gk.vx, gk.vy, sx, sy, 2.2, 4.68 if gk_sprint else gk_max_v, 0.0, gk_sprint)
        elif bx < -pw + 120.0 and abs(by) > gh + 5.0:
            post_y = (-gh + 18.0) if by < 0.0 else (gh - 18.0)
            inputs[gk_slot] = _steer_pd(gk.x, gk.y, gk.vx, gk.vy, -pw + 26.0, post_y, 4.0, gk_max_v, 4.0, False)
        elif bx < -pw + 185.0 and gk.x > bx + 18.0:
            gk_sp = gk.stamina_ratio > 0.25
            inputs[gk_slot] = _steer_pd(gk.x, gk.y, gk.vx, gk.vy, -pw + 28.0, _clamp(by * 0.45, -gh + 12.0, gh - 12.0), 2.8, 4.68 if gk_sp else gk_max_v, 0.0, gk_sp)
        elif bx < -pw + 165.0 and abs(by) < gh + 10.0 and bvx <= 0.3 and d_gk_ball < min_out_ball_d - 14.0 and bx > -pw + 22.0:
            ax, ay, tau = _drive_approach(gk.x, gk.y, bx, by, bvx, bvy, 120.0, open_clear_y, 7.2, pw, ph, min_opp_ball_d < 85.0)
            gk_sp = gk.stamina_ratio > 0.58
            inputs[gk_slot] = _steer_pd(gk.x, gk.y, gk.vx, gk.vy, ax, ay, tau, 4.68 if gk_sp else gk_max_v, 0.0, gk_sp)
        else:
            gx_t, gy_t = _gk_angle_bisector(bx, by, pw, gh, gk_max_depth)
            deadband = 13.0 if bx > 40.0 else (7.0 if bx > -200.0 else 0.0)
            inputs[gk_slot] = _steer_pd(gk.x, gk.y, gk.vx, gk.vy, gx_t, gy_t, 4.8, gk_max_v, deadband, False)

    # -----------------------------------------------------------------------
    # 2. FIXO (Catenaccio Rest-Defense Bolt & Active Shot-Line Screen!)
    # -----------------------------------------------------------------------
    fx = my_p[fixo_slot]
    fx_attrs = _OWN_ATTRS[fixo_slot]
    fx_max_v = fx_attrs.max_cruise_speed if fx_attrs is not None else 3.0
    fx_sp_v = fx_attrs.max_sprint_speed if fx_attrs is not None else 3.6
    fx_kicking = False

    if sdk.can_kick(fx.x, fx.y, bx, by, kick_cooldown=fx.kick_cooldown):
        imp_std = _eff_kick_mag(fx_attrs, fx.stamina, _TIER_STD)
        if bx > 200.0:
            sh, sh_t, sh_c, _, sh_y = _choose_shot(
                fx, fx_attrs, ball, pw, ph, gh, opp_p, opp_gk, opp_gk_stam, opp_gk_off_line, ala_in_box, min_opp_ball_d
            )
            if sh and not _is_own_goal_risk(fx.x, fx.y, bx, by, bvx, bvy, _eff_kick_mag(fx_attrs, fx.stamina, sh_t), pw, gh):
                inputs[fixo_slot] = _steer_pd(fx.x, fx.y, fx.vx, fx.vy, pw, sh_y, 2.0, fx_max_v, 0.0, False) | _INPUT_KICK | (sh_t << _KICK_POWER_SHIFT)
                curves[fixo_slot] = sh_c
                fx_kicking = True

        if not fx_kicking and not _is_own_goal_risk(fx.x, fx.y, bx, by, bvx, bvy, imp_std, pw, gh):
            best_t_x = pw * 0.45
            best_t_y = open_clear_y
            best_sc = -999.0
            best_tm_slot = -1
            for s in (prim_slot, ala_top, ala_bot):
                if s == fixo_slot:
                    continue
                tm = my_p[s]
                if tm.x < bx + 45.0:
                    continue
                clr = _seg_clearance_min(bx, by, tm.x + 30.0, tm.y, opp_p)
                wide_b = 16.0 if abs(tm.y) > 95.0 else 0.0
                sc = min(clr, 40.0) * 1.6 + (tm.x - bx) * 0.14 + wide_b
                if sc > best_sc:
                    best_sc = sc
                    best_t_x = tm.x + 35.0
                    best_t_y = tm.y
                    best_tm_slot = s

            kdx = bx - fx.x
            kdy = by - fx.y
            kd = _hypot(kdx, kdy)
            if kd > 1e-6:
                ukx, uky = kdx / kd, kdy / kd
                tdx = best_t_x - bx
                tdy = best_t_y - by
                td = _hypot(tdx, tdy)
                cos_a = (ukx * tdx + uky * tdy) / max(td, 1e-6)
                in_fx_danger = bx < -260.0 and (opp_ball_tti <= best_tti[fixo_slot] + 10.0 or min_opp_ball_d < 115.0)
                side_clear = bx < -pw + 185.0 and abs(by) > gh + 10.0 and (uky * by > 0.25)
                if (best_tm_slot >= 0 and cos_a >= 0.70) or (in_fx_danger and (ukx > 0.08 or side_clear)):
                    use_pwr = bx < -360.0 and min_opp_ball_d < 85.0 and fx.stamina_ratio >= 0.65
                    tier_f = _TIER_PWR if use_pwr else (_TIER_MED if (bx > -260.0 and td < 240.0 and min_opp_ball_d > 75.0) else _TIER_STD)
                    inputs[fixo_slot] = _steer_pd(fx.x, fx.y, fx.vx, fx.vy, best_t_x, best_t_y, 2.0, fx_max_v, 0.0, False) | _INPUT_KICK | (tier_f << _KICK_POWER_SHIFT)
                    fx_kicking = True
                    if best_tm_slot >= 0 and ukx > 0.25:
                        mem.last_pass_tick = state.tick
                        mem.last_pass_to = best_tm_slot
                        mem.last_pass_from = fixo_slot

    if not fx_kicking:
        if lockdown_late:
            fixo_max_x = -45.0
        elif protect_lead:
            fixo_max_x = 40.0
        elif chase_trail:
            fixo_max_x = 185.0
        elif mem.camp_ticks > 90:
            fixo_max_x = 65.0
        else:
            fixo_max_x = 120.0

        if bx < -220.0:
            slot_opp_x = 9999.0
            slot_opp_y = 0.0
            for o in opp_p:
                if o.x < -340.0 and abs(o.y) < 135.0 and o.x < slot_opp_x:
                    slot_opp_x = o.x
                    slot_opp_y = o.y
            if slot_opp_x < -340.0:
                ftx = _clamp(min(bx - 55.0, slot_opp_x - 26.0), -pw + 78.0, -pw + 180.0)
                fty = _clamp(slot_opp_y * 0.72 + by * 0.28, -gh + 8.0, gh - 8.0)
            else:
                ftx = _clamp(bx - 75.0, -pw + 82.0, -pw + 180.0)
                frac = (ftx - (-pw)) / max(bx - (-pw), 1.0)
                fty = _clamp(by * frac * 0.90, -gh + 6.0, gh - 6.0)
        else:
            ftx = min(bx - 185.0, fixo_max_x)
            ftx = max(ftx, -pw + 145.0)
            ftx = min(ftx, lurker_x - 32.0)
            ftx = max(ftx, -pw + 135.0)
            fty = _clamp(by * 0.38, -110.0, 110.0)

        ftx += sep_xs[fixo_slot]
        fty += sep_ys[fixo_slot]
        fx_deadband = 12.0 if (bx > 20.0 and fx.stamina_ratio < 0.86) else 0.0
        fx_sprint = bx < -360.0 and _hypot(fx.x - ftx, fx.y - fty) > 85.0 and fx.stamina_ratio >= 0.66
        inputs[fixo_slot] = _steer_pd(fx.x, fx.y, fx.vx, fx.vy, ftx, fty, 4.8, fx_sp_v if fx_sprint else fx_max_v, fx_deadband, fx_sprint)

    # -----------------------------------------------------------------------
    # 3. PRIMARY (Carry-to-Rocket / Finisher / Pass / Pressure Bypass)
    # -----------------------------------------------------------------------
    pr = my_p[prim_slot]
    pr_attrs = _OWN_ATTRS[prim_slot]
    pr_max_v = pr_attrs.max_cruise_speed if pr_attrs is not None else 3.0
    pr_sp_v = pr_attrs.max_sprint_speed if pr_attrs is not None else 3.6
    pr_tti = best_tti[prim_slot]
    pr_kicking = False
    is_recent_pass_recv = (prim_slot == mem.last_pass_to) and (state.tick - mem.last_pass_tick <= 26)
    in_def_danger = (bx < -280.0 and opp_ball_tti <= pr_tti + 8.0) or (bx < -pw + 130.0 and min_opp_ball_d < 120.0)

    best_pass_sc = -999.0
    best_pass_tx = pw * 0.5
    best_pass_ty = 0.0
    best_pass_slot = -1
    best_pass_tier = _TIER_MED
    best_pass_curve = 0

    for s in (ala_top, ala_bot, fixo_slot):
        if s == prim_slot:
            continue
        tm = my_p[s]
        if s == fixo_slot and tm.x < bx - 100.0 and bx > -60.0:
            continue
        lead_bonus = 0.0 if bx > 400.0 else (35.0 if tm.x < pw - 160.0 else 0.0)
        lead_x = _clamp(tm.x + tm.vx * 6.0 + lead_bonus, -pw + 80.0, pw - 85.0)
        lead_y = _clamp(tm.y + tm.vy * 6.0, -ph + 30.0, ph - 30.0)
        dist = _hypot(lead_x - bx, lead_y - by)
        if dist < 55.0 or dist > 640.0:
            continue
        clr = _seg_clearance_min(bx, by, lead_x, lead_y, opp_p)
        box_cross = bx > 320.0 and abs(by) > 165.0 and 360.0 <= lead_x <= pw - 95.0 and abs(lead_y) < 120.0
        if clr < (-14.0 if (box_cross and pr.stamina_ratio >= 0.45) else -1.0):
            continue

        sc = min(clr, 36.0) * 1.2 + (lead_x - bx) * 0.11
        if mem.in_transition_ticks > 0 and lead_x > bx + 110.0:
            sc += 24.0
        if box_cross:
            sc += 36.0
        if bx > 410.0 and abs(by) > 145.0 and bx - 175.0 <= lead_x <= pw - 95.0 and abs(lead_y) < 125.0:
            sc += 34.0
        if bx > 290.0 and lead_x > 360.0 and opp_gk is not None:
            if abs(lead_y - opp_gk.y) > 46.0 and abs(lead_y) < gh + 52.0:
                sc += 34.0
        if is_recent_pass_recv and bx > 240.0 and s != mem.last_pass_from:
            sc += 22.0
        if fatigued_flank_y != 0.0 and (lead_y * fatigued_flank_y > 0.0):
            sc += 6.0

        if sc > best_pass_sc:
            best_pass_sc = sc
            best_pass_tx = lead_x
            best_pass_ty = lead_y
            best_pass_slot = s
            if bx > 60.0 and dist < 310.0:
                best_pass_tier = _TIER_MED
            elif bx > -240.0 and dist < 255.0:
                best_pass_tier = _TIER_MED
            elif dist > 380.0 and pr.stamina_ratio > 0.72:
                best_pass_tier = _TIER_PWR
            else:
                best_pass_tier = _TIER_STD
            if box_cross and pr.stamina_ratio > 0.45:
                best_pass_curve = -70 if lead_y < by else 70
            elif bx > 160.0 and clr < 24.0 and pr.stamina_ratio > 0.50:
                best_pass_curve = -55 if lead_y < by else 55
            else:
                best_pass_curve = (-50 if lead_y < by else 50) if (bx > 60.0 and clr < 12.0 and pr.stamina_ratio > 0.65) else 0

    want_pass = best_pass_slot >= 0 and (
        best_pass_sc >= 22.0
        or (bx > 320.0 and abs(by) > 165.0 and best_pass_sc >= 16.0)
        or (bx < 220.0 and best_pass_tx > bx + 80.0 and min_opp_ball_d < 130.0 and best_pass_sc >= 14.0)
        or (in_def_danger and best_pass_tx > bx + 60.0)
        or (min_opp_ball_d < 90.0 and best_pass_sc >= 14.0)
    )

    if bx < -pw + 110.0 and abs(by) > gh - 5.0:
        aim_x, aim_y = -320.0, _clamp(by * 0.9, -ph + 42.0, ph - 42.0)
    elif in_def_danger:
        if want_pass and best_pass_tx > bx + 60.0:
            aim_x, aim_y = best_pass_tx, best_pass_ty
        else:
            aim_x = bx + 400.0
            aim_y = _clamp((-195.0 if by < 0.0 else 195.0) if abs(by) > 35.0 else open_clear_y, -ph + 40.0, ph - 40.0)
    elif want_pass and (bx <= 240.0 or (bx > 320.0 and abs(by) > 165.0) or min_opp_ball_d < 105.0 or best_pass_sc >= 30.0):
        aim_x, aim_y = best_pass_tx, best_pass_ty
    elif bx > 320.0 and abs(by) > ph - 45.0:
        aim_x, aim_y = pw - 135.0, 0.0
    elif bx > 140.0 or we_have_ctrl:
        aim_x, aim_y = _best_approach_aim(bx, by, pw, gh, opp_p, opp_gk, fatigued_flank_y)
    else:
        aim_x, aim_y = pw * 0.5, open_clear_y

    imp_ref = _eff_kick_mag(pr_attrs, pr.stamina, _TIER_STD)
    contested_pr = opp_ball_tti <= pr_tti + 4.0
    if bx < -40.0 and opp_ball_tti + 1.5 < pr_tti:
        # Goal-side shadow tackle: block ball-to-goal lane instead of wide arc_around detours
        gx_s = -pw
        gy_s = by * 0.25
        vdx = gx_s - bx
        vdy = gy_s - by
        vd = _hypot(vdx, vdy)
        if vd > 1e-6:
            d_pb = _hypot(pr.x - bx, pr.y - by)
            step = 12.0 if d_pb < 52.0 else 24.0
            ax = _clamp(bx + (vdx / vd) * step, -pw + 24.0, pw - 20.0)
            ay = _clamp(by + (vdy / vd) * step, -ph + 14.0, ph - 14.0)
            pr_tau = 2.4 if d_pb < 65.0 else 3.2
        else:
            ax, ay, pr_tau = _drive_approach(
                pr.x, pr.y, best_tx[prim_slot], best_ty[prim_slot], best_tvx[prim_slot], best_tvy[prim_slot],
                aim_x, aim_y, imp_ref, pw, ph, contested_pr,
            )
    else:
        ax, ay, pr_tau = _drive_approach(
            pr.x, pr.y, best_tx[prim_slot], best_ty[prim_slot], best_tvx[prim_slot], best_tvy[prim_slot],
            aim_x, aim_y, imp_ref, pw, ph, contested_pr,
        )

    if sdk.can_kick(pr.x, pr.y, bx, by, kick_cooldown=pr.kick_cooldown):
        kdx = bx - pr.x
        kdy = by - pr.y
        kd = _hypot(kdx, kdy)
        ukx = kdx / kd if kd > 1e-6 else 1.0
        uky = kdy / kd if kd > 1e-6 else 0.0

        if bx < -pw + 110.0 and abs(by) > gh - 5.0:
            if not _is_own_goal_risk(pr.x, pr.y, bx, by, bvx, bvy, imp_ref, pw, gh):
                if ukx > 0.08 or (uky * by > 0.25 and ukx > -0.25):
                    tier_c = _TIER_PWR if (min_opp_ball_d < 85.0 and pr.stamina_ratio >= 0.70) else _TIER_STD
                    inputs[prim_slot] = _steer_pd(pr.x, pr.y, pr.vx, pr.vy, ax, ay, 2.0, pr_max_v, 0.0, False) | _INPUT_KICK | (tier_c << _KICK_POWER_SHIFT)
                    pr_kicking = True

        if not pr_kicking and lockdown_late and bx > 180.0:
            corner_y = -(ph - 45.0) if by <= 0.0 else (ph - 45.0)
            corner_x = pw - 55.0
            imp_soft = _eff_kick_mag(pr_attrs, pr.stamina, _TIER_SOFT)
            if not _is_own_goal_risk(pr.x, pr.y, bx, by, bvx, bvy, imp_soft, pw, gh):
                inputs[prim_slot] = _steer_pd(pr.x, pr.y, pr.vx, pr.vy, corner_x, corner_y, 2.0, pr_max_v, 0.0, False) | _INPUT_KICK | (_TIER_SOFT << _KICK_POWER_SHIFT)
                pr_kicking = True

        if not pr_kicking and (bx > 185.0 or (opp_gk is not None and opp_gk.x < pw - 155.0)):
            sh, sh_t, sh_c, sh_sc, sh_y = _choose_shot(
                pr, pr_attrs, ball, pw, ph, gh, opp_p, opp_gk, opp_gk_stam, opp_gk_off_line, ala_in_box, min_opp_ball_d
            )
            if sh:
                imp_sh = _eff_kick_mag(pr_attrs, pr.stamina, sh_t)
                if not _is_own_goal_risk(pr.x, pr.y, bx, by, bvx, bvy, imp_sh, pw, gh):
                    if (bvx + ukx * imp_sh) > 1.4:
                        inputs[prim_slot] = _steer_pd(pr.x, pr.y, pr.vx, pr.vy, pw, sh_y, 2.0, pr_max_v, 0.0, False) | _INPUT_KICK | (sh_t << _KICK_POWER_SHIFT)
                        curves[prim_slot] = sh_c
                        pr_kicking = True

        if not pr_kicking and want_pass:
            tdx = best_pass_tx - bx
            tdy = best_pass_ty - by
            td = _hypot(tdx, tdy)
            cos_a = (ukx * tdx + uky * tdy) / max(td, 1e-6)
            req_c = 0.48 if (bx > 360.0 and abs(by) > 195.0) else (0.65 if (bx > 360.0 or min_opp_ball_d < 72.0) else 0.82)
            if cos_a >= req_c:
                imp_p = _eff_kick_mag(pr_attrs, pr.stamina, best_pass_tier)
                if not _is_own_goal_risk(pr.x, pr.y, bx, by, bvx, bvy, imp_p, pw, gh):
                    inputs[prim_slot] = _steer_pd(pr.x, pr.y, pr.vx, pr.vy, best_pass_tx, best_pass_ty, 2.0, pr_max_v, 0.0, False) | _INPUT_KICK | (best_pass_tier << _KICK_POWER_SHIFT)
                    curves[prim_slot] = best_pass_curve
                    pr_kicking = True
                    mem.last_pass_tick = state.tick
                    mem.last_pass_to = best_pass_slot
                    mem.last_pass_from = prim_slot

        if not pr_kicking:
            adx = aim_x - bx
            ady = aim_y - by
            ad = _hypot(adx, ady)
            cos_aim = ((ukx * adx + uky * ady) / ad) if ad > 1e-6 else 0.0
            box_side_clear = bx < -pw + 185.0 and abs(by) > gh + 8.0 and (uky * by > 0.25)
            if in_def_danger and (ukx > 0.08 or box_side_clear or (bvx + ukx * imp_ref) > 0.9):
                tier_clr = _TIER_PWR if (bx < -360.0 and min_opp_ball_d < 85.0 and pr.stamina_ratio >= 0.70) else _TIER_STD
                imp_clr = _eff_kick_mag(pr_attrs, pr.stamina, tier_clr)
                if not _is_own_goal_risk(pr.x, pr.y, bx, by, bvx, bvy, imp_clr, pw, gh):
                    inputs[prim_slot] = _steer_pd(pr.x, pr.y, pr.vx, pr.vy, ax, ay, 2.0, pr_max_v, 0.0, False) | _INPUT_KICK | (tier_clr << _KICK_POWER_SHIFT)
                    pr_kicking = True
            elif min_opp_ball_d < 74.0 and cos_aim >= 0.76 and (bvx + ukx * imp_ref) > 0.8:
                if not _is_own_goal_risk(pr.x, pr.y, bx, by, bvx, bvy, imp_ref, pw, gh):
                    inputs[prim_slot] = _steer_pd(pr.x, pr.y, pr.vx, pr.vy, ax, ay, 2.0, pr_max_v, 0.0, False) | _INPUT_KICK | (_TIER_STD << _KICK_POWER_SHIFT)
                    pr_kicking = True
            elif min_opp_ball_d < 46.0 and bspeed < 0.85 and ukx > 0.12:
                if not _is_own_goal_risk(pr.x, pr.y, bx, by, bvx, bvy, imp_ref, pw, gh):
                    inputs[prim_slot] = _steer_pd(pr.x, pr.y, pr.vx, pr.vy, ax, ay, 2.0, pr_max_v, 0.0, False) | _INPUT_KICK | (_TIER_STD << _KICK_POWER_SHIFT)
                    pr_kicking = True

    if not pr_kicking:
        ax_s = ax + sep_xs[prim_slot]
        ay_s = ay + sep_ys[prim_slot]
        d_pr = _hypot(pr.x - ax_s, pr.y - ay_s)
        tight_race = abs(pr_tti - opp_ball_tti) <= 3.0 and pr_tti <= 16.0
        urgent_def = bx < -320.0 and opp_ball_tti <= pr_tti + 2.5
        clear_break = bx > 180.0 and we_have_ctrl and d_pr > 28.0
        pr_sprint = False
        if d_pr > 22.0:
            if urgent_def and pr.stamina_ratio >= 0.64:
                pr_sprint = True
            elif clear_break and pr.stamina_ratio >= 0.70:
                pr_sprint = True
            elif (tight_race or mem.in_transition_ticks > 0) and pr.stamina_ratio >= base_sprint_floor:
                pr_sprint = True
        inputs[prim_slot] = _steer_pd(pr.x, pr.y, pr.vx, pr.vy, ax_s, ay_s, pr_tau, pr_sp_v if pr_sprint else pr_max_v, 0.0, pr_sprint)

    # -----------------------------------------------------------------------
    # 4 & 5. ALAS (Top & Bot) — One-Timer Redirections, Counter Outlet & Traps
    # -----------------------------------------------------------------------
    for s in (ala_top, ala_bot):
        if s == prim_slot or s == fixo_slot or s == gk_slot:
            continue
        pa = my_p[s]
        pa_attrs = _OWN_ATTRS[s]
        pa_max_v = pa_attrs.max_cruise_speed if pa_attrs is not None else 3.0
        pa_sp_v = pa_attrs.max_sprint_speed if pa_attrs is not None else 3.6
        is_top_slot = (s == ala_top)
        side_sign = -1.0 if is_top_slot else 1.0
        is_ball_side = (by <= 0.0 and is_top_slot) or (by > 0.0 and not is_top_slot)
        w_tti = best_tti[s]

        ala_kicking = False
        if sdk.can_kick(pa.x, pa.y, bx, by, kick_cooldown=pa.kick_cooldown):
            if bx > 185.0 or (opp_gk is not None and opp_gk.x < pw - 155.0):
                sh, sh_t, sh_c, _, sh_y = _choose_shot(
                    pa, pa_attrs, ball, pw, ph, gh, opp_p, opp_gk, opp_gk_stam, opp_gk_off_line, ala_in_box, min_opp_ball_d
                )
                if sh and not _is_own_goal_risk(pa.x, pa.y, bx, by, bvx, bvy, _eff_kick_mag(pa_attrs, pa.stamina, sh_t), pw, gh):
                    inputs[s] = _steer_pd(pa.x, pa.y, pa.vx, pa.vy, pw, sh_y, 2.0, pa_max_v, 0.0, False) | _INPUT_KICK | (sh_t << _KICK_POWER_SHIFT)
                    curves[s] = sh_c
                    ala_kicking = True

            if not ala_kicking:
                other_ala = ala_bot if is_top_slot else ala_top
                tm_target = my_p[other_ala] if (other_ala != s and my_p[other_ala].x > bx - 120.0) else my_p[prim_slot]
                imp_m = _eff_kick_mag(pa_attrs, pa.stamina, _TIER_MED)
                if not _is_own_goal_risk(pa.x, pa.y, bx, by, bvx, bvy, imp_m, pw, gh):
                    kdx = bx - pa.x
                    kdy = by - pa.y
                    kd = _hypot(kdx, kdy)
                    tdx = tm_target.x - bx
                    tdy = tm_target.y - by
                    td = _hypot(tdx, tdy)
                    cos_tm = ((kdx * tdx + kdy * tdy) / (kd * td)) if (kd > 1e-6 and td > 1e-6) else 0.0
                    req_ala_c = 0.50 if (bx > 320.0 and abs(by) > 165.0) else (0.64 if (bx > 420.0 and abs(by) > 145.0) else 0.72)
                    if cos_tm >= req_ala_c:
                        inputs[s] = _steer_pd(pa.x, pa.y, pa.vx, pa.vy, tm_target.x, tm_target.y, 2.2, pa_max_v, 0.0, False) | _INPUT_KICK | (_TIER_MED << _KICK_POWER_SHIFT)
                        if bx > 280.0 and abs(by) > 150.0 and pa.stamina_ratio >= 0.45:
                            curves[s] = -55 if tm_target.y < by else 55
                        ala_kicking = True
                    elif bx < -220.0 and kd > 1e-6:
                        ukx_a = kdx / kd
                        uky_a = kdy / kd
                        box_side_a = bx < -pw + 185.0 and abs(by) > gh + 10.0 and (uky_a * by > 0.25)
                        if ukx_a > 0.12 or box_side_a or (bvx + ukx_a * _eff_kick_mag(pa_attrs, pa.stamina, _TIER_STD)) > 1.0:
                            tier_ac = _TIER_PWR if (bx < -360.0 and min_opp_ball_d < 85.0 and pa.stamina_ratio >= 0.70) else _TIER_STD
                            inputs[s] = _steer_pd(pa.x, pa.y, pa.vx, pa.vy, pw, open_clear_y, 2.2, pa_max_v, 0.0, False) | _INPUT_KICK | (tier_ac << _KICK_POWER_SHIFT)
                            ala_kicking = True

        if ala_kicking:
            continue

        fp_runner_x = 9999.0
        fp_runner_y = side_sign * 86.0
        if bx < -140.0 and not is_ball_side:
            for o in opp_p:
                if o.x < -200.0 and (o.y * side_sign > -30.0):
                    if o.x < fp_runner_x:
                        fp_runner_x = o.x
                        fp_runner_y = o.y

        ala_tau = 4.8
        if w_tti <= 13.0 and w_tti <= opp_ball_tti + 1.5 and bx > 85.0:
            _, w_aim_y = _best_approach_aim(best_tx[s], best_ty[s], pw, gh, opp_p, opp_gk, fatigued_flank_y)
            w_imp = _eff_kick_mag(pa_attrs, pa.stamina, _TIER_PWR)
            tx, ty, ala_tau = _drive_approach(
                pa.x, pa.y, best_tx[s], best_ty[s], best_tvx[s], best_tvy[s],
                pw, w_aim_y, w_imp, pw, ph, True,
            )
        elif lockdown_late and not chase_trail:
            tx = _clamp(bx - 45.0, -480.0, 180.0)
            ty = side_sign * 78.0
        elif mem.rebound_hunt_ticks > 0 and bx > 200.0:
            ala_tau = 3.2
            if not is_ball_side:
                tx = pw - 130.0
                ty = side_sign * 54.0
            else:
                tx = pw - 185.0
                ty = side_sign * 28.0
        elif bx < -180.0:
            if is_ball_side:
                if we_have_ctrl and bvx > 2.0:
                    tx = _clamp(bx + 210.0, -260.0, 165.0)
                    ty = side_sign * 165.0
                else:
                    # Seal interior cross/cutback lane close enough to block corner centers
                    tx = _clamp(bx + 85.0, -pw + 150.0, -210.0)
                    ty = side_sign * _clamp(abs(by) * 0.58, 72.0, 175.0)
                    ala_tau = 4.0
            else:
                if fp_runner_x < -260.0:
                    tx = _clamp(fp_runner_x - 24.0, -pw + 85.0, -140.0)
                    ty = _clamp(fp_runner_y * 0.85, -135.0, 135.0)
                    ala_tau = 4.2
                else:
                    tx = _clamp(bx + 320.0, -150.0, 175.0)
                    ty = side_sign * 130.0
        elif we_have_ctrl or bx > -60.0:
            if not is_ball_side:
                if bx > 140.0:
                    tx = _clamp(bx + 95.0, 420.0, pw - 110.0)
                    ty = side_sign * _clamp(72.0 - max(0.0, (bx - 300.0) * 0.14), 38.0, 74.0)
                else:
                    tx = _clamp(bx + 230.0, 40.0, pw - 140.0)
                    ty = side_sign * 110.0
            else:
                if bx > 260.0:
                    tx = _clamp(bx - 55.0, 320.0, pw - 155.0)
                    ty = side_sign * 34.0
                else:
                    tx = _clamp(bx + 85.0, -140.0, pw - 165.0)
                    ty = side_sign * 155.0
        else:
            if is_ball_side:
                tx = _clamp(bx - 45.0, -360.0, 120.0)
                ty = _clamp(by * 0.72 + side_sign * 35.0, -210.0, 210.0)
            else:
                tx = _clamp(bx + 155.0, -110.0, 145.0)
                ty = side_sign * 115.0

        tx += sep_xs[s]
        ty += sep_ys[s]
        d_ala = _hypot(pa.x - tx, pa.y - ty)
        ala_sprint = False
        if d_ala > 45.0 and pa.stamina_ratio >= 0.66:
            if (
                mem.rebound_hunt_ticks > 0
                or mem.in_transition_ticks > 0
                or (bx > 100.0 and we_have_ctrl)
                or (fp_runner_x < -220.0 and d_ala > 70.0)
                or (bx < -120.0 and not we_have_ctrl and d_ala > 75.0)
            ):
                ala_sprint = True

        ala_deadband = 12.0 if (bx > 20.0 and pa.stamina_ratio < 0.86 and mem.rebound_hunt_ticks == 0 and w_tti > 13.0) else 0.0
        inputs[s] = _steer_pd(pa.x, pa.y, pa.vx, pa.vy, tx, ty, ala_tau, pa_sp_v if ala_sprint else pa_max_v, ala_deadband, ala_sprint)

    mem.prev_bvx = bvx
    mem.prev_bvy = bvy
    return inputs, curves


if __name__ == "__main__":
    sdk.run_bot(TEAM_NAME, ROSTER, step_fn, reset_fn=reset_fn, init_fn=init_fn)
