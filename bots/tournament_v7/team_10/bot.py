"""GalernaFS — Team 10 Head Coach Bot for HaxBall Tournament v7.

Synthesizes four tactical schools onto `haxball_sdk.py`:
  1. Direct Verticality & Cannon-GK Twin-Tower outlets (`0.195 / 7.20` Cannon GK)
  2. Futsal 4-0 Fluid Rotation (dynamic role assignment, triangle support, pass-and-move cuts)
  3. Sweeper-Keeper 5v4 Overload (safe midfield sweep + empty-net retreat guard)
  4. Asymmetric Wing Overload & Segundo Palo (late blind-side far-post runs, cutbacks, curved shots & wall-english banks)
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

_V7_DIR = Path(__file__).resolve().parent.parent
if str(_V7_DIR) not in sys.path:
    sys.path.insert(0, str(_V7_DIR))

import haxball_sdk as sdk  # noqa: E402

TEAM_NAME = "GalernaFS"

# Zero-sum 6-stat roster (cruise, sprint, kick, stamina, regen, finesse)
ROSTER: list[dict[str, float]] = [
    {"cruise": 1.0, "sprint": 0.84, "kick": 1.0, "stamina": -1.0, "regen": -0.84, "finesse": -1.0},
    {"cruise": 1.0, "sprint": -1.0, "kick": 1.0, "stamina": 1.0, "regen": -1.0, "finesse": -1.0},
    {"cruise": 1.0, "sprint": -1.0, "kick": 1.0, "stamina": 0.4, "regen": -1.0, "finesse": -0.4},
    {"cruise": 1.0, "sprint": -1.0, "kick": 1.0, "stamina": 0.4, "regen": -1.0, "finesse": -0.4},
    {"cruise": 1.0, "sprint": -1.0, "kick": 1.0, "stamina": 0.4, "regen": -1.0, "finesse": -0.4},
]

MY_ATTRS: tuple[sdk.PlayerAttributes, ...] = tuple(
    sdk.resolve_player_stats(w) for w in ROSTER
)

_INPUT_KICK = sdk.INPUT_KICK
_TIER_STD = sdk.KICK_TIER_STANDARD
_TIER_SOFT = sdk.KICK_TIER_SOFT
_TIER_MED = sdk.KICK_TIER_MEDIUM
_TIER_PWR = sdk.KICK_TIER_POWER
_KICK_SHIFT = sdk.KICK_POWER_SHIFT

_PW = sdk.HUGE_PITCH_HALF_WIDTH
_PH = sdk.HUGE_PITCH_HALF_HEIGHT
_GH = sdk.HUGE_GOAL_HALF_HEIGHT
_PR = sdk.PLAYER_RADIUS
_BR = sdk.BALL_RADIUS
_KICK_DIST = _PR + _BR + sdk.KICK_MARGIN
_STRIKE_DIST = _PR + _BR * 0.70  # 22.0

_BDAMP = sdk.BALL_DAMPING
_MAG_C = sdk.MAGNUS_COEF
_SPIN_DAMP = sdk.SPIN_DAMPING
_WALL_RET = sdk.WALL_SPIN_RETENTION
_WALL_ENG = sdk.WALL_ENGLISH_COEF

_STEER = sdk.steer_to_point
_CAN_KICK = sdk.can_kick
_COMPUTE_KICK = sdk.compute_kick_velocity
_SQRT = math.sqrt
_HYPOT = math.hypot

_PRED = sdk.BallPredictor(max_ticks=64)

_SHOT_CURVES = (0, -64, 64, -100, 100)
_PASS_CURVES = (0, -55, 55)
_GOAL_CAND_FRACS = (-1.0, -0.58, 0.0, 0.58, 1.0)
_BANANA_OFF_Y = (-112.0, 112.0, -32.0, 32.0)

# Precomputed exact Rust Stage 1/3/5 kinematic lookup tables for t = 0..64
_MAX_T = 64
_DRIFT = [0.0] * (_MAX_T + 1)
_REACH_CRUISE_125 = [0.0] * (_MAX_T + 1)
_REACH_CRUISE_110 = [0.0] * (_MAX_T + 1)
_REACH_GK_SPRINT = [0.0] * (_MAX_T + 1)

_dt_pow = 1.0
for _t in range(1, _MAX_T + 1):
    _dt_pow *= 0.96
    _df = (1.0 - _dt_pow) / 0.04
    _DRIFT[_t] = _df
    _base_span = _t - 0.96 * _df
    _REACH_CRUISE_125[_t] = (0.125 / 0.04) * _base_span
    _REACH_CRUISE_110[_t] = (0.115 / 0.04) * _base_span
    _REACH_GK_SPRINT[_t] = (0.195 / 0.04) * _base_span

_DRIFT_T = tuple(_DRIFT)
_REACH_125_T = tuple(_REACH_CRUISE_125)
_REACH_110_T = tuple(_REACH_CRUISE_110)
_REACH_GK_T = tuple(_REACH_GK_SPRINT)

# Preallocated scratch buffers (zero per-tick allocations)
_INPUTS = [0, 0, 0, 0, 0]
_CURVES = [0, 0, 0, 0, 0]
_MY_TTIS = [999, 999, 999, 999, 999]
_MY_IX = [0.0, 0.0, 0.0, 0.0, 0.0]
_MY_IY = [0.0, 0.0, 0.0, 0.0, 0.0]
_MY_IVX = [0.0, 0.0, 0.0, 0.0, 0.0]
_MY_IVY = [0.0, 0.0, 0.0, 0.0, 0.0]
_OPP_X = [0.0, 0.0, 0.0, 0.0, 0.0]
_OPP_Y = [0.0, 0.0, 0.0, 0.0, 0.0]
_OPP_VX = [0.0, 0.0, 0.0, 0.0, 0.0]
_OPP_VY = [0.0, 0.0, 0.0, 0.0, 0.0]


class MatchMem:
    """Per-match tactical memory & fog-of-stats opponent inference."""

    __slots__ = (
        "last_phase",
        "kickoff_ticks",
        "prim_slot",
        "fixo_slot",
        "last_pass_slot",
        "last_pass_tick",
        "libero_launch_tick",
        "libero_target_slot",
        "opp_max_stam",
        "opp_gk_spd_scale",
        "opp_cannon_seen",
        "prev_bvx",
        "prev_bvy",
    )

    def __init__(self) -> None:
        self.last_phase = -1
        self.kickoff_ticks = 0
        self.prim_slot = 2
        self.fixo_slot = 1
        self.last_pass_slot = -1
        self.last_pass_tick = -1000
        self.libero_launch_tick = -1000
        self.libero_target_slot = -1
        self.opp_max_stam = [1.0, 1.0, 1.0, 1.0, 1.0]
        self.opp_gk_spd_scale = 1.18
        self.opp_cannon_seen = False
        self.prev_bvx = 0.0
        self.prev_bvy = 0.0


_MEMS: dict[int, MatchMem] = {}


def _get_mem(match_id: int) -> MatchMem:
    mem = _MEMS.get(match_id)
    if mem is None:
        mem = MatchMem()
        _MEMS[match_id] = mem
    return mem


def reset_fn(match_ids: list[int], cfg: sdk.InitConfig) -> None:
    global _PRED
    if (
        abs(_PRED.pw - cfg.pitch_half_width) > 1e-3
        or abs(_PRED.ph - cfg.pitch_half_height) > 1e-3
    ):
        _PRED = sdk.BallPredictor(cfg, max_ticks=64)
    for mid in match_ids:
        _MEMS[mid] = MatchMem()


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _compute_tti_traj(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    n_pred: int,
    pxs: list[float],
    pys: list[float],
    pvxs: list[float],
    pvys: list[float],
    reach_tbl: tuple[float, ...],
    reach_bonus: float = 27.0,
    max_t: int = 64,
) -> tuple[int, float, float, float, float]:
    """Coarse-step (6-tick) exact trajectory interception `(tti, ix, iy, ivx, ivy)`."""
    b0x = pxs[0]
    b0y = pys[0]
    dx0 = b0x - px
    dy0 = b0y - py
    if dx0 * dx0 + dy0 * dy0 <= reach_bonus * reach_bonus:
        return 0, b0x, b0y, pvxs[0], pvys[0]

    drift = _DRIFT_T
    lim = n_pred if n_pred < max_t else max_t
    for t in range(6, lim + 1, 6):
        bx = pxs[t]
        by = pys[t]
        df = drift[t]
        ex = bx - (px + pvx * df)
        ey = by - (py + pvy * df)
        r = reach_tbl[t] + reach_bonus
        if ex * ex + ey * ey <= r * r:
            tm = t - 3
            bmx = pxs[tm]
            bmy = pys[tm]
            dfm = drift[tm]
            emx = bmx - (px + pvx * dfm)
            emy = bmy - (py + pvy * dfm)
            rm = reach_tbl[tm] + reach_bonus
            if emx * emx + emy * emy <= rm * rm:
                return tm, bmx, bmy, pvxs[tm], pvys[tm]
            return t, bx, by, pvxs[t], pvys[t]

    lx = pxs[lim]
    ly = pys[lim]
    if lim < n_pred:
        return lim + 4, lx, ly, pvxs[lim], pvys[lim]
    dist = _HYPOT(lx - px, ly - py)
    est = n_pred + int(max(0.0, dist - reach_tbl[n_pred]) / 2.8)
    return est, lx, ly, pvxs[n_pred], pvys[n_pred]


def _compute_opp_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    n_pred: int,
    pxs: list[float],
    pys: list[float],
    reach_bonus: float,
    max_t: int,
) -> int:
    """Fast scalar-only opponent TTI estimator (zero tuple allocation)."""
    dx0 = pxs[0] - px
    dy0 = pys[0] - py
    if dx0 * dx0 + dy0 * dy0 <= reach_bonus * reach_bonus:
        return 0
    drift = _DRIFT_T
    reach_tbl = _REACH_110_T
    lim = n_pred if n_pred < max_t else max_t
    for t in range(6, lim + 1, 6):
        df = drift[t]
        ex = pxs[t] - (px + pvx * df)
        ey = pys[t] - (py + pvy * df)
        r = reach_tbl[t] + reach_bonus
        if ex * ex + ey * ey <= r * r:
            tm = t - 3
            dfm = drift[tm]
            emx = pxs[tm] - (px + pvx * dfm)
            emy = pys[tm] - (py + pvy * dfm)
            rm = reach_tbl[tm] + reach_bonus
            return tm if (emx * emx + emy * emy <= rm * rm) else t
    if lim < n_pred:
        return lim + 4
    dist = _HYPOT(pxs[lim] - px, pys[lim] - py)
    return n_pred + int(max(0.0, dist - reach_tbl[n_pred]) / 2.8)


def _is_own_goal_kick(px: float, py: float, bx: float, by: float, pw: float, gh: float) -> bool:
    """Return True if kicking from `(px, py)` through `(bx, by)` aims toward our own goal mouth."""
    dx = bx - px
    if dx >= -1e-4 or bx > -pw * 0.15:
        return False
    t_hit = (-pw - bx) / dx
    if t_hit < 0.0 or t_hit > 95.0:
        return False
    y_hit = by + (by - py) * t_hit
    if abs(y_hit) <= gh + 36.0:
        return True
    if bx < -pw + 220.0 and dx < -0.25 * _HYPOT(dx, by - py) and abs(by) < gh + 75.0:
        return True
    return False


def _inline_seg_clear(ax: float, ay: float, bx: float, by: float, cx: float, cy: float, r: float) -> float:
    abx = bx - ax
    aby = by - ay
    ab_sq = abx * abx + aby * aby
    if ab_sq <= 1e-12:
        return _HYPOT(cx - ax, cy - ay) - r
    t = ((cx - ax) * abx + (cy - ay) * aby) / ab_sq
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    return _HYPOT(cx - (ax + abx * t), cy - (ay + aby * t)) - r


def _lane_blocked(ax: float, ay: float, bx: float, by: float, n_opps: int, opp_gk_slot: int = -1, corridor_r: float = 22.5) -> float:
    """Fast continuous blockage score along segment AB (0.0 = wide open, >=1.0 = blocked)."""
    abx = bx - ax
    aby = by - ay
    ab_sq = abx * abx + aby * aby
    if ab_sq < 1e-6:
        return 0.0
    inv_ab = 1.0 / ab_sq
    ox_arr = _OPP_X
    oy_arr = _OPP_Y
    ovx_arr = _OPP_VX
    ovy_arr = _OPP_VY
    block = 0.0
    sqrt = _SQRT
    for oi in range(n_opps):
        if oi == opp_gk_slot:
            continue
        pox = ox_arr[oi] + ovx_arr[oi] * 4.5
        poy = oy_arr[oi] + ovy_arr[oi] * 4.5
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_ab
        if 0.04 < t < 0.98:
            dx = pox - (ax + abx * t)
            dy = poy - (ay + aby * t)
            d2 = dx * dx + dy * dy
            eff_r = corridor_r + t * 18.0
            if d2 < eff_r * eff_r:
                block += 1.0 - sqrt(d2) / eff_r
    return block


def _trace_shot_to_goal(
    bx: float,
    by: float,
    vx0: float,
    vy0: float,
    omega0: float,
    pw: float,
    ph: float,
    gh: float,
    n_opps: int,
    opp_gk_slot: int,
    opp_gk_x: float,
    opp_gk_y: float,
    opp_gk_spd: float,
) -> tuple[bool, float, float, float, float]:
    """3-tick macro-step curved shot tracer with inline zero-alloc blocker check."""
    if vx0 <= 0.25:
        return False, 0.0, 999.0, -999.0, -999.0

    x = bx
    y = by
    vx = vx0
    vy = vy0
    omega = omega0
    k3 = 3.0 * _MAG_C
    damp3 = _BDAMP * _BDAMP * _BDAMP
    sd3 = _SPIN_DAMP * _SPIN_DAMP * _SPIN_DAMP
    wall_y = ph - _BR
    goal_x = pw + _BR
    post_y_max = gh - _BR * 0.55
    block_r = _PR + _BR + 1.0
    hard_block_sq = (_PR + _BR - 11.0) ** 2

    min_dsq = 1e9
    hits = False
    goal_y = 0.0
    arrive_t = 999.0
    hypot = _HYPOT
    opp_x = _OPP_X
    opp_y = _OPP_Y
    has_spin = abs(omega0) > 1e-4

    # Pre-filter defenders that are actually ahead of (bx - 25)
    f0 = -1
    f1 = -1
    f2 = -1
    f3 = -1
    nf = 0
    for oi in range(n_opps):
        if oi != opp_gk_slot and opp_x[oi] > bx - 25.0:
            if nf == 0: f0 = oi
            elif nf == 1: f1 = oi
            elif nf == 2: f2 = oi
            else: f3 = oi
            nf += 1

    for step_idx in range(1, 27):
        px = x
        py = y
        if has_spin:
            k = k3 * omega
            nvx = vx - k * vy
            nvy = vy + k * vx
            vx = nvx
            vy = nvy
        x += vx * 2.9701
        y += vy * 2.9701
        vx *= damp3
        vy *= damp3
        if has_spin:
            omega *= sd3

        if y < -wall_y:
            y = -wall_y - (y + wall_y)
            vy = -vy
            if has_spin:
                spd = hypot(vx, vy)
                vx -= _WALL_ENG * omega * spd
                omega *= _WALL_RET
        elif y > wall_y:
            y = wall_y - (y - wall_y)
            vy = -vy
            if has_spin:
                spd = hypot(vx, vy)
                vx += _WALL_ENG * omega * spd
                omega *= _WALL_RET

        mx = (px + x) * 0.5
        my = (py + y) * 0.5
        if nf > 0:
            dx = opp_x[f0] - mx; dy = opp_y[f0] - my; dsq = dx * dx + dy * dy
            if dsq < min_dsq:
                min_dsq = dsq
                if dsq < hard_block_sq: return False, 0.0, 999.0, _SQRT(dsq) - block_r, -999.0
            if nf > 1:
                dx = opp_x[f1] - mx; dy = opp_y[f1] - my; dsq = dx * dx + dy * dy
                if dsq < min_dsq:
                    min_dsq = dsq
                    if dsq < hard_block_sq: return False, 0.0, 999.0, _SQRT(dsq) - block_r, -999.0
                if nf > 2:
                    dx = opp_x[f2] - mx; dy = opp_y[f2] - my; dsq = dx * dx + dy * dy
                    if dsq < min_dsq:
                        min_dsq = dsq
                        if dsq < hard_block_sq: return False, 0.0, 999.0, _SQRT(dsq) - block_r, -999.0
                    if nf > 3:
                        dx = opp_x[f3] - mx; dy = opp_y[f3] - my; dsq = dx * dx + dy * dy
                        if dsq < min_dsq:
                            min_dsq = dsq
                            if dsq < hard_block_sq: return False, 0.0, 999.0, _SQRT(dsq) - block_r, -999.0

        if x >= pw - 2.0:
            dx = x - px
            frac = (pw - px) / dx if dx > 1e-6 else 1.0
            frac = 0.0 if frac < 0.0 else (1.0 if frac > 1.0 else frac)
            gy = py + (y - py) * frac
            if -post_y_max <= gy <= post_y_max:
                hits = True
                goal_y = gy
                arrive_t = (step_idx - 1) * 3.0 + frac * 3.0
                break
            elif x >= goal_x:
                return False, gy, 999.0, _SQRT(min_dsq) - block_r, -999.0

        if vx * vx + vy * vy < 0.30:
            break

    if not hits:
        return False, 0.0, 999.0, _SQRT(min_dsq) - block_r, -999.0

    min_clr = _SQRT(min_dsq) - block_r
    gk_reach_dist = hypot(pw - 18.0 - opp_gk_x, goal_y - opp_gk_y)
    # Calibrated 0.195 GK dive model (accounts for accel lag & horizontal angle)
    gk_travel = (2.45 * opp_gk_spd) * max(0.0, arrive_t - 7.0)
    gk_margin = gk_reach_dist - (_PR + _BR + gk_travel)
    return True, goal_y, arrive_t, min_clr, gk_margin


def _eval_best_shot(
    p: sdk.PlayerView,
    attrs: sdk.PlayerAttributes,
    ball: sdk.BallView,
    n_opps: int,
    opp_gk_slot: int,
    opp_gk_x: float,
    opp_gk_y: float,
    opp_gk_spd: float,
    pw: float,
    ph: float,
    gh: float,
    rebound_ready: bool = False,
) -> tuple[bool, int, int, float, float]:
    """Evaluate direct & curved shots at `can_kick` instant (single-tier + smart fallback)."""
    bx, by, bvx, bvy, bo = ball.x, ball.y, ball.vx, ball.vy, ball.omega
    if bx - p.x <= 0.15:
        return False, _TIER_STD, 0, -1e9, 0.0

    stam = p.stamina
    max_s = attrs.max_stamina
    s_ratio = stam / max_s if max_s > 1e-6 else 1.0

    if bx < 210.0:
        tier = _TIER_PWR if s_ratio >= 0.58 else _TIER_STD
        check_curves = False
    elif bx > pw - 115.0 and abs(by) < gh - 12.0 and s_ratio < 0.72:
        tier = _TIER_STD
        check_curves = True
    else:
        tier = _TIER_PWR if s_ratio >= 0.45 else _TIER_STD
        check_curves = True

    best_score = -1e9
    best_tier = tier
    best_curve = 0
    best_gy = 0.0

    nvx0, nvy0, nom0, _ = _COMPUTE_KICK(
        p.x, p.y, bx, by, bvx, bvy, bo,
        tier=tier, curve=0, stamina=stam, attrs=attrs,
    )
    hits0, gy0, t0, clr0, gkm0 = _trace_shot_to_goal(
        bx, by, nvx0, nvy0, nom0, pw, ph, gh, n_opps, opp_gk_slot, opp_gk_x, opp_gk_y, opp_gk_spd
    )
    if hits0:
        sc0 = gkm0 * 1.4 + min(clr0, 35.0) * 0.7 - t0 * 0.30 + (14.0 if tier == _TIER_PWR else 6.0)
        if gkm0 > 12.0 and clr0 > 8.0:
            return True, tier, 0, sc0, gy0
        best_score = sc0
        best_gy = gy0

    if check_curves:
        # Smart 2-curve pruning: avoid testing opposite-flank bends when geometry picks a clear direction
        if abs(by) > 55.0:
            s_dir = -1 if by > 0.0 else 1
            c1, c2 = s_dir * 64, s_dir * 100
        elif hits0:
            s_dir = -1 if gy0 >= opp_gk_y else 1
            c1, c2 = s_dir * 64, -s_dir * 100
        else:
            c1, c2 = -64, 64

        for c in (c1, c2):
            if not hits0 and gy0 != 0.0:
                if gy0 > gh and c > 0:
                    continue
                if gy0 < -gh and c < 0:
                    continue
            nvx, nvy, nom, nstam = _COMPUTE_KICK(
                p.x, p.y, bx, by, bvx, bvy, bo,
                tier=tier, curve=c, stamina=stam, attrs=attrs,
            )
            hits, gy, t_arr, clr, gkm = _trace_shot_to_goal(
                bx, by, nvx, nvy, nom, pw, ph, gh, n_opps, opp_gk_slot, opp_gk_x, opp_gk_y, opp_gk_spd
            )
            if hits:
                decept = abs(gy - gy0) * 0.28 if hits0 else 8.0
                stam_pen = 6.0 if (stam - nstam) > 0.26 else 0.0
                sc = gkm * 1.4 + min(clr, 35.0) * 0.75 - t_arr * 0.30 + decept - stam_pen + (10.0 if tier == _TIER_PWR else 4.0)
                if sc > best_score:
                    best_score = sc
                    best_tier = tier
                    best_curve = c
                    best_gy = gy

    reb_bonus = 8.0 if rebound_ready else 0.0
    min_thresh = (-26.0 - reb_bonus) if bx > pw - 240.0 else ((-16.0 - reb_bonus) if bx > 330.0 else ((-8.0 - reb_bonus) if bx > 220.0 else 10.0))
    if best_score > min_thresh:
        return True, best_tier, best_curve, best_score, best_gy
    return False, _TIER_STD, 0, best_score, best_gy


def _eval_best_shot_fast(
    p: sdk.PlayerView,
    attrs: sdk.PlayerAttributes,
    ball: sdk.BallView,
    n_opps: int,
    opp_gk_slot: int,
    opp_gk_x: float,
    opp_gk_y: float,
    opp_gk_spd: float,
    pw: float,
    ph: float,
    gh: float,
    rebound_ready: bool = False,
) -> tuple[bool, int, int]:
    """Ultra-fast 1-to-2 trace off-ball one-timer check to cap scramble CPU."""
    bx, by, bvx, bvy, bo = ball.x, ball.y, ball.vx, ball.vy, ball.omega
    if bx - p.x <= 0.15:
        return False, _TIER_STD, 0
    stam = p.stamina
    max_s = attrs.max_stamina
    s_ratio = stam / max_s if max_s > 1e-6 else 1.0
    tier = _TIER_PWR if s_ratio >= 0.45 else _TIER_STD

    best_score = -1e9
    best_curve = 0

    nvx0, nvy0, nom0, _ = _COMPUTE_KICK(
        p.x, p.y, bx, by, bvx, bvy, bo, tier=tier, curve=0, stamina=stam, attrs=attrs
    )
    hits0, gy0, t0, clr0, gkm0 = _trace_shot_to_goal(
        bx, by, nvx0, nvy0, nom0, pw, ph, gh, n_opps, opp_gk_slot, opp_gk_x, opp_gk_y, opp_gk_spd
    )
    if hits0:
        best_score = gkm0 * 1.4 + min(clr0, 35.0) * 0.7 - t0 * 0.30 + (14.0 if tier == _TIER_PWR else 6.0)
        if gkm0 > 12.0 and clr0 > 8.0:
            return True, tier, 0

    if bx > 420.0:
        c = -64 if by > 0.0 else 64
        nvx, nvy, nom, _ = _COMPUTE_KICK(
            p.x, p.y, bx, by, bvx, bvy, bo, tier=tier, curve=c, stamina=stam, attrs=attrs
        )
        hits, gy, t_arr, clr, gkm = _trace_shot_to_goal(
            bx, by, nvx, nvy, nom, pw, ph, gh, n_opps, opp_gk_slot, opp_gk_x, opp_gk_y, opp_gk_spd
        )
        if hits:
            decept = abs(gy - gy0) * 0.28 if hits0 else 8.0
            sc = gkm * 1.4 + min(clr, 35.0) * 0.75 - t_arr * 0.30 + decept + (10.0 if tier == _TIER_PWR else 4.0)
            if sc > best_score:
                best_score = sc
                best_curve = c

    reb_bonus = 8.0 if rebound_ready else 0.0
    min_thresh = (-26.0 - reb_bonus) if bx > pw - 240.0 else ((-16.0 - reb_bonus) if bx > 330.0 else ((-8.0 - reb_bonus) if bx > 220.0 else 10.0))
    if best_score > min_thresh:
        return True, tier, best_curve
    return False, _TIER_STD, 0


def _find_best_pass_plan(
    bx: float,
    by: float,
    mates: list[sdk.PlayerView],
    prim_slot: int,
    n_opps: int,
    opp_gk_y: float,
    pw: float,
    ph: float,
    gh: float,
    in_attack_corner: bool,
) -> tuple[int, float, float, float, bool]:
    """Pre-steer pass/cutback/Segundo-Palo/vertical-outlet planner.

    Returns `(target_slot, aim_x, aim_y, pass_val, is_tapin)`.
    """
    best_val = 0.0
    best_slot = -1
    best_ax = pw
    best_ay = 0.0
    best_tapin = False

    if bx < -pw * 0.75:
        return -1, pw, 0.0, 0.0, False

    min_dx = -170.0 if in_attack_corner else (-45.0 if bx > 460.0 else (-15.0 if bx > 340.0 else 55.0))
    opp_x_arr = _OPP_X
    opp_y_arr = _OPP_Y

    for m in mates:
        if m.slot == prim_slot or m.slot == 0:
            continue
        if m.x < bx + min_dx:
            continue
        dist = _HYPOT(m.x - bx, m.y - by)
        if dist < 75.0 or dist > 640.0:
            continue

        t_lead = _clamp(dist / 5.5, 3.0, 14.0)
        lx = _clamp(m.x + m.vx * t_lead, -pw + 45.0, pw - 32.0)
        ly = _clamp(m.y + m.vy * t_lead, -ph + 28.0, ph - 28.0)

        blk = _lane_blocked(bx, by, lx, ly, n_opps, -1, 22.0)
        if blk >= 0.48:
            continue

        gb1 = _lane_blocked(lx, ly, pw, -(gh - 20.0), n_opps, -1, 20.0)
        gb2 = _lane_blocked(lx, ly, pw, gh - 20.0, n_opps, -1, 20.0)
        min_gblk = gb1 if gb1 < gb2 else gb2

        recv_sp = 300.0
        for oi in range(n_opps):
            d = _HYPOT(opp_x_arr[oi] - lx, opp_y_arr[oi] - ly)
            if d < recv_sp:
                recv_sp = d

        # Require open receiver outside immediate box scrambles
        if recv_sp < 52.0 and lx < 420.0:
            continue

        val = (lx - bx) * 0.0115 - blk * 2.4 - min_gblk * 0.90 + min(recv_sp, 150.0) * 0.0095
        is_tapin = False

        if in_attack_corner and lx > pw - 270.0 and abs(ly) < gh + 38.0:
            val += 4.2
            is_tapin = True
        elif lx > 425.0 and abs(ly) < gh + 32.0 and abs(ly - opp_gk_y) > 54.0 and min_gblk < 0.45:
            val += 3.6
            is_tapin = True
        elif bx > 440.0 and abs(by) > 95.0 and lx > 370.0 and abs(ly) < 75.0 and min_gblk < 0.45:
            val += 3.4
            is_tapin = True
        elif bx < 120.0 and lx > bx + 165.0 and recv_sp > 88.0 and blk < 0.30:
            val += 1.65

        if val > best_val:
            best_val = val
            best_slot = m.slot
            best_ax = lx
            best_ay = ly
            best_tapin = is_tapin

    return best_slot, best_ax, best_ay, best_val, best_tapin


def _vel_comp_strike(aim_nx: float, aim_ny: float, bvx: float, bvy: float, kick_spd: float = 7.2) -> tuple[float, float]:
    """Compute velocity-compensated unit strike vector `(ux, uy)` to drive ball along `(aim_nx, aim_ny)`."""
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny
    ux_p = -v_perp_x / kick_spd
    uy_p = -v_perp_y / kick_spd
    mag = _HYPOT(ux_p, uy_p)
    if mag > 0.70:
        sc = 0.70 / mag
        ux_p *= sc
        uy_p *= sc
        mag = 0.70
    u_par = _SQRT(max(0.01, 1.0 - mag * mag))
    ux = u_par * aim_nx + ux_p
    uy = u_par * aim_ny + uy_p
    ul = max(1e-6, _HYPOT(ux, uy))
    return ux / ul, uy / ul


def _best_goal_corner(
    ix: float,
    iy: float,
    n_opps: int,
    opp_gk_slot: int,
    opp_gk_y: float,
    pw: float,
    ph: float,
    gh: float,
) -> tuple[float, float, float]:
    """Choose best shot target `(tx, ty, shot_blk)` including banana-approach offsets & bank shots."""
    safe_y = gh - 19.0
    best_y = 0.0
    best_cost = 1e9
    best_blk = 1e9
    for frac_y in _GOAL_CAND_FRACS:
        cy = safe_y * frac_y
        blk = _lane_blocked(ix, iy, pw, cy, n_opps, opp_gk_slot, 21.0)
        gk_dist = abs(cy - opp_gk_y)
        gk_pen = max(0.0, (70.0 - gk_dist) / 70.0) * 1.1
        cost = blk + gk_pen - 0.12 * abs(frac_y)
        if cost < best_cost:
            best_cost = cost
            best_y = cy
            best_blk = blk

    # Proactive banana-approach offsets when straight lane is contested
    if best_blk > 0.25 and ix > 210.0:
        for off_y in _BANANA_OFF_Y:
            blk = _lane_blocked(ix, iy, pw, off_y, n_opps, opp_gk_slot, 19.0)
            gk_dist = abs(off_y - opp_gk_y)
            cost = blk + max(0.0, (70.0 - gk_dist) / 70.0) * 0.9 + (0.15 if abs(off_y) > gh else 0.0)
            if cost < best_cost:
                best_cost = cost
                best_y = off_y
                best_blk = blk

    # Forward-english sideline bank shot when pinned wide in attacking third
    if abs(iy) > 165.0 and ix > 250.0 and best_blk > 0.35:
        wall_y = -(ph - _BR) if iy < 0.0 else (ph - _BR)
        d1 = abs(wall_y - iy)
        d2 = abs(wall_y - (-opp_gk_y * 0.45))
        frac = d1 / max(d1 + 2.18 * d2, 1e-3)
        bx_bank = ix + (pw - ix) * frac
        if _lane_blocked(ix, iy, bx_bank, wall_y, n_opps, opp_gk_slot, 19.0) < 0.30:
            return bx_bank, wall_y, 0.22

    return pw, best_y, best_blk


def step_fn(state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    ball = state.ball
    bx, by, bvx, bvy, bo = ball.x, ball.y, ball.vx, ball.vy, ball.omega
    my_players = state.my_players
    opp_players = state.opp_players
    n_opps = len(opp_players)
    mem = _get_mem(state.match_id)

    inputs = _INPUTS
    curves = _CURVES
    for i in range(5):
        inputs[i] = 0
        curves[i] = 0

    if state.is_finished or state.is_goal_scored:
        mem.last_phase = state.phase
        return inputs, curves

    if state.phase != mem.last_phase:
        mem.kickoff_ticks = 0
        mem.last_phase = state.phase
    elif state.is_our_kickoff or state.is_opp_kickoff:
        mem.kickoff_ticks += 1

    # --- 1. Blind Fog-of-Stats Scouting & Preallocated Opp Arrays ---
    opp_gk_slot = 0
    opp_gk_x = -1e9
    opp_min_x = 1e9
    opp_x_arr = _OPP_X
    opp_y_arr = _OPP_Y
    opp_vx_arr = _OPP_VX
    opp_vy_arr = _OPP_VY

    for oi in range(n_opps):
        op = opp_players[oi]
        if op.stamina > mem.opp_max_stam[oi]:
            mem.opp_max_stam[oi] = op.stamina
        if op.x > opp_gk_x:
            opp_gk_x = op.x
            opp_gk_slot = oi
        if op.x < opp_min_x:
            opp_min_x = op.x
        opp_x_arr[oi] = op.x
        opp_y_arr[oi] = op.y
        opp_vx_arr[oi] = op.vx
        opp_vy_arr[oi] = op.vy

    opp_gk = opp_players[opp_gk_slot]
    gk_spd_now = _HYPOT(opp_gk.vx, opp_gk.vy)
    if gk_spd_now > 3.65:
        mem.opp_gk_spd_scale = 1.24
    elif gk_spd_now > 3.25 and mem.opp_gk_spd_scale < 1.18:
        mem.opp_gk_spd_scale = 1.18

    dvx = bvx - mem.prev_bvx
    dvy = bvy - mem.prev_bvy
    if _HYPOT(dvx, dvy) > 6.7 and bx > -300.0:
        mem.opp_cannon_seen = True
    mem.prev_bvx = bvx
    mem.prev_bvy = bvy

    # --- 2. Predict Ball Trajectory (54 ticks when defending, 36 ticks when upfield) ---
    pred_len = 36 if (bx > 100.0 and bvx > -1.0) else 54
    n_pred = _PRED.predict(bx, by, bvx, bvy, bo, ticks=pred_len, stop_on_goal=False)
    pxs = _PRED.xs
    pys = _PRED.ys
    pvxs = _PRED.vxs
    pvys = _PRED.vys

    shot_t = -1
    shot_y = 0.0
    goal_line_x = -pw + _BR + 2.0
    for t in range(1, n_pred + 1):
        tx = pxs[t]
        ty = pys[t]
        if tx <= goal_line_x and abs(ty) <= gh + 22.0:
            shot_t = t
            shot_y = ty
            break

    # --- 3. Exact Trajectory Interception TTIs (O(1) per step) ---
    my_ttis = _MY_TTIS
    my_ix = _MY_IX
    my_iy = _MY_IY
    my_ivx = _MY_IVX
    my_ivy = _MY_IVY

    for i in range(5):
        mp = my_players[i]
        rtbl = _REACH_GK_T if i == 0 else _REACH_125_T
        tti, ix, iy, ivx, ivy = _compute_tti_traj(
            mp.x, mp.y, mp.vx, mp.vy, n_pred, pxs, pys, pvxs, pvys, rtbl, _PR + _BR + 2.5
        )
        my_ttis[i] = tti
        my_ix[i] = ix
        my_iy[i] = iy
        my_ivx[i] = ivx
        my_ivy[i] = ivy

    opp_min_tti = 999
    opp_ball_dist = 999.0
    danger_opp = opp_players[0]
    danger_score = -1e9
    far_post_threat: sdk.PlayerView | None = None

    for oi in range(n_opps):
        op = opp_players[oi]
        d_b = _HYPOT(op.x - bx, op.y - by)
        if d_b < opp_ball_dist:
            opp_ball_dist = d_b
        if opp_min_tti <= 18 and d_b > opp_min_tti * 4.5 + 110.0:
            o_tti = 999
        else:
            o_tti = _compute_opp_tti(
                op.x, op.y, op.vx, op.vy, n_pred, pxs, pys, _PR + _BR + 2.5, opp_min_tti
            )
        if o_tti < opp_min_tti:
            opp_min_tti = o_tti
        d_sc = -op.x + (30.0 if abs(op.y) < 160.0 else 0.0)
        if d_sc > danger_score:
            danger_score = d_sc
            danger_opp = op
        if op.x < -180.0 and op.y * by < 0.0 and abs(op.y) < 185.0:
            if far_post_threat is None or op.x < far_post_threat.x:
                far_post_threat = op

    # --- 4. Handle Kickoffs Cleanly ---
    if state.is_our_kickoff:
        kicker_slot = 2
        best_kd = 1e9
        for i in range(1, 5):
            d = _HYPOT(my_players[i].x - bx, my_players[i].y - by)
            if d < best_kd:
                best_kd = d
                kicker_slot = i

        top_opps = 0
        for op in opp_players:
            if op.y < 0.0:
                top_opps += 1
        wing_sign = 1.0 if top_opps > 2 else -1.0
        ko_target_x = 240.0
        ko_target_y = wing_sign * 240.0
        ko_dx = ko_target_x - bx
        ko_dy = ko_target_y - by
        ko_d = _HYPOT(ko_dx, ko_dy)
        ko_ux, ko_uy = ko_dx / ko_d, ko_dy / ko_d

        for i in range(5):
            mp = my_players[i]
            if i == 0:
                inputs[i] = _STEER(mp.x, mp.y, mp.vx, mp.vy, -pw + 32.0, 0.0, arrive_radius=8.0)
            elif i == kicker_slot:
                can_k = _CAN_KICK(mp.x, mp.y, bx, by, kick_cooldown=mp.kick_cooldown)
                kd_x = bx - mp.x
                kd_y = by - mp.y
                kd_len = _HYPOT(kd_x, kd_y)
                align = ((kd_x * ko_ux + kd_y * ko_uy) / kd_len) if kd_len > 1e-6 else 0.0
                if can_k and align > 0.78:
                    inputs[i] = _INPUT_KICK | (_TIER_MED << _KICK_SHIFT)
                    curves[i] = int(-wing_sign * 45)
                    mem.last_pass_slot = i
                    mem.last_pass_tick = state.tick
                else:
                    tx_k = bx - ko_ux * _STRIKE_DIST
                    ty_k = by - ko_uy * _STRIKE_DIST
                    if (bx - mp.x) * ko_ux + (by - mp.y) * ko_uy > 0.0 and abs((mp.x - bx) * (-ko_uy) + (mp.y - by) * ko_ux) < 12.0:
                        tx_k = bx + ko_ux * 6.0
                        ty_k = by + ko_uy * 6.0
                    inputs[i] = _STEER(mp.x, mp.y, mp.vx, mp.vy, tx_k, ty_k, brake_lead=0.5, arrive_radius=1.5, sprint=(best_kd > 50.0 and mp.stamina_ratio > 0.60))
            else:
                if i == (3 if wing_sign < 0 else 4):
                    tx, ty = 75.0, wing_sign * 215.0
                elif i == 1:
                    tx, ty = -230.0, 0.0
                else:
                    tx, ty = -30.0, -wing_sign * 135.0
                inputs[i] = _STEER(mp.x, mp.y, mp.vx, mp.vy, tx, ty, arrive_radius=6.0)
        return inputs, curves

    if state.is_opp_kickoff:
        for i in range(5):
            mp = my_players[i]
            if i == 0:
                tx, ty = -pw + 30.0, _clamp(by * 0.2, -40.0, 40.0)
            elif i == 1:
                tx, ty = -235.0, 0.0
            elif i == 2:
                tx, ty = -122.0, 0.0
            elif i == 3:
                tx, ty = -140.0, -135.0
            else:
                tx, ty = -140.0, 135.0
            inputs[i] = _STEER(mp.x, mp.y, mp.vx, mp.vy, tx, ty, arrive_radius=6.0)
        return inputs, curves

    # --- 5. Sweeper-Cannon GK (Slot 0) ---
    gk = my_players[0]
    gk_attrs = MY_ATTRS[0]
    gk_stam_r = gk.stamina_ratio
    gk_base_x = -pw + (23.0 if mem.opp_cannon_seen else 27.0)

    gk_can_kick = _CAN_KICK(gk.x, gk.y, bx, by, kick_cooldown=gk.kick_cooldown)
    if gk_can_kick:
        if not _is_own_goal_kick(gk.x, gk.y, bx, by, pw, gh) and (bx - gk.x >= -0.5 or (abs(by) > gh + 28.0 and bx - gk.x >= -8.0)):
            # Vertical Twin-Tower outlet scan (only pass to players >= -240!)
            best_gk_slot = -1
            best_gk_sc = -1e9
            for m in my_players:
                if m.slot == 0 or m.x < -220.0:
                    continue
                d_m = _HYPOT(m.x - bx, m.y - by)
                if d_m < 140.0:
                    continue
                ux_g = (bx - gk.x) / max(_HYPOT(bx - gk.x, by - gk.y), 1e-6)
                uy_g = (by - gk.y) / max(_HYPOT(bx - gk.x, by - gk.y), 1e-6)
                dot = ((m.x - bx) * ux_g + (m.y - by) * uy_g) / d_m
                if dot < 0.72:
                    continue
                blk_g = _lane_blocked(bx, by, m.x, m.y, n_opps, -1, 22.0)
                if blk_g < 0.35:
                    sc_g = (m.x - bx) * 0.15 - blk_g * 80.0
                    if sc_g > best_gk_sc:
                        best_gk_sc = sc_g
                        best_gk_slot = m.slot

            if best_gk_slot != -1 and opp_ball_dist > 55.0:
                inputs[0] = _INPUT_KICK | (_TIER_STD << _KICK_SHIFT)
                mem.libero_launch_tick = state.tick
                mem.libero_target_slot = best_gk_slot
            else:
                clear_tier = _TIER_PWR if (gk_stam_r >= 0.78 and opp_ball_dist < 85.0) else _TIER_STD
                inputs[0] = _INPUT_KICK | (clear_tier << _KICK_SHIFT)
                # Straight emergency clearance (never curve across our own post line)

    # --- 6. Dynamic Futsal 4-0 Outfield Role Assignment (Slots 1..4, zero-alloc) ---
    prim_slot = 1
    best_p_cost = 1e9
    for i in (1, 2, 3, 4):
        mp = my_players[i]
        cost = float(my_ttis[i])
        if i == mem.prim_slot:
            cost -= 2.4
        if mp.x > bx + 18.0:
            cost += 14.0  # Prefer goal-side tackler when ball is behind attackers
        if i == 1:
            cost += 12.0 if (bx > 100.0 and mp.x < bx - 100.0) else 2.0
        if cost < best_p_cost:
            best_p_cost = cost
            prim_slot = i
    mem.prim_slot = prim_slot

    fixo_slot = 1 if prim_slot != 1 else 2
    best_fixo_sc = 1e9
    for s in (1, 2, 3, 4):
        if s == prim_slot:
            continue
        mp = my_players[s]
        sc = mp.x - (130.0 if s == 1 else 0.0) - mp.stamina * 35.0
        if s == mem.fixo_slot:
            sc -= 25.0
        if sc < best_fixo_sc:
            best_fixo_sc = sc
            fixo_slot = s
    mem.fixo_slot = fixo_slot

    s_a = 0
    s_b = 0
    for s in (1, 2, 3, 4):
        if s != prim_slot and s != fixo_slot:
            if s_a == 0:
                s_a = s
            else:
                s_b = s
    if by >= 0.0:
        if my_players[s_a].y < my_players[s_b].y:
            wing_far_slot, wing_ball_slot = s_a, s_b
        else:
            wing_far_slot, wing_ball_slot = s_b, s_a
    else:
        if my_players[s_a].y > my_players[s_b].y:
            wing_far_slot, wing_ball_slot = s_a, s_b
        else:
            wing_far_slot, wing_ball_slot = s_b, s_a

    # GK Movement
    if not (inputs[0] & _INPUT_KICK):
        fixo_x = my_players[fixo_slot].x
        our_best_tti = min(my_ttis[1], my_ttis[2], my_ttis[3], my_ttis[4])

        if shot_t > 0 and shot_t <= 56:
            save_x = _clamp(gk_base_x + (10.0 if shot_t > 20 else -4.0), -pw + 16.0, -pw + 38.0)
            save_y = _clamp(shot_y, -(gh - 12.0), gh - 12.0)
            gk_dist = _HYPOT(save_x - gk.x, save_y - gk.y)
            gk_sprint = ((gk_dist > 12.0 and shot_t <= 24) or (gk_dist / 2.2) > shot_t) and gk_stam_r > 0.14
            inputs[0] = _STEER(gk.x, gk.y, gk.vx, gk.vy, save_x, save_y, arrive_radius=2.0, sprint=gk_sprint)
        elif bx < -pw + 210.0 and my_ttis[0] < opp_min_tti - 2 and my_ttis[0] <= 24:
            inputs[0] = _STEER(gk.x, gk.y, gk.vx, gk.vy, my_ix[0] - 12.0, my_iy[0], brake_lead=0.5, arrive_radius=2.5, sprint=(opp_min_tti < 20 and gk_stam_r > 0.35))
        else:
            sweeper_safe = (
                bx > 260.0
                and bvx > -0.4
                and opp_ball_dist > 105.0
                and our_best_tti + 6 < opp_min_tti
                and opp_min_x > -140.0
                and fixo_x < -40.0
            )
            if sweeper_safe:
                tx = _clamp(bx - 760.0, -695.0, -560.0)
                ty = _clamp(by * 0.20, -65.0, 65.0)
                inputs[0] = _STEER(gk.x, gk.y, gk.vx, gk.vy, tx, ty, arrive_radius=13.0, sprint=False)
            else:
                t_track = 18 if bx < -300.0 else (12 if bx < -80.0 else 5)
                y_track = pys[min(t_track, n_pred)]
                depth = gk_base_x + _clamp((bx + pw) * 0.038, 0.0, 32.0)
                y_scale = 0.45 if bx < -320.0 else _clamp(gh / max(ph, 1.0), 0.24, 0.36)
                gy_home = _clamp(y_track * y_scale, -(gh - 12.0), gh - 12.0)
                dist_home = _HYPOT(depth - gk.x, gy_home - gk.y)
                urgent_retreat = gk.x > depth + 70.0 and (bvx < -1.0 or opp_ball_dist < 95.0 or bx < 150.0)
                deadband = 13.0 if bx > -80.0 else 3.5
                inputs[0] = _STEER(
                    gk.x, gk.y, gk.vx, gk.vy, depth, gy_home,
                    arrive_radius=deadband,
                    sprint=(urgent_retreat and gk_stam_r > 0.14 and dist_home > 40.0),
                )

    score_diff = state.my_score - state.opp_score
    lockdown_late = score_diff > 0 and state.tick >= 8600
    if lockdown_late:
        fixo_max_x = -45.0
    elif score_diff > 0:
        fixo_max_x = 40.0
    elif score_diff == 0:
        fixo_max_x = 68.0
    else:
        fixo_max_x = 94.0

    our_best_tti = min(my_ttis[1], my_ttis[2], my_ttis[3], my_ttis[4])
    our_control = our_best_tti <= opp_min_tti + 2
    in_attack_corner = (bx > pw - 185.0) and (abs(by) > gh + 8.0)
    wb_p = my_players[wing_ball_slot]
    wf_p = my_players[wing_far_slot]
    rebound_ready = bx > 350.0 and (
        (wb_p.x > 440.0 and abs(wb_p.y) < 160.0) or (wf_p.x > 440.0 and abs(wf_p.y) < 160.0)
    )

    # --- 7. Primary Ball-Player Pre-Steer Plan, Kick & Drive-Through-Ball ---
    prim = my_players[prim_slot]
    prim_attrs = MY_ATTRS[prim_slot]
    prim_stam_r = prim.stamina_ratio
    ix, iy, ivx, ivy = my_ix[prim_slot], my_iy[prim_slot], my_ivx[prim_slot], my_ivy[prim_slot]
    p_tti = my_ttis[prim_slot]
    d_prim_ball = _HYPOT(prim.x - bx, prim.y - by)
    prim_can_kick = _CAN_KICK(prim.x, prim.y, bx, by, kick_cooldown=prim.kick_cooldown)

    if d_prim_ball < 110.0 or p_tti <= 13:
        pass_slot, pass_ax, pass_ay, pass_val, is_tapin = _find_best_pass_plan(
            bx, by, my_players, prim_slot, n_opps, opp_gk.y, pw, ph, gh, in_attack_corner
        )
        shot_gx, shot_cy, shot_blk = _best_goal_corner(ix, iy, n_opps, opp_gk_slot, opp_gk.y, pw, ph, gh)
    else:
        pass_slot, pass_ax, pass_ay, pass_val, is_tapin = -1, pw, 0.0, 0.0, False
        shot_gx, shot_cy, shot_blk = pw, 0.0, 0.0

    # Choose shared aim target BEFORE steering so approach lines up cleanly with pass/shot/channel!
    in_def_danger = bx < -310.0 and (opp_ball_dist < 72.0 or opp_min_tti <= p_tti + 6)
    want_pass = False
    if bx < -pw + 55.0 and abs(by) > gh + 20.0:
        tx_aim = bx + 110.0
        ty_aim = by - (55.0 if by > 0.0 else -55.0)
    elif in_def_danger:
        if pass_slot != -1 and pass_ax > bx + 110.0:
            tx_aim, ty_aim = pass_ax, pass_ay
            want_pass = True
        else:
            top_opps = 0
            bot_opps = 0
            for op in opp_players:
                if op.x < 80.0:
                    if op.y < 0.0:
                        top_opps += 1
                    else:
                        bot_opps += 1
            flank_sign = -1.0 if top_opps <= bot_opps else 1.0
            tx_aim = bx + 380.0
            ty_aim = _clamp(flank_sign * 195.0, -ph + 40.0, ph - 40.0)
    elif in_attack_corner:
        if pass_slot != -1:
            tx_aim, ty_aim = pass_ax, pass_ay
            want_pass = True
        else:
            tx_aim, ty_aim = pw - 145.0, (-30.0 if by > 0.0 else 30.0)
    elif bx > 180.0:
        tx_aim, ty_aim = shot_gx, shot_cy
        if pass_slot != -1 and is_tapin and not (bx > 500.0 and shot_blk < 0.30):
            tx_aim, ty_aim = pass_ax, pass_ay
            want_pass = True
        elif shot_blk > 0.50 and pass_slot != -1 and pass_val > 1.2:
            tx_aim, ty_aim = pass_ax, pass_ay
            want_pass = True
    elif pass_slot != -1 and (opp_ball_dist < 82.0 or pass_val > 1.80):
        tx_aim, ty_aim = pass_ax, pass_ay
        want_pass = True
    elif 40.0 < bx < 240.0 and shot_blk > 0.35 and opp_ball_dist > 60.0:
        # Half-Space Channel Drag to dislocate opponent Fixo
        top_b = _lane_blocked(ix, iy, min(pw - 110.0, ix + 240.0), -150.0, n_opps, opp_gk_slot, 24.0)
        bot_b = _lane_blocked(ix, iy, min(pw - 110.0, ix + 240.0), 150.0, n_opps, opp_gk_slot, 24.0)
        tx_aim = min(pw - 95.0, ix + 240.0)
        ty_aim = -150.0 if top_b <= bot_b else 150.0
    else:
        tx_aim, ty_aim = shot_gx, shot_cy * 0.5

    aim_dx = tx_aim - ix
    aim_dy = ty_aim - iy
    aim_len = max(1e-4, _HYPOT(aim_dx, aim_dy))
    aim_nx = aim_dx / aim_len
    aim_ny = aim_dy / aim_len

    if prim_can_kick:
        fwd_x = bx - prim.x
        own_goal_risk = _is_own_goal_kick(prim.x, prim.y, bx, by, pw, gh)
        if lockdown_late and bx > 490.0 and abs(by) > 165.0 and not own_goal_risk:
            inputs[prim_slot] = _INPUT_KICK | (_TIER_SOFT << _KICK_SHIFT)
        elif in_def_danger and not own_goal_risk and (fwd_x > -2.0 or abs(by) > gh + 24.0):
            clr_tier = _TIER_PWR if (opp_ball_dist < 52.0 and prim_stam_r > 0.74) else _TIER_STD
            inputs[prim_slot] = _INPUT_KICK | (clr_tier << _KICK_SHIFT)
        elif not own_goal_risk:
            if bx > 210.0 or opp_gk.x < pw - 160.0 or (bx > 60.0 and opp_gk.x < pw - 110.0):
                shoot_ok, s_tier, s_curve, s_score, _ = _eval_best_shot(
                    prim, prim_attrs, ball, n_opps, opp_gk_slot, opp_gk.x, opp_gk.y, mem.opp_gk_spd_scale, pw, ph, gh, rebound_ready
                )
            else:
                shoot_ok, s_tier, s_curve, s_score = False, _TIER_STD, 0, -1e9
            if shoot_ok and (s_score >= 4.0 or not want_pass or not is_tapin or bx > pw - 210.0):
                inputs[prim_slot] = _INPUT_KICK | (s_tier << _KICK_SHIFT)
                curves[prim_slot] = s_curve
            else:
                k_ux = fwd_x / max(d_prim_ball, 1e-6)
                k_uy = (by - prim.y) / max(d_prim_ball, 1e-6)
                cos_align = k_ux * aim_nx + k_uy * aim_ny
                urgent = opp_ball_dist < 56.0 or opp_min_tti <= p_tti + 3
                if want_pass and cos_align > (0.76 if urgent else 0.85):
                    dist_p = _HYPOT(tx_aim - bx, ty_aim - by)
                    p_tier = _TIER_SOFT if dist_p < 170.0 else (_TIER_MED if dist_p < 380.0 else _TIER_STD)
                    inputs[prim_slot] = _INPUT_KICK | (p_tier << _KICK_SHIFT)
                    if dist_p > 170.0 and prim_stam_r > 0.52 and _lane_blocked(bx, by, tx_aim, ty_aim, n_opps, -1, 28.0) > 0.14:
                        curves[prim_slot] = -48 if (by > ty_aim) else 48
                    mem.last_pass_slot = prim_slot
                    mem.last_pass_tick = state.tick
                elif in_attack_corner and cos_align > 0.78:
                    inputs[prim_slot] = _INPUT_KICK | (_TIER_MED << _KICK_SHIFT)
                    curves[prim_slot] = -55 if by > 0.0 else 55
                elif opp_ball_dist < 48.0 and fwd_x > 1.5:
                    duel_tier = _TIER_MED if prim_stam_r > 0.45 else _TIER_SOFT
                    inputs[prim_slot] = _INPUT_KICK | (duel_tier << _KICK_SHIFT)
                    if bx > 240.0:
                        curves[prim_slot] = -55 if by > 0.0 else 55
                elif bx > 380.0 and cos_align > 0.82 and opp_ball_dist < 64.0:
                    inputs[prim_slot] = _INPUT_KICK | ((_TIER_PWR if prim_stam_r > 0.62 else _TIER_STD) << _KICK_SHIFT)
                    curves[prim_slot] = -60 if by > 0.0 else 60
                elif cos_align > 0.87 and bx < 350.0 and _HYPOT(bvx, bvy) < 2.4 and opp_ball_dist > 95.0:
                    inputs[prim_slot] = _INPUT_KICK | (_TIER_SOFT << _KICK_SHIFT)

    if not (inputs[prim_slot] & _INPUT_KICK):
        strike_nx, strike_ny = _vel_comp_strike(aim_nx, aim_ny, ivx, ivy, 7.2)
        behind_ball = (ix - prim.x) * strike_nx + (iy - prim.y) * strike_ny
        perp_err = abs((prim.x - ix) * (-strike_ny) + (prim.y - iy) * strike_nx)

        if bx < -pw + 46.0 and abs(by) > ph - 44.0:
            ax = -pw + 22.0
            ay = iy - (28.0 if iy > 0.0 else -28.0)
            brake = 0.6
        elif behind_ball > -4.0:
            if perp_err < 16.0 and d_prim_ball < 88.0:
                ax = ix + strike_nx * 7.0
                ay = iy + strike_ny * 7.0
                brake = 0.35
            else:
                ax = ix - strike_nx * _STRIKE_DIST
                ay = iy - strike_ny * _STRIKE_DIST
                brake = 0.65
        else:
            side_sign = -1.0 if prim.y < iy else 1.0
            if abs(prim.y - iy) < 8.0:
                side_sign = -1.0 if iy > 0.0 else 1.0
            arc_r = _PR + _BR + 16.0
            ax = ix - strike_nx * (_STRIKE_DIST + 10.0) - strike_ny * (side_sign * arc_r)
            ay = iy - strike_ny * (_STRIKE_DIST + 10.0) + strike_nx * (side_sign * arc_r)
            brake = 0.75

        ax = _clamp(ax, -pw + _PR + 1.0, pw - _PR - 1.0)
        ay = _clamp(ay, -ph + _PR + 1.0, ph - _PR - 1.0)
        prim_d = _HYPOT(ax - prim.x, ay - prim.y)

        urgent_def = (not our_control) and bx < -280.0 and bvx < -1.5 and prim_d > 50.0 and prim_stam_r > 0.50
        race_close = abs(p_tti - opp_min_tti) <= 8 and prim_d > 44.0 and prim_stam_r > 0.60
        breakaway = our_control and bx > 120.0 and prim_d > 70.0 and prim_stam_r > 0.64
        libero_chase = (state.tick - mem.libero_launch_tick) < 38 and prim_slot == mem.libero_target_slot and prim_stam_r > 0.62
        prim_sprint = urgent_def or race_close or breakaway or libero_chase
        inputs[prim_slot] = _STEER(prim.x, prim.y, prim.vx, prim.vy, ax, ay, brake_lead=brake, arrive_radius=1.5, sprint=prim_sprint)

    # --- 8. Fixo Rest-Defense Positioning (with one-touch kick & step-up tackle!) ---
    fixo = my_players[fixo_slot]
    fixo_can_kick = _CAN_KICK(fixo.x, fixo.y, bx, by, kick_cooldown=fixo.kick_cooldown)
    if fixo_can_kick and not _is_own_goal_kick(fixo.x, fixo.y, bx, by, pw, gh):
        if bx > 240.0 or (bx > 100.0 and opp_gk.x < pw - 110.0):
            shoot_ok, s_tier, s_curve = _eval_best_shot_fast(
                fixo, MY_ATTRS[fixo_slot], ball, n_opps, opp_gk_slot, opp_gk.x, opp_gk.y, mem.opp_gk_spd_scale, pw, ph, gh, rebound_ready
            )
            if shoot_ok:
                inputs[fixo_slot] = _INPUT_KICK | (s_tier << _KICK_SHIFT)
                curves[fixo_slot] = s_curve
        if not (inputs[fixo_slot] & _INPUT_KICK) and (bx - fixo.x > 1.5) and bx < -150.0 and opp_ball_dist < 72.0:
            inputs[fixo_slot] = _INPUT_KICK | (_TIER_STD << _KICK_SHIFT)

    if not (inputs[fixo_slot] & _INPUT_KICK):
        if our_control:
            fx_x = _clamp(bx - 220.0, -pw + 150.0, fixo_max_x)
            fx_y = _clamp(by * 0.40, -135.0, 135.0)
        else:
            if bx < 40.0 and fixo.x < bx - 4.0 and _HYPOT(bx - fixo.x, by - fixo.y) < 105.0:
                fx_x = bx - 14.0
                fx_y = by
            elif bx < -255.0 and abs(by) > 165.0:
                fx_x = _clamp(bx - 95.0, -pw + 115.0, -230.0)
                fx_y = _clamp(by * 0.42, -95.0, 95.0)
            elif bx < -340.0:
                fx_x = _clamp(bx - 125.0, -pw + 115.0, -200.0)
                fx_y = _clamp(by * 0.54, -115.0, 115.0)
            else:
                fx_x = _clamp(bx * 0.62 + (-pw) * 0.38, -pw + 135.0, fixo_max_x)
                fx_y = _clamp(by * 0.52, -140.0, 140.0)
            if danger_opp.x < bx - 30.0 and danger_opp.x < -55.0 and abs(danger_opp.y) < 175.0:
                fx_x = min(fx_x, danger_opp.x - 28.0)
                fx_y = fx_y * 0.45 + danger_opp.y * 0.55

        fixo_urgent = bx < -180.0 and danger_opp.x < fixo.x - 10.0 and not our_control and fixo.stamina_ratio > 0.56
        inputs[fixo_slot] = _STEER(
            fixo.x, fixo.y, fixo.vx, fixo.vy, fx_x, fx_y,
            arrive_radius=8.0,
            sprint=fixo_urgent,
        )

    # --- 9. Off-Ball Attacking & Pressing Roles (4-0 Rotation + Asymmetric Overload + Segundo Palo) ---
    opp_sign_y = -1.0 if by >= 0.0 else 1.0
    attack_phase = our_control or (bx > 90.0 and (p_tti <= opp_min_tti + 14 or bvx > 1.2))

    for slot_role, slot_idx in ((0, wing_ball_slot), (1, wing_far_slot)):
        mp = my_players[slot_idx]
        stam_r = mp.stamina_ratio
        if _CAN_KICK(mp.x, mp.y, bx, by, kick_cooldown=mp.kick_cooldown) and not _is_own_goal_kick(mp.x, mp.y, bx, by, pw, gh):
            if bx > 240.0 or (bx > 100.0 and opp_gk.x < pw - 110.0):
                shoot_ok, s_tier, s_curve = _eval_best_shot_fast(
                    mp, MY_ATTRS[slot_idx], ball, n_opps, opp_gk_slot, opp_gk.x, opp_gk.y, mem.opp_gk_spd_scale, pw, ph, gh, rebound_ready
                )
                if shoot_ok:
                    inputs[slot_idx] = _INPUT_KICK | (s_tier << _KICK_SHIFT)
                    curves[slot_idx] = s_curve
                    continue
            if bx < -180.0 and bx - mp.x > 1.5 and opp_ball_dist < 66.0:
                inputs[slot_idx] = _INPUT_KICK | (_TIER_STD << _KICK_SHIFT)
                continue

        just_passed = (slot_idx == mem.last_pass_slot) and (state.tick - mem.last_pass_tick < 48)
        if just_passed and bx > -120.0:
            tx = _clamp(bx + 230.0, 120.0, pw - 95.0)
            ty = opp_sign_y * 125.0
            inputs[slot_idx] = _STEER(mp.x, mp.y, mp.vx, mp.vy, tx, ty, arrive_radius=8.0, sprint=(stam_r > 0.68))
            continue

        if slot_role == 0:
            if attack_phase:
                if bx > 320.0 and abs(by) > 90.0:
                    tx = _clamp(bx - 55.0, 420.0, pw - 145.0)
                    ty = _clamp(by * 0.25, -75.0, 75.0)
                elif bx > 320.0:
                    tx = _clamp(bx + 85.0, 440.0, pw - 135.0)
                    ty = _clamp(by + (125.0 if by < 0.0 else -125.0), -175.0, 175.0)
                else:
                    tx = _clamp(bx + 150.0, -90.0, pw - 130.0)
                    ty = _clamp(by - (145.0 if by > 0.0 else -145.0), -200.0, 200.0)
                    if abs(tx - bx) < 70.0 and abs(ty - by) < 70.0:
                        tx = _clamp(bx - 120.0, -250.0, 480.0)
            else:
                tx = _clamp(bx - 65.0, -pw + 155.0, 210.0)
                ty = _clamp(by * 0.72 - opp_sign_y * 45.0, -ph + 50.0, ph - 50.0)

            for j in (1, 2, 3, 4):
                if j == slot_idx:
                    continue
                mj = my_players[j]
                sdx = mp.x - mj.x
                sdy = mp.y - mj.y
                sd2 = sdx * sdx + sdy * sdy
                if 1.0 < sd2 < 4225.0:
                    sd = _SQRT(sd2)
                    tx += (sdx / sd) * 42.0
                    ty += (sdy / sd) * 42.0

            dist_t = _HYPOT(tx - mp.x, ty - mp.y)
            sp = (
                (state.tick - mem.libero_launch_tick < 40 and slot_idx == mem.libero_target_slot)
                or (attack_phase and bx > 180.0 and dist_t > 120.0)
            ) and stam_r > 0.66
            inputs[slot_idx] = _STEER(mp.x, mp.y, mp.vx, mp.vy, tx, ty, arrive_radius=8.0, sprint=sp)
        else:
            if attack_phase:
                if bx > 280.0:
                    tx = _clamp(bx + 215.0, 500.0, pw - 84.0)
                    ty = opp_sign_y * _clamp(88.0 - max(0.0, (bx - 240.0) * 0.14), 48.0, 94.0)
                    sp = stam_r > 0.58 and _HYPOT(tx - mp.x, ty - mp.y) > 65.0
                else:
                    tx = _clamp(bx + 280.0, 40.0, pw - 105.0)
                    ty = opp_sign_y * 145.0
                    sp = _HYPOT(tx - mp.x, ty - mp.y) > 150.0 and stam_r > 0.68
            else:
                if far_post_threat is not None:
                    tx = _clamp(far_post_threat.x - 26.0, -pw + 140.0, 140.0)
                    ty = _clamp(far_post_threat.y * 0.82, -160.0, 160.0)
                    sp = False
                elif bx < -420.0 and not our_control:
                    # Deep-siege support pocket: keep vertical outlet >= -80 while closing top-of-half counter lane
                    tx = _clamp(bx + 540.0, -80.0, 60.0)
                    ty = opp_sign_y * 115.0
                    sp = False
                elif bx < -180.0:
                    tx = _clamp(bx + 620.0, 20.0, 260.0)
                    ty = opp_sign_y * 135.0
                    sp = False
                else:
                    tx = _clamp(bx - 75.0, -pw + 195.0, 220.0)
                    ty = opp_sign_y * 95.0
                    sp = False
            inputs[slot_idx] = _STEER(mp.x, mp.y, mp.vx, mp.vy, tx, ty, arrive_radius=8.0, sprint=sp)

    return inputs, curves


if __name__ == "__main__":
    sdk.run_bot(TEAM_NAME, ROSTER, step_fn, reset_fn=reset_fn)
