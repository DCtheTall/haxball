"""Comprehensive unit, Rust cross-verification, scouting, RL, and perf tests for `sdk/haxball_sdk.py`."""

from __future__ import annotations

import io
import json
import math
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

SDK_DIR = Path(__file__).resolve().parent
REPO_ROOT = SDK_DIR.parent
CLI_BIN = REPO_ROOT / "target" / "release" / "haxball-cli"
PYTHON_BIN = REPO_ROOT / ".venv" / "bin" / "python"

if str(SDK_DIR) not in sys.path:
    sys.path.insert(0, str(SDK_DIR))

import haxball_sdk as sdk  # noqa: E402


# ---------------------------------------------------------------------------
# 1. Core bitmasks, stats, and canonical mirroring
# ---------------------------------------------------------------------------


def test_mirror_lut_and_make_input() -> None:
    assert len(sdk.MIRROR_LUT) == 256
    for b in range(256):
        m = sdk.MIRROR_LUT[b]
        assert sdk.MIRROR_LUT[m] == b
        preserved = ~(sdk.INPUT_LEFT | sdk.INPUT_RIGHT) & 0xFF
        assert (m & preserved) == (b & preserved)
        assert bool(m & sdk.INPUT_LEFT) == bool(b & sdk.INPUT_RIGHT)

    bits = sdk.make_input(sdk.INPUT_RIGHT | sdk.INPUT_KICK | sdk.INPUT_SPRINT, sdk.KICK_TIER_POWER)
    assert ((bits & sdk.KICK_POWER_MASK) >> sdk.KICK_POWER_SHIFT) == sdk.KICK_TIER_POWER


def test_stat_resolution_and_roster_validation() -> None:
    attrs_zero = sdk.resolve_player_stats({k: 0.0 for k in sdk.STAT_KEYS})
    assert math.isclose(attrs_zero.cruise_accel, 0.100, rel_tol=1e-6)
    assert math.isclose(attrs_zero.sprint_mult, 1.35, rel_tol=1e-6)
    assert math.isclose(attrs_zero.max_kick_strength, 5.0, rel_tol=1e-6)

    # Compound sprint cap 0.195
    w_cap = {"cruise": 1.0, "sprint": 1.0, "kick": -1.0, "stamina": -1.0, "regen": 0.0, "finesse": 0.0}
    attrs_cap = sdk.resolve_player_stats(w_cap)
    assert math.isclose(attrs_cap.cruise_accel * attrs_cap.sprint_mult, 0.195, rel_tol=1e-6)

    # Water-filling projection
    proj = sdk.normalize_stat_weights({"cruise": 1.0, "sprint": 1.0, "kick": 1.0})
    assert abs(sum(proj.values())) <= 1e-4

    valid_row = {"cruise": 0.5, "sprint": 0.5, "kick": -0.5, "stamina": -0.5, "regen": 0.0, "finesse": 0.0}
    assert len(sdk.validate_roster([valid_row] * 5, team_size=5)) == 5
    with pytest.raises(ValueError):
        sdk.validate_roster([dict(valid_row, cruise=0.9)] * 5, team_size=5)


def test_zero_alloc_canonical_state_reuse_and_cached_attrs() -> None:
    roster = [{"cruise": 1.0, "sprint": -1.0, "kick": 1.0, "stamina": 0.4, "regen": -1.0, "finesse": -0.4}]
    cfg = sdk.InitConfig({"team": 1, "teamSize": 1, "curveShotsEnabled": True, "staminaEnabled": True, "variableKickEnabled": True, "playerStatsEnabled": True}, roster=roster)
    assert len(cfg.my_attrs) == 1
    assert math.isclose(cfg.my_attrs[0].max_stamina, 1.10, rel_tol=1e-6)

    raw1 = {
        "matchId": 0, "tick": 10, "phase": sdk.PHASE_PLAYING, "scores": [1, 2],
        "ball": [100.0, 20.0, 3.0, -1.0, 10.0], "ballOmega": 0.4,
        "players": [
            {"id": 0, "team": 0, "x": -200.0, "y": 10.0, "vx": 1.0, "vy": 0.0, "radius": 15.0, "isKicking": False, "kickCooldown": 0, "stamina": 0.8},
            {"id": 1, "team": 1, "x": 200.0, "y": -10.0, "vx": -1.5, "vy": 0.5, "radius": 15.0, "isKicking": False, "kickCooldown": 2, "stamina": 0.9, "maxStamina": 1.1,
             "attributes": {"cruiseAccel": 0.125, "sprintMult": 1.2, "maxKickStrength": 7.2, "maxStamina": 1.1, "staminaRegenMax": 0.004, "maxSpinImpulse": 0.53, "curveStaminaCostMult": 1.12}},
        ],
    }
    st = sdk.CanonicalState(raw1, cfg)
    ball_id = id(st.ball)
    p0_id = id(st.my_players[0])
    attrs_id = id(st.my_players[0].attributes)

    raw2 = dict(raw1, tick=11, ball=[95.0, 22.0, 2.5, -0.8, 10.0], ballOmega=-0.3)
    st.update_from_raw(raw2, cfg)

    # Identical object identities -> zero per-tick allocations!
    assert id(st.ball) == ball_id
    assert id(st.my_players[0]) == p0_id
    assert id(st.my_players[0].attributes) == attrs_id
    assert st.tick == 11
    assert st.ball.x == -95.0 and st.ball.omega == 0.3
    assert st.my_players[0].effective_accel(sprinting=True) > st.my_players[0].effective_accel(sprinting=False)


# ---------------------------------------------------------------------------
# 2. v8 Kinematics: predict_shot_arc, predict_to_x, time_to_intercept_traj,
#    velocity-matched steer_to_point, lane_min_clearance
# ---------------------------------------------------------------------------


def test_predict_shot_arc_and_predict_to_x() -> None:
    pred = sdk.BallPredictor(max_ticks=64, curve_enabled=True)
    pred.predict(0.0, 0.0, 2.0, 0.0, 0.0, ticks=10)
    saved_x10 = pred.xs[10]

    # Direct rocket into right goal mouth
    hit, ex, ey, et, bounces = pred.predict_shot_arc(450.0, 0.0, 8.5, 0.0, 0.0, stride=3, max_ticks=64)
    assert hit is True
    assert math.isclose(ex, 750.0, abs_tol=1e-3)
    assert abs(ey) < 10.0
    assert bounces == 0
    # Must NOT clobber main predictor buffers!
    assert pred.xs[10] == saved_x10

    # Sideline bank shot with wall english
    hit_b, _, _, _, bounces_b = pred.predict_shot_arc(400.0, -240.0, 6.0, -5.0, -0.8, stride=2, max_ticks=96)
    assert bounces_b >= 1

    # Goal-line crossing predictor for GK
    crossed, cy, ct, vx, vy = pred.predict_to_x(-400.0, 0.0, -8.0, 0.5, 0.0, target_x=-750.0, max_ticks=64)
    assert crossed is True
    assert 30 <= ct <= 64
    assert abs(cy) < 50.0


def test_time_to_intercept_traj_and_static() -> None:
    # Static table-backed TTI
    t_static = sdk.time_to_intercept(0.0, 0.0, 0.0, 0.0, 120.0, 0.0, accel=0.125)
    assert t_static is not None and 20 <= t_static <= 60

    # Trajectory TTI scanning a predicted moving ball
    pred = sdk.BallPredictor(max_ticks=64, curve_enabled=True)
    n = pred.predict(0.0, 0.0, 4.0, 1.0, 0.0, ticks=64)
    res = sdk.time_to_intercept_traj(120.0, -60.0, 0.0, 0.0, pred.xs, pred.ys, n, accel=0.125)
    assert res is not None
    t_int, ix, iy = res
    assert 1 <= t_int <= 64
    assert math.isclose(ix, pred.xs[t_int])
    assert math.isclose(iy, pred.ys[t_int])


def test_steer_to_point_vel_match_and_deadband_and_lane_clearance() -> None:
    # Deadband returns INPUT_NONE when close & slow (active-rest regen)
    assert sdk.steer_to_point(100.0, 50.0, 0.1, 0.1, 105.0, 52.0, deadband=12.0) == sdk.INPUT_NONE
    # Velocity-matched steer: player already moving right faster than target -> should brake left
    bits_brake = sdk.steer_to_point(0.0, 0.0, 3.0, 0.0, 10.0, 0.0, tvx=0.0, tvy=0.0)
    assert bits_brake == sdk.INPUT_LEFT
    # Target moving right at same speed -> no braking needed, accelerate right to close 10u gap
    bits_match = sdk.steer_to_point(0.0, 0.0, 3.0, 0.0, 10.0, 0.0, tvx=3.0, tvy=0.0)
    assert bits_match == sdk.INPUT_RIGHT

    # Multi-obstacle lane_min_clearance
    obs = [
        sdk.PlayerView(x=500.0, y=200.0),  # outside bounding box
        sdk.PlayerView(x=100.0, y=10.0),   # blocks (0,0) -> (200,0)
    ]
    clr = sdk.lane_min_clearance(0.0, 0.0, 200.0, 0.0, obs, radius=25.0)
    assert math.isclose(clr, -15.0, abs_tol=1e-5)


# ---------------------------------------------------------------------------
# 3. RL / Neural Bot Primitives
# ---------------------------------------------------------------------------


def test_rl_features_and_discrete_actions() -> None:
    cfg = sdk.InitConfig({"team": 0, "teamSize": 5})
    raw = {
        "matchId": 0, "tick": 5400, "phase": sdk.PHASE_PLAYING, "scores": [2, 1],
        "ball": [150.0, -80.0, 5.0, 2.0, 10.0], "ballOmega": 0.5,
        "players": [
            {"id": i, "team": 0 if i < 5 else 1, "x": -300.0 + i * 50, "y": -50.0 + i * 10,
             "vx": 1.0, "vy": -0.5, "radius": 15.0, "isKicking": False, "kickCooldown": 0, "stamina": 0.8}
            for i in range(10)
        ],
    }
    st = sdk.CanonicalState(raw, cfg)
    feats = sdk.extract_canonical_features(st, cfg)
    assert len(feats) == 80  # 10 global + 5*7 mine + 5*7 opp
    assert all(math.isfinite(f) for f in feats)
    assert math.isclose(feats[0], 0.5, rel_tol=1e-6)  # tick 5400 / 10800

    bits, crv = sdk.decode_discrete_action(6, sprint=True, kick_tier=sdk.KICK_TIER_POWER, curve=120)
    assert bits & sdk.INPUT_UP and bits & sdk.INPUT_RIGHT and bits & sdk.INPUT_SPRINT and bits & sdk.INPUT_KICK
    assert ((bits & sdk.KICK_POWER_MASK) >> sdk.KICK_POWER_SHIFT) == sdk.KICK_TIER_POWER
    assert crv == 100


# ---------------------------------------------------------------------------
# 4. Real Rust `haxball-cli` Protocol, Physics, and HXB3 Keyframe Decoder Test
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not CLI_BIN.exists(), reason="target/release/haxball-cli not built")
def test_rust_ipc_roster_ball_predictor_and_hxb3_decoder() -> None:
    with tempfile.TemporaryDirectory(prefix="v8_sdk_test_") as tmp:
        tmp_dir = Path(tmp)
        bot_path = tmp_dir / "probe_bot.py"
        trace_path = tmp_dir / "ball_trace.jsonl"
        stats_path = tmp_dir / "stats.json"

        bot_path.write_text(
            f"""
import json, sys
sys.path.insert(0, {str(SDK_DIR)!r})
import haxball_sdk as sdk

ROSTER = [
    {{"cruise": 0.2, "sprint": 0.4, "kick": 0.6, "stamina": -0.6, "regen": -0.4, "finesse": -0.2}},
    {{"cruise": 0.5, "sprint": 0.3, "kick": 0.2, "stamina": -0.5, "regen": -0.5, "finesse": 0.0}},
    {{"cruise": 0.4, "sprint": 0.4, "kick": -0.2, "stamina": -0.4, "regen": -0.6, "finesse": 0.4}},
    {{"cruise": 0.3, "sprint": -0.3, "kick": 0.5, "stamina": -0.5, "regen": -0.5, "finesse": 0.5}},
    {{"cruise": 0.0, "sprint": 0.0, "kick": 0.8, "stamina": -0.8, "regen": -0.8, "finesse": 0.8}},
]
trace_file = open({str(trace_path)!r}, "w", encoding="utf-8")
kicked_once = False

def step(state, cfg):
    global kicked_once
    assert cfg.batch_elapsed_ms() >= 0.0
    if not cfg.is_blue and state.tick <= 250:
        min_p_dist = min(((p.x - state.ball.x)**2 + (p.y - state.ball.y)**2)**0.5 for p in state.all_players)
        trace_file.write(json.dumps({{
            "tick": state.tick, "x": state.ball.x, "y": state.ball.y,
            "vx": state.ball.vx, "vy": state.ball.vy, "omega": state.ball.omega,
            "min_p_dist": min_p_dist,
        }}) + "\\n")
        trace_file.flush()

    inputs = [sdk.INPUT_NONE] * cfg.team_size
    curves = [0] * cfg.team_size
    if not cfg.is_blue and not kicked_once:
        p = state.my_players[4]
        if sdk.can_kick(p.x, p.y, state.ball.x, state.ball.y, kick_cooldown=p.kick_cooldown):
            inputs[4] = sdk.KICK_BITS_POWER
            curves[4] = -100
            kicked_once = True
        else:
            inputs[4] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, state.ball.x - 6.0, state.ball.y + 20.0, sprint=True)
    return inputs, curves

sdk.run_bot("SdkV8ProbeFC", ROSTER, step)
""",
            encoding="utf-8",
        )
        idle_bot = tmp_dir / "idle_bot.py"
        idle_bot.write_text(
            f"""
import sys
sys.path.insert(0, {str(SDK_DIR)!r})
import haxball_sdk as sdk
ROSTER = [{{"cruise": 0.0, "sprint": 0.0, "kick": 0.0, "stamina": 0.0, "regen": 0.0, "finesse": 0.0}}] * 5
sdk.run_bot("IdleBlueFC", ROSTER, lambda s, c: [sdk.INPUT_DOWN] * c.team_size)
""",
            encoding="utf-8",
        )
        cmd = [
            str(CLI_BIN), "ipc-match",
            "--red-cmd", shlex.join([str(PYTHON_BIN), str(bot_path)]),
            "--blue-cmd", shlex.join([str(PYTHON_BIN), str(idle_bot)]),
            "--preset", "huge", "--team-size", "5", "--matches", "1", "--batch-size", "1",
            "--seed", "8801", "--max-ticks", "300", "--score-limit", "0", "--jitter", "0",
            "--timeout-ms", "16", "--stamina", "--variable-kick", "--curve-shots", "--player-stats",
            "--out-dir", str(tmp_dir), "--save-replays", "all", "--stats-out", str(stats_path),
        ]
        proc = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)
        assert proc.returncode == 0, f"haxball-cli failed:\n{proc.stdout}\n{proc.stderr}"

        m = json.loads(stats_path.read_text(encoding="utf-8"))["matches"][0]
        assert m["redTeam"] == "SdkV8ProbeFC" and m["redFaults"] == 0 and m["blueFaults"] == 0

        replay = json.loads((tmp_dir / "ipc_match_seed8801.replay.json").read_text(encoding="utf-8"))
        weights = replay["metadata"]["playerStatWeights"]
        assert math.isclose(weights[4]["finesse"], 0.8, abs_tol=1e-3)

        # Verify decode_replay_keyframe against real HXB3 keyframes!
        kfs = replay["keyframes"]
        assert len(kfs) >= 2
        kf0 = sdk.decode_replay_keyframe(kfs[0]["stateB64"])
        assert kf0["magic"] == "HXB3"
        assert kf0["seed"] == 8801 and kf0["teamSize"] == 5 and kf0["tick"] == 0
        assert len(kf0["players"]) == 10

        # Cross-check BallPredictor across 64 ticks including Magnus + wall-english bounce
        rows = [json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        start_idx = next(i for i, r in enumerate(rows) if abs(r["omega"]) > 0.1 and r["min_p_dist"] > 30.0)
        pred = sdk.BallPredictor(max_ticks=64, curve_enabled=True)
        s0 = rows[start_idx]
        pred.predict(s0["x"], s0["y"], s0["vx"], s0["vy"], s0["omega"], ticks=64)

        saw_wall_bounce = False
        for dt in range(1, 65):
            actual = rows[start_idx + dt]
            if dt > 1 and actual["vy"] * rows[start_idx + dt - 1]["vy"] < 0:
                saw_wall_bounce = True
            assert math.isclose(pred.xs[dt], actual["x"], abs_tol=1e-2)
            assert math.isclose(pred.ys[dt], actual["y"], abs_tol=1e-2)
            assert math.isclose(pred.omegas[dt], actual["omega"], abs_tol=1e-3)
        assert saw_wall_bounce


def test_v8_zero_alloc_and_shot_arc_performance() -> None:
    """Zero-alloc state update (x10) + 20 shot-arc evaluations must stay well under 1.0 ms."""
    cfg = sdk.InitConfig({"team": 1, "teamSize": 5, "batchSize": 10, "curveShotsEnabled": True})
    raw = {
        "matchId": 0, "tick": 500, "phase": 2, "scores": [1, 1],
        "ball": [120.0, -40.0, 5.2, -2.1, 10.0], "ballOmega": 0.45,
        "players": [
            {"id": i, "team": 0 if i < 5 else 1, "x": -300.0 + i * 60, "y": -100.0 + i * 20,
             "vx": 1.2, "vy": -0.5, "radius": 15.0, "isKicking": False, "kickCooldown": 0, "stamina": 0.9}
            for i in range(10)
        ],
    }
    pool = [sdk.CanonicalState(raw, cfg) for _ in range(10)]
    pred = sdk.BallPredictor(cfg, max_ticks=64)

    t0 = time.perf_counter()
    for _ in range(200):
        for s in pool:
            s.update_from_raw(raw, cfg)
        for c in (-0.65, -0.35, 0.0, 0.35, 0.65):
            pred.predict_shot_arc(450.0, 120.0, 7.5, -1.5, c, stride=3, max_ticks=64)
    per_batch_ms = (time.perf_counter() - t0) * 1000.0 / 200.0
    assert per_batch_ms < 1.0, f"v8 batch-10 zero-alloc + 5 shot arcs too slow: {per_batch_ms:.3f} ms"


def test_v9_outdoor_state_offside_and_set_piece_fields() -> None:
    """v0.9.0 exposes engine offside flags, lastTouchTeam, noOffsideRestart, and offside lines."""
    assert sdk.SDK_VERSION >= "0.9.0"
    cfg_blue = sdk.InitConfig({
        "team": 1, "teamSize": 11, "batchSize": 1,
        "pitchHalfWidth": 1200.0, "pitchHalfHeight": 600.0, "goalHalfHeight": 135.0,
        "soccerRulesEnabled": True, "curveShotsEnabled": True, "staminaEnabled": True,
    })
    raw = {
        "matchId": 0, "tick": 100, "phase": sdk.PHASE_SET_PIECE_BLUE, "scores": [1, 2],
        "ball": [-1090.0, 190.0, 0.0, 0.0, 10.0], "ballOmega": 0.0,
        "setPieceKind": sdk.SET_PIECE_GOAL_KICK, "setPieceSpot": [-1090.0, 190.0],
        "lastTouchTeam": 0,  # Red touched it -> opponent for Blue (canonical 1)
        "noOffsideRestart": True,
        "setPieceKickerSlot": 0,
        "players": [
            {"id": i, "team": 0 if i < 11 else 1,
             "x": (-1100.0 + i * 100.0) if i < 11 else (1100.0 - (i - 11) * 100.0),
             "y": 0.0, "vx": 0.0, "vy": 0.0, "radius": 15.0,
             "isKicking": False, "kickCooldown": 0, "stamina": 1.0,
             "isOffsideFlagged": (i == 21)}
            for i in range(22)
        ],
    }
    st = sdk.CanonicalState(raw, cfg_blue)
    assert st.is_our_set_piece is True
    assert st.set_piece_kind == sdk.SET_PIECE_GOAL_KICK
    assert st.last_touch_team == 1  # mirrored for Blue
    assert st.no_offside_restart is True
    assert st.is_offside_exempt_restart is True
    assert st.set_piece_kicker_slot == 0
    assert st.my_players[10].is_offside_flagged is True
    assert st.my_players[0].is_offside_flagged is False
    # For Blue, Red players at x=-1100..-100 mirror to +1100..+100; 2nd last opp is +1000, ball is +1090
    assert math.isclose(st.offside_line_x(), 1090.0, abs_tol=1e-4)
    assert st.defensive_offside_line_x() <= 0.0


def test_v9_outdoor_shot_arc_no_walls_and_curve_clearance() -> None:
    """Outdoor predict_shot_arc aborts on OOB (no bank bounce), and predict_outdoor_shot checks along the curve."""
    cfg_out = sdk.InitConfig({
        "team": 0, "teamSize": 11, "pitchHalfWidth": 1200.0, "pitchHalfHeight": 600.0,
        "goalHalfHeight": 135.0, "soccerRulesEnabled": True, "curveShotsEnabled": True,
    })
    pred_out = sdk.BallPredictor(cfg_out, max_ticks=90)
    # Shot aimed steeply into sideline -> must terminate OOB (0 bounces, hit=False)
    hit, ex, ey, et, bounces = pred_out.predict_shot_arc(900.0, 560.0, 6.0, 5.0, 0.0, stride=3, max_ticks=60)
    assert hit is False and bounces == 0 and ey > 600.0

    # BallPredictor.predict with stop_on_oob=True stops once ball crosses sideline
    n_oob = pred_out.predict(0.0, 580.0, 0.0, 6.0, 0.0, ticks=60, stop_on_oob=True)
    assert n_oob < 15

    # Curved shot bending around a defender standing directly on the straight line to goal
    blocker = sdk.PlayerView(pid=11, slot=2, team=1, is_mine=False, x=1020.0, y=0.0)
    hit_c, cx, cy, ct, min_clr = pred_out.predict_outdoor_shot(
        820.0, 0.0, 9.0, -3.5, 0.65, obstacles=[blocker], stride=3, max_ticks=72,
    )
    assert hit_c is True
    assert min_clr > 10.0, f"Curved shot should clear central blocker, got min_clr={min_clr}"


def test_v9_set_piece_steering_and_batch_tti() -> None:
    """Verify steer_around_circle, safe_set_piece_approach, batch_time_to_intercept_traj, and decode_input_bits."""
    # Ball directly between player (0, 0) and target (60, 0) at (30, 0) -> must detour laterally (UP or DOWN)
    bits = sdk.steer_around_circle(0.0, 0.0, 0.0, 0.0, 60.0, 0.0, 30.0, 0.0, 27.0)
    assert (bits & (sdk.INPUT_UP | sdk.INPUT_DOWN)) != 0

    # Aligned behind set-piece spot (1200, 600) aiming inward (-0.7, -0.7) -> ready_to_kick=True
    mv, ready = sdk.safe_set_piece_approach(1218.0, 618.0, 0.0, 0.0, 1200.0, 600.0, -1.0, -1.0)
    assert ready is True and mv == sdk.INPUT_NONE

    # Batch TTI across 11 players picks closest slot cleanly
    players = [sdk.PlayerView(pid=i, slot=i, team=0, is_mine=True, x=-500.0 + i * 80.0, y=0.0) for i in range(11)]
    xs = [300.0] * 61
    ys = [0.0] * 61
    b_slot, b_tti, b_ix, b_iy, s_slot, s_tti = sdk.batch_time_to_intercept_traj(players, xs, ys, 60)
    assert b_slot == 10 and b_tti == 0 and s_slot == 9 and s_tti > 0

    dec = sdk.decode_input_bits(sdk.INPUT_RIGHT | sdk.INPUT_SPRINT | sdk.KICK_BITS_POWER)
    assert dec["right"] is True and dec["sprint"] is True and dec["kick"] is True and dec["kickTier"] == sdk.KICK_TIER_POWER
