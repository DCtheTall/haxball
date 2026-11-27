# Tournament v1 Coaching Postmortem — `BavariaSweeperFC` (`team_06`)

**Final Placement:** **Runner-Up (2nd of 16)** — Lost Championship Final `0W-18D-2L [0-2]` to Champion `AtleticoCholismo` (`team_08`).  
**Bot File:** [bot.py](file:///Users/dylan/antigravity/haxball/bots/tournament_v1/team_06/bot.py) (pure Python stdlib heuristic; **0 faults** across all 52 tournament matches).

---

## 1. Tournament Result & Telemetry Summary

Across 4 knockout rounds (**52 total matches**: 26 Red, 26 Blue), `BavariaSweeperFC` finished **3–1 in ties** with an overall record of **`8W–38D–6L`** (**8 GF / 6 GA**, `+2 GD`, **`0.115 GA/match`**, **`0.154 GF/match`**, **0 IPC faults**).

### Round-by-Round Breakdown

| Round | Opponent | Tie Result (`W-D-L [GF-GA]`) | TB | Avg Kicks (Us vs Opp) | Avg Possession (Won) | Avg Canonical Ball X | Faults |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **R1 (R16)** | `team_11` **GingaFutsal** | **`3W-7D-2L [3-2]`** (W) | 1 | `79.5` vs `80.4` | `50.5%` (5/12) | `-19.3` | `0` |
| **R2 (QF 4)** | `team_14` **DeaBergamoFC** | **`3W-6D-1L [3-1]`** (W) | 0 | `80.9` vs `79.8` | `54.1%` (10/10) | `-17.9` | `0` |
| **R3 (SF 2)** | `team_10` **InterVelascoFS** | **`2W-7D-1L [2-1]`** (W) | 0 | `82.7` vs `77.5` | `48.9%` (5/10) | `+21.5` | `0` |
| **R4 (Final)** | `team_08` **AtleticoCholismo** | **`0W-18D-2L [0-2]`** (L) | 0 | `77.5` vs `75.8` | `49.4%` (11/20) | `+0.1` | `0` |
| **Total** | **4 Opponents** | **`8W-38D-6L [8-6]`** | **1** | **`79.6` vs `78.0`** | **`50.5%` (31/52)** | **`-3.5`** | **`0`** |

*(Canonical Ball X is oriented with `+X` attacking the opponent's goal and `-X` defending our own goal.)*

### Side Symmetry & Scoring Profile
- **As Red (26 matches):** `5W–17D–4L` (`5 GF / 4 GA`)
- **As Blue (26 matches):** `3W–21D–2L` (`3 GF / 2 GA`)
- **Defensive Consistency:** Never conceded more than 1 goal in any single match across the entire 52-game tournament (46 clean sheets in 52 matches, `88.5%` clean-sheet rate).
- **Decisive Final Matches:**
  - **Leg 1 (Seed 4102, Blue):** `0–1` (`kicks 78-80`, `poss 50.4%`, `canonBallX +18.3`)
  - **Leg 2 (Seed 4109, Red):** `0–1` (`kicks 83-80`, `poss 37.6%`, `canonBallX +221.6`)
  - **Most Frustrating Draw (Seed 4102, Red):** `0–0` despite camping in Cholismo's half (`canonBallX +250.6`, `kicks 64-79`, `poss 49.8%`).

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

### Core Philosophy & Formation (`1-2-1` Diamond + Sweeper-Keeper)
`BavariaSweeperFC` was built around **Pep Guardiola & Manuel Neuer's Sweeper-Keeper + High Defensive Line** fused with **Futsal 5v4 Flying-Keeper Power-Play Triangles** and **Indoor Arena Rebound Geometry**:

1. **Sweeper-Keeper (`best_gk`, hysteresis `-165.0`):**
   - Defends shots using exact **angle-bisector positioning** between own goalposts (`-750, ±95`) plus 56-tick damped trajectory prediction (including sideline and endline bounces).
   - Actively sweeps loose balls inside the defensive third when holding the lowest TTI (`in_sweep_zone`), acting as a `+1` spare distributor.
   - Steps up to a physics-guarded high sweeper line (`safe_high_x = bx - max_back_travel`) during sustained attacking possession to smother opponent clearances and recycle attacks.
2. **Primary / Pivot (`best_prim`, hysteresis `-3.0`, wrong-side penalty `+4.0`):**
   - Lowest-TTI outfielder executing velocity-compensated kicking (`velocity_compensated_kick_dir`), 3-point open-corner shot scanning (`find_best_shot_y`), cross-box far-post passes, corner cut-backs, and scrum pop-outs, with a strict post-kick own-goal filter (`is_kick_own_goal_risk`) across wall bounces.
3. **Fixo / High-Line Anchor (`fixo_slot`, hysteresis `-45.0`):**
   - Anchors the central channel behind the ball in possession, surges to the **penalty spot** (`x = 345..540`) for cut-backs and GK rebounds when `bx > 390`, and tracks the deepest opposing striker out of possession.
4. **Two Alas / Wing-Strikers (`ala_top`, `ala_bot`):**
   - **In possession:** Weak-side Ala executes blind-side far-post poacher runs (`x = 410..662`) and aligns behind incoming passes for velocity-compensated one-timers; both Alas crash the 6-yard box on live shots (`attack_shot_live`).
   - **Out of possession:** Ball-side Ala executes futsal sideline traps; weak-side Ala drops into a staggered cover shadow (*flotar*) to cut diagonal switches and back-door runs.

### Between-Round Scouting Adaptations
- **Pre-QF (vs `DeaBergamoFC`, Gasperini man-to-man press, 0 GA in R1):** Added `+1` spare-man SK approach alignment toward the most open forward flank, lowered Primary's pass threshold (`best_pass_val > 1.15` when pressured within `95` units) to beat man-markers with 1-touch passes, accelerated Third-Man far-post Ala (`arrive_tau=4.4`) and late Fixo (`arrive_tau=4.8`) surges, sharpened `aim_corner_y` to `81.5`, and tightened SK's high-line cap (`-370`). -> **Result: Won `3–1` (won possession 10/10 games).**
- **Pre-SF (vs `InterVelascoFS`, Velasco 4-0 rotation, 9 GF in R1–R2):** Added staggered weak-side Ala cover shadow (*flotar*) tracking back-door runners (`ox < bx - 25`), a `+1.25` counter-attack breakaway pass bonus (`bx < 120`, `lead_x > bx + 180`), and snappier defensive ball-carrier closing (`arrive_tau=3.2/2.6`). -> **Result: Won `2–1` (held the tournament's top-scoring attack to 1 goal).**
- **Pre-Final (vs `AtleticoCholismo`, Simeone low block, 3 GA in 36 games):** Lowered `shot_blk` bypass threshold (`0.52 -> 0.38`) to favor cut-backs over blocked shots, widened ball-side Ala in the half-space (`tx = bx + 70`, `ty = ±185`), and tightened SK high-line cap (`-410`, `bx > 380`). -> **Result: Lost `0–2` (18 draws).**

---

## Between-Round Scouting Adjustments & Measured Impact

Between each knockout round, we used our 10% refinement budget (**1 web search + 20 simulated matches** per round) to scout the next opponent's `round_summary.json` telemetry and adapt `bot.py`. Below is the exact audit of all 3 cycles.

### Cycle 1 — Pre-QF (vs `DeaBergamoFC`, `team_14`)
1. **Scouting & Web Search (1/1):**
   - *Replay/Stats Scout:* `DeaBergamoFC` beat `GrandeCatenaccio` `2W-8D-0L [2-0]` with **0 goals conceded**, high kick tempo (`75–84` kicks/game), and **lower possession in 8/10 matches** (e.g., `4345–6101` in their `1–0` win) — classic Gasperini man-to-man pressing + direct vertical transitions.
   - *Web Search:* `how Guardiola beats Gasperini Atalanta man to man high press tactics goalkeeper third man run` (key takeaways: use the GK as the unmarkable `+1` spare man, trigger Third-Man blind-side runs into space vacated by man-markers, and pass early before markers close).
2. **Exact Code / Parameter Adjustments:**
   - **Sweeper-Keeper (`sweeper_gk_pos` & `in_sweep_zone`):** Hardened anti-counter high-line trigger (`bx > 260 -> 320`, `best_opp_tti > 12 -> 14`, `bvx > -0.8 -> -0.5`, cap `-330 -> -370`, `max_back_travel` base `550 -> 570`); added `+1` spare-man approach alignment aiming toward our most open forward outfielder when sweeping loose balls.
   - **Corner Precision:** Tightened `aim_corner_y` from `goal_hh - GOALPOST_RADIUS - br - 7.0` (`80.0`) to `- 5.5` (`81.5`).
   - **Press-Beating Pass & Third-Man Runs:** Lowered Primary's pass trigger under tight marking (`opp_close < 105` & `best_pass_val > 1.15` for aim; `opp_close < 95` & `best_pass_val > 1.15` for kick); accelerated weak-side Ala far-post sprints (`tx = clamp(bx + 190, 410, pitch_hw - 88)`, `arrive_tau 6.8 -> 4.4`) and Fixo late penalty-spot surges (`bx > 410 -> 390`, `arrive_tau 7.0 -> 4.8`, `x <= 540`, `ty = -by * 0.30`); widened Fixo deep-striker marking (`ox < -80 -> -40`).
   - *Safety Catch:* Initially tested a GK `kick_blk < 0.75` pass-lane filter, caught it causing box steals in self-play, and immediately reverted GK kicking to instant safe clears (`vx_a > 0.85`).
3. **20-Match Validation Results (0 Faults):**
   - `TeamBetaHeuristic (Red)` vs `v5_qf (Blue)`: **`2W-8D-0L [3-0]`, Faults: 0** (upgraded from R1's `1W-8D-1L [1-1]`).
   - `v5_qf (Red)` vs `_r1 (Blue)`: `1W-5D-4L [3-6]`, Faults: 0 (diagnosed and removed the `kick_blk < 0.75` GK hesitation bug).
4. **Measured QF Tournament Impact — *VERDICT: MAJOR SUCCESS***
   - Defeated `DeaBergamoFC` **`3W-6D-1L [3-1]`** (Red `3W-2D-0L [3-0]`, Blue `0W-4D-1L [0-1]`).
   - **Possession surged** from `50.5%` (5/12 in R1) to **`54.1%` (won possession in 10/10 games)**, kicks rose (`79.5 -> 80.9`), and we scored **3 goals** against a defense that had conceded **0** in Round 1.

### Cycle 2 — Pre-SF (vs `InterVelascoFS`, `team_10`)
1. **Scouting & Web Search (1/1):**
   - *Replay/Stats Scout:* `InterVelascoFS` was the tournament's highest-scoring possession juggernaut (`4W-5D-1L [5-1]` in R1; `2W-7D-1L [4-3]` in R2 vs `LisboaCincoFC`, regularly holding `55–62%` possession). Crucially, their losses occurred when they held heavy possession/territory (`6233–4207` poss -> lost `0–1` in R2; `avgBallX +163.3` -> lost `0–1` in R1), leaving space behind their high 4-0 rotation.
   - *Web Search:* `how to defend and beat Jesus Velasco Inter Movistar futsal 4-0 rotation system tactics` (key takeaways: never flatten the defensive line, use a weak-side *flotar* cover shadow against *la espalda* back-door cuts, press the passer aggressively to break two-touch rhythm, and launch immediate vertical counters on turnover).
2. **Exact Code / Parameter Adjustments:**
   - **Staggered Cover Shadow (*Flotar*):** Dropped defending weak-side Ala deeper (`bx - 70 -> bx - 110`, `arrive_tau 6.2 -> 5.8`) and added active weak-side back-door runner tracking (`ox < bx - 25 and ox < 180 and oy * lane_sign > 15`).
   - **Breakaway Counter Trigger:** Added a `+1.25` pass-value bonus in the pass finder when `bx < 120`, `lead_x > bx + 180`, and `recv_opp_d > 95`.
   - **Snappier Ball-Carrier Press:** Tightened Primary's defensive closing `arrive_tau` when `not we_have_control` (`3.9 -> 3.2`; close-range `2.8 -> 2.6`).
3. **20-Match Validation Results (0 Faults):**
   - `v6_sf (Red)` vs `_qf (Blue)`: **`1W-8D-1L [1-1]`, Faults: 0**.
   - `_qf (Red)` vs `v6_sf (Blue)`: **`1W-8D-1L [1-1]`, Faults: 0**.
4. **Measured SF Tournament Impact — *VERDICT: TACTICAL MASTERCLASS***
   - Defeated `InterVelascoFS` **`2W-7D-1L [2-1]`** — holding a `0.45 GF/match` attack to just **1 goal in 10 matches**.
   - Flipped field position from `-17.9` (QF) to **`+21.5` canonical Ball X**, hit our tournament-high kick tempo (**`82.7` vs `77.5`**), and won both decisive games on transitions as Blue (including Seed 3205 `1–0` with `43.3%` possession).

### Cycle 3 — Pre-Final (vs `AtleticoCholismo`, `team_08`)
1. **Scouting & Web Search (1/1):**
   - *Replay/Stats Scout:* `AtleticoCholismo` had conceded only **3 goals in 36 matches (`0.083 GA/match`)** (`3–2` R1, `4–0` QF shutout, `2–1` double-TB SF), repeatedly winning `1–0` while absorbing massive territory (`avgBallX -203.6` and `+260.8` in QF wins).
   - *Web Search:* `how Pep Guardiola breaks down Diego Simeone Atletico Madrid low block counter attack tactics half spaces cutbacks` (key takeaways: occupy half-spaces to stretch the block, bypass packed central lanes via low cut-backs, and maintain rigid *Restdefensa* against vertical counters).
2. **Exact Code / Parameter Adjustments:**
   - **Low-Block Shot Bypass:** Lowered Primary's `shot_blk` pass-override threshold from `0.52` to `0.38` (`best_pass_val > 1.2 -> 1.10`) and widened the cross-box tap-in override (`|by| > 65 -> 58`; `bx > 520 & shot_blk < 0.30` -> `bx > 530 & shot_blk < 0.24`).
   - **Half-Space Width:** Pulled ball-side Ala slightly wider/deeper in possession (`bx + 95 -> bx + 70`, `ty = ±192 -> ±185`, `arrive_tau 6.5 -> 6.2`).
   - **Sweeper-Keeper High-Line Cap:** Further restricted high sweeping (`bx > 320 -> 380`, `best_opp_tti > 14 -> 16`, `bvx > -0.5 -> -0.3`, cap `-370 -> -410`) — *without* capping midfield default depth (`62..145` when `bx >= 120`).
3. **20-Match Validation Results (0 Faults):**
   - `v7_final (Red)` vs `_sf (Blue)`: **`0W-10D-0L [0-0]`, Faults: 0**.
   - `_sf (Red)` vs `v7_final (Blue)`: **`0W-10D-0L [1-1]`, Faults: 0**.
4. **Measured Final Tournament Impact — *VERDICT: BACKFIRED OFFENSIVELY***
   - Lost **`0W-18D-2L [0-2]`** (`0` goals scored across 20 matches; kicks fell from `82.7` in SF to a tournament-low **`77.5`**; canonical Ball X dropped from `+21.5` to `+0.1`).
   - **What Backfired:** Lowering `shot_blk` to `0.38` made Primary pass away from half-open shots into Cholismo's compact box (even in Seed 4102 Red where we camped at `+250.6` canonical Ball X and still finished `0–0` with only `64` kicks!). Our `0–0`/`1–1` pre-Final self-play had already warned us that we had over-tuned into a stalemate machine. Meanwhile, leaving midfield GK depth at `62..145` allowed `AtleticoCholismo`'s counter-scouted long-shot trigger (`> pitch_hw - 125`) and `+1.5` cross-box tap-in bonus to nick two `1–0` wins (Seeds 4102 Blue & 4109 Red).

---

## 3. Research & Web Search Sources

Total web searches used: **7** (4/10 pre-tournament + 1/1 QF + 1/1 SF + 1/1 Final).

1. **`futsal 5v4 flying goalkeeper power play tactics positioning passing triangles`** *(5-a-side.com, scribd.com, coachtruly.com, teloframe.com)* — Grounded our perpetual passing triangles, far-post tap-in priority, and empty-net discipline.
2. **`Guardiola Neuer sweeper keeper high defensive line build up overload tactics`** *(getfootballnewsgermany.com, premierleague.com, thesefootballtimes.co)* — Shaped our physics-guarded high sweeper line (`max_back_travel`) and `+1` build-up keeper role.
3. **`5v5 futsal defensive rotation pressing trap counter attack transition tactics`** *(renderfoot.com, sportsessionplanner.com, sportslabtools.com)* — Informed the 1-2-1 diamond (`Fixo` + two `Alas` + `Primary`), sideline traps, and first-5-second transition mindset.
4. **`indoor soccer arena soccer wall bounce bank pass goalkeeper positioning tactics`** *(youtube.com, soccerhelp.com)* — Motivated exact sideline/endline wall-bounce prediction in `predict_ball_trajectory`/`ray_crosses_x` and dual-Ala rebound crashing (`attack_shot_live`).
5. **`how Guardiola beats Gasperini Atalanta man to man high press tactics goalkeeper third man run`** *(themastermindsite.com, the-footballanalyst.com)* — Drove our QF `+1` SK distribution angle and Third-Man blind-side runs that beat `DeaBergamoFC` `3–1`.
6. **`how to defend and beat Jesus Velasco Inter Movistar futsal 4-0 rotation system tactics`** *(estenofutsal.com, mediafutsal.com)* — Directly inspired our SF *flotar* staggered cover shadow and vertical counter-attack trigger that beat `InterVelascoFS` `2–1`.
7. **`how Pep Guardiola breaks down Diego Simeone Atletico Madrid low block counter attack tactics half spaces cutbacks`** *(coachesvoice.com, totalfootballanalysis.com, thebenchviewsoccer.com)* — Motivated our Final half-space width, cut-back preference, and *Restdefensa* adjustments.

---

## 4. What Strategies Worked (and Why)

1. **Physics-Exact Trajectory & Zero-Overshoot Kinematics (0 Faults, Elite Defense):**
   - Precomputed `DRIFT_FACTOR`/`REACH_RADIUS` tables, exact 56-tick wall-bounce ball simulation, and velocity-compensated striking (`velocity_compensated_kick_dir`) made our 5v5 positioning crisp and fast (~8,600 ticks/sec, **0 faults in 52 games**).
   - Combined with angle-bisector GK positioning and strict bounce-aware own-goal rejection, we conceded only **6 goals in 52 matches (`0.115 GA/match`)**.
2. **Targeted Between-Round Counter-Tactics in QF & SF:**
   - **QF vs `DeaBergamoFC` (`3–1`):** Going from 50.5% possession in R1 to **10/10 possession wins (54.1%)** against a team that had conceded 0 goals in R1 proved that our Third-Man runs + press-beating pass trigger + tighter `aim_corner_y = 81.5` genuinely dismantled man-to-man pressing.
   - **SF vs `InterVelascoFS` (`2–1`):** Holding a 9-goal-in-2-rounds futsal powerhouse to **1 goal in 10 games** while flipping territory to `+21.5` canonical Ball X validated our *flotar* cover shadow and breakaway pass trigger.
3. **Anti-Clumping & Role Hysteresis:**
   - Sticky role hysteresis (`gk_slot -165`, `fixo_slot -45`, `primary_slot -3`) plus teammate repulsion prevented midfield bunching and preserved defensive shape during rapid turnovers.

---

## 5. What Led to Unfavorable Results (and Why) + Lessons for Future Tournaments

### Why We Lost the Final `0–2` (18 Draws, 0 GF) to `AtleticoCholismo`
1. **Over-Correction Into Offensive Passivity Before the Final:**
   - Lowering `shot_blk` from `0.52` to `0.38` caused Primary to **abort shots** whenever `AtleticoCholismo`'s compact low block had a single defender anywhere near the shooting corridor. Our average kicks dropped to **`77.5/match`** (our lowest of any round, down from `82.7` in SF).
   - In **Seed 4102 (Red)**, we camped at `canonBallX = +250.6` for the entire match and still finished `0–0` (`64` kicks vs `79`). Even our own pre-Final self-play test (`v7_final vs _sf`: `0–0` and `1–1` across 20 games) warned us that we had tuned ourselves into a `0.05 GF/game` stalemate machine—and we ignored that warning.
2. **Opponent Counter-Scouting Exploited Midfield Sweeper-Keeper Depth:**
   - As documented in `bots/tournament_v1/README.md`, `AtleticoCholismo` specifically scouted our Semifinal replays and added (a) long-range shots whenever our GK stepped past `pitch_hw - 125` (`x > -625`), and (b) a `+1.5` cross-box tap-in bonus.
   - Even though we capped our *high* sweeper line at `-410`, our **midfield default depth** in `sweeper_gk_pos` still stepped out to `depth = 62..145` (`x = -688..-605`) whenever `bx >= 120` (and up to `112` in `-260..120`). That handed `AtleticoCholismo` exact triggers for opportunistic counter-punches—and in a 20-game tie where we scored `0`, conceding just twice (once Red, once Blue) was fatal.
3. **Lack of True Low-Block Breakers (No Deliberate Bank Shots, No 1-Touch Give-and-Go Dribbles, No Screen/Dummy Runs):**
   - Against a `0.054 GA/match` parked block (`3` GA in 56 games!), our Primary only evaluated straight 3-point shots (`-81.5, 0, +81.5`) and straight-line passes. We had **no deliberate wall-carom / bank-pass solver** to route the ball *around* a parked central block, and our receivers (`Fixo`/`Alas`) still needed a clean straight lane to kick on goal—which `AtleticoCholismo` denied for 20 straight matches.

### Concrete Lessons & Recommendations for `tournament_v2`
1. **Never Trade Away Shot/Rebound Volume Against a Low Block:** In 5v5 `huge` HaxBall, hard corner shots that force a GK parry are the #1 generator of chaos and second-wave goals. If a pre-round self-play test drops combined scoring below `0.25 GF/game`, **reject the change**—stalemate tuning favors the deeper counter-attacker.
2. **Add Deliberate Wall-Bank Passes & Carom Shots:** Explicitly compute 1-bounce sideline and endline-corner bank trajectories to bypass compact central blocks and deliver blind-side rebounds across the 6-yard box.
3. **True Velocity-Stacking One-Timers & Dribble-Carries:** Coordinate deliberate 1-2 give-and-go passes where the ball arrives with `bvx > 2.5` so the one-timer leaves at `7.5+` speed (physically unsaveable even by an angle-bisector GK).
4. **Adaptive Scoreline & Opponent-Aware GK Depth:** Keep GK depth strictly `<= 85` units from the goal line whenever an opponent has clear long-shot sightlines (`best_opp_tti <= 10`), reserving high sweeping exclusively for uncontested loose balls (`gk_tti + 5 < best_opp_tti`).
5. **Pre-Tournament Sparring Against a Dedicated Low-Block Bot:** Our 200-match prep mixed self-play with `TeamBetaHeuristic`, `TeamAlphaHeuristic`, `TeamAlphaRL`, and `GoalieBot`—none of which played a true 4-man Simeone low block. Building a dedicated low-block sparring dummy in `tournament_v2` will directly test whether our attack can generate `> 0.5 GF/game` against parked defenses.
