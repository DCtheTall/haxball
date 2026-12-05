"""Comprehensive unit, latency, and live Rust IPC tests for `sdk/haxball_skills.py` (`v1.0.0`)."""

from __future__ import annotations

import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import time

SDK_DIR = Path(__file__).resolve().parent
REPO_ROOT = SDK_DIR.parent
sys.path.insert(0, str(SDK_DIR))

import haxball_sdk as sdk  # noqa: E402


def _make_raw_state(
    *,
    team_size: int = 5,
    phase: int = sdk.PHASE_PLAYING,
    ball: tuple[float, float, float, float, float] = (0.0, 0.0, 0.0, 0.0, 10.0),
    set_piece_kind: int = 0,
    set_piece_spot: list[float] | None = None,
    match_id: int = 0,
    tick: int = 100,
) -> dict:
    players = []
    for i in range(team_size):
        players.append({
            "id": i, "team": 0,
            "x": -400.0 + i * 70.0, "y": -100.0 + i * 40.0,
            "vx": 0.0, "vy": 0.0, "radius": 15.0,
            "isKicking": False, "kickCooldown": 0, "stamina": 0.9,
        })
    for i in range(team_size):
        players.append({
            "id": team_size + i, "team": 1,
            "x": 400.0 - i * 70.0, "y": 100.0 - i * 40.0,
            "vx": 0.0, "vy": 0.0, "radius": 15.0,
            "isKicking": False, "kickCooldown": 0, "stamina": 0.9,
        })
    raw = {
        "matchId": match_id,
        "tick": tick,
        "phase": phase,
        "scores": [1, 0],
        "ball": list(ball),
        "ballOmega": 0.15,
        "players": players,
    }
    if set_piece_kind:
        raw["setPieceKind"] = set_piece_kind
        raw["setPieceSpot"] = set_piece_spot or [ball[0], ball[1]]
    return raw


def test_skill_lifecycle_preemption_and_phase_reset() -> None:
    assert sdk.SDK_VERSION == "1.0.0"
    cfg = sdk.InitConfig({"team": 0, "teamSize": 5, "staminaEnabled": True})
    st = sdk.CanonicalState(_make_raw_state(team_size=5), cfg)
    runner = sdk.TeamSkillRunner(5)

    # Assign 3-tick HoldPositionSkill to slot 0 -> runs for 3 ticks then clears itself
    sk = sdk.HoldPositionSkill(-400.0, -100.0, duration_ticks=3)
    runner.set_skill(0, sk)
    assert runner.is_running(0) and runner.active_name(0) == "HoldPosition"
    for _ in range(2):
        runner.step_all(st, cfg)
        assert runner.is_running(0)
    runner.step_all(st, cfg)
    assert not runner.is_running(0) and sk.ticks == 3

    # Preemption and single-tick raw override
    runner.set_skill(1, sdk.MoveToPointSkill(500.0, 0.0))
    runner.set_raw(1, sdk.INPUT_RIGHT | sdk.INPUT_KICK, curve=40, clear_skill=False)
    ins, crvs = runner.step_all(st, cfg)
    assert ins[1] == (sdk.INPUT_RIGHT | sdk.INPUT_KICK) and crvs[1] == 40
    assert runner.is_running(1)  # skill preserved when clear_skill=False

    # Phase transition to GoalScored auto-clears all active skills
    runner.sync_phase(st)
    assert runner.is_running(1)
    st_goal = sdk.CanonicalState(_make_raw_state(team_size=5, phase=sdk.PHASE_GOAL_SCORED), cfg)
    assert runner.sync_phase(st_goal) is True
    assert not runner.is_running(1)


def test_builtin_motor_skills() -> None:
    cfg = sdk.InitConfig({
        "team": 0, "teamSize": 5, "staminaEnabled": True,
        "variableKickEnabled": True, "curveShotsEnabled": True, "soccerRulesEnabled": True,
        "pitchHalfWidth": 1200.0, "pitchHalfHeight": 600.0, "goalHalfHeight": 135.0,
    })
    pred = sdk.BallPredictor(cfg, max_ticks=32)

    # 1. MoveToPointSkill finishes immediately when already inside arrive_radius
    raw = _make_raw_state(team_size=5)
    st = sdk.CanonicalState(raw, cfg)
    p0 = st.my_players[0]
    mv_done = sdk.MoveToPointSkill(p0.x + 2.0, p0.y - 2.0, arrive_radius=10.0)
    bits, crv, status = mv_done.step(st, cfg, 0, pred)
    assert status == sdk.SkillStatus.DONE and bits == sdk.INPUT_NONE

    # 2. InterceptBallSkill kicks and completes when ball is within kick range
    raw_k = _make_raw_state(team_size=5, ball=(p0.x + 20.0, p0.y, 0.0, 0.0, 10.0))
    st_k = sdk.CanonicalState(raw_k, cfg)
    pred.predict(st_k.ball.x, st_k.ball.y, 0.0, 0.0, 0.0, ticks=16)
    inter = sdk.InterceptBallSkill(kick_on_reach=True, kick_tier=sdk.KICK_TIER_POWER, curve=-50)
    bits, crv, status = inter.step(st_k, cfg, 0, pred)
    assert status == sdk.SkillStatus.DONE
    assert (bits & sdk.INPUT_KICK) != 0 and crv == -50

    # 3. KickTowardSkill kicks immediately when aligned behind ball toward +X goal
    kt = sdk.KickTowardSkill(1200.0, p0.y, kick_tier=sdk.KICK_TIER_POWER, curve=75)
    bits, crv, status = kt.step(st_k, cfg, 0, pred)
    assert status == sdk.SkillStatus.DONE and (bits & sdk.INPUT_KICK) != 0 and crv == 75

    # 4. SetPieceApproachSkill fires inward when aligned behind corner spot
    raw_sp = _make_raw_state(
        team_size=5, phase=sdk.PHASE_SET_PIECE_RED,
        ball=(1200.0, 600.0, 0.0, 0.0, 10.0),
        set_piece_kind=sdk.SET_PIECE_CORNER_KICK, set_piece_spot=[1200.0, 600.0],
    )
    raw_sp["players"][0]["x"] = 1218.0
    raw_sp["players"][0]["y"] = 618.0
    st_sp = sdk.CanonicalState(raw_sp, cfg)
    sp_sk = sdk.SetPieceApproachSkill(1000.0, 0.0, kick_tier=sdk.KICK_TIER_STANDARD, curve=65)
    bits, crv, status = sp_sk.step(st_sp, cfg, 0, pred)
    assert status == sdk.SkillStatus.DONE and (bits & sdk.INPUT_KICK) != 0 and crv == 65


def test_extract_player_features_5v5_and_11v11_mirroring() -> None:
    # Same fixed dimension (56 floats for k=4) works seamlessly in BOTH 5v5 and 11v11!
    expected_dim = sdk.player_feature_dim(k_teammates=4, k_opponents=4)
    assert expected_dim == 56

    cfg5_red = sdk.InitConfig({"team": 0, "teamSize": 5})
    cfg5_blue = sdk.InitConfig({"team": 1, "teamSize": 5})
    cfg11 = sdk.InitConfig({
        "team": 0, "teamSize": 11, "pitchHalfWidth": 1200.0, "pitchHalfHeight": 600.0,
        "goalHalfHeight": 135.0, "soccerRulesEnabled": True,
    })

    st5_red = sdk.CanonicalState(_make_raw_state(team_size=5), cfg5_red)
    st5_blue = sdk.CanonicalState(_make_raw_state(team_size=5), cfg5_blue)
    st11 = sdk.CanonicalState(_make_raw_state(team_size=11), cfg11)

    f5_r = sdk.extract_player_features(st5_red, cfg5_red, 0)
    f5_b = sdk.extract_player_features(st5_blue, cfg5_blue, 0)
    f11 = sdk.extract_player_features(st11, cfg11, 5)

    assert len(f5_r) == expected_dim
    assert len(f5_b) == expected_dim
    assert len(f11) == expected_dim
    assert all(math.isfinite(v) for v in f5_r + f5_b + f11)
    # Canonical symmetry: Red slot 0 at (-400, -100) and Blue slot 0 at (+400, +100)
    # both map to canonical x == -400/750 in feature[0]!
    assert math.isclose(f5_r[0], f5_b[0], abs_tol=1e-5)


def test_rl_policy_skill_and_numpy_mlp_latency() -> None:
    in_dim = sdk.player_feature_dim(4, 4)
    policy = sdk.NumpyMLPPolicy.random_init(in_dim, hidden_dim=32, seed=42)

    cfg = sdk.InitConfig({
        "team": 0, "teamSize": 11, "batchSize": 10,
        "pitchHalfWidth": 1200.0, "pitchHalfHeight": 600.0, "goalHalfHeight": 135.0,
        "soccerRulesEnabled": True, "staminaEnabled": True, "curveShotsEnabled": True,
    })
    raw = _make_raw_state(team_size=11)
    states = [sdk.CanonicalState(raw, cfg) for _ in range(10)]
    runners = [sdk.TeamSkillRunner(11) for _ in range(10)]

    # Plug RLPolicySkill into slots 0 (GK) and 9 (ST), heuristic skills on remaining 9 slots
    for r in runners:
        r.set_skill(0, sdk.RLPolicySkill(policy, frame_skip=2, name="RL_GK"))
        r.set_skill(9, sdk.RLPolicySkill(policy, frame_skip=1, name="RL_Striker"))
        for slot in range(1, 11):
            if slot != 9:
                r.set_skill(slot, sdk.HoldPositionSkill(0.0, 0.0))

    # Verify done_fn early termination
    stop_calls = {"n": 0}
    def stop_after_2(state, cfg, slot, ticks):
        stop_calls["n"] += 1
        return ticks >= 1

    sk_done = sdk.RLPolicySkill(policy, done_fn=stop_after_2)
    _, _, st1 = sk_done.step(states[0], cfg, 0)
    sk_done.ticks += 1
    _, _, st2 = sk_done.step(states[0], cfg, 0)
    assert st1 == sdk.SkillStatus.RUNNING and st2 == sdk.SkillStatus.DONE

    # Latency benchmark: 10 parallel 11v11 matches (20 RL MLP forward passes + 90 heuristic skill steps/batch)
    t0 = time.perf_counter()
    iters = 50
    for _ in range(iters):
        for s, r in zip(states, runners):
            s.update_from_raw(raw, cfg)
            ins, crvs = r.step_all(s, cfg)
            assert len(ins) == 11 and len(crvs) == 11
    ms_per_batch = (time.perf_counter() - t0) * 1000.0 / iters
    assert ms_per_batch < 8.0, f"11v11 batch-10 hybrid RL+Skill latency too high: {ms_per_batch:.2f} ms"


def test_action_adapters_raw_and_skill_option() -> None:
    cfg = sdk.InitConfig({
        "team": 0, "teamSize": 5, "staminaEnabled": True,
        "variableKickEnabled": True, "curveShotsEnabled": True,
    })
    st = sdk.CanonicalState(_make_raw_state(team_size=5), cfg)
    pred = sdk.BallPredictor(cfg, max_ticks=32)
    pred.predict(0.0, 0.0, 0.0, 0.0, 0.0, ticks=16)

    raw_ad = sdk.RawActionAdapter(frame_skip=1)
    bits, crv = raw_ad.decode_player(0, 0, [4.0, 1.0, 4.0, -0.5], st, cfg)
    assert (bits & sdk.INPUT_RIGHT) != 0 and (bits & sdk.INPUT_SPRINT) != 0
    assert (bits & sdk.INPUT_KICK) != 0 and crv == -50

    opt_ad = sdk.SkillOptionAdapter(frame_skip=4)
    opt_ad.reset(num_matches=2, team_size=5)
    for skill_id in range(sdk.SkillOptionAdapter.NUM_SKILLS):
        for sub in range(4):
            b, c = opt_ad.decode_player(0, 0, [float(skill_id), 0.5, -0.25, 0.6], st, cfg, substep=sub, pred=pred)
            assert 0 <= b <= 255 and -100 <= c <= 100


def test_live_rust_ipc_hybrid_rl_team_agent_5v5_and_11v11() -> None:
    """End-to-end live Rust `haxball-cli ipc-match` test with a hybrid RL + Heuristic `TeamAgent`."""
    cli = REPO_ROOT / "target/release/haxball-cli"
    if not cli.exists():
        cli = REPO_ROOT / "target/debug/haxball-cli"
    if not cli.exists():
        return

    bot_src = f"""import sys
sys.path.insert(0, {str(SDK_DIR)!r})
import haxball_sdk as sdk

class HybridRLSkillAgent(sdk.TeamAgent):
    team_name = "HybridRLTestFC"

    def __init__(self):
        super().__init__(predict_ticks=32)
        self.gk_rl_policy = sdk.NumpyMLPPolicy.random_init(sdk.player_feature_dim(4, 4), hidden_dim=16, seed=7)

    def decide(self, state, cfg, runner, pred):
        # Slot 0 GK delegates shot-stopping/positioning to an RLPolicySkill!
        if not runner.is_running(0):
            runner.set_skill(0, sdk.RLPolicySkill(self.gk_rl_policy, frame_skip=2, name="RL_GK"))

        # Closest outfield player intercepts ball; others hold simple zonal anchors
        best_slot = 1
        best_d = 1e18
        for p in state.my_players[1:]:
            d = (p.x - state.ball.x) ** 2 + (p.y - state.ball.y) ** 2
            if d < best_d:
                best_d = d
                best_slot = p.slot

        if state.is_our_set_piece:
            taker = 0 if state.set_piece_kicker_slot == 0 else best_slot
            if runner.active_name(taker) != "SetPieceApproach":
                runner.set_skill(taker, sdk.SetPieceApproachSkill(0.0, 0.0))
            return

        for p in state.my_players[1:]:
            if p.slot == best_slot:
                if runner.active_name(p.slot) != "InterceptBall":
                    runner.set_skill(p.slot, sdk.InterceptBallSkill(kick_on_reach=True, max_ticks=30))
            elif not runner.is_running(p.slot):
                runner.set_skill(p.slot, sdk.HoldPositionSkill(-cfg.pitch_half_width * 0.3, p.y * 0.5, duration_ticks=30))

if __name__ == "__main__":
    sdk.run_team_agent(HybridRLSkillAgent())
"""

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        bot_path = tmp_path / "hybrid_bot.py"
        bot_path.write_text(bot_src, encoding="utf-8")

        for label, preset, team_size, extra in [
            ("5v5", "huge", 5, []),
            ("11v11", "soccer", 11, ["--soccer-rules"]),
        ]:
            out_dir = tmp_path / label
            stats_path = tmp_path / f"{label}_stats.json"
            cmd = [
                str(cli), "ipc-match",
                "--red-cmd", f"{sys.executable} {bot_path}",
                "--blue-cmd", f"{cli} bot-stdio --bot goalie",
                "--preset", preset, "--team-size", str(team_size),
                "--matches", "2", "--batch-size", "2",
                "--seed", "4242", "--max-ticks", "600",
                "--timeout-ms", "16",
                "--stamina", "--variable-kick", "--curve-shots",
                "--out-dir", str(out_dir), "--save-replays", "all",
                "--stats-out", str(stats_path),
                *extra,
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            stats = json.loads(stats_path.read_text(encoding="utf-8"))
            red_faults = stats.get("redFaults", sum(m.get("redFaults", 0) for m in stats.get("matches", [])))
            assert red_faults == 0, f"{label} HybridRLSkillAgent had faults: {stats}"
            for rp in out_dir.glob("*.replay.json"):
                subprocess.run([str(cli), "verify", "--replay", str(rp)], check=True, stdout=subprocess.PIPE)
