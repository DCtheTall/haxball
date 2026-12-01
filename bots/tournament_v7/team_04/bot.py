#!/usr/bin/env python3
"""QuattroCaromFS (team_04) — HaxBall Tournament v7 Bot.

Synthesizes four tactical pillars on top of `haxball_sdk.py`:
  1. Sweeper-Keeper 5v4 Overload: Sightline-safe angle-bisector GK with goal-line
     curved-shot clamp, near-post cutback shading, and +1 midfield outlet.
  2. Hockey Dump-and-Chase & Wall-English Billiards: 0.5-restitution sideline bank
     passes/shots with forward wall-english, end-wall backboard caroms across the
     crease, wide-channel kickoffs, and F1/F2 crease-poaching forechecks.
  3. Magnus Curve-Shot Artillery: Proactive banana-approach aiming, sign-pruned
     BallPredictor curved-shot solver (54-tick horizon), and curved through-passes.
  4. Futsal 4-0 Fluid Rotation: Positionless Primary-first 4-outfield interchange
     (Primary -> Anchor -> Support -> Far-Post), drive-through carry-to-rocket
     kinematics, 4-tier kick economy, and active-rest stamina parking.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

_SDK_PARENT = str(Path(__file__).resolve().parent.parent)
if _SDK_PARENT not in sys.path:
    sys.path.insert(0, _SDK_PARENT)

import haxball_sdk as sdk  # noqa: E402

TEAM_NAME = "QuattroCaromFS"

# 6-stat zero-sum roster (all rows sum to 0.0, weights in [-1.0, 1.0])
ROSTER: list[dict[str, float]] = [
    # Slot 0: 0.195 / 7.20 Max-Cap Sweeper-Cannon GK
    {"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -1.00, "regen": -0.84, "finesse": -1.00},
    # Slot 1: 1.25-Stamina Cannon-Cierre (preferred Anchor)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 1.00, "regen": -1.00, "finesse": -1.00},
    # Slot 2: 0.195 Max-Sprint Futsal 4-0 Spearhead (7.20 kick, 0.832 stam)
    {"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -0.84, "regen": -1.00, "finesse": -1.00},
    # Slot 3: Magnus Artillery Ala Top (1.05 stam, 0.59 spin)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.20, "regen": -1.00, "finesse": -0.20},
    # Slot 4: Magnus Artillery Ala Bot (1.05 stam, 0.59 spin)
    {"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.20, "regen": -1.00, "finesse": -0.20},
]

MAX_TTI_TICKS = 48
TABLE_MAX_TICKS = 72
DRIFT_TABLE: list[float] = [0.0] * (TABLE_MAX_TICKS + 1)
UNIT_REACH_TABLE: list[float] = [0.0] * (TABLE_MAX_TICKS + 1)
_d_pow = 1.0
_sum_d = 0.0
_sum_reach = 0.0
for _t in range(1, TABLE_MAX_TICKS + 1):
    _sum_d += _d_pow
    _sum_reach += _sum_d
    DRIFT_TABLE[_t] = _sum_d
    UNIT_REACH_TABLE[_t] = _sum_reach
    _d_pow *= sdk.PLAYER_DAMPING

KICK_RANGE = sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + sdk.KICK_MARGIN  # 29.0
_HYPOT = math.hypot

KICK_TIER_BITS = (
    sdk.KICK_BITS_STANDARD,
    sdk.KICK_BITS_SOFT,
    sdk.KICK_BITS_MEDIUM,
    sdk.KICK_BITS_POWER,
)


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _drive_carry_steer(
    p: sdk.PlayerView,
    ix: float,
    iy: float,
    ivx: float,
    ivy: float,
    aim_x: float,
    aim_y: float,
    *,
    sprint: bool = False,
    contested: bool = False,
) -> int:
    """Physics-exact carry-to-rocket steering: drive THROUGH ball when aligned, arc around when ahead."""
    gx = aim_x - ix
    gy = aim_y - iy
    g_len = _HYPOT(gx, gy)
    if g_len > 1e-6:
        aim_nx, aim_ny = gx / g_len, gy / g_len
    else:
        aim_nx, aim_ny = 1.0, 0.0

    # Velocity-compensated strike normal
    comp_x = aim_nx * 4.5 - ivx * 0.45
    comp_y = aim_ny * 4.5 - ivy * 0.45
    cl = _HYPOT(comp_x, comp_y)
    if cl > 1e-4:
        snx, sny = comp_x / cl, comp_y / cl
    else:
        snx, sny = aim_nx, aim_ny

    behind_ball = (ix - p.x) * snx + (iy - p.y) * sny
    perp_err = abs((p.x - ix) * (-sny) + (p.y - iy) * snx)
    dist_ball = _HYPOT(ix - p.x, iy - p.y)

    if behind_ball > -4.0:
        if perp_err < 16.0 and dist_ball < 90.0:
            # Drive through ball at full momentum (carry-to-rocket!)
            tx = ix + snx * 7.0
            ty = iy + sny * 7.0
            return sdk.steer_to_point(
                p.x, p.y, p.vx, p.vy, tx, ty,
                arrive_radius=1.0, brake_lead=0.05 if contested else 0.12, sprint=sprint,
            )
        strike_dist = 22.0
        tx = ix - snx * strike_dist
        ty = iy - sny * strike_dist
        return sdk.steer_to_point(
            p.x, p.y, p.vx, p.vy, tx, ty,
            arrive_radius=1.5, brake_lead=0.14 if contested else 0.22, sprint=sprint,
        )

    # Ahead of ball -> arc cleanly behind without knocking it toward own goal
    side_sign = -1.0 if p.y < iy else 1.0
    if abs(p.y - iy) < 8.0:
        side_sign = -1.0 if iy > 0.0 else 1.0
    tx = ix - snx * 34.0 - sny * (side_sign * 42.0)
    ty = iy - sny * 34.0 + snx * (side_sign * 42.0)
    return sdk.steer_to_point(
        p.x, p.y, p.vx, p.vy, tx, ty,
        arrive_radius=2.0, brake_lead=0.22, sprint=sprint,
    )


def _kick_align_cos(px: float, py: float, bx: float, by: float, tx: float, ty: float) -> float:
    dx_k = bx - px
    dy_k = by - py
    d_k = _HYPOT(dx_k, dy_k)
    dx_a = tx - bx
    dy_a = ty - by
    d_a = _HYPOT(dx_a, dy_a)
    if d_k <= 1e-6 or d_a <= 1e-6:
        return 1.0
    return (dx_k * dx_a + dy_k * dy_a) / (d_k * d_a)


class MatchMem:
    __slots__ = (
        "our_kickoff",
        "ko_ticks",
        "prev_anchor",
        "prev_primary",
        "pass_run_timer",
        "shot_live_timer",
        "opp_gk_x_ema",
        "last_phase",
    )

    def __init__(self) -> None:
        self.our_kickoff: bool = True
        self.ko_ticks: int = 0
        self.prev_anchor: int = 1
        self.prev_primary: int = 2
        self.pass_run_timer: list[int] = [0, 0, 0, 0, 0]
        self.shot_live_timer: int = 0
        self.opp_gk_x_ema: float = 705.0
        self.last_phase: int = -1


class BotEngine:
    """Zero-allocation per-tick tactical engine for QuattroCaromFS."""

    def __init__(self) -> None:
        self.cfg: sdk.InitConfig | None = None
        self.ball_pred: sdk.BallPredictor | None = None
        self.own_attrs: list[sdk.PlayerAttributes] = [
            sdk.resolve_player_stats(w) for w in ROSTER
        ]
        self.mem: dict[int, MatchMem] = {}
        self.my_tti: list[int] = [50] * 5
        self.opp_tti: list[int] = [50] * 5
        self.inputs: list[int] = [0] * 5
        self.curves: list[int] = [0] * 5
        self._fast_xs: list[float] = [0.0] * (MAX_TTI_TICKS + 1)
        self._fast_ys: list[float] = [0.0] * (MAX_TTI_TICKS + 1)
        self._fast_vxs: list[float] = [0.0] * (MAX_TTI_TICKS + 1)
        self._fast_vys: list[float] = [0.0] * (MAX_TTI_TICKS + 1)

    def on_init(self, cfg: sdk.InitConfig) -> None:
        self.cfg = cfg
        self.ball_pred = sdk.BallPredictor(cfg, max_ticks=MAX_TTI_TICKS)
        self.ball_pred.predict(0.0, 0.0, 1.0, 0.0, 0.1, ticks=16)

    def on_reset(self, match_ids: list[int], cfg: sdk.InitConfig) -> None:
        for mid in match_ids:
            self.mem.pop(mid, None)

    def _get_mem(self, match_id: int) -> MatchMem:
        m = self.mem.get(match_id)
        if m is None:
            m = MatchMem()
            self.mem[match_id] = m
        return m

    def _fast_tti(
        self,
        px: float,
        py: float,
        pvx: float,
        pvy: float,
        accel: float,
        xs: list[float],
        ys: list[float],
        n_ticks: int,
    ) -> int:
        dx0 = xs[0] - px
        dy0 = ys[0] - py
        kr_sq = KICK_RANGE * KICK_RANGE
        if dx0 * dx0 + dy0 * dy0 <= kr_sq:
            return 0
        drift = DRIFT_TABLE
        reach_u = UNIT_REACH_TABLE
        for t in range(2, n_ticks + 1, 2):
            ex = xs[t] - (px + pvx * drift[t])
            ey = ys[t] - (py + pvy * drift[t])
            r = accel * reach_u[t] + KICK_RANGE
            if ex * ex + ey * ey <= r * r:
                t1 = t - 1
                ex1 = xs[t1] - (px + pvx * drift[t1])
                ey1 = ys[t1] - (py + pvy * drift[t1])
                r1 = accel * reach_u[t1] + KICK_RANGE
                if ex1 * ex1 + ey1 * ey1 <= r1 * r1:
                    return t1
                return t
        return n_ticks + 1

    def _gk_tti_to_point(
        self,
        gx: float,
        gy: float,
        gvx: float,
        gvy: float,
        tx: float,
        ty: float,
        accel: float,
        reach_rad: float = 18.0,
        max_t: int = 56,
    ) -> int:
        dx0 = tx - gx
        dy0 = ty - gy
        if dx0 * dx0 + dy0 * dy0 <= reach_rad * reach_rad:
            return 0
        drift = DRIFT_TABLE
        reach_u = UNIT_REACH_TABLE
        lim_t = max_t if max_t <= TABLE_MAX_TICKS else TABLE_MAX_TICKS
        for t in range(2, lim_t + 1, 2):
            ex = tx - (gx + gvx * drift[t])
            ey = ty - (gy + gvy * drift[t])
            r = accel * reach_u[t] + reach_rad
            if ex * ex + ey * ey <= r * r:
                return t
        return max_t + 1

    def _eval_curved_shot_ballpred(
        self,
        p: sdk.PlayerView,
        attrs: sdk.PlayerAttributes,
        bx: float,
        by: float,
        bvx: float,
        bvy: float,
        b_omega: float,
        tier: int,
        curve: int,
        opps: list[sdk.PlayerView],
        opp_gk: sdk.PlayerView,
        pw: float,
        ph: float,
        gh: float,
        br: float,
    ) -> tuple[float, float, int, float]:
        """Fast 2-tick-step curved trajectory evaluator matching Magnus + sideline wall english."""
        nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
            p.x, p.y, bx, by, bvx, bvy, b_omega,
            tier=tier, curve=curve, stamina=p.stamina, attrs=attrs,
        )
        if nvx <= 2.4:
            return -1e9, 0.0, 99, -99.0

        x, y, vx, vy, om = bx, by, nvx, nvy, nomega
        max_y = ph - br
        mag2 = 2.0 * sdk.MAGNUS_COEF
        damp2 = sdk.BALL_DAMPING * sdk.BALL_DAMPING
        sdamp2 = sdk.SPIN_DAMPING * sdk.SPIN_DAMPING
        wall_ret = sdk.WALL_SPIN_RETENTION
        wall_eng = sdk.WALL_ENGLISH_COEF

        cross_t = -1
        y_cross = 0.0
        min_blk_clr = 999.0

        # Filter relevant blockers once before loop
        rel_opps = [op for op in opps if op is not opp_gk and op.x >= bx - 16.0]

        for t in range(2, 55, 2):
            if om != 0.0:
                k = mag2 * om
                vx, vy = vx - k * vy, vy + k * vx
            px_old = x
            py_old = y
            x += 2.0 * vx
            y += 2.0 * vy
            if y > max_y:
                pre_spd = _HYPOT(vx, vy)
                y = max_y - (y - max_y) * 0.5
                vy = -abs(vy) * 0.5
                if om != 0.0:
                    vx += om * wall_eng * pre_spd
                    om *= wall_ret
            elif y < -max_y:
                pre_spd = _HYPOT(vx, vy)
                y = -max_y + (-max_y - y) * 0.5
                vy = abs(vy) * 0.5
                if om != 0.0:
                    vx -= om * wall_eng * pre_spd
                    om *= wall_ret

            vx *= damp2
            vy *= damp2
            om *= sdamp2

            if x >= pw:
                dx = x - px_old
                if dx > 1e-6:
                    y_cross = py_old + ((pw - px_old) / dx) * (y - py_old)
                else:
                    y_cross = y
                cross_t = t
                break

            # Blocker check every 4 ticks (at t = 4, 8, 12...)
            if (t & 2) == 0:
                tm = t if t < 10 else 10
                for op in rel_opps:
                    ox_t = op.x + op.vx * tm * 0.60
                    oy_t = op.y + op.vy * tm * 0.60
                    d = _HYPOT(x - ox_t, y - oy_t) - (op.radius + br + 1.0)
                    if d < min_blk_clr:
                        min_blk_clr = d
                        if d < -2.0:
                            return -1e9, y, t, d

        if cross_t < 0:
            return -1e9, 0.0, 99, -99.0

        post_margin = (gh - br - 2.0) - abs(y_cross)
        if post_margin <= 0.0:
            return -1e9, y_cross, cross_t, -99.0

        gk_tti = self._gk_tti_to_point(
            opp_gk.x, opp_gk.y, opp_gk.vx, opp_gk.vy,
            pw - 20.0, y_cross, 0.125 * 1.18, reach_rad=18.0, max_t=cross_t + 12,
        )
        gk_margin = (gk_tti + 5) - cross_t

        wrong_foot = 8.0 if (y_cross - opp_gk.y) * opp_gk.vy < -0.4 else 0.0
        gk_sep = abs(y_cross - opp_gk.y)
        corner_bonus = min(abs(y_cross), 84.0) * 0.18
        score = (
            gk_margin * 3.2
            + gk_sep * 0.42
            + min(min_blk_clr, 18.0) * 1.8
            + min(post_margin, 24.0) * 0.45
            + corner_bonus
            + wrong_foot
            - cross_t * 0.30
        )
        if curve != 0:
            score += 2.5
        return score, y_cross, cross_t, min_blk_clr

    def _choose_shot_or_carom(
        self,
        p: sdk.PlayerView,
        attrs: sdk.PlayerAttributes,
        bx: float,
        by: float,
        bvx: float,
        bvy: float,
        b_omega: float,
        opps: list[sdk.PlayerView],
        opp_gk: sdk.PlayerView,
        pw: float,
        ph: float,
        gh: float,
        br: float,
        opp_close: float,
        opp_gk_off_line: bool,
        poachers_in_box: int,
    ) -> tuple[bool, int, int, float, float]:
        """Decide whether to fire a straight, curved, bank, or backboard carom shot."""
        dx_b = bx - p.x
        if dx_b <= 2.5:
            return False, sdk.KICK_TIER_STANDARD, 0, pw, 0.0

        sr = p.stamina_ratio
        use_pwr = (p.stamina >= 0.42 and bx > 310.0) or (bx > pw - 260.0 and p.stamina >= 0.28)
        base_tier = sdk.KICK_TIER_POWER if use_pwr else sdk.KICK_TIER_STANDARD

        imp_mag = attrs.max_kick_strength * sdk.KICK_POWER_MULTS[base_tier] * (0.70 + 0.30 * sr)
        dy_b = by - p.y
        d_b = _HYPOT(dx_b, dy_b)
        ux, uy = dx_b / d_b, dy_b / d_b
        nvx0 = bvx + ux * imp_mag
        nvy0 = bvy + uy * imp_mag

        # 1. O(1) Straight Rocket Early-Exit
        if nvx0 > 3.0:
            t_straight = (pw - bx) / max(nvx0 * 0.86, 0.5)
            y_at_goal = by + nvy0 * t_straight * 0.90
            if abs(y_at_goal) < gh - br - 6.0 and t_straight <= 46.0:
                min_clr = 999.0
                for op in opps:
                    if op.x < bx - 10.0:
                        continue
                    c = sdk.segment_circle_clearance(bx, by, pw, y_at_goal, op.x, op.y, op.radius + br + 1.5)
                    if c < min_clr:
                        min_clr = c
                gk_tti = self._gk_tti_to_point(
                    opp_gk.x, opp_gk.y, opp_gk.vx, opp_gk.vy,
                    pw - 20.0, y_at_goal, 0.125 * 1.18, reach_rad=18.5, max_t=int(t_straight) + 8,
                )
                if min_clr > 10.0 and (gk_tti + 4) - t_straight > 2.0 and abs(b_omega) < 0.15:
                    return True, base_tier, 0, pw, y_at_goal

        # 2. Pruned Magnus Curve Evaluation
        best_sc_straight, yc0, _, blk0 = self._eval_curved_shot_ballpred(
            p, attrs, bx, by, bvx, bvy, b_omega,
            base_tier, 0, opps, opp_gk, pw, ph, gh, br,
        )
        best_score = best_sc_straight
        best_tier = base_tier
        best_curve = 0
        best_aim_y = yc0
        best_blk = blk0

        curve_cost = sdk.MAX_CURVE_STAMINA_COST * attrs.curve_stamina_cost_mult
        curve_tier = base_tier
        if base_tier == sdk.KICK_TIER_POWER and (p.stamina - 0.22) < curve_cost * 0.90:
            curve_tier = sdk.KICK_TIER_STANDARD

        if p.stamina >= 0.42 and bx > 220.0:
            for c in (-65, 65):
                sc, yc, _, blk = self._eval_curved_shot_ballpred(
                    p, attrs, bx, by, bvx, bvy, b_omega,
                    curve_tier, c, opps, opp_gk, pw, ph, gh, br,
                )
                if sc > best_score + 2.5:
                    best_score = sc
                    best_tier = curve_tier
                    best_curve = c
                    best_aim_y = yc
                    best_blk = blk

            if best_score < 22.0 and bx > 240.0:
                for c in (-100, 100):
                    sc, yc, _, blk = self._eval_curved_shot_ballpred(
                        p, attrs, bx, by, bvx, bvy, b_omega,
                        curve_tier, c, opps, opp_gk, pw, ph, gh, br,
                    )
                    if sc > best_score + 2.5:
                        best_score = sc
                        best_tier = curve_tier
                        best_curve = c
                        best_aim_y = yc
                        best_blk = blk

        gk_gap = abs(best_aim_y - opp_gk.y)
        # Shoot whenever unblocked AND threatens corner / wrong-foots GK / forces rebound!
        if best_blk > 0.8 and best_score > 0.0:
            return True, best_tier, best_curve, pw, best_aim_y
        if opp_gk_off_line and bx > 80.0 and best_blk > 0.0 and best_score > -22.0:
            return True, best_tier, best_curve, pw, best_aim_y
        if bx > 290.0 and best_blk > 0.5 and gk_gap >= 30.0 and imp_mag >= 6.2:
            return True, best_tier, best_curve, pw, best_aim_y
        if bx > pw - 390.0 and poachers_in_box >= 1 and best_blk > 0.3 and gk_gap >= 22.0 and imp_mag > 5.4:
            return True, best_tier, best_curve, pw, best_aim_y
        if bx > pw - 310.0 and best_blk > 0.0 and gk_gap >= 18.0 and imp_mag >= 6.0:
            return True, best_tier, best_curve, pw, best_aim_y
        if opp_close < 70.0 and best_blk > -0.5 and bx > 270.0 and gk_gap >= 20.0:
            return True, best_tier, best_curve, pw, best_aim_y

        # 3. Wall-English Sideline Bank Shot
        if bx > 310.0 and abs(by) > 135.0 and p.stamina >= 0.46:
            bank_curve = 100 if by > 0.0 else -100
            sc_b, yc_b, ct_b, blk_b = self._eval_curved_shot_ballpred(
                p, attrs, bx, by, bvx, bvy, b_omega,
                curve_tier, bank_curve, opps, opp_gk, pw, ph, gh, br,
            )
            if sc_b > -14.0 and ct_b <= 44 and blk_b > 0.5:
                return True, curve_tier, bank_curve, pw, yc_b

        # 4. Hockey End-Wall Backboard Carom across crease
        if bx > pw - 230.0 and abs(by) > 140.0 and poachers_in_box >= 1 and opp_close < 78.0 and p.stamina >= 0.46:
            bb_y = (gh + 46.0) if by > 0.0 else -(gh + 46.0)
            bb_curve = 100 if by > 0.0 else -100
            if ux * (pw - bx) + uy * (bb_y - by) > 0.62:
                return True, curve_tier, bb_curve, pw, bb_y

        return False, sdk.KICK_TIER_STANDARD, 0, pw, 0.0

    def _choose_approach_aim(
        self,
        bx: float,
        by: float,
        opps: list[sdk.PlayerView],
        opp_gk: sdk.PlayerView,
        pw: float,
        gh: float,
        br: float,
    ) -> tuple[float, float]:
        """Proactive banana-approach or half-space carry target for Primary."""
        best_y = 0.0
        best_val = -1e9
        for gy in (0.0, -45.0, 45.0, -78.0, 78.0):
            min_blk = 999.0
            for op in opps:
                if op is opp_gk or op.x < bx - 15.0:
                    continue
                c = sdk.segment_circle_clearance(bx, by, pw, gy, op.x, op.y, op.radius + br)
                if c < min_blk:
                    min_blk = c
            val = min(min_blk, 35.0) * 1.6 + abs(gy - opp_gk.y) * 0.85 - abs(gy) * 0.08
            if val > best_val:
                best_val = val
                best_y = gy

        if bx > 140.0 and best_val < 24.0:
            if opp_gk.y > 10.0:
                best_y = _clamp(best_y - 18.0, -gh + 14.0, gh - 14.0)
            elif opp_gk.y < -10.0:
                best_y = _clamp(best_y + 18.0, -gh + 14.0, gh - 14.0)

        if bx > pw - 190.0 and abs(by) > gh + 8.0 and best_val < 10.0:
            return pw - 140.0, -28.0 if by > 0.0 else 28.0

        # Half-space drag ONLY in midfield (bx < 230) against central wall; in attack drive at goal!
        if 20.0 < bx < 230.0 and best_val < 14.0:
            hs_y = -135.0 if by <= 0.0 else 135.0
            return min(pw - 100.0, bx + 260.0), hs_y

        return pw, best_y

    def _find_best_pass(
        self,
        p: sdk.PlayerView,
        my_players: list[sdk.PlayerView],
        opps: list[sdk.PlayerView],
        bx: float,
        by: float,
        pw: float,
        ph: float,
        br: float,
        allow_gk_outlet: bool,
        in_def_relief: bool,
    ) -> tuple[bool, int, int, int, float, float]:
        """Evaluate Futsal 4-0 triangle passes, curved through-passes, and bank passes."""
        best_score = -1e9
        best_slot = -1
        best_tier = sdk.KICK_TIER_MEDIUM
        best_curve = 0
        best_tx = 0.0
        best_ty = 0.0

        in_att_corner = (bx > pw - 190.0) and (abs(by) > 108.0)

        for mate in my_players:
            if mate.slot == p.slot:
                continue
            if mate.slot == 0 and not allow_gk_outlet:
                continue
            tx = _clamp(mate.x + mate.vx * 8.0, -pw + 35.0, pw - 25.0)
            ty = _clamp(mate.y + mate.vy * 8.0, -ph + 25.0, ph - 25.0)
            dx = tx - bx
            dy = ty - by
            dist = _HYPOT(dx, dy)
            if dist < 52.0 or dist > 640.0:
                continue
            if in_def_relief and dx < 35.0 and mate.slot != 0:
                continue
            if not in_att_corner and bx < -260.0 and dx < -15.0:
                continue
            if not in_att_corner and bx >= -260.0 and bx < 100.0 and dx < 15.0 and mate.slot != 0:
                continue
            if not in_att_corner and bx >= 100.0 and dx < -95.0 and mate.slot != 0:
                continue

            rec_opp = 999.0
            for op in opps:
                d = _HYPOT(op.x - tx, op.y - ty)
                if d < rec_opp:
                    rec_opp = d
            if rec_opp < 30.0:
                continue

            min_clr = 999.0
            blk_side = 0.0
            ux, uy = dx / dist, dy / dist
            for op in opps:
                c = sdk.segment_circle_clearance(bx, by, tx, ty, op.x, op.y, op.radius + br)
                if c < min_clr:
                    min_clr = c
                    blk_side = ux * (op.y - by) - uy * (op.x - bx)

            curve_use = 0
            bank_tx, bank_ty = tx, ty
            is_bank = False

            if min_clr < 4.0:
                if min_clr > -10.0 and dist > 150.0 and p.stamina > 0.48:
                    curve_use = -55 if blk_side >= 0.0 else 55
                elif dist < 480.0 and (abs(by) > 95.0 or abs(ty) > 95.0):
                    wall_y = (ph - br) if (by + ty) >= 0.0 else -(ph - br)
                    d_in = abs(wall_y - by)
                    d_out = abs(wall_y - ty)
                    denom = d_in + 2.0 * d_out
                    if denom > 1e-3:
                        x_b = bx + (tx - bx) * (d_in / denom)
                        if -pw + 40.0 < x_b < pw - 40.0:
                            c1 = 999.0
                            c2 = 999.0
                            for op in opps:
                                v1 = sdk.segment_circle_clearance(bx, by, x_b, wall_y, op.x, op.y, op.radius + br)
                                v2 = sdk.segment_circle_clearance(x_b, wall_y, tx, ty, op.x, op.y, op.radius + br)
                                if v1 < c1:
                                    c1 = v1
                                if v2 < c2:
                                    c2 = v2
                            if c1 > 5.0 and c2 > 5.0:
                                is_bank = True
                                bank_tx, bank_ty = x_b, wall_y
                                curve_use = (60 if wall_y > 0.0 else -60) if p.stamina > 0.55 else 0
                                min_clr = min(c1, c2)
                if not is_bank and curve_use == 0:
                    continue
            elif min_clr < 13.0 and dist > 150.0 and p.stamina > 0.54:
                curve_use = -48 if blk_side >= 0.0 else 48

            if dist < 105.0 and not is_bank:
                tier = sdk.KICK_TIER_SOFT
            elif dist < 315.0:
                tier = sdk.KICK_TIER_MEDIUM
            else:
                tier = sdk.KICK_TIER_STANDARD

            score = (tx - bx) * 0.013 + min(rec_opp, 140.0) * 0.018 + min(min_clr, 55.0) * 0.025
            if ty * by < 0.0:
                score += 0.85
            if tx > pw - 320.0 and abs(ty) < 130.0:
                score += 2.35
            if in_att_corner and tx > pw - 280.0 and abs(ty) < 120.0:
                score += 2.50
            if is_bank:
                score += 0.45
            if mate.slot == 0:
                score -= 0.75

            if score > best_score:
                best_score = score
                best_slot = mate.slot
                best_tier = tier
                best_curve = curve_use
                best_tx = bank_tx
                best_ty = bank_ty

        if best_score > 0.35 or (bx > 180.0 and best_score > 0.25):
            return True, best_slot, best_tier, best_curve, best_tx, best_ty
        return False, -1, sdk.KICK_TIER_MEDIUM, 0, 0.0, 0.0

    def _best_clear_target(
        self,
        bx: float,
        by: float,
        opps: list[sdk.PlayerView],
        pw: float,
    ) -> tuple[float, float, int]:
        best_y = 0.0
        best_val = -1e9
        aim_x = min(pw - 50.0, bx + 420.0)
        for cy in (-220.0, -135.0, 0.0, 135.0, 220.0):
            min_blk = 999.0
            for op in opps:
                if op.x < bx - 10.0:
                    continue
                c = sdk.segment_circle_clearance(bx, by, aim_x, cy, op.x, op.y, op.radius + 14.0)
                if c < min_blk:
                    min_blk = c
            val = min(min_blk, 80.0) - abs(cy - by) * 0.04
            if val > best_val:
                best_val = val
                best_y = cy
        return aim_x, best_y, 0

    def step(self, state: sdk.CanonicalState, cfg: sdk.InitConfig) -> tuple[list[int], list[int]]:
        mem = self._get_mem(state.match_id)
        if state.is_our_kickoff:
            mem.our_kickoff = True
            mem.ko_ticks = 0
        elif state.is_opp_kickoff:
            mem.our_kickoff = False
            mem.ko_ticks = 0
        elif state.is_playing:
            if mem.last_phase != sdk.PHASE_PLAYING:
                mem.ko_ticks = 0
            else:
                mem.ko_ticks += 1
        mem.last_phase = state.phase

        if mem.shot_live_timer > 0:
            mem.shot_live_timer -= 1
        prt = mem.pass_run_timer
        for i in range(5):
            if prt[i] > 0:
                prt[i] -= 1

        pw = cfg.pitch_half_width
        ph = cfg.pitch_half_height
        gh = cfg.goal_half_height
        ball = state.ball
        bx, by, bvx, bvy, br, b_omega = ball.x, ball.y, ball.vx, ball.vy, ball.radius, ball.omega

        my_players = state.my_players
        opp_players = state.opp_players
        inputs = self.inputs
        curves = self.curves
        for i in range(5):
            inputs[i] = sdk.INPUT_NONE
            curves[i] = 0

        if state.is_goal_scored or state.is_finished:
            return inputs, curves

        # 1. Predict 48-tick ball trajectory (fast interior path when spinless & clear of walls)
        if abs(b_omega) < 1e-4 and (-pw + 55.0 < bx + bvx * 36.0 < pw - 55.0) and (-ph + 55.0 < by + bvy * 36.0 < ph - 55.0):
            txs = self._fast_xs
            tys = self._fast_ys
            tvxs = self._fast_vxs
            tvys = self._fast_vys
            fx, fy, fvx, fvy = bx, by, bvx, bvy
            txs[0], tys[0], tvxs[0], tvys[0] = fx, fy, fvx, fvy
            for t in range(1, MAX_TTI_TICKS + 1):
                fx += fvx
                fy += fvy
                fvx *= 0.99
                fvy *= 0.99
                txs[t] = fx
                tys[t] = fy
                tvxs[t] = fvx
                tvys[t] = fvy
            n_traj = MAX_TTI_TICKS
        else:
            bp = self.ball_pred
            assert bp is not None
            n_traj = bp.predict(bx, by, bvx, bvy, b_omega, ticks=MAX_TTI_TICKS, stop_on_goal=False)
            txs, tys = bp.xs, bp.ys
            tvxs, tvys = bp.vxs, bp.vys

        shot_threat = False
        threat_t = 99
        threat_y = 0.0
        goal_line_x = -pw + br
        for t in range(1, n_traj + 1):
            if txs[t] <= goal_line_x and abs(tys[t]) <= gh + 18.0:
                shot_threat = True
                threat_t = t
                threat_y = tys[t]
                break

        # 2. Fast TTI for all 10 players & opp GK tracking
        my_tti = self.my_tti
        opp_tti = self.opp_tti
        best_my_tti = 99
        best_opp_tti = 99
        opp_gk = opp_players[0]
        deepest_opp = opp_players[0]
        opp_close_ball = 999.0

        for i in range(5):
            mp = my_players[i]
            attrs = self.own_attrs[i]
            sr = mp.stamina_ratio
            fat = 0.65 + 0.35 * sr
            eff_a = attrs.cruise_accel * fat * (attrs.sprint_mult if sr > 0.30 else 1.0)
            tti = self._fast_tti(mp.x, mp.y, mp.vx, mp.vy, eff_a, txs, tys, n_traj)
            my_tti[i] = tti
            if i > 0 and tti < best_my_tti:
                best_my_tti = tti

        for j in range(5):
            op = opp_players[j]
            if op.x > opp_gk.x:
                opp_gk = op
            if op.x < deepest_opp.x:
                deepest_opp = op
            d_ball = _HYPOT(op.x - bx, op.y - by)
            if d_ball < opp_close_ball:
                opp_close_ball = d_ball
            otti = self._fast_tti(op.x, op.y, op.vx, op.vy, 0.145, txs, tys, n_traj)
            opp_tti[j] = otti
            if otti < best_opp_tti:
                best_opp_tti = otti

        mem.opp_gk_x_ema = mem.opp_gk_x_ema * 0.96 + opp_gk.x * 0.04
        opp_gk_off_line = mem.opp_gk_x_ema < (pw - 112.0)

        we_have_control = best_my_tti <= best_opp_tti + 1
        clear_control = best_my_tti + 4 < best_opp_tti

        protect_lead = state.tick > 7200 and state.my_score > state.opp_score
        chase_deficit = state.tick > 7000 and state.my_score < state.opp_score
        desperate = state.tick > 8800 and state.my_score < state.opp_score

        # -------------------------------------------------------------------
        # 3. Slot 0: Sweeper-Keeper 5v4 Overload & Angle-Bisector GK
        # -------------------------------------------------------------------
        gk = my_players[0]
        gk_attrs = self.own_attrs[0]
        gk_sr = gk.stamina_ratio
        gk_can_kick = sdk.can_kick(gk.x, gk.y, bx, by, kick_cooldown=gk.kick_cooldown)

        if gk_can_kick and (bx - gk.x > 2.5 or (bx - gk.x > -2.0 and abs(by - gk.y) > 14.0)):
            found_p, p_slot, p_tier, p_curve, p_tx, p_ty = self._find_best_pass(
                gk, my_players, opp_players, bx, by, pw, ph, br,
                allow_gk_outlet=False, in_def_relief=True,
            )
            if found_p and not shot_threat and opp_close_ball > 82.0 and _kick_align_cos(gk.x, gk.y, bx, by, p_tx, p_ty) >= 0.72:
                inputs[0] = sdk.steer_to_point(gk.x, gk.y, gk.vx, gk.vy, p_tx, p_ty) | KICK_TIER_BITS[p_tier]
                curves[0] = p_curve
            else:
                cx, cy, c_cur = self._best_clear_target(bx, by, opp_players, pw)
                if _kick_align_cos(gk.x, gk.y, bx, by, cx, cy) >= 0.50:
                    c_tier = sdk.KICK_TIER_POWER if (opp_close_ball < 68.0 and gk.stamina >= 0.52) else sdk.KICK_TIER_STANDARD
                    inputs[0] = sdk.steer_to_point(gk.x, gk.y, gk.vx, gk.vy, cx, cy) | KICK_TIER_BITS[c_tier]
                    curves[0] = c_cur
                else:
                    inputs[0] = _drive_carry_steer(gk, bx, by, bvx, bvy, pw, 0.0, contested=True)
        elif gk_can_kick:
            inputs[0] = _drive_carry_steer(gk, bx, by, bvx, bvy, pw, 0.0, sprint=(gk_sr > 0.25), contested=True)
        else:
            sweep_loose = (
                not shot_threat
                and bx < -500.0
                and abs(by) < gh + 40.0
                and my_tti[0] + 5 < best_opp_tti
                and best_opp_tti > 14
                and my_tti[0] <= best_my_tti
            )
            overload_5v4 = (
                not shot_threat
                and not protect_lead
                and bx > 240.0
                and bvx > -0.4
                and clear_control
                and gk_sr > 0.60
                and deepest_opp.x > -240.0
            )
            if shot_threat:
                save_t = threat_t
                gk_eff_a = gk_attrs.cruise_accel * gk_attrs.sprint_mult * (0.65 + 0.35 * gk_sr)
                for t in range(1, min(threat_t + 1, n_traj + 1)):
                    gx_t, gy_t = txs[t], tys[t]
                    if gx_t < -pw + 10.0:
                        continue
                    g_need = self._gk_tti_to_point(
                        gk.x, gk.y, gk.vx, gk.vy, gx_t, gy_t, gk_eff_a, reach_rad=18.0, max_t=t
                    )
                    if g_need <= t:
                        save_t = t
                        break
                sx, sy = txs[save_t], tys[save_t]
                if sx > -pw + 95.0:
                    sx = -pw + 24.0
                    sy = _clamp(threat_y, -gh + 12.0, gh - 12.0)
                else:
                    sx = _clamp(sx, -pw + 20.0, -pw + 95.0)
                    sy = _clamp(sy, -gh - 4.0, gh + 4.0)
                need_sprint = (save_t <= 44 or abs(sy - gk.y) > 24.0) and gk.stamina > 0.14
                inputs[0] = sdk.steer_to_point(
                    gk.x, gk.y, gk.vx, gk.vy, sx, sy,
                    arrive_radius=3.0, brake_lead=0.45, sprint=need_sprint,
                )
            elif sweep_loose:
                t_int = min(my_tti[0], n_traj)
                ix, iy = txs[t_int], tys[t_int]
                need_spr = gk_sr > 0.40 and _HYPOT(ix - gk.x, iy - gk.y) > 45.0
                inputs[0] = _drive_carry_steer(gk, ix, iy, bvx, bvy, pw, 0.0, sprint=need_spr, contested=True)
            elif overload_5v4:
                ov_x = _clamp(bx * 0.25 - 640.0, -650.0, -525.0)
                ov_y = _clamp(by * 0.24, -65.0, 65.0)
                d_ov = _HYPOT(ov_x - gk.x, ov_y - gk.y)
                inputs[0] = sdk.steer_to_point(
                    gk.x, gk.y, gk.vx, gk.vy, ov_x, ov_y,
                    arrive_radius=12.0, brake_lead=0.90,
                    sprint=(gk_sr > 0.74 and d_ov > 140.0),
                )
            else:
                if bx < -430.0 or bvx < -1.8:
                    depth = 28.0
                elif bx < -150.0:
                    depth = 40.0
                else:
                    depth = 54.0 if not protect_lead else 36.0
                gx_target = -pw + depth
                if bx < -pw + 95.0 and abs(by) > gh + 25.0:
                    gy_target = _clamp(by * 0.35, -48.0, 48.0)
                else:
                    dx_g = max(bx - (-pw), 24.0)
                    d_top = _HYPOT(dx_g, by + gh)
                    d_bot = _HYPOT(dx_g, by - gh)
                    y_aim_line = gh * (d_top - d_bot) / max(d_top + d_bot, 1.0)
                    frac_d = depth / dx_g
                    y_bis = by + (y_aim_line - by) * (1.0 - frac_d)
                    if bx < -300.0:
                        y_shade = _clamp(by * 0.55, -56.0, 56.0)
                        gy_target = _clamp(y_bis * 0.55 + y_shade * 0.45, -56.0, 56.0)
                    else:
                        gy_target = _clamp(y_bis, -54.0, 54.0)
                d_gk = _HYPOT(gx_target - gk.x, gy_target - gk.y)
                need_spr = (bx < -280.0 and d_gk > 70.0 and gk_sr > 0.52) or (bvx < -2.4 and d_gk > 38.0 and gk_sr > 0.25)
                inputs[0] = sdk.steer_to_point(
                    gk.x, gk.y, gk.vx, gk.vy, gx_target, gy_target,
                    arrive_radius=9.0, brake_lead=0.88, sprint=need_spr,
                )

        # -------------------------------------------------------------------
        # 4. Futsal 4-0 Fluid Rotation: Primary First -> Anchor -> Support/Far
        # -------------------------------------------------------------------
        primary_slot = 2
        best_pri_score = 1e9
        for s in (1, 2, 3, 4):
            mp = my_players[s]
            wrong_side = 3.8 if mp.x > bx + 20.0 else 0.0
            sc = float(my_tti[s]) + wrong_side
            if s == mem.prev_primary:
                sc -= 2.4
            if mp.stamina_ratio > 0.55:
                sc -= 1.2
            if sc < best_pri_score:
                best_pri_score = sc
                primary_slot = s
        mem.prev_primary = primary_slot

        others = [s for s in (1, 2, 3, 4) if s != primary_slot]
        fixo_ref_x = _clamp(bx - 210.0, -pw + 135.0, 95.0)
        fixo_ref_y = _clamp(by * 0.40, -110.0, 110.0)
        anchor_slot = others[0]
        best_anc_score = 1e9
        for s in others:
            mp = my_players[s]
            sc = _HYPOT(mp.x - fixo_ref_x, mp.y - fixo_ref_y)
            if s == 1:
                sc -= 50.0  # Slight preference for 1.25-stamina Slot 1
            if s == mem.prev_anchor:
                sc -= 38.0
            if sc < best_anc_score:
                best_anc_score = sc
                anchor_slot = s
        mem.prev_anchor = anchor_slot

        rem = [s for s in others if s != anchor_slot]
        s_a, s_b = rem[0], rem[1]
        if prt[s_a] > prt[s_b]:
            far_slot, sup_slot = s_a, s_b
        elif prt[s_b] > prt[s_a]:
            far_slot, sup_slot = s_b, s_a
        else:
            weak_sign = -1.0 if by >= 0.0 else 1.0
            score_a = my_players[s_a].x * 0.5 + my_players[s_a].y * weak_sign
            score_b = my_players[s_b].x * 0.5 + my_players[s_b].y * weak_sign
            if score_a >= score_b:
                far_slot, sup_slot = s_a, s_b
            else:
                far_slot, sup_slot = s_b, s_a

        poachers_in_box = 0
        for s in (1, 2, 3, 4):
            if s == primary_slot:
                continue
            if my_players[s].x > pw - 320.0 and abs(my_players[s].y) < 185.0:
                poachers_in_box += 1

        # -------------------------------------------------------------------
        # 5. Execute PRIMARY (F1) Action
        # -------------------------------------------------------------------
        pri = my_players[primary_slot]
        pri_attrs = self.own_attrs[primary_slot]
        pri_sr = pri.stamina_ratio
        pri_can_kick = sdk.can_kick(pri.x, pri.y, bx, by, kick_cooldown=pri.kick_cooldown)
        ko_side = 1.0 if ((state.match_id + state.tick // 300) % 2 == 0) else -1.0

        if state.is_opp_kickoff:
            inputs[primary_slot] = sdk.steer_to_point(
                pri.x, pri.y, pri.vx, pri.vy, -135.0, _clamp(by, -60.0, 60.0),
                arrive_radius=8.0, brake_lead=0.85,
            )
        elif state.is_our_kickoff:
            # Let 0.195 max-sprint Slot 2 take kickoff if close, pushing into wide channel
            ko_aim_x, ko_aim_y = 260.0, ko_side * 225.0
            if pri_can_kick and (bx - pri.x > 1.5):
                ko_c = int(ko_side * 45)
                inputs[primary_slot] = sdk.steer_to_point(pri.x, pri.y, pri.vx, pri.vy, ko_aim_x, ko_aim_y) | sdk.KICK_BITS_STANDARD
                curves[primary_slot] = ko_c
            else:
                inputs[primary_slot] = _drive_carry_steer(pri, bx, by, bvx, bvy, ko_aim_x, ko_aim_y, sprint=(pri_sr > 0.40), contested=True)
        elif pri_can_kick:
            kicked = False
            dx_ball = bx - pri.x

            # A. Emergency defensive clear in deep own half
            if bx < -280.0 and (opp_close_ball < 95.0 or best_opp_tti <= my_tti[primary_slot] + 8) and dx_ball > 2.5:
                cx, cy, c_cur = self._best_clear_target(bx, by, opp_players, pw)
                if _kick_align_cos(pri.x, pri.y, bx, by, cx, cy) >= 0.55:
                    c_tier = sdk.KICK_TIER_POWER if (opp_close_ball < 68.0 and pri.stamina >= 0.45) else sdk.KICK_TIER_STANDARD
                    inputs[primary_slot] = sdk.steer_to_point(pri.x, pri.y, pri.vx, pri.vy, cx, cy) | KICK_TIER_BITS[c_tier]
                    curves[primary_slot] = c_cur
                    kicked = True

            # B. Shot / Magnus Curve / Wall-English Bank / Backboard Carom
            if not kicked and dx_ball > 2.5 and (bx > 170.0 or opp_gk_off_line):
                should_shoot, s_tier, s_curve, aim_x, aim_y = self._choose_shot_or_carom(
                    pri, pri_attrs, bx, by, bvx, bvy, b_omega,
                    opp_players, opp_gk, pw, ph, gh, br,
                    opp_close_ball, opp_gk_off_line, poachers_in_box,
                )
                if should_shoot:
                    cos_align = _kick_align_cos(pri.x, pri.y, bx, by, aim_x, aim_y)
                    if s_curve != 0 or cos_align >= 0.62:
                        inputs[primary_slot] = sdk.steer_to_point(pri.x, pri.y, pri.vx, pri.vy, aim_x, aim_y) | KICK_TIER_BITS[s_tier]
                        curves[primary_slot] = s_curve
                        mem.shot_live_timer = 34
                        kicked = True

            # C. Mourinho late corner-pin when protecting a lead
            if not kicked and protect_lead and bx > 430.0 and abs(by) > 155.0 and dx_ball > 2.0:
                inputs[primary_slot] = sdk.steer_to_point(pri.x, pri.y, pri.vx, pri.vy, pw, by) | sdk.KICK_BITS_SOFT
                kicked = True

            # D. Futsal 4-0 Passing Triangles / Curved Through-Pass / Bank Pass
            if not kicked:
                allow_gk_pass = (bx < -220.0 and pri.x < bx and opp_close_ball < 80.0) or (bx > 220.0 and clear_control and gk.x > -660.0)
                found_p, p_slot, p_tier, p_curve, p_tx, p_ty = self._find_best_pass(
                    pri, my_players, opp_players, bx, by, pw, ph, br,
                    allow_gk_outlet=allow_gk_pass, in_def_relief=(bx < -140.0),
                )
                if found_p:
                    cos_align = _kick_align_cos(pri.x, pri.y, bx, by, p_tx, p_ty)
                    req_cos = 0.66 if opp_close_ball < 65.0 else 0.80
                    if cos_align >= req_cos and (p_tx > bx - 15.0 or p_slot == 0 or (bx > pw - 190.0 and abs(by) > 108.0)):
                        inputs[primary_slot] = sdk.steer_to_point(pri.x, pri.y, pri.vx, pri.vy, p_tx, p_ty) | KICK_TIER_BITS[p_tier]
                        curves[primary_slot] = p_curve
                        mem.pass_run_timer[primary_slot] = 42
                        kicked = True

            # E. Pressure-Adaptive Progressive Kick (Midfield & Attack!) — avoid blind clears in midfield!
            if not kicked and dx_ball > 3.0:
                aim_x, aim_y = self._choose_approach_aim(bx, by, opp_players, opp_gk, pw, gh, br)
                cos_aim = _kick_align_cos(pri.x, pri.y, bx, by, aim_x, aim_y)
                if opp_close_ball < 82.0 and cos_aim >= 0.72:
                    if bx < -230.0:
                        cx, cy, _ = self._best_clear_target(bx, by, opp_players, pw)
                        if _kick_align_cos(pri.x, pri.y, bx, by, cx, cy) >= 0.62:
                            inputs[primary_slot] = sdk.steer_to_point(pri.x, pri.y, pri.vx, pri.vy, cx, cy) | sdk.KICK_BITS_STANDARD
                            kicked = True
                    if not kicked:
                        p_tier = sdk.KICK_TIER_POWER if (bx > 360.0 and abs(aim_y) <= gh + 10.0 and pri.stamina >= 0.48) else (sdk.KICK_TIER_STANDARD if bx > 260.0 else sdk.KICK_TIER_MEDIUM)
                        inputs[primary_slot] = sdk.steer_to_point(pri.x, pri.y, pri.vx, pri.vy, aim_x, aim_y) | KICK_TIER_BITS[p_tier]
                        kicked = True
                elif bx > 290.0 and opp_close_ball < 100.0 and cos_aim >= 0.88 and abs(aim_y) <= gh + 10.0:
                    p_tier = sdk.KICK_TIER_POWER if (bx > 360.0 and pri.stamina >= 0.48) else sdk.KICK_TIER_STANDARD
                    inputs[primary_slot] = sdk.steer_to_point(pri.x, pri.y, pri.vx, pri.vy, aim_x, aim_y) | KICK_TIER_BITS[p_tier]
                    kicked = True
                elif bx > 380.0 and opp_close_ball < 72.0 and dx_ball > 2.0:
                    cut_y = -28.0 if by > 60.0 else (28.0 if by < -60.0 else 0.0)
                    cut_x = pw - 135.0 if abs(by) > 120.0 else pw
                    if _kick_align_cos(pri.x, pri.y, bx, by, cut_x, cut_y) >= 0.55:
                        c_tier = sdk.KICK_TIER_MEDIUM if abs(by) > 120.0 else (sdk.KICK_TIER_POWER if pri.stamina >= 0.48 else sdk.KICK_TIER_STANDARD)
                        inputs[primary_slot] = sdk.steer_to_point(pri.x, pri.y, pri.vx, pri.vy, cut_x, cut_y) | KICK_TIER_BITS[c_tier]
                        mem.shot_live_timer = 30
                        kicked = True
                elif -180.0 < bx < 360.0 and _HYPOT(bvx, bvy) < 2.6 and pri.stamina > 0.54 and opp_close_ball < 120.0 and cos_aim >= 0.86:
                    inputs[primary_slot] = sdk.steer_to_point(pri.x, pri.y, pri.vx, pri.vy, aim_x, aim_y) | sdk.KICK_BITS_SOFT
                    kicked = True

            if not kicked:
                aim_x, aim_y = self._choose_approach_aim(bx, by, opp_players, opp_gk, pw, gh, br)
                inputs[primary_slot] = _drive_carry_steer(
                    pri, bx, by, bvx, bvy, aim_x, aim_y,
                    sprint=(pri_sr > 0.68 and opp_close_ball < 80.0),
                    contested=(opp_close_ball < 75.0),
                )
        else:
            t_int = min(my_tti[primary_slot], n_traj)
            ix, iy = txs[t_int], tys[t_int]
            ivx, ivy = tvxs[t_int], tvys[t_int]
            dist_ball = _HYPOT(ix - pri.x, iy - pri.y)
            contested = best_opp_tti <= my_tti[primary_slot] + 4
            race_urgent = contested and dist_ball < 175.0 and pri_sr > 0.66
            breakaway_spr = (bx > 150.0 and my_tti[primary_slot] + 5 < best_opp_tti and pri_sr > 0.70)
            forecheck_spr = (bx > 280.0 and dist_ball > 120.0 and pri_sr > 0.80)
            use_spr = race_urgent or breakaway_spr or forecheck_spr

            if we_have_control or my_tti[primary_slot] <= best_opp_tti + 2:
                aim_x, aim_y = self._choose_approach_aim(ix, iy, opp_players, opp_gk, pw, gh, br)
                inputs[primary_slot] = _drive_carry_steer(
                    pri, ix, iy, ivx, ivy, aim_x, aim_y,
                    sprint=use_spr, contested=contested,
                )
            else:
                inputs[primary_slot] = sdk.steer_to_point(
                    pri.x, pri.y, pri.vx, pri.vy, ix, iy,
                    arrive_radius=2.0, brake_lead=0.18, sprint=use_spr,
                )

        # Identify deepest weak-side box/slot threat for Cobertura marking
        far_opp = deepest_opp
        best_far_x = 999.0
        for op in opp_players:
            if _HYPOT(op.x - bx, op.y - by) > 65.0 and op.x < best_far_x:
                best_far_x = op.x
                far_opp = op

        # -------------------------------------------------------------------
        # 6. Execute ANCHOR (Cierre) Rest-Defense — Central Slot & Cobertura
        # -------------------------------------------------------------------
        if anchor_slot != primary_slot:
            anc = my_players[anchor_slot]
            anc_sr = anc.stamina_ratio
            if protect_lead:
                fixo_cap = 45.0
            elif desperate:
                fixo_cap = 155.0
            elif chase_deficit:
                fixo_cap = 115.0
            else:
                fixo_cap = 88.0

            if state.is_opp_kickoff:
                ax_t, ay_t = -260.0, _clamp(by * 0.4, -70.0, 70.0)
            elif state.is_our_kickoff:
                ax_t, ay_t = -230.0, 0.0
            elif bx < -320.0:
                # Deep defense: Anchor protects central slot & screens weak-side striker
                if far_opp.x < -380.0 and abs(far_opp.y) < 145.0:
                    ax_t = _clamp(min(bx - 35.0, far_opp.x - 42.0, -pw + 185.0), -pw + 112.0, -pw + 195.0)
                    ay_t = _clamp(far_opp.y * 0.55 + by * 0.25, -66.0, 66.0)
                else:
                    ax_t = _clamp(max(bx - 45.0, -pw + 112.0), -pw + 112.0, -pw + 195.0)
                    ay_t = _clamp(by * 0.28, -54.0, 54.0)
            elif not we_have_control:
                ax_t = _clamp(min(bx * 0.65 - 245.0, deepest_opp.x - 50.0), -pw + 115.0, 40.0)
                ay_t = _clamp(deepest_opp.y * 0.52 + by * 0.28, -145.0, 145.0)
            else:
                ax_t = _clamp(min(bx - 165.0, deepest_opp.x - 58.0, fixo_cap), -pw + 115.0, fixo_cap)
                ay_t = _clamp(deepest_opp.y * 0.50 + by * 0.35, -140.0, 140.0)

            d_anc = _HYPOT(ax_t - anc.x, ay_t - anc.y)
            anc_spr = (
                (not we_have_control and anc.x > bx - 15.0 and anc_sr > 0.56)
                or (d_anc > 190.0 and anc_sr > 0.82)
            )
            anc_brake = 0.25 if d_anc > 95.0 else 0.88
            if sdk.can_kick(anc.x, anc.y, bx, by, kick_cooldown=anc.kick_cooldown) and (bx - anc.x > 4.0):
                cx, cy, c_cur = self._best_clear_target(bx, by, opp_players, pw)
                if _kick_align_cos(anc.x, anc.y, bx, by, cx, cy) >= 0.70:
                    inputs[anchor_slot] = sdk.steer_to_point(anc.x, anc.y, anc.vx, anc.vy, cx, cy) | sdk.KICK_BITS_STANDARD
                    curves[anchor_slot] = c_cur
                else:
                    inputs[anchor_slot] = sdk.steer_to_point(anc.x, anc.y, anc.vx, anc.vy, ax_t, ay_t, arrive_radius=12.0, brake_lead=anc_brake, sprint=anc_spr)
            else:
                inputs[anchor_slot] = sdk.steer_to_point(
                    anc.x, anc.y, anc.vx, anc.vy, ax_t, ay_t,
                    arrive_radius=12.0, brake_lead=anc_brake, sprint=anc_spr,
                )

        # -------------------------------------------------------------------
        # 7. Execute SUPPORT (F2) — Triangle Outlet / Cobertura / Touchline Trap
        # -------------------------------------------------------------------
        att_box_hold = (bx > 180.0 and bvx > -4.6) or (bx > 420.0)
        def_compact = (bx < -140.0 and not clear_control) or (not att_box_hold and not we_have_control)
        if sup_slot != primary_slot and sup_slot != anchor_slot:
            sup = my_players[sup_slot]
            sup_sr = sup.stamina_ratio
            sup_kicked = False
            if sdk.can_kick(sup.x, sup.y, bx, by, kick_cooldown=sup.kick_cooldown) and (bx - sup.x > 4.0):
                if bx > 180.0:
                    sh_ok, s_t, s_c, ax, ay = self._choose_shot_or_carom(
                        sup, self.own_attrs[sup_slot], bx, by, bvx, bvy, b_omega,
                        opp_players, opp_gk, pw, ph, gh, br,
                        opp_close_ball, opp_gk_off_line, poachers_in_box,
                    )
                    if sh_ok:
                        inputs[sup_slot] = sdk.steer_to_point(sup.x, sup.y, sup.vx, sup.vy, ax, ay) | KICK_TIER_BITS[s_t]
                        curves[sup_slot] = s_c
                        mem.shot_live_timer = 30
                        sup_kicked = True
                elif _kick_align_cos(sup.x, sup.y, bx, by, bx + 200.0, -by * 0.4) >= 0.78:
                    inputs[sup_slot] = sdk.steer_to_point(sup.x, sup.y, sup.vx, sup.vy, bx + 200.0, -by * 0.4) | sdk.KICK_BITS_MEDIUM
                    sup_kicked = True

            if not sup_kicked:
                if state.is_opp_kickoff:
                    sx_t, sy_t = -155.0, -140.0 if by >= 0.0 else 140.0
                elif state.is_our_kickoff:
                    sx_t, sy_t = -15.0, ko_side * 165.0
                elif mem.shot_live_timer > 0 and bx > 180.0:
                    sx_t = pw - 150.0
                    sy_t = 36.0 if by >= 0.0 else -36.0
                elif att_box_hold:
                    sx_t = _clamp(bx - 65.0, 200.0, pw - 145.0)
                    side = -1.0 if by >= 0.0 else 1.0
                    sy_t = _clamp(by + side * 120.0, -185.0, 185.0)
                elif def_compact:
                    if bx < 80.0 and abs(by) > 185.0 and opp_close_ball < 65.0:
                        # Touchline trap: pinch inside passing lane back to center
                        sx_t = _clamp(bx - 48.0, -pw + 145.0, 160.0)
                        sy_t = by - (72.0 if by > 0.0 else -72.0)
                    else:
                        sx_t = _clamp(bx - 48.0, -pw + 150.0, 180.0)
                        sy_t = _clamp(by * 0.50 - (46.0 if by >= 0.0 else -46.0), -135.0, 135.0)
                else:
                    sx_t = _clamp(bx + 145.0, -300.0, 440.0)
                    side = -1.0 if by >= 0.0 else 1.0
                    sy_t = side * 155.0

                d_sup = _HYPOT(sx_t - sup.x, sy_t - sup.y)
                recover_spr = (def_compact and sup.x > bx + 25.0 and sup_sr > 0.62)
                sup_spr = (
                    recover_spr
                    or (mem.shot_live_timer > 0 and d_sup > 65.0 and sup_sr > 0.68)
                    or (d_sup > 210.0 and sup_sr > 0.82)
                )
                sup_brake = 0.22 if (recover_spr or d_sup > 105.0) else 0.82
                inputs[sup_slot] = sdk.steer_to_point(
                    sup.x, sup.y, sup.vx, sup.vy, sx_t, sy_t,
                    arrive_radius=11.0, brake_lead=sup_brake, sprint=sup_spr,
                )

        # -------------------------------------------------------------------
        # 8. Execute FAR_POST (F3) — Give-and-Go / Segundo Palo / Back-Door Lock
        # -------------------------------------------------------------------
        if far_slot != primary_slot and far_slot != anchor_slot:
            far = my_players[far_slot]
            far_sr = far.stamina_ratio
            far_kicked = False
            if sdk.can_kick(far.x, far.y, bx, by, kick_cooldown=far.kick_cooldown) and (bx - far.x > 1.0):
                sh_ok, s_t, s_c, ax, ay = self._choose_shot_or_carom(
                    far, self.own_attrs[far_slot], bx, by, bvx, bvy, b_omega,
                    opp_players, opp_gk, pw, ph, gh, br,
                    opp_close_ball, opp_gk_off_line, poachers_in_box,
                )
                if sh_ok:
                    inputs[far_slot] = sdk.steer_to_point(far.x, far.y, far.vx, far.vy, ax, ay) | KICK_TIER_BITS[s_t]
                    curves[far_slot] = s_c
                    mem.shot_live_timer = 30
                    far_kicked = True
                elif bx > pw - 240.0 and _kick_align_cos(far.x, far.y, bx, by, pw, 0.0) >= 0.72:
                    f_tier = sdk.KICK_TIER_POWER if far.stamina >= 0.55 else sdk.KICK_TIER_STANDARD
                    inputs[far_slot] = sdk.steer_to_point(far.x, far.y, far.vx, far.vy, pw, 0.0) | KICK_TIER_BITS[f_tier]
                    mem.shot_live_timer = 30
                    far_kicked = True

            if not far_kicked:
                weak_sign = -1.0 if by >= 0.0 else 1.0
                if state.is_opp_kickoff:
                    fx_t, fy_t = -140.0, weak_sign * 185.0
                elif state.is_our_kickoff:
                    fx_t, fy_t = -25.0, -ko_side * 165.0
                elif mem.shot_live_timer > 0 and bx > 180.0:
                    fx_t = pw - 100.0
                    fy_t = weak_sign * 54.0
                elif att_box_hold:
                    if bx < 280.0:
                        fx_t = _clamp(bx + 210.0, 220.0, 560.0)
                        fy_t = weak_sign * 130.0
                    else:
                        fx_t = _clamp(bx + 100.0, 460.0, pw - 90.0)
                        fy_t = weak_sign * 70.0
                elif def_compact and bx < -240.0:
                    if far_opp.x < -360.0 and abs(far_opp.y) < 160.0:
                        fx_t = _clamp(far_opp.x - 32.0, -pw + 150.0, 180.0)
                        fy_t = _clamp(far_opp.y * 0.80, -105.0, 105.0)
                    else:
                        fx_t = _clamp(bx - 40.0, -pw + 160.0, 200.0)
                        fy_t = weak_sign * 66.0
                elif def_compact:
                    fx_t = _clamp(bx + 170.0, 20.0, 440.0)
                    fy_t = weak_sign * 145.0
                elif prt[far_slot] > 0:
                    fx_t = _clamp(bx + 210.0, 50.0, pw - 95.0)
                    fy_t = weak_sign * 85.0
                elif bx < -140.0:
                    fx_t = _clamp(bx + 240.0, -180.0, 340.0)
                    fy_t = weak_sign * 180.0
                else:
                    fx_t = _clamp(bx + 210.0, 80.0, 540.0)
                    fy_t = weak_sign * 140.0

                d_far = _HYPOT(fx_t - far.x, fy_t - far.y)
                recover_spr = (def_compact and far.x > bx + 30.0 and far_sr > 0.62)
                far_spr = (
                    recover_spr
                    or (prt[far_slot] > 0 and far_sr > 0.68)
                    or (mem.shot_live_timer > 0 and d_far > 65.0 and far_sr > 0.68)
                    or (d_far > 210.0 and far_sr > 0.82)
                )
                far_brake = 0.22 if (recover_spr or d_far > 105.0) else 0.80
                inputs[far_slot] = sdk.steer_to_point(
                    far.x, far.y, far.vx, far.vy, fx_t, fy_t,
                    arrive_radius=10.5, brake_lead=far_brake, sprint=far_spr,
                )

        return inputs, curves


_ENGINE = BotEngine()


def main() -> None:
    sdk.run_bot(
        TEAM_NAME,
        ROSTER,
        _ENGINE.step,
        reset_fn=_ENGINE.on_reset,
        init_fn=_ENGINE.on_init,
    )


if __name__ == "__main__":
    main()
