# Coaching Postmortem — `team_02` (`SturmPress FC`)

## 1. Tournament Result & Telemetry Summary

- **Finish:** Eliminated in **Round 1 (Round of 16, Tie 5)** by `team_15` (`LisboaCincoFC`, Jorge Braz Portuguese Futsal 4-0 / 1-2-1 hybrid).
- **Overall Tie Record:** **`0W–5D–5L`** (`0 GF`, `6 GA`, `-6 GD`, `0` IPC faults, ~7,570 ticks/sec) — the largest margin of defeat in Round 1.
  - **Leg 1 (`SturmPress FC` as Red):** `0W–3D–2L` (`0 GF`, `2 GA`)
  - **Leg 2 (`SturmPress FC` as Blue):** `0W–2D–3L` (`0 GF`, `4 GA`) — includes the official Round 1 highlight match (`LisboaCincoFC 2–0 SturmPress FC`, seed `1502`).

### Per-Match Telemetry Breakdown (Canonicalized to `SturmPress FC` attacking `+X`)

| Leg & Seed | Side | Score (SP–Opp) | SP Poss % | Kicks (SP vs Opp) | Canon `avgBallX` | Time in Opp Half | Goal Ticks (Conceded) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| Leg 1 — 1501 | Red | `0–1` | `45.1%` | `71 vs 73` | `+49.5` | `54.6%` | `5383` |
| Leg 1 — 1502 | Red | `0–1` | `43.6%` | `81 vs 90` | `-6.4` | `53.5%` | `5446` |
| Leg 1 — 1503 | Red | `0–0` | `49.1%` | `68 vs 71` | `+42.0` | `55.2%` | — |
| Leg 1 — 1504 | Red | `0–0` | `42.6%` | `73 vs 71` | `+84.9` | `58.1%` | — |
| Leg 1 — 1505 | Red | `0–0` | `46.2%` | `75 vs 84` | `-170.3` | `25.6%` | — |
| Leg 2 — 1501 | Blue | `0–1` | `47.0%` | `84 vs 78` | `+64.3` | `59.1%` | `9269` |
| Leg 2 — 1502 | Blue | `0–2` | `52.2%` | `77 vs 72` | `-38.0` | `51.5%` | `7858`, `9768` |
| Leg 2 — 1503 | Blue | `0–1` | `52.9%` | `68 vs 76` | `-108.0` | `40.2%` | `7320` |
| Leg 2 — 1504 | Blue | `0–0` | `51.3%` | `91 vs 72` | `-133.4` | `37.1%` | — |
| Leg 2 — 1505 | Blue | `0–0` | `43.9%` | `81 vs 83` | `+40.5` | `52.3%` | — |
| **Totals / Avg** | **5R / 5B** | **`0–6`** | **`47.37%`** | **`769 vs 770`** (`76.9` vs `77.0`/m) | **`-17.50`** | **`48.67%`** | **All 6 in 2nd half (`5383–9768`)** |

### Key Telemetry Patterns
1. **Territorial & Kick Parity, Total Finishing Collapse:** Kicks were virtually identical (`769` vs `770`), and `SturmPress FC` spent **more than 51% of match time in the opponent's half in 7 of 10 matches** (and won possession in 3 of 5 Leg 2 matches, including two losses), yet registered **`0` goals across 108,000 ticks**.
2. **All 6 Goals Conceded in the Second Half:** `SturmPress FC` kept a clean sheet through the first half (`ticks 0–5382`) of every single match, then leaked decisive goals between ticks `5383` and `9768`—including in matches where we held strong positive field tilt (`+49.5` in Leg 1 1501; `+64.3` in Leg 2 1501).
3. **Zero Technical Faults:** `0` faults across all 10 matches (~7,570 ticks/sec), confirming clean Red/Blue symmetry and ample IPC latency headroom.

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`SturmPress FC` (`bots/tournament_v1/team_02/bot.py`) was architected as a hybrid of **Jürgen Klopp's *Gegenpressing***, the **Futsal 1-2-1 Diamond**, and **Indoor Arena Wall-Play**, mapped onto 5v5 `huge` HaxBall physics:

- **Formation & Dynamic 5-Role Assignment (with Hysteresis):**
  1. **Sweeper-Keeper (`best_gk`):** Sticky role closest to own goal (`-165` hysteresis). Uses an **ellipse angle-bisector** (`gk_ellipse_bisector_pos`) that steps out centrally to shrink shooting angles and hugs the near post when the ball is wide; performs long-range shot-threat raycasting (`ray_crosses_x` up to 85 ticks) and angled sweeping clears away from the nearest attacker.
  2. **Primary Presser / Dribble-Rocket Carrier (`best_prim`):** Fastest outfielder by exact kinematics Time-To-Intercept (`compute_tti` using precomputed `DRIFT_FACTOR`/`REACH_RADIUS` tables) with goal-side bias. Executes velocity-compensated strikes (`velocity_compensated_kick_dir`), 7-target goal-mouth scanning (`best_goal_aim_y`), physics-based shot gating (`is_shot_dangerous` comparing `t_goal` vs opponent GK reach), and half-space dribble weaving.
  3. **Fixo / Rest Defense (`fixo_slot`):** Klopp's *Restverteidigung* + Futsal Fixo. Anchors centrally behind the ball (`bx - 220`), steps up to intercept loose balls (`f_tti <= 11`), and drops into a **far-post box shield** (`box_opp_threat`) when defending deep (`bx < -260`).
  4. **Ball-Side Ala (`ala_ball_slot`):** Second wave of the Gegenpress. For 30 ticks after losing possession (`had_control_ticks`) or whenever `bx > -100`, shifts onto the passing lane between the ball and the most dangerous forward opponent (`dangerous_opp_outlet`) to cast a **cover shadow**, or traps the central escape lane when pressing high (`bx > 180`). In possession, provides a wide passing triangle or drops to the top of the arc (`pitch_hw - 195`) for **indoor corner cutbacks**.
  5. **Far-Post Pivot (`pivot_far_slot`):** Weak-side striker executing **Futsal far-post rotations**, targeting the blind spot opposite the ball/opponent GK (`pitch_hw - 98, far_sign * 48..118`) for cross-box tap-ins (`cross_box_tapin`) and crashing the net on live shots (`attack_shot_live`).

---

## 3. Research & Web Search Sources

Four targeted `search_web` queries (`4 / 10` budget) grounded the tactical architecture:

1. **Query:** `"Klopp gegenpressing tactics counter pressing cover shadow rest defense vertical transitions"`
   - **Key Concepts & Sources:** Coaches' Voice, SoccerTutor, Coach-OS, SoccerCoachLab — the 3–5 second post-turnover counter-press window, **cover shadows** (*Cresta de Sombra*) to cut adjacent passing lanes while forcing carriers to the touchline, **rest defense** (*Restverteidigung*) as structural insurance, and immediate **vertical transitions**.
   - **Implementation Impact:** Directly inspired `had_control_ticks = 30`, `gegenpress_active`, `dangerous_opp_outlet` lane-cutting by `ala_ball_slot`, and `fixo_slot` central anchoring.
2. **Query:** `"5v5 futsal tactics 1-2-1 diamond formation fixo ala pivo far post rotation passing triangles"`
   - **Key Concepts & Sources:** Renderfoot, FutsalGuide, VantaSports, SportNgin, TheMastermindSite — **1-2-1 Diamond** role balance (Fixo/Alas/Pívot), dynamic passing triangles, and **far-post (*segundo palo*) rotations** where the weak-side Ala sprints diagonally to the back post when the ball goes wide.
   - **Implementation Impact:** Directly shaped our 4-outfield role split, `cross_box_tapin` bonus scoring in the pass finder, and `pivot_far_slot` far-post runs.
3. **Query:** `"futsal goalkeeper positioning bisecting angle arc sweeping quick distribution counter attack"`
   - **Key Concepts & Sources:** FIFA Training Centre, EliteSportKeepers — **angle-bisector ellipse positioning** (stepping out centrally, tucking toward the near post on wide angles), sweeping loose balls behind the defense, and quick counter-attack distribution.
   - **Implementation Impact:** Implemented directly in `gk_ellipse_bisector_pos` (with `wide_factor` depth scaling) and angled sweeper-keeper clears away from the nearest opponent.
4. **Query:** `"indoor soccer arena soccer wall pass bank shot corner cutback pressing traps tactics"`
   - **Key Concepts & Sources:** Active.com, SoccerHelp, indoor arena coaching breakdowns — using dasherboards as an extra defender (**board pinching / 2v1 traps**), **corner cutbacks** to the top of the arc instead of low-percentage crosses, and **crashing the net** for rebounds.
   - **Implementation Impact:** Drove `in_attack_corner` cutback targets (`pitch_hw - 195`), `attack_shot_live` rebound crashing, and scrum/board-pin pop-out kicks.

---

## 4. What Strategies Worked (and Why)

1. **Exact Physics Kinematics & Zero-Overshoot Steering:**
   - Precomputed `DRIFT_FACTOR`/`REACH_RADIUS` TTI tables, bounce-aware `predict_ball_trajectory`, and 8-way PD velocity-matching (`steer_to_point`) gave `SturmPress FC` elite ball-winning speed and clean Red/Blue symmetry (`0` faults, ~7,570 ticks/sec).
   - Even against a Quarterfinalist (`LisboaCincoFC`), we matched them kick-for-kick (`769` vs `770`) and won the territorial battle in 7 of 10 matches.
2. **First-Half Defensive Solidity (`Fixo` + `GK` Ellipse Bisector):**
   - Across all 10 tournament matches, we held `LisboaCincoFC` to **0 first-half goals** (`5` clean-sheet `0–0` draws overall), validating that our `gk_ellipse_bisector_pos` + long-range `shot_threat` raycast + `Fixo` central screen effectively neutralized direct shots.
   - In pre-tournament testing, this defensive core (`v3`) conceded only **2 goals in 30 sparring matches** (`0 GA` vs `TeamBetaHeuristic`, `1 GA` vs `TeamAlphaHeuristic`, `1 GA` vs `TeamAlphaRL`).
3. **Velocity-Compensated Strikes & Open-Net Detection (in `v2`):**
   - Before `v3`'s dribbling regression, `v2`'s combination of `velocity_compensated_kick_dir`, `is_shot_dangerous`, and far-post passing produced **25 GF / 5 GA (`18W–9D–3L`)** across 30 sparring matches (`13–1` vs `TeamAlphaHeuristic`, `5–3` vs `TeamBetaHeuristic`, `7–1` vs `TeamAlphaRL`).

---

## 5. What Strategies Led to Unfavorable Results (and Why) + Lessons for Future Tournaments

### Root Causes of the `0–6` Round 1 Exit

1. **Critical Coaching Error — Promoting `v3` Over `v2` Despite a `-48%` Offensive Collapse:**
   - In pre-tournament evaluation, `v3` beat `v2` `4W–14D–2L` in self-play and shut out `TeamBetaHeuristic` `2–0`, so we promoted `v3`. However, `v3`'s scoring across the exact same 30 sparring matches had **collapsed by 48%** (`25 GF -> 13 GF`: `5 -> 2` vs Beta, `13 -> 8` vs AlphaHeur, `7 -> 3` vs AlphaRL).
   - **Code-Level Culprit #1 (`weave_y` Oscillation):** In `v3`'s `dribble_space` branch (`bot.py`), when `shot_blk > 0.42`, `weave_y` snapped laterally by `±95px` around the nearest front opponent. That abrupt aim jump swung the behind-the-ball approach target (`app_x, app_y`) sideways tick-to-tick, causing `best_prim` to **stutter and circle behind the ball** in the attacking third instead of driving decisively or firing a pass/shot. That single defect explains why we spent `51–59%` of 7 matches in `LisboaCincoFC`'s half and scored **`0` goals**.
   - **Code-Level Culprit #2 (Over-Conservative Shot Gating + Passive Kickoff Wing):** `is_shot_dangerous` suppressed mid-range and rebound-generating shots unless `abs(y_goal - gk_y_proj) > gk_reach`, while `v3` also pulled `ala_ball_slot` back to `x = -105` on kickoff (removing the immediate vertical wing overload that `v2` had at `x = -18`). Against an elite rotating opponent that rarely gifted open nets, waiting for a "mathematically unsaveable" shot meant **never pulling the trigger**.
2. **High Gegenpress Exposure Against Fluid 4-0 Rotations:**
   - `SturmPress FC`'s `gegenpress_active` logic pushed `ala_ball_slot` high (`bx - 95` when `bx > 180`) while `pivot_far_slot` stayed forward. Against linear `v0` bots, this forced turnovers; against `LisboaCincoFC`'s **Portuguese 4-0 / 1-2-1 fluid rotations**, one quick diagonal bypass left our `Fixo` and `GK` exposed in 2v1 / 3v2 transitions. Tellingly, we lost both Leg 1 Seed 1501 (`+49.5` avgBallX) and Leg 2 Seed 1501 (`+64.3` avgBallX) despite dominating field tilt—classic counter-press overcommitment.
3. **Single-Threat Box Marking & Blind GK Clears:**
   - Our `Fixo`'s `box_opp_threat` tracked only the single opponent closest to our goal (`best_box_d`), leaving a second late-arriving *segundo palo* runner free during 4-0 rotations.
   - Our GK's angled clear chose `clear_y = ±190` based solely on `near_opp[1]`, without checking `lane_blocked_score` for a second opponent waiting on the flank—recycling possession straight back to `LisboaCincoFC` in the second half.
4. **Mismatch With the `tournament_v1` Meta:**
   - Champion `AtleticoCholismo` (`11 GF / 3 GA` in 56 matches, `0.054 GA/match`) and runner-up `BavariaSweeperFC` proved that on the `huge` pitch, **compact mid/low-block discipline + touchline traps + ruthless counter-attacking efficiency** beats high-line counter-pressing. High presses burn positioning structure for marginal midfield possession that rarely converts against organized angle-bisector keepers.

### Actionable Lessons for `tournament_v2`
1. **Never Promote a Defensive Snapshot That Cuts Goal-Scoring by >20%:** Require new candidates to maintain or improve **both** GF/match and GD across diverse sparring styles—not just win low-scoring self-play ties (`4W–14D–2L`).
2. **Eliminate Oscillatory Dribble Aiming:** Replace reactive `±95px` `weave_y` flips with Hysteresis-locked lane selection or **intentional wall-bank passes / one-two give-and-gos** to bypass a front blocker cleanly.
3. **Generate Chaos & Rebounds Around Elite GKs:** Lower the shot-gating threshold when a teammate is positioned to crash the far post (`pivot_far_slot` inside `x > 520`), and actively use **dasherboard bank-crosses** and **sharp corner cutbacks** rather than waiting for an unobstructed direct shot.
4. **Conditional Gegenpress -> Compact Mid-Block:** Only trigger a 2-man high press when the opponent is pinned on the sideline with no clear forward outlet (`lane_blocked_score` high); otherwise, immediately drop into a **compact 2-2 / Cholismo mid-block** with `Fixo` + weak-side `Ala` protecting both central and far-post lanes.
5. **Lane-Verified GK Distribution:** Score GK clear angles using `lane_blocked_score` against *all* opponents (plus teammate target bonus) so every save launches a clean transition rather than a turnover.
