"""Bastion Relampago FC (team_03) — Tournament v9 5-3-2 Low-Block Counter-Attack Bot.

Archetype: 3. Low-Block Counter-Attack (5-3-2)
- Formation:
    0: GK   (Shot-stopper & fast vertical counter distributor)
    1: LWB  (Left Wing-Back — tucks into back-5 shell, overlaps on counter)
    2: LCB  (Left Center-Back — half-space & channel blocker)
    6: CCB  (Central Center-Back — organizes back-3 & protects D-zone)
    3: RCB  (Right Center-Back — half-space & channel blocker)
    4: RWB  (Right Wing-Back — tucks into back-5 shell, overlaps on counter)
    5: LCM  (Left Central Midfielder — screens half-space, hits diagonals, late runner)
    8: CCM  (Central Midfielder / Pivot — screens Zone 14, connects back-5 to front-2)
    7: RCM  (Right Central Midfielder — screens half-space, hits diagonals, late runner)
    9: LST  (Left Striker — high resting outlet & explosive channel sprinter)
   10: RST  (Right Striker — high resting outlet & clinical counter finisher)

Built on `sdk/haxball_sdk.py` (`v1.0.0`) using `TeamAgent`, `TeamSkillRunner`,
`BallPredictor.predict_outdoor_shot`, `batch_time_to_intercept_traj`, and all 7
specialized 11v11 outdoor skills (`GoalkeeperArcSkill`, `GoalKickSkill`,
`ThrowInSkill`, `CornerKickSkill`, `BarrierHoldSkill`, `OffsideSafeRunSkill`,
`ShotLineJockeySkill`).
"""

from __future__ import annotations

import math
from pathlib import Path
import sys

_HERE = Path(__file__).resolve()
_SDK_DIR = _HERE.parents[3] / "sdk"
if not _SDK_DIR.exists():
    _SDK_DIR = _HERE.parents[2] / "sdk"
sys.path.insert(0, str(_SDK_DIR))

import haxball_sdk as sdk  # noqa: E402


TEAM_NAME = "Bastion Relampago FC"

# 5-3-2 Position-by-position attribute priorities (sum == 0.0 per slot):
# - 0 GK:      Finesse > Speed > Cruising Speed > Stamina Regen
# - 1,4 WB:    Stamina Regen > Speed > Cruising Speed > Finesse
# - 2,3 CB:    Cruising Speed > Finesse > Speed > Stamina Regen
# - 6 CCB:     Cruising Speed > Finesse > Stamina Regen > Speed
# - 5,8,7 CM:  Cruising Speed > Stamina Regen > Finesse > Speed
# - 9,10 ST:   Speed > Finesse > Stamina Regen > Cruising Speed
ROSTER: list[dict[str, float]] = [
    # 0: GK  (Finesse > Speed > Cruising Speed > Stamina Regen)
    {"cruise": 0.68, "sprint": 0.70, "kick": -0.40, "stamina": -1.00, "regen": -0.70, "finesse": 0.72},
    # 1: LWB (Stamina Regen > Speed > Cruising Speed > Finesse)
    {"cruise": 0.60, "sprint": 0.75, "kick": -0.30, "stamina": -1.00, "regen": 0.80, "finesse": -0.85},
    # 2: LCB (Cruising Speed > Finesse > Speed > Stamina Regen)
    {"cruise": 0.85, "sprint": 0.25, "kick": 0.10, "stamina": -1.00, "regen": -0.50, "finesse": 0.30},
    # 3: RCB (Cruising Speed > Finesse > Speed > Stamina Regen)
    {"cruise": 0.85, "sprint": 0.25, "kick": 0.10, "stamina": -1.00, "regen": -0.50, "finesse": 0.30},
    # 4: RWB (Stamina Regen > Speed > Cruising Speed > Finesse)
    {"cruise": 0.60, "sprint": 0.75, "kick": -0.30, "stamina": -1.00, "regen": 0.80, "finesse": -0.85},
    # 5: LCM (Cruising Speed > Stamina Regen > Finesse > Speed)
    {"cruise": 0.85, "sprint": -0.15, "kick": -0.10, "stamina": -1.00, "regen": 0.40, "finesse": 0.00},
    # 6: CCB (Cruising Speed > Finesse > Stamina Regen > Speed)
    {"cruise": 0.85, "sprint": -0.15, "kick": 0.05, "stamina": -1.00, "regen": -0.10, "finesse": 0.35},
    # 7: RCM (Cruising Speed > Stamina Regen > Finesse > Speed)
    {"cruise": 0.85, "sprint": -0.15, "kick": -0.10, "stamina": -1.00, "regen": 0.40, "finesse": 0.00},
    # 8: CCM (Cruising Speed > Stamina Regen > Finesse > Speed)
    {"cruise": 0.85, "sprint": -0.15, "kick": -0.10, "stamina": -1.00, "regen": 0.40, "finesse": 0.00},
    # 9: LST (Speed > Finesse > Stamina Regen > Cruising Speed) — Mid-Season clinical finisher upgrade
    {"cruise": 0.03, "sprint": 0.92, "kick": -0.15, "stamina": -1.00, "regen": 0.08, "finesse": 0.12},
    # 10: RST (Speed > Finesse > Stamina Regen > Cruising Speed) — Pre-DE twin-finisher upgrade
    {"cruise": 0.10, "sprint": 0.95, "kick": -0.29, "stamina": -1.00, "regen": 0.11, "finesse": 0.13},
]

_CURVE_CANDS = (0, -70, 70, -100, 100)
_BOX_CURVE_CANDS = (0, -65, 65, -85, 85, -100, 100)
_SQRT = math.sqrt
_HYPOT = math.hypot


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


class _MatchMem:
    __slots__ = (
        "primary_slot",
        "primary_hold_until",
        "sp_taker",
        "sp_start_tick",
        "sp_kind",
    )

    def __init__(self) -> None:
        self.primary_slot: int = 8
        self.primary_hold_until: int = -1
        self.sp_taker: int = -1
        self.sp_start_tick: int = -1
        self.sp_kind: int = sdk.SET_PIECE_NONE


def _eval_shot(
    p: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    pred: sdk.BallPredictor,
    opp_gk: sdk.PlayerView | None,
    tier: int,
) -> tuple[bool, int, float, float]:
    """Evaluate curved/straight outdoor shots using `pred.predict_outdoor_shot`."""
    b = state.ball
    bx, by = b.x, b.y
    pw = cfg.pitch_half_width
    mouth = cfg.goal_half_height - sdk.BALL_RADIUS - 3.0
    attrs = p.attributes if p.attributes is not None else cfg.my_attrs[p.slot]
    gk_slot = opp_gk.slot if opp_gk is not None else None
    gk_x = opp_gk.x if opp_gk is not None else pw - 20.0
    gk_y = opp_gk.y if opp_gk is not None else 0.0
    gk_spd = opp_gk.attributes.max_sprint_speed if (opp_gk is not None and opp_gk.attributes is not None) else 4.35

    best_found = False
    best_curve = 0
    best_cy = 0.0
    best_score = -1e9

    cands = _BOX_CURVE_CANDS if bx > 700.0 else _CURVE_CANDS
    clr_min = 1.1 if bx > 840.0 else 1.5
    for curve in cands:
        nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
            p.x, p.y, bx, by, b.vx, b.vy, b.omega,
            tier=tier, curve=curve, stamina=p.stamina, attrs=attrs,
            stamina_enabled=cfg.stamina_enabled,
            variable_kick_enabled=cfg.variable_kick_enabled,
            curve_shots_enabled=cfg.curve_shots_enabled,
            player_stats_enabled=cfg.player_stats_enabled,
            kick_power_mults=cfg.kick_power_mults,
            kick_spin_carryover=cfg.kick_spin_carryover,
            max_curve_stamina_cost=cfg.max_curve_stamina_cost,
        )
        if nvx <= 2.4:
            continue

        hit, _, cross_y, end_t, min_clr = pred.predict_outdoor_shot(
            bx, by, nvx, nvy, nomega,
            obstacles=state.opp_players,
            stride=3, max_ticks=72,
            obstacle_radius=sdk.PLAYER_RADIUS + 2.5,
            exclude_slot=gk_slot,
        )
        if not hit or min_clr < clr_min or abs(cross_y) > mouth:
            continue

        # Check whether the shot beats the opponent GK laterally / in arrival time
        gk_sep = abs(cross_y - gk_y)
        gk_dist_x = abs(pw - gk_x)
        gk_reach = end_t * (gk_spd * 0.44) + 16.0
        if gk_dist_x < 95.0 and gk_sep < gk_reach * 0.44 and bx < 840.0:
            continue

        post_margin = mouth - abs(cross_y)
        sc = gk_sep * 1.65 + min(post_margin, 32.0) * 0.55 + min(min_clr, 60.0) * 0.25 - end_t * 1.65 - abs(curve) * 0.06
        if sc > best_score:
            best_score = sc
            best_found = True
            best_curve = curve
            best_cy = cross_y

    return best_found, best_curve, best_cy, best_score


def _choose_counter_pass(
    kicker: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    offside_line: float,
    exempt_offside: bool,
    *,
    allow_backward: bool = True,
    min_gain_x: float = -160.0,
) -> tuple[float, float, int, float]:
    """Select the highest-EV vertical counter / switch / cutback pass."""
    bx, by = state.ball.x, state.ball.y
    pw, ph = cfg.pitch_half_width, cfg.pitch_half_height
    opps = state.opp_players
    onside_limit = max(bx - 1.0, offside_line - 10.0)

    best_score = -1e9
    best_tx = bx + 200.0
    best_ty = by * 0.5
    best_tier = sdk.KICK_TIER_STANDARD

    for tm in state.my_players:
        if tm.slot == kicker.slot or tm.slot == 0:
            continue
        if not exempt_offside and tm.is_offside_flagged:
            continue
        if not exempt_offside and tm.x > onside_limit:
            continue
        gain_x = tm.x - bx
        if gain_x < min_gain_x:
            continue
        if not allow_backward and gain_x < 35.0:
            continue

        # Lead pass ahead of runner into space (vertical counter bias, feet-safe in buildup)
        lead_x = 18.0 if bx < 150.0 else (32.0 if tm.slot in (9, 10, 1, 4) else 14.0)
        tx = _clamp(tm.x + tm.vx * 10.0 + lead_x, -pw + 90.0, pw - 75.0)
        ty = _clamp(tm.y + tm.vy * 10.0, -ph + 75.0, ph - 75.0)
        if not exempt_offside and tx > onside_limit:
            tx = onside_limit

        dist = _HYPOT(tx - bx, ty - by)
        if dist < 85.0 or dist > 1050.0:
            continue

        min_opp_d2 = 1e9
        for o in opps:
            dx = o.x - tx
            dy = o.y - ty
            d2 = dx * dx + dy * dy
            if d2 < min_opp_d2:
                min_opp_d2 = d2
        min_opp_d = _SQRT(min_opp_d2)

        # Low-Block Counter bonuses:
        # 1. Striker vertical outlet pass from deep/midfield
        outlet_bonus = 95.0 if (tm.slot in (9, 10) and bx < 220.0 and gain_x > 140.0 and min_opp_d > 95.0) else 0.0
        # 2. Wide Wing-Back release pass out of low block
        wb_bonus = 70.0 if (tm.slot in (1, 4) and bx < 100.0 and gain_x > 90.0 and min_opp_d > 130.0) else 0.0
        # 3. Final-third square box cutback or Zone 14 arrival
        cutback_bonus = 75.0 if (bx > 760.0 and tx > 860.0 and abs(ty) < 165.0 and tm.y * by <= 0.0) else 0.0
        box_bonus = (120.0 + cutback_bonus) if (tx > 720.0 and abs(ty) < 250.0) else 0.0
        # 4. Early diagonal switch / wide channel breakaway behind pushed-up fullbacks
        channel_bonus = 80.0 if (bx < 350.0 and gain_x > 180.0 and abs(ty) > 200.0 and min_opp_d > 140.0) else 0.0
        switch_bonus = 75.0 if (abs(ty - by) > 280.0 and gain_x > 40.0 and min_opp_d > 190.0) else 0.0

        pre_sc = (
            gain_x * 0.56
            + min(min_opp_d, 240.0) * 0.92
            + outlet_bonus
            + wb_bonus
            + box_bonus
            + channel_bonus
            + switch_bonus
            + 130.0
        )
        if pre_sc <= best_score:
            continue

        clr = sdk.lane_min_clearance(bx, by, tx, ty, opps, radius=22.0, pad=34.0)
        if clr < 2.0:
            continue

        sc = (
            gain_x * 0.56
            + min(clr, 95.0) * 1.35
            + min(min_opp_d, 240.0) * 0.92
            + outlet_bonus
            + wb_bonus
            + box_bonus
            + channel_bonus
            + switch_bonus
            - abs(ty) * 0.025
        )
        if dist > 680.0:
            sc -= (dist - 680.0) * 0.10

        if sc > best_score:
            best_score = sc
            best_tx = tx
            best_ty = ty
            if dist < 240.0:
                best_tier = sdk.KICK_TIER_SOFT
            elif dist < 440.0:
                best_tier = sdk.KICK_TIER_MEDIUM
            elif dist < 700.0:
                best_tier = sdk.KICK_TIER_STANDARD
            else:
                best_tier = sdk.KICK_TIER_POWER

    return best_tx, best_ty, best_tier, best_score


class TeamGoalKickSkill(sdk.GoalKickSkill):
    """GoalKickSkill wrapper normalizing global Blue `setPieceKickerSlot` to team-local slot."""

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, sdk.SkillStatus]:
        orig_ks = state.set_piece_kicker_slot
        if orig_ks is not None and orig_ks >= cfg.team_size:
            state.set_piece_kicker_slot = orig_ks % cfg.team_size
            try:
                return super().step(state, cfg, slot, pred)
            finally:
                state.set_piece_kicker_slot = orig_ks
        return super().step(state, cfg, slot, pred)


class BastionThrowInSkill(sdk.ThrowInSkill):
    """ThrowInSkill with barrier-wall detour routing along the outer sideline apron."""

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, sdk.SkillStatus]:
        if not state.is_our_set_piece or state.set_piece_kind != sdk.SET_PIECE_THROW_IN:
            return sdk.INPUT_NONE, 0, sdk.SkillStatus.DONE
        p = state.my_players[slot]
        sx, sy = state.set_piece_spot_x, state.set_piece_spot_y
        pw, ph = cfg.pitch_half_width, cfg.pitch_half_height
        side = 1.0 if sy >= 0.0 else -1.0
        apron_y = sy + side * 44.0

        # If still inside the pitch and an opponent wall blocks direct path to (sx, apron_y),
        # exit onto the outer sideline apron on the open side (+/- 215u from sx) first!
        if (p.y * side) < (ph + 12.0):
            clr = sdk.lane_min_clearance(p.x, p.y, sx, apron_y, state.opp_players, radius=34.0, pad=50.0)
            if clr < 0.0:
                left_x = _clamp(sx - 215.0, -pw - 50.0, pw + 50.0)
                right_x = _clamp(sx + 215.0, -pw - 50.0, pw + 50.0)
                clr_l = sdk.lane_min_clearance(p.x, p.y, left_x, apron_y, state.opp_players, radius=34.0, pad=50.0)
                clr_r = sdk.lane_min_clearance(p.x, p.y, right_x, apron_y, state.opp_players, radius=34.0, pad=50.0)
                # Prefer side with higher clearance (or closer if both open)
                if clr_r > clr_l + 5.0:
                    wp_x = right_x
                elif clr_l > clr_r + 5.0:
                    wp_x = left_x
                else:
                    wp_x = left_x if abs(p.x - left_x) <= abs(p.x - right_x) else right_x
                bits = sdk.steer_around_circle(
                    p.x, p.y, p.vx, p.vy, wp_x, apron_y, sx, sy,
                    avoid_radius=172.0, margin=14.0,
                    sprint=(self.sprint and p.stamina_ratio > 0.25),
                )
                done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
                return bits, 0, (sdk.SkillStatus.DONE if done else sdk.SkillStatus.RUNNING)

        return super().step(state, cfg, slot, pred)


class BastionCornerKickSkill(sdk.CornerKickSkill):
    """CornerKickSkill with barrier-wall detour onto the outer sideline apron."""

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, sdk.SkillStatus]:
        if not state.is_our_set_piece or state.set_piece_kind != sdk.SET_PIECE_CORNER_KICK:
            return sdk.INPUT_NONE, 0, sdk.SkillStatus.DONE
        p = state.my_players[slot]
        sx, sy = state.set_piece_spot_x, state.set_piece_spot_y
        pw, ph = cfg.pitch_half_width, cfg.pitch_half_height
        side = 1.0 if sy >= 0.0 else -1.0
        if (p.y * side) < (ph + 12.0):
            apron_y = sy + side * 44.0
            wp_x = min(p.x, pw - 68.0)
            clr = sdk.lane_min_clearance(p.x, p.y, wp_x, apron_y, state.opp_players, radius=34.0, pad=50.0)
            if clr < 0.0:
                alt_x = pw - 220.0
                bits = sdk.steer_around_circle(
                    p.x, p.y, p.vx, p.vy, alt_x, apron_y, sx, sy,
                    avoid_radius=172.0, margin=14.0,
                    sprint=(self.sprint and p.stamina_ratio > 0.25),
                )
                done = self.max_ticks is not None and (self.ticks + 1) >= self.max_ticks
                return bits, 0, (sdk.SkillStatus.DONE if done else sdk.SkillStatus.RUNNING)
        return super().step(state, cfg, slot, pred)


def _pick_unobstructed_taker(
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    sx: float,
    sy: float,
    preferred: tuple[int, ...],
    *,
    is_corner: bool = False,
    exclude_slots: tuple[int, ...] = (),
) -> int:
    """Pick closest outfield player with a physically clear path to the outer apron."""
    best_slot = -1
    best_cost = 1e9
    opps = state.opp_players
    side = 1.0 if sy >= 0.0 else -1.0
    apron_x = (cfg.pitch_half_width + 32.0) if is_corner else sx
    apron_y = sy + side * 44.0

    for p in state.my_players:
        if p.slot == 0 or (exclude_slots and p.slot in exclude_slots):
            continue
        dist = _HYPOT(p.x - apron_x, p.y - apron_y)
        clr = sdk.lane_min_clearance(p.x, p.y, apron_x, apron_y, opps, radius=34.0, pad=55.0)
        pref_pen = 0.0 if p.slot in preferred else 95.0
        block_pen = 1400.0 if clr < 0.0 else 0.0
        # Slight bonus for already being on the outer apron
        apron_bonus = -120.0 if (p.y * side) >= (cfg.pitch_half_height + 12.0) else 0.0
        cost = dist + pref_pen + block_pen + apron_bonus
        if cost < best_cost:
            best_cost = cost
            best_slot = p.slot

    if best_slot > 0:
        return best_slot
    return 9 if 9 not in exclude_slots else 10


def _formation_anchor(
    slot: int,
    bx: float,
    by: float,
    in_possession: bool,
    offside_limit: float,
    cfg: sdk.InitConfig,
) -> tuple[float, float]:
    """Compute 5-3-2 Low-Block Counter-Attack zonal anchor.

    - Out of possession: compact 5-3-2 shell (`def_x` + tight `mid_x`) shifting
      horizontally/vertically as a unit, while the 2 strikers (`9, 10`) conserve
      stamina high near the halfway/offside pocket as dual counter outlets.
    - In possession: explodes vertically (`3-5-2` / `3-2-5` counter shape) with
      overlapping ball-side WB, surging CMs into Zone 14, and dual-channel STs
      while the 3 CBs + CCM hold disciplined rest defense.
    """
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    shift_y = by * 0.28

    if in_possession:
        # 3-man CB rest defense + CCM pivot + surging WBs, CMs & STs
        rest_x = _clamp(bx - 420.0, -860.0, 60.0)
        mid_x = _clamp(bx - 135.0, -560.0, 520.0)
        att_x = _clamp(bx + 240.0, -120.0, pw - 95.0)
        ball_top = by < -50.0
        ball_bot = by > 50.0

        # 3 CBs stay disciplined behind the ball
        if slot == 2:  # LCB
            return rest_x, _clamp(-145.0 + shift_y * 0.45, -310.0, 20.0)
        if slot == 6:  # CCB
            return rest_x - 25.0, _clamp(shift_y * 0.40, -140.0, 140.0)
        if slot == 3:  # RCB
            return rest_x, _clamp(145.0 + shift_y * 0.45, -20.0, 310.0)

        # Wing-Backs: ball-side WB bombs high and wide; weak-side balances
        if slot == 1:  # LWB
            if ball_top or bx > 100.0:
                return _clamp(bx + 150.0, -420.0, 920.0), _clamp(-465.0 + shift_y * 0.2, -ph + 70.0, -290.0)
            return _clamp(bx - 160.0, -680.0, 320.0), _clamp(-340.0 + shift_y * 0.3, -ph + 80.0, -180.0)
        if slot == 4:  # RWB
            if ball_bot or bx > 100.0:
                return _clamp(bx + 150.0, -420.0, 920.0), _clamp(465.0 + shift_y * 0.2, 290.0, ph - 70.0)
            return _clamp(bx - 160.0, -680.0, 320.0), _clamp(340.0 + shift_y * 0.3, 180.0, ph - 80.0)

        # 3 CMs: CCM screens counter-counter; LCM/RCM drive half-spaces & Zone 14
        if slot == 8:  # CCM
            return _clamp(mid_x - 75.0, -720.0, 380.0), _clamp(by * 0.30, -180.0, 180.0)
        if slot == 5:  # LCM
            if bx > 640.0 and not ball_top:
                return 920.0, -95.0  # Zone 14 cutback pocket
            return _clamp(mid_x + 120.0, -400.0, 920.0), _clamp(-210.0 + shift_y * 0.35, -340.0, -65.0)
        if slot == 7:  # RCM
            if bx > 640.0 and not ball_bot:
                return 920.0, 95.0  # Zone 14 cutback pocket
            return _clamp(mid_x + 120.0, -400.0, 920.0), _clamp(210.0 + shift_y * 0.35, 65.0, 340.0)

        # Dual Strikers: staggered channels -> inside final third, twin box-attackers (near + far post!)
        check_lst = (by <= 0.0)
        if slot == 9:  # LST
            if bx > 580.0:
                if by > 90.0:
                    return min(offside_limit, 1090.0), -95.0  # Far-post tap-in!
                if by < -160.0:
                    return min(offside_limit, 1020.0), -75.0  # Near-post cutback target
                return min(offside_limit, _clamp(att_x + 40.0, 720.0, pw - 90.0)), -110.0
            if bx < 220.0 and check_lst:
                tx = min(offside_limit, _clamp(bx + 260.0, -320.0, 480.0))
                ty = _clamp(by * 0.55 - 80.0, -340.0, -40.0)
            else:
                tx = min(offside_limit, _clamp(att_x + (75.0 if by > 80.0 else 35.0), -80.0, pw - 90.0))
                ty = _clamp(-175.0 + by * 0.22, -320.0, -50.0)
            return tx, ty
        # 10: RST
        if bx > 580.0:
            if by < -90.0:
                return min(offside_limit, 1090.0), 95.0  # Far-post tap-in!
            if by > 160.0:
                return min(offside_limit, 1020.0), 75.0  # Near-post cutback target
            return min(offside_limit, _clamp(att_x + 40.0, 720.0, pw - 90.0)), 110.0
        if bx < 220.0 and not check_lst:
            tx = min(offside_limit, _clamp(bx + 260.0, -320.0, 480.0))
            ty = _clamp(by * 0.55 + 80.0, 40.0, 340.0)
        else:
            tx = min(offside_limit, _clamp(att_x + (75.0 if by < -80.0 else 35.0), -80.0, pw - 90.0))
            ty = _clamp(175.0 + by * 0.22, 50.0, 320.0)
        return tx, ty

    # --- OUT OF POSSESSION: COMPACT 5-3-2 LOW BLOCK ---
    # Drop cleanly into -1135 box protection on byline drives; keep midfield tightly compressed (+165 ahead)
    def_x = _clamp(bx - 115.0, -1135.0, -300.0)
    mid_x = _clamp(def_x + 165.0, -960.0, -95.0)
    box_shift_y = by * 0.52 if bx < -350.0 else by * 0.34

    # Back-5 shell: wing-backs tuck inside on weak side to seal far post
    if slot == 1:  # LWB
        base_y = -340.0 if by <= 150.0 else -235.0
        return def_x + 18.0, _clamp(base_y + box_shift_y * 0.65, -ph + 68.0, -135.0)
    if slot == 2:  # LCB
        return def_x, _clamp(-130.0 + box_shift_y * 0.58, -250.0, 15.0)
    if slot == 6:  # CCB (anchors D-zone)
        return def_x - 16.0, _clamp(box_shift_y * 0.45, -105.0, 105.0)
    if slot == 3:  # RCB
        return def_x, _clamp(130.0 + box_shift_y * 0.58, -15.0, 250.0)
    if slot == 4:  # RWB
        base_y = 340.0 if by >= -150.0 else 235.0
        return def_x + 18.0, _clamp(base_y + box_shift_y * 0.65, 135.0, ph - 68.0)

    # 3-Man Midfield screen (denies Zone 14 & central half-spaces)
    if slot == 5:  # LCM
        return mid_x, _clamp(-175.0 + box_shift_y * 0.55, -330.0, -45.0)
    if slot == 8:  # CCM
        return mid_x - 24.0, _clamp(box_shift_y * 0.45, -125.0, 125.0)
    if slot == 7:  # RCM
        return mid_x, _clamp(175.0 + box_shift_y * 0.55, 45.0, 330.0)

    # Two-Man Staggered Outlet (9 LST, 10 RST): ball-side checks into link pocket, far-side stays high!
    check_lst = (by <= 0.0)
    high_x = min(offside_limit - 4.0, _clamp(mid_x + 560.0, -30.0, 260.0))
    link_x = min(offside_limit - 4.0, _clamp(mid_x + 340.0, -330.0, 40.0))
    if slot == 9:
        return (link_x if check_lst else high_x), _clamp(-185.0 + shift_y * 0.35, -310.0, -55.0)
    return (high_x if check_lst else link_x), _clamp(185.0 + shift_y * 0.35, 55.0, 310.0)


class BastionRelampagoAgent(sdk.TeamAgent):
    """5-3-2 Low-Block Counter-Attack agent using `TeamSkillRunner` & 11v11 SDK skills."""

    team_name = TEAM_NAME
    roster = ROSTER

    def __init__(self) -> None:
        super().__init__(predict_ticks=56)
        self._mems: dict[int, _MatchMem] = {}

    def on_reset(self, match_ids: list[int], cfg: sdk.InitConfig) -> None:
        super().on_reset(match_ids, cfg)
        for mid in match_ids:
            self._mems.pop(mid, None)

    def _mem(self, match_id: int) -> _MatchMem:
        m = self._mems.get(match_id)
        if m is None:
            m = _MatchMem()
            self._mems[match_id] = m
        return m

    @staticmethod
    def _set_hold(runner: sdk.TeamSkillRunner, slot: int, tx: float, ty: float, *, deadband: float = 18.0, sprint_dist: float = 0.0, min_stam: float = 0.45) -> None:
        sk = runner.active[slot]
        if isinstance(sk, sdk.HoldPositionSkill):
            sk.tx = tx
            sk.ty = ty
            sk.deadband = deadband
            sk.sprint_dist = sprint_dist
            sk.min_sprint_stamina_ratio = min_stam
        else:
            runner.set_skill(
                slot,
                sdk.HoldPositionSkill(
                    tx, ty, deadband=deadband,
                    sprint_dist=sprint_dist, min_sprint_stamina_ratio=min_stam,
                ),
            )

    @staticmethod
    def _set_barrier_hold(runner: sdk.TeamSkillRunner, slot: int, tx: float, ty: float) -> None:
        sk = runner.active[slot]
        if isinstance(sk, sdk.BarrierHoldSkill):
            sk.target_x = tx
            sk.target_y = ty
        else:
            runner.set_skill(
                slot,
                sdk.BarrierHoldSkill(tx, ty, clearance=185.0, deadband=18.0, sprint_dist=260.0),
            )

    @staticmethod
    def _set_offside_run(runner: sdk.TeamSkillRunner, slot: int, tx: float, ty: float, *, sprint: bool, margin: float = 16.0) -> None:
        sk = runner.active[slot]
        if isinstance(sk, sdk.OffsideSafeRunSkill):
            sk.target_x = tx
            sk.target_y = ty
            sk.sprint = sprint
            sk.margin = margin
        else:
            runner.set_skill(
                slot,
                sdk.OffsideSafeRunSkill(
                    tx, ty, margin=margin, arrive_radius=16.0,
                    sprint=sprint, min_sprint_stamina_ratio=0.45,
                ),
            )

    def _ensure_gk_arc(self, runner: sdk.TeamSkillRunner) -> None:
        if not isinstance(runner.active[0], sdk.GoalkeeperArcSkill):
            runner.set_skill(
                0,
                sdk.GoalkeeperArcSkill(
                    min_depth=18.0, max_depth=36.0,
                    clear_on_reach=False, min_sprint_stamina_ratio=0.06,
                ),
            )

    def decide(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        pred: sdk.BallPredictor | None,
    ) -> None:
        if state.is_finished or state.is_goal_scored:
            return

        mem = self._mem(state.match_id)
        b = state.ball
        bx, by = b.x, b.y
        pw, ph, gh = cfg.pitch_half_width, cfg.pitch_half_height, cfg.goal_half_height
        offside_line = state.offside_line_x() if cfg.soccer_rules_enabled else pw
        exempt_offside = state.is_offside_exempt_restart
        onside_limit = max(bx - 1.0, offside_line - 14.0)

        # Find opponent GK (furthest back opponent)
        opp_gk: sdk.PlayerView | None = None
        opp_gk_x = -1e9
        closest_opp_d2 = 1e12
        for o in state.opp_players:
            if o.x > opp_gk_x:
                opp_gk_x = o.x
                opp_gk = o
            dx = o.x - bx
            dy = o.y - by
            d2 = dx * dx + dy * dy
            if d2 < closest_opp_d2:
                closest_opp_d2 = d2
        closest_opp_dist = _SQRT(closest_opp_d2) if closest_opp_d2 < 1e11 else 999.0

        # --- KICKOFFS ---
        if state.is_our_kickoff:
            self._ensure_gk_arc(runner)
            ccm = state.my_players[8]
            if not isinstance(runner.active[9], sdk.KickTowardSkill):
                runner.set_skill(
                    9,
                    sdk.KickTowardSkill(
                        ccm.x, ccm.y, kick_tier=sdk.KICK_TIER_MEDIUM,
                        align_dot=0.78, sprint=False, max_ticks=120,
                    ),
                )
            for p in state.my_players[1:]:
                if p.slot == 9:
                    continue
                rx, ry = _formation_anchor(p.slot, 0.0, 0.0, False, offside_line, cfg)
                self._set_hold(runner, p.slot, rx, ry, deadband=16.0, sprint_dist=0.0)
            return

        if state.is_opp_kickoff:
            self._ensure_gk_arc(runner)
            for p in state.my_players[1:]:
                rx, ry = _formation_anchor(p.slot, 0.0, 0.0, False, offside_line, cfg)
                self._set_hold(runner, p.slot, rx, ry, deadband=16.0, sprint_dist=0.0)
            return

        # --- OUR SET PIECES ---
        if state.is_our_set_piece:
            sp_kind = state.set_piece_kind
            sx, sy = state.set_piece_spot_x, state.set_piece_spot_y

            if sp_kind != mem.sp_kind or mem.sp_taker < 0:
                mem.sp_kind = sp_kind
                mem.sp_start_tick = state.tick
                if sp_kind == sdk.SET_PIECE_GOAL_KICK or (
                    state.set_piece_kicker_slot is not None and (state.set_piece_kicker_slot % cfg.team_size) == 0
                ):
                    mem.sp_taker = 0
                elif sp_kind == sdk.SET_PIECE_CORNER_KICK:
                    mem.sp_taker = _pick_unobstructed_taker(
                        state, cfg, sx, sy, (5, 7, 1, 4, 9, 10), is_corner=True
                    )
                elif sp_kind == sdk.SET_PIECE_THROW_IN:
                    mem.sp_taker = _pick_unobstructed_taker(state, cfg, sx, sy, (1, 4, 5, 7, 8))
                else:
                    mem.sp_taker = _pick_unobstructed_taker(state, cfg, sx, sy, (5, 7, 8, 9, 10))

            # Failsafe ONLY if taker is still stuck inside the pitch after 450 ticks
            if sp_kind != sdk.SET_PIECE_GOAL_KICK and (state.tick - mem.sp_start_tick) > 450 and mem.sp_taker > 0:
                pt = state.my_players[mem.sp_taker]
                side_t = 1.0 if sy >= 0.0 else -1.0
                on_apron = (pt.y * side_t) >= ph + 6.0
                if not on_apron:
                    mem.sp_start_tick = state.tick
                    old_t = mem.sp_taker
                    mem.sp_taker = _pick_unobstructed_taker(
                        state, cfg, sx, sy, (2, 3, 6, 9, 10, 8, 5, 7),
                        is_corner=(sp_kind == sdk.SET_PIECE_CORNER_KICK),
                        exclude_slots=(old_t,),
                    )

            taker = mem.sp_taker

            if sp_kind == sdk.SET_PIECE_GOAL_KICK:
                if not isinstance(runner.active[0], TeamGoalKickSkill):
                    # Offside-exempt: launch press-resistant Goal Kick to open WB/CM/ST
                    tx, ty, _, pscore = _choose_counter_pass(
                        state.my_players[0], state, cfg, pw, exempt_offside=True,
                        allow_backward=False, min_gain_x=350.0,
                    )
                    clr_gk = sdk.lane_min_clearance(sx, sy, tx, ty, state.opp_players, radius=28.0, pad=40.0) if pscore > -1e8 else -1.0
                    if pscore < 20.0 or clr_gk < 8.0:
                        side = -1.0 if sy >= 0.0 else 1.0
                        cand_a = (-320.0, side * 440.0)
                        cand_b = (-220.0, side * 280.0)
                        ca = sdk.lane_min_clearance(sx, sy, cand_a[0], cand_a[1], state.opp_players, radius=28.0, pad=40.0)
                        cb = sdk.lane_min_clearance(sx, sy, cand_b[0], cand_b[1], state.opp_players, radius=28.0, pad=40.0)
                        tx, ty = cand_a if ca >= cb else cand_b
                    runner.set_skill(0, TeamGoalKickSkill(tx, ty, kick_tier=sdk.KICK_TIER_POWER, wait_ticks=8))
            else:
                self._ensure_gk_arc(runner)

            if sp_kind == sdk.SET_PIECE_THROW_IN and taker > 0:
                if not isinstance(runner.active[taker], BastionThrowInSkill):
                    min_gx = 40.0 if sx < -300.0 else -200.0
                    tx, ty, ptier, pscore = _choose_counter_pass(
                        state.my_players[taker], state, cfg, pw, exempt_offside=True,
                        allow_backward=(sx >= -300.0), min_gain_x=min_gx,
                    )
                    # Ensure throw-in cuts well inward past any barrier wall
                    side = 1.0 if sy >= 0.0 else -1.0
                    if pscore < 40.0 or abs(ty - sy) < 160.0:
                        tx = _clamp(sx + (260.0 if sx < 650.0 else -180.0), -pw + 180.0, pw - 180.0)
                        ty = sy - side * 260.0
                        ptier = sdk.KICK_TIER_STANDARD
                    runner.set_skill(taker, BastionThrowInSkill(tx, ty, kick_tier=ptier, max_ticks=400))

            elif sp_kind == sdk.SET_PIECE_CORNER_KICK and taker > 0:
                if not isinstance(runner.active[taker], BastionCornerKickSkill):
                    side = 1.0 if sy >= 0.0 else -1.0
                    tx, ty = 1045.0, -55.0 * side
                    runner.set_skill(taker, BastionCornerKickSkill(tx, ty, kick_tier=sdk.KICK_TIER_POWER, curve=None, max_ticks=600))

            elif sp_kind != sdk.SET_PIECE_GOAL_KICK and taker > 0:
                if not isinstance(runner.active[taker], sdk.SetPieceApproachSkill):
                    tx, ty, ptier, pscore = _choose_counter_pass(
                        state.my_players[taker], state, cfg, offside_line, exempt_offside=exempt_offside,
                        allow_backward=(sx > -400.0), min_gain_x=(80.0 if sx < -400.0 else -80.0),
                    )
                    crv = 0
                    if sx > 620.0 and pred is not None:
                        found, best_c, _, _ = _eval_shot(
                            state.my_players[taker], state, cfg, pred, opp_gk, sdk.KICK_TIER_POWER
                        )
                        if found:
                            tx, ty, ptier, crv = pw, 0.0, sdk.KICK_TIER_POWER, best_c
                    if pscore < -1e8 and crv == 0:
                        tx, ty, ptier = _clamp(sx + 320.0, -pw + 150.0, pw - 150.0), _clamp(sy * 0.5, -ph + 120.0, ph - 120.0), sdk.KICK_TIER_STANDARD
                    runner.set_skill(taker, sdk.SetPieceApproachSkill(tx, ty, kick_tier=ptier, curve=crv))

            # Support positioning for non-taker outfielders (keep strictly inside pitch & clear of taker)
            for p in state.my_players[1:]:
                if p.slot == taker:
                    continue
                if sp_kind == sdk.SET_PIECE_CORNER_KICK:
                    side = 1.0 if sy >= 0.0 else -1.0
                    if p.slot == 9:
                        rx, ry = 1045.0, -65.0
                    elif p.slot == 10:
                        rx, ry = 1030.0, 65.0
                    elif p.slot in (5, 7):
                        rx, ry = 915.0, (-85.0 if p.slot == 5 else 85.0)
                    elif p.slot == 8:
                        rx, ry = 650.0, -side * 60.0
                    else:
                        rx, ry = _formation_anchor(p.slot, 200.0, sy * 0.5, True, offside_line, cfg)
                else:
                    rx, ry = _formation_anchor(p.slot, sx, sy, (sx > -300.0), offside_line, cfg)
                    if not exempt_offside:
                        rx = min(rx, onside_limit)
                # Keep non-takers well inside pitch bounds and away from set-piece spot
                rx = _clamp(rx, -pw + 85.0, pw - 85.0)
                ry = _clamp(ry, -ph + 85.0, ph - 85.0)
                dx_sp = rx - sx
                dy_sp = ry - sy
                d_sp = _HYPOT(dx_sp, dy_sp)
                if d_sp < 175.0:
                    if d_sp > 1e-4:
                        rx = _clamp(sx + (dx_sp / d_sp) * 185.0, -pw + 85.0, pw - 85.0)
                        ry = _clamp(sy + (dy_sp / d_sp) * 185.0, -ph + 85.0, ph - 85.0)
                    else:
                        ry = _clamp(sy - (185.0 if sy >= 0.0 else -185.0), -ph + 85.0, ph - 85.0)
                self._set_hold(runner, p.slot, rx, ry, deadband=18.0, sprint_dist=0.0)
            return

        # Clear set-piece memory when back in open play / opp set piece
        mem.sp_kind = sdk.SET_PIECE_NONE
        mem.sp_taker = -1

        # --- OPPONENT SET PIECES ---
        if state.is_opp_set_piece:
            self._ensure_gk_arc(runner)
            sx, sy = state.set_piece_spot_x, state.set_piece_spot_y
            # Dedicated 6-yard box & cutback-lane protection on opposing corners
            if state.set_piece_kind == sdk.SET_PIECE_CORNER_KICK or (sx < -1110.0 and abs(sy) > 510.0):
                side = 1.0 if sy >= 0.0 else -1.0
                corner_marks = {
                    1: (-1035.0 if side < 0 else -1120.0, -415.0 if side < 0 else 195.0),
                    2: (-1090.0 if side < 0 else -1135.0, -235.0 if side < 0 else 75.0),
                    6: (-1125.0, side * 140.0),
                    3: (-1135.0 if side < 0 else -1090.0, -75.0 if side < 0 else 235.0),
                    4: (-1120.0 if side < 0 else -1035.0, -195.0 if side < 0 else 415.0),
                    5: (-910.0, -145.0),
                    8: (-1015.0, 0.0),
                    7: (-910.0, 145.0),
                    9: (-220.0, -180.0),
                    10: (-220.0, 180.0),
                }
                for p in state.my_players[1:]:
                    rx, ry = corner_marks[p.slot]
                    self._set_barrier_hold(runner, p.slot, rx, ry)
                return
            for p in state.my_players[1:]:
                rx, ry = _formation_anchor(p.slot, sx, sy, False, offside_line, cfg)
                self._set_barrier_hold(runner, p.slot, rx, ry)
            return

        # --- OPEN PLAY (PHASE_PLAYING) ---
        self._ensure_gk_arc(runner)
        low_budget = cfg.batch_elapsed_ms() > 3.2

        # GK counter-launch distribution & 6-yard sweeping when ball is deep in our box
        p0 = state.my_players[0]
        if bx < -900.0 and abs(by) < 270.0:
            if sdk.can_kick(p0.x, p0.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=p0.kick_cooldown):
                kdx0 = bx - p0.x
                if kdx0 > 0.05 or p0.x <= bx + 2.0:
                    tx, ty, ptier, pscore = _choose_counter_pass(
                        p0, state, cfg, offside_line, exempt_offside=exempt_offside,
                        allow_backward=False, min_gain_x=320.0,
                    )
                    if pscore > 40.0 and closest_opp_dist > 65.0:
                        dx0, dy0 = tx - bx, ty - by
                        d0 = _HYPOT(dx0, dy0)
                        if d0 > 1e-4:
                            dot0 = ((bx - p0.x) * dx0 + (by - p0.y) * dy0) / max(_HYPOT(bx - p0.x, by - p0.y) * d0, 1e-6)
                            if dot0 >= 0.60:
                                runner.set_raw(0, sdk.make_input(sdk.INPUT_KICK, ptier), 0, clear_skill=False)
                            else:
                                runner.set_raw(0, sdk.KICK_BITS_POWER, 0, clear_skill=False)
                    elif kdx0 > 0.15:
                        runner.set_raw(0, sdk.KICK_BITS_POWER, 0, clear_skill=False)
            elif bx < -1085.0 and abs(by) < 165.0 and b.speed < 1.8 and p0.x <= bx + 4.0 and closest_opp_dist > 110.0:
                # Stationary loose ball right in the 6-yard mouth with no opponent near: GK clears cleanly
                bits0 = sdk.steer_to_point(
                    p0.x, p0.y, p0.vx, p0.vy, bx + b.vx * 2.0, by + b.vy * 2.0,
                    tvx=b.vx * 0.5, tvy=b.vy * 0.5, sprint=(p0.stamina_ratio > 0.25),
                )
                runner.set_raw(0, bits0, 0, clear_skill=False)

        # Single-pass TTI ranking (pre-filtered to nearby candidates for < 0.8 ms batch-10 speed)
        skip_slots = [0]
        for p in state.my_players[1:]:
            if p.is_offside_flagged:
                skip_slots.append(p.slot)

        if not low_budget and pred is not None and pred.count > 0:
            # Pre-filter far players so batch_time_to_intercept_traj only evaluates top candidates
            near_my = [p for p in state.my_players if p.slot not in skip_slots and (p.x - bx) ** 2 + (p.y - by) ** 2 < 490000.0]
            if not near_my:
                near_my = state.my_players[1:]
            best_slot, best_tti, ix1, iy1, second_slot, second_tti = sdk.batch_time_to_intercept_traj(
                near_my, pred.xs, pred.ys, pred.count,
                sprinting=False, step=4, skip_slots=skip_slots,
            )
            near_opp = [o for o in state.opp_players if (o.x - bx) ** 2 + (o.y - by) ** 2 < 420000.0]
            if near_opp:
                _, min_opp_tti, _, _, _, _ = sdk.batch_time_to_intercept_traj(
                    near_opp, pred.xs, pred.ys, pred.count,
                    sprinting=True, step=5,
                )
            else:
                min_opp_tti = 999
        else:
            best_slot, best_tti, second_slot, second_tti = -1, 999, -1, 999
            ix1, iy1 = bx, by
            for p in state.my_players[1:]:
                if p.is_offside_flagged:
                    continue
                d = int(_HYPOT(p.x - bx, p.y - by) * 0.34)
                if d < best_tti:
                    second_slot, second_tti = best_slot, best_tti
                    best_slot, best_tti = p.slot, d
                elif d < second_tti:
                    second_slot, second_tti = p.slot, d
            min_opp_tti = int(closest_opp_dist * 0.30)

        if best_slot < 1:
            best_slot = 8

        # Primary slot hysteresis (10 ticks) to prevent oscillatory switching
        cur_p = mem.primary_slot
        if (
            0 < cur_p < cfg.team_size
            and not state.my_players[cur_p].is_offside_flagged
            and state.tick < mem.primary_hold_until
            and best_slot != cur_p
            and _HYPOT(state.my_players[cur_p].x - ix1, state.my_players[cur_p].y - iy1)
            <= _HYPOT(state.my_players[best_slot].x - ix1, state.my_players[best_slot].y - iy1) + 45.0
        ):
            primary_slot = cur_p
        else:
            primary_slot = best_slot
            mem.primary_slot = primary_slot
            mem.primary_hold_until = state.tick + 10

        p1 = state.my_players[primary_slot]
        dist_p1_ball = _HYPOT(p1.x - bx, p1.y - by)

        opp_has_ctrl = closest_opp_dist < 42.0 and (b.vx < -0.30 or closest_opp_dist <= dist_p1_ball + 3.0)
        in_def_danger = bx < -480.0 and closest_opp_dist < 82.0
        in_possession = (not opp_has_ctrl) and (not in_def_danger) and (
            best_tti <= min_opp_tti + 2
            or (state.last_touch_team == sdk.TEAM_RED and min_opp_tti > 7)
        )

        # Low-Block Zero High Pressing:
        # Hold compact 5-3-2 shell ONLY in middle third (160 < bx < 640) when opponent controls the ball;
        # NEVER abort live counter-attacks or final-third box finishes (bx >= 640)!
        our_counter_ball = (state.last_touch_team == sdk.TEAM_RED) and (
            b.vx > 0.35 or best_tti <= min_opp_tti + 6
        )
        low_block_hold = (
            (not in_possession)
            and (not our_counter_ball)
            and (160.0 < bx < 640.0)
            and (opp_has_ctrl or (closest_opp_dist < 105.0 and min_opp_tti + 3 < best_tti))
        )

        # --- PRIMARY PLAYER DECISION ---
        if low_budget:
            # Fast emergency fallback under high host load
            rx, ry = _formation_anchor(primary_slot, bx, by, in_possession, offside_line, cfg)
            self._set_hold(runner, primary_slot, rx, ry, deadband=16.0)
        elif low_block_hold:
            rx, ry = _formation_anchor(primary_slot, bx, by, False, offside_line, cfg)
            self._set_hold(runner, primary_slot, rx, ry, deadband=18.0, sprint_dist=0.0)
        else:
            can_k1 = sdk.can_kick(
                p1.x, p1.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=p1.kick_cooldown
            )
            if can_k1:
                kdx = bx - p1.x
                kdy = by - p1.y
                kd = _HYPOT(kdx, kdy)
                knx, kny = (kdx / kd, kdy / kd) if kd > 1e-4 else (1.0, 0.0)

                if not in_possession:
                    # Goal-side clearance vs immediate vertical counter pass!
                    would_hit_own_goal = kdx < -0.1 and abs(by + (kdy / kdx) * (-pw - bx)) < (gh + 85.0)
                    if not would_hit_own_goal:
                        tx, ty, ptier, pscore = _choose_counter_pass(
                            p1, state, cfg, offside_line, exempt_offside=exempt_offside,
                            allow_backward=False, min_gain_x=110.0,
                        )
                        if pscore > 85.0 and closest_opp_dist > 34.0:
                            dxp, dyp = tx - bx, ty - by
                            dp = _HYPOT(dxp, dyp)
                            dotp = (knx * dxp + kny * dyp) / max(dp, 1e-6)
                            if dotp >= 0.62:
                                runner.set_raw(primary_slot, sdk.make_input(sdk.INPUT_KICK, ptier), 0)
                            elif knx > 0.12:
                                runner.set_raw(primary_slot, sdk.KICK_BITS_POWER, 0)
                        elif knx > 0.12:
                            runner.set_raw(primary_slot, sdk.KICK_BITS_POWER, 0)
                        else:
                            runner.set_raw(primary_slot, sdk.KICK_BITS_STANDARD, 0)
                    else:
                        # Never kick toward own goal -> step goal-side WITHOUT touching ball backward
                        if p1.x > bx - 12.0:
                            gd = _HYPOT(-pw - bx, -by)
                            gnx, gny = ((-pw - bx) / gd, -by / gd) if gd > 1e-4 else (-1.0, 0.0)
                            blk_x = _clamp(bx + gnx * 36.0, -pw + 22.0, pw - 40.0)
                            blk_y = _clamp(by + gny * 36.0, -ph + 25.0, ph - 25.0)
                            bits = sdk.steer_around_circle(
                                p1.x, p1.y, p1.vx, p1.vy, blk_x, blk_y, bx, by,
                                avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 10.0,
                                margin=12.0, sprint=(p1.stamina_ratio > 0.28),
                            )
                            runner.set_raw(primary_slot, bits, 0)
                        elif not isinstance(runner.active[primary_slot], sdk.ShotLineJockeySkill):
                            runner.set_skill(
                                primary_slot,
                                sdk.ShotLineJockeySkill(
                                    offset=36.0, clear_on_reach=False,
                                    sprint=(p1.stamina_ratio > 0.28), min_sprint_stamina_ratio=0.28,
                                ),
                            )
                else:
                    # IN POSSESSION: 1) Shot check -> 2) Vertical counter pass / cutback -> 3) Dribble carry
                    did_kick = False
                    shot_min_x = 460.0 if opp_gk_x < (pw - 45.0) else 560.0
                    if bx > shot_min_x and pred is not None and knx > 0.10:
                        shot_tier = sdk.KICK_TIER_POWER if p1.stamina_ratio > 0.28 else sdk.KICK_TIER_STANDARD
                        found, crv, _, _ = _eval_shot(p1, state, cfg, pred, opp_gk, shot_tier)
                        if found:
                            runner.set_raw(primary_slot, sdk.make_input(sdk.INPUT_KICK, shot_tier), crv)
                            did_kick = True
                        elif bx > 740.0 and abs(by) < 255.0 and knx > 0.25:
                            gk_y_ref = opp_gk.y if opp_gk is not None else 0.0
                            target_cy = (-gh + 24.0) if gk_y_ref >= 0.0 else (gh - 24.0)
                            clr_c = sdk.lane_min_clearance(bx, by, pw, target_cy, state.opp_players, radius=17.0, pad=18.0)
                            if clr_c > 1.8 or bx > 920.0:
                                dx_s, dy_s = pw - bx, target_cy - by
                                ds = _HYPOT(dx_s, dy_s)
                                dot_s = (knx * dx_s + kny * dy_s) / max(ds, 1e-6)
                                if dot_s >= 0.68:
                                    crv_s = -85 if target_cy <= gk_y_ref else 85
                                    runner.set_raw(primary_slot, sdk.make_input(sdk.INPUT_KICK, shot_tier), crv_s)
                                    did_kick = True

                    if not did_kick:
                        tx, ty, ptier, pscore = _choose_counter_pass(
                            p1, state, cfg, offside_line, exempt_offside=exempt_offside,
                            allow_backward=(bx > -650.0),
                            min_gain_x=(-160.0 if bx > -650.0 else 70.0),
                        )
                        ahead_opp_d = 999.0
                        for o in state.opp_players:
                            if o.x > bx - 15.0 and abs(o.y - by) < 110.0:
                                d_o = _HYPOT(o.x - bx, o.y - by)
                                if d_o < ahead_opp_d:
                                    ahead_opp_d = d_o

                        under_pressure = closest_opp_dist < 84.0
                        open_lane_ahead = ahead_opp_d > 145.0 and bx < 920.0 and abs(by) < ph - 90.0
                        if bx > 720.0 and not under_pressure:
                            pass_thresh = 100.0
                        elif bx < 100.0:
                            pass_thresh = 30.0
                        else:
                            pass_thresh = 65.0

                        should_pass = (
                            (pscore > pass_thresh and (under_pressure or not open_lane_ahead or tx > bx + 125.0))
                            or (bx < -420.0 and pscore > 15.0)
                            or (bx > 800.0 and abs(by) > 175.0 and pscore > 30.0)
                            or (bx > 700.0 and tx > 850.0 and abs(ty) < 170.0 and pscore > 35.0)
                        )
                        if should_pass:
                            dxp, dyp = tx - bx, ty - by
                            dp = _HYPOT(dxp, dyp)
                            aim_x, aim_y = (dxp / dp, dyp / dp) if dp > 1e-4 else (1.0, 0.0)
                            dot_now = knx * aim_x + kny * aim_y
                            if dot_now >= 0.70 or (under_pressure and dot_now >= 0.44 and knx > 0.10):
                                runner.set_raw(primary_slot, sdk.make_input(sdk.INPUT_KICK, ptier), 0)
                                did_kick = True
                            else:
                                runner.set_skill(
                                    primary_slot,
                                    sdk.KickTowardSkill(
                                        tx, ty, kick_tier=ptier, align_dot=0.72,
                                        sprint=(p1.stamina_ratio > 0.35), max_ticks=30,
                                    ),
                                )
                                did_kick = True

                    if not did_kick and under_pressure and bx > 760.0 and abs(by) < 225.0 and knx > 0.25:
                        # Under box pressure: snap-shot curved away from GK before defender tackles!
                        gk_y_ref = opp_gk.y if opp_gk is not None else 0.0
                        crv_snap = -85 if by <= gk_y_ref else 85
                        runner.set_raw(primary_slot, sdk.make_input(sdk.INPUT_KICK, sdk.KICK_TIER_POWER), crv_snap)
                        did_kick = True

                    if not did_kick and under_pressure and bx < -180.0 and knx > 0.18:
                        # Aim wide clearance toward open flank instead of booting straight down opponent CBs' throats
                        flank_y = -380.0 if by <= 0.0 else 380.0
                        dx_f, dy_f = (bx + 420.0) - bx, flank_y - by
                        df = _HYPOT(dx_f, dy_f)
                        dot_f = (knx * dx_f + kny * dy_f) / max(df, 1e-6)
                        if dot_f > 0.55 or closest_opp_dist < 42.0:
                            runner.set_raw(primary_slot, sdk.KICK_BITS_POWER, 0)
                            did_kick = True

                    if not did_kick:
                        # Progressive carry / sharp cut inside from wide final third (no corner-flag drifts!)
                        if bx > 830.0 and abs(by) > 165.0:
                            cx, cy = pw - 135.0, 0.0
                        elif bx > 820.0:
                            cx, cy = pw, _clamp(by * 0.25, -75.0, 75.0)
                        else:
                            cx = min(pw - 85.0, bx + 165.0)
                            cy = _clamp(by, -ph + 115.0, ph - 115.0)
                        dxc, dyc = cx - bx, cy - by
                        dc = _HYPOT(dxc, dyc)
                        ax, ay = (dxc / dc, dyc / dc) if dc > 1e-4 else (1.0, 0.0)
                        dot_c = knx * ax + kny * ay
                        if b.speed < 4.5 and dot_c > 0.65:
                            use_sp = p1.stamina_ratio > 0.44 and bx > -120.0 and not (bx > 880.0 and abs(by) > 165.0)
                            bits = sdk.steer_to_point(
                                p1.x, p1.y, p1.vx, p1.vy, bx + b.vx * 2.0, by + b.vy * 2.0,
                                tvx=b.vx, tvy=b.vy, sprint=use_sp,
                            ) | sdk.KICK_BITS_SOFT
                            runner.set_raw(primary_slot, bits, 0)
                        elif dot_c > 0.30:
                            use_sp = p1.stamina_ratio > 0.45 and bx > -120.0 and closest_opp_dist > 82.0 and not (bx > 880.0 and abs(by) > 165.0)
                            bits = sdk.steer_to_point(
                                p1.x, p1.y, p1.vx, p1.vy,
                                bx - ax * 12.0 + b.vx * 2.0, by - ay * 12.0 + b.vy * 2.0,
                                tvx=b.vx * 0.5, tvy=b.vy * 0.5,
                                sprint=use_sp,
                            )
                            runner.set_raw(primary_slot, bits, 0)
                        else:
                            runner.set_skill(
                                primary_slot,
                                sdk.KickTowardSkill(cx, cy, kick_tier=sdk.KICK_TIER_SOFT, align_dot=0.72, sprint=False, max_ticks=25),
                            )
            else:
                # Not in kick range: jockey goal-side in defense, or intercept/stage on ball in counter
                if not in_possession and not our_counter_ball and (opp_has_ctrl or bx < -180.0 or p1.x > bx - 5.0):
                    if p1.x > bx - 12.0:
                        # Wrong-sided defender: detour around ball so we never dribble into own goal!
                        gd = _HYPOT(-pw - bx, -by)
                        gnx, gny = ((-pw - bx) / gd, -by / gd) if gd > 1e-4 else (-1.0, 0.0)
                        blk_x = _clamp(bx + b.vx * 2.5 + gnx * 28.0, -pw + 22.0, pw - 40.0)
                        blk_y = _clamp(by + b.vy * 2.5 + gny * 28.0, -ph + 25.0, ph - 25.0)
                        bits = sdk.steer_around_circle(
                            p1.x, p1.y, p1.vx, p1.vy, blk_x, blk_y, bx, by,
                            avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 10.0,
                            margin=12.0, sprint=(p1.stamina_ratio > 0.28 and dist_p1_ball > 30.0),
                        )
                        runner.set_raw(primary_slot, bits, 0)
                    elif not isinstance(runner.active[primary_slot], sdk.ShotLineJockeySkill):
                        runner.set_skill(
                            primary_slot,
                            sdk.ShotLineJockeySkill(
                                offset=28.0, clear_on_reach=False,
                                sprint=(p1.stamina_ratio > 0.28), min_sprint_stamina_ratio=0.28,
                            ),
                        )
                    else:
                        runner.active[primary_slot].sprint = (p1.stamina_ratio > 0.28 and dist_p1_ball > 30.0)
                else:
                    need_sprint = (
                        p1.stamina_ratio > 0.36
                        and dist_p1_ball > 42.0
                        and (
                            our_counter_ball
                            or (abs(best_tti - min_opp_tti) <= 7 and min_opp_tti < 45)
                            or (in_possession and bx > 40.0 and p1.stamina_ratio > 0.45)
                            or (not in_possession and bx < -260.0 and p1.stamina_ratio > 0.42)
                        )
                    )
                    if not isinstance(runner.active[primary_slot], sdk.InterceptBallSkill):
                        runner.set_skill(
                            primary_slot,
                            sdk.InterceptBallSkill(sprint=need_sprint, min_sprint_stamina_ratio=0.30, kick_on_reach=False),
                        )
                    else:
                        runner.active[primary_slot].sprint = need_sprint

        # --- REMAINING OUTFIELDERS (5-3-2 ZONAL BLOCK & COUNTER SUPPORT) ---
        screen2_slot = -1
        if (not in_possession) and (not low_block_hold) and bx < -180.0 and opp_has_ctrl and second_slot > 0 and second_slot != primary_slot:
            if second_tti < 52 or second_slot in (5, 7, 8):
                screen2_slot = second_slot

        # Attackers stay in final-third box support while a live breakaway/cross is active (never abort!)
        att_phase = in_possession or (bx >= 620.0 and (our_counter_ball or dist_p1_ball < 130.0))

        for p in state.my_players[1:]:
            slot = p.slot
            if slot == primary_slot:
                continue

            slot_att = att_phase if slot in (5, 7, 9, 10) else in_possession

            # 1. Engine-exposed FIFA Law 11 Offside flag: dodge ball & retreat onside immediately!
            if cfg.soccer_rules_enabled and p.is_offside_flagged:
                rx, ry = _formation_anchor(slot, bx, by, slot_att, onside_limit, cfg)
                self._set_offside_run(runner, slot, rx, ry, sprint=False, margin=22.0)
                continue

            # 2. Half-space / Zone-14 goal-side shot-corridor screen against deep penetrations
            if slot == screen2_slot:
                gx = -pw - bx
                gy = -by * 0.85
                gd = _HYPOT(gx, gy)
                nx, ny = (gx / gd, gy / gd) if gd > 1e-4 else (-1.0, 0.0)
                tx = _clamp(bx + nx * 86.0, -pw + 110.0, pw - 110.0)
                ty = _clamp(by + ny * 86.0, -ph + 60.0, ph - 60.0)
                s_dist2 = 105.0 if (bx < -480.0 and p.stamina_ratio > 0.38) else 0.0
                self._set_hold(runner, slot, tx, ty, deadband=10.0, sprint_dist=s_dist2, min_stam=0.36)
                continue

            rx, ry = _formation_anchor(slot, bx, by, slot_att, onside_limit, cfg)
            if not slot_att and bx < -520.0 and slot in (1, 2, 3, 4, 6):
                rx = min(rx, bx - 24.0)

            dist_anchor = _HYPOT(rx - p.x, ry - p.y)

            # Emergency defensive recovery sprint ONLY when caught ball-side in own half
            urgent_def = (
                not slot_att
                and bx < 60.0
                and p.stamina_ratio > 0.44
                and bx < p.x - 95.0
                and slot in (1, 2, 3, 4, 6, 8)
                and dist_anchor > 130.0
            )
            # Counter-attack vertical burst sprint for Strikers, WBs, and transition CMs
            urgent_counter = (
                slot_att
                and p.stamina_ratio > 0.50
                and dist_anchor > 115.0
                and (
                    (slot in (9, 10) and rx > p.x + 55.0)
                    or (bx > -200.0 and rx > p.x + 85.0 and slot in (1, 4, 5, 7))
                )
            )

            # Strikers in counter-attack use OffsideSafeRunSkill; others use active-rest HoldPositionSkill
            if slot in (9, 10) and slot_att and not exempt_offside:
                self._set_offside_run(runner, slot, rx, ry, sprint=urgent_counter, margin=16.0)
            else:
                s_dist = 115.0 if (urgent_def or urgent_counter) else 0.0
                self._set_hold(runner, slot, rx, ry, deadband=18.0, sprint_dist=s_dist, min_stam=0.44)

            # Opportunistic first-time finish / clearance if ball passes right across another player
            if sdk.can_kick(p.x, p.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown):
                if bx > 720.0 and (bx - p.x) > 1.0 and abs(by) < 235.0:
                    gk_y_ref = opp_gk.y if opp_gk is not None else 0.0
                    crv = -75 if by <= gk_y_ref else 75
                    runner.set_raw(slot, sdk.KICK_BITS_POWER, crv, clear_skill=False)
                elif (bx - p.x) > 6.0 and abs(by) < ph - 80.0 and not in_possession and bx < -350.0:
                    runner.set_raw(slot, sdk.KICK_BITS_POWER, 0, clear_skill=False)


if __name__ == "__main__":
    sdk.validate_roster(ROSTER, team_size=11)
    sdk.run_team_agent(BastionRelampagoAgent())
