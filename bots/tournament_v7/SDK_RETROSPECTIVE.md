# Tournament v7 SDK Retrospective (`haxball_sdk.py`)

Tournament v7 was the first championship where every coach built its bot from scratch on top of a **common, strategy-neutral Python SDK** ([`haxball_sdk.py`](haxball_sdk.py)) under the `16 ms` (`60 FPS`, `batch_size = 10`) real-time IPC budget. This retrospective synthesizes **static code audits of all 10 final `bot.py` files**, **live batch-10 profiling**, **tournament fault telemetry across 1,000 official + Super Cup halves**, and **firsthand feedback from all 10 coach postmortems**.

---

## 1. Verdict: Did the Common SDK Work?

**Yes — unequivocally on onboarding, correctness, and zero-bias isolation:**
- **10 / 10 coaches** passed Pre-Season and Mid-Season verification on the first try with **zero protocol bugs** (every team sent custom 6-stat weights under `"roster"`, mirrored Blue coordinates/`ballOmega`/`curves` cleanly, and parsed `scores`/`phase`/`maxStamina` accurately).
- **Zero tactical convergence from the SDK:** Because `haxball_sdk.py` contained zero formations, GK heuristics, or default stat vectors, all 10 bots diverged into distinct `1,170–1,696`-line architectures — yet the scratch-built Champion (`SirocoPaloFS`) pushed `v6` Neon Champion `AtleticoVertigo` to `15–16` (`0/0` faults) and `v5` Champion `TrivelaScatto` to `16–18` (`0/0` faults).

However, auditing how coaches *actually* used the SDK inside 60 FPS hot loops revealed a sharp split between **adopted primitives** and **bypassed/reimplemented primitives**.

---

## 2. Empirical API Adoption Matrix (All 10 Final `bot.py` Files)

| SDK Symbol / Feature | Adopted By | Reimplemented / Bypassed By | Root Cause |
| :--- | :---: | :---: | :--- |
| `run_bot` (NDJSON loop + mirroring) | **10 / 10** | 0 / 10 | Huge win — eliminated all IPC/mirroring boilerplate & `"roster"` bugs. |
| `can_kick` | **10 / 10** | 0 / 10 | Clean, exact O(1) check. |
| `resolve_player_stats` + constants | **10 / 10** | 0 / 10 | Eliminated formula drift against `crates/haxball-core`. |
| `BallPredictor` *(for live ball path)* | **9 / 10** | 1 / 10 (`team_08`) | Great for 1×/tick live-ball rollout (`0.055 ms/match`), but **9 / 10 coaches bypassed it for shot/bank candidate evaluation** (writing custom stride 2–4 macro-steppers instead). |
| `compute_kick_velocity` | **6 / 10** | 4 / 10 | Useful for exact Stage-2 impulse/spin/stamina math; 4 coaches inlined it inside custom shot loops to avoid Python function-call overhead. |
| `steer_to_point` | **4 / 10** | **6 / 10** | Lacked **target velocity `(tvx, tvy)`** (needed for moving-ball approach/carry) and explicit **active-rest deadband** (`INPUT_NONE` hysteresis), so 6 coaches wrote custom `_steer_pd` / `_drive_carry_steer`. |
| `segment_circle_clearance` | **3 / 10** | **7 / 10** | Only checks 1 obstacle; coaches needed multi-opponent lane clearance with early-exit bounding checks (`_lane_blocked` / `_lane_block_score`). |
| `time_to_intercept` | **0 / 10** | **10 / 10** | **Completely unused.** Iterative 120-tick loop for a single static point is too slow for 10 players × 10 matches; coaches wrote O(1) lookup-table / closed-form TTI and **trajectory-intercept TTI** scanning `BallPredictor.xs[t], ys[t]`. |

---

## 3. Performance & Fault Analysis (`670` Group Stage Faults → `0 / 100` Knockout Faults)

### Batch-10 SDK Overhead Breakdown (Measured on Host, `batch_size = 10`)
```
json.loads (10 states):          0.130 ms
CanonicalState(x10) parsing:     0.106 ms  (allocates ~170 objects/tick)
BallPredictor.predict(x10, 64t): 0.553 ms  (near-wall worst case)
-----------------------------------------
Total SDK Baseline:              0.790 ms / 16.0 ms budget (4.9%)
```

### What Actually Caused Faults in v7?
| Phase | Official Halves | Total Faults | Key Observation |
| :--- | :---: | :---: | :--- |
| **MD1–MD5 (Pre-Season builds)** | 500 | `480` | `290` faults occurred in MD5 alone; `team_10` (`80`), `team_06` (`90`), `team_08` (`80`) hit tail spikes during multi-player box scrambles + host load. |
| **MD6–MD9 (Mid-Season builds)** | 400 | `190` | **MD6, MD7, MD8 had `0` faults across all 300 halves!** `180/190` MD9 faults occurred in a single fixture (`MD9 F05`: `team_07` vs `team_06` during a host spike). **8/10 clubs had `0` faults across MD6–MD9.** |
| **Knockout + Super Cup** | 100 | **`0`** | **100% fault-free** (`1,080,000` match-ticks with `0` timeouts)! |

**Three concrete fault drivers uncovered:**
1. **Speculative Shot-Search Multiplication (`O(players × curves × ticks)`):** Calling a full 1-tick collision rollout for `5` curves × `4` kicking teammates during a box scramble multiplies `0.055 ms` into `>11 ms/batch-10`. When `team_10` (`GalernaFS`) pruned scramble raycasts to 2–3 directional candidates with a 26-step macro-stepper, its faults dropped from **`80` (MD1–MD5) to `0` across all 120 MD6–Final halves**.
2. **Per-Tick Allocation Churn under `gc.disable()`:** `CanonicalState(raw_state, cfg)` re-allocates `170` Python objects per tick (`1.83M` objects per 10-match half!), including re-parsing the **immutable** `attributes` dictionary `50` times every single tick. Worse, `run_bot` calls `gc.disable()` once at startup and never calls `gc.collect()` on `reset_matches`, allowing dead cyclic/temporary objects to accumulate across multi-batch sparring or long series.
3. **Host CPU Contention During Concurrent Sparring:** During Pre-Season and Mid-Season, 10 coaches running `v7_spar.py` simultaneously drove Mac host load averages to `20–33`, producing symmetric `100/100` OS-scheduling timeouts even on sub-millisecond bots (`team_08` at `0.021 ms/batch`, `team_07` at `1.04 ms/batch`).

---

## 4. Concrete Recommendations for `v8` SDK & Tooling

### A. Zero-Allocation `run_bot` & Pre-Cached Attributes (Cut SDK Overhead ~70%)
1. **Reuse `CanonicalState` / `BallView` / `PlayerView` objects in-place** per `match_id` inside `run_bot` (opt-in `zero_alloc=True` or default with documented read-only lifetime), eliminating `~170` object allocations per tick.
2. **Cache `PlayerAttributes` once** on `InitConfig` (`cfg.my_attrs: tuple[PlayerAttributes, ...]`) instead of re-instantiating `PlayerAttributes.from_ipc_dict(...)` 50 times per tick.
3. **Call `gc.collect(0)` inside `reset_matches`** (between match chunks, never mid-tick) so `gc.disable()` never leaks memory across long series.
4. **Support optional `orjson` / `msgspec` fast path** inside `run_bot` (falling back to stdlib `json`), cutting JSON parse/serialize latency by ~3–5×.

### B. High-Value Physics & Kinematics Helpers Coaches Actually Needed
Every one of these remains **100% strategy-neutral** (pure kinematics/geometry, zero formations or tactics):
1. **`BallPredictor.predict_shot_arc(x, y, vx, vy, omega, max_x=..., stride=3)`**: A lightweight, wall-english-aware macro-step tracer returning `(hit_goal, hit_x, hit_y, hit_tick, bounce_count)` without overwriting the main live-ball `xs/ys` buffers. *(Replaces the custom `_trace_shot_fast` written by 9/10 coaches!)*
2. **`time_to_intercept_traj(px, py, pvx, pvy, xs, ys, count, accel, damping=0.96, radius=29.0)`**: Precomputed drift/reach table scanning a predicted ball trajectory in O(N) arithmetic to return `(intercept_tick, ix, iy)`. *(Replaces the custom `_traj_tti` / `_compute_tti` written by 5/10 coaches and the unused 120-tick `time_to_intercept`!)*
3. **Upgrade `steer_to_point` with `tvx=0.0, tvy=0.0` (target velocity matching) and `deadband=0.0` (active-rest `INPUT_NONE` hysteresis)**: Directly supports both moving-ball approach/carry and stamina-saving idle parking without forcing 6/10 coaches to write custom `_steer_pd`.
4. **`lane_min_clearance(ax, ay, bx, by, obstacles, radius=15.0)`**: Fast bounding-box-filtered multi-obstacle segment clearance check (replacing the 7/10 custom `_lane_blocked` loops).
5. **Fast-path spinless/wall-free mode in `BallPredictor`**: When `omega == 0` and the ball stays inside `|x| < pw - 30` and `|y| < ph - 20`, skip all segment/post collision checks (and expose `BallPredictor.predict_to_x(target_x)` for GK goal-line crossing).

### C. Scouting, Telemetry & Sparring Tooling (`v8`)
1. **Official `decode_replay_keyframe(state_b64)` helper in SDK / `scripts/`:** At least 6 coaches wrote their own custom binary `struct.unpack` decoders for `HXB3` keyframes during Mid-Season scouting. Providing a tiny, official keyframe decoder eliminates wasted tokens and prevents off-by-one byte bugs during scouting.
2. **Batch Latency Telemetry in `v7_spar.py` (`p50 / p95 / max ms` per tick):** Right now `v7_spar.py` only prints fault counts, which conflate real bot CPU spikes with concurrent OS scheduling jitter. Reporting per-bot `p95` and `max` response times (or running `v7_spar.py` with an optional `--profile` single-process check) lets coaches catch `12–15 ms` danger zones *before* they fault in tournament play.
3. **Budget-Safe `remaining_batch_ms` hint in `run_bot`:** Exposing elapsed time since batch receipt (`cfg.batch_elapsed_ms()`) lets coaches gracefully skip secondary curve/bank evaluations on rare host-load spikes rather than timing out the entire 10-match batch.
