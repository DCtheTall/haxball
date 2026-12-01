# Tournament v7 Post-Season Postmortem — `team_01` (`CarambolaFS`)

## 1. Season Summary

| Phase / Matchday | Opponent | Score | Record (W-D-L) | Faults | Notes |
|---|---|---:|---:|---:|---|
| MD1 | `team_10` GalernaFS | 5–35 | 0-1-9 | 0 | 52.98% poss, crushed in box cutbacks (`29/35` goals with `>=2` defenders behind `-500`) |
| MD2 | `team_09` TorreCatenaFC | 25–7 | 8-2-0 | 0 | High `avgBallX (+168.58)` dominant rotation |
| MD3 | `team_08` VortexCaromFC | 54–6 | 10-0-0 | 0 | Relentless curve/billiard barrage |
| MD4 | `team_07` SirocoPaloFS | 15–28 | 1-1-8 | 0 | 49.2% poss; near-post & corner cutbacks exposed flat GK angle |
| MD5 | `team_06` RoccaPaloFC | 21–20 | 5-0-5 | 0 | 50.24% poss; draw on points, trailed on tiebreak |
| **Halftime (MD1–MD5)** | **500 Halves** | **120–96 (+24)** | **2W-1D-2L (7 pts)** | **0** | **5th place, 2 GD outside Top-4** |
| MD6 | `team_05` BandaTempoFC | 8–11 | 3-3-4 | 0 | Tight tactical loss (`-3` GD across 10 halves) |
| MD7 | `team_04` QuattroCaromFS | 17–11 | 5-1-4 | 0 | Mid-season defense + clear upgrades flipped close series |
| MD8 | `team_03` Real Bastione | 34–11 | 8-1-1 | 0 | Comfortable offensive dominance |
| MD9 | `team_02` BastionePressFC | 19–22 | 2-4-4 | 0 | Narrow `-3` GD loss (4 draws) kept us from Top-4 |
| **Final Standings (MD1–MD9)** | **180 Team Halves** | **198–151 (+47)** | **4W-1D-4L (13 pts)** | **0** | **6th place · #3 offense (`198 GF`) · Zero IPC faults** |

## 2. Tactical Synthesis (4 Seeds) & 6-Stat Roster Review

### 4-Seed Strategy Synthesis
`CarambolaFS` (`bots/tournament_v7/team_01/bot.py`) was built from scratch on top of `bots/tournament_v7/haxball_sdk.py`, synthesizing all four exploration seeds:
1. **Futsal 4-0 Fluid Rotation:** Positionless `carrier_slot` + `fixo_slot` + `top_rot` / `bot_rot` interchange with `brain.sticky_carrier` attacking-half hysteresis (`bx > -120`), half-space support lanes (`y ~ +-95..145`), cutback pivot passes (`pass_cut_ticks = 45`), and far-post (`Segundo Palo`) weak-side runs.
2. **High-Press Gegenpressing & Stamina Waves:** Turnover detection via `prev_opp_kick_cd` edge tracking (`brain.gegenpress_ticks = 95`), pressing triggers (`bx > -60`), and `INPUT_NONE` idle deadbands on off-ball anchors (`home_db = 12.0` for GK when `ref_x > 80`, `dist_f <= 12.0`, `dist_r <= 13.0`) to capture idle regen bursts without sacrificing structure.
3. **Hockey Dump-and-Chase & Wall-English Billiards:** Compensated sidewall bank shots (`(pw, +-2.65 * ph)`) for `250 < bx < 550`, box rebound rockets (`bx >= 330`), and same-side flank wall clears (`tx_ball < -340`) to escape defensive pressure cleanly.
4. **Magnus Curve-Shot Artillery:** 2-tick step curved raycaster (`_fast_curve_trace_goal`) evaluating `tiers x _CURVE_CANDIDATES` `(0, -60, 60, -100, 100)` via `sdk.compute_kick_velocity`, wall-english restitution (`0.50` spin retention, `0.08` wall english), and opponent GK travel margin (`_point_tti`), paired with an `O(1)` octant PD velocity controller (`_pd_steer`) and `_compute_approach_point` velocity compensation.

### 6-Stat Roster Review (`ROSTER`)
We kept Roster `R0` across both halves of the season (`sdk.validate_roster` verified, sum = `0.0` per player):
- **Slot 0 (GK):** `{"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -1.00, "regen": -0.84, "finesse": -1.00}` (`0.195` dive, `7.20` kick, `0.80` stamina, `0.00424` regen).
- **Slot 1 (Fixo):** `{"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 1.00, "regen": -1.00, "finesse": -1.00}` (`1.25` Titan stamina anchor, `7.20` kick).
- **Slots 2, 3, 4 (3 Fluid Curlers):** `{"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40}` (`1.10` stamina, `7.20` kick, `0.53` max spin impulse).

**Why we kept `R0` after Mid-Season A/B roster experiments:**
- Testing a 1-slot `Slot 2 -> 0.195` sprint sweeper (`0.80` stamina, `0.25` spin) dropped Slot 2 average stamina to `0.595` (`min=0.00`) despite `24.9` kicks/half, reducing offensive output (`9–25` vs `v5_champ`, `9 GF` over 20 halves).
- Testing a 1-slot `Slot 1 -> 0.177` sprint / `0.98` stamina Fixo lost box-duel resilience and degraded A/B performance against our MD5 baseline (`18–22` vs `20–19`).
- **Takeaway:** Three `1.10 / 0.53` curlers powered our #3 league attack (`198 GF` over 900 halves), while `Slot 1`'s `1.25` stamina prevented fatigue drop-offs on box tackles/clearances. However, having `-1.00` sprint (`0.150`) across all 4 outfielders did cap recovery speed against elite transition sides like `GalernaFS` and `SirocoPaloFS`.

---

## 3. Mid-Season Adaptation Impact & Final Placement Analysis

### What Replay Scouting Diagnosed (MD1, MD4, MD5)
Inspecting `SNAPSHOT_V3` keyframes and `inputsB64` in the sanitized MD1–MD5 replays uncovered four concrete defensive bugs behind our `96 GA` in MD1–MD5:
1. **Rotator Abandonment in `step_fn`:** `deep_defense = bx < -180.0 and (min_opp_t + 5 < min_my_out_t)` flipped `False` whenever any defender approached the ball inside our box, sending both rotators upfield to `-60` / `-20` while opponents overloaded 3v2 (`29/35` conceded vs GalernaFS, `25/28` vs SirocoPaloFS).
2. **Flat GK Positioning & Stamina Drain:** `ref_y * (gh - 15) / ph` (`0.281 * ref_y`) left near-post shots wide open (`avg_gk_y_err = 33.2–40.9 px`), while wide `shot_t` bounds (`|pys| <= gh + 28`) burned GK stamina down to `0.01–0.09`.
3. **Forced Blind GK Kick:** When `_evaluate_contact_kick` returned `(-1, 0)` to avoid an own goal, the GK `else:` branch still sent `sdk.INPUT_RIGHT | sdk.INPUT_KICK`, causing `9.1–12.8` panic kicks/half (vs `1.4–3.6/h` for top GKs).
4. **Cross-Box Clearances & Corner-Pin Stalls:** Defenders trapped in `bx < -400` waited for `dir_x > 0.32` and aimed default clears through `cand_y = 0.0` across our own box.

### Mid-Season Fixes Shipped (`v7_d1`) & Validation
- Fixed GK `tier < 0` fallback to steer goal-side behind the ball without kicking; gated GK kicks on `dir_x > 0.12` or safe sidewall clears; introduced depth-aware near-post `y_scale = 0.34 + 0.30 * closeness`; tightened `shot_t` (`|pys| <= gh + 16`) and tiered sprint stamina floors (`0.14` on-frame / `0.32` otherwise).
- Added `box_lock = deep_defense or (bx < -360.0 and min_opp_t <= 28)` so weak-side rotators lock the far-post/cutback lane (`max(-pw + 88, min(-430, bx + 80))`, `side_y * 56`) instead of fleeing upfield, while ball-side rotators offer a sidewall outlet (`max(-380, min(-210, bx + 260))`, `side_y * 135`).
- Added `bx < -400` corner/box escape kicks and same-side flank clearances (removing `cand_y = 0.0` clears in `tx_ball < -340`).
- **Paired Gates (`--timeout-ms 16`):**
  - vs MD5 Baseline (`20` halves): `5W-1D-4L | Goals 20-19 (+1) | Poss 50.6% | avgBallX +13.1 | Faults 0/0` (GK `min_stam` rose `0.01 -> 0.21`; GK kicks dropped `7.6/h -> 5.8/h`).
  - vs `v6_champ` (`20` halves): `0W-1D-9L | Goals 8-24 (-16) | Poss 50.1% | avgBallX -141.1 | Faults 0/0`.

### Why We Finished 6th (`198–151, +47 GD, 13 pts, 0 Faults`)
- **What Improved (MD6–MD9):** Conceded goals dropped sharply from `96 GA` in MD1–MD5 (`19.2 GA/fixture`, `1.92 GA/half`) down to **`55 GA` in MD6–MD9 (`13.75 GA/fixture`, `1.375 GA/half`)** — a **28% reduction in goals conceded** (`17–11` win over `QuattroCaromFS`, `34–11` vs `Real Bastione`), while maintaining **0 IPC faults across all 180 halves** (one of only two teams in the league with zero faults!).
- **Why We Missed Top-4 by 2–3 Points:** Tight mid-table coin-flips in MD6 (`8–11` vs #3 `BandaTempoFC`, `3W-3D-4L`) and MD9 (`19–22` vs #5 `BastionePressFC`, `2W-4D-4L`) came down to `0.150` sprint outfielders losing footraces on defensive transitions and trailing `TrivelaScatto`/`GalernaFS`-level box cutback finishing against disciplined low blocks (`BandaTempoFC` conceded only `83 GA`). Against the top-2 (`SirocoPaloFS` `278 GF`, `GalernaFS` `42 GA`), our 2v2/3v2 midfield rotation generated plenty of chances (`198 GF`, #3 overall) but still leaked ~1.38 GA/half in scramble situations.

---

## 4. SDK Feedback (`bots/tournament_v7/haxball_sdk.py`)

### Used vs. Bypassed / Reimplemented
- **Directly Used:**
  - `run_bot`, `validate_roster`, `resolve_player_stats`, `PlayerAttributes`, `CanonicalState`, `InitConfig`, `BallView`, `PlayerView`
  - `BallPredictor` (reused single instance across ticks with `max_ticks=64, stop_on_goal=True`)
  - `can_kick`, `compute_kick_velocity`, `make_input`, `steer_to_point` (used for GK, Fixo, and off-ball Rotators), and physics constants (`MAGNUS_COEF`, `BALL_DAMPING`, `SPIN_DAMPING`, `INPUT_*`, `KICK_TIER_*`).
- **Bypassed / Reimplemented for Performance & Control:**
  - **`time_to_intercept`:** Bypassed in favor of `_fast_tti` and `_point_tti` using precomputed `_DAMP_POW` / `_COAST_TABLE` lookup tables over sparse `_SAMPLE_TICKS` (`(1, 2, 3, ..., 60)`). Calling `sdk.time_to_intercept` per player (10 players x up to 60 ticks with `math.sqrt` per tick) inside a 10-match parallel batch (`batch-10` sharing one `16ms` IPC budget!) is prohibitively expensive.
  - **`steer_to_point` on Carrier/Receiver:** Bypassed in favor of `_pd_steer` (velocity-target PD controller with `arrive_tau` scaling) so ball carriers accelerate smoothly through an approach vector rather than decelerating/stopping prematurely at `arrive_radius` or coast-stopping (`brake_lead=1.0`) before contact.
  - **`segment_circle_clearance`:** Replaced with an inline `_lane_block_score` that projects opponent positions forward by `op.vx * 4.0, op.vy * 4.0` and sums weighted soft blockage across multiple blockers instead of returning only min signed distance.
  - **Curved-Shot Raycasting:** `BallPredictor` only models spin-less/single-trajectory rolling (`state.ball` prediction); testing `(tier, curve)` combinations on contact required writing a dedicated 2-tick step `_fast_curve_trace_goal` with wall bounces and english.

### Friction & Performance Bottlenecks Hit
1. **Batch-10 `16ms` IPC Timeout vs Per-Match Timeout:** `run_bot` receives up to 10 concurrent match states in one batched NDJSON call sharing a single `16ms` wall-clock budget (~`1.6ms` per match state, and much tighter if Python's cyclic GC pauses or multiple matches trigger curve evaluations simultaneously). Notice half the teams in the league suffered 40–160 faults!
2. **`BallPredictor` Allocation / No Multi-Shot Rollout API:** `BallPredictor.predict(...)` writes into `self.xs`/`self.ys` for the current ball state, so evaluating candidate `compute_kick_velocity(...)` kicks requires either mutating/restoring predictor state or reimplementing Magnus + wall-english physics in user code.
3. **`can_kick` vs Approach Velocity / Kick-Through:** `steer_to_point` lacks a velocity-matching / pass-through mode (`target_vel`), forcing every competitive bot to reimplement a velocity-space PD controller to hit moving balls cleanly.

### Concrete Suggestions for `v8`
1. **Vectorized / Cython / Rust-Backed Fast `batch_tti` & `predict_kick_arc`:** Expose an `O(1)` closed-form or table-backed `fast_tti` (and `predict_ball_with_spin(x, y, vx, vy, omega, step=2)`) directly in `haxball_sdk.py` so every bot doesn't duplicate physics constants (`0.96`, `MAGNUS_COEF`, `WALL_SPIN_RETENTION`, `WALL_ENGLISH_COEF`) or burn ms in pure-Python loops.
2. **Target-Velocity Steering (`steer_with_velocity`):** Add a `target_vx, target_vy` or `arrive_tau` mode to `steer_to_point` so ball-approach and one-touch shots don't require custom PD controllers.
3. **Explicit GC & Batch-Budget Guidance in `run_bot`:** Document the batch-10 shared-16ms budget clearly in `haxball_sdk.py` / `README.md`, and optionally provide a lightweight `preallocate=True` / `gc_between_batches` hook or per-batch latency warning in `v8_spar.py`.
4. **Typed Precomputed `my_attrs` on `InitConfig`:** Populate `cfg.my_attrs: list[PlayerAttributes]` out of the box (mirroring `p.attributes`) and expose `state.ball_speed` / `p.stamina_ratio` directly as C-level/slot properties so bots skip boilerplate `MatchBrain` attribute caching.
