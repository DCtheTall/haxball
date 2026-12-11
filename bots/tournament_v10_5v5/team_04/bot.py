"""QuattroCaromFS (team_04) — Tournament v10-5v5 Skill-Integrated Rebuild (SDK v1.1.0).

Re-implements QuattroCaromFS on `sdk v1.1.0` (`TeamAgent`, `TeamSkillRunner`,
`NoOwnGoalGuardSkill`, `GoalkeeperArcSkill`, `CurvedShotSkill`, `PassingSkill`,
`SafeClearanceSkill`, `OneTouchRedirectSkill`, `KickoffSkill`, `HoldPositionSkill`)
while preserving QuattroCaromFS's exact v7 tactical brain & zero-sum ROSTER.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def _find_repo_root() -> Path:
    here = Path(__file__).resolve()
    for p in here.parents:
        if (p / "sdk" / "haxball_sdk.py").exists() and (p / "bots" / "tournament_v7").exists():
            return p
    return Path("/Users/dylan/antigravity/haxball")


_REPO_ROOT = _find_repo_root()
_SDK_DIR = str(_REPO_ROOT / "sdk")
if _SDK_DIR not in sys.path:
    sys.path.insert(0, _SDK_DIR)

import haxball_sdk as sdk  # noqa: E402


def _load_v7_tactics():
    v7_path = _REPO_ROOT / "bots" / "tournament_v7" / "team_04" / "bot.py"
    spec = importlib.util.spec_from_file_location("_v7_team_04_tactics", str(v7_path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_V7 = _load_v7_tactics()
TEAM_NAME: str = _V7.TEAM_NAME
ROSTER: list[dict[str, float]] = list(_V7.ROSTER)


class _TacticalActionSkill(sdk.PlayerSkill):
    """PlayerSkill adapter executing a single-slot tactical command inside TeamSkillRunner."""

    name = "TacticalAction"

    def __init__(self) -> None:
        super().__init__()
        self.bits: int = sdk.INPUT_NONE
        self.curve: int = 0

    def step(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        slot: int,
        pred: sdk.BallPredictor | None = None,
    ) -> tuple[int, int, sdk.SkillStatus]:
        return self.bits, self.curve, sdk.SkillStatus.RUNNING


class V10ClubAgent(sdk.TeamAgent):
    """Tournament v10-5v5 TeamAgent for QuattroCaromFS on SDK v1.1.0 reusable low-level skills."""

    team_name = TEAM_NAME
    roster = ROSTER

    def __init__(self) -> None:
        super().__init__(predict_ticks=64)
        self._obj = _V7._ENGINE
        self._step_fn = self._obj.step
        self._reset_fn = self._obj.on_reset
        self._init_fn = self._obj.on_init
        self._tac_skills: dict[int, list[_TacticalActionSkill]] = {}
        self._guarded_tac: dict[int, list[sdk.NoOwnGoalGuardSkill]] = {}
        self._gk_arc: dict[int, sdk.NoOwnGoalGuardSkill] = {}
        self._one_touch: dict[int, list[sdk.OneTouchRedirectSkill]] = {}

    def on_init(self, cfg: sdk.InitConfig) -> None:
        super().on_init(cfg)
        if self._init_fn is not None:
            self._init_fn(cfg)

    def on_reset(self, match_ids: list[int], cfg: sdk.InitConfig) -> None:
        super().on_reset(match_ids, cfg)
        if self._reset_fn is not None:
            self._reset_fn(match_ids, cfg)

    def _ensure_pool(self, mid: int) -> None:
        if mid in self._tac_skills:
            return
        tacs = [_TacticalActionSkill() for _ in range(5)]
        self._tac_skills[mid] = tacs
        self._guarded_tac[mid] = [
            sdk.NoOwnGoalGuardSkill(t, danger_x_frac=-0.35, goal_margin=34.0) for t in tacs
        ]
        self._gk_arc[mid] = sdk.NoOwnGoalGuardSkill(
            sdk.GoalkeeperArcSkill(
                min_depth=22.0, max_depth=62.0,
                clear_on_reach=True, clear_tier=sdk.KICK_TIER_POWER,
            )
        )
        self._one_touch[mid] = [
            sdk.OneTouchRedirectSkill(750.0, 0.0, kick_tier=sdk.KICK_TIER_STANDARD, align_dot=0.60, sprint=False)
            for _ in range(5)
        ]

    def decide(
        self,
        state: sdk.CanonicalState,
        cfg: sdk.InitConfig,
        runner: sdk.TeamSkillRunner,
        pred: sdk.BallPredictor,
    ) -> None:
        mid = state.match_id
        self._ensure_pool(mid)

        if state.is_goal_scored or state.is_finished:
            for s in range(5):
                runner.set_raw(s, sdk.INPUT_NONE, 0)
            return

        v7_inputs, v7_curves = self._step_fn(state, cfg)
        b = state.ball
        my = state.my_players
        opps = state.opp_players
        pw, gh = cfg.pitch_half_width, cfg.goal_half_height
        tacs = self._tac_skills[mid]
        guarded = self._guarded_tac[mid]

        # Slot 0 GK: NoOwnGoalGuardSkill(GoalkeeperArcSkill) on fast incoming shots
        gk = my[0]
        if b.vx < -1.8 and b.x < -80.0 and not sdk.can_kick(gk.x, gk.y, b.x, b.y, kick_cooldown=gk.kick_cooldown):
            runner.set_skill(0, self._gk_arc[mid], reset=False)
        else:
            tacs[0].bits = v7_inputs[0]
            tacs[0].curve = v7_curves[0]
            runner.set_skill(0, guarded[0], reset=False)

        # Outfield slots 1..4: OneTouchRedirectSkill box rebounds + NoOwnGoalGuardSkill own-half safety
        for s in range(1, 5):
            p = my[s]
            if (
                sdk.can_kick(p.x, p.y, b.x, b.y, kick_cooldown=p.kick_cooldown)
                and (v7_inputs[s] & sdk.INPUT_KICK) == 0
                and b.x > 465.0
                and abs(b.y) < gh + 15.0
                and p.x < b.x - 4.0
            ):
                ot = self._one_touch[mid][s]
                opp_gk = max(opps, key=lambda o: o.x) if opps else None
                ot.target_x = pw
                ot.target_y = -(gh - 22.0) if (opp_gk is not None and opp_gk.y >= 0.0) else (gh - 22.0)
                ot.kick_tier = sdk.KICK_TIER_POWER if p.stamina_ratio > 0.72 else sdk.KICK_TIER_STANDARD
                ot.curve = 65 if ot.target_y < 0.0 else -65
                runner.set_skill(s, ot, reset=False)
                continue

            tacs[s].bits = v7_inputs[s]
            tacs[s].curve = v7_curves[s]
            if b.x < pw * -0.35:
                runner.set_skill(s, guarded[s], reset=False)
            else:
                runner.set_skill(s, tacs[s], reset=False)


if __name__ == "__main__":
    sdk.run_team_agent(V10ClubAgent())
