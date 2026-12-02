"""UD Albufera — Tournament v8 11v11 Full Outdoor Soccer Bot.

Tactical Identity:
  - Dynamic 4-3-3 Positional Play (3-2-5 in possession / 4-1-4-1 compact mid-block)
  - Strict FIFA Law 11 offside awareness, prevention, and synchronized back-4 trap
  - Complete outdoor set-piece suite (GK slot-0 goal kicks, orbital throw-in &
    corner approaches preventing accidental OOB touches, inswinging curved corners,
    onside indirect free kicks, 165u barrier discipline)
  - 9-minute (32,400-tick) stamina economy with active-rest deadbands and smart kick tiers
  - Zero-alloc 60 FPS hot path with distance pre-filtering and batch-10 timing guard
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "sdk"))
import haxball_sdk as sdk

TEAM_NAME = "UD Albufera"

# Slot mapping matches crates/haxball-core/src/state.rs 11v11 kickoff spawns:
#   0: GK  | 1: LB, 2: LCB, 3: RCB, 4: RB
#   5: LCM (#8) | 6: CDM (#6) | 7: RCM (#8)
#   8: LW  | 9: ST (#9) | 10: RW
ROSTER: list[dict[str, float]] = [
    # 0: GK — elite reaction sprint + lateral cruise + long distribution
    {"cruise": 0.80, "sprint": 0.30, "kick": 0.70, "stamina": -0.95, "regen": 0.15, "finesse": -1.00},
    # 1: LB — overlapping flank runner, high cruise/sprint, solid clearances
    {"cruise": 0.55, "sprint": 0.35, "kick": 0.30, "stamina": -0.60, "regen": 0.30, "finesse": -0.90},
    # 2: LCB — offside-line anchor, high cruise/kick, strong regen
    {"cruise": 0.55, "sprint": 0.15, "kick": 0.60, "stamina": -0.70, "regen": 0.30, "finesse": -0.90},
    # 3: RCB — offside-line anchor, high cruise/kick, strong regen
    {"cruise": 0.55, "sprint": 0.15, "kick": 0.60, "stamina": -0.70, "regen": 0.30, "finesse": -0.90},
    # 4: RB — overlapping flank runner, high cruise/sprint, solid clearances
    {"cruise": 0.55, "sprint": 0.35, "kick": 0.30, "stamina": -0.60, "regen": 0.30, "finesse": -0.90},
    # 5: LCM (#8) — half-space playmaker, high cruise/regen/kick
    {"cruise": 0.55, "sprint": 0.25, "kick": 0.40, "stamina": -0.70, "regen": 0.40, "finesse": -0.90},
    # 6: CDM (#6) — mobile ball-winner & press-resistant pivot
    {"cruise": 0.60, "sprint": 0.20, "kick": 0.40, "stamina": -0.65, "regen": 0.35, "finesse": -0.90},
    # 7: RCM (#8) — half-space playmaker, high cruise/regen/kick
    {"cruise": 0.55, "sprint": 0.25, "kick": 0.40, "stamina": -0.70, "regen": 0.40, "finesse": -0.90},
    # 8: LW — fast winger with curve finishing & crosses
    {"cruise": 0.45, "sprint": 0.35, "kick": 0.50, "stamina": -0.90, "regen": -0.60, "finesse": 0.20},
    # 9: ST (#9) — lethal finisher, elite kick + breakaway pace
    {"cruise": 0.60, "sprint": 0.40, "kick": 0.85, "stamina": -1.00, "regen": -0.70, "finesse": -0.15},
    # 10: RW — fast winger with curve finishing & crosses
    {"cruise": 0.45, "sprint": 0.35, "kick": 0.50, "stamina": -0.90, "regen": -0.60, "finesse": 0.20},
]

_PRED: sdk.BallPredictor | None = None
_MATCH_MEM: dict[int, "_MatchMemory"] = {}

# Preallocated per-tick work arrays
_OUT_INPUTS: list[int] = [0] * 11
_OUT_CURVES: list[int] = [0] * 11
_MY_TTI: list[int] = [999] * 11
_MY_IX: list[float] = [0.0] * 11
_MY_IY: list[float] = [0.0] * 11

_CURVE_TESTS: tuple[int, ...] = (0, -90, 90)
_SQ_INTERCEPT_FILTER = 380.0 * 380.0
_RING_DIRS: tuple[tuple[float, float], ...] = tuple(
    (math.cos(a), math.sin(a)) for a in (i * (math.pi / 12.0) for i in range(24))
)


class _MatchMemory:
    __slots__ = (
        "last_ball_vx",
        "last_ball_vy",
        "last_phase",
        "last_kick_exempt",
        "offside_risk",
        "set_piece_ticks",
        "set_piece_taker",
        "sp_aim_locked",
        "sp_aim_x",
        "sp_aim_y",
        "sp_aim_tier",
    )

    def __init__(self) -> None:
        self.last_ball_vx: float = 0.0
        self.last_ball_vy: float = 0.0
        self.last_phase: int = -1
        self.last_kick_exempt: bool = False
        self.offside_risk: list[bool] = [False] * 11
        self.set_piece_ticks: int = 0
        self.set_piece_taker: int = -1
        self.sp_aim_locked: bool = False
        self.sp_aim_x: float = 0.0
        self.sp_aim_y: float = 0.0
        self.sp_aim_tier: int = sdk.KICK_TIER_STANDARD

    def reset(self) -> None:
        self.last_ball_vx = 0.0
        self.last_ball_vy = 0.0
        self.last_phase = -1
        self.last_kick_exempt = False
        for i in range(11):
            self.offside_risk[i] = False
        self.set_piece_ticks = 0
        self.set_piece_taker = -1
        self.sp_aim_locked = False
        self.sp_aim_x = 0.0
        self.sp_aim_y = 0.0
        self.sp_aim_tier = sdk.KICK_TIER_STANDARD


def init_fn(cfg: sdk.InitConfig) -> None:
    global _PRED
    _PRED = sdk.BallPredictor(cfg, max_ticks=64)
    _MATCH_MEM.clear()


def reset_fn(match_ids: list[int], cfg: sdk.InitConfig) -> None:
    for mid in match_ids:
        mem = _MATCH_MEM.get(mid)
        if mem is not None:
            mem.reset()


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _norm(dx: float, dy: float) -> tuple[float, float, float]:
    d = math.hypot(dx, dy)
    if d > 1e-6:
        inv = 1.0 / d
        return dx * inv, dy * inv, d
    return 1.0, 0.0, 0.0


def _compute_offside_lines(state: sdk.CanonicalState) -> tuple[float, float]:
    """Return (our_attack_offside_line, opp_attack_offside_line) in canonical +X space."""
    bx = state.ball.x
    max1 = -1e9
    max2 = -1e9
    for op in state.opp_players:
        ox = op.x
        if ox >= max1:
            max2 = max1
            max1 = ox
        elif ox > max2:
            max2 = ox
    our_line = max(0.0, bx, max2)

    min1 = 1e9
    min2 = 1e9
    for mp in state.my_players:
        mx = mp.x
        if mx <= min1:
            min2 = min1
            min1 = mx
        elif mx < min2:
            min2 = mx
    opp_line = min(0.0, bx, min2)
    return our_line, opp_line


def _update_offside_memory(
    mem: _MatchMemory,
    state: sdk.CanonicalState,
    our_line: float,
) -> None:
    """Track teammates potentially flagged offside after an open-play teammate pass."""
    b = state.ball
    phase = state.phase

    if phase != mem.last_phase and phase in (
        sdk.PHASE_KICKOFF_RED,
        sdk.PHASE_KICKOFF_BLUE,
        sdk.PHASE_GOAL_SCORED,
    ):
        for i in range(11):
            mem.offside_risk[i] = False
        mem.last_kick_exempt = False

    if state.is_our_set_piece:
        if phase != mem.last_phase:
            mem.set_piece_ticks = 0
            mem.set_piece_taker = -1
            mem.sp_aim_locked = False
        mem.set_piece_ticks += 1
        mem.last_kick_exempt = state.set_piece_kind in (
            sdk.SET_PIECE_THROW_IN,
            sdk.SET_PIECE_CORNER_KICK,
            sdk.SET_PIECE_GOAL_KICK,
        )
        for i in range(11):
            mem.offside_risk[i] = False
    elif state.is_opp_set_piece:
        if phase != mem.last_phase:
            mem.set_piece_ticks = 0
            mem.set_piece_taker = -1
            mem.sp_aim_locked = False
        mem.set_piece_ticks += 1
        for i in range(11):
            mem.offside_risk[i] = False
    else:
        mem.set_piece_ticks = 0
        mem.set_piece_taker = -1
        mem.sp_aim_locked = False

    if state.is_playing:
        dvx = b.vx - mem.last_ball_vx * sdk.BALL_DAMPING
        dvy = b.vy - mem.last_ball_vy * sdk.BALL_DAMPING
        if dvx * dvx + dvy * dvy > 0.35:
            best_my = -1
            best_my_d2 = 1024.0  # 32^2
            for i, mp in enumerate(state.my_players):
                dx = b.x - mp.x
                dy = b.y - mp.y
                d2 = dx * dx + dy * dy
                if d2 < best_my_d2 or (mp.kick_cooldown >= 11 and d2 < 1296.0):
                    best_my_d2 = d2
                    best_my = i

            best_opp_d2 = 1024.0
            for op in state.opp_players:
                dx = b.x - op.x
                dy = b.y - op.y
                d2 = dx * dx + dy * dy
                if d2 < best_opp_d2 or (op.kick_cooldown >= 11 and d2 < 1296.0):
                    best_opp_d2 = d2

            if best_opp_d2 < best_my_d2:
                for i in range(11):
                    mem.offside_risk[i] = False
                mem.last_kick_exempt = False
            elif best_my >= 0:
                if mem.last_kick_exempt:
                    for i in range(11):
                        mem.offside_risk[i] = False
                    mem.last_kick_exempt = False
                else:
                    for i, mp in enumerate(state.my_players):
                        mem.offside_risk[i] = (i != best_my) and (mp.x > our_line - 6.0)

    mem.last_ball_vx = b.vx
    mem.last_ball_vy = b.vy
    mem.last_phase = phase


def _eval_outdoor_shot(
    p: sdk.PlayerView,
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    b_omega: float,
    tier: int,
    curve: int,
    opp_players: list[sdk.PlayerView],
    cfg: sdk.InitConfig,
    max_steps: int = 26,
) -> tuple[bool, float, float, float]:
    """Simulate a stride-3 outdoor soccer shot (no wall bounces)."""
    nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
        p.x, p.y, bx, by, bvx, bvy, b_omega,
        tier=tier,
        curve=curve,
        stamina=p.stamina,
        attrs=p.attributes,
        stamina_enabled=cfg.stamina_enabled,
        variable_kick_enabled=cfg.variable_kick_enabled,
        curve_shots_enabled=cfg.curve_shots_enabled,
        player_stats_enabled=cfg.player_stats_enabled,
        kick_power_mults=cfg.kick_power_mults,
    )
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    mouth_lim = cfg.goal_half_height - sdk.BALL_RADIUS - 3.0
    if nvx <= 1.2:
        return False, -1e9, 0.0, 999.0

    stride = 3
    mag_c = cfg.magnus_coef * stride
    damp_s = sdk.BALL_DAMPING ** stride
    spin_damp_s = cfg.spin_damping ** stride
    curve_on = cfg.curve_shots_enabled
    x, y, vx, vy = bx, by, nvx, nvy
    omega = nomega if curve_on else 0.0
    t = 0
    _hypot = math.hypot

    for _ in range(max_steps):
        px, py = x, y
        if curve_on and omega != 0.0:
            k = mag_c * omega
            vx, vy = vx - k * vy, vy + k * vx
        x += vx * stride
        y += vy * stride
        t += stride

        if y < -ph + sdk.BALL_RADIUS or y > ph - sdk.BALL_RADIUS:
            return False, -1e9, y, float(t)

        if x >= pw and x > px:
            frac = (pw - px) / (x - px)
            cy = py + (y - py) * frac
            ct = t - stride + frac * stride
            if -mouth_lim <= cy <= mouth_lim:
                ct_i = int(ct)
                if ct_i < 1:
                    ct_i = 1
                elif ct_i > 64:
                    ct_i = 64
                opp_reach = 0.115 * sdk._REACH_096[ct_i] + 22.0
                min_opp_gap = 1e9
                for op in opp_players:
                    if op.x < bx - 30.0:
                        continue
                    d_end = _hypot(op.x - pw, op.y - cy) - 24.0
                    gap = d_end - opp_reach
                    if gap < min_opp_gap:
                        min_opp_gap = gap
                    seg_clr = sdk.segment_circle_clearance(bx, by, pw, cy, op.x, op.y, 26.0)
                    if seg_clr < 0.0 and op.x > bx + 10.0:
                        d_along = _hypot(op.x - bx, op.y - by)
                        if d_along < 0.85 * (pw - bx):
                            min_opp_gap = min(min_opp_gap, seg_clr - 25.0)
                corner_bonus = min(abs(cy), mouth_lim) * 0.22
                speed_bonus = nvx * 2.8
                score = min_opp_gap * 1.8 + corner_bonus + speed_bonus - (6.0 if tier == sdk.KICK_TIER_POWER else 0.0)
                return True, score, cy, ct
            return False, -1e9, cy, float(t)

        vx *= damp_s
        vy *= damp_s
        if curve_on and omega != 0.0:
            omega *= spin_damp_s
        if vx * vx + vy * vy < 0.6:
            break

    return False, -1e9, y, float(t)


def _choose_best_pass(
    carrier_idx: int,
    bx: float,
    by: float,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    our_line: float,
    exempt_offside: bool,
) -> tuple[int, float, float, float, int]:
    """Select best pass/clear target `(target_slot, tx, ty, score, kick_tier)`."""
    best_slot = -1
    best_tx = cfg.pitch_half_width
    best_ty = 0.0
    best_score = -1e9
    best_tier = sdk.KICK_TIER_MEDIUM

    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    in_final_third = bx > 760.0
    in_own_third = bx < -620.0
    opp_players = state.opp_players
    _hypot = math.hypot

    for j, mp in enumerate(state.my_players):
        if j == carrier_idx or j == 0:
            continue
        if not exempt_offside and mp.x > our_line - 10.0:
            continue

        lead_x = mp.x + mp.vx * 12.0 + (28.0 if j >= 8 and mp.x > bx - 40.0 else 0.0)
        if not exempt_offside:
            lead_x = min(lead_x, our_line - 10.0)
        tx = _clamp(lead_x, -pw + 50.0, pw - 40.0)
        ty = _clamp(mp.y + mp.vy * 10.0, -ph + 65.0, ph - 65.0)
        dist = _hypot(tx - bx, ty - by)
        if dist < 80.0 or dist > 920.0:
            continue

        if in_own_third and tx < bx - 40.0 and abs(ty) < 235.0:
            continue

        clr = sdk.lane_min_clearance(bx, by, tx, ty, opp_players, radius=24.0, pad=34.0)
        if clr < 4.0:
            continue
        if bx < -100.0 and tx < bx - 25.0 and (abs(ty) < 220.0 or clr < 35.0):
            continue

        if bx > 740.0 and tx >= 740.0:
            prog = max(0.0, (tx - bx) * 0.25)
        elif bx < 300.0 and tx > bx + 80.0:
            prog = (tx - bx) * 0.58
            if tx > 400.0:
                prog += 35.0
        else:
            prog = (tx - bx) * 0.45 if tx >= bx else (tx - bx) * 0.62
            if tx > 720.0 and tx > bx + 40.0:
                prog += 50.0
        cutback = 0.0
        if in_final_third and abs(by) > 155.0 and 780.0 <= tx <= 1110.0 and abs(ty) < 190.0:
            cutback = 185.0
        flank_stretch = 28.0 if (bx < 720.0 and tx > bx + 60.0 and abs(ty) > 250.0) else 0.0
        switch_bonus = 45.0 if (abs(ty - by) > 320.0 and tx > bx - 40.0) else 0.0

        opp_near_recv = 999.0
        for op in opp_players:
            od = _hypot(op.x - tx, op.y - ty)
            if od < opp_near_recv:
                opp_near_recv = od

        score = prog + cutback + flank_stretch + switch_bonus + min(clr, 90.0) * 1.10 + min(opp_near_recv, 140.0) * 0.50 - abs(dist - 290.0) * 0.07
        if score > best_score:
            best_score = score
            best_slot = j
            best_tx = tx
            best_ty = ty
            if dist < 240.0:
                best_tier = sdk.KICK_TIER_SOFT
            elif dist < 500.0:
                best_tier = sdk.KICK_TIER_MEDIUM
            else:
                best_tier = sdk.KICK_TIER_STANDARD

    return best_slot, best_tx, best_ty, best_score, best_tier


def _desired_aim_and_action(
    idx: int,
    p: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    our_line: float,
    exempt_offside: bool,
    allow_multi_curve: bool,
) -> tuple[float, float, bool, int, int]:
    """Decide carrier's `(aim_x, aim_y, want_kick_now, kick_tier, curve)`."""
    b = state.ball
    bx, by = b.x, b.y
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    opp_players = state.opp_players

    gk_y = 0.0
    best_gk_x = -1e9
    for op in opp_players:
        if op.x > best_gk_x:
            best_gk_x = op.x
            gk_y = op.y
    opp_gk_off_line = best_gk_x < pw - 155.0

    goal_dist = math.hypot(pw - bx, by)
    in_shoot_range = (
        bx > 500.0
        or (bx > 360.0 and abs(by) < 270.0)
        or (opp_gk_off_line and bx > 400.0 and abs(by) < 320.0)
    )
    can_k = sdk.can_kick(p.x, p.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown)

    if in_shoot_range and can_k:
        best_shot_score = -1e9
        best_shot_cy = 0.0
        best_shot_tier = sdk.KICK_TIER_POWER
        best_shot_curve = 0
        curves = _CURVE_TESTS if (allow_multi_curve and p.stamina_ratio > 0.24) else (0,)
        tier = sdk.KICK_TIER_POWER if (goal_dist > 310.0 and p.stamina_ratio > 0.22) else sdk.KICK_TIER_STANDARD
        shot_steps = 36 if (bx < 780.0 and opp_gk_off_line) else 26
        for crv in curves:
            ok, sc, cy, _ = _eval_outdoor_shot(
                p, bx, by, b.vx, b.vy, b.omega, tier, crv, opp_players, cfg, max_steps=shot_steps
            )
            if ok and sc > best_shot_score:
                best_shot_score = sc
                best_shot_cy = cy
                best_shot_tier = tier
                best_shot_curve = crv

        if (
            best_shot_score > -14.0
            or (bx > 880.0 and abs(by) < 190.0 and best_shot_score > -24.0)
            or (bx > 960.0 and abs(by) < 165.0 and best_shot_score > -38.0)
        ):
            return pw + 12.0, best_shot_cy, True, best_shot_tier, best_shot_curve

    pslot, ptx, pty, pscore, ptier = _choose_best_pass(
        idx, bx, by, state, cfg, our_line, exempt_offside
    )

    # Forward dribble/carry target (cut sharply inward in final third instead of corner-flag dead ends!)
    drib_x = min(pw - 25.0, bx + 220.0)
    if bx > 820.0 and abs(by) > 250.0:
        drib_x = min(1010.0, bx + 25.0)
        drib_y = _clamp(by * 0.35, -150.0, 150.0)
    elif by > ph - 120.0:
        drib_y = by - 105.0
    elif by < -ph + 120.0:
        drib_y = by + 105.0
    elif bx > 860.0 and abs(by) > gh - 10.0:
        drib_x = min(1040.0, bx + 30.0)
        drib_y = _clamp(by * 0.35, -80.0, 80.0)
    elif bx > 820.0:
        drib_y = _clamp(by * 0.42, -gh + 35.0, gh - 35.0)
    else:
        drib_y = by * 0.90
    drib_clr = sdk.lane_min_clearance(bx, by, drib_x, drib_y, opp_players, radius=25.0, pad=34.0)

    # Own-box emergency clearance & own-half pressured progressive channel drive
    if bx < -820.0 and abs(by) < 320.0:
        clear_y = _clamp(by * 0.50 + (-180.0 if by <= 0.0 else 180.0), -360.0, 360.0)
        clear_x = bx + 540.0
        if pslot >= 0 and pscore > 40.0 and ptx > bx + 80.0:
            tx, ty, tier = ptx, pty, ptier
        else:
            tx, ty, tier = clear_x, clear_y, sdk.KICK_TIER_POWER
        if can_k:
            kdx, kdy, _ = _norm(bx - p.x, by - p.y)
            adx, ady, _ = _norm(tx - bx, ty - by)
            if kdx * adx + kdy * ady > 0.84:
                return tx, ty, True, tier, 0
        return tx, ty, False, tier, 0

    if bx < -120.0 and drib_clr < 18.0 and (pslot < 0 or ptx < bx + 30.0):
        # Pressured in own half with no safe forward pass: drive forward into open wide channel
        chan_y = _clamp(-340.0 if by <= 0.0 else 340.0, -ph + 85.0, ph - 85.0)
        chan_x = bx + 520.0
        if can_k:
            kdx, kdy, _ = _norm(bx - p.x, by - p.y)
            adx, ady, _ = _norm(chan_x - bx, chan_y - by)
            if kdx * adx + kdy * ady > 0.85:
                return chan_x, chan_y, True, sdk.KICK_TIER_STANDARD, 0
        return chan_x, chan_y, False, sdk.KICK_TIER_STANDARD, 0

    # Cutback / box lay-off when wide or when blocked in front of goal with an open shooter
    if bx > 820.0 and pslot >= 0 and ptx >= 740.0 and abs(pty) < 210.0 and (
        (abs(by) > 155.0 and pscore > 80.0) or (drib_clr < 18.0 and pscore > 75.0)
    ):
        if can_k:
            kdx, kdy, _ = _norm(bx - p.x, by - p.y)
            adx, ady, _ = _norm(ptx - bx, pty - by)
            if kdx * adx + kdy * ady > 0.80:
                return ptx, pty, True, ptier, 0
        return ptx, pty, False, ptier, 0

    # Align for shot on goal in attacking third
    if (bx > 680.0 and abs(by) < 340.0 and (drib_clr < 24.0 or bx > 810.0)) or (in_shoot_range and drib_clr < 18.0):
        aim_cy = -(gh - 24.0) if gk_y >= 0.0 else (gh - 24.0)
        if pslot >= 0 and pscore > 85.0 and drib_clr < 12.0:
            tx, ty, tier = ptx, pty, ptier
            req_dot = 0.82
        else:
            tx, ty = pw + 10.0, aim_cy
            tier = sdk.KICK_TIER_POWER if goal_dist > 310.0 else sdk.KICK_TIER_STANDARD
            if bx > 880.0 and abs(by) < 190.0:
                req_dot = 0.86
            elif bx > 760.0:
                req_dot = 0.89
            else:
                req_dot = 0.92
        if can_k:
            kdx, kdy, _ = _norm(bx - p.x, by - p.y)
            adx, ady, _ = _norm(tx - bx, ty - by)
            if kdx * adx + kdy * ady > req_dot:
                return tx, ty, True, tier, 0
        return tx, ty, False, tier, 0

    # Progressive unforced pass OR wide switch out of own-half press OR pressed pass
    min_gain = 115.0 if bx < 0.0 else 55.0
    wide_switch = bx < 0.0 and abs(pty - by) > 260.0 and ptx > bx - 30.0
    progressive_pass = (
        pslot >= 0
        and (ptx > bx + min_gain or wide_switch or (bx > 840.0 and abs(by) > 170.0))
        and pscore > 135.0
    )
    if pslot >= 0 and (drib_clr < 22.0 or progressive_pass or idx == 0):
        if can_k:
            kdx, kdy, _ = _norm(bx - p.x, by - p.y)
            adx, ady, _ = _norm(ptx - bx, pty - by)
            if kdx * adx + kdy * ady > 0.89:
                return ptx, pty, True, ptier, 0
        return ptx, pty, False, ptier, 0

    if can_k and drib_clr > 40.0 and bx < 880.0 and p.stamina_ratio > 0.35:
        kdx, kdy, _ = _norm(bx - p.x, by - p.y)
        adx, ady, _ = _norm(drib_x - bx, drib_y - by)
        if kdx * adx + kdy * ady > 0.92 and math.hypot(b.vx, b.vy) < 4.5:
            return drib_x, drib_y, True, sdk.KICK_TIER_SOFT, 0

    return drib_x, drib_y, False, sdk.KICK_TIER_SOFT, 0


def _find_barrier_gap_waypoint(
    tx: float,
    ty: float,
    sx: float,
    sy: float,
    opps: list[sdk.PlayerView],
    outer_x: float,
    outer_y: float,
) -> tuple[float, float]:
    """Find the widest gap in an opponent 165u barrier ring around `(sx, sy)`."""
    best_gx = sx
    best_gy = sy
    best_ux = 1.0
    best_uy = 0.0
    best_score = -1e9
    best_raw_clr = 0.0
    for ux, uy in _RING_DIRS:
        # Check midpoint of the ring (r=172) inside outer arena bounds
        rx = sx + ux * 172.0
        ry = sy + uy * 172.0
        if rx < -outer_x + 18.0 or rx > outer_x - 18.0 or ry < -outer_y + 18.0 or ry > outer_y - 18.0:
            continue
        min_d = 1e9
        for op in opps:
            d = math.hypot(op.x - rx, op.y - ry)
            if d < min_d:
                min_d = d
        ix = sx + ux * 142.0
        iy = sy + uy * 142.0
        if ix < -outer_x + 18.0 or ix > outer_x - 18.0 or iy < -outer_y + 18.0 or iy > outer_y - 18.0:
            continue
        # Strongly prefer genuine clear gaps (min_d >= 31) over sealed spots
        score = min_d + (100.0 if min_d >= 31.0 else 0.0) - math.hypot(tx - rx, ty - ry) * 0.04
        if score > best_score:
            best_score = score
            best_raw_clr = min_d
            best_gx = ix
            best_gy = iy
            best_ux = ux
            best_uy = uy

    ox = _clamp(sx + best_ux * 225.0, -outer_x + 20.0, outer_x - 20.0)
    oy = _clamp(sy + best_uy * 225.0, -outer_y + 20.0, outer_y - 20.0)
    if sdk.lane_min_clearance(tx, ty, best_gx, best_gy, opps, radius=24.0, pad=32.0) < 0.0 and math.hypot(tx - ox, ty - oy) > 36.0:
        if math.hypot(tx - sx, ty - sy) < 215.0:
            tux, tuy, _ = _norm(tx - sx, ty - sy)
            return _clamp(sx + tux * 245.0, -outer_x + 20.0, outer_x - 20.0), _clamp(sy + tuy * 245.0, -outer_y + 20.0, outer_y - 20.0)
        return ox, oy
    return best_gx, best_gy


def _handle_our_set_piece(
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    mem: _MatchMemory,
    our_line: float,
) -> tuple[list[int], list[int]]:
    """Handle Throw-in, Corner Kick, Goal Kick (slot 0), and Offside Free Kick.

    Uses orbital boundary-clearance routing on sidelines/corners so the taker
    NEVER nudges the ball out of bounds while positioning behind it.
    """
    inputs = _OUT_INPUTS
    curves = _OUT_CURVES
    for i in range(11):
        inputs[i] = sdk.INPUT_NONE
        curves[i] = 0

    sx = state.set_piece_spot_x
    sy = state.set_piece_spot_y
    kind = state.set_piece_kind
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    exempt = kind in (sdk.SET_PIECE_THROW_IN, sdk.SET_PIECE_CORNER_KICK, sdk.SET_PIECE_GOAL_KICK)

    if kind == sdk.SET_PIECE_GOAL_KICK:
        taker = 0
    elif 1 <= mem.set_piece_taker <= 10 and (
        mem.set_piece_ticks % 240 != 0
        or math.hypot(state.my_players[mem.set_piece_taker].x - sx, state.my_players[mem.set_piece_taker].y - sy) < 162.0
    ):
        taker = mem.set_piece_taker
    else:
        taker = 1
        best_cost = 1e9
        opps = state.opp_players
        for i in range(1, 11):
            if mem.set_piece_ticks >= 240 and i == mem.set_piece_taker:
                continue
            mp = state.my_players[i]
            d = math.hypot(mp.x - sx, mp.y - sy)
            blk = sdk.lane_min_clearance(mp.x, mp.y, sx, sy, opps, radius=30.0, pad=40.0)
            pinned = False
            if blk < 0.0:
                for op in opps:
                    if math.hypot(op.x - mp.x, op.y - mp.y) < 55.0:
                        pinned = True
                        break
            cost = d + (950.0 if pinned else (360.0 if blk < 0.0 else 0.0))
            if cost < best_cost:
                best_cost = cost
                taker = i
        mem.set_piece_taker = taker

    for i in range(11):
        if i == taker:
            continue
        mp = state.my_players[i]
        if kind == sdk.SET_PIECE_GOAL_KICK:
            # Spread wide & high (goal kicks are offside-exempt) to stretch high presses
            if i == 1:
                tx, ty = -540.0, -510.0
            elif i == 2:
                tx, ty = -880.0, -390.0
            elif i == 3:
                tx, ty = -880.0, 390.0
            elif i == 4:
                tx, ty = -540.0, 510.0
            elif i == 6:
                tx, ty = -560.0, 0.0
            elif i == 5:
                tx, ty = -300.0, -280.0
            elif i == 7:
                tx, ty = -300.0, 280.0
            elif i == 8:
                tx, ty = 120.0, -450.0
            elif i == 9:
                tx, ty = 240.0, 0.0
            else:
                tx, ty = 120.0, 450.0
        elif kind == sdk.SET_PIECE_CORNER_KICK:
            side_sign = -1.0 if sy < 0.0 else 1.0
            near_winger = 8 if sy < 0.0 else 10
            if i == 0:
                tx, ty = -1150.0, 0.0
            elif i in (2, 3):
                tx, ty = -150.0, (-140.0 if i == 2 else 140.0)
            elif i in (1, 4):
                tx, ty = 320.0, (-220.0 if i == 1 else 220.0)
            elif i == 6:
                tx, ty = 830.0, side_sign * 110.0
            elif i == 5:
                tx, ty = 960.0, -135.0
            elif i == 7:
                tx, ty = 960.0, 135.0
            elif i == 9:
                tx, ty = 1070.0, 0.0
            elif i == near_winger:
                tx, ty = 1095.0, side_sign * 255.0
            else:
                tx, ty = 1095.0, -side_sign * 115.0
        else:
            if i == 0:
                tx, ty = -1150.0, _clamp(sy * 0.12, -65.0, 65.0)
            elif i in (1, 2, 3, 4):
                base_x = _clamp(sx - 260.0, -940.0, 60.0)
                slot_y = (-420.0, -150.0, 150.0, 420.0)[i - 1]
                tx, ty = base_x, slot_y
            elif i in (5, 6, 7):
                off_y = -170.0 if i == 5 else (0.0 if i == 6 else 170.0)
                tx = _clamp(sx + (-80.0 if i == 6 else 120.0), -600.0, 880.0)
                ty = _clamp(sy * 0.55 + off_y, -ph + 65.0, ph - 65.0)
            else:
                base_fwd_x = _clamp(sx + 260.0, -150.0, 1020.0)
                if not exempt:
                    base_fwd_x = min(base_fwd_x, our_line - 18.0)
                wing_y = -260.0 if i == 8 else (0.0 if i == 9 else 260.0)
                tx = base_fwd_x
                ty = _clamp(sy * 0.35 + wing_y, -ph + 55.0, ph - 55.0)

        inputs[i] = sdk.steer_to_point(mp.x, mp.y, mp.vx, mp.vy, tx, ty, deadband=18.0)

    tp = state.my_players[taker]
    aim_x = _clamp(sx + 280.0, -pw + 140.0, pw - 100.0)
    aim_y = _clamp(sy * 0.45, -ph + 140.0, ph - 140.0)
    tier = sdk.KICK_TIER_MEDIUM
    crv = 0

    if kind == sdk.SET_PIECE_CORNER_KICK:
        side_sign = -1.0 if sy < 0.0 else 1.0
        aim_x = 1025.0
        aim_y = side_sign * 20.0
        tier = sdk.KICK_TIER_POWER if tp.stamina_ratio > 0.25 else sdk.KICK_TIER_STANDARD
        if cfg.curve_shots_enabled and tp.stamina_ratio > 0.25:
            # In HaxBall (+X right, +Y down), negative omega bends +X into the goal from top corner
            crv = -55 if sy < 0.0 else 55
    elif kind == sdk.SET_PIECE_GOAL_KICK:
        # Lock goal-kick target after brief spread so GK never jitters or soft-taps into press
        if mem.sp_aim_locked and mem.set_piece_ticks < 95:
            aim_x, aim_y, tier = mem.sp_aim_x, mem.sp_aim_y, mem.sp_aim_tier
        else:
            best_gk_sc = -1e9
            aim_x = -160.0
            aim_y = -490.0 if sy <= 0.0 else 490.0
            tier = sdk.KICK_TIER_POWER
            for j in (1, 4, 5, 7, 8, 10, 6):
                recv = state.my_players[j]
                if recv.x < -760.0:
                    continue
                clr = sdk.lane_min_clearance(sx, sy, recv.x, recv.y, state.opp_players, radius=28.0, pad=38.0)
                if clr < 16.0:
                    continue
                opp_near = 999.0
                for op in state.opp_players:
                    od = math.hypot(op.x - recv.x, op.y - recv.y)
                    if od < opp_near:
                        opp_near = od
                if opp_near < 95.0:
                    continue
                sc = min(clr, 95.0) * 1.3 + min(opp_near, 180.0) * 0.45 + abs(recv.y) * 0.25 + (recv.x - sx) * 0.28
                if sc > best_gk_sc:
                    best_gk_sc = sc
                    d_recv = math.hypot(recv.x - sx, recv.y - sy)
                    aim_x, aim_y = recv.x, recv.y
                    if d_recv >= 520.0:
                        tier = sdk.KICK_TIER_POWER
                    elif d_recv >= 290.0:
                        tier = sdk.KICK_TIER_STANDARD
                    else:
                        tier = sdk.KICK_TIER_MEDIUM
            if mem.set_piece_ticks >= 6:
                mem.sp_aim_locked = True
                mem.sp_aim_x = aim_x
                mem.sp_aim_y = aim_y
                mem.sp_aim_tier = tier
    else:
        pslot, ptx, pty, _, ptier = _choose_best_pass(
            taker, sx, sy, state, cfg, our_line, exempt
        )
        if pslot >= 0:
            aim_x, aim_y, tier = ptx, pty, ptier

    if kind == sdk.SET_PIECE_THROW_IN:
        # Ensure throw-in always aims meaningfully inward so app_y stays strictly outside sideline
        if sy < 0.0 and aim_y < sy + 140.0:
            aim_y = sy + 140.0
        elif sy > 0.0 and aim_y > sy - 140.0:
            aim_y = sy - 140.0

    adx, ady, _ = _norm(aim_x - sx, aim_y - sy)
    outer_x = pw + 60.0
    outer_y = ph + 60.0
    app_dist = 27.8 if kind in (sdk.SET_PIECE_GOAL_KICK, sdk.SET_PIECE_OFFSIDE_FREE_KICK) else 26.8
    app_x = _clamp(sx - adx * app_dist, -outer_x, outer_x)
    app_y = _clamp(sy - ady * app_dist, -outer_y, outer_y)

    can_k = sdk.can_kick(tp.x, tp.y, sx, sy, kick_margin=cfg.kick_margin, kick_cooldown=tp.kick_cooldown)
    kdx, kdy, _ = _norm(sx - tp.x, sy - tp.y)
    align_thresh = 0.96 if kind == sdk.SET_PIECE_GOAL_KICK else 0.85
    aligned = (kdx * adx + kdy * ady) > align_thresh

    if kind == sdk.SET_PIECE_THROW_IN:
        # Sideline at sy = +/-ph: get strictly outside sideline without brushing ball!
        outside = (tp.y < sy - 3.0) if sy < 0.0 else (tp.y > sy + 3.0)
        inward_kick = (kdy > 0.18) if sy < 0.0 else (kdy < -0.18)
        if outside:
            if can_k and (aligned or (mem.set_piece_ticks > 60 and inward_kick)):
                inputs[taker] = sdk.make_input(sdk.INPUT_KICK, tier)
                curves[taker] = crv
            else:
                seg_clr = sdk.segment_circle_clearance(tp.x, tp.y, app_x, app_y, sx, sy, 25.3)
                if seg_clr < 0.0:
                    wx = app_x
                    wy = (sy - 46.0) if sy < 0.0 else (sy + 46.0)
                else:
                    wx, wy = app_x, app_y
                if math.hypot(tp.x - sx, tp.y - sy) > 152.0 and sdk.lane_min_clearance(tp.x, tp.y, wx, wy, state.opp_players, radius=26.0, pad=36.0) < 0.0:
                    wx, wy = _find_barrier_gap_waypoint(tp.x, tp.y, sx, sy, state.opp_players, outer_x, outer_y)
                d_app = math.hypot(tp.x - wx, tp.y - wy)
                inputs[taker] = sdk.steer_to_point(
                    tp.x, tp.y, tp.vx, tp.vy, wx, wy,
                    arrive_radius=2.0,
                    sprint=(d_app > 70.0 and tp.stamina_ratio > 0.20),
                )
        else:
            if abs(tp.x - sx) < 38.0:
                side_dir = -1.0 if app_x <= sx else 1.0
            else:
                side_dir = 1.0 if tp.x >= sx else -1.0
            side_x = _clamp(sx + side_dir * 54.0, -outer_x + 20.0, outer_x - 20.0)
            if abs(tp.x - sx) < 38.0 and abs(tp.y - sy) < 58.0:
                wx, wy = side_x, tp.y
            else:
                wx = side_x
                wy = (sy - 44.0) if sy < 0.0 else (sy + 44.0)
            if math.hypot(tp.x - sx, tp.y - sy) > 152.0 and sdk.lane_min_clearance(tp.x, tp.y, wx, wy, state.opp_players, radius=26.0, pad=36.0) < 0.0:
                wx, wy = _find_barrier_gap_waypoint(tp.x, tp.y, sx, sy, state.opp_players, outer_x, outer_y)
            elif sdk.segment_circle_clearance(tp.x, tp.y, wx, wy, sx, sy, 29.0) < 0.0:
                wy = (sy + 56.0) if sy < 0.0 else (sy - 56.0)
            d_w = math.hypot(tp.x - wx, tp.y - wy)
            inputs[taker] = sdk.steer_to_point(
                tp.x, tp.y, tp.vx, tp.vy, wx, wy,
                arrive_radius=2.0,
                sprint=(d_w > 70.0 and tp.stamina_ratio > 0.20),
            )
    elif kind == sdk.SET_PIECE_CORNER_KICK:
        # Corner at (pw, +/-ph): get behind both x > pw + 6 AND y outside +/-ph before approaching app
        outside_y = (tp.y < sy - 6.0) if sy < 0.0 else (tp.y > sy + 6.0)
        outside_x = tp.x > pw + 6.0
        if outside_x and outside_y:
            if can_k and (aligned or (mem.set_piece_ticks > 75 and (kdx * adx + kdy * ady) > 0.75)):
                inputs[taker] = sdk.make_input(sdk.INPUT_KICK, tier)
                curves[taker] = crv
            else:
                d_app = math.hypot(tp.x - app_x, tp.y - app_y)
                inputs[taker] = sdk.steer_to_point(
                    tp.x, tp.y, tp.vx, tp.vy, app_x, app_y,
                    arrive_radius=2.0,
                    sprint=(d_app > 70.0 and tp.stamina_ratio > 0.20),
                )
        elif tp.x <= pw + 26.0 and ((sy < 0.0 and tp.y > sy - 10.0) or (sy > 0.0 and tp.y < sy + 10.0)):
            # Step clear below/above corner first, then behind goal line x = pw + 46
            wx = pw + 46.0
            wy = (sy + 54.0) if sy < 0.0 else (sy - 54.0)
            if tp.x > pw - 48.0 and abs(tp.y - sy) < 44.0:
                wx = pw - 52.0
            inputs[taker] = sdk.steer_to_point(
                tp.x, tp.y, tp.vx, tp.vy, wx, wy,
                arrive_radius=2.0,
                sprint=(tp.stamina_ratio > 0.20),
            )
        else:
            # Move along x = pw + 46 past the sideline
            wx = pw + 46.0
            wy = (sy - 26.0) if sy < 0.0 else (sy + 26.0)
            inputs[taker] = sdk.steer_to_point(
                tp.x, tp.y, tp.vx, tp.vy, wx, wy,
                arrive_radius=2.0,
                sprint=(tp.stamina_ratio > 0.20),
            )
    elif kind == sdk.SET_PIECE_GOAL_KICK:
        # GK spawns 27u behind ball: stay strictly outside 35u ring while rotating/waiting so GK NEVER bumps ball early!
        wait_ok = mem.set_piece_ticks >= 10
        gk_aligned = (kdx * adx + kdy * ady) > 0.945
        if can_k and wait_ok and (gk_aligned or (mem.set_piece_ticks > 48 and (kdx * adx + kdy * ady) > 0.85)):
            inputs[taker] = sdk.make_input(sdk.INPUT_KICK, tier)
            curves[taker] = crv
        elif not gk_aligned or not wait_ok:
            rx, ry, d_spot = _norm(tp.x - sx, tp.y - sy)
            if d_spot < 1.0:
                rx, ry = -1.0, 0.0
            # Blend smoothly around the 36u safety ring toward (-adx, -ady)
            tx_u, ty_u, _ = _norm(rx * 0.72 - adx * 0.28, ry * 0.72 - ady * 0.28)
            wx = _clamp(sx + tx_u * 36.0, -pw + 20.0, pw - 20.0)
            wy = _clamp(sy + ty_u * 36.0, -ph + 20.0, ph - 20.0)
            inputs[taker] = sdk.steer_to_point(tp.x, tp.y, tp.vx, tp.vy, wx, wy, arrive_radius=1.5)
        else:
            inputs[taker] = sdk.steer_to_point(tp.x, tp.y, tp.vx, tp.vy, app_x, app_y, arrive_radius=1.5)
    else:
        # Interior Offside Free Kick
        seg_clr = sdk.segment_circle_clearance(tp.x, tp.y, app_x, app_y, sx, sy, 32.0)
        behind_ball = ((tp.x - sx) * (app_x - sx) + (tp.y - sy) * (app_y - sy)) > 10.0
        if can_k and (aligned or (mem.set_piece_ticks > 65 and (kdx * adx + kdy * ady) > 0.86)):
            inputs[taker] = sdk.make_input(sdk.INPUT_KICK, tier)
            curves[taker] = crv
        elif not behind_ball and seg_clr < 0.0:
            px_perp, py_perp = -ady, adx
            if (tp.x - sx) * px_perp + (tp.y - sy) * py_perp < 0.0:
                px_perp, py_perp = -px_perp, -py_perp
            orb_x = _clamp(sx + px_perp * 44.0 - adx * 20.0, -pw + 25.0, pw - 25.0)
            orb_y = _clamp(sy + py_perp * 44.0 - ady * 20.0, -ph + 25.0, ph - 25.0)
            inputs[taker] = sdk.steer_to_point(
                tp.x, tp.y, tp.vx, tp.vy, orb_x, orb_y,
                arrive_radius=2.0,
                sprint=(tp.stamina_ratio > 0.22),
            )
        else:
            d_spot = math.hypot(tp.x - sx, tp.y - sy)
            if d_spot < 27.6 and not aligned:
                rx, ry, _ = _norm(tp.x - sx, tp.y - sy)
                wx, wy = sx + rx * 31.0 - adx * 4.0, sy + ry * 31.0 - ady * 4.0
            else:
                wx, wy = app_x, app_y
            d_app = math.hypot(tp.x - wx, tp.y - wy)
            inputs[taker] = sdk.steer_to_point(
                tp.x, tp.y, tp.vx, tp.vy, wx, wy,
                arrive_radius=2.0,
                sprint=(d_app > 80.0 and tp.stamina_ratio > 0.22),
            )

    return inputs, curves


def _handle_opp_set_piece(state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
    """Respect the 165u hard barrier while forming a compact defensive screen."""
    inputs = _OUT_INPUTS
    curves = _OUT_CURVES
    sx = state.set_piece_spot_x
    sy = state.set_piece_spot_y
    min_d = cfg.set_piece_barrier_radius + sdk.PLAYER_RADIUS + 20.0
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height

    if sx < -950.0 and abs(sy) > 260.0:
        # Zonal corner & deep-byline defense: block near-post roll corridor + 6-yard box + Zone 14
        ss = -1.0 if sy < 0.0 else 1.0
        targets = (
            (-1172.0, _clamp(sy * 0.14, -78.0, 78.0)),
            (-1095.0, -290.0) if ss < 0.0 else (-1035.0, -250.0),
            (-1085.0, -125.0) if ss < 0.0 else (-1085.0, -95.0),
            (-1085.0, 95.0) if ss < 0.0 else (-1085.0, 125.0),
            (-1035.0, 250.0) if ss < 0.0 else (-1095.0, 290.0),
            (-860.0, -260.0),
            (-915.0, ss * 85.0),
            (-860.0, 260.0),
            (-420.0, -270.0),
            (-280.0, 0.0),
            (-420.0, 270.0),
        )
    else:
        base_x = _clamp(sx - 240.0, -960.0, 120.0)
        targets = (
            (-1160.0, _clamp(sy * 0.16, -85.0, 85.0)),
            (base_x, -380.0),
            (base_x, -130.0),
            (base_x, 130.0),
            (base_x, 380.0),
            (_clamp(base_x + 210.0, -820.0, 320.0), _clamp(sy * 0.45 - 190.0, -ph + 70.0, ph - 70.0)),
            (_clamp(base_x + 170.0, -860.0, 280.0), _clamp(sy * 0.45, -ph + 70.0, ph - 70.0)),
            (_clamp(base_x + 210.0, -820.0, 320.0), _clamp(sy * 0.45 + 190.0, -ph + 70.0, ph - 70.0)),
            (_clamp(base_x + 420.0, -650.0, 520.0), _clamp(sy * 0.35 - 240.0, -ph + 70.0, ph - 70.0)),
            (_clamp(base_x + 460.0, -600.0, 560.0), _clamp(sy * 0.35, -ph + 70.0, ph - 70.0)),
            (_clamp(base_x + 420.0, -650.0, 520.0), _clamp(sy * 0.35 + 240.0, -ph + 70.0, ph - 70.0)),
        )

    for i in range(11):
        mp = state.my_players[i]
        tx, ty = targets[i]
        dx = tx - sx
        dy = ty - sy
        d = math.hypot(dx, dy)
        if d < min_d:
            if d < 1e-3:
                ux, uy = (-1.0 if sx > -800.0 else 0.0), (-1.0 if sy >= 0.0 else 1.0)
                ux, uy, _ = _norm(ux, uy)
            else:
                inv = 1.0 / d
                ux, uy = dx * inv, dy * inv
            tx = _clamp(sx + ux * min_d, -pw + 30.0, pw - 30.0)
            ty = _clamp(sy + uy * min_d, -ph + 30.0, ph - 30.0)
        inputs[i] = sdk.steer_to_point(mp.x, mp.y, mp.vx, mp.vy, tx, ty, deadband=22.0)
        curves[i] = 0

    return inputs, curves


def step_fn(state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
    pred = _PRED
    assert pred is not None
    mem = _MATCH_MEM.get(state.match_id)
    if mem is None:
        mem = _MatchMemory()
        _MATCH_MEM[state.match_id] = mem

    inputs = _OUT_INPUTS
    curves = _OUT_CURVES

    if state.is_goal_scored or state.is_finished:
        for i in range(11):
            inputs[i] = sdk.INPUT_NONE
            curves[i] = 0
        mem.last_phase = state.phase
        return inputs, curves

    our_line, _ = _compute_offside_lines(state)
    _update_offside_memory(mem, state, our_line)

    if state.is_our_set_piece:
        return _handle_our_set_piece(state, cfg, mem, our_line)
    if state.is_opp_set_piece:
        return _handle_opp_set_piece(state, cfg)

    b = state.ball
    bx, by = b.x, b.y
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height

    if state.is_our_kickoff:
        ko_targets = (
            (-1155.0, 0.0), (-560.0, -350.0), (-590.0, -125.0), (-590.0, 125.0), (-560.0, 350.0),
            (-270.0, -210.0), (-310.0, 0.0), (-270.0, 210.0), (-110.0, -275.0), (0.0, 0.0), (-110.0, 275.0),
        )
        for i in range(11):
            mp = state.my_players[i]
            curves[i] = 0
            if i == 9:
                recv = state.my_players[10 if by <= 0.0 else 8]
                adx, ady, _ = _norm(recv.x - bx, recv.y - by)
                app_x = bx - adx * 22.0
                app_y = by - ady * 22.0
                if sdk.can_kick(mp.x, mp.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=mp.kick_cooldown):
                    kdx, kdy, _ = _norm(bx - mp.x, by - mp.y)
                    if kdx * adx + kdy * ady > 0.85:
                        inputs[i] = sdk.KICK_BITS_SOFT
                        continue
                inputs[i] = sdk.steer_to_point(mp.x, mp.y, mp.vx, mp.vy, app_x, app_y, sprint=True)
            else:
                tx, ty = ko_targets[i]
                inputs[i] = sdk.steer_to_point(mp.x, mp.y, mp.vx, mp.vy, tx, ty, deadband=16.0)
        return inputs, curves

    if state.is_opp_kickoff:
        ko_def_targets = (
            (-1160.0, 0.0), (-600.0, -340.0), (-630.0, -120.0), (-630.0, 120.0), (-600.0, 340.0),
            (-300.0, -185.0), (-340.0, 0.0), (-300.0, 185.0), (-175.0, -220.0), (-175.0, 0.0), (-175.0, 220.0),
        )
        for i in range(11):
            mp = state.my_players[i]
            curves[i] = 0
            tx, ty = ko_def_targets[i]
            inputs[i] = sdk.steer_to_point(mp.x, mp.y, mp.vx, mp.vy, tx, ty, deadband=16.0)
        return inputs, curves

    # ------------------------------------------------------------------
    # Open Play (`PHASE_PLAYING`)
    # ------------------------------------------------------------------
    pred_ticks = 60 if (bx < -320.0 and b.vx < -0.4) else 42
    n_pred = pred.predict(bx, by, b.vx, b.vy, b.omega, ticks=pred_ticks, stop_on_goal=True)
    xs = pred.xs
    ys = pred.ys
    ex_end = xs[n_pred]
    ey_end = ys[n_pred]

    best_my_idx = 1
    best_my_score = 999
    best_my_tti = 999
    second_my_idx = 6
    second_my_tti = 999

    for i in range(11):
        mp = state.my_players[i]
        if i > 0 and mem.offside_risk[i]:
            _MY_TTI[i] = 999
            _MY_IX[i] = bx
            _MY_IY[i] = by
            continue
        dx0 = bx - mp.x
        dy0 = by - mp.y
        dx1 = ex_end - mp.x
        dy1 = ey_end - mp.y
        d2_min = min(dx0 * dx0 + dy0 * dy0, dx1 * dx1 + dy1 * dy1)
        if d2_min <= _SQ_INTERCEPT_FILTER:
            hit = sdk.time_to_intercept_traj(
                mp.x, mp.y, mp.vx, mp.vy, xs, ys, n_pred,
                accel=mp.effective_accel(False), step=2,
            )
            if hit is not None:
                t_hit, ix, iy = hit
            else:
                t_hit = 120 + int(math.hypot(dx1, dy1) * 0.25)
                ix, iy = ex_end, ey_end
        else:
            t_hit = 120 + int(math.sqrt(d2_min) * 0.32)
            ix, iy = ex_end, ey_end
        _MY_TTI[i] = t_hit
        _MY_IX[i] = ix
        _MY_IY[i] = iy
        if i > 0:
            # Prefer goal-side chaser in defensive/mid thirds so players clear forward instead of bumping ball back
            chaser_score = t_hit + (11 if (bx < 650.0 and mp.x > bx + 12.0) else 0)
            if chaser_score < best_my_score:
                second_my_tti = best_my_tti
                second_my_idx = best_my_idx
                best_my_score = chaser_score
                best_my_tti = t_hit
                best_my_idx = i
            elif t_hit < second_my_tti:
                second_my_tti = t_hit
                second_my_idx = i

    best_opp_tti = 999
    opp_furthest_x = 1e9
    for op in state.opp_players:
        if op.x < opp_furthest_x:
            opp_furthest_x = op.x
        dx0 = bx - op.x
        dy0 = by - op.y
        dx1 = ex_end - op.x
        dy1 = ey_end - op.y
        d2_min = min(dx0 * dx0 + dy0 * dy0, dx1 * dx1 + dy1 * dy1)
        if d2_min <= _SQ_INTERCEPT_FILTER:
            hit = sdk.time_to_intercept_traj(
                op.x, op.y, op.vx, op.vy, xs, ys, n_pred,
                accel=sdk.PLAYER_ACCEL * 1.05, step=3,
            )
            ot = hit[0] if hit is not None else 120 + int(math.hypot(dx1, dy1) * 0.25)
        else:
            ot = 120 + int(math.sqrt(d2_min) * 0.32)
        if ot < best_opp_tti:
            best_opp_tti = ot

    # Strict possession check so rest-defense NEVER abandons lanes on 50-50 duels
    if bx < -550.0:
        in_possession = (best_my_tti + 8 <= best_opp_tti) and (best_opp_tti > 22)
    elif bx < -150.0:
        in_possession = (best_my_tti + 4 <= best_opp_tti)
    else:
        in_possession = (best_my_tti <= best_opp_tti + 3) or (bx > 220.0 and best_my_tti <= best_opp_tti + 5)
    allow_multi_curve = cfg.batch_elapsed_ms() < 6.5

    # ------------------------------------------------------------------
    # Slot 0: Goalkeeper (Goal-line tracking + safe sweeper clearance)
    # ------------------------------------------------------------------
    gk = state.my_players[0]
    curves[0] = 0
    gk_sweeper = (
        bx < -960.0
        and abs(by) < 170.0
        and gk.x < _MY_IX[0] - 12.0
        and _MY_TTI[0] + 10 < best_opp_tti
        and _MY_TTI[0] + 2 < best_my_tti
    )
    if gk_sweeper and not mem.offside_risk[0]:
        aim_x, aim_y, want_k, ktier, kcrv = _desired_aim_and_action(
            0, gk, state, cfg, our_line, mem.last_kick_exempt, False
        )
        if want_k:
            inputs[0] = sdk.make_input(sdk.INPUT_KICK, ktier)
            curves[0] = kcrv
        else:
            ix, iy = _MY_IX[0], _MY_IY[0]
            adx, ady, _ = _norm(aim_x - ix, aim_y - iy)
            inputs[0] = sdk.steer_to_point(
                gk.x, gk.y, gk.vx, gk.vy, ix - adx * 16.0, iy - ady * 16.0,
                sprint=(gk.stamina_ratio > 0.20),
            )
    else:
        if bx > 450.0 and b.vx > -1.2:
            gk_tx = _clamp(-1175.0 + (bx - 450.0) * 0.06, -1175.0, -1135.0)
        else:
            gk_tx = -1175.0
        gk_ty = _clamp(by * 0.22, -95.0, 95.0)
        urgent_save = False
        if b.vx < -0.4 or bx < -320.0:
            crossed = False
            cross_y = by
            for t in range(1, n_pred + 1):
                if xs[t] <= -1170.0 <= xs[t - 1]:
                    dx = xs[t] - xs[t - 1]
                    frac = (-1170.0 - xs[t - 1]) / dx if abs(dx) > 1e-6 else 0.0
                    cross_y = ys[t - 1] + (ys[t] - ys[t - 1]) * frac
                    crossed = True
                    urgent_save = abs(cross_y) < gh + 38.0 and t < 50
                    break
            if crossed and abs(cross_y) < gh + 55.0:
                gk_ty = _clamp(cross_y, -gh + 14.0, gh - 14.0)
            elif bx < -980.0:
                gk_ty = _clamp(by * 0.48, -gh + 15.0, gh - 15.0)
                urgent_save = abs(by) < gh + 90.0
            elif bx < -700.0:
                gk_ty = _clamp(by * 0.36, -gh + 18.0, gh - 18.0)
            else:
                gk_ty = _clamp(by * 0.32, -gh + 20.0, gh - 20.0)

        d_gk = math.hypot(gk.x - gk_tx, gk.y - gk_ty)
        inputs[0] = sdk.steer_to_point(
            gk.x, gk.y, gk.vx, gk.vy, gk_tx, gk_ty,
            deadband=0.0 if urgent_save else 14.0,
            sprint=(urgent_save and d_gk > 16.0 and gk.stamina_ratio > 0.16),
        )

    # ------------------------------------------------------------------
    # Outfielders (Slots 1..10) — Dynamic 4-3-3 Roles + Presser + Offside
    # ------------------------------------------------------------------
    if in_possession:
        # 3-2 Rest Defense: CBs NEVER cross halfway (capped at -140) so 3 defenders + CDM always cover counters!
        def_line_x = _clamp(bx - 420.0, -1040.0, -140.0)
    else:
        if bx < -350.0:
            # Retreat goal-side into compact penalty-box defense!
            def_line_x = _clamp(min(bx - 165.0, opp_furthest_x - 75.0), -1065.0, 20.0)
        elif opp_furthest_x < bx and best_opp_tti < 18 and bx < -150.0:
            def_line_x = _clamp(min(bx - 180.0, opp_furthest_x - 90.0), -1020.0, 20.0)
        else:
            def_line_x = _clamp(bx - 210.0, -940.0, 60.0)

    use_second_presser = (
        not in_possession
        and bx < 520.0
        and second_my_tti < 22
        and abs(state.my_players[second_my_idx].y - by) < 280.0
    )

    ball_on_top = by < -120.0
    ball_on_bot = by > 120.0

    for i in range(1, 11):
        mp = state.my_players[i]
        curves[i] = 0

        if mem.offside_risk[i]:
            d_ball = math.hypot(mp.x - bx, mp.y - by)
            if d_ball < 95.0:
                away_x = mp.x - 120.0
                away_y = mp.y + (90.0 if mp.y >= by else -90.0)
                inputs[i] = sdk.steer_to_point(mp.x, mp.y, mp.vx, mp.vy, away_x, away_y)
            else:
                inputs[i] = sdk.steer_to_point(
                    mp.x, mp.y, mp.vx, mp.vy, min(mp.x, our_line - 35.0), mp.y, deadband=18.0
                )
            continue

        if i == best_my_idx:
            aim_x, aim_y, want_k, ktier, kcrv = _desired_aim_and_action(
                i, mp, state, cfg, our_line, mem.last_kick_exempt, allow_multi_curve
            )
            if want_k:
                inputs[i] = sdk.make_input(sdk.INPUT_KICK, ktier)
                curves[i] = kcrv
                continue

            ix, iy = _MY_IX[i], _MY_IY[i]
            t_hit = _MY_TTI[i]
            adx, ady, _ = _norm(aim_x - ix, aim_y - iy)
            d_ball = math.hypot(bx - mp.x, by - mp.y)
            if d_ball < 45.0:
                kdx, kdy, _ = _norm(bx - mp.x, by - mp.y)
                if bx > 680.0 and (kdx * adx + kdy * ady) < 0.25:
                    tx = bx - adx * 24.5
                    ty = by - ady * 24.5
                    tvx, tvy = b.vx * 0.92, b.vy * 0.92
                elif bx > 680.0 and (kdx * adx + kdy * ady) < 0.85:
                    tx = bx - adx * 22.0
                    ty = by - ady * 22.0
                    tvx, tvy = b.vx * 0.95, b.vy * 0.95
                else:
                    tx = bx - adx * 16.0
                    ty = by - ady * 16.0
                    tvx, tvy = b.vx * 0.82, b.vy * 0.82
            else:
                tx = ix - adx * 18.0
                ty = iy - ady * 18.0
                tvx, tvy = 0.0, 0.0

            tight_race = (
                abs(t_hit - best_opp_tti) <= 14
                or (not in_possession and d_ball > 80.0 and t_hit < 42)
                or (bx > 680.0 and d_ball > 65.0)
            )
            need_sprint = tight_race and mp.stamina_ratio > 0.16 and d_ball > 28.0
            inputs[i] = sdk.steer_to_point(
                mp.x, mp.y, mp.vx, mp.vy, tx, ty,
                tvx=tvx, tvy=tvy, arrive_radius=1.5, sprint=need_sprint,
            )
            continue

        if use_second_presser and i == second_my_idx:
            tx = _clamp(bx - 55.0, -pw + 60.0, pw - 60.0)
            ty = _clamp(by * 0.88, -ph + 50.0, ph - 50.0)
            d_t = math.hypot(tx - mp.x, ty - mp.y)
            inputs[i] = sdk.steer_to_point(
                mp.x, mp.y, mp.vx, mp.vy, tx, ty,
                deadband=12.0,
                sprint=(d_t > 120.0 and mp.stamina_ratio > 0.40),
            )
            continue

        if in_possession:
            if i == 1:
                if bx > 260.0 and ball_on_top:
                    tx, ty = _clamp(bx - 40.0, -820.0, 680.0), -465.0
                else:
                    tx, ty = def_line_x + 15.0, -245.0
            elif i == 4:
                if bx > 260.0 and ball_on_bot:
                    tx, ty = _clamp(bx - 40.0, -820.0, 680.0), 465.0
                else:
                    tx, ty = def_line_x + 15.0, 245.0
            elif i == 2:
                tx, ty = def_line_x, _clamp(by * 0.22 - 115.0, -260.0, -35.0)
            elif i == 3:
                tx, ty = def_line_x, _clamp(by * 0.22 + 115.0, 35.0, 260.0)
            elif i == 6:
                tx, ty = _clamp(bx - 280.0, -780.0, 160.0), _clamp(by * 0.35, -180.0, 180.0)
            elif i == 5:
                if bx > 680.0 and by > 90.0:
                    tx, ty = 985.0, -105.0
                else:
                    tx = _clamp(bx + 200.0, -240.0, 985.0)
                    ty = _clamp(-175.0 + by * 0.22, -320.0, -80.0)
            elif i == 7:
                if bx > 680.0 and by < -90.0:
                    tx, ty = 985.0, 105.0
                else:
                    tx = _clamp(bx + 200.0, -240.0, 985.0)
                    ty = _clamp(175.0 + by * 0.22, 80.0, 320.0)
            elif i == 8:
                if bx > 680.0 and by > 110.0:
                    tx, ty = 1065.0, -110.0
                elif bx > 680.0 and by < -110.0:
                    tx, ty = 890.0, -65.0
                else:
                    tx = _clamp(max(bx + 320.0, 140.0), -120.0, 1050.0)
                    ty = -395.0 if not ball_on_top else -245.0
            elif i == 10:
                if bx > 680.0 and by < -110.0:
                    tx, ty = 1065.0, 110.0
                elif bx > 680.0 and by > 110.0:
                    tx, ty = 890.0, 65.0
                else:
                    tx = _clamp(max(bx + 320.0, 140.0), -120.0, 1050.0)
                    ty = 395.0 if not ball_on_bot else 245.0
            else:
                tx = _clamp(max(bx + 360.0, 220.0), -40.0, 1080.0)
                ty = _clamp(by * 0.20, -95.0, 95.0)

            if i >= 5:
                tx = min(tx, our_line - 20.0)
        else:
            shift_y = by * 0.42
            deep_box = bx < -620.0
            if i == 1:
                if deep_box and by > 80.0:
                    # Weak-side FB tucks into box corridor!
                    tx, ty = max(def_line_x, -1040.0), _clamp(-175.0 + shift_y * 0.30, -240.0, -60.0)
                else:
                    tx, ty = def_line_x, _clamp(-320.0 + shift_y * 0.55, -ph + 65.0, -135.0)
            elif i == 2:
                tx, ty = def_line_x, _clamp(-105.0 + shift_y * 0.42, -210.0, -30.0)
            elif i == 3:
                tx, ty = def_line_x, _clamp(105.0 + shift_y * 0.42, 30.0, 210.0)
            elif i == 4:
                if deep_box and by < -80.0:
                    tx, ty = max(def_line_x, -1040.0), _clamp(175.0 + shift_y * 0.30, 60.0, 240.0)
                else:
                    tx, ty = def_line_x, _clamp(320.0 + shift_y * 0.55, 135.0, ph - 65.0)
            elif i == 6:
                if deep_box:
                    # Drop CDM into Zone 14 to block cutbacks & top-of-box shots
                    tx = _clamp(bx - 75.0, -1010.0, -680.0)
                    ty = _clamp(by * 0.45, -185.0, 185.0)
                else:
                    tx = _clamp(def_line_x + 210.0, -820.0, 260.0)
                    ty = _clamp(shift_y * 0.75, -240.0, 240.0)
            elif i == 5:
                tx = _clamp(def_line_x + 290.0, -760.0, 360.0)
                ty = _clamp(-190.0 + shift_y * 0.70, -380.0, -60.0)
            elif i == 7:
                tx = _clamp(def_line_x + 290.0, -760.0, 360.0)
                ty = _clamp(190.0 + shift_y * 0.70, 60.0, 380.0)
            elif i == 8:
                tx = _clamp(def_line_x + 390.0, -560.0, 520.0)
                ty = _clamp(-340.0 + shift_y * 0.50, -ph + 70.0, -120.0)
            elif i == 10:
                tx = _clamp(def_line_x + 390.0, -560.0, 520.0)
                ty = _clamp(340.0 + shift_y * 0.50, 120.0, ph - 70.0)
            else:
                tx = _clamp(def_line_x + 490.0, -360.0, 660.0)
                tx = min(tx, our_line - 20.0)
                ty = _clamp(by * 0.35, -160.0, 160.0)

        db = 26.0 if mp.stamina_ratio < 0.45 else 20.0
        recovery_sprint = (
            not in_possession
            and i in (1, 2, 3, 4, 6)
            and mp.x > def_line_x + 160.0
            and bx < mp.x - 80.0
            and mp.stamina_ratio > 0.30
        )
        counter_sprint = (
            in_possession
            and i in (8, 9, 10)
            and mp.stamina_ratio > 0.52
            and mp.x < our_line - 60.0
            and tx > mp.x + 120.0
        )
        inputs[i] = sdk.steer_to_point(
            mp.x, mp.y, mp.vx, mp.vy, tx, ty,
            deadband=db,
            sprint=(recovery_sprint or counter_sprint),
        )

    return inputs, curves


if __name__ == "__main__":
    sdk.run_bot(TEAM_NAME, ROSTER, step_fn, init_fn=init_fn, reset_fn=reset_fn)
