"""Tournament v7 Head Coach submission for team_05 — BandaTempoFC.

Synthesizes four tactical pillars from scratch on top of `haxball_sdk.py`:
  1. Hockey Dump-and-Chase & Wall-English Billiards (forward-english sideline
     bank shots, backboard caroms, and outward-only board-rim relief clears).
  2. Set-Piece Kickoff & Dead-Ball Specialist (MEDIUM-weighted 3-play kickoff
     playbook feeding ahead of opponent Fixo + zero-sprint defensive trap).
  3. Tempo Control & Fatigue-Exploit Possession (Golden Stamina Band 0.78+
     micro-burst discipline, O(1) PD active-rest deadbands, 4-tier kick economy,
     live opponent fatigue targeting, and late-lead SOFT corner-pinning).
  4. High-Press Gegenpressing & Stamina Waves (55-tick possession-loss triggered
     F1/F2 angled wall-trap bursts, stamina-wave rotation, attacking-third
     box occupancy, and anti-counter Fixo rest-defense).
"""

from __future__ import annotations

import gc
import math
import sys
from pathlib import Path

SDK_DIR = Path(__file__).resolve().parent.parent
if str(SDK_DIR) not in sys.path:
    sys.path.insert(0, str(SDK_DIR))

import haxball_sdk as sdk  # noqa: E402

TEAM_NAME = "BandaTempoFC"

# Zero-sum 6-stat roster (all 5 slots sum to 0.00):
#   Slot 0: Cannon Sweeper GK (0.1885 sprint / 6.50 kick / -0.40 regen)
#   Slot 1: 1.25-Stamina Cannon Fixo Anchor (0.143 / 6.50 kick)
#   Slot 2: 1.10-Stamina Cannon Pressing Pivot (0.1625 sprint / 6.50 kick)
#   Slot 3: 1.10-Stamina Cannon-Finesse Wing Finisher Top (6.50 kick / 0.57 spin)
#   Slot 4: 1.10-Stamina Cannon-Finesse Wing Finisher Bot (6.50 kick / 0.57 spin)
ROSTER: list[dict[str, float]] = [
    {"cruise": 1.00, "sprint": 0.40, "kick": 1.00, "stamina": -1.00, "regen": -0.40, "finesse": -1.00},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 1.00, "regen": -1.00, "finesse": -1.00},
    {"cruise": 1.00, "sprint": -0.40, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -1.00},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40},
]

_D = sdk.PLAYER_DAMPING
COAST_LUT: list[float] = [0.0] * 65
ACCEL_REACH_LUT: list[float] = [0.0] * 65
_vc = 1.0
_pc = 0.0
_va = 0.0
_pa = 0.0
for _i in range(1, 65):
    _vc *= _D
    _pc += _vc
    COAST_LUT[_i] = _pc
    _va = (_va + 1.0) * _D
    _pa += _va
    ACCEL_REACH_LUT[_i] = _pa

_INPUT_NONE = sdk.INPUT_NONE
_INPUT_UP = sdk.INPUT_UP
_INPUT_DOWN = sdk.INPUT_DOWN
_INPUT_LEFT = sdk.INPUT_LEFT
_INPUT_RIGHT = sdk.INPUT_RIGHT
_INPUT_KICK = sdk.INPUT_KICK
_INPUT_SPRINT = sdk.INPUT_SPRINT
_TIER_STD = sdk.KICK_TIER_STANDARD
_TIER_SOFT = sdk.KICK_TIER_SOFT
_TIER_MED = sdk.KICK_TIER_MEDIUM
_TIER_PWR = sdk.KICK_TIER_POWER
_KICK_MULTS = sdk.KICK_POWER_MULTS
_KICK_COSTS = sdk.KICK_STAMINA_COSTS
_PLAYER_R = sdk.PLAYER_RADIUS
_BALL_R = sdk.BALL_RADIUS
_KICK_REACH = _PLAYER_R + _BALL_R + sdk.KICK_MARGIN  # 29.0
_MIN_FAT_ACC = sdk.MIN_FATIGUE_ACCEL_MULT
_MIN_FAT_KICK = sdk.MIN_FATIGUE_KICK_MULT
_BALL_DAMP = sdk.BALL_DAMPING
_MAG_C = sdk.MAGNUS_COEF
_SPIN_DAMP = sdk.SPIN_DAMPING
_WALL_RET = sdk.WALL_SPIN_RETENTION
_WALL_ENG = sdk.WALL_ENGLISH_COEF
_SPIN_CARRY = sdk.KICK_SPIN_CARRYOVER
_MAX_CURVE_COST = sdk.MAX_CURVE_STAMINA_COST
_POST_R = sdk.GOALPOST_RADIUS
_TAN_22_5 = 0.41421356237309503
_HYPOT = math.hypot
_SQRT = math.sqrt


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def steer_pd(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    *,
    arrive_tau: float = 2.5,
    max_speed: float = 3.6,
    deadband: float = 1.6,
    sprint: bool = False,
) -> int:
    """O(1) physics-exact PD steering with active-rest deadband and zero pursuit braking."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    if d2 <= deadband * deadband and (pvx * pvx + pvy * pvy) < 0.04:
        return _INPUT_NONE

    dist = _SQRT(d2)
    if dist < 1e-6:
        return _INPUT_NONE
    speed = dist / arrive_tau
    if speed > max_speed:
        speed = max_speed
    inv_d = speed / dist
    ax = dx * inv_d - pvx * _D
    ay = dy * inv_d - pvy * _D
    if ax * ax + ay * ay < 1e-5:
        return _INPUT_NONE

    aax = abs(ax)
    aay = abs(ay)
    bits = 0
    if aax > aay * _TAN_22_5:
        bits |= _INPUT_RIGHT if ax > 0.0 else _INPUT_LEFT
    if aay > aax * _TAN_22_5:
        bits |= _INPUT_DOWN if ay > 0.0 else _INPUT_UP
    if sprint and bits:
        bits |= _INPUT_SPRINT
    return bits


def vel_comp_kick_dir(
    aim_nx: float,
    aim_ny: float,
    bvx: float,
    bvy: float,
    kick_imp: float,
) -> tuple[float, float]:
    """Unit strike normal u so (bvel + kick_imp * u) aligns with (aim_nx, aim_ny)."""
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny
    inv_imp = 1.0 / max(1.0, kick_imp)
    ux_p = -v_perp_x * inv_imp
    uy_p = -v_perp_y * inv_imp
    um = _HYPOT(ux_p, uy_p)
    if um > 0.72:
        sc = 0.72 / um
        ux_p *= sc
        uy_p *= sc
        um = 0.72
    u_par = _SQRT(max(0.01, 1.0 - um * um))
    ux = u_par * aim_nx + ux_p
    uy = u_par * aim_ny + uy_p
    ul = max(1e-6, _HYPOT(ux, uy))
    return ux / ul, uy / ul


def lane_blocked(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opps: list[sdk.PlayerView],
    corridor_r: float = 22.0,
) -> float:
    """Fast blockage score (0.0 = clear, >= 1.0 = blocked)."""
    abx = bx - ax
    aby = by - ay
    ab2 = abx * abx + aby * aby
    if ab2 < 1e-6:
        return 0.0
    inv_ab = 1.0 / ab2
    blk = 0.0
    for op in opps:
        pox = op.x + op.vx * 4.5
        poy = op.y + op.vy * 4.5
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_ab
        if 0.04 < t < 0.98:
            dx = pox - (ax + abx * t)
            dy = poy - (ay + aby * t)
            d2 = dx * dx + dy * dy
            eff_r = corridor_r + t * 20.0
            if d2 < eff_r * eff_r:
                blk += 1.0 - _SQRT(d2) / eff_r
    return blk


class MatchMem:
    """Per-match tactical memory & live opponent scouting."""

    __slots__ = (
        "opp_gk_slot",
        "opp_gk_max_spd",
        "opp_gk_accel_est",
        "opp_avg_x",
        "last_touch_us",
        "gegenpress_ticks",
        "rebound_ticks",
        "prev_phase",
        "kickoff_seq",
        "kickoff_timer",
        "ko_follow_ticks",
        "ko_wing_slot",
        "primary_slot",
        "fixo_slot",
    )

    def __init__(self) -> None:
        self.opp_gk_slot: int = 0
        self.opp_gk_max_spd: float = 3.2
        self.opp_gk_accel_est: float = 0.165
        self.opp_avg_x: float = 120.0
        self.last_touch_us: bool = False
        self.gegenpress_ticks: int = 0
        self.rebound_ticks: int = 0
        self.prev_phase: int = -1
        self.kickoff_seq: int = 0
        self.kickoff_timer: int = 0
        self.ko_follow_ticks: int = 0
        self.ko_wing_slot: int = 3
        self.primary_slot: int = 2
        self.fixo_slot: int = 1

    def reset(self) -> None:
        self.opp_gk_slot = 0
        self.opp_gk_max_spd = 3.2
        self.opp_gk_accel_est = 0.165
        self.opp_avg_x = 120.0
        self.last_touch_us = False
        self.gegenpress_ticks = 0
        self.rebound_ticks = 0
        self.prev_phase = -1
        self.kickoff_seq = 0
        self.kickoff_timer = 0
        self.ko_follow_ticks = 0
        self.ko_wing_slot = 3
        self.primary_slot = 2
        self.fixo_slot = 1


class BotBrain:
    """Stateful 60 FPS match controller."""

    def __init__(self) -> None:
        self.cfg: sdk.InitConfig | None = None
        self.predictor: sdk.BallPredictor | None = None
        self.own_attrs: list[sdk.PlayerAttributes] = [
            sdk.resolve_player_stats(w) for w in ROSTER
        ]
        self.matches: dict[int, MatchMem] = {}
        self.inputs: list[int] = [0] * 5
        self.curves: list[int] = [0] * 5
        self.my_intercepts: list[int] = [64] * 5
        self.opp_intercepts: list[int] = [64] * 5

    def on_init(self, cfg: sdk.InitConfig) -> None:
        self.cfg = cfg
        self.predictor = sdk.BallPredictor(cfg, max_ticks=64)
        self.own_attrs = [sdk.resolve_player_stats(w) for w in ROSTER]
        self.matches.clear()

    def on_reset(self, match_ids: list[int], cfg: sdk.InitConfig) -> None:
        for mid in match_ids:
            m = self.matches.get(mid)
            if m is not None:
                m.reset()
        gc.collect()

    def _get_mem(self, match_id: int) -> MatchMem:
        m = self.matches.get(match_id)
        if m is None:
            m = MatchMem()
            self.matches[match_id] = m
        return m

    def _fast_intercept(
        self,
        p: sdk.PlayerView,
        eff_accel: float,
        xs: list[float],
        ys: list[float],
        min_t: int,
        reach_r: float,
    ) -> int:
        px, py, pvx, pvy = p.x, p.y, p.vx, p.vy
        coast_lut = COAST_LUT
        reach_lut = ACCEL_REACH_LUT
        if (xs[0] - px) ** 2 + (ys[0] - py) ** 2 <= reach_r * reach_r and min_t == 0:
            return 0
        start_t = min_t if min_t > 1 else 1
        for t in range(start_t, 65, 2):
            cx = px + pvx * coast_lut[t]
            cy = py + pvy * coast_lut[t]
            mr = eff_accel * reach_lut[t] + reach_r
            dx = xs[t] - cx
            dy = ys[t] - cy
            if dx * dx + dy * dy <= mr * mr:
                if t > start_t:
                    t1 = t - 1
                    cx1 = px + pvx * coast_lut[t1]
                    cy1 = py + pvy * coast_lut[t1]
                    mr1 = eff_accel * reach_lut[t1] + reach_r
                    dx1 = xs[t1] - cx1
                    dy1 = ys[t1] - cy1
                    if dx1 * dx1 + dy1 * dy1 <= mr1 * mr1:
                        return t1
                return t
        return 64

    def _trace_shot(
        self,
        bx: float,
        by: float,
        nvx: float,
        nvy: float,
        nomega: float,
        pw: float,
        ph: float,
        gh: float,
        opp_gk: sdk.PlayerView,
        gk_accel_est: float,
        opps_out: list[sdk.PlayerView],
    ) -> tuple[bool, bool, bool, float, float, int]:
        """Trace kick 48 ticks: returns (own_goal_risk, scores_goal, bounced_side, y_goal, gk_margin, t_goal)."""
        x, y, vx, vy, omega = bx, by, nvx, nvy, nomega
        r = _BALL_R
        wall_lim_y = ph - r
        end_lim_x = pw - r
        goal_cross_x = pw + r
        own_goal_x = -pw + 16.0
        post_d_sq = (r + _POST_R) * (r + _POST_R)
        coast_lut = COAST_LUT
        reach_lut = ACCEL_REACH_LUT
        bounced_side = False

        if bx < -pw + 250.0 and vx < -1.0 and abs(by) < gh + 85.0:
            return True, False, False, by, -999.0, 64

        for t in range(1, 49):
            if omega != 0.0:
                k = _MAG_C * omega
                vx, vy = vx - k * vy, vy + k * vx
            x += vx
            y += vy

            if y < -wall_lim_y:
                y = -wall_lim_y
                if vy < 0.0:
                    pre_spd = _SQRT(vx * vx + vy * vy)
                    vy = -0.5 * vy
                    if omega != 0.0:
                        vx -= _WALL_ENG * omega * pre_spd
                        omega *= _WALL_RET
                    bounced_side = True
            elif y > wall_lim_y:
                y = wall_lim_y
                if vy > 0.0:
                    pre_spd = _SQRT(vx * vx + vy * vy)
                    vy = -0.5 * vy
                    if omega != 0.0:
                        vx += _WALL_ENG * omega * pre_spd
                        omega *= _WALL_RET
                    bounced_side = True

            if x > end_lim_x and (y < -gh or y > gh):
                py_post = -gh if y < 0.0 else gh
                if (pw - x) ** 2 + (py_post - y) ** 2 < post_d_sq:
                    return False, False, bounced_side, y, -999.0, t
                x = end_lim_x
                if vx > 0.0:
                    pre_spd = _SQRT(vx * vx + vy * vy)
                    vx = -0.5 * vx
                    if omega != 0.0:
                        vy -= _WALL_ENG * omega * pre_spd
                        omega *= _WALL_RET
            elif x < -end_lim_x and (y < -gh or y > gh):
                x = -end_lim_x
                if vx < 0.0:
                    pre_spd = _SQRT(vx * vx + vy * vy)
                    vx = -0.5 * vx
                    if omega != 0.0:
                        vy += _WALL_ENG * omega * pre_spd
                        omega *= _WALL_RET

            vx *= _BALL_DAMP
            vy *= _BALL_DAMP
            if omega != 0.0:
                omega *= _SPIN_DAMP

            if x < own_goal_x and abs(y) <= gh + 40.0:
                return True, False, bounced_side, y, -999.0, t

            if (t & 1) == 0 and t >= 4:
                mr = 0.085 * reach_lut[t] + 22.0
                mr_sq = mr * mr
                ct = coast_lut[t]
                for op in opps_out:
                    if (x - (op.x + op.vx * ct)) ** 2 + (y - (op.y + op.vy * ct)) ** 2 <= mr_sq:
                        return False, False, bounced_side, y, -999.0, t

            if x >= goal_cross_x and abs(y) <= gh - 4.0:
                ct = coast_lut[t]
                g_cx = opp_gk.x + opp_gk.vx * ct
                g_cy = opp_gk.y + opp_gk.vy * ct
                gk_reach = gk_accel_est * reach_lut[t] + 22.0
                gk_margin = _HYPOT(x - g_cx, y - g_cy) - gk_reach
                return False, True, bounced_side, y, gk_margin, t

        return False, False, bounced_side, y, -999.0, 48

    def _choose_curve_shot(
        self,
        p: sdk.PlayerView,
        attrs: sdk.PlayerAttributes,
        bx: float,
        by: float,
        bvx: float,
        bvy: float,
        b_omega: float,
        dir_x: float,
        dir_y: float,
        pw: float,
        ph: float,
        gh: float,
        opp_gk: sdk.PlayerView,
        gk_accel_est: float,
        opps_out: list[sdk.PlayerView],
        rebound_ready: bool,
        opp_close: float,
        sweeper_exposed: bool,
    ) -> tuple[bool, int, int]:
        """High-xG curve & wall-english shot selector."""
        s_ratio = p.stamina_ratio
        kick_fat = _MIN_FAT_KICK + (1.0 - _MIN_FAT_KICK) * s_ratio
        base_kick = attrs.max_kick_strength * kick_fat
        max_spin = attrs.max_spin_impulse
        curve_cost_eff = _MAX_CURVE_COST * attrs.curve_stamina_cost_mult
        stam = p.stamina

        tier = _TIER_PWR if (s_ratio >= 0.62 and bx > 320.0) else _TIER_STD
        imp = base_kick * _KICK_MULTS[tier]
        nvx = bvx + dir_x * imp
        nvy = bvy + dir_y * imp
        v_mag = _HYPOT(nvx, nvy)

        og0, g0, _, _, gm0, _ = self._trace_shot(
            bx, by, nvx, nvy, b_omega * _SPIN_CARRY, pw, ph, gh, opp_gk, gk_accel_est, opps_out
        )
        if og0:
            return False, 0, 0

        if g0 and (gm0 > 14.0 or (bx > 455.0 and v_mag > 6.5) or (bx > 525.0 and v_mag > 5.0)):
            return True, tier, 0

        best_sc = -1e9
        best_crv = 0
        best_tier = tier
        cands: list[tuple[int, int]] = [(tier, 0)]
        if s_ratio >= 0.54 and bx > 240.0:
            cands.extend([(tier, -60), (tier, 60), (tier, -100), (tier, 100)])
        if tier == _TIER_PWR and s_ratio < 0.72:
            cands.extend([(_TIER_STD, -65), (_TIER_STD, 65)])

        for tr, crv in cands:
            tc = _KICK_COSTS[tr]
            rst = max(0.0, stam - tc)
            c_req = abs(crv) / 100.0
            if c_req > 0.0 and curve_cost_eff > 1e-6:
                act = min(c_req, rst / curve_cost_eff)
                cc = act * curve_cost_eff
            else:
                act = c_req
                cc = 0.0
            im = base_kick * _KICK_MULTS[tr]
            vx_c = bvx + dir_x * im
            vy_c = bvy + dir_y * im
            dw = (act * max_spin) if crv > 0 else (-act * max_spin if crv < 0 else 0.0)
            om_c = _clamp(b_omega * _SPIN_CARRY + dw, -1.0, 1.0)
            og, hits, bside, yg, gm, tg = self._trace_shot(
                bx, by, vx_c, vy_c, om_c, pw, ph, gh, opp_gk, gk_accel_est, opps_out
            )
            if og or not hits:
                continue
            vm_c = _HYPOT(vx_c, vy_c)
            unsaveable = (gm > 6.0 and bx > 290.0) or (gm > 14.0 and bx > 210.0) or (sweeper_exposed and gm > 0.0)
            close_rk = (bx > 455.0 and vm_c > 5.8) or (bx > 525.0 and vm_c > 4.8)
            reb_ok = rebound_ready and bx > 395.0 and vm_c > 5.6 and gm > -12.0
            press_ok = bx > 380.0 and opp_close < 58.0 and gm > -6.0
            if not (unsaveable or close_rk or reb_ok or press_ok):
                continue
            sc = gm * 22.0 + (gh - abs(yg)) * 4.0 - tg * 6.0 - (tc + cc) * 220.0 + (110.0 if bside else 0.0)
            if sc > best_sc:
                best_sc = sc
                best_crv = crv
                best_tier = tr

        if best_sc > -1e8:
            return True, best_tier, best_crv
        return False, 0, 0

    def _gk_angle_bisector(self, bx: float, by: float, bvx: float, bvy: float, pw: float, gh: float) -> tuple[float, float]:
        p1x, p1y = -pw, -gh + 10.0
        p2x, p2y = -pw, gh - 10.0
        d1x, d1y = p1x - bx, p1y - by
        d2x, d2y = p2x - bx, p2y - by
        l1 = max(1.0, _HYPOT(d1x, d1y))
        l2 = max(1.0, _HYPOT(d2x, d2y))
        bx_u = d1x / l1 + d2x / l2
        by_u = d1y / l1 + d2y / l2
        bl = max(1e-4, _HYPOT(bx_u, by_u))
        bx_u /= bl
        by_u /= bl

        ball_dist = _HYPOT(bx + pw, by)
        if bx < -260.0:
            depth = _clamp(20.0 + (ball_dist - 110.0) * 0.060, 18.0, 38.0)
        else:
            depth = _clamp(25.0 + (ball_dist - 240.0) * 0.045, 23.0, 56.0)
        if bvx < -1.75:
            depth = max(18.0, depth - 10.0)

        tx = -pw + depth
        if bx_u < -1e-3 and bx > tx:
            ty = by + by_u * ((tx - bx) / bx_u)
        else:
            ty = by * (depth / max(40.0, ball_dist))
        return tx, _clamp(ty + bvy * 4.8, -gh + 15.5, gh - 15.5)

    def _best_goal_aim(
        self,
        ix: float,
        iy: float,
        opps_out: list[sdk.PlayerView],
        opp_gk: sdk.PlayerView,
        gk_accel_est: float,
        pw: float,
        ph: float,
        gh: float,
        rebound_bias: bool,
    ) -> tuple[float, float, float, float]:
        """Choose best (aim_x, aim_y, blk, gk_margin) including proactive banana/wall-bank offsets."""
        safe_y = gh - _POST_R - _BALL_R - 1.2
        c_far = safe_y - 6.0
        c_hi = safe_y * 0.62
        cands = (-c_far, -c_hi, 0.0, c_hi, c_far)

        gk_y = opp_gk.y
        gk_vy = opp_gk.vy
        dist_g = max(35.0, pw - ix)
        t_fl = int(_clamp(dist_g / 6.2, 3.0, 48.0))
        pred_gk_y = _clamp(gk_y + gk_vy * COAST_LUT[min(t_fl, 14)], -safe_y, safe_y)
        gk_reach = gk_accel_est * ACCEL_REACH_LUT[min(t_fl, 64)] + 19.0

        best_y = 0.0
        best_cost = 1e9
        best_blk = 1e9
        best_margin = -999.0
        for cy in cands:
            blk = lane_blocked(ix, iy, pw, cy, opps_out, 21.0)
            gk_dist = abs(cy - pred_gk_y)
            margin = gk_dist - gk_reach
            gk_pen = max(0.0, (68.0 - gk_dist) / 68.0) * 1.05
            unsav = -0.55 if margin > 6.0 else 0.0
            cb = -0.14 * (abs(cy) / max(1.0, safe_y))
            reb = -0.18 if (rebound_bias and iy * cy < 0.0 and abs(cy) > 25.0) else 0.0
            cost = blk + gk_pen + cb + unsav + reb
            if cost < best_cost:
                best_cost = cost
                best_y = cy
                best_blk = blk
                best_margin = margin

        aim_x = pw
        aim_y = best_y
        if best_blk > 0.35 and ix > 150.0:
            if abs(iy) > 135.0:
                wall_y = -ph if iy < 0.0 else ph
                aim_y = 2.0 * wall_y - best_y * 0.5
            else:
                aim_y = (gh + 26.0) if best_y >= 0.0 else -(gh + 26.0)

        return aim_x, aim_y, best_blk, best_margin

    def step(self, state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
        mem = self._get_mem(state.match_id)
        if state.tick <= 1:
            mem.reset()

        inputs = self.inputs
        curves = self.curves
        for i in range(5):
            inputs[i] = _INPUT_NONE
            curves[i] = 0

        if state.is_goal_scored or state.is_finished:
            mem.prev_phase = state.phase
            return inputs, curves

        pw = cfg.pitch_half_width
        ph = cfg.pitch_half_height
        gh = cfg.goal_half_height
        ball = state.ball
        bx, by, bvx, bvy, b_omega = ball.x, ball.y, ball.vx, ball.vy, ball.omega
        bspeed = _HYPOT(bvx, bvy)
        my_ps = state.my_players
        opps = state.opp_players
        attrs_list = self.own_attrs

        if state.phase != mem.prev_phase:
            if state.is_our_kickoff or state.is_opp_kickoff:
                mem.kickoff_seq = (state.match_id + state.my_score + state.opp_score) % 3
                mem.kickoff_timer = 0
                mem.ko_follow_ticks = 0
            elif mem.prev_phase in (sdk.PHASE_KICKOFF_RED, sdk.PHASE_KICKOFF_BLUE):
                mem.ko_follow_ticks = 32
            mem.prev_phase = state.phase

        opp_gk = opps[0]
        best_gk_d = 1e9
        opp_x_sum = 0.0
        for op in opps:
            opp_x_sum += op.x
            d_gk = _HYPOT(pw - op.x, op.y)
            if d_gk < best_gk_d:
                best_gk_d = d_gk
                opp_gk = op
        mem.opp_gk_slot = opp_gk.slot
        opps_out = [op for op in opps if op is not opp_gk]
        gk_spd = opp_gk.speed
        if gk_spd > mem.opp_gk_max_spd:
            mem.opp_gk_max_spd = gk_spd
        mem.opp_gk_accel_est = _clamp(mem.opp_gk_max_spd * 0.0416667, 0.145, 0.180)
        mem.opp_avg_x = mem.opp_avg_x * 0.98 + (opp_x_sum * 0.2) * 0.02

        min_my_ball = 999.0
        min_opp_ball = 999.0
        for p in my_ps:
            d = _HYPOT(p.x - bx, p.y - by)
            if d < min_my_ball:
                min_my_ball = d
        for op in opps:
            d = _HYPOT(op.x - bx, op.y - by)
            if d < min_opp_ball:
                min_opp_ball = d

        us_near = min_my_ball < min_opp_ball - 4.0 and min_my_ball < 48.0
        opp_near = min_opp_ball < min_my_ball - 4.0 and min_opp_ball < 48.0
        if us_near:
            if not mem.last_touch_us and bx > 200.0 and bvx > 3.5:
                mem.rebound_ticks = 32
            mem.last_touch_us = True
            mem.gegenpress_ticks = 0
        elif opp_near:
            if mem.last_touch_us and bx > -120.0:
                mem.gegenpress_ticks = 55
            mem.last_touch_us = False

        if mem.gegenpress_ticks > 0:
            mem.gegenpress_ticks -= 1
        if mem.rebound_ticks > 0:
            mem.rebound_ticks -= 1
        if mem.ko_follow_ticks > 0:
            mem.ko_follow_ticks -= 1

        # ------------------------------------------------------------------
        # SET-PIECE KICKOFF & OPPONENT RESTART TRAP
        # ------------------------------------------------------------------
        if state.is_our_kickoff:
            mem.kickoff_timer += 1
            play = mem.kickoff_seq
            wall_sign = -1.0 if by < 0.0 else 1.0
            taker = (
                my_ps[3]
                if _HYPOT(my_ps[3].x - bx, my_ps[3].y - by) <= _HYPOT(my_ps[4].x - bx, my_ps[4].y - by)
                else my_ps[4]
            )
            other_wing = my_ps[4] if taker.slot == 3 else my_ps[3]
            mem.ko_wing_slot = other_wing.slot

            for p in my_ps:
                s = p.slot
                if s == 0:
                    inputs[0] = steer_pd(p.x, p.y, p.vx, p.vy, -700.0, 0.0, arrive_tau=6.0, max_speed=3.0, deadband=10.0)
                elif s == 1:
                    inputs[1] = steer_pd(p.x, p.y, p.vx, p.vy, -250.0, 0.0, arrive_tau=6.0, max_speed=3.0, deadband=8.0)
                elif s == 2:
                    inputs[2] = steer_pd(p.x, p.y, p.vx, p.vy, -70.0, -wall_sign * 40.0, arrive_tau=5.0, max_speed=3.0, deadband=6.0)
                elif p is other_wing:
                    if play == 0:
                        inputs[s] = steer_pd(p.x, p.y, p.vx, p.vy, -12.0, wall_sign * 215.0, arrive_tau=4.0, max_speed=3.0, deadband=5.0)
                    elif play == 1:
                        inputs[s] = steer_pd(p.x, p.y, p.vx, p.vy, -12.0, -wall_sign * 165.0, arrive_tau=4.0, max_speed=3.0, deadband=5.0)
                    else:
                        inputs[s] = steer_pd(p.x, p.y, p.vx, p.vy, -15.0, -wall_sign * 135.0, arrive_tau=4.0, max_speed=3.0, deadband=5.0)
                else:
                    if play == 0:
                        tx_aim, ty_aim, crv, tier = 175.0, wall_sign * (ph - 10.0), int(wall_sign * 90), _TIER_MED
                    elif play == 1:
                        tx_aim, ty_aim, crv, tier = 165.0, -wall_sign * 155.0, 0, _TIER_MED
                    else:
                        tx_aim, ty_aim, crv, tier = 250.0, -wall_sign * 118.0, int(-wall_sign * 85), _TIER_MED
                    dx = tx_aim - bx
                    dy = ty_aim - by
                    d = max(1e-4, _HYPOT(dx, dy))
                    ax_n, ay_n = dx / d, dy / d
                    behind = (bx - p.x) * ax_n + (by - p.y) * ay_n
                    tx_t = (bx + ax_n * 6.0) if behind > -2.0 else (bx - ax_n * 22.0)
                    ty_t = (by + ay_n * 6.0) if behind > -2.0 else (by - ay_n * 22.0)
                    sp_ko = mem.kickoff_timer <= 18 and p.stamina_ratio > 0.88
                    bits = steer_pd(p.x, p.y, p.vx, p.vy, tx_t, ty_t, arrive_tau=1.9, max_speed=3.6, deadband=1.0, sprint=sp_ko)
                    if sdk.can_kick(p.x, p.y, bx, by, kick_cooldown=p.kick_cooldown) and (bx - p.x) > 4.0:
                        inputs[s] = sdk.make_input(bits | _INPUT_KICK, tier)
                        curves[s] = crv
                    else:
                        inputs[s] = bits
            return inputs, curves

        if state.is_opp_kickoff:
            targets_ko = (
                (-695.0, 0.0, 10.0),
                (-245.0, 0.0, 8.0),
                (-124.0, _clamp(by, -42.0, 42.0), 6.0),
                (-130.0, -168.0, 7.0),
                (-130.0, 168.0, 7.0),
            )
            for p in my_ps:
                tx, ty, db = targets_ko[p.slot]
                inputs[p.slot] = steer_pd(p.x, p.y, p.vx, p.vy, tx, ty, arrive_tau=5.5, max_speed=3.0, deadband=db)
            return inputs, curves

        # ------------------------------------------------------------------
        # PHASE_PLAYING: TRAJECTORY PREDICTION & INTERCEPTS
        # ------------------------------------------------------------------
        pred = self.predictor
        assert pred is not None
        pred.predict(bx, by, bvx, bvy, b_omega, ticks=64, stop_on_goal=False)
        xs, ys, vxs, vys = pred.xs, pred.ys, pred.vxs, pred.vys

        shot_t = -1
        shot_y = 0.0
        for t in range(1, 65):
            xt = xs[t]
            yt = ys[t]
            if xt <= -pw + 34.0 and vxs[t] < -0.15 and abs(yt) <= gh + 32.0:
                shot_t = t
                shot_y = yt
                break

        my_ints = self.my_intercepts
        best_mate_tti = 64
        best_out_tti = 64
        for p in my_ps:
            a_p = attrs_list[p.slot]
            fat = _MIN_FAT_ACC + (1.0 - _MIN_FAT_ACC) * p.stamina_ratio
            it = self._fast_intercept(p, a_p.cruise_accel * fat, xs, ys, p.kick_cooldown, _KICK_REACH)
            my_ints[p.slot] = it
            if it < best_mate_tti:
                best_mate_tti = it
            if p.slot != 0 and it < best_out_tti:
                best_out_tti = it

        opp_ints = self.opp_intercepts
        best_opp_t = 64
        for op in opps:
            fat_o = _MIN_FAT_ACC + (1.0 - _MIN_FAT_ACC) * op.stamina_ratio
            ot = self._fast_intercept(op, 0.125 * fat_o, xs, ys, op.kick_cooldown, _KICK_REACH)
            opp_ints[op.slot] = ot
            if ot < best_opp_t:
                best_opp_t = ot

        we_have_control = (best_out_tti <= best_opp_t + 2) and (
            bx > -480.0 or best_out_tti <= best_opp_t - 2
        )
        rem_ticks = 10800 - state.tick
        is_late_pin = (rem_ticks < 2400 and state.my_score > state.opp_score) or (
            rem_ticks < 3600 and state.my_score >= state.opp_score + 2
        )
        is_trailing_late = rem_ticks < 2400 and state.my_score < state.opp_score
        opp_deep_block = mem.opp_avg_x > 160.0
        in_attack_corner = (bx > pw - 195.0) and (abs(by) > gh + 6.0)

        # ------------------------------------------------------------------
        # ROLE ASSIGNMENT (Hysteresis + Stamina-Wave Rotation)
        # ------------------------------------------------------------------
        gk = my_ps[0]
        outfield = [my_ps[1], my_ps[2], my_ps[3], my_ps[4]]

        primary = outfield[0]
        best_p_sc = 1e9
        for p in outfield:
            t_int = my_ints[p.slot]
            wrong_pen = 3.5 if p.x > bx + 20.0 else 0.0
            stam_pen = (0.72 - p.stamina_ratio) * 14.0 if p.stamina_ratio < 0.72 else -p.stamina_ratio * 2.0
            hyst = -1.8 if p.slot == mem.primary_slot else 0.0
            if p.slot == 1 and bx > -260.0:
                stam_pen += 3.5
            elif p.slot == 1 and bx < -220.0 and abs(by) > 150.0:
                stam_pen += 7.0
            sc = t_int + wrong_pen + stam_pen + hyst
            if sc < best_p_sc:
                best_p_sc = sc
                primary = p
        mem.primary_slot = primary.slot

        others = [p for p in outfield if p is not primary]
        fixo = my_ps[1] if my_ps[1] is not primary else min(others, key=lambda c: c.x)
        mem.fixo_slot = fixo.slot

        wings = [p for p in others if p is not fixo]
        w0, w1 = wings[0], wings[1]
        if abs(w0.y - by) <= abs(w1.y - by):
            f2_supp, f3_weak = w0, w1
        else:
            f2_supp, f3_weak = w1, w0

        side_sign = 1.0 if by >= 0.0 else -1.0
        box_poachers = sum(1 for w in (f2_supp, f3_weak) if w.x > 440.0 and abs(w.y) < 165.0)
        rebound_ready = (box_poachers >= 1 and bx > 350.0) or mem.rebound_ticks > 0

        # ------------------------------------------------------------------
        # PASS / BANK-PASS / CUTBACK FINDER
        # ------------------------------------------------------------------
        pass_slot = -1
        pass_pt = (pw, 0.0)
        best_pass_val = 0.0
        pass_is_tapin = False
        pass_dist = 0.0
        pass_blk = 0.0

        if bx > -pw * 0.85:
            for m in outfield:
                if m is primary:
                    continue
                min_dx = -240.0 if in_attack_corner else (-55.0 if bx > 480.0 else (-20.0 if bx > 350.0 else 35.0))
                if m.x < bx + min_dx:
                    continue
                rdist = _HYPOT(m.x - bx, m.y - by)
                if rdist < 70.0 or rdist > 640.0:
                    continue
                t_lead = _clamp(rdist / 6.2, 3.0, 14.0)
                lx = _clamp(m.x + m.vx * t_lead, -pw + 45.0, pw - 32.0)
                ly = _clamp(m.y + m.vy * t_lead, -ph + 32.0, ph - 32.0)
                blk = lane_blocked(bx, by, lx, ly, opps_out, 21.5)
                aim_p = (lx, ly)
                max_blk = 0.76 if in_attack_corner else 0.56
                if blk >= max_blk:
                    best_b = None
                    best_bb = 0.48
                    for wy in (-ph + _BALL_R, ph - _BALL_R):
                        d1 = abs(wy - by)
                        d2 = abs(wy - ly)
                        if d1 < 22.0 or d2 < 22.0 or d1 + d2 > 440.0:
                            continue
                        wx = bx + (lx - bx) * (d1 / (d1 + 2.0 * d2))
                        b1 = lane_blocked(bx, by, wx, wy, opps_out, 20.5)
                        if b1 >= best_bb:
                            continue
                        b2 = lane_blocked(wx, wy, lx, ly, opps_out, 20.5)
                        if b1 + b2 < best_bb:
                            best_bb = b1 + b2
                            best_b = (wx, wy, best_bb)
                    if best_b is not None and rdist < 480.0 and lx > bx + 65.0:
                        aim_p = (best_b[0], best_b[1])
                        blk = best_b[2] + 0.14
                    else:
                        continue

                gb = min(
                    lane_blocked(lx, ly, pw, -(gh - 22.0), opps_out, 21.0),
                    lane_blocked(lx, ly, pw, (gh - 22.0), opps_out, 21.0),
                )
                recv_sp = min((_HYPOT(op.x - lx, op.y - ly) for op in opps), default=300.0)
                val = (lx - bx) * 0.0115 - blk * 2.1 - gb * 0.9 + min(recv_sp, 150.0) * 0.0095
                tapin = False
                if in_attack_corner and lx > pw - 290.0 and abs(ly) < gh + 48.0:
                    val += 5.0
                    tapin = True
                elif lx > 335.0 and abs(ly) < gh + 40.0 and abs(ly - opp_gk.y) > 52.0:
                    val += 3.8 + (1.5 if opp_gk.x < pw - 95.0 else 0.0)
                    tapin = True
                elif bx > 450.0 and abs(by) > 95.0 and lx > 360.0 and abs(ly) < 75.0 and gb < 0.45:
                    val += 3.4
                    tapin = True
                elif lx > 300.0 and abs(ly) < gh + 55.0:
                    val += 1.65
                if bx < 120.0 and lx > bx + 155.0 and recv_sp > 85.0 and blk < 0.36:
                    val += 1.65
                if (ly * by < -1800.0) and abs(ly - by) > 130.0 and recv_sp > 80.0 and lx > bx + 45.0:
                    val += 1.20
                if val > best_pass_val:
                    best_pass_val = val
                    pass_slot = m.slot
                    pass_pt = aim_p
                    pass_is_tapin = tapin
                    pass_dist = rdist
                    pass_blk = blk

        # ------------------------------------------------------------------
        # SLOT 0: GOALKEEPER (Cannon Sweeper + Stamina Discipline)
        # ------------------------------------------------------------------
        gk_attrs = attrs_list[0]
        gk_t = my_ints[0]
        gk_in_box = (bx < -pw + 125.0) and (abs(by) < gh + 28.0) and min_opp_ball > 68.0
        gk_fastest = gk_t <= best_mate_tti + 1 and gk_t <= best_opp_t + 2
        gk_opp_dist = min(_HYPOT(op.x - gk.x, op.y - gk.y) for op in opps)

        if shot_t > 0:
            save_t = max(1, min(shot_t, gk_t))
            if xs[save_t] > -pw + 85.0:
                tx_gk = -pw + 22.0
                ty_gk = _clamp(shot_y, -gh + 12.0, gh - 12.0)
            else:
                tx_gk = _clamp(xs[save_t] - 4.0, -pw + 18.0, -pw + 34.0)
                ty_gk = _clamp(ys[save_t], -gh + 12.0, gh - 12.0)
            sp_gk = shot_t <= 24 and gk.stamina_ratio > 0.25 and abs(ty_gk - gk.y) > 22.0
            bits_gk = steer_pd(gk.x, gk.y, gk.vx, gk.vy, tx_gk, ty_gk, arrive_tau=2.0, max_speed=4.68, deadband=1.5, sprint=sp_gk)
        elif gk_in_box and gk_fastest:
            if gk.x > bx - 2.0:
                flank = -22.0 if gk.y >= by else 22.0
                tx_gk = _clamp(bx - 16.0, -pw + 18.0, -pw + 105.0)
                ty_gk = _clamp(by + flank, -gh - 18.0, gh + 18.0)
            else:
                flank = -7.0 if ys[gk_t] >= 0.0 else 7.0
                tx_gk = _clamp(xs[gk_t] - 10.0, -pw + 18.0, -pw + 110.0)
                ty_gk = _clamp(ys[gk_t] + flank, -gh - 18.0, gh + 18.0)
            bits_gk = steer_pd(gk.x, gk.y, gk.vx, gk.vy, tx_gk, ty_gk, arrive_tau=2.4, max_speed=4.68, deadband=1.5, sprint=False)
        else:
            tx_gk, ty_gk = self._gk_angle_bisector(bx, by, bvx, bvy, pw, gh)
            dead_gk = 16.0 if bx > 0.0 else (11.0 if bx > -260.0 else 5.0)
            bits_gk = steer_pd(gk.x, gk.y, gk.vx, gk.vy, tx_gk, ty_gk, arrive_tau=5.0, max_speed=3.0, deadband=dead_gk)

        if sdk.can_kick(gk.x, gk.y, bx, by, kick_cooldown=gk.kick_cooldown):
            dx_b, dy_b = bx - gk.x, by - gk.y
            db = _HYPOT(dx_b, dy_b)
            if db > 1e-4:
                nx, ny = dx_b / db, dy_b / db
                gk_imp = gk_attrs.max_kick_strength * (_MIN_FAT_KICK + (1.0 - _MIN_FAT_KICK) * gk.stamina_ratio)
                vx_a, vy_a = bvx + gk_imp * nx, bvy + gk_imp * ny
                og, _, _, _, _, _ = self._trace_shot(bx, by, vx_a, vy_a, 0.0, pw, ph, gh, opp_gk, mem.opp_gk_accel_est, opps_out)
                if not og and vx_a > 0.75:
                    tier_gk = _TIER_PWR if (gk_opp_dist < 56.0 and gk.stamina_ratio >= 0.78) else _TIER_STD
                    bits_gk = sdk.make_input(bits_gk | _INPUT_KICK, tier_gk)
        inputs[0] = bits_gk

        # ------------------------------------------------------------------
        # PRIMARY / WAVE-1 BALL CARRIER & GEGENPRESS HUNTER
        # ------------------------------------------------------------------
        p_slot = primary.slot
        p_attrs = attrs_list[p_slot]
        p_t, ix, iy, ivx, ivy = my_ints[p_slot], xs[my_ints[p_slot]], ys[my_ints[p_slot]], vxs[my_ints[p_slot]], vys[my_ints[p_slot]]
        p_opp_dist = 999.0
        nearest_opp_stam = 1.0
        for op in opps:
            d = _HYPOT(op.x - primary.x, op.y - primary.y)
            if d < p_opp_dist:
                p_opp_dist = d
                nearest_opp_stam = op.stamina_ratio

        in_def_danger = (bx < -240.0) and (best_opp_t <= p_t + 14 or min_opp_ball < 105.0)
        opp_gk_off_line = opp_gk.x < pw - 102.0
        in_shoot_zone = ((bx > 180.0) or (opp_gk_off_line and bx > 10.0)) and (abs(by) < gh + 165.0) and (not in_attack_corner)
        aim_x, aim_y, shot_blk, gk_margin = self._best_goal_aim(ix, iy, opps_out, opp_gk, mem.opp_gk_accel_est, pw, ph, gh, rebound_ready)
        want_pass = False

        if is_late_pin and bx > 150.0:
            aim_x = pw - 35.0
            aim_y = (ph - 28.0) if by >= 0.0 else (-ph + 28.0)
        elif in_def_danger:
            if pass_slot != -1 and pass_pt[0] > bx + 100.0 and pass_blk < 0.45:
                aim_x, aim_y = pass_pt
                want_pass = True
            else:
                flank_s = 1.0 if by >= 0.0 else -1.0
                if abs(by) < 40.0:
                    tc = sum(1 for op in opps if op.x < 100.0 and op.y < 0.0)
                    bc = sum(1 for op in opps if op.x < 100.0 and op.y >= 0.0)
                    flank_s = -1.0 if tc <= bc else 1.0
                aim_x = bx + 420.0
                aim_y = _clamp(flank_s * max(abs(by) * 1.15, 210.0), -ph + 42.0, ph - 42.0)
        elif in_attack_corner:
            if pass_slot != -1:
                aim_x, aim_y = pass_pt
                want_pass = True
            else:
                aim_x = pw - 120.0
                aim_y = -42.0 if by > 0.0 else 42.0
        elif in_shoot_zone:
            if pass_slot != -1 and pass_is_tapin and abs(by) > 45.0 and not (bx > 505.0 and shot_blk < 0.30 and gk_margin > 6.0):
                aim_x, aim_y = pass_pt
                want_pass = True
            elif shot_blk > 0.48 and pass_slot != -1 and best_pass_val > 1.15 and not (rebound_ready and bx > 460.0 and shot_blk < 0.78):
                aim_x, aim_y = pass_pt
                want_pass = True
        elif pass_slot != -1 and bx > -240.0 and (min_opp_ball < 130.0 or (best_pass_val > 1.10 and pass_blk < 0.44)):
            aim_x, aim_y = pass_pt
            want_pass = True
        elif 100.0 < bx < 525.0 and shot_blk > 0.36 and min_opp_ball > 65.0:
            tb = lane_blocked(ix, iy, min(pw - 110.0, ix + 240.0), -145.0, opps_out, 25.0)
            bb = lane_blocked(ix, iy, min(pw - 110.0, ix + 240.0), 145.0, opps_out, 25.0)
            aim_x = min(pw - 95.0, ix + 250.0)
            aim_y = (-145.0 if tb <= bb else 145.0)
        else:
            aim_x, aim_y = pw, aim_y * 0.60

        gx, gy = aim_x - ix, aim_y - iy
        gl = max(1e-4, _HYPOT(gx, gy))
        aim_nx, aim_ny = gx / gl, gy / gl

        p_imp = p_attrs.max_kick_strength * (_MIN_FAT_KICK + (1.0 - _MIN_FAT_KICK) * primary.stamina_ratio)
        if not we_have_control and bx < 220.0 and abs(by) > 60.0:
            sy = -0.18 if by > 0.0 else 0.18
            sl = max(1e-4, _HYPOT(aim_nx, aim_ny + sy))
            snx, sny = aim_nx / sl, (aim_ny + sy) / sl
        else:
            snx, sny = vel_comp_kick_dir(aim_nx, aim_ny, ivx, ivy, p_imp)

        sdist = _PLAYER_R + _BALL_R * 0.70
        behind = (ix - primary.x) * snx + (iy - primary.y) * sny
        perp_err = abs((primary.x - ix) * (-sny) + (primary.y - iy) * snx)
        d_ball_p = _HYPOT(bx - primary.x, by - primary.y)

        if behind > -4.0:
            if perp_err < 16.0 and d_ball_p < 88.0:
                tx_p, ty_p = ix + snx * 6.0, iy + sny * 6.0
                tau_p = 1.9
            else:
                tx_p, ty_p = ix - snx * sdist, iy - sny * sdist
                tau_p = 2.4
        elif in_attack_corner and bx > pw - 85.0:
            # Corner endline guard: step inside ball along endline rather than arcing behind pw
            tx_p = ix - 16.0
            ty_p = iy - side_sign * 14.0
            tau_p = 2.4
        else:
            ss = -1.0 if primary.y < iy else 1.0
            if abs(primary.y - iy) < 8.0:
                ss = -1.0 if iy > 0.0 else 1.0
            arc_r = _PLAYER_R + _BALL_R + 18.0
            tx_p = ix - snx * (sdist + 12.0) - sny * (ss * arc_r)
            ty_p = iy - sny * (sdist + 12.0) + snx * (ss * arc_r)
            tau_p = 3.0

        tx_p = _clamp(tx_p, -pw - 35.0, pw + 35.0)
        ty_p = _clamp(ty_p, -ph - 25.0, ph + 25.0)

        gegen_on = mem.gegenpress_ticks > 0 and primary.stamina_ratio >= 0.76 and bx > -100.0
        race_close = abs(p_t - best_opp_t) <= 3 and bx > -260.0
        breakaway_on = bx > 240.0 and p_t >= 11 and best_opp_t >= p_t + 3 and opp_gk.x < pw - 55.0
        stam_edge = primary.stamina_ratio - nearest_opp_stam
        d_targ = _HYPOT(tx_p - primary.x, ty_p - primary.y)
        sp_p = False
        if primary.stamina_ratio >= 0.78:
            if (race_close and d_targ > 45.0) or (gegen_on and d_targ > 45.0) or (breakaway_on and d_targ > 50.0) or (stam_edge > 0.16 and bx > 120.0 and d_targ > 50.0):
                sp_p = True
            elif mem.rebound_ticks > 0 and bx > 380.0 and d_targ > 40.0:
                sp_p = True
        elif primary.stamina_ratio >= 0.50 and (bx < -450.0 or (bx > 450.0 and mem.rebound_ticks > 0)) and d_targ > 40.0:
            sp_p = True

        bits_p = steer_pd(primary.x, primary.y, primary.vx, primary.vy, tx_p, ty_p, arrive_tau=tau_p, max_speed=3.6, deadband=1.2, sprint=sp_p)

        if sdk.can_kick(primary.x, primary.y, bx, by, kick_cooldown=primary.kick_cooldown) and d_ball_p > 1e-4:
            nx, ny = (bx - primary.x) / d_ball_p, (by - primary.y) / d_ball_p
            vx_a, vy_a = bvx + p_imp * nx, bvy + p_imp * ny
            vm = _HYPOT(vx_a, vy_a)
            og_base, _, _, _, _, _ = self._trace_shot(bx, by, vx_a, vy_a, 0.0, pw, ph, gh, opp_gk, mem.opp_gk_accel_est, opps_out)
            if not og_base:
                do_k = False
                k_tier = _TIER_STD
                k_crv = 0
                if is_late_pin and bx > 460.0 and abs(by) > 175.0:
                    do_k, k_tier, k_crv = True, _TIER_SOFT, 0
                elif bx > 160.0 and nx > 0.25 and not (want_pass and pass_is_tapin):
                    do_k, k_tier, k_crv = self._choose_curve_shot(
                        primary, p_attrs, bx, by, bvx, bvy, b_omega, nx, ny, pw, ph, gh, opp_gk, mem.opp_gk_accel_est, opps_out, rebound_ready, min_opp_ball, opp_gk_off_line
                    )
                if not do_k and in_def_danger and vx_a > 0.90:
                    do_k = True
                    k_tier = _TIER_PWR if (min_opp_ball < 54.0 and primary.stamina_ratio >= 0.78) else _TIER_STD
                    if abs(ny) > 0.35 and (by * ny > 0.0) and min_opp_ball < 58.0 and primary.stamina_ratio >= 0.78:
                        k_crv = -85 if ny < 0.0 else 85
                if not do_k and min_opp_ball < 48.0 and bspeed < 0.90 and vx_a > 0.60:
                    do_k, k_tier = True, _TIER_STD
                if not do_k and vm > 1.0:
                    cos_al = (vx_a * aim_nx + vy_a * aim_ny) / vm
                    urgent = (min_opp_ball < 68.0) or (best_opp_t <= p_t + 4)
                    if in_attack_corner and cos_al > (0.68 if urgent else 0.74):
                        do_k = True
                        k_tier = _TIER_MED
                        if primary.stamina_ratio >= 0.70:
                            k_crv = 80 if (aim_y - by) > 0.0 else -80
                    elif want_pass and cos_al > (0.72 if urgent else 0.79):
                        do_k = True
                        k_tier = _TIER_SOFT if pass_dist < 130.0 else (_TIER_MED if pass_dist < 410.0 else _TIER_STD)
                        if pass_blk > 0.24 and primary.stamina_ratio >= 0.72:
                            k_crv = 55 if (pass_pt[1] - by) > 0.0 else -55
                    elif bx < -60.0 and cos_al > 0.74 and vx_a > 1.25:
                        do_k, k_tier = True, _TIER_STD
                    elif bx > 240.0 and cos_al > (0.84 if urgent else 0.91) and min_opp_ball < 86.0:
                        do_k, k_tier = True, _TIER_STD
                    elif min_opp_ball < 78.0 and cos_al > 0.76 and vx_a > 0.8:
                        do_k, k_tier = True, _TIER_STD

                if do_k:
                    bits_p = sdk.make_input(bits_p | _INPUT_KICK, k_tier)
                    curves[p_slot] = k_crv

        inputs[p_slot] = bits_p

        # ------------------------------------------------------------------
        # FIXO (Rest-Defense Anchor + High Recycling + Idle Deadband)
        # ------------------------------------------------------------------
        fx_slot = fixo.slot
        fx_t = my_ints[fx_slot]
        if is_late_pin:
            fx_cap = 20.0
        elif is_trailing_late:
            fx_cap = 155.0
        elif bx > 260.0 and we_have_control:
            fx_cap = 115.0
        elif opp_deep_block:
            fx_cap = 96.0
        else:
            fx_cap = 72.0

        if bx < -560.0 and abs(by) < 130.0 and gk_t <= fx_t:
            tx_fx, ty_fx, tau_fx = -pw + 92.0, (-55.0 if by >= 0.0 else 55.0), 4.0
        elif fx_t <= 10 and fx_t <= best_opp_t + 1 and bx < 140.0:
            tx_fx, ty_fx, tau_fx = xs[fx_t] - 10.0, ys[fx_t], 2.8
        elif we_have_control:
            tx_fx = _clamp(bx - 210.0, -pw + 145.0, fx_cap)
            ty_fx = _clamp(by * 0.42, -135.0, 135.0)
            tau_fx = 6.0
        else:
            if bx < -255.0 and abs(by) > 165.0:
                tx_fx = _clamp(bx - 105.0, -pw + 115.0, -215.0)
                ty_fx = _clamp(by * 0.42, -92.0, 92.0)
            elif bx < -340.0:
                tx_fx = _clamp(bx - 120.0, -pw + 115.0, -195.0)
                ty_fx = _clamp(by * 0.52, -110.0, 110.0)
            else:
                tx_fx = _clamp(bx * 0.60 + (-pw) * 0.40, -pw + 135.0, 65.0)
                ty_fx = _clamp(by * 0.50, -140.0, 140.0)
            for op in opps_out:
                if op.x < bx - 30.0 and op.x < -55.0 and abs(op.y) < 175.0:
                    tx_fx = min(tx_fx, op.x - 28.0)
                    ty_fx = ty_fx * 0.45 + op.y * 0.55
            tau_fx = 4.8

        sp_fx = bx < -240.0 and best_opp_t <= fx_t and fixo.stamina_ratio > 0.60 and _HYPOT(tx_fx - fixo.x, ty_fx - fixo.y) > 70.0
        bits_fx = steer_pd(fixo.x, fixo.y, fixo.vx, fixo.vy, tx_fx, ty_fx, arrive_tau=tau_fx, max_speed=3.6, deadband=11.0, sprint=sp_fx)

        if sdk.can_kick(fixo.x, fixo.y, bx, by, kick_cooldown=fixo.kick_cooldown):
            dfx = _HYPOT(bx - fixo.x, by - fixo.y)
            if dfx > 1e-4:
                nx, ny = (bx - fixo.x) / dfx, (by - fixo.y) / dfx
                fx_imp = attrs_list[fx_slot].max_kick_strength * (_MIN_FAT_KICK + (1.0 - _MIN_FAT_KICK) * fixo.stamina_ratio)
                vx_a, vy_a = bvx + fx_imp * nx, bvy + fx_imp * ny
                og, _, _, _, _, _ = self._trace_shot(bx, by, vx_a, vy_a, 0.0, pw, ph, gh, opp_gk, mem.opp_gk_accel_est, opps_out)
                if not og and vx_a > 0.80:
                    bits_fx = sdk.make_input(bits_fx | _INPUT_KICK, _TIER_STD)
        inputs[fx_slot] = bits_fx

        # ------------------------------------------------------------------
        # F2 & F3 WINGERS (Separated Cutback Triangle + Box-Overload Guard)
        # ------------------------------------------------------------------
        attack_third = bx > 165.0 and (we_have_control or best_out_tti <= best_opp_t + 10)
        for is_f2, wing in ((True, f2_supp), (False, f3_weak)):
            ws = wing.slot
            wt = my_ints[ws]
            lane_s = side_sign if is_f2 else -side_sign
            if mem.ko_follow_ticks > 0 and ws == mem.ko_wing_slot:
                tx_w, ty_w, tau_w = max(140.0, bx + 40.0), by, 2.2
                sp_w = wing.stamina_ratio > 0.80 and _HYPOT(tx_w - wing.x, ty_w - wing.y) > 35.0
            elif wt <= 12 and wt <= best_opp_t + 1 and bx > 85.0:
                tx_w, ty_w, tau_w = xs[wt] - 12.0, ys[wt], 2.4
                sp_w = wing.stamina_ratio > 0.78 and _HYPOT(tx_w - wing.x, ty_w - wing.y) > 45.0
            elif mem.rebound_ticks > 0 and bx > 180.0:
                if not is_f2:
                    tx_w, ty_w, tau_w = pw - 98.0, lane_s * 56.0, 3.0
                else:
                    tx_w, ty_w, tau_w = pw - 165.0, lane_s * 36.0, 3.2
                sp_w = wing.stamina_ratio > 0.78 and _HYPOT(tx_w - wing.x, ty_w - wing.y) > 55.0
            elif we_have_control or attack_third:
                if not is_f2:
                    if is_late_pin:
                        tx_w, ty_w, tau_w = _clamp(bx - 160.0, -250.0, 220.0), lane_s * 105.0, 5.5
                    elif in_attack_corner:
                        tx_w, ty_w, tau_w = pw - 102.0, lane_s * 58.0, 4.4
                    elif bx > 140.0:
                        tx_w = _clamp(bx + 235.0, 490.0, pw - 78.0)
                        ty_w = lane_s * _clamp(88.0 - max(0.0, (bx - 240.0) * 0.22), 34.0, 88.0)
                        tau_w = 4.8
                    else:
                        tx_w, ty_w, tau_w = _clamp(bx + 275.0, 50.0, pw - 95.0), lane_s * 135.0, 5.0
                else:
                    if in_attack_corner:
                        tx_w, ty_w, tau_w = pw - 178.0, lane_s * 42.0, 4.4
                    elif bx > 260.0:
                        tx_w, ty_w, tau_w = _clamp(bx + 85.0, 455.0, pw - 140.0), lane_s * 76.0, 4.8
                    else:
                        tx_w, ty_w, tau_w = _clamp(bx + 125.0, -160.0, pw - 145.0), lane_s * 175.0, 5.2
                sp_w = wing.stamina_ratio > 0.85 and bx > 200.0 and _HYPOT(tx_w - wing.x, ty_w - wing.y) > 120.0
            else:
                if bx < -485.0 and is_f2:
                    tx_w = _clamp(bx + 70.0, -pw + 145.0, -360.0)
                    ty_w = _clamp(by * 0.35, -88.0, 88.0)
                    tau_w = 4.6
                elif bx < -535.0:
                    # Emergency weak-side back-post box protection ONLY under deep box siege
                    tx_w = _clamp(bx + 120.0, -pw + 165.0, -340.0)
                    ty_w = lane_s * 72.0
                    tau_w = 4.8
                elif is_f2:
                    if mem.gegenpress_ticks > 0 and bx > -80.0:
                        tx_w = _clamp(bx - 65.0, -pw + 160.0, 240.0)
                        ty_w = _clamp(by * 0.50, -ph + 50.0, ph - 50.0)
                        tau_w = 4.2
                    else:
                        tx_w = _clamp(bx - 95.0, -pw + 175.0, 235.0)
                        ty_w = _clamp(by * 0.65, -ph + 55.0, ph - 55.0)
                        tau_w = 5.4
                else:
                    tx_w = _clamp(bx - 60.0, -pw + 195.0, 250.0)
                    ty_w = lane_s * 95.0
                    tau_w = 5.6
                sp_w = wing.stamina_ratio > 0.80 and bx < -420.0 and _HYPOT(tx_w - wing.x, ty_w - wing.y) > 85.0

            bits_w = steer_pd(wing.x, wing.y, wing.vx, wing.vy, tx_w, ty_w, arrive_tau=tau_w, max_speed=3.6, deadband=11.0, sprint=sp_w)
            if sdk.can_kick(wing.x, wing.y, bx, by, kick_cooldown=wing.kick_cooldown):
                dw = _HYPOT(bx - wing.x, by - wing.y)
                if dw > 1e-4:
                    nx, ny = (bx - wing.x) / dw, (by - wing.y) / dw
                    w_imp = attrs_list[ws].max_kick_strength * (_MIN_FAT_KICK + (1.0 - _MIN_FAT_KICK) * wing.stamina_ratio)
                    vx_a, vy_a = bvx + w_imp * nx, bvy + w_imp * ny
                    og, _, _, _, _, _ = self._trace_shot(bx, by, vx_a, vy_a, 0.0, pw, ph, gh, opp_gk, mem.opp_gk_accel_est, opps_out)
                    if not og:
                        if bx > 160.0 and nx > 0.25:
                            do_wk, wt_tier, wt_crv = self._choose_curve_shot(
                                wing, attrs_list[ws], bx, by, bvx, bvy, b_omega, nx, ny, pw, ph, gh, opp_gk, mem.opp_gk_accel_est, opps_out, rebound_ready, min_opp_ball, opp_gk_off_line
                            )
                            if do_wk:
                                bits_w = sdk.make_input(bits_w | _INPUT_KICK, wt_tier)
                                curves[ws] = wt_crv
                        if not (bits_w & _INPUT_KICK) and vx_a > 1.10 and bx < -120.0:
                            bits_w = sdk.make_input(bits_w | _INPUT_KICK, _TIER_STD)
            inputs[ws] = bits_w

        return inputs, curves


def main() -> None:
    brain = BotBrain()
    sdk.run_bot(
        TEAM_NAME,
        ROSTER,
        brain.step,
        reset_fn=brain.on_reset,
        init_fn=brain.on_init,
    )


if __name__ == "__main__":
    main()
