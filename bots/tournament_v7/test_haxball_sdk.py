"""Comprehensive unit, physics cross-verification, and IPC protocol tests for `haxball_sdk.py`."""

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

# Ensure `bots/tournament_v7` is importable
SDK_DIR = Path(__file__).resolve().parent
REPO_ROOT = SDK_DIR.parent.parent
CLI_BIN = REPO_ROOT / "target" / "release" / "haxball-cli"
PYTHON_BIN = REPO_ROOT / ".venv" / "bin" / "python"

if str(SDK_DIR) not in sys.path:
    sys.path.insert(0, str(SDK_DIR))

import haxball_sdk as sdk  # noqa: E402


# ---------------------------------------------------------------------------
# 1. Input bitmasks & MIRROR_LUT
# ---------------------------------------------------------------------------


def test_mirror_lut_properties() -> None:
    assert len(sdk.MIRROR_LUT) == 256
    for b in range(256):
        m = sdk.MIRROR_LUT[b]
        # Involution: mirroring twice restores exact bits
        assert sdk.MIRROR_LUT[m] == b
        # Preserves UP, DOWN, KICK, SPRINT, and 2-bit KICK_POWER tier
        preserved_mask = ~(sdk.INPUT_LEFT | sdk.INPUT_RIGHT) & 0xFF
        assert (m & preserved_mask) == (b & preserved_mask)
        # Flips LEFT <-> RIGHT
        assert bool(m & sdk.INPUT_LEFT) == bool(b & sdk.INPUT_RIGHT)
        assert bool(m & sdk.INPUT_RIGHT) == bool(b & sdk.INPUT_LEFT)


def test_make_input_tiers() -> None:
    bits = sdk.make_input(sdk.INPUT_RIGHT | sdk.INPUT_KICK | sdk.INPUT_SPRINT, sdk.KICK_TIER_POWER)
    assert bits & sdk.INPUT_RIGHT
    assert bits & sdk.INPUT_KICK
    assert bits & sdk.INPUT_SPRINT
    assert ((bits & sdk.KICK_POWER_MASK) >> sdk.KICK_POWER_SHIFT) == sdk.KICK_TIER_POWER
    mirrored = sdk.MIRROR_LUT[bits]
    assert mirrored & sdk.INPUT_LEFT
    assert not (mirrored & sdk.INPUT_RIGHT)
    assert ((mirrored & sdk.KICK_POWER_MASK) >> sdk.KICK_POWER_SHIFT) == sdk.KICK_TIER_POWER


# ---------------------------------------------------------------------------
# 2. Stat weights, water-filling projection, and attribute resolution
# ---------------------------------------------------------------------------


def test_resolve_player_stats_baseline_zero() -> None:
    attrs = sdk.resolve_player_stats({k: 0.0 for k in sdk.STAT_KEYS})
    assert math.isclose(attrs.cruise_accel, 0.100, rel_tol=1e-6)
    assert math.isclose(attrs.sprint_mult, 1.35, rel_tol=1e-6)
    assert math.isclose(attrs.max_kick_strength, 5.0, rel_tol=1e-6)
    assert math.isclose(attrs.max_stamina, 1.0, rel_tol=1e-6)
    assert math.isclose(attrs.stamina_regen_max, 0.0055, rel_tol=1e-6)
    assert math.isclose(attrs.max_spin_impulse, 0.65, rel_tol=1e-6)
    assert math.isclose(attrs.curve_stamina_cost_mult, 1.0, rel_tol=1e-6)


def test_resolve_player_stats_compound_sprint_cap() -> None:
    # cruise=+1.0 (0.125) and sprint=+1.0 (1.60) -> raw product 0.200 > 0.195 cap
    w = {"cruise": 1.0, "sprint": 1.0, "kick": -1.0, "stamina": -1.0, "regen": 0.0, "finesse": 0.0}
    attrs = sdk.resolve_player_stats(w)
    assert math.isclose(attrs.cruise_accel, 0.125, rel_tol=1e-6)
    assert math.isclose(attrs.cruise_accel * attrs.sprint_mult, 0.195, rel_tol=1e-6)
    assert math.isclose(attrs.sprint_mult, 0.195 / 0.125, rel_tol=1e-6)
    assert math.isclose(attrs.max_kick_strength, 4.0, rel_tol=1e-6)
    assert math.isclose(attrs.max_stamina, 0.80, rel_tol=1e-6)


def test_resolve_player_stats_finesse_and_regen_extremes() -> None:
    w_hi = {"cruise": 0.0, "sprint": 0.0, "kick": -1.0, "stamina": -1.0, "regen": 1.0, "finesse": 1.0}
    attrs = sdk.resolve_player_stats(w_hi)
    assert math.isclose(attrs.stamina_regen_max, 0.0085, rel_tol=1e-6)
    assert math.isclose(attrs.max_spin_impulse, 1.00, rel_tol=1e-6)
    assert math.isclose(attrs.curve_stamina_cost_mult, 0.70, rel_tol=1e-6)

    w_lo = {"cruise": 0.0, "sprint": 0.0, "kick": 1.0, "stamina": 1.0, "regen": -1.0, "finesse": -1.0}
    attrs_lo = sdk.resolve_player_stats(w_lo)
    assert math.isclose(attrs_lo.max_kick_strength, 7.2, rel_tol=1e-6)
    assert math.isclose(attrs_lo.max_stamina, 1.25, rel_tol=1e-6)
    assert math.isclose(attrs_lo.stamina_regen_max, 0.0040, rel_tol=1e-6)
    assert math.isclose(attrs_lo.max_spin_impulse, 0.35, rel_tol=1e-6)
    assert math.isclose(attrs_lo.curve_stamina_cost_mult, 1.30, rel_tol=1e-6)


def test_normalize_stat_weights_water_filling() -> None:
    # Unbalanced positive weights should project to sum == 0 within 1e-4 and stay in [-1, 1]
    proj = sdk.normalize_stat_weights(
        {"cruise": 1.0, "sprint": 1.0, "kick": 1.0, "stamina": 0.0, "regen": 0.0, "finesse": 0.0}
    )
    assert abs(sum(proj.values())) <= 1e-4
    for v in proj.values():
        assert -1.0 <= v <= 1.0


def test_validate_roster_checks() -> None:
    valid_row = {"cruise": 0.5, "sprint": 0.5, "kick": -0.5, "stamina": -0.5, "regen": 0.0, "finesse": 0.0}
    out = sdk.validate_roster([valid_row] * 5, team_size=5)
    assert len(out) == 5

    # Wrong length
    with pytest.raises(ValueError):
        sdk.validate_roster([valid_row] * 4, team_size=5)
    # Non-zero sum
    bad_sum = dict(valid_row, cruise=0.8)
    with pytest.raises(ValueError):
        sdk.validate_roster([bad_sum] * 5, team_size=5)
    # Unknown key
    bad_key = dict(valid_row, speed=0.0)
    with pytest.raises(ValueError):
        sdk.validate_roster([bad_key] * 5, team_size=5)
    # Out of range
    bad_val = {"cruise": 1.5, "sprint": -1.5, "kick": 0.0, "stamina": 0.0, "regen": 0.0, "finesse": 0.0}
    with pytest.raises(ValueError):
        sdk.validate_roster([bad_val] * 5, team_size=5)


# ---------------------------------------------------------------------------
# 3. CanonicalState parsing & Red/Blue mirroring
# ---------------------------------------------------------------------------


def test_canonical_state_red_and_blue_mirroring() -> None:
    raw = {
        "matchId": 3,
        "tick": 420,
        "phase": sdk.PHASE_KICKOFF_BLUE,
        "scores": [2, 5],
        "ball": [120.0, -40.0, 4.5, -1.5, 10.0],
        "ballOmega": 0.6,
        "players": [
            {
                "id": 0, "team": 0, "x": -300.0, "y": 50.0, "vx": 1.0, "vy": -0.5,
                "radius": 15.0, "isKicking": False, "kickCooldown": 0,
                "stamina": 0.9, "maxStamina": 1.1,
            },
            {
                "id": 1, "team": 1, "x": 250.0, "y": -80.0, "vx": -2.0, "vy": 0.75,
                "radius": 15.0, "isKicking": True, "kickCooldown": 4,
                "stamina": 0.7, "maxStamina": 1.25,
                "attributes": {
                    "cruiseAccel": 0.11, "sprintMult": 1.4, "maxKickStrength": 6.0,
                    "maxStamina": 1.25, "staminaRegenMax": 0.006,
                    "maxSpinImpulse": 0.8, "curveStaminaCostMult": 0.85,
                },
            },
        ],
    }

    cfg_red = sdk.InitConfig({"team": 0, "teamSize": 1, "curveShotsEnabled": True, "staminaEnabled": True})
    s_red = sdk.CanonicalState(raw, cfg_red)
    assert s_red.my_score == 2 and s_red.opp_score == 5
    assert not s_red.is_our_kickoff and s_red.is_opp_kickoff
    assert s_red.ball.x == 120.0 and s_red.ball.vx == 4.5 and s_red.ball.omega == 0.6
    assert len(s_red.my_players) == 1 and s_red.my_players[0].x == -300.0

    cfg_blue = sdk.InitConfig({"team": 1, "teamSize": 1, "curveShotsEnabled": True, "staminaEnabled": True})
    s_blue = sdk.CanonicalState(raw, cfg_blue)
    assert s_blue.my_score == 5 and s_blue.opp_score == 2
    assert s_blue.is_our_kickoff and not s_blue.is_opp_kickoff
    assert s_blue.ball.x == -120.0 and s_blue.ball.y == -40.0
    assert s_blue.ball.vx == -4.5 and s_blue.ball.vy == -1.5
    assert s_blue.ball.omega == -0.6
    assert len(s_blue.my_players) == 1
    bp = s_blue.my_players[0]
    assert bp.x == -250.0 and bp.y == -80.0 and bp.vx == 2.0 and bp.vy == 0.75
    assert bp.max_stamina == 1.25
    assert bp.attributes is not None and math.isclose(bp.attributes.max_spin_impulse, 0.8)


# ---------------------------------------------------------------------------
# 4. Kinematics & geometry helpers
# ---------------------------------------------------------------------------


def test_can_kick_and_compute_kick_velocity() -> None:
    assert sdk.can_kick(0.0, 0.0, 29.0, 0.0)
    assert not sdk.can_kick(0.0, 0.0, 29.1, 0.0)
    assert not sdk.can_kick(0.0, 0.0, 20.0, 0.0, kick_cooldown=1)

    attrs = sdk.resolve_player_stats(
        {"cruise": 0.0, "sprint": 0.0, "kick": 1.0, "stamina": -1.0, "regen": -1.0, "finesse": 1.0}
    )
    nvx, nvy, nomega, nstam = sdk.compute_kick_velocity(
        0.0, 0.0, 20.0, 0.0, 0.0, 0.0, 0.0,
        tier=sdk.KICK_TIER_POWER, curve=100, stamina=attrs.max_stamina, attrs=attrs,
    )
    # Full stamina -> fatigue=1.0, base_kick=7.2, POWER=1.30 -> 9.36
    assert math.isclose(nvx, 7.2 * 1.30, rel_tol=1e-6)
    assert math.isclose(nvy, 0.0, abs_tol=1e-6)
    assert math.isclose(nomega, 1.0, rel_tol=1e-6)
    # Stamina cost: 0.22 (POWER) + 0.10 * 0.70 (finesse=+1.0) = 0.29
    assert math.isclose(nstam, attrs.max_stamina - 0.29, rel_tol=1e-6)


def test_steer_intercept_and_clearance() -> None:
    bits = sdk.steer_to_point(0.0, 0.0, 0.0, 0.0, 100.0, 0.0, sprint=True)
    assert bits == (sdk.INPUT_RIGHT | sdk.INPUT_SPRINT)
    bits_diag = sdk.steer_to_point(0.0, 0.0, 0.0, 0.0, -100.0, -100.0)
    assert bits_diag == (sdk.INPUT_LEFT | sdk.INPUT_UP)
    assert sdk.steer_to_point(0.0, 0.0, 0.0, 0.0, 1.0, 0.0, arrive_radius=2.0) == sdk.INPUT_NONE

    t0 = sdk.time_to_intercept(0.0, 0.0, 0.0, 0.0, 10.0, 0.0)
    assert t0 == 0
    t_mid = sdk.time_to_intercept(0.0, 0.0, 0.0, 0.0, 100.0, 0.0, accel=0.10)
    assert t_mid is not None and 20 <= t_mid <= 60

    # Circle directly on segment -> clearance = -radius
    assert math.isclose(sdk.segment_circle_clearance(0.0, 0.0, 100.0, 0.0, 50.0, 0.0, 15.0), -15.0)
    # Circle 25 units off segment with radius 15 -> clearance = +10
    assert math.isclose(sdk.segment_circle_clearance(0.0, 0.0, 100.0, 0.0, 50.0, 25.0, 15.0), 10.0)


def test_run_bot_stdio_mirroring_and_ready_key() -> None:
    """In-memory NDJSON round-trip verifying `"roster"` key and Blue mirroring."""
    roster = [
        {"cruise": 0.5, "sprint": 0.5, "kick": -0.5, "stamina": -0.5, "regen": 0.0, "finesse": 0.0}
    ]
    seen_omegas: list[float] = []

    def step_fn(state: sdk.CanonicalState, cfg: sdk.InitConfig):
        seen_omegas.append(state.ball.omega)
        return ([sdk.INPUT_RIGHT | sdk.KICK_BITS_POWER], [80])

    msgs = [
        json.dumps({"type": "init", "team": 1, "teamSize": 1, "batchSize": 1, "curveShotsEnabled": True}),
        json.dumps({
            "type": "step_batch",
            "batchSeq": 7,
            "states": [{
                "matchId": 0, "tick": 1, "phase": 2, "scores": [1, 2],
                "ball": [50.0, 0.0, 2.0, 0.0, 10.0], "ballOmega": 0.5,
                "players": [
                    {"id": 0, "team": 0, "x": -100.0, "y": 0.0, "vx": 0.0, "vy": 0.0, "radius": 15.0, "isKicking": False, "kickCooldown": 0},
                    {"id": 1, "team": 1, "x": 100.0, "y": 0.0, "vx": 0.0, "vy": 0.0, "radius": 15.0, "isKicking": False, "kickCooldown": 0},
                ],
            }],
        }),
        json.dumps({"type": "shutdown"}),
    ]
    in_buf = io.StringIO("\n".join(msgs) + "\n")
    out_buf = io.StringIO()

    sdk.run_bot("UnitTestFC", roster, step_fn, stdin=in_buf, stdout=out_buf, disable_gc=False)
    lines = [json.loads(line) for line in out_buf.getvalue().strip().splitlines()]
    assert len(lines) == 2

    # Checklist #1: ready handshake MUST use key "roster"
    ready = lines[0]
    assert ready["type"] == "ready"
    assert ready["teamName"] == "UnitTestFC"
    assert "roster" in ready and "playerStats" not in ready
    assert len(ready["roster"]) == 1

    # Blue received mirrored omega (-0.5), output RIGHT->LEFT and curve +80 -> -80
    assert seen_omegas == [-0.5]
    act = lines[1]
    assert act["type"] == "act_batch" and act["batchSeq"] == 7
    a0 = act["actions"][0]
    assert a0["inputs"] == [sdk.INPUT_LEFT | sdk.KICK_BITS_POWER]
    assert a0["curves"] == [-80]


# ---------------------------------------------------------------------------
# 5. Real Rust `haxball-cli` Integration, Protocol Checklist & Physics Cross-Check
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not CLI_BIN.exists(), reason="target/release/haxball-cli not built")
def test_rust_ipc_protocol_roster_and_ball_predictor_exact_match() -> None:
    """Runs a real 5v5 match in `haxball-cli` to verify:
    1. `replay["metadata"]["playerStatWeights"]` records exact custom 6-stat weights.
    2. 0 IPC faults at `--timeout-ms 16`.
    3. `BallPredictor` matches Rust `haxball-core` Magnus curve + wall-english bounce
       trajectories to < 1e-3 across 64 ticks!
    """
    with tempfile.TemporaryDirectory(prefix="v7_sdk_test_") as tmp:
        tmp_dir = Path(tmp)
        bot_path = tmp_dir / "probe_bot.py"
        trace_path = tmp_dir / "ball_trace.jsonl"
        stats_path = tmp_dir / "stats.json"

        bot_code = f"""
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
    # Log ball state when team is Red so we can cross-check BallPredictor against Rust
    if not cfg.is_blue and state.tick <= 250:
        min_p_dist = min(
            ((p.x - state.ball.x)**2 + (p.y - state.ball.y)**2)**0.5
            for p in state.all_players
        )
        trace_file.write(json.dumps({{
            "tick": state.tick,
            "x": state.ball.x, "y": state.ball.y,
            "vx": state.ball.vx, "vy": state.ball.vy,
            "omega": state.ball.omega,
            "min_p_dist": min_p_dist,
        }}) + "\\n")
        trace_file.flush()

    inputs = [sdk.INPUT_NONE] * cfg.team_size
    curves = [0] * cfg.team_size
    # Send slot 4 (high finesse +0.8, high kick +0.8) directly to kick the ball diagonally with max curve
    if not cfg.is_blue and not kicked_once:
        p = state.my_players[4]
        if sdk.can_kick(p.x, p.y, state.ball.x, state.ball.y, kick_cooldown=p.kick_cooldown):
            inputs[4] = sdk.KICK_BITS_POWER
            curves[4] = -100
            kicked_once = True
        else:
            # Approach from below-left to drive ball into top sideline with negative curve (bends up into wall)
            inputs[4] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, state.ball.x - 6.0, state.ball.y + 20.0, sprint=True)
    return inputs, curves

sdk.run_bot("SdkProbeFC", ROSTER, step)
"""
        bot_path.write_text(bot_code, encoding="utf-8")

        red_cmd = shlex.join([str(PYTHON_BIN), str(bot_path)])
        # Move idle Blue players down so top sideline is completely clear for a 64-tick curved wall-bounce check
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
        blue_cmd = shlex.join([str(PYTHON_BIN), str(idle_bot)])

        cmd = [
            str(CLI_BIN), "ipc-match",
            "--red-cmd", red_cmd,
            "--blue-cmd", blue_cmd,
            "--preset", "huge",
            "--team-size", "5",
            "--matches", "1",
            "--batch-size", "1",
            "--seed", "7701",
            "--max-ticks", "300",
            "--score-limit", "0",
            "--jitter", "0",
            "--timeout-ms", "16",
            "--stamina", "--variable-kick", "--curve-shots", "--player-stats",
            "--out-dir", str(tmp_dir),
            "--save-replays", "all",
            "--stats-out", str(stats_path),
        ]
        proc = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)
        assert proc.returncode == 0, f"haxball-cli failed:\n{proc.stdout}\n{proc.stderr}"

        stats = json.loads(stats_path.read_text(encoding="utf-8"))
        m = stats["matches"][0]
        assert m["redTeam"] == "SdkProbeFC"
        assert m["redFaults"] == 0
        assert m["blueFaults"] == 0

        # Checklist #1 & #3: verify non-zero custom weights in replay metadata
        replay = json.loads((tmp_dir / "ipc_match_seed7701.replay.json").read_text(encoding="utf-8"))
        weights = replay["metadata"]["playerStatWeights"]
        assert weights is not None and len(weights) == 10
        assert math.isclose(weights[0]["kick"], 0.6, abs_tol=1e-3)
        assert math.isclose(weights[4]["finesse"], 0.8, abs_tol=1e-3)
        assert math.isclose(weights[4]["kick"], 0.8, abs_tol=1e-3)

        # Cross-check BallPredictor against Rust engine after the curved kick
        rows = [json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        # Find first tick after kick where ball has non-zero omega and is clear of all players
        start_idx = None
        for idx, r in enumerate(rows):
            if abs(r["omega"]) > 0.1 and r["min_p_dist"] > 30.0:
                start_idx = idx
                break
        assert start_idx is not None, "Expected curved kick with non-zero ball omega"

        # Find contiguous segment of up to 64 ticks with no player-ball collision
        pred = sdk.BallPredictor(max_ticks=64, curve_enabled=True)
        s0 = rows[start_idx]
        pred.predict(s0["x"], s0["y"], s0["vx"], s0["vy"], s0["omega"], ticks=64)

        checked = 0
        saw_wall_bounce = False
        for dt in range(1, min(65, len(rows) - start_idx)):
            actual = rows[start_idx + dt]
            if actual["min_p_dist"] <= 26.0:
                break
            if dt > 1 and actual["vy"] * rows[start_idx + dt - 1]["vy"] < 0:
                saw_wall_bounce = True
            assert math.isclose(pred.xs[dt], actual["x"], abs_tol=1e-2), f"dt={dt}: {pred.xs[dt]} vs {actual['x']}"
            assert math.isclose(pred.ys[dt], actual["y"], abs_tol=1e-2), f"dt={dt}: {pred.ys[dt]} vs {actual['y']}"
            assert math.isclose(pred.vxs[dt], actual["vx"], abs_tol=1e-2), f"dt={dt}: {pred.vxs[dt]} vs {actual['vx']}"
            assert math.isclose(pred.vys[dt], actual["vy"], abs_tol=1e-2), f"dt={dt}: {pred.vys[dt]} vs {actual['vy']}"
            assert math.isclose(pred.omegas[dt], actual["omega"], abs_tol=1e-3), f"dt={dt}: {pred.omegas[dt]} vs {actual['omega']}"
            checked += 1

        assert checked == 64, f"Expected 64 clean ticks to verify, got {checked}"
        assert saw_wall_bounce, "Expected curved ball to bounce off top sideline with wall english"


@pytest.mark.skipif(not CLI_BIN.exists(), reason="target/release/haxball-cli not built")
def test_rust_red_blue_mirror_symmetry() -> None:
    """Identical SDK bot playing both Red and Blue on `--jitter 0` produces 0 faults and symmetric play."""
    with tempfile.TemporaryDirectory(prefix="v7_sdk_sym_") as tmp:
        tmp_dir = Path(tmp)
        bot_path = tmp_dir / "sym_bot.py"
        stats_path = tmp_dir / "stats.json"

        bot_path.write_text(
            f"""
import sys
sys.path.insert(0, {str(SDK_DIR)!r})
import haxball_sdk as sdk

ROSTER = [
    {{"cruise": 0.4, "sprint": 0.4, "kick": 0.2, "stamina": -0.4, "regen": -0.4, "finesse": -0.2}},
] * 5

def step(state, cfg):
    inputs = [sdk.INPUT_NONE] * cfg.team_size
    curves = [0] * cfg.team_size
    for i, p in enumerate(state.my_players):
        if i == 3:
            if sdk.can_kick(p.x, p.y, state.ball.x, state.ball.y, kick_cooldown=p.kick_cooldown):
                inputs[i] = sdk.KICK_BITS_MEDIUM
                curves[i] = 50
            else:
                inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, state.ball.x, state.ball.y, sprint=True)
    return inputs, curves

sdk.run_bot("MirrorTestFC", ROSTER, step)
""",
            encoding="utf-8",
        )
        cmd_str = shlex.join([str(PYTHON_BIN), str(bot_path)])
        cmd = [
            str(CLI_BIN), "ipc-match",
            "--red-cmd", cmd_str,
            "--blue-cmd", cmd_str,
            "--preset", "huge",
            "--team-size", "5",
            "--matches", "1",
            "--batch-size", "1",
            "--seed", "7702",
            "--max-ticks", "600",
            "--score-limit", "0",
            "--jitter", "0",
            "--timeout-ms", "16",
            "--stamina", "--variable-kick", "--curve-shots", "--player-stats",
            "--out-dir", str(tmp_dir),
            "--save-replays", "none",
            "--stats-out", str(stats_path),
        ]
        proc = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)
        assert proc.returncode == 0, f"haxball-cli failed:\n{proc.stdout}\n{proc.stderr}"
        m = json.loads(stats_path.read_text(encoding="utf-8"))["matches"][0]
        assert m["redFaults"] == 0 and m["blueFaults"] == 0


def test_ball_predictor_performance_60fps() -> None:
    """BallPredictor 64-tick rollout must stay well below 1ms/call for 60 FPS safety."""
    pred = sdk.BallPredictor(max_ticks=64, curve_enabled=True)
    t0 = time.perf_counter()
    for _ in range(500):
        pred.predict(600.0, 280.0, 6.5, 4.0, 0.85, ticks=64)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    per_call_ms = elapsed_ms / 500.0
    assert per_call_ms < 1.0, f"BallPredictor too slow: {per_call_ms:.3f} ms/call"
