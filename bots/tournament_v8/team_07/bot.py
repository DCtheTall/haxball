"""Alborada CF (team_07) — Tournament v8 11v11 Outdoor Soccer Bot (v4).

Tactical Identity:
  - Base 4-3-3 aligned with engine kickoff spawns (Slot 0 GK through Slot 10 RW)
  - In-Possession 3-2-5: Dribble-Commit into Vacant Space + Back-Post Segundo Palo 2v1 Tap-Ins
  - Out-of-Possession Compact 4-5-1 Mid-Block with Cover-Shadow 2nd Presser & Flat-4 Offside Trap
  - Full Outdoor Soccer Set-Piece Playbook (Goal Kick Slot-0, Safe-Bubble Throw-In & Corner, Offside FK)
  - 5-Curve Magnus Finishing + Bent Through-Balls + Proactive FIFA Law 11 Offside Estimator
  - Sub-0.6ms Batch-10 Zero-Alloc 60 FPS Engine + 9-Minute (32,400-tick) Stamina Economy
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "sdk"))
import haxball_sdk as sdk  # noqa: E402

TEAM_NAME = "Alborada CF"

# 11-slot zero-sum roster aligned to crates/haxball-core 11v11 4-3-3 kickoff spawns:
#   0: GK (sole Goal-Kick taker)
#   1: LB, 2: LCB, 3: RCB, 4: RB
#   5: LCM (#8), 6: CDM (#6), 7: RCM (#8)
#   8: LW, 9: ST (#9), 10: RW
ROSTER: list[dict[str, float]] = [
    {"cruise": 1.0, "sprint": 0.84, "kick": 1.0, "stamina": -1.0, "regen": -0.84, "finesse": -1.0},
    {"cruise": 1.0, "sprint": 0.40, "kick": 0.80, "stamina": -0.40, "regen": -1.0, "finesse": -0.80},
    {"cruise": 1.0, "sprint": 0.50, "kick": 0.90, "stamina": -0.50, "regen": -1.0, "finesse": -0.90},
    {"cruise": 1.0, "sprint": 0.50, "kick": 0.90, "stamina": -0.50, "regen": -1.0, "finesse": -0.90},
    {"cruise": 1.0, "sprint": 0.40, "kick": 0.80, "stamina": -0.40, "regen": -1.0, "finesse": -0.80},
    {"cruise": 1.0, "sprint": 0.15, "kick": 0.75, "stamina": -0.60, "regen": -1.0, "finesse": -0.30},
    {"cruise": 1.0, "sprint": 0.64, "kick": 0.86, "stamina": -0.50, "regen": -1.0, "finesse": -1.00},
    {"cruise": 1.0, "sprint": 0.30, "kick": 0.75, "stamina": -0.25, "regen": -1.0, "finesse": -0.80},
    {"cruise": 1.0, "sprint": 0.15, "kick": 0.75, "stamina": -0.90, "regen": -1.0, "finesse": 0.00},
    {"cruise": 1.0, "sprint": 0.40, "kick": 0.80, "stamina": -0.80, "regen": -1.0, "finesse": -0.40},
    {"cruise": 1.0, "sprint": 0.15, "kick": 0.75, "stamina": -0.90, "regen": -1.0, "finesse": 0.00},
]

_MAX_KICK_DIST = sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + sdk.KICK_MARGIN  # 29.0
_MAX_KICK_DIST_SQ = _MAX_KICK_DIST * _MAX_KICK_DIST
_BALL_DAMP = sdk.BALL_DAMPING
_BALL_RADIUS = sdk.BALL_RADIUS
_MIN_FAT_ACCEL = sdk.MIN_FATIGUE_ACCEL_MULT
_MIN_FAT_KICK = sdk.MIN_FATIGUE_KICK_MULT
_DRIFT_096 = sdk._DRIFT_096
_REACH_096 = sdk._REACH_096
_MAX_TTI_SCAN = 44

_KICK_MULTS = sdk.KICK_POWER_MULTS
_KICK_COSTS = sdk.KICK_STAMINA_COSTS
_TIER_BITS = (
    sdk.KICK_BITS_STANDARD,
    sdk.KICK_BITS_SOFT,
    sdk.KICK_BITS_MEDIUM,
    sdk.KICK_BITS_POWER,
)
_TIER_STD = sdk.KICK_TIER_STANDARD
_TIER_SOFT = sdk.KICK_TIER_SOFT
_TIER_MED = sdk.KICK_TIER_MEDIUM
_TIER_PWR = sdk.KICK_TIER_POWER

_INPUT_NONE = sdk.INPUT_NONE
_SP_THROW = sdk.SET_PIECE_THROW_IN
_SP_CORNER = sdk.SET_PIECE_CORNER_KICK
_SP_GOAL_KICK = sdk.SET_PIECE_GOAL_KICK

_SHOT_CURVES_5 = (0, -60, 60, -100, 100)
_SHOT_CURVES_3 = (0, -85, 85)
_SHOT_CURVES_FAST = (0,)

_PRED: sdk.BallPredictor | None = None
_CRUISE_ACCELS: tuple[float, ...] = ()
_SPRINT_ACCELS: tuple[float, ...] = ()
_MAX_KICKS: tuple[float, ...] = ()
_MAX_SPINS: tuple[float, ...] = ()
_CURVE_COSTS: tuple[float, ...] = ()
_CTX_POOL: dict[int, "MatchCtx"] = {}


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


class MatchCtx:
    """Zero-allocation per-match tactical & offside-tracking context."""

    __slots__ = (
        "inputs",
        "curves",
        "my_tti",
        "my_ix",
        "my_iy",
        "est_offside",
        "next_touch_exempt",
        "exp_bvx",
        "exp_bvy",
        "prev_phase",
        "prev_sp_kind",
        "prev_our_sp",
        "prev_offside_line",
        "carrier_slot",
        "set_piece_ticks",
        "sp_taker",
        "sp_best_d",
        "sp_stall_ticks",
        "sp_stalled_mask",
        "wing_side",
        "last_tick",
    )

    def __init__(self, team_size: int) -> None:
        self.inputs = [0] * team_size
        self.curves = [0] * team_size
        self.my_tti = [999] * team_size
        self.my_ix = [0.0] * team_size
        self.my_iy = [0.0] * team_size
        self.est_offside = [False] * team_size
        self.next_touch_exempt = False
        self.exp_bvx = 0.0
        self.exp_bvy = 0.0
        self.prev_phase = -1
        self.prev_sp_kind = 0
        self.prev_our_sp = False
        self.prev_offside_line = 0.0
        self.carrier_slot = -1
        self.set_piece_ticks = 0
        self.sp_taker = -1
        self.sp_best_d = 1e9
        self.sp_stall_ticks = 0
        self.sp_stalled_mask = 0
        self.wing_side = 1
        self.last_tick = -1

    def reset(self) -> None:
        for i in range(len(self.est_offside)):
            self.est_offside[i] = False
        self.next_touch_exempt = False
        self.exp_bvx = 0.0
        self.exp_bvy = 0.0
        self.prev_phase = -1
        self.prev_sp_kind = 0
        self.prev_our_sp = False
        self.prev_offside_line = 0.0
        self.carrier_slot = -1
        self.set_piece_ticks = 0
        self.sp_taker = -1
        self.sp_best_d = 1e9
        self.sp_stall_ticks = 0
        self.sp_stalled_mask = 0
        self.wing_side = 1
        self.last_tick = -1


def init_fn(cfg: sdk.InitConfig) -> None:
    global _PRED, _CRUISE_ACCELS, _SPRINT_ACCELS, _MAX_KICKS, _MAX_SPINS, _CURVE_COSTS
    _PRED = sdk.BallPredictor(cfg, max_ticks=_MAX_TTI_SCAN)
    _CRUISE_ACCELS = tuple(a.cruise_accel for a in cfg.my_attrs)
    _SPRINT_ACCELS = tuple(a.cruise_accel * a.sprint_mult for a in cfg.my_attrs)
    _MAX_KICKS = tuple(a.max_kick_strength for a in cfg.my_attrs)
    _MAX_SPINS = tuple(a.max_spin_impulse for a in cfg.my_attrs)
    _CURVE_COSTS = tuple(cfg.max_curve_stamina_cost * a.curve_stamina_cost_mult for a in cfg.my_attrs)
    _CTX_POOL.clear()


def reset_fn(match_ids: list[int], cfg: sdk.InitConfig) -> None:
    for mid in match_ids:
        ctx = _CTX_POOL.get(mid)
        if ctx is not None:
            ctx.reset()


def _fast_traj_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    xs: list[float],
    ys: list[float],
    n: int,
    accel: float,
    step: int = 2,
) -> tuple[int, float, float]:
    """O(N) trajectory intercept (caller already checked distance bound)."""
    drift = _DRIFT_096
    reach = _REACH_096
    limit = n if n <= _MAX_TTI_SCAN else _MAX_TTI_SCAN
    for t in range(step, limit + 1, step):
        d = drift[t]
        bx = xs[t]
        by = ys[t]
        ex = bx - (px + pvx * d)
        ey = by - (py + pvy * d)
        mr = _MAX_KICK_DIST + accel * reach[t]
        if ex * ex + ey * ey <= mr * mr:
            return t, bx, by
    return 999, xs[limit], ys[limit]


def _fast_opp_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    xs: list[float],
    ys: list[float],
    n: int,
) -> int:
    """Scalar-only O(N) opponent TTI estimate (caller already checked distance bound)."""
    drift = _DRIFT_096
    reach = _REACH_096
    accel = 0.165
    limit = n if n <= 36 else 36
    for t in range(4, limit + 1, 4):
        d = drift[t]
        ex = xs[t] - (px + pvx * d)
        ey = ys[t] - (py + pvy * d)
        mr = _MAX_KICK_DIST + accel * reach[t]
        if ex * ex + ey * ey <= mr * mr:
            return t
    return 999


def _fast_lane_clr(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opps: list[sdk.PlayerView],
    radius: float = 29.0,
    pad: float = 50.0,
) -> float:
    """Inlined bounding-box-filtered segment clearance against opponents."""
    min_x = (ax if ax < bx else bx) - pad
    max_x = (bx if ax < bx else ax) + pad
    min_y = (ay if ay < by else by) - pad
    max_y = (by if ay < by else ay) + pad
    abx = bx - ax
    aby = by - ay
    ab_sq = abx * abx + aby * aby
    inv_ab = 1.0 / ab_sq if ab_sq > 1e-12 else 0.0
    rad_sq = radius * radius
    best_dsq = 1e12
    for op in opps:
        ox = op.x
        oy = op.y
        if ox < min_x or ox > max_x or oy < min_y or oy > max_y:
            continue
        if inv_ab > 0.0:
            t = ((ox - ax) * abx + (oy - ay) * aby) * inv_ab
            if t < 0.0:
                t = 0.0
            elif t > 1.0:
                t = 1.0
            dx = ox - (ax + abx * t)
            dy = oy - (ay + aby * t)
        else:
            dx = ox - ax
            dy = oy - ay
        dsq = dx * dx + dy * dy
        if dsq < best_dsq:
            best_dsq = dsq
            if best_dsq <= rad_sq:
                return math.sqrt(best_dsq) - radius
    return math.sqrt(best_dsq) - radius if best_dsq < 1e11 else 999.0


def _trace_outdoor_shot(
    bx: float,
    by: float,
    nvx: float,
    nvy: float,
    nomega: float,
    pw: float,
    ph: float,
    gh: float,
    opps: list[sdk.PlayerView],
    opp_gk_y: float,
) -> tuple[bool, float, int, float]:
    """Outdoor Magnus shot tracer (NO sideline wall bounces; checks OOB and blockers)."""
    stride = 5
    mag_c = sdk.MAGNUS_COEF * stride
    damp_s = _BALL_DAMP ** stride
    spin_damp_s = sdk.SPIN_DAMPING ** stride
    x = bx
    y = by
    vx = nvx
    vy = nvy
    om = nomega
    gx = pw + _BALL_RADIUS
    side_lim = ph - _BALL_RADIUS
    mouth_lim = gh - _BALL_RADIUS - 2.0
    min_clr = 999.0
    best_dsq = 1e12

    t = 0
    for _ in range(13):
        px, py = x, y
        if om != 0.0:
            k = mag_c * om
            nvx2 = vx - k * vy
            nvy2 = vy + k * vx
            vx = nvx2
            vy = nvy2
        x += vx * stride
        y += vy * stride
        t += stride

        if y < -side_lim or y > side_lim:
            return False, y, t, min_clr

        if x > bx + 20.0:
            lead = t * 0.4 if t * 0.4 < 8.0 else 8.0
            for op in opps:
                if op.x < bx - 10.0 or op.x > pw + 10.0:
                    continue
                ox = op.x + op.vx * lead
                oy = op.y + op.vy * lead
                dx = ox - x
                dy = oy - y
                if -45.0 < dx < 45.0 and -45.0 < dy < 45.0:
                    dsq = dx * dx + dy * dy
                    if dsq < best_dsq:
                        best_dsq = dsq
                        if dsq <= 841.0:  # 29^2
                            return False, y, t, math.sqrt(dsq) - 29.0

        if x >= gx and x > px:
            frac = (gx - px) / (x - px)
            cy = py + (y - py) * frac
            ct = t - stride + int(round(frac * stride))
            if best_dsq < 1e11:
                min_clr = math.sqrt(best_dsq) - 29.0
            if -mouth_lim <= cy <= mouth_lim:
                gk_dist = abs(cy - opp_gk_y)
                gk_reach = 26.0 + ct * 2.35
                if gk_dist > gk_reach or min_clr > 14.0:
                    return True, cy, ct, min_clr
                return True, cy, ct, (min_clr if min_clr < (gk_dist - gk_reach) else (gk_dist - gk_reach))
            return False, cy, ct, min_clr

        vx *= damp_s
        vy *= damp_s
        if om != 0.0:
            om *= spin_damp_s
        if vx * vx + vy * vy < 0.25:
            break
    return False, y, t, min_clr


def _eval_shot(
    p: sdk.PlayerView,
    slot: int,
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    b_omega: float,
    pw: float,
    ph: float,
    gh: float,
    opps: list[sdk.PlayerView],
    opp_gk_y: float,
    elapsed_ms: float,
) -> tuple[float, int, int, float, float]:
    """Evaluate kick-to-goal from current geometry; also returns ideal aim vector."""
    dx = bx - p.x
    dy = by - p.y
    dsq = dx * dx + dy * dy
    if dsq > 1e-12:
        inv_d = 1.0 / math.sqrt(dsq)
        dir_x = dx * inv_d
        dir_y = dy * inv_d
    else:
        dir_x = 1.0
        dir_y = 0.0

    best_goal_y = -gh + 32.0 if opp_gk_y >= 0.0 else gh - 32.0
    if abs(opp_gk_y) < 35.0:
        best_goal_y = -90.0 if by <= 0.0 else 90.0
    gdx = (pw + 12.0) - bx
    gdy = best_goal_y - by
    gnorm = math.hypot(gdx, gdy)
    aim_dx = gdx / gnorm
    aim_dy = gdy / gnorm

    min_align = 0.25 if bx > 820.0 else 0.50
    if dir_x < 0.15 or (dir_x * aim_dx + dir_y * aim_dy < min_align):
        return -999.0, _TIER_PWR, 0, aim_dx, aim_dy

    stam_ratio = p.stamina_ratio
    fat = _MIN_FAT_KICK + (1.0 - _MIN_FAT_KICK) * stam_ratio
    base_k = _MAX_KICKS[slot]
    max_spin = _MAX_SPINS[slot]
    eff_curve_cost = _CURVE_COSTS[slot]
    if elapsed_ms > 7.0:
        curves = _SHOT_CURVES_FAST
    elif bx > 660.0 and elapsed_ms < 3.5:
        curves = _SHOT_CURVES_5
    else:
        curves = _SHOT_CURVES_3

    tier = _TIER_PWR if (bx < 980.0 or p.stamina > 0.28) else _TIER_STD
    imp = base_k * _KICK_MULTS[tier] * fat
    stam_after = p.stamina - _KICK_COSTS[tier]
    if stam_after < 0.0:
        stam_after = 0.0
    nvx = bvx + dir_x * imp
    nvy = bvy + dir_y * imp

    best_score = -999.0
    best_curve = 0
    for c in curves:
        if c == 0:
            nom = b_omega * 0.25
        else:
            req = abs(c) * 0.01
            aff = (stam_after / eff_curve_cost) if eff_curve_cost > 1e-6 else 1.0
            if aff > 1.0:
                aff = 1.0
            act = req if req < aff else aff
            delta_om = act * max_spin if c > 0 else -act * max_spin
            nom = _clamp(b_omega * 0.25 + delta_om, -1.0, 1.0)
        hits, cy, ct, clr = _trace_outdoor_shot(bx, by, nvx, nvy, nom, pw, ph, gh, opps, opp_gk_y)
        if not hits:
            continue
        gk_sep = abs(cy - opp_gk_y)
        sc = 122.0 - ct * 0.65 + (clr if clr < 60.0 else 60.0) * 0.9 + gk_sep * 0.55
        if clr <= 0.0:
            sc -= 85.0
        if sc > best_score:
            best_score = sc
            best_curve = c

    return best_score, tier, best_curve, aim_dx, aim_dy


def _best_pass_target(
    slot: int,
    my: list[sdk.PlayerView],
    opps: list[sdk.PlayerView],
    bx: float,
    by: float,
    offside_line: float,
    next_touch_exempt: bool,
    est_offside: list[bool],
    pw: float,
    ph: float,
) -> tuple[float, int, float, float, int, int]:
    """Find highest-EV legal, onside pass `(score, target_slot, tx, ty, tier, curve)`."""
    best_sc = -999.0
    best_j = -1
    best_tx = bx + 200.0
    best_ty = 0.0
    best_tier = _TIER_MED
    best_curve = 0
    _hypot = math.hypot

    in_own_third = bx < -450.0
    in_final_third = bx > 720.0

    for j in range(1, len(my)):
        if j == slot or est_offside[j]:
            continue
        r = my[j]
        if not next_touch_exempt and r.x > offside_line - 4.0:
            continue

        lead_x = r.x + r.vx * 9.0
        if j >= 5 and r.x > bx - 40.0 and bx < 880.0:
            lead_x += 75.0
        tx = _clamp(lead_x, -pw + 80.0, pw - 45.0)
        if not next_touch_exempt and tx > offside_line - 10.0:
            tx = offside_line - 10.0
        ty = _clamp(r.y + r.vy * 8.0, -ph + 60.0, ph - 60.0)

        dist = _hypot(tx - bx, ty - by)
        if dist < 85.0 or dist > 920.0:
            continue
        if in_own_third and tx < bx + 30.0 and -280.0 < ty < 280.0:
            continue

        min_opp_dsq = 32400.0
        for op in opps:
            dx = op.x - tx
            dy = op.y - ty
            if -180.0 < dx < 180.0 and -180.0 < dy < 180.0:
                dsq = dx * dx + dy * dy
                if dsq < min_opp_dsq:
                    min_opp_dsq = dsq
        min_opp_r = math.sqrt(min_opp_dsq) if min_opp_dsq < 32400.0 else 180.0

        gain_x = tx - bx
        base_sc = gain_x * 0.14 + (min_opp_r if min_opp_r < 180.0 else 180.0) * 0.35
        # Segundo Palo / Cutback huge EV bonus in final third!
        if in_final_third and tx > 850.0 and -135.0 < ty < 135.0:
            if abs(by) > 130.0 or (abs(ty - by) > 95.0 and min_opp_r > 85.0):
                base_sc += 85.0
        if gain_x < 0.0 and not in_final_third:
            base_sc += gain_x * 0.12 - 18.0
        if abs(ty - by) > 340.0 and min_opp_r > 130.0:
            base_sc += 48.0
        if j >= 8 and gain_x > 160.0 and min_opp_r > 110.0:
            base_sc += 24.0

        if base_sc + 52.0 <= best_sc:
            continue

        clr = _fast_lane_clr(bx, by, tx, ty, opps, radius=30.0, pad=55.0)
        pass_curve = 0
        if clr < 10.0:
            if clr > 0.0 and dist > 220.0:
                pass_curve = -55 if ty > by else 55
            else:
                continue

        sc = base_sc + (clr if clr < 80.0 else 80.0) * 0.65
        if sc > best_sc:
            best_sc = sc
            best_j = j
            best_tx = tx
            best_ty = ty
            best_curve = pass_curve
            if dist < 175.0:
                best_tier = _TIER_SOFT
            elif dist < 380.0:
                best_tier = _TIER_MED
            elif dist < 640.0:
                best_tier = _TIER_STD
            else:
                best_tier = _TIER_PWR

    return best_sc, best_j, best_tx, best_ty, best_tier, best_curve


def _steer_behind_ball(
    p: sdk.PlayerView,
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    aim_dx: float,
    aim_dy: float,
    sprint: bool,
    offset: float = 20.0,
) -> int:
    """Steer behind `(bx, by)` along `(aim_dx, aim_dy)` with tangential orbit avoidance."""
    rel_x = p.x - bx
    rel_y = p.y - by
    along = rel_x * aim_dx + rel_y * aim_dy
    dist_sq = rel_x * rel_x + rel_y * rel_y
    if along > -6.0 and dist_sq < 6400.0:
        perp = -rel_x * aim_dy + rel_y * aim_dx
        side_sign = 1.0 if perp >= 0.0 else -1.0
        px_dir = -aim_dy * side_sign
        py_dir = aim_dx * side_sign
        tx = bx - aim_dx * 16.0 + px_dir * 42.0
        ty = by - aim_dy * 16.0 + py_dir * 42.0
    else:
        tx = bx - aim_dx * offset
        ty = by - aim_dy * offset
    return sdk.steer_to_point(
        p.x, p.y, p.vx, p.vy, tx, ty,
        tvx=bvx * 0.65, tvy=bvy * 0.65, arrive_radius=2.0, sprint=sprint,
    )


def _handle_our_set_piece(
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    ctx: MatchCtx,
    my: list[sdk.PlayerView],
    opps: list[sdk.PlayerView],
    offside_line: float,
) -> tuple[list[int], list[int]]:
    inputs = ctx.inputs
    curves = ctx.curves
    for i in range(cfg.team_size):
        inputs[i] = _INPUT_NONE
        curves[i] = 0

    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    sx = state.set_piece_spot_x
    sy = state.set_piece_spot_y
    kind = state.set_piece_kind
    ctx.set_piece_ticks += 1
    _hypot = math.hypot
    _steer = sdk.steer_to_point

    if ctx.set_piece_ticks == 1:
        ctx.sp_taker = -1
        ctx.sp_best_d = 1e9
        ctx.sp_stall_ticks = 0
        ctx.sp_stalled_mask = 0

    if kind == _SP_GOAL_KICK:
        taker = 0
    else:
        if ctx.sp_taker >= 1:
            td_cur = _hypot(my[ctx.sp_taker].x - sx, my[ctx.sp_taker].y - sy)
            if td_cur < ctx.sp_best_d - 2.5:
                ctx.sp_best_d = td_cur
                ctx.sp_stall_ticks = 0
            else:
                ctx.sp_stall_ticks += 1
                if ctx.sp_stall_ticks >= 24 and td_cur > 36.0:
                    ctx.sp_stalled_mask |= 1 << ctx.sp_taker
                    ctx.sp_taker = -1
                    ctx.sp_best_d = 1e9
                    ctx.sp_stall_ticks = 0

        if ctx.sp_taker < 1:
            taker = -1
            best_sc = 1e9
            for i in range(1, cfg.team_size):
                if ctx.sp_stalled_mask & (1 << i):
                    continue
                d = _hypot(my[i].x - sx, my[i].y - sy)
                blk = 0.0
                if d > 130.0:
                    clr = _fast_lane_clr(my[i].x, my[i].y, sx, sy, opps, radius=28.0, pad=40.0)
                    if clr < 4.0:
                        blk = 260.0
                sc = d + blk
                if sc < best_sc:
                    best_sc = sc
                    taker = i
            if taker < 1:
                ctx.sp_stalled_mask = 0
                taker = 6
            ctx.sp_taker = taker
            ctx.sp_best_d = _hypot(my[taker].x - sx, my[taker].y - sy)
            ctx.sp_stall_ticks = 0
        else:
            taker = ctx.sp_taker

    side = 1.0 if sy >= 0.0 else -1.0
    aim_tx = 0.0
    aim_ty = 0.0
    kick_bits = sdk.KICK_BITS_STANDARD
    kick_curve = 0

    if kind == _SP_GOAL_KICK:
        cands = (1, 4, 6, 8, 10, 9, 5, 7)
        best_sc = -1e9
        aim_tx = -420.0
        aim_ty = side * 420.0
        for j in cands:
            r = my[j]
            clr = _fast_lane_clr(sx, sy, r.x, r.y, opps, radius=32.0, pad=60.0)
            if clr < 22.0:
                continue
            min_op = 999.0
            for op in opps:
                d = _hypot(op.x - r.x, op.y - r.y)
                if d < min_op:
                    min_op = d
            sc = r.x * 0.16 + (clr if clr < 90.0 else 90.0) * 0.8 + (min_op if min_op < 180.0 else 180.0) * 0.4
            if sc > best_sc:
                best_sc = sc
                aim_tx = r.x + (90.0 if j >= 8 else 0.0)
                aim_ty = r.y
        dist = _hypot(aim_tx - sx, aim_ty - sy)
        kick_bits = sdk.KICK_BITS_POWER if dist > 500.0 else sdk.KICK_BITS_STANDARD

        targets = (
            None,
            (-540.0, -475.0),
            (-860.0, -240.0),
            (-860.0, 240.0),
            (-540.0, 475.0),
            (-260.0, -280.0),
            (-710.0, 0.0),
            (-260.0, 280.0),
            (220.0, -430.0),
            (320.0, 0.0),
            (220.0, 430.0),
        )
        for i in range(1, cfg.team_size):
            tx, ty = targets[i]  # type: ignore[misc]
            inputs[i] = _steer(my[i].x, my[i].y, my[i].vx, my[i].vy, tx, ty, deadband=16.0)

    elif kind == _SP_CORNER:
        aim_tx = 1075.0
        aim_ty = -side * 30.0
        best_c_sc = -1e9
        for j in (9, 8, 10, 5, 7):
            if j == taker:
                continue
            r = my[j]
            clr = _fast_lane_clr(sx, sy, r.x, r.y, opps, radius=26.0, pad=50.0)
            if clr > best_c_sc and r.x > 900.0:
                best_c_sc = clr
                aim_tx, aim_ty = r.x, r.y
        kick_bits = sdk.KICK_BITS_POWER
        kick_curve = int(side * 85)
        targets = (
            (-980.0, 0.0),
            (520.0, -320.0),
            (620.0, -110.0),
            (620.0, 110.0),
            (520.0, 320.0),
            (1060.0, side * 95.0),
            (890.0, 0.0),
            (960.0, -side * 70.0),
            (1095.0, -side * 105.0),
            (1080.0, 0.0),
            (1095.0, side * 55.0),
        )
        for i in range(cfg.team_size):
            if i == taker:
                continue
            tx, ty = targets[i]
            inputs[i] = _steer(my[i].x, my[i].y, my[i].vx, my[i].vy, tx, ty, deadband=14.0)

    elif kind == _SP_THROW:
        aim_tx = min(pw - 80.0, sx + 190.0)
        aim_ty = side * 360.0
        best_sc = -1e9
        for j in range(1, cfg.team_size):
            if j == taker:
                continue
            r = my[j]
            if abs(r.y) > ph - 30.0:
                continue
            clr = _fast_lane_clr(sx, sy, r.x, r.y, opps, radius=28.0, pad=55.0)
            if clr > 16.0 and (r.x - sx) > -180.0:
                sc = (r.x - sx) * 0.25 + (clr if clr < 80.0 else 80.0)
                if sx > 700.0 and r.x > 920.0 and abs(r.y) < 160.0:
                    sc += 80.0
                if sc > best_sc:
                    best_sc = sc
                    aim_tx, aim_ty = r.x, r.y
        kick_bits = sdk.KICK_BITS_MEDIUM if _hypot(aim_tx - sx, aim_ty - sy) < 320.0 else sdk.KICK_BITS_STANDARD

        for i in range(cfg.team_size):
            if i == taker:
                continue
            if i == 0:
                tx, ty = _clamp(sx - 950.0, -1140.0, -820.0), 0.0
            elif i in (2, 3):
                tx = _clamp(sx - 360.0, -900.0, 250.0)
                ty = -140.0 if i == 2 else 140.0
            elif i in (5, 6, 7):
                if (side < 0 and i == 5) or (side > 0 and i == 7):
                    tx = _clamp(sx + 160.0, -pw + 120.0, pw - 120.0)
                    ty = side * 370.0
                else:
                    tx = _clamp(sx - 40.0, -650.0, 650.0)
                    ty = 0.0 if i == 6 else -side * 160.0
            elif i in (8, 9, 10):
                if (side < 0 and i == 8) or (side > 0 and i == 10):
                    tx = _clamp(sx + 340.0, -400.0, pw - 80.0)
                    ty = side * 440.0
                elif i == 9:
                    tx = _clamp(sx + 260.0, -200.0, pw - 100.0)
                    ty = side * 120.0
                else:
                    tx = _clamp(sx + 140.0, -400.0, pw - 100.0)
                    ty = -side * 280.0
            else:
                tx = _clamp(sx - 280.0, -850.0, 300.0)
                ty = -side * 240.0
            inputs[i] = _steer(my[i].x, my[i].y, my[i].vx, my[i].vy, tx, ty, deadband=16.0)

    else:
        best_sc = -1e9
        aim_tx = min(offside_line - 30.0, sx + 260.0)
        aim_ty = 0.0
        for j in range(1, cfg.team_size):
            if j == taker:
                continue
            r = my[j]
            if r.x > offside_line - 8.0:
                continue
            clr = _fast_lane_clr(sx, sy, r.x, r.y, opps, radius=28.0, pad=55.0)
            if clr > 16.0:
                sc = (r.x - sx) * 0.20 + (clr if clr < 80.0 else 80.0)
                if sc > best_sc:
                    best_sc = sc
                    aim_tx, aim_ty = r.x, r.y
        kick_bits = sdk.KICK_BITS_STANDARD
        for i in range(cfg.team_size):
            if i == taker:
                continue
            if i == 0:
                tx, ty = -1120.0, 0.0
            else:
                tx = _clamp(sx + (180.0 if i >= 5 else -180.0), -950.0, offside_line - 26.0)
                ty = _clamp((i - 5) * 95.0, -460.0, 460.0)
            inputs[i] = _steer(my[i].x, my[i].y, my[i].vx, my[i].vy, tx, ty, deadband=16.0)

    tp = my[taker]
    adx = aim_tx - sx
    ady = aim_ty - sy
    ad = _hypot(adx, ady)
    ux = adx / ad if ad > 1e-6 else 1.0
    uy = ady / ad if ad > 1e-6 else 0.0

    b_dx = sx - tp.x
    b_dy = sy - tp.y
    b_d = _hypot(b_dx, b_dy)
    aligned = (b_dx * ux + b_dy * uy) / (b_d if b_d > 1e-6 else 1.0)

    stance_x = sx - ux * 23.0
    stance_y = sy - uy * 23.0
    if kind == _SP_THROW:
        if b_d > 95.0:
            stance_x = _clamp(sx - ux * 36.0, -pw + 45.0, pw - 45.0)
            stance_y = sy - side * 52.0
        else:
            stance_y = sy + side * 23.0
            stance_x = _clamp(sx - ux * 16.0, -pw - 48.0, pw + 48.0)
    elif kind == _SP_CORNER:
        if tp.x < pw - 40.0 and abs(tp.y) < ph + 10.0:
            # First step onto sideline apron 68u inside corner, 100% clear of the ball!
            stance_x = pw - 68.0
            stance_y = sy + side * 26.0
        elif tp.x < pw + 8.0:
            # Slide along sideline apron past ball before tucking behind corner
            stance_x = pw + 20.0
            stance_y = sy + side * 26.0
        else:
            stance_x = pw + 18.0
            stance_y = sy + side * 18.0

    # Ball-collision-free routing: never walk through (sx, sy) on the way to stance!
    if b_d > 30.0 and kind != _SP_GOAL_KICK:
        seg_x = stance_x - tp.x
        seg_y = stance_y - tp.y
        seg_sq = seg_x * seg_x + seg_y * seg_y
        if seg_sq > 1e-6:
            proj = ((sx - tp.x) * seg_x + (sy - tp.y) * seg_y) / seg_sq
            if 0.0 < proj < 1.0:
                cx = tp.x + seg_x * proj
                cy = tp.y + seg_y * proj
                cdx = cx - sx
                cdy = cy - sy
                if cdx * cdx + cdy * cdy < 1225.0:  # < 35u clearance to ball
                    # Route tangentially around ball on the safer outside/pitch side
                    if kind == _SP_THROW or kind == _SP_CORNER:
                        perp_x = -seg_y
                        perp_y = seg_x
                        # Prefer apron/side away from pitch center if already close, else pitch side
                        if perp_y * side < 0.0 and b_d > 75.0:
                            perp_x, perp_y = -perp_x, -perp_y
                        elif perp_y * side > 0.0 and b_d <= 75.0:
                            pass
                    else:
                        perp_x, perp_y = -seg_y, seg_x
                        if (tp.x - sx) * perp_x + (tp.y - sy) * perp_y < 0.0:
                            perp_x, perp_y = -perp_x, -perp_y
                    pn = _hypot(perp_x, perp_y)
                    if pn > 1e-6:
                        stance_x = _clamp(sx + (perp_x / pn) * 52.0, -pw - 55.0, pw + 55.0)
                        stance_y = _clamp(sy + (perp_y / pn) * 52.0, -ph - 55.0, ph + 55.0)

    can_k = sdk.can_kick(tp.x, tp.y, sx, sy, kick_cooldown=tp.kick_cooldown)
    ready_wait = 16 if kind == _SP_GOAL_KICK else 12
    if can_k and ((aligned > 0.85 and ctx.set_piece_ticks >= ready_wait) or ctx.set_piece_ticks >= 44):
        if kind == _SP_THROW and b_dy * side > -12.0:
            inputs[taker] = _steer(tp.x, tp.y, tp.vx, tp.vy, stance_x, stance_y, arrive_radius=1.0)
        elif kind == _SP_CORNER and (b_dx > -10.0 or b_dy * side > -10.0):
            inputs[taker] = _steer(tp.x, tp.y, tp.vx, tp.vy, stance_x, stance_y, arrive_radius=1.0)
        else:
            inputs[taker] = kick_bits
            curves[taker] = kick_curve
    else:
        sprint_taker = b_d > 105.0 and tp.stamina > 0.25
        inputs[taker] = _steer(tp.x, tp.y, tp.vx, tp.vy, stance_x, stance_y, arrive_radius=1.5, sprint=sprint_taker)

    return inputs, curves


def step_fn(state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
    pred = _PRED
    assert pred is not None
    ctx = _CTX_POOL.get(state.match_id)
    if ctx is None:
        ctx = MatchCtx(cfg.team_size)
        _CTX_POOL[state.match_id] = ctx
    if state.tick <= 1 and ctx.last_tick > 1:
        ctx.reset()
    ctx.last_tick = state.tick

    my = state.my_players
    opps = state.opp_players
    ball = state.ball
    bx, by, bvx, bvy = ball.x, ball.y, ball.vx, ball.vy
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    _hypot = math.hypot
    _steer = sdk.steer_to_point

    opp_max1 = -1e9
    opp_max2 = -1e9
    opp_gk_y = 0.0
    opp_outlet_x = 1e9
    opp_outlet_y = 0.0
    for op in opps:
        ox = op.x
        if ox >= opp_max1:
            opp_max2 = opp_max1
            opp_max1 = ox
            opp_gk_y = op.y
        elif ox > opp_max2:
            opp_max2 = ox
        if ox < opp_outlet_x:
            opp_outlet_x = ox
            opp_outlet_y = op.y
    offside_line = 0.0
    if bx > offside_line:
        offside_line = bx
    if opp_max2 > offside_line:
        offside_line = opp_max2

    cur_phase = state.phase
    if cur_phase != ctx.prev_phase and cur_phase in (sdk.PHASE_KICKOFF_RED, sdk.PHASE_KICKOFF_BLUE, sdk.PHASE_GOAL_SCORED):
        for i in range(cfg.team_size):
            ctx.est_offside[i] = False
        ctx.next_touch_exempt = False
        ctx.set_piece_ticks = 0

    if ctx.prev_phase in (sdk.PHASE_SET_PIECE_RED, sdk.PHASE_SET_PIECE_BLUE) and state.is_playing:
        if ctx.prev_sp_kind in (_SP_THROW, _SP_CORNER, _SP_GOAL_KICK):
            for i in range(cfg.team_size):
                ctx.est_offside[i] = False
            ctx.next_touch_exempt = True
        elif ctx.prev_our_sp:
            ctx.next_touch_exempt = False
            ol = ctx.prev_offside_line
            for i in range(cfg.team_size):
                ctx.est_offside[i] = (my[i].kick_cooldown < 11) and (my[i].x > ol - 3.0)
        else:
            for i in range(cfg.team_size):
                ctx.est_offside[i] = False
            ctx.next_touch_exempt = False
    elif state.is_playing and ctx.prev_phase == sdk.PHASE_PLAYING:
        dvx = bvx - ctx.exp_bvx
        dvy = bvy - ctx.exp_bvy
        if (dvx * dvx + dvy * dvy > 0.02) and (abs(bx) < pw - 20.0 or abs(by) > gh + 20.0):
            touch_mine = -1
            best_td = 34.0
            for i in range(cfg.team_size):
                if my[i].kick_cooldown >= 11:
                    touch_mine = i
                    best_td = 0.0
                    break
                d = _hypot(my[i].x - bx, my[i].y - by)
                if d < best_td:
                    best_td = d
                    touch_mine = i
            touch_opp = False
            for op in opps:
                if op.kick_cooldown >= 11 or _hypot(op.x - bx, op.y - by) < best_td:
                    touch_opp = True
                    break
            if touch_opp:
                for i in range(cfg.team_size):
                    ctx.est_offside[i] = False
                ctx.next_touch_exempt = False
            elif touch_mine >= 0:
                if ctx.next_touch_exempt:
                    ctx.next_touch_exempt = False
                    for i in range(cfg.team_size):
                        ctx.est_offside[i] = False
                else:
                    ol = ctx.prev_offside_line
                    for i in range(cfg.team_size):
                        ctx.est_offside[i] = (i != touch_mine) and (my[i].x > ol - 3.0)

    if not state.is_our_set_piece:
        ctx.set_piece_ticks = 0

    ctx.prev_phase = cur_phase
    ctx.prev_sp_kind = state.set_piece_kind
    ctx.prev_our_sp = state.is_our_set_piece
    ctx.prev_offside_line = offside_line

    if state.is_our_set_piece:
        res = _handle_our_set_piece(state, cfg, ctx, my, opps, offside_line)
        ctx.exp_bvx = bvx * _BALL_DAMP
        ctx.exp_bvy = bvy * _BALL_DAMP
        return res

    inputs = ctx.inputs
    curves = ctx.curves
    for i in range(cfg.team_size):
        inputs[i] = _INPUT_NONE
        curves[i] = 0

    pred_ticks = 24 if (-840.0 < bx < 840.0 and -460.0 < by < 460.0) else 38
    b_spd_sq = bvx * bvx + bvy * bvy
    if b_spd_sq < 0.015:
        xs = pred.xs
        ys = pred.ys
        for t in range(pred_ticks + 1):
            xs[t] = bx
            ys[t] = by
        n_pred = pred_ticks
        ctx.exp_bvx = bvx * _BALL_DAMP
        ctx.exp_bvy = bvy * _BALL_DAMP
    else:
        n_pred = pred.predict(bx, by, bvx, bvy, ball.omega, ticks=pred_ticks)
        xs = pred.xs
        ys = pred.ys
        ctx.exp_bvx = pred.vxs[1] if n_pred >= 1 else bvx * _BALL_DAMP
        ctx.exp_bvy = pred.vys[1] if n_pred >= 1 else bvy * _BALL_DAMP

    if state.is_opp_set_piece:
        sx = state.set_piece_spot_x
        sy = state.set_piece_spot_y
        def_x = _clamp(sx - 230.0, -980.0, -180.0)
        ys_4 = (-320.0, -110.0, 110.0, 320.0)
        for idx, slot in enumerate((1, 2, 3, 4)):
            inputs[slot] = _steer(my[slot].x, my[slot].y, my[slot].vx, my[slot].vy, def_x, ys_4[idx], deadband=16.0)
        mid_x = _clamp(sx - 180.0, -760.0, 260.0)
        for idx, slot in enumerate((8, 5, 6, 7, 10)):
            ty = _clamp(sy * 0.25 + (idx - 2) * 185.0, -500.0, 500.0)
            inputs[slot] = _steer(my[slot].x, my[slot].y, my[slot].vx, my[slot].vy, mid_x, ty, deadband=16.0)
        inputs[9] = _steer(my[9].x, my[9].y, my[9].vx, my[9].vy, _clamp(sx + 240.0, -300.0, 400.0), 0.0, deadband=20.0)
        gk_tx = _clamp(-pw + 60.0, -1160.0, -1080.0)
        gk_ty = _clamp(sy * 0.16, -(gh - 36.0), gh - 36.0)
        inputs[0] = _steer(my[0].x, my[0].y, my[0].vx, my[0].vy, gk_tx, gk_ty, deadband=10.0)
        return inputs, curves

    b_spd = _hypot(bvx, bvy)
    max_reach = 220.0 + b_spd * n_pred
    max_reach_sq = max_reach * max_reach

    my_tti = ctx.my_tti
    my_ix = ctx.my_ix
    my_iy = ctx.my_iy
    end_x = xs[n_pred]
    end_y = ys[n_pred]
    for i in range(cfg.team_size):
        p = my[i]
        dx0 = bx - p.x
        dy0 = by - p.y
        dsq0 = dx0 * dx0 + dy0 * dy0
        if dsq0 <= _MAX_KICK_DIST_SQ:
            my_tti[i] = 0
            my_ix[i] = bx
            my_iy[i] = by
        elif dsq0 > max_reach_sq:
            my_tti[i] = 999
            my_ix[i] = end_x
            my_iy[i] = end_y
        else:
            base_acc = _SPRINT_ACCELS[i] if p.stamina > 0.25 else _CRUISE_ACCELS[i]
            eff_acc = base_acc * (_MIN_FAT_ACCEL + (1.0 - _MIN_FAT_ACCEL) * p.stamina_ratio)
            t, ix, iy = _fast_traj_tti(p.x, p.y, p.vx, p.vy, xs, ys, n_pred, eff_acc, step=2)
            my_tti[i] = t
            my_ix[i] = ix
            my_iy[i] = iy

    elapsed_ms = cfg.batch_elapsed_ms()
    low_budget = elapsed_ms > 4.2

    best_opp_tti = 999
    min_opp_ball_d = 999.0
    opp_ahead_d = 999.0
    for op in opps:
        dx = op.x - bx
        dy = op.y - by
        dsq = dx * dx + dy * dy
        if dsq <= _MAX_KICK_DIST_SQ:
            best_opp_tti = 0
        elif not low_budget and dsq <= max_reach_sq:
            ot = _fast_opp_tti(op.x, op.y, op.vx, op.vy, xs, ys, n_pred)
            if ot < best_opp_tti:
                best_opp_tti = ot
        if dsq < 67600.0:  # < 260u
            d = math.sqrt(dsq)
            if d < min_opp_ball_d:
                min_opp_ball_d = d
            if dx > -10.0 and -95.0 < dy < 95.0 and d < opp_ahead_d:
                opp_ahead_d = d

    best_car = -1
    best_car_score = 1e9
    best_my_outfield_tti = 999
    for i in range(1, cfg.team_size):
        if ctx.est_offside[i]:
            continue
        t = my_tti[i]
        if t < best_my_outfield_tti:
            best_my_outfield_tti = t
        sc = float(t) if t < 999 else 55.0 + _hypot(my[i].x - bx, my[i].y - by) * 0.08
        if i == ctx.carrier_slot:
            sc -= 3.5
        if my[i].x < bx + 12.0:
            sc -= 2.0
        if (i == 2 or i == 3) and bx > -200.0:
            sc += 5.0
        elif i <= 4 and bx < -550.0 and my[i].x < bx:
            sc -= 5.0
        if sc < best_car_score:
            best_car_score = sc
            best_car = i
    if best_car < 0:
        best_car = 6
    ctx.carrier_slot = best_car

    if bx < -180.0:
        we_have_control = (
            best_my_outfield_tti <= best_opp_tti and not (bvx < -1.8 and best_opp_tti <= 8)
        ) or state.is_our_kickoff
    else:
        we_have_control = (best_my_outfield_tti <= best_opp_tti + 2) or state.is_our_kickoff
    if abs(by) > 95.0:
        ctx.wing_side = 1 if by > 0.0 else -1
    side = float(ctx.wing_side)

    press2_slot = -1
    blocker_slot = -1
    if not we_have_control:
        if bx < -320.0:
            # Top-of-box shot-blocker: closest goal-side defender/midfielder steps up to smother shooter!
            best_bd = 320.0
            for i in (6, 2, 3, 1, 4, 5, 7):
                if i == best_car or ctx.est_offside[i]:
                    continue
                if my[i].x > bx + 35.0:
                    continue
                d = _hypot(my[i].x - bx, my[i].y - by)
                if d < best_bd:
                    best_bd = d
                    blocker_slot = i
        elif bx < 520.0:
            best_p2d = 300.0
            for i in (5, 6, 7, 8, 9, 10):
                if i == best_car or ctx.est_offside[i]:
                    continue
                d = _hypot(my[i].x - bx, my[i].y - by)
                if d < best_p2d:
                    best_p2d = d
                    press2_slot = i

    # ==================== 1. GOALKEEPER (SLOT 0) ====================
    gk = my[0]
    gk_stam = gk.stamina
    gk_threat = (bx < -520.0) or (bvx < -3.5 and bx < 100.0)
    if sdk.can_kick(gk.x, gk.y, bx, by, kick_cooldown=gk.kick_cooldown):
        sc_p, _, _, _, ptier, pcrv = _best_pass_target(
            0, my, opps, bx, by, offside_line, ctx.next_touch_exempt, ctx.est_offside, pw, ph
        )
        if sc_p > 22.0 and min_opp_ball_d > 70.0:
            inputs[0] = _TIER_BITS[ptier]
            curves[0] = pcrv
        else:
            inputs[0] = sdk.KICK_BITS_POWER
    else:
        goal_cross = False
        cross_y = by
        for t in range(1, n_pred + 1):
            if xs[t] <= -pw + 18.0:
                goal_cross = abs(ys[t]) <= gh + 40.0
                cross_y = ys[t]
                break
        gk_tti = my_tti[0]
        safe_sweep = (bx < -680.0 and gk_tti <= best_opp_tti and gk_tti < 34) or (goal_cross and gk_tti < 42)
        if safe_sweep:
            tx = _clamp(my_ix[0] - 14.0, -pw - 10.0, -780.0)
            ty = _clamp(my_iy[0], -ph + 40.0, ph - 40.0)
            sprint_gk = gk_stam > (0.08 if goal_cross else 0.14) and (goal_cross or gk_tti + 4 >= best_opp_tti)
            inputs[0] = _steer(gk.x, gk.y, gk.vx, gk.vy, tx, ty, tvx=bvx * 0.5, tvy=bvy * 0.5, sprint=sprint_gk)
        elif bx < -930.0 and abs(by) <= gh + 55.0 and not goal_cross:
            tx = _clamp(bx - 20.0, -1172.0, -1085.0)
            ty = _clamp(by * 0.88, -(gh - 20.0), gh - 20.0)
            sprint_gk = gk_stam > 0.12 and _hypot(tx - gk.x, ty - gk.y) > 22.0
            inputs[0] = _steer(gk.x, gk.y, gk.vx, gk.vy, tx, ty, deadband=5.0, sprint=sprint_gk)
        else:
            if bx > 250.0 and bvx > -1.0:
                tx = _clamp(-1040.0 + (bx - 250.0) * 0.25, -1040.0, -820.0)
                ty = _clamp(by * 0.14, -(gh - 40.0), gh - 40.0)
            else:
                dist_goal = bx + pw
                if dist_goal < 110.0:
                    dist_goal = 110.0
                tx = _clamp(-pw + 20.0 + min(34.0, dist_goal * 0.055), -1180.0, -1125.0)
                shade_k = (tx + pw + 18.0) / max(bx + pw + 18.0, 55.0)
                if bx < -650.0 and shade_k < 0.36:
                    shade_k = 0.36
                bisector_y = by * shade_k
                raw_y = cross_y if (bvx < -3.0 and bx < -400.0) else bisector_y
                ty = _clamp(raw_y, -(gh - 28.0), gh - 28.0)
            sprint_gk = (goal_cross and gk_stam > 0.08) or (
                gk_threat and gk_stam > 0.20 and _hypot(tx - gk.x, ty - gk.y) > 45.0
            )
            inputs[0] = _steer(gk.x, gk.y, gk.vx, gk.vy, tx, ty, deadband=8.0, sprint=sprint_gk)

    # ==================== 2. BALL CARRIER ====================
    cp = my[best_car]
    opp_near_ball = min_opp_ball_d < 98.0
    if sdk.can_kick(cp.x, cp.y, bx, by, kick_cooldown=cp.kick_cooldown):
        if state.is_our_kickoff:
            if cp.x < bx - 6.0:
                inputs[best_car] = sdk.KICK_BITS_MEDIUM
            else:
                inputs[best_car] = _steer_behind_ball(cp, bx, by, bvx, bvy, 0.86, 0.51, sprint=False, offset=16.0)
        else:
            best_shot_sc = -999.0
            s_tier = _TIER_PWR
            s_curve = 0
            s_adx = 1.0
            s_ady = 0.0
            in_shoot_zone = bx > 620.0 or (bx > 540.0 and opp_max1 < pw - 62.0) or (bx > 200.0 and opp_max1 < pw - 165.0)
            if in_shoot_zone:
                best_shot_sc, s_tier, s_curve, s_adx, s_ady = _eval_shot(
                    cp, best_car, bx, by, bvx, bvy, ball.omega, pw, ph, gh, opps, opp_gk_y, elapsed_ms
                )

            if best_shot_sc > 62.0:
                inputs[best_car] = _TIER_BITS[s_tier]
                curves[best_car] = s_curve
            else:
                if not low_budget:
                    p_sc, p_tgt, p_tx, p_ty, p_tier, p_curve = _best_pass_target(
                        best_car, my, opps, bx, by, offside_line, ctx.next_touch_exempt, ctx.est_offside, pw, ph
                    )
                else:
                    p_sc, p_tgt, p_tx, p_ty, p_tier, p_curve = -999.0, -1, bx + 200.0, 0.0, _TIER_MED, 0

                kdx = bx - cp.x
                kdy = by - cp.y
                kd = _hypot(kdx, kdy)
                kux = kdx / kd if kd > 1e-6 else 1.0
                kuy = kdy / kd if kd > 1e-6 else 0.0

                # Pass threshold: panic recycle only when <64u, progressive triangle circulation otherwise
                pass_thresh = 8.0 if min_opp_ball_d < 64.0 else (18.0 if opp_near_ball else (24.0 if bx > 680.0 else 30.0))

                if best_shot_sc > (24.0 if bx > 680.0 else 30.0):
                    inputs[best_car] = _TIER_BITS[s_tier]
                    curves[best_car] = s_curve
                elif p_sc > pass_thresh:
                    pdx = p_tx - bx
                    pdy = p_ty - by
                    p_norm = _hypot(pdx, pdy)
                    pux = pdx / p_norm if p_norm > 1e-6 else 1.0
                    puy = pdy / p_norm if p_norm > 1e-6 else 0.0
                    align = kux * pux + kuy * puy
                    if align >= (0.62 if (opp_near_ball or best_opp_tti <= 14) else 0.78):
                        inputs[best_car] = _TIER_BITS[p_tier]
                        curves[best_car] = p_curve
                    else:
                        inputs[best_car] = _steer_behind_ball(
                            cp, bx, by, bvx, bvy, pux, puy, sprint=(cp.stamina > 0.25 and opp_near_ball)
                        )
                elif bx > 700.0 and -360.0 < by < 360.0 and min_opp_ball_d > 135.0:
                    inputs[best_car] = _steer_behind_ball(
                        cp, bx, by, bvx, bvy, s_adx, s_ady, sprint=(cp.stamina > 0.35), offset=18.0
                    )
                else:
                    carry_tx = min(pw - 60.0, bx + 280.0)
                    carry_ty = _clamp(by * 0.65, -ph + 150.0, ph - 150.0)
                    if bx > 850.0:
                        carry_tx = pw + 10.0
                        carry_ty = _clamp(by * 0.35, -gh + 35.0, gh - 35.0)
                    cdx = carry_tx - bx
                    cdy = carry_ty - by
                    cd = _hypot(cdx, cdy)
                    cux = cdx / cd if cd > 1e-6 else 1.0
                    cuy = cdy / cd if cd > 1e-6 else 0.0
                    align = kux * cux + kuy * cuy

                    if bx < -400.0 and opp_near_ball and kux > 0.35 and abs(kuy) < 0.85:
                        inputs[best_car] = sdk.KICK_BITS_POWER
                    elif align >= 0.80 and (opp_near_ball or cp.speed < 2.65) and b_spd < 4.2:
                        inputs[best_car] = (
                            sdk.KICK_BITS_MEDIUM
                            if (bx < 820.0 and opp_ahead_d > 190.0 and cp.stamina > 0.35)
                            else sdk.KICK_BITS_SOFT
                        )
                    else:
                        inputs[best_car] = _steer_behind_ball(
                            cp, bx, by, bvx, bvy, cux, cuy, sprint=(cp.stamina > 0.30 and opp_near_ball)
                        )
    else:
        ix, iy = my_ix[best_car], my_iy[best_car]
        race_close = my_tti[best_car] >= best_opp_tti - 5
        urgent_def = (not we_have_control) and bx < -150.0
        sprint_car = (cp.stamina > (0.18 if (bx < -350.0 or bx > 650.0) else 0.28)) and (
            race_close or urgent_def or (bx > 350.0 and we_have_control and min_opp_ball_d < 190.0)
        )
        if state.is_our_kickoff:
            inputs[best_car] = _steer_behind_ball(
                cp, ix, iy, bvx, bvy, 0.86, 0.51, sprint=sprint_car, offset=16.0
            )
        elif (not we_have_control) and bx < -200.0:
            if cp.x < ix - 6.0:
                inputs[best_car] = _steer(
                    cp.x, cp.y, cp.vx, cp.vy, ix - 4.0, iy,
                    tvx=bvx * 0.7, tvy=bvy * 0.7, deadband=1.5, sprint=sprint_car,
                )
            else:
                inputs[best_car] = _steer(
                    cp.x, cp.y, cp.vx, cp.vy, ix - 26.0, _clamp(iy * 0.88, -ph + 40.0, ph - 40.0),
                    tvx=bvx * 0.65, tvy=bvy * 0.65, deadband=2.0, sprint=sprint_car,
                )
        else:
            g_dx = (pw - 40.0) - ix
            g_dy = _clamp(-iy * 0.35, -160.0, 160.0) - iy
            gd = _hypot(g_dx, g_dy)
            aim_x = g_dx / gd if gd > 1e-6 else 1.0
            aim_y = g_dy / gd if gd > 1e-6 else 0.0
            inputs[best_car] = _steer_behind_ball(
                cp, ix, iy, bvx, bvy, aim_x, aim_y, sprint=sprint_car, offset=16.0
            )

    # ==================== 3. OFF-BALL FORMATION & OFFSIDE TRAP ====================
    if we_have_control:
        def_line_x = _clamp(bx - 410.0, -880.0, -40.0)
    else:
        if bx < -720.0:
            def_line_x = _clamp(bx - 130.0, -1065.0, -750.0)
        else:
            pressured = min_opp_ball_d < 135.0 or bvx > -1.0 or my_tti[best_car] <= 12
            drop_offset = 195.0 if pressured else 325.0
            def_line_x = _clamp(bx - drop_offset, -1015.0, -60.0)

    low_box_def = (not we_have_control) and (bx < -450.0)
    y_shift = _clamp(by * (0.50 if low_box_def else 0.38), -225.0, 225.0)

    for i in range(1, cfg.team_size):
        if i == best_car:
            continue
        p = my[i]

        if ctx.est_offside[i]:
            safe_x = _clamp(offside_line - 35.0, -900.0, offside_line - 25.0)
            inputs[i] = _steer(
                p.x, p.y, p.vx, p.vy, safe_x, p.y,
                sprint=(_hypot(p.x - bx, p.y - by) < 90.0 and p.stamina > 0.15),
            )
            continue

        tx = p.x
        ty = p.y
        deadband = 16.0
        want_sprint = False

        if we_have_control:
            if i == 1:
                if side < 0:
                    tx, ty = _clamp(bx + 80.0, -400.0, 800.0), -445.0
                else:
                    tx, ty = def_line_x + 35.0, _clamp(y_shift - 205.0, -440.0, -80.0)
            elif i == 4:
                if side > 0:
                    tx, ty = _clamp(bx + 80.0, -400.0, 800.0), 445.0
                else:
                    tx, ty = def_line_x + 35.0, _clamp(y_shift + 205.0, 80.0, 440.0)
            elif i == 2:
                tx, ty = def_line_x, _clamp(y_shift - 110.0, -300.0, -30.0)
            elif i == 3:
                tx, ty = def_line_x, _clamp(y_shift + 110.0, 30.0, 300.0)
            elif i == 6:
                tx = _clamp(bx - 180.0, -560.0, 480.0)
                ty = _clamp(by * 0.35, -180.0, 180.0)
            elif i == 5:
                if side < 0:
                    tx, ty = _clamp(bx + 115.0, -240.0, 950.0), -190.0
                else:
                    tx, ty = _clamp(bx + 175.0, -140.0, 1020.0), -120.0
            elif i == 7:
                if side > 0:
                    tx, ty = _clamp(bx + 115.0, -240.0, 950.0), 190.0
                else:
                    tx, ty = _clamp(bx + 175.0, -140.0, 1020.0), 120.0
            elif i == 8:
                if bx > 680.0 and side > 0:
                    tx, ty = min(bx - 8.0, 1095.0), -102.0
                elif bx > 680.0:
                    tx, ty = min(bx - 10.0, 1085.0), -130.0
                else:
                    tx, ty = _clamp(bx + 340.0, -40.0, 1080.0), -430.0
            elif i == 10:
                if bx > 680.0 and side < 0:
                    tx, ty = min(bx - 8.0, 1095.0), 102.0
                elif bx > 680.0:
                    tx, ty = min(bx - 10.0, 1085.0), 130.0
                else:
                    tx, ty = _clamp(bx + 340.0, -40.0, 1080.0), 430.0
            else:
                if bx > 720.0 and abs(by) > 135.0:
                    tx = min(bx - 8.0, 1085.0)
                    ty = side * 35.0
                else:
                    tx = _clamp(bx + 370.0, 80.0, 1120.0)
                    ty = _clamp(-by * 0.25, -125.0, 125.0)

            if not ctx.next_touch_exempt:
                onside_cap = offside_line - (20.0 + (p.vx * 5.0 if p.vx > 0.0 else 0.0))
                if tx > onside_cap:
                    tx = onside_cap

            if i >= 8 and bx > -80.0 and bvx > 1.0 and p.stamina > 0.30 and (tx - p.x) > 100.0:
                want_sprint = True
        else:
            if i == blocker_slot:
                # Step up into the shooting corridor to smother Zone-14 / edge-of-box shots!
                tx = _clamp(bx - 42.0, -1120.0, -260.0)
                ty = _clamp(by * 0.90, -450.0, 450.0)
                deadband = 6.0
                want_sprint = p.stamina > 0.14 and _hypot(tx - p.x, ty - p.y) > 45.0
            elif i == press2_slot and opp_outlet_x < 1e8:
                tx = bx * 0.62 + opp_outlet_x * 0.38
                ty = by * 0.62 + opp_outlet_y * 0.38
                deadband = 12.0
                want_sprint = bx < 220.0 and p.stamina > 0.45 and _hypot(tx - p.x, ty - p.y) > 95.0
            else:
                mid_line_x = _clamp(def_line_x + 200.0, -760.0, 260.0)
                fb_y = 210.0 if low_box_def else 300.0
                cb_y = 66.0 if low_box_def else 100.0
                if i == 1:
                    tx, ty = def_line_x, _clamp(y_shift - fb_y, -510.0, -120.0)
                elif i == 2:
                    tx, ty = def_line_x, _clamp(y_shift - cb_y, -290.0, -25.0)
                elif i == 3:
                    tx, ty = def_line_x, _clamp(y_shift + cb_y, 25.0, 290.0)
                elif i == 4:
                    tx, ty = def_line_x, _clamp(y_shift + fb_y, 120.0, 510.0)
                elif i == 8:
                    tx, ty = mid_line_x, _clamp(y_shift - 365.0, -525.0, -185.0)
                elif i == 5:
                    tx, ty = mid_line_x, _clamp(y_shift - 180.0, -355.0, -55.0)
                elif i == 6:
                    tx = _clamp(def_line_x + 125.0, -840.0, 170.0)
                    ty = _clamp(y_shift * 0.82, -175.0, 175.0)
                elif i == 7:
                    tx, ty = mid_line_x, _clamp(y_shift + 180.0, 55.0, 355.0)
                elif i == 10:
                    tx, ty = mid_line_x, _clamp(y_shift + 365.0, 185.0, 525.0)
                else:
                    tx = _clamp(bx + 160.0, -240.0, 440.0)
                    ty = _clamp(by * 0.25, -145.0, 145.0)
                    deadband = 20.0

                if i <= 7 and bx < 120.0 and (p.x - tx) > 55.0 and p.stamina > (0.16 if bx < -450.0 else 0.28):
                    want_sprint = True

        tx = _clamp(tx, -pw + 35.0, pw - 35.0)
        ty = _clamp(ty, -ph + 40.0, ph - 40.0)
        inputs[i] = _steer(p.x, p.y, p.vx, p.vy, tx, ty, deadband=deadband, sprint=want_sprint)

    return inputs, curves


if __name__ == "__main__":
    sdk.run_bot(TEAM_NAME, ROSTER, step_fn, init_fn=init_fn, reset_fn=reset_fn)
