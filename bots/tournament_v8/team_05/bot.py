"""Atletico Meridiano — Tournament v8 11v11 Full Outdoor Soccer Bot (team_05, Window 3).

Tactical Identity:
  - Dynamic 4-3-3 <-> 3-2-4-1 Positional Play & Zonal Counter-Press
  - Long-Horizon Sweeper-Keeper (slot 0: 64-tick curved-shot predictor, goal-line crossing save,
    deep outside-shot set position, boosted sprint agility, and Goal Kick play)
  - Stamina-Preserving Back-4 (compact central shot-corridor screening, threat-tracked depth, Rest Defense)
  - Midfield Triangle Relays (slots 5, 6, 7) + persistent final-third edge-of-box cutback support
  - FIFA Law 11 Offside-disciplined Front 3 (slots 8, 9, 10) + Magnus curve-arc shot solver
  - Stall-proof Set-Piece Playbook with barrier-clear taker selection
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "sdk"))
import haxball_sdk as sdk

TEAM_NAME = "Atletico Meridiano"

# 11-player zero-sum 6-stat roster (Window 3: ONLY slot 0 modified vs Window 2):
#   0: GK   1: LB   2: LCB   3: RCB   4: RB
#   5: LCM  6: CDM  7: RCM   8: LW    9: ST  10: RW
ROSTER: list[dict[str, float]] = [
    # 0: Sweeper-Cannon GK (Window 3: boosted sprint/cruise for lateral reach on long curlers)
    {"cruise": 0.85, "sprint": 0.55, "kick": 0.85, "stamina": -1.00, "regen": -0.25, "finesse": -1.00},
    # 1: LB Wingback
    {"cruise": 0.45, "sprint": 0.20, "kick": -0.20, "stamina": 0.20, "regen": 0.25, "finesse": -0.90},
    # 2: LCB High-Line Stopper
    {"cruise": 0.55, "sprint": 0.30, "kick": 0.45, "stamina": -0.60, "regen": 0.20, "finesse": -0.90},
    # 3: RCB High-Line Stopper
    {"cruise": 0.55, "sprint": 0.30, "kick": 0.45, "stamina": -0.60, "regen": 0.20, "finesse": -0.90},
    # 4: RB Wingback
    {"cruise": 0.45, "sprint": 0.20, "kick": -0.20, "stamina": 0.20, "regen": 0.25, "finesse": -0.90},
    # 5: LCM Half-Space Engine
    {"cruise": 0.45, "sprint": 0.25, "kick": 0.20, "stamina": 0.00, "regen": 0.10, "finesse": -1.00},
    # 6: CDM Deep-Lying Metronome
    {"cruise": 0.45, "sprint": 0.10, "kick": 0.35, "stamina": -0.20, "regen": 0.20, "finesse": -0.90},
    # 7: RCM Half-Space Engine
    {"cruise": 0.45, "sprint": 0.25, "kick": 0.20, "stamina": 0.00, "regen": 0.10, "finesse": -1.00},
    # 8: LW Inverted Curve Winger
    {"cruise": 0.45, "sprint": 0.35, "kick": 0.40, "stamina": -0.90, "regen": -0.90, "finesse": 0.60},
    # 9: ST Shoulder Poacher
    {"cruise": 0.45, "sprint": 0.40, "kick": 0.80, "stamina": -1.00, "regen": -1.00, "finesse": 0.35},
    # 10: RW Inverted Curve Winger
    {"cruise": 0.45, "sprint": 0.35, "kick": 0.40, "stamina": -0.90, "regen": -0.90, "finesse": 0.60},
]

sdk.validate_roster(ROSTER, team_size=11)


class MatchMem:
    __slots__ = (
        "prev_phase",
        "prev_bx",
        "prev_by",
        "prev_bvx",
        "prev_bvy",
        "flagged",
        "no_offside_restart",
        "set_piece_ticks",
        "set_piece_taker",
        "last_touch_mine",
        "inputs",
        "curves",
    )

    def __init__(self, team_size: int) -> None:
        self.prev_phase: int = sdk.PHASE_PLAYING
        self.prev_bx: float = 0.0
        self.prev_by: float = 0.0
        self.prev_bvx: float = 0.0
        self.prev_bvy: float = 0.0
        self.flagged: list[bool] = [False] * team_size
        self.no_offside_restart: bool = False
        self.set_piece_ticks: int = 0
        self.set_piece_taker: int = -1
        self.last_touch_mine: bool = True
        self.inputs: list[int] = [0] * team_size
        self.curves: list[int] = [0] * team_size

    def reset(self, team_size: int) -> None:
        self.prev_phase = sdk.PHASE_PLAYING
        self.prev_bx = 0.0
        self.prev_by = 0.0
        self.prev_bvx = 0.0
        self.prev_bvy = 0.0
        for i in range(team_size):
            self.flagged[i] = False
            self.inputs[i] = 0
            self.curves[i] = 0
        self.no_offside_restart = False
        self.set_piece_ticks = 0
        self.set_piece_taker = -1
        self.last_touch_mine = True


_PRED: sdk.BallPredictor | None = None
_MEM: dict[int, MatchMem] = {}

_KICK_BITS_BY_TIER = (
    sdk.KICK_BITS_STANDARD,
    sdk.KICK_BITS_SOFT,
    sdk.KICK_BITS_MEDIUM,
    sdk.KICK_BITS_POWER,
)


def init_fn(cfg: sdk.InitConfig) -> None:
    global _PRED
    _PRED = sdk.BallPredictor(cfg, max_ticks=64)
    _MEM.clear()


def reset_fn(match_ids: list[int], cfg: sdk.InitConfig) -> None:
    for mid in match_ids:
        mem = _MEM.get(mid)
        if mem is not None:
            mem.reset(cfg.team_size)


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _second_last_x(players: list[sdk.PlayerView]) -> float:
    m1 = -1e9
    m2 = -1e9
    for p in players:
        x = p.x
        if x >= m1:
            m2 = m1
            m1 = x
        elif x > m2:
            m2 = x
    return m2 if len(players) >= 2 else m1


def _trace_outdoor_shot_with_opps(
    bx: float,
    by: float,
    vx: float,
    vy: float,
    omega: float,
    opp: list[sdk.PlayerView],
    cfg: sdk.InitConfig,
    *,
    stride: int = 5,
    max_ticks: int = 70,
) -> tuple[bool, float, float, int, float]:
    """Zero-alloc outdoor Magnus shot tracer (NO wall bounces) with deferred arc clearance."""
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    r = sdk.BALL_RADIUS
    goal_x = pw + r
    side_lim = ph + r
    mouth_lim = gh - r - 3.0
    curve_on = cfg.curve_shots_enabled and omega != 0.0
    mag_c = cfg.magnus_coef * stride
    damp_s = sdk.BALL_DAMPING ** stride
    spin_damp_s = cfg.spin_damping ** stride

    x0, y0 = bx, by
    vx0, vy0, om0 = vx, vy, omega
    x = bx
    y = by
    t = 0
    steps = max_ticks // stride
    hit = False
    hx = goal_x
    hy = 0.0
    ht = t
    for _ in range(steps):
        px = x
        py = y
        if curve_on and omega != 0.0:
            k = mag_c * omega
            nvx = vx - k * vy
            nvy = vy + k * vx
            vx = nvx
            vy = nvy
        x += vx * stride
        y += vy * stride
        t += stride

        if y < -side_lim or y > side_lim:
            return False, x, y, t, 1e9
        if x >= goal_x and x > px:
            frac = (goal_x - px) / (x - px)
            cy = py + (y - py) * frac
            ct = t - stride + int(round(frac * stride))
            if -mouth_lim <= cy <= mouth_lim:
                hit = True
                hx = goal_x
                hy = cy
                ht = max(1, ct)
                break
            return False, goal_x, cy, max(1, ct), 1e9
        if x < -goal_x:
            return False, x, y, t, 1e9

        vx *= damp_s
        vy *= damp_s
        if curve_on:
            omega *= spin_damp_s
            if -1e-5 < omega < 1e-5:
                omega = 0.0
        if vx * vx + vy * vy < 0.09:
            return False, x, y, t, 1e9

    if not hit:
        return False, x, y, t, 1e9

    min_clr_sq = 1e18
    bx_min = x0 - 25.0
    x, y, vx, vy, omega = x0, y0, vx0, vy0, om0
    n_check = max(1, (ht + stride - 1) // stride)
    for _ in range(n_check):
        px = x
        if curve_on and omega != 0.0:
            k = mag_c * omega
            nvx = vx - k * vy
            nvy = vy + k * vx
            vx = nvx
            vy = nvy
        x += vx * stride
        y += vy * stride
        px_lo = px - 32.0
        x_hi = x + 32.0
        for op in opp:
            ox = op.x
            if ox < bx_min or ox < px_lo or ox > x_hi:
                continue
            oy = op.y
            if oy < -320.0 or oy > 320.0:
                continue
            dsq = (ox - x) * (ox - x) + (oy - y) * (oy - y)
            if dsq < min_clr_sq:
                min_clr_sq = dsq
        vx *= damp_s
        vy *= damp_s
        if curve_on:
            omega *= spin_damp_s
    min_clr = (math.sqrt(min_clr_sq) - 23.0) if min_clr_sq < 1e17 else 1e9
    return True, hx, hy, ht, min_clr


def _update_offside_memory(
    mem: MatchMem,
    state: sdk.CanonicalState,
    second_last_opp_x: float,
) -> None:
    phase = state.phase
    my_p = state.my_players
    opp_p = state.opp_players
    n = len(my_p)
    b = state.ball

    if phase != sdk.PHASE_PLAYING:
        for i in range(n):
            mem.flagged[i] = False
        if phase in (sdk.PHASE_SET_PIECE_RED, sdk.PHASE_SET_PIECE_BLUE):
            if mem.prev_phase != phase:
                mem.set_piece_ticks = 0
                mem.set_piece_taker = -1
            mem.set_piece_ticks += 1
            mem.no_offside_restart = state.set_piece_kind in (
                sdk.SET_PIECE_THROW_IN,
                sdk.SET_PIECE_CORNER_KICK,
                sdk.SET_PIECE_GOAL_KICK,
            )
        else:
            mem.set_piece_ticks = 0
            mem.set_piece_taker = -1
            mem.no_offside_restart = False
        mem.prev_phase = phase
        mem.prev_bx = b.x
        mem.prev_by = b.y
        mem.prev_bvx = b.vx
        mem.prev_bvy = b.vy
        return

    just_restarted = mem.prev_phase != sdk.PHASE_PLAYING
    dvx = b.vx - mem.prev_bvx * sdk.BALL_DAMPING
    dvy = b.vy - mem.prev_bvy * sdk.BALL_DAMPING
    vel_jump_sq = dvx * dvx + dvy * dvy

    kicker_mine = -1
    kicker_opp = False
    best_d_sq = 1024.0

    for i in range(n):
        p = my_p[i]
        if p.kick_cooldown == 11:
            dx = b.x - p.x
            dy = b.y - p.y
            dsq = dx * dx + dy * dy
            if dsq < best_d_sq:
                best_d_sq = dsq
                kicker_mine = i
    if kicker_mine < 0 and vel_jump_sq > 0.25:
        for i in range(n):
            p = my_p[i]
            dx = b.x - p.x
            dy = b.y - p.y
            dsq = dx * dx + dy * dy
            if dsq < 784.0 and dsq < best_d_sq:
                best_d_sq = dsq
                kicker_mine = i

    for op in opp_p:
        dx = b.x - op.x
        dy = b.y - op.y
        dsq = dx * dx + dy * dy
        if (op.kick_cooldown == 11 and dsq < 1024.0) or (vel_jump_sq > 0.25 and dsq < 784.0):
            kicker_opp = True
            break

    if kicker_opp:
        for i in range(n):
            mem.flagged[i] = False
        mem.last_touch_mine = False
        mem.no_offside_restart = False
    elif kicker_mine >= 0:
        mem.last_touch_mine = True
        if mem.no_offside_restart:
            mem.no_offside_restart = False
            for i in range(n):
                mem.flagged[i] = False
        else:
            line = max(0.0, mem.prev_bx, second_last_opp_x)
            for i in range(n):
                if i != kicker_mine and not mem.flagged[i]:
                    mem.flagged[i] = my_p[i].x > line - 3.0
                elif i == kicker_mine:
                    mem.flagged[i] = False
    elif just_restarted and mem.no_offside_restart:
        for i in range(n):
            mem.flagged[i] = False

    mem.set_piece_ticks = 0
    mem.set_piece_taker = -1
    mem.prev_phase = phase
    mem.prev_bx = b.x
    mem.prev_by = b.y
    mem.prev_bvx = b.vx
    mem.prev_bvy = b.vy


def _approach_point(
    bx: float, by: float, bvx: float, bvy: float, tx: float, ty: float, offset: float = 19.0
) -> tuple[float, float]:
    dx = tx - bx
    dy = ty - by
    d = math.hypot(dx, dy)
    if d < 1e-6:
        return bx - offset, by
    inv = 1.0 / d
    return bx + bvx * 1.5 - dx * inv * offset, by + bvy * 1.5 - dy * inv * offset


def _orbit_steer(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    bx: float,
    by: float,
    ax: float,
    ay: float,
    sprint: bool,
    *,
    contested: bool = False,
    set_piece: bool = False,
) -> int:
    ab_x = ax - bx
    ab_y = ay - by
    pb_x = px - bx
    pb_y = py - by
    arrive_r = 0.25 if set_piece else 2.0
    if ab_x * pb_x + ab_y * pb_y < 0.0:
        d_pb_sq = pb_x * pb_x + pb_y * pb_y
        thresh_sq = 4900.0 if set_piece else (900.0 if contested else 2025.0)
        if d_pb_sq < thresh_sq:
            cross = ab_x * pb_y - ab_y * pb_x
            sign = 1.0 if cross >= 0.0 else -1.0
            ab_len = max(1e-6, math.hypot(ab_x, ab_y))
            r_orb = 50.0 if set_piece else (28.0 if contested else 38.0)
            fwd_shift = 18.0 if set_piece else 4.0
            tx = bx - ab_y / ab_len * r_orb * sign + ab_x / ab_len * fwd_shift
            ty = by + ab_x / ab_len * r_orb * sign + ab_y / ab_len * fwd_shift
            return sdk.steer_to_point(px, py, pvx, pvy, tx, ty, arrive_radius=arrive_r, sprint=sprint)
    return sdk.steer_to_point(px, py, pvx, pvy, ax, ay, arrive_radius=arrive_r, sprint=sprint)


def _best_pass_target(
    passer: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    offside_line: float,
    *,
    allow_offside: bool = False,
    min_x_gain: float = -60.0,
    max_y_abs: float | None = None,
) -> tuple[int, float, float, float]:
    b = state.ball
    bx, by = b.x, b.y
    opp = state.opp_players
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    y_lim = (ph - 65.0) if max_y_abs is None else max_y_abs
    best_idx = -1
    best_tx = pw
    best_ty = 0.0
    best_score = -1e9

    for j, tm in enumerate(state.my_players):
        if j == passer.slot or j == 0:
            continue
        if not allow_offside and tm.x > offside_line - 10.0:
            continue
        tx = _clamp(tm.x + tm.vx * 8.0 + 26.0, -pw + 70.0, pw - 50.0)
        ty = _clamp(tm.y + tm.vy * 8.0, -y_lim, y_lim)
        dist = math.hypot(tx - bx, ty - by)
        if dist < 95.0 or dist > 990.0:
            continue
        if tx - bx < min_x_gain:
            continue
        clr = sdk.lane_min_clearance(bx, by, tx, ty, opp, radius=20.0, pad=50.0)
        if clr < 8.0:
            continue
        min_opp_sq = 1e9
        for op in opp:
            dxo = op.x - tx
            dyo = op.y - ty
            dsq = dxo * dxo + dyo * dyo
            if dsq < min_opp_sq:
                min_opp_sq = dsq
        if min_opp_sq < 2200.0:
            continue
        min_opp_r = math.sqrt(min_opp_sq)
        score = (tx - bx) * 0.78 + min(clr, 95.0) * 1.15 + min(min_opp_r, 200.0) * 0.60 - abs(dist - 380.0) * 0.08
        if abs(ty - by) > 220.0 and min_opp_r > 130.0:
            score += 75.0
        if tx > 600.0 and abs(ty) < 340.0:
            score += 110.0
        if score > best_score:
            best_score = score
            best_idx = j
            best_tx = tx
            best_ty = ty

    return best_idx, best_tx, best_ty, best_score


def _evaluate_carrier_kick(
    p: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    offside_line: float,
    opp_near: float,
    *,
    low_budget: bool = False,
) -> tuple[int | None, int, float, float]:
    b = state.ball
    bx, by = b.x, b.y
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    opp = state.opp_players
    attrs = cfg.my_attrs[p.slot]

    dx = bx - p.x
    dy = by - p.y
    d = math.hypot(dx, dy)
    if d < 1e-6:
        dir_x, dir_y = 1.0, 0.0
    else:
        dir_x, dir_y = dx / d, dy / d

    # 1. Direct shot check with true curved-arc clearance against opponents (prefer corners away from GK!)
    if bx > 460.0 and dir_x > 0.20 and not low_budget:
        shot_tier = sdk.KICK_TIER_POWER if p.stamina_ratio > 0.24 else sdk.KICK_TIER_STANDARD
        if cfg.curve_shots_enabled and p.stamina_ratio > 0.26 and bx > 560.0:
            curve_candidates = (0, -70, 70, -100, 100) if bx > 680.0 else (0, -85, 85)
        else:
            curve_candidates = (0,)
        gk_y = opp[0].y if opp else 0.0
        best_shot: tuple[int, int] | None = None
        best_shot_score = -1e9
        for crv in curve_candidates:
            nvx, nvy, nom, _ = sdk.compute_kick_velocity(
                p.x, p.y, bx, by, b.vx, b.vy, b.omega,
                tier=shot_tier, curve=crv, stamina=p.stamina, attrs=attrs,
                stamina_enabled=cfg.stamina_enabled,
                variable_kick_enabled=cfg.variable_kick_enabled,
                curve_shots_enabled=cfg.curve_shots_enabled,
            )
            hit, hx, hy, ht, arc_clr = _trace_outdoor_shot_with_opps(
                bx, by, nvx, nvy, nom, opp, cfg, stride=5, max_ticks=70,
            )
            if hit:
                if arc_clr > -6.0 or ht < 28 or opp_near < 62.0 or bx > 800.0:
                    sc = min(arc_clr, 80.0) * 2.0 + abs(hy - gk_y) * 0.55 + abs(hy) * 0.25 - ht * 1.0 + (18.0 if crv != 0 else 0.0)
                    if sc > best_shot_score:
                        best_shot_score = sc
                        best_shot = (shot_tier, crv)
        if best_shot is not None:
            return best_shot[0], best_shot[1], pw + 10.0, 0.0

    in_finish_zone = bx > 780.0 and abs(by) < 210.0

    # 2. Pass check
    if not low_budget or opp_near < 90.0:
        tm_idx, tm_x, tm_y, _ = _best_pass_target(
            p, state, cfg, offside_line,
            min_x_gain=(-180.0 if (opp_near < 75.0 or bx < -400.0) else 40.0),
        )
    else:
        tm_idx, tm_x, tm_y = -1, pw, 0.0

    if tm_idx >= 0 and not (in_finish_zone and abs(tm_y) > abs(by) + 25.0):
        px_t = tm_x - bx
        py_t = tm_y - by
        pd_t = max(1e-6, math.hypot(px_t, py_t))
        align = (dir_x * px_t + dir_y * py_t) / pd_t
        req_align = 0.65 if opp_near < 95.0 else 0.78
        if align >= req_align:
            if pd_t < 220.0:
                tier = sdk.KICK_TIER_SOFT
            elif pd_t < 420.0:
                tier = sdk.KICK_TIER_MEDIUM
            elif pd_t < 670.0:
                tier = sdk.KICK_TIER_STANDARD
            else:
                tier = sdk.KICK_TIER_POWER
            return tier, 0, tm_x, tm_y
        aim_x, aim_y = tm_x, tm_y
    else:
        if bx > 460.0:
            if abs(by) > 220.0 and bx > 700.0:
                aim_x = 1045.0
                aim_y = -35.0 if by > 0.0 else 35.0
            else:
                gk_y = opp[0].y if opp else 0.0
                aim_x = pw + 10.0
                aim_y = -90.0 if gk_y >= 0.0 else 90.0
        else:
            aim_x = min(pw - 80.0, bx + 420.0)
            aim_y = _clamp(by * 0.45, -ph + 180.0, ph - 180.0)

    # Clear cleanly under pressure or 50/50 pinch (eliminate 0..0.25 dead-zone stall; allow wide box clears)
    clear_thresh = 58.0 if bx > 150.0 else 86.0
    side_box_clear = bx < -850.0 and ((dir_x > -0.45 and abs(dir_y) > 0.75) or (opp_near < 55.0 and dir_x > -0.30))
    if (opp_near < clear_thresh and dir_x > -0.15) or (opp_near < 42.0 and dir_x > -0.25) or (opp_near < 130.0 and side_box_clear):
        proj_y = by + dir_y * 320.0
        if abs(proj_y) < ph - 35.0 or dir_x > 0.45 or bx < -750.0:
            tier = sdk.KICK_TIER_POWER if (bx < -150.0 and p.stamina_ratio > 0.32) else sdk.KICK_TIER_STANDARD
            return tier, 0, aim_x, aim_y

    # Controlled carry / line-break advance when aligned or no open forward pass
    adx = aim_x - bx
    ady = aim_y - by
    ad = max(1e-6, math.hypot(adx, ady))
    aim_align = (dir_x * adx + dir_y * ady) / ad
    if opp_near > 95.0 and bx < 960.0 and dir_x > 0.55 and (tm_idx < 0 or aim_align >= 0.65) and abs(by + dir_y * 140.0) < ph - 25.0:
        if p.stamina_ratio > 0.30 and b.speed < 4.5:
            tier = sdk.KICK_TIER_STANDARD if opp_near > 170.0 else sdk.KICK_TIER_MEDIUM
            return tier, 0, aim_x, aim_y

    return None, 0, aim_x, aim_y


def _step_set_piece(
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    mem: MatchMem,
    offside_line: float,
) -> tuple[list[int], list[int]]:
    inputs = mem.inputs
    curves = mem.curves
    my_p = state.my_players
    opp_p = state.opp_players
    n = len(my_p)
    sx = state.set_piece_spot_x
    sy = state.set_piece_spot_y
    kind = state.set_piece_kind
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    exempt = kind in (sdk.SET_PIECE_THROW_IN, sdk.SET_PIECE_CORNER_KICK, sdk.SET_PIECE_GOAL_KICK)

    for i in range(n):
        inputs[i] = 0
        curves[i] = 0

    if state.is_opp_set_piece:
        barrier = cfg.set_piece_barrier_radius + sdk.PLAYER_RADIUS + 14.0
        for i, p in enumerate(my_p):
            if i == 0:
                tx, ty = _gk_home_pos(sx, sy, cfg)
            else:
                fx, fy = _formation_anchor(i, sx, sy, state, cfg, offside_line, we_have_ball=False)
                if math.hypot(fx - sx, fy - sy) < barrier:
                    gx = -pw - sx
                    gy = -sy
                    gd = max(1e-6, math.hypot(gx, gy))
                    tx = sx + gx / gd * (barrier + 12.0)
                    ty = sy + gy / gd * (barrier + 12.0)
                else:
                    tx, ty = fx, fy
            inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, deadband=14.0, sprint=False)
        return inputs, curves

    if kind == sdk.SET_PIECE_GOAL_KICK:
        taker_idx = 0
        mem.set_piece_taker = 0
    elif 1 <= mem.set_piece_taker < n:
        taker_idx = mem.set_piece_taker
    else:
        best_score = 1e9
        taker_idx = 1
        pen_cost = 240.0 if kind == sdk.SET_PIECE_CORNER_KICK else 950.0
        for i in range(1, n):
            p = my_p[i]
            d = math.hypot(p.x - sx, p.y - sy)
            clr = sdk.lane_min_clearance(p.x, p.y, sx, sy, opp_p, radius=24.0, pad=45.0)
            sc = d + (0.0 if clr >= 6.0 else pen_cost)
            if sc < best_score:
                best_score = sc
                taker_idx = i
        mem.set_piece_taker = taker_idx

    side_sign = -1.0 if sy < 0.0 else 1.0
    for i, p in enumerate(my_p):
        if i == taker_idx:
            continue
        do_sp_sprint = False
        if kind == sdk.SET_PIECE_GOAL_KICK:
            if i == 1:
                tx, ty = -720.0, -450.0
            elif i == 2:
                tx, ty = -850.0, -230.0
            elif i == 3:
                tx, ty = -850.0, 230.0
            elif i == 4:
                tx, ty = -720.0, 450.0
            elif i == 6:
                tx, ty = -620.0, side_sign * 220.0
            elif i == 5:
                tx, ty = -380.0, -250.0
            elif i == 7:
                tx, ty = -380.0, 250.0
            elif i == 8:
                tx, ty = 80.0, -360.0
            elif i == 9:
                tx, ty = 220.0, 0.0
            else:
                tx, ty = 80.0, 360.0
        elif kind == sdk.SET_PIECE_CORNER_KICK:
            if i == 0:
                tx, ty = -880.0, 0.0
            elif i in (2, 3):
                tx, ty = 120.0, -140.0 if i == 2 else 140.0
            elif i == 6:
                tx, ty = 320.0, 0.0
            elif i in (1, 4):
                tx, ty = 820.0, -135.0 if i == 1 else 135.0
            elif i == 9:
                tx, ty = 1075.0, side_sign * 70.0
                do_sp_sprint = p.stamina_ratio > 0.45 and math.hypot(tx - p.x, ty - p.y) > 150.0
            elif i in (5, 7):
                tx, ty = 1010.0, (-35.0 if i == 5 else 65.0)
                do_sp_sprint = p.stamina_ratio > 0.45 and math.hypot(tx - p.x, ty - p.y) > 150.0
            else:
                tx, ty = 1040.0, -side_sign * 95.0
                do_sp_sprint = p.stamina_ratio > 0.45 and math.hypot(tx - p.x, ty - p.y) > 150.0
        elif kind == sdk.SET_PIECE_THROW_IN:
            in_y = -side_sign
            if i == 0:
                tx, ty = _gk_home_pos(sx, sy, cfg)
            elif i == 6:
                tx, ty = _clamp(sx - 80.0, -pw + 150.0, pw - 150.0), _clamp(sy + in_y * 260.0, -ph + 120.0, ph - 120.0)
            elif i in (5, 7) and ((i == 5 and sy < 0) or (i == 7 and sy >= 0)):
                tx, ty = _clamp(sx + 160.0, -pw + 120.0, pw - 120.0), _clamp(sy + in_y * 200.0, -ph + 120.0, ph - 120.0)
            elif i == 9 or (i in (8, 10) and ((i == 8 and sy < 0) or (i == 10 and sy >= 0))):
                tx, ty = _clamp(sx + 340.0, -pw + 200.0, pw - 100.0), _clamp(sy + in_y * 250.0, -ph + 120.0, ph - 120.0)
            else:
                tx, ty = _formation_anchor(i, sx, sy, state, cfg, offside_line, we_have_ball=True)
        else:
            tx, ty = _formation_anchor(i, sx, sy, state, cfg, offside_line, we_have_ball=True)
            tx = min(tx, offside_line - 18.0)

        inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, deadband=10.0, sprint=do_sp_sprint)

    taker = my_p[taker_idx]
    best_tm, tm_x, tm_y, tm_sc = _best_pass_target(
        taker, state, cfg, offside_line,
        allow_offside=exempt,
        min_x_gain=(120.0 if kind == sdk.SET_PIECE_GOAL_KICK else (-120.0 if kind == sdk.SET_PIECE_THROW_IN else 20.0)),
        max_y_abs=(ph - 130.0 if kind == sdk.SET_PIECE_THROW_IN else None),
    )

    if kind == sdk.SET_PIECE_CORNER_KICK:
        target_x = 1040.0
        target_y = -side_sign * 40.0
        crv = int(-side_sign * 80) if cfg.curve_shots_enabled else 0
        tier = sdk.KICK_TIER_STANDARD
        if best_tm in (1, 4, 5, 7) and tm_x > 760.0 and abs(tm_y) < 220.0 and tm_sc > 120.0:
            target_x, target_y = tm_x, tm_y
            crv = 0
            tier = sdk.KICK_TIER_MEDIUM
    elif kind == sdk.SET_PIECE_GOAL_KICK:
        if best_tm >= 0 and (tm_y * sy > 0.0 or tm_x > -450.0):
            clr_gk = sdk.lane_min_clearance(sx, sy, tm_x, tm_y, opp_p, radius=28.0, pad=60.0)
            if clr_gk > 28.0:
                target_x, target_y = tm_x, tm_y
                dist_t = math.hypot(target_x - sx, target_y - sy)
                tier = sdk.KICK_TIER_STANDARD if dist_t < 640.0 else sdk.KICK_TIER_POWER
            else:
                target_x, target_y = -420.0, side_sign * 420.0
                tier = sdk.KICK_TIER_POWER
        else:
            target_x, target_y = -420.0, side_sign * 420.0
            tier = sdk.KICK_TIER_POWER
        crv = 0
    elif best_tm >= 0:
        target_x, target_y = tm_x, tm_y
        crv = 0
        dist_t = math.hypot(target_x - sx, target_y - sy)
        if dist_t < 240.0:
            tier = sdk.KICK_TIER_SOFT
        elif dist_t < 440.0:
            tier = sdk.KICK_TIER_MEDIUM
        elif dist_t < 680.0:
            tier = sdk.KICK_TIER_STANDARD
        else:
            tier = sdk.KICK_TIER_POWER
    else:
        target_x = min(pw - 120.0, sx + 380.0)
        target_y = (-side_sign * 180.0) if kind == sdk.SET_PIECE_THROW_IN else _clamp(sy * 0.40, -ph + 160.0, ph - 160.0)
        crv = 0
        tier = sdk.KICK_TIER_STANDARD

    dx_t = target_x - sx
    dy_t = target_y - sy
    d_t = max(1e-6, math.hypot(dx_t, dy_t))
    ux, uy = dx_t / d_t, dy_t / d_t

    offset = 25.9 if mem.set_piece_ticks < 45 else 25.1
    sweet_x = sx - ux * offset
    sweet_y = sy - uy * offset

    dist_ball = math.hypot(sx - taker.x, sy - taker.y)
    if dist_ball > 1e-6:
        kx = (sx - taker.x) / dist_ball
        ky = (sy - taker.y) / dist_ball
    else:
        kx, ky = ux, uy
    align = kx * ux + ky * uy

    wait_ticks = 18 if kind == sdk.SET_PIECE_CORNER_KICK else (6 if kind == sdk.SET_PIECE_GOAL_KICK else 4)
    req_align = 0.88 if mem.set_piece_ticks < 140 else (0.55 if mem.set_piece_ticks < 220 else 0.0)
    ready_to_kick = (
        mem.set_piece_ticks >= wait_ticks
        and taker.kick_cooldown == 0
        and dist_ball <= 28.9
        and align >= req_align
    )

    if ready_to_kick:
        inputs[taker_idx] = _KICK_BITS_BY_TIER[tier]
        curves[taker_idx] = crv
    elif mem.set_piece_ticks >= 165:
        if dist_ball <= 28.9 and taker.kick_cooldown == 0 and (kind not in (sdk.SET_PIECE_THROW_IN, sdk.SET_PIECE_CORNER_KICK) or (sy * (sy - taker.y) >= -15.0 * abs(sy))):
            inputs[taker_idx] = _KICK_BITS_BY_TIER[tier]
            curves[taker_idx] = crv
        else:
            inputs[taker_idx] = sdk.steer_to_point(
                taker.x, taker.y, taker.vx, taker.vy, sx, sy, arrive_radius=0.0, sprint=(dist_ball > 60.0),
            )
    else:
        inputs[taker_idx] = _orbit_steer(
            taker.x, taker.y, taker.vx, taker.vy, sx, sy, sweet_x, sweet_y,
            sprint=(dist_ball > 110.0 and taker.stamina_ratio > 0.35),
            set_piece=True,
        )
    return inputs, curves


def _gk_home_pos(bx: float, by: float, cfg: sdk.InitConfig) -> tuple[float, float]:
    pw = cfg.pitch_half_width
    gh = cfg.goal_half_height
    if bx > 200.0:
        target_x = -930.0 + min(115.0, (bx - 200.0) * 0.12)
    elif bx > -450.0:
        target_x = -1095.0 + (bx + 450.0) * 0.25
    else:
        # Hold slightly deeper set position vs long-range curlers so corners stay reachable
        dist_goal = math.hypot(bx - (-pw), by)
        depth = _clamp(dist_goal * 0.105, 22.0, 92.0)
        target_x = -pw + depth

    frac = _clamp((target_x - (-pw)) / max(1.0, bx - (-pw)), 0.0, 1.0)
    target_y = _clamp(by * frac * 1.05, -gh + 24.0, gh - 24.0)
    if bx < -pw + 140.0 and abs(by) > gh:
        target_x = -pw + 26.0
        target_y = _clamp(by * 0.72, -gh + 20.0, gh - 20.0)
    return target_x, target_y


def _formation_anchor(
    slot: int,
    bx: float,
    by: float,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    offside_line: float,
    *,
    we_have_ball: bool,
    att_support: bool = False,
) -> tuple[float, float]:
    pw = cfg.pitch_half_width
    opp_p = state.opp_players

    if we_have_ball:
        # High-discipline 3-man Rest Defense: CBs never cross +130!
        line_x = _clamp(bx - 430.0, -1040.0, 130.0)
    else:
        # Compact goal-side depth (~165-175 behind ball) + strict deepest-attacker tracking
        if bx < -550.0:
            base_line = _clamp(bx - 160.0, -1160.0, -640.0)
        else:
            base_line = _clamp(bx - 170.0, -1145.0, 110.0)
        max_opp_threat = -1e9
        for op in opp_p:
            if op.x < base_line + 35.0 and op.x > max_opp_threat:
                max_opp_threat = op.x
        if max_opp_threat > -1e8:
            base_line = min(base_line, max(max_opp_threat - 40.0, -1160.0))
        line_x = base_line

    y_shift = by * (0.40 if bx < -550.0 else 0.28)

    if slot == 2:
        cb_span = 68.0 if (not we_have_ball and bx < -450.0) else 96.0
        return line_x, _clamp(-cb_span + y_shift, -185.0, 75.0)
    if slot == 3:
        cb_span = 68.0 if (not we_have_ball and bx < -450.0) else 96.0
        return line_x, _clamp(cb_span + y_shift, -75.0, 185.0)
    if slot == 1:
        if we_have_ball and by < -80.0 and bx < 750.0:
            return _clamp(bx - 160.0, line_x + 40.0, 560.0), _clamp(-420.0 + by * 0.15, -515.0, -210.0)
        if we_have_ball:
            return line_x + 25.0, _clamp(-230.0 + y_shift * 0.7, -340.0, -135.0)
        fb_span = 205.0 if bx < -500.0 else 260.0
        return line_x + (10.0 if by < 0 else -15.0), _clamp(-fb_span + y_shift * 1.05, -420.0, -105.0)
    if slot == 4:
        if we_have_ball and by > 80.0 and bx < 750.0:
            return _clamp(bx - 160.0, line_x + 40.0, 560.0), _clamp(420.0 + by * 0.15, 210.0, 515.0)
        if we_have_ball:
            return line_x + 25.0, _clamp(230.0 + y_shift * 0.7, 135.0, 340.0)
        fb_span = 205.0 if bx < -500.0 else 260.0
        return line_x + (10.0 if by > 0 else -15.0), _clamp(fb_span + y_shift * 1.05, 105.0, 420.0)

    if slot == 6:
        if we_have_ball:
            return _clamp(bx - 240.0, line_x + 150.0, 500.0), _clamp(by * 0.44, -190.0, 190.0)
        return _clamp(line_x + 150.0, -1000.0, 290.0), _clamp(by * 0.56, -210.0, 210.0)

    if slot == 5:
        if att_support:
            if bx > 450.0:
                mx = min(_clamp(bx - 135.0, line_x + 230.0, pw - 290.0), offside_line - 20.0)
                my = _clamp(-165.0 + by * 0.20, -320.0, -70.0)
            else:
                mx = min(_clamp(bx + (110.0 if by < 50.0 else 200.0), line_x + 230.0, 880.0), offside_line - 20.0)
                my = _clamp(-210.0 + by * 0.25, -360.0, -65.0)
        else:
            mx = min(_clamp(line_x + 225.0, -900.0, 380.0), offside_line - 20.0)
            my = _clamp(-175.0 + by * 0.38, -320.0, -55.0)
        return mx, my

    if slot == 7:
        if att_support:
            if bx > 450.0:
                mx = min(_clamp(bx - 135.0, line_x + 230.0, pw - 290.0), offside_line - 20.0)
                my = _clamp(165.0 + by * 0.20, 70.0, 320.0)
            else:
                mx = min(_clamp(bx + (110.0 if by > -50.0 else 200.0), line_x + 230.0, 880.0), offside_line - 20.0)
                my = _clamp(210.0 + by * 0.25, 65.0, 360.0)
        else:
            mx = min(_clamp(line_x + 225.0, -900.0, 380.0), offside_line - 20.0)
            my = _clamp(175.0 + by * 0.38, 55.0, 320.0)
        return mx, my

    cap_x = offside_line - 18.0
    # When pinned in own half, pull Front 3 slightly closer as clean wing/central outlets
    if slot == 9:
        fx = _clamp(bx + 340.0, line_x + 390.0, pw - 90.0)
        return min(fx, cap_x), _clamp(by * 0.35, -170.0, 170.0)
    if slot == 8:
        if att_support and by > 160.0 and bx > 350.0:
            return min(_clamp(bx + 180.0, 450.0, pw - 110.0), cap_x), -115.0
        fx = _clamp(bx + 280.0, line_x + 350.0, pw - 120.0)
        return min(fx, cap_x), _clamp(-330.0 + by * 0.20, -475.0, -145.0)
    if att_support and by < -160.0 and bx > 350.0:
        return min(_clamp(bx + 180.0, 450.0, pw - 110.0), cap_x), 115.0
    fx = _clamp(bx + 280.0, line_x + 350.0, pw - 120.0)
    return min(fx, cap_x), _clamp(330.0 + by * 0.20, 145.0, 475.0)


def step_fn(state: sdk.CanonicalState, cfg: sdk.InitConfig):
    mid = state.match_id
    mem = _MEM.get(mid)
    n = cfg.team_size
    if mem is None:
        mem = MatchMem(n)
        _MEM[mid] = mem

    if state.is_finished or state.is_goal_scored:
        for i in range(n):
            mem.inputs[i] = 0
            mem.curves[i] = 0
        mem.prev_phase = state.phase
        return mem.inputs, mem.curves

    my_p = state.my_players
    opp_p = state.opp_players
    b = state.ball
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height

    second_last_opp_x = _second_last_x(opp_p)
    offside_line = max(0.0, b.x, second_last_opp_x)
    _update_offside_memory(mem, state, second_last_opp_x)

    if state.is_our_set_piece or state.is_opp_set_piece:
        return _step_set_piece(state, cfg, mem, offside_line)

    if state.is_opp_kickoff:
        for i, p in enumerate(my_p):
            if i == 0:
                tx, ty = _gk_home_pos(b.x, b.y, cfg)
            else:
                tx, ty = _formation_anchor(i, b.x, b.y, state, cfg, offside_line, we_have_ball=False)
                tx = min(tx, -cfg.kick_margin - sdk.PLAYER_RADIUS - 160.0)
            mem.inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, deadband=10.0)
            mem.curves[i] = 0
        return mem.inputs, mem.curves

    inputs = mem.inputs
    curves = mem.curves
    for i in range(n):
        inputs[i] = 0
        curves[i] = 0

    if state.is_our_kickoff:
        for i, p in enumerate(my_p):
            if i == 0:
                tx, ty = _gk_home_pos(b.x, b.y, cfg)
                inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, deadband=10.0)
            elif i == 9:
                if sdk.can_kick(p.x, p.y, b.x, b.y, kick_cooldown=p.kick_cooldown):
                    inputs[i] = sdk.KICK_BITS_SOFT
                else:
                    inputs[i] = sdk.steer_to_point(
                        p.x, p.y, p.vx, p.vy, b.x + 15.0, b.y + 11.0, arrive_radius=0.5, sprint=True,
                    )
            elif i == 8:
                inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, -20.0, -340.0, deadband=10.0)
            elif i == 10:
                inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, -20.0, 340.0, deadband=10.0)
            elif i == 5:
                inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, -190.0, -150.0, deadband=10.0)
            else:
                tx, ty = _formation_anchor(i, b.x, b.y, state, cfg, offside_line, we_have_ball=True)
                tx = min(tx, -15.0)
                inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, deadband=10.0)
        return inputs, curves

    elapsed_ms = cfg.batch_elapsed_ms()
    low_budget = elapsed_ms > 2.2
    critical_budget = elapsed_ms > 4.0
    pred = _PRED

    bx, by = b.x, b.y
    best_opp_dsq = 1e18
    for op in opp_p:
        dx = op.x - bx
        dy = op.y - by
        dsq = dx * dx + dy * dy
        if dsq < best_opp_dsq:
            best_opp_dsq = dsq
    best_opp_d = math.sqrt(best_opp_dsq)
    best_opp_tti_est = int(best_opp_d / 3.2)

    raw_min_d = 1e9
    has_true_goalside_def = False
    c1_idx = -1
    c1_eff = 1e9
    c2_idx = -1
    c2_eff = 1e9
    _sqrt = math.sqrt
    for i in range(1, n):
        if mem.flagged[i]:
            continue
        p = my_p[i]
        dx = p.x - bx
        dy = p.y - by
        dsq = dx * dx + dy * dy
        d = _sqrt(dsq)
        if d < raw_min_d:
            raw_min_d = d
        if p.x <= bx - 10.0 and dsq < 3600.0:
            has_true_goalside_def = True
        eff = d
        if p.x <= bx - 4.0 and best_opp_d < 150.0:
            eff -= 240.0
        elif p.x > bx + 15.0 and best_opp_d < 120.0 and d > 65.0:
            eff += 160.0
        if p.stamina_ratio < 0.25:
            eff += 120.0
        if eff < c1_eff:
            c2_eff = c1_eff
            c2_idx = c1_idx
            c1_eff = eff
            c1_idx = i
        elif eff < c2_eff:
            c2_eff = eff
            c2_idx = i

    b_toward_goal = b.vx < -0.7 and bx < 250.0
    if (
        pred is not None
        and not critical_budget
        and (b.vx * b.vx + b.vy * b.vy > 1.7)
        and (bx < -150.0 or raw_min_d < 260.0 or b_toward_goal)
    ):
        pred_ticks = 64 if b_toward_goal else 36
        n_pred = pred.predict(bx, by, b.vx, b.vy, b.omega, ticks=pred_ticks, stop_on_goal=False)
    else:
        n_pred = 0

    c1_hit = None
    if c1_idx >= 0 and n_pred > 0 and pred is not None:
        p1 = my_p[c1_idx]
        c1_hit = sdk.time_to_intercept_traj(
            p1.x, p1.y, p1.vx, p1.vy, pred.xs, pred.ys, min(n_pred, 32),
            accel=p1.effective_accel(p1.stamina_ratio > 0.35), step=2,
        )

    my_best_tti = c1_hit[0] if c1_hit is not None else int(raw_min_d / 3.1)
    we_have_ball = (
        (raw_min_d < 85.0 and raw_min_d + 10.0 < best_opp_d)
        or (mem.last_touch_mine and best_opp_d > 75.0 and raw_min_d < best_opp_d + 25.0)
    )
    att_support = we_have_ball or (bx > 280.0 and raw_min_d < 135.0 and raw_min_d < best_opp_d + 65.0)

    # --- 1. Sweeper-Keeper (Slot 0) ---
    gk = my_p[0]
    gk_shot_threat = False
    gk_tx, gk_ty = _gk_home_pos(bx, by, cfg)
    gk_sprint = False

    if n_pred > 0 and pred is not None and b.vx < -0.5:
        xs = pred.xs
        ys = pred.ys
        t_cross = -1
        for t in range(1, n_pred + 1):
            if xs[t] <= -pw + 22.0:
                t_cross = t
                break
        if t_cross > 0 and abs(ys[t_cross]) <= gh + 52.0:
            gk_shot_threat = True
            gk_hit = sdk.time_to_intercept_traj(
                gk.x, gk.y, gk.vx, gk.vy, xs, ys, min(t_cross, n_pred),
                accel=gk.effective_accel(gk.stamina_ratio > 0.22), step=1,
            )
            # Only rush out to meet a slow/loose ball if clearly ahead; on fast curlers, plant on goal-line crossing!
            if (
                gk_hit is not None
                and gk_hit[1] > -pw + 18.0
                and gk_hit[0] <= min(t_cross - 3, best_opp_tti_est)
                and (b.vx > -3.5 or gk_hit[1] < -pw + 70.0)
            ):
                gk_tx, gk_ty = gk_hit[1], gk_hit[2]
            else:
                gk_tx = _clamp(xs[t_cross] + 22.0, -pw + 16.0, -pw + 42.0)
                gk_ty = _clamp(ys[t_cross], -gh + 16.0, gh - 16.0)
            gk_sprint = gk.stamina_ratio > 0.22

    gk_dx = gk.x - bx
    gk_dy = gk.y - by
    gk_dsq = gk_dx * gk_dx + gk_dy * gk_dy
    if not gk_shot_threat:
        min_def_x = min(my_p[2].x, my_p[3].x)
        gk_dist = _sqrt(gk_dsq)
        in_corridor_danger = (
            gk.x <= bx + 4.0
            and bx < -820.0
            and abs(by) < gh + 32.0
            and not we_have_ball
            and (
                gk_dist < raw_min_d + 25.0
                or (not has_true_goalside_def and gk_dist < 165.0)
                or (bx < -1020.0 and gk_dist < 145.0 and raw_min_d > 38.0)
            )
        )
        clear_sweeper = gk.x <= bx + 4.0 and bx < min_def_x - 30.0 and bx < -560.0 and abs(by) < 280.0 and gk_dist < raw_min_d - 20.0
        if in_corridor_danger or clear_sweeper:
            if n_pred > 0 and pred is not None:
                gk_hit = sdk.time_to_intercept_traj(
                    gk.x, gk.y, gk.vx, gk.vy, pred.xs, pred.ys, min(n_pred, 32),
                    accel=gk.effective_accel(gk.stamina_ratio > 0.30), step=2,
                )
                if gk_hit is not None:
                    gk_tx, gk_ty = gk_hit[1], gk_hit[2]
                else:
                    gk_tx, gk_ty = bx - 16.0, by
            else:
                gk_tx, gk_ty = bx - 16.0, by
            gk_sprint = gk.stamina_ratio > 0.30

    if gk_dsq <= 841.0 and gk.kick_cooldown == 0:
        dx = bx - gk.x
        dy = by - gk.y
        kd = max(1e-6, _sqrt(dx * dx + dy * dy))
        gk_safe_clear = dx >= 0.08 * kd or (dx >= -0.25 * kd and dy * by >= 0.0 and abs(by) > 35.0)
        if gk_safe_clear:
            if not low_budget and dx >= 0.35 * kd:
                tm_idx, tm_x, tm_y, _ = _best_pass_target(gk, state, cfg, offside_line, min_x_gain=120.0)
                if tm_idx >= 0:
                    px_t = tm_x - bx
                    py_t = tm_y - by
                    pd_t = max(1e-6, _sqrt(px_t * px_t + py_t * py_t))
                    if (dx * px_t + dy * py_t) / (kd * pd_t) > 0.78:
                        inputs[0] = _KICK_BITS_BY_TIER[sdk.KICK_TIER_STANDARD if pd_t < 650 else sdk.KICK_TIER_POWER]
            if inputs[0] == 0:
                inputs[0] = sdk.KICK_BITS_POWER if gk.stamina_ratio > 0.30 else sdk.KICK_BITS_STANDARD
    if inputs[0] == 0:
        inputs[0] = sdk.steer_to_point(
            gk.x, gk.y, gk.vx, gk.vy, gk_tx, gk_ty,
            deadband=(0.0 if gk_shot_threat else 6.0),
            sprint=gk_sprint,
        )

    # --- 2. Outfield Players (Slots 1..10) ---
    c2_stam_req = 0.30 if bx < -450.0 else 0.40
    use_second_press = (
        c2_idx > 0
        and not we_have_ball
        and bx < 360.0
        and my_p[c2_idx].stamina_ratio > c2_stam_req
        and ((my_p[c2_idx].x - bx) ** 2 + (my_p[c2_idx].y - by) ** 2) < 190000.0
    )
    contested = best_opp_d < 88.0

    for i in range(1, n):
        p = my_p[i]

        if mem.flagged[i]:
            if (p.x - bx) ** 2 + (p.y - by) ** 2 < 7225.0:
                tx = min(p.x - 90.0, offside_line - 35.0)
                ty = p.y + (70.0 if p.y >= by else -70.0)
            else:
                tx, ty = _formation_anchor(
                    i, bx, by, state, cfg, offside_line, we_have_ball=we_have_ball, att_support=att_support,
                )
                tx = min(tx, offside_line - 28.0)
            inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, deadband=12.0, sprint=False)
            continue

        if raw_min_d <= 29.5 and p.kick_cooldown == 0 and ((p.x - bx) ** 2 + (p.y - by) ** 2) <= 841.0:
            tier, crv, aim_x, aim_y = _evaluate_carrier_kick(
                p, state, cfg, offside_line, best_opp_d, low_budget=low_budget,
            )
            if tier is not None:
                inputs[i] = _KICK_BITS_BY_TIER[tier]
                curves[i] = crv
                continue
        else:
            aim_x = pw + 10.0
            aim_y = 0.0

        if i == c1_idx:
            sprint_ok = p.stamina_ratio > 0.28 and (
                abs(my_best_tti - best_opp_tti_est) <= 15
                or (bx > 50.0 and we_have_ball)
                or (bx < -450.0 and not we_have_ball and p.stamina_ratio > 0.34)
            )
            if not we_have_ball and best_opp_d < 110.0 and bx < -250.0:
                # Step onto the shooting ray between the ball and our goal center to block/tackle cleanly
                gy_blk = _clamp(by * 0.45, -gh * 0.65, gh * 0.65)
                vx_s = (-pw) - bx
                vy_s = gy_blk - by
                vd_s = max(1e-6, _sqrt(vx_s * vx_s + vy_s * vy_s))
                tx = _clamp(bx + (vx_s / vd_s) * 13.0, -pw + 18.0, pw - 18.0)
                ty = _clamp(by + (vy_s / vd_s) * 13.0, -ph + 20.0, ph - 20.0)
                inputs[i] = _orbit_steer(p.x, p.y, p.vx, p.vy, bx, by, tx, ty, sprint=sprint_ok, contested=True)
            elif not we_have_ball and best_opp_d < 95.0 and bx < 100.0:
                tx, ty = _approach_point(bx, by, b.vx, b.vy, aim_x, aim_y, offset=11.0)
                tx = _clamp(tx, -pw + 18.0, pw - 18.0)
                ty = _clamp(ty, -ph + 20.0, ph - 20.0)
                inputs[i] = _orbit_steer(p.x, p.y, p.vx, p.vy, bx, by, tx, ty, sprint=sprint_ok, contested=True)
            elif c1_hit is not None and not (we_have_ball and raw_min_d < 85.0):
                ix, iy = c1_hit[1], c1_hit[2]
                ax, ay = _approach_point(ix, iy, 0.0, 0.0, aim_x, aim_y, offset=18.0)
                ax = _clamp(ax, -pw + 20.0, pw - 20.0)
                ay = _clamp(ay, -ph + 24.0, ph - 24.0)
                inputs[i] = _orbit_steer(p.x, p.y, p.vx, p.vy, ix, iy, ax, ay, sprint=sprint_ok, contested=contested)
            else:
                ax, ay = _approach_point(bx, by, b.vx, b.vy, aim_x, aim_y, offset=(14.0 if we_have_ball else 18.0))
                ax = _clamp(ax, -pw + 20.0, pw - 20.0)
                ay = _clamp(ay, -ph + 24.0, ph - 24.0)
                inputs[i] = _orbit_steer(p.x, p.y, p.vx, p.vy, bx, by, ax, ay, sprint=sprint_ok, contested=contested)
        elif use_second_press and i == c2_idx:
            # Screen the goal-corridor lane when defending our own half
            gy_blk = _clamp(by * 0.40, -gh * 0.65, gh * 0.65)
            vx_s = (-pw) - bx
            vy_s = gy_blk - by
            vd_s = max(1e-6, _sqrt(vx_s * vx_s + vy_s * vy_s))
            tx = _clamp(bx + (vx_s / vd_s) * 46.0, -pw + 35.0, pw - 40.0)
            ty = _clamp(by + (vy_s / vd_s) * 46.0 + (14.0 if p.y >= by else -14.0), -ph + 35.0, ph - 35.0)
            inputs[i] = sdk.steer_to_point(
                p.x, p.y, p.vx, p.vy, tx, ty,
                sprint=(p.stamina_ratio > (0.36 if bx < -450.0 else 0.48) and ((p.x - tx) ** 2 + (p.y - ty) ** 2) > 6400.0),
            )
        else:
            tx, ty = _formation_anchor(
                i, bx, by, state, cfg, offside_line, we_have_ball=we_have_ball, att_support=att_support,
            )
            if (tx - bx) ** 2 + (ty - by) ** 2 < 12100.0:
                if ty >= by:
                    ty = _clamp(by + 130.0, -ph + 50.0, ph - 50.0)
                else:
                    ty = _clamp(by - 130.0, -ph + 50.0, ph - 50.0)
            dist_home_sq = (tx - p.x) ** 2 + (ty - p.y) ** 2
            # High stamina reserve (> 0.48) so Back-4 & CDM NEVER drop to 0.19 fatigue accel!
            recover_sprint = (
                not we_have_ball
                and i <= 6
                and bx < p.x - 95.0
                and dist_home_sq > 19600.0
                and p.stamina_ratio > 0.48
            )
            attack_sprint = (
                we_have_ball
                and i >= 8
                and dist_home_sq > 14400.0
                and p.stamina_ratio > 0.42
                and bx > 50.0
            )
            inputs[i] = sdk.steer_to_point(
                p.x, p.y, p.vx, p.vy, tx, ty,
                deadband=14.0,
                sprint=(recover_sprint or attack_sprint),
            )

    return inputs, curves


if __name__ == "__main__":
    sdk.run_bot(TEAM_NAME, ROSTER, step_fn, init_fn=init_fn, reset_fn=reset_fn)
