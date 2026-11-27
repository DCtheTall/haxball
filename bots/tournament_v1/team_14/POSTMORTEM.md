# DeaBergamoFC (`team_14`) — Tournament v1 Coaching Postmortem

## 1. Tournament Result & Telemetry Summary

- **Final Placement:** **Quarterfinals (Top 8 of 16)**
- **Overall Tournament Record:** **3W–14D–3L** across 20 regulation matches (**3 GF / 3 GA**, `0` GD, **`0` IPC faults**)
- **Bracket Path:**
  - **Round 1 (R16, Tie 7) vs `GrandeCatenaccio` (`team_03`):** **Won `2W–8D–0L [2–0]`** (0 tiebreakers)
  - **Round 2 (QF 4) vs `BavariaSweeperFC` (`team_06`, eventual Runner-Up):** **Lost `1W–6D–3L [1–3]`** (0 tiebreakers)

### Round-by-Round Match Telemetry

*(Note: `myAvgBallX` is oriented in `DeaBergamoFC`'s attacking `+X` frame, where `+750` is the opponent's goal and `-750` is our own goal.)*

| Round / Tie | Opponent | W–D–L (`GF–GA`) | Avg Kicks (Us vs Opp) | Possession % (Us vs Opp) | Avg `myAvgBallX` | Faults |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **R1 (Tie 7)** | `GrandeCatenaccio` (`team_03`) | **2–8–0 (`2–0`)** | `79.1` vs `78.8` | `46.7%` vs `53.3%` | **`+21.3`** | `0` |
| **QF 4** | `BavariaSweeperFC` (`team_06`) | **1–6–3 (`1–3`)** | `79.8` vs `80.9` | `45.9%` vs `54.1%` | **`+17.9`** | `0` |
| **Combined** | **All Opponents (20 matches)** | **3–14–3 (`3–3`)** | **`79.5` vs `79.9`** | **`46.3%` vs `53.7%`** | **`+19.6`** | **`0`** |

### Leg-by-Leg Breakdown
- **Round 1 vs `GrandeCatenaccio`:**
  - **Leg 1 (Blue):** `1W–4D–0L [1–0]` (won `seed 1701` `0–1`; `myAvgBallX` ranged from `-189.0` to `+238.1`).
  - **Leg 2 (Red):** `1W–4D–0L [1–0]` (won `seed 1705` `1–0` despite only `41.6%` possession, `myAvgBallX +65.0`).
  - **Clean-sheet shutout:** Conceded **0 goals across all 10 matches**.
- **Quarterfinal 4 vs `BavariaSweeperFC`:**
  - **Leg 1 (Red):** **`1W–4D–0L [1–0]`** — shut out `BavariaSweeperFC` in all 5 Red matches, winning `seed 2404` `1–0` (`74` vs `69` kicks, `myAvgBallX +33.1`) and pinning them to `+252.4` in `seed 2401` (`0–0`).
  - **Leg 2 (Blue):** **`0W–2D–3L [0–3]`** — lost `seed 2401` (`1–0`), `seed 2402` (`1–0`, `myAvgBallX -74.4`), and `seed 2405` (`1–0`, `myAvgBallX -83.5`).
  - **Possession pattern:** Lost possession in **10 of 10 QF matches** (`43.4%`–`49.0%`) and **18 of 20 tournament matches** overall, yet maintained a positive average field position (`+19.6`) through direct vertical clearances and shots.

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`DeaBergamoFC` was designed as a pure-heuristic synthesis of **Gian Piero Gasperini's Atalanta ("La Dea")** and **5v5 Futsal (*segundo palo* & *portero-jugador*)**, implemented in [bot.py](file:///Users/dylan/antigravity/haxball/bots/tournament_v1/team_14/bot.py) using a dynamic **1–1–2–1** role hierarchy (with hysteresis to prevent role thrashing):

1. **Sweeper-Keeper (*Portero-Jugador* — `best_gk`):**
   - Runs a 56-tick damped-physics trajectory simulation with wall restitution (`0.5`) to detect incoming shots (`shot_threat`) and sprint to the earliest pre-goal-line intercept point.
   - Uses an exact goalpost angle-bisector model (`gk_angle_bisector_pos`) with dynamic depth: tight (`22–62` units) inside the box, stepping out (`60–115` units) when our press pushes past `bx > 120`.
   - Enforces strict own-goal prevention (`is_kick_own_goal_risk`) plus an anti-hesitation clearance trigger when an opponent closes within `72` units.
2. **Primary High-Presser / Finisher (`best_prim`):**
   - Assigned via exact kinematics time-to-intercept (`compute_tti` using precomputed `DRIFT_FACTOR` and `REACH_RADIUS` tables) with a goal-side penalty for wrong-sided players.
   - Uses velocity-compensated striking (`velocity_compensated_kick_dir`) so `bvel + 5.0 * u` aligns cleanly with the chosen target, a 5-point goal-mouth corner scanner (`best_shot_aim_y`), and an unsaveable-shot check comparing opponent GK reachability (`REACH_RADIUS[gk_t]`) against shot flight time.
3. **Libero / Central Anchor (`cb_slot` / *Fixo*):**
   - Screens the central corridor between ball and goal, tracks the deepest central opponent threat (`ox < bx - 40`), steps aggressively onto loose balls (`cb_tti <= 10` and `bx < 180`), and acts as a midfield recycle/rebound screener when we attack.
4. **Asymmetric Gasperini Wingbacks (`wb_top`, `wb_bot`):**
   - **Out of Possession (Man-Oriented Press + Gegenpress):** Lock onto the two deepest non-GK, non-carrier opponents (`mark_for_top`, `mark_for_bot`), positioning `30` units goal-side while shading `22%` toward the ball to cut passing lanes. Upon losing control in the attacking/midfield zones, the ball-side wingback triggers a 32-tick `counter_press_active` second-wave press.
   - **In Possession (Overload + *Segundo Palo*):** The ball-side wingback stretches the wide half-space (`ty = ±195`) while the weak-side wingback attacks the far post (`ty = ±78`) for cross-box tap-ins (`cross_box_tapin`). Whenever a live shot is in flight (`attack_shot_live`), both wingbacks crash the box at staggered depths (`pitch_hw - 125` near-side, `pitch_hw - 84` far-side) to farm rebounds.

### Between-Round Scouting Adaptation (`v4` -> `v5` for QF 4)
After Round 1, we reviewed `replays/tournament_v1/round_1/round_summary.json` for `BavariaSweeperFC` (`3W–7D–2L` vs `GingaFutsal`, `70–89` kicks/match, both R1 losses occurring when pressed back into `avgBallX < 0`) and made three targeted edits for QF 4:
1. Added `early_sweeper_punish`: fire early on-target shots from `bx > 90` with a clear lane (`lane_blocked_score < 0.35`) whenever `opp_gk[0] < pitch_hw - 88.0`.
2. Added `behind_line_bonus = 1.15` to our pass evaluator when a wingback broke behind the opponent's 2nd-deepest defender (`opp_def_line_x`).
3. Lowered the `cross_box_tapin` lateral threshold from `|by| > 70.0` to `|by| > 58.0` to square across a rushing keeper.

---

## 3. Research & Web Search Sources

We used **6 total web searches** (**5 / 10** pre-tournament + **1 / 1** between rounds):

1. **`Gian Piero Gasperini Atalanta tactics man to man pressing wingback overloads vertical transitions`** (*The Mastermind Site, Coaches' Voice, Total Football Analysis*):
   - Directly inspired our man-marking wingback assignments (`mark_for_top`/`mark_for_bot`), aggressive outer-CB/Libero step-ups, and asymmetric overload-to-isolate weak-side runs.
2. **`5v5 futsal tactics 1-2-1 diamond vs 2-2 box pressing transitions goalkeeper positioning`** (*Futsal Mastery, Sports Session Planner, Futsal TA*):
   - Shaped our `1–1–2–1` diamond balance, 2–3 second turnover counter-press window (`counter_press_active`), and *portero-jugador* sweep-zone depth scaling.
3. **`HaxBall 4v4 5v5 huge stadium tactics goalkeeper positioning wall bounce passing shooting angles`** (*HaxBall community guides*):
   - Grounded our angle-bisector GK positioning, far-post shooting bias, anti-clumping repulsion, and rebound-farming box crashes (`attack_shot_live`).
4. **`futsal segundo palo far post finishing cutback breaking low block defense tactics`** (*TacticsBoard, FIFA Training Centre, Futsal Builder*):
   - Directly motivated our `cross_box_tapin` priority and weak-side far-post crashing runs to beat compact low blocks like `GrandeCatenaccio`.
5. **`Atalanta Gasperini attacking box overloads wingback to wingback crosses half spaces`** (*The Football Analyst, Total Football Analysis, The Mastermind Site*):
   - Guided our staggered near-post/far-post box-crash depths (`v4`) and wide-to-central cutback targeting from attacking corners (`in_attack_corner`).
6. *(Between-Round QF Search)* **`how to beat high defensive line sweeper keeper Bayern Munich tactics quick vertical transitions early shots wide switches`** (*Red Bull, Eurogamer, tactical analyses*):
   - Directly inspired `early_sweeper_punish` and `behind_line_bonus` for Quarterfinal 4 against `BavariaSweeperFC`.

---

## Between-Round Scouting Adjustments & Measured Impact

### Pre-QF Adjustment (`v4` -> `v5` before QF 4 vs `BavariaSweeperFC`)

1. **What Was Scouted (Round 1 Replays + 1 Between-Round Web Search):**
   - **Round 1 Telemetry (`replays/tournament_v1/round_1/round_summary.json`, Tie 8):** `BavariaSweeperFC` (`team_06`) needed a sudden-death tiebreaker to get past `GingaFutsal` (`3W–7D–2L [3–2]`). They played a high-tempo game (`70–89` kicks/match) and lost both Round 1 matches (`seed 1801` `0–1`, `seed 1804` `0–1`) when pinned back (`avgBallX` `-76.0` and `-28.0`) and out-kicked in transition (`70 vs 74`, `73 vs 78`).
   - **Scouting Limitation:** Our quick replay parser looked for a `frames` key rather than decoding compressed `keyframes` (`stateB64`), so we did not empirically measure `BavariaSweeperFC`'s actual GK `x`-position histogram before setting our threshold.
   - **Between-Round Web Search (`1/1`):** `"how to beat high defensive line sweeper keeper Bayern Munich tactics quick vertical transitions early shots wide switches"` — highlighted three counters to a Neuer-style sweeper-keeper + high line: (a) pull the trigger early when the keeper drifts off-line, (b) attack space behind the high line via rapid vertical passes, and (c) square cutbacks across a rushing keeper.

2. **Exact Code / Parameter Adjustments Made in `bot.py` (`v5`):**
   - **Early Sweeper-Keeper Punish (`early_sweeper_punish`):** Added `opp_gk_off_line = opp_gk[0] < (pitch_hw - 88.0)` (`x < 662.0`). Inside `best_prim`'s shooting check, added `early_sweeper_punish = opp_gk_off_line and bx > 90.0 and lane_blocked_score(bx, by, pitch_hw, y_goal, opps, 22.0) < 0.35` to bypass `gk_straight_in_way` and fire early on-target shots.
   - **High-Line Vertical Counter Pass Bonus (`behind_line_bonus`):** Computed `opp_def_line_x = sorted((o[0] for o in opps), reverse=True)[1]` (opponent's 2nd-deepest defender) and added `+1.15` to `val` in the pass finder whenever `lead_x > opp_def_line_x - 25.0 and lead_x > 60.0 and blk < 0.35`.
   - **Tighter Cross-Box Tap-In Trigger:** Lowered the lateral threshold for prioritizing `cross_box_tapin` over a direct shot from `abs(by) > 70.0` to `abs(by) > 58.0`.

3. **20-Match Pre-QF Validation Results (`20/20` Between-Round Budget, `0` Faults):**
   - **Self-play (`v5` Red vs `v4` Blue, 10 matches):** `v5` went **`1W–7D–2L [2–3]`**, `Faults: 0` (narrow regression against `v4`).
   - **Sparring (`TeamBetaHeuristic` Red vs `v5` Blue, 10 matches):** `v5` went **`1W–8D–1L [1–1]`**, `Faults: 0` (down from `v4`'s `5W–4D–1L [6–1]` on the same side).
   - **Decision Error:** Because our 20-match budget was exhausted, we shipped `v5` despite its negative regression signal, banking on `early_sweeper_punish` paying off specifically against `BavariaSweeperFC`.

4. **Measured Tournament Impact in QF 4 vs `BavariaSweeperFC` (R1 `v4` vs QF `v5`):**

| Metric | Round 1 (`v4` vs `GrandeCatenaccio`) | QF 4 (`v5` vs `BavariaSweeperFC`) | Delta (`v5` vs `v4`) |
| :--- | :---: | :---: | :---: |
| **Record (W–D–L)** | `2W–8D–0L` | `1W–6D–3L` | `-1W, -2D, +3L` |
| **Goals (GF–GA, GD)** | `2–0 (+2)` | `1–3 (-2)` | `-1 GF, +3 GA (-4 GD)` |
| **Leg 1 / Leg 2 Split** | Blue `1–4–0` / Red `1–4–0` | Red `1–4–0 [1–0]` / Blue `0–2–3 [0–3]` | Blue leg collapsed (`0–3`) |
| **Possession %** | `46.7%` (won 2/10 matches) | `45.9%` (won **0/10** matches) | `-0.8%` |
| **Avg Kicks (Us vs Opp)** | `79.1` vs `78.8` (`+0.3`) | `79.8` vs `80.9` (`-1.1`) | `-1.4` kick margin |
| **Avg `myAvgBallX`** | `+21.3` | `+17.9` (Red `+53.0`, Blue `-17.3`) | `-3.4` |

   - **What Helped:** On the Red side (Leg 1), `v5` held `BavariaSweeperFC` scoreless across all 5 matches (`1W–4D–0L [1–0]`, `myAvgBallX +53.0`), winning `seed 2404` `1–0` and pinning Bavaria to `+252.4` in `seed 2401` (`0–0`). The core defensive fortress remained intact when we kept play in Bavaria's half.
   - **What Backfired:**
     - `behind_line_bonus = 1.15` encouraged speculative early vertical passes that turned the ball over to `BavariaSweeperFC`'s sweeper-keeper and defenders—directly contributing to losing possession in **10 of 10** QF matches (`45.9%`) and falling behind in kick volume (`79.8` vs `80.9`).
     - The unmeasured `pitch_hw - 88.0` threshold for `early_sweeper_punish` was too loose (by comparison, champion `AtleticoCholismo` used `pitch_hw - 125.0` in the Final), leading to low-percentage long shots that handed possession back to `BavariaSweeperFC` to launch their Leg 2 counters (`0–2–3`, `myAvgBallX -74.4` and `-83.5` in two losses).
     - Overall, `v5`'s pre-QF validation dip (`1–7–2` vs `v4`, `1–8–1` vs `TeamBetaHeuristic`) was a real warning signal we should have heeded by reverting `behind_line_bonus` and tightening `opp_gk_off_line`.

---

## 4. What Strategies Worked (and Why)

1. **Disciplined 1-Player-on-Ball + Clean Spacing (`v1`/`v4` Core):**
   - During pre-tournament A/B testing (`200` matches: `60` self-play + `140` sparring), our biggest lesson was that having a second player rush toward the ball in possession (`v3`) caused collisions and killed our scoring. Keeping strict 1-on-ball discipline with wide ball-side support and a far-post runner gave us `6W–12D–2L [7–2]` vs `TeamBetaHeuristic` and `6W–3D–1L [7–1]` vs `TeamAlphaRL`.
2. **Defensive Solidity & Sweeper-Keeper Reliability:**
   - Across Round 1 (`10` matches vs `GrandeCatenaccio`) and Leg 1 of QF 4 (`5` Red matches vs `BavariaSweeperFC`), `DeaBergamoFC` recorded **15 consecutive clean sheets (`0` goals conceded)** with **0 IPC faults** across all 20 tournament matches.
   - Pairing exact 56-tick shot-trajectory interception with man-marking wingbacks completely shut down `GrandeCatenaccio` (`0` GF, `2W–8D–0L`) and held eventual finalist `BavariaSweeperFC` scoreless across all 5 Red-side QF matches.
3. **High-Tempo Corner Bombardment + Staggered Rebound Crashes:**
   - Pre-tournament experiments (`v2` vs `v1`/`v4`) proved that holding shots until `bx > 440` backfired against strong midfield pressers, whereas firing velocity-compensated corner shots from `bx > 180` while crashing both wingbacks on `attack_shot_live` generated our breakthrough goals against `GrandeCatenaccio` (`2–0`) and `BavariaSweeperFC` (`1–0` in `seed 2404`).

---

## 5. What Strategies Led to Unfavorable Results (and Why) + Lessons for Future Tournaments

### Why We Fell `1–3` to `BavariaSweeperFC` in QF 4
1. **Shipping an Unproven Between-Round Regression (`v5` vs `v4`):**
   - In our 20-match between-round validation, `v5` actually **underperformed** `v4` (`1W–7D–2L [2–3]` in `v5 vs v4` self-play, and `1W–8D–1L [1–1]` vs `TeamBetaHeuristic`, down from `v4`'s `5W–4D–1L [6–1]`).
   - Instead of reverting the harmful `behind_line_bonus = 1.15` (which triggered premature speculative passes and turnovers) and keeping only a conservative sweeper-keeper check, we shipped all of `v5` because our 20-match budget was spent. That directly exacerbated our possession deficit (`45.9%` in QF 4 — losing possession in all 10 matches).
2. **Guessing Instead of Measuring Opponent GK Depth from Replays:**
   - Our scouting script failed to decode `keyframes` (looking for a `frames` key instead of `keyframes` / `stateB64`), so we only read `round_summary.json` aggregates. As a result, we set `opp_gk_off_line` to an aggressive `pitch_hw - 88.0`, which caused premature long shots into `BavariaSweeperFC`'s keeper/defenders. By contrast, tournament champion `AtleticoCholismo` decoded the replays, measured `BavariaSweeperFC`'s true rush depth, and used a much sharper `pitch_hw - 125.0` threshold plus a `+1.5` cross-box tap-in bonus to beat them `2–0` in the Final.
3. **Structural Vulnerability of Man-Marking + Gegenpress Against High-Tempo Possession:**
   - Surrendering `54.1%` possession to a high-tempo team (`80.9` kicks/match) while running man-marking wingbacks and a 32-tick `counter_press_active` chase eventually created transition seams—particularly in Leg 2 (`0W–2D–3L`), where `BavariaSweeperFC` pinned us deep in two of the three losses (`myAvgBallX -74.4` and `-83.5`).
   - Notably, across the entire tournament, pure man-press teams (`AtleticoLoco` R1 `1–5`, `DeaBergamoFC` QF `1–3`) struggled against elite possession/box-overload sides, whereas compact mid/low-block + rest-defense teams (`AtleticoCholismo` Champion, `BayerWerkself13` SF) dominated the low-scoring `huge` meta.

### Actionable Lessons for `tournament_v2`
1. **Strict Gatekeeping on Between-Round Patches:** Never ship a patch that loses its self-play or sparring regression check. Reserve 50% of the between-round match budget for a fallback/ablation run so we can isolate individual features (e.g., keep `early_sweeper_punish`, drop `behind_line_bonus`) or cleanly revert to `v_prev`.
2. **Decode Replay Keyframes for Quantitative Scouting:** Build a reusable replay-decoding helper (reading `keyframes` + `inputsB64`) so between-round thresholds (opponent GK `x`-histogram, defensive line height, shot origin heatmaps, goal-conceded sequences) are data-driven rather than guessed.
3. **Balance Possession Retention with Direct Verticality:** Add a controlled carry/dribble-and-shield mode in midfield when unpressured (`opp_close > 110`) and a safe backpass-to-Libero reset when forward lanes are blocked—raising our possession from `46%` to `52%+` without sacrificing our `attack_shot_live` bombardment in the final third.
4. **Hybrid Man-to-Zonal *Restverteidigung* (Rest Defense):** Keep Gasperini man-marking as a high-press trigger in the opponent's half, but transition wingbacks into a tighter zonal compact block (`x < -150`) when the opponent breaks our first line—combining `DeaBergamoFC`'s suffocating press with `AtleticoCholismo`-grade transition security.
5. **Better Chance Creation Against Elite Goalkeepers:** In a `0–0` / `1–0` meta, prioritize intentional two-touch cutbacks (drive deep into the corner/half-space to pull the GK to the near post, then square across to a timed *segundo palo* runner) and deliberate wall-bank passes around compact blocks.
