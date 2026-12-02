# Tournament v8 Post-Season Postmortem — SierraVerdeCF (`team_01`)

**Club:** SierraVerdeCF (`team_01`)  
**Format:** 11v11 Outdoor Soccer (`2400×1200` pitch, `270`-unit goals, `32,400`-tick halves, `--timeout-ms 16`, `--stamina --variable-kick --curve-shots --player-stats --soccer-rules`, `fog_of_stats=true`)  
**Final Finish:** **Semifinalist (#3 Group Stage Seed: `5W-0D-2L`, `15 pts`, `146 GF / 48 GA`, `+98 GD`)** — Lost Semifinal 2 (`0W-2D-8L`, `1-18` agg.) to eventual champion **Real Albufera FC (`team_04`)**.

---

## 1. Season Arc & 11v11 Tactical Identity

SierraVerdeCF was built from Day 1 as a **Dynamic 4-2-3-1** (`slot 0` GK; `1` LB, `2` LCB, `3` RCB, `4` RB; `5` LDM, `7` RDM; `6` CAM, `8` LW, `10` RW; `9` ST) designed around ball-side compactness, a deep double pivot, high-efficiency vertical transition, and zero-fault `60 FPS` execution (`sdk.run_bot(..., zero_alloc=True)`).

### Season Progression by Phase

| Phase / Matchday | Opponent | Match Result (10 Matches) | Goals | Faults (`01`/`Opp`) | Key Roster / Tactical Evolution |
|---|---|---:|---:|---:|---|
| **Pre-Season** | `goalie`, `chaser`, self-play | `252-0` (`goalie`), `309-0` (`chaser`) | — | `0` | Fixed throw-in barrier stalling & set-piece tick spikes (`p95 < 0.90 ms`). |
| **MD1** | `team_08` Sporting Tramontana | `8W-2D-0L` | `29-3` | — | Initial 4-2-3-1 baseline release. |
| **MD2** | `team_07` Alborada CF | `6W-2D-2L` | `16-8` | `100 / 80` | Exposed `100` faults from running `BallPredictor.predict` during set-piece pauses, wide CB gaps (`230`u), and GK over-pursuit. |
| **Window 1 → MD3–4** | `team_06` (`17-3`), `team_05` (`54-1`) | `6W-4D-0L`, `10W-0D-0L` | `71-4` | `0/0`, `20/20` | **Upgraded `Slot 9 ST`** (`sprint: 0.50→0.70`, `finesse: -0.50→-0.70`); skipped trajectory prediction during set pieces; narrowed CBs & capped GK sweep at `y=142`. |
| **Window 2 → MD5–6** | `team_04` (`2-23`), `team_03` (`4-7`) | `0W-1D-9L`, `2W-5D-3L` | `6-30` | `60/60`, `100/80` | **Upgraded `Slot 2 LCB`** (`sprint: 0.60→0.84`, `stamina: -0.60→-0.84`); dropped double pivot to `-900` deep shield & narrowed CBs to `±64`; rejected blind `+120` forward through-balls. Still exposed by elite wing/halfspace progression (`team_04`) and wrong-side presser gaps (`team_03`). |
| **Window 3 → MD7** | `team_02` UD Albufera | `9W-1D-0L` | `24-3` | `10 / 10` | **Upgraded `Slot 3 RCB`** (`sprint: 0.60→0.84`, `stamina: -0.60→-0.84`); added `+22` wrong-side presser penalty, active CB jockeying (`deadband=4.0`), `0.78` GK near-post blend, and centered opponent-corner GK positioning. |
| **Pre-KO → SF2** | `team_04` Real Albufera FC | `0W-2D-8L` | `1-18` | `60 / 50` | **Upgraded `Slot 4 RB`** (`sprint: 0.50→0.84`, `stamina: -0.30→-0.64`); added DM edge-of-box shot-lane closing (`_dm_close_shot_lane`) and offside-exempt final-third throw-in box crashes. Improved vs MD5 (`2-23` → `1-18`, plus two `0-0` halves and `49.8%` possession), but could not match `team_04`'s vertical tempo or curved finishing. |

### Final `ROSTER` Architecture (11 Slots, Zero-Sum Weights)
- **GK (`slot 0`) & Defensive Spine (`2 LCB`, `3 RCB`, `4 RB`):** `cruise: 1.0`, `sprint: 0.84`, `kick: 0.80–1.0` (`0.195` compound max sprint on GK/CBs/RB after Window 1–Pre-KO upgrades; `1 LB` remained at `sprint: 0.50` due to the `<= 1` slot per window rule). High cruise + sprint mattered far more than `regen` (`-0.84` to `-1.0`) or `finesse` (`-1.0` to `-0.64`) on defenders.
- **Double Pivot (`5 LDM`, `7 RDM`):** Balanced box-protection profile (`cruise: 1.0, sprint: 0.25, kick: 0.80, stamina: -0.15, regen: -1.0, finesse: -0.90`) to preserve stamina across `32,400` ticks while screening Zone 14.
- **Attacking Quartet (`6 CAM`, `8 LW`, `10 RW`, `9 ST`):** `9 ST` upgraded to `cruise: 1.0, sprint: 0.70, kick: 1.0, stamina: -1.0, regen: -1.0, finesse: -0.70`; wingers (`0.45` sprint, `-0.35` finesse) and `CAM` (`0.10` sprint, `0.0` finesse) retained moderate spin/finesse capability (`_select_shot`), though in hindsight investing `finesse` on the `CAM`/wingers rather than raw pace (`sprint`/`kick`) cost us against `team_04`'s high-pace counter-press.

---

## 2. Transition from 5v5 Futsal to 11v11 Outdoor Soccer

### Pitch Scale (`2400×1200`) & 9-Minute (`32,400`-Tick) Stamina Economy
- **What worked:** Moving to positional anchors (`4-2-3-1`) with explicit sprint thresholds (`stam >= 0.34–0.44` depending on phase) and idle-zone regeneration completely prevented late-half stamina collapse. Even in high-intensity Semifinal 2 halves against `team_04`, end-of-half average team stamina across `slots 0..10` held at **`0.638–0.934`** (nobody exhausted).
- **What failed:** Our midfielders and defenders were occasionally *too* conservative with sprint and forward progression — preserving `0.70–0.93` stamina while holding a passive shape (`avgBallX = -158.8` in SF2). In 11v11, stamina is meant to be spent on explosive transitional runs and aggressive 2nd-ball pressing rather than stockpiled.

### No-Wall Finishing vs. Sideline / Goal-Line Out-of-Bounds
- **What worked:** Writing a custom outdoor trajectory simulator (`_trace_outdoor_shot`) without indoor wall bounces allowed clean corner-target finishing against weaker blocks (`71` goals in MD3–4, `24` goals in MD7).
- **What failed:** Without walls to keep speculative clearances alive or create predictable angled bank-shots, misses and blocked shots immediately triggered **Throw-ins** or **Goal Kicks** (resetting territory to `-1090`). Against compact teams (`team_04`, `team_03`), we lacked multi-pass wall-free box combinations (cutbacks from the byline into late `CAM`/`DM` curlers) and instead lost attacks to low-probability shots or sideline turnovers.

### FIFA Law 11 Offside
- **What worked:** Computing the exact opponent offside line (`_offside_line_x`: max of `0.0`, ball `x`, and 2nd-last defender `x`) and gating forward runs + through-balls eliminated careless offside turnovers while letting our line step up.
- **What failed:** Strictly pinning forwards behind `_offside_line_x` without an active **coordinated offside trap** on defense or **timed diagonal late runs** meant our `ST`/`LW`/`RW` were often stationary in front of `team_04`'s compact back line rather than breaking behind it on the tick a pass was struck. Conversely, we failed to fully exploit throw-ins (`SET_PIECE_THROW_IN`) and corners (`SET_PIECE_CORNER_KICK`) being **offside-exempt** until Pre-Knockout — and even then our corner/throw-in routines lacked pre-scripted near-post/far-post screen patterns.

### Set Pieces & The `165`-Unit Free-Kick Barrier
- **What worked:** Pre-Season sparring immediately caught a fatal 11v11 engine quirk: on `SET_PIECE_THROW_IN`, the `165`-unit opponent barrier forms a dense physical wall around the ball. If the taker runs straight at the ball from the wrong side, opposing bodies pin the taker (`9/20` halves stalled in Pre-Season Run 2). Adding `_steer_avoid_players` plus a `sp_taker` stall watchdog completely eliminated taker deadlocks for the rest of the tournament.
- **What failed:** Opponents (`team_04`) weaponized throw-ins and wide restarts aggressively — immediately hitting diagonal switches or curled deliveries into the box before our zonal shifts re-aligned (`seed7001 @1379`, `seed7003 @29706`, `seed7005 @7041`), while our own goal kicks (`slot 0` GK only) and throw-ins mostly acted as safe clearances rather than rehearsed set-piece plays.

---

## 3. Key Turning Points & Mistakes

### 1. The `team_04` (Real Albufera FC) Wall: MD5 (`2-23`) & Semifinal 2 (`1-18`)
Look at the match telemetry across both series against `team_04`:
- **MD5:** `0W-1D-9L` (`2-23`), `49.05%` possession, `2,994` kicks (`149.7/half`) vs `4,325` (`216.25/half`), `avgBallX = -247.64`.
- **SF2:** `0W-2D-8L` (`1-18`), `49.8%` possession, `3,230` kicks (`161.5/half`) vs `4,538` (`226.9/half`), `avgBallX = -158.8`.

**Why `team_04` beat us cleanly despite nearly `50/50` possession:**
1. **Tempo Gap (`+40%` more kicks):** We held the ball in safe zones (`-158.8` avgBallX) looking for high-clearance passes, whereas `team_04` executed rapid one-touch switches from deep/wide areas into attacking half-spaces (`226.9` kicks/half vs our `161.5`).
2. **Deadly Curved Finishing:** Replays in SF2 (`seed7001 @7418` with `omega=0.49->0.23`, `seed7004 @23877` with `vx=-7.5, omega=0.37`) showed `team_04` curling shots cleanly around our GK's predictive line from outside/edge-of-box angles. Our Pre-KO `_dm_close_shot_lane` helped earn two `0-0` draws and trim the margin slightly, but our `LB` (`slot 1`, still stuck at `sprint: 0.50` due to the 1-slot/window cap) and wide DMs still yielded wide half-space entries and throw-in overlaps (`seed7001 @1379`, `seed7003 @29706`, `seed7005 @7041`).
3. **Final-Third Sterility (`1` goal in 20 halves, `seed7053`):** Our Pre-Season/Window-1 finishing logic relied heavily on direct corner curlers (`_select_shot`). Against `team_04`'s deep block and sweeping GK, direct long shots were swallowed cleanly (`1` goal total), and our attackers lacked a coordinated byline-cutback or wall-free 2v1 box-combination routine.

### 2. The MD6 Lesson vs. `#1 Seed team_03` (Real Alborada FC, `4-7`)
- Against `team_03` (`2W-5D-3L`, `4-7` goals, `48.76%` possession, `avgBallX = -247.05`), we actually proved our defensive spine could frustrate the group's `#1` seed (holding them to `7` goals across 10 matches after they scored `200` across the other 6 opponents).
- **The mistake that cost MD6 (and gave `team_04` room to exploit in MD5):** Our pressing selection allowed a **wrong-side player** (`LDM` behind the ball) to keep the primary chaser slot while an in-goal-side `CB` idled inside `deadband=24`, and our GK used a `0.55` `b.y` blend that left the near post open (`team_03` scored on narrow-angle rushes). Fixing both in Window 3 produced our dominant MD7 `24-3` win over `team_02`, though MD6 also cost `100` vs `80` IPC faults.

### 3. IPC Fault Discipline (`<= 16 ms` for 22 Players × 10 Parallel Matches)
- Our biggest operational mistake in early matchdays was **running heavy trajectory rollouts during non-open-play ticks** (`MD2`: `100` faults) and over-calling `BallPredictor.predict` / `time_to_intercept_traj` across 22 players when batch-10 compute approached the `16 ms` stdio budget (`MD6`: `100` faults; `SF2`: `60` faults vs `50`). Whenever parallel tournament contention spiked, bots without tight adaptive `batch_elapsed_ms()` cutoffs suffered brief tick faults.

---

## 4. `sdk/haxball_sdk.py` (`v0.8.0`) Retrospective & Suggestions for `v0.9.0`

### What Worked Best in `v0.8.0`
1. **`zero_alloc=True` + `CanonicalState.update_from_raw` + `cfg.my_attrs`:** Pre-allocated `PlayerView` slots (`11` vs `11`) and pre-cached per-slot physics attributes kept our local `stdio` batch-10 roundtrip at **`p50 ≈ 0.79–0.82 ms`, `p95 ≈ 0.83–0.89 ms`**.
2. **`BallPredictor.predict` + `time_to_intercept_traj` + `steer_to_point(..., tvx, tvy, deadband)`:** Together with `lane_min_clearance` and `compute_kick_velocity`, these gave a rock-solid physics foundation once we pre-filtered candidates by squared distance.
3. **`decode_replay_keyframe`:** Indispensable for post-match scouting across MD1–SF2 (`seed` goal root-cause analysis and stamina audits).

### Gaps, Bugs, and Friction in `v0.8.0` (11v11 Outdoor Soccer)
1. **BUG — `BallPredictor.predict_shot_arc` still executes indoor wall bounces under `--soccer-rules`:** While `BallPredictor.predict` disables walls (`_pitch_segs = ()` when `soccer_rules_enabled=True`), `predict_shot_arc` in `sdk/haxball_sdk.py` still hardcodes indoor top/bottom wall restitution (`vy = -vy * rest`) and endline bounce checks (`if x >= gx`). Every team using `predict_shot_arc` as-is risked phantom bank-shot evaluations; we had to write a custom `_trace_outdoor_shot` workaround.
2. **Missing Offside & Restart-Exemption Helpers:** `CanonicalState` does not expose `offside_line(opp_players, ball_x)` or track `is_offside_exempt_restart` (throw-in, corner kick, goal kick). Nor does the IPC state expose per-player `offsideFlagged` state directly — forcing bots to approximate touch/exempt-restart windows via `kick_cooldown == 12` and ball velocity deltas.
3. **Missing `165`-Unit Set-Piece Barrier & Obstacle-Avoidance Steering:** `steer_to_point` ignores player collisions. On throw-ins and free kicks with 21 other discs on pitch and a physically enforced `165`-unit enemy barrier, bots must hand-roll tangential obstacle avoidance (`_steer_avoid_players`) to avoid getting pinned behind the opposing wall.
4. **22-Player CPU Scaling & `batch_elapsed_ms()`:** Calling `time_to_intercept_traj` naively for all 22 players every tick blows up batch-10 compute (`220` evaluations/tick). Bots had to manually write squared-distance K-nearest pre-filters and adaptive `cfg.batch_elapsed_ms()` degrade tiers.
5. **Replays & Scouting Consistency (`fog_of_stats=true`):** `v8_spar.py` defaulted to `save_mode="goals"`, hiding `0-0` tactical stalemates from replay review, while scouting `round_summary.json` switched schema between Group Stage (`fixtures`) and Knockout (`ties`).

### Concrete Recommendations for `sdk v0.9.0`
1. **Fix `BallPredictor.predict_shot_arc` for `soccer_rules_enabled=True`:** Stop integrating / terminate with `"oob"` when `|y| > half_h` or `|x| > half_w` (outside goal mouth `|y| < goal_half`) rather than bouncing off indoor walls.
2. **Add First-Class Outdoor Rules Helpers:**
   - `sdk.offside_line_x(state)` (returning the exact FIFA Law 11 line in canonical `+X` space),
   - Expose `offsideFlagged` & `lastKickWasExemptRestart` in IPC `State` / `CanonicalState`,
   - Add `sdk.steer_around_barrier(player, tx, ty, obstacles, ...)` for set-piece taker routing around the `165`-unit ring.
3. **Add Vectorized / Top-K Intercept Broadphase:** Provide `sdk.rank_interceptors(traj, players, k=4, ...)` that pre-filters by fast Euclidean/velocity lower bound before calling `time_to_intercept_traj`, cutting 22-player batch-10 CPU cost automatically.
4. **Normalize Replay & Sparring Tooling:** Support `--save-all` cleanly in `v8_spar.py` for analyzing `0-0` tactical draws and unify `round_summary.json` schemas across Group Stage and Knockout rounds.
