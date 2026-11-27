# Tournament v1 Championship Postmortem — `AtleticoCholismo` (`team_08`)

**Result:** **Tournament v1 Champion** (`4–0` in ties | `11W–42D–3L` across 56 matches | `11 GF – 3 GA` | `0.054 GA/match` | `0` IPC faults)
**Bot:** [`bots/tournament_v1/team_08/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v1/team_08/bot.py) (Pure Python stdlib heuristic, 7 iterations `v1`–`v7`)

---

## 1. Tournament Result & Telemetry Summary

`AtleticoCholismo` won all four knockout ties, keeping **53 clean sheets in 56 matches (94.6%)** — including **43 clean sheets in its final 44 matches (97.7%)** across the Quarterfinals, Semifinals, and Championship Final.

### Round-by-Round Results & Telemetry

*(Canonical `avgBallX` is oriented in `AtleticoCholismo`'s attacking direction: positive = opponent half, negative = own half.)*

| Round | Opponent | Tie Record (`GF-GA`) | Red Split | Blue Split | Avg Poss | Avg Kicks (Us vs Opp) | Avg Canonical `avgBallX` | Tiebreakers |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **R1 (R16)** | `team_09` **Albion Bait FC** | `3W–7D–2L [3–2]` | `2W–4D–0L (2–0)` | `1W–3D–2L (1–2)` | `50.7%` | `81.7 vs 77.6` | `-2.0` | `1` (won TB1) |
| **R2 (QF 1)** | `team_16` **DasherboardDynamo** | `4W–6D–0L [4–0]` | `2W–3D–0L (2–0)` | `2W–3D–0L (2–0)` | `46.1%` | `72.5 vs 72.7` | `+75.6` | `0` |
| **R3 (SF 1)** | `team_13` **BayerWerkself13** | `2W–11D–1L [2–1]` | `1W–5D–1L (1–1)` | `1W–6D–0L (1–0)` | `49.5%` | `78.9 vs 79.6` | `-7.8` | `2` (won TB2) |
| **R4 (Final)** | `team_06` **BavariaSweeperFC** | `2W–18D–0L [2–0]` | `1W–9D–0L (1–0)` | `1W–9D–0L (1–0)` | `50.6%` | `75.8 vs 77.5` | `-0.1` | `0` |
| **TOTAL** | **4 Opponents** | **`11W–42D–3L [11–3]`** | **`6W–21D–1L (6–1)`** | **`5W–21D–2L (5–2)`** | **`49.5%`** | **`77.2 vs 77.2`** | **`+11.1`** | **`3` TBs won** |

### Decisive Matches Across the Run
- **R1 vs Albion Bait FC:** Won `1–0` in Leg 1 (`seed1201`, `seed1202`), lost `0–1` in Leg 2 (`seed1204`, `seed1205` — both when pinned deep at canonical `avgBallX = -184.9` and `-92.7`), then won TB1 Leg 2 (`seed2201`, `1–0` as Blue).
- **QF 1 vs DasherboardDynamo:** Clean-sheet `4–0` sweep (`seed2101`, `seed2105` as Blue; `seed2102`, `seed2104` as Red) despite averaging just **46.1% possession** — winning three of four decisive games with sub-48% possession (`43.0%`, `47.7%`, `41.3%`).
- **SF 1 vs BayerWerkself13:** Split regulation `1–1` (`0–1` in `seed3105` as Red; `1–0` in `seed3101` as Blue), survived a scoreless TB1 (`seed4101`), and won TB2 Leg 1 (`seed5101`, `1–0` as Red, `avgBallX = +158.2`).
- **Final vs BavariaSweeperFC:** Shut out the opponent across all 20 matches (`18` 0–0 draws), striking once as Red in Leg 1 (`seed4102`, `1–0`, `49.6%` poss, `avgBallX = -18.3`) and once as Blue in Leg 2 (`seed4109`, `1–0`, `62.4%` poss, canonical `avgBallX = -221.6`).

### Pre-Tournament & Between-Round Budget Usage
- **Pre-Tournament:** `4 / 10` web searches, `190 / 200` simulation matches (`60` self-play across `v1`→`v4`, `130` diverse sparring vs `TeamBetaHeuristic`, `TeamAlphaRL`, `TeamAlphaHeuristic`, and `GoalieBot`).
- **Between-Round (3 rounds):** `3 / 3` web searches (`1` per round), `60 / 60` simulation matches (`20` per round: `10` Red self-play vs prior round snapshot + `10` Blue sparring vs `TeamBetaHeuristic`).

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

### Core Identity: Simeone *Cholismo* + Futsal 1-2-1 Diamond + Indoor Wall-Pass Transitions
Rather than chasing high possession, `AtleticoCholismo` was engineered around **controlling space, denying the center, and punishing turnovers vertically**:

1. **Dynamic 1-2-1 Diamond + Portero (5-Player Role Allocation):**
   - **Portero (GK):** Sticky role with strong hysteresis (`-160` score bonus). Uses an exact **angle-bisector positioning solver** between the two goalposts, stepping out to cut the shooting triangle when central and retreating on fast incoming shots (`bvx < -1.8`), paired with a 58-tick wall-bounce trajectory predictor (`predict_ball_trajectory`) to intercept direct and banked shots.
   - **Fixo (Defensive Anchor / Central Screen):** The cornerstone of our `0.054 GA/match` record. Holds the central corridor between ball and own goal, actively shadows the opponent's deepest attacker (`danger_opp`), drops into a central low-block shot-blocking lane when `bx < -340`, and obeys **Simeone's Counter-Prevention Cap** (`x <= 145` even in possession) so we are never caught open on turnovers.
   - **Primary (Pivot / Ball-Winner / Finisher):** Selected by lowest kinematic Time-to-Intercept (`compute_tti`) with goal-side bias (`+3.8` penalty if ahead of the ball) and hysteresis (`-2.6`). Out of possession, curves its approach inside to keep the center in its **cover shadow** and funnel opponents wide. In possession, uses **velocity-compensated kick normals** (`velocity_compensated_kick_dir`) and a **5-point goal-mouth scan** (`best_goal_shot`) to fire away from the opponent GK's predicted dive.
   - **Two Alas (Top & Bottom Wingers):**
     - *Out of possession:* Form a compact half-space block; when a **touchline pressing trap** triggers (`bx < 120`, `|by| > 155`, `opp_ball_dist < 55`), the ball-side *Ala* pinches inward-goal-side (`bx - 52, by - lane_sign * 40`) to double-team against the wall while the weak-side *Ala* stays poised as a vertical counter outlet.
     - *In possession:* The weak-side *Ala* locks onto the **far post** (`pitch_hw - 88, ±48..112`) for cross-box tap-ins, while both *Alas* crash the goal mouth (`pitch_hw - 105, ±52`) on any live shot (`attack_shot_live`) to bury rebounds.
2. **Indoor Wall-Bounce Bank-Pass Solver (`find_bank_pass_point`):**
   - Whenever a direct forward passing lane is blocked (`blk >= 0.56`), the bot solves the exact 1-bounce sidewall reflection accounting for HaxBall's `BALL_WALL_RESTITUTION = 0.5` (`wall_x_frac = d1 / (d1 + 2*d2)`) to carom passes around pressing defenders.
3. **Physics-Exact Kinematics & Zero-Own-Goal Safety:**
   - Precomputed 65-tick `DRIFT_FACTOR` and `REACH_RADIUS` tables, 8-way PD velocity-matching steering (`steer_to_point`), and a mandatory `is_kick_own_goal_risk` wall-bounce trajectory check on every kick by every role.

### Three Between-Round Scouting Adaptations
1. **Before QF 1 vs `DasherboardDynamo` (`v4` → `v5`):**
   - *Scouted:* `team_16` dominated possession (~55%) and relied on indoor sidewall/corner caroms.
   - *Adapted:* Extended trajectory prediction horizon `TRAJ_TICKS: 50 → 58` to detect 1-bounce bank shots earlier; tightened Portero depth (`<= 50` deep, `<= 72` midfield) to stay tethered against backboard caroms; added a **Fixo anti-board slot guard** (`bx < -280, |by| > 175`) and tightened Fixo's offensive cap (`165 → 145`); sharpened corner cutbacks and angled *Ala* one-timer approaches.
2. **Before SF 1 vs `BayerWerkself13` (`v5` → `v6`):**
   - *Scouted:* `team_13` crushed `OranjeTotaalFC` `5–1` using high wing-backs, half-space #10s, and instant counter-pressing.
   - *Adapted:* Added a **`+1.1` early weak-side diagonal switch bonus** (`lead_y * by < -2000`) to break ball-side counter-presses in one touch; tucked the weak-side *Ala* narrower in midfield (`±110 → ±92`) to deny central #10s; pushed transition channel runs deeper (`bx + 260 → bx + 295`) behind Bayer's high wing-backs.
3. **Before Final vs `BavariaSweeperFC` (`v6` → `v7`):**
   - *Scouted:* `team_06` played a Manuel Neuer-style aggressive sweeper-keeper with high kick volume (`~82.7/match`), going scoreless as Red in SF 2.
   - *Adapted:* Left our `1 GA in 24 matches` defensive shell completely untouched and added surgical anti-sweeper-keeper finishing: expanded `in_shoot_zone` back to `bx > -20` with instant clear-lane long-range shots whenever `opp_gk[0] < pitch_hw - 125`, plus a `+1.5` cross-box square tap-in bonus whenever `opp_gk[0] < pitch_hw - 110`.

---

## 3. Research & Web Search Sources

All `7` web searches (4 pre-tournament + 3 between-round) directly informed concrete code mechanisms:

| Phase | Search Query | Key Sources / Concepts Used | Direct Implementation in `bot.py` |
| :---: | :--- | :--- | :--- |
| Pre | `Diego Simeone Cholismo compact mid-block pressing traps counter attack tactics` | *The False 9*, *Total Football Analysis*, *SoccerTutor* — vertical/horizontal compactness, *sufrir* without the ball, touchline pressing traps | `trap_active` touchline double-team, Fixo central screen, low-possession counter structure |
| Pre | `futsal 5v5 defensive positioning diamond formation cover shadow goalkeeper angle cutting` | *FIFA Training Centre*, *FourFourTwo*, *FutsalTA* — 1-2-1 diamond (Fixo/Alas/Pivot), cover shadows, Portero angle-bisector arc | Dynamic 1-2-1 role assignment, `gk_angle_bisector_pos`, curved cover-shadow approach |
| Pre | `indoor soccer futsal wall bounce bank pass counter attack transition tactics` | *Elite Soccer Coaching* — board/wall-bounce bank passes to bypass counter-presses | `find_bank_pass_point` with exact `0.5` wall restitution geometry |
| Pre | `futsal 5v5 fast break 2v1 3v2 far post tap in finishing and kickoff tactics` | *Soccer Coach Weekly*, *Soccer Indiana* — *segundo palo* (far-post) tap-ins, rebound crash, winger-explosion kickoff | Weak-side *Ala* far-post lock, `attack_shot_live` box crash, asymmetric kickoff routine |
| QF 1 | `indoor soccer defending against boards wall bounce bank shots goalkeeper positioning tactics` | *FIFA Training Centre*, *DeepBrook*, *Elite GK Academy* — deeper GK line vs backboards, slot rebound protection | `TRAJ_TICKS = 58`, tighter Portero depth caps, Fixo anti-board slot guard |
| SF 1 | `how to beat Xabi Alonso Bayer Leverkusen Werkself 3-4-2-1 tactics compact mid-block counter press` | *Total Football Analysis*, *SoccerTutor*, *Khara Sports Daily* — deny central pivots/#10s, break counter-press via weak-side switches | `+1.1` diagonal flank switch bonus, weak-side *Ala* `±92` half-space tuck, deep channel runs |
| Final | `how to beat Bayern Munich Manuel Neuer sweeper keeper high line tactics Simeone Atletico Madrid` | *Get Football News Germany*, *Soccer Training Info* — compact block + punish high sweeper-keeper via distance shots & square balls | `opp_gk_off_line` (`< pitch_hw - 125`) long-range punishment + `+1.5` rushing-GK tap-in bonus |

---

## Between-Round Scouting Adjustments & Measured Impact

Across the three knockout breaks, we used our exact 10% between-round allowance (`1` web search + `20` simulation matches per round) to counter each upcoming opponent's specific style without disturbing our core defensive shell.

### Cycle 1: Pre-Quarterfinal (`v4` → `v5`) vs `DasherboardDynamo` (`team_16`)
1. **Scouting & Web Research:**
   - *Prior-Round Telemetry (`round_1/round_summary.json`):* `DasherboardDynamo` beat `AtleticoTriangulo` `2W–7D–1L [3–2]`, winning possession in **7 of 10 matches** (~55%) with patient kick volume (`~70.3/match`) and neutral/deep `avgBallX`, relying on indoor sidewall/corner caroms and counter-transitions. Meanwhile, our own R1 tie (`3W–7D–2L [3–2]` vs `Albion Bait FC`) showed both goals we conceded occurred when we were pinned deep (`avgBallX = -184.9` and `-92.7`) and our offense left too many corner attacks unconverted.
   - *Between-Round Search (1/1):* `indoor soccer defending against boards wall bounce bank shots goalkeeper positioning tactics` (*FIFA Training Centre*, *DeepBrook*, *Elite GK Academy*) — emphasized keeping the GK tethered deeper against backboard caroms, bodying up rebound crashers in the slot, and closing angles to the boards.
2. **Exact Code & Parameter Adjustments (`v4` → `v5`):**
   - Extended ball trajectory horizon: `TRAJ_TICKS: 50 → 58` (catching 1-bounce sidewall bank shots earlier).
   - Tightened Portero (`gk_angle_bisector_pos`) depth caps: deep `max_depth: 56.0 → 50.0` (`min 19.0`), midfield `max_depth: 82.0 → 72.0`, and earlier fast-shot retreat (`bvx < -2.0 → bvx < -1.8`).
   - Added **Fixo anti-board slot guard**: when `bx < -280.0 and abs(by) > 175.0`, Fixo locks onto `(clamp(bx - 95, -pitch_hw + 115, -240), clamp(by * 0.42, -95, 95))` to clear board caroms immediately; tightened Fixo offensive counter-cap (`x <= 165.0 → x <= 145.0`).
   - Sharpened attacking-corner cutbacks (`aim_x: pitch_hw - 140 → pitch_hw - 120`, `aim_y: ±40 → ±36`, `cos_align: 0.84 → 0.80`) and angled *Ala* one-timer approaches (`w_tti <= 10 → <= 11`, `tx = w_ix - 13.0`, `ty = w_iy - clamp(w_iy * 0.10, -8, 8)`).
3. **20-Match Validation Results:**
   - **Red** (Self-Play `v5` vs `v4`, 10 matches): **`2W–7D–1L [2–1]`**, `0` faults (`6,477 ticks/sec`).
   - **Blue** (`v5` vs `TeamBetaHeuristic`, 10 matches): **`2W–8D–0L [3–1]`**, `0` faults (`5,527 ticks/sec`) — improved from `v4`'s `2W–6D–2L [3–3]`.
4. **Measured Impact in Quarterfinal 1 (`4W–6D–0L [4–0]` vs `DasherboardDynamo`):**
   - **Defensive impact:** Held `DasherboardDynamo` to **`0` goals across 10 matches** (dropping our GA/match from `0.167` in R1 to `0.000` in QF 1) despite conceding **53.9% possession** (`46.1%` for us) and virtually identical kicks (`72.5 vs 72.7`).
   - **Offensive impact:** Jumped from `0.25 GF/match` in R1 to **`0.40 GF/match` (`4–0`)**, with canonical `avgBallX` surging from `-2.0` to **`+75.6`**. Three of our four wins came with sub-48% possession (`seed2101`: `1–0` at `43.0%` poss, `avgBallX = +203.6`; `seed2105`: `1–0` at `47.7%`; `seed2104`: `1–0` at `41.3%`, `avgBallX = +260.8`) — directly validating the deeper Portero/Fixo anti-board shell + sharper cutback transitions.

---

### Cycle 2: Pre-Semifinal (`v5` → `v6`) vs `BayerWerkself13` (`team_13`)
1. **Scouting & Web Research:**
   - *Prior-Round Telemetry (`round_2/round_summary.json`):* `BayerWerkself13` dominated `OranjeTotaalFC` `5W–4D–1L [5–1]` in QF 2, winning possession in **7 of 10 matches** (~55%) and pushing `avgBallX` deeply forward (up to `+222.1` as Red, `-118.4` as Blue) via high wing-backs, half-space #10s, and instant counter-pressing. Their sole QF 2 loss (`0–1` in `seed2201`) happened when `OranjeTotaalFC` stayed compact centrally (`avgBallX = -11.9`) and broke their ball-side press early.
   - *Between-Round Search (1/1):* `how to beat Xabi Alonso Bayer Leverkusen Werkself 3-4-2-1 tactics compact mid-block counter press` (*Total Football Analysis*, *SoccerTutor*, *Khara Sports Daily*) — emphasized denying central half-spaces to #10s, breaking ball-side counter-presses via early weak-side diagonal switches, and exploiting the wide channels vacated by high wing-backs.
2. **Exact Code & Parameter Adjustments (`v5` → `v6`):**
   - Added **weak-side diagonal switch bonus** in the pass finder: `+1.1` score when `bx < 220.0`, `lead_y * by < -2000.0` (opposite flank), `recv_space > 90.0`, and `lead_x > bx + 65.0`.
   - Tightened **weak-side *Ala* defensive tuck** in midfield (`bx >= -180.0`): `ty: lane_sign * 110.0 → lane_sign * 92.0` to congest the central half-spaces against Bayer's #10s.
   - Deepened **weak-side *Ala* counter-attack channel runs** on transition (`bx <= 140.0`): `tx: clamp(bx + 260, -40, pitch_hw - 95) → clamp(bx + 295, 20, pitch_hw - 90)` and deep defensive outlet `bx + 225 → bx + 235`.
3. **20-Match Validation Results:**
   - **Red** (Self-Play `v6` vs `v5`, 10 matches): **`2W–7D–1L [3–2]`**, `0` faults (`9,430 ticks/sec`).
   - **Blue** (`v6` vs `TeamBetaHeuristic`, 10 matches): **`2W–6D–2L [3–4]`**, `0` faults (`6,060 ticks/sec`).
4. **Measured Impact in Semifinal 1 (`2W–11D–1L [2–1]` in Double TB vs `BayerWerkself13`):**
   - **Neutralizing the tournament's hottest offense:** `BayerWerkself13` went from `0.50 GF/match` (`5` goals in 10 QF games) and massive territorial dominance (`avgBallX` up to `+222`) down to **`0.071 GF/match` (`1` goal in 14 SF games)** and near-neutral territory (`avgBallX = -7.8`, possession `49.5% vs 50.5%`, kicks `78.9 vs 79.6`).
   - **Winning the tactical war:** Our narrow `±92` half-space screen choked Bayer's central #10s across 13 of 14 matches (13 clean sheets), and our deeper weak-side transition runs finally broke through in Leg 2 (`seed3101`, `1–0` as Blue, `55.4%` poss) and Double-TB Leg 1 (`seed5101`, `1–0` as Red, `avgBallX = +158.2`).

---

### Cycle 3: Pre-Final (`v6` → `v7`) vs `BavariaSweeperFC` (`team_06`)
1. **Scouting & Web Research:**
   - *Prior-Round Telemetry (`round_3/round_summary.json`):* `BavariaSweeperFC` edged `InterVelascoFS` `2W–7D–1L [2–1]` in SF 2 with high kick intensity (`~82.7/match`) and an aggressive Manuel Neuer-style sweeper-keeper + high defensive line, scoring both SF 2 goals on Blue transitions while going scoreless in 5 Red matches.
   - *Between-Round Search (1/1):* `how to beat Bayern Munich Manuel Neuer sweeper keeper high line tactics Simeone Atletico Madrid` (*Get Football News Germany*, *Soccer Training Info*) — emphasized keeping our compact defensive block untouched, abandoning hopeful central long balls that a sweeper-keeper vacuums up, and punishing an out-of-position sweeper-keeper with immediate distance shots or square cross-box tap-ins.
2. **Exact Code & Parameter Adjustments (`v6` → `v7`):**
   - Left our `1 GA in 24 matches` defensive shell **100% unchanged**.
   - Added **exposed sweeper-keeper detection**: `opp_gk_off_line = (opp_gk[0] < pitch_hw - 125.0)`, expanding `in_shoot_zone` back to `bx > -20.0` and triggering immediate long-range shots whenever `sweeper_exposed` (`opp_gk_off_line` and `lane_blocked_score(bx, by, pitch_hw, y_goal, [opp_gk], 24.0) < 0.25`).
   - Added a **`+1.5` rushing-GK cross-box tap-in bonus** whenever `opp_gk[0] < pitch_hw - 110.0` and a teammate is open across the opposite post (`abs(lead_y - opp_gk[1]) > 55.0`).
3. **20-Match Validation Results:**
   - **Red** (Self-Play `v7` vs `v6`, 10 matches): **`1W–8D–1L [3–3]`**, `0` faults (`8,655 ticks/sec`).
   - **Blue** (`v7` vs `TeamBetaHeuristic`, 10 matches): **`1W–6D–3L [3–5]`**, `0` faults (`8,145 ticks/sec`) — expected neutrality against `TeamBetaHeuristic`, whose GK stays deep (`depth <= 88`) and rarely triggers `opp_gk_off_line`.
4. **Measured Impact in the Championship Final (`2W–18D–0L [2–0]` vs `BavariaSweeperFC`):**
   - **Complete defensive shutout:** `BavariaSweeperFC` was held to **`0` goals across 20 matches** (`75.8 vs 77.5` kicks, `50.6%` possession for us, dead-even canonical `avgBallX = -0.1`), extending our defensive streak to **43 clean sheets in our final 44 tournament matches**.
   - **Clinical punishment on both sides:** We broke through once as Red (`seed4102`, `1–0`, `49.6%` poss, `avgBallX = -18.3`) and once as Blue (`seed4109`, `1–0`, `62.4%` poss, absorbing pressure at canonical `avgBallX = -221.6` before countering cleanly) — winning the Championship outright in regulation without needing a tiebreaker.

### Round-by-Round Progression Summary

| Cycle | Version | Target Opponent | Key Tactical Lever | 20-Match Validation | Next-Round Result | GA/Match Shift |
| :--- | :---: | :--- | :--- | :--- | :--- | :---: |
| Baseline | `v4` | `Albion Bait FC` (R1) | 1-2-1 Cholismo + Fixo `x <= 165` | `3–15–2` vs Beta (20m) | `3W–7D–2L [3–2]` (TB1) | `0.167` |
| **Pre-QF** | `v5` | `DasherboardDynamo` (QF1) | `TRAJ_TICKS=58`, GK depth `<=50`, Fixo slot guard & `x<=145` | `2–7–1` self / `2–8–0` vs Beta | **`4W–6D–0L [4–0]`** | **`0.000`** |
| **Pre-SF** | `v6` | `BayerWerkself13` (SF1) | `+1.1` diagonal switch, `±92` half-space tuck, `+295` channel runs | `2–7–1` self / `2–6–2` vs Beta | **`2W–11D–1L [2–1]`** (TB2) | **`0.071`** |
| **Pre-Final** | `v7` | `BavariaSweeperFC` (Final) | `opp_gk_off_line` (`<hw-125`) long shot + `+1.5` rushing-GK tap-in | `1–8–1` self / `1–6–3` vs Beta | **`2W–18D–0L [2–0]`** | **`0.000`** |

---

## 4. What Strategies Worked (and Why)

1. **The Fixo Counter-Prevention Cap (`x <= 145`) + Portero Angle-Bisector Shell:**
   - Pre-tournament self-play (`v3` vs `v4`) taught us our single most important lesson: when the Fixo pushed up to `x = 485` as a trailing shooter in `v3`, we conceded transition goals to `TeamBetaHeuristic` (`1W–16D–3L`). Locking the Fixo strictly behind `x <= 165` (`v4`) and then `x <= 145` (`v5`+) turned our defense into an impenetrable wall: **only 1 goal conceded in our final 44 tournament matches (QF, SF, and Final combined)**, including a 20-match clean-sheet Final!
2. **True *Cholismo* Transition Efficiency (Winning Without Needing Possession):**
   - Across the entire tournament we averaged **49.5% possession**, and in QF 1 vs `DasherboardDynamo` we won `4–0` with just **46.1% possession** (winning individual matches with `41.3%` and `43.0%` possession). Because our weak-side *Ala* stayed poised upfield while our Fixo + Portero absorbed pressure, turnovers immediately turned into 2v1/3v2 vertical transitions before opponent shapes could recover.
3. **Surgical Between-Round Scouting Without Breaking Core Identity:**
   - Every between-round update (`v4 → v5 → v6 → v7`) targeted the next opponent's specific strength while preserving our proven defensive shell and verifying `0` faults on both Red and Blue sides within 20 matches. The `v5` anti-dasherboard upgrade immediately produced our biggest knockout win (`4–0` over `team_16`), and `v6` held the tournament's most explosive QF offense (`BayerWerkself13`, who scored 5 in QF 2) to **1 goal in 14 matches**.
4. **High-Throughput, Zero-Fault Engineering:**
   - Inlining `lane_blocked_score`, using squared distances, and keeping `best_goal_shot` to 5 candidates kept execution at **5,500–9,400 ticks/sec** — yielding **0 faults across all 56 tournament matches** (and 0 faults in all `v3`–`v7` evaluations).

---

## 5. What Strategies Led to Unfavorable Results (and Why) + Lessons for Future Tournaments

1. **High Draw Rate (`42 / 56 = 75.0%` Draws) & Low Scoring Rate (`0.196 GF/match`):**
   - While our defense was historic (`0.054 GA/match`), our offense averaged less than 0.20 goals/match against elite heuristic defenses, forcing us into **three sudden-death tiebreaker sets** (1 vs `Albion Bait FC` in R1, 2 vs `BayerWerkself13` in SF 1) and `18` 0–0 draws in the Final.
   - *Why:* On the `huge` stadium (`1500x640`, `kickStrength = 5.0`, `ballDamping = 0.99`), a single straight shot from `x < 480` has enough flight time for any competent angle-bisector GK to cover the entire `210`-unit goal mouth. Our `v4`–`v7` Primary still took too many medium-range single shots (`bx = 240..420`) that were comfortably saved, rather than manufacturing **two-touch horizontal displacements** (passing across the GK's sightline) or **speed-boosted carry-into-kick rockets** (`bvx + 5.0 >= 7.0`).
2. **Vulnerability to Sustained Deep Pin-Ins (All 3 Conceded Goals):**
   - Every single goal we conceded in the tournament (`R1 seed1204`, `R1 seed1205`, `R3 seed3105`) happened in matches where we were pinned deep in our own half (`avgBallX = -184.9`, `-92.7`, `-80.4`). When pinned deep, our Primary often cleared straight upfield into an opposing defender rather than using a controlled lateral/wall-bounce outlet to relieve pressure cleanly.
3. **Under-Utilization of Wall-Bounce Shots & Deliberate 2v1 Dribble-Commit:**
   - Although we implemented `find_bank_pass_point` for *passing*, we did not implement **deliberate bank-shots off the side/end walls** to beat an angle-bisector GK, nor a reliable close-control dribble-commit that drags the GK to the near post before squaring to the far-post *Ala* (our `v2`/`v3` dribble attempt was too passive because it suppressed passes and got tackled).
4. **Lessons for `tournament_v2`:**
   - **Keep the Defensive Core:** The 1-2-1 Diamond + Fixo Counter Cap + 58-tick Portero Angle-Bisector is proven championship-grade (`3 GA` in `56` matches).
   - **Upgrade Finishing from "Shot-Taking" to "GK-Displacement":** Build a true **2-phase box attack** — (1) drive-and-drag to pull the opposing GK past `|gk_y| > 45`, then (2) fire a hard velocity-compensated square cutback to a pre-positioned *segundo palo* (far-post) finisher who one-times into the vacated corner before the GK can cross.
   - **Add Wall-Bounce Relief Clears Under Deep Pressure:** When pinned deep (`bx < -420`), prioritize angled sidewall relief clears to our weak-side *Ala* instead of central clearances that bounce straight back into the opponent's midfield.
   - **Scoreline & Clock-Aware Game Management:** In a 180-second match, tighten into an ultra-compact low-block when leading `1–0` late, and unlock a 3rd attacker (pushing the Fixo to `x <= 260` as a 2nd-wave shooter) if trailing `0–1` with `< 60` seconds left.
