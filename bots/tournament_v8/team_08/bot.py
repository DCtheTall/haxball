"""Sporting Tramontana — Tournament v8 11v11 Full Outdoor Soccer Bot (`team_08`, v6).

Tactical Identity:
  - Base 4-2-3-1 / 4-3-3 Hybrid morphing into a 3-2-5 in possession (ball-side
    fullback overlap + weak-side back-3 rest defense) and a compact 4-1-4-1
    mid-block with a coordinated high-line offside trap out of possession.
  - Zero-wall-bounce soccer trajectory evaluator with Magnus curve finishing,
    byline cutbacks, lane-clearance passing, and dribble-alignment circling.
  - FIFA Law 11 offside tracking (carrier-aware pass filtering + offside-flagged
    avoidance + synchronized defensive line).
  - Obstacle-aware set-piece routines (Goal Kicks by GK slot 0, Throw-Ins with
    barrier-crowd avoidance & outside-apron approach, Corners with near/far/edge
    overload, Offside Indirect Free Kicks).
  - Sweeper-keeper angle cutting + 9-minute (32,400-tick) stamina economy +
    zero-alloc hot loop engineered for 0 IPC faults under 16ms batch-10.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "sdk"))
import haxball_sdk as sdk

TEAM_NAME = "Sporting Tramontana"

ROSTER: list[dict[str, float]] = [
    # 0: GK  (Sweeper-Keeper & Cannon Distributor: 0.195 sprint, 7.20 kick)
    {"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -1.00, "regen": -0.84, "finesse": -1.00},
    # 1: LB  (Two-Way Fullback)
    {"cruise": 0.65, "sprint": 0.45, "kick": 0.15, "stamina": -0.25, "regen": -0.30, "finesse": -0.70},
    # 2: LCB (Ball-Playing Center-Back)
    {"cruise": 0.70, "sprint": 0.50, "kick": 0.45, "stamina": -0.35, "regen": -0.50, "finesse": -0.80},
    # 3: RCB (Ball-Playing Center-Back)
    {"cruise": 0.70, "sprint": 0.50, "kick": 0.45, "stamina": -0.35, "regen": -0.50, "finesse": -0.80},
    # 4: RB  (Two-Way Fullback)
    {"cruise": 0.65, "sprint": 0.45, "kick": 0.15, "stamina": -0.25, "regen": -0.30, "finesse": -0.70},
    # 5: LCM (Box-to-Box Half-Space No. 8)
    {"cruise": 0.65, "sprint": 0.40, "kick": 0.40, "stamina": -0.65, "regen": -0.70, "finesse": -0.10},
    # 6: CDM (Single Pivot / High-Speed Ball Winner No. 6 — Window 1 1-slot stat upgrade)
    {"cruise": 0.75, "sprint": 0.60, "kick": 0.45, "stamina": -0.45, "regen": -0.35, "finesse": -1.00},
    # 7: RCM (Box-to-Box Half-Space No. 8)
    {"cruise": 0.65, "sprint": 0.40, "kick": 0.40, "stamina": -0.65, "regen": -0.70, "finesse": -0.10},
    # 8: LW  (Direct Wide Striker / Sweeper-Punisher — Window 3 1-slot stat upgrade)
    {"cruise": 0.75, "sprint": 0.75, "kick": 0.60, "stamina": -0.75, "regen": -0.85, "finesse": -0.50},
    # 9: ST  (Clinical Striker / High-Pace Cannon Finisher No. 9 — Window 2 1-slot stat upgrade)
    {"cruise": 0.80, "sprint": 0.75, "kick": 0.75, "stamina": -0.75, "regen": -0.80, "finesse": -0.75},
    # 10: RW (Inverted Winger / Curve Finisher)
    {"cruise": 0.50, "sprint": 0.55, "kick": 0.40, "stamina": -0.80, "regen": -1.00, "finesse": 0.35},
]

SLOT_GK = 0
SLOT_LB = 1
SLOT_LCB = 2
SLOT_RCB = 3
SLOT_RB = 4
SLOT_LCM = 5
SLOT_CDM = 6
SLOT_RCM = 7
SLOT_LW = 8
SLOT_ST = 9
SLOT_RW = 10

_TIER_BITS = (
    sdk.KICK_BITS_STANDARD,
    sdk.KICK_BITS_SOFT,
    sdk.KICK_BITS_MEDIUM,
    sdk.KICK_BITS_POWER,
)

_pred: sdk.BallPredictor | None = None
_match_mem: dict[int, "_MatchMemory"] = {}


class _MatchMemory:
    """Per-match tactical & offside state reused across ticks (zero-alloc)."""

    __slots__ = (
        "last_phase",
        "last_set_piece_kind",
        "prev_bvx",
        "prev_bvy",
        "offside_flagged",
        "exempt_restart_active",
        "kickoff_ticks",
        "set_piece_ticks",
        "sp_taker",
        "sp_aim_x",
        "sp_aim_y",
        "sp_tier",
        "sp_curve",
        "was_in_poss",
        "loss_press_ticks",
        "inputs",
        "curves",
        "txs",
        "tys",
        "my_ttis",
        "my_ix",
        "my_iy",
    )

    def __init__(self) -> None:
        self.last_phase: int = sdk.PHASE_PLAYING
        self.last_set_piece_kind: int = sdk.SET_PIECE_NONE
        self.prev_bvx: float = 0.0
        self.prev_bvy: float = 0.0
        self.offside_flagged: list[bool] = [False] * 11
        self.exempt_restart_active: bool = False
        self.kickoff_ticks: int = 0
        self.set_piece_ticks: int = 0
        self.sp_taker: int = -1
        self.sp_aim_x: float = 0.0
        self.sp_aim_y: float = 0.0
        self.sp_tier: int = sdk.KICK_TIER_STANDARD
        self.sp_curve: int = 0
        self.was_in_poss: bool = False
        self.loss_press_ticks: int = 0
        self.inputs: list[int] = [0] * 11
        self.curves: list[int] = [0] * 11
        self.txs: list[float] = [0.0] * 11
        self.tys: list[float] = [0.0] * 11
        self.my_ttis: list[int] = [999] * 11
        self.my_ix: list[float] = [0.0] * 11
        self.my_iy: list[float] = [0.0] * 11

    def reset(self) -> None:
        self.last_phase = sdk.PHASE_PLAYING
        self.last_set_piece_kind = sdk.SET_PIECE_NONE
        self.prev_bvx = 0.0
        self.prev_bvy = 0.0
        for i in range(11):
            self.offside_flagged[i] = False
            self.inputs[i] = 0
            self.curves[i] = 0
        self.exempt_restart_active = False
        self.kickoff_ticks = 0
        self.set_piece_ticks = 0
        self.sp_taker = -1
        self.sp_aim_x = 0.0
        self.sp_aim_y = 0.0
        self.sp_tier = sdk.KICK_TIER_STANDARD
        self.sp_curve = 0
        self.was_in_poss = False
        self.loss_press_ticks = 0


def init_fn(cfg: sdk.InitConfig) -> None:
    global _pred
    _pred = sdk.BallPredictor(cfg, max_ticks=64)
    _match_mem.clear()


def reset_fn(match_ids: list[int], cfg: sdk.InitConfig) -> None:
    for mid in match_ids:
        mem = _match_mem.get(mid)
        if mem is not None:
            mem.reset()


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _compute_offside_line(ball_x: float, opp_players: list[sdk.PlayerView]) -> float:
    """Compute canonical +X FIFA Law 11 offside line: max(0.0, ball.x, 2nd-last opp x)."""
    max1 = -1e9
    max2 = -1e9
    for o in opp_players:
        ox = o.x
        if ox >= max1:
            max2 = max1
            max1 = ox
        elif ox > max2:
            max2 = ox
    second_last = max2 if len(opp_players) >= 2 else max1
    line = 0.0
    if ball_x > line:
        line = ball_x
    if second_last > line:
        line = second_last
    return line


def _update_offside_tracker(
    mem: _MatchMemory,
    state: sdk.CanonicalState,
    offside_line: float,
) -> None:
    """Mirror crates/haxball-core FIFA Law 11 offside flag transitions."""
    phase = state.phase
    prev_phase = mem.last_phase
    b = state.ball

    if phase != sdk.PHASE_PLAYING:
        for i in range(11):
            mem.offside_flagged[i] = False
        if phase in (sdk.PHASE_SET_PIECE_RED, sdk.PHASE_SET_PIECE_BLUE):
            mem.last_set_piece_kind = state.set_piece_kind
        else:
            mem.last_set_piece_kind = sdk.SET_PIECE_NONE
        mem.exempt_restart_active = False
        mem.last_phase = phase
        mem.prev_bvx = b.vx
        mem.prev_bvy = b.vy
        return

    if prev_phase != sdk.PHASE_PLAYING:
        if prev_phase in (sdk.PHASE_SET_PIECE_RED, sdk.PHASE_SET_PIECE_BLUE):
            mem.exempt_restart_active = mem.last_set_piece_kind in (
                sdk.SET_PIECE_THROW_IN,
                sdk.SET_PIECE_CORNER_KICK,
                sdk.SET_PIECE_GOAL_KICK,
            )
            mem.last_set_piece_kind = sdk.SET_PIECE_NONE
        else:
            mem.exempt_restart_active = False

    dvx = b.vx - mem.prev_bvx
    dvy = b.vy - mem.prev_bvy
    speed_jump = dvx * dvx + dvy * dvy > 0.35

    touch_opp = False
    touch_my_slot = -1
    bx, by = b.x, b.y
    for o in state.opp_players:
        dx = bx - o.x
        dy = by - o.y
        dsq = dx * dx + dy * dy
        if (o.kick_cooldown >= 11 and dsq <= 1050.0) or (speed_jump and dsq <= 780.0):
            touch_opp = True
            break

    if not touch_opp:
        my_p = state.my_players
        for idx in range(11):
            p = my_p[idx]
            dx = bx - p.x
            dy = by - p.y
            dsq = dx * dx + dy * dy
            if (p.kick_cooldown >= 11 and dsq <= 1050.0) or (speed_jump and dsq <= 780.0):
                touch_my_slot = idx
                break

    if touch_opp:
        for i in range(11):
            mem.offside_flagged[i] = False
        mem.exempt_restart_active = False
    elif touch_my_slot >= 0:
        if mem.exempt_restart_active:
            mem.exempt_restart_active = False
            for i in range(11):
                mem.offside_flagged[i] = False
        else:
            my_p = state.my_players
            for i in range(11):
                mem.offside_flagged[i] = (
                    i != touch_my_slot and my_p[i].x > offside_line - 1.5
                )

    mem.last_phase = phase
    mem.prev_bvx = b.vx
    mem.prev_bvy = b.vy


def _trace_soccer_shot(
    bx: float,
    by: float,
    vx: float,
    vy: float,
    omega: float,
    obs_xy: list[tuple[float, float]],
    *,
    pw: float = 1200.0,
    ph: float = 600.0,
    gh: float = 135.0,
    stride: int = 4,
    max_ticks: int = 72,
) -> tuple[bool, float, float, int, float]:
    """Zero-wall-bounce 11v11 soccer shot tracer with Magnus curve & obstacle clearance."""
    x = bx
    y = by
    mag_c = 0.015 * stride
    damp_s = 0.99 ** stride
    spin_damp_s = 0.985 ** stride
    side_lim = ph + 8.0
    mouth_lim = gh - 9.0
    steps = max_ticks // stride
    t = 0
    min_clr = 999.0
    _sqrt = math.sqrt

    for _ in range(steps):
        px, py = x, y
        if omega != 0.0:
            k = mag_c * omega
            nvx = vx - k * vy
            nvy = vy + k * vx
            vx = nvx
            vy = nvy
        x += vx * stride
        y += vy * stride
        t += stride

        if y < -side_lim or y > side_lim:
            return False, y, x, t, -999.0

        block_r = 22.0 + t * 0.05
        block_r_sq = (block_r + 30.0) * (block_r + 30.0)
        for ox, oy in obs_xy:
            dx = ox - x
            dy = oy - y
            dsq = dx * dx + dy * dy
            if dsq < block_r_sq:
                d = _sqrt(dsq) - block_r
                if d < min_clr:
                    min_clr = d
                    if min_clr < -24.0:
                        return False, y, x, t, min_clr

        if x >= pw and x > px:
            frac = (pw - px) / (x - px)
            cross_y = py + (y - py) * frac
            cross_t = max(1, t - stride + int(round(frac * stride)))
            if -mouth_lim <= cross_y <= mouth_lim:
                return True, cross_y, pw, cross_t, min_clr
            return False, cross_y, pw, cross_t, min_clr

        vx *= damp_s
        vy *= damp_s
        if omega != 0.0:
            omega *= spin_damp_s
            if -1e-6 < omega < 1e-6:
                omega = 0.0
        if vx * vx + vy * vy < 0.09:
            break

    return False, y, x, t, min_clr


def _trace_inbounds(
    bx: float,
    by: float,
    vx: float,
    vy: float,
    omega: float,
    pw: float = 1200.0,
    ph: float = 600.0,
    ticks: int = 72,
    stride: int = 4,
) -> tuple[bool, float, float]:
    """Check whether a pass/clear stays safely inside playable bounds over `ticks`."""
    x, y = bx, by
    mag_c = 0.015 * stride
    damp_s = 0.99 ** stride
    spin_damp_s = 0.985 ** stride
    max_x = pw - 28.0
    max_y = ph - 34.0
    for _ in range(ticks // stride):
        if omega != 0.0:
            k = mag_c * omega
            vx, vy = vx - k * vy, vy + k * vx
        x += vx * stride
        y += vy * stride
        if x < -max_x or x > max_x or y < -max_y or y > max_y:
            return False, x, y
        vx *= damp_s
        vy *= damp_s
        omega *= spin_damp_s
        if vx * vx + vy * vy < 0.04:
            break
    return True, x, y


def _steer_approach_kick(
    p: sdk.PlayerView,
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    aim_x: float,
    aim_y: float,
    *,
    sprint: bool = False,
    min_tx: float = -1260.0,
) -> int:
    """Steer behind `(bx, by)` aligned toward `(aim_x, aim_y)` without side-bumping."""
    adx = aim_x - bx
    ady = aim_y - by
    al = math.hypot(adx, ady)
    if al < 1e-6:
        ux, uy = 1.0, 0.0
    else:
        ux, uy = adx / al, ady / al

    tx = bx - ux * 21.0
    ty = by - uy * 21.0

    to_ball_x = bx - p.x
    to_ball_y = by - p.y
    d_ball = math.hypot(to_ball_x, to_ball_y)
    if d_ball > 1e-3 and (to_ball_x * ux + to_ball_y * uy) / d_ball < 0.15:
        cross = to_ball_x * uy - to_ball_y * ux
        side = 1.0 if cross >= 0.0 else -1.0
        tx = bx - ux * 26.0 - uy * side * 34.0
        ty = by - uy * 26.0 + ux * side * 34.0

    if tx < min_tx:
        tx = min_tx

    return sdk.steer_to_point(
        p.x, p.y, p.vx, p.vy, tx, ty,
        tvx=bvx, tvy=bvy, deadband=0.0, sprint=sprint,
    )


def _steer_avoid_barrier_crowd(
    p: sdk.PlayerView,
    tx: float,
    ty: float,
    sx: float,
    sy: float,
    opp_players: list[sdk.PlayerView],
    *,
    sprint: bool = True,
) -> int:
    """Steer toward `(tx, ty)` while routing tangentially around any 165-unit barrier crowd."""
    dx = tx - p.x
    dy = ty - p.y
    dist = math.hypot(dx, dy)
    if dist < 24.0:
        return sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, sprint=sprint)

    ux, uy = dx / dist, dy / dist
    blocked = False
    for o in opp_players:
        ox = o.x - p.x
        oy = o.y - p.y
        if ox * ox + oy * oy < 2400.0:
            if ox * ux + oy * uy > 0.0 and abs(ox * uy - oy * ux) < 35.0:
                blocked = True
                break

    if not blocked:
        return sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, sprint=sprint)

    rx = p.x - sx
    ry = p.y - sy
    rl = max(1e-6, math.hypot(rx, ry))
    cw_x, cw_y = -ry / rl, rx / rl
    ccw_x, ccw_y = -cw_x, -cw_y

    score_cw = cw_x * ux + cw_y * uy
    score_ccw = ccw_x * ux + ccw_y * uy
    probe_cw_x = p.x + cw_x * 65.0
    probe_cw_y = p.y + cw_y * 65.0
    probe_ccw_x = p.x + ccw_x * 65.0
    probe_ccw_y = p.y + ccw_y * 65.0
    for o in opp_players:
        if (o.x - probe_cw_x) ** 2 + (o.y - probe_cw_y) ** 2 < 2500.0:
            score_cw -= 1.2
        if (o.x - probe_ccw_x) ** 2 + (o.y - probe_ccw_y) ** 2 < 2500.0:
            score_ccw -= 1.2
    if abs(sy) > 540.0:
        if (sy > 0.0 and probe_cw_y > p.y) or (sy < 0.0 and probe_cw_y < p.y):
            score_cw += 0.55
        if (sy > 0.0 and probe_ccw_y > p.y) or (sy < 0.0 and probe_ccw_y < p.y):
            score_ccw += 0.55

    use_cw = score_cw >= score_ccw
    tx_t = _clamp(sx + (rx / rl) * 195.0 + (cw_x if use_cw else ccw_x) * 85.0, -1255.0, 1255.0)
    ty_t = _clamp(sy + (ry / rl) * 195.0 + (cw_y if use_cw else ccw_y) * 85.0, -655.0, 655.0)
    return sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx_t, ty_t, sprint=sprint)


def _choose_kick_action(
    p: sdk.PlayerView,
    slot: int,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    offside_line: float,
    allow_offside: bool,
    allow_expensive_search: bool,
) -> tuple[int, int, float, float]:
    """Choose best `(kick_bits, curve, aim_x, aim_y)` when `can_kick` is True."""
    b = state.ball
    attrs = cfg.my_attrs[slot]
    opp = state.opp_players
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height

    kdx = b.x - p.x
    kdy = b.y - p.y
    kl = math.hypot(kdx, kdy)
    if kl < 1e-6:
        kux, kuy = 1.0, 0.0
    else:
        kux, kuy = kdx / kl, kdy / kl

    min_opp_dsq = 1e9
    opp_gk_y = 0.0
    best_gk_x = -1e9
    obs_xy: list[tuple[float, float]] = []
    bx, by = b.x, b.y
    min_ox = bx - 20.0

    for o in opp:
        ox, oy = o.x, o.y
        dsq = (ox - bx) ** 2 + (oy - by) ** 2
        if dsq < min_opp_dsq:
            min_opp_dsq = dsq
        if ox > best_gk_x:
            best_gk_x = ox
            opp_gk_y = oy
        if ox >= min_ox and -260.0 <= oy <= 260.0:
            obs_xy.append((ox, oy))

    under_pressure = min_opp_dsq < 4225.0  # 65^2
    gk_exposed = best_gk_x < pw - 145.0
    shot_aim_y = -82.0 if opp_gk_y >= 0.0 else 82.0
    shot_aim_x = pw

    # --- 1. Direct Goal Shot Evaluation (with Magnus curves) ---
    if (
        (bx > 880.0 and kux > 0.05)
        or (bx > 740.0 and kux > 0.12)
        or (bx > 480.0 and kux > 0.22)
        or (gk_exposed and bx > 360.0 and kux > 0.28)
    ):
        best_shot_score = -1e9
        best_shot_tier = sdk.KICK_TIER_POWER
        best_shot_curve = 0
        curves_to_try = (
            (0, -90, 90)
            if ((allow_expensive_search and p.stamina > 0.22) or (bx > 620.0 and p.stamina > 0.16 and cfg.batch_elapsed_ms() < 4.5))
            else (0,)
        )
        shot_max_ticks = 108 if (gk_exposed and bx < 620.0) else 72
        power_hit = False

        if p.stamina > (0.18 if bx > 680.0 else 0.26):
            for crv in curves_to_try:
                nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
                    p.x, p.y, bx, by, b.vx, b.vy, b.omega,
                    tier=sdk.KICK_TIER_POWER, curve=crv, stamina=p.stamina, attrs=attrs,
                )
                hit, cross_y, _, cross_t, clr = _trace_soccer_shot(
                    bx, by, nvx, nvy, nomega, obs_xy, pw=pw, ph=ph, gh=gh,
                    max_ticks=shot_max_ticks,
                )
                if hit:
                    power_hit = True
                    sc = clr * 1.1 - cross_t * 0.35 + min(abs(cross_y), 102.0) * 0.28 + 14.0
                    if sc > best_shot_score:
                        best_shot_score = sc
                        best_shot_tier = sdk.KICK_TIER_POWER
                        best_shot_curve = crv

        if not power_hit:
            for crv in curves_to_try:
                nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
                    p.x, p.y, bx, by, b.vx, b.vy, b.omega,
                    tier=sdk.KICK_TIER_STANDARD, curve=crv, stamina=p.stamina, attrs=attrs,
                )
                hit, cross_y, _, cross_t, clr = _trace_soccer_shot(
                    bx, by, nvx, nvy, nomega, obs_xy, pw=pw, ph=ph, gh=gh,
                    max_ticks=shot_max_ticks,
                )
                if hit:
                    sc = clr * 1.1 - cross_t * 0.35 + min(abs(cross_y), 102.0) * 0.28
                    if sc > best_shot_score:
                        best_shot_score = sc
                        best_shot_tier = sdk.KICK_TIER_STANDARD
                        best_shot_curve = crv

        shot_thresh = (
            -54.0
            if (bx > 860.0 or under_pressure)
            else (-34.0 if bx > 700.0 else (-18.0 if gk_exposed else -10.0))
        )
        if best_shot_score > shot_thresh:
            return _TIER_BITS[best_shot_tier], best_shot_curve, shot_aim_x, shot_aim_y

    # --- 2. Progressive Passes, Switches & Byline Cutbacks ---
    best_pass_score = -1e9
    best_pass_tier = sdk.KICK_TIER_MEDIUM
    best_pass_curve = 0
    best_pass_tx = pw
    best_pass_ty = 0.0
    byline_cutback = bx > 860.0 and abs(by) > 160.0
    my_p = state.my_players

    for j in range(11):
        if j == slot:
            continue
        q = my_p[j]
        if not allow_offside and q.x > offside_line - 6.0:
            continue
        if q.x < -850.0 and bx > -700.0:
            continue

        lead_x = _clamp(q.x + q.vx * 16.0, -pw + 40.0, pw - 40.0)
        lead_y = _clamp(q.y + q.vy * 16.0, -ph + 40.0, ph - 40.0)
        pdx = lead_x - bx
        pdy = lead_y - by
        pdist = math.hypot(pdx, pdy)
        if pdist < 85.0 or pdist > 980.0:
            continue

        pux, puy = pdx / pdist, pdy / pdist
        align = kux * pux + kuy * puy
        if align < 0.84:
            continue

        lane_clr = sdk.lane_min_clearance(bx, by, lead_x, lead_y, opp, radius=24.0, pad=45.0)
        if lane_clr < 4.0:
            continue

        q_open_sq = 1e9
        for o in opp:
            dsq = (o.x - lead_x) ** 2 + (o.y - lead_y) ** 2
            if dsq < q_open_sq:
                q_open_sq = dsq
        q_open = math.sqrt(q_open_sq)

        if pdist < 260.0:
            tier = sdk.KICK_TIER_SOFT
        elif pdist < 480.0:
            tier = sdk.KICK_TIER_MEDIUM
        elif pdist < 760.0:
            tier = sdk.KICK_TIER_STANDARD
        else:
            tier = sdk.KICK_TIER_POWER

        prog = lead_x - bx
        score = (
            prog * 0.30
            + min(q_open, 250.0) * 0.24
            + min(lane_clr, 120.0) * 0.26
            + align * 42.0
            + (600.0 - abs(lead_y)) * 0.03
        )
        # Vertical outlet passes into wide channels or striker under high press
        if bx < 0.0 and prog > 160.0:
            score += 48.0
            if abs(lead_y) > 220.0:
                score += 22.0
        if lead_x > 750.0 and abs(lead_y) < 260.0:
            score += 65.0
        if byline_cutback and lead_x > 820.0 and abs(lead_y) < 160.0:
            score += 105.0
        if gk_exposed and bx > 80.0 and prog > 150.0 and lead_x > 350.0:
            score += 30.0

        if score > best_pass_score:
            nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
                p.x, p.y, bx, by, b.vx, b.vy, b.omega,
                tier=tier, curve=0, stamina=p.stamina, attrs=attrs,
            )
            ok, _, _ = _trace_inbounds(bx, by, nvx, nvy, nomega, pw=pw, ph=ph, ticks=56)
            if ok:
                best_pass_score = score
                best_pass_tier = tier
                best_pass_curve = 0
                best_pass_tx = lead_x
                best_pass_ty = lead_y

    if under_pressure or byline_cutback:
        pass_thresh = 16.0
    elif bx > 640.0:
        pass_thresh = 42.0
    elif bx < 100.0:
        pass_thresh = 54.0
    else:
        pass_thresh = 62.0
    if best_pass_score > pass_thresh:
        return _TIER_BITS[best_pass_tier], best_pass_curve, best_pass_tx, best_pass_ty

    # --- 3. Forced Box Strike / Driven Cutback / Anti-Bull-Rush Escape & Clearance ---
    if (bx > 850.0 and under_pressure and kux > 0.28) or (
        bx > 740.0 and abs(by) < 235.0 and under_pressure and kux > 0.42
    ):
        crv = int(-95 if by > 25.0 else (95 if by < -25.0 else 0))
        tier = sdk.KICK_TIER_POWER if p.stamina > 0.22 else sdk.KICK_TIER_STANDARD
        return _TIER_BITS[tier], crv, shot_aim_x, shot_aim_y

    if bx > 900.0 and abs(by) > 190.0 and (under_pressure or bx > 1020.0) and by * kuy < -0.10:
        for q in my_p:
            if q.slot != slot and q.x > 840.0 and abs(q.y) < 220.0:
                crv = int(-85 if by > 0.0 else 85)
                return _TIER_BITS[sdk.KICK_TIER_STANDARD], crv, 990.0, 0.0

    if min_opp_dsq < 2025.0 and -680.0 < bx < 420.0 and kux > 0.15:
        # Escape high-press tackles only when kick lane clears nearby tacklers and advances play
        escape_clr = sdk.lane_min_clearance(
            bx, by, bx + kux * 220.0, by + kuy * 220.0, opp, radius=24.0, pad=35.0,
        )
        if escape_clr > 8.0:
            tier = sdk.KICK_TIER_MEDIUM
            nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
                p.x, p.y, bx, by, b.vx, b.vy, b.omega,
                tier=tier, curve=0, stamina=p.stamina, attrs=attrs,
            )
            ok, ex, ey = _trace_inbounds(bx, by, nvx, nvy, nomega, pw=pw, ph=ph, ticks=52)
            if ok and ex > bx + 40.0:
                return _TIER_BITS[tier], 0, ex, ey

    if bx < -620.0 and under_pressure and kux > 0.18:
        tier = sdk.KICK_TIER_POWER if p.stamina > 0.32 else sdk.KICK_TIER_STANDARD
        nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
            p.x, p.y, bx, by, b.vx, b.vy, b.omega,
            tier=tier, curve=0, stamina=p.stamina, attrs=attrs,
        )
        ok, _, _ = _trace_inbounds(bx, by, nvx, nvy, nomega, pw=pw, ph=ph, ticks=56)
        if ok or abs(by) < 230.0:
            return _TIER_BITS[tier], 0, bx + kux * 450.0, by + kuy * 450.0

    # --- 4. Dribble / Re-align (cut inward away from sidelines) ---
    if byline_cutback:
        return 0, 0, 960.0, 0.0
    if bx > 650.0:
        return 0, 0, shot_aim_x, shot_aim_y
    if abs(by) > ph - 125.0:
        dribble_y = _clamp(by * 0.45, -240.0, 240.0)
    else:
        dribble_y = _clamp(by * 0.72, -350.0, 350.0)
    return 0, 0, min(pw - 80.0, bx + 320.0), dribble_y


def _assign_set_piece(
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    mem: _MatchMemory,
    inputs: list[int],
    curves: list[int],
) -> None:
    """Handle all outdoor soccer set pieces with barrier-crowd avoidance."""
    sp_kind = state.set_piece_kind
    sx = state.set_piece_spot_x
    sy = state.set_piece_spot_y
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    b = state.ball
    my = state.my_players
    opp = state.opp_players
    mem.set_piece_ticks += 1

    if state.is_our_set_piece:
        if sp_kind == sdk.SET_PIECE_GOAL_KICK:
            taker_idx = SLOT_GK
        else:
            best_sc = 1e9
            taker_idx = 1
            for i in range(1, 11):
                pi = my[i]
                d = math.hypot(pi.x - sx, pi.y - sy)
                if sp_kind == sdk.SET_PIECE_THROW_IN and i in (SLOT_LB, SLOT_RB):
                    d -= 70.0
                elif sp_kind == sdk.SET_PIECE_CORNER_KICK and i in (SLOT_LW, SLOT_RW):
                    d -= 70.0
                if i == mem.sp_taker:
                    d -= 85.0
                blocks = 0
                inv_d = 1.0 / max(1.0, d + 70.0)
                ux = (sx - pi.x) * inv_d
                uy = (sy - pi.y) * inv_d
                for o in opp:
                    ox = o.x - pi.x
                    oy = o.y - pi.y
                    proj = ox * ux + oy * uy
                    if 0.0 < proj < d + 70.0 and abs(ox * uy - oy * ux) < 38.0:
                        blocks += 1
                sc = d + blocks * 220.0
                if sc < best_sc:
                    best_sc = sc
                    taker_idx = i
            mem.sp_taker = taker_idx

        txs = mem.txs
        tys = mem.tys
        recompute_sp = (mem.set_piece_ticks % 6 == 1) or (mem.sp_aim_x == 0.0 and mem.sp_aim_y == 0.0)
        if sp_kind == sdk.SET_PIECE_GOAL_KICK:
            txs[SLOT_LB], tys[SLOT_LB] = -560.0, -490.0
            txs[SLOT_LCB], tys[SLOT_LCB] = -900.0, -310.0
            txs[SLOT_RCB], tys[SLOT_RCB] = -900.0, 310.0
            txs[SLOT_RB], tys[SLOT_RB] = -560.0, 490.0
            txs[SLOT_CDM], tys[SLOT_CDM] = -740.0, 0.0 if abs(sy) > 80.0 else (-180.0 if sy >= 0 else 180.0)
            txs[SLOT_LCM], tys[SLOT_LCM] = -420.0, -230.0
            txs[SLOT_RCM], tys[SLOT_RCM] = -420.0, 230.0
            txs[SLOT_LW], tys[SLOT_LW] = 120.0, -410.0
            txs[SLOT_ST], tys[SLOT_ST] = 240.0, 0.0
            txs[SLOT_RW], tys[SLOT_RW] = 120.0, 410.0
            if recompute_sp:
                best_target = (-740.0, 0.0)
                best_sc = -1e9
                for q_idx in (SLOT_CDM, SLOT_LCB, SLOT_RCB, SLOT_LB, SLOT_RB, SLOT_LCM, SLOT_RCM, SLOT_ST):
                    q = my[q_idx]
                    clr = sdk.lane_min_clearance(sx, sy, q.x, q.y, opp, radius=28.0, pad=50.0)
                    q_open_sq = 1e9
                    for o in opp:
                        dsq = (o.x - q.x) ** 2 + (o.y - q.y) ** 2
                        if dsq < q_open_sq:
                            q_open_sq = dsq
                    sc = min(clr, 120.0) * 1.5 + min(math.sqrt(q_open_sq), 250.0) * 0.8 + (q.x - sx) * 0.15
                    if sc > best_sc:
                        best_sc = sc
                        best_target = (q.x, q.y)
                mem.sp_aim_x, mem.sp_aim_y = best_target
                mem.sp_tier = sdk.KICK_TIER_MEDIUM if math.hypot(mem.sp_aim_x - sx, mem.sp_aim_y - sy) < 460.0 else sdk.KICK_TIER_STANDARD
                mem.sp_curve = 0
            aim_x, aim_y = mem.sp_aim_x, mem.sp_aim_y
            kick_tier, kick_curve = mem.sp_tier, mem.sp_curve

        elif sp_kind == sdk.SET_PIECE_THROW_IN:
            side_sign = 1.0 if sy >= 0.0 else -1.0
            in_y = sy - side_sign * 220.0
            txs[SLOT_GK], tys[SLOT_GK] = -1090.0, 0.0
            txs[SLOT_LB], tys[SLOT_LB] = _clamp(sx - 240.0, -960.0, 420.0), -410.0
            txs[SLOT_LCB], tys[SLOT_LCB] = _clamp(sx - 360.0, -980.0, 260.0), -140.0
            txs[SLOT_RCB], tys[SLOT_RCB] = _clamp(sx - 360.0, -980.0, 260.0), 140.0
            txs[SLOT_RB], tys[SLOT_RB] = _clamp(sx - 240.0, -960.0, 420.0), 410.0
            txs[SLOT_CDM], tys[SLOT_CDM] = _clamp(sx - 90.0, -800.0, 680.0), in_y * 0.55
            txs[SLOT_LCM], tys[SLOT_LCM] = _clamp(sx + 150.0, -650.0, 920.0), in_y if side_sign < 0 else -160.0
            txs[SLOT_RCM], tys[SLOT_RCM] = _clamp(sx + 150.0, -650.0, 920.0), in_y if side_sign > 0 else 160.0
            txs[SLOT_LW], tys[SLOT_LW] = _clamp(sx + 360.0, -200.0, 1080.0), -330.0 if side_sign > 0 else in_y
            txs[SLOT_ST], tys[SLOT_ST] = _clamp(sx + 420.0, -80.0, 1100.0), 0.0
            txs[SLOT_RW], tys[SLOT_RW] = _clamp(sx + 360.0, -200.0, 1080.0), 330.0 if side_sign < 0 else in_y

            if recompute_sp:
                best_target = (_clamp(sx + 160.0, -pw + 140.0, pw - 160.0), sy - side_sign * 250.0)
                best_sc = -1e9
                for q_idx in range(1, 11):
                    if q_idx == taker_idx:
                        continue
                    tx, ty = txs[q_idx], tys[q_idx]
                    q = my[q_idx]
                    rx, ry = (q.x, q.y) if math.hypot(q.x - tx, q.y - ty) < 180.0 else (tx, ty)
                    if abs(ry) > ph - 140.0:
                        continue
                    clr = sdk.lane_min_clearance(sx, sy, rx, ry, opp, radius=28.0, pad=50.0)
                    sc = (rx - sx) * 0.34 + min(clr, 140.0) * 1.35
                    if sc > best_sc:
                        best_sc = sc
                        best_target = (rx, ry)
                mem.sp_aim_x, mem.sp_aim_y = best_target
                mem.sp_tier = sdk.KICK_TIER_STANDARD if math.hypot(mem.sp_aim_x - sx, mem.sp_aim_y - sy) > 360.0 else sdk.KICK_TIER_MEDIUM
                mem.sp_curve = 0
            aim_x, aim_y = mem.sp_aim_x, mem.sp_aim_y
            kick_tier, kick_curve = mem.sp_tier, mem.sp_curve

        elif sp_kind == sdk.SET_PIECE_CORNER_KICK:
            side_sign = 1.0 if sy >= 0.0 else -1.0
            txs[SLOT_GK], tys[SLOT_GK] = -1080.0, 0.0
            txs[SLOT_LB], tys[SLOT_LB] = 320.0, -320.0
            txs[SLOT_LCB], tys[SLOT_LCB] = 980.0, -side_sign * 65.0
            txs[SLOT_RCB], tys[SLOT_RCB] = 420.0, 120.0
            txs[SLOT_RB], tys[SLOT_RB] = 320.0, 320.0
            txs[SLOT_CDM], tys[SLOT_CDM] = 540.0, 0.0
            txs[SLOT_LCM], tys[SLOT_LCM] = 860.0, -side_sign * 90.0
            txs[SLOT_RCM], tys[SLOT_RCM] = 1070.0, side_sign * 55.0
            txs[SLOT_LW], tys[SLOT_LW] = 1030.0, -70.0
            txs[SLOT_ST], tys[SLOT_ST] = 1050.0, 0.0
            txs[SLOT_RW], tys[SLOT_RW] = 1030.0, 70.0

            if mem.set_piece_ticks < 220:
                aim_x, aim_y = 1010.0, -side_sign * 20.0
                kick_tier = sdk.KICK_TIER_STANDARD
                kick_curve = int(50 * side_sign)
            else:
                aim_x, aim_y = 870.0, -side_sign * 80.0
                kick_tier = sdk.KICK_TIER_MEDIUM
                kick_curve = 0

        else:
            offside_line = _compute_offside_line(sx, opp)
            txs[SLOT_GK], tys[SLOT_GK] = -1090.0, 0.0
            txs[SLOT_LB], tys[SLOT_LB] = _clamp(sx - 220.0, -920.0, 300.0), -400.0
            txs[SLOT_LCB], tys[SLOT_LCB] = _clamp(sx - 300.0, -960.0, 200.0), -140.0
            txs[SLOT_RCB], tys[SLOT_RCB] = _clamp(sx - 300.0, -960.0, 200.0), 140.0
            txs[SLOT_RB], tys[SLOT_RB] = _clamp(sx - 220.0, -920.0, 300.0), 400.0
            txs[SLOT_CDM], tys[SLOT_CDM] = _clamp(sx + 100.0, -650.0, offside_line - 35.0), 0.0
            txs[SLOT_LCM], tys[SLOT_LCM] = _clamp(sx + 240.0, -500.0, offside_line - 28.0), -220.0
            txs[SLOT_RCM], tys[SLOT_RCM] = _clamp(sx + 240.0, -500.0, offside_line - 28.0), 220.0
            txs[SLOT_LW], tys[SLOT_LW] = min(offside_line - 24.0, sx + 380.0), -360.0
            txs[SLOT_ST], tys[SLOT_ST] = min(offside_line - 24.0, sx + 420.0), 0.0
            txs[SLOT_RW], tys[SLOT_RW] = min(offside_line - 24.0, sx + 380.0), 360.0
            aim_x = min(pw - 140.0, sx + 350.0)
            aim_y = _clamp(sy * 0.5, -350.0, 350.0)
            kick_tier = sdk.KICK_TIER_STANDARD
            kick_curve = 0

        for i in range(11):
            p = my[i]
            if i == taker_idx:
                if sp_kind == sdk.SET_PIECE_THROW_IN:
                    side_sign = 1.0 if sy >= 0.0 else -1.0
                    adx = aim_x - sx
                    ady = aim_y - sy
                    al = max(1e-6, math.hypot(adx, ady))
                    ux, uy = adx / al, ady / al
                    ap_x = _clamp(sx - ux * 22.0, -pw - 55.0, pw + 55.0)
                    ap_y = _clamp(sy - uy * 22.0, -ph - 55.0, ph + 55.0)
                    if side_sign > 0 and ap_y < sy + 10.0:
                        ap_y = sy + 22.0
                    elif side_sign < 0 and ap_y > sy - 10.0:
                        ap_y = sy - 22.0
                    bits = _steer_avoid_barrier_crowd(p, ap_x, ap_y, sx, sy, opp, sprint=True)
                elif sp_kind == sdk.SET_PIECE_CORNER_KICK:
                    side_sign = 1.0 if sy >= 0.0 else -1.0
                    ap_x = pw + 18.0
                    ap_y = sy + side_sign * 18.0
                    bits = _steer_avoid_barrier_crowd(p, ap_x, ap_y, sx, sy, opp, sprint=True)
                else:
                    bits = _steer_approach_kick(
                        p, sx, sy, 0.0, 0.0, aim_x, aim_y,
                        sprint=(sp_kind != sdk.SET_PIECE_GOAL_KICK),
                    )

                if sdk.can_kick(p.x, p.y, b.x, b.y, kick_cooldown=p.kick_cooldown):
                    kdx = b.x - p.x
                    kdy = b.y - p.y
                    kl = max(1e-6, math.hypot(kdx, kdy))
                    kux, kuy = kdx / kl, kdy / kl
                    adx = aim_x - sx
                    ady = aim_y - sy
                    al = max(1e-6, math.hypot(adx, ady))
                    align = (kux * adx + kuy * ady) / al
                    inbounds_ok = True
                    if sp_kind == sdk.SET_PIECE_THROW_IN:
                        inbounds_ok = (kuy < -0.34) if sy > 0.0 else (kuy > 0.34)
                        if sx < -pw + 120.0 and kux < 0.20:
                            inbounds_ok = False
                        elif sx > pw - 120.0 and kux > -0.20:
                            inbounds_ok = False
                    elif sp_kind == sdk.SET_PIECE_CORNER_KICK:
                        inbounds_ok = kux < -0.35 and ((kuy < -0.35) if sy > 0.0 else (kuy > 0.35))
                    if (align > 0.88 or mem.set_piece_ticks > 80) and inbounds_ok:
                        bits |= _TIER_BITS[kick_tier]
                        curves[i] = kick_curve
                inputs[i] = bits
            else:
                inputs[i] = sdk.steer_to_point(
                    p.x, p.y, p.vx, p.vy, txs[i], tys[i], deadband=22.0, sprint=False,
                )
        return

    mem.sp_taker = -1
    bx, by = sx, sy
    txs = mem.txs
    tys = mem.tys
    if sp_kind == sdk.SET_PIECE_CORNER_KICK:
        side_sign = 1.0 if sy >= 0.0 else -1.0
        txs[SLOT_LCB], tys[SLOT_LCB] = -1105.0, -64.0
        txs[SLOT_RCB], tys[SLOT_RCB] = -1105.0, 64.0
        if side_sign < 0.0:
            txs[SLOT_LB], tys[SLOT_LB] = -1065.0, -415.0
            txs[SLOT_RB], tys[SLOT_RB] = -1045.0, 185.0
        else:
            txs[SLOT_RB], tys[SLOT_RB] = -1065.0, 415.0
            txs[SLOT_LB], tys[SLOT_LB] = -1045.0, -185.0
        txs[SLOT_CDM], tys[SLOT_CDM] = -980.0, side_sign * 120.0
        txs[SLOT_LCM], tys[SLOT_LCM] = -915.0, -135.0
        txs[SLOT_RCM], tys[SLOT_RCM] = -915.0, 135.0
        txs[SLOT_LW], tys[SLOT_LW] = -420.0, -320.0
        txs[SLOT_ST], tys[SLOT_ST] = -340.0, 0.0
        txs[SLOT_RW], tys[SLOT_RW] = -420.0, 320.0
    else:
        _fill_defensive_targets(bx, by, cfg, txs, tys)
    for i in range(11):
        p = my[i]
        if i == SLOT_GK:
            if sp_kind == sdk.SET_PIECE_CORNER_KICK:
                gx, gy = -pw + 22.0, (1.0 if sy >= 0.0 else -1.0) * 48.0
            else:
                gx, gy = _gk_home_target(bx, by, cfg)
            inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, gx, gy, deadband=6.0)
            continue
        tx, ty = txs[i], tys[i]
        dx = tx - bx
        dy = ty - by
        if dx * dx + dy * dy < 34225.0:
            gx = -pw - bx
            gy = -by
            gl = max(1e-6, math.hypot(gx, gy))
            tx = _clamp(bx + (gx / gl) * 190.0, -pw + 30.0, pw - 30.0)
            ty = _clamp(by + (gy / gl) * 190.0, -ph + 30.0, ph - 30.0)
        inputs[i] = sdk.steer_to_point(
            p.x, p.y, p.vx, p.vy, tx, ty, deadband=26.0, sprint=False,
        )


def _gk_home_target(bx: float, by: float, cfg: sdk.InitConfig) -> tuple[float, float]:
    """Sweeper-keeper angle-bisecting goal position with balanced near-post coverage."""
    pw = cfg.pitch_half_width
    gh = cfg.goal_half_height
    if bx < -780.0:
        gx_line = -pw + 22.0
        t = 54.0 / max(95.0, bx + pw)
        gy = _clamp(by * t, -(gh - 26.0), gh - 26.0)
        return gx_line, gy
    if bx < -380.0:
        gx_line = -pw + 40.0 + (bx + 780.0) * 0.04
        gy = _clamp(by * 0.28, -(gh - 24.0), gh - 24.0)
        return gx_line, gy

    gx_line = -pw + 56.0 + min(210.0, max(0.0, bx + 380.0) * 0.14)
    dx = bx - (-pw)
    t = (gx_line - (-pw)) / max(1.0, dx)
    gy = _clamp(by * t, -(gh - 24.0), gh - 24.0)
    return gx_line, gy


def _fill_defensive_targets(
    bx: float,
    by: float,
    cfg: sdk.InitConfig,
    txs: list[float],
    tys: list[float],
) -> None:
    """Compact high-mid 4-1-4-1 block with tight central CB+CDM shield & counter-press shape."""
    ph = cfg.pitch_half_height
    y_shift = by * 0.46

    if bx < -450.0:
        line_x = _clamp(bx - 135.0, -1020.0, -520.0)
    else:
        line_x = _clamp(bx - 210.0, -900.0, 220.0)

    mid_x = _clamp(line_x + 255.0, -740.0, 450.0)
    cdm_x = _clamp(line_x + 125.0, -880.0, 320.0)
    w_x = _clamp(line_x + 350.0, -280.0, 460.0)
    fwd_x = _clamp(line_x + 430.0, -200.0, 560.0)

    txs[SLOT_LB], tys[SLOT_LB] = line_x + 30.0, _clamp(-320.0 + y_shift, -ph + 50.0, 60.0)
    txs[SLOT_LCB], tys[SLOT_LCB] = line_x, _clamp(-96.0 + y_shift * 0.85, -280.0, 110.0)
    txs[SLOT_RCB], tys[SLOT_RCB] = line_x, _clamp(96.0 + y_shift * 0.85, -110.0, 280.0)
    txs[SLOT_RB], tys[SLOT_RB] = line_x + 30.0, _clamp(320.0 + y_shift, -60.0, ph - 50.0)
    txs[SLOT_CDM], tys[SLOT_CDM] = cdm_x, _clamp(y_shift * 0.72, -185.0, 185.0)
    txs[SLOT_LCM], tys[SLOT_LCM] = mid_x, _clamp(-165.0 + y_shift, -380.0, 100.0)
    txs[SLOT_RCM], tys[SLOT_RCM] = mid_x, _clamp(165.0 + y_shift, -100.0, 380.0)
    txs[SLOT_LW], tys[SLOT_LW] = w_x, _clamp(-340.0 + y_shift * 0.8, -ph + 50.0, -40.0)
    txs[SLOT_RW], tys[SLOT_RW] = w_x, _clamp(340.0 + y_shift * 0.8, 40.0, ph - 50.0)
    txs[SLOT_ST], tys[SLOT_ST] = fwd_x, _clamp(y_shift * 0.55, -210.0, 210.0)


def _fill_attack_targets(
    bx: float,
    by: float,
    offside_line: float,
    cfg: sdk.InitConfig,
    txs: list[float],
    tys: list[float],
) -> None:
    """Aggressive 3-2-5 in-possession morph with cutback arrival & safe rest_x."""
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    safe_os = offside_line - 15.0
    ball_top = by < 0.0
    rest_x = _clamp(bx - 420.0, -980.0, 140.0)
    pivot_x = _clamp(bx - 135.0, -760.0, 580.0)
    cm_x = _clamp(bx + 215.0, -220.0, min(safe_os, 960.0))
    w_x = _clamp(max(bx + 320.0, 80.0), -60.0, min(safe_os, 1085.0))

    if ball_top:
        txs[SLOT_LB], tys[SLOT_LB] = _clamp(bx + 80.0, -440.0, min(safe_os, 920.0)), -465.0
        txs[SLOT_LCB], tys[SLOT_LCB] = rest_x, -105.0
        txs[SLOT_RCB], tys[SLOT_RCB] = rest_x, 150.0
        txs[SLOT_RB], tys[SLOT_RB] = rest_x + 25.0, 240.0
    else:
        txs[SLOT_LB], tys[SLOT_LB] = rest_x + 25.0, -240.0
        txs[SLOT_LCB], tys[SLOT_LCB] = rest_x, -150.0
        txs[SLOT_RCB], tys[SLOT_RCB] = rest_x, 105.0
        txs[SLOT_RB], tys[SLOT_RB] = _clamp(bx + 80.0, -440.0, min(safe_os, 920.0)), 465.0

    txs[SLOT_CDM], tys[SLOT_CDM] = pivot_x, _clamp(by * 0.35, -200.0, 200.0)
    if bx > 820.0:
        # Late-arriving No. 8s attack the penalty spot / cutback zone
        txs[SLOT_LCM], tys[SLOT_LCM] = min(safe_os, 955.0), -135.0
        txs[SLOT_RCM], tys[SLOT_RCM] = min(safe_os, 955.0), 135.0
    else:
        txs[SLOT_LCM], tys[SLOT_LCM] = cm_x, -195.0
        txs[SLOT_RCM], tys[SLOT_RCM] = cm_x, 195.0
    txs[SLOT_LW], tys[SLOT_LW] = w_x, _clamp(-410.0 if by > -150.0 else -210.0, -ph + 50.0, -80.0)
    txs[SLOT_RW], tys[SLOT_RW] = w_x, _clamp(410.0 if by < 150.0 else 210.0, 80.0, ph - 50.0)
    txs[SLOT_ST], tys[SLOT_ST] = (
        _clamp(max(bx + 280.0, offside_line - 16.0), 40.0, min(safe_os, pw - 90.0)),
        _clamp(-by * 0.25, -135.0, 135.0),
    )


def step_fn(state: sdk.CanonicalState, cfg: sdk.InitConfig):
    global _pred
    pred = _pred
    if pred is None:
        pred = sdk.BallPredictor(cfg, max_ticks=64)
        _pred = pred

    mid = state.match_id
    mem = _match_mem.get(mid)
    if mem is None:
        mem = _MatchMemory()
        _match_mem[mid] = mem

    inputs = mem.inputs
    curves = mem.curves
    for i in range(11):
        inputs[i] = 0
        curves[i] = 0

    if state.is_goal_scored or state.is_finished:
        mem.last_phase = state.phase
        return inputs, curves

    offside_line = _compute_offside_line(state.ball.x, state.opp_players)
    _update_offside_tracker(mem, state, offside_line)

    elapsed_ms = cfg.batch_elapsed_ms()
    allow_expensive = elapsed_ms < 2.2
    fast_mode = elapsed_ms > 4.0

    if state.is_our_set_piece or state.is_opp_set_piece:
        _assign_set_piece(state, cfg, mem, inputs, curves)
        return inputs, curves
    mem.set_piece_ticks = 0
    mem.sp_taker = -1

    b = state.ball
    my = state.my_players
    opp = state.opp_players
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height

    if state.is_our_kickoff:
        mem.kickoff_ticks += 1
        st = my[SLOT_ST]
        aim_p = my[SLOT_RCM]
        bits = _steer_approach_kick(st, b.x, b.y, b.vx, b.vy, aim_p.x, aim_p.y, sprint=True)
        if sdk.can_kick(st.x, st.y, b.x, b.y, kick_cooldown=st.kick_cooldown):
            if (b.x - st.x) < 0.0 or mem.kickoff_ticks > 45:
                bits |= sdk.KICK_BITS_MEDIUM
        inputs[SLOT_ST] = bits
        for i in range(11):
            if i != SLOT_ST:
                p = my[i]
                if i == SLOT_RCM:
                    tx, ty = -190.0, 210.0
                elif i == SLOT_LCM:
                    tx, ty = -150.0, -210.0
                elif i == SLOT_LW:
                    tx, ty = -25.0, -400.0
                elif i == SLOT_RW:
                    tx, ty = -25.0, 400.0
                else:
                    tx, ty = p.x, p.y
                inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, deadband=18.0)
        return inputs, curves
    mem.kickoff_ticks = 0

    if state.is_opp_kickoff:
        _fill_defensive_targets(b.x, b.y, cfg, mem.txs, mem.tys)
        txs = mem.txs
        tys = mem.tys
        for i in range(11):
            p = my[i]
            if i == SLOT_GK:
                gx, gy = _gk_home_target(b.x, b.y, cfg)
                inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, gx, gy, deadband=8.0)
            else:
                tx, ty = txs[i], tys[i]
                if (tx - b.x) ** 2 + (ty - b.y) ** 2 < 30625.0:
                    tx = min(tx, -180.0)
                inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, deadband=22.0)
        return inputs, curves

    # --- Open Play: 64-tick Ball Prediction (skipped when stationary) ---
    bx, by = b.x, b.y
    xs = pred.xs
    ys = pred.ys
    if b.vx * b.vx + b.vy * b.vy < 1e-4:
        xs[0] = bx
        ys[0] = by
        n_pred = 0
    else:
        n_pred = pred.predict(bx, by, b.vx, b.vy, b.omega, ticks=(40 if fast_mode else 64), stop_on_goal=False)

    # Zero-alloc top-2 opponents within 560 units
    opp1_d = 313600.0
    opp2_d = 313600.0
    opp1_i = -1
    opp2_i = -1
    for idx in range(11):
        o = opp[idx]
        dsq = (o.x - bx) ** 2 + (o.y - by) ** 2
        if dsq < opp1_d:
            opp2_d = opp1_d
            opp2_i = opp1_i
            opp1_d = dsq
            opp1_i = idx
        elif dsq < opp2_d:
            opp2_d = dsq
            opp2_i = idx

    opp_best_tti = 999
    if opp1_i >= 0:
        o = opp[opp1_i]
        hit = sdk.time_to_intercept_traj(o.x, o.y, o.vx, o.vy, xs, ys, n_pred, accel=0.115, step=4)
        if hit is not None and hit[0] < opp_best_tti:
            opp_best_tti = hit[0]
    if opp2_i >= 0:
        o = opp[opp2_i]
        hit = sdk.time_to_intercept_traj(o.x, o.y, o.vx, o.vy, xs, ys, n_pred, accel=0.115, step=4)
        if hit is not None and hit[0] < opp_best_tti:
            opp_best_tti = hit[0]

    # Zero-alloc top-3 non-flagged outfielders
    m1_d = m2_d = m3_d = 1e12
    m1_i = m2_i = m3_i = -1
    flagged = mem.offside_flagged
    for i in range(1, 11):
        if flagged[i]:
            continue
        p = my[i]
        dsq = (p.x - bx) ** 2 + (p.y - by) ** 2
        if dsq < m1_d:
            m3_d, m3_i = m2_d, m2_i
            m2_d, m2_i = m1_d, m1_i
            m1_d, m1_i = dsq, i
        elif dsq < m2_d:
            m3_d, m3_i = m2_d, m2_i
            m2_d, m2_i = dsq, i
        elif dsq < m3_d:
            m3_d, m3_i = dsq, i

    my_ttis = mem.my_ttis
    my_ix = mem.my_ix
    my_iy = mem.my_iy
    primary_idx = -1
    secondary_idx = -1
    best_eff = 999
    second_eff = 999

    cands = (m1_i, m2_i) if fast_mode else (m1_i, m2_i, m3_i)
    for i in cands:
        if i < 0:
            continue
        p = my[i]
        acc = p.effective_accel(sprinting=(p.stamina > 0.25))
        hit = sdk.time_to_intercept_traj(p.x, p.y, p.vx, p.vy, xs, ys, n_pred, accel=acc, step=4)
        if hit is not None:
            t_hit, hx, hy = hit
        else:
            t_hit = int(math.hypot(p.x - bx, p.y - by) / 2.6) + 25
            hx, hy = xs[n_pred], ys[n_pred]
        my_ttis[i] = t_hit
        my_ix[i] = hx
        my_iy[i] = hy

        eff_t = t_hit + 32 if (bx < 200.0 and opp_best_tti < t_hit and p.x > bx + 16.0) else t_hit
        if eff_t < best_eff:
            second_eff = best_eff
            secondary_idx = primary_idx
            best_eff = eff_t
            primary_idx = i
        elif eff_t < second_eff:
            second_eff = eff_t
            secondary_idx = i

    if bx < -300.0 and not flagged[SLOT_GK]:
        gk = my[SLOT_GK]
        acc = gk.effective_accel(sprinting=(gk.stamina > 0.25))
        hit = sdk.time_to_intercept_traj(gk.x, gk.y, gk.vx, gk.vy, xs, ys, n_pred, accel=acc, step=4)
        if hit is not None:
            t_hit, hx, hy = hit
        else:
            t_hit = int(math.hypot(gk.x - bx, gk.y - by) / 2.8) + 25
            hx, hy = xs[n_pred], ys[n_pred]
        my_ttis[SLOT_GK] = t_hit
        my_ix[SLOT_GK] = hx
        my_iy[SLOT_GK] = hy
        in_box_front = bx < -880.0 and abs(by) < 165.0 and t_hit <= opp_best_tti + 4
        clean_sweep = (t_hit + 14 < opp_best_tti) and hx < -680.0 and hx > -pw + 85.0 and abs(hy) < 190.0
        if in_box_front or clean_sweep:
            if t_hit < best_eff:
                secondary_idx = primary_idx
                primary_idx = SLOT_GK

    if primary_idx < 0:
        primary_idx = m1_i if m1_i >= 0 else 1

    if bx < -550.0:
        in_possession = False
    elif bx > 680.0:
        in_possession = (my_ttis[primary_idx] <= opp_best_tti + 14)
    else:
        in_possession = (my_ttis[primary_idx] <= opp_best_tti + 4)

    if in_possession:
        mem.was_in_poss = True
        mem.loss_press_ticks = 0
    elif mem.was_in_poss:
        mem.was_in_poss = False
        mem.loss_press_ticks = 180 if bx > -250.0 else 0
    elif mem.loss_press_ticks > 0:
        mem.loss_press_ticks -= 1
    counter_press = mem.loss_press_ticks > 0 and bx > -300.0 and opp_best_tti < 24

    gk = my[SLOT_GK]
    shot_incoming = False
    shot_cross_y = 0.0
    shot_cross_t = 99
    if b.vx < -2.0 and bx < 150.0 and n_pred > 0:
        gx_check = -pw + 24.0
        for t in range(1, n_pred + 1):
            x0 = xs[t - 1]
            x1 = xs[t]
            if x1 <= gx_check <= x0:
                dx = x1 - x0
                frac = (gx_check - x0) / dx if abs(dx) > 1e-6 else 0.0
                cy = ys[t - 1] + (ys[t] - ys[t - 1]) * frac
                if abs(cy) <= cfg.goal_half_height + 28.0:
                    shot_incoming = True
                    shot_cross_y = _clamp(cy, -(cfg.goal_half_height - 14.0), cfg.goal_half_height - 14.0)
                    shot_cross_t = t
                break

    txs = mem.txs
    tys = mem.tys
    if in_possession:
        _fill_attack_targets(bx, by, offside_line, cfg, txs, tys)
    else:
        _fill_defensive_targets(bx, by, cfg, txs, tys)

    _steer = sdk.steer_to_point
    _can_kick = sdk.can_kick

    for i in range(11):
        p = my[i]

        if flagged[i]:
            if (p.x - bx) ** 2 + (p.y - by) ** 2 < 4225.0:
                inputs[i] = _steer(p.x, p.y, p.vx, p.vy, p.x - (bx - p.x) * 1.5, p.y - (by - p.y) * 1.5, sprint=False)
                continue
            tx = min(txs[i], offside_line - 24.0)
            inputs[i] = _steer(p.x, p.y, p.vx, p.vy, tx, tys[i], deadband=22.0)
            continue

        if i == SLOT_GK:
            if shot_incoming and not (bx < -1080.0 and abs(by) < 130.0 and gk.x < bx):
                sprint_gk = (abs(shot_cross_y - gk.y) > 16.0 or shot_cross_t < 28) and gk.stamina > 0.10
                inputs[i] = _steer(
                    gk.x, gk.y, gk.vx, gk.vy, -pw + 20.0, shot_cross_y,
                    deadband=4.0, sprint=sprint_gk,
                )
            elif primary_idx == SLOT_GK:
                sprint_gk = gk.stamina > 0.15 and ((my_ix[0] - gk.x) ** 2 + (my_iy[0] - gk.y) ** 2) > 1600.0
                clear_aim_y = -280.0 if by < 0.0 else 280.0
                if my_ix[0] < -pw + 45.0:
                    inputs[i] = _steer(
                        gk.x, gk.y, gk.vx, gk.vy, max(-pw + 16.0, my_ix[0]), my_iy[0],
                        deadband=0.0, sprint=sprint_gk,
                    )
                else:
                    inputs[i] = _steer_approach_kick(
                        gk, my_ix[0], my_iy[0], b.vx, b.vy, -pw + 500.0, clear_aim_y,
                        sprint=sprint_gk, min_tx=-pw + 16.0,
                    )
            else:
                gx, gy = _gk_home_target(bx, by, cfg)
                d_gk_sq = (gx - gk.x) ** 2 + (gy - gk.y) ** 2
                inputs[i] = _steer(
                    gk.x, gk.y, gk.vx, gk.vy, gx, gy,
                    deadband=5.0, sprint=(d_gk_sq > 6400.0 and bx < -300.0 and gk.stamina > 0.30),
                )

            if _can_kick(gk.x, gk.y, bx, by, kick_cooldown=gk.kick_cooldown):
                if bx - gk.x > 0.0:
                    k_bits, k_crv, _, _ = _choose_kick_action(
                        gk, SLOT_GK, state, cfg, offside_line,
                        allow_offside=False, allow_expensive_search=False,
                    )
                    if k_bits == 0:
                        k_bits = sdk.KICK_BITS_POWER if gk.stamina > 0.35 else sdk.KICK_BITS_STANDARD
                    inputs[i] |= k_bits
                    curves[i] = k_crv
            continue

        if i == primary_idx:
            ix, iy = my_ix[i], my_iy[i]
            d_to_b = math.hypot(bx - p.x, by - p.y)
            sr = p.stamina_ratio
            sprint_on = (
                sr > 0.25
                and (
                    d_to_b > 56.0
                    or (not in_possession and d_to_b > 34.0)
                    or (in_possession and opp1_d > 5625.0 and bx > 200.0 and sr > 0.55)
                )
            )
            if sr < 0.16 and bx > -700.0:
                sprint_on = False

            if _can_kick(p.x, p.y, bx, by, kick_cooldown=p.kick_cooldown):
                k_bits, k_crv, aim_x, aim_y = _choose_kick_action(
                    p, i, state, cfg, offside_line,
                    allow_offside=False,
                    allow_expensive_search=allow_expensive,
                )
                inputs[i] = _steer_approach_kick(
                    p, bx, by, b.vx, b.vy, aim_x, aim_y,
                    sprint=(d_to_b > 24.0 and sr > 0.45),
                )
                if k_bits:
                    inputs[i] |= k_bits
                    curves[i] = k_crv
            else:
                aim_x = pw if bx > 350.0 else min(pw - 100.0, ix + 350.0)
                if abs(iy) > ph - 125.0:
                    aim_y = _clamp(iy * 0.45, -240.0, 240.0)
                elif bx > 480.0:
                    aim_y = -76.0 if iy >= 0.0 else 76.0
                else:
                    aim_y = 0.0 if bx > 350.0 else _clamp(iy * 0.6, -320.0, 320.0)
                if d_to_b < 85.0:
                    if not in_possession:
                        inputs[i] = _steer(p.x, p.y, p.vx, p.vy, ix - 12.0, iy, tvx=b.vx, tvy=b.vy, deadband=0.0, sprint=sprint_on)
                    elif opp1_d > 1800.0:
                        inputs[i] = _steer_approach_kick(p, ix, iy, b.vx, b.vy, aim_x, aim_y, sprint=sprint_on)
                    else:
                        t_off = 18.0 if p.x < bx - 4.0 else 24.0
                        inputs[i] = _steer(p.x, p.y, p.vx, p.vy, ix - t_off, iy, tvx=b.vx, tvy=b.vy, deadband=0.0, sprint=sprint_on)
                else:
                    t_idx = min(n_pred, my_ttis[i])
                    t_prev = max(0, t_idx - 1)
                    inputs[i] = _steer(
                        p.x, p.y, p.vx, p.vy, ix, iy,
                        tvx=xs[t_idx] - xs[t_prev],
                        tvy=ys[t_idx] - ys[t_prev],
                        deadband=0.0, sprint=sprint_on,
                    )
            continue

        if i == secondary_idx and not in_possession and bx < 520.0:
            cov_off = 90.0 if counter_press else 155.0
            cov_x = _clamp(bx - cov_off, -pw + 110.0, pw - 140.0)
            cov_y = _clamp(by * (0.45 if bx < -300.0 else 0.72), -ph + 80.0, ph - 80.0)
            d_cov_sq = (cov_x - p.x) ** 2 + (cov_y - p.y) ** 2
            inputs[i] = _steer(
                p.x, p.y, p.vx, p.vy, cov_x, cov_y,
                deadband=16.0, sprint=((counter_press or (d_cov_sq > 22500.0 and bx < -300.0)) and p.stamina_ratio > 0.30),
            )
            continue

        tx, ty = txs[i], tys[i]
        if in_possession:
            sprint_off = (
                i in (SLOT_LW, SLOT_ST, SLOT_RW)
                and bx > -200.0
                and tx - p.x > 160.0
                and p.stamina_ratio > 0.50
            )
        else:
            sprint_off = (
                i in (SLOT_LB, SLOT_LCB, SLOT_RCB, SLOT_RB, SLOT_CDM)
                and bx < p.x - 75.0
                and p.stamina_ratio > 0.25
            )
        inputs[i] = _steer(p.x, p.y, p.vx, p.vy, tx, ty, deadband=24.0, sprint=sprint_off)

    return inputs, curves


if __name__ == "__main__":
    sdk.validate_roster(ROSTER, team_size=11)
    sdk.run_bot(TEAM_NAME, ROSTER, step_fn, init_fn=init_fn, reset_fn=reset_fn)
