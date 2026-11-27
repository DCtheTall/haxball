# Coaching Postmortem — `team_16` (`DasherboardDynamo`)

**Tournament:** `tournament_v1` (16-Team Pure-Heuristic 5v5 HaxBall Championship, `huge` stadium)  
**Final Finish:** **Quarterfinals** (Won Round of 16 `2W-7D-1L [3-2]` vs `AtleticoTriangulo`; Lost QF 1 `0W-6D-4L [0-4]` vs eventual Champion `AtleticoCholismo`)  
**Protocol Reliability:** **0 faults** across all 20 tournament matches (and 0 faults across all 220 pre-tournament + between-round evaluation matches).

---

## 1. Tournament Result & Telemetry Summary

### Overall Tournament Record
| Round | Opponent | Record (W-D-L) | Goals (GF-GA, GD) | Avg Kicks (Us vs Opp) | Avg Possession (Us vs Opp) | Avg Ball X (Our Attack Dir) | Faults |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Round 1 (R16)** | `team_01` AtleticoTriangulo | **2W-7D-1L** | **3-2 (+1)** | 71.3 vs 68.3 | 5571 vs 4994 (**52.7%**) | `-16.9` | 0 |
| **Round 2 (QF 1)** | `team_08` AtleticoCholismo (Champion) | **0W-6D-4L** | **0-4 (-4)** | 72.7 vs 72.5 | 5720 vs 4888 (**54.0%**) | **`-75.7`** | 0 |
| **Total** | **2 Ties (20 Matches)** | **2W-13D-5L** | **3-6 (-3)** | **72.0 vs 70.4** | **5645 vs 4941 (53.3%)** | **`-46.3`** | **0** |

### Match-by-Match Telemetry Breakdown

#### Round 1 (R16) vs `AtleticoTriangulo` (`team_01`) — Won `2W-7D-1L [3-2]`
- **Leg 1 (Blue, attacking `-X`):** `2W-3D-0L [3-1]` — Avg Kicks: `70.4` vs `65.4`; Avg Possession: `5706` vs `4787` (**54.4%**).
  - Wins: Seed 1101 (`1-0`, poss `5624-4822`, ball `+17.6` in our attack dir) and Seed 1105 (`1-0`, poss `5417-5028`, ball `+82.8`).
  - Draw with goals: Seed 1102 (`1-1`, poss `5121-5087`, ball `-113.8`).
  - Scoreless draws: Seed 1103 (`0-0`, poss `6472-4212`, ball `+155.2`), Seed 1104 (`0-0`, poss `5898-4785`, ball `-213.6`).
- **Leg 2 (Red, attacking `+X`):** `0W-4D-1L [0-1]` — Avg Kicks: `72.2` vs `71.2`; Avg Possession: `5435` vs `5201` (**51.1%**).
  - Loss: Seed 1104 (`0-1`, poss `5033-5414`, ball `+19.0`).
  - Scoreless draws: Seeds 1101 (`-25.6`), 1102 (`-60.4`, poss `5958-4725`), 1103 (`-38.4`), 1105 (`-12.0`).

#### Quarterfinal 1 (QF 1) vs `AtleticoCholismo` (`team_08`) — Lost `0W-6D-4L [0-4]`
- **Leg 1 (Red, attacking `+X`):** `0W-3D-2L [0-2]` — Avg Kicks: `72.2` vs `68.6`; Avg Possession: `6052` vs `4534` (**57.2%**); Avg Ball X: **`-59.5`**.
  - Losses: Seed 2101 (`0-1`, poss `5955-4489`, ball **`-203.6`**) and Seed 2105 (`0-1`, poss `5466-4979`, ball `+4.6`).
  - Scoreless draws: Seed 2102 (`0-0`, poss **`7525-3156` [70.5%]**, kicks `35-47`, ball `-32.2`), Seed 2103 (`0-0`, ball `-38.4`), Seed 2104 (`0-0`, ball `-28.0`).
- **Leg 2 (Blue, attacking `-X`):** `0W-3D-2L [0-2]` — Avg Kicks: `73.2` vs `76.4`; Avg Possession: `5387` vs `5241` (**50.7%**); Avg Ball X (in our attack dir): **`-91.8`**.
  - Losses: Seed 2102 (`0-1`, poss `4959-5695`, ball `-57.2`) and Seed 2104 (`0-1`, poss **`6125-4316`**, ball **`-260.8`**).
  - Scoreless draws: Seed 2101 (`0-0`, poss `6265-4418`, ball `-177.8`), Seed 2103 (`0-0`, ball `+14.4`), Seed 2105 (`0-0`, ball `+22.5`).

**Key Telemetry Headline:** In QF 1, `DasherboardDynamo` won possession in **7 of 10 matches** (including **3 of our 4 losses** and a 70.5% possession draw in Seed 2102), yet the ball averaged **`-75.7` units in our own defensive half** and we failed to score a single goal (`0-4`). Across the entire tournament, we scored **0 goals in 10 Red matches** (`0W-7D-3L [0-3]`) and all **3 goals in 10 Blue matches** (`2W-6D-2L [3-3]`).

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`DasherboardDynamo` (`bots/tournament_v1/team_16/bot.py`) was engineered around a hybrid philosophy combining **Major Arena Soccer League (MASL) Indoor Boards-Play** with a **5v5 Futsal 1-2-1 Diamond & 5-Second Counter-Pressing**:

1. **Restitution-Exact Dasherboard Play (MASL Signature):**
   - Because HaxBall `huge` has solid walls with `BALL_WALL_RESTITUTION = 0.5`, we treated the side and end boards as an "extra player."
   - **`compute_sideline_bank_point`:** Computes the exact restitution-corrected bounce point (`x_bounce = bx + (tx - bx) * d_in / (d_in + d_out / 0.5)`) to bounce passes around pressing defenders into streaking wingers whenever direct lanes are blocked (`blk >= 0.42`).
   - **Sideline Bank-Shot Scanner (`select_best_shot_target`):** Scans 7 direct goalmouth targets (avoiding the `8`-unit goalposts and predicting opponent GK lateral reach) and falls back to a 1-bounce sideline bank-shot toward the far corner when wide (`bx > 320, |by| > 145`) and direct lanes are clogged.
2. **Dynamic 1-2-1 Diamond Formation & Roles:**
   - **Sweeper-Keeper (GK):** Sticky role with exact angle-bisector + ellipse-depth positioning (`gk_angle_bisector_pos`), full trajectory shot-interception (`traj`), box sweeping when fastest to loose balls, and zero-hesitation safe clearing.
   - **Primary Ball-Winner / Carrier:** Exact kinematics time-to-intercept (`DRIFT_FACTOR` / `REACH_RADIUS` tables up to 56 ticks) with hysteresis, `velocity_compensated_kick_dir` for true moving-ball strikes, diagonal kickoff symmetry-breaker, and anti-own-goal ray validation (`is_kick_own_goal_risk`).
   - **Balanced High-Pivot / Box-Guard Fixo:** Acts as our central defensive anchor (`max_x = 80` defending), actively marking the deepest opponent striker in our half; steps into a balanced High-Pivot (`x = 210..305`) during deep attacking sieges (`bx > 440`) to recycle rebounds.
   - **Two Alas (Weak-Side Back-Post Poacher & Ball-Side Screener/Trapper):** Weak-side Ala makes blind-side runs to the far post with velocity-compensated one-timer alignment (`ball_coming_to_me`); ball-side Ala offers wide board-pass outlets, penalty-spot cutback targets, live-shot rebound crashes, and MASL dasherboard traps during 36-tick counter-press windows.
3. **Between-Round Scouting Adaptation (`v4 -> v5` for QF 1 vs `AtleticoCholismo`):**
   - From `replays/tournament_v1/round_1/round_summary.json`, we scouted that `AtleticoCholismo` averaged **~81.7 kicks/match** (high-tempo direct counter-attacking low block) and conceded both of its Round 1 goals when `Albion Bait FC` pinned them deep (`avgBallX` `+184.87` and `+92.71`).
   - In `v5`, we tried to crack their low block by: (a) prioritizing passes over mediocre shots (`bx < 460` and `shot_openness < 0.72 -> pass`), (b) widening cross-box tap-in triggers (`abs(by) > 52`, `lead_x > 335`), (c) allowing deeper backward corner cutbacks (`min_dx = -260`), (d) expanding Fixo's anti-counter striker-marking threshold (`ox < -75`), and (e) adding tight-angle box deflection drives (`bx > 420`).

---

## 3. Research & Web Search Sources

We used **4 / 10** pre-tournament web searches and **1 / 1** between-round web search (**5 total**):

1. **`MASL indoor arena soccer boards play wall pass rebound bank shot tactics`**
   - *Key sources/concepts:* Baltimore Blast & MASL coaching breakdowns on treating dasherboards as an "extra player"—specifically the **solo wall pass (give-and-go off the boards)**, **board bank shots to bypass pressing traps**, and **around-the-corner end-wall rebound feeds** to the back post.
   - *Code translation:* `compute_sideline_bank_point` (restitution-corrected `0.5` bounce geometry), sideline bank-pass evaluation, sideline bank-shot on goal, and corner cutback feeds.
2. **`5v5 futsal 1-2-1 diamond vs 2-2 box formation rotation pressing tactics`**
   - *Key sources/concepts:* FutsalTA, Total Football Analysis, and FutsalGuide on **1-2-1 Diamond (Fixo, 2 Alas, Pivot)** vertical depth vs 2-2 Box width, using the Pivot as a wall for third-man runs, and ball-side Ala pressing traps with weak-side balancing.
   - *Code translation:* Dynamic 1-2-1 Diamond role assignment (`best_gk`, `best_prim`, `fixo_slot`, `ala_top`, `ala_bot`) with hysteresis and anti-clumping separation.
3. **`futsal indoor soccer goalkeeper positioning angle cutting sweeping 1v1`**
   - *Key sources/concepts:* Elite Sport Keepers & futsal GK geometry—the **Bisector Rule** (splitting the angle to both goalposts rather than centering on the goal), **Ellipse Depth Control** (stepping out centrally, dropping deeper when wide), and controlled box sweeping.
   - *Code translation:* `gk_angle_bisector_pos` with `wide_factor` depth attenuation and trajectory-based shot interception.
4. **`futsal indoor soccer counter-pressing transition screening picks back post tap-in tactics`**
   - *Key sources/concepts:* SportsLabTools, Forma Coach Hub, and CoachTruly on the **5-second counter-press disorientation window** after a turnover, blind-side weak-side runs, and **back-post tap-ins** that collapse the GK laterally.
   - *Code translation:* `had_control_ticks` (36-tick counter-press window), `attack_shot_live` rebound-crash, and `ball_coming_to_me` velocity-compensated far-post one-timer alignment.
5. *(Between-Round)* **`how to break down Cholismo compact low block defense futsal indoor soccer wall passes cutbacks overload`**
   - *Key sources/concepts:* FIFA Training Centre, Coaches' Voice, and Sparkle Soccer Academy on dismantling Diego Simeone-style low blocks via **flank overloads**, **third-man wall passes**, and **hard, low cutbacks** to the penalty spot away from crowded central traffic.
   - *Code translation:* `v5` low-block pass-over-shot logic (`shot_openness < 0.72`), expanded corner cutbacks (`min_dx = -260`), and tighter back-post tap-in triggers.

---

## Between-Round Scouting Adjustments & Measured Impact

### Pre-QF Adjustment (`v4 -> v5`, targeting `AtleticoCholismo` `team_08`)

#### 1. Round 1 Scouting & Between-Round Research (`1 / 1` Search)
- **Round 1 Scouting (`replays/tournament_v1/round_1/round_summary.json`):**
  - `AtleticoCholismo` (`team_08`) edged `Albion Bait FC` `3W-7D-2L [3-2]` in 12 matches (1 sudden-death tiebreaker).
  - **Key tendency spotted:** High-kick, direct counter-attacking low block averaging **~81.7 kicks/match** (vs our `71.3` kicks/match in R1). Both of `AtleticoCholismo`'s Round 1 concessions occurred when `Albion Bait FC` sustained deep attacking territory (`avgBallX = +184.87` and `+92.71` in `AtleticoCholismo`'s half).
  - **Own-team R1 gap spotted:** We dominated possession (`52.7%`) and won `2W-3D-0L [3-1]` as Blue, but went `0W-4D-1L [0-1]` as Red despite `51.1%` possession—suggesting we were firing too many blocked central shots into compact defenses instead of working cutbacks/far-post tap-ins.
  - **Scouting blind spot:** Our replay script inspected `keyframes` expecting plain JSON dicts, encountered compressed `stateB64`, and stopped at `round_summary.json` aggregates rather than decoding exact player coordinates or defensive line height.
- **Between-Round Web Search (`1 / 1`):**
  - Query: `how to break down Cholismo compact low block defense futsal indoor soccer wall passes cutbacks overload`
  - Core takeaway applied: Dismantle a compact *Cholismo* low block by avoiding shots into crowded central traffic, pulling the block laterally via patient passing, and finishing with **hard low cutbacks from the corner/endline** and **weak-side back-post tap-ins**, while maintaining strict anti-counter discipline.

#### 2. Exact Code & Parameter Adjustments Made (`v4 -> v5` in `bots/tournament_v1/team_16/bot.py`)
1. **Pass-Over-Shot Low-Block Patience (`in_shoot_zone`):** Added a new pass-priority branch when `bx < 460.0 and shot_openness < 0.72 and pass_target_slot != -1 and best_pass_val > 1.12`, instructing `Primary` to pass rather than shoot into a compact block (previously only passed when `shot_openness < 0.42`).
2. **Widened Cross-Box Back-Post Tap-In Window:**
   - Lowered `Primary`'s cross-box tap-in trigger from `abs(by) > 62.0` to `abs(by) > 52.0`.
   - Lowered pass-finder tap-in thresholds from `lead_x > 360.0`, `abs(lead_y - opp_gk[1]) > 64.0`, `abs(by - lead_y) > 95.0` to `lead_x > 335.0`, `abs(lead_y - opp_gk[1]) > 60.0`, `abs(by - lead_y) > 90.0` (and increased tap-in bonus from `+3.2` to `+3.5`).
3. **Deeper Attacking-Corner Cutbacks:** Expanded `in_attack_corner` pass search `min_dx` from `-190.0` to `-260.0` (and `lead_x > pitch_hw - 300.0`, bonus `+4.4` vs `+4.2`) so pinned wingers could cut the ball back to the penalty-spot Ala or High-Pivot Fixo.
4. **Earlier Anti-Counter Marking (Fixo Box-Guard):** Widened Fixo's deepest-striker threat scan from `ox < bx - 35.0 and ox < -105.0 and abs(oy) < 185.0` to `ox < bx - 30.0 and ox < -75.0 and abs(oy) < 190.0`.
5. **Tight-Angle Box Rebound Drives (Alas):** Added an opportunistic one-timer kick condition for Alas inside `bx > 420.0` whenever `hits_goal and abs(y_goal) <= safe_goal_y + 10.0 and vx_a > 1.65`.

#### 3. Pre-QF 20-Match Validation Results (`20 / 20` Matches, `0` Faults)
| Validation Matchup (`--batch-size 10 --timeout-ms 250`) | Side | Record (W-D-L) | Goals (GF-GA) | Faults | Interpretation at the Time |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `v5` vs `v4` (Self-Play) | Red | `2W-6D-2L` | `3-3` | `0` | Higher Red scoring (`3` GF in 10m), dead even vs `v4`. |
| `TeamBetaHeuristic` vs `v5` (Sparring) | Blue | `1W-6D-3L` | `1-3` | `0` | Slight win improvement vs `v4` Blue (`0W-8D-2L [0-2]`), **but `-2` GD was an unheeded warning sign**. |

#### 4. Measured Tournament Impact: Round 1 (`v4`) vs. QF 1 (`v5`)
| Metric | Round 1 (`v4` vs `AtleticoTriangulo`) | QF 1 (`v5` vs `AtleticoCholismo`) | Delta (`v5 - v4`) |
| :--- | :---: | :---: | :---: |
| **Record (W-D-L)** | `2W-7D-1L` | `0W-6D-4L` | `-2W, -1D, +3L` |
| **Goals (GF-GA, GD)** | `3-2 (+1)` | `0-4 (-4)` | `-3 GF, +2 GA (-5 GD)` |
| **Avg Possession (Ticks / %)** | `5571 vs 4994` (`52.7%`) | `5720 vs 4888` (`54.0%`) | `+149 ticks (+1.3%)` |
| **Avg Kicks (Us vs Opp)** | `71.3 vs 68.3` | `72.7 vs 72.5` | `+1.4 kicks` |
| **Avg Ball X (Our Attack Dir)** | `-16.9` | **`-75.7`** | **`-58.8` units deeper in own half** |
| **Faults** | `0` | `0` | `0` |

**Honest Assessment — What Helped vs. What Backfired:**
- **What Helped (Marginally):** Possession rose from `52.7%` to `54.0%` (peaking at `70.5%` in QF Leg 1 Seed 2102), and our GK + expanded Box-Guard Fixo still forced `6` scoreless draws against the eventual Champion (`0` faults).
- **What Backfired (Decisively):**
  1. **Sterile Pass-First Patience Fed Cholismo's Traps:** Raising the pass-over-shot threshold to `shot_openness < 0.72` and widening backward corner cutbacks to `min_dx = -260` stripped `v5` of vertical shot pressure. Instead of pinning `AtleticoCholismo` deep like `Albion Bait FC` had done in R1, `v5` recycled passes sideways/backward into Cholismo's mid-block—causing our territory (`avgBallX`) to collapse by **`-58.8` units** (`-203.6` in Leg 1 Seed 2101 and `-260.8` in Leg 2 Seed 2104) while we scored **`0` goals in 10 matches**.
  2. **Out-Scouted on Our Signature Mechanic:** While we tried to become more patient, `AtleticoCholismo` explicitly scouted our R1 wall-play and added **wall-angle rebound coverage** (per `README.md`), neutralizing our sideline bank-passes and turning our corner recycles into counter-attacking turnovers.
  3. **Ignored Validation Gate:** Shipping `v5` after a `0` GD self-play tie (`3-3` vs `v4`) and a `-2` GD sparring loss (`1-3` vs `TeamBetaHeuristic`) was a coaching mistake; a neutral/negative validation patch should have been rolled back or re-tuned before QF 1.

---

## 4. What Strategies Worked (and Why)

1. **Zero-Fault, High-Throughput Physics Engine & Kinematics (`0` Faults in 240 Total Matches):**
   - Precomputed `DRIFT_FACTOR` / `REACH_RADIUS` tables, 8-way PD steering (`steer_to_point`), and exact damped trajectory prediction ran at ~4,500–6,600 ticks/sec in 10-match batches with zero timeouts or protocol errors.
2. **Possession Control & Defensive Solidity Against Peer Heuristics:**
   - Across both tournament rounds, we controlled **53.3% average possession** (`52.7%` vs `AtleticoTriangulo`, `54.0%` vs `AtleticoCholismo`) and won possession in **15 of 20** tournament matches.
   - In pre-tournament sparring (`200` matches), our architecture crushed RL (`TeamAlphaRL`: up to `8W-1D-1L [12-1]`), `GoalieBot` (`10W-0D-0L [30-0]`), and `TeamAlphaHeuristic` (`12W-18D-0L`, including back-to-back `5W-5D-0L` clean-sheet runs), while playing `TeamBetaHeuristic` to a tight `4W-12D-4L [5-4]` split in `v3`.
3. **Round 1 Edge Over `AtleticoTriangulo` (`2W-7D-1L [3-2]`):**
   - Against a 3-1 Pivot passing team, our **angle-bisector GK + Box-Guard Fixo** held them to just 2 goals in 10 matches, while our **dasherboard bank-passes and back-post runs** produced 3 goals on Blue (`1-0`, `1-1`, `1-0`) to advance cleanly without needing a tiebreaker.
4. **Zero-Hesitation GK Clearing (Lesson Learned from `v2` -> `v3`/`v4`):**
   - Removing conditional GK kick hesitation in `v3` immediately eliminated point-blank box turnovers and stabilized our clean-sheet rate (13 draws and 14 clean sheets in 20 tournament matches).

---

## 5. What Strategies Led to Unfavorable Results (and Why) + Lessons for Future Tournaments

### Why We Were Shut Out `0-4` by `AtleticoCholismo` in QF 1
1. **Our `v5` "Patient Low-Block Passing" Backfired Into Their Touchline Traps:**
   - The telemetry is damning: in QF 1 we had **54.0% possession** (and **57.2% as Red**, including **70.5%** in Seed 2102!), yet the ball averaged **`-75.7` units in our own half** (`-203.6` in Leg 1 Seed 2101; `-260.8` in Leg 2 Seed 2104).
   - Raising the pass-over-shot threshold (`shot_openness < 0.72`) and expanding corner cutbacks backward (`min_dx = -260`) made `v5` **reluctant to shoot or drive vertically** and caused it to recycle passes sideways/backward into `AtleticoCholismo`'s compact mid-block. Worse, `AtleticoCholismo` explicitly scouted our Round 1 replays and added **wall-angle rebound coverage**, turning our predictable sideline bank-passes into instant turnovers!
2. **Insufficient Between-Round Validation & Ignored Warning Sign:**
   - In our 20-match between-round test, `v5` went `2W-6D-2L [3-3]` in Red self-play vs `v4` and `1W-6D-3L [1-3]` as Blue vs `TeamBetaHeuristic` (which plays a compact central defense similar to Cholismo). Conceding 3 goals in 10 matches to `TeamBetaHeuristic` was a clear red flag that `v5` was vulnerable to disciplined counter-attacking defenses, yet we shipped `v5` without reverting the overly passive shooting threshold.
3. **Territory Collapse & High-Pivot Transition Exposure:**
   - In 3 of our 4 QF losses, we *won* possession (`5955-4489`, `5466-4979`, `6125-4316`) while getting pinned deep in our own third. Why? Because `DasherboardDynamo` **lacked a decisive long-clearance / vertical-switch relief valve** when pressed in our own half (`bx < -150`): our carrier tried to dribble or make short passes under moderate pressure (`opp_close < 62`), getting trapped against our own boards while `AtleticoCholismo` repeatedly recycled attacks in our box until a deflection or counter-punch went in.
4. **Shallow Replay Scouting (Missed `stateB64` Decoding):**
   - Between rounds, our scouting script checked `keyframes` expecting plain JSON dicts, saw `stateB64`, and stopped at `round_summary.json` aggregates. We never reconstructed `AtleticoCholismo`'s exact defensive line height, GK positioning, or goal-conceding coordinates.
5. **Unexplained `0-for-10` Red-Side Scoring Drought:**
   - We scored **0 goals in 10 Red matches** across R1 and QF 1 (`0W-7D-3L [0-3]`) vs `3` goals on Blue (`2W-6D-2L [3-3]`). Even with canonical coordinate mirroring, subtle non-symmetric tie-breakers (e.g., kickoff diagonal sign and `<=` wing slot assignment when `y` is near `0`) should be audited for hidden side-bias under paired seeds.

### Actionable Lessons & Recommendations for `tournament_v2`
1. **Never Trade Verticality for Sterile Sideways Possession:** Measure **progressive territory (`avgBallX`) and shot-quality-per-entry**, not raw possession ticks. Against a compact low block (which conceded only **1 goal in 44 matches** from QF through the Final!), sideways/backward passes without a clear numerical overload only feed their pressing traps.
2. **Add an Explicit Defensive-Third Relief Valve (Clear-to-Channel / Switch):** When pinned in our own half (`bx < -150`) with multiple opponents pressing high, prioritize **hard vertical/diagonal clears into open channels** ahead of our weak-side Ala instead of short buildup near our own box.
3. **Unpredictable Multi-Modal Attack (Don't Rely on One Signature Mechanic):** `AtleticoCholismo` neutralized our MASL bank-passes in one between-round patch. In `tournament_v2`, combine **3-way offensive variation**—(a) fast vertical 1v1 carry-and-shoot on transition before the block sets, (b) diagonal bank-passes only when the wall lane is genuinely unguarded, and (c) purposeful **screening/blocking of the opponent GK/CB** during box shots to generate chaotic rebounds.
4. **Build a Full Replay Decoder & Spatial Scout Tool:** Before `tournament_v2`, inspect how `stateB64` encodes positions (or parse telemetry cleanly) so between-round scouting extracts exact opponent defensive line depth, GK sweep radius, and goal-scoring heatmaps.
5. **Require Positive Gate Criteria on Between-Round Patches:** Never ship a between-round `v_next` unless it beats `v_prev` decisively in self-play **and** improves `GD` against a compact defensive sparring partner on *both* Red and Blue sides.
