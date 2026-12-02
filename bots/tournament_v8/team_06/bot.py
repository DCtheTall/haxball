#!/usr/bin/env python3
"""Atletico Valdemar — Tournament v8 11v11 Outdoor Soccer Bot (`team_06`, v2).

Tactical Identity:
  - Dynamic 4-3-3 Juego de Posicion (morphing 3-2-5 in possession / 4-1-4-1 mid-block)
  - Synchronized Back-4 Flat Line & Offside Trap + Pressing Waves
  - Proactive Offside-Shoulder Positioning & Reactive Flag Avoidance
  - Unblockable Outdoor Set-Piece Playbook (Goal Kick Slot-0, Throw-In Triangles, Curved Corners, Free Kicks)
  - 9-Minute (32,400-tick) Stamina Periodization & Active-Rest Zones
"""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Sequence

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "sdk"))
import haxball_sdk as sdk

TEAM_NAME = "AtleticoValdemar"

# 11-player specialized roster (slots 0..10, 6 zero-sum weights each)
ROSTER: list[dict[str, float]] = [
    # 0: GK — Window 1 upgrade to 0.195 max compound dive burst + 7.20 cannon
    {"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -1.00, "regen": -0.84, "finesse": -1.00},
    # 1: LB — two-way flank endurance & crisp switches
    {"cruise": 0.40, "sprint": 0.10, "kick": 0.15, "stamina": -0.25, "regen": 0.25, "finesse": -0.65},
    # 2: LCB — recovery pace & clearances
    {"cruise": 0.60, "sprint": 0.50, "kick": 0.50, "stamina": -0.40, "regen": -0.30, "finesse": -0.90},
    # 3: RCB — recovery pace & clearances
    {"cruise": 0.60, "sprint": 0.50, "kick": 0.50, "stamina": -0.40, "regen": -0.30, "finesse": -0.90},
    # 4: RB — two-way flank endurance & crisp switches
    {"cruise": 0.40, "sprint": 0.10, "kick": 0.15, "stamina": -0.25, "regen": 0.25, "finesse": -0.65},
    # 5: LCM — half-space engine & Zone 14 passer/shooter
    {"cruise": 0.35, "sprint": 0.05, "kick": 0.30, "stamina": -0.50, "regen": 0.05, "finesse": -0.25},
    # 6: CDM — regista anchor, high cruise/kick/regen
    {"cruise": 0.40, "sprint": -0.50, "kick": 0.45, "stamina": -0.45, "regen": 0.30, "finesse": -0.20},
    # 7: RCM — half-space engine & Zone 14 passer/shooter
    {"cruise": 0.35, "sprint": 0.05, "kick": 0.30, "stamina": -0.50, "regen": 0.05, "finesse": -0.25},
    # 8: LW — Window 3 upgrade to inverted half-space cannon sniper (6.87 kick + 0.79 finesse)
    {"cruise": 0.45, "sprint": 0.25, "kick": 0.85, "stamina": -1.00, "regen": -0.95, "finesse": 0.40},
    # 9: ST — Window 2 balanced sniper upgrade (6.98 cannon + 0.825 finesse + retained sprint pace)
    {"cruise": 0.40, "sprint": 0.15, "kick": 0.90, "stamina": -1.00, "regen": -0.95, "finesse": 0.50},
    # 10: RW — inverted curve winger
    {"cruise": 0.55, "sprint": 0.45, "kick": 0.15, "stamina": -0.80, "regen": -0.70, "finesse": 0.35},
]

GK_SLOT = 0
LB_SLOT, LCB_SLOT, RCB_SLOT, RB_SLOT = 1, 2, 3, 4
LCM_SLOT, CDM_SLOT, RCM_SLOT = 5, 6, 7
LW_SLOT, ST_SLOT, RW_SLOT = 8, 9, 10
DEF_SLOTS = (LB_SLOT, LCB_SLOT, RCB_SLOT, RB_SLOT)

_PRED: sdk.BallPredictor | None = None


class MatchMemory:
    __slots__ = (
        "last_tick",
        "prev_bvx",
        "prev_bvy",
        "likely_offside",
        "no_offside_pending",
        "set_piece_ticks",
        "last_phase",
        "sp_taker_slot",
        "sp_blacklist_mask",
        "sp_best_dist",
        "sp_stall_ticks",
        "inputs",
        "curves",
        "home_x",
        "home_y",
    )

    def __init__(self) -> None:
        self.last_tick: int = -1
        self.prev_bvx: float = 0.0
        self.prev_bvy: float = 0.0
        self.likely_offside: list[bool] = [False] * 11
        self.no_offside_pending: bool = False
        self.set_piece_ticks: int = 0
        self.last_phase: int = sdk.PHASE_PLAYING
        self.sp_taker_slot: int = -1
        self.sp_blacklist_mask: int = 0
        self.sp_best_dist: float = 1e9
        self.sp_stall_ticks: int = 0
        self.inputs: list[int] = [0] * 11
        self.curves: list[int] = [0] * 11
        self.home_x: list[float] = [0.0] * 11
        self.home_y: list[float] = [0.0] * 11

    def reset(self) -> None:
        self.last_tick = -1
        self.prev_bvx = 0.0
        self.prev_bvy = 0.0
        for i in range(11):
            self.likely_offside[i] = False
            self.inputs[i] = 0
            self.curves[i] = 0
        self.no_offside_pending = False
        self.set_piece_ticks = 0
        self.last_phase = sdk.PHASE_PLAYING
        self.sp_taker_slot = -1
        self.sp_blacklist_mask = 0
        self.sp_best_dist = 1e9
        self.sp_stall_ticks = 0


_MEM_POOL: dict[int, MatchMemory] = {}


def init_fn(cfg: sdk.InitConfig) -> None:
    global _PRED
    _PRED = sdk.BallPredictor(cfg, max_ticks=72)
    _MEM_POOL.clear()


def reset_fn(match_ids: list[int], cfg: sdk.InitConfig) -> None:
    for mid in match_ids:
        mem = _MEM_POOL.get(mid)
        if mem is not None:
            mem.reset()


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _trace_soccer_shot(
    bx: float,
    by: float,
    vx: float,
    vy: float,
    omega: float,
    cfg: sdk.InitConfig,
    opp_players: Sequence[sdk.PlayerView],
    opp_gk_y: float,
    opp_gk_high: bool = False,
    *,
    stride: int = 3,
    max_ticks: int = 57,
) -> tuple[bool, float, int]:
    """OOB-aware fast Magnus shot tracer with time-aware GK dive check."""
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    r = sdk.BALL_RADIUS
    mouth_lim = gh - r - 6.0
    side_lim = ph + r * 0.5
    curve_on = cfg.curve_shots_enabled
    mag_c = cfg.magnus_coef * stride
    damp_s = sdk.BALL_DAMPING ** stride
    spin_damp_s = cfg.spin_damping ** stride

    x = bx
    y = by
    t = 0
    steps = max_ticks // stride
    w = omega if curve_on else 0.0

    for _ in range(steps):
        px, py = x, y
        if curve_on and w != 0.0:
            k = mag_c * w
            vx, vy = vx - k * vy, vy + k * vx
        x += vx * stride
        y += vy * stride
        t += stride

        if y < -side_lim or y > side_lim:
            return False, y, t

        # Check outfield defender blocks (skip static GK near goal line; handled at crossing)
        if pw - 420.0 < x < pw - 95.0:
            for op in opp_players:
                if op.x > pw - 95.0:
                    continue
                dx = op.x - x
                dy = op.y - y
                if dx * dx + dy * dy < 306.25:  # 17.5^2
                    return False, y, t

        if x >= pw + r * 0.5 and x > px:
            frac = (pw - px) / max(1e-6, x - px)
            cy = py + (y - py) * frac
            ct = max(1, t - stride + int(frac * stride))
            if -mouth_lim <= cy <= mouth_lim:
                # Can opponent GK reach cy in ct ticks? Curved shots & high GKs are vulnerable!
                curve_discount = 0.84 if abs(omega) >= 0.22 else 1.0
                high_discount = 0.85 if opp_gk_high else 1.0
                gk_reach = (18.0 + min(26, ct) * 0.72) * curve_discount * high_discount
                if abs(cy - opp_gk_y) < gk_reach:
                    return False, cy, ct
                return True, cy, ct
            return False, cy, t

        vx *= damp_s
        vy *= damp_s
        if curve_on and w != 0.0:
            w *= spin_damp_s
        if vx * vx + vy * vy < 0.09:
            break

    return False, y, t


def _compute_kick_vel_fast(
    px: float,
    py: float,
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    b_omega: float,
    p: sdk.PlayerView,
    tier: int,
    curve: int,
    cfg: sdk.InitConfig,
) -> tuple[float, float, float]:
    dx = bx - px
    dy = by - py
    dsq = dx * dx + dy * dy
    if dsq > 1e-12:
        inv_d = 1.0 / math.sqrt(dsq)
        nx = dx * inv_d
        ny = dy * inv_d
    else:
        nx, ny = 1.0, 0.0
    attrs = p.attributes
    base_kick = attrs.max_kick_strength if attrs is not None else sdk.KICK_STRENGTH
    tier_mult = cfg.kick_power_mults[tier]
    fatigue = sdk.MIN_FATIGUE_KICK_MULT + (1.0 - sdk.MIN_FATIGUE_KICK_MULT) * p.stamina_ratio
    mag = base_kick * tier_mult * fatigue
    nvx = bvx + nx * mag
    nvy = bvy + ny * mag
    if cfg.curve_shots_enabled:
        max_spin = attrs.max_spin_impulse if attrs is not None else sdk.BASE_MAX_SPIN_IMPULSE
        c_req = curve * 0.01
        nw = b_omega * cfg.kick_spin_carryover + c_req * max_spin
        if nw < -1.0:
            nw = -1.0
        elif nw > 1.0:
            nw = 1.0
    else:
        nw = 0.0
    return nvx, nvy, nw


def _find_best_pass_target(
    p: sdk.PlayerView,
    bx: float,
    by: float,
    dir_x: float,
    dir_y: float,
    offside_line: float,
    under_pressure: bool,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    *,
    require_align: bool = True,
) -> tuple[float, float, float, int]:
    """Find best progressive / switch-of-play pass target `(tx, ty, score, tier)`."""
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    mys = state.my_players
    opps = state.opp_players

    best_score = -1e9
    best_tx = min(pw - 80.0, bx + 280.0)
    best_ty = by * 0.5
    best_tier = sdk.KICK_TIER_MEDIUM
    min_align = 0.68 if under_pressure else 0.78

    for mate in mys:
        if mate.slot == p.slot:
            continue
        if mate.x > offside_line - 6.0:
            continue
        mdx = mate.x - bx
        mdy = mate.y - by
        mdist = math.hypot(mdx, mdy)
        if mdist < 65.0 or mdist > 900.0:
            continue
        if abs(mate.y) > ph - 32.0 or abs(mate.x) > pw - 32.0:
            continue

        lead_t = min(26.0, mdist / 7.5)
        tx = _clamp(mate.x + mate.vx * lead_t, -pw + 50.0, pw - 50.0)
        ty = _clamp(mate.y + mate.vy * lead_t, -ph + 50.0, ph - 50.0)
        ldx = tx - bx
        ldy = ty - by
        llen = math.hypot(ldx, ldy)
        if llen < 1e-4:
            continue
        ux, uy = ldx / llen, ldy / llen

        align = dir_x * ux + dir_y * uy
        if require_align and align < min_align:
            continue

        clr = sdk.lane_min_clearance(bx, by, tx, ty, opps, radius=20.0, pad=30.0)
        if clr < 2.0:
            continue

        cutback_ok = (bx > 820.0 and abs(by) > 160.0 and ((740.0 < tx < 1090.0 and abs(ty) < 185.0) or (by * ty < 0.0 and tx > 900.0)))
        x_gain = (tx - bx) * 0.22
        if not cutback_ok and x_gain < (-35.0 if under_pressure else -10.0):
            continue

        mate_space = 220.0
        for op in opps:
            d = math.hypot(op.x - tx, op.y - ty)
            if d < mate_space:
                mate_space = d
        if mate_space < 34.0 and x_gain < 20.0 and not cutback_ok:
            continue

        # Switch-of-play & cutback/far-post bonuses to unlock compact low blocks!
        switch_bonus = 24.0 if (abs(by) > 150.0 and by * ty < 0.0 and mate_space > 110.0) else 0.0
        cutback_bonus = 28.0 if cutback_ok else 0.0
        zone14_bonus = 18.0 if (tx > 650.0 and abs(ty) < 280.0) else 0.0
        sc = (align * 35.0 if require_align else 28.0) + x_gain + zone14_bonus + switch_bonus + cutback_bonus + min(clr, 85.0) * 0.35 + min(mate_space, 150.0) * 0.25
        if p.slot == GK_SLOT:
            sc += abs(ty) * 0.08
        if sc > best_score:
            best_score = sc
            best_tx, best_ty = tx, ty
            if llen < 230.0:
                best_tier = sdk.KICK_TIER_SOFT if llen < 130.0 else sdk.KICK_TIER_MEDIUM
            elif llen < 480.0:
                best_tier = sdk.KICK_TIER_MEDIUM if p.stamina < 0.32 else sdk.KICK_TIER_STANDARD
            else:
                best_tier = sdk.KICK_TIER_STANDARD if p.stamina < 0.42 else sdk.KICK_TIER_POWER

    return best_tx, best_ty, best_score, best_tier


def _choose_best_kick(
    p: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    offside_line: float,
    opp_gk_y: float,
    opp_gk_x: float,
    fast_mode: bool,
    allow_shot_trace: bool,
) -> tuple[int, int]:
    """Select optimal `(kick_bits, curve)` for player `p` within kick range."""
    b = state.ball
    px, py = p.x, p.y
    bx, by = b.x, b.y
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    opps = state.opp_players

    dx = bx - px
    dy = by - py
    d_len = math.hypot(dx, dy)
    if d_len < 1e-6:
        dir_x, dir_y = 1.0, 0.0
    else:
        dir_x, dir_y = dx / d_len, dy / d_len

    min_opp_d2 = 1e9
    for op in opps:
        odx = op.x - bx
        ody = op.y - by
        od2 = odx * odx + ody * ody
        if od2 < min_opp_d2:
            min_opp_d2 = od2
    under_pressure = min_opp_d2 < 80.0 * 80.0

    # 1. Emergency Defensive Clearance near own goal
    if px < -pw + 360.0 and abs(py) < gh + 180.0 and dir_x > 0.15:
        tier = sdk.KICK_TIER_POWER if p.stamina > 0.25 else sdk.KICK_TIER_STANDARD
        return sdk.make_input(sdk.INPUT_KICK, tier), 0

    # 2. Shooting Evaluation (from x > 220, using curve artillery!)
    if allow_shot_trace and bx > 220.0 and dir_x > 0.20:
        best_shot_score = -1e9
        best_tier = sdk.KICK_TIER_POWER
        best_curve = 0

        tiers = (sdk.KICK_TIER_POWER, sdk.KICK_TIER_STANDARD) if p.stamina > 0.28 else (sdk.KICK_TIER_STANDARD,)
        if fast_mode or not cfg.curve_shots_enabled or p.stamina <= 0.20:
            curves = (0,)
        elif bx > 580.0:
            curves = (0, -55, 55, -95, 95)
        else:
            curves = (0, -75, 75)

        for tr in tiers:
            for crv in curves:
                svx, svy, sw = _compute_kick_vel_fast(px, py, bx, by, b.vx, b.vy, b.omega, p, tr, crv, cfg)
                if svx <= 0.5:
                    continue
                hits, gy, ct = _trace_soccer_shot(
                    bx, by, svx, svy, sw, cfg, opps, opp_gk_y, opp_gk_x < pw - 50.0, stride=3, max_ticks=57
                )
                if hits:
                    gk_sep = abs(gy - opp_gk_y)
                    score = 100.0 + gk_sep * 0.70 - ct * 0.45 - (2.0 if crv != 0 else 0.0)
                    if score > best_shot_score:
                        best_shot_score = score
                        best_tier = tr
                        best_curve = crv

        if best_shot_score > 0.0:
            return sdk.make_input(sdk.INPUT_KICK, best_tier), best_curve

    # 2b. Box-crash / Zone-14 snap shot if cleanly inside goalposts
    if bx > pw - 360.0 and abs(by) < 300.0 and dir_x > 0.45:
        proj_y = by + dir_y * (pw - bx) / max(0.1, dir_x)
        if abs(proj_y) < gh - 16.0 and (under_pressure or bx > pw - 210.0 or abs(proj_y - opp_gk_y) > 55.0):
            tr = sdk.KICK_TIER_POWER if p.stamina > 0.25 else sdk.KICK_TIER_STANDARD
            crv = -80 if opp_gk_y < proj_y else 80
            return sdk.make_input(sdk.INPUT_KICK, tr), (crv if cfg.curve_shots_enabled and p.stamina > 0.20 else 0)

    # 3. Progressive Passing Evaluation
    _, _, best_pass_score, best_pass_tier = _find_best_pass_target(
        p, bx, by, dir_x, dir_y, offside_line, under_pressure, state, cfg, require_align=True
    )
    if best_pass_score > 34.0:
        return sdk.make_input(sdk.INPUT_KICK, best_pass_tier), 0

    # 4. Pressure Clearance / Forward Drive
    if under_pressure and dir_x > 0.20:
        future_y = by + dir_y * 300.0
        if abs(future_y) < ph - 20.0 or bx > 600.0:
            tr = sdk.KICK_TIER_STANDARD if p.stamina > 0.30 else sdk.KICK_TIER_MEDIUM
            return sdk.make_input(sdk.INPUT_KICK, tr), 0

    # 5. Open-Field Dribble Touch (soft tap ahead to accelerate breakaway; tighter check near opp box)
    if dir_x > 0.72 and abs(dir_y) < 0.55 and not under_pressure and bx < pw - 140.0 and abs(by) < ph - 75.0:
        tap_dist = 150.0 if bx > 680.0 else 220.0
        ahead_x = min(pw - 60.0, bx + dir_x * tap_dist)
        ahead_y = _clamp(by + dir_y * tap_dist, -ph + 60.0, ph - 60.0)
        req_clr = 24.0 if bx > 680.0 else 18.0
        if sdk.lane_min_clearance(bx, by, ahead_x, ahead_y, opps, radius=30.0, pad=32.0) > req_clr:
            if math.hypot(b.vx, b.vy) < 4.0 and p.stamina > 0.25:
                return sdk.make_input(sdk.INPUT_KICK, sdk.KICK_TIER_SOFT), 0

    return 0, 0


def _approach_behind_ball(
    p: sdk.PlayerView,
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    aim_ux: float,
    aim_uy: float,
    sprint: bool,
    cfg: sdk.InitConfig,
    *,
    offset: float = 26.2,
    arrive_radius: float = 1.5,
    avoid_collide: bool = False,
) -> int:
    """Steer behind `(bx, by)` along `-(aim_ux, aim_uy)` using smooth tangential orbit."""
    ox = cfg.pitch_half_width + 62.0
    oy = cfg.pitch_half_height + 62.0

    # Vector from ball to player (`u_cur`), desired radial vector behind ball (`-aim_u`)
    rx = p.x - bx
    ry = p.y - by
    dist = math.hypot(rx, ry)
    if dist > 1e-6:
        ux, uy = rx / dist, ry / dist
    else:
        ux, uy = -aim_ux, -aim_uy

    # Desired unit vector from ball to player is (-aim_ux, -aim_uy)
    dux, duy = -aim_ux, -aim_uy
    dot = ux * dux + uy * duy

    if avoid_collide and dot < 0.85 and dist < 54.0:
        # Step tangentially 38 deg along the 29-unit ring toward `(-aim_ux, -aim_uy)`
        cross = ux * duy - uy * dux
        sin_a = 0.6156614753 if cross >= 0.0 else -0.6156614753  # sin(+-38 deg)
        cos_a = 0.7880107536  # cos(38 deg)
        tx_u = ux * cos_a - uy * sin_a
        ty_u = ux * sin_a + uy * cos_a
        orbit_r = 29.5
        tx = _clamp(bx + tx_u * orbit_r, -ox, ox)
        ty = _clamp(by + ty_u * orbit_r, -oy, oy)
        return sdk.steer_to_point(
            p.x, p.y, p.vx, p.vy, tx, ty,
            tvx=bvx * 0.5, tvy=bvy * 0.5,
            arrive_radius=0.5,
            sprint=sprint,
        )

    tx = _clamp(bx - aim_ux * offset, -ox, ox)
    ty = _clamp(by - aim_uy * offset, -oy, oy)
    return sdk.steer_to_point(
        p.x, p.y, p.vx, p.vy, tx, ty,
        tvx=bvx * 0.5, tvy=bvy * 0.5,
        arrive_radius=arrive_radius,
        sprint=sprint,
    )


def _select_unblocked_taker(
    sx: float,
    sy: float,
    mys: Sequence[sdk.PlayerView],
    opps: Sequence[sdk.PlayerView],
    blacklist_mask: int,
) -> int:
    """Pick outfield taker (`1..10`) factoring in opponent barrier blockage!"""
    best_slot = 1
    best_cost = 1e9
    for p in mys:
        if p.slot == GK_SLOT:
            continue
        if (blacklist_mask & (1 << p.slot)) != 0:
            continue
        d = math.hypot(p.x - sx, p.y - sy)
        # Count opponents directly between `p` and `(sx, sy)` (barrier ring trap!)
        clr = sdk.lane_min_clearance(p.x, p.y, sx, sy, opps, radius=34.0, pad=45.0)
        block_pen = 0.0
        if clr < 6.0:
            # Heavy penalty so open teammate on opposite flank/side takes it immediately!
            block_pen = 750.0 + (6.0 - clr) * 20.0
        cost = d + block_pen
        if cost < best_cost:
            best_cost = cost
            best_slot = p.slot
    return best_slot


def _handle_our_set_piece(
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    mem: MatchMemory,
    offside_line: float,
) -> tuple[list[int], list[int]]:
    """Execute unblockable 11v11 outdoor set-piece routines."""
    inputs = mem.inputs
    curves = mem.curves
    for i in range(11):
        inputs[i] = 0
        curves[i] = 0

    kind = state.set_piece_kind
    sx = state.set_piece_spot_x
    sy = state.set_piece_spot_y
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    mys = state.my_players
    opps = state.opp_players
    mem.set_piece_ticks += 1

    # Select taker (only switch if physically stalled against barrier, never while making progress!)
    if kind == sdk.SET_PIECE_GOAL_KICK:
        taker_slot = GK_SLOT
    else:
        if mem.sp_taker_slot <= 0 or mem.set_piece_ticks == 1:
            mem.sp_blacklist_mask = 0
            mem.sp_taker_slot = _select_unblocked_taker(sx, sy, mys, opps, 0)
            ct = mys[mem.sp_taker_slot]
            mem.sp_best_dist = math.hypot(ct.x - sx, ct.y - sy)
            mem.sp_stall_ticks = 0
        else:
            cur_taker = mys[mem.sp_taker_slot]
            cur_d = math.hypot(cur_taker.x - sx, cur_taker.y - sy)
            if cur_d < mem.sp_best_dist - 0.5 or cur_d <= 48.0:
                if cur_d < mem.sp_best_dist:
                    mem.sp_best_dist = cur_d
                mem.sp_stall_ticks = 0
            else:
                mem.sp_stall_ticks += 1
            if mem.sp_stall_ticks > 38 and cur_d > 55.0:
                mem.sp_blacklist_mask |= (1 << mem.sp_taker_slot)
                if mem.sp_blacklist_mask == 0b11111111110:
                    mem.sp_blacklist_mask = 0
                mem.sp_taker_slot = _select_unblocked_taker(sx, sy, mys, opps, mem.sp_blacklist_mask)
                ct = mys[mem.sp_taker_slot]
                mem.sp_best_dist = math.hypot(ct.x - sx, ct.y - sy)
                mem.sp_stall_ticks = 0
        taker_slot = mem.sp_taker_slot

    taker = mys[taker_slot]

    aim_tx, aim_ty = 0.0, 0.0
    kick_tier = sdk.KICK_TIER_STANDARD
    kick_curve = 0

    if kind == sdk.SET_PIECE_GOAL_KICK:
        best_sc = -1e9
        aim_tx, aim_ty = -620.0, -340.0 if sy < 0.0 else 340.0
        for s in (LB_SLOT, RB_SLOT, LCB_SLOT, RCB_SLOT, CDM_SLOT, LCM_SLOT, RCM_SLOT):
            mp = mys[s]
            clr = sdk.lane_min_clearance(sx, sy, mp.x, mp.y, opps, radius=28.0, pad=40.0)
            if clr < 12.0:
                continue
            sc = clr * 0.5 + (mp.x - sx) * 0.18 + abs(mp.y) * 0.06
            if sc > best_sc:
                best_sc = sc
                aim_tx, aim_ty = mp.x, mp.y
        dist = math.hypot(aim_tx - sx, aim_ty - sy)
        kick_tier = sdk.KICK_TIER_POWER if dist > 460.0 else (sdk.KICK_TIER_STANDARD if dist > 260.0 else sdk.KICK_TIER_MEDIUM)

    elif kind == sdk.SET_PIECE_CORNER_KICK:
        side_y = -1.0 if sy < 0.0 else 1.0
        aim_tx = pw - 115.0
        aim_ty = -side_y * 20.0
        kick_tier = sdk.KICK_TIER_POWER if taker.stamina > 0.35 else sdk.KICK_TIER_STANDARD
        kick_curve = -85 if sy < 0.0 else 85

    elif kind == sdk.SET_PIECE_THROW_IN:
        best_sc = -1e9
        inward_y = 260.0 if sy < 0.0 else -260.0
        aim_tx = _clamp(sx + 220.0, -pw + 120.0, pw - 120.0)
        aim_ty = sy + inward_y
        for mp in mys:
            if mp.slot == taker_slot or mp.slot == GK_SLOT:
                continue
            d = math.hypot(mp.x - sx, mp.y - sy)
            if d < 100.0 or d > 720.0:
                continue
            if abs(mp.y) > ph - 125.0:
                continue
            clr = sdk.lane_min_clearance(sx, sy, mp.x, mp.y, opps, radius=24.0, pad=35.0)
            if clr < 6.0:
                continue
            sc = clr * 0.4 + (mp.x - sx) * 0.28 + (300.0 - abs(d - 280.0)) * 0.1
            if sc > best_sc:
                best_sc = sc
                aim_tx, aim_ty = mp.x, mp.y
        aim_ty = _clamp(aim_ty, -ph + 125.0, ph - 125.0)
        dist = math.hypot(aim_tx - sx, aim_ty - sy)
        kick_tier = sdk.KICK_TIER_STANDARD if dist > 360.0 else sdk.KICK_TIER_MEDIUM

    else:  # SET_PIECE_OFFSIDE_FREE_KICK (OFFSIDE APPLIES!)
        best_sc = -1e9
        aim_tx = _clamp(sx + 280.0, -pw + 100.0, pw - 100.0)
        aim_ty = 0.0 if abs(sy) > 250.0 else sy * 0.5
        for mp in mys:
            if mp.slot == taker_slot or mp.x > offside_line - 12.0:
                continue
            d = math.hypot(mp.x - sx, mp.y - sy)
            if d < 120.0 or d > 750.0:
                continue
            clr = sdk.lane_min_clearance(sx, sy, mp.x, mp.y, opps, radius=24.0, pad=35.0)
            if clr > 6.0:
                sc = clr * 0.4 + (mp.x - sx) * 0.2
                if sc > best_sc:
                    best_sc = sc
                    aim_tx, aim_ty = mp.x, mp.y
        if sx > 620.0:
            aim_tx, aim_ty = pw, (-55.0 if sy > 0 else 55.0)
            kick_tier = sdk.KICK_TIER_POWER
            kick_curve = 65 if sy > 0 else -65
        else:
            dist = math.hypot(aim_tx - sx, aim_ty - sy)
            kick_tier = sdk.KICK_TIER_STANDARD if dist > 380.0 else sdk.KICK_TIER_MEDIUM

    adx = aim_tx - sx
    ady = aim_ty - sy
    alen = max(1e-6, math.hypot(adx, ady))
    aux, ady_u = adx / alen, ady / alen

    dx_b = sx - taker.x
    dy_b = sy - taker.y
    dist_b = math.hypot(dx_b, dy_b)
    dot_aim = (dx_b * aux + dy_b * ady_u) / max(1e-6, dist_b)

    can_k = sdk.can_kick(taker.x, taker.y, sx, sy, kick_cooldown=taker.kick_cooldown)
    timeout_kick = mem.set_piece_ticks > 60 and (kind != sdk.SET_PIECE_THROW_IN or dot_aim >= 0.45)
    aligned = dot_aim >= 0.85 or (kind == sdk.SET_PIECE_GOAL_KICK and dot_aim >= 0.72)

    if can_k and (aligned or timeout_kick):
        inputs[taker_slot] = sdk.make_input(sdk.INPUT_KICK, kick_tier)
        curves[taker_slot] = kick_curve
    elif timeout_kick and dist_b <= 42.0:
        # Failsafe: step directly into kick range and clear inward if stuck
        inputs[taker_slot] = sdk.steer_to_point(
            taker.x, taker.y, taker.vx, taker.vy, sx, sy, arrive_radius=0.5, sprint=False
        )
    elif dist_b > 80.0 and sdk.lane_min_clearance(taker.x, taker.y, sx, sy, opps, radius=26.0, pad=35.0) < 4.0:
        # Bypass opponent barrier ring by steering outside sideline/around barrier!
        if kind == sdk.SET_PIECE_THROW_IN:
            out_y = (ph + 48.0) if sy > 0.0 else (-ph - 48.0)
            # Go outward first, then slide along outer track to sx!
            wp_x = sx if abs(taker.y) > ph + 20.0 else taker.x + (40.0 if sx > taker.x else -40.0)
            inputs[taker_slot] = sdk.steer_to_point(
                taker.x, taker.y, taker.vx, taker.vy, wp_x, out_y,
                sprint=(taker.stamina > 0.30),
            )
        else:
            # Perpendicular detour around opponent wall
            perp_x = -dy_b / max(1e-6, dist_b)
            perp_y = dx_b / max(1e-6, dist_b)
            wp_x = _clamp(taker.x + dx_b * 0.4 + perp_x * 160.0, -pw - 50.0, pw + 50.0)
            wp_y = _clamp(taker.y + dy_b * 0.4 + perp_y * 160.0, -ph - 50.0, ph + 50.0)
            inputs[taker_slot] = sdk.steer_to_point(
                taker.x, taker.y, taker.vx, taker.vy, wp_x, wp_y,
                sprint=(taker.stamina > 0.30),
            )
    else:
        # Approach cleanly to offset=26.0 (safely inside 29.0 kick range!)
        inputs[taker_slot] = _approach_behind_ball(
            taker, sx, sy, 0.0, 0.0, aux, ady_u,
            sprint=(dist_b > 55.0 and taker.stamina > 0.15),
            cfg=cfg,
            offset=26.0,
            arrive_radius=1.0,
            avoid_collide=True,
        )

    # Support teammates move into clean set-piece structure
    for p in mys:
        s = p.slot
        if s == taker_slot:
            continue
        if kind == sdk.SET_PIECE_GOAL_KICK:
            targets = {
                LCB_SLOT: (-920.0, -240.0),
                RCB_SLOT: (-920.0, 240.0),
                LB_SLOT: (-640.0, -470.0),
                RB_SLOT: (-640.0, 470.0),
                CDM_SLOT: (-740.0, 0.0),
                LCM_SLOT: (-440.0, -250.0),
                RCM_SLOT: (-440.0, 250.0),
                LW_SLOT: (-40.0, -450.0),
                ST_SLOT: (60.0, 0.0),
                RW_SLOT: (-40.0, 450.0),
            }
            tx, ty = targets.get(s, (p.x, p.y))
        elif kind == sdk.SET_PIECE_CORNER_KICK:
            side_y = -1.0 if sy < 0.0 else 1.0
            targets = {
                GK_SLOT: (-pw + 45.0, 0.0),
                LCB_SLOT: (200.0, -140.0),
                RCB_SLOT: (pw - 135.0, -side_y * 45.0),
                LB_SLOT: (360.0, -260.0),
                RB_SLOT: (360.0, 260.0),
                CDM_SLOT: (pw - 360.0, 0.0),
                LCM_SLOT: (pw - 220.0, -140.0),
                RCM_SLOT: (pw - 220.0, 140.0),
                LW_SLOT: (pw - 110.0, side_y * 95.0),
                ST_SLOT: (pw - 120.0, 0.0),
                RW_SLOT: (pw - 115.0, -side_y * 95.0),
            }
            tx, ty = targets.get(s, (p.x, p.y))
        elif kind == sdk.SET_PIECE_THROW_IN:
            in_y = 1.0 if sy < 0.0 else -1.0
            if s == GK_SLOT:
                tx, ty = (-pw + 45.0, _clamp(sy * 0.15, -80.0, 80.0))
            elif s in (LCB_SLOT, RCB_SLOT):
                tx, ty = (_clamp(sx - 280.0, -pw + 180.0, 300.0), -140.0 if s == LCB_SLOT else 140.0)
            elif s == CDM_SLOT:
                tx, ty = (_clamp(sx - 90.0, -pw + 260.0, pw - 260.0), sy + in_y * 210.0)
            elif s in (LCM_SLOT, RCM_SLOT):
                tx, ty = (_clamp(sx + 130.0, -pw + 260.0, pw - 200.0), sy + in_y * (180.0 if s == LCM_SLOT else 340.0))
            elif s in (LW_SLOT, RW_SLOT):
                tx, ty = (_clamp(sx + 320.0, -pw + 300.0, pw - 110.0), sy + in_y * (90.0 if (sy < 0) == (s == LW_SLOT) else 520.0))
            elif s == ST_SLOT:
                tx, ty = (_clamp(sx + 380.0, -pw + 350.0, pw - 130.0), sy + in_y * 220.0)
            else:
                tx, ty = (_clamp(sx - 180.0, -pw + 200.0, pw - 250.0), sy + in_y * 280.0)
        else:
            if s == GK_SLOT:
                tx, ty = (-pw + 45.0, 0.0)
            elif s in DEF_SLOTS:
                idx = DEF_SLOTS.index(s)
                tx = _clamp(sx - 280.0, -pw + 160.0, 120.0)
                ty = (-400.0, -140.0, 140.0, 400.0)[idx]
            else:
                tx = min(sx - 35.0, offside_line - 30.0)
                tx = max(-pw + 200.0, tx)
                ty = (-300.0, 0.0, 300.0, -150.0, 150.0, 0.0)[min(5, s - 5)]

        tx = _clamp(tx, -pw + 30.0, pw - 30.0)
        ty = _clamp(ty, -ph + 30.0, ph - 30.0)
        inputs[s] = sdk.steer_to_point(
            p.x, p.y, p.vx, p.vy, tx, ty,
            deadband=22.0,
            sprint=False,
        )

    return inputs, curves


def _update_offside_memory(state: sdk.CanonicalState, mem: MatchMemory) -> None:
    b = state.ball
    if state.is_our_set_piece or state.is_opp_set_piece:
        mem.no_offside_pending = state.set_piece_kind in (
            sdk.SET_PIECE_THROW_IN, sdk.SET_PIECE_CORNER_KICK, sdk.SET_PIECE_GOAL_KICK
        )
        for i in range(11):
            mem.likely_offside[i] = False
        mem.prev_bvx = b.vx
        mem.prev_bvy = b.vy
        return

    if not state.is_playing:
        for i in range(11):
            mem.likely_offside[i] = False
        mem.no_offside_pending = False
        mem.prev_bvx = b.vx
        mem.prev_bvy = b.vy
        return

    dv = math.hypot(b.vx - mem.prev_bvx * sdk.BALL_DAMPING, b.vy - mem.prev_bvy * sdk.BALL_DAMPING)
    mem.prev_bvx = b.vx
    mem.prev_bvy = b.vy

    if dv > 0.75:
        best_d2 = 1e9
        touch_is_mine = False
        touch_slot = -1
        for p in state.all_players:
            d2 = (p.x - b.x) ** 2 + (p.y - b.y) ** 2
            if d2 < best_d2:
                best_d2 = d2
                touch_is_mine = p.is_mine
                touch_slot = p.slot

        if best_d2 < 45.0 * 45.0:
            if not touch_is_mine:
                for i in range(11):
                    mem.likely_offside[i] = False
                mem.no_offside_pending = False
            else:
                if mem.no_offside_pending:
                    mem.no_offside_pending = False
                    for i in range(11):
                        mem.likely_offside[i] = False
                elif not mem.likely_offside[touch_slot]:
                    max1 = -1e9
                    max2 = -1e9
                    for op in state.opp_players:
                        if op.x >= max1:
                            max2 = max1
                            max1 = op.x
                        elif op.x > max2:
                            max2 = op.x
                    off_line = max(0.0, b.x, max2 if len(state.opp_players) >= 2 else max1)
                    for mp in state.my_players:
                        mem.likely_offside[mp.slot] = (mp.slot != touch_slot and mp.x > off_line - 2.0)


def step_fn(state: sdk.CanonicalState, cfg: sdk.InitConfig):
    mem = _MEM_POOL.get(state.match_id)
    if mem is None:
        mem = MatchMemory()
        _MEM_POOL[state.match_id] = mem

    inputs = mem.inputs
    curves = mem.curves

    if state.is_goal_scored or state.is_finished:
        for i in range(11):
            inputs[i] = 0
            curves[i] = 0
        mem.set_piece_ticks = 0
        mem.sp_taker_slot = -1
        return inputs, curves

    _update_offside_memory(state, mem)

    if state.phase != mem.last_phase:
        mem.set_piece_ticks = 0
        mem.sp_taker_slot = -1
        mem.sp_blacklist_mask = 0
        mem.last_phase = state.phase

    b = state.ball
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    gh = cfg.goal_half_height
    mys = state.my_players
    opps = state.opp_players

    # Compute opponent's 2nd-last defender X & opp GK Y once per tick
    opp_max1 = -1e9
    opp_max2 = -1e9
    opp_gk_y = 0.0
    for op in opps:
        ox = op.x
        if ox >= opp_max1:
            opp_max2 = opp_max1
            opp_max1 = ox
            opp_gk_y = op.y
        elif ox > opp_max2:
            opp_max2 = ox
    our_offside_line = max(0.0, b.x, opp_max2 if len(opps) >= 2 else opp_max1)

    if state.is_our_set_piece:
        return _handle_our_set_piece(state, cfg, mem, our_offside_line)

    mem.set_piece_ticks = 0
    fast_mode = cfg.batch_elapsed_ms() > 3.0

    if state.is_opp_kickoff:
        for i in range(11):
            inputs[i] = 0
            curves[i] = 0
        return inputs, curves

    if state.is_our_kickoff:
        for i in range(11):
            inputs[i] = 0
            curves[i] = 0
        st = mys[ST_SLOT]
        cdm = mys[CDM_SLOT]
        adx = cdm.x - b.x
        ady = cdm.y - b.y
        alen = max(1e-6, math.hypot(adx, ady))
        aux, auy = adx / alen, ady / alen
        if sdk.can_kick(st.x, st.y, b.x, b.y, kick_cooldown=st.kick_cooldown):
            dx = b.x - st.x
            dy = b.y - st.y
            dot = (dx * aux + dy * auy) / max(1e-6, math.hypot(dx, dy))
            if dot > 0.72:
                inputs[ST_SLOT] = sdk.make_input(sdk.INPUT_KICK, sdk.KICK_TIER_MEDIUM)
            else:
                inputs[ST_SLOT] = _approach_behind_ball(
                    st, b.x, b.y, 0.0, 0.0, aux, auy, False, cfg, offset=26.2, arrive_radius=1.0, avoid_collide=True
                )
        else:
            inputs[ST_SLOT] = _approach_behind_ball(
                st, b.x, b.y, 0.0, 0.0, aux, auy, False, cfg, offset=26.2, arrive_radius=1.0, avoid_collide=True
            )
        return inputs, curves

    # --- Ball Trajectory Prediction (1x per match, adaptive ticks) ---
    pred = _PRED
    assert pred is not None
    pred_ticks = 68 if (b.x < -350.0 and b.vx < -0.8) else 42
    n_pred = pred.predict(b.x, b.y, b.vx, b.vy, b.omega, ticks=pred_ticks, stop_on_goal=False)
    xs = pred.xs
    ys = pred.ys

    my_best_d2 = 1e18
    opp_best_d2 = 1e18
    bx_cur, by_cur = b.x, b.y
    for p in mys:
        if mem.likely_offside[p.slot]:
            continue
        dx = p.x - bx_cur
        dy = p.y - by_cur
        d2 = dx * dx + dy * dy
        if d2 < my_best_d2:
            my_best_d2 = d2
    for op in opps:
        dx = op.x - bx_cur
        dy = op.y - by_cur
        d2 = dx * dx + dy * dy
        if d2 < opp_best_d2:
            opp_best_d2 = d2

    my_best_d = math.sqrt(my_best_d2)
    opp_best_d = math.sqrt(opp_best_d2)
    we_have_control = my_best_d < opp_best_d + 35.0

    # Zero-alloc top-3 candidate filter (no list sort allocations!)
    bx16 = xs[min(16, n_pred)]
    by16 = ys[min(16, n_pred)]
    c1_s, c1_d = -1, 1e18
    c2_s, c2_d = -1, 1e18
    c3_s, c3_d = -1, 1e18
    for p in mys:
        s = p.slot
        if s == GK_SLOT or mem.likely_offside[s]:
            continue
        d2 = (p.x - bx16) ** 2 + (p.y - by16) ** 2
        if s in (LCB_SLOT, RCB_SLOT) and b.x > 150.0:
            d2 += 78400.0
        if d2 < c1_d:
            c3_s, c3_d = c2_s, c2_d
            c2_s, c2_d = c1_s, c1_d
            c1_s, c1_d = s, d2
        elif d2 < c2_d:
            c3_s, c3_d = c2_s, c2_d
            c2_s, c2_d = s, d2
        elif d2 < c3_d:
            c3_s, c3_d = s, d2

    best1_slot, best1_tti, best1_ix, best1_iy = -1, 999, b.x, b.y
    best2_slot, best2_tti = -1, 999
    for s in (c1_s, c2_s, c3_s):
        if s < 0:
            continue
        p = mys[s]
        acc = p.effective_accel(sprinting=(p.stamina > 0.25))
        hit = sdk.time_to_intercept_traj(p.x, p.y, p.vx, p.vy, xs, ys, n_pred, accel=acc, step=3)
        if hit is not None:
            t_val, ix, iy = hit[0], hit[1], hit[2]
        else:
            t_val = 120 + int(math.hypot(p.x - xs[n_pred], p.y - ys[n_pred]) * 0.25)
            ix, iy = xs[min(24, n_pred)], ys[min(24, n_pred)]
        if t_val < best1_tti:
            best2_tti = best1_tti
            best2_slot = best1_slot
            best1_tti = t_val
            best1_slot = s
            best1_ix, best1_iy = ix, iy
        elif t_val < best2_tti:
            best2_tti = t_val
            best2_slot = s

    # --- Dynamic 4-3-3 / 3-2-5 / 4-1-4-1 Home Coordinates ---
    hx = mem.home_x
    hy = mem.home_y

    if we_have_control:
        def_line_x = _clamp(b.x - 360.0, -860.0, 40.0)
    else:
        # High-press trigger when opp builds slowly in their own half (sideline or square/back pass)
        high_press_trig = (b.x > 100.0 and (abs(b.y) > 260.0 or b.vx <= 0.6))
        if high_press_trig:
            raw_line = b.x - 210.0
        else:
            raw_line = b.x - 220.0 if b.x > 0.0 else b.x - 150.0
        if b.vx < -2.5 and b.x < 100.0:
            raw_line -= 140.0
        def_line_x = _clamp(raw_line, -960.0, -55.0)

    hx[LCB_SLOT] = def_line_x
    hy[LCB_SLOT] = _clamp(-175.0 + b.y * 0.16, -290.0, -70.0)
    hx[RCB_SLOT] = def_line_x
    hy[RCB_SLOT] = _clamp(175.0 + b.y * 0.16, 70.0, 290.0)

    # Weak-side CB goal-mouth cutback guard when opponent attacks wide deep in our box
    if not we_have_control and b.x < -720.0 and abs(b.y) > 100.0:
        if b.y < 0.0:
            hx[RCB_SLOT] = -pw + 115.0
            hy[RCB_SLOT] = 42.0
        else:
            hx[LCB_SLOT] = -pw + 115.0
            hy[LCB_SLOT] = -42.0

    if we_have_control:
        if b.y < 0.0:
            hx[LB_SLOT] = _clamp(def_line_x + 260.0, -700.0, 480.0)
            hy[LB_SLOT] = -480.0
            hx[RB_SLOT] = def_line_x + 30.0
            hy[RB_SLOT] = 330.0
        else:
            hx[RB_SLOT] = _clamp(def_line_x + 260.0, -700.0, 480.0)
            hy[RB_SLOT] = 480.0
            hx[LB_SLOT] = def_line_x + 30.0
            hy[LB_SLOT] = -330.0
    else:
        hx[LB_SLOT] = def_line_x
        hy[LB_SLOT] = _clamp(-410.0 + b.y * 0.18, -520.0, -240.0)
        hx[RB_SLOT] = def_line_x
        hy[RB_SLOT] = _clamp(410.0 + b.y * 0.18, 240.0, 520.0)

    mid_base_x = _clamp(def_line_x + 310.0, -740.0, 520.0)
    hx[CDM_SLOT] = _clamp(def_line_x + 200.0, -800.0, 320.0)
    hy[CDM_SLOT] = _clamp(b.y * 0.25, -160.0, 160.0)

    if we_have_control:
        if b.y < 0.0:
            hx[LCM_SLOT] = _clamp(b.x + 120.0, -400.0, 820.0)
            hy[LCM_SLOT] = -210.0
            hx[RCM_SLOT] = mid_base_x
            hy[RCM_SLOT] = 190.0
        else:
            hx[RCM_SLOT] = _clamp(b.x + 120.0, -400.0, 820.0)
            hy[RCM_SLOT] = 210.0
            hx[LCM_SLOT] = mid_base_x
            hy[LCM_SLOT] = -190.0
    else:
        hx[LCM_SLOT] = mid_base_x
        hy[LCM_SLOT] = _clamp(-230.0 + b.y * 0.22, -360.0, -90.0)
        hx[RCM_SLOT] = mid_base_x
        hy[RCM_SLOT] = _clamp(230.0 + b.y * 0.22, 90.0, 360.0)

    max_onside_x = our_offside_line - 20.0
    att_x = _clamp(b.x + 340.0, -60.0, min(pw - 105.0, max_onside_x))
    if we_have_control and att_x < 140.0:
        att_x = min(max_onside_x, 140.0)
    if not we_have_control and b.x < -150.0:
        att_x = min(max_onside_x, _clamp(def_line_x + 560.0, -280.0, 160.0))

    hx[ST_SLOT] = min(max_onside_x, _clamp(att_x + 90.0, -80.0, pw - 90.0))
    hy[ST_SLOT] = _clamp(b.y * 0.20, -140.0, 140.0)

    wing_y = 460.0 if b.x < 550.0 else 230.0
    hx[LW_SLOT] = min(max_onside_x, att_x)
    hy[LW_SLOT] = -wing_y if b.y >= 0.0 else -min(470.0, wing_y + 40.0)
    hx[RW_SLOT] = min(max_onside_x, att_x)
    hy[RW_SLOT] = wing_y if b.y <= 0.0 else min(470.0, wing_y + 40.0)

    # Half-space cutback & far-post overload when attacking down a wing in final third
    if we_have_control and b.x > 650.0 and abs(b.y) > 180.0:
        side_s = 1.0 if b.y > 0.0 else -1.0
        hx[ST_SLOT] = min(max_onside_x, pw - 115.0)
        hy[ST_SLOT] = side_s * 55.0
        if side_s > 0.0:
            # Ball on bottom wing -> LW makes blind-side far-post run!
            hx[LW_SLOT] = min(max_onside_x, pw - 115.0)
            hy[LW_SLOT] = -115.0
            hx[RCM_SLOT] = min(max_onside_x, _clamp(b.x - 165.0, 500.0, pw - 190.0))
            hy[RCM_SLOT] = 115.0
        else:
            # Ball on top wing -> RW makes blind-side far-post run!
            hx[RW_SLOT] = min(max_onside_x, pw - 115.0)
            hy[RW_SLOT] = 115.0
            hx[LCM_SLOT] = min(max_onside_x, _clamp(b.x - 165.0, 500.0, pw - 190.0))
            hy[LCM_SLOT] = -115.0

    if state.is_opp_set_piece:
        sx, sy = state.set_piece_spot_x, state.set_piece_spot_y
        for s in range(1, 11):
            dx = hx[s] - sx
            dy = hy[s] - sy
            d = math.hypot(dx, dy)
            if d < 185.0:
                if d > 1e-4:
                    hx[s] = _clamp(sx + dx / d * 195.0, -pw + 30.0, pw - 30.0)
                    hy[s] = _clamp(sy + dy / d * 195.0, -ph + 30.0, ph - 30.0)
                else:
                    hx[s] = _clamp(sx - 195.0, -pw + 30.0, pw - 30.0)

    # --- 1. Sweeper-Keeper (`slot 0`) ---
    gk = mys[GK_SLOT]
    inputs[GK_SLOT] = 0
    curves[GK_SLOT] = 0

    shot_danger = False
    save_y = 0.0
    save_tick = 99
    if b.vx < -1.8 or (b.x < -pw + 180.0 and b.vx < -0.5):
        for t in range(1, n_pred + 1):
            if xs[t] <= -pw + 30.0:
                if abs(ys[t]) <= gh + 22.0:
                    shot_danger = True
                    save_y = _clamp(ys[t], -gh + 14.0, gh - 14.0)
                    save_tick = t
                break

    gk_dist_ball = math.hypot(b.x - gk.x, b.y - gk.y)
    gk_sweep = (
        not state.is_opp_set_piece
        and not shot_danger
        and b.x < -pw + 150.0
        and abs(b.y) < gh + 20.0
        and gk_dist_ball < my_best_d
        and gk_dist_ball + 32.0 < opp_best_d
    )

    if shot_danger:
        gk_tx = _clamp(-pw + 22.0, -pw + 18.0, -pw + 42.0)
        inputs[GK_SLOT] = sdk.steer_to_point(
            gk.x, gk.y, gk.vx, gk.vy, gk_tx, save_y,
            sprint=(save_tick < 36 and gk.stamina > 0.10),
            arrive_radius=2.0,
            deadband=4.0,
        )
    elif gk_sweep:
        gk_tx = xs[min(6, n_pred)]
        gk_ty = ys[min(6, n_pred)]
        inputs[GK_SLOT] = _approach_behind_ball(
            gk, gk_tx, gk_ty, b.vx, b.vy, 1.0, 0.0,
            sprint=(gk_dist_ball > 55.0 and gk.stamina > 0.25),
            cfg=cfg,
            offset=22.0,
        )
    else:
        if we_have_control and b.x > -200.0:
            gk_home_x = _clamp(-pw + 170.0 + (b.x + 200.0) * 0.12, -pw + 150.0, -pw + 290.0)
        else:
            # Drop tighter toward goal line against long-range curved shooters
            gk_home_x = _clamp(-pw + 22.0 + max(0.0, b.x + pw) * 0.032, -pw + 20.0, -pw + 68.0)
        # Cap lateral shading when ball is wide outside 6-yard box so square cutbacks don't catch GK hugging post!
        max_gy = 82.0 if (b.x > -pw + 180.0 and abs(b.y) > 130.0) else (gh - 18.0)
        y_scale = _clamp(420.0 / max(150.0, b.x + pw), 0.25, 0.72)
        gk_home_y = _clamp(b.y * y_scale, -max_gy, max_gy)
        inputs[GK_SLOT] = sdk.steer_to_point(
            gk.x, gk.y, gk.vx, gk.vy, gk_home_x, gk_home_y,
            deadband=10.0,
            sprint=False,
        )

    if not state.is_opp_set_piece and sdk.can_kick(gk.x, gk.y, b.x, b.y, kick_cooldown=gk.kick_cooldown):
        k_bits, k_crv = _choose_best_kick(gk, state, cfg, our_offside_line, opp_gk_y, opp_max1, fast_mode, False)
        if k_bits:
            inputs[GK_SLOT] |= k_bits
            curves[GK_SLOT] = k_crv
        elif b.x - gk.x > 0.0:
            for op in opps:
                if (op.x - b.x) ** 2 + (op.y - b.y) ** 2 < 95.0 * 95.0:
                    inputs[GK_SLOT] |= sdk.make_input(sdk.INPUT_KICK, sdk.KICK_TIER_POWER)
                    break

    # --- 2. Outfield Players (`slots 1..10`) ---
    shot_traced_this_tick = False
    for s in range(1, 11):
        p = mys[s]
        inputs[s] = 0
        curves[s] = 0

        if mem.likely_offside[s]:
            d_b = math.hypot(p.x - b.x, p.y - b.y)
            if d_b < 55.0:
                away_x = p.x + (p.x - b.x) * 2.0 - 40.0
                away_y = p.y + (p.y - b.y) * 2.0
                inputs[s] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, away_x, away_y, sprint=False)
            else:
                inputs[s] = sdk.steer_to_point(
                    p.x, p.y, p.vx, p.vy, min(hx[s], our_offside_line - 35.0), hy[s], deadband=20.0, sprint=False
                )
            continue

        if s == best1_slot and not state.is_opp_set_piece:
            d_to_b = math.hypot(b.x - p.x, b.y - p.y)
            # Dynamically align behind intended pass or shot when near the ball!
            if best1_ix > 520.0:
                # Choose far corner vs near corner (always strictly inside goalposts +-96!)
                cand_gy = -96.0 if opp_gk_y > 0.0 else 96.0
                if abs(best1_iy) > 160.0 and sdk.lane_min_clearance(best1_ix, best1_iy, pw, cand_gy, opps, radius=18.0, pad=30.0) < 0.0:
                    cand_gy = -cand_gy
                aim_x, aim_y = pw, cand_gy
            elif best1_ix > 420.0:
                target_gy = -102.0 if opp_gk_y > 0.0 else 102.0
                aim_x, aim_y = pw, target_gy
            elif we_have_control and not fast_mode and d_to_b < 140.0:
                ptx, pty, psc, _ = _find_best_pass_target(
                    p, best1_ix, best1_iy, 1.0, 0.0, our_offside_line, False, state, cfg, require_align=False
                )
                if psc > 32.0:
                    aim_x, aim_y = ptx, pty
                else:
                    aim_x = min(pw - 100.0, best1_ix + 360.0)
                    aim_y = _clamp(best1_iy * 0.65, -ph + 150.0, ph - 150.0)
            else:
                aim_x = min(pw - 100.0, best1_ix + 360.0)
                aim_y = _clamp(best1_iy * 0.65, -ph + 150.0, ph - 150.0)

            adx = aim_x - best1_ix
            ady = aim_y - best1_iy
            alen = max(1e-6, math.hypot(adx, ady))
            aux, auy = adx / alen, ady / alen

            need_sprint = (
                p.stamina > 0.22
                and (
                    (d_to_b > 75.0 and not we_have_control)
                    or (d_to_b > 95.0 and best1_ix > 280.0)
                    or (b.x < -400.0 and not we_have_control and p.stamina > 0.12)
                )
            )
            inputs[s] = _approach_behind_ball(
                p, best1_ix, best1_iy, b.vx, b.vy, aux, auy,
                sprint=need_sprint,
                cfg=cfg,
                offset=20.0,
            )

            if sdk.can_kick(p.x, p.y, b.x, b.y, kick_cooldown=p.kick_cooldown):
                k_bits, k_crv = _choose_best_kick(
                    p, state, cfg, our_offside_line, opp_gk_y, opp_max1, fast_mode, not shot_traced_this_tick
                )
                shot_traced_this_tick = True
                if k_bits:
                    inputs[s] |= k_bits
                    curves[s] = k_crv

        elif s == best2_slot and not we_have_control and not state.is_opp_set_piece:
            # Aggressive Zone 14 & box-edge close-down to deny uncontested curved long shots
            if b.x < -550.0 and abs(b.y) < 360.0:
                cov_x = _clamp(b.x - 26.0, -pw + 50.0, -450.0)
                cov_y = _clamp(b.y * 0.94, -340.0, 340.0)
                d_cov = math.hypot(cov_x - p.x, cov_y - p.y)
                inputs[s] = sdk.steer_to_point(
                    p.x, p.y, p.vx, p.vy, cov_x, cov_y,
                    deadband=8.0,
                    sprint=(d_cov > 60.0 and p.stamina > 0.15),
                )
            else:
                # High-press trap in opp half vs slow build-up, or cover shadow in mid-block
                if b.x > 100.0 and (abs(b.y) > 260.0 or b.vx <= 0.6):
                    cov_x = _clamp(b.x - 100.0, -pw + 120.0, pw - 100.0)
                    cov_y = _clamp(b.y * 0.80, -ph + 50.0, ph - 50.0)
                    d_cov = math.hypot(cov_x - p.x, cov_y - p.y)
                    inputs[s] = sdk.steer_to_point(
                        p.x, p.y, p.vx, p.vy, cov_x, cov_y,
                        deadband=14.0,
                        sprint=(d_cov > 110.0 and p.stamina > 0.42),
                    )
                else:
                    cov_x = _clamp(b.x - 125.0, -pw + 120.0, pw - 120.0)
                    cov_y = _clamp(b.y * 0.72 + hy[s] * 0.28, -ph + 60.0, ph - 60.0)
                    d_cov = math.hypot(cov_x - p.x, cov_y - p.y)
                    inputs[s] = sdk.steer_to_point(
                        p.x, p.y, p.vx, p.vy, cov_x, cov_y,
                        deadband=18.0,
                        sprint=(d_cov > 220.0 and b.x < -200.0 and p.stamina > 0.45),
                    )
        else:
            tx = hx[s]
            ty = hy[s]
            dist_home = math.hypot(tx - p.x, ty - p.y)
            urgent_recover = (
                (s in DEF_SLOTS or s == CDM_SLOT)
                and not we_have_control
                and b.x < p.x - 40.0
                and dist_home > 140.0
                and p.stamina > 0.25
            )
            breakaway_run = (
                s in (LW_SLOT, ST_SLOT, RW_SLOT)
                and we_have_control
                and b.x > 100.0
                and dist_home > 150.0
                and p.stamina > 0.55
            )
            inputs[s] = sdk.steer_to_point(
                p.x, p.y, p.vx, p.vy, tx, ty,
                deadband=22.0,
                sprint=(urgent_recover or breakaway_run),
            )

            if not state.is_opp_set_piece and p.kick_cooldown == 0:
                kdx = b.x - p.x
                kdy = b.y - p.y
                if kdx * kdx + kdy * kdy <= 841.0:
                    k_bits, k_crv = _choose_best_kick(
                        p, state, cfg, our_offside_line, opp_gk_y, opp_max1, fast_mode, not shot_traced_this_tick
                    )
                    shot_traced_this_tick = True
                    if k_bits:
                        inputs[s] |= k_bits
                        curves[s] = k_crv

    return inputs, curves


if __name__ == "__main__":
    sdk.validate_roster(ROSTER, team_size=11)
    sdk.run_bot(TEAM_NAME, ROSTER, step_fn, init_fn=init_fn, reset_fn=reset_fn)
