#!/usr/bin/env python3
"""Albion Route One (team_05) — Tournament v9 11v11 Direct Vertical / Route One Bot.

Built on `sdk/haxball_sdk.py` (`v1.0.0`) using `TeamAgent`, `TeamSkillRunner`,
`BallPredictor.predict_outdoor_shot`, `batch_time_to_intercept_traj`, and all 7
specialized 11v11 outdoor soccer skills:
  - `GoalkeeperArcSkill`   (slot 0 shot-stopping & angle bisector)
  - `GoalKickSkill`        (slot 0 long Route One goal kicks)
  - `ThrowInSkill`         (2-stage apron throw-ins into forward channels)
  - `CornerKickSkill`      (2-stage L-bracket inswinging corners)
  - `BarrierHoldSkill`     (165u-safe defensive walls on opp set pieces)
  - `OffsideSafeRunSkill`  (Law 11 offside clamping + flagged ball dodge)
  - `ShotLineJockeySkill`  (goal-side shot-lane sealing & safe clearances)

Tactical Archetype: 4-4-2 Classic Flat — Direct Vertical / Route One
  - Skip slow midfield buildup: GK, CBs, FBs, and CMs launch fast vertical
    passes and 40-yard diagonals directly to `9 LST` (Target), behind the line
    for `10 RST` (Poacher), or wide into `8 LM / 7 RM` channels.
  - Staggered forward runs: `9 LST` holds centrally (`cruise`) to win/flick-on
    long balls while `10 RST` sprints in behind off knockdowns.
  - Second-ball flood: `5 LCM, 6 RCM` push aggressively into the knockdown zone
    around `LST` and strike immediately (`predict_outdoor_shot`).
  - Compact 4-4-2 mid-block: two flat banks of four with tight line spacing
    and disciplined active-rest deadbands across 32,400-tick halves.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

_SDK_DIR = str(Path(__file__).resolve().parents[3] / "sdk")
if _SDK_DIR not in sys.path:
    sys.path.insert(0, _SDK_DIR)

import haxball_sdk as sdk  # noqa: E402

TEAM_NAME = "Albion Route One"

# 11-slot 4-4-2 Classic Flat zero-sum ROSTER (every row in [-1.0, 1.0], sum == 0.0)
# Slot map:
#   0: GK   1: LB   2: LCB   3: RCB   4: RB
#   5: LCM  6: RCM  7: RM    8: LM
#   9: LST (Target)  10: RST (Poacher)
ROSTER: list[dict[str, float]] = [
    # 0 GK: Finesse > Speed > Cruise > Regen (fast lateral dive + accurate long launches)
    {"cruise": 0.63, "sprint": 0.67, "kick": 0.00, "stamina": -1.00, "regen": -1.00, "finesse": 0.70},
    # 1 LB: Cruise > Speed > Regen > Finesse
    {"cruise": 0.80, "sprint": 0.25, "kick": 0.55, "stamina": -0.35, "regen": -0.25, "finesse": -1.00},
    # 2 LCB: Finesse > Cruise > Speed > Regen (40-yard diagonals & recovery pace)
    {"cruise": 0.52, "sprint": 0.45, "kick": 0.45, "stamina": -1.00, "regen": -1.00, "finesse": 0.58},
    # 3 RCB: Finesse > Cruise > Speed > Regen (40-yard diagonals & recovery pace)
    {"cruise": 0.52, "sprint": 0.45, "kick": 0.45, "stamina": -1.00, "regen": -1.00, "finesse": 0.58},
    # 4 RB: Cruise > Speed > Regen > Finesse
    {"cruise": 0.80, "sprint": 0.25, "kick": 0.55, "stamina": -0.35, "regen": -0.25, "finesse": -1.00},
    # 5 LCM: Cruise > Regen > Finesse > Speed (second-ball engine)
    {"cruise": 0.80, "sprint": -0.70, "kick": 0.60, "stamina": -0.50, "regen": 0.10, "finesse": -0.30},
    # 6 RCM: Cruise > Regen > Finesse > Speed (second-ball engine)
    {"cruise": 0.80, "sprint": -0.70, "kick": 0.60, "stamina": -0.50, "regen": 0.10, "finesse": -0.30},
    # 7 RM: Speed > Regen > Finesse > Cruise (touchline sprints & early crosses)
    {"cruise": -0.05, "sprint": 0.80, "kick": 0.05, "stamina": -1.00, "regen": 0.15, "finesse": 0.05},
    # 8 LM: Speed > Regen > Finesse > Cruise (touchline sprints & early crosses)
    {"cruise": -0.05, "sprint": 0.80, "kick": 0.05, "stamina": -1.00, "regen": 0.15, "finesse": 0.05},
    # 9 LST (Target): Finesse > Cruise > Regen > Speed (hold-up, flick-ons & shielding)
    {"cruise": 0.80, "sprint": -0.80, "kick": 0.90, "stamina": -1.00, "regen": -0.75, "finesse": 0.85},
    # 10 RST (Poacher): Speed > Finesse > Regen > Cruise (explosive runs off flick-ons)
    {"cruise": -0.15, "sprint": 0.80, "kick": 0.20, "stamina": -1.00, "regen": -0.10, "finesse": 0.25},
]

_HYPOT = math.hypot
_SQRT = math.sqrt
_STEER = sdk.steer_to_point
_CAN_KICK = sdk.can_kick
_KICK_RANGE = sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + sdk.KICK_MARGIN
_CURVE_CANDS = (0, -65, 65, -85, 85, -100, 100)


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


class _MatchBrain:
    """Lightweight per-match hysteresis and TTI state."""

    __slots__ = (
        "primary_slot",
        "primary_hold_until",
        "sp_taker_slot",
        "sp_start_tick",
        "sp_best_dist",
        "sp_stall_ticks",
        "last_phase",
        "my_tti",
        "my_ix",
        "my_iy",
    )

    def __init__(self, team_size: int) -> None:
        self.primary_slot: int = 9
        self.primary_hold_until: int = 0
        self.sp_taker_slot: int = -1
        self.sp_start_tick: int = 0
        self.sp_best_dist: float = 1e9
        self.sp_stall_ticks: int = 0
        self.last_phase: int = -1
        self.my_tti: list[int] = [999] * team_size
        self.my_ix: list[float] = [0.0] * team_size
        self.my_iy: list[float] = [0.0] * team_size


def _assign_hold(
    runner: sdk.TeamSkillRunner,
    slot: int,
    tx: float,
    ty: float,
    *,
    deadband: float = 16.0,
    sprint_dist: float = 0.0,
    min_stam: float = 0.45,
) -> None:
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
                tx, ty, deadband=deadband, sprint_dist=sprint_dist,
                min_sprint_stamina_ratio=min_stam,
            ),
        )


def _assign_offside_run(
    runner: sdk.TeamSkillRunner,
    slot: int,
    tx: float,
    ty: float,
    *,
    margin: float = 16.0,
    arrive_radius: float = 16.0,
    sprint: bool = False,
    min_stam: float = 0.42,
) -> None:
    sk = runner.active[slot]
    if isinstance(sk, sdk.OffsideSafeRunSkill):
        sk.target_x = tx
        sk.target_y = ty
        sk.margin = margin
        sk.arrive_radius = arrive_radius
        sk.sprint = sprint
        sk.min_sprint_stamina_ratio = min_stam
    else:
        runner.set_skill(
            slot,
            sdk.OffsideSafeRunSkill(
                tx, ty, margin=margin, arrive_radius=arrive_radius,
                sprint=sprint, min_sprint_stamina_ratio=min_stam,
            ),
        )


def _assign_barrier_hold(
    runner: sdk.TeamSkillRunner,
    slot: int,
    tx: float,
    ty: float,
    *,
    deadband: float = 18.0,
    sprint_dist: float = 260.0,
) -> None:
    sk = runner.active[slot]
    if isinstance(sk, sdk.BarrierHoldSkill):
        sk.target_x = tx
        sk.target_y = ty
        sk.deadband = deadband
        sk.sprint_dist = sprint_dist
    else:
        runner.set_skill(
            slot,
            sdk.BarrierHoldSkill(tx, ty, deadband=deadband, sprint_dist=sprint_dist),
        )


def _assign_jockey(
    runner: sdk.TeamSkillRunner,
    slot: int,
    *,
    offset: float = 20.0,
    sprint: bool = True,
    min_stam: float = 0.22,
) -> None:
    sk = runner.active[slot]
    if isinstance(sk, sdk.ShotLineJockeySkill):
        sk.offset = offset
        sk.sprint = sprint
        sk.min_sprint_stamina_ratio = min_stam
    else:
        runner.set_skill(
            slot,
            sdk.ShotLineJockeySkill(
                offset=offset, clear_on_reach=True, clear_tier=sdk.KICK_TIER_POWER,
                sprint=sprint, min_sprint_stamina_ratio=min_stam,
            ),
        )


class RouteOneGoalkeeperSkill(sdk.GoalkeeperArcSkill):
    """Extends `GoalkeeperArcSkill` with proactive sprint alignment when ball threatens defensive third."""

    name = "RouteOneGoalkeeper"

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, sdk.SkillStatus]:
        bits, crv, status = super().step(state, cfg, slot, pred)
        b = state.ball
        p = state.my_players[slot]
        # Long-range shot vision (>64t): if fast shot from midfield hasn't crossed goal line in 64t, check 96t line crossing
        if (
            status == sdk.SkillStatus.RUNNING
            and b.vx < -2.4
            and b.x < -120.0
            and pred is not None
            and pred.count > 0
            and pred.xs[pred.count] > -cfg.pitch_half_width + self.min_depth
            and (bits & sdk.INPUT_SPRINT) == 0
        ):
            line_x = -cfg.pitch_half_width + self.min_depth
            crossed, cy, _, _, _ = pred.predict_to_x(
                b.x, b.y, b.vx, b.vy, b.omega, target_x=line_x, max_ticks=96,
            )
            if crossed and abs(cy) <= cfg.goal_half_height + 22.0:
                ty = _clamp(cy, -(cfg.goal_half_height - 12.0), cfg.goal_half_height - 12.0)
                need_sp = p.stamina_ratio > self.min_sprint_stamina_ratio and abs(p.y - ty) > 6.0
                bits = _STEER(p.x, p.y, p.vx, p.vy, line_x, ty, deadband=1.5, sprint=need_sp)
                return bits, crv, status

        # Pre-align quickly whenever ball enters our half/defensive third so GK is never caught flat-footed
        if (
            status == sdk.SkillStatus.RUNNING
            and b.x < -350.0
            and p.stamina_ratio > 0.25
            and (bits & sdk.INPUT_SPRINT) == 0
            and (bits & (sdk.INPUT_UP | sdk.INPUT_DOWN | sdk.INPUT_LEFT | sdk.INPUT_RIGHT)) != 0
        ):
            # Enable sprint if GK still has >14u lateral gap to bisector or ball is inside -700
            if b.x < -680.0 or abs(p.y - _clamp(b.y * 0.16, -cfg.goal_half_height + 16.0, cfg.goal_half_height - 16.0)) > 16.0:
                bits |= sdk.INPUT_SPRINT
        return bits, crv, status


def _assign_gk_arc(runner: sdk.TeamSkillRunner) -> None:
    if not isinstance(runner.active[0], RouteOneGoalkeeperSkill):
        runner.set_skill(
            0,
            RouteOneGoalkeeperSkill(
                min_depth=18.0,
                max_depth=42.0,
                clear_on_reach=True,
                clear_tier=sdk.KICK_TIER_POWER,
                min_sprint_stamina_ratio=0.06,
            ),
        )


def _route_one_anchor(
    slot: int,
    bx: float,
    by: float,
    in_possession: bool,
    cfg: sdk.InitConfig,
) -> tuple[float, float]:
    """4-4-2 Classic Flat anchors: compact two banks of four vs direct Route One attack."""
    pw = cfg.pitch_half_width
    ph = cfg.pitch_half_height
    shift_y = by * 0.26

    if not in_possession:
        # Compact 4-4-2 Mid-Block: tight two banks of four pressing up into ball zone
        def_x = _clamp(bx - 155.0, -1040.0, 40.0)
        mid_x = _clamp(def_x + 215.0, -760.0, 280.0)
        # Keep Target Man (9) & Poacher (10) high as genuine Route One outlets!
        fwd_x = _clamp(bx + 460.0, -40.0, 640.0)
        box_shift = by * 0.56 if bx < -380.0 else shift_y

        if slot == 1:  # LB — tracks wide left threats tightly in our half
            if bx < -150.0 and by < -170.0:
                return _clamp(bx - 95.0, -1045.0, -120.0), _clamp(by * 0.88, -ph + 50.0, -120.0)
            return def_x + 12.0, _clamp(-285.0 + box_shift * 0.68, -ph + 65.0, -95.0)
        if slot == 2:  # LCB
            return def_x, _clamp(-90.0 + box_shift * 0.62, -210.0, 55.0)
        if slot == 3:  # RCB
            return def_x, _clamp(90.0 + box_shift * 0.62, -55.0, 210.0)
        if slot == 4:  # RB — tracks wide right threats tightly in our half
            if bx < -150.0 and by > 170.0:
                return _clamp(bx - 95.0, -1045.0, -120.0), _clamp(by * 0.88, 120.0, ph - 50.0)
            return def_x + 12.0, _clamp(285.0 + box_shift * 0.68, 95.0, ph - 65.0)
        if slot == 8:  # LM
            return mid_x + 15.0, _clamp(-280.0 + shift_y * 0.55, -ph + 80.0, -90.0)
        if slot == 5:  # LCM
            if bx < -380.0 and by > 35.0:
                return _clamp(mid_x - 30.0, -910.0, -480.0), _clamp(-60.0 + by * 0.22, -170.0, 40.0)
            return mid_x, _clamp(-90.0 + box_shift * 0.55, -220.0, 55.0)
        if slot == 6:  # RCM
            if bx < -380.0 and by < -35.0:
                return _clamp(mid_x - 30.0, -910.0, -480.0), _clamp(60.0 + by * 0.22, -40.0, 170.0)
            return mid_x, _clamp(90.0 + box_shift * 0.55, -55.0, 220.0)
        if slot == 7:  # RM
            return mid_x + 15.0, _clamp(280.0 + shift_y * 0.55, 90.0, ph - 80.0)
        if slot == 9:  # LST (Target) stays high in central outlet pocket
            return fwd_x, _clamp(-80.0 + by * 0.20, -200.0, 110.0)
        # 10 RST (Poacher) poised on shoulder to burst behind high line
        return _clamp(fwd_x + 115.0, -40.0, 740.0), _clamp(95.0 + by * 0.20, -110.0, 200.0)

    # In Possession: Direct Vertical / Route One 4-4-2
    def_x = _clamp(bx - 430.0, -900.0, 80.0)
    if bx < 120.0:
        # Build/Launch phase: flat rest defense, Target Man holds central, Poacher & Wingers stretch vertical channels
        if slot == 1:
            return def_x + 45.0, _clamp(-350.0 + shift_y * 0.35, -ph + 75.0, -180.0)
        if slot == 2:
            return def_x, _clamp(-110.0 + shift_y * 0.35, -230.0, 70.0)
        if slot == 3:
            return def_x, _clamp(110.0 + shift_y * 0.35, -70.0, 230.0)
        if slot == 4:
            return def_x + 45.0, _clamp(350.0 + shift_y * 0.35, 180.0, ph - 75.0)
        # Second-ball midfield flood behind target man
        sec_x = _clamp(bx + 210.0, -280.0, 560.0)
        if slot == 5:
            return sec_x, _clamp(-125.0 + by * 0.25, -260.0, 40.0)
        if slot == 6:
            return sec_x, _clamp(125.0 + by * 0.25, -40.0, 260.0)
        if slot == 8:  # LM touchline sprint channel
            return _clamp(bx + 340.0, -120.0, 760.0), _clamp(-405.0 + shift_y * 0.20, -ph + 65.0, -240.0)
        if slot == 7:  # RM touchline sprint channel
            return _clamp(bx + 340.0, -120.0, 760.0), _clamp(405.0 + shift_y * 0.20, 240.0, ph - 65.0)
        if slot == 9:  # LST (Target Man holds central for direct balls & knockdowns)
            return _clamp(max(bx + 380.0, -40.0), -40.0, 720.0), _clamp(by * 0.18, -115.0, 115.0)
        # 10 RST (Poacher runs off target man's shoulder)
        poach_y = 120.0 if by <= 0.0 else -120.0
        return _clamp(bx + 540.0, 80.0, 930.0), poach_y

    # Final-third & Second-Ball Attack (bx >= 120.0)
    ball_top = by < -50.0
    ball_bot = by > 50.0
    if slot == 1:
        if ball_top and bx < 720.0:
            return _clamp(bx - 190.0, -420.0, 480.0), _clamp(-410.0 + shift_y * 0.25, -ph + 70.0, -250.0)
        return def_x, _clamp(-230.0 + shift_y * 0.35, -410.0, -70.0)
    if slot == 2:
        return def_x - 20.0, _clamp(-100.0 + shift_y * 0.35, -220.0, 80.0)
    if slot == 3:
        return def_x - 20.0, _clamp(100.0 + shift_y * 0.35, -80.0, 220.0)
    if slot == 4:
        if ball_bot and bx < 720.0:
            return _clamp(bx - 190.0, -420.0, 480.0), _clamp(410.0 + shift_y * 0.25, 250.0, ph - 70.0)
        return def_x, _clamp(230.0 + shift_y * 0.35, 70.0, 410.0)
    if slot == 5:  # LCM crashes Zone 14 / second-ball pocket
        if bx > 580.0 and not ball_top:
            return 905.0, -90.0
        return _clamp(bx - 20.0, -100.0, 830.0), _clamp(-135.0 + shift_y * 0.30, -280.0, -30.0)
    if slot == 6:  # RCM crashes Zone 14 / second-ball pocket
        if bx > 580.0 and not ball_bot:
            return 905.0, 90.0
        return _clamp(bx - 20.0, -100.0, 830.0), _clamp(135.0 + shift_y * 0.30, 30.0, 280.0)
    if slot == 8:  # LM: wide early-cross threat OR far-post attack when ball on right
        if bx > 560.0 and by > 130.0:
            return _clamp(bx + 190.0, 620.0, pw - 105.0), -115.0
        return _clamp(bx + 170.0, 220.0, pw - 125.0), _clamp(-415.0 + shift_y * 0.2, -ph + 65.0, -180.0)
    if slot == 7:  # RM: wide early-cross threat OR far-post attack when ball on left
        if bx > 560.0 and by < -130.0:
            return _clamp(bx + 190.0, 620.0, pw - 105.0), 115.0
        return _clamp(bx + 170.0, 220.0, pw - 125.0), _clamp(415.0 + shift_y * 0.2, 180.0, ph - 65.0)
    if slot == 9:  # LST (Target Man): central penalty spot / knockdown focal point
        return _clamp(bx + 115.0, 220.0, pw - 140.0), _clamp(-80.0 if by >= 0.0 else 80.0, -110.0, 110.0)
    # 10 RST (Poacher): attacks opposite 6-yard channel off LST flick-ons
    poach_y = 85.0 if by >= 0.0 else -85.0
    return _clamp(bx + 175.0, 320.0, pw - 95.0), poach_y


def _pick_unobstructed_taker(state: sdk.CanonicalState, sx: float, sy: float) -> int:
    opps = state.opp_players
    best_slot = 6
    best_cost = 1e9
    for p in state.my_players:
        if p.slot == 0:
            continue
        # Never pull Target/Poacher back into our own half to take throw-ins (keep them as Route One outlets!)
        if sx < 0.0 and p.slot in (9, 10):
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


def _choose_route_one_pass(
    kicker: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    offside_line: float,
    exempt_offside: bool,
    *,
    allow_backward: bool = True,
    min_gain_x: float = -160.0,
) -> tuple[float, float, int, float, int]:
    """Select Route One vertical pass / diagonal / flick-on / early cross.

    Returns `(target_x, target_y, kick_tier, score, curve)`.
    """
    bx, by = state.ball.x, state.ball.y
    pw, ph = cfg.pitch_half_width, cfg.pitch_half_height
    opps = state.opp_players
    onside_limit = max(bx - 1.0, offside_line - 10.0)

    best_score = -1e9
    best_tx = _clamp(bx + 320.0, -pw + 120.0, pw - 100.0)
    best_ty = by * 0.5
    best_tier = sdk.KICK_TIER_STANDARD
    best_curve = 0

    for tm in state.my_players:
        if tm.slot == kicker.slot or tm.slot == 0:
            continue
        if not exempt_offside and tm.x > onside_limit:
            continue
        gain_x = tm.x - bx
        if gain_x < min_gain_x:
            continue
        if not allow_backward and gain_x < 30.0:
            continue

        # Lead runners into controllable space (never launch past endline to opponent GK!)
        if bx >= 450.0:
            lead_x = 45.0 if tm.slot in (10, 7, 8) else 25.0
        elif tm.slot == 10:
            lead_x = 95.0
        elif tm.slot in (7, 8):
            lead_x = 75.0
        elif tm.slot == 9:
            lead_x = 35.0
        else:
            lead_x = 25.0

        tx = _clamp(tm.x + tm.vx * 7.0 + lead_x, -pw + 90.0, pw - 135.0)
        ty = _clamp(tm.y + tm.vy * 7.0, -ph + 75.0, ph - 75.0)
        if not exempt_offside and tx > onside_limit:
            tx = onside_limit
        # Never pass straight across own goal mouth
        if tx < -760.0 and abs(ty) < 250.0:
            continue

        dist = _HYPOT(tx - bx, ty - by)
        if dist < 85.0 or dist > 1180.0:
            continue

        min_opp_d2 = 1e9
        for o in opps:
            dxo = o.x - tx
            dyo = o.y - ty
            d2 = dxo * dxo + dyo * dyo
            if d2 < min_opp_d2:
                min_opp_d2 = d2
        min_opp_d = _SQRT(min_opp_d2)

        # Route One tactical bonuses
        route_one_bonus = 0.0
        if kicker.slot in (0, 1, 2, 3, 4) and gain_x > 260.0:
            route_one_bonus += 95.0  # Bypass midfield buildup
        if tm.slot == 9 and gain_x > 160.0:
            route_one_bonus += 70.0  # Target Man feed
        if tm.slot == 10 and gain_x > 140.0:
            route_one_bonus += 85.0  # Poacher run in behind / flick-on
        if kicker.slot == 9 and tm.slot in (10, 5, 6, 7, 8) and tx > bx - 20.0:
            route_one_bonus += 80.0  # Target Man flick-on / second-ball layoff
        if bx > 540.0 and abs(by) > 190.0 and tx > 850.0 and abs(ty) < 185.0:
            route_one_bonus += 160.0  # Early whipped cross into box
        if abs(ty - by) > 310.0 and gain_x > 120.0 and min_opp_d > 170.0:
            route_one_bonus += 65.0  # 40-yard diagonal switch

        pre_sc = (
            gain_x * 0.72
            + min(min_opp_d, 230.0) * 0.85
            + route_one_bonus
            + 120.0
        )
        if pre_sc <= best_score:
            continue

        clr = sdk.lane_min_clearance(bx, by, tx, ty, opps, radius=19.0, pad=30.0)
        crv_used = 0
        if clr < 1.0:
            # For long Route One diagonals/launches or wing crosses, check ±75 curve around blockers
            if (dist > 260.0 and kicker.slot in (0, 1, 2, 3, 4, 5, 6, 9)) or (bx > 560.0 and abs(by) > 190.0):
                ux, uy = (tx - bx) / dist, (ty - by) / dist
                mx, my = (bx + tx) * 0.5, (by + ty) * 0.5
                bend = min(105.0, dist * 0.16)
                for c_sign, c_val in ((-1.0, -75), (1.0, 75)):
                    wpx = mx - uy * bend * c_sign
                    wpy = _clamp(my + ux * bend * c_sign, -ph + 40.0, ph - 40.0)
                    c1 = sdk.lane_min_clearance(bx, by, wpx, wpy, opps, radius=18.0, pad=24.0)
                    c2 = sdk.lane_min_clearance(wpx, wpy, tx, ty, opps, radius=18.0, pad=24.0)
                    if c1 >= 2.0 and c2 >= 2.0:
                        clr = min(c1, c2)
                        crv_used = c_val
                        break
            if clr < 1.0:
                continue

        sc = (
            gain_x * 0.72
            + min(clr, 90.0) * 1.15
            + min(min_opp_d, 230.0) * 0.85
            + route_one_bonus
            - abs(ty) * 0.02
        )
        if dist > 860.0:
            sc -= (dist - 860.0) * 0.08

        if sc > best_score:
            best_score = sc
            best_tx = tx
            best_ty = ty
            best_curve = crv_used
            if dist < 240.0:
                best_tier = sdk.KICK_TIER_MEDIUM
            elif dist < 620.0:
                best_tier = sdk.KICK_TIER_STANDARD
            else:
                best_tier = sdk.KICK_TIER_POWER

    return best_tx, best_ty, best_tier, best_score, best_curve


def _eval_route_one_shot(
    p: sdk.PlayerView,
    state: sdk.CanonicalState,
    cfg: sdk.InitConfig,
    pred: sdk.BallPredictor,
    tier: int,
    opp_gk: sdk.PlayerView | None,
) -> tuple[bool, int, float, float]:
    """Evaluate curved/straight shots via SDK `BallPredictor.predict_outdoor_shot`."""
    b = state.ball
    bx, by, bvx, bvy, omega = b.x, b.y, b.vx, b.vy, b.omega
    opps = state.opp_players
    gk_slot = opp_gk.slot if opp_gk is not None else None
    gk_y = opp_gk.y if opp_gk is not None else 0.0
    mouth = cfg.goal_half_height - sdk.BALL_RADIUS - 2.0

    best_found = False
    best_curve = 0
    best_cy = 0.0
    best_score = -1e9

    curve_cands = _CURVE_CANDS if bx >= 760.0 else (0, -75, 75, -100, 100)
    for curve in curve_cands:
        nvx, nvy, nomega, _ = sdk.compute_kick_velocity(
            p.x, p.y, bx, by, bvx, bvy, omega,
            tier=tier, curve=curve, stamina=p.stamina, attrs=p.attributes,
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
        hit, _, cy, end_t, min_clr = pred.predict_outdoor_shot(
            bx, by, nvx, nvy, nomega,
            obstacles=opps,
            stride=3,
            max_ticks=(105 if bx < 500.0 else 72),
            exclude_slot=gk_slot,
        )
        if not hit or min_clr < 2.0:
            continue
        gk_sep = abs(cy - gk_y)
        post_margin = mouth - abs(cy)
        sc = gk_sep * 1.55 + min(post_margin, 35.0) * 0.55 - end_t * 1.65 - abs(curve) * 0.06
        if sc > best_score:
            best_score = sc
            best_found = True
            best_curve = curve
            best_cy = cy

    return best_found, best_curve, best_cy, best_score


def _aimed_kick_bits(
    p: sdk.PlayerView,
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    aim_x: float,
    aim_y: float,
    *,
    sprint: bool = False,
    stage_dist: float = 20.0,
    align_thresh: float = 0.86,
) -> tuple[int, bool]:
    dx = bx - p.x
    dy = by - p.y
    d = _HYPOT(dx, dy)
    dot = (dx * aim_x + dy * aim_y) / d if d > 1e-4 else 0.0
    if d <= _KICK_RANGE and dot >= align_thresh and p.kick_cooldown == 0:
        return _STEER(p.x, p.y, p.vx, p.vy, bx, by, sprint=False), True

    # Radial cushion guard: only back off in defensive half when facing backward toward own net
    if d < 30.0 and bx < -150.0 and dot < 0.0 and d > 1e-4:
        rx = bx + ((p.x - bx) / d) * 38.0
        ry = by + ((p.y - by) / d) * 38.0
        return _STEER(p.x, p.y, p.vx, p.vy, rx, ry, sprint=False), False

    tx = bx + bvx * 1.5 - aim_x * stage_dist
    ty = by + bvy * 1.5 - aim_y * stage_dist
    bits = sdk.steer_around_circle(
        p.x, p.y, p.vx, p.vy, tx, ty, bx, by,
        avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 2.0,
        margin=8.0, sprint=sprint,
    )
    return bits, False


class RouteOneAgent(sdk.TeamAgent):
    """Autonomous 4-4-2 Direct Vertical / Route One `TeamAgent`."""

    team_name = TEAM_NAME

    def __init__(self) -> None:
        super().__init__(predict_ticks=64)
        self.brains: dict[int, _MatchBrain] = {}

    def on_init(self, cfg: sdk.InitConfig) -> None:
        super().on_init(cfg)
        self.brains.clear()

    def on_reset(self, match_ids: list[int], cfg: sdk.InitConfig) -> None:
        super().on_reset(match_ids, cfg)
        for mid in match_ids:
            b = self.brains.get(mid)
            if b is not None:
                b.last_phase = -1
                b.sp_taker_slot = -1

    def decide(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        pred: sdk.BallPredictor | None,
    ) -> None:
        # Normalize global kicker slot index to team-local slot (0..team_size-1) for Blue compatibility
        if state.set_piece_kicker_slot is not None:
            state.set_piece_kicker_slot %= cfg.team_size

        if state.is_finished or state.is_goal_scored:
            return

        mid = state.match_id
        brain = self.brains.get(mid)
        if brain is None:
            brain = _MatchBrain(cfg.team_size)
            self.brains[mid] = brain

        if brain.last_phase != state.phase:
            if state.phase in (sdk.PHASE_SET_PIECE_RED, sdk.PHASE_SET_PIECE_BLUE):
                brain.sp_taker_slot = -1
                brain.sp_start_tick = state.tick
                brain.sp_best_dist = 1e9
                brain.sp_stall_ticks = 0
            brain.last_phase = state.phase

        b = state.ball
        bx, by = b.x, b.y
        pw, ph, gh = cfg.pitch_half_width, cfg.pitch_half_height, cfg.goal_half_height
        offside_line = state.offside_line_x() if cfg.soccer_rules_enabled else pw
        exempt = state.is_offside_exempt_restart

        # --- KICKOFF ---
        if state.is_our_kickoff:
            _assign_gk_arc(runner)
            # Soft diagonal tap to RST stepping into (+45, +160) — strictly -X stage point, zero bump risk!
            if not isinstance(runner.active[9], sdk.KickTowardSkill):
                runner.set_skill(
                    9,
                    sdk.KickTowardSkill(
                        55.0, 165.0, kick_tier=sdk.KICK_TIER_SOFT,
                        align_dot=0.78, sprint=False, max_ticks=180,
                    ),
                )
            else:
                runner.active[9].target_x = 55.0
                runner.active[9].target_y = 165.0
            _assign_hold(runner, 10, -24.0, 165.0, deadband=10.0)
            _assign_hold(runner, 6, -260.0, 55.0, deadband=12.0)
            _assign_hold(runner, 5, -260.0, -110.0, deadband=12.0)
            _assign_hold(runner, 8, -28.0, -390.0, deadband=12.0)
            _assign_hold(runner, 7, -28.0, 385.0, deadband=12.0)
            for s in (1, 2, 3, 4):
                rx, ry = _route_one_anchor(s, 0.0, 0.0, True, cfg)
                _assign_hold(runner, s, rx, ry, deadband=16.0)
            return

        if state.is_opp_kickoff:
            _assign_gk_arc(runner)
            for p in state.my_players[1:]:
                rx, ry = _route_one_anchor(p.slot, 0.0, 0.0, False, cfg)
                _assign_hold(runner, p.slot, rx, ry, deadband=16.0)
            return

        # --- SET PIECES ---
        if state.is_our_set_piece or state.is_opp_set_piece:
            self._decide_set_piece(state, cfg, runner, brain, offside_line)
            return

        # --- OPEN PLAY (PHASE_PLAYING) ---
        low_budget = cfg.batch_elapsed_ms() > 4.0
        n_pred = pred.count if (pred is not None and pred.count > 0) else 0
        n_tti = 44 if n_pred > 44 else n_pred

        # TTI ranking (skip flagged offside attackers; also keep LST/RST high in our defensive third!)
        skip_slots = [p.slot for p in state.my_players if p.slot != 0 and p.is_offside_flagged]
        if bx < -420.0:
            if 9 not in skip_slots:
                skip_slots.append(9)
            if 10 not in skip_slots:
                skip_slots.append(10)
        if len(skip_slots) >= cfg.team_size - 1:
            skip_slots = []

        if not low_budget and n_tti > 0 and pred is not None:
            best_out, best_tti, best_ix, best_iy, second_out, second_tti = sdk.batch_time_to_intercept_traj(
                state.my_players, pred.xs, pred.ys, n_tti,
                sprinting=True, step=4, skip_slots=[0, *skip_slots],
            )
            # Defensive half goal-side priority: if best_out is ahead of ball while a goal-side defender can reach it, prefer goal-side!
            if bx < -220.0 and best_out > 0 and state.my_players[best_out].x > bx - 10.0:
                ahead_slots = [p.slot for p in state.my_players if p.slot != 0 and p.x > bx - 10.0]
                if len(ahead_slots) < cfg.team_size - 1:
                    gs_slot, gs_tti, gs_ix, gs_iy, _, _ = sdk.batch_time_to_intercept_traj(
                        state.my_players, pred.xs, pred.ys, n_tti,
                        sprinting=True, step=4, skip_slots=[0, *skip_slots, *ahead_slots],
                    )
                    if gs_slot > 0 and gs_tti <= best_tti + 24:
                        second_out, second_tti = best_out, best_tti
                        best_out, best_tti, best_ix, best_iy = gs_slot, gs_tti, gs_ix, gs_iy

            opp_best, min_opp_tti, _, _, _, _ = sdk.batch_time_to_intercept_traj(
                state.opp_players, pred.xs, pred.ys, n_tti,
                sprinting=True, step=4,
            )
            p0 = state.my_players[0]
            gk_hit = sdk.time_to_intercept_traj(
                p0.x, p0.y, p0.vx, p0.vy, pred.xs, pred.ys, n_tti,
                accel=p0.effective_accel(p0.stamina_ratio > 0.25), step=3,
            )
            gk_tti = gk_hit[0] if gk_hit is not None else 999
        else:
            best_out, best_tti, best_ix, best_iy, second_out, second_tti = self._fast_dist_rank(state, skip_slots)
            min_opp_tti = self._fast_opp_tti(state)
            gk_tti = int(_HYPOT(state.my_players[0].x - bx, state.my_players[0].y - by) * 0.35)

        if best_out <= 0:
            best_out = 9

        # Primary ball-chaser hysteresis (yield immediately if current primary is ahead of ball in def half and goal-side exists)
        cur_p = brain.primary_slot
        cur_ahead_def = (
            0 < cur_p < cfg.team_size
            and bx < -220.0
            and state.my_players[cur_p].x > bx - 10.0
            and state.my_players[best_out].x <= bx - 10.0
        )
        if (
            not cur_ahead_def
            and 0 < cur_p < cfg.team_size
            and not state.my_players[cur_p].is_offside_flagged
            and state.tick < brain.primary_hold_until
        ):
            cur_player = state.my_players[cur_p]
            cur_est = int(_HYPOT(cur_player.x - bx, cur_player.y - by) * 0.33)
            if cur_est <= best_tti + 5:
                primary_slot = cur_p
            else:
                primary_slot = best_out
                brain.primary_slot = primary_slot
                brain.primary_hold_until = state.tick + 10
        else:
            primary_slot = best_out
            brain.primary_slot = primary_slot
            brain.primary_hold_until = state.tick + 10

        # Possession detection
        p1 = state.my_players[primary_slot]
        dist_p1_ball = _HYPOT(p1.x - bx, p1.y - by)
        closest_opp_d2 = 1e12
        opp_gk: sdk.PlayerView | None = None
        opp_gk_x = -1e9
        for o in state.opp_players:
            d2 = (o.x - bx) ** 2 + (o.y - by) ** 2
            if d2 < closest_opp_d2:
                closest_opp_d2 = d2
            if o.x > opp_gk_x:
                opp_gk_x = o.x
                opp_gk = o
        closest_opp_dist = _SQRT(closest_opp_d2) if closest_opp_d2 < 1e11 else 999.0

        opp_has_ctrl = closest_opp_dist < 34.0 and (b.vx < -0.35 or closest_opp_dist <= dist_p1_ball - 1.5)
        in_possession = (not opp_has_ctrl) and (
            best_tti <= min_opp_tti + 3
            or closest_opp_dist > 55.0
            or (state.last_touch_team == 0 and min_opp_tti > 4)
        )

        # --- SLOT 0 GOALKEEPER ---
        gk = state.my_players[0]
        if (
            -1170.0 < bx < -820.0
            and abs(by) < 280.0
            and gk_tti + 3 <= min_opp_tti
            and gk_tti < 38
            and best_tti > gk_tti + 3
        ):
            # GK rushes loose box ball and boots Route One upfield
            tx, ty, tier, sc, _ = _choose_route_one_pass(
                gk, state, cfg, offside_line, exempt, allow_backward=False, min_gain_x=180.0
            )
            if sc < -1e6:
                tx, ty, tier = -150.0, (-340.0 if by <= 0.0 else 340.0), sdk.KICK_TIER_POWER
            if isinstance(runner.active[0], sdk.KickTowardSkill):
                runner.active[0].target_x = tx
                runner.active[0].target_y = ty
                runner.active[0].kick_tier = tier
            else:
                runner.set_skill(
                    0,
                    sdk.KickTowardSkill(tx, ty, kick_tier=tier, align_dot=0.72, sprint=(gk.stamina_ratio > 0.20)),
                )
        else:
            _assign_gk_arc(runner)

        # --- PRIMARY PLAYER (ON-BALL / BALL PRESSER) ---
        self._decide_primary(
            state, cfg, runner, pred, p1, in_possession, opp_has_ctrl,
            closest_opp_dist, opp_gk, opp_gk_x, offside_line, exempt,
            best_tti, min_opp_tti, best_ix, best_iy, low_budget,
        )

        # --- SECONDARY DEFENDER & COMPACT 4-4-2 / SECOND-BALL FLOOD ---
        presser2_slot = -1
        if not in_possession and second_out > 0 and second_out != primary_slot:
            if second_tti < 46 or second_out in (5, 6, 7, 8, 9, 10):
                presser2_slot = second_out

        # Staggered forward sprints: RST Poacher sprints in behind on forward launches!
        long_ball_in_flight = b.vx > 2.2 and bx > -250.0

        for p in state.my_players:
            slot = p.slot
            if slot == 0 or slot == primary_slot:
                continue

            # Law 11 Offside safety: flagged player actively dodges ball via OffsideSafeRunSkill
            if p.is_offside_flagged:
                rx, ry = _route_one_anchor(slot, bx, by, in_possession, cfg)
                _assign_offside_run(runner, slot, rx, ry, margin=24.0, sprint=False)
                continue

            if slot == presser2_slot and not in_possession:
                if bx < -150.0 and opp_has_ctrl:
                    # Close inside Zone-14 shooting lane & tackle immediately if in kick range
                    gd2 = _HYPOT(-pw - bx, -by)
                    gnx2, gny2 = ((-pw - bx) / gd2, -by / gd2) if gd2 > 1e-4 else (-1.0, 0.0)
                    tx2 = _clamp(bx + gnx2 * 46.0, -pw + 65.0, pw - 65.0)
                    ty2 = _clamp(by * 0.82 + gny2 * 46.0, -ph + 40.0, ph - 40.0)
                    sp2 = p.stamina_ratio > 0.32 and _HYPOT(tx2 - p.x, ty2 - p.y) > 50.0
                    bits2 = sdk.steer_around_circle(
                        p.x, p.y, p.vx, p.vy, tx2, ty2, bx, by,
                        avoid_radius=32.0, margin=8.0, sprint=sp2,
                    )
                    if _CAN_KICK(p.x, p.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown):
                        kdx2, kdy2 = bx - p.x, by - p.y
                        if not (kdx2 < -0.1 and abs(by + (kdy2 / kdx2) * (-pw - bx)) < gh + 75.0):
                            bits2 |= sdk.KICK_BITS_POWER
                    runner.set_raw(slot, bits2, 0)
                else:
                    _assign_jockey(
                        runner, slot,
                        offset=68.0,
                        sprint=(p.stamina_ratio > 0.38 and bx < 0.0),
                        min_stam=0.38,
                    )
                continue

            rx, ry = _route_one_anchor(slot, bx, by, in_possession, cfg)
            if bx < -550.0 and slot in (1, 2, 3, 4, 5, 6):
                rx = min(rx, bx - 25.0)

            dist_anchor = _HYPOT(rx - p.x, ry - p.y)
            # Staggered sprint economy:
            # - Defenders & CMs only sprint on urgent recovery when ball behind them
            # - RST (slot 10 Poacher) sprints in behind when ball launched forward or counter on
            # - LM/RM (7, 8) sprint on wide breakaways when stamina > 0.58
            # - LST (slot 9 Target) rarely sprints off-ball (saves stamina for shielding/duels)
            urgent_def = (
                not in_possession
                and p.stamina_ratio > 0.35
                and dist_anchor > 95.0
                and (
                    (bx < p.x - 45.0 and slot in (1, 2, 3, 4))
                    or (bx < -260.0 and bx < p.x - 65.0 and slot in (5, 6) and p.stamina_ratio > 0.44)
                )
            )
            urgent_poach = (
                in_possession
                and slot == 10
                and p.stamina_ratio > 0.35
                and dist_anchor > 75.0
                and (long_ball_in_flight or bx > 80.0)
            )
            urgent_wing_or_cm = (
                in_possession
                and p.stamina_ratio > 0.45
                and dist_anchor > 105.0
                and (
                    (slot in (7, 8) and (long_ball_in_flight or (bx > 120.0 and rx > p.x + 70.0)))
                    or (slot in (5, 6) and bx > 300.0 and rx > p.x + 95.0 and p.stamina_ratio > 0.55)
                )
            )

            # Opportunistic quick kick if ball lands right at an off-ball player's feet
            if _CAN_KICK(p.x, p.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown):
                if bx > 700.0 and (bx - p.x) > 2.0 and abs(by) < 235.0:
                    runner.set_raw(slot, sdk.KICK_BITS_POWER, -65 if by <= 0.0 else 65, clear_skill=False)
                    continue
                if (bx - p.x) > 4.0 and abs(by) < ph - 80.0:
                    runner.set_raw(slot, sdk.KICK_BITS_STANDARD, 0, clear_skill=False)
                    continue

            if in_possession and slot in (5, 6, 7, 8, 9, 10):
                margin = 8.0 if slot == 10 else 16.0
                _assign_offside_run(
                    runner, slot, rx, ry,
                    margin=margin,
                    arrive_radius=16.0,
                    sprint=(urgent_poach or urgent_wing_or_cm),
                    min_stam=0.45,
                )
            else:
                _assign_hold(
                    runner, slot, rx, ry,
                    deadband=16.0,
                    sprint_dist=(120.0 if urgent_def else 0.0),
                    min_stam=0.42,
                )

    def _decide_set_piece(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        brain: _MatchBrain,
        offside_line: float,
    ) -> None:
        kind = state.set_piece_kind
        sx, sy = state.set_piece_spot_x, state.set_piece_spot_y
        pw, ph = cfg.pitch_half_width, cfg.pitch_half_height
        exempt = state.is_offside_exempt_restart

        if not state.is_our_set_piece:
            _assign_gk_arc(runner)
            for p in state.my_players[1:]:
                rx, ry = _route_one_anchor(p.slot, sx, sy, False, cfg)
                _assign_barrier_hold(runner, p.slot, rx, ry, deadband=18.0)
            return

        # Our Goal Kick (slot 0 GK)
        if kind == sdk.SET_PIECE_GOAL_KICK:
            tx, ty, tier, sc, _ = _choose_route_one_pass(
                state.my_players[0], state, cfg, offside_line, exempt_offside=True,
                allow_backward=False, min_gain_x=220.0,
            )
            if sc < -1e6:
                # Launch long diagonally toward Target Man / wide channel
                tx = -120.0
                ty = -320.0 if sy <= 0.0 else 320.0
            elapsed = state.tick - brain.sp_start_tick
            align = 0.78 if elapsed > 110 else 0.90
            sk0 = runner.active[0]
            if isinstance(sk0, sdk.GoalKickSkill):
                sk0.target_x = tx
                sk0.target_y = ty
                sk0.kick_tier = sdk.KICK_TIER_POWER
                sk0.align_dot = align
            else:
                runner.set_skill(
                    0,
                    sdk.GoalKickSkill(
                        tx, ty, kick_tier=sdk.KICK_TIER_POWER,
                        wait_ticks=10, stage_dist=27.5, align_dot=align, sprint=False,
                    ),
                )
            # Push Target Man, Poacher & Wingers upfield (offside-exempt!)
            for p in state.my_players[1:]:
                if p.slot == 9:
                    rx, ry = -80.0, -90.0 if sy <= 0.0 else 90.0
                elif p.slot == 10:
                    rx, ry = 180.0, 120.0 if sy <= 0.0 else -120.0
                elif p.slot == 8:
                    rx, ry = -160.0, -390.0
                elif p.slot == 7:
                    rx, ry = -160.0, 390.0
                elif p.slot in (5, 6):
                    rx, ry = -380.0, -135.0 if p.slot == 5 else 135.0
                else:
                    rx, ry = _route_one_anchor(p.slot, -760.0, sy, True, cfg)
                _assign_hold(runner, p.slot, rx, ry, deadband=16.0)
            return

        # Outfield set pieces (Throw-In, Corner Kick, Offside Free Kick)
        _assign_gk_arc(runner)
        elapsed = state.tick - brain.sp_start_tick
        cur = brain.sp_taker_slot
        if cur <= 0:
            taker_slot = _pick_unobstructed_taker(state, sx, sy)
            brain.sp_taker_slot = taker_slot
            tp = state.my_players[taker_slot]
            brain.sp_best_dist = _HYPOT(tp.x - sx, tp.y - sy)
            brain.sp_stall_ticks = 0
        else:
            cp = state.my_players[cur]
            cd = _HYPOT(cp.x - sx, cp.y - sy)
            if cd < brain.sp_best_dist - 1.2:
                brain.sp_best_dist = cd
                brain.sp_stall_ticks = 0
            else:
                brain.sp_stall_ticks += 1
            # Switch taker if stalled against barrier and another player is closer or already on the apron
            if brain.sp_stall_ticks > 45 and cd > 120.0:
                best_alt = cur
                best_alt_sc = 1e9
                side_tmp = 1.0 if sy >= 0.0 else -1.0
                for alt in state.my_players[1:]:
                    if alt.slot == cur:
                        continue
                    ad = _HYPOT(alt.x - sx, alt.y - sy)
                    aclr = sdk.lane_min_clearance(alt.x, alt.y, sx, sy, state.opp_players, radius=24.0, pad=25.0)
                    asc = ad - (180.0 if (alt.y * side_tmp) >= ph + 10.0 else 0.0) - (120.0 if aclr >= 4.0 else 0.0)
                    if asc < best_alt_sc:
                        best_alt_sc = asc
                        best_alt = alt.slot
                if best_alt != cur and best_alt_sc < cd - 35.0:
                    brain.sp_taker_slot = best_alt
                    np = state.my_players[best_alt]
                    brain.sp_best_dist = _HYPOT(np.x - sx, np.y - sy)
                    brain.sp_stall_ticks = 0
            taker_slot = brain.sp_taker_slot

        taker = state.my_players[taker_slot]
        align = 0.68 if elapsed > 110 else 0.85
        # Strictly outside 165u barrier + 2*player_radius (195u) so detour never hits the opponent wall!
        barrier_r = cfg.set_piece_barrier_radius + sdk.PLAYER_RADIUS * 2.0 + 30.0  # ~210u

        if kind == sdk.SET_PIECE_CORNER_KICK:
            side = 1.0 if sy >= 0.0 else -1.0
            tx, ty, tier, sc, _ = _choose_route_one_pass(
                taker, state, cfg, offside_line, exempt_offside=True,
                allow_backward=True, min_gain_x=-300.0,
            )
            if sc < 45.0:
                tx, ty, tier = pw - 165.0, side * 140.0, sdk.KICK_TIER_STANDARD
            tx = min(tx, pw - 50.0)
            ty = _clamp(ty, -ph + 50.0, ph - 50.0)

            in_corner_quad = (taker.x >= pw + 5.0) and ((taker.y * side) >= ph + 5.0)
            clr_ball = sdk.lane_min_clearance(taker.x, taker.y, sx, sy, state.opp_players, radius=22.0, pad=20.0)
            if not in_corner_quad and (clr_ball < 2.0 or (taker.y * side) < ph + 24.0):
                if (taker.y * side) < ph + 28.0:
                    wp_x, wp_y = pw - 255.0, sy + side * 56.0
                    bits = sdk.steer_around_circle(
                        taker.x, taker.y, taker.vx, taker.vy, wp_x, wp_y, sx, sy,
                        avoid_radius=barrier_r, margin=14.0, sprint=(taker.stamina_ratio > 0.20),
                    )
                else:
                    wp_x, wp_y = pw + 48.0, sy + side * 56.0
                    bits = sdk.steer_around_circle(
                        taker.x, taker.y, taker.vx, taker.vy, wp_x, wp_y, sx, sy,
                        avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 14.0,
                        margin=10.0, sprint=(taker.stamina_ratio > 0.20),
                    )
                runner.set_raw(taker_slot, bits, 0)
            else:
                sk_t = runner.active[taker_slot]
                if isinstance(sk_t, sdk.CornerKickSkill):
                    sk_t.target_x = tx
                    sk_t.target_y = ty
                    sk_t.kick_tier = tier
                    sk_t.align_dot = align
                else:
                    runner.set_skill(
                        taker_slot,
                        sdk.CornerKickSkill(tx, ty, kick_tier=tier, curve=None, align_dot=align),
                    )
            # Corner targets: near-post outlet (5/6), central 6-yd (9), far post (10), Zone 14 second-ball
            corner_map = {
                1: (460.0, -250.0),
                2: (420.0, -90.0),
                3: (420.0, 90.0),
                4: (460.0, 250.0),
                5: (1015.0, -225.0) if sy < 0.0 else (885.0, -105.0),
                6: (1015.0, 225.0) if sy > 0.0 else (885.0, 105.0),
                8: (940.0, -280.0 if sy < 0.0 else -115.0),
                7: (940.0, 280.0 if sy > 0.0 else 115.0),
                9: (1045.0, -65.0 if sy < 0.0 else 65.0),
                10: (1085.0, 80.0 if sy < 0.0 else -80.0),
            }
            for p in state.my_players[1:]:
                if p.slot == taker_slot:
                    continue
                rx, ry = corner_map[p.slot]
                _assign_hold(runner, p.slot, rx, ry, deadband=15.0)
            return

        if kind == sdk.SET_PIECE_THROW_IN:
            def_third = sx < -300.0
            tx, ty, tier, sc, _ = _choose_route_one_pass(
                taker, state, cfg, offside_line, exempt_offside=True,
                allow_backward=not def_third,
                min_gain_x=(80.0 if def_third else -160.0),
            )
            if sc < -1e6:
                tx = _clamp(sx + 280.0, -pw + 120.0, pw - 120.0)
                ty = sy * 0.60
                tier = sdk.KICK_TIER_POWER if def_third else sdk.KICK_TIER_STANDARD

            side = 1.0 if sy >= 0.0 else -1.0
            on_apron = (taker.y * side) >= (ph + 24.0)
            clr_ball = sdk.lane_min_clearance(taker.x, taker.y, sx, sy, state.opp_players, radius=22.0, pad=20.0)
            if (not on_apron and (clr_ball < 2.0 or _HYPOT(taker.x - sx, taker.y - sy) > 95.0)) or (on_apron and abs(taker.x - sx) > 130.0 and clr_ball < 2.0):
                # Pick open side well outside the 165u barrier (sx ± 260) onto outer apron y = side*(ph+56)
                apron_y = sy + side * 56.0
                if on_apron and abs(taker.x - sx) > 130.0:
                    # Already on outer apron: glide along y = ±656 past any 165u barrier player toward sx ± 75
                    wp_x = sx + (75.0 if taker.x >= sx else -75.0)
                else:
                    cand_l = _clamp(sx - 260.0, -pw - 45.0, pw + 45.0)
                    cand_r = _clamp(sx + 260.0, -pw - 45.0, pw + 45.0)
                    clr_l = sdk.lane_min_clearance(cand_l, apron_y, sx, apron_y, state.opp_players, radius=22.0, pad=25.0)
                    clr_r = sdk.lane_min_clearance(cand_r, apron_y, sx, apron_y, state.opp_players, radius=22.0, pad=25.0)
                    min_l = min((_HYPOT(o.x - cand_l, o.y - apron_y) for o in state.opp_players), default=999.0)
                    min_r = min((_HYPOT(o.x - cand_r, o.y - apron_y) for o in state.opp_players), default=999.0)
                    if abs(cand_l - sx) < 140.0:
                        min_l -= 400.0
                    if abs(cand_r - sx) < 140.0:
                        min_r -= 400.0
                    sc_l = min_l + min(clr_l, 80.0) * 2.0 - 0.15 * _HYPOT(taker.x - cand_l, taker.y - apron_y)
                    sc_r = min_r + min(clr_r, 80.0) * 2.0 - 0.15 * _HYPOT(taker.x - cand_r, taker.y - apron_y)
                    wp_x = cand_r if sc_r >= sc_l else cand_l
                    if (elapsed // 90) % 2 == 1 and brain.sp_stall_ticks > 35:
                        wp_x = cand_l if wp_x == cand_r else cand_r
                bits = sdk.steer_around_circle(
                    taker.x, taker.y, taker.vx, taker.vy, wp_x, apron_y, sx, sy,
                    avoid_radius=barrier_r, margin=14.0, sprint=(taker.stamina_ratio > 0.20),
                )
                runner.set_raw(taker_slot, bits, 0)
            else:
                sk_t = runner.active[taker_slot]
                if isinstance(sk_t, sdk.ThrowInSkill):
                    sk_t.target_x = tx
                    sk_t.target_y = ty
                    sk_t.kick_tier = tier
                    sk_t.align_dot = align
                else:
                    runner.set_skill(
                        taker_slot,
                        sdk.ThrowInSkill(tx, ty, kick_tier=tier, align_dot=align),
                    )
            for p in state.my_players[1:]:
                if p.slot == taker_slot:
                    continue
                if p.slot == 9:
                    rx = _clamp(sx + 260.0, -250.0, pw - 130.0)
                    ry = _clamp(sy * 0.45, -240.0, 240.0)
                elif p.slot == 10:
                    rx = _clamp(sx + 390.0, -100.0, pw - 110.0)
                    ry = _clamp(sy * 0.25 + (-110.0 if sy > 0.0 else 110.0), -220.0, 220.0)
                elif p.slot in (7, 8):
                    rx = _clamp(sx + 220.0, -350.0, pw - 140.0)
                    ry = _clamp(sy * 0.65 + (140.0 if sy < 0.0 else -140.0), -ph + 90.0, ph - 90.0)
                else:
                    rx, ry = _route_one_anchor(p.slot, sx, sy, True, cfg)
                _assign_hold(runner, p.slot, rx, ry, deadband=16.0)
            return

        # SET_PIECE_OFFSIDE_FREE_KICK: launch direct Route One free kick forward
        tx, ty, tier, sc, _ = _choose_route_one_pass(
            taker, state, cfg, offside_line, exempt_offside=False,
            allow_backward=True, min_gain_x=60.0,
        )
        if sc < -1e6:
            tx = _clamp(sx + 380.0, -pw + 150.0, pw - 140.0)
            ty = _clamp(sy * 0.35, -ph + 140.0, ph - 140.0)
            tier = sdk.KICK_TIER_POWER
        sk_t = runner.active[taker_slot]
        if isinstance(sk_t, sdk.SetPieceApproachSkill):
            sk_t.target_x = tx
            sk_t.target_y = ty
            sk_t.kick_tier = tier
            sk_t.align_dot = align
        else:
            runner.set_skill(
                taker_slot,
                sdk.SetPieceApproachSkill(tx, ty, kick_tier=tier, align_dot=align),
            )
        for p in state.my_players[1:]:
            if p.slot == taker_slot:
                continue
            rx, ry = _route_one_anchor(p.slot, sx, sy, True, cfg)
            _assign_offside_run(runner, p.slot, rx, ry, margin=18.0, sprint=False)

    def _decide_primary(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        pred: sdk.BallPredictor | None,
        p1: sdk.PlayerView,
        in_possession: bool,
        opp_has_ctrl: bool,
        closest_opp_dist: float,
        opp_gk: sdk.PlayerView | None,
        opp_gk_x: float,
        offside_line: float,
        exempt: bool,
        t1: int,
        min_opp_tti: int,
        ix1: float,
        iy1: float,
        low_budget: bool,
    ) -> None:
        b = state.ball
        bx, by = b.x, b.y
        pw, ph, gh = cfg.pitch_half_width, cfg.pitch_half_height, cfg.goal_half_height
        slot = p1.slot

        if not in_possession and (opp_has_ctrl or (min_opp_tti + 2 < t1 and bx < 100.0)):
            if p1.x > ix1 - 8.0:
                # Ahead of predicted ball path: circle cleanly around ball to get goal-side
                gd = _HYPOT(-pw - bx, -by)
                gnx, gny = ((-pw - bx) / gd, -by / gd) if gd > 1e-4 else (-1.0, 0.0)
                blk_x = _clamp(ix1 + gnx * 24.0, -pw + 30.0, pw - 35.0)
                blk_y = _clamp(iy1 + gny * 24.0, -ph + 25.0, ph - 25.0)
                bits = sdk.steer_around_circle(
                    p1.x, p1.y, p1.vx, p1.vy, blk_x, blk_y, bx, by,
                    avoid_radius=sdk.PLAYER_RADIUS + sdk.BALL_RADIUS + 7.0,
                    margin=10.0, sprint=(p1.stamina_ratio > 0.20),
                )
                runner.set_raw(slot, bits, 0)
            elif _HYPOT(p1.x - bx, p1.y - by) > 78.0 and b.vx < -0.6:
                # Intercept moving dribbler/pass along predicted ball path (ix1, iy1), not behind its wake!
                gd = _HYPOT(-pw - ix1, -iy1)
                gnx, gny = ((-pw - ix1) / gd, -iy1 / gd) if gd > 1e-4 else (-1.0, 0.0)
                tx = _clamp(ix1 + gnx * 16.0, -pw + 30.0, pw - 35.0)
                ty = _clamp(iy1 + gny * 16.0, -ph + 25.0, ph - 25.0)
                bits = _STEER(
                    p1.x, p1.y, p1.vx, p1.vy, tx, ty,
                    tvx=b.vx * 0.85, tvy=b.vy * 0.85,
                    arrive_radius=1.5, sprint=(p1.stamina_ratio > 0.20),
                )
                runner.set_raw(slot, bits, 0)
            else:
                # Close goal-side jockey (offset=23.5 -> 23.5+4.0=27.5 <= 29.0 kick range, zero standoff!)
                _assign_jockey(
                    runner, slot, offset=23.5,
                    sprint=(p1.stamina_ratio > 0.18), min_stam=0.18,
                )
            return

        if _CAN_KICK(p1.x, p1.y, bx, by, kick_margin=cfg.kick_margin, kick_cooldown=p1.kick_cooldown):
            kdx, kdy = bx - p1.x, by - p1.y
            kd = _HYPOT(kdx, kdy)
            knx, kny = (kdx / kd, kdy / kd) if kd > 1e-4 else (1.0, 0.0)

            # 1. Direct Shot Check (`predict_outdoor_shot`) — punish high GKs or empty nets
            shot_min_x = 180.0 if opp_gk_x < (pw - 140.0) else (280.0 if opp_gk_x < (pw - 70.0) else 400.0)
            if bx > shot_min_x and pred is not None and not low_budget:
                shot_tier = sdk.KICK_TIER_POWER if p1.stamina_ratio > 0.24 else sdk.KICK_TIER_STANDARD
                if knx > 0.12:
                    found, crv, _, _ = _eval_route_one_shot(p1, state, cfg, pred, shot_tier, opp_gk)
                    if found:
                        runner.set_raw(slot, sdk.make_input(sdk.INPUT_KICK, shot_tier), crv)
                        return

                # Close/mid-range corner finish alignment whenever GK is off-center or lane is open
                if bx > 680.0 and abs(by) < 290.0 and closest_opp_dist > 34.0:
                    gk_y_ref = opp_gk.y if opp_gk is not None else 0.0
                    c_top, c_bot = -gh + 24.0, gh - 24.0
                    clr_t = sdk.lane_min_clearance(bx, by, pw, c_top, state.opp_players, radius=18.0, pad=16.0)
                    clr_b = sdk.lane_min_clearance(bx, by, pw, c_bot, state.opp_players, radius=18.0, pad=16.0)
                    if gk_y_ref > 16.0:
                        best_ty, best_clr = (c_top, clr_t) if clr_t >= 4.0 else (c_bot, clr_b)
                    elif gk_y_ref < -16.0:
                        best_ty, best_clr = (c_bot, clr_b) if clr_b >= 4.0 else (c_top, clr_t)
                    else:
                        best_ty, best_clr = (c_top, clr_t) if clr_t >= clr_b else (c_bot, clr_b)
                    if best_clr > 4.5:
                        dx_s, dy_s = pw - bx, best_ty - by
                        d_s = _HYPOT(dx_s, dy_s)
                        ax, ay = (dx_s / d_s, dy_s / d_s) if d_s > 1e-4 else (1.0, 0.0)
                        bits, ready = _aimed_kick_bits(
                            p1, bx, by, b.vx, b.vy, ax, ay,
                            sprint=False, stage_dist=18.0, align_thresh=0.78,
                        )
                        crv = 0
                        if ready:
                            bits |= sdk.make_input(sdk.INPUT_KICK, shot_tier)
                            crv = -85 if best_ty <= gk_y_ref else 85
                        runner.set_raw(slot, bits, crv)
                        return

            # 2. Route One Vertical Pass / Diagonal / Flick-On / Early Cross
            allow_back = bx > 100.0  # Defenders & CMs look strictly forward!
            min_gx = 55.0 if slot in (1, 2, 3, 4, 5, 6) else (-120.0 if bx > 500.0 else 40.0)
            tx, ty, ptier, pscore, pcurve = _choose_route_one_pass(
                p1, state, cfg, offside_line, exempt, allow_backward=allow_back, min_gain_x=min_gx,
            )
            ahead_opp_d = 999.0
            for o in state.opp_players:
                if o.x > bx - 15.0 and abs(o.y - by) < 115.0:
                    d_o = _HYPOT(o.x - bx, o.y - by)
                    if d_o < ahead_opp_d:
                        ahead_opp_d = d_o

            under_pressure = closest_opp_dist < 75.0
            open_ahead = ahead_opp_d > 110.0 and bx < 940.0 and abs(by) < ph - 90.0
            # Route One bias: launch quickly from back/midfield; in final third pass if blocked or crossing
            pass_thresh = 45.0 if slot in (1, 2, 3, 4) else (65.0 if bx < 350.0 else 110.0)
            should_pass = (
                (pscore > pass_thresh and (slot in (1, 2, 3, 4) or under_pressure or not open_ahead or tx > bx + 165.0))
                or (bx < -500.0 and pscore > 10.0)
                or (bx > 720.0 and abs(by) > 195.0 and tx > 850.0 and abs(ty) < 185.0 and pscore > 35.0)
                or (slot == 9 and bx > 150.0 and tx > bx + 70.0 and pscore > 65.0)
            )
            if should_pass:
                dx, dy = tx - bx, ty - by
                d = _HYPOT(dx, dy)
                ax, ay = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
                dot_now = knx * ax + kny * ay
                if dot_now >= 0.72 or (under_pressure and dot_now >= 0.45 and knx > 0.10):
                    runner.set_raw(slot, sdk.make_input(sdk.INPUT_KICK, ptier), pcurve)
                    return
                bits, ready = _aimed_kick_bits(
                    p1, bx, by, b.vx, b.vy, ax, ay,
                    sprint=False, stage_dist=18.5, align_thresh=0.74,
                )
                if ready:
                    bits |= sdk.make_input(sdk.INPUT_KICK, ptier)
                    runner.set_raw(slot, bits, pcurve)
                else:
                    runner.set_raw(slot, bits, 0)
                return

            # Only launch blind flank diagonal if actually under pressure in own half!
            if under_pressure and bx < -120.0:
                # Pick wide flank target (x = bx+560, y = -390 vs +390) with cleanest initial 300u clearance
                c_top_x = _clamp(bx + 560.0, -100.0, pw - 160.0)
                c_top_y = -390.0
                c_bot_y = 390.0
                clr_t = sdk.lane_min_clearance(bx, by, bx + (c_top_x - bx) * 0.55, by + (c_top_y - by) * 0.55, state.opp_players, radius=18.0, pad=24.0)
                clr_b = sdk.lane_min_clearance(bx, by, bx + (c_top_x - bx) * 0.55, by + (c_bot_y - by) * 0.55, state.opp_players, radius=18.0, pad=24.0)
                launch_y = c_top_y if clr_t >= clr_b else c_bot_y
                dx_l, dy_l = c_top_x - bx, launch_y - by
                dl = _HYPOT(dx_l, dy_l)
                alx, aly = (dx_l / dl, dy_l / dl) if dl > 1e-4 else (1.0, 0.0)
                dot_l = knx * alx + kny * aly
                if dot_l >= 0.45:
                    runner.set_raw(slot, sdk.KICK_BITS_POWER, 0)
                    return
                if not under_pressure:
                    bits_l, ready_l = _aimed_kick_bits(
                        p1, bx, by, b.vx, b.vy, alx, aly, sprint=False, stage_dist=18.5, align_thresh=0.72,
                    )
                    if ready_l:
                        bits_l |= sdk.KICK_BITS_POWER
                    runner.set_raw(slot, bits_l, 0)
                    return
                would_hit_own_goal = kdx < -0.1 and abs(by + (kdy / kdx) * (-pw - bx)) < (gh + 75.0)
                if not would_hit_own_goal and knx > 0.05:
                    runner.set_raw(slot, sdk.KICK_BITS_POWER, 0)
                    return

            # 3. Direct Drive / Cut-Inside Carry (cut inside aggressively at x > 800, sprint in open space!)
            if bx > 800.0 and abs(by) > 195.0:
                cx, cy = _clamp(bx + 40.0, 920.0, pw - 165.0), _clamp(by * 0.25, -70.0, 70.0)
            elif bx > 830.0:
                cx, cy = pw, _clamp(by * 0.30, -85.0, 85.0)
            else:
                cx, cy = min(pw - 110.0, bx + 160.0), _clamp(by, -ph + 120.0, ph - 120.0)
            dx, dy = cx - bx, cy - by
            d = _HYPOT(dx, dy)
            ax, ay = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
            dot_c = knx * ax + kny * ay
            sprint_carry = (
                slot in (5, 6, 7, 8, 9, 10)
                and p1.stamina_ratio > 0.36
                and ahead_opp_d > 75.0
                and bx > -120.0
            )
            if b.speed < 4.2 and dot_c > 0.65:
                bits = _STEER(
                    p1.x, p1.y, p1.vx, p1.vy, bx + b.vx * 2.0, by + b.vy * 2.0,
                    tvx=b.vx, tvy=b.vy, sprint=sprint_carry,
                ) | sdk.KICK_BITS_SOFT
                runner.set_raw(slot, bits, 0)
            elif dot_c > 0.30:
                bits = _STEER(
                    p1.x, p1.y, p1.vx, p1.vy,
                    bx - ax * 12.0 + b.vx * 2.0, by - ay * 12.0 + b.vy * 2.0,
                    tvx=b.vx * 0.5, tvy=b.vy * 0.5, sprint=sprint_carry,
                )
                runner.set_raw(slot, bits, 0)
            else:
                bits, _ = _aimed_kick_bits(p1, bx, by, b.vx, b.vy, ax, ay, sprint=False, stage_dist=17.5)
                runner.set_raw(slot, bits, 0)
            return

        # Approaching ball to win/dribble
        if bx > 680.0 and abs(by) < 280.0:
            gk_y_ref = opp_gk.y if opp_gk is not None else 0.0
            gx, gy = pw, (-105.0 if gk_y_ref >= 0.0 else 105.0)
        elif bx > 870.0 and abs(by) > 210.0:
            gx, gy = pw - 165.0, _clamp(by * 0.20, -60.0, 60.0)
        else:
            gx, gy = min(pw - 95.0, ix1 + 190.0), _clamp(iy1, -ph + 120.0, ph - 120.0)

        dx, dy = gx - ix1, gy - iy1
        d = _HYPOT(dx, dy)
        ax, ay = (dx / d, dy / d) if d > 1e-4 else (1.0, 0.0)
        dist_ball = _HYPOT(p1.x - bx, p1.y - by)
        need_sprint = (
            p1.stamina_ratio > 0.28
            and dist_ball > 42.0
            and (
                (abs(t1 - min_opp_tti) <= 6 and min_opp_tti < 42)
                or (bx > 150.0 and (slot in (10, 7, 8) or b.vx > 1.8))
                or (not in_possession and bx < -280.0 and p1.stamina_ratio > 0.36)
            )
        )
        if dist_ball < 65.0:
            bits, _ = _aimed_kick_bits(p1, bx, by, b.vx, b.vy, ax, ay, sprint=need_sprint, stage_dist=18.0)
        else:
            bits = _STEER(
                p1.x, p1.y, p1.vx, p1.vy,
                ix1 - ax * 16.0, iy1 - ay * 16.0,
                tvx=b.vx * 0.5, tvy=b.vy * 0.5,
                arrive_radius=2.0, sprint=need_sprint,
            )
        runner.set_raw(slot, bits, 0)

    @staticmethod
    def _fast_dist_rank(state: sdk.CanonicalState, skip_slots: list[int]) -> tuple[int, int, float, float, int, int]:
        bx, by = state.ball.x, state.ball.y
        b1, b1_d = -1, 1e12
        b2, b2_d = -1, 1e12
        for p in state.my_players:
            if p.slot == 0 or p.slot in skip_slots:
                continue
            d2 = (p.x - bx) ** 2 + (p.y - by) ** 2
            if d2 < b1_d:
                b2_d, b2 = b1_d, b1
                b1_d, b1 = d2, p.slot
            elif d2 < b2_d:
                b2_d, b2 = d2, p.slot
        t1 = int(_SQRT(b1_d) * 0.33) if b1 > 0 else 999
        t2 = int(_SQRT(b2_d) * 0.33) if b2 > 0 else 999
        return b1, t1, bx, by, b2, t2

    @staticmethod
    def _fast_opp_tti(state: sdk.CanonicalState) -> int:
        bx, by = state.ball.x, state.ball.y
        best_d2 = 1e12
        for o in state.opp_players:
            d2 = (o.x - bx) ** 2 + (o.y - by) ** 2
            if d2 < best_d2:
                best_d2 = d2
        return int(_SQRT(best_d2) * 0.33) if best_d2 < 1e11 else 999


if __name__ == "__main__":
    sdk.validate_roster(ROSTER, team_size=11)
    sdk.run_team_agent(RouteOneAgent())
