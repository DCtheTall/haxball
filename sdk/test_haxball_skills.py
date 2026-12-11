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
    assert sdk.SDK_VERSION == "1.1.0"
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


# ---------------------------------------------------------------------------
# Individual physics-verified tests for all 7 specialized 11v11 soccer skills
# ---------------------------------------------------------------------------


def _step_player_kinematics(p_dict: dict, bits: int, *, pw: float = 1200.0, ph: float = 600.0) -> None:
    """Exact 1-tick HaxBall Stage-1 player kinematics (apron bounds ±1280 × ±680)."""
    ax = (1.0 if (bits & sdk.INPUT_RIGHT) else 0.0) - (1.0 if (bits & sdk.INPUT_LEFT) else 0.0)
    ay = (1.0 if (bits & sdk.INPUT_DOWN) else 0.0) - (1.0 if (bits & sdk.INPUT_UP) else 0.0)
    if ax != 0.0 and ay != 0.0:
        ax *= sdk.INV_SQRT_2
        ay *= sdk.INV_SQRT_2
    acc = sdk.PLAYER_ACCEL * (sdk.SPRINT_ACCEL_MULT if (bits & sdk.INPUT_SPRINT) else 1.0)
    vx = (p_dict["vx"] + ax * acc) * sdk.PLAYER_DAMPING
    vy = (p_dict["vy"] + ay * acc) * sdk.PLAYER_DAMPING
    x = max(-(pw + 65.0), min(pw + 65.0, p_dict["x"] + vx))
    y = max(-(ph + 65.0), min(ph + 65.0, p_dict["y"] + vy))
    p_dict["x"], p_dict["y"], p_dict["vx"], p_dict["vy"] = x, y, vx, vy


def test_throw_in_skill_no_accidental_bump_and_strictly_inward() -> None:
    """Individually verify ThrowInSkill from awkward inside-pitch starts on both sidelines."""
    cfg = sdk.InitConfig({
        "team": 0, "teamSize": 11, "pitchHalfWidth": 1200.0, "pitchHalfHeight": 600.0,
        "goalHalfHeight": 135.0, "soccerRulesEnabled": True, "staminaEnabled": True,
        "variableKickEnabled": True, "curveShotsEnabled": True,
    })

    # Test both bottom (+600) and top (-600) sidelines, including near-corner throw-in
    cases = [
        (300.0, 600.0, 300.0, 500.0, 500.0, 420.0),    # bottom sideline, starting directly inside
        (-200.0, -600.0, -195.0, -510.0, 100.0, -350.0),  # top sideline, starting directly inside
        (-1140.0, 600.0, -1120.0, 510.0, -1190.0, 595.0), # near own corner, bad aim clamped inward
    ]
    for sx, sy, start_x, start_y, aim_x, aim_y in cases:
        raw = _make_raw_state(
            team_size=11, phase=sdk.PHASE_SET_PIECE_RED,
            ball=(sx, sy, 0.0, 0.0, 10.0),
            set_piece_kind=sdk.SET_PIECE_THROW_IN, set_piece_spot=[sx, sy],
        )
        raw["players"][1]["x"], raw["players"][1]["y"] = start_x, start_y
        st = sdk.CanonicalState(raw, cfg)
        sk = sdk.ThrowInSkill(aim_x, aim_y, kick_tier=sdk.KICK_TIER_STANDARD)

        kicked = False
        side = 1.0 if sy >= 0.0 else -1.0
        for _ in range(200):
            st.update_from_raw(raw, cfg)
            p = st.my_players[1]
            # Never accidentally touch/bump the ball before kicking!
            dist = math.hypot(p.x - sx, p.y - sy)
            assert dist > sdk.PLAYER_RADIUS + sdk.BALL_RADIUS - 0.5, (
                f"ThrowInSkill accidentally bumped ball at ({p.x:.1f},{p.y:.1f}) dist={dist:.2f}"
            )
            bits, crv, status = sk.step(st, cfg, 1)
            sk.ticks += 1
            if bits & sdk.INPUT_KICK:
                assert status == sdk.SkillStatus.DONE
                nvx, nvy, _, _ = sdk.compute_kick_velocity(p.x, p.y, sx, sy, 0.0, 0.0, tier=sdk.KICK_TIER_STANDARD)
                # Ball MUST travel strictly inward into the pitch!
                assert (-nvy * side) > 1.5, f"Throw-in kick not inward: ({nvx:.2f},{nvy:.2f}) at sy={sy}"
                if sx < -1080.0:
                    assert nvx > 0.5, f"Near-corner throw-in kicked toward own endline: vx={nvx:.2f}"
                kicked = True
                break
            _step_player_kinematics(raw["players"][1], bits)
        assert kicked, f"ThrowInSkill failed to kick within 200 ticks for ({sx},{sy})"


def test_corner_kick_skill_no_corner_bump_and_inswinging_inward() -> None:
    """Individually verify CornerKickSkill from both corners starting inside the pitch."""
    cfg = sdk.InitConfig({
        "team": 0, "teamSize": 11, "pitchHalfWidth": 1200.0, "pitchHalfHeight": 600.0,
        "goalHalfHeight": 135.0, "soccerRulesEnabled": True, "staminaEnabled": True,
        "variableKickEnabled": True, "curveShotsEnabled": True,
    })

    for sy, start_x, start_y in [(600.0, 1100.0, 520.0), (-600.0, 1110.0, -510.0)]:
        sx = 1200.0
        side = 1.0 if sy >= 0.0 else -1.0
        raw = _make_raw_state(
            team_size=11, phase=sdk.PHASE_SET_PIECE_RED,
            ball=(sx, sy, 0.0, 0.0, 10.0),
            set_piece_kind=sdk.SET_PIECE_CORNER_KICK, set_piece_spot=[sx, sy],
        )
        raw["players"][8]["x"], raw["players"][8]["y"] = start_x, start_y
        st = sdk.CanonicalState(raw, cfg)
        sk = sdk.CornerKickSkill(1020.0, 0.0, kick_tier=sdk.KICK_TIER_POWER, curve=None)

        kicked = False
        for _ in range(220):
            st.update_from_raw(raw, cfg)
            p = st.my_players[8]
            dist = math.hypot(p.x - sx, p.y - sy)
            assert dist > sdk.PLAYER_RADIUS + sdk.BALL_RADIUS - 0.5, (
                f"CornerKickSkill bumped corner ball at ({p.x:.1f},{p.y:.1f}) dist={dist:.2f}"
            )
            bits, crv, status = sk.step(st, cfg, 8)
            sk.ticks += 1
            if bits & sdk.INPUT_KICK:
                assert status == sdk.SkillStatus.DONE
                # Must be strictly inside outer corner quadrant when kicking
                assert p.x >= 1205.0 and (p.y * side) >= 605.0
                # Auto in-swinging curve sign check
                assert crv == (65 if side > 0.0 else -65)
                nvx, nvy, _, _ = sdk.compute_kick_velocity(p.x, p.y, sx, sy, 0.0, 0.0, tier=sdk.KICK_TIER_POWER)
                assert nvx < -2.0 and (-nvy * side) > 2.0, f"Corner not strictly inward: ({nvx:.2f},{nvy:.2f})"
                kicked = True
                break
            _step_player_kinematics(raw["players"][8], bits)
        assert kicked, f"CornerKickSkill failed to kick within 220 ticks for sy={sy}"


def test_goal_kick_skill_safety_ring_and_forward_delivery() -> None:
    """Individually verify GoalKickSkill orbits cleanly without grazing and kicks strictly forward."""
    cfg = sdk.InitConfig({
        "team": 0, "teamSize": 11, "pitchHalfWidth": 1200.0, "pitchHalfHeight": 600.0,
        "goalHalfHeight": 135.0, "soccerRulesEnabled": True, "staminaEnabled": True,
        "variableKickEnabled": True, "curveShotsEnabled": True,
    })
    sx, sy = -1090.0, 190.0
    raw = _make_raw_state(
        team_size=11, phase=sdk.PHASE_SET_PIECE_RED,
        ball=(sx, sy, 0.0, 0.0, 10.0),
        set_piece_kind=sdk.SET_PIECE_GOAL_KICK, set_piece_spot=[sx, sy],
    )
    raw["setPieceKickerSlot"] = 0
    # Engine spawns GK 27u directly behind ball on -X; target is wide diagonal (-400, 480)
    raw["players"][0]["x"], raw["players"][0]["y"] = sx - 27.0, sy
    st = sdk.CanonicalState(raw, cfg)
    sk = sdk.GoalKickSkill(-400.0, 480.0, kick_tier=sdk.KICK_TIER_POWER, wait_ticks=6)

    kicked = False
    for _ in range(160):
        st.update_from_raw(raw, cfg)
        p = st.my_players[0]
        dist = math.hypot(p.x - sx, p.y - sy)
        assert dist > sdk.PLAYER_RADIUS + sdk.BALL_RADIUS - 0.5, (
            f"GoalKickSkill grazed ball at ({p.x:.1f},{p.y:.1f}) dist={dist:.2f}"
        )
        bits, crv, status = sk.step(st, cfg, 0)
        sk.ticks += 1
        if bits & sdk.INPUT_KICK:
            assert status == sdk.SkillStatus.DONE and sk.ticks > 6
            nvx, nvy, _, _ = sdk.compute_kick_velocity(p.x, p.y, sx, sy, 0.0, 0.0, tier=sdk.KICK_TIER_POWER)
            assert nvx > 3.0 and nvy > 0.5, f"Goal kick not forward-diagonal: ({nvx:.2f},{nvy:.2f})"
            kicked = True
            break
        _step_player_kinematics(raw["players"][0], bits)
    assert kicked, "GoalKickSkill failed to kick within 160 ticks"


def test_barrier_hold_skill_respects_ring_and_exits_on_play() -> None:
    """Individually verify BarrierHoldSkill projects targets outside 185u barrier and exits on play."""
    cfg = sdk.InitConfig({
        "team": 0, "teamSize": 11, "pitchHalfWidth": 1200.0, "pitchHalfHeight": 600.0,
        "goalHalfHeight": 135.0, "soccerRulesEnabled": True, "setPieceBarrierRadius": 150.0,
    })
    raw = _make_raw_state(
        team_size=11, phase=sdk.PHASE_SET_PIECE_BLUE,
        ball=(200.0, 600.0, 0.0, 0.0, 10.0),
        set_piece_kind=sdk.SET_PIECE_THROW_IN, set_piece_spot=[200.0, 600.0],
    )
    # Place defender already outside barrier at (200, 400) -> dist 200u > 185u
    raw["players"][2]["x"], raw["players"][2]["y"] = 200.0, 410.0
    st = sdk.CanonicalState(raw, cfg)
    # Ask to mark (200, 560) which is INSIDE the barrier -> skill must project it out to ~(200, 415)
    sk = sdk.BarrierHoldSkill(200.0, 560.0, clearance=185.0, deadband=18.0)
    bits, _, status = sk.step(st, cfg, 2)
    assert status == sdk.SkillStatus.RUNNING
    assert bits == sdk.INPUT_NONE  # Active rest! Did NOT push into the barrier!

    # Once play resumes, BarrierHoldSkill finishes cleanly
    raw["phase"] = sdk.PHASE_PLAYING
    st.update_from_raw(raw, cfg)
    _, _, status2 = sk.step(st, cfg, 2)
    assert status2 == sdk.SkillStatus.DONE


def test_offside_safe_run_skill_clamps_line_and_dodges_when_flagged() -> None:
    """Individually verify OffsideSafeRunSkill clamps runs to offside line and retreats when flagged."""
    cfg = sdk.InitConfig({
        "team": 0, "teamSize": 11, "pitchHalfWidth": 1200.0, "pitchHalfHeight": 600.0,
        "goalHalfHeight": 135.0, "soccerRulesEnabled": True,
    })
    raw = _make_raw_state(team_size=11, phase=sdk.PHASE_PLAYING, ball=(100.0, 0.0, 0.0, 0.0, 10.0))
    # 2nd-last opponent is at x = 330.0 (max1=400, max2=330) -> offside_line_x == 330.0
    # Place striker at x = 315.0 asking to run to x = 800.0 -> clamped to 330 - 18 = 312.0 -> already arrived!
    raw["players"][9]["x"], raw["players"][9]["y"] = 315.0, 0.0
    st = sdk.CanonicalState(raw, cfg)
    sk = sdk.OffsideSafeRunSkill(800.0, 0.0, margin=18.0, arrive_radius=10.0)
    bits, _, status = sk.step(st, cfg, 9)
    assert status == sdk.SkillStatus.DONE and bits == sdk.INPUT_NONE

    # Now flag striker offside at x = 500.0 with ball nearby at (460, 0) -> must retreat LEFT & dodge ball
    raw["ball"] = [460.0, 0.0, 0.0, 0.0, 10.0]
    raw["players"][9]["x"], raw["players"][9]["y"] = 500.0, 0.0
    raw["players"][9]["isOffsideFlagged"] = True
    st.update_from_raw(raw, cfg)
    sk2 = sdk.OffsideSafeRunSkill(800.0, 0.0, margin=18.0)
    bits2, _, status2 = sk2.step(st, cfg, 9)
    assert status2 == sdk.SkillStatus.RUNNING
    assert (bits2 & (sdk.INPUT_UP | sdk.INPUT_DOWN | sdk.INPUT_LEFT)) != 0
    assert (bits2 & sdk.INPUT_RIGHT) == 0


def test_shot_line_jockey_skill_goal_side_recovery_and_safe_clearance() -> None:
    """Individually verify ShotLineJockeySkill recovers goal-side and only clears away from own goal."""
    cfg = sdk.InitConfig({
        "team": 0, "teamSize": 11, "pitchHalfWidth": 1200.0, "pitchHalfHeight": 600.0,
        "goalHalfHeight": 135.0, "soccerRulesEnabled": True, "staminaEnabled": True,
        "variableKickEnabled": True,
    })
    # 1. Wrong-sided defender (ahead of ball at -780 vs ball at -800) must NOT own-goal kick, must move LEFT
    raw = _make_raw_state(team_size=11, ball=(-800.0, 0.0, 0.0, 0.0, 10.0))
    raw["players"][2]["x"], raw["players"][2]["y"] = -780.0, 0.0
    st = sdk.CanonicalState(raw, cfg)
    sk = sdk.ShotLineJockeySkill(offset=48.0, clear_on_reach=True)
    bits, _, status = sk.step(st, cfg, 2)
    assert status == sdk.SkillStatus.RUNNING
    assert (bits & sdk.INPUT_KICK) == 0  # never kick backward toward own goal!
    assert (bits & sdk.INPUT_LEFT) != 0  # recover goal-side!

    # 2. Goal-side defender (-820 vs ball at -800) fires POWER clearance and completes
    raw["players"][2]["x"] = -820.0
    st.update_from_raw(raw, cfg)
    bits2, _, status2 = sk.step(st, cfg, 2)
    assert status2 == sdk.SkillStatus.DONE
    assert (bits2 & sdk.INPUT_KICK) != 0


def test_goalkeeper_arc_skill_bisector_and_shot_intercept() -> None:
    """Individually verify GoalkeeperArcSkill tracks angle bisector and sprints to predicted shot line."""
    cfg = sdk.InitConfig({
        "team": 0, "teamSize": 11, "pitchHalfWidth": 1200.0, "pitchHalfHeight": 600.0,
        "goalHalfHeight": 135.0, "soccerRulesEnabled": True, "staminaEnabled": True,
        "variableKickEnabled": True, "curveShotsEnabled": True,
    })
    pred = sdk.BallPredictor(cfg, max_ticks=64)

    # 1. Fast incoming shot heading toward bottom corner (-1200, +100) from (-850, 0)
    raw = _make_raw_state(team_size=11, ball=(-850.0, 0.0, -9.5, 2.7, 10.0))
    raw["players"][0]["x"], raw["players"][0]["y"] = -1176.0, -20.0
    st = sdk.CanonicalState(raw, cfg)
    pred.predict(st.ball.x, st.ball.y, st.ball.vx, st.ball.vy, 0.0, ticks=64, stop_on_oob=True)
    sk = sdk.GoalkeeperArcSkill(min_depth=24.0, max_depth=72.0)
    bits, _, status = sk.step(st, cfg, 0, pred)
    assert status == sdk.SkillStatus.RUNNING
    assert (bits & sdk.INPUT_DOWN) != 0 and (bits & sdk.INPUT_SPRINT) != 0

    # 2. Slow/stationary ball on top flank (-900, -240) -> GK shades UP toward near post without sprinting
    raw["ball"] = [-900.0, -240.0, 0.0, 0.0, 10.0]
    raw["players"][0]["x"], raw["players"][0]["y"] = -1176.0, 30.0
    st.update_from_raw(raw, cfg)
    pred.predict(-900.0, -240.0, 0.0, 0.0, 0.0, ticks=64, stop_on_oob=True)
    bits2, _, _ = sk.step(st, cfg, 0, pred)
    assert (bits2 & sdk.INPUT_UP) != 0 and (bits2 & sdk.INPUT_SPRINT) == 0


# ---------------------------------------------------------------------------
# SDK v1.1.0 Low-Level Skills & v1.0.0 Fixes Tests
# ---------------------------------------------------------------------------


def _v11_cfg(*, team: int = 0, team_size: int = 5, outdoor: bool = False) -> sdk.InitConfig:
    if outdoor:
        return sdk.InitConfig({
            "team": team,
            "teamSize": team_size,
            "pitchHalfWidth": 1200.0,
            "pitchHalfHeight": 600.0,
            "outerHalfWidth": 1280.0,
            "outerHalfHeight": 680.0,
            "goalHalfHeight": 135.0,
            "goalBoxDepth": 110.0,
            "goalBoxHalfHeight": 190.0,
            "setPieceBarrierRadius": 150.0,
            "staminaEnabled": True,
            "variableKickEnabled": True,
            "curveShotsEnabled": True,
            "playerStatsEnabled": True,
            "soccerRulesEnabled": True,
        })
    return sdk.InitConfig({
        "team": team,
        "teamSize": team_size,
        "pitchHalfWidth": 750.0,
        "pitchHalfHeight": 320.0,
        "outerHalfWidth": 810.0,
        "outerHalfHeight": 360.0,
        "goalHalfHeight": 105.0,
        "staminaEnabled": True,
        "variableKickEnabled": True,
        "curveShotsEnabled": True,
        "playerStatsEnabled": True,
        "soccerRulesEnabled": False,
    })


def _v11_state(
    cfg: sdk.InitConfig,
    *,
    phase: int = sdk.PHASE_PLAYING,
    ball: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
    my_overrides: dict[int, tuple[float, float]] | None = None,
    opp_overrides: dict[int, tuple[float, float]] | None = None,
    set_piece_kind: int = 0,
    set_piece_spot: list[float] | None = None,
    set_piece_kicker_slot: int | None = None,
) -> sdk.CanonicalState:
    raw = _make_raw_state(
        team_size=cfg.team_size,
        phase=phase,
        ball=(ball[0], ball[1], ball[2], ball[3], 10.0),
        set_piece_kind=set_piece_kind,
        set_piece_spot=set_piece_spot,
    )
    if set_piece_kicker_slot is not None:
        raw["setPieceKickerSlot"] = set_piece_kicker_slot
    if my_overrides:
        for slot, (x, y) in my_overrides.items():
            raw["players"][slot]["x"] = x
            raw["players"][slot]["y"] = y
    if opp_overrides:
        for slot, (x, y) in opp_overrides.items():
            raw["players"][cfg.team_size + slot]["x"] = x
            raw["players"][cfg.team_size + slot]["y"] = y
    return sdk.CanonicalState(raw, cfg)


def test_blue_set_piece_kicker_slot_normalized() -> None:
    cfg = _v11_cfg(team=1, team_size=11, outdoor=True)
    st = _v11_state(
        cfg,
        phase=sdk.PHASE_SET_PIECE_BLUE,
        set_piece_kind=sdk.SET_PIECE_GOAL_KICK,
        set_piece_spot=[1090.0, 190.0],
        set_piece_kicker_slot=11,
        ball=(1090.0, 190.0, 0.0, 0.0),
    )
    assert st.set_piece_kicker_slot == 0


def test_no_own_goal_guard_suppresses_own_goal_kick_and_wrong_side_bump() -> None:
    cfg = _v11_cfg(team=0, team_size=5, outdoor=False)
    st = _v11_state(
        cfg,
        ball=(-520.0, 10.0, 0.0, 0.0),
        my_overrides={1: (-496.0, 10.0)},
    )

    class _AlwaysKick(sdk.PlayerSkill):
        def step(self, state, cfg, slot, pred=None):
            return sdk.make_input(sdk.INPUT_KICK, kick_tier=sdk.KICK_TIER_POWER), 0, sdk.SkillStatus.DONE

    guard = sdk.NoOwnGoalGuardSkill(_AlwaysKick())
    bits, _crv, status = guard.step(st, cfg, 1)
    assert (bits & sdk.INPUT_KICK) == 0, "NoOwnGoalGuard must suppress kicks aimed at own goal"
    assert status == sdk.SkillStatus.RUNNING


def test_passing_skill_leads_teammate_and_kicks_when_aligned() -> None:
    cfg = _v11_cfg(team=0, team_size=5, outdoor=False)
    st = _v11_state(
        cfg,
        ball=(0.0, 0.0, 0.0, 0.0),
        my_overrides={1: (-26.0, 0.0), 2: (280.0, 0.0)},
        opp_overrides={1: (140.0, 22.0)},
    )
    ps = sdk.PassingSkill(target_slot=2, allow_curve=True)
    bits, crv, status = ps.step(st, cfg, 1)
    assert (bits & sdk.INPUT_KICK) != 0
    assert status == sdk.SkillStatus.DONE
    assert crv != 0


def test_dribble_carry_skill_taps_and_completes_on_arrival() -> None:
    cfg = _v11_cfg(team=0, team_size=11, outdoor=True)
    st = _v11_state(
        cfg,
        ball=(200.0, 0.0, 0.0, 0.0),
        my_overrides={1: (174.0, 0.0)},
    )
    dc = sdk.DribbleCarrySkill(target_x=600.0, target_y=0.0)
    bits, _crv, status = dc.step(st, cfg, 1)
    assert (bits & sdk.INPUT_KICK) != 0
    assert status == sdk.SkillStatus.RUNNING

    dc_done = sdk.DribbleCarrySkill(target_x=210.0, target_y=5.0, arrive_radius=30.0)
    _, _, status2 = dc_done.step(st, cfg, 1)
    assert status2 == sdk.SkillStatus.DONE


def test_curved_shot_skill_fires_in_both_5v5_and_11v11() -> None:
    cfg5 = _v11_cfg(team=0, team_size=5, outdoor=False)
    st5 = _v11_state(
        cfg5,
        ball=(450.0, 0.0, 0.0, 0.0),
        my_overrides={1: (424.0, 0.0)},
        opp_overrides={0: (720.0, 0.0), 1: (580.0, 20.0)},
    )
    bits5, _crv5, status5 = sdk.CurvedShotSkill().step(st5, cfg5, 1)
    assert (bits5 & sdk.INPUT_KICK) != 0 and status5 == sdk.SkillStatus.DONE

    cfg11 = _v11_cfg(team=0, team_size=11, outdoor=True)
    st11 = _v11_state(
        cfg11,
        ball=(920.0, 0.0, 0.0, 0.0),
        my_overrides={9: (894.0, 0.0)},
        opp_overrides={0: (1170.0, 0.0)},
    )
    bits11, _crv11, status11 = sdk.CurvedShotSkill().step(st11, cfg11, 9)
    assert (bits11 & sdk.INPUT_KICK) != 0 and status11 == sdk.SkillStatus.DONE


def test_safe_clearance_skill_clears_outward_never_own_goal() -> None:
    cfg = _v11_cfg(team=0, team_size=5, outdoor=False)
    st = _v11_state(
        cfg,
        ball=(-560.0, 140.0, 0.0, 0.0),
        my_overrides={1: (-584.0, 136.0)},
        opp_overrides={1: (-500.0, 80.0)},
    )
    bits, _crv, status = sdk.SafeClearanceSkill().step(st, cfg, 1)
    assert (bits & sdk.INPUT_KICK) != 0 and status == sdk.SkillStatus.DONE


def test_one_touch_redirect_skill_fires_first_time() -> None:
    cfg = _v11_cfg(team=0, team_size=5, outdoor=False)
    st = _v11_state(
        cfg,
        ball=(520.0, 20.0, -1.0, -1.0),
        my_overrides={1: (494.0, 20.0)},
    )
    bits, crv, status = sdk.OneTouchRedirectSkill(target_x=750.0, target_y=0.0, curve=40).step(st, cfg, 1)
    assert (bits & sdk.INPUT_KICK) != 0 and crv == 40 and status == sdk.SkillStatus.DONE


def test_shadow_mark_skill_active_rest_when_in_position() -> None:
    cfg = _v11_cfg(team=0, team_size=5, outdoor=False)
    st = _v11_state(
        cfg,
        ball=(300.0, 0.0, 0.0, 0.0),
        my_overrides={1: (170.0, 0.0)},
        opp_overrides={1: (200.0, 0.0)},
    )
    bits, _crv, status = sdk.ShadowMarkSkill(opp_slot=1, deadband=18.0).step(st, cfg, 1)
    assert bits == sdk.INPUT_NONE and status == sdk.SkillStatus.RUNNING


def test_kickoff_skill_approaches_from_minus_x_and_kicks() -> None:
    cfg = _v11_cfg(team=0, team_size=5, outdoor=False)
    st = _v11_state(
        cfg,
        phase=sdk.PHASE_KICKOFF_RED,
        ball=(0.0, 0.0, 0.0, 0.0),
        my_overrides={1: (-26.0, 0.0), 2: (-180.0, 95.0)},
    )
    bits, _crv, status = sdk.KickoffSkill(target_slot=2).step(st, cfg, 1)
    assert (bits & sdk.INPUT_KICK) != 0 and status == sdk.SkillStatus.DONE


def test_shot_line_jockey_stationary_ball_tackle_closes_in() -> None:
    cfg = _v11_cfg(team=0, team_size=5, outdoor=False)
    st = _v11_state(
        cfg,
        ball=(0.0, 0.0, 0.0, 0.0),
        my_overrides={1: (-32.0, 0.0)},
        opp_overrides={0: (700.0, 0.0), 1: (150.0, 0.0), 2: (200.0, 100.0), 3: (200.0, -100.0), 4: (400.0, 0.0)},
    )
    bits, _crv, status = sdk.ShotLineJockeySkill(offset=48.0, tackle_stationary=True).step(st, cfg, 1)
    assert (bits & sdk.INPUT_RIGHT) != 0 and status == sdk.SkillStatus.RUNNING
