"""Real Alborada FC (team_03) — Tournament v8 11v11 Full Outdoor Soccer Bot (v2).

Tactical Identity:
  - Base 4-3-3 transitioning into 3-2-5 in possession (inverted weak-side fullback,
    double-pivot buildup triangles, wide width-holders + half-space runners) and
    4-4-2 compact mid-block / coordinated high-line offside trap out of possession.
  - Full outdoor FIFA soccer ruleset: no wall bank shots, OOB-safe passing/shooting,
    barrier-aware & passive-touch-safe set-piece routines (Goal Kick slot-0, Throw-In,
    Corner Kick, Offside Free Kick), and FIFA Law 11 offside tracking + traps.
  - 9-minute (32,400-tick) stamina economy: active-rest deadbands, cruise-first
    zonal positioning, and selective high-value sprinting.
  - Zero-allocation hot loop + distance TTI pre-filter + cfg.batch_elapsed_ms() guard
    for 0 IPC faults at 60 FPS (16 ms batch-10 budget).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "sdk"))
import haxball_sdk as sdk

TEAM_NAME = "Real Alborada FC"

# 11-player 4-3-3 Roster (each row zero-sum in [-1.0, 1.0]):
ROSTER: list[dict[str, float]] = [
    {"cruise": 1.0, "sprint": 0.84, "kick": 1.0, "stamina": -1.0, "regen": -0.84, "finesse": -1.0},  # 0: GK
    {"cruise": 1.0, "sprint": 0.60, "kick": 0.80, "stamina": -0.40, "regen": -1.0, "finesse": -1.0},  # 1: LB (1-slot KO upgrade)
    {"cruise": 1.0, "sprint": 0.50, "kick": 1.0, "stamina": -0.50, "regen": -1.0, "finesse": -1.0},  # 2: LCB
    {"cruise": 1.0, "sprint": 0.50, "kick": 1.0, "stamina": -0.50, "regen": -1.0, "finesse": -1.0},  # 3: RCB
    {"cruise": 1.0, "sprint": 0.40, "kick": 0.60, "stamina": 0.0, "regen": -1.0, "finesse": -1.0},   # 4: RB
    {"cruise": 1.0, "sprint": 0.20, "kick": 1.0, "stamina": -0.60, "regen": -1.0, "finesse": -0.60}, # 5: LCM (1-slot W3 upgrade)
    {"cruise": 1.0, "sprint": 0.20, "kick": 1.0, "stamina": -0.60, "regen": -1.0, "finesse": -0.60}, # 6: CDM (1-slot W1 upgrade)
    {"cruise": 1.0, "sprint": 0.20, "kick": 1.0, "stamina": -0.60, "regen": -1.0, "finesse": -0.60}, # 7: RCM (1-slot W2 upgrade)
    {"cruise": 1.0, "sprint": -0.40, "kick": 1.0, "stamina": -0.80, "regen": -1.0, "finesse": 0.20},  # 8: LW
    {"cruise": 1.0, "sprint": 0.10, "kick": 1.0, "stamina": -1.00, "regen": -1.0, "finesse": -0.10}, # 9: ST
    {"cruise": 1.0, "sprint": -0.40, "kick": 1.0, "stamina": -0.80, "regen": -1.0, "finesse": 0.20},  # 10: RW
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

_HYPOT = math.hypot

_CFG: sdk.InitConfig | None = None
_PRED: sdk.BallPredictor | None = None
_CURVE_CANDIDATES = (0, -65, 65, -100, 100)


class MatchMemory:
    """Pre-allocated per-match tactical state (zero per-tick allocations)."""

    __slots__ = (
        "primary_slot",
        "primary_hold",
        "our_control_ema",
        "set_piece_ticks",
        "sp_taker_slot",
        "last_phase",
        "last_sp_kind",
        "prev_bvx",
        "prev_bvy",
        "prev_my_cd",
        "prev_opp_cd",
        "offside_flagged",
        "no_offside_restart",
        "my_tti",
        "my_ix",
        "my_iy",
        "opp_best_tti",
        "opp_best_slot",
        "targets_x",
        "targets_y",
        "targets_sprint",
        "targets_deadband",
    )

    def __init__(self, team_size: int = 11) -> None:
        self.primary_slot: int = SLOT_ST
        self.primary_hold: int = 0
        self.our_control_ema: float = 0.0
        self.set_piece_ticks: int = 0
        self.sp_taker_slot: int = -1
        self.last_phase: int = -1
        self.last_sp_kind: int = 0
        self.prev_bvx: float = 0.0
        self.prev_bvy: float = 0.0
        self.prev_my_cd: list[int] = [0] * team_size
        self.prev_opp_cd: list[int] = [0] * team_size
        self.offside_flagged: list[bool] = [False] * team_size
        self.no_offside_restart: bool = False
        self.my_tti: list[int] = [999] * team_size
        self.my_ix: list[float] = [0.0] * team_size
        self.my_iy: list[float] = [0.0] * team_size
        self.opp_best_tti: int = 999
        self.opp_best_slot: int = 0
        self.targets_x: list[float] = [0.0] * team_size
        self.targets_y: list[float] = [0.0] * team_size
        self.targets_sprint: list[bool] = [False] * team_size
        self.targets_deadband: list[float] = [10.0] * team_size

    def reset_for_restart(self) -> None:
        self.set_piece_ticks = 0
        self.sp_taker_slot = -1
        self.no_offside_restart = False
        for i in range(len(self.offside_flagged)):
            self.offside_flagged[i] = False


_MEM_POOL: dict[int, MatchMemory] = {}
_OUT_INPUTS: list[int] = [0] * 11
_OUT_CURVES: list[int] = [0] * 11


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _get_mem(match_id: int, team_size: int) -> MatchMemory:
    mem = _MEM_POOL.get(match_id)
    if mem is None:
        mem = MatchMemory(team_size)
        _MEM_POOL[match_id] = mem
    return mem


def init_fn(cfg: sdk.InitConfig) -> None:
    global _CFG, _PRED, _OUT_INPUTS, _OUT_CURVES
    _CFG = cfg
    _PRED = sdk.BallPredictor(cfg, max_ticks=64)
    _MEM_POOL.clear()
    _OUT_INPUTS = [0] * cfg.team_size
    _OUT_CURVES = [0] * cfg.team_size


def reset_fn(match_ids: list[int], cfg: sdk.InitConfig) -> None:
    for mid in match_ids:
        _MEM_POOL.pop(mid, None)


def _trace_outdoor_shot(
    bx: float,
    by: float,
    vx0: float,
    vy0: float,
    omega0: float,
    cfg: sdk.InitConfig,
    opp_p: list[sdk.PlayerView] | None = None,
    opp_gk: sdk.PlayerView | None = None,
) -> tuple[bool, float, int, float]:
    """Fast zero-alloc stride-3 Magnus shot tracer with NO sideline bounces (OOB -> False).

    Returns `(hits_goal, cross_y, cross_tick, min_non_gk_clearance)`.
    """
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    br = sdk.BALL_RADIUS
    mouth_lim = gh - br - 9.0
    top_oob = -ph - br * 0.5
    bot_oob = ph + br * 0.5

    stride = 3
    mag_c = cfg.magnus_coef * stride
    damp3 = sdk.BALL_DAMPING ** stride
    spin_damp3 = cfg.spin_damping ** stride
    curve_on = cfg.curve_shots_enabled

    x = bx
    y = by
    vx = vx0
    vy = vy0
    omega = omega0 if curve_on else 0.0
    t = 0
    min_clr = 999.0
    block_r = sdk.PLAYER_RADIUS + br

    for _ in range(24):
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

        if y < top_oob or y > bot_oob:
            return False, y, t, min_clr

        if opp_p is not None:
            for op in opp_p:
                if op is opp_gk or op.x < bx - 20.0:
                    continue
                d = _HYPOT(op.x - x, op.y - y) - block_r
                if d < min_clr:
                    min_clr = d
                    if min_clr < -6.0:
                        return False, y, t, min_clr

        if x >= pw and x > px:
            frac = (pw - px) / (x - px)
            cross_y = py + (y - py) * frac
            cross_t = t - stride + int(round(frac * stride))
            if -mouth_lim <= cross_y <= mouth_lim:
                return True, cross_y, max(1, cross_t), min_clr
            return False, cross_y, max(1, cross_t), min_clr

        vx *= damp3
        vy *= damp3
        if curve_on and omega != 0.0:
            omega *= spin_damp3
            if -1e-6 < omega < 1e-6:
                omega = 0.0
        if vx * vx + vy * vy < 0.16:
            break

    return False, y, t, min_clr


def _update_offside_tracking(
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    mem: MatchMemory,
) -> float:
    """Track FIFA Law 11 offside line and suspected offside teammates."""
    opps = state.opp_players
    max1 = -1e9
    max2 = -1e9
    for op in opps:
        ox = op.x
        if ox >= max1:
            max2 = max1
            max1 = ox
        elif ox > max2:
            max2 = ox
    second_last = max2 if len(opps) >= 2 else max1
    offside_line = 0.0
    if state.ball.x > offside_line:
        offside_line = state.ball.x
    if second_last > offside_line:
        offside_line = second_last

    if not cfg.soccer_rules_enabled:
        return offside_line

    b = state.ball
    my_p = state.my_players

    if state.phase != mem.last_phase:
        if state.is_our_set_piece:
            mem.no_offside_restart = state.set_piece_kind in (
                sdk.SET_PIECE_THROW_IN,
                sdk.SET_PIECE_CORNER_KICK,
                sdk.SET_PIECE_GOAL_KICK,
            )
            for i in range(len(mem.offside_flagged)):
                mem.offside_flagged[i] = False
        elif state.phase != sdk.PHASE_PLAYING:
            mem.no_offside_restart = False
            for i in range(len(mem.offside_flagged)):
                mem.offside_flagged[i] = False

    kicker_mine = -1
    opp_touched = False
    for i, p in enumerate(my_p):
        if p.kick_cooldown > mem.prev_my_cd[i]:
            kicker_mine = i
            break
    for op in opps:
        if op.kick_cooldown > mem.prev_opp_cd[op.slot]:
            opp_touched = True
            break

    if kicker_mine < 0 and not opp_touched and state.phase == sdk.PHASE_PLAYING:
        dvx = b.vx - mem.prev_bvx * sdk.BALL_DAMPING
        dvy = b.vy - mem.prev_bvy * sdk.BALL_DAMPING
        if dvx * dvx + dvy * dvy > 0.25:
            best_d2 = (sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 5.0) ** 2
            best_is_opp = False
            best_idx = -1
            for i, p in enumerate(my_p):
                d2 = (p.x - b.x) ** 2 + (p.y - b.y) ** 2
                if d2 < best_d2:
                    best_d2 = d2
                    best_is_opp = False
                    best_idx = i
            for op in opps:
                d2 = (op.x - b.x) ** 2 + (op.y - b.y) ** 2
                if d2 < best_d2:
                    best_d2 = d2
                    best_is_opp = True
                    best_idx = 0
            if best_idx >= 0:
                if best_is_opp:
                    opp_touched = True
                else:
                    kicker_mine = best_idx

    if opp_touched:
        mem.no_offside_restart = False
        for i in range(len(mem.offside_flagged)):
            mem.offside_flagged[i] = False
    elif kicker_mine >= 0:
        if mem.no_offside_restart:
            mem.no_offside_restart = False
            for i in range(len(mem.offside_flagged)):
                mem.offside_flagged[i] = False
        else:
            for i, p in enumerate(my_p):
                mem.offside_flagged[i] = (i != kicker_mine) and (p.x > offside_line - 2.0)

    for i, p in enumerate(my_p):
        mem.prev_my_cd[i] = p.kick_cooldown
    for op in opps:
        mem.prev_opp_cd[op.slot] = op.kick_cooldown
    mem.prev_bvx = b.vx
    mem.prev_bvy = b.vy

    return offside_line


def _evaluate_shot(
    p: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    opp_gk: sdk.PlayerView | None,
    low_budget: bool,
) -> tuple[bool, int, int, float]:
    """Evaluate kicking RIGHT NOW toward opponent goal."""
    b = state.ball
    pw = cfg.pitch_half_width
    dx_b = b.x - p.x
    if dx_b <= 0.0:
        return False, 0, 0, -1e9

    dist_goal = pw - b.x
    very_high_gk = opp_gk is not None and opp_gk.x < pw - 140.0
    high_sweeper_gk = opp_gk is not None and opp_gk.x < pw - 95.0
    max_shot_dist = 820.0 if very_high_gk else (760.0 if high_sweeper_gk else 660.0)
    if dist_goal > max_shot_dist:
        return False, 0, 0, -1e9

    tier = sdk.KICK_TIER_POWER if p.stamina >= 0.25 else sdk.KICK_TIER_STANDARD
    curves = (0,) if low_budget else _CURVE_CANDIDATES

    best_score = -1e9
    best_curve = 0

    opp_p = state.opp_players
    gk_x = opp_gk.x if opp_gk is not None else pw - 35.0
    gk_y = opp_gk.y if opp_gk is not None else 0.0
    gk_vx = opp_gk.vx if opp_gk is not None else 0.0
    gk_vy = opp_gk.vy if opp_gk is not None else 0.0
    gk_accel = opp_gk.effective_accel(True) if opp_gk is not None else 0.14

    for c_val in curves:
        nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
            p.x, p.y, b.x, b.y, b.vx, b.vy, b.omega,
            tier=tier,
            curve=c_val,
            stamina=p.stamina,
            attrs=p.attributes,
            stamina_enabled=cfg.stamina_enabled,
            variable_kick_enabled=cfg.variable_kick_enabled,
            curve_shots_enabled=cfg.curve_shots_enabled,
            player_stats_enabled=cfg.player_stats_enabled,
            kick_power_mults=cfg.kick_power_mults,
            kick_spin_carryover=cfg.kick_spin_carryover,
            max_curve_stamina_cost=cfg.max_curve_stamina_cost,
        )
        if nvx <= 1.2:
            continue
        hits, cross_y, cross_t, clr = _trace_outdoor_shot(b.x, b.y, nvx, nvy, nomega, cfg, opp_p, opp_gk)
        if not hits:
            continue
        if clr < 2.0 and dist_goal > 190.0:
            continue

        gk_reach = sdk.time_to_intercept(
            gk_x, gk_y, gk_vx, gk_vy, pw - 16.0, cross_y,
            accel=gk_accel, radius=24.0, max_ticks=min(cross_t + 14, 100),
        )
        gk_margin = 16 if gk_reach is None else (gk_reach - cross_t)

        score = 10.0 + min(gk_margin, 25) * 0.8 + abs(cross_y) * 0.045 + min(clr, 50.0) * 0.12
        if high_sweeper_gk and clr > 6.0:
            score += 2.5
        if c_val != 0 and (cross_y - gk_y) * c_val > 0.0:
            score += 2.2
        if c_val != 0:
            score -= 0.3

        if score > best_score:
            best_score = score
            best_curve = c_val

    thresh = 4.2 if dist_goal < 420.0 else (5.0 if (dist_goal < 520.0 or high_sweeper_gk) else 6.2)
    if best_score > thresh:
        return True, tier, best_curve, best_score

    # Tight-angle Magnus bend fallback inside 420u: TIER_STANDARD bends ~30% sharper than TIER_POWER
    if dist_goal < 420.0 and not low_budget and tier == sdk.KICK_TIER_POWER:
        std_best = -1e9
        std_curve = 0
        for c_val in (-65, 65, -100, 100):
            nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
                p.x, p.y, b.x, b.y, b.vx, b.vy, b.omega,
                tier=sdk.KICK_TIER_STANDARD,
                curve=c_val,
                stamina=p.stamina,
                attrs=p.attributes,
                stamina_enabled=cfg.stamina_enabled,
                variable_kick_enabled=cfg.variable_kick_enabled,
                curve_shots_enabled=cfg.curve_shots_enabled,
                player_stats_enabled=cfg.player_stats_enabled,
                kick_power_mults=cfg.kick_power_mults,
                kick_spin_carryover=cfg.kick_spin_carryover,
                max_curve_stamina_cost=cfg.max_curve_stamina_cost,
            )
            if nvx <= 1.2:
                continue
            hits, cross_y, cross_t, clr = _trace_outdoor_shot(b.x, b.y, nvx, nvy, nomega, cfg, opp_p, opp_gk)
            if not hits:
                continue
            if clr < 4.0 and dist_goal > 190.0:
                continue
            gk_reach = sdk.time_to_intercept(
                gk_x, gk_y, gk_vx, gk_vy, pw - 16.0, cross_y,
                accel=gk_accel, radius=24.0, max_ticks=min(cross_t + 14, 100),
            )
            gk_margin = 16 if gk_reach is None else (gk_reach - cross_t)
            score = 9.5 + min(gk_margin, 25) * 0.8 + abs(cross_y) * 0.045 + min(clr, 50.0) * 0.12
            if (cross_y - gk_y) * c_val > 0.0:
                score += 2.2
            if score > std_best:
                std_best = score
                std_curve = c_val
        if std_best > 5.0:
            return True, sdk.KICK_TIER_STANDARD, std_curve, std_best

    return False, 0, 0, -1e9


def _evaluate_best_pass(
    p: sdk.PlayerView,
    p_idx: int,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    mem: MatchMemory,
    offside_line: float,
    urgent: bool,
) -> tuple[bool, int, float, float, int, int, float]:
    """Evaluate best pass target among onside teammates."""
    b = state.ball
    my_p = state.my_players
    opp_p = state.opp_players
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height

    dx_p = b.x - p.x
    dy_p = b.y - p.y
    d_p = _HYPOT(dx_p, dy_p)
    if d_p < 1e-6:
        return False, -1, 0.0, 0.0, 0, 0, -1e9
    kick_nx = dx_p / d_p
    kick_ny = dy_p / d_p

    best_ev = -1e9
    best_idx = -1
    best_tx = 0.0
    best_ty = 0.0
    best_tier = sdk.KICK_TIER_MEDIUM

    align_min = 0.72 if urgent else 0.85

    for j, tm in enumerate(my_p):
        if j == p_idx:
            continue
        if mem.offside_flagged[j]:
            continue
        if tm.x > offside_line - 6.0 and not mem.no_offside_restart:
            continue

        dist = _HYPOT(tm.x - b.x, tm.y - b.y)
        if dist < 85.0 or dist > 980.0:
            continue

        lead_t = _clamp(dist * 0.055, 6.0, 26.0)
        extra_lead = 145.0 if (j >= SLOT_LW and tm.x > -180.0 and tm.x <= offside_line - 10.0 and b.x < 680.0) else (30.0 if tm.x < pw - 220.0 else 0.0)
        tx = _clamp(tm.x + tm.vx * lead_t + extra_lead, -pw + 70.0, pw - 55.0)
        ty = _clamp(tm.y + tm.vy * lead_t, -ph + 65.0, ph - 65.0)

        pdx = tx - b.x
        pdy = ty - b.y
        p_len = _HYPOT(pdx, pdy)
        if p_len < 60.0:
            continue
        pnx = pdx / p_len
        pny = pdy / p_len

        dot = kick_nx * pnx + kick_ny * pny
        if dot < align_min:
            continue

        clr = sdk.lane_min_clearance(b.x, b.y, tx, ty, opp_p, radius=24.0, pad=36.0)
        if clr < (4.0 if urgent else 15.0):
            continue

        opp_near = 999.0
        for op in opp_p:
            d = _HYPOT(op.x - tx, op.y - ty)
            if d < opp_near:
                opp_near = d

        if p_len < 230.0:
            tier = sdk.KICK_TIER_SOFT
        elif p_len < 470.0:
            tier = sdk.KICK_TIER_MEDIUM
        elif p_len < 740.0:
            tier = sdk.KICK_TIER_STANDARD
        else:
            tier = sdk.KICK_TIER_POWER

        prog = tx - b.x
        ev = prog * 0.016 + min(opp_near, 240.0) * 0.025 + min(clr, 90.0) * 0.03 + dot * 2.0
        if tx > 600.0 and abs(ty) < 260.0:
            ev += 2.8
        if tx < -780.0 and b.x > -720.0:
            ev -= 5.0
        if j == SLOT_GK:
            ev -= 4.0

        if ev > best_ev:
            best_ev = ev
            best_idx = j
            best_tx = tx
            best_ty = ty
            best_tier = tier

    if best_idx >= 0 and best_ev > (0.4 if urgent else 2.0):
        return True, best_idx, best_tx, best_ty, best_tier, 0, best_ev
    return False, -1, 0.0, 0.0, 0, 0, -1e9


def _find_desired_pass_vector(
    p: sdk.PlayerView,
    p_idx: int,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    mem: MatchMemory,
    offside_line: float,
) -> tuple[float, float, bool]:
    """Find best strategic direction `(tx, ty, is_pass)` for approaching behind the ball."""
    b = state.ball
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height

    if b.x > 840.0 and abs(b.y) > 175.0:
        # Wide final-third: cut inside toward far goal corner OR hit wide-open box cutback
        sign_y = 1.0 if b.y > 0.0 else -1.0
        for j, tm in enumerate(state.my_players):
            if j != p_idx and j != SLOT_GK and not mem.offside_flagged[j]:
                if tm.x > 820.0 and abs(tm.y) < 165.0 and tm.x <= offside_line - 6.0:
                    clr_p = sdk.lane_min_clearance(b.x, b.y, tm.x, tm.y, state.opp_players, radius=24.0, pad=36.0)
                    if clr_p > 26.0:
                        return tm.x, tm.y, True
        return pw, -sign_y * 74.0, False

    if b.x > 600.0 and abs(b.y) < 420.0:
        # Check open weak-side box shooter when GK shades ball-side
        if b.x > 640.0 and abs(b.y) > 95.0:
            for j, tm in enumerate(state.my_players):
                if j != p_idx and j != SLOT_GK and not mem.offside_flagged[j]:
                    if tm.x > 680.0 and abs(tm.y) < 220.0 and tm.y * b.y <= 0.0 and tm.x <= offside_line - 6.0:
                        clr_w = sdk.lane_min_clearance(b.x, b.y, tm.x, tm.y, state.opp_players, radius=24.0, pad=36.0)
                        if clr_w > 22.0:
                            return tm.x, tm.y, True
        gy = -82.0 if b.y > 0.0 else 82.0
        clr_goal = sdk.lane_min_clearance(b.x, b.y, pw, gy, state.opp_players, radius=24.0, pad=36.0)
        if clr_goal > 8.0 or b.x > 900.0:
            return pw, gy, False

    best_ev = -1e9
    best_tx = pw - 80.0
    best_ty = _clamp(b.y * 0.5, -220.0, 220.0)
    found_pass = False

    for j, tm in enumerate(state.my_players):
        if j == p_idx or j == SLOT_GK:
            continue
        if mem.offside_flagged[j]:
            continue
        if tm.x > offside_line - 8.0 and not mem.no_offside_restart:
            continue
        dist = _HYPOT(tm.x - b.x, tm.y - b.y)
        if dist < 110.0 or dist > 920.0:
            continue
        tx = _clamp(tm.x + tm.vx * 12.0, -pw + 80.0, pw - 60.0)
        ty = _clamp(tm.y + tm.vy * 12.0, -ph + 70.0, ph - 70.0)
        clr = sdk.lane_min_clearance(b.x, b.y, tx, ty, state.opp_players, radius=24.0, pad=36.0)
        if clr < 16.0:
            continue
        prog = tx - b.x
        if prog < -120.0 and b.x > -400.0:
            continue
        ev = prog * 0.015 + min(clr, 100.0) * 0.03
        if ev > best_ev:
            best_ev = ev
            best_tx = tx
            best_ty = ty
            found_pass = True

    if found_pass and best_ev > 1.7:
        return best_tx, best_ty, True

    aim_y = _clamp(b.y * 0.55, -ph + 150.0, ph - 150.0)
    return _clamp(b.x + 380.0, -pw + 200.0, pw), aim_y, False


def _handle_gk(
    gk: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    mem: MatchMemory,
    pred: sdk.BallPredictor,
    pred_n: int,
) -> tuple[int, int]:
    """Sweeper-Keeper & Angle-Bisector Shot-Stopper (Slot 0)."""
    b = state.ball
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    opp_p = state.opp_players

    if sdk.can_kick(gk.x, gk.y, b.x, b.y, kick_cooldown=gk.kick_cooldown):
        dx_b = b.x - gk.x
        dy_b = b.y - gk.y
        d_b = _HYPOT(dx_b, dy_b)
        knx = dx_b / d_b if d_b > 1e-6 else 1.0
        kny = dy_b / d_b if d_b > 1e-6 else 0.0

        opp_close = 999.0
        for op in opp_p:
            d = _HYPOT(op.x - b.x, op.y - b.y)
            if d < opp_close:
                opp_close = d

        if knx > 0.20 or opp_close < 80.0:
            best_ev = -1e9
            best_tier = sdk.KICK_TIER_POWER
            for j in range(1, len(state.my_players)):
                tm = state.my_players[j]
                if tm.x < b.x + 60.0:
                    continue
                tx = tm.x + tm.vx * 14.0
                ty = _clamp(tm.y + tm.vy * 14.0, -ph + 75.0, ph - 75.0)
                pdx = tx - b.x
                pdy = ty - b.y
                plen = _HYPOT(pdx, pdy)
                if plen < 120.0:
                    continue
                dot = (knx * pdx + kny * pdy) / plen
                if dot < 0.85:
                    continue
                clr = sdk.lane_min_clearance(b.x, b.y, tx, ty, opp_p, radius=26.0, pad=40.0)
                if clr < 24.0:
                    continue
                ev = dot * 3.0 + min(clr, 90.0) * 0.04 + (tx - b.x) * 0.005
                if ev > best_ev:
                    best_ev = ev
                    best_tier = sdk.KICK_TIER_STANDARD if plen < 680.0 else sdk.KICK_TIER_POWER
            if best_ev > 1.0:
                return sdk.INPUT_KICK | (best_tier << sdk.KICK_POWER_SHIFT), 0
            if knx > 0.10:
                return sdk.KICK_BITS_POWER, 0

    gk_tti = mem.my_tti[SLOT_GK]
    gk_ix = mem.my_ix[SLOT_GK]
    gk_iy = mem.my_iy[SLOT_GK]
    opp_tti = mem.opp_best_tti

    shot_threat = False
    shot_cross_y = b.y
    if b.vx < -0.5 or b.x < -760.0:
        xs = pred.xs
        ys = pred.ys
        line_x = -pw + (32.0 if b.x > -900.0 else 26.0)
        for t in range(1, pred_n + 1):
            if xs[t] <= line_x:
                shot_threat = True
                shot_cross_y = ys[t]
                break

    if shot_threat and abs(shot_cross_y) <= gh + 55.0:
        target_y = _clamp(shot_cross_y, -gh + 24.0, gh - 24.0)
        sprint = (abs(gk.y - target_y) > 6.0 or gk.x > -pw + 85.0) and gk.stamina > 0.08
        bits = sdk.steer_to_point(
            gk.x, gk.y, gk.vx, gk.vy,
            -pw + 26.0, target_y,
            deadband=1.5,
            sprint=sprint,
        )
        return bits, 0

    # Active close-range box challenge when ball enters goal box under opponent dribble
    if b.x < -940.0 and abs(b.y) < 220.0 and b.vx < 0.3:
        tx = _clamp(b.x - 16.0, -pw + 20.0, -940.0)
        ty = _clamp(b.y, -gh + 24.0, gh - 24.0)
        bits = sdk.steer_to_point(
            gk.x, gk.y, gk.vx, gk.vy,
            tx, ty,
            tvx=b.vx * 0.4, tvy=b.vy * 0.4,
            sprint=gk.stamina > 0.12,
        )
        return bits, 0

    safe_sweep = (
        gk_tti <= 36
        and gk_ix < -pw + 300.0
        and abs(gk_iy) < 280.0
        and (
            (gk_ix <= -pw + 185.0 and gk_tti <= opp_tti + 1)
            or (gk_ix > -pw + 185.0 and gk_tti <= opp_tti - 4)
        )
    )
    if safe_sweep:
        tx = gk_ix - 14.0
        ty = gk_iy
        sprint = gk_tti > 5 and gk.stamina > 0.16
        bits = sdk.steer_to_point(
            gk.x, gk.y, gk.vx, gk.vy,
            tx, ty,
            tvx=b.vx * 0.4, tvy=b.vy * 0.4,
            sprint=sprint,
        )
        return bits, 0

    if b.x > 250.0 and b.vx > -1.0 and opp_tti > 16:
        home_x = _clamp(-pw + 300.0 + (b.x - 250.0) * 0.18, -920.0, -720.0)
        home_y = _clamp(b.y * 0.18, -70.0, 70.0)
        bits = sdk.steer_to_point(
            gk.x, gk.y, gk.vx, gk.vy,
            home_x, home_y,
            deadband=16.0,
            sprint=False,
        )
        return bits, 0

    gx = -pw
    dx = b.x - gx
    dy = b.y
    dist = _HYPOT(dx, dy)
    if dist < 1.0:
        dist = 1.0
    depth = _clamp(30.0 + (1.0 - _clamp((b.x + pw) / 900.0, 0.0, 1.0)) * 40.0, 30.0, 70.0)
    if b.x < -940.0 and abs(b.y) < 220.0 and opp_tti < gk_tti:
        depth = _clamp(dist * 0.30, 38.0, 92.0)
    tx = _clamp(gx + (dx / dist) * depth, -pw + 24.0, -pw + 110.0)
    ty = _clamp((dy / dist) * depth, -gh + 26.0, gh - 26.0)

    urgent_reposition = _HYPOT(tx - gk.x, ty - gk.y) > 65.0 and b.x < -450.0
    bits = sdk.steer_to_point(
        gk.x, gk.y, gk.vx, gk.vy,
        tx, ty,
        deadband=8.0,
        sprint=urgent_reposition and gk.stamina > 0.18,
    )
    return bits, 0


def _set_zone(mem: MatchMemory, slot: int, x: float, y: float, sprint: bool, db: float) -> None:
    mem.targets_x[slot] = x
    mem.targets_y[slot] = y
    mem.targets_sprint[slot] = sprint
    mem.targets_deadband[slot] = db


def _pick_unblocked_taker(
    sx: float,
    sy: float,
    my_p: list[sdk.PlayerView],
    opp_p: list[sdk.PlayerView],
    preferred: tuple[int, ...],
) -> int:
    """Pick closest teammate to set-piece spot, heavily penalizing paths blocked by opponent barrier wall."""
    best_slot = preferred[0]
    best_cost = 1e9
    n_p = len(my_p)
    for s in range(1, n_p):
        p = my_p[s]
        d = _HYPOT(p.x - sx, p.y - sy)
        clr = sdk.lane_min_clearance(p.x, p.y, sx, sy, opp_p, radius=24.0, pad=36.0)
        cost = d
        if clr < 10.0:
            cost += 550.0
        if s in preferred:
            cost -= 45.0
        if cost < best_cost:
            best_cost = cost
            best_slot = s
    return best_slot


def _handle_our_set_piece(
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    mem: MatchMemory,
    offside_line: float,
    out_inputs: list[int],
    out_curves: list[int],
) -> None:
    """Handle Goal Kick, Throw-In, Corner Kick, and Offside Free Kick with barrier-routing & anti-touch-OOB."""
    mem.set_piece_ticks += 1
    kind = state.set_piece_kind
    sx = state.set_piece_spot_x
    sy = state.set_piece_spot_y
    b = state.ball
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    my_p = state.my_players
    opp_p = state.opp_players
    n_p = len(my_p)
    sign_y = -1.0 if sy < 0.0 else 1.0

    # 1. Choose & stabilize legal taker (re-pick if blocked by opponent barrier wall!)
    if kind == sdk.SET_PIECE_GOAL_KICK:
        taker_slot = SLOT_GK
    elif kind == sdk.SET_PIECE_CORNER_KICK:
        pref = (SLOT_LW, SLOT_LB, SLOT_LCM) if sy < 0.0 else (SLOT_RW, SLOT_RB, SLOT_RCM)
        if mem.sp_taker_slot <= 0 or (mem.set_piece_ticks % 45 == 0 and _HYPOT(my_p[mem.sp_taker_slot].x - sx, my_p[mem.sp_taker_slot].y - sy) > 95.0):
            mem.sp_taker_slot = _pick_unblocked_taker(sx, sy, my_p, opp_p, pref)
        taker_slot = mem.sp_taker_slot
    elif kind == sdk.SET_PIECE_THROW_IN:
        pref = (SLOT_LB, SLOT_LW, SLOT_LCM) if sy < 0.0 else (SLOT_RB, SLOT_RW, SLOT_RCM)
        if mem.sp_taker_slot <= 0 or (mem.set_piece_ticks % 45 == 0 and _HYPOT(my_p[mem.sp_taker_slot].x - sx, my_p[mem.sp_taker_slot].y - sy) > 95.0):
            mem.sp_taker_slot = _pick_unblocked_taker(sx, sy, my_p, opp_p, pref)
        taker_slot = mem.sp_taker_slot
    else:
        pref = (SLOT_CDM, SLOT_LCM, SLOT_RCM)
        if mem.sp_taker_slot <= 0 or (mem.set_piece_ticks % 45 == 0 and _HYPOT(my_p[mem.sp_taker_slot].x - sx, my_p[mem.sp_taker_slot].y - sy) > 95.0):
            mem.sp_taker_slot = _pick_unblocked_taker(sx, sy, my_p, opp_p, pref)
        taker_slot = mem.sp_taker_slot

    # 2. Position non-taker teammates cleanly (INCLUDING GK!)
    _assign_open_play_zones(state, cfg, mem, offside_line, we_have_control=True)

    if kind == sdk.SET_PIECE_GOAL_KICK:
        _set_zone(mem, SLOT_LB, -740.0, -440.0, False, 14.0)
        _set_zone(mem, SLOT_RB, -740.0, 440.0, False, 14.0)
        _set_zone(mem, SLOT_LCB, -900.0, -240.0 if sy >= 0.0 else -320.0, False, 14.0)
        _set_zone(mem, SLOT_RCB, -900.0, 240.0 if sy <= 0.0 else 320.0, False, 14.0)
        _set_zone(mem, SLOT_CDM, -560.0, -sign_y * 70.0, False, 14.0)
        _set_zone(mem, SLOT_LCM, -380.0, -260.0, False, 14.0)
        _set_zone(mem, SLOT_RCM, -380.0, 260.0, False, 14.0)
        _set_zone(mem, SLOT_LW, 20.0, -400.0, False, 16.0)
        _set_zone(mem, SLOT_ST, 220.0, 0.0, False, 16.0)
        _set_zone(mem, SLOT_RW, 20.0, 400.0, False, 16.0)
    elif kind == sdk.SET_PIECE_CORNER_KICK:
        _set_zone(mem, SLOT_ST, 1065.0, -sign_y * 20.0, False, 10.0)
        other_w = SLOT_RW if taker_slot == SLOT_LW else SLOT_LW
        _set_zone(mem, other_w, 1030.0, -sign_y * 105.0, False, 10.0)
        _set_zone(mem, SLOT_LCM if sy < 0.0 else SLOT_RCM, 1085.0, sign_y * 85.0, False, 10.0)
        _set_zone(mem, SLOT_RCM if sy < 0.0 else SLOT_LCM, 890.0, sign_y * 45.0, False, 12.0)
        _set_zone(mem, SLOT_LB if sy < 0.0 else SLOT_RB, 920.0, sign_y * 360.0, False, 14.0)
        _set_zone(mem, SLOT_RB if sy < 0.0 else SLOT_LB, 540.0, -sign_y * 220.0, False, 16.0)
        _set_zone(mem, SLOT_CDM, 650.0, 0.0, False, 16.0)
        _set_zone(mem, SLOT_LCB, 420.0, -140.0, False, 16.0)
        _set_zone(mem, SLOT_RCB, 420.0, 140.0, False, 16.0)
        _set_zone(mem, SLOT_GK, -980.0, 0.0, False, 18.0)
    elif kind == sdk.SET_PIECE_THROW_IN:
        in_y = -sign_y
        sup1 = SLOT_LCM if sy < 0.0 else SLOT_RCM
        if sup1 == taker_slot:
            sup1 = SLOT_CDM
        _set_zone(mem, sup1, _clamp(sx + 140.0, -pw + 130.0, pw - 130.0), sy + in_y * 220.0, False, 10.0)
        sup2 = SLOT_CDM if sup1 != SLOT_CDM else SLOT_LCM
        if sup2 == taker_slot:
            sup2 = SLOT_LCB
        _set_zone(mem, sup2, _clamp(sx - 180.0, -pw + 150.0, pw - 220.0), sy + in_y * 200.0, False, 12.0)
        _set_zone(mem, SLOT_ST, _clamp(sx + 340.0, 0.0, pw - 160.0), sy + in_y * 320.0, False, 14.0)

    # 3. Compute safe inward kick target
    taker = my_p[taker_slot]
    target_x = 0.0
    target_y = 0.0
    kick_tier = sdk.KICK_TIER_STANDARD
    kick_curve = 0

    if kind == sdk.SET_PIECE_CORNER_KICK:
        edge_tm = my_p[SLOT_RCM if sy < 0.0 else SLOT_LCM]
        edge_clr = sdk.lane_min_clearance(sx, sy, edge_tm.x, edge_tm.y, opp_p, radius=24.0, pad=36.0)
        short_tm = my_p[SLOT_LB if sy < 0.0 else SLOT_RB]
        short_clr = sdk.lane_min_clearance(sx, sy, short_tm.x, short_tm.y, opp_p, radius=24.0, pad=36.0)
        if mem.set_piece_ticks >= 20 and edge_clr > 38.0 and 820.0 < edge_tm.x < 1020.0:
            target_x = edge_tm.x
            target_y = edge_tm.y
            kick_tier = sdk.KICK_TIER_MEDIUM
        elif mem.set_piece_ticks >= 22 and short_clr > 55.0 and 840.0 < short_tm.x < 1120.0:
            target_x = short_tm.x
            target_y = short_tm.y
            kick_tier = sdk.KICK_TIER_MEDIUM
        else:
            target_x = 1005.0
            target_y = -sign_y * 35.0
            kick_tier = sdk.KICK_TIER_STANDARD
            kick_curve = -85 if sy < 0.0 else 85
    elif kind == sdk.SET_PIECE_GOAL_KICK:
        best_ev = -1e9
        target_x = -250.0
        target_y = sign_y * 360.0
        kick_tier = sdk.KICK_TIER_POWER
        for j in range(1, n_p):
            tm = my_p[j]
            # Never pass across the face of our own penalty box
            if tm.x < -520.0 and abs(tm.y - sy) > 210.0:
                continue
            clr = sdk.lane_min_clearance(sx, sy, tm.x, tm.y, opp_p, radius=28.0, pad=40.0)
            if clr < 42.0:
                continue
            d = _HYPOT(tm.x - sx, tm.y - sy)
            ev = min(clr, 120.0) * 0.06 + (tm.x - sx) * 0.005 + (1.5 if tm.y * sign_y > 180.0 else 0.0)
            if ev > best_ev:
                best_ev = ev
                target_x = tm.x
                target_y = tm.y
                kick_tier = sdk.KICK_TIER_MEDIUM if d < 460.0 else (sdk.KICK_TIER_STANDARD if d < 780.0 else sdk.KICK_TIER_POWER)
    elif kind == sdk.SET_PIECE_THROW_IN:
        in_y = -sign_y
        best_ev = -1e9
        target_x = _clamp(sx + 140.0, -pw + 150.0, pw - 150.0)
        target_y = sy + in_y * 240.0
        kick_tier = sdk.KICK_TIER_MEDIUM
        for j in range(1, n_p):
            if j == taker_slot:
                continue
            tm = my_p[j]
            if abs(tm.y) > ph - 85.0 or tm.x > pw - 85.0:
                continue
            dx_t = tm.x - sx
            dy_t = tm.y - sy
            d = _HYPOT(dx_t, dy_t)
            if d < 120.0 or d > 820.0:
                continue
            # Require strictly inward angle (> ~15 deg inward from sideline)
            if (dy_t * in_y) / d < 0.28:
                continue
            clr = sdk.lane_min_clearance(sx, sy, tm.x, tm.y, opp_p, radius=24.0, pad=36.0)
            if clr < 16.0:
                continue
            ev = min(clr, 90.0) * 0.04 + dx_t * 0.008
            if ev > best_ev:
                best_ev = ev
                target_x = tm.x
                target_y = tm.y
                kick_tier = sdk.KICK_TIER_SOFT if d < 220.0 else (sdk.KICK_TIER_MEDIUM if d < 480.0 else sdk.KICK_TIER_STANDARD)
    else:
        best_ev = -1e9
        target_x = _clamp(sx + 250.0, -pw + 150.0, offside_line - 20.0)
        target_y = _clamp(sy * 0.5, -ph + 120.0, ph - 120.0)
        for j in range(1, n_p):
            if j == taker_slot:
                continue
            tm = my_p[j]
            if tm.x > offside_line - 12.0:
                continue
            d = _HYPOT(tm.x - sx, tm.y - sy)
            if d < 140.0 or d > 760.0:
                continue
            clr = sdk.lane_min_clearance(sx, sy, tm.x, tm.y, opp_p, radius=24.0, pad=36.0)
            if clr < 16.0:
                continue
            ev = min(clr, 90.0) * 0.04 + (tm.x - sx) * 0.008
            if ev > best_ev:
                best_ev = ev
                target_x = tm.x
                target_y = tm.y
                kick_tier = sdk.KICK_TIER_MEDIUM if d < 440.0 else sdk.KICK_TIER_STANDARD

    dx = target_x - sx
    dy = target_y - sy
    dlen = _HYPOT(dx, dy)
    ux, uy = (dx / dlen, dy / dlen) if dlen > 1e-6 else (1.0, 0.0)

    max_ox = pw + 60.0
    max_oy = ph + 60.0
    stage_x = _clamp(sx - ux * 30.0, -max_ox, max_ox)
    stage_y = _clamp(sy - uy * 30.0, -max_oy, max_oy)

    t_dx = sx - taker.x
    t_dy = sy - taker.y
    t_dist = _HYPOT(t_dx, t_dy)
    dot_align = ((t_dx * ux + t_dy * uy) / t_dist) if t_dist > 1e-6 else 0.0
    on_wrong_side = (t_dx * ux + t_dy * uy) < 4.0

    wait_ticks = 12 if kind == sdk.SET_PIECE_THROW_IN else (30 if kind == sdk.SET_PIECE_GOAL_KICK else 18)

    for s in range(n_p):
        p = my_p[s]
        out_curves[s] = 0
        if s == taker_slot:
            # Fail-safe: if stuck > 95 ticks, drive directly behind ball along inward normal and kick
            if mem.set_piece_ticks >= 95:
                if sdk.can_kick(p.x, p.y, b.x, b.y, kick_cooldown=p.kick_cooldown) and not on_wrong_side:
                    out_inputs[s] = sdk.INPUT_KICK | (kick_tier << sdk.KICK_POWER_SHIFT)
                    out_curves[s] = kick_curve
                else:
                    out_inputs[s] = sdk.steer_to_point(
                        p.x, p.y, p.vx, p.vy,
                        _clamp(sx - ux * 20.0, -max_ox, max_ox),
                        _clamp(sy - uy * 20.0, -max_oy, max_oy),
                        sprint=False,
                    )
            # 1) If already aligned behind ball & waited -> strike!
            elif (mem.set_piece_ticks >= wait_ticks and dot_align >= 0.88 and not on_wrong_side) or (
                mem.set_piece_ticks >= 54 and dot_align >= 0.65 and not on_wrong_side
            ):
                if sdk.can_kick(p.x, p.y, b.x, b.y, kick_cooldown=p.kick_cooldown):
                    out_inputs[s] = sdk.INPUT_KICK | (kick_tier << sdk.KICK_POWER_SHIFT)
                    out_curves[s] = kick_curve
                else:
                    out_inputs[s] = sdk.steer_to_point(
                        p.x, p.y, p.vx, p.vy,
                        _clamp(sx - ux * 18.0, -max_ox, max_ox),
                        _clamp(sy - uy * 18.0, -max_oy, max_oy),
                        sprint=False,
                    )
            # 2) Anti-passive-touch arc: guaranteed strictly on the CORRECT side of strike plane!
            elif on_wrong_side and t_dist < 68.0:
                if kind == sdk.SET_PIECE_THROW_IN:
                    # Strictly behind ball along ux AND on outer apron (sum >= 32*uy + 36*ux^2 > 0)
                    arc_x = _clamp(sx - ux * 38.0, -max_ox, max_ox)
                    arc_y = _clamp(sy + sign_y * 34.0, -max_oy, max_oy)
                elif kind == sdk.SET_PIECE_CORNER_KICK:
                    arc_x = _clamp(pw + 38.0, -max_ox, max_ox)
                    arc_y = _clamp(sy + sign_y * 38.0, -max_oy, max_oy)
                else:
                    perp_sign = 1.0 if ((p.x - sx) * (-uy) + (p.y - sy) * ux) >= 0.0 else -1.0
                    arc_x = _clamp(sx - ux * 32.0 + (-uy) * perp_sign * 34.0, -max_ox, max_ox)
                    arc_y = _clamp(sy - uy * 32.0 + ux * perp_sign * 34.0, -max_oy, max_oy)
                out_inputs[s] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, arc_x, arc_y, sprint=False)
            # 3) Long-range barrier avoidance: if opponent wall blocks straight line to stage, route around!
            elif t_dist > 75.0 and sdk.lane_min_clearance(p.x, p.y, stage_x, stage_y, opp_p, radius=24.0, pad=36.0) < 8.0:
                detour_x = _clamp(sx - 195.0, -max_ox, max_ox)
                detour_y = _clamp(sy - sign_y * 110.0, -max_oy, max_oy)
                if kind == sdk.SET_PIECE_CORNER_KICK:
                    detour_x = _clamp(pw + 40.0, -max_ox, max_ox)
                    detour_y = _clamp(sy + sign_y * 40.0, -max_oy, max_oy)
                out_inputs[s] = sdk.steer_to_point(
                    p.x, p.y, p.vx, p.vy,
                    detour_x, detour_y,
                    sprint=(p.stamina > 0.30),
                )
            else:
                out_inputs[s] = sdk.steer_to_point(
                    p.x, p.y, p.vx, p.vy,
                    stage_x, stage_y,
                    deadband=3.0,
                    sprint=(t_dist > 95.0 and p.stamina > 0.30),
                )
        else:
            out_inputs[s] = sdk.steer_to_point(
                p.x, p.y, p.vx, p.vy,
                mem.targets_x[s], mem.targets_y[s],
                deadband=mem.targets_deadband[s],
                sprint=False,
            )


def _handle_opp_set_piece(
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    mem: MatchMemory,
    offside_line: float,
    out_inputs: list[int],
    out_curves: list[int],
) -> None:
    """Compact defensive shape respecting the 165-unit barrier during opponent set pieces."""
    sx = state.set_piece_spot_x
    sy = state.set_piece_spot_y
    kind = state.set_piece_kind
    pw = cfg.pitch_half_width
    barrier_r = cfg.set_piece_barrier_radius + sdk.PLAYER_RADIUS + 10.0

    _assign_open_play_zones(state, cfg, mem, offside_line, we_have_control=False)

    if kind == sdk.SET_PIECE_CORNER_KICK:
        sign_y = -1.0 if sy < 0.0 else 1.0
        _set_zone(mem, SLOT_GK, -pw + 26.0, sign_y * 32.0, False, 8.0)
        _set_zone(mem, SLOT_LCB, -1085.0, -55.0, False, 10.0)
        _set_zone(mem, SLOT_RCB, -1085.0, 55.0, False, 10.0)
        _set_zone(mem, SLOT_LB if sy < 0.0 else SLOT_RB, -1020.0, sign_y * 175.0, False, 10.0)
        _set_zone(mem, SLOT_RB if sy < 0.0 else SLOT_LB, -1090.0, -sign_y * 125.0, False, 10.0)
        _set_zone(mem, SLOT_CDM, -940.0, 0.0, False, 12.0)
        _set_zone(mem, SLOT_LCM, -915.0 if sy < 0.0 else -880.0, -210.0 if sy < 0.0 else -180.0, False, 10.0)
        _set_zone(mem, SLOT_RCM, -915.0 if sy >= 0.0 else -880.0, 210.0 if sy >= 0.0 else 180.0, False, 10.0)
        _set_zone(mem, SLOT_LW, -520.0, -300.0, False, 16.0)
        _set_zone(mem, SLOT_ST, -240.0, 0.0, False, 16.0)
        _set_zone(mem, SLOT_RW, -520.0, 300.0, False, 16.0)

    for s, p in enumerate(state.my_players):
        tx = mem.targets_x[s]
        ty = mem.targets_y[s]
        dx = tx - sx
        dy = ty - sy
        d = _HYPOT(dx, dy)
        if d < barrier_r:
            if d > 1e-4:
                tx = sx + (dx / d) * barrier_r
                ty = sy + (dy / d) * barrier_r
            else:
                tx = sx - barrier_r
        out_inputs[s] = sdk.steer_to_point(
            p.x, p.y, p.vx, p.vy,
            tx, ty,
            deadband=mem.targets_deadband[s],
            sprint=False,
        )
        out_curves[s] = 0


def _assign_open_play_zones(
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    mem: MatchMemory,
    offside_line: float,
    we_have_control: bool,
) -> None:
    """Compute 11v11 zonal anchor coordinates for all 11 players (including GK!)."""
    b = state.ball
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    bx = b.x
    by = b.y
    wing_shift = _clamp(by * 0.28, -160.0, 160.0)

    # Always set GK safe fallback zone so GK never drifts out of goal on restarts
    _set_zone(mem, SLOT_GK, -pw + 46.0, _clamp(by * 0.25, -gh + 32.0, gh - 32.0), False, 10.0)

    if we_have_control:
        rest_x = _clamp(bx - 330.0, -960.0, 180.0)
        ball_on_top = by < 0.0

        if ball_on_top:
            _set_zone(mem, SLOT_LB, _clamp(bx + 100.0, -520.0, 840.0), -ph + 95.0, False, 14.0)
            _set_zone(mem, SLOT_LCB, rest_x, -210.0, False, 16.0)
            _set_zone(mem, SLOT_RCB, rest_x - 20.0, 40.0, False, 16.0)
            _set_zone(mem, SLOT_RB, rest_x + 15.0, 260.0, False, 16.0)
        else:
            _set_zone(mem, SLOT_LB, rest_x + 15.0, -260.0, False, 16.0)
            _set_zone(mem, SLOT_LCB, rest_x - 20.0, -40.0, False, 16.0)
            _set_zone(mem, SLOT_RCB, rest_x, 210.0, False, 16.0)
            _set_zone(mem, SLOT_RB, _clamp(bx + 100.0, -520.0, 840.0), ph - 95.0, False, 14.0)

        piv_x = _clamp(bx - 180.0, -620.0, 440.0)
        _set_zone(mem, SLOT_CDM, piv_x, _clamp(by * 0.35 - (55.0 if ball_on_top else -55.0), -200.0, 200.0), False, 12.0)

        onside_cap = min(offside_line - 12.0, pw - 75.0)
        if ball_on_top:
            _set_zone(mem, SLOT_LCM, _clamp(bx + 170.0, -220.0, min(onside_cap, 950.0)), -230.0, False, 12.0)
            _set_zone(mem, SLOT_RCM, piv_x + 80.0, 140.0, False, 14.0)
        else:
            _set_zone(mem, SLOT_LCM, piv_x + 80.0, -140.0, False, 14.0)
            _set_zone(mem, SLOT_RCM, _clamp(bx + 170.0, -220.0, min(onside_cap, 950.0)), 230.0, False, 12.0)

        if bx > 680.0:
            # Final-third box cutbacks & Segundo Palo far-post runs (stay aggressive & onside!)
            sign_by = 1.0 if by >= 0.0 else -1.0
            st_x = _clamp(bx + 200.0, 760.0, onside_cap)
            st_y = -sign_by * 22.0
            far_x = _clamp(bx + 210.0, 740.0, onside_cap)
            if ball_on_top:
                _set_zone(mem, SLOT_LW, _clamp(bx - 120.0, 560.0, 960.0), -250.0, False, 12.0)
                _set_zone(mem, SLOT_RW, far_x, 82.0, False, 10.0)
                _set_zone(mem, SLOT_LCM, _clamp(bx - 160.0, 520.0, 920.0), -40.0, False, 12.0)
            else:
                _set_zone(mem, SLOT_LW, far_x, -82.0, False, 10.0)
                _set_zone(mem, SLOT_RW, _clamp(bx - 120.0, 560.0, 960.0), 250.0, False, 12.0)
                _set_zone(mem, SLOT_RCM, _clamp(bx - 160.0, 520.0, 920.0), 40.0, False, 12.0)
            _set_zone(mem, SLOT_ST, st_x, st_y, False, 10.0)
        else:
            fwd_x = _clamp(bx + 320.0, -20.0, onside_cap)
            st_x = _clamp(bx + 380.0, 100.0, onside_cap)
            st_y = _clamp(by * 0.25, -105.0, 105.0)

            lw_y = -280.0 if ball_on_top else -ph + 130.0
            rw_y = ph - 130.0 if ball_on_top else 280.0
            _set_zone(mem, SLOT_LW, fwd_x, lw_y, False, 12.0)
            _set_zone(mem, SLOT_ST, st_x, st_y, False, 12.0)
            _set_zone(mem, SLOT_RW, fwd_x, rw_y, False, 12.0)
    else:
        nearest_my_ball = 999.0
        for p in state.my_players:
            d = _HYPOT(p.x - bx, p.y - by)
            if d < nearest_my_ball:
                nearest_my_ball = d

        trap_step = 0.0
        if -520.0 < bx < 450.0:
            if b.vx > 0.7 or nearest_my_ball < 95.0:
                trap_step = 55.0
            elif nearest_my_ball > 155.0 and b.vx < -0.6:
                trap_step = -85.0

        def_x = _clamp(bx - 240.0 + trap_step, -1040.0, -140.0)
        if bx < -960.0:
            def_x = _clamp(bx - 65.0, -1150.0, -980.0)
        elif bx < -620.0:
            def_x = _clamp(bx - 130.0, -1090.0, -780.0)

        fb_x = _clamp(def_x + 15.0, -1145.0, -110.0)
        lb_x = -1140.0 if (bx < -960.0 and by < 0.0) else fb_x
        lb_y = -185.0 if (bx < -960.0 and by < 0.0) else _clamp(-320.0 + wing_shift, -490.0, -160.0)
        rb_x = -1140.0 if (bx < -960.0 and by >= 0.0) else fb_x
        rb_y = 185.0 if (bx < -960.0 and by >= 0.0) else _clamp(320.0 + wing_shift, 160.0, 490.0)
        _set_zone(mem, SLOT_LB, lb_x, lb_y, False, 12.0)
        _set_zone(mem, SLOT_LCB, def_x, _clamp(-115.0 + wing_shift * 0.75, -240.0, -45.0), False, 12.0)
        _set_zone(mem, SLOT_RCB, def_x, _clamp(115.0 + wing_shift * 0.75, 45.0, 240.0), False, 12.0)
        _set_zone(mem, SLOT_RB, rb_x, rb_y, False, 12.0)

        mid_x = _clamp(def_x + 250.0, -760.0, 160.0)
        wing_def_x = min(_clamp(mid_x + 125.0, -480.0, 260.0), offside_line - 16.0) if bx > -450.0 else (mid_x + 20.0)
        _set_zone(mem, SLOT_LW, wing_def_x, _clamp(-340.0 + wing_shift * 0.85, -500.0, -170.0), False, 14.0)
        _set_zone(mem, SLOT_CDM, mid_x - 25.0, _clamp(-65.0 + wing_shift * 0.65, -210.0, 120.0), False, 12.0)
        _set_zone(mem, SLOT_LCM, mid_x + 15.0, _clamp(65.0 + wing_shift * 0.65, -120.0, 210.0), False, 12.0)
        _set_zone(mem, SLOT_RW, wing_def_x, _clamp(340.0 + wing_shift * 0.85, 170.0, 500.0), False, 14.0)

        front_x = _clamp(mid_x + 260.0, -420.0, min(offside_line - 18.0, 380.0))
        st_def_x = _clamp(max(front_x + 25.0, offside_line - 32.0), -180.0, min(offside_line - 18.0, 380.0)) if bx > -720.0 else (front_x + 25.0)
        _set_zone(mem, SLOT_RCM, front_x - 30.0, _clamp(-110.0 + wing_shift * 0.5, -260.0, 80.0), False, 16.0)
        _set_zone(mem, SLOT_ST, st_def_x, _clamp(90.0 + wing_shift * 0.5, -80.0, 260.0), False, 16.0)


def step_fn(state: sdk.CanonicalState, cfg: sdk.InitConfig):
    b = state.ball
    my_p = state.my_players
    opp_p = state.opp_players
    n_p = len(my_p)
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    mem = _get_mem(state.match_id, cfg.team_size)

    offside_line = _update_offside_tracking(state, cfg, mem)

    if state.phase == sdk.PHASE_GOAL_SCORED or state.phase == sdk.PHASE_FINISHED:
        mem.last_phase = state.phase
        mem.reset_for_restart()
        for i in range(n_p):
            _OUT_INPUTS[i] = sdk.INPUT_NONE
            _OUT_CURVES[i] = 0
        return _OUT_INPUTS, _OUT_CURVES

    if state.is_our_set_piece:
        if state.phase != mem.last_phase or state.set_piece_kind != mem.last_sp_kind:
            mem.set_piece_ticks = 0
            mem.sp_taker_slot = -1
        mem.last_phase = state.phase
        mem.last_sp_kind = state.set_piece_kind
        _handle_our_set_piece(state, cfg, mem, offside_line, _OUT_INPUTS, _OUT_CURVES)
        return _OUT_INPUTS, _OUT_CURVES

    if state.is_opp_set_piece:
        mem.last_phase = state.phase
        mem.last_sp_kind = state.set_piece_kind
        _handle_opp_set_piece(state, cfg, mem, offside_line, _OUT_INPUTS, _OUT_CURVES)
        return _OUT_INPUTS, _OUT_CURVES

    mem.last_phase = state.phase
    mem.last_sp_kind = 0
    mem.set_piece_ticks = 0
    mem.sp_taker_slot = -1

    elapsed_ms = cfg.batch_elapsed_ms()
    low_budget = elapsed_ms > 4.5
    emergency_budget = elapsed_ms > 7.5

    pred_ticks = 28 if (low_budget or (b.x > 240.0 and b.vx > 0.5)) else 48
    pred = _PRED
    assert pred is not None
    pred_n = pred.predict(b.x, b.y, b.vx, b.vy, b.omega, ticks=pred_ticks, stop_on_goal=False)
    xs = pred.xs
    ys = pred.ys

    # Fast O(1) distance pre-filter before table TTI scans (tight 400u radius cuts TTI work ~2x)
    opp_best_tti = 999
    opp_best_slot = 0
    opp_gk: sdk.PlayerView | None = None
    opp_max_x = -1e9
    for j, op in enumerate(opp_p):
        if op.x > opp_max_x:
            opp_max_x = op.x
            opp_gk = op
        dist_b = _HYPOT(op.x - b.x, op.y - b.y)
        if dist_b < 400.0 and not low_budget:
            hit = sdk.time_to_intercept_traj(
                op.x, op.y, op.vx, op.vy, xs, ys, pred_n, accel=0.12, step=2
            )
            t_val = hit[0] if hit is not None else int(dist_b / 2.6) + 12
        else:
            t_val = int(dist_b / 2.8) + 14
        if t_val < opp_best_tti:
            opp_best_tti = t_val
            opp_best_slot = j
    mem.opp_best_tti = opp_best_tti
    mem.opp_best_slot = opp_best_slot

    best_outfield = -1
    best_outfield_score = 1e9
    second_outfield = -1
    second_outfield_score = 1e9

    for i in range(n_p):
        p = my_p[i]
        dist_b = _HYPOT(p.x - b.x, p.y - b.y)
        if (dist_b < 420.0 or i == SLOT_GK) and not emergency_budget:
            hit = sdk.time_to_intercept_traj(
                p.x, p.y, p.vx, p.vy, xs, ys, pred_n,
                accel=p.effective_accel(i == SLOT_GK),
                step=2,
            )
            if hit is not None:
                t_val, ix, iy = hit
            else:
                t_val = int(dist_b / 2.6) + 14
                ix, iy = xs[pred_n], ys[pred_n]
        else:
            t_val = int(dist_b / 2.8) + 14
            ix, iy = xs[pred_n], ys[pred_n]
        mem.my_tti[i] = t_val
        mem.my_ix[i] = ix
        mem.my_iy[i] = iy

        if i == SLOT_GK or mem.offside_flagged[i]:
            continue

        sc = float(t_val)
        if i == mem.primary_slot and mem.primary_hold > 0:
            sc -= 4.0
        if (i == SLOT_LCB or i == SLOT_RCB) and ix > 150.0:
            sc += 8.0
        # Goal-side defender engagement bonus: prevent attackers chasing from behind while CBs retreat!
        if b.x < -150.0 and i <= SLOT_RCM and p.x < b.x - 10.0 and abs(p.y - b.y) < 240.0:
            sc -= 12.0
        if sc < best_outfield_score:
            second_outfield_score = best_outfield_score
            second_outfield = best_outfield
            best_outfield_score = sc
            best_outfield = i
        elif sc < second_outfield_score:
            second_outfield_score = sc
            second_outfield = i

    if state.is_our_kickoff:
        best_outfield = SLOT_ST
    elif best_outfield < 0:
        best_outfield = SLOT_ST

    if best_outfield == mem.primary_slot:
        mem.primary_hold = min(mem.primary_hold + 1, 20)
    else:
        mem.primary_slot = best_outfield
        mem.primary_hold = 1

    prim_slot = mem.primary_slot
    prim_tti = mem.my_tti[prim_slot]

    if b.x < -620.0 and not state.is_our_kickoff:
        instant_ctrl = -1.0
    elif prim_tti + 2 <= opp_best_tti:
        instant_ctrl = 1.0
    elif opp_best_tti <= 8 and b.x < 120.0:
        # Contested ball in our half -> stay in defensive shape (never abandon box for 3-2-5!)
        instant_ctrl = -1.0
    else:
        instant_ctrl = 1.0 if prim_tti <= opp_best_tti else -1.0
    if state.is_our_kickoff:
        instant_ctrl = 1.0
    elif state.is_opp_kickoff:
        instant_ctrl = -1.0
    mem.our_control_ema = mem.our_control_ema * 0.82 + instant_ctrl * 0.18
    contested_own_half = (b.x < -620.0 or (opp_best_tti <= 8 and b.x < 120.0)) and not state.is_our_kickoff
    we_have_control = (not contested_own_half) and (mem.our_control_ema >= 0.0 or prim_tti + 2 <= opp_best_tti)

    gk_bits, gk_curve = _handle_gk(my_p[SLOT_GK], state, cfg, mem, pred, pred_n)
    _OUT_INPUTS[SLOT_GK] = gk_bits
    _OUT_CURVES[SLOT_GK] = gk_curve

    _assign_open_play_zones(state, cfg, mem, offside_line, we_have_control)

    for i in range(1, n_p):
        p = my_p[i]
        _OUT_CURVES[i] = 0

        if mem.offside_flagged[i]:
            retreat_x = min(offside_line - 35.0, mem.targets_x[i])
            _OUT_INPUTS[i] = sdk.steer_to_point(
                p.x, p.y, p.vx, p.vy,
                retreat_x, mem.targets_y[i],
                deadband=10.0,
                sprint=False,
            )
            continue

        if i == prim_slot:
            ix = mem.my_ix[i]
            iy = mem.my_iy[i]
            can_k = sdk.can_kick(p.x, p.y, b.x, b.y, kick_cooldown=p.kick_cooldown)
            opp_near_ball = 999.0
            for op in opp_p:
                d = _HYPOT(op.x - b.x, op.y - b.y)
                if d < opp_near_ball:
                    opp_near_ball = d
            urgent = opp_near_ball < 58.0 or opp_best_tti <= prim_tti + 2

            if can_k and not emergency_budget:
                should_shoot, s_tier, s_curve, _ = _evaluate_shot(p, state, cfg, opp_gk, low_budget)
                if should_shoot:
                    _OUT_INPUTS[i] = sdk.INPUT_KICK | (s_tier << sdk.KICK_POWER_SHIFT)
                    _OUT_CURVES[i] = s_curve
                    continue

                should_pass, _, _, _, p_tier, p_curve, _ = _evaluate_best_pass(
                    p, i, state, cfg, mem, offside_line, urgent
                )
                if should_pass:
                    _OUT_INPUTS[i] = sdk.INPUT_KICK | (p_tier << sdk.KICK_POWER_SHIFT)
                    _OUT_CURVES[i] = p_curve
                    continue

                dx_b = b.x - p.x
                dy_b = b.y - p.y
                d_b = _HYPOT(dx_b, dy_b)
                if b.x < -1040.0 and urgent and d_b > 1e-6:
                    if dx_b >= -0.10 * d_b or (dy_b * b.y > 0.25 * d_b):
                        _OUT_INPUTS[i] = sdk.KICK_BITS_POWER
                        continue
                elif b.x < -680.0 and urgent and d_b > 1e-6:
                    # Safe clearance: forward (+X) OR outward toward touchline (never across own goal!)
                    if dx_b >= 0.30 * d_b or (dx_b >= -0.25 * d_b and dy_b * b.y >= 0.0):
                        _OUT_INPUTS[i] = sdk.KICK_BITS_POWER
                        continue

                if d_b > 1e-6 and (dx_b / d_b) > 0.72 and opp_near_ball > 95.0 and b.speed < 2.3 and b.x < pw - 150.0:
                    _OUT_INPUTS[i] = sdk.KICK_BITS_SOFT
                    continue

            if state.is_our_kickoff:
                cdm = my_p[SLOT_CDM]
                tx_aim, ty_aim = cdm.x, cdm.y
            else:
                tx_aim, ty_aim, _ = _find_desired_pass_vector(p, i, state, cfg, mem, offside_line)

            adx = tx_aim - ix
            ady = ty_aim - iy
            alen = _HYPOT(adx, ady)
            ux, uy = (adx / alen, ady / alen) if alen > 1e-6 else (1.0, 0.0)

            # Fixed-point-free arc-behind geometry
            along = (p.x - ix) * ux + (p.y - iy) * uy
            signed_perp = (p.x - ix) * (-uy) + (p.y - iy) * ux
            wide_final = b.x > 820.0 and abs(b.y) > 150.0
            if along <= 4.0:
                if abs(signed_perp) < 13.0 or (urgent and not wide_final and along <= -8.0):
                    move_x, move_y = ix, iy
                else:
                    move_x = _clamp(ix - ux * 20.0, -pw - 40.0, pw + 40.0)
                    move_y = _clamp(iy - uy * 20.0, -ph - 40.0, ph + 40.0)
            else:
                side_sign = 1.0 if signed_perp >= 0.0 else -1.0
                if abs(signed_perp) < 28.0:
                    move_x = _clamp(ix - ux * 8.0 + (-uy) * side_sign * 38.0, -pw - 40.0, pw + 40.0)
                    move_y = _clamp(iy - uy * 8.0 + ux * side_sign * 38.0, -ph - 40.0, ph + 40.0)
                else:
                    # Strictly behind the ball (along = -26 < 4.0), transitioning cleanly to strike!
                    move_x = _clamp(ix - ux * 26.0 + (-uy) * side_sign * 14.0, -pw - 40.0, pw + 40.0)
                    move_y = _clamp(iy - uy * 26.0 + ux * side_sign * 14.0, -ph - 40.0, ph + 40.0)

            need_sprint = (
                p.stamina > 0.25
                and (
                    abs(prim_tti - opp_best_tti) <= 6
                    or (b.x < -420.0 and not we_have_control and prim_tti > 7)
                    or (b.x > 120.0 and we_have_control and opp_near_ball < 135.0 and p.stamina > 0.38)
                )
            )
            _OUT_INPUTS[i] = sdk.steer_to_point(
                p.x, p.y, p.vx, p.vy,
                move_x, move_y,
                tvx=b.vx * 0.5, tvy=b.vy * 0.5,
                sprint=need_sprint,
            )
            continue

        if i == second_outfield and not we_have_control and b.x < 550.0:
            if b.x < -300.0:
                # Active box/flank confrontation line to block penetration everywhere in our third
                cover_x = _clamp(b.x - 55.0, -pw + 140.0, -300.0)
                cover_y = _clamp(b.y * 0.90, -ph + 70.0, ph - 70.0)
                sprint_rec = p.stamina > 0.25 and _HYPOT(cover_x - p.x, cover_y - p.y) > 40.0
            else:
                cover_x = _clamp(b.x - 135.0, -pw + 120.0, mem.targets_x[i] + 120.0)
                cover_y = _clamp(b.y * 0.78, -ph + 80.0, ph - 80.0)
                sprint_rec = p.stamina > 0.30 and p.x > b.x + 80.0 and b.x < -150.0
            _OUT_INPUTS[i] = sdk.steer_to_point(
                p.x, p.y, p.vx, p.vy,
                cover_x, cover_y,
                deadband=8.0,
                sprint=sprint_rec,
            )
            continue

        tx = mem.targets_x[i]
        ty = mem.targets_y[i]
        db = mem.targets_deadband[i]

        danger_recovery = (
            i <= SLOT_CDM
            and not we_have_control
            and b.x < -150.0
            and p.x > b.x + 90.0
            and p.stamina > 0.30
        )
        breakaway_sprint = (
            i >= SLOT_LW
            and we_have_control
            and b.vx > 1.2
            and p.x < offside_line - 14.0
            and p.x > b.x + 25.0
            and p.stamina > 0.35
        )
        _OUT_INPUTS[i] = sdk.steer_to_point(
            p.x, p.y, p.vx, p.vy,
            tx, ty,
            deadband=db,
            sprint=(danger_recovery or breakaway_sprint),
        )

    return _OUT_INPUTS, _OUT_CURVES


if __name__ == "__main__":
    sdk.validate_roster(ROSTER, team_size=11)
    sdk.run_bot(TEAM_NAME, ROSTER, step_fn, init_fn=init_fn, reset_fn=reset_fn)
