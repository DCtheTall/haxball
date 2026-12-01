"""Real Bastione — Tournament v7 Scratch-Built 5v5 HaxBall Bot (team_03).

Original synthesis of four tactical schools on top of haxball_sdk.py:
  1. Low-Block Catenaccio & Counter-Trap: dedicated Slot 1 Fixo anchor +
     angle-bisector GK + compact 3-defender own-half shell + counter outlet.
  2. Sweeper-Keeper 5v4 Overload: 0.195/7.20 Cannon-GK with curved-shot
     goal-line clamp, safe uncontested sweeps, and late trailing 5v4 push.
  3. Asymmetric Wing Overload & Segundo Palo: ball-side half-space support
     staying behind/level for cutbacks & second balls while weak-side Ala
     crashes the far post; Trivela (±60/±100) & forward-english bank curlers.
  4. Direct Verticality & Cannon-GK Twin-Tower: 7.20-kick clearances & direct
     vertical outlets into advanced Pivot/Ala channels.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Sequence

_V7_DIR = Path(__file__).resolve().parent.parent
if str(_V7_DIR) not in sys.path:
    sys.path.insert(0, str(_V7_DIR))

import haxball_sdk as sdk

TEAM_NAME = "Real Bastione"

# Zero-sum 6-stat roster (sum == 0.0 per slot):
#   Slot 0: 0.195 / 7.20 Max-Cap Cannon Sweeper-Keeper
#   Slot 1: 1.25-Stamina Catenaccio Cannon-Fixo
#   Slot 2: 1.10-Stamina Pivot / Midfield Engine (0.53 spin)
#   Slot 3: 1.10-Stamina Top Ala / Segundo Palo (0.53 spin)
#   Slot 4: 1.10-Stamina Bot Ala / Segundo Palo (0.53 spin)
ROSTER: list[dict[str, float]] = [
    {"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -1.00, "regen": -0.84, "finesse": -1.00},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 1.00, "regen": -1.00, "finesse": -1.00},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
]

_OWN_ATTRS = tuple(sdk.resolve_player_stats(w) for w in ROSTER)

_INPUT_NONE = sdk.INPUT_NONE
_INPUT_UP = sdk.INPUT_UP
_INPUT_DOWN = sdk.INPUT_DOWN
_INPUT_LEFT = sdk.INPUT_LEFT
_INPUT_RIGHT = sdk.INPUT_RIGHT
_INPUT_KICK = sdk.INPUT_KICK
_INPUT_SPRINT = sdk.INPUT_SPRINT

_TIER_STD = sdk.KICK_TIER_STANDARD
_TIER_SOFT = sdk.KICK_TIER_SOFT
_TIER_MED = sdk.KICK_TIER_MEDIUM
_TIER_PWR = sdk.KICK_TIER_POWER

_PHASE_PLAYING = sdk.PHASE_PLAYING
_PLAYER_RADIUS = sdk.PLAYER_RADIUS
_BALL_RADIUS = sdk.BALL_RADIUS
_KICK_MARGIN = sdk.KICK_MARGIN
_MAX_KICK_DIST = _PLAYER_RADIUS + _BALL_RADIUS + _KICK_MARGIN
_POST_RADIUS = sdk.GOALPOST_RADIUS
_BALL_DAMPING = sdk.BALL_DAMPING
_BALL_B_COEF = sdk.BALL_B_COEF
_MAGNUS_COEF = sdk.MAGNUS_COEF
_SPIN_DAMPING = sdk.SPIN_DAMPING
_WALL_SPIN_RETENTION = sdk.WALL_SPIN_RETENTION
_WALL_ENGLISH_COEF = sdk.WALL_ENGLISH_COEF
_KICK_POWER_MULTS = sdk.KICK_POWER_MULTS
_KICK_STAMINA_COSTS = sdk.KICK_STAMINA_COSTS
_KICK_SPIN_CARRYOVER = sdk.KICK_SPIN_CARRYOVER
_MAX_CURVE_STAMINA_COST = sdk.MAX_CURVE_STAMINA_COST
_MIN_FATIGUE_KICK = sdk.MIN_FATIGUE_KICK_MULT

_TAN_22_5 = 0.41421356237309503
_HYPOT = math.hypot
_SQRT = math.sqrt

# 3-tick macro-step constants for ultra-fast shot evaluation (<0.03ms per shot)
_DAMP_3 = _BALL_DAMPING ** 3
_SDAMP_3 = _SPIN_DAMPING ** 3
_POS_3 = 1.0 + _BALL_DAMPING + _BALL_DAMPING * _BALL_DAMPING  # ~2.9701
_MAG_3 = _MAGNUS_COEF * 3.0


def _build_gk_reach_table() -> tuple[float, ...]:
    """Exact max distance traveled from rest in t ticks at 0.195 sprint accel."""
    out = [0.0] * 80
    pos = 0.0
    vel = 0.0
    for t in range(1, 80):
        vel = (vel + 0.195) * 0.96
        pos += vel
        out[t] = pos + 24.0
    return tuple(out)


_GK_REACH_TABLE = _build_gk_reach_table()
_SAMPLE_TICKS = (0, 3, 6, 9, 13, 17, 22, 28, 35, 43)


class _MatchMem:
    """Per-match state keyed by match_id."""

    __slots__ = (
        "last_phase",
        "ko_pattern",
        "opp_gk_slot",
        "opp_gk_peak_spd",
        "primary_slot",
    )

    def __init__(self) -> None:
        self.last_phase: int = -1
        self.ko_pattern: int = 0
        self.opp_gk_slot: int = 0
        self.opp_gk_peak_spd: float = 4.65
        self.primary_slot: int = 3


_MEMS: dict[int, _MatchMem] = {}
_PREDICTOR: sdk.BallPredictor | None = None
_REUSED_INPUTS: list[int] = [0, 0, 0, 0, 0]
_REUSED_CURVES: list[int] = [0, 0, 0, 0, 0]


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _steer_vel(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    arrive_tau: float,
    max_spd: float,
    accel: float,
    *,
    arrive_r_sq: float = 2.25,
    sprint: bool = False,
) -> int:
    """Exact O(1) 8-way velocity-tracking PD controller (zero overshoot)."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    if d2 <= arrive_r_sq and (pvx * pvx + pvy * pvy) < 0.03:
        return _INPUT_NONE

    dist = _SQRT(d2)
    spd = dist / arrive_tau
    if spd > max_spd:
        spd = max_spd
    if dist > 1e-6:
        inv_d = spd / dist
        vdx = dx * inv_d
        vdy = dy * inv_d
    else:
        vdx = 0.0
        vdy = 0.0

    # Desired acceleration delta: (vd / 0.96) - v
    ex = vdx * 1.0416666666666667 - pvx
    ey = vdy * 1.0416666666666667 - pvy
    half_a = accel * 0.55
    if ex * ex + ey * ey <= half_a * half_a:
        return _INPUT_NONE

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


def _fast_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    accel: float,
    reach_r: float = _MAX_KICK_DIST,
) -> int:
    """Fast analytical intercept tick estimate."""
    dx = tx - px
    dy = ty - py
    d = _HYPOT(dx, dy)
    if d <= reach_r:
        return 0
    rem = d - reach_r
    inv_d = 1.0 / d
    ux = dx * inv_d
    uy = dy * inv_d
    v_along = pvx * ux + pvy * uy
    v_perp_sq = (pvx * pvx + pvy * pvy) - v_along * v_along
    if v_perp_sq < 0.0:
        v_perp_sq = 0.0
    vmax = accel * 25.0
    accel_dist = (vmax * vmax) / (2.0 * max(accel, 0.05))
    if rem <= accel_dist and v_along < vmax * 0.6:
        a_eff = accel * 0.85
        disc = v_along * v_along + 2.0 * a_eff * rem
        t = (-v_along + _SQRT(max(disc, 0.0))) / max(a_eff, 0.02)
    else:
        t_ramp = max(0.0, (vmax - v_along) / max(accel * 0.85, 0.02))
        d_ramp = max(0.0, (vmax + v_along) * 0.5 * t_ramp)
        if rem > d_ramp:
            t = t_ramp + (rem - d_ramp) / max(vmax * 0.96, 1.0)
        else:
            t = rem / max(vmax * 0.75, 1.0)
    if v_perp_sq > 0.25:
        t += _SQRT(v_perp_sq) * 2.0
    ti = int(t + 0.5)
    return 0 if ti < 0 else (90 if ti > 90 else ti)


def _best_ball_intercept(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    accel: float,
    xs: list[float],
    ys: list[float],
    vxs: list[float],
    vys: list[float],
    count: int,
) -> tuple[int, float, float, float, float]:
    """Sparse-sampled ball trajectory intercept (~2x faster than dense scan)."""
    best_t = 99
    best_i = count if count < 43 else 43
    for t in _SAMPLE_TICKS:
        if t > count:
            break
        tti = _fast_tti(px, py, pvx, pvy, xs[t], ys[t], accel)
        if tti <= t:
            return t, xs[t], ys[t], vxs[t], vys[t]
        if tti < best_t:
            best_t = tti
            best_i = t
    return best_t, xs[best_i], ys[best_i], vxs[best_i], vys[best_i]


def _velocity_comp_kick_dir(
    aim_nx: float,
    aim_ny: float,
    bvx: float,
    bvy: float,
    kick_str: float,
) -> tuple[float, float]:
    """Choose unit kick normal u so (bvel + kick_str * u) aligns with (aim_nx, aim_ny)."""
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny
    inv_k = 1.0 / max(kick_str, 3.5)
    u_perp_x = -v_perp_x * inv_k
    u_perp_y = -v_perp_y * inv_k
    u_mag = _HYPOT(u_perp_x, u_perp_y)
    if u_mag > 0.72:
        sc = 0.72 / u_mag
        u_perp_x *= sc
        u_perp_y *= sc
        u_mag = 0.72
    u_par = _SQRT(max(0.01, 1.0 - u_mag * u_mag))
    ux = u_par * aim_nx + u_perp_x
    uy = u_par * aim_ny + u_perp_y
    ul = max(1e-6, _HYPOT(ux, uy))
    return ux / ul, uy / ul


def _lane_blocked(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opps: Sequence[sdk.PlayerView],
    corridor_r: float = 22.0,
) -> float:
    """Fast blockage score along segment AB."""
    abx = bx - ax
    aby = by - ay
    ab_sq = abx * abx + aby * aby
    if ab_sq < 1e-6:
        return 0.0
    inv_ab = 1.0 / ab_sq
    blk = 0.0
    for o in opps:
        pox = o.x + o.vx * 4.5
        poy = o.y + o.vy * 4.5
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_ab
        if 0.04 < t < 0.98:
            cx = ax + abx * t
            cy = ay + aby * t
            dx = pox - cx
            dy = poy - cy
            d2 = dx * dx + dy * dy
            eff_r = corridor_r + t * 18.0
            if d2 < eff_r * eff_r:
                blk += 1.0 - _SQRT(d2) / eff_r
    return blk


def _gk_angle_bisector_pos(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    pw: float,
    gh: float,
) -> tuple[float, float]:
    """Exact angle-bisector GK positioning sealing near post."""
    p1y = -gh + 10.0
    p2y = gh - 10.0
    d1x, d1y = -pw - bx, p1y - by
    d2x, d2y = -pw - bx, p2y - by
    l1 = max(1.0, _HYPOT(d1x, d1y))
    l2 = max(1.0, _HYPOT(d2x, d2y))
    bis_x = d1x / l1 + d2x / l2
    bis_y = d1y / l1 + d2y / l2
    bl = max(1e-4, _HYPOT(bis_x, bis_y))
    bis_x /= bl
    bis_y /= bl

    ball_dist = _HYPOT(bx + pw, by)
    if bx < -260.0:
        depth = _clamp(20.0 + (ball_dist - 120.0) * 0.032, 20.0, 34.0)
    else:
        depth = _clamp(24.0 + (ball_dist - 260.0) * 0.025, 24.0, 38.0)
    if bvx < -2.0:
        depth = max(19.0, depth - 5.0)

    target_x = -pw + depth
    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    if bx < -220.0 and abs(by) > gh + 20.0:
        target_y += 7.5 if by > 0.0 else -7.5
    target_y = _clamp(target_y + bvy * 4.5, -gh + 10.0, gh - 10.0)
    return target_x, target_y


def _kick_vel(
    dir_x: float,
    dir_y: float,
    bvx: float,
    bvy: float,
    b_omega: float,
    tier: int,
    curve: int,
    stamina: float,
    attrs: sdk.PlayerAttributes,
) -> tuple[float, float, float]:
    """Inline Stage-2 kick velocity + spin matching haxball_sdk."""
    max_stam = attrs.max_stamina
    stam_ratio = stamina / max_stam if max_stam > 1e-6 else 1.0
    if stam_ratio < 0.0:
        stam_ratio = 0.0
    elif stam_ratio > 1.0:
        stam_ratio = 1.0
    kick_fatigue = _MIN_FATIGUE_KICK + (1.0 - _MIN_FATIGUE_KICK) * stam_ratio
    imp = attrs.max_kick_strength * _KICK_POWER_MULTS[tier] * kick_fatigue
    nvx = bvx + dir_x * imp
    nvy = bvy + dir_y * imp
    if curve == 0:
        return nvx, nvy, b_omega * _KICK_SPIN_CARRYOVER

    cur_stam = stamina - _KICK_STAMINA_COSTS[tier]
    if cur_stam < 0.0:
        cur_stam = 0.0
    c_req = curve * 0.01
    req_mag = c_req if c_req >= 0.0 else -c_req
    eff_cost = _MAX_CURVE_STAMINA_COST * attrs.curve_stamina_cost_mult
    if eff_cost > 1e-6:
        affordable = cur_stam / eff_cost
        if affordable > 1.0:
            affordable = 1.0
        actual_mag = req_mag if req_mag < affordable else affordable
    else:
        actual_mag = req_mag
    delta_omega = actual_mag * attrs.max_spin_impulse * (1.0 if c_req > 0.0 else -1.0)
    new_omega = b_omega * _KICK_SPIN_CARRYOVER + delta_omega
    if new_omega > 1.0:
        new_omega = 1.0
    elif new_omega < -1.0:
        new_omega = -1.0
    return nvx, nvy, new_omega


def _trace_shot_outcome(
    bx: float,
    by: float,
    vx: float,
    vy: float,
    omega: float,
    pw: float,
    ph: float,
    gh: float,
    opps: Sequence[sdk.PlayerView],
    opp_gk_slot: int,
    opp_gk_spd: float,
) -> tuple[bool, bool, float, float, int]:
    """3-tick macro-step curved shot & wall-english bank evaluator."""
    x = bx
    y = by
    w = omega
    r = _BALL_RADIUS
    y_lim = ph - r
    goal_open = gh - _POST_RADIUS - r - 1.0
    min_opp_clear = 999.0
    bounced = False
    _eng = _WALL_ENGLISH_COEF
    _wret = _WALL_SPIN_RETENTION
    _b_coef = _BALL_B_COEF

    if vx < 0.8 and w == 0.0:
        return False, False, 999.0, -999.0, 78

    for step in range(1, 26):
        t = step * 3
        if w != 0.0:
            k = _MAG_3 * w
            nvx = vx - k * vy
            nvy = vy + k * vx
            vx = nvx
            vy = nvy
        nx = x + vx * _POS_3
        ny = y + vy * _POS_3

        if ny < -y_lim:
            ny = -y_lim - (ny + y_lim)
            if vy < 0.0:
                pre_spd = _HYPOT(vx, vy)
                vy = -vy * _b_coef
                if w != 0.0:
                    vx -= _eng * w * pre_spd
                    w *= _wret
                bounced = True
        elif ny > y_lim:
            ny = y_lim - (ny - y_lim)
            if vy > 0.0:
                pre_spd = _HYPOT(vx, vy)
                vy = -vy * _b_coef
                if w != 0.0:
                    vx += _eng * w * pre_spd
                    w *= _wret
                bounced = True

        if nx >= pw - r:
            denom = nx - x
            frac = (pw - x) / denom if denom > 1e-6 else 1.0
            if frac < 0.0:
                frac = 0.0
            elif frac > 1.0:
                frac = 1.0
            cross_y = y + (ny - y) * frac
            if -goal_open <= cross_y <= goal_open:
                gk_margin = 999.0
                gk_reach = _GK_REACH_TABLE[t if t < 79 else 79] * (1.0 if opp_gk_spd >= 4.2 else 0.85)
                other_reach = _GK_REACH_TABLE[t if t < 79 else 79] * 0.72
                for o in opps:
                    if o.slot == opp_gk_slot:
                        oy_p = o.y + o.vy * (t * 0.45 if t * 0.45 < 9.0 else 9.0)
                        pred_oy = -gh if oy_p < -gh else (gh if oy_p > gh else oy_p)
                        od = _HYPOT((pw - 25.0) - o.x, cross_y - pred_oy)
                        m = od - gk_reach
                    else:
                        od = _HYPOT((pw - 25.0) - o.x, cross_y - o.y)
                        m = od - other_reach
                    if m < gk_margin:
                        gk_margin = m
                return True, bounced, min_opp_clear, gk_margin, t
            return False, bounced, min_opp_clear, -999.0, t

        x = nx
        y = ny
        vx *= _DAMP_3
        vy *= _DAMP_3
        if w != 0.0:
            w *= _SDAMP_3

        if vx < 0.35 and step > 2:
            return False, bounced, min_opp_clear, -999.0, t

        if step & 1:
            reach = 18.0 + t * 1.15
            box = reach + 24.0
            box_sq = box * box
            for o in opps:
                dx = o.x - x
                if -36.0 < dx < box:
                    dy = o.y - y
                    if -box < dy < box:
                        d2 = dx * dx + dy * dy
                        if d2 < box_sq:
                            d = _SQRT(d2) - reach
                            if d < min_opp_clear:
                                min_opp_clear = d

    return False, bounced, min_opp_clear, -999.0, 78


def _is_own_goal_risk(
    bx: float,
    by: float,
    vx_a: float,
    vy_a: float,
    pw: float,
    gh: float,
) -> bool:
    if vx_a >= -0.15:
        return False
    # Ball wide of posts & kicked outward toward sideline: safe clearance!
    if abs(by) > gh + 10.0 and vy_a * by > 0.5 and vx_a > -2.5:
        return False
    if bx < -pw + 180.0 and vx_a < -0.6 and abs(by) < gh + 22.0:
        return True
    if vx_a < -1.1:
        t_cross = (-pw + 12.0 - bx) / vx_a
        if 0.0 < t_cross < 60.0:
            y_cross = by + vy_a * t_cross * 0.85
            if abs(y_cross) <= gh + 36.0:
                return True
    return False


def _best_goal_shot_aim(
    ix: float,
    iy: float,
    opps: Sequence[sdk.PlayerView],
    opp_gk: sdk.PlayerView,
    pw: float,
    gh: float,
) -> tuple[float, float, float]:
    """Scan straight corners + outside-post banana-approach targets for Trivela curlers."""
    safe_y = gh - _POST_RADIUS - _BALL_RADIUS - 1.5
    c_far = safe_y - 5.5
    c_hi = safe_y * 0.58
    cands = (-c_far, -c_hi, 0.0, c_hi, c_far, -106.0, 106.0) if ix > 180.0 else (-c_far, -c_hi, 0.0, c_hi, c_far)

    dist_g = max(35.0, pw - ix)
    t_fl = _clamp(dist_g / 7.2, 3.0, 45.0)
    pred_gk_y = _clamp(opp_gk.y + opp_gk.vy * min(t_fl, 9.0), -safe_y, safe_y)
    gk_reach = _GK_REACH_TABLE[int(t_fl)] * 0.85

    best_y = 0.0
    best_cost = 1e9
    best_blk = 1e9
    best_margin = -999.0
    for cy in cands:
        is_banana = abs(cy) > 95.0
        if is_banana:
            mid_y = (iy + cy) * 0.5 + (28.0 if cy < 0.0 else -28.0)
            blk = _lane_blocked(ix, iy, (ix + pw) * 0.5, mid_y, opps, 20.0) * 0.7 + _lane_blocked((ix + pw) * 0.5, mid_y, pw, cy * 0.75, opps, 20.0) * 0.7
            eff_cy = cy * 0.74
        else:
            blk = _lane_blocked(ix, iy, pw, cy, opps, 22.0)
            eff_cy = cy
        gk_d = abs(eff_cy - pred_gk_y)
        margin = gk_d - gk_reach
        gk_pen = max(0.0, (72.0 - gk_d) / 72.0) * 1.05
        unsav = -0.55 if margin > 6.0 else 0.0
        corner_b = -0.14 * (abs(eff_cy) / max(1.0, safe_y))
        banana_pen = 0.06 if is_banana else 0.0
        cost = blk + gk_pen + corner_b + unsav + banana_pen
        if cost < best_cost:
            best_cost = cost
            best_y = cy
            best_blk = blk
            best_margin = margin

    return best_y, best_blk, best_margin


def _decide_outfield_kick(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    b_omega: float,
    bspeed: float,
    nx: float,
    ny: float,
    p_stamina: float,
    s_ratio: float,
    attrs: sdk.PlayerAttributes,
    pw: float,
    ph: float,
    gh: float,
    opp_players: Sequence[sdk.PlayerView],
    opp_gk_slot: int,
    opp_gk_spd: float,
    opp_ball_dist: float,
    in_attack_corner: bool,
    want_pass: bool,
    aim_x: float,
    aim_y: float,
    aim_nx: float,
    aim_ny: float,
    urg: bool,
    is_prim: bool,
) -> tuple[bool, int, int]:
    """Unified outfield shot, clearance, cutback, and progressive pass evaluator."""
    vx_std, vy_std, _ = _kick_vel(nx, ny, bvx, bvy, b_omega, _TIER_STD, 0, p_stamina, attrs)
    if _is_own_goal_risk(bx, by, vx_std, vy_std, pw, gh):
        return False, _TIER_STD, 0

    # 1. Direct, Trivela & Bank Shots (lean evaluation + curve priority)
    if bx > 95.0 and nx > 0.08:
        best_sc = -1e9
        best_t = _TIER_STD
        best_c = 0
        can_pwr = s_ratio >= 0.34 or (bx > 320.0 and s_ratio >= 0.24)
        st_tr = _TIER_PWR if can_pwr else _TIER_STD
        nvx, nvy, nom = _kick_vel(nx, ny, bvx, bvy, b_omega, st_tr, 0, p_stamina, attrs)
        hits, bank, clr, gk_m, arr_t = _trace_shot_outcome(
            bx, by, nvx, nvy, nom, pw, ph, gh, opp_players, opp_gk_slot, opp_gk_spd
        )
        if hits:
            best_sc = (
                115.0
                + min(gk_m, 85.0) * 1.45
                + min(clr, 45.0) * 0.90
                - arr_t * 0.38
                + (14.0 if st_tr == _TIER_PWR else 0.0)
                - (8.0 if bank else 0.0)
            )
            best_t, best_c = st_tr, 0

        if bx > 120.0 and s_ratio >= 0.42 and best_sc < 185.0:
            ctr = _TIER_PWR if s_ratio >= 0.48 else _TIER_STD
            for cq in (-60, 60):
                nvx, nvy, nom = _kick_vel(nx, ny, bvx, bvy, b_omega, ctr, cq, p_stamina, attrs)
                hits, bank, clr, gk_m, arr_t = _trace_shot_outcome(
                    bx, by, nvx, nvy, nom, pw, ph, gh, opp_players, opp_gk_slot, opp_gk_spd
                )
                if hits:
                    sc = (
                        115.0
                        + min(gk_m, 85.0) * 1.45
                        + min(clr, 45.0) * 0.90
                        - arr_t * 0.38
                        + (14.0 if ctr == _TIER_PWR else 0.0)
                        + (16.0 if gk_m > 10.0 else 4.0)
                    )
                    if bank:
                        sc += 8.0 if ((by > 105.0 and cq > 0) or (by < -105.0 and cq < 0)) else -10.0
                    if sc > best_sc:
                        best_sc, best_t, best_c = sc, ctr, cq
            if is_prim and best_sc < 115.0:
                for cq in (-100, 100):
                    nvx, nvy, nom = _kick_vel(nx, ny, bvx, bvy, b_omega, ctr, cq, p_stamina, attrs)
                    hits, bank, clr, gk_m, arr_t = _trace_shot_outcome(
                        bx, by, nvx, nvy, nom, pw, ph, gh, opp_players, opp_gk_slot, opp_gk_spd
                    )
                    if hits:
                        sc = (
                            115.0
                            + min(gk_m, 85.0) * 1.45
                            + min(clr, 45.0) * 0.90
                            - arr_t * 0.38
                            + (14.0 if ctr == _TIER_PWR else 0.0)
                            + (14.0 if gk_m > 10.0 else 2.0)
                        )
                        if bank:
                            sc += 8.0 if ((by > 105.0 and cq > 0) or (by < -105.0 and cq < 0)) else -10.0
                        if sc > best_sc:
                            best_sc, best_t, best_c = sc, ctr, cq

        if best_sc > -60.0 or (bx > 320.0 and opp_ball_dist < 75.0 and best_sc > -220.0):
            return True, best_t, best_c

    # 2. Progressive Pass / Cutback / Wing Cross (checked BEFORE blind own-half clear when bx > -580!)
    vmag = _HYPOT(vx_std, vy_std)
    cos_al = (vx_std * aim_nx + vy_std * aim_ny) / vmag if vmag > 1.0 else -1.0
    if vmag > 1.0:
        if (in_attack_corner or (bx > 260.0 and abs(by) > 110.0)) and cos_al > (0.46 if urg else 0.56):
            crv = (-55 if by > 0.0 else 55) if (s_ratio > 0.50 and abs(by) > 115.0) else 0
            tr = _TIER_MED if (in_attack_corner or want_pass) else _TIER_STD
            return True, tr, crv
        if want_pass and bx > -580.0 and cos_al > (0.48 if urg else 0.58):
            d_pass = _HYPOT(aim_x - bx, aim_y - by)
            tr = _TIER_MED if d_pass < 360.0 else _TIER_STD
            crv = 0
            if bx > -200.0 and s_ratio > 0.50:
                for o in opp_players:
                    if _lane_blocked(bx, by, aim_x, aim_y, (o,), 54.0) > 0.0:
                        cross = aim_nx * (o.y - by) - aim_ny * (o.x - bx)
                        crv = -55 if cross > 0.0 else 55
                        break
            return True, tr, crv

    # 3. Immediate own-half clearance ONLY under pressure or deep defensive zone (don't give away possession!)
    if bx < 0.0 and vx_std > 0.38 and (bx <= -420.0 or opp_ball_dist <= 110.0):
        tier = _TIER_PWR if (opp_ball_dist < 75.0 and s_ratio >= 0.68 and bx < -260.0) else _TIER_STD
        return True, tier, 0

    # 4. Scrum pop-out
    if opp_ball_dist < 60.0 and bspeed < 1.3 and vx_std > 0.25:
        return True, _TIER_STD, 0

    # 5. Midfield / Attacking Forward Punch (or SOFT dribble push when open!)
    if vmag > 1.0:
        if opp_ball_dist >= 105.0 and bx > -220.0 and bx < 420.0 and bspeed < 2.2 and cos_al > 0.78 and vx_std > 1.4:
            return True, _TIER_SOFT, 0
        if bx > 150.0 and opp_ball_dist < 115.0 and cos_al > (0.58 if urg else 0.68):
            tr = _TIER_PWR if (bx > 260.0 and s_ratio >= 0.48) else _TIER_STD
            return True, tr, 0
        if opp_ball_dist < 110.0 and cos_al > 0.52 and vx_std > 0.9:
            return True, _TIER_STD, 0
        if bx >= 240.0 and opp_ball_dist < 145.0 and vx_std > 1.4 and (cos_al > 0.64 or nx > 0.70):
            return True, _TIER_STD, 0

    # 5. Sideline safety deflection when trapped in front of ball near side wall
    if (
        nx <= 0.10
        and bx < 120.0
        and abs(by) > 165.0
        and opp_ball_dist < 75.0
        and vy_std * by > 1.5
        and abs(vy_std) > 2.0 * max(0.4, -vx_std)
    ):
        return True, _TIER_STD, 0

    return False, _TIER_STD, 0


def init_fn(cfg: sdk.InitConfig) -> None:
    global _PREDICTOR
    _PREDICTOR = sdk.BallPredictor(cfg, max_ticks=64)
    dummy_players = [
        {"id": t * 5 + s, "team": t, "x": (-400.0 if t == 0 else 400.0) + s * 40.0, "y": (s - 2) * 40.0,
         "vx": 0.0, "vy": 0.0, "radius": 15.0, "isKicking": False, "kickCooldown": 0, "stamina": 1.0, "maxStamina": 1.0}
        for t in (0, 1)
        for s in range(5)
    ]
    dummy_raw = {
        "matchId": -999,
        "tick": 1,
        "phase": 2,
        "scores": [0, 0],
        "ball": [200.0, 40.0, 2.0, 1.0, 10.0],
        "ballOmega": 0.3,
        "players": dummy_players,
    }
    step_fn(sdk.CanonicalState(dummy_raw, cfg), cfg)
    _MEMS.pop(-999, None)


def reset_fn(match_ids: list[int], cfg: sdk.InitConfig) -> None:
    for mid in match_ids:
        _MEMS.pop(mid, None)


def step_fn(state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
    global _PREDICTOR
    if _PREDICTOR is None:
        _PREDICTOR = sdk.BallPredictor(cfg, max_ticks=64)

    mem = _MEMS.get(state.match_id)
    if mem is None:
        mem = _MatchMem()
        _MEMS[state.match_id] = mem

    if state.phase != _PHASE_PLAYING and mem.last_phase == _PHASE_PLAYING:
        mem.ko_pattern = (state.my_score + state.opp_score + state.match_id) % 3
    mem.last_phase = state.phase

    inputs = _REUSED_INPUTS
    curves = _REUSED_CURVES
    for i in range(5):
        inputs[i] = _INPUT_NONE
        curves[i] = 0

    if state.is_goal_scored or state.is_finished:
        return inputs, curves

    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    ball = state.ball
    bx, by = ball.x, ball.y
    bvx, bvy = ball.vx, ball.vy
    bspeed = _HYPOT(bvx, bvy)
    my_players = state.my_players
    opp_players = state.opp_players

    opp_gk = opp_players[0]
    best_gk_d2 = 1e18
    danger_opp = opp_players[0]
    best_danger_sc = 1e18
    opp_ball_dist = 9999.0
    min_opp_tti = 99

    for o in opp_players:
        d2 = (o.x - pw) * (o.x - pw) + o.y * o.y
        if d2 < best_gk_d2:
            best_gk_d2 = d2
            opp_gk = o
        dsc = o.x + abs(o.y) * 0.25
        if dsc < best_danger_sc:
            best_danger_sc = dsc
            danger_opp = o
        db = _HYPOT(o.x - bx, o.y - by)
        if db < opp_ball_dist:
            opp_ball_dist = db
        tti = _fast_tti(o.x, o.y, o.vx, o.vy, bx, by, 0.140)
        if tti < min_opp_tti:
            min_opp_tti = tti

    mem.opp_gk_slot = opp_gk.slot
    ospd = _HYPOT(opp_gk.vx, opp_gk.vy)
    if ospd > mem.opp_gk_peak_spd and ospd < 5.0:
        mem.opp_gk_peak_spd = ospd

    pred = _PREDICTOR
    n_traj = pred.predict(bx, by, bvx, bvy, ball.omega, ticks=64, stop_on_goal=True)
    txs = pred.xs
    tys = pred.ys
    tvxs = pred.vxs
    tvys = pred.vys

    threat_t = -1
    goal_bound_now = False
    for t in range(1, n_traj + 1):
        xt = txs[t]
        yt = tys[t]
        if threat_t < 0 and xt <= -pw + 26.0 and tvxs[t] < -0.05 and abs(yt) <= gh + 28.0:
            threat_t = t
            break
        if xt >= pw + 8.0 and abs(yt) <= gh - 4.0:
            goal_bound_now = True
            break

    # --- Kickoff Set-Piece ---
    if state.is_our_kickoff:
        p3, p4 = my_players[3], my_players[4]
        taker = p3 if _HYPOT(p3.x - bx, p3.y - by) <= _HYPOT(p4.x - bx, p4.y - by) else p4
        runner = p4 if taker is p3 else p3
        pat = mem.ko_pattern
        run_y = -155.0 if pat == 0 else (155.0 if pat == 1 else -135.0)

        gk_a = _OWN_ATTRS[0].cruise_accel
        fx_a = _OWN_ATTRS[1].cruise_accel
        pv_a = _OWN_ATTRS[2].cruise_accel
        rn_a = _OWN_ATTRS[runner.slot].cruise_accel
        tk_a = _OWN_ATTRS[taker.slot].cruise_accel
        inputs[0] = _steer_vel(my_players[0].x, my_players[0].y, my_players[0].vx, my_players[0].vy, -pw + 42.0, 0.0, 6.0, 3.0, gk_a, arrive_r_sq=64.0)
        inputs[1] = _steer_vel(my_players[1].x, my_players[1].y, my_players[1].vx, my_players[1].vy, -210.0, 0.0, 6.0, 3.0, fx_a, arrive_r_sq=25.0)
        inputs[2] = _steer_vel(my_players[2].x, my_players[2].y, my_players[2].vx, my_players[2].vy, 40.0, -run_y * 0.65, 5.0, 3.0, pv_a, arrive_r_sq=16.0)
        inputs[runner.slot] = _steer_vel(
            runner.x, runner.y, runner.vx, runner.vy, 145.0, run_y, 3.5, 3.75, rn_a,
            sprint=(runner.stamina / _OWN_ATTRS[runner.slot].max_stamina) > 0.72,
        )
        if sdk.can_kick(taker.x, taker.y, bx, by, kick_cooldown=taker.kick_cooldown):
            inputs[taker.slot] = _INPUT_KICK | (_TIER_STD << 6)
        else:
            off_y = -13.0 if run_y > 0.0 else 13.0
            inputs[taker.slot] = _steer_vel(
                taker.x, taker.y, taker.vx, taker.vy, bx - 17.0, by + off_y, 2.0, 3.75, tk_a,
                arrive_r_sq=1.0, sprint=(taker.stamina / _OWN_ATTRS[taker.slot].max_stamina) > 0.70,
            )
        return inputs, curves

    if state.is_opp_kickoff:
        inputs[0] = _steer_vel(my_players[0].x, my_players[0].y, my_players[0].vx, my_players[0].vy, -pw + 38.0, 0.0, 6.0, 3.0, _OWN_ATTRS[0].cruise_accel, arrive_r_sq=64.0)
        inputs[1] = _steer_vel(my_players[1].x, my_players[1].y, my_players[1].vx, my_players[1].vy, -270.0, 0.0, 6.0, 3.0, _OWN_ATTRS[1].cruise_accel, arrive_r_sq=25.0)
        inputs[2] = _steer_vel(my_players[2].x, my_players[2].y, my_players[2].vx, my_players[2].vy, -135.0, 0.0, 5.0, 3.0, _OWN_ATTRS[2].cruise_accel, arrive_r_sq=25.0)
        inputs[3] = _steer_vel(my_players[3].x, my_players[3].y, my_players[3].vx, my_players[3].vy, -155.0, -115.0, 5.0, 3.0, _OWN_ATTRS[3].cruise_accel, arrive_r_sq=25.0)
        inputs[4] = _steer_vel(my_players[4].x, my_players[4].y, my_players[4].vx, my_players[4].vy, -155.0, 115.0, 5.0, 3.0, _OWN_ATTRS[4].cruise_accel, arrive_r_sq=25.0)
        return inputs, curves

    # --- Compute Intercepts ---
    mate_intercepts = [
        _best_ball_intercept(
            my_players[i].x, my_players[i].y, my_players[i].vx, my_players[i].vy,
            _OWN_ATTRS[i].cruise_accel * (1.20 if i == 0 else 1.0),
            txs, tys, tvxs, tvys, n_traj,
        )
        for i in range(5)
    ]
    my_min_tti = min(mate_intercepts[i][0] for i in range(1, 5))
    we_have_control = my_min_tti <= min_opp_tti + 2

    # --- Role Assignment: Deep Box Fixo Press + Trio Rotation ---
    cands_prim = (1, 2, 3, 4) if bx < -220.0 else (2, 3, 4)
    best_prim = mem.primary_slot if mem.primary_slot in cands_prim else 3
    best_prim_sc = 1e18
    for i in cands_prim:
        tti = mate_intercepts[i][0]
        mi = my_players[i]
        wrong_pen = 3.2 if mi.x > bx + 20.0 else 0.0
        fixo_pen = 1.6 if i == 1 else 0.0
        sc = float(tti) + wrong_pen + fixo_pen
        if i == mem.primary_slot:
            d_m = _HYPOT(mi.x - bx, mi.y - by)
            if d_m < 58.0 and mi.x < bx + 8.0:
                sc -= 5.0
            else:
                sc -= 1.6 if (we_have_control and bvx > 1.8 and bx > 120.0) else 2.5
        if sc < best_prim_sc:
            best_prim_sc = sc
            best_prim = i
    mem.primary_slot = best_prim
    if best_prim != 1:
        fixo_slot = 1
        alas = [i for i in (2, 3, 4) if i != best_prim]
    else:
        rem = [2, 3, 4]
        fixo_slot = min(rem, key=lambda i: my_players[i].x)
        alas = [i for i in rem if i != fixo_slot]
    if my_players[alas[0]].y <= my_players[alas[1]].y:
        ala_top, ala_bot = alas[0], alas[1]
    else:
        ala_top, ala_bot = alas[1], alas[0]

    # Tactical context
    protect_lead = state.my_score > state.opp_score and state.tick > 6000
    chase_game = state.my_score < state.opp_score and state.tick > 7600
    in_attack_corner = bx > pw - 190.0 and abs(by) > gh + 8.0
    attack_shot_live = bvx > 1.5 and bx > 130.0 and abs(by) < gh + 145.0
    trap_active = (not we_have_control) and (bx < 120.0) and (bx > -pw + 155.0) and (abs(by) > 155.0) and (opp_ball_dist < 58.0)

    box_poachers = 0
    for i in (ala_top, ala_bot):
        if my_players[i].x > 420.0 and abs(my_players[i].y) < 165.0:
            box_poachers += 1
    rebound_ready = box_poachers >= 1 and bx > 340.0

    far_post_threat: tuple[float, float] | None = None
    if not we_have_control and bx < -90.0:
        for o in opp_players:
            if o.x < bx + 30.0 and o.x < -140.0 and (o.y * by < 0.0) and abs(o.y) < 185.0:
                if far_post_threat is None or o.x < far_post_threat[0]:
                    far_post_threat = (o.x, o.y)

    # --- Progressive Pass / Cutback / Segundo Palo / Pivot Layoff Finder ---
    pass_target_slot = -1
    pass_target_pt = (pw, 0.0)
    best_pass_val = 0.0
    cross_box_tapin = False

    if bx > -pw * 0.86:
        for i in (1, 2, 3, 4):
            if i == best_prim:
                continue
            mate = my_players[i]
            min_dx = -175.0 if in_attack_corner else (-90.0 if bx > 300.0 else (-50.0 if bx > 100.0 else 40.0))
            if mate.x < bx + min_dx:
                continue
            raw_d = _HYPOT(mate.x - bx, mate.y - by)
            if raw_d < 55.0 or raw_d > 640.0:
                continue
            t_lead = _clamp(raw_d / 6.5, 3.0, 14.0)
            lx = _clamp(mate.x + mate.vx * t_lead, -pw + 45.0, pw - 32.0)
            ly = _clamp(mate.y + mate.vy * t_lead, -ph + 32.0, ph - 32.0)
            blk = _lane_blocked(bx, by, lx, ly, opp_players, 20.0)
            if blk >= 0.78:
                continue

            gb1 = _lane_blocked(lx, ly, pw, -78.0, opp_players, 22.0)
            gb2 = _lane_blocked(lx, ly, pw, 78.0, opp_players, 22.0)
            min_gblk = gb1 if gb1 < gb2 else gb2
            recv_space = min((_HYPOT(o.x - lx, o.y - ly) for o in opp_players), default=300.0)
            val = (lx - bx) * 0.0115 - blk * 1.90 - min_gblk * 0.85 + min(recv_space, 150.0) * 0.010
            is_tap = False
            if in_attack_corner and lx > pw - 295.0 and abs(ly) < gh + 42.0:
                val += 4.5
                is_tap = True
            elif lx > 335.0 and abs(ly) < gh + 42.0 and abs(ly - opp_gk.y) > 48.0:
                val += 3.9 + (1.6 if opp_gk.x < pw - 92.0 else 0.0)
                is_tap = True
            elif bx > 440.0 and abs(by) > 95.0 and lx > 360.0 and abs(ly) < 75.0 and min_gblk < 0.45:
                val += 3.4
                is_tap = True
            elif lx > 280.0 and abs(ly) < gh + 65.0:
                val += 1.80
            if bx < 140.0 and lx > bx + 120.0 and recv_space > 70.0 and blk < 0.48:
                val += 1.80
            if (ly * by < -1600.0) and abs(ly - by) > 120.0 and recv_space > 70.0 and lx > bx + 20.0:
                val += 1.30
            if val > best_pass_val:
                best_pass_val = val
                pass_target_slot = i
                pass_target_pt = (lx, ly)
                cross_box_tapin = is_tap

    opp_gk_off_line = opp_gk.x < pw - 105.0

    # =========================================================================
    # PER-PLAYER DECISION LOOP
    # =========================================================================
    for slot in range(5):
        p = my_players[slot]
        attrs = _OWN_ATTRS[slot]
        px, py, pvx, pvy = p.x, p.y, p.vx, p.vy
        s_ratio = p.stamina / attrs.max_stamina
        dx_b = bx - px
        dy_b = by - py
        dist_b = _HYPOT(dx_b, dy_b)
        can_k = (dist_b <= _MAX_KICK_DIST) and (p.kick_cooldown == 0)

        tx, ty = px, py
        arrive_tau = 5.5
        arrive_r_sq = 4.0
        want_spr = False
        want_kick = False
        k_tier = _TIER_STD
        k_curve = 0

        # ---------------------------------------------------------------------
        # ROLE 0: CANNON SWEEPER-KEEPER (Disciplined Angle-Bisector + Clamp)
        # ---------------------------------------------------------------------
        if slot == 0:
            gk_tti, gk_ix, gk_iy, _, _ = mate_intercepts[0]
            if threat_t >= 0:
                save_t = threat_t if threat_t < gk_tti else gk_tti
                if save_t > n_traj:
                    save_t = n_traj
                sx = txs[save_t]
                sy = tys[save_t]
                if sx > -pw + 95.0:
                    sx = _clamp(txs[threat_t], -pw + 18.0, -pw + 34.0)
                    sy = _clamp(tys[threat_t], -gh + 10.0, gh - 10.0)
                else:
                    sx = _clamp(sx - 2.0, -pw + 18.0, -pw + 38.0)
                    sy = _clamp(sy, -gh + 10.0, gh - 10.0)
                if bx < -650.0:
                    sx = min(sx, max(-pw + 18.0, bx - 4.0))
                tx, ty = sx, sy
                arrive_tau = 2.0
                want_spr = threat_t <= gk_tti + 9 and (s_ratio > 0.46 or (threat_t <= gk_tti + 4 and bx < -560.0 and s_ratio > 0.34))
            elif bx < -630.0 and abs(by) < gh + 45.0:
                if gk_tti + 3 <= min_opp_tti and gk_ix > -pw + 12.0 and gk_ix < -pw + 50.0:
                    tx = _clamp(gk_ix - 10.0, -pw + 18.0, -pw + 38.0)
                    ty = _clamp(gk_iy, -gh - 12.0, gh + 12.0)
                    arrive_tau = 2.0
                    want_spr = s_ratio > 0.48 and _HYPOT(tx - px, ty - py) > 32.0
                else:
                    tx = max(-pw + 18.0, min(-pw + 30.0, bx - 6.0)) if bx > -pw + 26.0 else -pw + 18.0
                    ty = _clamp(by * 0.72, -gh + 10.0, gh - 10.0)
                    arrive_tau = 2.3
                    want_spr = s_ratio > 0.48 and abs(py - ty) > 32.0
            elif bx < -520.0 and gk_ix < -pw + 55.0 and abs(gk_iy) <= gh - 14.0 and gk_tti + 14 < min_opp_tti and gk_tti <= my_min_tti:
                tx = _clamp(gk_ix - 12.0, -pw + 20.0, -pw + 38.0)
                ty = _clamp(gk_iy, -gh + 12.0, gh - 12.0)
                arrive_tau = 2.6
                want_spr = False
            elif chase_game and bx > 260.0 and we_have_control and min_opp_tti > my_min_tti + 12:
                tx = _clamp(bx - 430.0, -480.0, -180.0)
                ty = _clamp(by * 0.35, -85.0, 85.0)
                arrive_tau = 5.5
                arrive_r_sq = 100.0
            else:
                tx, ty = _gk_angle_bisector_pos(bx, by, bvx, bvy, pw, gh)
                arrive_tau = 4.6
                arrive_r_sq = 144.0 if bx > 0.0 else 25.0
                want_spr = px > -pw + 140.0 and bx < 0.0 and bvx < -1.5 and s_ratio > 0.42
            if bx < 150.0:
                tx = min(tx, -pw + 38.0)

            if can_k and dist_b > 1e-4:
                nx, ny = dx_b / dist_b, dy_b / dist_b
                vx_a, vy_a, _ = _kick_vel(nx, ny, bvx, bvy, ball.omega, _TIER_STD, 0, p.stamina, attrs)
                vx_p, vy_p, _ = _kick_vel(nx, ny, bvx, bvy, ball.omega, _TIER_PWR, 0, p.stamina, attrs)
                if not _is_own_goal_risk(bx, by, vx_a, vy_a, pw, gh):
                    if vx_a > 0.45:
                        want_kick = True
                        k_tier = _TIER_PWR if (s_ratio >= 0.72 and (opp_ball_dist < 75.0 or bvx < -4.0)) else _TIER_STD
                    elif nx > 0.22 and (bvx < -1.0 or bx < -665.0) and not _is_own_goal_risk(bx, by, vx_p, vy_p, pw, gh):
                        want_kick = True
                        k_tier = _TIER_PWR if (vx_p > 0.25 and s_ratio >= 0.56) else _TIER_STD
                    elif abs(by) > gh - 15.0 and nx > -0.15 and vy_a * by > 1.2:
                        want_kick = True
                        k_tier = _TIER_STD

        # ---------------------------------------------------------------------
        # ROLE 1: PRIMARY BALL CARRIER / FINISHER
        # ---------------------------------------------------------------------
        elif slot == best_prim:
            p_tti, ix, iy, ivx, ivy = mate_intercepts[slot]
            contested = min_opp_tti <= p_tti + 5
            in_def_danger = (bx < -220.0) and (min_opp_tti <= p_tti + 10)
            in_shoot_zone = ((bx > 130.0) or (opp_gk_off_line and bx > 10.0)) and (abs(by) < gh + 165.0) and (not in_attack_corner)

            shot_y, shot_blk, gk_margin = _best_goal_shot_aim(ix, iy, opp_players, opp_gk, pw, gh)
            want_pass = False

            if in_def_danger:
                if pass_target_slot != -1 and pass_target_pt[0] > bx + 110.0:
                    aim_x, aim_y = pass_target_pt
                    want_pass = True
                else:
                    aim_x = min(pw - 120.0, bx + 460.0)
                    best_clr_y = 0.0
                    best_clr_b = 9e9
                    for cy_cand in (-145.0, 0.0, 145.0):
                        cb = _lane_blocked(ix, iy, aim_x, cy_cand, opp_players, 24.0)
                        if cb < best_clr_b:
                            best_clr_b = cb
                            best_clr_y = cy_cand
                    aim_y = best_clr_y
            elif in_attack_corner:
                if pass_target_slot != -1:
                    aim_x, aim_y = pass_target_pt
                    want_pass = True
                else:
                    aim_x, aim_y = pw - 145.0, (-28.0 if by > 0.0 else 28.0)
            elif in_shoot_zone:
                aim_x, aim_y = pw, shot_y
                if pass_target_slot != -1 and cross_box_tapin and abs(by) > 50.0 and not (bx > 515.0 and shot_blk < 0.28 and gk_margin > 6.0):
                    aim_x, aim_y = pass_target_pt
                    want_pass = True
                elif shot_blk > 0.58 and pass_target_slot != -1 and best_pass_val > 1.15 and not (rebound_ready and bx > 450.0 and shot_blk < 0.80):
                    aim_x, aim_y = pass_target_pt
                    want_pass = True
            elif pass_target_slot != -1 and bx > -320.0 and (opp_ball_dist < 145.0 or best_pass_val > 0.95):
                aim_x, aim_y = pass_target_pt
                want_pass = True
            elif 90.0 < bx < 525.0 and shot_blk > 0.38 and opp_ball_dist > 65.0:
                top_b = _lane_blocked(ix, iy, min(pw - 110.0, ix + 240.0), -145.0, opp_players, 25.0)
                bot_b = _lane_blocked(ix, iy, min(pw - 110.0, ix + 240.0), 145.0, opp_players, 25.0)
                aim_x = min(pw - 95.0, ix + 250.0)
                aim_y = (-145.0 if top_b <= bot_b else 145.0)
            else:
                aim_x, aim_y = pw, shot_y * 0.65

            gx, gy = aim_x - ix, aim_y - iy
            gl = max(1e-4, _HYPOT(gx, gy))
            aim_nx, aim_ny = gx / gl, gy / gl

            if (not we_have_control) and bx < 220.0 and abs(by) > 60.0:
                sn_x = aim_nx
                sn_y = aim_ny + (-0.18 if by > 0.0 else 0.18)
                sl = max(1e-4, _HYPOT(sn_x, sn_y))
                strike_nx, strike_ny = sn_x / sl, sn_y / sl
            else:
                strike_nx, strike_ny = _velocity_comp_kick_dir(aim_nx, aim_ny, ivx, ivy, attrs.max_kick_strength)

            strike_dist = _PLAYER_RADIUS + _BALL_RADIUS * 0.70
            app_x = ix - strike_nx * strike_dist
            app_y = iy - strike_ny * strike_dist
            behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
            perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

            if behind_ball > -5.0:
                if perp_err < 17.0 and dist_b < 88.0:
                    tx, ty = ix + strike_nx * 6.0, iy + strike_ny * 6.0
                    arrive_tau = 1.8 if contested else 2.2
                else:
                    tx, ty = app_x, app_y
                    arrive_tau = 2.2 if contested else 3.0
            else:
                side_s = -1.0 if py < iy else 1.0
                if abs(py - iy) < 10.0:
                    side_s = -1.0 if iy > 0.0 else 1.0
                if iy < -ph + 48.0:
                    side_s = 1.0
                elif iy > ph - 48.0:
                    side_s = -1.0
                arc_r = (_PLAYER_RADIUS + _BALL_RADIUS + 8.0) if (bx < 0.0 or opp_ball_dist < 90.0) else (_PLAYER_RADIUS + _BALL_RADIUS + 15.0)
                tx = ix - strike_nx * (strike_dist + 8.0) - strike_ny * (side_s * arc_r)
                ty = iy - strike_ny * (strike_dist + 8.0) + strike_nx * (side_s * arc_r)
                arrive_tau = 2.2 if (bx < 0.0 or contested) else 2.8

            tx = _clamp(tx, -pw + 12.0, pw - 12.0)
            ty = _clamp(ty, -ph + 6.0, ph - 6.0)
            arrive_r_sq = 1.0

            stam_floor = 0.58 if (in_def_danger or chase_game) else 0.68
            want_spr = s_ratio > stam_floor and (
                (in_def_danger and dist_b > 52.0)
                or (contested and dist_b > 56.0)
                or (bx > 150.0 and we_have_control and dist_b > 72.0)
            )

            if can_k and dist_b > 1e-4 and not (goal_bound_now and bspeed > 3.8):
                nx, ny = dx_b / dist_b, dy_b / dist_b
                if state.tick > 8400 and protect_lead and bx > 430.0 and abs(by) > 165.0 and nx >= -0.15:
                    want_kick = True
                    k_tier = _TIER_SOFT
                else:
                    urg = (opp_ball_dist < 88.0) or (min_opp_tti <= p_tti + 6)
                    want_kick, k_tier, k_curve = _decide_outfield_kick(
                        bx, by, bvx, bvy, ball.omega, bspeed, nx, ny,
                        p.stamina, s_ratio, attrs, pw, ph, gh,
                        opp_players, opp_gk.slot, mem.opp_gk_peak_spd, opp_ball_dist,
                        in_attack_corner, want_pass, aim_x, aim_y, aim_nx, aim_ny, urg, True,
                    )

        # ---------------------------------------------------------------------
        # ROLE 2: DEDICATED CATENACCIO FIXO (Slot 1)
        # ---------------------------------------------------------------------
        elif slot == fixo_slot:
            f_tti, f_ix, f_iy, _, _ = mate_intercepts[slot]
            fixo_cap = 35.0 if protect_lead else (165.0 if chase_game else 145.0)
            if f_tti <= 14 and f_tti <= min_opp_tti + 1 and bx < 200.0:
                if px > f_ix + 6.0 and f_ix > -pw + 55.0:
                    f_side = 1.0 if f_iy < -ph + 48.0 else (-1.0 if f_iy > ph - 48.0 else (-1.0 if py < f_iy else 1.0))
                    tx = f_ix - 24.0
                    ty = f_iy + f_side * 32.0
                else:
                    tx, ty = f_ix - 12.0, f_iy
                arrive_tau = 2.4
            elif bx < -340.0 and (not we_have_control):
                if abs(by) > 165.0:
                    tx = _clamp(bx - 75.0, -pw + 80.0, -210.0)
                    ty = _clamp(by * 0.36, -78.0, 78.0)
                else:
                    tx = _clamp(bx - 80.0, -pw + 75.0, -195.0)
                    ty = _clamp(by * 0.42, -82.0, 82.0)
                arrive_tau = 3.2
            elif we_have_control or bx > -150.0:
                tx = _clamp(bx - 125.0, -pw + 220.0, fixo_cap)
                ty = _clamp(by * 0.40, -120.0, 120.0)
                arrive_tau = 4.6
            else:
                shift = -25.0 if protect_lead else 0.0
                tx = _clamp(bx - 125.0 + shift, -pw + 145.0, 85.0)
                ty = _clamp(by * 0.46, -125.0, 125.0)
                if danger_opp.x < bx - 30.0 and danger_opp.x < -120.0 and abs(danger_opp.y) < 170.0:
                    if danger_opp.x - 28.0 < tx:
                        tx = max(-pw + 110.0, danger_opp.x - 28.0)
                    ty = ty * 0.50 + danger_opp.y * 0.50
                arrive_tau = 4.0

            want_spr = s_ratio > 0.64 and (
                (f_tti <= 14 and f_tti <= min_opp_tti + 1 and bx < 160.0 and dist_b > 54.0)
                or (not we_have_control and bx < -260.0 and px > bx + 20.0)
                or px > fixo_cap + 65.0
            )

            if can_k and dist_b > 1e-4:
                nx, ny = dx_b / dist_b, dy_b / dist_b
                if pass_target_slot != -1 and pass_target_slot != fixo_slot and bx > -480.0:
                    fgx, fgy = pass_target_pt[0] - bx, pass_target_pt[1] - by
                    fgl = max(1e-4, _HYPOT(fgx, fgy))
                    f_urg = (opp_ball_dist < 88.0) or (min_opp_tti <= f_tti + 6)
                    want_kick, k_tier, k_curve = _decide_outfield_kick(
                        bx, by, bvx, bvy, ball.omega, bspeed, nx, ny,
                        p.stamina, s_ratio, attrs, pw, ph, gh,
                        opp_players, opp_gk.slot, mem.opp_gk_peak_spd, opp_ball_dist,
                        False, True, pass_target_pt[0], pass_target_pt[1], fgx / fgl, fgy / fgl, f_urg, False,
                    )
                else:
                    vx_a, vy_a, _ = _kick_vel(nx, ny, bvx, bvy, ball.omega, _TIER_STD, 0, p.stamina, attrs)
                    if not _is_own_goal_risk(bx, by, vx_a, vy_a, pw, gh):
                        min_fx_v = 0.35 if bx < 0.0 else 0.70
                        if vx_a > min_fx_v:
                            want_kick = True
                            k_tier = _TIER_PWR if ((bx < -280.0 and opp_ball_dist < 85.0 and s_ratio >= 0.62) or (bx > 120.0 and s_ratio >= 0.52)) else _TIER_STD

        # ---------------------------------------------------------------------
        # ROLE 3 & 4: ALAS (WING OVERLOAD / SEGUNDO PALO / COMPACT SUPPORT)
        # ---------------------------------------------------------------------
        else:
            is_top = slot == ala_top
            lane_sign = -1.0 if is_top else 1.0
            ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
            w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_intercepts[slot]

            if w_tti <= 13 and w_tti <= min_opp_tti + 1 and bx > 85.0:
                w_shot_y, _, _ = _best_goal_shot_aim(w_ix, w_iy, opp_players, opp_gk, pw, gh)
                wgx, wgy = pw - w_ix, w_shot_y - w_iy
                wgl = max(1e-4, _HYPOT(wgx, wgy))
                wsnx, wsny = _velocity_comp_kick_dir(wgx / wgl, wgy / wgl, w_ivx, w_ivy, attrs.max_kick_strength)
                wdist = _PLAYER_RADIUS + _BALL_RADIUS * 0.68
                tx = w_ix - wsnx * wdist
                ty = w_iy - wsny * wdist
                arrive_tau = 2.4
                want_spr = s_ratio > 0.62 and dist_b > 60.0
            elif attack_shot_live:
                if not ball_on_my_side:
                    tx, ty = pw - 98.0, lane_sign * 50.0
                    arrive_tau = 3.2
                else:
                    tx, ty = pw - 148.0, lane_sign * 26.0
                    arrive_tau = 3.5
                want_spr = s_ratio > 0.64 and _HYPOT(tx - px, ty - py) > 115.0
            elif we_have_control or bx > 160.0:
                if not ball_on_my_side:
                    # Segundo Palo blind-side far-post finisher
                    if bx > 260.0:
                        tx = _clamp(bx + 170.0, 420.0, pw - 78.0)
                        ty = lane_sign * _clamp(88.0 - max(0.0, (bx - 240.0) * 0.22), 38.0, 92.0)
                    elif bx > 140.0:
                        tx = _clamp(bx + 150.0, 390.0, pw - 86.0)
                        ty = lane_sign * _clamp(94.0 - max(0.0, (bx - 220.0) * 0.20), 42.0, 98.0)
                    else:
                        tx = _clamp(bx + 260.0, 20.0, pw - 95.0)
                        ty = lane_sign * 135.0
                    arrive_tau = 5.2
                else:
                    # Ball-side Wing Overload & Cutback / Second-Ball Trailer (never overrun ball!)
                    if in_attack_corner:
                        tx, ty = pw - 155.0, -lane_sign * 24.0
                        arrive_tau = 5.0
                    elif bx > 350.0:
                        tx = _clamp(bx - 55.0, 340.0, pw - 165.0)
                        ty = lane_sign * 76.0
                        arrive_tau = 5.4
                    else:
                        tx = _clamp(bx - 45.0, -160.0, pw - 170.0)
                        ty = lane_sign * 165.0
                        arrive_tau = 5.8
                want_spr = s_ratio > 0.68 and bx > 160.0 and we_have_control and _HYPOT(tx - px, ty - py) > 155.0
            else:
                if ball_on_my_side:
                    if trap_active:
                        tx = _clamp(bx - 42.0, -pw + 155.0, 160.0)
                        ty = _clamp(by - lane_sign * 35.0, -ph + 50.0, ph - 50.0)
                        arrive_tau = 3.6
                    elif bx < -120.0:
                        tx = _clamp(bx - 48.0, -pw + 135.0, 40.0)
                        ty = _clamp(by * 0.60 + lane_sign * 36.0, -ph + 48.0, ph - 48.0)
                        arrive_tau = 4.2
                    else:
                        tx = _clamp(bx - 65.0, -pw + 190.0, 180.0)
                        ty = _clamp(by * 0.65 + lane_sign * 40.0, -ph + 55.0, ph - 55.0)
                        arrive_tau = 5.4
                else:
                    if far_post_threat is not None and (far_post_threat[1] * lane_sign > 0.0) and far_post_threat[0] < -160.0:
                        tx = _clamp(far_post_threat[0] - 28.0, -pw + 115.0, 100.0)
                        ty = _clamp(far_post_threat[1] * 0.78, -115.0, 115.0)
                        arrive_tau = 3.8
                    elif bx < -120.0:
                        tx = _clamp(bx + 115.0, -pw + 150.0, -140.0)
                        ty = lane_sign * 68.0
                        arrive_tau = 4.4
                    else:
                        tx = _clamp(bx - 40.0, -140.0, 200.0)
                        ty = lane_sign * 95.0
                        arrive_tau = 5.6
                if (not we_have_control) and bx < -150.0 and px > bx + 40.0 and s_ratio > 0.48:
                    want_spr = True
                elif bx < -240.0 and px > tx + 100.0 and s_ratio > 0.62:
                    want_spr = True

            if can_k and dist_b > 1e-4 and not (goal_bound_now and bspeed > 3.8):
                nx, ny = dx_b / dist_b, dy_b / dist_b
                if pass_target_slot != -1 and pass_target_slot != slot:
                    al_aim_x, al_aim_y = pass_target_pt
                    al_want_pass = True
                elif bx > 260.0 and abs(by) > 125.0:
                    al_aim_x, al_aim_y = pw - 125.0, 0.0
                    al_want_pass = True
                else:
                    al_shot_y, _, _ = _best_goal_shot_aim(bx, by, opp_players, opp_gk, pw, gh)
                    al_aim_x, al_aim_y = pw, al_shot_y
                    al_want_pass = False
                agx, agy = al_aim_x - bx, al_aim_y - by
                agl = max(1e-4, _HYPOT(agx, agy))
                al_urg = (opp_ball_dist < 88.0) or (min_opp_tti <= w_tti + 6)
                want_kick, k_tier, k_curve = _decide_outfield_kick(
                    bx, by, bvx, bvy, ball.omega, bspeed, nx, ny,
                    p.stamina, s_ratio, attrs, pw, ph, gh,
                    opp_players, opp_gk.slot, mem.opp_gk_peak_spd, opp_ball_dist,
                    in_attack_corner, al_want_pass, al_aim_x, al_aim_y, agx / agl, agy / agl, al_urg, False,
                )

        # --- Non-Primary Ball-Collision Avoidance (prevent +X backward bump!) ---
        if slot != 0 and slot != best_prim and not want_kick:
            seg_x = tx - px
            seg_y = ty - py
            seg_sq = seg_x * seg_x + seg_y * seg_y
            if seg_sq > 1e-4 and px > bx - 14.0:
                t_b = _clamp(((bx - px) * seg_x + (by - py) * seg_y) / seg_sq, 0.0, 1.0)
                cx = px + seg_x * t_b
                cy = py + seg_y * t_b
                cdx = cx - bx
                cdy = cy - by
                if cdx * cdx + cdy * cdy < 44.0 * 44.0:
                    arc_dir = -1.0 if py < by else 1.0
                    if by < -ph + 58.0:
                        arc_dir = 1.0
                    elif by > ph - 58.0:
                        arc_dir = -1.0
                    ty = _clamp(by + arc_dir * 52.0, -ph + 14.0, ph - 14.0)
                    tx = _clamp(tx, -pw + 16.0, pw - 16.0)

        # --- Anti-Clumping Teammate Separation ---
        if slot != 0:
            sep_x = 0.0
            sep_y = 0.0
            min_sep = 34.0 if slot == best_prim else 48.0
            min_sep_sq = min_sep * min_sep
            for j in range(5):
                if j == slot:
                    continue
                mj = my_players[j]
                sdx = px - mj.x
                sdy = py - mj.y
                sd2 = sdx * sdx + sdy * sdy
                if 1e-6 < sd2 < min_sep_sq:
                    sd = _SQRT(sd2)
                    push = (min_sep - sd) * 1.1
                    sep_x += (sdx / sd) * push
                    sep_y += (sdy / sd) * push
            tx += sep_x
            ty += sep_y

        eff_accel = attrs.cruise_accel * (attrs.sprint_mult if want_spr else 1.0)
        max_spd = eff_accel * 24.0
        bits = _steer_vel(px, py, pvx, pvy, tx, ty, arrive_tau, max_spd, eff_accel, arrive_r_sq=arrive_r_sq, sprint=want_spr)
        if want_kick:
            bits = (bits & ~sdk.KICK_POWER_MASK) | _INPUT_KICK | (k_tier << 6)
            curves[slot] = k_curve
        inputs[slot] = bits

    return inputs, curves


if __name__ == "__main__":
    sdk.run_bot(TEAM_NAME, ROSTER, step_fn, reset_fn=reset_fn, init_fn=init_fn)
