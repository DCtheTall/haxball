"""SierraVerdeCF (team_01) — Tournament v8 11v11 Outdoor Soccer Bot.

Tactical Identity: Dynamic 4-2-3-1 ("La Marea Compacta")
  - Slot 0:  GK  (Sweeper-Keeper & Goal-Kick Specialist)
  - Slot 1:  LB  (Overlapping Left Fullback)
  - Slot 2:  LCB (Left Center-Back, Offside-Line Anchor)
  - Slot 3:  RCB (Right Center-Back, Offside-Line Anchor)
  - Slot 4:  RB  (Overlapping Right Fullback)
  - Slot 5:  LDM (Left Double Pivot #6)
  - Slot 6:  CAM (Central Playmaker #10, Half-Space & Cutback Finisher)
  - Slot 7:  RDM (Right Double Pivot #8)
  - Slot 8:  LW  (Left Inside Forward / Far-Post Runner)
  - Slot 9:  ST  (Center Forward #9, Offside-Line Pin & Finisher)
  - Slot 10: RW  (Right Inside Forward / Far-Post Runner)

Built on `sdk/haxball_sdk.py` (`v0.8.0`) with zero-allocation 60 FPS loop,
self-tracked FIFA Law 11 offside awareness, synchronized back-4 offside trap,
outdoor Magnus curve-shot evaluation (zero sideline wall bank assumptions),
dedicated throw-in / corner / goal-kick / offside-restart plays, and zonal
active-rest stamina discipline for 32,400-tick (9-minute) halves.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "sdk"))
import haxball_sdk as sdk  # noqa: E402

TEAM_NAME = "SierraVerdeCF"

# 11-player zero-sum 6-stat roster (sum == 0.0 for each slot).
ROSTER: list[dict[str, float]] = [
    # 0: GK — Sweeper-Keeper + Cannon Goal Kick (0.195 sprint, 7.20 kick)
    {"cruise": 1.0, "sprint": 0.84, "kick": 1.0, "stamina": -1.0, "regen": -0.84, "finesse": -1.0},
    # 1: LB — Overlapping Left Fullback
    {"cruise": 1.0, "sprint": 0.50, "kick": 0.80, "stamina": -0.30, "regen": -1.0, "finesse": -1.0},
    # 2: LCB — Left Center-Back (0.195 max compound sprint, 7.20 clearance)
    {"cruise": 1.0, "sprint": 0.84, "kick": 1.0, "stamina": -0.84, "regen": -1.0, "finesse": -1.0},
    # 3: RCB — Right Center-Back (0.195 max compound sprint, 7.20 clearance)
    {"cruise": 1.0, "sprint": 0.84, "kick": 1.0, "stamina": -0.84, "regen": -1.0, "finesse": -1.0},
    # 4: RB — Overlapping Right Fullback (0.195 max compound sprint, 0.87 stam)
    {"cruise": 1.0, "sprint": 0.84, "kick": 0.80, "stamina": -0.64, "regen": -1.0, "finesse": -1.0},
    # 5: LDM — Left Double Pivot #6
    {"cruise": 1.0, "sprint": 0.25, "kick": 0.80, "stamina": -0.15, "regen": -1.0, "finesse": -0.90},
    # 6: CAM — Central Playmaker #10 (high finesse + crisp kick for curlers & through-balls)
    {"cruise": 1.0, "sprint": 0.10, "kick": 0.90, "stamina": -1.0, "regen": -1.0, "finesse": 0.0},
    # 7: RDM — Right Double Pivot #8
    {"cruise": 1.0, "sprint": 0.25, "kick": 0.80, "stamina": -0.15, "regen": -1.0, "finesse": -0.90},
    # 8: LW — Left Inside Forward (fast + curved finishing)
    {"cruise": 1.0, "sprint": 0.45, "kick": 0.90, "stamina": -1.0, "regen": -1.0, "finesse": -0.35},
    # 9: ST — Center Forward #9 (7.20 finisher + 1.525x blistering breakaway pace)
    {"cruise": 1.0, "sprint": 0.70, "kick": 1.0, "stamina": -1.0, "regen": -1.0, "finesse": -0.70},
    # 10: RW — Right Inside Forward (fast + curved finishing)
    {"cruise": 1.0, "sprint": 0.45, "kick": 0.90, "stamina": -1.0, "regen": -1.0, "finesse": -0.35},
]

# Precomputed unit reach table shortcut from SDK
_REACH_096 = sdk._REACH_096
_DRIFT_096 = sdk._DRIFT_096

# Role slot aliases
SLOT_GK = 0
SLOT_LB = 1
SLOT_LCB = 2
SLOT_RCB = 3
SLOT_RB = 4
SLOT_LDM = 5
SLOT_CAM = 6
SLOT_RDM = 7
SLOT_LW = 8
SLOT_ST = 9
SLOT_RW = 10

_SHOT_CURVES_FULL = (0, -75, 75, -100, 100)
_SHOT_CURVES_FAST = (0, -85, 85)
_SHOT_CURVES_MIN = (0,)

_PRED: sdk.BallPredictor | None = None
_MEM_BY_MATCH: dict[int, "MatchMem"] = {}


class MatchMem:
    """Zero-allocation per-match state tracker."""

    __slots__ = (
        "prev_tick",
        "prev_phase",
        "prev_bx",
        "prev_by",
        "prev_bvx",
        "prev_bvy",
        "offside_flagged",
        "exempt_restart",
        "carrier_slot",
        "presser_slot",
        "set_piece_ticks",
        "sp_taker",
        "sp_best_dist",
        "sp_stall_ticks",
        "pass_target",
        "pass_timer",
        "last_wing_sign",
        "inputs",
        "curves",
    )

    def __init__(self) -> None:
        self.prev_tick: int = -1
        self.prev_phase: int = -1
        self.prev_bx: float = 0.0
        self.prev_by: float = 0.0
        self.prev_bvx: float = 0.0
        self.prev_bvy: float = 0.0
        self.offside_flagged: list[bool] = [False] * 11
        self.exempt_restart: bool = False
        self.carrier_slot: int = -1
        self.presser_slot: int = -1
        self.set_piece_ticks: int = 0
        self.sp_taker: int = -1
        self.sp_best_dist: float = 1e9
        self.sp_stall_ticks: int = 0
        self.pass_target: int = -1
        self.pass_timer: int = 0
        self.last_wing_sign: float = 1.0
        self.inputs: list[int] = [0] * 11
        self.curves: list[int] = [0] * 11

    def reset(self) -> None:
        self.prev_tick = -1
        self.prev_phase = -1
        self.prev_bx = 0.0
        self.prev_by = 0.0
        self.prev_bvx = 0.0
        self.prev_bvy = 0.0
        for i in range(11):
            self.offside_flagged[i] = False
        self.exempt_restart = False
        self.carrier_slot = -1
        self.presser_slot = -1
        self.set_piece_ticks = 0
        self.sp_taker = -1
        self.sp_best_dist = 1e9
        self.sp_stall_ticks = 0
        self.pass_target = -1
        self.pass_timer = 0


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _init_fn(cfg: sdk.InitConfig) -> None:
    global _PRED
    _PRED = sdk.BallPredictor(cfg, max_ticks=56)
    _MEM_BY_MATCH.clear()


def _reset_fn(match_ids: list[int], cfg: sdk.InitConfig) -> None:
    for mid in match_ids:
        mem = _MEM_BY_MATCH.get(mid)
        if mem is not None:
            mem.reset()


def _trace_outdoor_shot(
    bx: float,
    by: float,
    vx: float,
    vy: float,
    omega: float,
    cfg: sdk.InitConfig,
    opp_players: list[sdk.PlayerView],
    opp_gk_x: float,
    opp_gk_y: float,
    opp_gk_accel: float,
) -> tuple[bool, float, int, float]:
    """Stateless stride-3 outdoor Magnus shot tracer (NO sideline/endline wall bounces).

    Returns `(scores_goal, cross_y, cross_tick, gk_margin)`.
    """
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    r = sdk.BALL_RADIUS
    # Post centers at (pw, ±gh) with post_radius=8 and ball_radius=10 => clear inside ±(gh - 20)
    mouth_lim = gh - 20.0
    side_lim = ph - r
    mag_c = cfg.magnus_coef * 3.0 if cfg.curve_shots_enabled else 0.0
    damp_s = sdk.BALL_DAMPING ** 3
    spin_damp_s = cfg.spin_damping ** 3
    curve_on = cfg.curve_shots_enabled

    x = bx
    y = by
    w = omega if curve_on else 0.0
    t = 0
    block_r_sq = 25.0 * 25.0

    # Pre-filter opponents roughly in front of the ball
    min_bx = bx - 20.0
    for _ in range(28):  # up to 84 ticks
        px = x
        py = y
        if curve_on and w != 0.0:
            k = mag_c * w
            nvx = vx - k * vy
            nvy = vy + k * vx
            vx = nvx
            vy = nvy

        x += vx * 3.0
        y += vy * 3.0
        t += 3

        # Outdoor rule: leaving sideline before goal line is Out of Bounds (no bounce!)
        if y < -side_lim or y > side_lim:
            if x < pw:
                return False, y, t, -999.0

        # Goal line crossing check
        if x >= pw and x > px:
            frac = (pw - px) / (x - px)
            cross_y = py + (y - py) * frac
            cross_t = max(1, t - 3 + int(round(frac * 3.0)))
            if -mouth_lim <= cross_y <= mouth_lim:
                # Check if opposing GK can intercept cross_y in cross_t ticks (account for reaction/damping inertia)
                eff_t = cross_t - 4 if cross_t > 5 else 1
                idx_t = eff_t if eff_t <= 128 else 128
                gk_reach = 29.0 + (opp_gk_accel * 0.88) * _REACH_096[idx_t]
                gk_dist = math.hypot(pw - 22.0 - opp_gk_x, cross_y - opp_gk_y)
                gk_margin = gk_dist - gk_reach
                return True, cross_y, cross_t, gk_margin
            return False, cross_y, cross_t, -999.0

        # Check defender block (skip far opponents)
        for op in opp_players:
            ox = op.x
            if ox < min_bx or ox > pw + 10.0:
                continue
            dx = ox + op.vx * 2.0 - x
            if dx < -35.0 or dx > 35.0:
                continue
            dy = op.y + op.vy * 2.0 - y
            if dx * dx + dy * dy <= block_r_sq:
                return False, y, t, -999.0

        vx *= damp_s
        vy *= damp_s
        if curve_on and w != 0.0:
            w *= spin_damp_s
            if -1e-6 < w < 1e-6:
                w = 0.0
        if vx * vx + vy * vy < 0.09:
            break

    return False, y, t, -999.0


def _update_offside_tracker(
    mem: MatchMem,
    state: sdk.CanonicalState,
    opp_offside_line: float,
) -> None:
    """Update self-tracked FIFA Law 11 offside flags and touch detection."""
    if state.is_goal_scored or state.is_our_kickoff or state.is_opp_kickoff:
        mem.exempt_restart = False
        for i in range(11):
            mem.offside_flagged[i] = False
        return

    if state.is_our_set_piece:
        if state.set_piece_kind in (
            sdk.SET_PIECE_THROW_IN,
            sdk.SET_PIECE_CORNER_KICK,
            sdk.SET_PIECE_GOAL_KICK,
        ):
            mem.exempt_restart = True
        else:
            mem.exempt_restart = False
        for i in range(11):
            mem.offside_flagged[i] = False
        return

    if state.is_opp_set_piece:
        mem.exempt_restart = False
        for i in range(11):
            mem.offside_flagged[i] = False
        return

    # Playing phase: detect if we just exited an exempt restart or if someone touched the ball
    b = state.ball
    dvx = b.vx - mem.prev_bvx
    dvy = b.vy - mem.prev_bvy
    speed_jump = dvx * dvx + dvy * dvy > 0.20

    # Check opponent touch first (resets our offside flags)
    opp_touched = False
    for op in state.opp_players:
        if op.kick_cooldown == sdk.KICK_COOLDOWN_TICKS:
            opp_touched = True
            break
        if speed_jump:
            dx = op.x - b.x
            dy = op.y - b.y
            if dx * dx + dy * dy <= 32.0 * 32.0:
                opp_touched = True
                break

    if opp_touched:
        mem.exempt_restart = False
        for i in range(11):
            mem.offside_flagged[i] = False
        return

    # Check our touch
    my_touch_slot = -1
    my_players = state.my_players
    for i in range(11):
        p = my_players[i]
        if p.kick_cooldown == sdk.KICK_COOLDOWN_TICKS:
            my_touch_slot = i
            break
        if speed_jump:
            dx = p.x - b.x
            dy = p.y - b.y
            if dx * dx + dy * dy <= 32.0 * 32.0:
                my_touch_slot = i
                break

    if my_touch_slot >= 0:
        if mem.exempt_restart:
            mem.exempt_restart = False
            for i in range(11):
                mem.offside_flagged[i] = False
        else:
            # Flag teammates ahead of offside line (conservative -4u margin)
            thresh = opp_offside_line - 4.0
            for i in range(11):
                mem.offside_flagged[i] = (i != my_touch_slot) and (my_players[i].x > thresh)


def _choose_best_goal_corner(
    b: sdk.BallView,
    cfg: sdk.InitConfig,
    opp_players: list[sdk.PlayerView],
    opp_gk_y: float,
) -> float:
    """Pick the highest-EV goal target Y among corners & center based on GK separation & blocker clearance."""
    pw = cfg.pitch_half_width
    best_y = _clamp(-opp_gk_y * 0.65, -96.0, 96.0)
    best_score = -1e9
    for cand_y in (-96.0, -45.0, 0.0, 45.0, 96.0):
        clr = sdk.lane_min_clearance(b.x, b.y, pw, cand_y, opp_players, radius=21.0, pad=30.0)
        gk_sep = abs(cand_y - opp_gk_y)
        score = min(clr, 80.0) * 0.08 + min(gk_sep, 160.0) * 0.045
        if clr < 0.0:
            score -= 6.0
        if score > best_score:
            best_score = score
            best_y = cand_y
    return best_y


def _eval_best_shot(
    p: sdk.PlayerView,
    b: sdk.BallView,
    cfg: sdk.InitConfig,
    opp_players: list[sdk.PlayerView],
    opp_gk_x: float,
    opp_gk_y: float,
    opp_gk_accel: float,
    urgent: bool,
) -> tuple[float, int, int, float, float, float]:
    """Evaluate candidate curve shots from current alignment.

    Returns `(best_ev, best_tier, best_curve, dir_x, dir_y, best_gk_margin)`.
    """
    dx = b.x - p.x
    dy = b.y - p.y
    dist = math.hypot(dx, dy)
    if dist < 1e-6:
        dir_x, dir_y = 1.0, 0.0
    else:
        dir_x, dir_y = dx / dist, dy / dist

    if dir_x <= 0.12:
        return -999.0, sdk.KICK_TIER_POWER, 0, dir_x, dir_y, -999.0

    # Budget guard under host spikes
    elapsed = cfg.batch_elapsed_ms()
    if elapsed > 7.5:
        curves = _SHOT_CURVES_MIN
    elif elapsed > 5.5 or urgent:
        curves = _SHOT_CURVES_FAST
    else:
        curves = _SHOT_CURVES_FULL

    tier = sdk.KICK_TIER_POWER if p.stamina_ratio > 0.25 else sdk.KICK_TIER_STANDARD
    best_ev = -999.0
    best_curve = 0
    best_gk_margin = -999.0
    attrs = p.attributes

    for crv in curves:
        nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
            p.x, p.y, b.x, b.y, b.vx, b.vy, b.omega,
            tier=tier, curve=crv, stamina=p.stamina, attrs=attrs,
        )
        scores, cross_y, cross_t, gk_margin = _trace_outdoor_shot(
            b.x, b.y, nvx, nvy, nomega, cfg, opp_players, opp_gk_x, opp_gk_y, opp_gk_accel
        )
        if not scores:
            continue
        ev = 10.0 + min(gk_margin, 80.0) * 0.18 - cross_t * 0.12
        if (cross_y - opp_gk_y) * crv > 0:
            ev += 0.8
        if crv != 0:
            ev -= 0.35
        if ev > best_ev:
            best_ev = ev
            best_curve = crv
            best_gk_margin = gk_margin

    return best_ev, tier, best_curve, dir_x, dir_y, best_gk_margin


def _eval_best_pass(
    shooter_slot: int,
    p: sdk.PlayerView,
    b: sdk.BallView,
    cfg: sdk.InitConfig,
    my_players: list[sdk.PlayerView],
    opp_players: list[sdk.PlayerView],
    opp_offside_line: float,
    offside_flagged: list[bool],
    exempt_offside: bool,
    nearest_opp_dist: float,
) -> tuple[float, int, float, float, int, int]:
    """Find best pass target. Returns `(ev, target_slot, tx, ty, tier, curve)`."""
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    best_ev = -999.0
    best_slot = -1
    best_tx = b.x + 120.0
    best_ty = b.y
    best_tier = sdk.KICK_TIER_MEDIUM
    best_curve = 0

    for j in range(11):
        if j == shooter_slot:
            continue
        if j == SLOT_GK and b.x > -600.0:
            continue  # Don't back-pass across half pitch to GK
        if offside_flagged[j]:
            continue
        mate = my_players[j]
        # FIFA Law 11 check: never pass to a teammate currently ahead of offside line unless behind ball or exempt
        if not exempt_offside:
            if mate.x > opp_offside_line - 6.0 and mate.x > b.x:
                continue

        # Target lead point inside safe pitch bounds (avoid sideline OOB!)
        dx0 = mate.x - b.x
        dy0 = mate.y - b.y
        d = math.hypot(dx0, dy0)
        min_d = 42.0 if b.x > 600.0 else 55.0
        if d < min_d or d > 950.0:
            continue

        lead_t = min(24.0, d * 0.048)
        tx = _clamp(mate.x + mate.vx * lead_t, -pw + 70.0, pw - 50.0)
        ty = _clamp(mate.y + mate.vy * lead_t, -ph + 70.0, ph - 70.0)
        if not exempt_offside and tx > opp_offside_line - 6.0 and tx > b.x:
            tx = opp_offside_line - 10.0

        # Check passing lane clearance (allow slight curve bend around a single mid-lane blocker)
        clr = sdk.lane_min_clearance(b.x, b.y, tx, ty, opp_players, radius=21.0, pad=35.0)
        pass_crv = 0
        if clr < -6.0:
            continue
        if clr < 6.0 and tx > b.x + 80.0 and p.stamina_ratio > 0.30 and d > 180.0:
            # Find which side of the line the nearest blocker sits on and bend around them
            tdx_c = tx - b.x
            tdy_c = ty - b.y
            tlen_c = math.hypot(tdx_c, tdy_c)
            if tlen_c > 1e-6:
                ux_c, uy_c = tdx_c / tlen_c, tdy_c / tlen_c
                best_b_proj = 1e9
                side_val = 0.0
                for op in opp_players:
                    odx = op.x - b.x
                    ody = op.y - b.y
                    proj = odx * ux_c + ody * uy_c
                    if 20.0 < proj < tlen_c - 20.0:
                        perp = odx * (-uy_c) + ody * ux_c
                        if abs(perp) < 35.0 and proj < best_b_proj:
                            best_b_proj = proj
                            side_val = perp
                if best_b_proj < 1e8:
                    # Bend away from blocker side (omega > 0 curves left of velocity in +X/+Y: (-vy, vx))
                    pass_crv = -65 if side_val > 0.0 else 65
        elif clr < 2.0:
            continue

        # Receiver openness (squared distance)
        min_opp_sq = 1e9
        for op in opp_players:
            odx = op.x - tx
            ody = op.y - ty
            odsq = odx * odx + ody * ody
            if odsq < min_opp_sq:
                min_opp_sq = odsq
        min_opp_rec = math.sqrt(min_opp_sq)
        if min_opp_rec < 45.0 and tx < 750.0:
            continue

        # Select appropriate kick power tier
        if d < 200.0:
            tier = sdk.KICK_TIER_SOFT
        elif d < 420.0:
            tier = sdk.KICK_TIER_MEDIUM
        elif d < 670.0:
            tier = sdk.KICK_TIER_STANDARD
        else:
            tier = sdk.KICK_TIER_POWER

        # Base EV: forward progression + openness + clearance
        ev = (tx - b.x) * 0.015 + min(min_opp_rec, 260.0) * 0.016 + min(max(clr, 0.0), 80.0) * 0.025

        # Penalty for backward pass unless under heavy pressure
        if tx < b.x - 40.0:
            ev -= 3.4 if nearest_opp_dist > 110.0 else 0.8

        # Bonus for dangerous cutback / box entry / cross
        if tx > 800.0 and abs(ty) < 220.0:
            ev += 5.2
        elif tx > 550.0 and abs(ty) < 320.0:
            ev += 2.0

        # Bonus for finding CAM/ST/Wingers ahead of midfield
        if j in (SLOT_ST, SLOT_CAM, SLOT_LW, SLOT_RW) and tx > b.x + 70.0:
            ev += 1.4

        # Bonus when carrier is pressed
        if nearest_opp_dist < 105.0:
            ev += 2.4

        # Alignment penalty/bonus (prefer passes we're already roughly behind)
        pdx = b.x - p.x
        pdy = b.y - p.y
        pd_len = math.hypot(pdx, pdy)
        tdx = tx - b.x
        tdy = ty - b.y
        td_len = math.hypot(tdx, tdy)
        if pd_len > 1e-6 and td_len > 1e-6:
            cos_a = (pdx * tdx + pdy * tdy) / (pd_len * td_len)
            ev += (cos_a - 0.5) * 1.4

        if ev > best_ev:
            best_ev = ev
            best_slot = j
            best_tx = tx
            best_ty = ty
            best_tier = tier
            best_curve = pass_crv

    return best_ev, best_slot, best_tx, best_ty, best_tier, best_curve


def _choose_open_dribble_dir(
    b: sdk.BallView,
    cfg: sdk.InitConfig,
    opp_players: list[sdk.PlayerView],
) -> tuple[float, float, float]:
    """Pick best forward/diagonal carry direction avoiding sidelines and opponents.

    Returns `(dir_x, dir_y, openness_score)`.
    """
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gx = pw
    gy = 0.0
    # Aim toward goal mouth or slightly inside if near sidelines
    aim_y = _clamp(b.y * 0.65, -ph + 140.0, ph - 140.0) if b.x < 750.0 else _clamp(b.y * 0.35, -80.0, 80.0)
    dx = gx - b.x
    dy = aim_y - b.y
    d = math.hypot(dx, dy)
    if d < 1e-6:
        base_x, base_y = 1.0, 0.0
    else:
        base_x, base_y = dx / d, dy / d

    # Test 3 angles: straight, -25 deg, +25 deg
    best_s = -1e9
    best_dx, best_dy = base_x, base_y
    for sin_a, cos_a in ((0.0, 1.0), (-0.4226, 0.9063), (0.4226, 0.9063)):
        vx = base_x * cos_a - base_y * sin_a
        vy = base_x * sin_a + base_y * cos_a
        if vx < 0.15:
            continue
        look_x = b.x + vx * 160.0
        look_y = b.y + vy * 160.0
        # Penalize approaching sideline OOB
        if abs(look_y) > ph - 65.0:
            continue
        clr = sdk.lane_min_clearance(b.x, b.y, look_x, look_y, opp_players, radius=24.0, pad=30.0)
        score = min(clr, 120.0) + vx * 20.0 - abs(look_y) * 0.02
        if score > best_s:
            best_s = score
            best_dx, best_dy = vx, vy

    return best_dx, best_dy, best_s


def _steer_behind_ball_and_kick(
    p: sdk.PlayerView,
    b: sdk.BallView,
    tx: float,
    ty: float,
    tier: int,
    curve: int,
    sprint_approach: bool,
    align_thresh: float = 0.86,
) -> tuple[int, int]:
    """Approach behind ball along `(tx - b.x, ty - b.y)` and kick only when aligned."""
    tdx = tx - b.x
    tdy = ty - b.y
    td = math.hypot(tdx, tdy)
    if td < 1e-6:
        ux, uy = 1.0, 0.0
    else:
        ux, uy = tdx / td, tdy / td

    if sdk.can_kick(p.x, p.y, b.x, b.y, kick_cooldown=p.kick_cooldown):
        pdx = b.x - p.x
        pdy = b.y - p.y
        pd = math.hypot(pdx, pdy)
        dot = (pdx * ux + pdy * uy) / pd if pd > 1e-6 else 1.0
        if dot >= align_thresh:
            bits = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, b.x, b.y, sprint=False)
            bits = sdk.make_input(bits | sdk.INPUT_KICK, tier)
            return bits, curve

    # Orbit/align just behind the ball on the opposite side of target
    ax = b.x - ux * 23.0
    ay = b.y - uy * 23.0
    bits = sdk.steer_to_point(
        p.x, p.y, p.vx, p.vy, ax, ay,
        tvx=b.vx, tvy=b.vy, arrive_radius=2.5, sprint=sprint_approach and p.stamina_ratio > 0.15,
    )
    return bits, 0


def _gk_step(
    gk: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    pred: sdk.BallPredictor,
    pred_n: int,
    my_players: list[sdk.PlayerView],
    opp_players: list[sdk.PlayerView],
    best_opp_tti: int,
) -> tuple[int, int]:
    """Sweeper-Keeper, Shot-Stopper, and Goal-Kick Specialist (Slot 0)."""
    b = state.ball
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height

    # 1. Own Goal Kick (`SET_PIECE_GOAL_KICK`): ONLY slot 0 can kick!
    if state.is_our_set_piece and state.set_piece_kind == sdk.SET_PIECE_GOAL_KICK:
        # Look for best open teammate (short fullback/pivot or long wing/ST since offside is exempt!)
        best_ev = -999.0
        best_tx, best_ty = 0.0, 0.0
        best_tier = sdk.KICK_TIER_POWER
        for j in range(1, 11):
            m = my_players[j]
            d = math.hypot(m.x - b.x, m.y - b.y)
            if d < 120.0:
                continue
            clr = sdk.lane_min_clearance(b.x, b.y, m.x, m.y, opp_players, radius=24.0, pad=35.0)
            if clr < 10.0:
                continue
            min_opp = 999.0
            for op in opp_players:
                od = math.hypot(op.x - m.x, op.y - m.y)
                if od < min_opp:
                    min_opp = od
            ev = (m.x - b.x) * 0.008 + min(min_opp, 250.0) * 0.02 + min(clr, 100.0) * 0.03
            if abs(m.y) > ph - 90.0:
                ev -= 2.0
            if ev > best_ev:
                best_ev = ev
                best_tx = m.x + m.vx * 8.0
                best_ty = _clamp(m.y + m.vy * 8.0, -ph + 80.0, ph - 80.0)
                best_tier = sdk.KICK_TIER_STANDARD if d < 620.0 else sdk.KICK_TIER_POWER

        if best_ev < -500.0:
            best_tx = -300.0
            best_ty = -250.0 if b.y > 0.0 else 250.0
            best_tier = sdk.KICK_TIER_POWER
        return _steer_behind_ball_and_kick(gk, b, best_tx, best_ty, best_tier, 0, sprint_approach=False, align_thresh=0.82)

    # 2. If GK can kick right now in open play: pass cleanly to open teammate or power clear!
    if state.is_playing and sdk.can_kick(gk.x, gk.y, b.x, b.y, kick_cooldown=gk.kick_cooldown):
        # Check immediate pass to open fullback/pivot/winger
        best_ev = -999.0
        best_tx, best_ty = 0.0, 0.0
        best_tier = sdk.KICK_TIER_STANDARD
        for j in (SLOT_LB, SLOT_RB, SLOT_LDM, SLOT_RDM, SLOT_LW, SLOT_RW, SLOT_CAM):
            m = my_players[j]
            if m.x < b.x + 90.0:
                continue
            clr = sdk.lane_min_clearance(b.x, b.y, m.x, m.y, opp_players, radius=24.0, pad=35.0)
            if clr < 18.0:
                continue
            ev = min(clr, 90.0) * 0.04 + (m.x - b.x) * 0.006
            if ev > best_ev:
                best_ev = ev
                best_tx = m.x
                best_ty = _clamp(m.y, -ph + 90.0, ph - 90.0)
                d = math.hypot(m.x - b.x, m.y - b.y)
                best_tier = sdk.KICK_TIER_STANDARD if d < 650.0 else sdk.KICK_TIER_POWER
        if best_ev > 2.0:
            return _steer_behind_ball_and_kick(gk, b, best_tx, best_ty, best_tier, 0, False, align_thresh=0.72)
        # Emergency upfield clearance away from own goal
        clr_y = -320.0 if b.y < 0.0 else 320.0
        return _steer_behind_ball_and_kick(gk, b, b.x + 400.0, clr_y, sdk.KICK_TIER_POWER, 0, False, align_thresh=0.55)

    # 3. Shot-stopping: check if predicted ball trajectory threatens our goal line
    xs = pred.xs
    ys = pred.ys
    gk_sprint_accel = gk.effective_accel(sprinting=True)
    gk_cruise_accel = gk.effective_accel(sprinting=False)
    threat_y = None
    threat_t = 999
    goal_line_x = -pw + 18.0
    for t in range(1, pred_n + 1):
        if xs[t] <= goal_line_x and xs[t - 1] > goal_line_x:
            dx = xs[t] - xs[t - 1]
            frac = (goal_line_x - xs[t - 1]) / dx if abs(dx) > 1e-6 else 0.0
            cy = ys[t - 1] + (ys[t] - ys[t - 1]) * frac
            if abs(cy) <= gh + 32.0:
                threat_y = _clamp(cy, -(gh - 26.0), gh - 26.0)
                threat_t = t
            break

    if threat_y is not None:
        # Intercept on the predicted path ONLY if GK clearly wins race and stays inside goal mouth
        if abs(threat_y) <= gh - 22.0:
            hit = sdk.time_to_intercept_traj(
                gk.x, gk.y, gk.vx, gk.vy, xs, ys, min(pred_n, threat_t + 2),
                accel=gk_sprint_accel, step=2,
            )
            if hit is not None and hit[1] < -pw + 260.0 and abs(hit[2]) <= gh - 20.0 and hit[0] <= best_opp_tti:
                return sdk.steer_to_point(
                    gk.x, gk.y, gk.vx, gk.vy, hit[1], hit[2],
                    sprint=gk.stamina_ratio > 0.06,
                ), 0
        return sdk.steer_to_point(
            gk.x, gk.y, gk.vx, gk.vy, -pw + 34.0, threat_y,
            sprint=gk.stamina_ratio > 0.06,
        ), 0

    # 4. Safe sweep strictly inside central goal mouth when GK clearly wins the race
    if state.is_playing and b.x < -800.0 and abs(b.y) < gh + 20.0:
        gk_hit = sdk.time_to_intercept_traj(
            gk.x, gk.y, gk.vx, gk.vy, xs, ys, pred_n, accel=gk_sprint_accel, step=2
        )
        if (
            gk_hit is not None
            and gk_hit[1] < -pw + 260.0
            and abs(gk_hit[2]) <= gh - 8.0
            and gk_hit[0] <= best_opp_tti - 7
        ):
            return sdk.steer_to_point(
                gk.x, gk.y, gk.vx, gk.vy, gk_hit[1], gk_hit[2],
                sprint=gk.stamina_ratio > 0.25,
            ), 0

    # 5. Elastic Sweeper-Keeper angle-bisector positioning (tight near-post coverage + anti-post-hugging)
    t_x = _clamp((b.x + 1000.0) / 1800.0, 0.0, 1.0)
    target_x = (-pw + 34.0) + t_x * 210.0
    if b.x < -820.0:
        target_x = -pw + 34.0
    elif b.vx < -3.5 and b.x < 100.0:
        target_x = min(target_x, -pw + 68.0)
    goal_dist = max(80.0, b.x - (-pw))
    bisect_y = b.y * ((target_x - (-pw)) / goal_dist)
    if b.x < -550.0 and abs(b.y) <= gh + 30.0:
        near_w = _clamp((-550.0 - b.x) / 450.0, 0.0, 1.0)
        bisect_y = bisect_y * (1.0 - near_w) + (b.y * 0.78) * near_w
        y_cap = gh - 30.0
    else:
        y_cap = gh - 46.0  # ±89 cap on wide crosses so far post stays covered
    target_y = _clamp(bisect_y, -y_cap, y_cap)

    need_sprint = gk.stamina_ratio > 0.30 and math.hypot(target_x - gk.x, target_y - gk.y) > 130.0 and b.x < -400.0
    bits = sdk.steer_to_point(
        gk.x, gk.y, gk.vx, gk.vy, target_x, target_y,
        deadband=14.0, sprint=need_sprint,
    )
    return bits, 0


def _steer_avoid_players(
    p: sdk.PlayerView,
    tx: float,
    ty: float,
    all_players: list[sdk.PlayerView],
    pw: float,
    ph: float,
    sprint: bool,
) -> int:
    """Steer toward `(tx, ty)` while sidestepping blocking player discs (prevents set-piece pin stalls)."""
    dx = tx - p.x
    dy = ty - p.y
    dist = math.hypot(dx, dy)
    if dist < 24.0:
        return sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, sprint=False)
    ux = dx / dist
    uy = dy / dist

    best_bd = 80.0
    blk_dx = 0.0
    blk_dy = 0.0
    found = False
    for q in all_players:
        if q.id == p.id:
            continue
        qdx = q.x - p.x
        qdy = q.y - p.y
        proj = qdx * ux + qdy * uy
        if proj < -6.0 or proj > min(dist, 75.0):
            continue
        perp = abs(qdx * (-uy) + qdy * ux)
        if perp < 35.0:
            d = math.hypot(qdx, qdy)
            if d < best_bd:
                best_bd = d
                blk_dx = qdx
                blk_dy = qdy
                found = True

    if found:
        # Pick perpendicular tangent pointing away from blocker center
        lx, ly = -uy, ux
        if blk_dx * lx + blk_dy * ly > 0.0:
            lx, ly = -lx, -ly
        # Check outer arena bounds (+60 apron) and flip if sidestep would hit outer wall
        cand_x = p.x + lx * 70.0
        cand_y = p.y + ly * 70.0
        if abs(cand_x) > pw + 55.0 or abs(cand_y) > ph + 55.0:
            lx, ly = -lx, -ly
        wtx = p.x + lx * 75.0 + ux * 28.0
        wty = p.y + ly * 75.0 + uy * 28.0
        return sdk.steer_to_point(p.x, p.y, p.vx, p.vy, wtx, wty, sprint=sprint and p.stamina_ratio > 0.12)

    return sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, sprint=sprint and p.stamina_ratio > 0.15)


def _select_set_piece_taker(
    b: sdk.BallView,
    my_players: list[sdk.PlayerView],
    all_players: list[sdk.PlayerView],
    exclude_slot: int = -1,
) -> int:
    """Choose best unblocked outfielder to take Throw-In / Offside Free Kick."""
    best_slot = 1
    best_score = 1e9
    for i in range(1, 11):
        if i == exclude_slot:
            continue
        p = my_players[i]
        d = math.hypot(p.x - b.x, p.y - b.y)
        # Check if straight line to ball is blocked by an opponent or teammate
        clr = sdk.lane_min_clearance(p.x, p.y, b.x, b.y, all_players, radius=26.0, pad=25.0)
        # Note: lane_min_clearance includes p itself unless filtered, so check closest non-self blocker
        blocked_pen = 0.0
        if clr < 2.0:
            # Verify whether an actual *other* player blocks the path
            dx = b.x - p.x
            dy = b.y - p.y
            if d > 40.0:
                ux, uy = dx / d, dy / d
                for q in all_players:
                    if q.id == p.id:
                        continue
                    qdx = q.x - p.x
                    qdy = q.y - p.y
                    proj = qdx * ux + qdy * uy
                    if 10.0 < proj < d - 15.0 and abs(qdx * (-uy) + qdy * ux) < 32.0:
                        blocked_pen = 220.0
                        break
        score = d + blocked_pen
        if score < best_score:
            best_score = score
            best_slot = i
    return best_slot


def _handle_our_set_piece(
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    mem: MatchMem,
    my_players: list[sdk.PlayerView],
    opp_players: list[sdk.PlayerView],
    opp_offside_line: float,
    inputs: list[int],
    curves: list[int],
) -> None:
    """Coordinate Throw-In, Corner Kick, Goal Kick, and Offside Free Kick."""
    kind = state.set_piece_kind
    b = state.ball
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    mem.set_piece_ticks += 1

    # Goal Kick: GK (slot 0) takes it; outfielders spread for short/long options
    if kind == sdk.SET_PIECE_GOAL_KICK:
        gk_bits, gk_crv = _gk_step(my_players[0], state, cfg, _PRED, 0, my_players, opp_players, 999)  # type: ignore[arg-type]
        inputs[0] = gk_bits
        curves[0] = gk_crv
        side = -1.0 if b.y < 0.0 else 1.0
        targets = (
            None,
            (-910.0, -430.0),   # LB wide left
            (-950.0, -150.0),   # LCB split left
            (-950.0, 150.0),    # RCB split right
            (-910.0, 430.0),    # RB wide right
            (-640.0, -210.0),   # LDM pivot left
            (-360.0, side * 60.0),  # CAM link
            (-640.0, 210.0),    # RDM pivot right
            (-180.0, -390.0),   # LW high wide
            (80.0, -side * 80.0),   # ST (no offside on goal kick!)
            (-180.0, 390.0),    # RW high wide
        )
        for i in range(1, 11):
            tx, ty = targets[i]  # type: ignore[misc]
            p = my_players[i]
            inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, deadband=22.0)
        return

    # Corner Kick: ball at (+pw, ±ph). Offside is EXEMPT!
    if kind == sdk.SET_PIECE_CORNER_KICK:
        top_corner = b.y < 0.0
        taker = SLOT_LW if top_corner else SLOT_RW
        # Taker steps behind/outside corner to whip an in-swinging or out-swinging cross
        tp = my_players[taker]
        # Stand at (pw + 18, sign * (ph + 18)) to kick toward penalty spot (980, 0)
        approach_x = pw + 18.0
        approach_y = (-ph - 18.0) if top_corner else (ph + 18.0)
        cross_tx = 990.0
        cross_ty = 10.0 if abs(my_players[SLOT_ST].y) < 120.0 else my_players[SLOT_ST].y * 0.6
        # Pick best target inside box (ST, CAM, weak-side winger)
        best_c_slot = SLOT_ST
        best_c_ev = -999.0
        for cand in (SLOT_ST, SLOT_CAM, SLOT_RW if top_corner else SLOT_LW):
            m = my_players[cand]
            clr = sdk.lane_min_clearance(b.x, b.y, m.x, m.y, opp_players, radius=20.0, pad=30.0)
            ev = clr * 0.05 + (1100.0 - abs(1020.0 - m.x)) * 0.01
            if ev > best_c_ev:
                best_c_ev = ev
                best_c_slot = cand
                cross_tx = _clamp(m.x, 900.0, 1110.0)
                cross_ty = _clamp(m.y, -110.0, 110.0)

        if mem.set_piece_ticks >= 12 or sdk.can_kick(tp.x, tp.y, b.x, b.y, kick_cooldown=tp.kick_cooldown):
            crv = 90 if top_corner else -90  # in-swinger toward goal mouth
            t_bits, t_crv = _steer_behind_ball_and_kick(
                tp, b, cross_tx, cross_ty, sdk.KICK_TIER_POWER, crv, sprint_approach=True, align_thresh=0.80
            )
            if mem.set_piece_ticks < 10:
                t_bits &= ~sdk.INPUT_KICK  # wait briefly for runners to enter box
                t_crv = 0
        else:
            t_bits = _steer_avoid_players(tp, approach_x, approach_y, state.all_players, pw, ph, sprint=True)
            t_crv = 0
        inputs[taker] = t_bits
        curves[taker] = t_crv

        # GK holds high sweeper spot
        inputs[0] = sdk.steer_to_point(my_players[0].x, my_players[0].y, my_players[0].vx, my_players[0].vy, -940.0, 0.0, deadband=18.0)

        # Attacking box runners + rest defense
        weak_wing = SLOT_RW if top_corner else SLOT_LW
        corner_pos = {
            SLOT_ST: (1060.0, -55.0 if top_corner else 55.0),
            SLOT_CAM: (950.0, 20.0 if top_corner else -20.0),
            weak_wing: (1050.0, 95.0 if top_corner else -95.0),
            SLOT_LDM: (760.0, -180.0),
            SLOT_RDM: (760.0, 180.0),
            SLOT_LB: (520.0, -320.0),
            SLOT_RB: (520.0, 320.0),
            SLOT_LCB: (320.0, -120.0),
            SLOT_RCB: (320.0, 120.0),
        }
        for i in range(1, 11):
            if i == taker:
                continue
            tx, ty = corner_pos[i]
            p = my_players[i]
            sp = (i in (SLOT_ST, SLOT_CAM, weak_wing)) and p.stamina_ratio > 0.35 and math.hypot(tx - p.x, ty - p.y) > 80.0
            inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, deadband=18.0, sprint=sp)
        return

    # Throw-In or Offside Free Kick
    is_throw = kind == sdk.SET_PIECE_THROW_IN
    exempt = is_throw  # Throw-in exempts offside; Offside Free Kick does NOT!

    # Sticky taker selection with anti-stall switching
    if mem.sp_taker < 1 or mem.sp_taker > 10:
        mem.sp_taker = _select_set_piece_taker(b, my_players, state.all_players)
        mem.sp_best_dist = math.hypot(my_players[mem.sp_taker].x - b.x, my_players[mem.sp_taker].y - b.y)
        mem.sp_stall_ticks = 0

    taker = mem.sp_taker
    tp = my_players[taker]
    cur_d = math.hypot(tp.x - b.x, tp.y - b.y)
    if cur_d < mem.sp_best_dist - 4.0:
        mem.sp_best_dist = cur_d
        mem.sp_stall_ticks = 0
    elif cur_d > 36.0:
        mem.sp_stall_ticks += 1
        if mem.sp_stall_ticks >= 45:
            mem.sp_taker = _select_set_piece_taker(b, my_players, state.all_players, exclude_slot=taker)
            taker = mem.sp_taker
            tp = my_players[taker]
            cur_d = math.hypot(tp.x - b.x, tp.y - b.y)
            mem.sp_best_dist = cur_d
            mem.sp_stall_ticks = 0

    best_d = cur_d
    ev, p_slot, p_tx, p_ty, p_tier, p_crv = _eval_best_pass(
        taker, tp, b, cfg, my_players, opp_players, opp_offside_line,
        mem.offside_flagged, exempt, 165.0,
    )
    if p_slot < 0:
        p_tx = _clamp(b.x + 180.0, -pw + 120.0, pw - 120.0)
        p_ty = b.y * 0.5
        p_tier = sdk.KICK_TIER_MEDIUM

    # For Throw-in, ensure taker routes onto sideline apron cleanly while avoiding blockers
    if is_throw and cur_d > 34.0 and abs(tp.y) < ph - 2.0:
        out_y = (ph + 32.0) if b.y > 0.0 else (-ph - 32.0)
        offset_x = _clamp(b.x + (-45.0 if tp.x < b.x else 45.0), -pw + 20.0, pw - 20.0) if abs(tp.x - b.x) < 35.0 else b.x
        t_bits = _steer_avoid_players(tp, offset_x, out_y, state.all_players, pw, ph, sprint=best_d > 70.0)
        t_crv = 0
    elif cur_d > 38.0:
        # Approach behind ball with obstacle avoidance
        tdx = p_tx - b.x
        tdy = p_ty - b.y
        td = math.hypot(tdx, tdy)
        ux, uy = (tdx / td, tdy / td) if td > 1e-6 else (1.0, 0.0)
        ax = _clamp(b.x - ux * 23.0, -pw - 55.0, pw + 55.0)
        ay = _clamp(b.y - uy * 23.0, -ph - 55.0, ph + 55.0)
        t_bits = _steer_avoid_players(tp, ax, ay, state.all_players, pw, ph, sprint=best_d > 70.0)
        t_crv = 0
    else:
        ath = 0.65 if mem.set_piece_ticks > 90 else 0.84
        t_bits, t_crv = _steer_behind_ball_and_kick(
            tp, b, p_tx, p_ty, p_tier, p_crv, sprint_approach=False, align_thresh=ath
        )
        if mem.set_piece_ticks < 6 and best_d > 50.0:
            t_bits &= ~sdk.INPUT_KICK
    inputs[taker] = t_bits
    curves[taker] = t_crv
    if t_bits & sdk.INPUT_KICK and p_slot >= 0:
        mem.pass_target = p_slot
        mem.pass_timer = 28

    # Position other teammates: GK holds, nearby pivot offers safe short inward option, ST/wingers stretch
    inputs[0] = sdk.steer_to_point(my_players[0].x, my_players[0].y, my_players[0].vx, my_players[0].vy, -1040.0, _clamp(b.y * 0.12, -80.0, 80.0), deadband=18.0)
    inward_sign = -1.0 if b.y > 0.0 else 1.0
    for i in range(1, 11):
        if i == taker:
            continue
        p = my_players[i]
        # Default zonal shift around ball
        tx, ty = _zonal_target(i, b.x, b.y, True, False, opp_offside_line if not exempt else pw - 60.0, cfg, mem)
        if is_throw and b.x > 750.0:
            # Final-third throw-ins are offside-exempt: crash box for cutbacks & headers!
            if i == SLOT_ST:
                tx, ty = 1035.0, -inward_sign * 35.0
            elif i == SLOT_CAM:
                tx, ty = 915.0, inward_sign * 20.0
            elif i in (SLOT_LW, SLOT_RW):
                tx, ty = 995.0, inward_sign * 95.0
            elif i in (SLOT_LDM, SLOT_RDM) and abs(i - taker) <= 3:
                tx = _clamp(b.x - 140.0, 450.0, 960.0)
                ty = _clamp(b.y + inward_sign * 185.0, -ph + 110.0, ph - 110.0)
        elif i in (SLOT_LDM, SLOT_RDM) and abs(i - taker) <= 3:
            # Offer short inward triangle option
            tx = _clamp(b.x + 90.0, -pw + 180.0, pw - 180.0)
            ty = _clamp(b.y + inward_sign * 180.0, -ph + 110.0, ph - 110.0)
        inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, deadband=22.0)


def _zonal_target(
    slot: int,
    bx: float,
    by: float,
    we_have_control: bool,
    opp_throw_in: bool,
    opp_offside_line: float,
    cfg: sdk.InitConfig,
    mem: MatchMem,
    att_high: bool = False,
) -> tuple[float, float]:
    """Compute 4-2-3-1 zonal home target `(tx, ty)` for outfielder `slot` (`1..10`)."""
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    wing_sign = mem.last_wing_sign  # +1 if ball in bottom half, -1 if top half
    y_shift = by * 0.34

    # Defensive line X: synchronized flat back-4 for offside trap, retreating deeper inside own box!
    base_line = _clamp(bx - 280.0, -1085.0, -90.0)
    if bx < -450.0 and not we_have_control:
        base_line = min(base_line, max(-1085.0, bx - 105.0))
    if opp_throw_in:
        base_line = min(base_line, bx - 150.0, -240.0)
    elif we_have_control and bx > 150.0:
        base_line = _clamp(bx - 420.0, -760.0, 80.0)

    # Compact central CB spacing: close central shooting corridor (±64) shifted toward ball Y
    cb_center_y = _clamp(by * 0.58, -185.0, 185.0)
    if slot == SLOT_LCB:
        return base_line, _clamp(cb_center_y - 64.0, -230.0, 10.0)
    if slot == SLOT_RCB:
        return base_line, _clamp(cb_center_y + 64.0, -10.0, 230.0)

    if slot == SLOT_LB:
        if (we_have_control or att_high) and bx > 80.0 and by < 80.0:
            # Ball-side overlapping fullback
            tx = _clamp(bx - 50.0, -450.0, min(opp_offside_line - 18.0, 740.0))
            return tx, -445.0
        # Rest-defense tuck-in
        return min(base_line + 35.0, -120.0), _clamp(-340.0 + y_shift * 0.6, -460.0, -160.0)

    if slot == SLOT_RB:
        if (we_have_control or att_high) and bx > 80.0 and by > -80.0:
            tx = _clamp(bx - 50.0, -450.0, min(opp_offside_line - 18.0, 740.0))
            return tx, 445.0
        return min(base_line + 35.0, -120.0), _clamp(340.0 + y_shift * 0.6, 160.0, 460.0)

    # Double Pivots (LDM, RDM): drop to 18-yard box screen when defending deep, trailer in attack!
    if we_have_control or att_high:
        piv_x = _clamp(bx - 155.0, -620.0, 620.0)
    elif bx < -450.0:
        piv_x = _clamp(bx - 60.0, -900.0, -450.0)
    else:
        piv_x = _clamp(bx - 135.0, -780.0, 460.0)
    if slot == SLOT_LDM:
        tx_l = piv_x + (110.0 if ((we_have_control or att_high) and bx > 400.0 and by < 80.0) else 0.0)
        return _clamp(tx_l, -900.0, min(opp_offside_line - 18.0, 760.0)), _clamp(-130.0 + y_shift * 0.7, -280.0, 40.0)
    if slot == SLOT_RDM:
        tx_r = piv_x + (110.0 if ((we_have_control or att_high) and bx > 400.0 and by > -80.0) else 0.0)
        return _clamp(tx_r, -900.0, min(opp_offside_line - 18.0, 760.0)), _clamp(130.0 + y_shift * 0.7, -40.0, 280.0)

    # Front 4 (CAM, LW, ST, RW): strictly respect opp_offside_line in opponent half!
    # Keep front 4 in box/half-spaces during attacking-third battles (`att_high`) so striker isn't isolated!
    off_cap = opp_offside_line - 14.0
    in_att = we_have_control or att_high

    if slot == SLOT_CAM:
        if in_att:
            if bx > 680.0 and abs(by) > 150.0:
                tx = _clamp(min(off_cap, 955.0), -300.0, 990.0)
                ty = _clamp(-by * 0.12, -95.0, 95.0)
            else:
                tx = _clamp(min(off_cap, bx + 135.0), -280.0, 880.0)
                ty = _clamp(by * 0.35, -175.0, 175.0)
        else:
            tx = _clamp(bx + 70.0, -420.0, 540.0)
            ty = _clamp(by * 0.40, -160.0, 160.0)
        return tx, ty

    if slot == SLOT_LW:
        if in_att:
            if by > 100.0 and bx > 550.0:
                tx = _clamp(min(off_cap, max(bx - 20.0, 940.0)), -100.0, 1060.0)
                return tx, -108.0
            tx = _clamp(min(off_cap, bx + 185.0), -220.0, 980.0)
            wy = (-285.0 if by < 0.0 else -335.0) if bx < 620.0 else (-255.0 if by < 0.0 else -305.0)
            return tx, wy
        return _clamp(bx + 40.0, -520.0, 480.0), _clamp(-290.0 + y_shift * 0.5, -440.0, -110.0)

    if slot == SLOT_RW:
        if in_att:
            if by < -100.0 and bx > 550.0:
                tx = _clamp(min(off_cap, max(bx - 20.0, 940.0)), -100.0, 1060.0)
                return tx, 108.0
            tx = _clamp(min(off_cap, bx + 185.0), -220.0, 980.0)
            wy = (285.0 if by > 0.0 else 335.0) if bx < 620.0 else (255.0 if by > 0.0 else 305.0)
            return tx, wy
        return _clamp(bx + 40.0, -520.0, 480.0), _clamp(290.0 + y_shift * 0.5, 110.0, 440.0)

    # SLOT_ST (#9): pin the offside line, crash cutbacks, and stay as high counter-attack outlet on deep defense
    if in_att or bx > -150.0:
        if bx > 720.0 and abs(by) > 140.0:
            tx = _clamp(min(off_cap, 1045.0), 0.0, 1080.0)
            ty = _clamp(wing_sign * 42.0, -85.0, 85.0)
        else:
            tx = _clamp(min(off_cap, max(bx + 230.0, 160.0)), -120.0, 1040.0)
            ty = _clamp(-by * 0.20, -110.0, 110.0)
    else:
        tx = _clamp(bx + 360.0, -120.0, 460.0)
        ty = _clamp(by * 0.20, -110.0, 110.0)
    return tx, ty


def _step_fn(state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
    mem = _MEM_BY_MATCH.get(state.match_id)
    if mem is None:
        mem = MatchMem()
        _MEM_BY_MATCH[state.match_id] = mem

    inputs = mem.inputs
    curves = mem.curves
    for k in range(11):
        inputs[k] = 0
        curves[k] = 0

    if state.is_finished or state.is_goal_scored:
        return inputs, curves

    if state.tick <= 1 or state.tick < mem.prev_tick:
        mem.reset()

    b = state.ball
    my_players = state.my_players
    opp_players = state.opp_players
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height

    # Track ball side for Segundo Palo & symmetry breaking
    if abs(b.y) > 45.0:
        mem.last_wing_sign = 1.0 if b.y > 0.0 else -1.0

    # Find opposing GK and 2nd-last defender X (with velocity lead) for exact FIFA Law 11 offside line
    max1_x = -1e9
    max2_x = -1e9
    max2_vx = 0.0
    opp_gk_idx = 0
    for idx in range(11):
        op = opp_players[idx]
        ox = op.x
        if ox >= max1_x:
            max2_x = max1_x
            max2_vx = opp_players[opp_gk_idx].vx
            max1_x = ox
            opp_gk_idx = idx
        elif ox > max2_x:
            max2_x = ox
            max2_vx = op.vx
    opp_offside_line = max(0.0, b.x, max2_x)
    safe_offside_line = max(0.0, b.x, min(max2_x, max2_x + max2_vx * 4.0))
    opp_gk = opp_players[opp_gk_idx]
    opp_gk_accel = opp_gk.effective_accel(sprinting=True)

    # Update offside tracker
    _update_offside_tracker(mem, state, opp_offside_line)

    if mem.pass_timer > 0:
        mem.pass_timer -= 1
        if mem.pass_timer == 0:
            mem.pass_target = -1

    # Handle Our Kickoff
    if state.is_our_kickoff:
        st = my_players[SLOT_ST]
        # Crisp diagonal kickoff tap forward-right to RW advancing in the right half-space
        inputs[SLOT_ST], curves[SLOT_ST] = _steer_behind_ball_and_kick(
            st, b, 110.0, 160.0, sdk.KICK_TIER_SOFT, 0, sprint_approach=True, align_thresh=0.80
        )
        if inputs[SLOT_ST] & sdk.INPUT_KICK:
            mem.pass_target = SLOT_RW
            mem.pass_timer = 26
        for i in range(11):
            if i == SLOT_ST:
                continue
            p = my_players[i]
            if i == SLOT_RW:
                inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, -35.0, 210.0, deadband=14.0)
            elif i == SLOT_LW:
                inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, -35.0, -240.0, deadband=14.0)
            elif i == SLOT_CAM:
                inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, -200.0, 0.0, deadband=14.0)
            else:
                inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, p.x, p.y, deadband=18.0)
        mem.prev_tick = state.tick
        mem.prev_phase = state.phase
        mem.prev_bx, mem.prev_by = b.x, b.y
        mem.prev_bvx, mem.prev_bvy = b.vx, b.vy
        return inputs, curves

    # Handle Opposing Kickoff
    if state.is_opp_kickoff:
        for i in range(11):
            p = my_players[i]
            if i == SLOT_GK:
                tx, ty = -1080.0, 0.0
            else:
                tx, ty = _zonal_target(i, 0.0, 0.0, False, False, 400.0, cfg, mem)
                # Stay outside kickoff circle
                if math.hypot(tx, ty) < 175.0:
                    tx = min(tx, -180.0)
            inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, deadband=20.0)
        mem.prev_tick = state.tick
        mem.prev_phase = state.phase
        mem.prev_bx, mem.prev_by = b.x, b.y
        mem.prev_bvx, mem.prev_bvy = b.vx, b.vy
        return inputs, curves

    # Reset set-piece wait timer if phase changed
    if state.phase != mem.prev_phase:
        mem.set_piece_ticks = 0
        mem.sp_taker = -1
        mem.sp_best_dist = 1e9
        mem.sp_stall_ticks = 0

    # Handle Our Set Piece (ball is pinned — skip BallPredictor!)
    if state.is_our_set_piece:
        _handle_our_set_piece(state, cfg, mem, my_players, opp_players, opp_offside_line, inputs, curves)
        mem.prev_tick = state.tick
        mem.prev_phase = state.phase
        mem.prev_bx, mem.prev_by = b.x, b.y
        mem.prev_bvx, mem.prev_bvy = b.vx, b.vy
        return inputs, curves

    # Handle Opposing Set Piece: respect 165u barrier, rest stamina, defend corners & drop line on throw-in!
    if state.is_opp_set_piece:
        opp_throw = state.set_piece_kind == sdk.SET_PIECE_THROW_IN
        opp_corner = state.set_piece_kind == sdk.SET_PIECE_CORNER_KICK
        if opp_corner:
            inputs[SLOT_GK] = sdk.steer_to_point(
                my_players[0].x, my_players[0].y, my_players[0].vx, my_players[0].vy,
                -pw + 34.0, _clamp(b.y * 0.04, -26.0, 26.0), deadband=10.0,
            )
        else:
            inputs[SLOT_GK] = sdk.steer_to_point(
                my_players[0].x, my_players[0].y, my_players[0].vx, my_players[0].vy,
                _clamp(-pw + 45.0 + (b.x + pw) * 0.08, -pw + 40.0, -pw + 180.0),
                _clamp(b.y * 0.14, -(gh - 38.0), gh - 38.0),
                deadband=15.0,
            )
        sx = state.set_piece_spot_x
        sy = state.set_piece_spot_y
        csign = 1.0 if sy >= 0.0 else -1.0
        for i in range(1, 11):
            p = my_players[i]
            if opp_corner:
                if i == SLOT_LCB:
                    tx, ty = -pw + 115.0, csign * 110.0
                elif i == SLOT_RCB:
                    tx, ty = -pw + 115.0, -csign * 80.0
                elif i == SLOT_LDM:
                    tx, ty = -pw + 215.0, csign * 20.0
                elif i == SLOT_RDM:
                    tx, ty = -pw + 290.0, -csign * 90.0
                else:
                    tx, ty = _zonal_target(i, b.x, b.y, False, False, opp_offside_line, cfg, mem)
            else:
                tx, ty = _zonal_target(i, b.x, b.y, False, opp_throw, opp_offside_line, cfg, mem)
            # Keep target outside 185u barrier so we don't waste stamina pushing against the engine barrier
            dx = tx - sx
            dy = ty - sy
            d = math.hypot(dx, dy)
            if d < 185.0:
                if d > 1e-6:
                    tx = sx + (dx / d) * 190.0
                    ty = sy + (dy / d) * 190.0
                else:
                    tx = sx - 190.0
                    ty = sy
            inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, deadband=20.0 if opp_corner else 24.0)
        mem.prev_tick = state.tick
        mem.prev_phase = state.phase
        mem.prev_bx, mem.prev_by = b.x, b.y
        mem.prev_bvx, mem.prev_bvy = b.vx, b.vy
        return inputs, curves

    # Predict live ball path once per tick in open play (budget-aware)
    if cfg.batch_elapsed_ms() > 6.5:
        pred_ticks = 34
    else:
        pred_ticks = 54 if (b.vx < -2.0 and b.x < 100.0) else 42
    pred = _PRED
    assert pred is not None
    pred_n = pred.predict(b.x, b.y, b.vx, b.vy, b.omega, ticks=pred_ticks, stop_on_goal=False)
    xs = pred.xs
    ys = pred.ys

    # --- OPEN PLAY (`PHASE_PLAYING`) ---
    # 1. Compute opponent fastest TTI among closest 3 opponents (cuts TTI work ~3.5x!)
    best_opp_tti = 999
    nearest_opp_dist_sq = 1e12
    o1 = o2 = o3 = -1
    d1 = d2 = d3 = 1e12
    for idx in range(11):
        op = opp_players[idx]
        dx = op.x - b.x
        dy = op.y - b.y
        dsq = dx * dx + dy * dy
        if dsq < d1:
            d3, o3 = d2, o2
            d2, o2 = d1, o1
            d1, o1 = dsq, idx
        elif dsq < d2:
            d3, o3 = d2, o2
            d2, o2 = dsq, idx
        elif dsq < d3:
            d3, o3 = dsq, idx
    nearest_opp_dist = math.sqrt(d1)
    for idx in (o1, o2, o3):
        if idx < 0:
            continue
        op = opp_players[idx]
        ohit = sdk.time_to_intercept_traj(op.x, op.y, op.vx, op.vy, xs, ys, pred_n, accel=0.175, step=2)
        if ohit is not None and ohit[0] < best_opp_tti:
            best_opp_tti = ohit[0]

    # 2. Compute my outfielder TTIs among closest 4 non-flagged outfielders (+ pass_target)
    m1 = m2 = m3 = m4 = -1
    md1 = md2 = md3 = md4 = 1e12
    for i in range(1, 11):
        if mem.offside_flagged[i]:
            continue
        p = my_players[i]
        dx = p.x - b.x
        dy = p.y - b.y
        dsq = dx * dx + dy * dy
        if dsq < md1:
            md4, m4 = md3, m3
            md3, m3 = md2, m2
            md2, m2 = md1, m1
            md1, m1 = dsq, i
        elif dsq < md2:
            md4, m4 = md3, m3
            md3, m3 = md2, m2
            md2, m2 = dsq, i
        elif dsq < md3:
            md4, m4 = md3, m3
            md3, m3 = dsq, i
        elif dsq < md4:
            md4, m4 = dsq, i

    best_my_slot = -1
    best_my_tti = 999
    best_my_ix = b.x
    best_my_iy = b.y
    second_my_slot = -1
    second_my_tti = 999

    pt = mem.pass_target
    cands = (m1, m2, m3, m4, pt) if (pt >= 1 and pt not in (m1, m2, m3, m4) and not mem.offside_flagged[pt]) else (m1, m2, m3, m4)
    for i in cands:
        if i < 1:
            continue
        p = my_players[i]
        accel = p.effective_accel(sprinting=p.stamina_ratio > 0.25)
        hit = sdk.time_to_intercept_traj(p.x, p.y, p.vx, p.vy, xs, ys, pred_n, accel=accel, step=2)
        if hit is not None:
            t_hit = hit[0]
            score_t = t_hit
            wrong_side_def = b.x < 150.0 and best_opp_tti <= 12 and p.x > b.x - 6.0
            if wrong_side_def:
                score_t += 22  # Hand pressing to goal-side defender instead of chasing from behind!
            else:
                if i == mem.carrier_slot:
                    score_t -= 3
                if i == pt:
                    score_t -= 5
            if score_t < best_my_tti:
                second_my_tti = best_my_tti
                second_my_slot = best_my_slot
                best_my_tti = score_t
                best_my_slot = i
                best_my_ix = hit[1]
                best_my_iy = hit[2]
            elif score_t < second_my_tti:
                second_my_tti = score_t
                second_my_slot = i

    if best_my_slot < 0 and m1 >= 1:
        best_my_slot = m1
        best_my_ix, best_my_iy = b.x, b.y

    mem.carrier_slot = best_my_slot
    we_have_control = (best_my_tti <= best_opp_tti + 2) or (mem.pass_target >= 0 and best_my_tti <= best_opp_tti + 6)

    # 3. Goalkeeper (Slot 0)
    inputs[0], curves[0] = _gk_step(
        my_players[0], state, cfg, pred, pred_n, my_players, opp_players, best_opp_tti
    )

    # 4. Primary On-Ball Player (Carrier / Presser)
    if best_my_slot >= 1:
        cp = my_players[best_my_slot]
        can_k = sdk.can_kick(cp.x, cp.y, b.x, b.y, kick_cooldown=cp.kick_cooldown)
        urgent_def = b.x < -760.0 and (nearest_opp_dist < 130.0 or b.vx < -1.5)
        close_approach = math.hypot(cp.x - b.x, cp.y - b.y) < 55.0

        acted = False
        if can_k or close_approach:
            # A. Emergency box clearance
            if urgent_def and can_k:
                # Try forward outlet pass first
                ev_p, p_slot, p_tx, p_ty, p_tier, p_crv = _eval_best_pass(
                    best_my_slot, cp, b, cfg, my_players, opp_players, opp_offside_line,
                    mem.offside_flagged, False, nearest_opp_dist,
                )
                if p_slot >= 0 and p_tx > b.x + 80.0:
                    inputs[best_my_slot], curves[best_my_slot] = _steer_behind_ball_and_kick(
                        cp, b, p_tx, p_ty, sdk.KICK_TIER_POWER if p_tx - b.x > 450.0 else p_tier, p_crv, True, align_thresh=0.68
                    )
                    if inputs[best_my_slot] & sdk.INPUT_KICK:
                        mem.pass_target = p_slot
                        mem.pass_timer = 28
                else:
                    clr_y = -320.0 if b.y < 0.0 else 320.0
                    inputs[best_my_slot], curves[best_my_slot] = _steer_behind_ball_and_kick(
                        cp, b, b.x + 420.0, clr_y, sdk.KICK_TIER_POWER, 0, True, align_thresh=0.55
                    )
                acted = True

            # B. Shot evaluation in attacking half (with corner pre-alignment!)
            if not acted and b.x > 420.0:
                shot_ev, s_tier, s_crv, _, _, gk_m = _eval_best_shot(
                    cp, b, cfg, opp_players, opp_gk.x, opp_gk.y, opp_gk_accel, urgent=(nearest_opp_dist < 85.0)
                )
                req_margin = 0.5 if b.x < 820.0 else (-8.0 if b.x < 980.0 else -22.0)
                if can_k and shot_ev > -500.0 and gk_m >= req_margin:
                    bits = sdk.steer_to_point(cp.x, cp.y, cp.vx, cp.vy, b.x, b.y, sprint=False)
                    inputs[best_my_slot] = sdk.make_input(bits | sdk.INPUT_KICK, s_tier)
                    curves[best_my_slot] = s_crv
                    acted = True
                elif b.x > 640.0 and nearest_opp_dist > 70.0:
                    # Only pre-align for a corner shot if lane is promising
                    aim_y = _choose_best_goal_corner(b, cfg, opp_players, opp_gk.y)
                    clr_g = sdk.lane_min_clearance(b.x, b.y, pw, aim_y, opp_players, radius=20.0, pad=25.0)
                    if clr_g > 6.0 or (b.x > 900.0 and abs(b.y) < 250.0):
                        t_bits, t_crv = _steer_behind_ball_and_kick(
                            cp, b, pw, aim_y, s_tier, 0, sprint_approach=True, align_thresh=0.90
                        )
                        if t_bits & sdk.INPUT_KICK:
                            _, s_tier2, s_crv2, _, _, gk_m2 = _eval_best_shot(
                                cp, b, cfg, opp_players, opp_gk.x, opp_gk.y, opp_gk_accel, urgent=False
                            )
                            if gk_m2 >= req_margin:
                                inputs[best_my_slot] = sdk.make_input(t_bits, s_tier2)
                                curves[best_my_slot] = s_crv2
                                acted = True
                        elif not can_k:
                            inputs[best_my_slot] = t_bits
                            curves[best_my_slot] = 0
                            acted = True

            # C. Pass vs Carry evaluation
            if not acted:
                pass_ev, p_slot, p_tx, p_ty, p_tier, p_crv = _eval_best_pass(
                    best_my_slot, cp, b, cfg, my_players, opp_players, opp_offside_line,
                    mem.offside_flagged, False, nearest_opp_dist,
                )
                d_dx, d_dy, d_open = _choose_open_dribble_dir(b, cfg, opp_players)
                carry_ev = 2.6 + (d_open * 0.025 if d_open > 0.0 else -3.0)
                if nearest_opp_dist < 95.0:
                    carry_ev -= 2.8

                if p_slot >= 0 and pass_ev > carry_ev:
                    inputs[best_my_slot], curves[best_my_slot] = _steer_behind_ball_and_kick(
                        cp, b, p_tx, p_ty, p_tier, p_crv,
                        sprint_approach=(nearest_opp_dist < 130.0), align_thresh=0.85,
                    )
                    if inputs[best_my_slot] & sdk.INPUT_KICK:
                        mem.pass_target = p_slot
                        mem.pass_timer = 28
                    acted = True
                elif can_k and b.vx * d_dx + b.vy * d_dy < 2.3 and d_open > 15.0 and cp.stamina_ratio > 0.25:
                    # Soft dribble tap into open space (only 0.04 stamina!)
                    inputs[best_my_slot], curves[best_my_slot] = _steer_behind_ball_and_kick(
                        cp, b, b.x + d_dx * 120.0, b.y + d_dy * 120.0,
                        sdk.KICK_TIER_SOFT, 0, sprint_approach=False, align_thresh=0.88,
                    )
                    acted = True

        if not acted:
            # Intercept / press / carry approach
            if we_have_control:
                d_dx, d_dy, _ = _choose_open_dribble_dir(b, cfg, opp_players)
                tx = best_my_ix - d_dx * 18.0
                ty = best_my_iy - d_dy * 18.0
                sp = (best_my_slot == mem.pass_target or best_opp_tti <= best_my_tti + 6) and cp.stamina_ratio > 0.22
            else:
                # Press goal-side of ball
                tx = best_my_ix - 14.0
                ty = best_my_iy
                sp = (math.hypot(cp.x - b.x, cp.y - b.y) < 340.0) and cp.stamina_ratio > 0.28
            inputs[best_my_slot] = sdk.steer_to_point(
                cp.x, cp.y, cp.vx, cp.vy, tx, ty, tvx=b.vx * 0.7, tvy=b.vy * 0.7, sprint=sp
            )

    # 5. Cover / Second-Presser & Off-Ball Zonal Structure (Remaining 9 Outfielders)
    # Check if an opponent is breaking past our back line WITH the ball
    opp_breakaway = False
    break_x = 999.0
    break_y = 0.0
    if not we_have_control:
        for op in opp_players:
            if op.x < -250.0 and math.hypot(op.x - b.x, op.y - b.y) < 95.0:
                opp_breakaway = True
                if op.x < break_x:
                    break_x = op.x
                    break_y = op.y

    att_high = we_have_control or (b.x > 420.0 and b.vx > -2.8)
    for i in range(1, 11):
        if i == best_my_slot:
            continue
        p = my_players[i]

        # Active offside avoidance if flagged!
        if mem.offside_flagged[i]:
            dist_b = math.hypot(p.x - b.x, p.y - b.y)
            if dist_b < 130.0:
                # Dodge out of ball path to avoid illegal involvement
                dodge_y = p.y - 90.0 if b.y > p.y else p.y + 90.0
                dodge_y = _clamp(dodge_y, -ph + 40.0, ph - 40.0)
                inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, p.x - 90.0, dodge_y, sprint=True)
            else:
                # Drop back onside cleanly
                inputs[i] = sdk.steer_to_point(
                    p.x, p.y, p.vx, p.vy, min(p.x - 40.0, opp_offside_line - 18.0), p.y, deadband=16.0
                )
            continue

        # High counter-press (Gegenpress) in opp half OR cover-shadow defender in own half
        if not we_have_control and i == second_my_slot:
            if b.x > 180.0 and second_my_tti < 36 and i not in (SLOT_LCB, SLOT_RCB):
                # Counter-press ball/exit lane immediately upon losing possession in opp half!
                sp = p.stamina_ratio > 0.35 and math.hypot(b.x - p.x, b.y - p.y) < 280.0
                inputs[i] = sdk.steer_to_point(
                    p.x, p.y, p.vx, p.vy, b.x - 24.0, b.y, tvx=b.vx * 0.6, tvy=b.vy * 0.6, sprint=sp
                )
                continue
            elif i not in (SLOT_ST, SLOT_LW, SLOT_RW):
                cov_x = _clamp(b.x - 135.0, -pw + 120.0, 500.0)
                cov_y = _clamp(b.y * 0.75, -ph + 90.0, ph - 90.0)
                sp = p.stamina_ratio > 0.35 and math.hypot(cov_x - p.x, cov_y - p.y) > 160.0 and b.x < 100.0
                inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, cov_x, cov_y, deadband=18.0, sprint=sp)
                continue

        tx, ty = _zonal_target(i, b.x, b.y, we_have_control, False, safe_offside_line, cfg, mem, att_high=att_high)

        # Active CB/DM shot-lane closing inside our defensive third to block edge-of-box curlers
        if not we_have_control and b.x < -500.0 and i in (SLOT_LCB, SLOT_RCB):
            d_cb_sq = (p.x - b.x) * (p.x - b.x) + (p.y - b.y) * (p.y - b.y)
            if d_cb_sq < 280.0 * 280.0 and ((i == SLOT_LCB and b.y <= 40.0) or (i == SLOT_RCB and b.y >= -40.0)):
                jockey_x = max(-pw + 60.0, b.x - 52.0)
                jockey_y = _clamp(b.y * 0.86, -155.0, 155.0)
                sp_cb = p.stamina_ratio > 0.25 and math.hypot(jockey_x - p.x, jockey_y - p.y) > 45.0
                inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, jockey_x, jockey_y, deadband=4.0, sprint=sp_cb)
                continue
        if not we_have_control and b.x < -680.0 and i in (SLOT_LDM, SLOT_RDM) and p.x < b.x - 10.0:
            if (p.x - b.x) * (p.x - b.x) + (p.y - b.y) * (p.y - b.y) < 260.0 * 260.0:
                jx = max(-pw + 170.0, b.x - 65.0)
                jy = _clamp(b.y * 0.80, -170.0, 170.0)
                sp_dm = p.stamina_ratio > 0.30 and math.hypot(jx - p.x, jy - p.y) > 50.0
                inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, jx, jy, deadband=6.0, sprint=sp_dm)
                continue

        # Emergency CB breakaway recovery
        if opp_breakaway and i in (SLOT_LCB, SLOT_RCB):
            tx = min(tx, break_x - 75.0)
            sp = p.stamina_ratio > 0.15 and p.x > tx + 40.0
            inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, sprint=sp)
            continue

        # Sprint only if attacker is making a high-value breakaway run onto a pass or defending dangerous counter
        dist_t = math.hypot(tx - p.x, ty - p.y)
        sp = False
        if not we_have_control and b.x < -100.0 and p.x > tx + 110.0 and p.stamina_ratio > 0.35:
            sp = True
        elif we_have_control and i in (SLOT_ST, SLOT_CAM, SLOT_LW, SLOT_RW) and b.x > 300.0 and dist_t > 140.0 and p.stamina_ratio > (0.62 if i == SLOT_CAM else 0.50):
            sp = True

        inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, deadband=24.0, sprint=sp)

    mem.prev_tick = state.tick
    mem.prev_phase = state.phase
    mem.prev_bx, mem.prev_by = b.x, b.y
    mem.prev_bvx, mem.prev_bvy = b.vx, b.vy
    return inputs, curves


if __name__ == "__main__":
    sdk.validate_roster(ROSTER, team_size=11)
    sdk.run_bot(TEAM_NAME, ROSTER, _step_fn, reset_fn=_reset_fn, init_fn=_init_fn)
