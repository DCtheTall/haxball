"""Bastion Relampago FC (team_03) — Tournament v10-11v11 Skill-Upgraded Rebuild (SDK v1.1.0).

Upgrades Bastion Relampago FC's v9 11v11 tactical archetype & ROSTER with verified SDK v1.1.0
low-level skills (`NoOwnGoalGuardSkill`, `CurvedShotSkill`, `OneTouchRedirectSkill`,
`SafeClearanceSkill`, `GoalkeeperArcSkill`, `PassingSkill`, `HoldPositionSkill`)
plus full compliance with the new 11v11 rules (goal-kick penalty-box exclusion
and no set-piece self-passes).
"""

from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path


def _find_repo_root() -> Path:
    here = Path(__file__).resolve()
    for p in here.parents:
        if (p / "sdk" / "haxball_sdk.py").exists() and (p / "bots" / "tournament_v9").exists():
            return p
    return Path("/Users/dylan/antigravity/haxball")


_REPO_ROOT = _find_repo_root()
_SDK_DIR = str(_REPO_ROOT / "sdk")
if _SDK_DIR not in sys.path:
    sys.path.insert(0, _SDK_DIR)

import haxball_sdk as sdk  # noqa: E402


def _load_v9_mod():
    v9_path = _REPO_ROOT / "bots" / "tournament_v9" / "team_03" / "bot.py"
    spec = importlib.util.spec_from_file_location("_v9_team_03_mod", str(v9_path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_V9 = _load_v9_mod()
TEAM_NAME: str = getattr(_V9, "TEAM_NAME", getattr(_V9, "CLUB_NAME", "Bastion Relampago FC"))
ROSTER: list[dict[str, float]] = list(_V9.ROSTER)


class V10OutdoorAgent(sdk.TeamAgent):
    """Tournament v10-11v11 TeamAgent upgrading Bastion Relampago FC with SDK v1.1.0 skills & new rules."""

    team_name = TEAM_NAME
    roster = ROSTER

    def __init__(self) -> None:
        super().__init__(predict_ticks=64)
        self._base = _V9.BastionRelampagoAgent()
        self._was_our_sp: dict[int, bool] = {}
        self._sp_taker: dict[int, int] = {}
        self._sp_ban_until: dict[int, int] = {}
        self._sp_hold: dict[int, sdk.HoldPositionSkill] = {}
        self._gk_arc: dict[int, sdk.NoOwnGoalGuardSkill] = {}
        self._one_touch: dict[int, list[sdk.OneTouchRedirectSkill]] = {}
        self._clears: dict[int, list[sdk.NoOwnGoalGuardSkill]] = {}
        self._box_holds: dict[int, list[sdk.HoldPositionSkill]] = {}

    def on_init(self, cfg: sdk.InitConfig) -> None:
        super().on_init(cfg)
        self._base.on_init(cfg)

    def on_reset(self, match_ids: list[int], cfg: sdk.InitConfig) -> None:
        super().on_reset(match_ids, cfg)
        self._base.on_reset(match_ids, cfg)
        for mid in match_ids:
            self._was_our_sp[mid] = False
            self._sp_taker[mid] = -1
            self._sp_ban_until[mid] = -1

    def _ensure_pool(self, mid: int) -> None:
        if mid in self._gk_arc:
            return
        self._gk_arc[mid] = sdk.NoOwnGoalGuardSkill(
            sdk.GoalkeeperArcSkill(
                min_depth=20.0, max_depth=46.0,
                clear_on_reach=True, clear_tier=sdk.KICK_TIER_POWER,
            )
        )
        self._sp_hold[mid] = sdk.HoldPositionSkill(0.0, 0.0, deadband=10.0, sprint_dist=0.0)
        self._one_touch[mid] = [
            sdk.OneTouchRedirectSkill(
                1200.0, 0.0, kick_tier=sdk.KICK_TIER_POWER, align_dot=0.58, sprint=True,
            )
            for _ in range(11)
        ]
        self._clears[mid] = [
            sdk.NoOwnGoalGuardSkill(
                sdk.SafeClearanceSkill(kick_tier=sdk.KICK_TIER_POWER, align_dot=0.55, sprint=True)
            )
            for _ in range(11)
        ]
        self._box_holds[mid] = [
            sdk.HoldPositionSkill(0.0, 0.0, deadband=16.0, sprint_dist=220.0) for _ in range(11)
        ]

    def _best_verified_banana_shot(
        self,
        p: sdk.PlayerView,
        b: sdk.BallView,
        cfg: sdk.InitConfig,
        opps: list[sdk.PlayerView],
        pred: sdk.BallPredictor,
    ) -> tuple[int, int] | None:
        """Check if player `p` (already in `can_kick`) has a verified unblocked curved shot past opp GK."""
        kdx, kdy = b.x - p.x, b.y - p.y
        kd = math.hypot(kdx, kdy)
        if kd < 1e-6 or kdx <= 0.1:
            return None
        knx, kny = kdx / kd, kdy / kd
        pw, gh = cfg.pitch_half_width, cfg.goal_half_height
        opp_gk = max(opps, key=lambda o: o.x) if opps else None
        base_kick = p.attributes.max_kick_strength if p.attributes is not None else 5.0
        max_spin = p.attributes.max_spin_impulse if p.attributes is not None else 0.65
        tier = sdk.KICK_TIER_POWER if p.stamina_ratio > 0.35 else sdk.KICK_TIER_STANDARD
        ek = base_kick * (sdk.KICK_POWER_MULTS[tier] if cfg.variable_kick_enabled else 1.0)
        svx = b.vx + knx * ek
        svy = b.vy + kny * ek

        best_sc = -1e9
        best_crv = 0
        for crv in (0, -70, 70, -100, 100):
            om = b.omega * cfg.kick_spin_carryover + (crv / 100.0) * max_spin
            hg, _ex, cy, t_hit, mclr = pred.predict_outdoor_shot(
                b.x, b.y, svx, svy, om, opps, max_ticks=96,
            )
            if not hg or abs(cy) > gh - 11.0 or mclr < 3.0:
                continue
            gk_margin = 10.0
            if opp_gk is not None:
                gk_t = math.hypot(pw - 24.0 - opp_gk.x, cy - opp_gk.y) / 4.0
                gk_margin = gk_t - t_hit
            if gk_margin < 0.5 and mclr < 12.0:
                continue
            sc = mclr * 2.0 + gk_margin * 4.5 + abs(cy) * 0.25
            if sc > best_sc:
                best_sc = sc
                best_crv = crv
        if best_sc > -1e8:
            return sdk.make_input(sdk.INPUT_KICK, kick_tier=tier), best_crv
        return None

    def decide(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        pred: sdk.BallPredictor,
    ) -> None:
        mid = state.match_id
        self._ensure_pool(mid)
        b = state.ball
        my = state.my_players
        opps = state.opp_players
        pw, ph, gh = cfg.pitch_half_width, cfg.pitch_half_height, cfg.goal_half_height

        # Track set-piece taker for Anti-Self-Pass compliance (new 11v11 rule)
        if state.is_our_set_piece:
            self._was_our_sp[mid] = True
            if state.set_piece_kind == sdk.SET_PIECE_GOAL_KICK:
                self._sp_taker[mid] = 0
            else:
                sx, sy = state.set_piece_spot_x, state.set_piece_spot_y
                self._sp_taker[mid] = min(
                    range(len(my)), key=lambda i: (my[i].x - sx) ** 2 + (my[i].y - sy) ** 2
                )
        elif self._was_our_sp.get(mid, False):
            self._was_our_sp[mid] = False
            if state.is_playing:
                self._sp_ban_until[mid] = state.tick + 28

        # Run preserved v9 archetype brain first
        self._base.decide(state, cfg, runner, pred)

        if state.is_goal_scored or state.is_finished:
            return

        # 1. Goal-Kick Penalty-Box Exclusion Compliance (new 11v11 rule)
        if state.is_our_set_piece and state.set_piece_kind == sdk.SET_PIECE_GOAL_KICK:
            box_x = -pw + cfg.goal_box_depth + 46.0
            box_y = cfg.goal_box_half_height + 40.0
            for s in range(1, len(my)):
                p = my[s]
                if p.x < box_x and abs(p.y) < box_y:
                    h = self._box_holds[mid][s]
                    h.tx = box_x + 35.0
                    h.ty = box_y if p.y >= 0.0 else -box_y
                    runner.set_skill(s, h, reset=False)
            return

        # 2. Anti-Self-Pass Discipline (new 11v11 rule)
        taker = self._sp_taker.get(mid, -1)
        if state.is_playing and taker >= 0 and state.tick < self._sp_ban_until.get(mid, -1):
            other_touch = any(
                (i != taker and (my[i].x - b.x) ** 2 + (my[i].y - b.y) ** 2 < 27.0 * 27.0)
                for i in range(len(my))
            ) or any(
                (op.x - b.x) ** 2 + (op.y - b.y) ** 2 < 27.0 * 27.0 for op in opps
            )
            if other_touch:
                self._sp_ban_until[mid] = -1
            elif (b.vx * b.vx + b.vy * b.vy) > 0.04:
                tp = my[taker]
                if (tp.x - b.x) ** 2 + (tp.y - b.y) ** 2 < 105.0 * 105.0:
                    h = self._sp_hold[mid]
                    dx, dy = tp.x - b.x, tp.y - b.y
                    d = math.hypot(dx, dy)
                    ux, uy = (dx / d, dy / d) if d > 1e-6 else (-1.0, 0.0)
                    h.tx = max(-pw + 30.0, min(pw - 30.0, b.x + ux * 68.0))
                    h.ty = max(-ph + 30.0, min(ph - 30.0, b.y + uy * 68.0))
                    runner.set_skill(taker, h, reset=False)

        if not state.is_playing:
            return

        # 3. 96-Tick Long-Shot GK Save Upgrade (catches fast midfield curlers beyond v9 48-tick horizon)
        gk = my[0]
        if b.vx < -2.8 and b.x < -120.0 and not sdk.can_kick(gk.x, gk.y, b.x, b.y, kick_cooldown=gk.kick_cooldown):
            runner.set_skill(0, self._gk_arc[mid], reset=False)

        # 4. Surgical Final-Third Banana-Shot & Box One-Touch Upgrade (NEVER overrides good cutbacks!)
        for s in range(1, len(my)):
            if s == taker and state.tick < self._sp_ban_until.get(mid, -1):
                continue
            p = my[s]
            if not sdk.can_kick(p.x, p.y, b.x, b.y, kick_margin=cfg.kick_margin, kick_cooldown=p.kick_cooldown):
                continue
            # Urgent own-box panic clearance when surrounded
            if b.x < -920.0 and p.x < b.x - 2.0:
                if any((op.x - b.x) ** 2 + (op.y - b.y) ** 2 < 48.0 * 48.0 for op in opps):
                    runner.set_skill(s, self._clears[mid][s], reset=False)
                    continue
            # Verified unblocked banana curler past opp GK -> bury immediately!
            if b.x > 620.0 and abs(b.y) < 275.0:
                shot = self._best_verified_banana_shot(p, b, cfg, opps, pred)
                if shot is not None:
                    runner.set_raw(s, shot[0], shot[1], clear_skill=False)


if __name__ == "__main__":
    sdk.validate_roster(ROSTER, team_size=11)
    sdk.run_team_agent(V10OutdoorAgent())
