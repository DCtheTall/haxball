"""SirocoPaloFS (team_07) — Tournament v7 Head Coach Bot.

Synthesizes four tactical schools on top of `bots/tournament_v7/haxball_sdk.py`:
  1. Asymmetric Wing Overload & Segundo Palo (3v1 strong-side overload + blind-side far-post tap-ins & cutbacks)
  2. Magnus Curve-Shot Artillery (proactive banana-approach aiming + O(1)/2-tick curved solver + forward-english wall bank shots)
  3. Futsal 4-0 Fluid Rotation (trajectory-TTI dynamic roles with hysteresis, short SOFT/MEDIUM triangles, off-ball drags)
  4. Sweeper-Keeper 5v4 Overload (sightline-safe curved shot-stopper stepping up as +1 QB in control)
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

V7_DIR = Path(__file__).resolve().parent.parent
if str(V7_DIR) not in sys.path:
    sys.path.insert(0, str(V7_DIR))

import haxball_sdk as sdk  # noqa: E402

TEAM_NAME = "SirocoPaloFS"

# Zero-sum 6-stat roster: cruise, sprint, kick, stamina, regen, finesse (sum == 0.0)
ROSTER: list[dict[str, float]] = [
    # Slot 0: 0.195 Max-Dive / 7.20 Cannon Sweeper-GK
    {"cruise": 1.0, "sprint": 0.84, "kick": 1.0, "stamina": -1.0, "regen": -0.84, "finesse": -1.0},
    # Slot 1: Rapid-Recovery Fixo (0.125 cruise, 1.45x sprint, 7.20 cannon, 0.92 stam)
    {"cruise": 1.0, "sprint": 0.4, "kick": 1.0, "stamina": -0.4, "regen": -1.0, "finesse": -1.0},
    # Slot 2: 4-0 Midfield Engine (1.10 stam, 0.53 spin)
    {"cruise": 1.0, "sprint": -1.0, "kick": 1.0, "stamina": 0.4, "regen": -1.0, "finesse": -0.4},
    # Slot 3: Wing Artillery / Segundo Palo (1.05 stam, 0.59 spin)
    {"cruise": 1.0, "sprint": -1.0, "kick": 1.0, "stamina": 0.2, "regen": -1.0, "finesse": -0.2},
    # Slot 4: Wing Artillery / Segundo Palo (1.05 stam, 0.59 spin)
    {"cruise": 1.0, "sprint": -1.0, "kick": 1.0, "stamina": 0.2, "regen": -1.0, "finesse": -0.2},
]

_hypot = math.hypot
_sqrt = math.sqrt
_log = math.log

INPUT_NONE = sdk.INPUT_NONE
INPUT_SPRINT = sdk.INPUT_SPRINT
INPUT_KICK = sdk.INPUT_KICK
TIER_STD = sdk.KICK_TIER_STANDARD
TIER_SOFT = sdk.KICK_TIER_SOFT
TIER_MED = sdk.KICK_TIER_MEDIUM
TIER_POW = sdk.KICK_TIER_POWER

PR = sdk.PLAYER_RADIUS
BR = sdk.BALL_RADIUS
KICK_RANGE = PR + BR + sdk.KICK_MARGIN  # 29.0
DAMP = sdk.PLAYER_DAMPING
BALL_DAMP = sdk.BALL_DAMPING
BALL_DAMP_2 = BALL_DAMP * BALL_DAMP
LOG_BALL_DAMP = _log(BALL_DAMP)
MAGNUS_2 = 2.0 * sdk.MAGNUS_COEF
SPIN_DAMP_2 = sdk.SPIN_DAMPING * sdk.SPIN_DAMPING
WALL_ENG = sdk.WALL_ENGLISH_COEF
WALL_RET = sdk.WALL_SPIN_RETENTION

# Precomputed exact kinematic drift & reach tables for cruise accel = 0.125 (vmax = 3.00)
MAX_PRED_TICKS = 64
_DRIFT = [0.0] * (MAX_PRED_TICKS + 1)
_REACH_CRUISE = [0.0] * (MAX_PRED_TICKS + 1)
_REACH_SPRINT = [0.0] * (MAX_PRED_TICKS + 1)
_d = 1.0
for _t in range(1, MAX_PRED_TICKS + 1):
    _d *= DAMP
    _geo = (1.0 - _d) / (1.0 - DAMP)
    _DRIFT[_t] = _geo * DAMP
    _travel = _t - _geo
    _REACH_CRUISE[_t] = (0.125 / (1.0 - DAMP)) * _travel
    _REACH_SPRINT[_t] = (0.195 / (1.0 - DAMP)) * _travel


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _steer_pd(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    arrive_tau: float,
    max_speed: float,
    deadband: float,
    sprint: bool,
) -> int:
    """O(1) physics-exact compass-sector PD velocity controller."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    if d2 <= deadband * deadband and (pvx * pvx + pvy * pvy) < 0.04:
        return INPUT_NONE
    dist = _sqrt(d2)
    speed = dist / arrive_tau
    if speed > max_speed:
        speed = max_speed
    if dist > 1e-6:
        inv_d = speed / dist
        vdx = dx * inv_d
        vdy = dy * inv_d
    else:
        vdx = 0.0
        vdy = 0.0
    # Desired acceleration vector in pre-damping space: v_next = (v + a) * damp => a ~ vdx/damp - pvx
    ax = vdx / DAMP - pvx
    ay = vdy / DAMP - pvy
    aax = ax if ax >= 0.0 else -ax
    aay = ay if ay >= 0.0 else -ay
    if aax < 1e-4 and aay < 1e-4:
        return INPUT_NONE
    bits = 0
    if aax > aay * 0.41421356237309503:
        bits |= sdk.INPUT_RIGHT if ax > 0.0 else sdk.INPUT_LEFT
    if aay > aax * 0.41421356237309503:
        bits |= sdk.INPUT_DOWN if ay > 0.0 else sdk.INPUT_UP
    if sprint and bits:
        bits |= INPUT_SPRINT
    return bits


def _traj_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    xs: list[float],
    ys: list[float],
    n_traj: int,
    reach_bonus: float = KICK_RANGE - 2.0,
    is_sprint: bool = False,
) -> tuple[int, float, float]:
    """Earliest tick t where player reaches ball trajectory (xs[t], ys[t])."""
    dx0 = xs[0] - px
    dy0 = ys[0] - py
    if dx0 * dx0 + dy0 * dy0 <= reach_bonus * reach_bonus:
        return 0, xs[0], ys[0]
    reach_tbl = _REACH_SPRINT if is_sprint else _REACH_CRUISE
    for t in range(2, n_traj + 1, 2):
        df = _DRIFT[t]
        ex = xs[t] - (px + pvx * df)
        ey = ys[t] - (py + pvy * df)
        r = reach_tbl[t] + reach_bonus
        if ex * ex + ey * ey <= r * r:
            tm = t - 1
            dfm = _DRIFT[tm]
            emx = xs[tm] - (px + pvx * dfm)
            emy = ys[tm] - (py + pvy * dfm)
            rm = reach_tbl[tm] + reach_bonus
            if emx * emx + emy * emy <= rm * rm:
                return tm, xs[tm], ys[tm]
            return t, xs[t], ys[t]
    lx, ly = xs[n_traj], ys[n_traj]
    dist = _hypot(lx - px, ly - py)
    return max(n_traj + 1, int(dist / 2.95) + 2), lx, ly


def _fast_tti_pt(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    accel: float,
    radius: float = KICK_RANGE,
) -> int:
    """O(1) point intercept estimate."""
    dx = tx - px
    dy = ty - py
    dist = _hypot(dx, dy)
    if dist <= radius:
        return 0
    inv_d = 1.0 / dist
    v_along = (pvx * dx + pvy * dy) * inv_d
    vmax = accel * 24.0
    v_eff = max(0.42 * vmax, 0.58 * vmax + 0.42 * v_along)
    t_est = (dist - radius) / max(v_eff, 0.25)
    if v_along < 0.4 * vmax:
        t_est += (0.4 * vmax - v_along) / max(accel * 3.5, 0.1)
    return int(t_est + 0.99)


def _vel_comp_dir(aim_nx: float, aim_ny: float, bvx: float, bvy: float, v_kick: float = 7.2) -> tuple[float, float]:
    """Compensate aim unit vector for ball's current velocity so post-kick vector tracks aim."""
    # Desired post-kick velocity V* = v_kick * aim; kick vector ~ V* - b_vel
    kx = aim_nx * v_kick - bvx * 0.72
    ky = aim_ny * v_kick - bvy * 0.72
    kl = _hypot(kx, ky)
    if kl < 1e-4:
        return aim_nx, aim_ny
    return kx / kl, ky / kl


def _is_own_goal_risk(
    bx: float, by: float, vx: float, vy: float, pw: float, gh: float
) -> bool:
    if vx >= -0.2 or bx > 120.0:
        return False
    t_line = (-pw - bx) / vx
    if t_line <= 0.0 or t_line > 75.0:
        return False
    y_line = by + vy * (1.0 - BALL_DAMP ** t_line) * 100.0 if vx < -1.0 else by + vy * t_line
    return abs(y_line) <= gh + 18.0


class MatchMemory:
    """Per-match persistent state & preallocated outputs."""

    __slots__ = (
        "attrs",
        "inputs",
        "curves",
        "fixo_slot",
        "carrier_slot",
        "active_wing_sign",
        "last_kicker_slot",
        "rotation_timer",
        "kickoff_count",
        "prev_phase",
        "prev_bvx",
        "prev_bvy",
        "opp_gk_depth_ema",
        "tti_t",
        "tti_x",
        "tti_y",
    )

    def __init__(self, cfg: sdk.InitConfig) -> None:
        self.attrs: list[sdk.PlayerAttributes] = [
            sdk.resolve_player_stats(
                w,
                stamina_enabled=cfg.stamina_enabled,
                variable_kick_enabled=cfg.variable_kick_enabled,
                curve_shots_enabled=cfg.curve_shots_enabled,
            )
            for w in ROSTER
        ]
        self.inputs: list[int] = [0] * cfg.team_size
        self.curves: list[int] = [0] * cfg.team_size
        self.fixo_slot: int = 1
        self.carrier_slot: int = 2
        self.active_wing_sign: float = 1.0
        self.last_kicker_slot: int = -1
        self.rotation_timer: int = 999
        self.kickoff_count: int = 0
        self.prev_phase: int = -1
        self.prev_bvx: float = 0.0
        self.prev_bvy: float = 0.0
        self.opp_gk_depth_ema: float = 45.0
        self.tti_t: list[int] = [0] * cfg.team_size
        self.tti_x: list[float] = [0.0] * cfg.team_size
        self.tti_y: list[float] = [0.0] * cfg.team_size


class SirocoEngine:
    """Zero-allocation 60 FPS tactical engine."""

    __slots__ = ("cfg", "pred", "matches")

    def __init__(self, cfg: sdk.InitConfig) -> None:
        self.cfg = cfg
        self.pred = sdk.BallPredictor(cfg, max_ticks=MAX_PRED_TICKS)
        self.matches: dict[int, MatchMemory] = {}

    def _get_mem(self, state: sdk.CanonicalState) -> MatchMemory:
        mem = self.matches.get(state.match_id)
        if mem is None:
            mem = MatchMemory(self.cfg)
            for i, p in enumerate(state.my_players):
                if p.attributes is not None:
                    mem.attrs[i] = p.attributes
            self.matches[state.match_id] = mem
        return mem

    def reset_matches(self, match_ids: list[int]) -> None:
        for mid in match_ids:
            self.matches.pop(mid, None)

    def _trace_shot(
        self,
        bx: float,
        by: float,
        nvx: float,
        nvy: float,
        nomega: float,
        opp_players: list[sdk.PlayerView],
        opp_gk: sdk.PlayerView | None,
        pw: float,
        ph: float,
        gh: float,
    ) -> tuple[bool, float, int, float]:
        """Returns `(hits_goal, y_goal, n_ticks, min_opp_clr)` using O(1) ray or 2-tick Magnus."""
        y_wall = ph - BR
        if abs(nomega) < 1e-4:
            if nvx <= 1.1:
                return (False, 0.0, 99, -99.0)
            arg = 1.0 - 0.01 * (pw - bx) / nvx
            if arg <= 0.02:
                return (False, 0.0, 99, -99.0)
            t_exact = _log(arg) / LOG_BALL_DAMP
            if t_exact <= 0.0 or t_exact > 82.0:
                return (False, 0.0, 99, -99.0)
            n_ticks = int(t_exact + 0.5)
            gy = by + nvy * (1.0 - arg) * 100.0
            if gy > y_wall:
                gy = 2.0 * y_wall - gy
            elif gy < -y_wall:
                gy = -2.0 * y_wall - gy
            if abs(gy) > gh - 3.0:
                return (False, gy, n_ticks, -99.0)
            min_clr = 999.0
            for op in opp_players:
                if op is opp_gk:
                    continue
                clr = sdk.segment_circle_clearance(bx, by, pw, gy, op.x, op.y, PR + BR + 6.0)
                if clr < min_clr:
                    min_clr = clr
                if clr < 0.0:
                    return (False, gy, n_ticks, clr)
            return (True, gy, n_ticks, min_clr)

        # 2-tick macro-step Magnus + wall english
        tx, ty, tvx, tvy, tom = bx, by, nvx, nvy, nomega
        min_clr = 999.0
        for step2 in range(1, 42):
            ptx, pty = tx, ty
            k2 = MAGNUS_2 * tom
            tvx, tvy = tvx - k2 * tvy, tvy + k2 * tvx
            tx += tvx * 1.99
            ty += tvy * 1.99
            if ty > y_wall:
                ty = 2.0 * y_wall - ty
                pre_s = _hypot(tvx, tvy)
                tvy = -0.5 * tvy
                tvx += WALL_ENG * tom * pre_s
                tom *= WALL_RET
            elif ty < -y_wall:
                ty = -2.0 * y_wall - ty
                pre_s = _hypot(tvx, tvy)
                tvy = -0.5 * tvy
                tvx -= WALL_ENG * tom * pre_s
                tom *= WALL_RET
            tvx *= BALL_DAMP_2
            tvy *= BALL_DAMP_2
            tom *= SPIN_DAMP_2
            t_cur = step2 * 2
            if tx >= pw:
                frac = (pw - ptx) / max(tx - ptx, 1e-6)
                gy = pty + (ty - pty) * frac
                n_ticks = t_cur - 1 if frac < 0.5 else t_cur
                if abs(gy) > gh - 3.0:
                    return (False, gy, n_ticks, -99.0)
                return (True, gy, n_ticks, min_clr)
            if (step2 & 1) == 0:
                for op in opp_players:
                    if op is opp_gk:
                        continue
                    d = _hypot(tx - op.x, ty - op.y)
                    clr = d - (PR + BR + min(t_cur * 0.85, 14.0))
                    if clr < min_clr:
                        min_clr = clr
                    if clr < 0.0:
                        return (False, ty, t_cur, clr)
            if tvx <= 0.7:
                break
        return (False, ty, 99, -99.0)

    def _evaluate_shot(
        self,
        p: sdk.PlayerView,
        attr: sdk.PlayerAttributes,
        bx: float,
        by: float,
        bvx: float,
        bvy: float,
        b_omega: float,
        opp_players: list[sdk.PlayerView],
        opp_gk: sdk.PlayerView | None,
        pw: float,
        ph: float,
        gh: float,
        rebound_ready: bool,
    ) -> tuple[float, int, int]:
        """Evaluate direct & curved shots + forward-english wall banks; return `(score, tier, curve)`."""
        cfg = self.cfg
        dx = bx - p.x
        dy = by - p.y
        d_pb = _hypot(dx, dy)
        if d_pb < 1e-6 or dx <= 0.05 * d_pb:
            return (-1.0, 0, 0)
        if pw - bx > 850.0:
            return (-1.0, 0, 0)

        dir_x = dx / d_pb
        dir_y = dy / d_pb
        stam = p.stamina
        s_ratio = p.stamina_ratio
        tier = TIER_POW if (s_ratio >= 0.42 and stam >= 0.28) else (TIER_STD if stam >= 0.14 else TIER_SOFT)

        # Scan all 5 curve angles inside bx > 180, or 3 angles from range
        curves_to_try: tuple[int, ...] = (0, -60, 60, -100, 100) if bx > 180.0 else (0, -100, 100)

        opp_gk_x = opp_gk.x if opp_gk is not None else pw - 30.0
        opp_gk_y = opp_gk.y if opp_gk is not None else 0.0
        opp_gk_vx = opp_gk.vx if opp_gk is not None else 0.0
        opp_gk_vy = opp_gk.vy if opp_gk is not None else 0.0
        compute_kv = sdk.compute_kick_velocity

        best_score = -1.0
        best_tier = tier
        best_curve = 0

        for c_val in curves_to_try:
            if c_val != 0 and stam < 0.25:
                continue
            nvx, nvy, nomega, _ = compute_kv(
                p.x, p.y, bx, by, bvx, bvy, b_omega,
                tier=tier, curve=c_val, stamina=stam, attrs=attr,
                stamina_enabled=cfg.stamina_enabled,
                variable_kick_enabled=cfg.variable_kick_enabled,
                curve_shots_enabled=cfg.curve_shots_enabled,
                player_stats_enabled=cfg.player_stats_enabled,
                kick_power_mults=cfg.kick_power_mults,
            )
            hits, gy, n_ticks, min_clr = self._trace_shot(
                bx, by, nvx, nvy, nomega, opp_players, opp_gk, pw, ph, gh
            )
            if not hits:
                continue

            if opp_gk is not None:
                # Calibrated GK speed (~1.24x scale)
                gk_tti = _fast_tti_pt(opp_gk_x, opp_gk_y, opp_gk_vx, opp_gk_vy, pw - 16.0, gy, 0.125, PR + BR + 2.0)
                gk_margin = gk_tti - n_ticks
            else:
                gk_margin = 20

            post_margin = gh - abs(gy)
            score = 42.0
            if gk_margin >= 0:
                score += min(gk_margin * 7.5, 45.0)
            else:
                score += max(gk_margin * 4.0, -24.0)
                if rebound_ready and bx > 340.0 and gk_margin >= -6:
                    score += 16.0
                elif bx > 465.0 and _hypot(nvx, nvy) > 6.5:
                    score += 14.0
            score += min(post_margin * 0.42, 22.0)
            score += min(min_clr * 0.30, 14.0)
            score -= n_ticks * 0.32
            if tier == TIER_POW:
                score += 8.0
            if c_val != 0:
                score -= 2.5 if abs(c_val) >= 80 else 1.0
                if opp_gk is not None and (gy - opp_gk_y) * c_val > 0.0:
                    score += 7.0

            if score > best_score:
                best_score = score
                best_tier = tier
                best_curve = c_val
                if c_val == 0 and gk_margin >= 4 and post_margin >= 14.0 and min_clr >= 12.0:
                    return (best_score, best_tier, 0)

        # Forward-english wall bank check if angled toward sideline in attacking half
        if best_score < 42.0 and bx > 200.0 and abs(dir_y) > 0.20 * dir_x and stam >= 0.30:
            bank_curve = -100 if dir_y < 0.0 else 100
            nvx, nvy, nomega, _ = compute_kv(
                p.x, p.y, bx, by, bvx, bvy, b_omega,
                tier=tier, curve=bank_curve, stamina=stam, attrs=attr,
                stamina_enabled=cfg.stamina_enabled,
                variable_kick_enabled=cfg.variable_kick_enabled,
                curve_shots_enabled=cfg.curve_shots_enabled,
                player_stats_enabled=cfg.player_stats_enabled,
                kick_power_mults=cfg.kick_power_mults,
            )
            hits, gy, n_ticks, min_clr = self._trace_shot(
                bx, by, nvx, nvy, nomega, opp_players, opp_gk, pw, ph, gh
            )
            if hits:
                gk_tti = _fast_tti_pt(opp_gk_x, opp_gk_y, opp_gk_vx, opp_gk_vy, pw - 16.0, gy, 0.125, PR + BR + 2.0) if opp_gk else 25
                if gk_tti >= n_ticks - 1:
                    b_score = 44.0 + (gk_tti - n_ticks) * 5.0
                    if b_score > best_score:
                        best_score = b_score
                        best_tier = tier
                        best_curve = bank_curve

        return (best_score, best_tier, best_curve)

    def _best_pass_target(
        self,
        bx: float,
        by: float,
        carrier_slot: int,
        spalo_slot: int,
        my_players: list[sdk.PlayerView],
        opp_players: list[sdk.PlayerView],
        opp_gk: sdk.PlayerView | None,
        pw: float,
        ph: float,
        gh: float,
    ) -> tuple[int, float, float, float, bool]:
        """Select highest-EV pass target BEFORE kicking so carrier aligns strike angle!

        Returns `(target_slot, lead_x, lead_y, score, is_cutback)`.
        """
        best_slot = -1
        best_x = pw
        best_y = 0.0
        best_val = 0.0
        best_cutback = False
        in_corner = bx > pw - 190.0 and abs(by) > gh + 8.0
        opp_gky = opp_gk.y if opp_gk is not None else 0.0

        for tm in my_players:
            if tm.slot == carrier_slot:
                continue
            if tm.slot == 0:
                # Sweeper-Keeper recycle only when pressed in midfield and GK is clean
                if bx < 40.0 or bx > 460.0:
                    continue
                opp_near_gk = min((_hypot(op.x - tm.x, op.y - tm.y) for op in opp_players), default=999.0)
                if opp_near_gk < 220.0:
                    continue

            min_dx = -175.0 if in_corner else (-45.0 if bx > 460.0 else (-10.0 if bx > 320.0 else 40.0))
            if tm.x < bx + min_dx:
                continue

            dist = _hypot(tm.x - bx, tm.y - by)
            if dist < 75.0 or dist > 620.0:
                continue

            t_lead = _clamp(dist / 5.5, 2.5, 13.0)
            lx = _clamp(tm.x + tm.vx * t_lead, -pw + 45.0, pw - 28.0)
            ly = _clamp(tm.y + tm.vy * t_lead, -ph + 28.0, ph - 28.0)

            if tm.slot != 0 and lx < -400.0 and abs(ly) < gh + 65.0:
                continue

            min_clr = 999.0
            for op in opp_players:
                clr = sdk.segment_circle_clearance(bx, by, lx, ly, op.x, op.y, PR + BR + 5.0)
                if clr < min_clr:
                    min_clr = clr
            if min_clr < 0.0:
                continue

            recv_space = min((_hypot(op.x - lx, op.y - ly) for op in opp_players), default=300.0)
            val = (lx - bx) * 0.012 + min(min_clr, 50.0) * 0.045 + min(recv_space, 140.0) * 0.012
            is_cutback = False

            # 1. Segundo Palo / deep byline cutback
            if in_corner and lx > pw - 290.0 and abs(ly) < gh + 45.0:
                val += 5.2
                is_cutback = True
            elif tm.slot == spalo_slot and lx > 340.0 and abs(ly) < gh + 45.0 and abs(ly - opp_gky) > 48.0:
                val += 4.5
                is_cutback = True
            elif bx > 430.0 and abs(by) > 95.0 and lx > 360.0 and abs(ly) < 85.0:
                val += 3.6
                is_cutback = True
            elif lx > 300.0 and abs(ly) < gh + 55.0:
                val += 1.6

            # 2. Diagonal wing switch / breakaway outlet
            if bx < 120.0 and lx > bx + 130.0 and recv_space > 75.0:
                val += 1.8
            if ly * by < -1600.0 and abs(ly - by) > 140.0 and lx > bx + 20.0:
                val += 1.3

            if val > best_val:
                best_val = val
                best_slot = tm.slot
                best_x = lx
                best_y = ly
                best_cutback = is_cutback

        return (best_slot, best_x, best_y, best_val, best_cutback)

    def _gk_step(
        self,
        state: sdk.CanonicalState,
        mem: MatchMemory,
        gk: sdk.PlayerView,
        gk_attr: sdk.PlayerAttributes,
        opp_shot_t: int,
        opp_shot_y: float,
        best_opp_ball_tti: int,
        best_my_out_tti: int,
        my_gk_tti: int,
        gk_ix: float,
        gk_iy: float,
        fixo_x: float,
    ) -> tuple[int, int]:
        """Sweeper-Keeper 5v4 + Sightline-Safe Curved Shot-Stopper."""
        cfg = self.cfg
        pw = cfg.pitch_half_width
        ph = cfg.pitch_half_height
        gh = cfg.goal_half_height
        b = state.ball
        bx, by, bvx, bvy = b.x, b.y, b.vx, b.vy
        xs = self.pred.xs
        ys = self.pred.ys
        n_traj = self.pred.count

        # 1. Kick if in range and safe (+X clearance or open flank outlet)
        if sdk.can_kick(gk.x, gk.y, bx, by, kick_cooldown=gk.kick_cooldown):
            dx = bx - gk.x
            dy = by - gk.y
            d_pb = _hypot(dx, dy)
            if d_pb > 1e-4:
                nx, ny = dx / d_pb, dy / d_pb
                vx_a = bvx + gk_attr.max_kick_strength * nx
                vy_a = bvy + gk_attr.max_kick_strength * ny
                if not _is_own_goal_risk(bx, by, vx_a, vy_a, pw, gh) and vx_a > 0.8:
                    opp_near = min((_hypot(op.x - bx, op.y - by) for op in state.opp_players), default=999.0)
                    # If Sweeper-GK is pushed up, check direct long shot!
                    if bx > -200.0:
                        opp_gk = min(state.opp_players, key=lambda o: pw - o.x) if state.opp_players else None
                        s_sc, s_tr, s_cv = self._evaluate_shot(
                            gk, gk_attr, bx, by, bvx, bvy, b.omega, state.opp_players, opp_gk, pw, ph, gh, False
                        )
                        if s_sc >= 48.0:
                            return (sdk.make_input(INPUT_KICK, s_tr), s_cv)
                    # Cannon clearance (reserve POWER for immediate pressure + high stamina)
                    use_pow = opp_near < 70.0 and gk.stamina_ratio >= 0.80
                    return (sdk.make_input(INPUT_KICK, TIER_POW if use_pow else TIER_STD), 0)

        # 2. Urgent curved shot threat -> exact goal-line crossing clamp
        if opp_shot_t >= 0:
            save_t = opp_shot_t
            for t in range(1, min(opp_shot_t + 1, n_traj + 1)):
                tx, ty = xs[t], ys[t]
                if tx < -pw + 12.0:
                    break
                gk_t = _fast_tti_pt(gk.x, gk.y, gk.vx, gk.vy, tx, ty, gk_attr.cruise_accel * gk_attr.sprint_mult)
                if gk_t <= t:
                    save_t = t
                    break
            sx = xs[save_t]
            sy = ys[save_t]
            if sx > -pw + 95.0:
                sx = max(-pw + 16.0, xs[opp_shot_t])
                sy = opp_shot_y
            sx = _clamp(sx, -pw + 14.0, -pw + 90.0)
            sy = _clamp(sy, -(gh - 8.0), gh - 8.0)
            # Only sprint on real shots requiring significant lateral reach (preserve 0.80 GK stamina!)
            need_sprint = gk.stamina_ratio > 0.16 and (
                (opp_shot_t <= 44 and abs(sy - gk.y) > 22.0) or abs(sy - gk.y) > 38.0
            )
            return (_steer_pd(gk.x, gk.y, gk.vx, gk.vy, sx, sy, 2.0, 4.8, 2.5, need_sprint), 0)

        # 3. Sweep loose ball strictly inside deep box (bx < -585, |y| <= gh + 8)
        ball_pinned_endline = bx < -pw + 46.0 and abs(by) > gh - 8.0
        safe_sweep = (
            not ball_pinned_endline
            and -pw + 40.0 < bx < -pw + 165.0
            and abs(by) <= gh + 8.0
            and abs(gk_iy) <= gh + 8.0
            and gk.x < bx - 8.0
            and my_gk_tti <= best_opp_ball_tti
            and (my_gk_tti + 2 < best_my_out_tti or bx < -pw + 125.0)
        )
        mid_sweep = (
            -510.0 <= bx < -350.0
            and abs(by) <= 105.0
            and abs(gk_iy) <= 105.0
            and gk.x < bx - 14.0
            and my_gk_tti <= best_opp_ball_tti - 8
            and my_gk_tti <= best_my_out_tti - 6
            and fixo_x > -280.0
        )
        if safe_sweep or mid_sweep:
            flank_off = -7.0 if gk_iy >= 0.0 else 7.0
            itx = _clamp(gk_ix - 12.0, -pw + 16.0, -330.0)
            ity = _clamp(gk_iy + flank_off, -(gh + 12.0), gh + 12.0)
            do_sprint = gk.stamina_ratio > 0.65 and my_gk_tti + 2 >= best_opp_ball_tti and bx < -pw + 140.0
            return (_steer_pd(gk.x, gk.y, gk.vx, gk.vy, itx, ity, 2.8, 4.8, 2.0, do_sprint), 0)

        # 4. Sweeper-Keeper 5v4 Positioning vs Sightline-Safe Angle Bisector
        score_diff = state.my_score - state.opp_score
        protect_late = score_diff > 0 and state.tick > 8400
        fast_retreat = bvx < -1.45 or best_opp_ball_tti <= 6

        d_top = _hypot(bx + pw, by + gh)
        d_bot = _hypot(bx + pw, by - gh)
        if d_top + d_bot > 1e-6:
            w_top = 1.0 / max(d_top, 1.0)
            w_bot = 1.0 / max(d_bot, 1.0)
            bis_y = ((-gh) * w_top + gh * w_bot) / (w_top + w_bot)
            # Never hug the corner post so tightly that back-post cutbacks have an empty net!
            target_y = _clamp(0.66 * bis_y + 0.34 * _clamp(by, -gh, gh), -(gh - 34.0), gh - 34.0)
        else:
            target_y = 0.0

        if fast_retreat or bx < -250.0:
            target_x = -pw + 22.0
            if bx < -pw + 65.0 and abs(by) > gh + 8.0:
                target_x = -pw + 18.0
                target_y = _clamp(by, -(gh - 36.0), gh - 36.0)
            deadband = 7.0
            sprint_ok = gk.stamina_ratio > 0.68 and gk.x > -pw + 115.0
            tau = 3.5
        elif not protect_late and bx > 365.0 and best_opp_ball_tti >= 19 and bvx > -0.2:
            # Seed 4: Controlled 5v4 Sweeper-Keeper Quarterback Overload (safe depth -580..-510)
            target_x = _clamp(-pw + 170.0 + (bx - 365.0) * 0.18, -580.0, -510.0)
            target_y = _clamp(by * 0.24, -72.0, 72.0)
            deadband = 14.0
            sprint_ok = False
            tau = 7.2
        else:
            target_x = _clamp(-pw + 42.0 + max(0.0, bx) * 0.11, -pw + 28.0, -pw + 82.0)
            deadband = 14.0 if bx > -80.0 else 9.0
            sprint_ok = False
            tau = 5.5

        return (_steer_pd(gk.x, gk.y, gk.vx, gk.vy, target_x, target_y, tau, 3.0, deadband, sprint_ok), 0)

    def _kickoff_step(
        self,
        state: sdk.CanonicalState,
        mem: MatchMemory,
        fixo_slot: int,
        carrier_slot: int,
        support_slot: int,
        spalo_slot: int,
    ) -> tuple[list[int], list[int]]:
        cfg = self.cfg
        pw = cfg.pitch_half_width
        b = state.ball
        inputs = mem.inputs
        curves = mem.curves
        for i in range(cfg.team_size):
            curves[i] = 0

        gk = state.my_players[0]
        inputs[0] = _steer_pd(gk.x, gk.y, gk.vx, gk.vy, -pw + 24.0, 0.0, 6.0, 3.0, 4.0, False)

        if state.is_our_kickoff:
            wing_dir = 1.0 if (mem.kickoff_count & 1) == 0 else -1.0
            for p in state.my_players[1:]:
                s = p.slot
                if s == carrier_slot:
                    if sdk.can_kick(p.x, p.y, b.x, b.y, kick_cooldown=p.kick_cooldown):
                        # Crisp MEDIUM diagonal pass to blitzing support winger (higher control, less turnover!)
                        inputs[s] = sdk.make_input(INPUT_KICK, TIER_MED)
                        curves[s] = int(wing_dir * 35)
                    else:
                        ax = b.x - 15.0
                        ay = b.y - wing_dir * 10.0
                        inputs[s] = _steer_pd(p.x, p.y, p.vx, p.vy, ax, ay, 2.2, 3.6, 1.5, p.stamina_ratio > 0.40)
                elif s == support_slot:
                    inputs[s] = _steer_pd(p.x, p.y, p.vx, p.vy, 35.0, wing_dir * 185.0, 4.5, 3.6, 6.0, p.stamina_ratio > 0.65)
                elif s == spalo_slot:
                    # Staggered central-weak safety valve so failed kickoff never leaves 2v1!
                    inputs[s] = _steer_pd(p.x, p.y, p.vx, p.vy, -145.0, -wing_dir * 95.0, 6.0, 3.0, 8.0, False)
                else:
                    inputs[s] = _steer_pd(p.x, p.y, p.vx, p.vy, -360.0, 0.0, 6.0, 3.0, 10.0, False)
        else:
            for p in state.my_players[1:]:
                s = p.slot
                if s == fixo_slot:
                    inputs[s] = _steer_pd(p.x, p.y, p.vx, p.vy, -370.0, 0.0, 6.0, 3.0, 8.0, False)
                elif s == carrier_slot:
                    inputs[s] = _steer_pd(p.x, p.y, p.vx, p.vy, -145.0, 0.0, 5.5, 3.0, 6.0, False)
                elif s == support_slot:
                    inputs[s] = _steer_pd(p.x, p.y, p.vx, p.vy, -195.0, 125.0, 6.0, 3.0, 8.0, False)
                else:
                    inputs[s] = _steer_pd(p.x, p.y, p.vx, p.vy, -195.0, -125.0, 6.0, 3.0, 8.0, False)

        return (inputs, curves)

    def step(self, state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
        mem = self._get_mem(state)
        pw = cfg.pitch_half_width
        ph = cfg.pitch_half_height
        gh = cfg.goal_half_height
        b = state.ball
        bx, by, bvx, bvy = b.x, b.y, b.vx, b.vy
        b_omega = b.omega
        bspeed = _hypot(bvx, bvy)

        if state.phase != mem.prev_phase:
            if state.is_our_kickoff or state.is_opp_kickoff:
                mem.kickoff_count += 1
                mem.rotation_timer = 999
                mem.last_kicker_slot = -1
            mem.prev_phase = state.phase
        mem.rotation_timer += 1

        if _hypot(bvx - mem.prev_bvx, bvy - mem.prev_bvy) > 2.2:
            closest_my = min(state.my_players, key=lambda mp: _hypot(mp.x - bx, mp.y - by))
            if _hypot(closest_my.x - bx, closest_my.y - by) <= KICK_RANGE + 8.0:
                mem.last_kicker_slot = closest_my.slot
                mem.rotation_timer = 0
        mem.prev_bvx = bvx
        mem.prev_bvy = bvy

        # Run 64-tick exact Magnus + wall-english trajectory prediction (skip loop if ball is stationary!)
        if bspeed < 0.06 and abs(b_omega) < 1e-4:
            n_traj = 0
            self.pred.xs[0] = bx
            self.pred.ys[0] = by
            self.pred.count = 0
        else:
            n_traj = self.pred.predict(bx, by, bvx, bvy, b_omega, ticks=MAX_PRED_TICKS, stop_on_goal=False)
        xs = self.pred.xs
        ys = self.pred.ys

        opp_shot_t = -1
        opp_shot_y = 0.0
        for t in range(1, n_traj + 1):
            tx = xs[t]
            ty = ys[t]
            if tx <= -pw + BR + 2.0 and -(gh + 8.0) <= ty <= (gh + 8.0):
                opp_shot_t = t
                opp_shot_y = ty
                break

        # Opponent TTIs along trajectory + GK + danger lurker
        opp_gk: sdk.PlayerView | None = None
        danger_opp: sdk.PlayerView | None = None
        best_opp_ball_tti = 999
        min_opp_x = 1e9
        max_opp_x = -1e9
        for op in state.opp_players:
            if op.x > max_opp_x:
                max_opp_x = op.x
                opp_gk = op
            if op.x < min_opp_x:
                min_opp_x = op.x
                danger_opp = op
            otti, _, _ = _traj_tti(op.x, op.y, op.vx, op.vy, xs, ys, n_traj, KICK_RANGE - 2.0, False)
            if otti < best_opp_ball_tti:
                best_opp_ball_tti = otti

        if opp_gk is not None:
            mem.opp_gk_depth_ema = 0.94 * mem.opp_gk_depth_ema + 0.06 * (pw - opp_gk.x)

        my_players = state.my_players
        gk = my_players[0]
        outfield = my_players[1:]

        # Compute exact trajectory TTIs into preallocated buffers (zero dict allocation)
        gk_tti, gk_ix, gk_iy = _traj_tti(gk.x, gk.y, gk.vx, gk.vy, xs, ys, n_traj, KICK_RANGE - 2.0, True)
        tti_t = mem.tti_t
        tti_x = mem.tti_x
        tti_y = mem.tti_y
        best_my_out_tti = 999
        for p in outfield:
            rt, rx, ry = _traj_tti(p.x, p.y, p.vx, p.vy, xs, ys, n_traj, KICK_RANGE - 2.0, False)
            tti_t[p.slot] = rt
            tti_x[p.slot] = rx
            tti_y[p.slot] = ry
            if rt < best_my_out_tti:
                best_my_out_tti = rt

        we_have_control = best_my_out_tti <= best_opp_ball_tti + 2
        safe_possession = best_my_out_tti + 4 < best_opp_ball_tti and bx > -260.0
        opp_breakaway = bx < 80.0 and best_opp_ball_tti + 2 < best_my_out_tti and bvx < -1.6

        # --- Dynamic 4-0 Role Assignment (keep Slot 1 anchored central on wide def balls too!) ---
        other_behind = False
        for p in outfield:
            if p.slot != 1 and p.x < bx - 15.0:
                other_behind = True
                break
        best_car = outfield[0].slot
        best_car_sc = 1e9
        for p in outfield:
            tti = float(tti_t[p.slot])
            if p.x > bx + 18.0:
                tti += 3.5
            if p.slot == 1:
                if bx > -340.0 or abs(by) > 155.0:
                    tti += 14.0
                elif bx > -500.0 and not other_behind:
                    tti += 6.0
            if p.slot == mem.carrier_slot:
                tti -= 1.6 if (we_have_control and bvx > 1.8 and bx > 120.0) else 2.6
            if tti < best_car_sc:
                best_car_sc = tti
                best_car = p.slot
        mem.carrier_slot = best_car

        score_diff = state.my_score - state.opp_score
        protect_lead = score_diff > 0 and state.tick > 7000
        chase_late = score_diff < 0 and state.tick > 6800
        fixo_cap = 64.0 if not protect_lead else 38.0
        if chase_late:
            fixo_cap = 110.0
        raw_fixo_x = _clamp(bx - 195.0, -pw + 105.0, fixo_cap)
        raw_fixo_y = _clamp(by * 0.42, -110.0, 110.0)

        rem = [p for p in outfield if p.slot != best_car]
        best_fixo = rem[0].slot
        best_fixo_sc = 1e9
        for p in rem:
            fsc = _hypot(p.x - raw_fixo_x, p.y - raw_fixo_y)
            if p.slot == 1:
                fsc -= 140.0
            if p.slot == mem.fixo_slot:
                fsc -= 45.0
            if fsc < best_fixo_sc:
                best_fixo_sc = fsc
                best_fixo = p.slot
        mem.fixo_slot = best_fixo

        if abs(by) > 65.0:
            mem.active_wing_sign = 1.0 if by > 0.0 else -1.0
        ws = mem.active_wing_sign

        pair = [p for p in rem if p.slot != best_fixo]
        p_a, p_b = pair[0], pair[1]
        strong_y = ws * 185.0
        weak_y = -ws * 115.0
        cost_ab = _hypot(p_a.x - (bx + 60.0), p_a.y - strong_y) + _hypot(p_b.x - max(bx + 120.0, 480.0), p_b.y - weak_y)
        cost_ba = _hypot(p_b.x - (bx + 60.0), p_b.y - strong_y) + _hypot(p_a.x - max(bx + 120.0, 480.0), p_a.y - weak_y)
        if cost_ab <= cost_ba:
            support_slot, spalo_slot = p_a.slot, p_b.slot
        else:
            support_slot, spalo_slot = p_b.slot, p_a.slot

        if state.is_our_kickoff or state.is_opp_kickoff:
            return self._kickoff_step(state, mem, best_fixo, best_car, support_slot, spalo_slot)
        if not state.is_playing:
            for i in range(cfg.team_size):
                mem.inputs[i] = INPUT_NONE
                mem.curves[i] = 0
            return (mem.inputs, mem.curves)

        inputs = mem.inputs
        curves = mem.curves
        for i in range(cfg.team_size):
            curves[i] = 0

        # --- Slot 0: Sweeper-Keeper 5v4 ---
        gk_in, gk_cv = self._gk_step(
            state, mem, gk, mem.attrs[0], opp_shot_t, opp_shot_y,
            best_opp_ball_tti, best_my_out_tti, gk_tti, gk_ix, gk_iy, raw_fixo_x
        )
        inputs[0] = gk_in
        curves[0] = gk_cv

        # Check rebound poachers for Shot-for-Rebound
        poacher_in_box = (
            (my_players[spalo_slot].x > 440.0 and abs(my_players[spalo_slot].y) < 165.0)
            or (my_players[support_slot].x > 440.0 and abs(my_players[support_slot].y) < 165.0)
        )
        rebound_ready = poacher_in_box and bx > 340.0
        opp_ball_dist = min((_hypot(op.x - bx, op.y - by) for op in state.opp_players), default=999.0)
        in_attack_corner = bx > pw - 190.0 and abs(by) > gh + 8.0

        # Precompute best pass option from current ball position
        pass_slot, pass_lx, pass_ly, pass_val, is_cutback = self._best_pass_target(
            bx, by, best_car, spalo_slot, my_players, state.opp_players, opp_gk, pw, ph, gh
        )

        # --- Outfield Roles ---
        for p in outfield:
            s = p.slot
            attr = mem.attrs[s]
            can_kick_now = sdk.can_kick(p.x, p.y, bx, by, kick_cooldown=p.kick_cooldown)

            if s == best_car:
                car_tti = tti_t[s]
                ix = tti_x[s]
                iy = tti_y[s]
                in_def_danger = bx < -280.0 and best_opp_ball_tti <= car_tti + 9
                contested_race = best_opp_ball_tti <= car_tti + 4

                # 1. Decide desired aim vector BEFORE approaching so we line up velocity-compensated strike!
                want_pass = False
                if in_def_danger:
                    if pass_slot != -1 and pass_lx > bx + 85.0:
                        aim_x, aim_y = pass_lx, pass_ly
                        want_pass = True
                    else:
                        # Escape to flank with fewer opponents!
                        top_cnt = sum(1 for op in state.opp_players if op.x < 100.0 and op.y < 0.0)
                        bot_cnt = sum(1 for op in state.opp_players if op.x < 100.0 and op.y >= 0.0)
                        flank_sign = -1.0 if top_cnt <= bot_cnt else 1.0
                        if abs(by) > 70.0:
                            flank_sign = 1.0 if by >= 0.0 else -1.0
                        aim_x = bx + 380.0
                        aim_y = _clamp(flank_sign * max(abs(by) * 1.1, 200.0), -ph + 36.0, ph - 36.0)
                elif in_attack_corner:
                    if pass_slot != -1:
                        aim_x, aim_y = pass_lx, pass_ly
                        want_pass = True
                    else:
                        aim_x = pw - 140.0
                        aim_y = -32.0 if by > 0.0 else 32.0
                elif bx > 140.0 and pass_slot != -1 and is_cutback and abs(by) > 55.0:
                    aim_x, aim_y = pass_lx, pass_ly
                    want_pass = True
                elif bx > 140.0:
                    # Proactive Banana-Approach Aiming: open corner away from GK, or outside post to whip around blocker!
                    opp_gky = opp_gk.y if opp_gk is not None else 0.0
                    corner_y = -(gh - 22.0) if opp_gky >= 0.0 else (gh - 22.0)
                    # Check if straight lane to corner_y is blocked
                    lane_clr = min(
                        (sdk.segment_circle_clearance(ix, iy, pw, corner_y, op.x, op.y, PR + BR + 4.0)
                         for op in state.opp_players if op is not opp_gk),
                        default=99.0,
                    )
                    if lane_clr < 10.0 and bx > 200.0:
                        # Offset approach outward to tee up In-Swinger Banana curler around blocker!
                        aim_y = _clamp(corner_y + (38.0 if corner_y > 0.0 else -38.0), -ph + 40.0, ph - 40.0)
                    else:
                        aim_y = corner_y
                    aim_x = pw
                elif pass_slot != -1 and bx > -320.0 and (opp_ball_dist < 120.0 or pass_val > 2.2):
                    aim_x, aim_y = pass_lx, pass_ly
                    want_pass = True
                else:
                    # Half-space progression
                    wing_aim = ws * 190.0 if abs(iy) < 130.0 else iy * 0.8
                    aim_x, aim_y = min(pw - 80.0, ix + 340.0), wing_aim

                gx = aim_x - ix
                gy = aim_y - iy
                gl = max(_hypot(gx, gy), 1e-4)
                aim_nx, aim_ny = gx / gl, gy / gl

                if not we_have_control and bx < 220.0 and abs(by) > 55.0:
                    shadow_y = -0.18 if by > 0.0 else 0.18
                    sl = _hypot(aim_nx, aim_ny + shadow_y)
                    strike_nx, strike_ny = aim_nx / sl, (aim_ny + shadow_y) / sl
                else:
                    strike_nx, strike_ny = _vel_comp_dir(aim_nx, aim_ny, bvx, bvy, 7.2)

                # Approach / Carry-to-Rocket Drive-Through!
                strike_dist = PR + BR * 0.70
                behind_ball = (ix - p.x) * strike_nx + (iy - p.y) * strike_ny
                perp_err = abs((p.x - ix) * (-strike_ny) + (p.y - iy) * strike_nx)
                dist_ball = _hypot(bx - p.x, by - p.y)

                if behind_ball > -3.0:
                    if perp_err < 16.0 and dist_ball < 90.0:
                        tx, ty = ix + strike_nx * 6.0, iy + strike_ny * 6.0
                        tau = 1.9 if contested_race else 2.3
                    else:
                        tx, ty = ix - strike_nx * strike_dist, iy - strike_ny * strike_dist
                        tau = 2.4 if contested_race else 3.2
                else:
                    side_sign = -1.0 if p.y < iy else 1.0
                    if abs(p.y - iy) < 8.0:
                        side_sign = -1.0 if iy > 0.0 else 1.0
                    max_y = min(ph + 26.0, max(ph - 12.0, abs(iy) + 14.0))
                    if iy + side_sign * 38.0 > max_y:
                        side_sign = -1.0
                    elif iy + side_sign * 38.0 < -max_y:
                        side_sign = 1.0
                    arc_r = PR + BR + (22.0 if bx < -480.0 else 16.0)
                    tx = ix - strike_nx * (strike_dist + 10.0) - strike_ny * (side_sign * arc_r)
                    ty = iy - strike_ny * (strike_dist + 10.0) + strike_nx * (side_sign * arc_r)
                    tau = 3.0

                max_y_clamp = min(ph + 26.0, max(ph - 12.0, abs(iy) + 14.0))
                tx = _clamp(tx, -pw + 14.0, pw + 10.0)
                ty = _clamp(ty, -max_y_clamp, max_y_clamp)

                need_sprint = False
                if opp_breakaway and p.stamina_ratio > 0.40:
                    need_sprint = True
                elif contested_race and p.stamina_ratio > 0.78 and dist_ball > 36.0:
                    need_sprint = True
                elif bx > 340.0 and safe_possession and p.stamina_ratio > 0.82 and dist_ball > 70.0:
                    need_sprint = True

                move_bits = _steer_pd(p.x, p.y, p.vx, p.vy, tx, ty, tau, 3.6 if need_sprint else 3.0, 1.5, need_sprint)

                # --- Kick Execution Gate (`cos_align` alignment!) ---
                if can_kick_now and dist_ball > 1e-4:
                    kx = (bx - p.x) / dist_ball
                    ky = (by - p.y) / dist_ball
                    vx_std = bvx + attr.max_kick_strength * kx
                    vy_std = bvy + attr.max_kick_strength * ky
                    v_mag = _hypot(vx_std, vy_std)

                    if not _is_own_goal_risk(bx, by, vx_std, vy_std, pw, gh):
                        # 1. Mourinho late corner-pin
                        if protect_lead and state.tick > 8400 and bx > 500.0 and abs(by) > 160.0:
                            inputs[s] = sdk.make_input(move_bits | INPUT_KICK, TIER_SOFT)
                            continue

                        # 2. Direct / Curved / Bank Goal Shot
                        if bx > 120.0 or mem.opp_gk_depth_ema > 95.0:
                            shot_sc, shot_tr, shot_cv = self._evaluate_shot(
                                p, attr, bx, by, bvx, bvy, b.omega, state.opp_players, opp_gk, pw, ph, gh, rebound_ready
                            )
                            min_shot_sc = 28.0 if (bx > 300.0 and (rebound_ready or opp_ball_dist < 80.0)) else 33.0
                            if shot_sc >= min_shot_sc:
                                inputs[s] = sdk.make_input(move_bits | INPUT_KICK, shot_tr)
                                curves[s] = shot_cv
                                continue

                        # 3. Urgent defensive clear or scrum pop-out
                        if in_def_danger and vx_std > 1.05:
                            use_pow = opp_ball_dist < 58.0 and p.stamina_ratio > 0.75
                            inputs[s] = sdk.make_input(move_bits | INPUT_KICK, TIER_POW if use_pow else TIER_STD)
                            continue
                        if opp_ball_dist < 42.0 and bspeed < 0.8 and vx_std > 0.65:
                            inputs[s] = sdk.make_input(move_bits | INPUT_KICK, TIER_STD)
                            continue

                        # 4. Aligned pass / cutback / progressive drive!
                        if v_mag > 0.8:
                            cos_align = (vx_std * aim_nx + vy_std * aim_ny) / v_mag
                            urgent = opp_ball_dist < 60.0 or best_opp_ball_tti <= car_tti + 3
                            req_cos = 0.76 if urgent else 0.85
                            if cos_align >= req_cos:
                                if want_pass:
                                    p_dist = _hypot(aim_x - bx, aim_y - by)
                                    p_tier = TIER_SOFT if p_dist < 110.0 else (TIER_MED if p_dist < 285.0 else TIER_STD)
                                    # Bend pass around pinching defender
                                    p_cv = 0
                                    if p.stamina >= 0.32 and p_dist >= 140.0:
                                        ux, uy = (aim_x - bx) / p_dist, (aim_y - by) / p_dist
                                        for op in state.opp_players:
                                            if sdk.segment_circle_clearance(bx, by, aim_x, aim_y, op.x, op.y, PR + BR + 22.0) < 0.0:
                                                side = ux * (op.y - by) - uy * (op.x - bx)
                                                p_cv = -55 if side > 0.0 else 55
                                                break
                                    inputs[s] = sdk.make_input(move_bits | INPUT_KICK, p_tier)
                                    curves[s] = p_cv
                                    continue
                                elif urgent or bx < -120.0:
                                    inputs[s] = sdk.make_input(move_bits | INPUT_KICK, TIER_STD if bx < 80.0 else TIER_MED)
                                    continue

                inputs[s] = move_bits

            elif s == best_fixo:
                if bx < -250.0 and abs(by) > 155.0:
                    tx = _clamp(bx - 105.0, -pw + 82.0, -435.0)
                    ty = _clamp(by * 0.28, -58.0, 58.0)
                    need_sprint = p.stamina_ratio > 0.56 and p.x > tx + 85.0
                    deadband = 5.5
                else:
                    tx = raw_fixo_x
                    if danger_opp is not None and danger_opp.x < min(180.0, bx - 25.0):
                        tx = min(tx, max(-pw + 88.0, danger_opp.x - 45.0))
                        denom = max(danger_opp.x + pw, 40.0)
                        frac = _clamp((tx + pw) / denom, 0.15, 0.95)
                        ty = _clamp(0.55 * danger_opp.y * frac + 0.45 * _clamp(by * 0.40, -75.0, 75.0), -105.0, 105.0)
                    else:
                        ty = _clamp(by * 0.45, -95.0, 95.0) if bx < 40.0 else raw_fixo_y
                    need_sprint = p.stamina_ratio > 0.44 and (
                        (opp_breakaway and p.x > bx - 10.0)
                        or (bx < 55.0 and not we_have_control and p.x > max(tx + 30.0, bx - 20.0))
                    )
                    deadband = 8.0 if we_have_control else 6.0
                inputs[s] = _steer_pd(p.x, p.y, p.vx, p.vy, tx, ty, 5.5, 3.6 if need_sprint else 3.0, deadband, need_sprint)

            elif s == support_slot:
                if bx < -260.0 and not safe_possession:
                    # 2v1 box-edge support / wing relief outlet (never crowd GK & Fixo in goalmouth!)
                    if abs(by) > 150.0:
                        tx = _clamp(bx + 170.0, -480.0, -140.0)
                        ty = _clamp(ws * 195.0, -ph + 35.0, ph - 35.0)
                    else:
                        tx = _clamp(bx + 85.0, -560.0, -160.0)
                        ty = _clamp(by + ws * 75.0, -ph + 45.0, ph - 45.0)
                    deadband = 6.0
                    need_sprint = False
                elif not we_have_control and bx < 120.0:
                    tx = _clamp(bx - 40.0, -pw + 115.0, 260.0)
                    ty = _clamp(by - ws * 48.0, -ph + 35.0, ph - 35.0)
                    deadband = 6.0
                    need_sprint = opp_breakaway and p.stamina_ratio > 0.72 and p.x > bx + 110.0
                elif mem.last_kicker_slot == s and mem.rotation_timer < 38 and bx < 450.0 and safe_possession:
                    tx = _clamp(bx + 150.0, -180.0, 560.0)
                    ty = _clamp(-ws * 45.0, -130.0, 130.0)
                    deadband = 7.0
                    need_sprint = False
                elif bx >= 330.0:
                    tx = _clamp(bx + 45.0, 390.0, 585.0)
                    ty = _clamp(ws * 105.0, -ph + 40.0, ph - 40.0)
                    deadband = 7.0
                    need_sprint = False
                else:
                    tx = _clamp(bx + 165.0, -160.0, 520.0)
                    ty = _clamp(ws * max(185.0, abs(by) + 120.0), -ph + 30.0, ph - 30.0)
                    deadband = 8.0
                    need_sprint = False
                inputs[s] = _steer_pd(p.x, p.y, p.vx, p.vy, tx, ty, 6.0, 3.6 if need_sprint else 3.0, deadband, need_sprint)

            else:
                # spalo_slot — Seed 1: Asymmetric Weak-Side Segundo Palo & Weak-Slot Guard
                if bx < -290.0 and not safe_possession:
                    # Drop into weak slot (-58u) to shut down cross-box tap-ins without crowding GK!
                    tx = _clamp(max(bx + 15.0, -pw + 120.0), -pw + 120.0, -240.0)
                    ty = _clamp(-ws * 58.0, -120.0, 120.0)
                    deadband = 6.0
                    need_sprint = False
                elif not we_have_control and bx < -40.0:
                    # Mid-block counter outlet ready to spring forward on clearance!
                    tx = _clamp(bx + 210.0, -300.0, 140.0)
                    ty = _clamp(-ws * 145.0, -195.0, 195.0)
                    deadband = 9.0
                    need_sprint = False
                elif bx >= 380.0 or (bvx > 1.5 and bx > 140.0):
                    # Attack shot live or deep overload -> stay slightly goal-facing (-X of ball) at Segundo Palo!
                    tx = _clamp(min(bx - 12.0, 625.0), 515.0, pw - 75.0)
                    ty = -ws * (gh - 22.0)
                    deadband = 6.0
                    need_sprint = p.stamina_ratio > 0.78 and _hypot(tx - p.x, ty - p.y) > 75.0
                elif bx >= 150.0:
                    tx = _clamp(bx + 175.0, 440.0, 615.0)
                    ty = -ws * (gh + 12.0)
                    deadband = 8.0
                    need_sprint = p.stamina_ratio > 0.82 and _hypot(tx - p.x, ty - p.y) > 110.0
                else:
                    tx = _clamp(bx + 150.0, -100.0, 400.0)
                    ty = -ws * 225.0
                    deadband = 9.0
                    need_sprint = False
                inputs[s] = _steer_pd(p.x, p.y, p.vx, p.vy, tx, ty, 5.5, 3.6 if need_sprint else 3.0, deadband, need_sprint)

        return (inputs, curves)


_ENGINE: SirocoEngine | None = None


def _init_fn(cfg: sdk.InitConfig) -> None:
    global _ENGINE
    _ENGINE = SirocoEngine(cfg)


def _reset_fn(match_ids: list[int], cfg: sdk.InitConfig) -> None:
    if _ENGINE is not None:
        _ENGINE.reset_matches(match_ids)


def _step_fn(state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
    assert _ENGINE is not None
    return _ENGINE.step(state, cfg)


if __name__ == "__main__":
    sdk.run_bot(TEAM_NAME, ROSTER, _step_fn, reset_fn=_reset_fn, init_fn=_init_fn)
