"""BastionePressFC — Tournament v7 Bot (team_02, v11).

Built from scratch on top of `bots/tournament_v7/haxball_sdk.py`.
Synthesizes four tactical pillars with exact 64-tick Magnus kinematics:
  1. High-Press Gegenpressing & Stamina Waves (hysteresis Wave-1 press + rotational recovery)
  2. Low-Block Catenaccio & Counter-Trap (compact defensive shell + vertical breaks)
  3. Set-Piece Kickoff & Dead-Ball Specialist (forward half-space blitzes + restart traps)
  4. Tempo Control & Fatigue-Exploit Possession (golden-band stamina + corner-pinning)
"""

from __future__ import annotations

import gc
import math
import sys
from pathlib import Path

_V7_DIR = Path(__file__).resolve().parent.parent
if str(_V7_DIR) not in sys.path:
    sys.path.insert(0, str(_V7_DIR))

import haxball_sdk as sdk  # noqa: E402

TEAM_NAME = "BastionePressFC"

# Zero-sum 6-stat roster (cruise, sprint, kick, stamina, regen, finesse; sum == 0.0)
ROSTER: list[dict[str, float]] = [
    {"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -1.00, "regen": -0.84, "finesse": -1.00},
    {"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -0.84, "regen": -1.00, "finesse": -1.00},
    {"cruise": 1.00, "sprint": 0.40, "kick": 1.00, "stamina": -0.40, "regen": -1.00, "finesse": -1.00},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.20, "regen": -1.00, "finesse": -0.20},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.20, "regen": -1.00, "finesse": -0.20},
]

_MY_ATTRS: tuple[sdk.PlayerAttributes, ...] = tuple(
    sdk.resolve_player_stats(w) for w in ROSTER
)

_PW = sdk.HUGE_PITCH_HALF_WIDTH      # 750.0
_PH = sdk.HUGE_PITCH_HALF_HEIGHT     # 320.0
_GH = sdk.HUGE_GOAL_HALF_HEIGHT      # 105.0
_PR = sdk.PLAYER_RADIUS              # 15.0
_BR = sdk.BALL_RADIUS                # 10.0
_POST_R = sdk.GOALPOST_RADIUS        # 8.0
_PDAMP = sdk.PLAYER_DAMPING          # 0.96
_BDAMP = sdk.BALL_DAMPING            # 0.99
_BDAMP3 = _BDAMP * _BDAMP * _BDAMP
_MAG = sdk.MAGNUS_COEF               # 0.015
_SDAMP = sdk.SPIN_DAMPING            # 0.985
_SDAMP3 = _SDAMP * _SDAMP * _SDAMP
_WRET = sdk.WALL_SPIN_RETENTION      # 0.50
_WENG = sdk.WALL_ENGLISH_COEF        # 0.08
_MAX_MATCH_TICKS = 10800

_TRAJ_TICKS = 56
_DRIFT_FACTOR: list[float] = [0.0] * (_TRAJ_TICKS + 1)
_BASE_REACH: list[float] = [0.0] * (_TRAJ_TICKS + 1)
_d = 1.0
for _t in range(1, _TRAJ_TICKS + 1):
    _d *= _PDAMP
    _df = (1.0 - _d) / (1.0 - _PDAMP) * _PDAMP
    _DRIFT_FACTOR[_t] = _df
    _BASE_REACH[_t] = (_t - (1.0 - _d) / (1.0 - _PDAMP))  # multiply by max_speed

_IN_NONE = sdk.INPUT_NONE
_TIER_STD = sdk.KICK_TIER_STANDARD
_TIER_SOFT = sdk.KICK_TIER_SOFT
_TIER_MED = sdk.KICK_TIER_MEDIUM
_TIER_PWR = sdk.KICK_TIER_POWER
_KICK_STD = sdk.KICK_BITS_STANDARD
_KICK_SOFT = sdk.KICK_BITS_SOFT
_KICK_MED = sdk.KICK_BITS_MEDIUM
_KICK_PWR = sdk.KICK_BITS_POWER

_SHOT_CURVES: tuple[int, ...] = (0, -65, 65, -100, 100)
_hypot = math.hypot
_sqrt = math.sqrt


class MatchMem:
    """Per-match tactical memory & blind opponent scouting state."""

    __slots__ = (
        "opp_max_stam",
        "opp_gk_slot",
        "opp_gk_spd_scale",
        "we_had_ball",
        "gegenpress_until",
        "camp_ticks",
        "last_phase",
        "ko_play",
        "prim_slot",
        "fixo_slot",
    )

    def __init__(self) -> None:
        self.opp_max_stam: list[float] = [1.0, 1.0, 1.0, 1.0, 1.0]
        self.opp_gk_slot: int = 0
        self.opp_gk_spd_scale: float = 1.08
        self.we_had_ball: bool = False
        self.gegenpress_until: int = -1
        self.camp_ticks: int = 0
        self.last_phase: int = -1
        self.ko_play: int = 0
        self.prim_slot: int = 3
        self.fixo_slot: int = 1


_PREDICTOR: sdk.BallPredictor | None = None
_MATCHES: dict[int, MatchMem] = {}
_OUT_INPUTS: list[int] = [0, 0, 0, 0, 0]
_OUT_CURVES: list[int] = [0, 0, 0, 0, 0]

# Reusable per-tick buffers (zero allocations in hot loop)
_MATE_TTI: list[tuple[int, float, float, float, float]] = [(0, 0.0, 0.0, 0.0, 0.0)] * 5
_OPP_TTI_BEST: list[int] = [60] * 5


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _compute_tti_traj(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    max_spd: float,
    xs: list[float],
    ys: list[float],
    vxs: list[float],
    vys: list[float],
    n_traj: int,
    reach_bonus: float = 27.0,
) -> tuple[int, float, float, float, float]:
    """Closed-form earliest intercept tick + state along `BallPredictor` trajectory."""
    b0x, b0y = xs[0], ys[0]
    dx0 = b0x - px
    dy0 = b0y - py
    if dx0 * dx0 + dy0 * dy0 <= reach_bonus * reach_bonus:
        return 0, b0x, b0y, vxs[0], vys[0]

    if n_traj == 0:
        dist = math.hypot(dx0, dy0)
        est = int(dist / max(max_spd * 0.9, 1.8)) + 3
        return est, b0x, b0y, vxs[0], vys[0]

    df_arr = _DRIFT_FACTOR
    br_arr = _BASE_REACH
    # Stride-4 coarse scan + exact 1-tick refinement (nearly 2x faster, bit-identical)
    for t in range(4, n_traj + 1, 4):
        bx = xs[t]
        by = ys[t]
        df = df_arr[t]
        ex = bx - (px + pvx * df)
        ey = by - (py + pvy * df)
        r = max_spd * br_arr[t] + reach_bonus
        if ex * ex + ey * ey <= r * r:
            for k in range(t - 3, t):
                bkx, bky = xs[k], ys[k]
                dfk = df_arr[k]
                ekx = bkx - (px + pvx * dfk)
                eky = bky - (py + pvy * dfk)
                rk = max_spd * br_arr[k] + reach_bonus
                if ekx * ekx + eky * eky <= rk * rk:
                    return k, bkx, bky, vxs[k], vys[k]
            return t, bx, by, vxs[t], vys[t]

    # Check tail ticks if n_traj not divisible by 4
    rem_start = (n_traj // 4) * 4 + 1
    for k in range(rem_start, n_traj + 1):
        bkx, bky = xs[k], ys[k]
        dfk = df_arr[k]
        ekx = bkx - (px + pvx * dfk)
        eky = bky - (py + pvy * dfk)
        rk = max_spd * br_arr[k] + reach_bonus
        if ekx * ekx + eky * eky <= rk * rk:
            return k, bkx, bky, vxs[k], vys[k]

    lx, ly = xs[n_traj], ys[n_traj]
    dist = math.hypot(lx - px, ly - py)
    est = int(dist / max(max_spd * 0.9, 1.8)) + 4
    return (est if est > n_traj else n_traj + 1), lx, ly, vxs[n_traj], vys[n_traj]


def _steer(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    *,
    arrive_r: float = 2.0,
    brake: float = 0.85,
    sprint: bool = False,
) -> int:
    return sdk.steer_to_point(
        px, py, pvx, pvy, tx, ty,
        damping=_PDAMP, arrive_radius=arrive_r, brake_lead=brake, sprint=sprint,
    )


def _vel_comp_kick_dir(
    aim_nx: float,
    aim_ny: float,
    bvx: float,
    bvy: float,
    kick_str: float,
) -> tuple[float, float]:
    """Compute unit kick normal so `(bvel + kick_str * u)` aligns with `(aim_nx, aim_ny)`."""
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny

    u_perp_x = -v_perp_x / max(kick_str, 1.0)
    u_perp_y = -v_perp_y / max(kick_str, 1.0)
    u_perp_mag = math.hypot(u_perp_x, u_perp_y)
    if u_perp_mag > 0.72:
        sc = 0.72 / u_perp_mag
        u_perp_x *= sc
        u_perp_y *= sc
        u_perp_mag = 0.72

    u_par = math.sqrt(max(0.01, 1.0 - u_perp_mag * u_perp_mag))
    ux = u_par * aim_nx + u_perp_x
    uy = u_par * aim_ny + u_perp_y
    ul = max(1e-6, math.hypot(ux, uy))
    return ux / ul, uy / ul


def _lane_blocked_score(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opps: list[sdk.PlayerView],
    corridor_r: float = 22.0,
    ignore_slot: int = -1,
) -> float:
    """Inlined blockage score (`0.0` = clear, `>= 1.0` = blocked)."""
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 1e-6:
        return 0.0
    inv_ab = 1.0 / ab_len_sq
    block = 0.0
    _sqrt = math.sqrt
    for o in opps:
        if o.slot == ignore_slot:
            continue
        pox = o.x + o.vx * 4.5
        poy = o.y + o.vy * 4.5
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_ab
        if 0.04 < t < 0.98:
            cx = ax + abx * t
            cy = ay + aby * t
            dx = pox - cx
            dy = poy - cy
            d2 = dx * dx + dy * dy
            eff_r = corridor_r + t * 20.0
            if d2 < eff_r * eff_r:
                block += 1.0 - _sqrt(d2) / eff_r
    return block


def _is_own_goal_risk(bx: float, by: float, vx_a: float, vy_a: float) -> bool:
    """Return True if post-kick velocity threatens own goal."""
    if vx_a >= -0.15:
        return False
    if bx < -_PW + 260.0 and vx_a < -0.9 and abs(by) < _GH + 85.0:
        return True
    # Fast ray crossing check to x = -PW + 12
    x = bx
    y = by
    cvx = vx_a
    cvy = vy_a
    max_y = _PH - _BR
    for _ in range(56):
        x += cvx
        y += cvy
        cvx *= _BDAMP
        cvy *= _BDAMP
        if y > max_y:
            y = max_y - (y - max_y) * 0.5
            cvy = -abs(cvy) * 0.5
        elif y < -max_y:
            y = -max_y + (-max_y - y) * 0.5
            cvy = abs(cvy) * 0.5
        if x <= -_PW + 12.0:
            return abs(y) <= _GH + 44.0
        if cvx >= -0.1:
            break
    return False


def _trace_shot_fast(
    bx: float,
    by: float,
    nvx: float,
    nvy: float,
    nomega: float,
    opp_data: list[tuple[int, float, float, float, float]],
    opp_gk_slot: int,
    opp_gk_spd_scale: float,
) -> tuple[bool, float, float, float]:
    """Stride-3 curved shot + wall-english tracer (squared-distance inner loop)."""
    x = bx
    y = by
    vx = nvx
    vy = nvy
    omega = nomega
    goal_x = _PW + _BR
    safe_gh = _GH - _POST_R - _BR - 2.0  # 85.0
    min_d2 = 1e9
    gk_max_spd = 3.60 * opp_gk_spd_scale
    mag3 = 3.0 * _MAG

    for t in range(3, 61, 3):
        if omega != 0.0:
            k = mag3 * omega
            vx, vy = vx - k * vy, vy + k * vx
        prev_x = x
        prev_y = y
        x += vx * 3.0
        y += vy * 3.0

        if y < -_PH + _BR:
            y = -_PH + _BR + (-_PH + _BR - y)
            if vy < 0.0:
                spd = _sqrt(vx * vx + vy * vy)
                vy = -vy
                if omega != 0.0:
                    vx -= _WENG * omega * spd
                    omega *= _WRET
        elif y > _PH - _BR:
            y = _PH - _BR - (y - (_PH - _BR))
            if vy > 0.0:
                spd = _sqrt(vx * vx + vy * vy)
                vy = -vy
                if omega != 0.0:
                    vx += _WENG * omega * spd
                    omega *= _WRET

        if x >= goal_x:
            frac = (goal_x - prev_x) / max(x - prev_x, 1e-6)
            cross_y = prev_y + (y - prev_y) * frac
            cross_t = t - (2 if frac < 0.33 else (1 if frac < 0.67 else 0))
            if abs(cross_y) <= safe_gh:
                gk_margin = 12.0
                for oslot, ox, oy, ovx, ovy in opp_data:
                    if oslot == opp_gk_slot:
                        idx_t = cross_t if cross_t < _TRAJ_TICKS else _TRAJ_TICKS
                        pred_gk_y = _clamp(oy + ovy * _DRIFT_FACTOR[idx_t], -safe_gh, safe_gh)
                        gk_reach = gk_max_spd * _BASE_REACH[idx_t] * 0.76 + 19.0
                        gk_margin = abs(cross_y - pred_gk_y) - gk_reach
                        break
                min_clr = _sqrt(min_d2) - 25.0 if min_d2 < 1e8 else 999.0
                return True, cross_y, min_clr, gk_margin
            return False, cross_y, 0.0, -99.0

        if x > _PW - _BR and abs(y) > _GH - _BR:
            return False, y, 0.0, -99.0

        lead_t = (t if t < 12 else 12) * 0.6
        for oslot, ox, oy, ovx, ovy in opp_data:
            if oslot == opp_gk_slot:
                continue
            dx = x - (ox + ovx * lead_t)
            dy = y - (oy + ovy * lead_t)
            d2 = dx * dx + dy * dy
            if d2 < min_d2:
                min_d2 = d2

        vx *= _BDAMP3
        vy *= _BDAMP3
        if omega != 0.0:
            omega *= _SDAMP3
        if vx <= 0.5:
            break

    return False, y, 0.0, -99.0


def _choose_trivela_kick(
    p: sdk.PlayerView,
    attrs: sdk.PlayerAttributes,
    b: sdk.BallView,
    opps: list[sdk.PlayerView],
    opp_gk: sdk.PlayerView | None,
    mem: MatchMem,
    in_corner: bool,
) -> tuple[bool, int, int]:
    """Evaluate straight, curved, and bank shots at `can_kick`."""
    px, py = p.x, p.y
    bx, by = b.x, b.y
    dx = bx - px
    dy = by - py
    dist = math.hypot(dx, dy)
    if dist < 1e-5:
        return False, _KICK_STD, 0
    dir_x = dx / dist
    if dir_x < 0.25 or in_corner:
        return False, _KICK_STD, 0

    dir_y = dy / dist
    proj_y = by + dir_y * ((_PW - bx) / dir_x)
    opp_gk_off_line = opp_gk is not None and opp_gk.x < _PW - 105.0
    if bx < 120.0 and not (opp_gk_off_line and bx > 10.0 and abs(proj_y) <= 85.0):
        return False, _KICK_STD, 0

    sratio = p.stamina / max(attrs.max_stamina, 1e-6)
    opp_data: list[tuple[int, float, float, float, float]] = [
        (o.slot, o.x, o.y, o.vx, o.vy) for o in opps if o.x > bx - 25.0
    ]

    # Fast-exit for wide-open straight rocket
    if bx > 340.0 and abs(proj_y) <= 83.0:
        blk = _lane_blocked_score(bx, by, _PW + _BR, proj_y, opps, 20.0, ignore_slot=mem.opp_gk_slot)
        gk_clr = 999.0
        if opp_gk is not None:
            gk_clr = sdk.segment_circle_clearance(bx, by, _PW + _BR, proj_y, opp_gk.x, opp_gk.y, 18.0)
        if blk < 0.25 and (gk_clr > 16.0 or opp_gk_off_line or bx > 530.0):
            tier = _TIER_PWR if sratio >= 0.40 else _TIER_STD
            return True, sdk.make_input(sdk.INPUT_KICK, tier), 0

    if abs(proj_y) <= 125.0:
        cand_curves = _SHOT_CURVES if bx > 260.0 else (0, -65, 65)
    elif proj_y > 125.0:
        cand_curves = (0, -65, -100)
    else:
        cand_curves = (0, 65, 100)

    tier = _TIER_PWR if (sratio >= 0.42 and bx > 180.0) else _TIER_STD
    best_score = -999.0
    best_curve = 0

    for crv in cand_curves:
        if crv != 0 and (bx < 175.0 or sratio < 0.34):
            continue
        nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
            px, py, bx, by, b.vx, b.vy, b.omega,
            tier=tier, curve=crv, stamina=p.stamina, attrs=attrs,
        )
        if nvx <= 2.4:
            continue
        scores_goal, cross_y, min_clr, gk_margin = _trace_shot_fast(
            bx, by, nvx, nvy, nomega, opp_data, mem.opp_gk_slot, mem.opp_gk_spd_scale,
        )
        if not scores_goal:
            continue

        spd = math.hypot(nvx, nvy)
        score = 45.0 + spd * 2.1 + min(86.0 - abs(cross_y), 20.0) * 0.35
        if min_clr < -2.0:
            score -= 52.0
        elif min_clr < 10.0:
            score -= (10.0 - min_clr) * 1.8

        if gk_margin > 2.0:
            score += min(gk_margin, 36.0) * 0.55
        elif gk_margin < -18.0:
            score -= 22.0

        if opp_gk is not None:
            score += min(abs(cross_y - opp_gk.y), 140.0) * 0.16
        if crv != 0:
            score -= 0.8

        if score > best_score:
            best_score = score
            best_curve = crv
            if crv == 0 and min_clr > 10.0 and gk_margin > 2.0:
                return True, sdk.make_input(sdk.INPUT_KICK, tier), 0

    threshold = (28.0 if opp_gk_off_line else 31.0) if bx > 350.0 else (40.0 if bx > 210.0 else 54.0)
    if best_score >= threshold:
        return True, sdk.make_input(sdk.INPUT_KICK, tier), best_curve
    return False, _KICK_STD, 0


def _gk_angle_bisector_pos(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
) -> tuple[float, float]:
    """Exact angle-bisector GK positioning (from HalfSpaceCityFC)."""
    p1x, p1y = -_PW, -_GH + 10.0
    p2x, p2y = -_PW, _GH - 10.0
    d1x, d1y = p1x - bx, p1y - by
    d2x, d2y = p2x - bx, p2y - by
    l1 = max(1.0, math.hypot(d1x, d1y))
    l2 = max(1.0, math.hypot(d2x, d2y))
    bis_x = d1x / l1 + d2x / l2
    bis_y = d1y / l1 + d2y / l2
    bl = max(1e-4, math.hypot(bis_x, bis_y))
    bis_x /= bl
    bis_y /= bl

    ball_dist = math.hypot(bx + _PW, by)
    if bx < -260.0:
        depth = _clamp(20.0 + (ball_dist - 110.0) * 0.068, 19.0, 46.0)
    else:
        depth = _clamp(27.0 + (ball_dist - 240.0) * 0.048, 24.0, 58.0)
    if bvx < -1.75:
        depth = max(18.0, depth - 8.0)

    target_x = -_PW + depth
    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))
    if bx < -180.0:
        target_y += (by - target_y) * 0.10
    target_y = _clamp(target_y + bvy * 4.5, -_GH + 15.5, _GH - 15.5)
    return target_x, target_y


def _best_goal_aim_y(
    ix: float,
    iy: float,
    opps: list[sdk.PlayerView],
    opp_gk: sdk.PlayerView | None,
    rebound_bias: bool,
) -> tuple[float, float, float]:
    """Scan 5 sweet-spot goal-mouth targets for approach alignment."""
    safe_gy = _GH - _POST_R - _BR - 1.5  # 85.5
    c_far = safe_gy - 6.0
    c_hi = safe_gy * 0.62
    cands = (-c_far, -c_hi, 0.0, c_hi, c_far)

    gk_y = opp_gk.y if opp_gk is not None else 0.0
    gk_vy = opp_gk.vy if opp_gk is not None else 0.0
    dist_g = max(35.0, _PW - ix)
    t_flt = int(_clamp(dist_g / 6.8, 3.0, 48.0))
    pred_gk_y = _clamp(gk_y + gk_vy * _DRIFT_FACTOR[min(t_flt, 14)], -safe_gy, safe_gy)
    gk_reach = 3.60 * 1.18 * _BASE_REACH[min(t_flt, _TRAJ_TICKS)] * 0.76 + 19.0

    best_y = 0.0
    best_cost = 1e9
    best_blk = 1e9
    best_margin = -999.0

    for cy in cands:
        blk = _lane_blocked_score(ix, iy, _PW, cy, opps, 21.0)
        gk_dist = abs(cy - pred_gk_y)
        margin = gk_dist - gk_reach
        gk_pen = max(0.0, (68.0 - gk_dist) / 68.0) * 1.05
        unsav_bonus = -0.55 if margin > 6.0 else 0.0
        corner_bonus = -0.14 * (abs(cy) / max(1.0, safe_gy))
        far_reb = -0.18 if (rebound_bias and iy * cy < 0.0 and abs(cy) > 25.0) else 0.0
        cost = blk + gk_pen + corner_bonus + unsav_bonus + far_reb
        if cost < best_cost:
            best_cost = cost
            best_y = cy
            best_blk = blk
            best_margin = margin

    return best_y, best_blk, best_margin


def _step_kickoff_ours(state: sdk.CanonicalState, mem: MatchMem) -> tuple[list[int], list[int]]:
    """Engineered 3-play seam-splitting kickoff playbook respecting x=0 barrier."""
    b = state.ball
    bx, by = b.x, b.y
    play = mem.ko_play
    my = state.my_players
    inputs = _OUT_INPUTS
    curves = _OUT_CURVES
    for i in range(5):
        inputs[i] = _IN_NONE
        curves[i] = 0

    gk = my[0]
    if math.hypot(-715.0 - gk.x, -gk.y) > 10.0:
        inputs[0] = _steer(gk.x, gk.y, gk.vx, gk.vy, -715.0, 0.0, arrive_r=6.0, brake=1.0)

    fx = my[1]
    inputs[1] = _steer(fx.x, fx.y, fx.vx, fx.vy, -245.0, 0.0, arrive_r=6.0, brake=1.0)

    pv = my[2]
    ko_sign = 1.0 if play != 1 else -1.0
    # Pivot holds central-opposite half-space behind circle for second-ball control
    inputs[2] = _steer(pv.x, pv.y, pv.vx, pv.vy, -85.0, -ko_sign * 95.0, arrive_r=5.0, brake=0.9, sprint=True)

    # Steep seam-splitting strike through (155, ko_sign * 265): clears opponent kickoff press cleanly!
    taker_idx = 3 if ko_sign > 0.0 else 4
    runner_idx = 4 if ko_sign > 0.0 else 3
    taker = my[taker_idx]
    runner = my[runner_idx]

    aim_x = 155.0 if play != 2 else 185.0
    aim_y = ko_sign * (265.0 if play != 2 else 245.0)
    dx, dy = aim_x - bx, aim_y - by
    dl = max(1e-4, math.hypot(dx, dy))
    ux, uy = dx / dl, dy / dl
    behind = (bx - taker.x) * ux + (by - taker.y) * uy

    if sdk.can_kick(taker.x, taker.y, bx, by, kick_cooldown=taker.kick_cooldown) and behind > 4.0:
        inputs[taker_idx] = _KICK_STD
        curves[taker_idx] = -60 if ko_sign > 0.0 else 60
    else:
        tx = bx - ux * 13.0 if behind > -3.0 else bx - ux * 15.0 - uy * (ko_sign * 22.0)
        ty = by - uy * 13.0 if behind > -3.0 else by - uy * 15.0 + ux * (ko_sign * 22.0)
        inputs[taker_idx] = _steer(taker.x, taker.y, taker.vx, taker.vy, tx, ty, arrive_r=1.5, brake=0.40, sprint=True)

    inputs[runner_idx] = _steer(runner.x, runner.y, runner.vx, runner.vy, -18.0, ko_sign * 235.0, arrive_r=4.0, brake=0.9, sprint=True)
    return inputs, curves


def _step_kickoff_opp(state: sdk.CanonicalState) -> tuple[list[int], list[int]]:
    """Anti-rocket center block + flank pressing traps on opponent restart."""
    my = state.my_players
    by = state.ball.y
    inputs = _OUT_INPUTS
    curves = _OUT_CURVES
    for i in range(5):
        curves[i] = 0

    inputs[0] = _steer(my[0].x, my[0].y, my[0].vx, my[0].vy, -715.0, 0.0, arrive_r=8.0, brake=1.0)
    inputs[1] = _steer(my[1].x, my[1].y, my[1].vx, my[1].vy, -265.0, 0.0, arrive_r=6.0, brake=1.0)
    inputs[2] = _steer(my[2].x, my[2].y, my[2].vx, my[2].vy, -112.0, by * 0.5, arrive_r=4.0, brake=1.0)
    inputs[3] = _steer(my[3].x, my[3].y, my[3].vx, my[3].vy, -48.0, -125.0, arrive_r=6.0, brake=1.0)
    inputs[4] = _steer(my[4].x, my[4].y, my[4].vx, my[4].vy, -48.0, 125.0, arrive_r=6.0, brake=1.0)
    return inputs, curves


def init_bot(cfg: sdk.InitConfig) -> None:
    global _PREDICTOR
    _PREDICTOR = sdk.BallPredictor(cfg, max_ticks=_TRAJ_TICKS)
    gc.collect()
    gc.disable()


def reset_bot(match_ids: list[int], cfg: sdk.InitConfig) -> None:
    for mid in match_ids:
        _MATCHES.pop(mid, None)
    gc.collect(0)


def step_bot(state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
    global _PREDICTOR
    if _PREDICTOR is None:
        _PREDICTOR = sdk.BallPredictor(cfg, max_ticks=_TRAJ_TICKS)
    pred = _PREDICTOR

    mid = state.match_id
    mem = _MATCHES.get(mid)
    if mem is None:
        mem = MatchMem()
        _MATCHES[mid] = mem

    tick = state.tick
    b = state.ball
    bx, by, bvx, bvy = b.x, b.y, b.vx, b.vy
    bspeed = math.hypot(bvx, bvy)
    my = state.my_players
    opps = state.opp_players

    # 1. Dead-ball active rest (free +0.66 stamina during goal celebrations!)
    if state.is_goal_scored or state.is_finished:
        for i in range(5):
            _OUT_INPUTS[i] = _IN_NONE
            _OUT_CURVES[i] = 0
        mem.last_phase = state.phase
        return _OUT_INPUTS, _OUT_CURVES

    # 2. Blind opponent scouting
    opp_gk = opps[0]
    best_gk_score = 1e18
    opp_stam_sum = 0.0
    opp_ball_dist = 999.0
    for o in opps:
        if tick <= 2:
            mem.opp_max_stam[o.slot] = max(o.stamina, o.max_stamina, 0.80)
        elif o.stamina > mem.opp_max_stam[o.slot]:
            mem.opp_max_stam[o.slot] = o.stamina
        opp_stam_sum += o.stamina / max(mem.opp_max_stam[o.slot], 0.80)
        d_b = math.hypot(o.x - bx, o.y - by)
        if d_b < opp_ball_dist:
            opp_ball_dist = d_b
        gsc = (o.x - _PW) * (o.x - _PW) + o.y * o.y
        if gsc < best_gk_score:
            best_gk_score = gsc
            opp_gk = o
    mem.opp_gk_slot = opp_gk.slot
    opp_avg_stam = opp_stam_sum * 0.2
    if math.hypot(opp_gk.x - bx, opp_gk.y - by) > 36.0:
        obs_ratio = _clamp(opp_gk.speed / 3.60, 1.0, 1.24)
        if obs_ratio > mem.opp_gk_spd_scale:
            mem.opp_gk_spd_scale = mem.opp_gk_spd_scale * 0.85 + obs_ratio * 0.15

    # 3. Kickoffs
    if state.is_our_kickoff:
        if mem.last_phase != state.phase:
            mem.ko_play = (mid + state.my_score * 3 + state.opp_score * 5) % 3
            mem.prim_slot = 3 if mem.ko_play != 1 else 4
            mem.fixo_slot = 1
        mem.last_phase = state.phase
        mem.camp_ticks = 0
        mem.gegenpress_until = -1
        return _step_kickoff_ours(state, mem)

    if state.is_opp_kickoff:
        mem.last_phase = state.phase
        mem.camp_ticks = 0
        mem.gegenpress_until = -1
        mem.prim_slot = 2
        mem.fixo_slot = 1
        return _step_kickoff_opp(state)

    mem.last_phase = state.phase

    # 4. Exact 56-tick trajectory prediction with bit-exact wall-free fast-path
    xs = pred.xs
    ys = pred.ys
    vxs = pred.vxs
    vys = pred.vys
    if bspeed <= 0.08 and abs(b.omega) <= 0.02:
        xs[0], ys[0], vxs[0], vys[0] = bx, by, bvx, bvy
        n_traj = 0
    elif abs(b.omega) <= 1e-4 and (abs(bx) + 43.0 * abs(bvx) < 712.0) and (abs(by) + 43.0 * abs(bvy) < 302.0):
        # Exact spinless wall-free geometric roll (10x faster than full BallPredictor!)
        cx, cy, cvx, cvy = bx, by, bvx, bvy
        xs[0], ys[0], vxs[0], vys[0] = cx, cy, cvx, cvy
        for t in range(1, _TRAJ_TICKS + 1):
            cx += cvx
            cy += cvy
            cvx *= 0.99
            cvy *= 0.99
            xs[t] = cx
            ys[t] = cy
            vxs[t] = cvx
            vys[t] = cvy
        n_traj = _TRAJ_TICKS
    else:
        n_traj = pred.predict(bx, by, bvx, bvy, b.omega, ticks=_TRAJ_TICKS, stop_on_goal=False)

    # 5. Compute closed-form TTI for all 5 teammates and opponents
    best_mate_tti = 999
    for i in range(5):
        p = my[i]
        sr = p.stamina / max(_MY_ATTRS[i].max_stamina, 1e-6)
        eff_spd = _MY_ATTRS[i].max_cruise_speed * (0.65 + 0.35 * sr)
        if i == 0 and bx < -400.0:
            eff_spd = _MY_ATTRS[0].max_sprint_speed * (0.65 + 0.35 * sr) * 0.85
        tti_res = _compute_tti_traj(p.x, p.y, p.vx, p.vy, eff_spd, xs, ys, vxs, vys, n_traj, 27.0)
        _MATE_TTI[i] = tti_res
        if i != 0 and tti_res[0] < best_mate_tti:
            best_mate_tti = tti_res[0]

    best_opp_tti = 999
    danger_opp = opps[0]
    best_dng_score = 1e18
    for o in opps:
        otti = _compute_tti_traj(o.x, o.y, o.vx, o.vy, 3.05, xs, ys, vxs, vys, n_traj, 27.0)[0]
        if otti < best_opp_tti:
            best_opp_tti = otti
        dsc = o.x + abs(o.y) * 0.25
        if dsc < best_dng_score:
            best_dng_score = dsc
            danger_opp = o

    we_have_control = best_mate_tti <= best_opp_tti + 2
    if mem.we_had_ball and not we_have_control and bx > -120.0:
        mem.gegenpress_until = tick + 75
    mem.we_had_ball = we_have_control

    if bx > 120.0 and we_have_control:
        mem.camp_ticks += 1
    else:
        mem.camp_ticks = 0

    rem_ticks = max(0, _MAX_MATCH_TICKS - tick)
    score_diff = state.my_score - state.opp_score
    is_gegenpress = tick <= mem.gegenpress_until and bx > -220.0
    is_lockdown = (rem_ticks < 2400 and score_diff >= 1) or (rem_ticks < 3600 and score_diff >= 2)
    is_late_surge = (rem_ticks < 2100 and score_diff <= 0) or (opp_avg_stam < 0.60 and bx > 40.0)

    # 6. Incoming shot detection for GK (strictly goal-mouth threatening trajectories)
    shot_threat = False
    shot_t = 99
    save_t = 0
    for t in range(1, n_traj + 1):
        tx_b = xs[t]
        ty_b = ys[t]
        if tx_b <= -_PW + 24.0 and vxs[t] < -0.25 and abs(ty_b) <= _GH + 18.0:
            shot_threat = True
            shot_t = t
            break
        if save_t == 0 and tx_b <= -_PW + 145.0 and vxs[t] < -0.25 and abs(ty_b) <= _GH + 32.0:
            save_t = t

    # 7. Dynamic Role Assignment with Rotational Recovery & Hysteresis
    best_prim = mem.prim_slot
    best_prim_sc = 1e18
    for i in (1, 2, 3, 4):
        tti = _MATE_TTI[i][0]
        wrong_side_pen = 3.8 if my[i].x > bx + 20.0 else 0.0
        sc = float(tti) + wrong_side_pen
        # Bias strongly against pulling Fixo Slot 1 out of defense unless closest in own defensive third
        if i == 1 and bx > -220.0:
            sc += 9.0
        if i == mem.prim_slot:
            sc -= 1.6 if (we_have_control and bvx > 1.8 and bx > 120.0) else 2.6
        if sc < best_prim_sc:
            best_prim_sc = sc
            best_prim = i
    mem.prim_slot = best_prim

    others = [i for i in (1, 2, 3, 4) if i != best_prim]

    fixo_anchor_x = _clamp(bx - 215.0, -_PW + 145.0, 92.0)
    fixo_anchor_y = _clamp(by * 0.36, -110.0, 110.0)
    fixo_slot = others[0]
    best_f_sc = 1e18
    for i in others:
        fsc = math.hypot(my[i].x - fixo_anchor_x, my[i].y - fixo_anchor_y)
        if i == 1:
            fsc -= 140.0  # Slot 1 (1.15 stam) is anchor Fixo unless acting as emergency Prim
        if i == mem.fixo_slot:
            fsc -= 35.0
        if fsc < best_f_sc:
            best_f_sc = fsc
            fixo_slot = i
    mem.fixo_slot = fixo_slot

    alas = [i for i in others if i != fixo_slot]
    if my[alas[0]].y <= my[alas[1]].y:
        ala_top, ala_bot = alas[0], alas[1]
    else:
        ala_top, ala_bot = alas[1], alas[0]

    in_attack_corner = (bx > _PW - 195.0) and (abs(by) > _GH + 12.0)
    opp_gk_off_line = opp_gk.x < _PW - 105.0
    safe_goal_y = _GH - _POST_R - _BR - 1.5

    box_poachers = 0
    for i in (ala_top, ala_bot):
        if my[i].x > 440.0 and abs(my[i].y) < 165.0:
            box_poachers += 1
    rebound_ready = (box_poachers >= 1) and (bx > 350.0)

    # Conditional Flotar: track back-door runners in own half
    far_post_threat_xy: tuple[float, float] | None = None
    if not we_have_control and bx < -90.0:
        best_fpx = 0.0
        for o in opps:
            if o.x < bx + 30.0 and o.x < -140.0 and (o.y * by < 0.0) and abs(o.y) < 185.0:
                if far_post_threat_xy is None or o.x < best_fpx:
                    far_post_threat_xy = (o.x, o.y)
                    best_fpx = o.x

    # 8. Progressive Pass, Cutback & Counter-Switch Finder (gated on carrier proximity!)
    pass_target_slot = -1
    pass_target_pt = (_PW, 0.0)
    best_pass_val = 0.0
    cross_box_tapin = False
    pr = my[best_prim]
    dist_pr_ball = _hypot(bx - pr.x, by - pr.y)

    if bx > -_PW * 0.72 and (dist_pr_ball < 115.0 or (we_have_control and dist_pr_ball < 145.0)):
        for i in (1, 2, 3, 4):
            if i == best_prim:
                continue
            tm = my[i]
            if in_attack_corner:
                min_dx = -280.0
            elif bx > 480.0:
                min_dx = -45.0
            elif bx > 350.0:
                min_dx = -15.0
            elif bx < 120.0 and abs(tm.y - by) > 95.0:
                min_dx = 15.0
            else:
                min_dx = 30.0
            if tm.x < bx + min_dx:
                continue
            raw_dist = math.hypot(tm.x - bx, tm.y - by)
            if raw_dist < 80.0 or raw_dist > 640.0:
                continue
            t_lead = _clamp(raw_dist / 6.2, 3.0, 14.0)
            lead_x = _clamp(tm.x + tm.vx * t_lead, -_PW + 45.0, _PW - 32.0)
            lead_y = _clamp(tm.y + tm.vy * t_lead, -_PH + 32.0, _PH - 32.0)

            blk = _lane_blocked_score(bx, by, lead_x, lead_y, opps, 22.0)
            if blk >= 0.56:
                continue

            gb1 = _lane_blocked_score(lead_x, lead_y, _PW, -safe_goal_y + 4.0, opps, 21.0)
            gb2 = _lane_blocked_score(lead_x, lead_y, _PW, safe_goal_y - 4.0, opps, 21.0)
            min_gblk = gb1 if gb1 < gb2 else gb2

            recv_space = 300.0
            for o in opps:
                d_o = math.hypot(o.x - lead_x, o.y - lead_y)
                if d_o < recv_space:
                    recv_space = d_o

            val = (lead_x - bx) * 0.0115 - blk * 2.35 - min_gblk * 0.95 + min(recv_space, 150.0) * 0.0095
            is_tapin = False

            if in_attack_corner and lead_x > _PW - 290.0 and abs(lead_y) < _GH + 42.0:
                val += 4.5
                is_tapin = True
            elif in_attack_corner and 440.0 <= lead_x <= 565.0 and abs(lead_y) < 95.0 and min_gblk < 0.42 and recv_space > 80.0:
                val += 2.85
            elif lead_x > 335.0 and abs(lead_y) < _GH + 40.0 and abs(lead_y - opp_gk.y) > 52.0:
                val += 3.8 + (1.65 if opp_gk_off_line else 0.0)
                is_tapin = True
            elif bx > 450.0 and abs(by) > 95.0 and lead_x > 360.0 and abs(lead_y) < 75.0 and min_gblk < 0.45:
                val += 3.4
                is_tapin = True
            elif lead_x > 300.0 and abs(lead_y) < _GH + 55.0:
                val += 1.65

            if bx < 120.0 and lead_x > bx + 150.0 and recv_space > 80.0 and blk < 0.36:
                val += 1.65
            if (lead_y * by < -1800.0) and abs(lead_y - by) > 130.0 and recv_space > 80.0 and lead_x > bx + 45.0:
                val += 1.15

            if val > best_pass_val:
                best_pass_val = val
                pass_target_slot = i
                pass_target_pt = (lead_x, lead_y)
                cross_box_tapin = is_tapin

    # Sprint discipline floors (~7.5-9.0% team sprint, avoiding >11% late-half fade)
    if is_lockdown:
        sprint_floor = 0.87
    elif is_gegenpress or is_late_surge:
        sprint_floor = 0.76
    else:
        sprint_floor = 0.82

    # =========================================================================
    # 9. COMPUTE ACTIONS FOR ALL 5 SLOTS
    # =========================================================================

    # --- SLOT 0: ANGLE-BISECTOR CANNON GK ---
    gk = my[0]
    gk_attr = _MY_ATTRS[0]
    gk_sr = gk.stamina / max(gk_attr.max_stamina, 1e-6)
    gk_tti, gk_ix, gk_iy, _, _ = _MATE_TTI[0]
    in_gk_box = (bx < -_PW + 165.0) and (abs(by) < _GH + 28.0)
    gk_is_fastest = (gk_tti <= best_mate_tti - 1) and (gk_tti <= best_opp_tti - 2)

    if sdk.can_kick(gk.x, gk.y, bx, by, kick_cooldown=gk.kick_cooldown):
        dx = bx - gk.x
        dy = by - gk.y
        dl = max(1e-4, math.hypot(dx, dy))
        nx, ny = dx / dl, dy / dl
        vx_a = bvx + gk_attr.max_kick_strength * nx
        vy_a = bvy + gk_attr.max_kick_strength * ny
        clr_blk = _lane_blocked_score(bx, by, bx + nx * 240.0, by + ny * 240.0, opps, 26.0) if opp_ball_dist > 52.0 else 0.0
        if (not _is_own_goal_risk(bx, by, vx_a, vy_a)) and vx_a > 0.75 and (clr_blk < 0.45 or opp_ball_dist < 58.0):
            tier = _TIER_PWR if (opp_ball_dist < 78.0 and gk_sr >= 0.76) else _TIER_STD
            _OUT_INPUTS[0] = sdk.make_input(sdk.INPUT_KICK, tier)
            _OUT_CURVES[0] = 0
        else:
            _OUT_INPUTS[0] = _steer(gk.x, gk.y, gk.vx, gk.vy, _clamp(bx - 18.0, -_PW + 8.0, -540.0), by + (28.0 if by < 0 else -28.0), arrive_r=2.0, brake=0.75, sprint=gk_sr > 0.35)
            _OUT_CURVES[0] = 0
    elif shot_threat:
        # Goal-line clamp: when GK is near the line, track exact Magnus curve crossing Y (`ys[shot_t]`)!
        if gk.x <= -_PW + 48.0:
            tx = gk.x if abs(ys[shot_t] - gk.y) > 18.0 else _clamp(xs[shot_t] - 6.0, -_PW + 14.0, -_PW + 45.0)
            ty = _clamp(ys[shot_t], -_GH + 10.0, _GH - 10.0)
        else:
            use_t = shot_t if (save_t == 0 or xs[save_t] > -_PW + 95.0) else min(shot_t, max(1, gk_tti))
            tx = _clamp(xs[use_t] - 6.0, -_PW + 14.0, -_PW + 130.0)
            ty = _clamp(ys[use_t], -_GH + 10.0, _GH - 10.0)
        need_sp = gk_sr > 0.14 and abs(ty - gk.y) > 15.0
        _OUT_INPUTS[0] = _steer(gk.x, gk.y, gk.vx, gk.vy, tx, ty, arrive_r=1.5, brake=0.50, sprint=need_sp)
        _OUT_CURVES[0] = 0
    elif bx < -535.0 and ((by > 38.0 and bvy < -2.5) or (by < -38.0 and bvy > 2.5)):
        # Lateral corner-cutback intercept: shift across goal mouth before the one-timer arrives!
        pred_cy = _clamp(by + bvy * 7.5, -78.0, 78.0)
        tx = gk.x if (gk.x <= -_PW + 45.0 and abs(pred_cy - gk.y) > 16.0) else (-_PW + 32.0)
        _OUT_INPUTS[0] = _steer(gk.x, gk.y, gk.vx, gk.vy, tx, pred_cy, arrive_r=1.5, brake=0.55, sprint=(gk_sr > 0.20 and abs(pred_cy - gk.y) > 14.0))
        _OUT_CURVES[0] = 0
    elif in_gk_box and gk_is_fastest and bx < -_PW + 145.0 and abs(gk_iy) < _GH + 22.0:
        flank_off = (-7.0 if gk_iy >= 0.0 else 7.0) if opp_ball_dist > 55.0 else 0.0
        _OUT_INPUTS[0] = _steer(gk.x, gk.y, gk.vx, gk.vy, gk_ix - 12.0, gk_iy + flank_off, arrive_r=2.0, brake=0.65, sprint=gk_sr > 0.35)
        _OUT_CURVES[0] = 0
    else:
        gx, gy = _gk_angle_bisector_pos(bx, by, bvx, bvy)
        if not we_have_control and bx < -260.0 and abs(by) < 165.0 and my[1].x > bx - 15.0 and my[2].x > bx - 15.0 and my[3].x > bx - 15.0 and my[4].x > bx - 15.0:
            gx = _clamp(gx + 16.0, -_PW + 24.0, -_PW + 58.0)
        dead = 12.0 if bx > -160.0 else 5.0
        if math.hypot(gx - gk.x, gy - gk.y) <= dead and gk.speed < 0.35:
            _OUT_INPUTS[0] = _IN_NONE
        else:
            _OUT_INPUTS[0] = _steer(gk.x, gk.y, gk.vx, gk.vy, gx, gy, arrive_r=dead * 0.7, brake=0.95, sprint=(gk_sr > 0.55 and math.hypot(gx - gk.x, gy - gk.y) > 55.0 and bx < -200.0))
        _OUT_CURVES[0] = 0

    # --- PRIMARY (BALL-CARRIER / WAVE-1 PRESSER) ---
    pr_attr = _MY_ATTRS[best_prim]
    pr_sr = pr.stamina / max(pr_attr.max_stamina, 1e-6)
    p_tti, ix, iy, ivx, ivy = _MATE_TTI[best_prim]
    contested = best_opp_tti <= p_tti + 4
    in_def_danger = (bx < -_PW * 0.42) and (best_opp_tti <= p_tti + 10)
    in_shoot_zone = (bx > 155.0 or (opp_gk_off_line and bx > 10.0)) and abs(by) < _GH + 165.0 and (not in_attack_corner)
    if (in_shoot_zone or bx > 100.0) and dist_pr_ball < 130.0:
        shot_y, shot_blk, gk_margin = _best_goal_aim_y(ix, iy, opps, opp_gk, rebound_ready)
    else:
        shot_y, shot_blk, gk_margin = 0.0, 0.0, 0.0

    want_pass = False
    in_own_corner = (bx < -560.0) and (abs(by) > 95.0)
    if is_lockdown and bx > 460.0 and abs(by) > 155.0:
        aim_x = _PW - 28.0
        aim_y = _PH - 24.0 if by >= 0.0 else -_PH + 24.0
    elif in_own_corner:
        # Clear directly toward the wide sideline/upfield to stop endline walk-in goals!
        aim_x = -420.0
        aim_y = 310.0 if by >= 0.0 else -310.0
    elif in_def_danger:
        if pass_target_slot != -1 and pass_target_pt[0] > bx + 100.0:
            aim_x, aim_y = pass_target_pt
            want_pass = True
        else:
            aim_x = bx + 420.0
            flank_sign = 1.0 if by >= 0.0 else -1.0
            if abs(by) < 40.0:
                top_cnt = sum(1 for o in opps if o.x < 100.0 and o.y < 0.0)
                bot_cnt = sum(1 for o in opps if o.x < 100.0 and o.y >= 0.0)
                flank_sign = -1.0 if top_cnt <= bot_cnt else 1.0
            aim_y = _clamp(flank_sign * max(abs(by) * 1.15, 195.0), -_PH + 42.0, _PH - 42.0)
    elif in_attack_corner:
        if pass_target_slot != -1:
            aim_x, aim_y = pass_target_pt
            want_pass = True
        elif mem.camp_ticks > 120 and score_diff <= 0:
            # Break corner wedge stalemates: pull out to top-of-box recycle or central slot!
            aim_x = 495.0
            aim_y = -28.0 if by > 0.0 else 28.0
        else:
            aim_x = 605.0
            aim_y = -32.0 if by > 0.0 else 32.0
    elif in_shoot_zone:
        aim_x, aim_y = _PW, shot_y
        if pass_target_slot != -1 and cross_box_tapin and abs(by) > 50.0 and not (bx > 515.0 and shot_blk < 0.28 and gk_margin > 6.0):
            aim_x, aim_y = pass_target_pt
            want_pass = True
        elif shot_blk > 0.56 and pass_target_slot != -1 and best_pass_val > 1.25 and not (rebound_ready and bx > 460.0 and shot_blk < 0.80):
            aim_x, aim_y = pass_target_pt
            want_pass = True
    elif pass_target_slot != -1 and bx > -320.0 and (opp_ball_dist < 135.0 or best_pass_val > 1.48):
        aim_x, aim_y = pass_target_pt
        want_pass = True
    elif bx <= 200.0 and (opp_ball_dist < 84.0 or best_opp_tti <= p_tti + 3):
        # Under midfield pressure without open outlet: play wide flank clear/wall-pass instead of losing ball
        top_b = _lane_blocked_score(ix, iy, min(_PW - 140.0, ix + 270.0), -230.0, opps, 25.0)
        bot_b = _lane_blocked_score(ix, iy, min(_PW - 140.0, ix + 270.0), 230.0, opps, 25.0)
        aim_x = min(_PW - 140.0, ix + 270.0)
        aim_y = -230.0 if top_b <= bot_b else 230.0
    elif 100.0 < bx < 525.0 and shot_blk > 0.38 and opp_ball_dist > 65.0:
        top_b = _lane_blocked_score(ix, iy, min(_PW - 110.0, ix + 240.0), -145.0, opps, 25.0)
        bot_b = _lane_blocked_score(ix, iy, min(_PW - 110.0, ix + 240.0), 145.0, opps, 25.0)
        aim_x = min(_PW - 95.0, ix + 250.0)
        aim_y = (-145.0 if top_b <= bot_b else 145.0)
    else:
        aim_x, aim_y = _PW, shot_y * 0.60

    gx = aim_x - ix
    gy = aim_y - iy
    g_len = max(1e-4, math.hypot(gx, gy))
    aim_nx, aim_ny = gx / g_len, gy / g_len

    if not we_have_control and bx < 220.0 and abs(by) > 60.0:
        sn_x = aim_nx
        sn_y = aim_ny + (-0.18 if by > 0.0 else 0.18)
        sl = max(1e-4, math.hypot(sn_x, sn_y))
        strike_nx, strike_ny = sn_x / sl, sn_y / sl
    else:
        strike_nx, strike_ny = _vel_comp_kick_dir(aim_nx, aim_ny, ivx, ivy, pr_attr.max_kick_strength)

    strike_dist = _PR + _BR * 0.70  # 22.0
    behind_ball = (ix - pr.x) * strike_nx + (iy - pr.y) * strike_ny
    perp_err = abs((pr.x - ix) * (-strike_ny) + (pr.y - iy) * strike_nx)
    dist_pr_ball = math.hypot(bx - pr.x, by - pr.y)

    if behind_ball > -4.0:
        if perp_err < 16.0 and dist_pr_ball < 88.0:
            # Drive THROUGH the ball to carry at full cruise/sprint & stack shot velocity!
            tx, ty = ix + strike_nx * 6.0, iy + strike_ny * 6.0
            brake_pr = 0.25 if contested else 0.35
        else:
            tx, ty = ix - strike_nx * strike_dist, iy - strike_ny * strike_dist
            brake_pr = 0.45 if contested else 0.60
    else:
        if in_attack_corner and bx > 680.0:
            tx = _clamp(bx + 6.0, 560.0, _PW - 10.0)
            ty = _clamp(by + (-20.0 if by > 0.0 else 20.0), -_PH + 12.0, _PH - 12.0)
            brake_pr = 0.55
        elif abs(bx) > _PW - 48.0 or abs(by) > _PH - 42.0:
            tx = _clamp(bx - 10.0, -_PW + 10.0, _PW - 10.0)
            ty = _clamp(by + (-22.0 if by > 0.0 else 22.0), -_PH + 12.0, _PH - 12.0)
            brake_pr = 0.55
        else:
            side_sign = -1.0 if pr.y < iy else 1.0
            if abs(pr.y - iy) < 8.0:
                side_sign = -1.0 if iy > 0.0 else 1.0
            arc_r = _PR + _BR + 16.0
            tx = ix - strike_nx * (strike_dist + 10.0) - strike_ny * (side_sign * arc_r)
            ty = iy - strike_ny * (strike_dist + 10.0) + strike_nx * (side_sign * arc_r)
            brake_pr = 0.65

    tx = _clamp(tx, -_PW - 25.0, _PW + 25.0)
    ty = _clamp(ty, -_PH - 20.0, _PH + 20.0)
    sp_pr = (
        (pr_sr > (0.77 if is_gegenpress or bx < -220.0 else sprint_floor) and not we_have_control and dist_pr_ball > 34.0)
        or (pr_sr > 0.80 and we_have_control and bx > 80.0 and opp_ball_dist < 120.0 and behind_ball > -2.0)
        or (pr_sr > sprint_floor and ((contested and dist_pr_ball > 68.0) or (bx > 220.0 and dist_pr_ball > 115.0)))
    )
    move_pr = _steer(pr.x, pr.y, pr.vx, pr.vy, tx, ty, arrive_r=1.5, brake=brake_pr, sprint=sp_pr)
    _OUT_CURVES[best_prim] = 0

    if sdk.can_kick(pr.x, pr.y, bx, by, kick_cooldown=pr.kick_cooldown) and dist_pr_ball > 1e-4:
        # 1. Try 2D Magnus Trivela / Rocket Shot first
        did_shot, s_bits, s_crv = _choose_trivela_kick(pr, pr_attr, b, opps, opp_gk, mem, in_attack_corner)
        if did_shot:
            _OUT_INPUTS[best_prim] = (move_pr & 0x0F) | (s_bits & 0xF0)
            _OUT_CURVES[best_prim] = s_crv
        else:
            nx, ny = (bx - pr.x) / dist_pr_ball, (by - pr.y) / dist_pr_ball
            vx_a = bvx + pr_attr.max_kick_strength * nx
            vy_a = bvy + pr_attr.max_kick_strength * ny
            v_mag = math.hypot(vx_a, vy_a)
            want_kick_tier = -1
            crv_out = 0

            if not _is_own_goal_risk(bx, by, vx_a, vy_a):
                if in_own_corner and (vx_a > 0.25 or (by >= 0.0 and vy_a > 1.5) or (by < 0.0 and vy_a < -1.5)):
                    want_kick_tier = _TIER_PWR if (opp_ball_dist < 62.0 and pr_sr >= 0.84) else _TIER_STD
                elif in_def_danger and vx_a > 1.0:
                    want_kick_tier = _TIER_PWR if (opp_ball_dist < 54.0 and pr_sr >= 0.72) else _TIER_STD
                elif is_lockdown and bx > 475.0 and abs(by) > 155.0 and vx_a > -0.4:
                    want_kick_tier = _TIER_SOFT
                elif opp_ball_dist < 44.0 and bspeed < 0.75 and vx_a > 0.65:
                    want_kick_tier = _TIER_STD
                elif in_attack_corner and opp_ball_dist < 48.0 and (vx_a < 1.2 or pass_target_slot != -1):
                    want_kick_tier = _TIER_STD
                    crv_out = (-85 if by > 0.0 else 85) if pr_sr >= 0.44 else 0
                elif v_mag > 1.0:
                    cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                    urgent = (opp_ball_dist < 65.0) or (best_opp_tti <= p_tti + 3)
                    if in_attack_corner and cos_align > (0.68 if urgent or mem.camp_ticks > 120 else 0.74):
                        want_kick_tier = _TIER_MED if (pass_target_slot != -1 and aim_x < 565.0) else _TIER_STD
                        crv_out = (-75 if by > 0.0 else 75) if pr_sr >= 0.44 else 0
                    elif want_pass and cos_align > (0.76 if urgent else 0.83):
                        p_dist_t = math.hypot(aim_x - bx, aim_y - by)
                        want_kick_tier = _TIER_MED if (p_dist_t < 330.0 and bx > -40.0) else _TIER_STD
                        # Bend pass around nearby defenders
                        if _lane_blocked_score(bx, by, aim_x, aim_y, opps, 32.0) > 0.15 and pr_sr >= 0.44:
                            crv_out = -55 if ((aim_x - bx) * (opp_gk.y - by) >= 0.0) else 55
                    elif bx > 260.0 and opp_ball_dist < 94.0 and cos_align > 0.74 and vx_a > 0.8:
                        want_kick_tier = _TIER_STD
                        if pr_sr >= 0.45:
                            crv_out = -65 if opp_gk.y >= 0.0 else 65
                    elif bx <= 200.0 and (opp_ball_dist < 82.0 or urgent) and cos_align > 0.72 and vx_a > 1.0:
                        want_kick_tier = _TIER_STD
                    elif opp_ball_dist < 76.0 and cos_align > 0.78 and vx_a > 0.8:
                        want_kick_tier = _TIER_STD

            if want_kick_tier >= 0:
                _OUT_INPUTS[best_prim] = (move_pr & 0x0F) | sdk.INPUT_KICK | (want_kick_tier << sdk.KICK_POWER_SHIFT)
                _OUT_CURVES[best_prim] = crv_out
            else:
                _OUT_INPUTS[best_prim] = move_pr
    else:
        _OUT_INPUTS[best_prim] = move_pr

    # --- FIXO (CATENACCIO REST-DEFENSE & LOW-BLOCK ANCHOR) ---
    fx = my[fixo_slot]
    fx_attr = _MY_ATTRS[fixo_slot]
    fx_sr = fx.stamina / max(fx_attr.max_stamina, 1e-6)
    f_tti, f_ix, f_iy, _, _ = _MATE_TTI[fixo_slot]

    if is_lockdown:
        fixo_cap_x = 38.0
    elif mem.camp_ticks > 55:
        fixo_cap_x = 58.0
    elif rem_ticks < 2400 and score_diff <= 0:
        fixo_cap_x = 120.0
    else:
        fixo_cap_x = 78.0

    if f_tti <= 9 and f_tti <= best_opp_tti + 1 and bx < 80.0 and abs(f_iy) < 155.0:
        fx_tx, fx_ty = f_ix - 10.0, f_iy
        fx_brake = 0.55
    elif we_have_control:
        fx_tx = _clamp(bx - 220.0, -_PW + 150.0, fixo_cap_x)
        fx_ty = _clamp(by * 0.30, -92.0, 92.0)
        fx_brake = 0.90
    else:
        if bx < -490.0 and abs(by) > 105.0:
            # Goal-side Penalty-Spot Cutback Shield: never drift ahead of ball!
            slot_opp = None
            best_so = 1e18
            for o in opps:
                if o.x < -480.0 and abs(o.y) < 145.0 and math.hypot(o.x - bx, o.y - by) > 60.0:
                    sc_o = (o.x + _PW) + abs(o.y) * 0.45
                    if sc_o < best_so:
                        best_so = sc_o
                        slot_opp = o
            if slot_opp is not None:
                fx_tx = _clamp(min(slot_opp.x - 24.0, bx - 16.0), -_PW + 48.0, -585.0)
                fx_ty = _clamp(slot_opp.y * 0.85, -72.0, 72.0)
            else:
                fx_tx = _clamp(min(bx - 20.0, -645.0), -_PW + 48.0, -585.0)
                fx_ty = _clamp(by * 0.28, -54.0, 54.0)
        elif bx < -255.0 and abs(by) > 165.0:
            fx_tx = _clamp(bx - 115.0, -_PW + 115.0, -230.0)
            fx_ty = _clamp(by * 0.38, -86.0, 86.0)
        elif bx < -340.0:
            fx_tx = _clamp(bx - 135.0, -_PW + 115.0, -200.0)
            fx_ty = _clamp(by * 0.45, -96.0, 96.0)
        else:
            fx_tx = _clamp(min(bx - 160.0, bx * 0.62 + (-_PW) * 0.38) - (35.0 if is_lockdown else 0.0), -_PW + 135.0, 48.0)
            fx_ty = _clamp(by * 0.40, -94.0, 94.0)
        if danger_opp.x < bx - 30.0 and danger_opp.x < -55.0 and abs(danger_opp.y) < 175.0:
            fx_tx = min(fx_tx, danger_opp.x - 28.0)
            fx_ty = fx_ty * 0.45 + danger_opp.y * 0.55
        fx_brake = 0.80

    d_fx = math.hypot(fx_tx - fx.x, fx_ty - fx.y)
    if d_fx <= 10.0 and fx.speed < 0.35:
        move_fx = _IN_NONE
    else:
        sp_fx = (
            (fx_sr > 0.75 and not we_have_control and bvx < -2.5 and bx < 40.0 and d_fx > 45.0)
            or (fx_sr > 0.80 and ((fx.x > bx + 45.0 and d_fx > 85.0) or (bx < -280.0 and d_fx > 140.0)))
        )
        move_fx = _steer(fx.x, fx.y, fx.vx, fx.vy, fx_tx, fx_ty, arrive_r=4.0, brake=fx_brake, sprint=sp_fx)

    _OUT_CURVES[fixo_slot] = 0
    if sdk.can_kick(fx.x, fx.y, bx, by, kick_cooldown=fx.kick_cooldown):
        did_shot, s_bits, s_crv = _choose_trivela_kick(fx, fx_attr, b, opps, opp_gk, mem, in_attack_corner)
        if did_shot:
            _OUT_INPUTS[fixo_slot] = (move_fx & 0x0F) | (s_bits & 0xF0)
            _OUT_CURVES[fixo_slot] = s_crv
        else:
            d_fx_b = math.hypot(bx - fx.x, by - fx.y)
            if d_fx_b > 1e-4:
                vx_a = bvx + fx_attr.max_kick_strength * ((bx - fx.x) / d_fx_b)
                vy_a = bvy + fx_attr.max_kick_strength * ((by - fx.y) / d_fx_b)
                if (not _is_own_goal_risk(bx, by, vx_a, vy_a)) and vx_a > 0.90:
                    _OUT_INPUTS[fixo_slot] = (move_fx & 0x0F) | _KICK_STD
                else:
                    _OUT_INPUTS[fixo_slot] = move_fx
            else:
                _OUT_INPUTS[fixo_slot] = move_fx
    else:
        _OUT_INPUTS[fixo_slot] = move_fx

    # --- ALAS (HALF-SPACE POACHERS / WAVE-2 PRESS & CATENACCIO SHELL) ---
    for slot in (ala_top, ala_bot):
        al = my[slot]
        al_attr = _MY_ATTRS[slot]
        al_sr = al.stamina / max(al_attr.max_stamina, 1e-6)
        w_tti, w_ix, w_iy, w_ivx, w_ivy = _MATE_TTI[slot]
        is_top = slot == ala_top
        lane_sign = -1.0 if is_top else 1.0
        ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)

        if w_tti <= 13 and w_tti <= best_opp_tti + 1 and bx > 85.0:
            # Velocity-compensated one-timer redirection!
            aim_y_ot = -safe_goal_y + 7.0 if opp_gk.y >= 0.0 else safe_goal_y - 7.0
            dx_ot, dy_ot = _PW - w_ix, aim_y_ot - w_iy
            dl_ot = max(1e-4, math.hypot(dx_ot, dy_ot))
            ux_ot, uy_ot = _vel_comp_kick_dir(dx_ot / dl_ot, dy_ot / dl_ot, w_ivx, w_ivy, al_attr.max_kick_strength)
            al_tx = w_ix - ux_ot * (_PR + _BR * 0.7)
            al_ty = w_iy - uy_ot * (_PR + _BR * 0.7)
            al_brake = 0.45
        elif (we_have_control and bx > -320.0) or bx > 80.0 or (best_mate_tti <= best_opp_tti + 1 and bx > -260.0):
            if in_attack_corner:
                if ball_on_my_side:
                    # Pull out to 3-1 top-of-box layoff pocket to break corner wedges!
                    al_tx = _clamp(bx - 215.0, 445.0, 520.0)
                    al_ty = lane_sign * 52.0
                else:
                    # Crash central penalty-spot cutback pocket opposite opp GK!
                    gk_same_side = opp_gk.y * lane_sign >= 0.0
                    al_tx = 632.0 if not gk_same_side else 602.0
                    al_ty = lane_sign * (26.0 if not gk_same_side else 44.0)
            elif bx > 350.0:
                if ball_on_my_side:
                    al_tx = _clamp(bx - 135.0, 210.0, 540.0)
                    al_ty = lane_sign * 135.0
                else:
                    al_tx = _clamp(bx + 55.0, 440.0, 645.0)
                    al_ty = lane_sign * 88.0
            else:
                al_tx = _clamp(bx + (195.0 if not ball_on_my_side else 145.0), -360.0, 540.0)
                al_ty = lane_sign * (155.0 if abs(by) < 110.0 else 135.0)
            al_brake = 0.85
        elif bx <= -320.0:
            # Deep defensive third: wing-back outlets in control, or futsal Y/Box cutback defense!
            if we_have_control:
                if ball_on_my_side:
                    al_tx = _clamp(bx + 165.0, -630.0, -240.0)
                    al_ty = lane_sign * 205.0
                else:
                    al_tx = _clamp(bx + 195.0, -540.0, -160.0)
                    al_ty = lane_sign * 95.0
            elif ball_on_my_side:
                if bx < -490.0:
                    al_tx = _clamp(min(bx - 22.0, -635.0), -670.0, -550.0)
                    al_ty = _clamp(by * 0.56, -180.0, 180.0)
                else:
                    al_tx = _clamp(bx - 55.0, -620.0, -180.0)
                    al_ty = _clamp(by * 0.55, -205.0, 205.0)
            elif far_post_threat_xy is not None and (bx < -490.0 or far_post_threat_xy[0] < -480.0):
                al_tx = _clamp(min(far_post_threat_xy[0] - 24.0, bx - 12.0), -695.0, -565.0)
                al_ty = _clamp(far_post_threat_xy[1] * 0.88, -88.0, 88.0)
            elif bx < -490.0:
                al_tx = _clamp(min(bx - 16.0, -640.0), -685.0, -575.0)
                al_ty = lane_sign * 42.0
            elif far_post_threat_xy is not None:
                al_tx = _clamp(far_post_threat_xy[0] - 25.0, -575.0, -140.0)
                al_ty = _clamp(far_post_threat_xy[1], -170.0, 170.0)
            else:
                al_tx = _clamp(bx + 135.0, -560.0, -140.0)
                al_ty = lane_sign * 85.0
            al_brake = 0.85
        elif is_gegenpress:
            # Wave-2 high pressing trap
            if ball_on_my_side:
                al_tx = _clamp(bx - 75.0, -340.0, 480.0)
                al_ty = _clamp(by * 0.65, -210.0, 210.0)
            else:
                al_tx = _clamp(bx + 15.0, -280.0, 340.0)
                al_ty = lane_sign * 96.0
            al_brake = 0.80
        else:
            # Catenaccio Mid-Block Shell + Far-Post Runner Tracking
            if ball_on_my_side:
                al_tx = _clamp(bx - 68.0, -560.0, 120.0)
                al_ty = _clamp(by * 0.62, -210.0, 210.0)
            elif far_post_threat_xy is not None:
                al_tx = _clamp(far_post_threat_xy[0] - 25.0, -575.0, -140.0)
                al_ty = _clamp(far_post_threat_xy[1], -170.0, 170.0)
            else:
                al_tx = _clamp(bx - 85.0, -540.0, 40.0)
                al_ty = lane_sign * 78.0
            al_brake = 0.85

        al_tx = _clamp(al_tx, -_PW + 40.0, _PW - 35.0)
        al_ty = _clamp(al_ty, -_PH + 28.0, _PH - 28.0)
        d_al = math.hypot(al_tx - al.x, al_ty - al.y)
        if d_al <= 12.0 and al.speed < 0.35:
            move_al = _IN_NONE
        else:
            sp_al = al_sr > 0.86 and ((d_al > 235.0 and bx > 180.0) or (bx < -360.0 and d_al > 175.0) or (w_tti <= 13 and d_al > 55.0))
            move_al = _steer(al.x, al.y, al.vx, al.vy, al_tx, al_ty, arrive_r=4.0, brake=al_brake, sprint=sp_al)

        _OUT_CURVES[slot] = 0
        if sdk.can_kick(al.x, al.y, bx, by, kick_cooldown=al.kick_cooldown):
            did_shot, s_bits, s_crv = _choose_trivela_kick(al, al_attr, b, opps, opp_gk, mem, in_attack_corner)
            if did_shot:
                _OUT_INPUTS[slot] = (move_al & 0x0F) | (s_bits & 0xF0)
                _OUT_CURVES[slot] = s_crv
            else:
                d_ab = math.hypot(bx - al.x, by - al.y)
                if d_ab > 1e-4:
                    vx_a = bvx + al_attr.max_kick_strength * ((bx - al.x) / d_ab)
                    vy_a = bvy + al_attr.max_kick_strength * ((by - al.y) / d_ab)
                    if (not _is_own_goal_risk(bx, by, vx_a, vy_a)) and vx_a > 0.85:
                        _OUT_INPUTS[slot] = (move_al & 0x0F) | _KICK_STD
                    else:
                        _OUT_INPUTS[slot] = move_al
                else:
                    _OUT_INPUTS[slot] = move_al
        else:
            _OUT_INPUTS[slot] = move_al

    return _OUT_INPUTS, _OUT_CURVES


if __name__ == "__main__":
    sdk.run_bot(TEAM_NAME, ROSTER, step_bot, reset_fn=reset_bot, init_fn=init_bot)
