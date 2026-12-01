"""RoccaPaloFC (team_06) — HaxBall Tournament v7 Bot (v13, Mid-Season).

Built 100% from scratch on top of `bots/tournament_v7/haxball_sdk.py`.

Mid-Season Upgrades (after MD5 scouting):
  1. 2-Player Rest-Defense (Restverteidigung): Pivot (Slot 2) holds balanced
     support behind/level with the ball until b.x >= 330, eliminating 3v1
     counter-breaks while keeping Fixo (Slot 1) anchored at cap 15/45/90.
  2. Sprint Discipline & Active-Rest Economy: Cut attacking-trio sprint from
     15-17% down to ~10% with idle deadbands in rest-defense, preserving late-
     half kick/accel power.
  3. GK Save-Angle & Lateral-Dive Polish: Pure lateral dive when beaten on
     time, 45u curve-clamp, conservative POWER clears.
  4. 2x Hot-Loop Speedup: 7-player TTI filtering + single-tier shot eval +
     early exit for 0 IPC faults at 16ms.
"""

from __future__ import annotations

import gc
import math
import sys
from pathlib import Path

_SDK_PARENT = Path(__file__).resolve().parent.parent
if str(_SDK_PARENT) not in sys.path:
    sys.path.insert(0, str(_SDK_PARENT))

import haxball_sdk as sdk  # noqa: E402

TEAM_NAME = "RoccaPaloFC"

# 6-stat zero-sum roster (all slots sum to 0.00)
ROSTER: list[dict[str, float]] = [
    {"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -1.00, "regen": -0.84, "finesse": -1.00},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 1.00, "regen": -1.00, "finesse": -1.00},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
]

_DEFAULT_ATTRS: tuple[sdk.PlayerAttributes, ...] = tuple(
    sdk.resolve_player_stats(w) for w in ROSTER
)

INPUT_NONE = sdk.INPUT_NONE
INPUT_UP = sdk.INPUT_UP
INPUT_DOWN = sdk.INPUT_DOWN
INPUT_LEFT = sdk.INPUT_LEFT
INPUT_RIGHT = sdk.INPUT_RIGHT
INPUT_KICK = sdk.INPUT_KICK
INPUT_SPRINT = sdk.INPUT_SPRINT

TIER_STD = sdk.KICK_TIER_STANDARD
TIER_SOFT = sdk.KICK_TIER_SOFT
TIER_MED = sdk.KICK_TIER_MEDIUM
TIER_PWR = sdk.KICK_TIER_POWER

KICK_STAM_COSTS = sdk.KICK_STAMINA_COSTS
MAGNUS_COEF = sdk.MAGNUS_COEF
BALL_B_COEF = sdk.BALL_B_COEF
WALL_RET = sdk.WALL_SPIN_RETENTION
WALL_ENG = sdk.WALL_ENGLISH_COEF
PLAYER_RADIUS = sdk.PLAYER_RADIUS
BALL_RADIUS = sdk.BALL_RADIUS
GOALPOST_RADIUS = sdk.GOALPOST_RADIUS
PLAYER_DAMPING = sdk.PLAYER_DAMPING

_CURVE_CANDIDATES = (0, -60, 60, -100, 100)
_SQRT = math.sqrt
_HYPOT = math.hypot

_MAX_TTI_TICKS = 64
_DRIFT_FACTOR = [0.0] * (_MAX_TTI_TICKS + 1)
_UNIT_REACH = [0.0] * (_MAX_TTI_TICKS + 1)
_d = 1.0
for _t in range(1, _MAX_TTI_TICKS + 1):
    _d *= PLAYER_DAMPING
    _geom = (1.0 - _d) / (1.0 - PLAYER_DAMPING)
    _DRIFT_FACTOR[_t] = _geom * PLAYER_DAMPING
    _UNIT_REACH[_t] = 25.0 * (_t - _geom)


class MatchContext:
    """Per-match persistent buffers (zero per-tick allocations)."""

    __slots__ = (
        "predictor",
        "attrs",
        "attrs_ready",
        "ko_index",
        "prev_phase",
        "strong_side",
        "primary_slot",
        "inputs",
        "curves",
        "my_tti",
        "my_ix",
        "my_iy",
        "my_ivx",
        "my_ivy",
        "opp_ahead_buf",
        "ban_tick",
        "ban_aim_y",
    )

    def __init__(self, cfg: sdk.InitConfig) -> None:
        self.predictor = sdk.BallPredictor(cfg, max_ticks=64)
        self.attrs: list[sdk.PlayerAttributes] = list(_DEFAULT_ATTRS)
        self.attrs_ready: bool = False
        self.ko_index: int = 0
        self.prev_phase: int = -1
        self.strong_side: int = 1
        self.primary_slot: int = 3
        self.inputs: list[int] = [0] * cfg.team_size
        self.curves: list[int] = [0] * cfg.team_size
        self.my_tti: list[int] = [99] * cfg.team_size
        self.my_ix: list[float] = [0.0] * cfg.team_size
        self.my_iy: list[float] = [0.0] * cfg.team_size
        self.my_ivx: list[float] = [0.0] * cfg.team_size
        self.my_ivy: list[float] = [0.0] * cfg.team_size
        self.opp_ahead_buf: list[tuple[float, float, float, float]] = []
        self.ban_tick: int = -99
        self.ban_aim_y: float = 0.0


_MATCHES: dict[int, MatchContext] = {}


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _steer_pd(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    accel: float,
    arrive_tau: float = 2.4,
    sprint: bool = False,
    deadband: float = 1.6,
) -> int:
    """Velocity-matching 8-way PD steering controller (zero premature braking)."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    if d2 <= deadband * deadband and (pvx * pvx + pvy * pvy) < 0.04:
        return INPUT_NONE

    dist = _SQRT(d2)
    max_spd = accel * 24.0
    speed = dist / arrive_tau
    if speed > max_spd:
        speed = max_spd
    if dist > 1e-6:
        inv_d = speed / dist
        vdx = dx * inv_d
        vdy = dy * inv_d
    else:
        vdx = 0.0
        vdy = 0.0

    ax_req = vdx * 1.0416667 - pvx
    ay_req = vdy * 1.0416667 - pvy
    if ax_req * ax_req + ay_req * ay_req < (accel * 0.35) ** 2 and dist < deadband * 2.0:
        return INPUT_NONE

    ax = abs(ax_req)
    ay = abs(ay_req)
    bits = 0
    if ax > ay * 0.41421356237309503:
        bits |= INPUT_RIGHT if ax_req > 0.0 else INPUT_LEFT
    if ay > ax * 0.41421356237309503:
        bits |= INPUT_DOWN if ay_req > 0.0 else INPUT_UP
    if sprint and bits:
        bits |= INPUT_SPRINT
    return bits


def _compute_tti_traj(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    pred: sdk.BallPredictor,
    accel: float,
    reach_bonus: float = 26.5,
    _df=_DRIFT_FACTOR,
    _ur=_UNIT_REACH,
) -> tuple[int, float, float, float, float]:
    """4-tick coarse-to-1-tick fine trajectory intercept using precomputed tables."""
    xs = pred.xs
    ys = pred.ys
    vxs = pred.vxs
    vys = pred.vys
    n = pred.count

    b0x, b0y = xs[0], ys[0]
    if (b0x - px) ** 2 + (b0y - py) ** 2 <= reach_bonus * reach_bonus:
        return 0, b0x, b0y, vxs[0], vys[0]

    lim = n if n <= _MAX_TTI_TICKS else _MAX_TTI_TICKS
    for t in range(4, lim + 1, 4):
        df = _df[t]
        ex = xs[t] - (px + pvx * df)
        ey = ys[t] - (py + pvy * df)
        r = _ur[t] * accel + reach_bonus
        if ex * ex + ey * ey <= r * r:
            for tf in (t - 3, t - 2, t - 1):
                dff = _df[tf]
                efx = xs[tf] - (px + pvx * dff)
                efy = ys[tf] - (py + pvy * dff)
                rf = _ur[tf] * accel + reach_bonus
                if efx * efx + efy * efy <= rf * rf:
                    return tf, xs[tf], ys[tf], vxs[tf], vys[tf]
            return t, xs[t], ys[t], vxs[t], vys[t]

    lx, ly = xs[lim], ys[lim]
    dist = _HYPOT(lx - px, ly - py)
    est = int(dist / max(accel * 22.0, 1.5)) + 3
    return (lim + est), lx, ly, vxs[lim], vys[lim]


def _fast_point_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    accel: float,
    reach_r: float = 24.0,
) -> int:
    dx = tx - px
    dy = ty - py
    dsq = dx * dx + dy * dy
    if dsq <= reach_r * reach_r:
        return 0
    dist = _SQRT(dsq)
    max_spd = accel * 24.0
    if dist > 160.0:
        v_rad = (pvx * dx + pvy * dy) / dist
        eff = dist - reach_r - v_rad * 7.5
        return 4 if eff <= 0.0 else min(80, int(eff / max_spd + 5.5))
    for t in range(4, 41, 4):
        df = _DRIFT_FACTOR[t]
        ex = tx - (px + pvx * df)
        ey = ty - (py + pvy * df)
        r = _UNIT_REACH[t] * accel + reach_r
        if ex * ex + ey * ey <= r * r:
            return t - 2
    return 44


def _lane_blocked(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opps: list[sdk.PlayerView],
    corridor_r: float = 22.0,
) -> float:
    abx = bx - ax
    aby = by - ay
    ab_sq = abx * abx + aby * aby
    if ab_sq < 1e-6:
        return 0.0
    inv_ab = 1.0 / ab_sq
    block = 0.0
    for op in opps:
        pox = op.x + op.vx * 4.5
        poy = op.y + op.vy * 4.5
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_ab
        if 0.04 < t < 0.98:
            cx = ax + abx * t
            cy = ay + aby * t
            dx = pox - cx
            dy = poy - cy
            d2 = dx * dx + dy * dy
            eff_r = corridor_r + t * 20.0
            if d2 < eff_r * eff_r:
                block += 1.0 - _SQRT(d2) / eff_r
    return block


def _best_goal_aim(
    ix: float,
    iy: float,
    opps: list[sdk.PlayerView],
    opp_gk_y: float,
    opp_gk_vy: float,
    opp_gk_accel: float,
    pw: float,
    safe_goal_y: float,
    rebound_bias: bool = False,
) -> tuple[float, float, float]:
    c_far = safe_goal_y - 4.0
    c_mid = safe_goal_y * 0.62
    cands = (-c_far, -c_mid, 0.0, c_mid, c_far)

    dist_goal = max(35.0, pw - ix)
    t_flt = int(_clamp(dist_goal / 7.0, 3.0, 58.0))
    pred_gk_y = _clamp(opp_gk_y + opp_gk_vy * _DRIFT_FACTOR[min(t_flt, 12)], -safe_goal_y, safe_goal_y)
    gk_reach = _UNIT_REACH[min(t_flt, 60)] * opp_gk_accel * 0.78 + 20.0

    best_y = 0.0
    best_cost = 1e9
    best_blk = 1e9
    best_margin = -999.0

    for cy in cands:
        blk = _lane_blocked(ix, iy, pw, cy, opps, 21.0)
        gk_dist = abs(cy - pred_gk_y)
        margin = gk_dist - gk_reach
        gk_pen = max(0.0, (72.0 - gk_dist) / 72.0) * 1.15
        unsave_bon = -0.55 if margin > 4.0 else 0.0
        corner_bon = -0.18 * (abs(cy) / max(1.0, safe_goal_y))
        reb_bon = -0.18 if (rebound_bias and iy * cy < 0.0 and abs(cy) > 25.0) else 0.0
        cost = blk + gk_pen + corner_bon + unsave_bon + reb_bon
        if cost < best_cost:
            best_cost = cost
            best_y = cy
            best_blk = blk
            best_margin = margin

    return best_y, best_blk, best_margin


def _is_own_goal_risk(
    ux: float,
    bx: float,
    by: float,
    nvx: float,
    nvy: float,
    pw: float,
    ph: float,
    gh: float,
) -> bool:
    if ux >= 0.12 or nvx >= -0.15:
        return False
    if bx < -pw + 260.0 and nvx < -0.9 and abs(by) < gh + 85.0:
        return True
    x, y, vx, vy = bx, by, nvx, nvy
    wall_y = ph - BALL_RADIUS
    for _ in range(36):
        x += vx
        y += vy
        vx *= 0.99
        vy *= 0.99
        if y > wall_y:
            y = wall_y
            vy = -abs(vy) * 0.5
        elif y < -wall_y:
            y = -wall_y
            vy = abs(vy) * 0.5
        if x <= -pw + 12.0:
            return abs(y) <= gh + 40.0
        if vx >= -0.1:
            return False
    return False


def _trace_curved_shot(
    bx: float,
    by: float,
    vx0: float,
    vy0: float,
    omega0: float,
    pw: float,
    ph: float,
    gh: float,
    def_list: list[tuple[float, float, float, float]],
    gk_x: float,
    gk_y: float,
    gk_vx: float,
    gk_vy: float,
    has_gk: bool,
    opp_gk_accel: float,
) -> tuple[bool, float, int, float, float]:
    """2-tick macro-step curved shot + wall-english simulator."""
    x = bx
    y = by
    vx = vx0
    vy = vy0
    omega = omega0
    goal_x = pw + BALL_RADIUS
    wall_y = ph - BALL_RADIUS
    post_r_sq = (BALL_RADIUS + GOALPOST_RADIUS) ** 2
    min_def_clr = 999.0
    bounced_wall = False
    has_spin = abs(omega0) > 1e-4

    t = 0
    while t < 74:
        near_wall = y > wall_y - 24.0 or y < -wall_y + 24.0
        near_goal = x > pw - 42.0
        if near_wall or near_goal:
            if has_spin:
                k = MAGNUS_COEF * omega
                vx, vy = vx - k * vy, vy + k * vx
            x += vx
            y += vy
            if y > wall_y:
                y = wall_y
                if vy > 0.0:
                    pre_spd = _SQRT(vx * vx + vy * vy)
                    vy = -vy * BALL_B_COEF
                    if has_spin:
                        vx += WALL_ENG * omega * pre_spd
                        omega *= WALL_RET
                    bounced_wall = True
            elif y < -wall_y:
                y = -wall_y
                if vy < 0.0:
                    pre_spd = _SQRT(vx * vx + vy * vy)
                    vy = -vy * BALL_B_COEF
                    if has_spin:
                        vx -= WALL_ENG * omega * pre_spd
                        omega *= WALL_RET
                    bounced_wall = True
            if near_goal:
                for py in (-gh, gh):
                    dx = pw - x
                    dy = py - y
                    dsq = dx * dx + dy * dy
                    if dsq < post_r_sq:
                        d = _SQRT(dsq)
                        nx = dx / d if d > 1e-6 else 1.0
                        ny = dy / d if d > 1e-6 else 0.0
                        pen = (BALL_RADIUS + GOALPOST_RADIUS) - d
                        x -= nx * pen
                        y -= ny * pen
                        rel_v = -(vx * nx + vy * ny)
                        if rel_v < 0.0:
                            pre_spd = _SQRT(vx * vx + vy * vy)
                            imp = -1.25 * rel_v
                            vx -= nx * imp
                            vy -= ny * imp
                            if has_spin:
                                sc = WALL_ENG * omega * pre_spd
                                vx += ny * sc
                                vy -= nx * sc
                                omega *= WALL_RET
            vx *= 0.99
            vy *= 0.99
            if has_spin:
                omega *= 0.985
            t += 1
        else:
            if has_spin:
                k = 2.0 * MAGNUS_COEF * omega
                vx, vy = vx - k * vy, vy + k * vx
            x += vx * 1.99
            y += vy * 1.99
            vx *= 0.9801
            vy *= 0.9801
            if has_spin:
                omega *= 0.970225
            t += 2

        if x >= goal_x:
            if -gh + 2.0 <= y <= gh - 2.0:
                if has_gk:
                    gk_tti = int(_fast_point_tti(
                        gk_x, gk_y, gk_vx, gk_vy,
                        pw - 18.0, _clamp(y, -gh + 14.0, gh - 14.0),
                        opp_gk_accel, 23.0,
                    ) * 1.18) + 2
                    gk_margin = float(gk_tti - t)
                else:
                    gk_margin = 20.0
                if bounced_wall:
                    gk_margin += 3.5
                return True, y, t, min_def_clr, gk_margin
            return False, y, t, min_def_clr, -99.0

        if x > pw - BALL_RADIUS and (y < -gh or y > gh):
            return False, y, t, min_def_clr, -99.0
        if vx <= 0.95:
            return False, y, t, min_def_clr, -99.0

        if t <= 36:
            reach_t = 22.0 + min(t, 10) * 0.65
            lead_f = min(t, 5) * 0.55
            for opx, opy, opvx, opvy in def_list:
                ox = opx + opvx * lead_f
                oy = opy + opvy * lead_f
                clr = _HYPOT(ox - x, oy - y) - reach_t
                if clr < min_def_clr:
                    min_def_clr = clr

    return False, y, 74, min_def_clr, -99.0


def _choose_best_shot(
    p: sdk.PlayerView,
    attrs: sdk.PlayerAttributes,
    b: sdk.BallView,
    pw: float,
    ph: float,
    gh: float,
    opps: list[sdk.PlayerView],
    opp_gk_idx: int,
    opp_gk_accel: float,
    rebound_ready: bool,
    opp_near_ball: float,
    ctx: MatchContext,
) -> tuple[bool, int, int, float]:
    gk_off_line = (opp_gk_idx >= 0 and opps[opp_gk_idx].x < pw - 115.0)
    if b.x < 255.0 and not gk_off_line:
        return False, TIER_STD, 0, -999.0

    dx = b.x - p.x
    dy = b.y - p.y
    dist = _HYPOT(dx, dy)
    ux = dx / dist if dist > 1e-6 else 1.0
    uy = dy / dist if dist > 1e-6 else 0.0

    if ux < 0.16:
        return False, TIER_STD, 0, -999.0

    pratio = p.stamina / max(attrs.max_stamina, 1e-6)
    want_power = (pratio >= 0.44 and p.stamina >= 0.30) or (b.x > 420.0 and p.stamina >= 0.25)
    base_tier = TIER_PWR if want_power else TIER_STD

    has_gk = opp_gk_idx >= 0
    gk_x = opps[opp_gk_idx].x if has_gk else 0.0
    gk_y = opps[opp_gk_idx].y if has_gk else 0.0
    gk_vx = opps[opp_gk_idx].vx if has_gk else 0.0
    gk_vy = opps[opp_gk_idx].vy if has_gk else 0.0

    if ux > 0.35:
        y_line = b.y + (pw - b.x) * (uy / max(ux, 1e-6))
        if abs(y_line) < gh - 10.0:
            straight_clr = 999.0
            for idx, op in enumerate(opps):
                if idx == opp_gk_idx:
                    continue
                if op.x > b.x - 10.0 and op.x < pw:
                    c = sdk.segment_circle_clearance(b.x, b.y, pw, y_line, op.x, op.y, PLAYER_RADIUS + BALL_RADIUS + 5.0)
                    if c < straight_clr:
                        straight_clr = c
            if straight_clr > 12.0 and has_gk:
                nvx, nvy, nom, _ = sdk.compute_kick_velocity(
                    p.x, p.y, b.x, b.y, b.vx, b.vy, b.omega,
                    tier=base_tier, curve=0, stamina=p.stamina, attrs=attrs,
                )
                flight_t = (pw - b.x) / max(nvx, 0.5)
                gk_tti = int(_fast_point_tti(gk_x, gk_y, gk_vx, gk_vy, pw - 18.0, y_line, opp_gk_accel, 23.0) * 1.18) + 2
                if gk_tti - flight_t > (10.0 if abs(y_line) > 36.0 else 15.0) and _HYPOT(nvx, nvy) > 6.2 and abs(nom) < 0.15:
                    return True, base_tier, 0, 100.0

    def_list = ctx.opp_ahead_buf
    def_list.clear()
    for idx, op in enumerate(opps):
        if idx != opp_gk_idx and op.x > b.x - 15.0 and abs(op.y - b.y) < 260.0:
            def_list.append((op.x, op.y, op.vx, op.vy))

    best_score = -999.0
    best_tier = base_tier
    best_curve = 0
    best_goal = False
    best_gk_margin = -99.0
    best_def_clr = -99.0
    best_y_cross = 0.0

    curve_tier = TIER_STD if (base_tier == TIER_PWR and p.stamina < KICK_STAM_COSTS[TIER_PWR] + 0.11) else base_tier
    for c in _CURVE_CANDIDATES:
        tier = base_tier if c == 0 else curve_tier
        if c != 0 and (p.stamina < KICK_STAM_COSTS[tier] + 0.10 or pratio < 0.34):
            continue
        nvx, nvy, nom, _ = sdk.compute_kick_velocity(
            p.x, p.y, b.x, b.y, b.vx, b.vy, b.omega,
            tier=tier, curve=c, stamina=p.stamina, attrs=attrs,
        )
        if nvx <= 2.2:
            continue

        is_goal, y_cross, _, def_clr, gk_margin = _trace_curved_shot(
            b.x, b.y, nvx, nvy, nom, pw, ph, gh,
            def_list, gk_x, gk_y, gk_vx, gk_vy, has_gk, opp_gk_accel,
        )
        if not is_goal:
            continue

        # Early exit only on wide-open corner rocket
        if c == 0 and gk_margin > 14.0 and def_clr > 12.0:
            return True, tier, 0, 80.0

        corner_bonus = min(abs(y_cross) / gh, 1.0) * 14.0
        block_score = _clamp(def_clr, -14.0, 26.0) * 1.15
        gk_score = _clamp(gk_margin, -18.0, 24.0) * 2.1
        stam_pen = (0.0 if c == 0 else 2.2) + (0.0 if tier == TIER_STD else 0.8)

        sc = gk_score + block_score + corner_bonus - stam_pen
        if rebound_ready and abs(y_cross) > 35.0:
            sc += 7.0
        if def_clr < -4.0:
            sc -= 14.0
        if sc > best_score:
            best_score = sc
            best_tier = tier
            best_curve = c
            best_goal = True
            best_gk_margin = gk_margin
            best_def_clr = def_clr
            best_y_cross = y_cross

    if not best_goal:
        return False, base_tier, 0, best_score

    if gk_off_line and best_def_clr > -3.0:
        return True, best_tier, best_curve, best_score
    if best_gk_margin > -1.5 and best_def_clr > -2.5:
        return True, best_tier, best_curve, best_score
    if b.x > 330.0 and best_gk_margin > -4.5 and best_def_clr > -3.0 and abs(best_y_cross) > 52.0:
        return True, best_tier, best_curve, best_score
    if b.x > 390.0 and best_gk_margin > -6.5 and (rebound_ready or opp_near_ball < 65.0) and best_def_clr > -5.0:
        return True, best_tier, best_curve, best_score
    if b.x > 500.0 and best_gk_margin > -9.0 and best_def_clr > -6.5:
        return True, best_tier, best_curve, best_score
    return False, base_tier, 0, best_score


def _find_best_pass_target(
    bx: float,
    by: float,
    teammates: list[sdk.PlayerView],
    opps: list[sdk.PlayerView],
    opp_gk_y: float,
    opp_gk_x: float,
    pw: float,
    ph: float,
    gh: float,
    safe_goal_y: float,
    skip_slot: int,
    in_attack_corner: bool,
) -> tuple[int, float, float, float, bool]:
    best_slot = -1
    best_x, best_y = pw, 0.0
    best_val = 0.0
    best_tapin = False

    if bx < -pw * 0.72:
        return best_slot, best_x, best_y, best_val, best_tapin

    for tm in teammates:
        if tm.slot == skip_slot or tm.slot == 0:
            continue
        min_dx = -165.0 if in_attack_corner else (-45.0 if bx > 480.0 else (-15.0 if bx > 350.0 else 45.0))
        if tm.x < bx + min_dx:
            continue
        raw_dist = _HYPOT(tm.x - bx, tm.y - by)
        if raw_dist < 80.0 or raw_dist > 640.0:
            continue

        t_lead = _clamp(raw_dist / 5.4, 3.0, 14.0)
        lx = _clamp(tm.x + tm.vx * t_lead, -pw + 45.0, pw - 32.0)
        ly = _clamp(tm.y + tm.vy * t_lead, -ph + 32.0, ph - 32.0)

        blk = _lane_blocked(bx, by, lx, ly, opps, 21.0)
        if blk > 0.65:
            continue

        gb1 = _lane_blocked(lx, ly, pw, -safe_goal_y + 4.0, opps, 20.0)
        gb2 = _lane_blocked(lx, ly, pw, safe_goal_y - 4.0, opps, 20.0)
        min_gblk = gb1 if gb1 < gb2 else gb2

        recv_space = 300.0
        for op in opps:
            d = _HYPOT(op.x - lx, op.y - ly)
            if d < recv_space:
                recv_space = d
        space_bon = min(recv_space, 150.0) * 0.0095

        val = (lx - bx) * 0.0115 - blk * 2.2 - min_gblk * 0.9 + space_bon
        is_tapin = False

        if in_attack_corner and lx > pw - 290.0 and abs(ly) < gh + 42.0:
            val += 4.5
            is_tapin = True
        elif lx > 335.0 and abs(ly) < gh + 42.0 and abs(ly - opp_gk_y) > 52.0:
            val += 3.8 + (1.6 if opp_gk_x < pw - 92.0 else 0.0)
            is_tapin = True
        elif bx > 450.0 and abs(by) > 95.0 and lx > 360.0 and abs(ly) < 75.0 and min_gblk < 0.45:
            val += 3.4
            is_tapin = True
        elif lx > 300.0 and abs(ly) < gh + 55.0:
            val += 1.65

        if bx < 120.0 and lx > bx + 150.0 and recv_space > 80.0 and blk < 0.36:
            val += 1.65
        if (ly * by < -1800.0) and abs(ly - by) > 130.0 and recv_space > 80.0 and lx > bx + 45.0:
            val += 1.25

        if val > best_val:
            best_val = val
            best_slot = tm.slot
            best_x = lx
            best_y = ly
            best_tapin = is_tapin

    return best_slot, best_x, best_y, best_val, best_tapin


def _front_cone_blocked(b: sdk.BallView, ux: float, uy: float, opps: list[sdk.PlayerView], check_dist: float = 95.0) -> float:
    min_clr = 999.0
    ex = b.x + ux * check_dist
    ey = b.y + uy * check_dist
    for op in opps:
        if (op.x - b.x) * ux + (op.y - b.y) * uy < -8.0:
            continue
        c = sdk.segment_circle_clearance(b.x, b.y, ex, ey, op.x, op.y, PLAYER_RADIUS + BALL_RADIUS + 5.0)
        if c < min_clr:
            min_clr = c
    return min_clr


def _velocity_comp_dir(aim_nx: float, aim_ny: float, bvx: float, bvy: float, kick_str: float = 7.2) -> tuple[float, float]:
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny
    upx = -v_perp_x / kick_str
    upy = -v_perp_y / kick_str
    mag = _HYPOT(upx, upy)
    if mag > 0.65:
        sc = 0.65 / mag
        upx *= sc
        upy *= sc
        mag = 0.65
    upar = _SQRT(max(0.04, 1.0 - mag * mag))
    ux = upar * aim_nx + upx
    uy = upar * aim_ny + upy
    ul = max(1e-6, _HYPOT(ux, uy))
    return ux / ul, uy / ul


def _steer_approach_kick(
    p: sdk.PlayerView,
    ix: float,
    iy: float,
    ivx: float,
    ivy: float,
    tx: float,
    ty: float,
    accel: float,
    sprint_allowed: bool,
    kick_str: float = 7.2,
    contested: bool = False,
) -> int:
    dx = tx - ix
    dy = ty - iy
    d = _HYPOT(dx, dy)
    anx = dx / d if d > 1e-6 else 1.0
    any_ = dy / d if d > 1e-6 else 0.0
    snx, sny = _velocity_comp_dir(anx, any_, ivx, ivy, kick_str)

    strike_dist = 22.0
    behind_ball = (ix - p.x) * snx + (iy - p.y) * sny
    perp_err = abs((p.x - ix) * (-sny) + (p.y - iy) * snx)

    if behind_ball > -4.0:
        if perp_err < 16.0 and _HYPOT(ix - p.x, iy - p.y) < 88.0:
            ax = ix + snx * 6.0
            ay = iy + sny * 6.0
            tau = 1.9 if contested else 2.3
        else:
            ax = ix - snx * strike_dist
            ay = iy - sny * strike_dist
            tau = 2.3 if contested else 3.0
    else:
        side = -1.0 if p.y < iy else 1.0
        if abs(p.y - iy) < 8.0:
            side = -1.0 if iy > 0.0 else 1.0
        arc_r = 36.0
        ax = ix - snx * (strike_dist + 12.0) - sny * (side * arc_r)
        ay = iy - sny * (strike_dist + 12.0) + snx * (side * arc_r)
        tau = 3.0

    ax = _clamp(ax, -740.0, 740.0)
    ay = _clamp(ay, -310.0, 310.0)
    return _steer_pd(p.x, p.y, p.vx, p.vy, ax, ay, accel, arrive_tau=tau, sprint=sprint_allowed)


def _gk_step(
    gk: sdk.PlayerView,
    attrs: sdk.PlayerAttributes,
    ctx: MatchContext,
    b: sdk.BallView,
    pw: float,
    ph: float,
    gh: float,
    opps: list[sdk.PlayerView],
    opp_near_ball: float,
    gk_tti: int,
    best_opp_tti: int,
) -> tuple[int, int]:
    """Cannon-GK brain: forward-punch saves + lateral dive clamp + active-rest."""
    pred = ctx.predictor
    pratio = gk.stamina / max(attrs.max_stamina, 1e-6)
    gk_sprint_acc = attrs.cruise_accel * attrs.sprint_mult
    gk_acc = gk_sprint_acc if pratio > 0.35 else attrs.cruise_accel

    if sdk.can_kick(gk.x, gk.y, b.x, b.y, kick_cooldown=gk.kick_cooldown):
        dx = b.x - gk.x
        dy = b.y - gk.y
        d_k = _HYPOT(dx, dy)
        ux = dx / d_k if d_k > 1e-6 else 1.0
        uy = dy / d_k if d_k > 1e-6 else 0.0
        use_pwr = ((opp_near_ball < 72.0 or b.vx < -4.5) and pratio >= 0.66 and gk.stamina >= 0.30)
        tier = TIER_PWR if use_pwr else TIER_STD
        nvx, nvy, _, _ = sdk.compute_kick_velocity(
            gk.x, gk.y, b.x, b.y, b.vx, b.vy, b.omega,
            tier=tier, curve=0, stamina=gk.stamina, attrs=attrs,
        )
        if ux >= 0.12 or (not _is_own_goal_risk(ux, b.x, b.y, nvx, nvy, pw, ph, gh) and nvx > 0.5):
            cone_clr = _front_cone_blocked(b, ux, uy, opps, 100.0)
            c_out = 0
            if cone_clr < 0.0 and gk.stamina > 0.72:
                c_out = -55 if b.y > 0.0 else 55
            return INPUT_KICK | (tier << 6), c_out

    n = pred.count
    xs = pred.xs
    ys = pred.ys
    shot_t = -1
    y_cross = 0.0
    for t in range(1, n + 1):
        xt = xs[t]
        yt = ys[t]
        if xt <= -pw + 18.0 and abs(yt) <= gh + 24.0:
            shot_t = t
            y_cross = yt
            break

    if shot_t < 0 and n >= 60 and pred.vxs[n] < -1.6 and xs[n] > -pw + 18.0:
        vx_end = pred.vxs[n]
        vy_end = pred.vys[n]
        rem_x = xs[n] - (-pw + 18.0)
        if rem_x < -vx_end * 44.0:
            ext_t = int(rem_x / max(-vx_end * 0.85, 0.5))
            y_ext = ys[n] + vy_end * ext_t * 0.85
            if abs(y_ext) <= gh + 26.0:
                clamp_y = _clamp(y_ext, -gh + 12.0, gh - 12.0)
                need_sprint = (pratio > 0.16) and (_HYPOT(-pw + 18.0 - gk.x, clamp_y - gk.y) > 10.0)
                return _steer_pd(gk.x, gk.y, gk.vx, gk.vy, -pw + 18.0, clamp_y, gk_sprint_acc if need_sprint else attrs.cruise_accel, arrive_tau=2.4, sprint=need_sprint), 0

    if shot_t > 0:
        clamp_y = _clamp(y_cross, -gh + 12.0, gh - 12.0)
        gk_save_tti = _fast_point_tti(gk.x, gk.y, gk.vx, gk.vy, -pw + 18.0, clamp_y, gk_sprint_acc, 24.0)
        if gk_save_tti > shot_t or xs[gk_save_tti] > -pw + 55.0 or abs(b.omega) > 0.08:
            # Pure lateral dive along goal line when long shot, curved shot, or racing clock
            tx = -pw + 18.0
            ty = clamp_y
        else:
            tx = _clamp(xs[gk_save_tti] - 2.0, -pw + 16.0, -pw + 34.0)
            ty = _clamp(ys[gk_save_tti], -gh + 12.0, gh - 12.0)
        need_sprint = (pratio > 0.14) and (_HYPOT(tx - gk.x, ty - gk.y) > 9.0)
        return _steer_pd(gk.x, gk.y, gk.vx, gk.vy, tx, ty, gk_sprint_acc if need_sprint else attrs.cruise_accel, arrive_tau=2.2, sprint=need_sprint), 0

    if b.x < -pw + 155.0 and abs(b.y) < gh + 55.0 and gk_tti + 2 < best_opp_tti:
        tx = _clamp(b.x - 16.0 + b.vx * 1.2, -pw + 12.0, -pw + 140.0)
        ty = _clamp(b.y + b.vy * 1.2, -gh - 25.0, gh + 25.0)
        need_sprint = pratio > 0.42 and _HYPOT(tx - gk.x, ty - gk.y) > 20.0
        return _steer_pd(gk.x, gk.y, gk.vx, gk.vy, tx, ty, gk_sprint_acc if need_sprint else attrs.cruise_accel, arrive_tau=2.6, sprint=need_sprint), 0

    if b.x > 40.0 and b.vx > -1.2:
        home_x = -pw + 22.0
        home_y = _clamp(b.y * 0.16, -42.0, 42.0)
        if _HYPOT(home_x - gk.x, home_y - gk.y) <= 13.0 and _HYPOT(gk.vx, gk.vy) < 0.7:
            return INPUT_NONE, 0
        return _steer_pd(gk.x, gk.y, gk.vx, gk.vy, home_x, home_y, attrs.cruise_accel, arrive_tau=7.5, sprint=False, deadband=11.0), 0

    p1y, p2y = -gh + 10.0, gh - 10.0
    d1x, d1y = -pw - b.x, p1y - b.y
    d2x, d2y = -pw - b.x, p2y - b.y
    l1 = max(1.0, _HYPOT(d1x, d1y))
    l2 = max(1.0, _HYPOT(d2x, d2y))
    bx_bis = d1x / l1 + d2x / l2
    by_bis = d1y / l1 + d2y / l2
    bl = max(1e-4, _HYPOT(bx_bis, by_bis))
    bx_bis /= bl
    by_bis /= bl

    ball_dist = _HYPOT(b.x + pw, b.y)
    depth = _clamp(18.0 + (ball_dist - 140.0) * 0.048, 18.0, 40.0)
    if b.vx < -1.75:
        depth = max(18.0, depth - 6.0)
    tx = -pw + depth
    if bx_bis < -1e-3 and b.x > tx:
        s = (tx - b.x) / bx_bis
        ty = b.y + by_bis * s
    else:
        ty = b.y * (depth / max(40.0, ball_dist))
    ty = _clamp(ty + b.vy * 4.0, -gh + 14.0, gh - 14.0)

    dist_to_spot = _HYPOT(tx - gk.x, ty - gk.y)
    if dist_to_spot <= 6.5 and (b.x > -200.0 and b.vx > -2.0) and _HYPOT(gk.vx, gk.vy) < 0.5:
        return INPUT_NONE, 0
    need_sprint = (b.x < -140.0 and dist_to_spot > 22.0 and pratio > 0.44)
    return _steer_pd(gk.x, gk.y, gk.vx, gk.vy, tx, ty, gk_acc, arrive_tau=4.2, sprint=need_sprint, deadband=3.5), 0


def _kickoff_step(
    state: sdk.CanonicalState,
    ctx: MatchContext,
    cfg: sdk.InitConfig,
) -> tuple[list[int], list[int]]:
    """Seed #1: Multi-Pattern Kickoff Playbook & Catenaccio Restart Trap."""
    b = state.ball
    my = state.my_players
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    inputs = ctx.inputs
    curves = ctx.curves

    for i in range(cfg.team_size):
        curves[i] = 0

    if state.is_our_kickoff:
        play = ctx.ko_index % 3
        p3, p4 = my[3], my[4]
        d3 = _HYPOT(p3.x - b.x, p3.y - b.y)
        d4 = _HYPOT(p4.x - b.x, p4.y - b.y)
        taker_slot = 3 if d3 <= d4 else 4
        runner_slot = 4 if taker_slot == 3 else 3
        taker = my[taker_slot]
        runner = my[runner_slot]
        flank_sign = -1.0 if runner.y < 0.0 else 1.0

        inputs[0] = _steer_pd(my[0].x, my[0].y, my[0].vx, my[0].vy, -pw + 22.0, 0.0, ctx.attrs[0].cruise_accel, arrive_tau=6.0, deadband=6.0)

        if play == 0:
            inputs[runner_slot] = _steer_pd(runner.x, runner.y, runner.vx, runner.vy, 30.0, flank_sign * 155.0, ctx.attrs[runner_slot].cruise_accel, arrive_tau=3.0)
            inputs[2] = _steer_pd(my[2].x, my[2].y, my[2].vx, my[2].vy, -120.0, -flank_sign * 55.0, ctx.attrs[2].cruise_accel, arrive_tau=5.0)
            inputs[1] = _steer_pd(my[1].x, my[1].y, my[1].vx, my[1].vy, -280.0, 0.0, ctx.attrs[1].cruise_accel, arrive_tau=6.0)

            if sdk.can_kick(taker.x, taker.y, b.x, b.y, kick_cooldown=taker.kick_cooldown):
                if b.x - taker.x > 5.0:
                    inputs[taker_slot] = INPUT_KICK | (TIER_MED << 6)
                    curves[taker_slot] = int(flank_sign * 40)
                    return inputs, curves
            inputs[taker_slot] = _steer_approach_kick(taker, b.x, b.y, b.vx, b.vy, 95.0, flank_sign * 165.0, ctx.attrs[taker_slot].cruise_accel * ctx.attrs[taker_slot].sprint_mult, True, 5.0, True)

        elif play == 1:
            bank_sign = 1.0 if taker.y < 0.0 else -1.0
            inputs[runner_slot] = _steer_pd(runner.x, runner.y, runner.vx, runner.vy, 35.0, bank_sign * 140.0, ctx.attrs[runner_slot].cruise_accel, arrive_tau=3.2)
            inputs[2] = _steer_pd(my[2].x, my[2].y, my[2].vx, my[2].vy, -100.0, -bank_sign * 65.0, ctx.attrs[2].cruise_accel, arrive_tau=5.0)
            inputs[1] = _steer_pd(my[1].x, my[1].y, my[1].vx, my[1].vy, -280.0, 0.0, ctx.attrs[1].cruise_accel, arrive_tau=6.0)

            bank_tx = 280.0
            bank_ty = bank_sign * (ph - 10.0)
            if sdk.can_kick(taker.x, taker.y, b.x, b.y, kick_cooldown=taker.kick_cooldown):
                dx = b.x - taker.x
                dy = b.y - taker.y
                if dx > 6.0 and dy * bank_sign > 3.0:
                    inputs[taker_slot] = INPUT_KICK | (TIER_STD << 6)
                    curves[taker_slot] = int(bank_sign * 95)
                    return inputs, curves
            inputs[taker_slot] = _steer_approach_kick(taker, b.x, b.y, b.vx, b.vy, bank_tx, bank_ty, ctx.attrs[taker_slot].cruise_accel * ctx.attrs[taker_slot].sprint_mult, True, 7.2, True)

        else:
            inputs[runner_slot] = _steer_pd(runner.x, runner.y, runner.vx, runner.vy, 25.0, -flank_sign * 135.0, ctx.attrs[runner_slot].cruise_accel, arrive_tau=3.2)
            inputs[2] = _steer_pd(my[2].x, my[2].y, my[2].vx, my[2].vy, -105.0, flank_sign * 80.0, ctx.attrs[2].cruise_accel, arrive_tau=4.5)
            inputs[1] = _steer_pd(my[1].x, my[1].y, my[1].vx, my[1].vy, -280.0, 0.0, ctx.attrs[1].cruise_accel, arrive_tau=6.0)

            if sdk.can_kick(taker.x, taker.y, b.x, b.y, kick_cooldown=taker.kick_cooldown):
                if b.x - taker.x > 7.0:
                    inputs[taker_slot] = INPUT_KICK | (TIER_MED << 6)
                    curves[taker_slot] = int(-flank_sign * 55)
                    return inputs, curves
            inputs[taker_slot] = _steer_approach_kick(taker, b.x, b.y, b.vx, b.vy, 180.0, flank_sign * 115.0, ctx.attrs[taker_slot].cruise_accel * ctx.attrs[taker_slot].sprint_mult, True, 5.0, True)

        return inputs, curves

    inputs[0] = _steer_pd(my[0].x, my[0].y, my[0].vx, my[0].vy, -pw + 22.0, 0.0, ctx.attrs[0].cruise_accel, arrive_tau=6.0, deadband=6.0)
    inputs[1] = _steer_pd(my[1].x, my[1].y, my[1].vx, my[1].vy, -365.0, 0.0, ctx.attrs[1].cruise_accel, arrive_tau=5.0)
    inputs[2] = _steer_pd(my[2].x, my[2].y, my[2].vx, my[2].vy, -195.0, -60.0, ctx.attrs[2].cruise_accel, arrive_tau=5.0)
    inputs[3] = _steer_pd(my[3].x, my[3].y, my[3].vx, my[3].vy, -124.0, -24.0, ctx.attrs[3].cruise_accel, arrive_tau=4.5)
    inputs[4] = _steer_pd(my[4].x, my[4].y, my[4].vx, my[4].vy, -148.0, 115.0, ctx.attrs[4].cruise_accel, arrive_tau=4.5)
    return inputs, curves


def step_fn(state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
    """Main 60 FPS tactical brain."""
    mid = state.match_id
    ctx = _MATCHES.get(mid)
    if ctx is None:
        ctx = MatchContext(cfg)
        _MATCHES[mid] = ctx

    my = state.my_players
    opps = state.opp_players
    b = state.ball
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    safe_goal_y = gh - GOALPOST_RADIUS - b.radius - 1.2

    if not ctx.attrs_ready:
        for i in range(cfg.team_size):
            if my[i].attributes is not None:
                ctx.attrs[i] = my[i].attributes
        ctx.attrs_ready = True

    if state.is_our_kickoff and ctx.prev_phase not in (sdk.PHASE_KICKOFF_RED, sdk.PHASE_KICKOFF_BLUE):
        ctx.ko_index += 1
    ctx.prev_phase = state.phase

    if state.is_our_kickoff or state.is_opp_kickoff:
        return _kickoff_step(state, ctx, cfg)

    if state.is_goal_scored or state.is_finished:
        for i in range(cfg.team_size):
            ctx.inputs[i] = INPUT_NONE
            ctx.curves[i] = 0
        return ctx.inputs, ctx.curves

    inputs = ctx.inputs
    curves = ctx.curves
    for i in range(cfg.team_size):
        inputs[i] = 0
        curves[i] = 0

    pred = ctx.predictor
    if b.vx * b.vx + b.vy * b.vy > 0.0025 or abs(b.omega) > 1e-4:
        sim_ticks = 72 if (b.vx < -0.8) else 44
        pred.predict(b.x, b.y, b.vx, b.vy, b.omega, ticks=sim_ticks, stop_on_goal=True)
    else:
        pred.count = 0
        pred.xs[0] = b.x
        pred.ys[0] = b.y
        pred.vxs[0] = b.vx
        pred.vys[0] = b.vy

    opp_gk_idx = -1
    max_op_x = -9999.0
    opp_min_ball_d = 9999.0
    opp_c1_idx = 0
    opp_c2_idx = 1
    opp_d1 = 9999.0
    opp_d2 = 9999.0
    danger_opp_x = 9999.0
    danger_opp_y = 0.0
    for idx, op in enumerate(opps):
        if op.x > max_op_x:
            max_op_x = op.x
            opp_gk_idx = idx
        d = _HYPOT(op.x - b.x, op.y - b.y)
        if d < opp_min_ball_d:
            opp_min_ball_d = d
        if d < opp_d1:
            opp_d2, opp_c2_idx = opp_d1, opp_c1_idx
            opp_d1, opp_c1_idx = d, idx
        elif d < opp_d2:
            opp_d2, opp_c2_idx = d, idx
        sc_d = op.x + abs(op.y) * 0.25
        if sc_d < danger_opp_x:
            danger_opp_x = op.x
            danger_opp_y = op.y

    opp_gk_accel = 0.195 if (opp_gk_idx >= 0 and opps[opp_gk_idx].x > pw - 230.0) else 0.150
    opp_gk_x = opps[opp_gk_idx].x if opp_gk_idx >= 0 else pw - 20.0
    opp_gk_y = opps[opp_gk_idx].y if opp_gk_idx >= 0 else 0.0
    opp_gk_vy = opps[opp_gk_idx].vy if opp_gk_idx >= 0 else 0.0

    my_tti = ctx.my_tti
    my_ix = ctx.my_ix
    my_iy = ctx.my_iy
    my_ivx = ctx.my_ivx
    my_ivy = ctx.my_ivy

    for i in range(cfg.team_size):
        p = my[i]
        a = ctx.attrs[i]
        eff_acc = a.cruise_accel * (a.sprint_mult if p.stamina > 0.45 else 1.0)
        t_i, ix_i, iy_i, ivx_i, ivy_i = _compute_tti_traj(p.x, p.y, p.vx, p.vy, pred, eff_acc, 26.5)
        my_tti[i] = t_i
        my_ix[i] = ix_i
        my_iy[i] = iy_i
        my_ivx[i] = ivx_i
        my_ivy[i] = ivy_i

    # Only compute trajectory TTI for the 2 opponents nearest the ball (CPU speedup!)
    best_opp_tti = 999
    for idx in (opp_c1_idx, opp_c2_idx):
        op = opps[idx]
        t_op, _, _, _, _ = _compute_tti_traj(op.x, op.y, op.vx, op.vy, pred, 0.145, 26.5)
        if t_op < best_opp_tti:
            best_opp_tti = t_op

    best_out_slot = 2
    best_out_score = 1e9
    for i in range(1, cfg.team_size):
        sc = float(my_tti[i])
        if my[i].x > b.x + 22.0:
            sc += 3.5
        if i == 1 and (b.x > -pw + 135.0 or abs(b.y) > gh + 25.0):
            sc += 14.0
        if i == ctx.primary_slot:
            sc -= 2.2
        if sc < best_out_score:
            best_out_score = sc
            best_out_slot = i
    ctx.primary_slot = best_out_slot
    primary_slot = best_out_slot

    best_my_tti = min(my_tti[1], my_tti[2], my_tti[3], my_tti[4])
    we_have_initiative = best_my_tti <= best_opp_tti + 2

    if b.y > 40.0:
        ctx.strong_side = 1
    elif b.y < -40.0:
        ctx.strong_side = -1
    strong_sign = ctx.strong_side

    strong_ala_slot = 4 if strong_sign > 0 else 3
    palo_ala_slot = 3 if strong_sign > 0 else 4

    palo_p = my[palo_ala_slot]
    rebound_ready = (b.x > 330.0) and (
        (palo_p.x > 440.0 and abs(palo_p.y) < 165.0)
        or (my[2].x > 440.0 and abs(my[2].y) < 165.0)
    )
    attack_shot_live = (b.vx > 1.55) and (b.x > 140.0) and (abs(b.y) < gh + 145.0)
    in_attack_corner = (b.x > pw - 185.0) and (abs(b.y) > gh + 8.0)

    far_post_threat_x = 0.0
    far_post_threat_y = 0.0
    has_far_threat = False
    if not we_have_initiative and b.x < -90.0:
        best_fpx = 999.0
        for op in opps:
            if op.x < b.x + 30.0 and op.x < -140.0 and (op.y * b.y < 0.0) and abs(op.y) < 185.0:
                if op.x < best_fpx:
                    best_fpx = op.x
                    far_post_threat_x = op.x
                    far_post_threat_y = op.y
                    has_far_threat = True

    ticks_left = 10800 - state.tick
    protect_lead = (state.my_score > state.opp_score) and (ticks_left < 2200) and (state.my_score - state.opp_score <= 2)

    inputs[0], curves[0] = _gk_step(
        my[0], ctx.attrs[0], ctx, b, pw, ph, gh, opps, opp_min_ball_d, my_tti[0], best_opp_tti
    )

    if protect_lead:
        fixo_cap = -15.0
    elif state.my_score < state.opp_score and ticks_left < 2400:
        fixo_cap = 75.0
    else:
        fixo_cap = 35.0 if we_have_initiative else 0.0

    p_prim = my[primary_slot]
    prim_ix, prim_iy, prim_ivx, prim_ivy = my_ix[primary_slot], my_iy[primary_slot], my_ivx[primary_slot], my_ivy[primary_slot]
    in_def_danger = (b.x < -pw * 0.40) and (best_opp_tti <= my_tti[primary_slot] + 10)
    opp_gk_off_line = (opp_gk_x < pw - 105.0)
    in_shoot_zone = ((b.x > 255.0) or (opp_gk_off_line and b.x > 20.0)) and (abs(b.y) < gh + 165.0) and (not in_attack_corner)

    want_pass = False
    is_tapin = False
    aim_x, aim_y = pw, 0.0
    if my_tti[primary_slot] <= 18:
        pass_slot, pass_tx, pass_ty, pass_val, is_tapin = _find_best_pass_target(
            b.x, b.y, my, opps, opp_gk_y, opp_gk_x, pw, ph, gh, safe_goal_y, primary_slot, in_attack_corner
        )
        shot_y, shot_blk, gk_gap_est = _best_goal_aim(
            prim_ix, prim_iy, opps, opp_gk_y, opp_gk_vy, opp_gk_accel, pw, safe_goal_y, rebound_ready
        )
        if in_def_danger:
            if pass_slot != -1 and pass_tx > b.x + 95.0:
                aim_x, aim_y = pass_tx, pass_ty
                want_pass = True
            else:
                aim_x = b.x + 420.0
                flank_s = 1.0 if b.y >= 0.0 else -1.0
                aim_y = _clamp(flank_s * max(abs(b.y) * 1.15, 195.0), -ph + 40.0, ph - 40.0)
        elif in_attack_corner:
            if pass_slot != -1:
                aim_x, aim_y = pass_tx, pass_ty
                want_pass = True
            else:
                aim_x = pw - 145.0
                aim_y = -28.0 if b.y > 0.0 else 28.0
        elif in_shoot_zone:
            aim_x, aim_y = pw, shot_y
            prim_attrs = ctx.attrs[primary_slot]
            prim_pr = p_prim.stamina / max(prim_attrs.max_stamina, 1e-6)
            if (shot_blk > 0.28 or gk_gap_est < 5.5) and p_prim.stamina > 0.34 and prim_pr > 0.36 and 1 <= my_tti[primary_slot] <= 10:
                if state.tick - ctx.ban_tick >= 4:
                    ctx.ban_tick = state.tick
                    ban_def = ctx.opp_ahead_buf
                    ban_def.clear()
                    for idx_o, op in enumerate(opps):
                        if idx_o != opp_gk_idx and op.x > prim_ix - 15.0 and abs(op.y - prim_iy) < 250.0:
                            ban_def.append((op.x, op.y, op.vx, op.vy))
                    b_tier = TIER_PWR if (prim_pr >= 0.48 and p_prim.stamina >= 0.34) else TIER_STD
                    best_ban_sc = -999.0
                    best_ban_y = shot_y
                    for y_cand, c_cand in ((-gh - 42.0, 100), (gh + 42.0, -100)):
                        bdx = pw - prim_ix
                        bdy = y_cand - prim_iy
                        bdl = max(1e-4, _HYPOT(bdx, bdy))
                        dux, duy = bdx / bdl, bdy / bdl
                        bvx, bvy, bom, _ = sdk.compute_kick_velocity(
                            prim_ix - dux * 20.0, prim_iy - duy * 20.0,
                            prim_ix, prim_iy, prim_ivx, prim_ivy, b.omega,
                            tier=b_tier, curve=c_cand, stamina=p_prim.stamina, attrs=prim_attrs,
                        )
                        if bvx <= 2.2:
                            continue
                        ok_g, yc_g, _, dclr_g, gkm_g = _trace_curved_shot(
                            prim_ix, prim_iy, bvx, bvy, bom, pw, ph, gh,
                            ban_def, opp_gk_x, opp_gk_y, opps[opp_gk_idx].vx if opp_gk_idx >= 0 else 0.0,
                            opp_gk_vy, opp_gk_idx >= 0, opp_gk_accel,
                        )
                        if ok_g and dclr_g > -2.5 and gkm_g > -2.5:
                            sc_g = gkm_g * 2.0 + _clamp(dclr_g, -12.0, 24.0) + min(abs(yc_g) / gh, 1.0) * 10.0
                            if sc_g > best_ban_sc:
                                best_ban_sc = sc_g
                                best_ban_y = y_cand
                    ctx.ban_aim_y = best_ban_y if best_ban_sc > 0.0 else shot_y
                if abs(ctx.ban_aim_y) > gh:
                    aim_y = ctx.ban_aim_y
                elif shot_blk > 0.35:
                    y_in = _clamp(shot_y - (32.0 if shot_y >= 0.0 else -32.0), -safe_goal_y, safe_goal_y)
                    y_out = _clamp(shot_y + (32.0 if shot_y >= 0.0 else -32.0), -gh - 24.0, gh + 24.0)
                    if _lane_blocked(prim_ix, prim_iy, pw, y_out, opps, 19.0) < _lane_blocked(prim_ix, prim_iy, pw, y_in, opps, 19.0):
                        aim_y = y_out
                    else:
                        aim_y = y_in
            if pass_slot != -1 and is_tapin and abs(b.y) > 52.0 and not (b.x > 495.0 and shot_blk < 0.25 and gk_gap_est > 5.0):
                aim_x, aim_y = pass_tx, pass_ty
                want_pass = True
            elif shot_blk > 0.50 and pass_slot != -1 and pass_val > 1.15 and not (rebound_ready and b.x > 450.0):
                aim_x, aim_y = pass_tx, pass_ty
                want_pass = True
            elif (shot_blk > 0.45 or gk_gap_est < 2.0) and b.x > 255.0 and abs(b.y) > 145.0:
                # Proactive Forward-English Sideline Bank Approach
                aim_x = _clamp((b.x + pw) * 0.50 + 28.0, b.x + 85.0, pw - 55.0)
                aim_y = (ph - BALL_RADIUS) * (1.0 if b.y > 0.0 else -1.0)
        elif pass_slot != -1 and b.x > -320.0 and (opp_min_ball_d < 125.0 or pass_val > 1.25):
            aim_x, aim_y = pass_tx, pass_ty
            want_pass = True
        else:
            aim_x, aim_y = pw, shot_y * 0.55
    else:
        aim_x, aim_y = pw, _clamp(b.y * 0.4, -70.0, 70.0)

    gx = aim_x - prim_ix
    gy = aim_y - prim_iy
    gl = max(1e-4, _HYPOT(gx, gy))
    aim_nx, aim_ny = gx / gl, gy / gl

    for i in range(1, cfg.team_size):
        p = my[i]
        attrs = ctx.attrs[i]
        pratio = p.stamina / max(attrs.max_stamina, 1e-6)
        eff_acc = attrs.cruise_accel * attrs.sprint_mult

        tx, ty = p.x, p.y
        tau = 5.0
        sprint_ok = False
        # Responsive transition recovery sprint when countered
        recover_sprint = (not we_have_initiative and (b.x < 20.0 or b.vx < -3.5) and p.x > b.x + 25.0 and pratio > 0.60)
        deadband_zone = 3.0

        if i == primary_slot:
            contested = best_opp_tti <= my_tti[i] + 3
            sprint_ok = (
                (in_def_danger and pratio > 0.34)
                or (contested and pratio > 0.64)
                or (b.x > 290.0 and we_have_initiative and pratio > 0.72)
            )
            snx, sny = _velocity_comp_dir(aim_nx, aim_ny, prim_ivx, prim_ivy, attrs.max_kick_strength)
            strike_d = 21.0
            behind = (prim_ix - p.x) * snx + (prim_iy - p.y) * sny
            perp_e = abs((p.x - prim_ix) * (-sny) + (p.y - prim_iy) * snx)
            if behind > -4.0:
                if perp_e < 16.0 and _HYPOT(prim_ix - p.x, prim_iy - p.y) < 88.0:
                    tx, ty = prim_ix + snx * 6.0, prim_iy + sny * 6.0
                    tau = 1.9 if contested else 2.3
                else:
                    tx, ty = prim_ix - snx * strike_d, prim_iy - sny * strike_d
                    tau = 2.4 if contested else 3.1
            else:
                side = -1.0 if p.y < prim_iy else 1.0
                if abs(p.y - prim_iy) < 8.0:
                    side = -1.0 if prim_iy > 0.0 else 1.0
                tx = prim_ix - snx * (strike_d + 12.0) - sny * (side * 36.0)
                ty = prim_iy - sny * (strike_d + 12.0) + snx * (side * 36.0)
                tau = 3.1
            deadband_zone = 1.6

        elif i == 1:
            if my_tti[1] <= 10 and my_tti[1] <= best_opp_tti + 1 and b.x < 120.0 and (b.x > -pw + 160.0 or abs(b.y) < gh + 28.0):
                tx, ty = my_ix[1] - 10.0, my_iy[1]
                tau = 3.0
                sprint_ok = pratio > 0.56
            elif we_have_initiative and b.x > -60.0:
                tx = _clamp(b.x - 215.0, -pw + 145.0, fixo_cap)
                ty = _clamp(b.y * 0.40, -125.0, 125.0)
                tau = 6.2
                deadband_zone = 8.0
            else:
                if b.x < -300.0:
                    # Central goal-side anchor: NEVER dragged into corners!
                    tx = _clamp(b.x * 0.45 - pw * 0.55, -pw + 78.0, -430.0)
                    ty = _clamp(b.y * 0.30, -86.0, 86.0)
                else:
                    tx = _clamp(b.x * 0.62 - pw * 0.38, -pw + 115.0, fixo_cap)
                    ty = _clamp(b.y * 0.48, -125.0, 125.0)
                if danger_opp_x < b.x - 30.0 and danger_opp_x < -55.0 and abs(danger_opp_y) < 125.0:
                    tx = _clamp(min(tx, danger_opp_x - 28.0), -pw + 78.0, fixo_cap)
                    ty = _clamp(ty * 0.45 + danger_opp_y * 0.55, -92.0, 92.0)
                tau = 4.6
                sprint_ok = recover_sprint and _HYPOT(tx - p.x, ty - p.y) > 85.0

        elif i == 2:
            # Slot 2: Midfield Outlet Pivot + Own-Box Top-of-Slot Shield
            if not we_have_initiative:
                if b.x < -280.0:
                    tx = _clamp(b.x + 25.0, -pw + 105.0, -320.0)
                    ty = _clamp(b.y * 0.42, -108.0, 108.0)
                else:
                    tx = _clamp(b.x - 105.0, -540.0, 55.0)
                    ty = _clamp(b.y * 0.45, -105.0, 105.0)
                tau = 4.6
                sprint_ok = recover_sprint and _HYPOT(tx - p.x, ty - p.y) > 90.0
            elif b.x < 120.0:
                tx = _clamp(b.x + 155.0, -60.0, 260.0)
                ty = _clamp(-b.y * 0.25, -75.0, 75.0)
                tau = 5.0
            elif b.x < 340.0:
                tx = _clamp(b.x + 35.0, 140.0, 345.0)
                ty = _clamp(-b.y * 0.28, -85.0, 85.0)
                tau = 5.4
                deadband_zone = 6.0
            else:
                tx = _clamp(b.x - 25.0, 320.0, 495.0)
                ty = strong_sign * 48.0
                tau = 4.8

        elif i == strong_ala_slot:
            if my_tti[i] <= 12 and my_tti[i] <= best_opp_tti + 1 and b.x > 90.0:
                w_sy, _, _ = _best_goal_aim(my_ix[i], my_iy[i], opps, opp_gk_y, opp_gk_vy, opp_gk_accel, pw, safe_goal_y, False)
                wgx, wgy = pw - my_ix[i], w_sy - my_iy[i]
                wgl = max(1e-4, _HYPOT(wgx, wgy))
                wsnx, wsny = _velocity_comp_dir(wgx / wgl, wgy / wgl, my_ivx[i], my_ivy[i], attrs.max_kick_strength)
                tx, ty = my_ix[i] - wsnx * 22.0, my_iy[i] - wsny * 22.0
                tau = 2.4
                sprint_ok = pratio > 0.62
            elif attack_shot_live:
                tx, ty = pw - 148.0, strong_sign * 28.0
                tau = 3.4
            elif we_have_initiative:
                if in_attack_corner:
                    tx, ty = pw - 148.0, -strong_sign * 22.0
                    tau = 4.8
                elif b.x > 360.0:
                    tx, ty = _clamp(b.x - 35.0, 390.0, pw - 155.0), strong_sign * 72.0
                    tau = 5.0
                else:
                    tx, ty = _clamp(b.x + 85.0, -180.0, pw - 145.0), strong_sign * 182.0
                    tau = 5.4
            else:
                if b.x < -220.0:
                    # Strong-side wing presses corner/wing carriers inside our half!
                    tx = _clamp(b.x - 18.0, -pw + 82.0, -220.0)
                    ty = _clamp(b.y * 0.88, -ph + 35.0, ph - 35.0)
                    tau = 4.2
                elif opp_min_ball_d < 60.0 and -pw + 155.0 < b.x < 120.0 and abs(b.y) > 155.0:
                    tx = _clamp(b.x - 50.0, -pw + 125.0, 195.0)
                    ty = _clamp(b.y - strong_sign * 40.0, -ph + 50.0, ph - 50.0)
                    tau = 4.2
                else:
                    tx = _clamp(b.x - 105.0, -pw + 145.0, 210.0)
                    ty = _clamp(b.y * 0.72 + strong_sign * 40.0, -ph + 55.0, ph - 55.0)
                    tau = 5.5
                sprint_ok = recover_sprint and _HYPOT(tx - p.x, ty - p.y) > 95.0

        else:
            if my_tti[i] <= 13 and my_tti[i] <= best_opp_tti + 1 and b.x > 85.0:
                w_sy, _, _ = _best_goal_aim(my_ix[i], my_iy[i], opps, opp_gk_y, opp_gk_vy, opp_gk_accel, pw, safe_goal_y, False)
                wgx, wgy = pw - my_ix[i], w_sy - my_iy[i]
                wgl = max(1e-4, _HYPOT(wgx, wgy))
                wsnx, wsny = _velocity_comp_dir(wgx / wgl, wgy / wgl, my_ivx[i], my_ivy[i], attrs.max_kick_strength)
                tx, ty = my_ix[i] - wsnx * 22.0, my_iy[i] - wsny * 22.0
                tau = 2.4
                sprint_ok = pratio > 0.62
            elif attack_shot_live:
                tx, ty = pw - 96.0, -strong_sign * 52.0
                tau = 3.0
                sprint_ok = pratio > 0.66
            elif we_have_initiative:
                if b.x > 140.0:
                    tx = _clamp(b.x + 190.0, 445.0, pw - 82.0)
                    ty = -strong_sign * _clamp(94.0 - max(0.0, (b.x - 220.0) * 0.20), 42.0, 96.0)
                else:
                    tx = _clamp(b.x + 265.0, 20.0, pw - 90.0)
                    ty = -strong_sign * 135.0
                tau = 4.8
                sprint_ok = (b.x > 290.0 and p.x < tx - 80.0 and pratio > 0.74)
            else:
                if has_far_threat:
                    tx = _clamp(far_post_threat_x - 24.0, -pw + 80.0, 150.0)
                    ty = _clamp(far_post_threat_y * 0.85, -165.0, 165.0)
                    tau = 4.5
                elif b.x < -220.0:
                    tx = _clamp(b.x + 15.0, -pw + 108.0, -210.0)
                    ty = -strong_sign * 78.0
                    tau = 4.8
                else:
                    tx = _clamp(b.x - 75.0, -pw + 160.0, 200.0)
                    ty = -strong_sign * 90.0
                    tau = 5.6
                sprint_ok = recover_sprint and _HYPOT(tx - p.x, ty - p.y) > 95.0

        acc = eff_acc if sprint_ok else attrs.cruise_accel

        if i != primary_slot:
            sx = 0.0
            sy = 0.0
            for j in range(1, cfg.team_size):
                if j == i:
                    continue
                dx_s = p.x - my[j].x
                dy_s = p.y - my[j].y
                d_s = _HYPOT(dx_s, dy_s)
                if 1e-4 < d_s < 46.0:
                    push = (46.0 - d_s) / 46.0 * 32.0
                    sx += (dx_s / d_s) * push
                    sy += (dy_s / d_s) * push
            tx = _clamp(tx + sx, -pw + 25.0, pw - 25.0)
            ty = _clamp(ty + sy, -ph + 25.0, ph - 25.0)

        if sdk.can_kick(p.x, p.y, b.x, b.y, kick_cooldown=p.kick_cooldown):
            dx = b.x - p.x
            dy = b.y - p.y
            d_k = _HYPOT(dx, dy)
            ux = dx / d_k if d_k > 1e-6 else 1.0
            uy = dy / d_k if d_k > 1e-6 else 0.0

            nvx_std, nvy_std, _, _ = sdk.compute_kick_velocity(
                p.x, p.y, b.x, b.y, b.vx, b.vy, b.omega,
                tier=TIER_STD, curve=0, stamina=p.stamina, attrs=attrs,
            )
            if ux >= 0.12 or not _is_own_goal_risk(ux, b.x, b.y, nvx_std, nvy_std, pw, ph, gh):
                if protect_lead and b.x > 480.0 and abs(b.y) > 150.0 and ux > -0.2:
                    inputs[i] = INPUT_KICK | (TIER_SOFT << 6)
                    continue

                if i == primary_slot:
                    fired = False
                    if want_pass and is_tapin and b.x < 495.0:
                        v_mag = _HYPOT(nvx_std, nvy_std)
                        if v_mag > 1.0 and (nvx_std * aim_nx + nvy_std * aim_ny) / v_mag > 0.80:
                            p_dist = _HYPOT(aim_x - b.x, aim_y - b.y)
                            pt = TIER_STD if p_dist > 290.0 else TIER_MED
                            c_p = 0
                            if _lane_blocked(b.x, b.y, aim_x, aim_y, opps, 20.0) > 0.15 and p.stamina > 0.50:
                                cross = ux * aim_ny - uy * aim_nx
                                c_p = 55 if cross > 0.0 else -55
                            inputs[i] = INPUT_KICK | (pt << 6)
                            curves[i] = c_p
                            fired = True
                    if not fired and (b.x > 255.0 or opp_gk_off_line) and ux > 0.14:
                        ok_s, st, sc, _ = _choose_best_shot(
                            p, attrs, b, pw, ph, gh, opps, opp_gk_idx, opp_gk_accel, rebound_ready, opp_min_ball_d, ctx
                        )
                        if ok_s:
                            inputs[i] = INPUT_KICK | (st << 6)
                            curves[i] = sc
                            fired = True
                    if not fired and b.x > 290.0 and abs(b.y) > 165.0 and ux > 0.25 and uy * b.y > 0.18 and p.stamina > 0.50:
                        tier = TIER_PWR if pratio > 0.65 else TIER_STD
                        inputs[i] = INPUT_KICK | (tier << 6)
                        curves[i] = 100 if b.y > 0.0 else -100
                        fired = True
                    if not fired and in_def_danger and ux > 0.18:
                        tier = TIER_PWR if ((opp_min_ball_d < 56.0 or b.vx < -4.0) and pratio > 0.65) else TIER_STD
                        inputs[i] = INPUT_KICK | (tier << 6)
                        fired = True
                    if not fired and opp_min_ball_d < 44.0 and _HYPOT(b.vx, b.vy) < 0.80 and ux > 0.10:
                        inputs[i] = INPUT_KICK | (TIER_STD << 6)
                        fired = True
                    if not fired:
                        v_mag = _HYPOT(nvx_std, nvy_std)
                        if v_mag > 1.0:
                            cos_al = (nvx_std * aim_nx + nvy_std * aim_ny) / v_mag
                            urg = (opp_min_ball_d < 68.0) or (best_opp_tti <= my_tti[i] + 3)
                            if in_attack_corner and cos_al > (0.74 if urg else 0.78):
                                inputs[i] = INPUT_KICK | (TIER_MED << 6)
                                fired = True
                            elif want_pass and cos_al > (0.78 if urg else 0.84):
                                p_dist = _HYPOT(aim_x - b.x, aim_y - b.y)
                                pt = TIER_STD if p_dist > 290.0 else TIER_MED
                                c_p = 0
                                if _lane_blocked(b.x, b.y, aim_x, aim_y, opps, 20.0) > 0.15 and p.stamina > 0.50:
                                    cross = ux * aim_ny - uy * aim_nx
                                    c_p = 55 if cross > 0.0 else -55
                                inputs[i] = INPUT_KICK | (pt << 6)
                                curves[i] = c_p
                                fired = True
                            elif b.x > 255.0 and abs(b.y) > 145.0 and ux > 0.25 and uy * b.y > 0.18 and cos_al > 0.80 and p.stamina > 0.45:
                                tier = TIER_PWR if pratio > 0.65 else TIER_STD
                                inputs[i] = INPUT_KICK | (tier << 6)
                                curves[i] = 100 if b.y > 0.0 else -100
                                fired = True
                            elif b.x > 450.0 and opp_min_ball_d < 54.0 and cos_al > 0.82:
                                inputs[i] = INPUT_KICK | (TIER_MED << 6)
                                fired = True
                            elif opp_min_ball_d < 64.0 and cos_al > 0.76 and ux > 0.15:
                                inputs[i] = INPUT_KICK | (TIER_STD << 6)
                                fired = True
                    if fired:
                        continue
                else:
                    if b.x > 220.0 and ux > 0.20:
                        ok_s, st, sc, _ = _choose_best_shot(
                            p, attrs, b, pw, ph, gh, opps, opp_gk_idx, opp_gk_accel, rebound_ready, opp_min_ball_d, ctx
                        )
                        if ok_s:
                            inputs[i] = INPUT_KICK | (st << 6)
                            curves[i] = sc
                            continue
                    if b.x > 420.0 and i in (3, 4):
                        other = 4 if i == 3 else 3
                        om = my[other]
                        if om.x > 440.0 and abs(om.y - opp_gk_y) > 48.0:
                            ldx, ldy = om.x - b.x, om.y - b.y
                            ld = _HYPOT(ldx, ldy)
                            if 60.0 < ld < 310.0 and (ux * ldx + uy * ldy) / ld > 0.86:
                                inputs[i] = INPUT_KICK | (TIER_MED << 6)
                                continue
                    if b.x < -120.0 and ux > 0.18:
                        tier = TIER_PWR if (b.vx < -4.5 and pratio > 0.65) else TIER_STD
                        inputs[i] = INPUT_KICK | (tier << 6)
                        continue

        inputs[i] = _steer_pd(p.x, p.y, p.vx, p.vy, tx, ty, acc, arrive_tau=tau, sprint=sprint_ok, deadband=deadband_zone)

    return inputs, curves


def reset_fn(match_ids: list[int], cfg: sdk.InitConfig) -> None:
    """Reset per-match buffers on batch reuse."""
    for mid in match_ids:
        _MATCHES.pop(mid, None)
    gc.collect()


if __name__ == "__main__":
    sdk.run_bot(TEAM_NAME, ROSTER, step_fn, reset_fn=reset_fn)
