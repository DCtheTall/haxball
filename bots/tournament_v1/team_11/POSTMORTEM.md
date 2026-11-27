# Tournament v1 Coaching Postmortem — `team_11` (`GingaFutsal`)

---

## 1. Tournament Result & Telemetry Summary

- **Team:** `GingaFutsal` (`team_11`) — Head Coach pure-heuristic Python bot ([`bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v1/team_11/bot.py))
- **Finish:** Eliminated in **Round 1 (Round of 16, Tie 8)** in the **1st sudden-death tiebreaker** by **`BavariaSweeperFC` (`team_06`)**, the eventual **Tournament Runner-Up**.
- **Overall Tie Record (12 Matches):** **`2W – 7D – 3L`** | **`2 GF – 3 GA`** (`-1` GD) | **`0` Faults** (`~6,867–7,714 ticks/sec`)
  - **Regulation (10 Matches):** `2W – 6D – 2L` (`2–2` aggregate; forced sudden-death tiebreaker)
  - **Tiebreaker 1 (2 Matches, seed `2801`):** `0W – 1D – 1L` (`0–1` aggregate)

### Aggregate Telemetry Across All 12 Matches (`GingaFutsal` vs `BavariaSweeperFC`)

| Split | Matches | W–D–L | GF–GA | Ginga Possession | Ginga Kicks (vs Opp) | Attacking-Half Ticks % | Mean Canonical `avgBallX` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Leg 1 (Blue)** | 5 | `2–2–1` | `2–1` | `49.9%` (`26,428` vs `26,270`) | `408` (`81.6/m`) vs `396` (`79.2/m`) | `43.6%` (`22,809` vs `29,889`) | `-31.9` |
| **Leg 2 (Red)** | 5 | `0–4–1` | `0–1` | `49.2%` (`26,260` vs `27,100`) | `395` (`79.0/m`) vs `392` (`78.4/m`) | **`57.0%`** (`30,430` vs `22,930`) | **`+59.8`** |
| **Tiebreaker 1** | 2 | `0–1–1` | `0–1` | `48.8%` (`10,315` vs `10,812`) | `162` (`81.0/m`) vs `166` (`83.0/m`) | **`54.5%`** (`11,525` vs `9,602`) | **`+46.1`** |
| **Total (All 12)** | **12** | **`2–7–3`** | **`2–3`** | **`49.54%`** (`63,003` vs `64,182`) | **`965` (`80.4/m`) vs `954` (`79.5/m`)** | **`50.9%`** (`64,764` vs `62,421`) | **`+19.3`** |

*(Canonical `avgBallX` is oriented from `GingaFutsal`'s perspective: `+X` = attacking toward opponent's goal, `-X` = defending own goal.)*

### Match-by-Match Log

| # | Stage | Seed | Ginga Side | Score (G–B) | Ginga Poss % | Kicks (G vs B) | Opp-Half Ticks vs Own-Half | Canonical `avgBallX` |
| :-: | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| 1 | Leg 1 | `1801` | Blue | **1–0** | `48.3%` | `74` vs `70` | `6,136` vs `4,307` | `+76.0` |
| 2 | Leg 1 | `1802` | Blue | 0–1 | `51.8%` | `82` vs `85` | `5,466` vs `4,985` | `+53.0` |
| 3 | Leg 1 | `1803` | Blue | 0–0 | `53.6%` | `91` vs `86` | `2,117` vs `8,567` | `-217.0` |
| 4 | Leg 1 | `1804` | Blue | **1–0** | `50.1%` | `78` vs `73` | `4,872` vs `5,566` | `+28.0` |
| 5 | Leg 1 | `1805` | Blue | 0–0 | `46.9%` | `83` vs `82` | `4,218` vs `6,464` | `-99.6` |
| 6 | Leg 2 | `1801` | Red | 0–0 | `47.0%` | `72` vs `73` | `6,139` vs `4,545` | `+10.3` |
| 7 | Leg 2 | `1802` | Red | 0–0 | `44.2%` | `79` vs `75` | `5,442` vs `5,242` | `+16.2` |
| 8 | Leg 2 | `1803` | Red | 0–0 | `52.6%` | `89` vs `90` | `5,994` vs `4,688` | `+93.7` |
| 9 | Leg 2 | `1804` | Red | 0–0 | `51.8%` | `76` vs `73` | `6,825` vs `3,855` | `+117.3` |
| 10 | Leg 2 | `1805` | Red | 0–1 | `50.4%` | `79` vs `81` | `6,030` vs `4,600` | `+61.5` |
| 11 | TB 1 | `2801` | Blue | 0–1 | `43.8%` | `78` vs `87` | `4,955` vs `5,491` | `+26.8` |
| 12 | TB 1 | `2801` | Red | 0–0 | `53.7%` | `84` vs `79` | `6,570` vs `4,111` | `+65.3` |

**Key Telemetry Pattern:** `GingaFutsal` won the territorial battle in **10 of 12 matches** (mean canonical `avgBallX = +19.3` overall, and **`+60.7`** across all 6 Red matches) and out-kicked Bavaria `965` to `954`, yet converted only **`2` goals in 12 matches** — and **`0` goals in 6 Red matches** despite spending **`57.8%` of all Red-side ticks in Bavaria's half** (`37,000` vs `27,041`).

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`GingaFutsal` was built around **Brazilian Futsal / *Joga Bonito*** principles adapted to 2D `huge`-stadium HaxBall physics (`1500x640`, `ballDamping=0.99`, `wallRestitution=0.5`, `playerDamping=0.96`, `kickStrength=5.0`):

1. **Dynamic 3-1 Diamond Formation (`GK + Fixo + 2 Alas + Pivot`):**
   - **Sweeper-Keeper (`GK`):** Sticky role closest to own goal using ellipse-depth angle-bisector positioning (`gk_angle_bisector_pos`), stepping out to `62–110` units when the ball is in the opponent's half to sweep long clearances and collapsing to `19–52` units when defending wide/deep angles.
   - **Primary (`Ball-Carrier / Press Leader`):** Lowest physics-exact Time-To-Intercept (`compute_tti`) outfielder with hysteresis (`-2.8` ticks) and a wrong-side penalty (`+4.0` ticks if ahead of the ball).
   - **Fixo (`Rest-Defense Anchor`):** Sits goal-side behind the ball (`bx - 205` in possession), shifting to a **central shot-blocking screen** (`52%` interpolation between ball and own goal center) when defending deep (`bx < -200`) while shadowing any opponent cherry-picker.
   - **Pivot & Support Ala (3v2 Box Overload):** When we have control, the weak-side wing pushes high into the **far-post Pivot channel** (`tx = clamp(bx + 175, 380, 655)`, `ty = ±48..118`) while the ball-side Ala attacks the **near-post half-space** (`bx > 280` -> `tx = bx + 110, ty = ±122`), creating two passing/rebound targets inside the box.
2. ***Tabelinha* (Give-and-Go) & Velocity-Compensated One-Timers:**
   - Every shot and pass uses `velocity_compensated_kick_dir` to cancel perpendicular ball velocity so moving balls fly true.
   - Off-ball Alas/Pivot actively align along the velocity-compensated shot vector to the open corner (`open_corner_y`) for one-touch finishes whenever `w_tti <= 13` (or `bx > 450` on rebounds), backed by a **35-tick persistent `rebound_timer`** so both wings keep crashing the box even after the GK deflects a shot (`bvx < 0`).
3. **Shot-Quality Gating & Bank-Shot Geometry (`evaluate_best_shot`):**
   - Evaluates 7 direct goal-mouth targets plus top/bottom sideline **bank shots** (accounting for exact `0.5` wall restitution via `ray_crosses_x`) against the opponent GK's lateral reach (`gk_margin`).
   - Intentionally suppresses low-percentage long shots (`bx < 425` when `shot_gk_margin < -20` and `opp_close > 85`) in favor of close-control 1v1 dribbling (`want_dribble`) or a *tabelinha* pass.
4. ***Pressão Alta* & Hybrid Zonal/Sideline-Trap Defense:**
   - Out of possession in the opponent's third (`bx > 240`), the ball-side Ala steps up aggressively (`bx - 42`) to trap the opponent against the touchline, while the weak-side Ala drops to cover the far post (`-pitch_hw + 215, ±92`) when defending deep (`bx < -220`).

---

## 3. Research & Web Search Sources

We used **4 of 10** allowed pre-tournament `search_web` calls to ground `GingaFutsal`'s tactical identity:

1. **Query 1:** `futsal 5v5 tactics 3-1 pivot rotation diamond formation wall pass tabelinha`
   - *Key Concepts & Sources:* FutsalTA, CaroFutsal, SportSessionPlanner — 3-1 Diamond anatomy (*Fixo*, two *Alas*, high *Pivot*), *tabelinha* (give-and-go wall pass into the Pivot followed by a blind-side run for a back-post finish), and maintaining defensive balance so the *Fixo* isn't isolated.
   - *Code Translation:* Dynamic `GK / Primary / Fixo / Pivot / Ala` role assignment, cross-box `cross_box_tapin` pass prioritizer, and far-post Pivot positioning.
2. **Query 2:** `futsal goalkeeper positioning angle cutting sweeper keeper distribution 5v5`
   - *Key Concepts & Sources:* IarreguiFutsal, futsal coaching guides — the angle-bisector line connecting ball to goal center, sliding "ellipse" depth (stepping out to sweep long balls when play is far, collapsing to seal the near post when play is wide/deep), and proactive 1v1 smothering.
   - *Code Translation:* `gk_angle_bisector_pos` with 3 depth zones (`bx < -340`, `-340..120`, `> 120`) and earliest-intercept trajectory saves on `shot_threat`.
3. **Query 3:** `haxball 5v5 competitive strategy wall bank shots double touches passing spacing`
   - *Key Concepts & Sources:* Competitive 5v5 HaxBall strategy guides — maintaining passing triangles, anti-clumping spacing, using sidewalls as active passing/bank-shot geometry, and one-touch redirections to beat sprawling keepers.
   - *Code Translation:* Anti-clumping teammate separation (`min_sep = 50.0`), sideline bank-shot ray evaluation in `evaluate_best_shot`, and velocity-compensated one-timers for off-ball Alas/Pivot.
4. **Query 4:** `futsal 5v5 defensive pressing traps zonal vs man marking transition defense`
   - *Key Concepts & Sources:* SportsLabTools, SkillsFC, SoccerCoachLab — Hybrid zonal defense (protecting central corridor + locking onto high-danger threats), *Pressão Alta* high-press triggers, sideline traps using the touchline as a 6th defender, and rest-defense transition balance.
   - *Code Translation:* *Fixo* central shot-lane blocking + cherry-picker marking, ball-side Ala sideline trap (`abs(by) > 190`) and high press (`bx > 240`), and weak-side Ala back-post recovery.

---

## 4. What Strategies Worked (and Why)

1. **Elite Defensive Structure & Clean-Sheet Resilience:**
   - Taking the eventual **Tournament Finalist (`BavariaSweeperFC`)** to a sudden-death tiebreaker (`2W–7D–3L`, only `0.25 GA/match` across 12 games) validated our defensive core.
   - Even in matches where Bavaria pinned us deep — **Match 3 (`avgBallX = -217.0`, 8,567 ticks in our half)** and **Match 5 (`avgBallX = -99.6`, 6,464 ticks in our half)** — our angle-bisector GK + *Fixo* shot-blocking screen + weak-side back-post Ala held **back-to-back `0–0` shutouts**.
   - Pre-tournament, our selected `v3` architecture went **50 consecutive matches with 0 goals conceded** (`24W–26D–0L`, `48–0` across self-play and `v0` sparring), proving the defensive foundation generalizes well.
2. **Territorial Control & *Pressão Alta* Pressure:**
   - Our full-speed kickoff burst (`arrive_tau = 2.0`), 3-1 diamond spacing, and *Pressão Alta* trap pinned Bavaria in their own half in **10 of 12 matches** (including `57.0%` attacking-half ticks in Leg 2 and `61.5%` in TB2).
   - We consistently won territory (`+19.3` overall `avgBallX`) and generated slightly more kicks (`965` vs `954`) than a team that went on to defeat `DeaBergamoFC` (`3–1`) and `InterVelascoFS` (`2–1`).
3. **Zero-Fault Speed & Side Symmetry:**
   - Ran at `6,867–7,714 ticks/sec` with **0 IPC faults** across all 12 tournament matches and all 200 pre-tournament simulations.

---

## 5. What Strategies Led to Unfavorable Results (and Why) + Lessons for Future Tournaments

### Why We Fell in the Tiebreaker (`2–3`)
1. **Over-Strict Shot-Quality Gating Against a Sweeper-Keeper (`bx < 425`):**
   - Our biggest tactical blind spot was the exact matchup against `BavariaSweeperFC`'s Neuer-style high sweeper-keeper. In `bot.py`, our Primary suppressed shots whenever `bx < 425.0 and shot_gk_margin < -20.0 and not gk_off_line and opp_close > 85.0`, choosing to **dribble deeper into the box**.
   - Against standard goal-line GKs (`TeamBetaHeuristic`), carrying to `bx > 425` created easy tap-ins. Against Bavaria's aggressive sweeper-keeper and high defensive line, dribbling deeper walked straight into Bavaria's rushing GK and midfield press!
   - Tellingly, the tournament Champion (`AtleticoCholismo`) defeated `BavariaSweeperFC` `2–0` in the Final specifically by **expanding long-range shooting whenever Bavaria's keeper stepped off its line** and adding a stronger cross-box tap-in bonus. Our `gk_off_line` check (`opp_gk[0] < pitch_hw - 125.0`) was too conservative (requiring the GK to be 125+ units off the line before unlocking earlier shots) and didn't account for a GK caught mid-rush or laterally out of position at `bx = 220..410`.
2. **Conversion Drought Under Heavy Territorial Dominance (`0` Goals in 6 Red Matches):**
   - Across our 6 Red matches (`Leg 2` + `TB2`), we averaged `+60.7` canonical `avgBallX` and spent **37,000 ticks in Bavaria's half**, yet scored **0 goals** (`0W–5D–1L`).
   - Why? When our Primary carried into the attacking third (`bx = 300..450`), Bavaria's compact high line clogged central passing lanes (`blk >= 0.58`), our `want_dribble` logic only angled passively away from the single nearest opponent, and we lacked a **deliberate lateral switch / wall-pass carom** to bypass a packed 2-man front screen.
3. **Counter-Attack Vulnerability From *Pressão Alta* (`M02` and `M10`):**
   - Two of our three losses — **Match 2 (`avgBallX = +53.0`, `51.8%` poss, lost `0–1`)** and **Match 10 (`avgBallX = +61.5`, `50.4%` poss, lost `0–1`)** — happened in matches we were dominating territorially!
   - When `we_have_control` flipped to `False` at `bx > 240`, our ball-side Ala stayed stepped up (`tx = bx - 42`) for *Pressão Alta*. Against a fast vertical sweeper-keeper distribution, that left our *Fixo* isolated 1v2 on quick transitions — the exact transition risk warned about in our futsal 3-1 research.
4. **Pre-Tournament Sparring Gap:**
   - Our `v0` sparring pool (`TeamBetaHeuristic`, `TeamAlphaHeuristic`, `TeamAlphaRL`, `goalie`) did **not** include an aggressive Neuer-style sweeper-keeper or a hyper-compact Simeone low-block (`AtleticoCholismo`). As a result, `GingaFutsal` was slightly over-tuned for breaking down deep goal-line keepers rather than punishing high lines or cracking 4-man low blocks.

### Actionable Lessons for `tournament_v2`
1. **Dynamic Opponent-GK Profiling (Punish Sweeper-Keepers Immediately):**
   - Lower the `gk_off_line` trigger (e.g., `opp_gk[0] < pitch_hw - 90.0` or moving away from goal) and compute **true 2D GK interception TTI** against the shot ray rather than only 1D lateral `y`-reach. Whenever a sweeper-keeper steps out, unlock immediate first-time long shots from `bx > 180` and lobbed/angled bank shots past them.
2. **Upgrade Final-Third Variety (Wall-Bank Passes + Third-Man Cutbacks):**
   - Add **intentional wall-bank passes** (not just wall-bank shots) to bypass defenders blocking direct `lane_blocked_score` corridors, and trigger `cross_box_tapin` from central positions (`|by| <= 62`) whenever the direct shot is blocked and a far-post teammate has an open angle.
3. **Smarter *Pressão Alta* Trigger (Protect Rest-Defense):**
   - Only step the ball-side Ala up to `bx - 42` when the opponent ball-carrier is actually **trapped near a sideline (`|by| > 180`) or facing backward**; if the opponent has open space and forward momentum, immediately drop into a compact mid-block (`bx - 120`) so our *Fixo* is never caught 1v2 on counters.
4. **Build Synthetic Archetype Sparring Partners:**
   - Within our pre-tournament simulation budget, test not just against `v_old` snapshots and `v0` bots, but also against quick parameter-tweaked internal sparring variants (e.g., an ultra-low-block variant and an aggressive sweeper-keeper variant) to stress-test offensive conversion against every bracket archetype.
