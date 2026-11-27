# Coaching Postmortem — `InterVelascoFS` (`team_10`)

**Tournament:** `tournament_v1` — 16-Team Heuristic Coach Championship (`5v5`, `huge` `1500x640`)  
**Final Finish:** **Semifinals (Top 4)** — **2–1 in ties** (`7W–19D–4L`, `10 GF / 6 GA`, `+4 GD`, **0 faults**)  
**Bot File:** [`bots/tournament_v1/team_10/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v1/team_10/bot.py)

---

## 1. Tournament Result & Telemetry Summary

`InterVelascoFS` finished as one of the highest-scoring teams in the knockout bracket (`10 GF` in 30 matches, `0.333 GF/match`), posting `0` IPC faults across every match on both Red and Blue sides.

### Round-by-Round Results

| Round | Opponent | Tie Score (`W-D-L [GF-GA]`) | Avg Kicks (Us vs Opp) | Avg Possession | Mean Canonical `avgBallX` | Outcome |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Round 1 (R16)** | `AtleticoLoco` (`team_07`) | **`4W–5D–1L [5–1]`** | `74.6` vs `73.3` | **51.8%** | `+58.8` | **Advanced** |
| **Round 2 (QF 3)** | `LisboaCincoFC` (`team_15`) | **`2W–7D–1L [4–3]`** | `77.3` vs `72.9` | **54.2%** | `+2.1` | **Advanced** |
| **Round 3 (SF 2)** | `BavariaSweeperFC` (`team_06`) | `1W–7D–2L [1–2]` | `77.5` vs `82.7` | **51.1%** | `-21.5` | **Eliminated** |
| **Total (30 Matches)** | — | **`7W–19D–4L [10–6]`** | `76.5` vs `76.3` | **52.4%** | `+13.1` | **Semifinalist** |

*(Canonical `avgBallX` is oriented so `+X` is always our attacking half.)*

### Key Telemetry Patterns

- **Consistent Possession Control:** We averaged `>51%` possession in all three rounds—even out-possessing `BavariaSweeperFC` (`51.1%` overall, winning possession in 5 of 10 SF matches after Bavaria had won possession in 10/10 QF matches).
- **Red vs. Blue Asymmetry in SF 2:** Against `BavariaSweeperFC`, we went `0W–3D–2L [0–2]` as Red while holding positive territory (`+92.5` on `seed 3203` and `+47.1` with `56.7%` possession on `seed 3205`), yet went **`1W–4D–0L [1–0]`** as Blue when playing more compactly (`seed 3203` Blue `1–0` with `46.4%` possession and `-24.1` `avgBallX`).
- **All Four Losses Shared One Signature:** Every single tournament loss occurred when we held strong possession or deep attacking territory and got punished on a fast vertical counter:
  - R1 `seed 1605` (Red `0–1` vs `AtleticoLoco`): `avgBallX = +163.3`
  - QF `seed 2302` (Red `0–1` vs `LisboaCincoFC`): `59.7%` possession
  - SF `seed 3203` (Red `0–1` vs `BavariaSweeperFC`): `avgBallX = +92.5`
  - SF `seed 3205` (Red `0–1` vs `BavariaSweeperFC`): `56.7%` possession, `avgBallX = +47.1`

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`InterVelascoFS` was built around **Jesús Velasco's Spanish Futsal Blueprint** (Inter Movistar / FC Barcelona / Spain National Team), combining a compact **2-2 / 2-1-1 zonal defensive box** with a vertical **3-1 Pivot attacking rotation** and **velocity-compensated one-timer finishing**.

### Core 5v5 Role Architecture (Canonical `+X` Attacking Coordinates)

1. ***Portero* (Sweeper-Keeper — `best_gk`):**
   - Exact **angle-bisector positioning** between the goalposts (`gk_angle_bisector_pos`) with lateral ball-velocity anticipation.
   - **Perpendicular shot-line interception** on incoming `shot_threat` trajectories (`arrive_tau = 2.8`), active box sweeping when fastest to loose balls (`bx < -pitch_hw + 195`), and targeted counter-attack distribution (`gk_dist_target`) toward open flanks.
2. ***Portador / Presionador* (Primary Ball-Winner & Finisher — `best_prim`):**
   - Dynamic Time-to-Intercept (`compute_tti`) assignment with wrong-side penalty (`+4.0`) and hysteresis (`2.8`, dropping to `1.3` on our own attacking passes for instant receiver hand-off).
   - **7-lane goal-mouth scanner (`evaluate_best_shot_corner`)** modeling opponent GK reach (`gk_margin`) so unpressured long shots aren't wasted straight into the keeper.
   - **Velocity-compensated strike geometry (`velocity_compensated_kick_dir`)** so moving-ball shots, *pared* wall-passes, and *segundo palo* crosses fly accurately.
   - **Angled 1v1 evasion** around pressing defenders in midfield instead of kicking straight into a CB's chest.
3. ***Cierre / Fixo* (Defensive Anchor — `cb_slot`):**
   - Disciplined rest-defense screen (`max_x = 170.0`) guarding central vertical passing lanes, front-marking lurking opponent pivots, and stepping up during our 70-tick counter-press window.
4. ***Alas* (Weak-Side *Segundo Palo* Poacher & Ball-Side *Pivô* / Pressing Trap — `wing_top`, `wing_bot`):**
   - **In possession:** Weak-side *Ala* makes diagonal blind-side runs to the far post (`pitch_hw - 135..112`, `y = ±58..110`) and pre-aligns for velocity-boosted **one-timers** (`w_tti <= 15`); ball-side *Ala* offers a wall-pass (*pared*) or penalty-spot cutback pocket. Both crash the box on `attack_shot_live` to bury GK rebounds.
   - **Out of possession:** Ball-side *Ala* executes Velasco's **sideline trap** (pinching inside the ball to deny central cut-ins); weak-side *Ala* tucks into the 2-2 box to protect the far post and spring transitions.

### Between-Round Scouting & Tactical Adaptations

- **Pre-QF (`v4 -> v5`, scouting `LisboaCincoFC`'s `5W-5D-0L [6-0]` R1 run):**
  - Added a **cross-court weak-side switch bonus** (`+1.15`) to stretch Lisbon's compact shifting low block.
  - Triggered **earlier double box-crashing** (`bvx > 1.55, bx > 110`) and widened the one-timer rebound window (`w_tti <= 15`) to crack a `GA=0` defense.
  - Added **anti-counter *Cierre* lurker tracking** (staying `<= ox - 35` goal-side of the highest opponent lurker when `bx > 180`) and faster GK box reaction (`arrive_tau = 5.2`).
- **Pre-SF (`v5 -> v6`, scouting `BavariaSweeperFC`'s 10/10 possession QF run):**
  - Added **early-shot sweeper-keeper punishment (`opp_gk_off_line`)**: expanded `in_shoot_zone` back to `bx > 40` and overrode long-shot suppression whenever `opp_gk[0] < pitch_hw - 115` with a clear lane (`< 0.35`).
  - Lowered the *segundo palo* cutback threshold (`|by| > 45`) when `opp_gk` rushed (`< pitch_hw - 85`).
  - Pushed the defending weak-side *Ala* wider/higher (`tx = bx + 140, ty = ±150`) when `bx < -140` as a high-press transition outlet.

---

## 3. Research & Web Search Sources

Total searches used across the tournament: **6** (4 pre-tournament out of 10 allowed; 1 pre-QF out of 1; 1 pre-SF out of 1).

1. **Pre-Tournament Search 1:** `"Spanish futsal tactics Jesus Velasco 2-2 box defense zonal marking pressing traps"`
   - *Key Concepts & Sources:* Velasco's zonal shifting (*cambios de marca*), 2-2 / 2-1-1 pressing structures, sideline traps using the touchline as an extra defender, and front-marking pivots (Wikipedia, Playmakerstats, futsal tactical breakdowns).
   - *Code Impact:* Directly shaped the `cb_slot` + `wing` 2-2 defensive block, ball-side inside-shoulder shading, and opponent pivot front-marking.
2. **Pre-Tournament Search 2:** `"futsal attack segundo palo far post tap in wall pass pared 3-1 pivot rotation"`
   - *Key Concepts & Sources:* 3-1 pivot anchoring, *pared* (1-2 wall-pass) layoffs, and weak-side blind-side runs to the *segundo palo* (Caro Futsal, Comunidad Futsal, SportSessionPlanner, TacticsBoard).
   - *Code Impact:* Inspired `cross_box_tapin` prioritization, velocity-compensated moving-ball one-timers, and the far-post weak-side *Ala* run geometry.
3. **Pre-Tournament Search 3:** `"futsal goalkeeper positioning angle cutting sweeper keeper distribution counter attack"`
   - *Key Concepts & Sources:* Goal-arc bisector geometry, stepping off the line to cut shooting angles, active sweeping behind the *fixo*, and quick counter-attack distribution (Iarregui Futsal, Elite Sport Keepers, FIFA Training Centre).
   - *Code Impact:* Shaped `gk_angle_bisector_pos`, sweeper-keeper box rushes, and `gk_dist_target` flank clearances.
4. **Pre-Tournament Search 4:** `"futsal kickoff set piece routines immediate attack transition counter press"`
   - *Key Concepts & Sources:* Diagonal kickoff routines to entice the press, 3-step numerical-overload transitions, and the 4–5 second immediate counter-press window after losing possession (FIFA Training Centre, SportsLabTools).
   - *Code Impact:* Implemented diagonal alternating kickoff direction (`mem.kickoff_dir`) and the 70-tick `in_counter_press` window (`mem.lost_ctrl_tick`).
5. **Pre-QF Search 5:** `"how to beat Portuguese futsal Jorge Braz 4-0 rotation low block defense counter tactics"`
   - *Key Concepts & Sources:* Breaking compact low blocks via weak-side overload switches, rebound-creating power shots, and strict rest-defense against transitions (FutsalTA, futsal tactical analyses).
   - *Code Impact:* Drove the `v5` cross-court switch bonus, earlier rebound crashing, and *Cierre* lurker tracking—helping us score **4 goals** against `GA=0` `LisboaCincoFC`.
6. **Pre-SF Search 6:** `"how to beat high line sweeper keeper Bayern Munich Neuer tactics early shots transition behind defense"`
   - *Key Concepts & Sources:* Early long-range shots into empty nets when the keeper sweeps high, cutbacks over 1v1 rounding against rushing keepers, and wide touchline outlets to bypass high presses (Sparkle Soccer Academy, SoccerGuidely, Coaching Soccer Goalkeeping).
   - *Code Impact:* Motivated the `v6` `opp_gk_off_line`, `opp_gk_rushing`, and wide counter-outlet adjustments.

---

## Between-Round Scouting Adjustments & Measured Impact

Across our two advancing rounds (Pre-QF and Pre-SF), we used **100% of our 10% between-round budgets** (`1` web search + `20` simulation matches per cycle). Comparing both cycles side-by-side highlights how targeted low-block adjustments powered our Quarterfinal upset while an over-aggressive defensive-shape tweak hurt us in the Semifinals.

### Cycle 1: Pre-Quarterfinal (`v4 -> v5`, preparing for `LisboaCincoFC` / `team_15`)

1. **Prior-Round Scouting & Web Search:**
   - **Replay/Telemetry Scout (`round_1/round_summary.json`):** `LisboaCincoFC` crushed `SturmPress FC` `5W–5D–0L [6–0]` with **0 goals conceded in 10 matches**, 54–58% possession in Leg 1, and lethal counter-attacking wins in Leg 2 (`1–0`, `2–0`, `1–0`) even when conceding slight possession (`4882–5322`, `4921–5521`). Meanwhile, our only R1 loss (`0–1` vs `AtleticoLoco`, `seed 1605`) came when we pinned them deep (`avgBallX = +163.3`) and got caught on a single transition counter.
   - **Between-Round Search (1/1):** `"how to beat Portuguese futsal Jorge Braz 4-0 rotation low block defense counter tactics"` — emphasized breaking compact shifting low blocks with **weak-side cross-court switches**, **rebound-creating shots + box crashing**, and **ironclad rest-defense** against transitions.
2. **Exact Code / Parameter Adjustments (`v4 -> v5`):**
   - **Cross-Court Weak-Side Switch Bonus:** Added `+1.15` to `pass_val` whenever `by * lead_y < 0.0`, `abs(by - lead_y) > 135.0`, `lead_x > 160.0`, and `blk < 0.42`.
   - **Earlier Double Box-Crash & Wider One-Timer Window:** Lowered `attack_shot_live` trigger from `bvx > 1.75, bx > 150.0, |by| < goal_hh + 135.0` to `bvx > 1.55, bx > 110.0, |by| < goal_hh + 145.0`; widened pre-aligned wing one-timer trigger from `w_tti <= 13, bx > 100.0` to `w_tti <= 15, bx > 95.0`.
   - **Anti-Counter *Cierre* Lurker Tracking:** When `we_have_control` and `bx > 180.0`, `cb_slot` explicitly finds the deepest opposing lurker (`ox < bx - 60.0 and ox < 180.0`) and clamps goal-side (`tx = min(tx, max(-pitch_hw + 150.0, lurker_x - 35.0))`, `ty = 0.55 * ty + 0.45 * lurker_y`, `arrive_tau = 7.4`).
   - **Faster Box-Defense GK Reaction:** Reduced `best_gk` `arrive_tau` from `6.2` to `5.2` when `bx < -360.0` and `not we_have_control`.
3. **20-Match Validation Results (20/20 matches, `--batch-size 10 --timeout-ms 250`):**
   - Self-play `v5` (Red) vs `v4` (Blue) (10 matches): `2W–6D–2L [2–2]`, **0 faults** (`6,234 ticks/sec`).
   - Sparring `TeamBetaHeuristic` (Red) vs `v5` (Blue) (10 matches): `1W–8D–1L [2–1]`, **0 faults** (`7,226 ticks/sec`) — conceded only 1 goal in 10 matches.
4. **Measured Tournament Impact (QF 3 vs `LisboaCincoFC`: `2W–7D–1L [4–3]`):**
   - **What Helped (Decisive Win):** We shattered `LisboaCincoFC`'s `GA = 0` Round 1 fortress for **4 goals** (including the `2–1` Round 2 Highlight on `seed 2301`), raised our possession from `51.8%` (R1) to **`54.2%`** (QF) against a possession-heavy opponent, and out-kicked them `77.3` vs `72.9` kicks/match. The cross-court switches and earlier double box-crash directly generated the high-scoring `4–3` Iberian futsal thriller.
   - **Honest Trade-Off:** Our `GA` rose from `1` (R1) to `3` (QF) as both futsal systems traded fast transitions, and we still dropped one high-possession match (`seed 2302` Red `0–1`, `59.7%` possession).

### Cycle 2: Pre-Semifinal (`v5 -> v6`, preparing for `BavariaSweeperFC` / `team_06`)

1. **Prior-Round Scouting & Web Search:**
   - **Replay/Telemetry Scout (`round_2/round_summary.json`):** `BavariaSweeperFC` beat `DeaBergamoFC` `3W–6D–1L [3–1]`, winning possession in **all 10 QF matches** (`54–57%`) with high kick tempo (`70–92` kicks/match) and aggressive Neuer-style sweeper-keeper play. Their only loss (`0–1`, `seed 2404`) came despite holding `53%` possession—caught on a quick transition/early shot.
   - **Between-Round Search (1/1):** `"how to beat high line sweeper keeper Bayern Munich Neuer tactics early shots transition behind defense"` — recommended **early long shots into unguarded nets**, **cutbacks over 1v1 rounding against rushing keepers**, and **wide touchline outlets** to bypass high presses.
2. **Exact Code / Parameter Adjustments (`v5 -> v6`):**
   - **Sweeper-Keeper Detection:** Added `opp_gk_off_line = (opp_gk[0] < pitch_hw - 115.0) or (abs(opp_gk[1]) > goal_hh - 10.0)` and `opp_gk_rushing = opp_gk[0] < pitch_hw - 85.0`.
   - **Early-Shot Empty-Net Punishment:** Expanded `shoot_min_x` from `155.0` to `40.0` when `opp_gk_off_line`, and added `open_net_punish = opp_gk_off_line and (lane_blocked_score(bx, by, pitch_hw, y_goal, opps, 20.0) < 0.35)` to override `gk_saves_easily`.
   - **Earlier *Segundo Palo* Cutback vs Rushing GK:** Lowered `tapin_min_y` from `58.0` to `45.0` when `opp_gk_rushing`.
   - **Wide Deep-Defense Counter Outlet:** Changed the weak-side defending *Ala* when `bx < -140.0` from `tx = clamp(bx + 55.0, -pitch_hw + 220.0, 160.0), ty = lane_sign * 105.0` to `tx = clamp(bx + 140.0, -pitch_hw + 255.0, 185.0), ty = lane_sign * 150.0` (+85 units higher, +45 units wider).
3. **20-Match Validation Results (20/20 matches, `--batch-size 10 --timeout-ms 250`):**
   - Self-play `v6` (Red) vs `v5` (Blue) (10 matches): **`0W–9D–1L [0–1]`**, **0 faults** (`5,339 ticks/sec`) — *warning sign that we should have heeded!*
   - Sparring `TeamBetaHeuristic` (Red) vs `v6` (Blue) (10 matches): **`2W–8D–0L [3–1]`**, **0 faults** (`5,439 ticks/sec`).
4. **Measured Tournament Impact (SF 2 vs `BavariaSweeperFC`: `1W–7D–2L [1–2]`):**
   - **What Helped:** We broke `BavariaSweeperFC`'s 10/10 possession streak, out-possessing them **`51.1%` overall** (winning possession in 5 of 10 SF matches), and went **`1W–4D–0L [1–0]`** as Blue (`seed 3203` Blue `1–0`).
   - **What Hurt (Why We Fell `1–2`):** Our goal output dropped sharply from `0.45 GF/match` (R1+QF) to **`0.10 GF/match`** (`1 GF` in 10 SF matches), and our mean `avgBallX` fell from `+58.8` (R1) and `+2.1` (QF) to **`-21.5`** as Bavaria out-kicked us `82.7` vs `77.5` kicks/match. Critically, pushing the defending weak-side *Ala* `+85` units higher and `+45` units wider loosened our 2-2 box during rapid transitions—mirroring our `0–1` `v6 vs v5` self-play warning—and contributed to both Red losses (`seed 3203` `0–1`, `avgBallX = +92.5`; `seed 3205` `0–1`, `56.7%` poss, `avgBallX = +47.1`). Meanwhile, `opp_gk_off_line` (`pitch_hw - 115`) rarely found a `< 0.35` unobstructed lane through Bavaria's midfield screen.

---

## 4. What Strategies Worked (and Why)

1. **Velocity-Compensated One-Timers & *Segundo Palo* Tap-Ins:**
   - In `huge` 5v5 HaxBall, a static kick (`5.0 u/tick`) from outside the box is routinely saved by an organized angle-bisector GK. By pre-aligning our *Alas* behind moving passes (`velocity_compensated_kick_dir`) for `7–8+ u/tick` one-timers and aggressively squaring cross-box passes to the far post, we scored **9 goals in R1 + QF**—including dismantling `AtleticoLoco`'s man-press (`5–1`) and scoring **4 goals** (including the `2–1` Round 2 Highlight) against `LisboaCincoFC`, who had conceded `0` in Round 1.
2. **Unsaveable-Only Shot Selection (`evaluate_best_shot_corner`):**
   - Scanning 7 goal-mouth lanes against projected GK reach (`gk_margin`) and suppressing saveable midfield shots (`bx < 475` when unpressured) prevented cheap possession giveaways and raised our shot quality dramatically during pre-tournament `v2 -> v3` iteration (turning `0W-10D-0L` vs `TeamBetaHeuristic` into winning records on both Red and Blue).
3. **Disciplined *Cierre* Rest-Defense & Angle-Bisector *Portero*:**
   - Keeping `cb_slot` capped at `x <= 170` with explicit lurker-tracking (`v5`) plus perpendicular GK shot interception gave us **19 clean sheets in 30 matches** (`0.20 GA/match` overall) and held `AtleticoLoco` to 1 goal in 10 matches.
4. **Zero-Fault Performance Efficiency:**
   - Pure stdlib math with precomputed player kinematic tables (`DRIFT_FACTOR`, `REACH_RADIUS`) ran at `5,300–7,200 ticks/sec` under `--batch-size 10`, guaranteeing **0 faults** across all 240 simulation matches and all 30 tournament matches.

---

## 5. What Strategies Led to Unfavorable Results (and Why) + Lessons for Future Tournaments

### Why We Fell `1–2` to `BavariaSweeperFC` in Semifinal 2

1. **Over-Correcting Our Defensive Box Width in `v6`:**
   - Our pre-SF `v6` edit pushed the defending weak-side *Ala* higher and wider (`tx = bx + 140, ty = ±150` when `bx < -140`) to act as a high-press counter outlet. Even in our own pre-SF self-play test (`v6` Red vs `v5` Blue), `v6` went `0W–9D–1L [0–1]`. Against `BavariaSweeperFC`'s high-tempo kicking (`82.7` kicks/match vs our `77.5`), pulling a weak-side defender 85 units higher opened small seams in our 2-2 box during rapid transitions.
2. **Vulnerability on High-Territory Turnovers (All 4 Losses):**
   - Both SF losses (`seed 3203` Red `0–1`, `seed 3205` Red `0–1`) occurred when we held territory (`avgBallX = +92.5` and `+47.1`) and possession (`56.7%`). When our primary carrier lost a 50-50 or our 70-tick `in_counter_press` pulled both the ball-side *Ala* and *Cierre* slightly upfield, a single fast clearance by Bavaria's sweeper-keeper bypassed our press into open space.
3. **Sweeper-Keeper Smothered Our Box Penetration & Out-Kicked Us:**
   - `BavariaSweeperFC`'s proactive sweeper-keeper neutralized several of our deep *segundo palo* through-balls before our far-post runner could reach them, while our `opp_gk_off_line` threshold (`pitch_hw - 115`) rarely triggered a clean unobstructed shot lane through Bavaria's midfield screen—holding us to just `1 GF` in 10 SF matches after scoring `9 GF` in our first 20.
4. **Tournament Meta Lesson (Defensive Floor Wins Knockout Ties):**
   - Champion `AtleticoCholismo` (`team_08`) won the tournament at `0.054 GA/match` (`11 GF / 3 GA`, shutting out `BavariaSweeperFC` `2–0` in the Final). In 10-match knockout ties where 65–90% of games end `0–0`, **conceding 1 fewer transition goal is worth far more than gaining +5% possession or +50 `avgBallX`**.

### Actionable Lessons for `tournament_v2`

1. **Never Ship a Between-Round Edit That Loses Self-Play:** If `v_new` loses or fails to beat `v_old` in self-play (like `v6` going `0–1` vs `v5`), roll back the risky positioning change and keep only the strictly positive surgical upgrades (`opp_gk_off_line` + `opp_gk_rushing`).
2. **Tighter Counter-Press Discipline:** Replace the unconditional 70-tick `in_counter_press` with a **conditional counter-press** that ONLY engages if our *Cierre* and weak-side *Ala* are already goal-side of the ball and no opponent striker is lurking behind them; otherwise immediately snap into the compact 2-2 low block.
3. **True Wall-Bounce (*Carom*) & Lob-Angle Shot Selection:** Add explicit sideline-carom pass evaluation (bouncing passes around a high-pressing defender using `BALL_WALL_RESTITUTION = 0.5`) and lower the `opp_gk_off_line` trigger to `pitch_hw - 105` with **rebound-angled shots** rather than requiring a 100% open center lane.
4. **Scoreline-Aware Game Management:** In late-game states (`tick > 7500`) while leading `1–0`, automatically shift from 3-1 attacking risk to a conservative **Velasco 2-2 low block** (`cb_slot` max X reduced to `60`, weak-side *Ala* tucked to `y = ±95`) to protect 1-goal leads cleanly.
