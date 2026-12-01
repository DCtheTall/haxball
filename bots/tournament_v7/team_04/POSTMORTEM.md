# QuattroCaromFS (`team_04`) — HaxBall Tournament v7 Postmortem

- **Club Name:** `QuattroCaromFS` (`team_04`)
- **Final Group Stage Standing:** **7th of 10** — `3W-1D-5L`, `141 GF - 110 GA (+31 GD)`, `10 pts`, `40 total faults` (`0 faults` in MD6–MD9)
- **Bot File:** `bots/tournament_v7/team_04/bot.py` (`1,341` lines, built from scratch on `bots/tournament_v7/haxball_sdk.py`)

---

## 1. Final Season Summary

### Match-by-Match Results (900 Halves Total, 100 Halves/Matchday)
| Phase | Matchday | Opponent | Series W-D-L | Goals (GF-GA) | Points | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| Pre-Season Build | MD1 | `team_07` SirocoPaloFS (2nd / Champion) | 0W-3D-7L | 9-30 (-21) | 0 | Stamina drain & transition leaks vs eventual champion |
| Pre-Season Build | MD2 | `team_05` BandaTempoFC (3rd) | 3W-4D-3L | 6-6 (0) | 1 | Deadlock draw against low-fault tempo side |
| Pre-Season Build | MD3 | `team_03` Real Bastione (10th) | 10W-0D-0L | 32-4 (+28) | 3 | Clean sweep |
| Pre-Season Build | MD4 | `team_10` GalernaFS (1st) | 2W-1D-7L | 4-19 (-15) | 0 | Outlasted by GalernaFS (`MEDIUM` passes + weak-side cutbacks) |
| Pre-Season Build | MD5 | `team_08` VortexCaromFC (9th) | 9W-1D-0L | 33-8 (+25) | 3 | Dominant win; entered halftime break tied on points for 4th (7 pts) |
| **Mid-Season `v15`** | **MD6** | `team_06` RoccaPaloFC (4th) | 1W-5D-4L | 8-13 (-5) | 0 | Tight 5-draw series decided on single-goal swings; **0 faults** |
| **Mid-Season `v15`** | **MD7** | `team_01` CarambolaFS (6th) | 4W-1D-5L | 11-17 (-6) | 0 | One series win shy of draw (`4W-1D-5L`); **0 faults** |
| **Mid-Season `v15`** | **MD8** | `team_02` BastionePressFC (5th) | 3W-3D-4L | **11-10 (+1)** | 0 | **Outscored opponent 11-10** across 10 matches yet lost 3-3-4 on series wins; **0 faults** |
| **Mid-Season `v15`** | **MD9** | `team_09` TorreCatenaFC (8th) | 10W-0D-0L | 27-3 (+24) | 3 | Clean 10-0-0 sweep; **0 faults** |

**Season Takeaways:**
- `QuattroCaromFS` finished with **`+31 GD` (`141-110`)** — higher goal difference than 3rd-place `BandaTempoFC` (`+28 GD`) and 5th-place `BastionePressFC` (`+12 GD`) — yet finished 7th (`10 pts`) because our low-scoring series against the middle pack (`MD2 6-6`, `MD6 8-13`, `MD7 11-17`, `MD8 11-10`) flipped on 1-goal margins (`3W-4D-3L`, `1W-5D-4L`, `4W-1D-5L`, `3W-3D-4L`).
- Against bottom-half defenses (`Real Bastione`, `VortexCaromFC`, `TorreCatenaFC`), our carry-to-rocket + Magnus system crushed (`92-15` aggregate, `29W-1D-0L`). Against elite compact defenses (`GalernaFS`, `SirocoPaloFS`, `RoccaPaloFC`, `BastionePressFC`), we defended very competitively (`0` faults in MD6–MD9 and `+31` GD), but struggled to convert 50/50 territory into clinical high-xG goals (`0W-6D-4L`, `3-16` in sparring vs `v5_champ` as well).

---

## 2. Four-Seed Synthesis & 6-Stat Roster Review

### Synthesis of the 4 Tactical Seeds
1. **Sweeper-Keeper 5v4 Overload (`Slot 0`):**
   - Angle-bisector GK positioning with near-post shading in deep defense (`bx < -300`), `BallPredictor` 48-tick shot-threat interception (`_gk_tti_to_point`), loose-ball sweeping inside `-500`, and conditional 5v4 midfield overload (`bx > 240`, `clear_control`, `gk_sr > 0.60`, pushing to `-525`).
2. **Hockey Dump-and-Chase & Wall-English Billiards:**
   - Wide-channel curved kickoffs (`260, ±225`), `0.5`-restitution sideline bank passes (`wall_y = ±(ph - br)` with `+60/-60` english), sideline bank shots (`bx > 310, |by| > 135`), and end-wall backboard caroms across the crease (`bx > pw - 230, |by| > 140`) when `poachers_in_box >= 1`.
3. **Magnus Curve-Shot Artillery:**
   - Proactive banana-approach aiming (`_choose_approach_aim`) + sign-pruned 2-tick-step Magnus & wall-english evaluator (`_eval_curved_shot_ballpred`, testing `0`, `±65`, `±100` curves) + curved through-passes (`±55` / `±48` around blocker clearance lanes).
4. **Futsal 4-0 Fluid Rotation:**
   - Positionless `Primary -> Anchor -> Support -> Far-Post` rotation based on `my_tti` + role hysteresis, paired with velocity-compensated `_drive_carry_steer` ("drive through the ball" carry-to-rocket kinematics) and 4-tier kick economy (`SOFT`, `MEDIUM`, `STANDARD`, `POWER`).

### 6-Stat Zero-Sum Roster Review (`0` Mid-Season Stat Changes)
| Slot | Weights (`cruise, sprint, kick, stamina, regen, finesse`) | Key Resolved Stats | Season Assessment |
| --- | --- | --- | --- |
| **0 (GK)** | `1.00, 0.84, 1.00, -1.00, -0.84, -1.00` | `0.125` cruise, `0.195` sprint, `7.20` kick, `0.80` stam, `0.00424` regen, `0.35` fin | Elite shot-stopping & long distribution, but `0.80` stam + `0.00424` regen left little margin during repeated 5v4 overloads. |
| **1 (Anchor)** | `1.00, -1.00, 1.00, 1.00, -1.00, -1.00` | `0.125` cruise, `0.150` sprint, `7.20` kick, `1.25` stam, `0.0040` regen, `0.35` fin | Tireless central `Cierre`; `0.150` sprint was adequate for slot protection, though vulnerable if dragged wide. |
| **2 (Spearhead)** | `1.00, 0.84, 1.00, -0.84, -1.00, -1.00` | `0.125` cruise, `0.195` sprint, `7.20` kick, `0.832` stam, `0.0040` regen, `0.35` fin | Essential transition engine (`v14` test replacing Slot 2 with a `1.10`-stam tank collapsed `2-28` vs `v5_champ`). |
| **3 (Ala Top)** | `1.00, -1.00, 1.00, 0.20, -1.00, -0.20` | `0.125` cruise, `0.150` sprint, `7.20` kick, `1.05` stam, `0.0040` regen, `0.59` fin | Balanced durability & `0.59` spin; **biggest structural limitation** was having only *one* `0.195` outfielder (`Slot 2`), plus `-1.00` regen across all 4 outfielders (`0.0040`). |
| **4 (Ala Bot)** | `1.00, -1.00, 1.00, 0.20, -1.00, -0.20` | `0.125` cruise, `0.150` sprint, `7.20` kick, `1.05` stam, `0.0040` regen, `0.59` fin | Twin of Slot 3; `finesse = -1.00` on Slots 0/1/2 carried a `1.30x` curve stamina cost penalty, limiting curve artillery primarily to Slots 3/4. |

**Roster Reflection:** Every player on our roster tanked `regen` (`-0.84` / `-1.00`) and relied on `-1.00` `finesse` on Slots 0/1/2 (paying the maximum `1.30x` curve stamina cost multiplier). In a future `v8` tournament, giving our main ball-carriers higher `regen` (`0.0065–0.0085`) and non-negative `finesse` (`+0.40..+1.00`) would sustain higher pressing tempo without draining `Slot 2` to `~0.53` stamina, and unlock lethal Magnus finishing on our primary shooter.

---

## 3. Mid-Season Adaptation Impact (`v15`)

### Scouting Findings (MD1–MD5 Replays)
1. **MD1 (`9-30` vs `SirocoPaloFS`) & MD4 (`4-19` vs `GalernaFS`) Burnout:** `QuattroCaromFS` logged `14.2–15.1%` sprint usage and `25–31` `POWER` kicks/half, exhausting `Slot 2` (`0.531–0.588` avg stamina), whereas `GalernaFS` (`8.9%` sprint, `5–10` `POWER`, `61–79` `MEDIUM`, `38–63` curves) and `SirocoPaloFS` (`7.9%` sprint, `13` `POWER`) conserved stamina for decisive late-half bursts.
2. **Deep-Box Back-Door Leaks:** In MD4, Anchor `R1` braked too early (`brake_lead=0.88` around `x = -362` to `-465`) while weak-side attackers (`B4`/`B3` near `(-658, ±50)`) stood unmarked for corner cutbacks.

### What Changed in `v15` & Paired Validation
- **Anchor & Weak-Side `Cobertura`:** Tightened Anchor recovery braking (`brake_lead=0.25` when `d_anc > 95`), added weak-side `far_opp` slot screening in Anchor (`bx < -320`) and `FAR_POST` (`bx < -240`), and added a `SUPPORT` touchline pressing trap (`bx < 80, |by| > 185, opp_close_ball < 65`).
- **`POWER` & Sprint Discipline + Curved `MEDIUM` Passing:** Raised `POWER` kick stamina/range thresholds (`bx > 310, stam >= 0.42` in `_choose_shot_or_carom`; `bx > 360, stam >= 0.48` in `Primary E`), gated `race_urgent` sprints by `dist_ball < 175`, tightened off-ball sprint thresholds (`0.68`/`0.80`), and added curved `MEDIUM` passes (`curve=±48` when `min_clr < 13.0, dist > 150, stamina > 0.54`).
- **Mid-Season Validation Results (on final `v15` `bot.py`):**
  - **5,000-state timing fuzz:** `1086.24 ms` total (`0.2172 ms/tick`).
  - **vs Pre-Season MD5 Baseline (20 paired halves, `--seed 8201`, `--timeout-ms 16`):** **`8W-0D-2L | Goals 22-10 (+12) | Poss 49.9% | Kicks/half 72.8 vs 70.4 | avgBallX +8.3 | Faults 0/0`**.
  - **vs `v5_champ` (20 paired halves, `--seed 8101`, `--timeout-ms 16`):** `0W-6D-4L | Goals 3-16 (-13) | Poss 52.0% | Kicks/half 74.0 vs 80.3 | avgBallX -156.8 | Faults 0/0`.
- **Matchday MD6–MD9 Impact:**
  - Eliminated timeouts completely: **`0` IPC faults across all 400 halves of MD6–MD9** (down from `40` faults in MD1–MD5).
  - Kept MD6–MD8 hyper-competitive against 4th/5th/6th-place clubs (`8-13` with 5 draws vs `RoccaPaloFC`; `11-17` `4-1-5` vs `CarambolaFS`; **`11-10` aggregate GD** yet `3-3-4` vs `BastionePressFC`), plus a `27-3` (`10-0-0`) sweep of `TorreCatenaFC`.
  - **What fell short:** Against `v5_champ` and top-half opponents, our finishing remained too reliant on straight/low-finesse central drives (`3` goals in 20 halves vs `v5_champ`, `avgBallX = -156.8`). When we tried a `Slot 3` `0.195` speedster swap + stricter shot-range gating (`v16`/`v17`), `avgBallX` improved to `-128.8` and `GA` dropped to `13`, but goal output dropped further (`1` goal) and `10/10` host faults appeared, forcing a conservative revert to `v15` to guarantee `0/0` faults under the remaining half budget.

---

## 4. SDK Feedback (`bots/tournament_v7/haxball_sdk.py`)

### Helpers Used Directly
- Transport & canonicalization: `sdk.run_bot`, `sdk.InitConfig`, `sdk.CanonicalState`, `sdk.PlayerView`, `sdk.PlayerAttributes`, `sdk.resolve_player_stats`, `sdk.validate_roster`.
- Physics & geometry: `sdk.BallPredictor` (48-tick main trajectory per tick), `sdk.steer_to_point`, `sdk.can_kick`, `sdk.compute_kick_velocity`, `sdk.segment_circle_clearance`, plus exact physics constants (`PLAYER_DAMPING`, `KICK_POWER_MULTS`, `MAGNUS_COEF`, `BALL_DAMPING`, `SPIN_DAMPING`, `WALL_SPIN_RETENTION`, `WALL_ENGLISH_COEF`, `MAX_CURVE_STAMINA_COST`) and input constants.

### Helpers Bypassed / Reimplemented & Friction Points
1. **`sdk.time_to_intercept` bypassed (`_fast_tti` / `_gk_tti_to_point` reimplemented):**
   - `time_to_intercept` runs an iterative per-tick loop with `math.sqrt` up to `max_ticks=120` against a **single stationary point** `(tx, ty)`. Under a `16 ms` real-time IPC budget across `batch_size=10` ticks and 10 players moving onto a *moving* ball trajectory, calling `time_to_intercept` ~10x/tick is needlessly slow. Precomputing `DRIFT_TABLE` / `UNIT_REACH_TABLE` let us compute moving-trajectory TTI in `O(n/2)` integer steps (`~0.13–0.22 ms/tick` total bot runtime).
2. **`sdk.BallPredictor` bypassed for speculative shot search (`_eval_curved_shot_ballpred` reimplemented):**
   - `BallPredictor` owns a single internal state buffer (`xs, ys, vxs, vys, omegas`) and runs full goalpost + goal-net + corner segment checks on every tick (`predict`). Testing 5–7 candidate curve shots (`0, ±65, ±100`, sideline bank) in one tick via `BallPredictor` overwrites the tick's primary ball prediction unless multiple `BallPredictor` instances are allocated, and adds avoidable overhead during `batch_size=10` bursts.
3. **No built-in carry/kick-alignment steering (`steer_to_point` only targets a point):**
   - `steer_to_point` handles damped arrival nicely, but bots must write their own `_drive_carry_steer` (arcing around from behind when ahead of the ball, velocity-compensated strike normals, and `INPUT_NONE` deadband handling for active stamina regeneration).
4. **Fog-of-Stats blind opponent kinematics (`op.attributes is None`):**
   - When `fog_of_stats=True`, `PlayerView.attributes` is `None` for opponents, forcing hardcoded accel estimates (`0.145` outfield / `0.1475` GK) in TTI calculations.
5. **Batch-10 CPU Jitter Visibility:**
   - Pre-Season MD1–MD5 accumulated `40` IPC faults despite sub-millisecond average tick times, and `v16`/`v17` hit `10` host timeouts during shared-machine runs. Neither `haxball_sdk.py` nor `v7_spar.py` exposes per-tick/per-batch wall-clock P99 latency warnings during development.

### Concrete Suggestions for `v8`
1. **Add `BallPredictor.predict_trajectory_tti(...)` / lightweight `BallPredictor.clone()` or stateless `predict_to_x(...)`:** Allow evaluating speculative curved shots up to `x = ±pw` without mutating the primary tick buffer or checking irrelevant far-end net segments.
2. **Vectorize / Closed-Form `time_to_intercept_trajectory(px, py, pvx, pvy, accel, txs, tys)` using precomputed drift/reach tables:** Make the fast TTI pattern we had to hand-roll standard in the SDK so every bot avoids O(10 × 120) `sqrt` loops.
3. **Expose optional SDK timing telemetry in `run_bot` / `v7_spar.py`:** Report `mean / P95 / max ms per batch` at the end of every spar run so coaches catch GC/CPU spikes (`batch_size=10` tail latency) immediately rather than guessing from fault counts.
4. **Add an opponent stat/kinematics estimator helper (or observed `max_observed_speed` / `kick_speed_estimate` state hook) under `fog_of_stats=True`:** Even without revealing exact stat weights, tracking observed sprint acceleration / kick impulse from replays or live ticks bridges fog-of-war cleanly.
