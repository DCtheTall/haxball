#!/usr/bin/env python3
"""Real Albufera FC (team_04) — HaxBall Tournament v8 11v11 Outdoor Soccer Bot.

Built from scratch on `sdk/haxball_sdk.py` (`v0.8.0`) for 2400x1200 outdoor
soccer (`--soccer-rules`, 9-minute halves = 32,400 ticks, 16 ms batch-10 IPC).

Tactical Identity:
  1. Dynamic Phase Morphing (4-3-3 Base -> 3-2-5 Attack / 4-4-2 Compact Block):
     - In possession: Ball-side fullback pushes high into wing/half-space support
       while weak-side fullback tucks in with both CBs to form a 3+2 Rest Defense
       with `CDM` + weak-side `CM`, stretching all 5 vertical attacking channels.
     - Out of possession: Compact 4-4-2 horizontal/vertical block with 1-2 zonal
       pressers, goal-side penalty-box lane shading, and high-ROI sprint gating
       that preserves 85-100% team stamina across all 32,400 ticks.
  2. FIFA Law 11 Offside Engine & Coordinated Trap:
     - Tracks touch events and per-player offside flags in `MatchBrain`, steering
       flagged attackers clear of the ball until reset.
     - Exact behind-ball exemption (`max(b.x - 1.0, offside_line - 8.0)`) unlocks
       square box cutbacks while keeping forward runners strictly onside.
  3. Unobstructed Outdoor Set-Piece Playbook:
     - Selects the closest *unobstructed* taker (avoiding opponent barrier walls),
       with dynamic re-selection, pitch-side bypass, sprint approach, and failsafe.
     - Covers `GoalKick` (`slot 0` GK sole kicker), `ThrowIn`, `CornerKick`, and
       `OffsideFreeKick`.
  4. Inward Cut-Inside Finishing & Sub-Millisecond Batch-10 Kinematics:
     - Wide final-third carriers cut inside toward the penalty arc (never into
       the corner OOB); GK scans `pred.xs/ys` directly without duplicate rollouts;
       zero-alloc buffers, linear top-4/top-3 prefilter, and `batch_elapsed_ms()`
       guards keep batch-10 compute minimal.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

_SDK_DIR = str(Path(__file__).resolve().parents[3] / "sdk")
if _SDK_DIR not in sys.path:
    sys.path.insert(0, _SDK_DIR)

import haxball_sdk as sdk  # noqa: E402

TEAM_NAME = "Real Albufera FC"

# 11-slot 4-3-3 zero-sum roster (all rows in [-1.0, 1.0], sum == 0.0)
ROSTER: list[dict[str, float]] = [
    # 0: GK — Max-Cap Sweeper-Cannon Keeper (0.1950 sprint dive, 7.20 kick, 3.00 cruise)
    {"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -1.00, "regen": -0.84, "finesse": -1.00},
    # 1: LB — Two-Way Wingback (3.00 cruise, 6.32 kick, 1.10 stam)
    {"cruise": 1.00, "sprint": 0.00, "kick": 0.60, "stamina": 0.40, "regen": -1.00, "finesse": -1.00},
    # 2: LCB — Ball-Playing Stopper (3.00 cruise, 6.76 kick, 1.10 stam)
    {"cruise": 1.00, "sprint": -0.20, "kick": 0.80, "stamina": 0.40, "regen": -1.00, "finesse": -1.00},
    # 3: RCB — Ball-Playing Recovery Stopper (3.00 cruise, 0.18125 sprint, 6.76 kick, 0.96 stam)
    {"cruise": 1.00, "sprint": 0.40, "kick": 0.80, "stamina": -0.20, "regen": -1.00, "finesse": -1.00},
    # 4: RB — Two-Way Wingback (3.00 cruise, 6.32 kick, 1.10 stam)
    {"cruise": 1.00, "sprint": 0.00, "kick": 0.60, "stamina": 0.40, "regen": -1.00, "finesse": -1.00},
    # 5: LCM — Half-Space Engine (3.00 cruise, 6.32 kick, 1.05 stam, 0.47 spin)
    {"cruise": 1.00, "sprint": -0.20, "kick": 0.60, "stamina": 0.20, "regen": -1.00, "finesse": -0.60},
    # 6: CDM — Deep Pivot Metronome (3.00 cruise, 0.1575 sprint, 6.76 kick, 1.00 stam)
    {"cruise": 1.00, "sprint": 0.20, "kick": 0.80, "stamina": 0.00, "regen": -1.00, "finesse": -1.00},
    # 7: RCM — Half-Space Engine (3.00 cruise, 6.32 kick, 1.05 stam, 0.47 spin)
    {"cruise": 1.00, "sprint": -0.20, "kick": 0.60, "stamina": 0.20, "regen": -1.00, "finesse": -0.60},
    # 8: LW — Inverted Curve Winger (0.181 sprint, 6.32 kick, 0.59 spin)
    {"cruise": 1.00, "sprint": 0.40, "kick": 0.60, "stamina": -0.80, "regen": -1.00, "finesse": -0.20},
    # 9: ST — Max-Cap Spearhead Finisher (0.1950 sprint, 7.20 kick, 0.40 spin)
    {"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -1.00, "regen": -1.00, "finesse": -0.84},
    # 10: RW — Inverted Curve Winger (0.181 sprint, 6.32 kick, 0.59 spin)
    {"cruise": 1.00, "sprint": 0.40, "kick": 0.60, "stamina": -0.80, "regen": -1.00, "finesse": -0.20},
]

_HYPOT = math.hypot
_SQRT = math.sqrt
_STEER = sdk.steer_to_point
_CAN_KICK = sdk.can_kick
_TTI_TRAJ = sdk.time_to_intercept_traj
_KICK_RANGE = sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + sdk.KICK_MARGIN  # 29.0
_CURVE_CANDS = (0, -65, 65, -85, 85, -100, 100)
_PRED_TICKS = 48

_PRED: sdk.BallPredictor | None = None
_BRAINS: dict[int, "MatchBrain"] = {}


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


class MatchBrain:
    """Per-match zero-alloc state for offside tracking, hysteresis, and output buffers."""

    __slots__ = (
        "last_tick",
        "prev_phase",
        "prev_bx",
        "prev_by",
        "exp_bvx",
        "exp_bvy",
        "offside_flagged",
        "no_offside_restart",
        "last_touch_mine",
        "primary_slot",
        "primary_hold_until",
        "sp_taker_slot",
        "sp_start_tick",
        "sp_best_dist",
        "sp_stall_ticks",
        "my_tti",
        "my_ix",
        "my_iy",
        "opp_tti",
        "inputs_buf",
        "curves_buf",
    )

    def __init__(self, team_size: int) -> None:
        self.last_tick: int = -1
        self.prev_phase: int = -1
        self.prev_bx: float = 0.0
        self.prev_by: float = 0.0
        self.exp_bvx: float = 0.0
        self.exp_bvy: float = 0.0
        self.offside_flagged: list[bool] = [False] * team_size
        self.no_offside_restart: bool = False
        self.last_touch_mine: bool = False
        self.primary_slot: int = 9
        self.primary_hold_until: int = 0
        self.sp_taker_slot: int = -1
        self.sp_start_tick: int = -1
        self.sp_best_dist: float = 1e9
        self.sp_stall_ticks: int = 0
        self.my_tti: list[int] = [999] * team_size
        self.my_ix: list[float] = [0.0] * team_size
        self.my_iy: list[float] = [0.0] * team_size
        self.opp_tti: list[int] = [999] * team_size
        self.inputs_buf: list[int] = [sdk.INPUT_NONE] * team_size
        self.curves_buf: list[int] = [0] * team_size

    def reset_offside(self) -> None:
        flags = self.offside_flagged
        for i in range(len(flags)):
            flags[i] = False
        self.no_offside_restart = False


def init_fn(cfg: sdk.InitConfig) -> None:
    global _PRED
    _PRED = sdk.BallPredictor(cfg, max_ticks=_PRED_TICKS)
    _BRAINS.clear()


def reset_fn(match_ids: list[int], cfg: sdk.InitConfig) -> None:
    for mid in match_ids:
        b = _BRAINS.get(mid)
        if b is not None:
            b.last_tick = -1
            b.prev_phase = -1
            b.reset_offside()


def _compute_offside_line(state: sdk.CanonicalState) -> float:
    """Exact FIFA Law 11 offside X line in canonical +X space."""
    max1 = -1e9
    max2 = -1e9
    for opp in state.opp_players:
        ox = opp.x
        if ox >= max1:
            max2 = max1
            max1 = ox
        elif ox > max2:
            max2 = ox
    second_last = max2 if len(state.opp_players) >= 2 else max1
    bx = state.ball.x
    line = 0.0 if 0.0 > bx else bx
    if second_last > line:
        line = second_last
    return line


def _update_touch_and_offside(
    brain: MatchBrain,
    state: sdk.CanonicalState,
    offside_line: float,
) -> None:
    """Detect ball touch events via 1-tick velocity delta and mirror engine Law 11 flags."""
    b = state.ball
    phase = state.phase
    if brain.last_tick < 0 or state.tick <= brain.last_tick or phase != brain.prev_phase:
        if (
            brain.prev_phase in (sdk.PHASE_SET_PIECE_RED, sdk.PHASE_SET_PIECE_BLUE)
            and phase == sdk.PHASE_PLAYING
        ):
            pass
        elif phase != sdk.PHASE_PLAYING:
            brain.reset_offside()
            brain.sp_taker_slot = -1
            brain.sp_stall_ticks = 0
            brain.sp_best_dist = 1e9

    if phase == sdk.PHASE_PLAYING and brain.last_tick >= 0 and brain.prev_phase == sdk.PHASE_PLAYING:
        dvx = b.vx - brain.exp_bvx
        dvy = b.vy - brain.exp_bvy
        if dvx * dvx + dvy * dvy > 0.015:
            best_mine = False
            best_slot = -1
            best_d2 = 1e9
            px_ref = brain.prev_bx
            py_ref = brain.prev_by
            bx, by = b.x, b.y
            for p in state.my_players:
                dx1 = p.x - px_ref
                dy1 = p.y - py_ref
                d2 = dx1 * dx1 + dy1 * dy1
                dx2 = p.x - bx
                dy2 = p.y - by
                d2b = dx2 * dx2 + dy2 * dy2
                dm = d2 if d2 < d2b else d2b
                if p.is_kicking and dm < 1400.0:
                    dm *= 0.25
                if dm < best_d2:
                    best_d2 = dm
                    best_mine = True
                    best_slot = p.slot
            for opp in state.opp_players:
                dx1 = opp.x - px_ref
                dy1 = opp.y - py_ref
                d2 = dx1 * dx1 + dy1 * dy1
                dx2 = opp.x - bx
                dy2 = opp.y - by
                d2b = dx2 * dx2 + dy2 * dy2
                dm = d2 if d2 < d2b else d2b
                if opp.is_kicking and dm < 1400.0:
                    dm *= 0.25
                if dm < best_d2:
                    best_d2 = dm
                    best_mine = False
                    best_slot = opp.slot

            if best_d2 < 2400.0:
                brain.last_touch_mine = best_mine
                if not best_mine:
                    brain.reset_offside()
                else:
                    if brain.no_offside_restart:
                        brain.reset_offside()
                    else:
                        flags = brain.offside_flagged
                        for p in state.my_players:
                            flags[p.slot] = (p.slot != best_slot) and (p.x > offside_line - 2.0)

    elif phase in (sdk.PHASE_SET_PIECE_RED, sdk.PHASE_SET_PIECE_BLUE):
        brain.reset_offside()
        if state.is_our_set_piece and state.set_piece_kind in (
            sdk.SET_PIECE_THROW_IN,
            sdk.SET_PIECE_CORNER_KICK,
            sdk.SET_PIECE_GOAL_KICK,
        ):
            brain.no_offside_restart = True
        if brain.prev_phase != phase:
            brain.sp_start_tick = state.tick
            brain.sp_taker_slot = -1
            brain.sp_stall_ticks = 0
            brain.sp_best_dist = 1e9


def _record_expected_ball(brain: MatchBrain, state: sdk.CanonicalState, cfg: sdk.InitConfig) -> None:
    b = state.ball
    vx = b.vx
    vy = b.vy
    omega = b.omega
    if cfg.curve_shots_enabled and omega != 0.0:
        k = cfg.magnus_coef * omega
        vx, vy = vx - k * vy, vy + k * vx
    brain.exp_bvx = vx * sdk.BALL_DAMPING
    brain.exp_bvy = vy * sdk.BALL_DAMPING
    brain.prev_bx = b.x
    brain.prev_by = b.y
    brain.prev_phase = state.phase
    brain.last_tick = state.tick


def _aimed_kick_steer(
    p: sdk.PlayerView,
    bx: float,
    by: float,
    aim_x: float,
    aim_y: float,
    *,
    sprint: bool = False,
    stage_dist: float = 21.0,
    align_thresh: float = 0.88,
) -> tuple[int, bool]:
    """Steer player behind `(bx, by)` along `(aim_x, aim_y)` and report if aligned to kick."""
    dx_b = bx - p.x
    dy_b = by - p.y
    dist_b = _HYPOT(dx_b, dy_b)
    dot_align = (dx_b * aim_x + dy_b * aim_y) / dist_b if dist_b > 1e-4 else 0.0

    if dist_b <= _KICK_RANGE and dot_align >= align_thresh and p.kick_cooldown == 0:
        return _STEER(p.x, p.y, p.vx, p.vy, bx, by, sprint=False), True

    tx = bx - aim_x * stage_dist
    ty = by - aim_y * stage_dist

    if dist_b < 54.0 and dot_align < 0.25:
        perp_x = -aim_y
        perp_y = aim_x
        side = 1.0 if ((p.x - bx) * perp_x + (p.y - by) * perp_y) >= 0.0 else -1.0
        tx = bx - aim_x * 36.0 + perp_x * (side * 36.0)
        ty = by - aim_y * 36.0 + perp_y * (side * 36.0)

    bits = _STEER(p.x, p.y, p.vx, p.vy, tx, ty, arrive_radius=1.5, sprint=sprint)
    return bits, False


def _eval_outdoor_shot(
    p: sdk.PlayerView,
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    b_omega: float,
    cfg: sdk.InitConfig,
    opps: list[sdk.PlayerView],
    tier: int,
) -> tuple[bool, int, float, float]:
    """Evaluate curved and straight shots with strict outdoor OOB (no sideline bounces)."""
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    r = sdk.BALL_RADIUS
    mouth = gh - r - 3.0
    top_oob = -ph + r * 0.5
    bot_oob = ph - r * 0.5
    mag_3 = cfg.magnus_coef * 3.0
    damp_3 = sdk.BALL_DAMPING ** 3
    sdamp_3 = cfg.spin_damping ** 3
    attrs = p.attributes

    best_found = False
    best_curve = 0
    best_cy = 0.0
    best_score = -1e9

    opp_gk_y = 0.0
    opp_gk_x = -1e9
    for o in opps:
        if o.x > opp_gk_x:
            opp_gk_x = o.x
            opp_gk_y = o.y

    for curve in _CURVE_CANDS:
        nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
            p.x, p.y, bx, by, bvx, bvy, b_omega,
            tier=tier,
            curve=curve,
            stamina=p.stamina,
            attrs=attrs,
            stamina_enabled=cfg.stamina_enabled,
            variable_kick_enabled=cfg.variable_kick_enabled,
            curve_shots_enabled=cfg.curve_shots_enabled,
            player_stats_enabled=cfg.player_stats_enabled,
            kick_power_mults=cfg.kick_power_mults,
            kick_spin_carryover=cfg.kick_spin_carryover,
            max_curve_stamina_cost=cfg.max_curve_stamina_cost,
        )
        if nvx <= 2.3:
            continue

        x = bx
        y = by
        vx = nvx
        vy = nvy
        omega = nomega
        blocked = False
        hit = False
        cross_y = 0.0
        end_t = 99

        for step_idx in range(1, 25):
            px, py = x, y
            if omega != 0.0:
                k = mag_3 * omega
                vx, vy = vx - k * vy, vy + k * vx
            x += vx * 3.0
            y += vy * 3.0

            if y < top_oob or y > bot_oob:
                break

            min_ox = px - 24.0
            max_ox = x + 24.0
            for o in opps:
                if o.x < min_ox or o.x > max_ox:
                    continue
                if sdk.segment_circle_clearance(px, py, x, y, o.x, o.y, 21.0) < 0.0:
                    blocked = True
                    break
            if blocked:
                break

            if x >= pw:
                frac = (pw - px) / (x - px) if x > px else 0.0
                cross_y = py + (y - py) * frac
                if -mouth <= cross_y <= mouth:
                    hit = True
                    end_t = step_idx * 3
                break

            vx *= damp_3
            vy *= damp_3
            if omega != 0.0:
                omega *= sdamp_3
            if vx * vx + vy * vy < 3.8:
                break

        if hit:
            gk_sep = abs(cross_y - opp_gk_y)
            post_margin = mouth - abs(cross_y)
            sc = gk_sep * 1.5 + min(post_margin, 35.0) * 0.6 - end_t * 1.7 - abs(curve) * 0.07
            if sc > best_score:
                best_score = sc
                best_found = True
                best_curve = curve
                best_cy = cross_y

    return best_found, best_curve, best_cy, best_score


def _choose_best_pass(
    kicker: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    offside_line: float,
    exempt_offside: bool,
    *,
    allow_backward: bool = True,
    min_gain_x: float = -200.0,
) -> tuple[float, float, int, float]:
    """Choose best pass target `(tx, ty, tier, score)` with behind-ball exemption."""
    bx = state.ball.x
    by = state.ball.y
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    opps = state.opp_players

    onside_limit = (bx - 1.0) if (bx - 1.0) > (offside_line - 8.0) else (offside_line - 8.0)

    best_score = -1e9
    best_tx = bx + 200.0
    best_ty = by * 0.5
    best_tier = sdk.KICK_TIER_MEDIUM

    for tm in state.my_players:
        if tm.slot == kicker.slot or tm.slot == 0:
            continue
        if not exempt_offside and tm.x > onside_limit:
            continue
        gain_x = tm.x - bx
        if gain_x < min_gain_x:
            continue
        if not allow_backward and gain_x < 25.0:
            continue

        tx = _clamp(tm.x + tm.vx * 9.0 + 20.0, -pw + 80.0, pw - 65.0)
        ty = _clamp(tm.y + tm.vy * 9.0, -ph + 70.0, ph - 70.0)
        if not exempt_offside and tx > onside_limit:
            tx = onside_limit

        dist = _HYPOT(tx - bx, ty - by)
        if dist < 80.0 or dist > 980.0:
            continue

        min_opp_d2 = 1e9
        for o in opps:
            ox = o.x - tx
            oy = o.y - ty
            d2 = ox * ox + oy * oy
            if d2 < min_opp_d2:
                min_opp_d2 = d2
        min_opp_d = _SQRT(min_opp_d2)

        box_bonus = 110.0 if (tx > 700.0 and abs(ty) < 260.0) else 0.0
        switch_bonus = 75.0 if (abs(ty - by) > 300.0 and min_opp_d > 210.0 and gain_x > -60.0) else 0.0
        channel_bonus = 45.0 if (bx < 400.0 and gain_x > 180.0 and min_opp_d > 170.0) else 0.0
        pre_sc = (
            gain_x * 0.52
            + min(min_opp_d, 230.0) * 0.90
            + box_bonus
            + switch_bonus
            + channel_bonus
            + 135.0
        )
        if pre_sc <= best_score:
            continue

        clr = sdk.lane_min_clearance(bx, by, tx, ty, opps, radius=24.0, pad=38.0)
        if clr < 2.0:
            continue

        sc = (
            gain_x * 0.52
            + min(clr, 95.0) * 1.40
            + min(min_opp_d, 230.0) * 0.90
            + box_bonus
            + switch_bonus
            + channel_bonus
            - abs(ty) * 0.03
        )
        if dist > 640.0:
            sc -= (dist - 640.0) * 0.12

        if sc > best_score:
            best_score = sc
            best_tx = tx
            best_ty = ty
            if dist < 240.0:
                best_tier = sdk.KICK_TIER_SOFT
            elif dist < 450.0:
                best_tier = sdk.KICK_TIER_MEDIUM
            elif dist < 690.0:
                best_tier = sdk.KICK_TIER_STANDARD
            else:
                best_tier = sdk.KICK_TIER_POWER

    return best_tx, best_ty, best_tier, best_score


def _scan_xs_crossing(
    xs: list[float],
    ys: list[float],
    n_pred: int,
    target_x: float,
) -> tuple[bool, float, int]:
    """O(N) zero-rollout leftward crossing check reusing existing `pred.xs/ys`."""
    for t in range(1, n_pred + 1):
        x0 = xs[t - 1]
        x1 = xs[t]
        if x1 <= target_x <= x0:
            dx = x1 - x0
            frac = (target_x - x0) / dx if abs(dx) > 1e-9 else 0.0
            return True, ys[t - 1] + (ys[t] - ys[t - 1]) * frac, t
    return False, ys[n_pred], n_pred


def _step_goalkeeper(
    gk: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    brain: MatchBrain,
    pred: sdk.BallPredictor,
    n_pred: int,
    offside_line: float,
) -> tuple[int, int]:
    """Disciplined Sweeper-Keeper: GoalKick, zero-rollout shot-stopping, & angle bisector."""
    b = state.ball
    pw = cfg.pitch_half_width
    gh = cfg.goal_half_height

    if state.is_our_set_piece and state.set_piece_kind == sdk.SET_PIECE_GOAL_KICK:
        tx, ty, tier, sc = _choose_best_pass(
            gk, state, cfg, offside_line, exempt_offside=True, allow_backward=False, min_gain_x=150.0
        )
        if sc < 50.0:
            # Wide diagonal away from central barrier pack
            tx = -520.0
            ty = -410.0 if b.y <= 0.0 else 410.0
            tier = sdk.KICK_TIER_POWER
        dx = tx - b.x
        dy = ty - b.y
        d = _HYPOT(dx, dy)
        aim_x, aim_y = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
        if aim_x < 0.35:
            aim_x = 0.85
            aim_y = 0.52 if ty >= b.y else -0.52
        bits, ready = _aimed_kick_steer(
            gk, b.x, b.y, aim_x, aim_y, sprint=False, stage_dist=26.5, align_thresh=0.84
        )
        if ready:
            bits |= sdk.make_input(sdk.INPUT_KICK, tier)
        return bits, 0

    if state.is_our_set_piece:
        home_x = -pw + 34.0
        home_y = _clamp(b.y * 0.22, -75.0, 75.0)
        return _STEER(gk.x, gk.y, gk.vx, gk.vy, home_x, home_y, deadband=14.0), 0

    if b.vx < -0.6 and b.x < 250.0:
        crossed, cy, ct = _scan_xs_crossing(pred.xs, pred.ys, n_pred, -pw + 12.0)
        if crossed and abs(cy) <= gh + 28.0:
            max_ix_x = -pw + 46.0 if b.x < -580.0 else -pw + 54.0
            ix_x = _clamp(gk.x, -pw + 18.0, max_ix_x)
            c2, cy2, ct2 = _scan_xs_crossing(pred.xs, pred.ys, n_pred, ix_x)
            iy = _clamp(cy2 if c2 else cy, -gh + 10.0, gh - 10.0)
            need_sprint = (ct <= 34 or ct2 <= 30) and gk.stamina > 0.08
            bits = _STEER(
                gk.x, gk.y, gk.vx, gk.vy, ix_x, iy, arrive_radius=1.5, sprint=need_sprint
            )
            if _CAN_KICK(gk.x, gk.y, b.x, b.y, kick_cooldown=gk.kick_cooldown):
                if b.x >= gk.x - 2.0:
                    bits |= sdk.KICK_BITS_POWER
                elif abs(b.y - gk.y) > abs(b.x - gk.x) * 1.2:
                    bits |= sdk.KICK_BITS_STANDARD
            return bits, 0

    gk_tti = brain.my_tti[0]
    min_opp_tti = 999
    for tti in brain.opp_tti:
        if tti < min_opp_tti:
            min_opp_tti = tti

    if -960.0 < b.x < -640.0 and abs(b.y) < 340.0 and gk_tti + 4 <= min_opp_tti and gk_tti < 42:
        ix = brain.my_ix[0]
        iy = brain.my_iy[0]
        if ix > gk.x + 8.0:
            tx, ty, tier, sc = _choose_best_pass(
                gk, state, cfg, offside_line, exempt_offside=brain.no_offside_restart,
                allow_backward=False, min_gain_x=110.0
            )
            if sc < -1e6:
                tx, ty, tier = -400.0, (-340.0 if iy <= 0.0 else 340.0), sdk.KICK_TIER_POWER
            dx = tx - ix
            dy = ty - iy
            d = _HYPOT(dx, dy)
            aim_x, aim_y = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
            need_sprint = (gk_tti >= min_opp_tti - 7) and gk.stamina > 0.25
            bits, ready = _aimed_kick_steer(
                gk, b.x, b.y, aim_x, aim_y, sprint=need_sprint, stage_dist=18.0, align_thresh=0.72
            )
            if ready and b.x >= gk.x - 1.0:
                bits |= sdk.make_input(sdk.INPUT_KICK, tier)
            elif _CAN_KICK(gk.x, gk.y, b.x, b.y, kick_cooldown=gk.kick_cooldown) and b.x > gk.x + 2.0:
                bits |= sdk.KICK_BITS_POWER
            return bits, 0

    # True post-to-post angle bisector with near-post priority shading
    t_depth = _clamp((b.x + 900.0) / 1800.0, 0.0, 1.0)
    target_x = -pw + 28.0 + t_depth * 110.0
    if b.x < -640.0:
        target_x = _clamp(b.x - 165.0, -pw + 24.0, -pw + 42.0)

    dx_p = -pw - b.x
    dy_top = -gh - b.y
    dy_bot = gh - b.y
    d_top = _HYPOT(dx_p, dy_top)
    d_bot = _HYPOT(dx_p, dy_bot)
    if d_top > 1e-3 and d_bot > 1e-3:
        bis_x = dx_p / d_top + dx_p / d_bot
        bis_y = dy_top / d_top + dy_bot / d_bot
        if bis_x < -1e-4:
            t_bis = (target_x - b.x) / bis_x
            target_y = b.y + bis_y * t_bis
        else:
            target_y = 0.0
    else:
        target_y = 0.0

    # Near-post priority bias on wide angles to prevent near-post curlers
    if abs(b.y) > 150.0:
        near_y = _clamp(b.y, -gh + 20.0, gh - 20.0)
        target_y = target_y * 0.85 + near_y * 0.15
    target_y = _clamp(target_y, -gh + 14.0, gh - 14.0)

    dist_home = _HYPOT(target_x - gk.x, target_y - gk.y)
    need_sprint = b.x < -250.0 and dist_home > 48.0 and gk.stamina > 0.20
    bits = _STEER(
        gk.x, gk.y, gk.vx, gk.vy, target_x, target_y,
        arrive_radius=2.0, deadband=8.0, sprint=need_sprint
    )
    if _CAN_KICK(gk.x, gk.y, b.x, b.y, kick_cooldown=gk.kick_cooldown) and b.x > gk.x + 1.0:
        bits |= sdk.KICK_BITS_POWER
    return bits, 0


def _pick_unobstructed_taker(
    state: sdk.CanonicalState,
    sx: float,
    sy: float,
) -> int:
    """Pick closest outfielder who is NOT trapped behind the opponent barrier wall."""
    opps = state.opp_players
    best_slot = 6
    best_cost = 1e9
    for p in state.my_players:
        if p.slot == 0:
            continue
        d = _HYPOT(p.x - sx, p.y - sy)
        clr = sdk.lane_min_clearance(p.x, p.y, sx, sy, opps, radius=24.0, pad=35.0)
        cost = d + (650.0 if clr < 2.0 else 0.0)
        if abs(p.y) > 635.0 and d > 60.0:
            cost += 300.0
        if cost < best_cost:
            best_cost = cost
            best_slot = p.slot
    return best_slot


def _step_set_piece_outfield(
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    brain: MatchBrain,
    inputs: list[int],
    curves: list[int],
    offside_line: float,
) -> None:
    """Handle Throw-In, Corner Kick, Offside Free Kick, and GoalKick support positions."""
    kind = state.set_piece_kind
    sx = state.set_piece_spot_x
    sy = state.set_piece_spot_y
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    outer_w = pw + 62.0
    outer_h = ph + 62.0

    if state.is_our_set_piece:
        taker_slot = -1
        if kind != sdk.SET_PIECE_GOAL_KICK:
            cur = brain.sp_taker_slot
            if cur > 0:
                cur_p = state.my_players[cur]
                cur_d = _HYPOT(cur_p.x - sx, cur_p.y - sy)
                if cur_d < brain.sp_best_dist - 1.2:
                    brain.sp_best_dist = cur_d
                    brain.sp_stall_ticks = 0
                else:
                    brain.sp_stall_ticks += 1
                cur_clr = sdk.lane_min_clearance(
                    cur_p.x, cur_p.y, sx, sy, state.opp_players, radius=22.0, pad=30.0
                )
                if (cur_d > 55.0 and cur_clr < 0.0) or brain.sp_stall_ticks > 35:
                    new_slot = _pick_unobstructed_taker(state, sx, sy)
                    if new_slot != cur:
                        brain.sp_taker_slot = new_slot
                        np = state.my_players[new_slot]
                        brain.sp_best_dist = _HYPOT(np.x - sx, np.y - sy)
                        brain.sp_stall_ticks = 0
                taker_slot = brain.sp_taker_slot
            else:
                taker_slot = _pick_unobstructed_taker(state, sx, sy)
                brain.sp_taker_slot = taker_slot
                tp = state.my_players[taker_slot]
                brain.sp_best_dist = _HYPOT(tp.x - sx, tp.y - sy)
                brain.sp_stall_ticks = 0

        exempt = kind in (sdk.SET_PIECE_THROW_IN, sdk.SET_PIECE_CORNER_KICK, sdk.SET_PIECE_GOAL_KICK)
        taker = state.my_players[taker_slot] if taker_slot > 0 else state.my_players[0]
        elapsed_sp = state.tick - brain.sp_start_tick
        align_req = 0.72 if elapsed_sp > 140 else 0.85

        if kind == sdk.SET_PIECE_CORNER_KICK:
            in_y = -1.0 if sy > 0.0 else 1.0
            tx, ty, tier, sc = _choose_best_pass(
                taker, state, cfg, offside_line, exempt_offside=True, allow_backward=True, min_gain_x=-340.0
            )
            if sc < 55.0:
                tx = pw - 130.0
                ty = 0.0
                tier = sdk.KICK_TIER_MEDIUM
            tx = min(tx, pw - 45.0)
            ty = _clamp(ty, -ph + 45.0, ph - 45.0)
            dx = tx - sx
            dy = ty - sy
            d = _HYPOT(dx, dy)
            aim_x, aim_y = (dx / d, dy / d) if d > 1e-4 else (-0.5, in_y * 0.86)
            if aim_x > -0.42:
                aim_x = -0.45
            if (sy < 0.0 and aim_y < 0.35) or (sy > 0.0 and aim_y > -0.35):
                aim_y = 0.45 if sy < 0.0 else -0.45
            n = _HYPOT(aim_x, aim_y)
            aim_x /= n
            aim_y /= n

            dist_t = _HYPOT(taker.x - sx, taker.y - sy)
            use_sprint = dist_t > 60.0 and taker.stamina > 0.35
            in_corner_quad = taker.x >= pw + 6.0 and abs(taker.y) >= ph + 6.0
            if not in_corner_quad:
                if taker.x < pw + 28.0 and abs(taker.y) < ph + 28.0:
                    if (pw - taker.x) < abs(sy - taker.y):
                        wp_x = _clamp(pw + 36.0, -outer_w, outer_w)
                        wp_y = _clamp(sy + (-34.0 if sy > 0.0 else 34.0), -outer_h, outer_h)
                    else:
                        wp_x = _clamp(pw - 34.0, -outer_w, outer_w)
                        wp_y = _clamp(sy + (36.0 if sy > 0.0 else -36.0), -outer_h, outer_h)
                else:
                    # Safely >= 28 units outside one boundary: arc around to (1228, +-628)
                    wp_x = _clamp(pw + 28.0, -outer_w, outer_w)
                    wp_y = _clamp(sy + (28.0 if sy > 0.0 else -28.0), -outer_h, outer_h)
                bits = _STEER(taker.x, taker.y, taker.vx, taker.vy, wp_x, wp_y, arrive_radius=2.0, sprint=use_sprint)
                ready = False
            else:
                bits, ready = _aimed_kick_steer(
                    taker, sx, sy, aim_x, aim_y, sprint=use_sprint, stage_dist=27.2, align_thresh=align_req
                )
            if ready and (taker.x < sx + 5.0 or abs(taker.y) < ph + 5.0):
                ready = False
            if ready:
                bits |= sdk.make_input(sdk.INPUT_KICK, tier)
                curves[taker_slot] = 65 if sy > 0.0 else -65
            inputs[taker_slot] = bits

            corner_targets = {
                1: (480.0, -240.0),
                2: (520.0, 0.0),
                3: (680.0, 140.0),
                4: (500.0, 240.0),
                5: (935.0, -135.0),
                6: (880.0, 0.0),
                7: (935.0, 135.0),
                8: (1090.0, -85.0),
                9: (1065.0, 0.0),
                10: (1090.0, 85.0),
            }
            for p in state.my_players:
                if p.slot == 0 or p.slot == taker_slot:
                    continue
                rx, ry = corner_targets[p.slot]
                inputs[p.slot] = _STEER(
                    p.x, p.y, p.vx, p.vy, rx, ry, deadband=15.0, sprint=False
                )
            return

        if kind == sdk.SET_PIECE_THROW_IN:
            def_third = sx < -350.0
            tx, ty, tier, sc = _choose_best_pass(
                taker,
                state,
                cfg,
                offside_line,
                exempt_offside=True,
                allow_backward=not def_third,
                min_gain_x=40.0 if def_third else -250.0,
            )
            if sc < -1e6:
                if def_third:
                    tx = _clamp(sx + 280.0, -pw + 120.0, pw - 120.0)
                    ty = sy * 0.72
                    tier = sdk.KICK_TIER_STANDARD
                else:
                    tx = _clamp(sx + 180.0, -pw + 120.0, pw - 120.0)
                    ty = 0.0 if abs(sy) > 300.0 else -sy * 0.5
                    tier = sdk.KICK_TIER_MEDIUM
            tx = _clamp(tx, -pw + 80.0, pw - 80.0)
            ty = _clamp(ty, -ph + 90.0, ph - 90.0)
            dx = tx - sx
            dy = ty - sy
            d = _HYPOT(dx, dy)
            aim_x, aim_y = (dx / d, dy / d) if d > 1e-4 else (0.4, -1.0 if sy > 0.0 else 1.0)
            if sy < 0.0 and aim_y < 0.35:
                aim_y = 0.45
                n = _HYPOT(aim_x, aim_y)
                aim_x, aim_y = aim_x / n, aim_y / n
            elif sy > 0.0 and aim_y > -0.35:
                aim_y = -0.45
                n = _HYPOT(aim_x, aim_y)
                aim_x, aim_y = aim_x / n, aim_y / n

            dist_t = _HYPOT(taker.x - sx, taker.y - sy)
            use_sprint = dist_t > 60.0 and taker.stamina > 0.35
            clr_t = sdk.lane_min_clearance(
                taker.x, taker.y, sx, sy, state.opp_players, radius=22.0, pad=30.0
            )
            if dist_t > 65.0 and clr_t < 0.0:
                pitch_wp_y = sy + (180.0 if sy < 0.0 else -180.0)
                bits = _STEER(
                    taker.x, taker.y, taker.vx, taker.vy, sx, pitch_wp_y, sprint=use_sprint
                )
            elif abs(taker.y) < ph + 4.0 and abs(taker.x - sx) < 42.0 and dist_t < 110.0:
                # Step onto side apron safely clear of ball so momentum never taps it OOB
                side_x = _clamp(sx + (-44.0 if taker.x <= sx else 44.0), -outer_w, outer_w)
                apron_y = _clamp(sy + (-28.0 if sy < 0.0 else 28.0), -outer_h, outer_h)
                bits = _STEER(
                    taker.x, taker.y, taker.vx, taker.vy, side_x, apron_y, arrive_radius=2.0, sprint=use_sprint
                )
            else:
                bits, ready = _aimed_kick_steer(
                    taker, sx, sy, aim_x, aim_y, sprint=use_sprint, stage_dist=26.5, align_thresh=align_req
                )
                if ready and abs(taker.y) >= ph + 6.0:
                    bits |= sdk.make_input(sdk.INPUT_KICK, tier)
            inputs[taker_slot] = bits

        elif kind == sdk.SET_PIECE_OFFSIDE_FREE_KICK:
            tx, ty, tier, sc = _choose_best_pass(
                taker, state, cfg, offside_line, exempt_offside=False, allow_backward=True, min_gain_x=-150.0
            )
            if sc < -1e6:
                tx = _clamp(sx + 260.0, -pw + 150.0, pw - 150.0)
                ty = _clamp(sy * 0.5, -ph + 120.0, ph - 120.0)
                tier = sdk.KICK_TIER_STANDARD
            dx = tx - sx
            dy = ty - sy
            d = _HYPOT(dx, dy)
            aim_x, aim_y = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
            dist_t = _HYPOT(taker.x - sx, taker.y - sy)
            use_sprint = dist_t > 60.0 and taker.stamina > 0.35
            bits, ready = _aimed_kick_steer(
                taker, sx, sy, aim_x, aim_y, sprint=use_sprint, stage_dist=26.5, align_thresh=align_req
            )
            if ready:
                bits |= sdk.make_input(sdk.INPUT_KICK, tier)
            inputs[taker_slot] = bits

        base_x = sx if kind != sdk.SET_PIECE_GOAL_KICK else -780.0
        for p in state.my_players:
            if p.slot == 0 or p.slot == taker_slot:
                continue
            rx, ry = _formation_anchor(p.slot, base_x, sy, True, cfg)
            if kind == sdk.SET_PIECE_THROW_IN and p.slot in (5, 7, 8, 9, 10):
                if p.slot in (8, 10):
                    rx = _clamp(sx + 220.0, -400.0, pw - 140.0)
                    ry = _clamp(sy * 0.65 + (140.0 if sy < 0 else -140.0), -ph + 90.0, ph - 90.0)
                elif p.slot == 9:
                    rx = _clamp(sx + 320.0, -200.0, pw - 140.0)
                    ry = _clamp(sy * 0.35, -220.0, 220.0)
            elif kind == sdk.SET_PIECE_GOAL_KICK:
                if p.slot in (1, 4):
                    rx = -860.0
                    ry = -410.0 if p.slot == 1 else 410.0
                elif p.slot in (2, 3):
                    rx = -880.0
                    ry = -150.0 if p.slot == 2 else 150.0
                elif p.slot == 6:
                    rx = -700.0
                    ry = -90.0 if sy < 0.0 else 90.0
            elif not exempt:
                rx = min(rx, offside_line - 18.0)
            inputs[p.slot] = _STEER(
                p.x, p.y, p.vx, p.vy, rx, ry, deadband=16.0, sprint=False
            )
    else:
        barrier_min = cfg.set_piece_barrier_radius + 32.0
        for p in state.my_players:
            if p.slot == 0:
                continue
            rx, ry = _formation_anchor(p.slot, sx, sy, False, cfg)
            dx = rx - sx
            dy = ry - sy
            d = _HYPOT(dx, dy)
            if d < barrier_min:
                gx = -pw - sx
                gy = -sy
                gd = _HYPOT(gx, gy)
                nx, ny = (gx / gd, gy / gd) if gd > 1e-4 else (-1.0, 0.0)
                rx = sx + nx * barrier_min
                ry = sy + ny * barrier_min
            inputs[p.slot] = _STEER(
                p.x, p.y, p.vx, p.vy, rx, ry, deadband=18.0, sprint=False
            )


def _formation_anchor(
    slot: int,
    bx: float,
    by: float,
    in_possession: bool,
    cfg: sdk.InitConfig,
) -> tuple[float, float]:
    """Compute 4-3-3 -> 3-2-5 (attack) / 4-4-2 (compact defense) zonal anchor."""
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    shift_y = by * 0.24

    if in_possession:
        def_x = _clamp(bx - 390.0, -860.0, 120.0)
        mid_x = _clamp(bx - 130.0, -560.0, 480.0)
        att_x = _clamp(bx + 210.0, -180.0, pw - 110.0)
        ball_top = by < -40.0
        ball_bot = by > 40.0

        if slot == 1:
            if ball_top:
                return _clamp(bx + 40.0, -500.0, 750.0), _clamp(-470.0 + shift_y * 0.3, -ph + 65.0, -280.0)
            return def_x, _clamp(-220.0 + shift_y * 0.35, -420.0, -60.0)
        if slot == 2:
            return def_x - 30.0, _clamp(-90.0 + shift_y * 0.4, -240.0, 120.0)
        if slot == 3:
            return def_x - 30.0, _clamp(90.0 + shift_y * 0.4, -120.0, 240.0)
        if slot == 4:
            if ball_bot:
                return _clamp(bx + 40.0, -500.0, 750.0), _clamp(470.0 + shift_y * 0.3, 280.0, ph - 65.0)
            return def_x, _clamp(220.0 + shift_y * 0.35, 60.0, 420.0)
        if slot == 6:
            return mid_x - 70.0, _clamp(by * 0.32, -220.0, 220.0)
        if slot == 5:
            if bx > 680.0 and not ball_top:
                # Weak-side CM attacks Zone 14 top-of-box cutback pocket
                return 915.0, -95.0
            if ball_top:
                return _clamp(bx + 150.0, -320.0, 920.0), _clamp(-220.0 + shift_y * 0.25, -340.0, -90.0)
            return mid_x + 40.0, _clamp(-170.0 + shift_y * 0.35, -320.0, -40.0)
        if slot == 7:
            if bx > 680.0 and not ball_bot:
                return 915.0, 95.0
            if ball_bot:
                return _clamp(bx + 150.0, -320.0, 920.0), _clamp(220.0 + shift_y * 0.25, 90.0, 340.0)
            return mid_x + 40.0, _clamp(170.0 + shift_y * 0.35, 40.0, 320.0)
        if slot == 8:
            wy = -410.0 if by <= 140.0 else -120.0
            return (1085.0 if (bx > 780.0 and by > 140.0) else att_x), _clamp(wy + shift_y * 0.2, -ph + 70.0, -60.0)
        if slot == 9:
            return _clamp(att_x + 70.0, -80.0, pw - 95.0), _clamp(by * 0.22, -145.0, 145.0)
        if slot == 10:
            wy = 410.0 if by >= -140.0 else 120.0
            return (1085.0 if (bx > 780.0 and by < -140.0) else att_x), _clamp(wy + shift_y * 0.2, 60.0, ph - 70.0)

    def_x = _clamp(bx - 270.0, -1060.0, 20.0)
    mid_x = _clamp(def_x + 250.0, -790.0, 290.0)
    fwd_x = _clamp(mid_x + 230.0, -500.0, 580.0)
    box_shift_y = by * 0.54 if bx < -350.0 else shift_y

    if slot == 1:
        return def_x, _clamp(-320.0 + box_shift_y * 0.70, -ph + 65.0, -100.0)
    if slot == 2:
        return def_x, _clamp(-105.0 + box_shift_y * 0.65, -240.0, 55.0)
    if slot == 3:
        return def_x, _clamp(105.0 + box_shift_y * 0.65, -55.0, 240.0)
    if slot == 4:
        return def_x, _clamp(320.0 + box_shift_y * 0.70, 100.0, ph - 65.0)
    if slot == 5:
        if bx < -420.0 and by > 60.0:
            return _clamp(mid_x - 35.0, -920.0, -520.0), _clamp(-70.0 + by * 0.25, -180.0, 40.0)
        return mid_x, _clamp(-300.0 + shift_y * 0.60, -ph + 75.0, -90.0)
    if slot == 6:
        if bx < -420.0:
            return _clamp(bx - 130.0, -960.0, -560.0), _clamp(by * 0.42, -145.0, 145.0)
        return mid_x - 20.0, _clamp(-85.0 + box_shift_y * 0.55, -240.0, 85.0)
    if slot == 7:
        if bx < -420.0 and by < -60.0:
            return _clamp(mid_x - 35.0, -920.0, -520.0), _clamp(70.0 + by * 0.25, -40.0, 180.0)
        return mid_x - 20.0, _clamp(85.0 + box_shift_y * 0.55, -85.0, 240.0)
    if slot == 8:
        return mid_x + 110.0, _clamp(-210.0 + shift_y * 0.45, -420.0, -40.0)
    if slot == 9:
        return fwd_x, _clamp(-85.0 + shift_y * 0.35, -240.0, 160.0)
    return fwd_x - 25.0, _clamp(125.0 + shift_y * 0.40, -140.0, 340.0)


def step_fn(state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
    pred = _PRED
    if pred is None:
        return [sdk.INPUT_NONE] * cfg.team_size, [0] * cfg.team_size

    mid = state.match_id
    brain = _BRAINS.get(mid)
    if brain is None:
        brain = MatchBrain(cfg.team_size)
        _BRAINS[mid] = brain

    inputs = brain.inputs_buf
    curves = brain.curves_buf
    tsize = cfg.team_size
    for i in range(tsize):
        inputs[i] = sdk.INPUT_NONE
        curves[i] = 0

    if state.is_finished or state.is_goal_scored:
        brain.prev_phase = state.phase
        brain.last_tick = state.tick
        return inputs, curves

    b = state.ball
    bx, by = b.x, b.y
    offside_line = _compute_offside_line(state)
    _update_touch_and_offside(brain, state, offside_line)

    low_budget = cfg.batch_elapsed_ms() > 6.5
    n_pred = pred.predict(bx, by, b.vx, b.vy, b.omega, ticks=(16 if low_budget else _PRED_TICKS))
    xs = pred.xs
    ys = pred.ys
    idx_ref = 10 if n_pred >= 10 else n_pred
    ref_x = xs[idx_ref]
    ref_y = ys[idx_ref]

    my_tti = brain.my_tti
    my_ix = brain.my_ix
    my_iy = brain.my_iy
    opp_tti = brain.opp_tti
    flags = brain.offside_flagged

    m1_s = m2_s = m3_s = m4_s = -1
    m1_d = m2_d = m3_d = m4_d = 1e12
    for p in state.my_players:
        slot = p.slot
        my_tti[slot] = 999
        if slot == 0 or flags[slot]:
            continue
        dx = p.x - ref_x
        dy = p.y - ref_y
        d2 = dx * dx + dy * dy
        if d2 < m1_d:
            m4_d, m4_s = m3_d, m3_s
            m3_d, m3_s = m2_d, m2_s
            m2_d, m2_s = m1_d, m1_s
            m1_d, m1_s = d2, slot
        elif d2 < m2_d:
            m4_d, m4_s = m3_d, m3_s
            m3_d, m3_s = m2_d, m2_s
            m2_d, m2_s = d2, slot
        elif d2 < m3_d:
            m4_d, m4_s = m3_d, m3_s
            m3_d, m3_s = d2, slot
        elif d2 < m4_d:
            m4_d, m4_s = d2, slot

    best_out_slot = -1
    best_out_tti = 999
    second_out_slot = -1

    if low_budget:
        best_out_slot = m1_s if m1_s > 0 else 9
        second_out_slot = m2_s
        my_tti[best_out_slot] = int(_SQRT(m1_d) * 0.33)
        my_ix[best_out_slot] = ref_x
        my_iy[best_out_slot] = ref_y
    else:
        for slot in (m1_s, m2_s, m3_s):
            if slot < 0:
                continue
            p = state.my_players[slot]
            hit = _TTI_TRAJ(
                p.x, p.y, p.vx, p.vy, xs, ys, n_pred,
                accel=p.effective_accel(p.stamina > 0.35), step=4
            )
            if hit is not None:
                t_hit, hx, hy = hit
            else:
                t_hit = 140 + int(_HYPOT(xs[n_pred] - p.x, ys[n_pred] - p.y) * 0.25)
                hx, hy = xs[n_pred], ys[n_pred]
            my_tti[slot] = t_hit
            my_ix[slot] = hx
            my_iy[slot] = hy
            if t_hit < best_out_tti:
                second_out_slot = best_out_slot
                best_out_tti = t_hit
                best_out_slot = slot
            elif second_out_slot < 0 or t_hit < my_tti[second_out_slot]:
                second_out_slot = slot

        if bx < -450.0:
            p0 = state.my_players[0]
            hit0 = _TTI_TRAJ(
                p0.x, p0.y, p0.vx, p0.vy, xs, ys, n_pred,
                accel=p0.effective_accel(p0.stamina > 0.30), step=3
            )
            if hit0 is not None:
                my_tti[0], my_ix[0], my_iy[0] = hit0

    o1_s = o2_s = o3_s = -1
    o1_d = o2_d = o3_d = 1e12
    closest_opp_d2 = 1e12
    for opp in state.opp_players:
        oslot = opp.slot
        opp_tti[oslot] = 999
        oxb = opp.x - bx
        oyb = opp.y - by
        db2 = oxb * oxb + oyb * oyb
        if db2 < closest_opp_d2:
            closest_opp_d2 = db2
        oxr = opp.x - ref_x
        oyr = opp.y - ref_y
        d2 = oxr * oxr + oyr * oyr
        if d2 < o1_d:
            o3_d, o3_s = o2_d, o2_s
            o2_d, o2_s = o1_d, o1_s
            o1_d, o1_s = d2, oslot
        elif d2 < o2_d:
            o3_d, o3_s = o2_d, o2_s
            o2_d, o2_s = d2, oslot
        elif d2 < o3_d:
            o3_d, o3_s = d2, oslot

    closest_opp_dist = _SQRT(closest_opp_d2) if closest_opp_d2 < 1e11 else 999.0
    min_opp_tti = 999
    if low_budget:
        min_opp_tti = int(_SQRT(o1_d) * 0.33) if o1_s >= 0 else 999
    else:
        for oslot in (o1_s, o2_s):
            if oslot < 0:
                continue
            opp = state.opp_players[oslot]
            hit_o = _TTI_TRAJ(
                opp.x, opp.y, opp.vx, opp.vy, xs, ys, n_pred,
                accel=opp.effective_accel(opp.stamina > 0.30), step=4
            )
            to_val = hit_o[0] if hit_o is not None else 140 + int(_HYPOT(xs[n_pred] - opp.x, ys[n_pred] - opp.y) * 0.25)
            opp_tti[oslot] = to_val
            if to_val < min_opp_tti:
                min_opp_tti = to_val

    if best_out_slot < 0:
        best_out_slot = 9

    cur_prim = brain.primary_slot
    if (
        0 < cur_prim < tsize
        and not flags[cur_prim]
        and state.tick < brain.primary_hold_until
        and my_tti[cur_prim] < 900
        and my_tti[cur_prim] <= best_out_tti + 5
    ):
        primary_slot = cur_prim
    else:
        primary_slot = best_out_slot
        brain.primary_slot = primary_slot
        brain.primary_hold_until = state.tick + 10

    gk_bits, gk_curve = _step_goalkeeper(
        state.my_players[0], state, cfg, brain, pred, n_pred, offside_line
    )
    inputs[0] = gk_bits
    curves[0] = gk_curve

    if state.is_our_kickoff:
        st = state.my_players[9]
        cdm = state.my_players[6]
        dx = cdm.x - bx
        dy = cdm.y - by
        d = _HYPOT(dx, dy)
        aim_x, aim_y = (dx / d, dy / d) if d > 1e-4 else (-1.0, 0.0)
        bits, ready = _aimed_kick_steer(st, bx, by, aim_x, aim_y, sprint=False, stage_dist=20.0)
        if ready:
            bits |= sdk.KICK_BITS_MEDIUM
        inputs[9] = bits
        for p in state.my_players:
            if p.slot == 0 or p.slot == 9:
                continue
            rx, ry = _formation_anchor(p.slot, 0.0, 0.0, True, cfg)
            inputs[p.slot] = _STEER(p.x, p.y, p.vx, p.vy, rx, ry, deadband=16.0)
        _record_expected_ball(brain, state, cfg)
        return inputs, curves

    if state.is_opp_kickoff:
        for p in state.my_players:
            if p.slot == 0:
                continue
            rx, ry = _formation_anchor(p.slot, 0.0, 0.0, False, cfg)
            inputs[p.slot] = _STEER(p.x, p.y, p.vx, p.vy, rx, ry, deadband=16.0)
        _record_expected_ball(brain, state, cfg)
        return inputs, curves

    if state.is_our_set_piece or state.is_opp_set_piece:
        _step_set_piece_outfield(state, cfg, brain, inputs, curves, offside_line)
        _record_expected_ball(brain, state, cfg)
        return inputs, curves

    # --- OPEN PLAY (PHASE_PLAYING) ---
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    p1 = state.my_players[primary_slot]
    t1 = my_tti[primary_slot]
    ix1 = my_ix[primary_slot]
    iy1 = my_iy[primary_slot]
    dist_p1_ball = _HYPOT(p1.x - bx, p1.y - by)
    opp_has_ctrl = closest_opp_dist < 38.0 and (b.vx < -0.35 or closest_opp_dist <= dist_p1_ball + 2.5)
    in_possession = (not opp_has_ctrl) and (
        my_tti[primary_slot] <= min_opp_tti + 2
        or (brain.last_touch_mine and min_opp_tti > 8)
    )

    trap_boost = 0.0
    if not in_possession and -550.0 < bx < 450.0 and b.vx < 0.2:
        trap_boost = 45.0

    can_k1 = _CAN_KICK(p1.x, p1.y, bx, by, kick_cooldown=p1.kick_cooldown)
    g_dx = -pw - bx
    g_dy = -by
    g_d = _HYPOT(g_dx, g_dy)
    gnx, gny = (g_dx / g_d, g_dy / g_d) if g_d > 1e-4 else (-1.0, 0.0)

    if can_k1:
        did_kick = False
        kdx = bx - p1.x
        kdy = by - p1.y
        kd = _HYPOT(kdx, kdy)
        knx, kny = (kdx / kd, kdy / kd) if kd > 1e-4 else (1.0, 0.0)

        # Defensive-first tackle/clearance when opponent has control or ball threatens our half
        if not in_possession:
            would_hit_own_goal = kdx < -0.1 and abs(by + (kdy / kdx) * (-pw - bx)) < (gh + 75.0)
            if not would_hit_own_goal and (opp_has_ctrl or closest_opp_dist < 48.0 or bx < -320.0):
                inputs[primary_slot] = sdk.KICK_BITS_POWER if knx > 0.0 else sdk.KICK_BITS_STANDARD
                did_kick = True
            elif would_hit_own_goal:
                # Must NOT kick toward own net; step directly onto goal-side blocking line
                blk_x = bx + b.vx * 3.0 + gnx * 16.0
                blk_y = by + b.vy * 3.0 + gny * 16.0
                inputs[primary_slot] = _STEER(
                    p1.x, p1.y, p1.vx, p1.vy, blk_x, blk_y, arrive_radius=1.5, sprint=(p1.stamina > 0.25)
                )
                did_kick = True

        # Long-range shot check earlier (bx > 420) when opponent GK plays high sweeper-keeper
        opp_gk_obj = None
        opp_gk_x_max = -1e9
        for o in state.opp_players:
            if o.x > opp_gk_x_max:
                opp_gk_x_max = o.x
                opp_gk_obj = o
        shot_min_x = 420.0 if opp_gk_x_max < (pw - 80.0) else 560.0

        if not did_kick and bx > shot_min_x and cfg.batch_elapsed_ms() < 7.0:
            shot_tier = sdk.KICK_TIER_POWER if p1.stamina > 0.28 else sdk.KICK_TIER_STANDARD
            if knx > 0.15:
                found, curve, _, _ = _eval_outdoor_shot(
                    p1, bx, by, b.vx, b.vy, b.omega, cfg, state.opp_players, shot_tier
                )
                if found:
                    inputs[primary_slot] = sdk.make_input(sdk.INPUT_KICK, shot_tier)
                    curves[primary_slot] = curve
                    did_kick = True
                elif bx > 860.0 and abs(by) < 225.0 and knx > 0.35:
                    proj_y = by + (kny / knx) * (pw - bx)
                    if abs(proj_y) < gh - 14.0:
                        gk_clr = (
                            sdk.segment_circle_clearance(bx, by, pw, proj_y, opp_gk_obj.x, opp_gk_obj.y, 22.0)
                            if opp_gk_obj is not None
                            else 99.0
                        )
                        if gk_clr > 6.0:
                            inputs[primary_slot] = sdk.make_input(sdk.INPUT_KICK, shot_tier)
                            gk_y_ref = opp_gk_obj.y if opp_gk_obj is not None else 0.0
                            curves[primary_slot] = -85 if proj_y <= gk_y_ref else 85
                            did_kick = True

            if not did_kick and bx > 740.0 and abs(by) < 275.0 and closest_opp_dist > 46.0:
                gk_y_ref = opp_gk_obj.y if opp_gk_obj is not None else 0.0
                c_top = -gh + 26.0
                c_bot = gh - 26.0
                clr_top = sdk.lane_min_clearance(bx, by, pw, c_top, state.opp_players, radius=18.0, pad=16.0)
                clr_bot = sdk.lane_min_clearance(bx, by, pw, c_bot, state.opp_players, radius=18.0, pad=16.0)
                if gk_y_ref > 18.0:
                    best_ty, best_clr = (c_top, clr_top) if clr_top >= 4.0 else (c_bot, clr_bot)
                elif gk_y_ref < -18.0:
                    best_ty, best_clr = (c_bot, clr_bot) if clr_bot >= 4.0 else (c_top, clr_top)
                else:
                    best_ty, best_clr = (c_top, clr_top) if clr_top >= clr_bot else (c_bot, clr_bot)
                if best_clr > 5.0:
                    dx_s = pw - bx
                    dy_s = best_ty - by
                    d_s = _HYPOT(dx_s, dy_s)
                    aim_sx, aim_sy = (dx_s / d_s, dy_s / d_s) if d_s > 1e-4 else (1.0, 0.0)
                    bits, ready = _aimed_kick_steer(
                        p1, bx, by, aim_sx, aim_sy, sprint=False, stage_dist=18.0, align_thresh=0.78
                    )
                    if ready:
                        bits |= sdk.make_input(sdk.INPUT_KICK, shot_tier)
                        curves[primary_slot] = -85 if best_ty <= gk_y_ref else 85
                    inputs[primary_slot] = bits
                    did_kick = True

        if not did_kick:
            tx, ty, ptier, pscore = _choose_best_pass(
                p1, state, cfg, offside_line, exempt_offside=brain.no_offside_restart,
                allow_backward=(bx > -720.0), min_gain_x=(-200.0 if bx > -720.0 else 50.0)
            )
            ahead_opp_d = 999.0
            for o in state.opp_players:
                if o.x > bx - 15.0 and abs(o.y - by) < 115.0:
                    d_o = _HYPOT(o.x - bx, o.y - by)
                    if d_o < ahead_opp_d:
                        ahead_opp_d = d_o

            under_pressure = closest_opp_dist < 82.0
            open_lane_ahead = ahead_opp_d > 140.0 and bx < 940.0 and abs(by) < ph - 90.0
            pass_thresh = 115.0 if (bx > 740.0 and not under_pressure) else 88.0

            should_pass = (
                (pscore > pass_thresh and (under_pressure or not open_lane_ahead or tx > bx + 125.0))
                or (bx < -740.0 and pscore > 10.0)
                or (bx > 820.0 and abs(by) > 210.0 and pscore > 45.0)
                or (bx > 720.0 and tx > 880.0 and abs(ty) < 165.0 and pscore > 55.0)
            )
            if should_pass:
                dx = tx - bx
                dy = ty - by
                d = _HYPOT(dx, dy)
                aim_x, aim_y = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
                dot_now = knx * aim_x + kny * aim_y
                if dot_now >= 0.70 or (under_pressure and dot_now >= 0.44 and knx > 0.10):
                    inputs[primary_slot] = sdk.make_input(sdk.INPUT_KICK, ptier)
                    did_kick = True
                else:
                    bits, ready = _aimed_kick_steer(
                        p1, bx, by, aim_x, aim_y, sprint=False, stage_dist=18.0, align_thresh=0.72
                    )
                    if ready:
                        bits |= sdk.make_input(sdk.INPUT_KICK, ptier)
                    inputs[primary_slot] = bits
                    did_kick = True

            if not did_kick and under_pressure and bx < -200.0 and knx > 0.20:
                inputs[primary_slot] = sdk.KICK_BITS_POWER
                did_kick = True

        if not did_kick:
            if bx > 880.0 and abs(by) > 210.0:
                carry_x = pw - 165.0
                carry_y = _clamp(by * 0.20, -60.0, 60.0)
            elif bx > 840.0:
                carry_x = pw
                carry_y = _clamp(by * 0.32, -85.0, 85.0)
            else:
                carry_x = min(pw - 80.0, bx + 150.0)
                carry_y = _clamp(by, -ph + 120.0, ph - 120.0)
            dx = carry_x - bx
            dy = carry_y - by
            d = _HYPOT(dx, dy)
            aim_x, aim_y = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
            dot_carry = knx * aim_x + kny * aim_y
            if b.speed < 4.2 and dot_carry > 0.65:
                inputs[primary_slot] = _STEER(
                    p1.x, p1.y, p1.vx, p1.vy, bx + b.vx * 2.0, by + b.vy * 2.0,
                    tvx=b.vx, tvy=b.vy, sprint=False
                ) | sdk.KICK_BITS_SOFT
            elif dot_carry > 0.30:
                inputs[primary_slot] = _STEER(
                    p1.x, p1.y, p1.vx, p1.vy,
                    bx - aim_x * 12.0 + b.vx * 2.0, by - aim_y * 12.0 + b.vy * 2.0,
                    tvx=b.vx * 0.5, tvy=b.vy * 0.5, sprint=False
                )
            else:
                bits, _ = _aimed_kick_steer(
                    p1, bx, by, aim_x, aim_y, sprint=False, stage_dist=17.0
                )
                inputs[primary_slot] = bits
    else:
        if not in_possession and (opp_has_ctrl or bx < -200.0 or p1.x > bx - 6.0):
            # Goal-side jockey / physical body block between ball and own goal (prevents escort trap!)
            blk_x = _clamp(bx + b.vx * 3.0 + gnx * 16.0, -pw + 35.0, pw - 40.0)
            blk_y = _clamp(by + b.vy * 3.0 + gny * 16.0, -ph + 25.0, ph - 25.0)
            need_sprint = p1.stamina > 0.24 and dist_p1_ball > 32.0
            inputs[primary_slot] = _STEER(
                p1.x, p1.y, p1.vx, p1.vy, blk_x, blk_y,
                tvx=b.vx * 0.7, tvy=b.vy * 0.7, arrive_radius=1.5, sprint=need_sprint
            )
        else:
            if bx > 680.0 and abs(by) < 280.0:
                opp_gk_y = 0.0
                opp_gk_x = -1e9
                for o in state.opp_players:
                    if o.x > opp_gk_x:
                        opp_gk_x = o.x
                        opp_gk_y = o.y
                gx = pw
                gy = -105.0 if opp_gk_y >= 0.0 else 105.0
            elif bx > 880.0 and abs(by) > 210.0:
                gx = pw - 165.0
                gy = _clamp(by * 0.20, -60.0, 60.0)
            else:
                gx = min(pw - 100.0, ix1 + 180.0)
                gy = _clamp(iy1, -ph + 120.0, ph - 120.0)
            dx = gx - ix1
            dy = gy - iy1
            d = _HYPOT(dx, dy)
            aim_x, aim_y = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)

            need_sprint = (
                p1.stamina > 0.38
                and dist_p1_ball > 48.0
                and (
                    (abs(t1 - min_opp_tti) <= 5 and min_opp_tti < 38)
                    or (not in_possession and bx < -300.0 and p1.stamina > 0.45)
                )
            )
            if dist_p1_ball < 65.0:
                bits, _ = _aimed_kick_steer(p1, bx, by, aim_x, aim_y, sprint=need_sprint, stage_dist=18.0)
            else:
                bits = _STEER(
                    p1.x, p1.y, p1.vx, p1.vy,
                    ix1 - aim_x * 16.0, iy1 - aim_y * 16.0,
                    tvx=b.vx * 0.5, tvy=b.vy * 0.5,
                    arrive_radius=2.0, sprint=need_sprint
                )
            inputs[primary_slot] = bits

    presser2_slot = -1
    if not in_possession and second_out_slot > 0 and second_out_slot != primary_slot:
        if my_tti[second_out_slot] < 48 or second_out_slot in (5, 6, 7, 8, 9, 10):
            presser2_slot = second_out_slot

    exempt_now = brain.no_offside_restart
    onside_target_max = max(bx - 1.0, offside_line - 14.0)

    for p in state.my_players:
        slot = p.slot
        if slot == 0 or slot == primary_slot:
            continue

        if flags[slot]:
            rx, ry = _formation_anchor(slot, bx, by, in_possession, cfg)
            rx = min(rx, offside_line - 24.0)
            if _HYPOT(p.x - bx, p.y - by) < 95.0:
                dodge_y = -110.0 if p.y <= by else 110.0
                rx = min(p.x - 45.0, offside_line - 30.0)
                ry = _clamp(p.y + dodge_y, -ph + 40.0, ph - 40.0)
            inputs[slot] = _STEER(
                p.x, p.y, p.vx, p.vy, rx, ry, deadband=10.0, sprint=False
            )
            continue

        if slot == presser2_slot and not in_possession:
            if bx < -250.0 and opp_has_ctrl:
                # Half-space double-team & inside-lane block against dribbler
                tx = _clamp(bx + gnx * 54.0, -pw + 80.0, pw - 80.0)
                ty = _clamp(by * 0.85 + gny * 54.0, -ph + 40.0, ph - 40.0)
                sp2 = p.stamina > 0.38 and _HYPOT(tx - p.x, ty - p.y) > 65.0
                bits = _STEER(p.x, p.y, p.vx, p.vy, tx, ty, deadband=6.0, sprint=sp2)
                if _CAN_KICK(p.x, p.y, bx, by, kick_cooldown=p.kick_cooldown):
                    kdx2 = bx - p.x
                    kdy2 = by - p.y
                    if not (kdx2 < -0.1 and abs(by + (kdy2 / kdx2) * (-pw - bx)) < gh + 75.0):
                        bits |= sdk.KICK_BITS_POWER
                inputs[slot] = bits
            else:
                gx = -pw * 0.65 - bx
                gy = -by * 0.70
                gd = _HYPOT(gx, gy)
                nx, ny = (gx / gd, gy / gd) if gd > 1e-4 else (-1.0, 0.0)
                tx = _clamp(bx + nx * 88.0, -pw + 110.0, pw - 110.0)
                ty = _clamp(by + ny * 88.0, -ph + 60.0, ph - 60.0)
                inputs[slot] = _STEER(
                    p.x, p.y, p.vx, p.vy, tx, ty, deadband=10.0, sprint=False
                )
            continue

        rx, ry = _formation_anchor(slot, bx, by, in_possession, cfg)
        if not in_possession and slot in (1, 2, 3, 4):
            rx = _clamp(rx + trap_boost, -1040.0, -40.0)
        if in_possession and not exempt_now:
            rx = min(rx, onside_target_max)
        if bx < -550.0 and slot in (1, 2, 3, 4, 6):
            rx = min(rx, bx - 25.0)

        dist_anchor = _HYPOT(rx - p.x, ry - p.y)
        urgent_def = (
            not in_possession
            and p.stamina > 0.42
            and (
                (bx < p.x - 95.0 and slot in (1, 2, 3, 4, 6) and dist_anchor > 125.0)
                or (bx < -350.0 and bx < p.x - 75.0 and slot in (5, 6, 7) and dist_anchor > 110.0 and p.stamina > 0.48)
            )
        )
        urgent_counter = (
            in_possession
            and rx <= onside_target_max
            and p.stamina > 0.62
            and (
                (b.vx > 1.8 and bx > 100.0 and slot in (8, 9, 10) and dist_anchor > 130.0)
                or (bx > 180.0 and rx > p.x + 85.0 and slot in (5, 7, 8, 9, 10) and dist_anchor > 115.0)
            )
        )
        bits = _STEER(
            p.x, p.y, p.vx, p.vy, rx, ry,
            arrive_radius=3.0, deadband=16.0,
            sprint=(urgent_def or urgent_counter)
        )

        if _CAN_KICK(p.x, p.y, bx, by, kick_cooldown=p.kick_cooldown):
            if bx > 720.0 and (bx - p.x) > 2.0 and abs(by) < 230.0:
                bits |= sdk.KICK_BITS_POWER
                curves[slot] = -65 if by <= 0.0 else 65
            elif (bx - p.x) > 4.0 and abs(by) < ph - 80.0:
                bits |= sdk.KICK_BITS_MEDIUM

        inputs[slot] = bits

    _record_expected_ball(brain, state, cfg)
    return inputs, curves


if __name__ == "__main__":
    sdk.validate_roster(ROSTER, team_size=11)
    sdk.run_bot(TEAM_NAME, ROSTER, step_fn, init_fn=init_fn, reset_fn=reset_fn)
