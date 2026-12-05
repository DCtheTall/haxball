# HaxBall Tournament SDK (`sdk/`)

A reusable, **strategy-neutral Python SDK** for building 60 FPS HaxBall AI bots (heuristic, search-based, or RL/neural) across `v8+` tournaments. Forked from the Tournament v7 SDK (`bots/tournament_v7/haxball_sdk.py`) and upgraded with every performance, kinematics, scouting, and RL finding from [`bots/tournament_v7/SDK_RETROSPECTIVE.md`](../bots/tournament_v7/SDK_RETROSPECTIVE.md).

---

## Design Principles

1. **Zero Tactical Bias:** Provides exact physics, IPC, mirroring, kinematics, replay decoding, and RL feature extraction — **never** formations, role assignments, GK heuristics, shot-selection logic, or default stat vectors.
2. **60 FPS / 16 ms Real-Time Safety (`batch_size = 10`):** Zero-allocation in-place state reuse, cached player attributes, O(N) table-backed trajectory intercept, and macro-step shot/bank tracing keep SDK overhead negligible even under heavy batch load.
3. **Iterative Tournament Evolution:** Each tournament evaluates SDK adoption and bottlenecks so `sdk/` continuously improves and expands across bot paradigms (heuristic, RL, hybrid).

---

## Quickstart

### 1. Heuristic / Search Bot
```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sdk"))
import haxball_sdk as sdk

TEAM_NAME = "ExampleFC"
ROSTER = [
    {"cruise": 0.0, "sprint": 0.0, "kick": 0.0, "stamina": 0.0, "regen": 0.0, "finesse": 0.0}
] * 5

pred: sdk.BallPredictor | None = None

def init_fn(cfg: sdk.InitConfig) -> None:
    global pred
    pred = sdk.BallPredictor(cfg, max_ticks=64)

def step_fn(state: sdk.CanonicalState, cfg: sdk.InitConfig):
    # Always attacks +X (toward +cfg.pitch_half_width); Blue is mirrored automatically.
    n = pred.predict(state.ball.x, state.ball.y, state.ball.vx, state.ball.vy, state.ball.omega, ticks=64)
    inputs = [sdk.INPUT_NONE] * cfg.team_size
    curves = [0] * cfg.team_size

    for i, p in enumerate(state.my_players):
        hit = sdk.time_to_intercept_traj(
            p.x, p.y, p.vx, p.vy, pred.xs, pred.ys, n, accel=p.effective_accel()
        )
        tx, ty = (hit[1], hit[2]) if hit else (state.ball.x, state.ball.y)
        inputs[i] = sdk.steer_to_point(p.x, p.y, p.vx, p.vy, tx, ty, deadband=10.0)
        if sdk.can_kick(p.x, p.y, state.ball.x, state.ball.y, kick_cooldown=p.kick_cooldown):
            inputs[i] |= sdk.KICK_BITS_STANDARD
    return inputs, curves

sdk.run_bot(TEAM_NAME, ROSTER, step_fn, init_fn=init_fn)
```

### 2. RL / Neural Policy Bot
```python
def step_rl(state: sdk.CanonicalState, cfg: sdk.InitConfig):
    obs = sdk.extract_canonical_features(state, cfg)  # 80 normalized floats for 5v5
    # policy_outputs = my_model.forward(obs) -> per-player (move_idx, sprint, kick_tier, curve)
    inputs = [sdk.INPUT_NONE] * cfg.team_size
    curves = [0] * cfg.team_size
    for i in range(cfg.team_size):
        bits, crv = sdk.decode_discrete_action(move_idx=0, sprint=False, kick_tier=None, curve=0)
        inputs[i] = bits
        curves[i] = crv
    return inputs, curves
```

---

## API Overview (`sdk/haxball_sdk.py`, `v1.0.0`)

| Category | Primitives |
| :--- | :--- |
| **IPC & Zero-Alloc Loop** | `run_bot(..., zero_alloc=True, disable_gc=True)`, `InitConfig` (with cached `cfg.my_attrs` and `cfg.batch_elapsed_ms()`), `CanonicalState.update_from_raw(...)`, `MIRROR_LUT`, `orjson` fast path |
| **Composable Skills & Subtask RL (`v1.0.0`)** | `PlayerSkill`, `SkillStatus`, `TeamSkillRunner`, `TeamAgent`, `run_team_agent`, general motor skills (`HoldPositionSkill`, `MoveToPointSkill`, `InterceptBallSkill`, `KickTowardSkill`, `SetPieceApproachSkill`), **11v11 outdoor soccer skills** (`ThrowInSkill`, `CornerKickSkill`, `GoalKickSkill`, `BarrierHoldSkill`, `OffsideSafeRunSkill`, `ShotLineJockeySkill`, `GoalkeeperArcSkill`), plug-in RL (`extract_player_features`, `player_feature_dim`, `NumpyMLPPolicy`, `RLPolicySkill`), hierarchical RL adapters (`RawActionAdapter`, `SkillOptionAdapter`) |
| **11v11 Outdoor State (`v0.9.0`)** | `PlayerView.is_offside_flagged`, `CanonicalState.last_touch_team`, `CanonicalState.no_offside_restart`, `CanonicalState.set_piece_kicker_slot`, `state.is_offside_exempt_restart`, `state.offside_line_x()`, `state.defensive_offside_line_x()` |
| **Physics & 6-Stat Resolver** | All `crates/haxball-core` constants, `PlayerAttributes`, `PlayerView.effective_accel(sprinting)`, `normalize_stat_weights`, `resolve_player_stats` (`0.195` compound sprint cap), `validate_roster` |
| **Ball & Shot Prediction** | `BallPredictor.predict(..., stop_on_oob=False)` (exact 1-tick Stage 3–5), `BallPredictor.predict_shot_arc(..., walls=None)` (auto-disables wall banks in outdoor mode), `BallPredictor.predict_outdoor_shot(...)` (along-curve obstacle clearance), `BallPredictor.predict_to_x(...)` |
| **Kinematics, Set Pieces & Geometry** | `time_to_intercept_traj`, `batch_time_to_intercept_traj` (single-pass 11-player ranking), `time_to_intercept`, `steer_to_point(..., tvx, tvy, deadband)`, `steer_around_circle`, `safe_set_piece_approach` (2-stage collision-free apron staging), `can_kick`, `compute_kick_velocity`, `segment_circle_clearance`, `lane_min_clearance` |
| **Scouting & Replay Analysis** | `decode_replay_keyframe(state_b64)` (`HXB1`/`HXB2`/`HXB3`), `decode_input_bits(bits)` |
| **RL / Neural Support** | `extract_canonical_features(state, cfg)` (global team vector), `extract_player_features(state, cfg, slot)` (5v5/11v11-invariant player-centric vector), `DISCRETE_MOVE_DIRS`, `decode_discrete_action(...)` |

### `v1.0.0` Changelog (Composable `PlayerSkill` & Plug-in Subtask RL)
- Added [`sdk/haxball_skills.py`](haxball_skills.py) (re-exported via `import haxball_sdk as sdk`):
  - **Per-Slot Stateful Skills:** `PlayerSkill` ABC, `SkillStatus`, and `TeamSkillRunner` (60 Hz per-slot execution, preemption, single-tick raw overrides, and automatic phase-transition clearing).
  - **Built-in Strategy-Neutral Motor Skills:** `HoldPositionSkill`, `MoveToPointSkill`, `InterceptBallSkill`, `KickTowardSkill`, and `SetPieceApproachSkill`.
  - **Plug-in Subtask RL (`RLPolicySkill` + `NumpyMLPPolicy`):** Fixed-size `extract_player_features(state, cfg, slot)` (`56` floats for `k=4`, identical across 5v5 and 11v11) lets coaches drop trained RL specialists into specific player slots or situations (e.g., GK shot-stopping or 1v1 finishing) inside a heuristic `TeamAgent`.
  - **Hierarchical RL `ActionAdapter`s:** `RawActionAdapter` (60 Hz) and `SkillOptionAdapter` (10–15 Hz multi-tick skill selection + continuous target parameters).

### `v0.9.0` Changelog (Post-Tournament v8 11v11 Soccer Retro)
- **Outdoor `BallPredictor`:** `predict_shot_arc(..., walls=None)` automatically disables wall-bank bounces when `cfg.soccer_rules_enabled` is True and terminates immediately on sideline/endline OOB; `predict(..., stop_on_oob=True)` stops early on OOB; new `predict_outdoor_shot(...)` evaluates non-GK defender clearance along the actual curved Magnus path instead of a straight chord.
- **Engine Offside & Set-Piece IPC Fields:** `haxball-core` & `haxball-cli` now expose `isOffsideFlagged`, `lastTouchTeam`, `noOffsideRestart`, and `setPieceKickerSlot` when `soccer_rules_enabled` is True; `CanonicalState` mirrors them automatically and adds `offside_line_x()`, `defensive_offside_line_x()`, and `is_offside_exempt_restart`.
- **Set-Piece & 11v11 Helpers:** Added `steer_around_circle`, 2-stage collision-free `safe_set_piece_approach`, single-pass `batch_time_to_intercept_traj`, and `decode_input_bits`.
- **Performance:** Bundled `orjson` into `.venv` for ~4–5× faster 220-player/tick NDJSON serialization under `--timeout-ms 16`.

---

## Changelog: `v7` → `v8` (`0.8.0`)

All upgrades are driven by empirical data from Tournament v7 (`bots/tournament_v7/SDK_RETROSPECTIVE.md`):
- **Zero-Allocation State Reuse (`4.4×` faster):** `CanonicalState.update_from_raw` mutates `BallView`/`PlayerView` in-place and caches immutable `PlayerAttributes` (`0.024 ms` per 10-match batch vs `0.106 ms` + 170 allocs/tick in `v7`), plus `gc.collect(0)` on `reset_matches`.
- **Stateless Macro-Step Shot/Bank Tracer (`13×` faster):** `BallPredictor.predict_shot_arc` evaluates 5 Magnus/wall-english curves in `0.021 ms` without clobbering `xs/ys` (replacing the custom tracers 9/10 `v7` coaches wrote).
- **Table-Backed Trajectory TTI:** Added `time_to_intercept_traj` and upgraded `time_to_intercept` to use exact geometric drift/reach tables (`_DRIFT_096`/`_REACH_096`).
- **Velocity-Matched Steering & Active-Rest Deadband:** Upgraded `steer_to_point` with `tvx`, `tvy`, and `deadband` (addressing why 6/10 `v7` coaches wrote custom `_steer_pd`).
- **Multi-Obstacle Lane Clearance:** Added bounding-box-filtered `lane_min_clearance`.
- **Official `HXB3` Replay Keyframe Decoder:** Added `decode_replay_keyframe` for between-round scouting.
- **RL Primitives:** Added `extract_canonical_features` and `decode_discrete_action` to unify heuristic and RL/neural bot interfaces.

---

## Testing

```bash
.venv/bin/pytest -v sdk/test_haxball_sdk.py
```
Verifies bitmasks, stat resolution, zero-alloc object identity reuse, `predict_shot_arc` & `predict_to_x`, trajectory TTI, velocity-matched steering, RL feature extraction, live Rust `haxball-cli` 64-tick Magnus + wall-english cross-verification, `HXB3` keyframe decoding, and 60 FPS batch-10 latency.
