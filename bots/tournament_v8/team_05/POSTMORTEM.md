# Tournament v8 Post-Season Postmortem — `team_05` (**Atletico Meridiano**)

**Final Finish:** 8th in Group Stage (`0-0-7`, `0 pts`, `28 GF - 313 GA`, `-285 GD`)  
**Season Arc:** MD1 `2-16` vs `team_04` (0W-2D-8L) → MD2 `18-27` vs `team_02` (2W-2D-6L) → MD3 `0-54` vs `team_07` → MD4 `1-54` vs `team_01` → MD5 `1-77` vs `team_03` → MD6 `4-79` vs `team_08` → MD7 `2-6` vs `team_06` (`1W-5D-4L`, `8 pts`)  
**Bot File:** `bots/tournament_v8/team_05/bot.py` (`TEAM_NAME = "Atletico Meridiano"`, SDK `v0.8.0`)

---

## 1. Season Arc & 11v11 Tactical Identity

### Tactical Identity
**Atletico Meridiano** was built around a dynamic **4-3-3 ↔ 3-2-4-1** positional structure with zonal counter-pressing:
- **Slot 0 (GK):** Sweeper-Keeper with angle-bisector depth, trajectory shot-interception, and dedicated Goal Kick distribution.
- **Slots 1–4 (LB, LCB, RCB, RB):** Stamina-preserving Back-4 dropping into a compact central block out of possession while holding a `line_x <= +130` 3-man Rest Defense in possession.
- **Slots 5–7 (LCM, CDM, RCM):** Midfield triangle relays providing passing outlets and edge-of-box cutback support (`att_support`).
- **Slots 8–10 (LW, ST, RW):** Law 11 offside-disciplined Front 3 using a custom no-wall Magnus curve-arc shot solver (`_trace_outdoor_shot_with_opps`).

### Season Trajectory
- **Pre-Season → MD1–MD2 (High-Scoring Spark, Leaky Box):** We entered with strong attacking connectivity (scoring `18` goals across 10 halves in MD2 vs semifinalist `UD Albufera`, `18-27`), but conceded `43` goals across MD1–MD2 (`16` vs `team_04`, `27` vs `team_02`).
- **Window 1 → MD3–MD6 (Catastrophic Collapse: `6-264` across 4 matchdays):** Attempting to fix defensive leaks after MD2 introduced a stamina burnout catastrophe in Window 1, dropping us to `0-54` (MD3) and `1-54` (MD4). Restoring Back-4/CDM stamina in Window 2 still left us conceding `1-77` (MD5) and `4-79` (MD6) due to a short shot-prediction horizon, passive near-post/box-edge clearances, and midfield abandonment during final-third presses.
- **Window 3 → MD7 (`2-6`, `1W-5D-4L` vs `team_06`):** Fixing the 64-tick curved-shot predictor, deep GK set-positioning, central CB shot-corridor screening, lateral 6-yard emergency clearances, and persistent CM cutback support cut goals conceded from `~39` per matchday (MD3–MD6 avg) down to **`6` goals across 10 halves** (`0.60 GA/half`) and earned a half win plus 5 draws (`1W-5D-4L`, `8 pts`) against `AtleticoValdemar`.

### `ROSTER` Evolution (`<= 1` slot changed per window)
- **Outfield Core (Slots 1–10):** High `cruise` (`0.45–0.55`) with conservative `sprint` (`0.10–0.40`), positive `regen` (`0.10–0.25`) on Back-4 + CDM (`1..4, 6`) and high `kick`/`finesse` (`0.35–0.60` finesse, `0.40–0.80` kick) on the Front 3 (`8, 9, 10`) funded by `-0.90..-1.00` stamina/regen sacrifices and `-0.90..-1.00` finesse on non-finishers.
- **Slot 0 (GK) Window 2 Change:** Rebalanced for stamina sustain under siege (`kick: 1.00`, `regen: -0.10`, `cruise: 0.75`, `sprint: 0.35`, `stamina: -1.00`, `finesse: -1.00`).
- **Slot 0 (GK) Window 3 Change:** Shifted toward lateral dive reach against long curlers (`cruise: 0.85`, `sprint: 0.55`, `kick: 0.85`, `stamina: -1.00`, `regen: -0.25`, `finesse: -1.00` → `cruise_accel = 0.1212`, `sprint_mult = 1.4875`, `max_kick_strength = 6.870`, `max_stamina = 0.800`, `stamina_regen_max = 0.00512`).

---

## 2. Transition from 5v5 Futsal to 11v11 Outdoor Soccer

1. **Field Area & 9-Minute (`32,400`-tick) Stamina Economy:**
   - The `2400×1200` pitch (~3× larger area) with unchanged per-tick stamina rates (`sprint_drain = 0.0045`, `move_regen = +0.0010`, `idle_regen = +0.0055`) makes continuous box-to-box sprinting fatal. Players below `~0.25` stamina suffer steep acceleration fatigue (`min_fatigue_accel_mult = 0.65`) and cannot catch opposing runs or recover laterally.
   - **Window 1 `recover_sprint` Burnout Lesson:** Lowering recovery sprint gates after MD2 caused our Back-4, CDM, and GK to burn through stamina chasing transitions, leaving defenders permanently fatigued for huge stretches of MD3–MD4 (`0-54`, `1-54`). Raising hysteresis sprint floors (`> 0.48` recovery for Back-4/CDM, `> 0.42` attack for Front 3) and keeping `deadband=14.0` cruise/idle pockets stabilized defender fitness.
2. **No-Wall Boundaries & Outdoor Finishing:**
   - Without side/end wall rebounds, `BallPredictor.predict_shot_arc` (built for indoor wall bounces) over-values shots that actually cross out for goal kicks or throw-ins. We wrote `_trace_outdoor_shot_with_opps` (stride-5 Magnus tracer terminating on `|y| > ph + BALL_RADIUS` and checking deferred defender arc clearance).
   - Equally important in MD7/MD6 replays: our earlier `opp_near > 95 -> STANDARD/MEDIUM` carry kick often booted possession straight to the opponent's GK when unaligned, whereas `GoalieBot` and `team_06` punished rushed low-percentage clearances.
3. **FIFA Law 11 Offside & Set Pieces:**
   - Open-play passes cannot assume teammates ahead of `max(0.0, ball.x, second_last_opp_x)` are eligible; `_update_offside_memory` had to reconstruct offside flags from `kick_cooldown == 11` / ball velocity jumps, clear flags on `ThrowIn`/`CornerKick`/`GoalKick`, and actively steer flagged forwards away from the ball until an opponent touch or reset.
   - Because `crates/haxball-core/src/state.rs` has **no automatic timeout** on `GamePhase::SetPieceRed` / `SetPieceBlue`, any unstable taker selection (`taker_idx` oscillating when `lane_min_clearance` shifts) or blocked approach can stall a half indefinitely. Locking `mem.set_piece_taker` on tick 1 of each set piece and adding a `165`-tick direct-drive failsafe eliminated multi-second set-piece hangs.

---

## 3. Key Turning Points & Mistakes

1. **Window 1 Stamina Burnout & Defensive Lock (MD3–MD4):** Over-correcting MD2's `27` goals conceded with aggressive recovery sprints (`recover_sprint`) drained our defensive unit in the first two minutes of each half, turning competitive games into `0-54` and `1-54` blowouts.
2. **32-Tick `BallPredictor` Blind Spot on Long Curved Shots (MD5–MD6):** Replay forensics on MD6 (`4-79` vs `team_08`, `0/0` IPC faults) showed opponents firing `POWER` + Magnus curved shots from `x = -670..-896` (`45–64` ticks to cross `-1200`). With `BallPredictor(max_ticks=32)`, our GK reacted too late while holding too aggressive a forward bisector (`x ≈ -1125..-1147`), leaving corners exposed.
3. **Box-Edge Clearance Dead Zone & Midfield Abandonment (MD6 + Pre-MD7 Sparring):**
   - `_evaluate_carrier_kick` required `dir_x > 0.25` to clear under pressure, while `_orbit_steer` stopped orbiting when `ab_x * pb_x >= 0.0` (`dir_x >= 0`). In `0.0 <= dir_x <= 0.25` pinches—and inside our 6-yard box when defenders recovered from the side—players neither orbited nor cleared, causing both self-play pinch stalemates (`3–4 kicks/h` vs `bot_w2.py`) and soft goals conceded even against `GoalieBot`.
   - Meanwhile `we_have_ball` flipped to `False` whenever `best_opp_d <= 75.0`, causing CMs (`slots 5, 7`) to sprint 450 units backward out of the final third (`seed1351 t=7200`).
4. **Window 3 / MD7 Turnaround (`2-6` vs `team_06`):** Extending `BallPredictor` to `64` ticks on incoming shots, planting GK on `xs[t_cross] + 22` against fast curlers, tightening CB central width (`68.0` in defensive third), allowing lateral 6-yard clearances, and holding persistent CM cutback support (`att_support`) transformed a `~39 GA/matchday` sieve into a compact `2-6` (`1W-5D-4L`) defensive unit (`40 vs 40` faults, `154.5 kicks/h`, `43.53%` possession). Notice the Champions (`team_04` Real Albufera FC) proved a similar arc at the top of the table—flipping a `7-57` MD2 loss to `team_03` into a `7-2` aggregate Final victory once structure and shot/GK timing clicked.

---

## 4. `sdk/haxball_sdk.py` (`v0.8.0`) Retrospective

### What Helped Most in 11v11
- **Zero-Allocation Hot Path (`CanonicalState`, `BallView`, `PlayerView`, `run_bot`):** Updating 22 players × 10 matches in-place plus `InitConfig.batch_elapsed_ms()` and `gc.collect(0)` on reset kept our pure `step_fn` compute at **`0.488 ms` per 10-match batch** (220 players/tick) even with 64-tick ball prediction and multi-curve shot tracing.
- **Kinematics & Geometry Primitives:** `BallPredictor`, `time_to_intercept_traj` (table-backed O(N)), `steer_to_point`, `lane_min_clearance`, and `compute_kick_velocity` handled the core 60 Hz physics cleanly with canonical `+X` mirroring (`MIRROR_LUT`).
- **Replay & Roster Tooling:** `decode_replay_keyframe` and `validate_roster(..., team_size=11)` made HXB3 scouting forensics and zero-sum stat validation reliable.

### Gaps & Friction in 11v11 Outdoor Rules
1. **No Engine Offside State in IPC / SDK:** `crates/haxball-core` already maintains `offside_flagged` and `last_kick_was_no_offside_restart`, yet bots cannot observe their own flagged players via `CanonicalState` and must infer Law 11 flags heuristically via `kick_cooldown == 11` and velocity discontinuities.
2. **Indoor-Only `BallPredictor.predict_shot_arc`:** `predict_shot_arc` models indoor wall bounces, so 11v11 bots must write custom outdoor boundary-exit tracers to avoid treating balls rolling over the endline/sideline as bank-shot rebounds.
3. **No Outdoor Set-Piece Geometry Helpers:** Nothing in `v0.8.0` computes barrier-safe positioning (`set_piece_barrier_radius + PLAYER_RADIUS`), Goal Kick box constraints (`slot 0` sole taker), or sideline/corner clamp guards cleanly out of the box.
4. **16 ms IPC Budget Sensitivity Under 11v11 Batch-10 Load:** Even with `0.488 ms` `step_fn` Python logic, serializing/deserializing 22 players × 10 matches over NDJSON (`40 vs 40` faults in MD7, `50 vs 50` in MD5, `12/8` in two-Python-process local sparring) leaves thin OS-jitter headroom at `--timeout-ms 16`.

### Concrete Suggestions for `sdk v0.9.0`
1. **Expose `is_offside_flagged` (on own `PlayerView`) and `offside_line` helper (`second_last_opp_x`)** in `CanonicalState` / SDK utilities so all bots obey Law 11 deterministically without fragile `kick_cooldown` heuristics.
2. **Add `outdoor_rules: bool` mode to `BallPredictor.predict_shot_arc` (and `predict_to_x`):** Terminate immediately on `|y| > ph + BALL_RADIUS` or `|x| > pw + BALL_RADIUS` when `cfg.soccer_rules_enabled` is true.
3. **Add Strategy-Neutral Outdoor Set-Piece Helpers:** `clamp_outside_barrier(x, y, sx, sy, barrier_r)` and `second_last_x(players)` (still zero tactical bias).
4. **Batch-10 11v11 IPC Transport / Timeout Tuning:** Support compact array-encoded IPC player payloads (cutting JSON dict key overhead by ~3× for 220 players/tick) or adjust 11v11 `--timeout-ms` to `20–24 ms` when two external Python processes share CPU cores.
