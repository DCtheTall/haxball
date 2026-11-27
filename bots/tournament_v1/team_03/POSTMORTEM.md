# Coaching Postmortem — `team_03` (`GrandeCatenaccio`)

**Tournament:** HaxBall `tournament_v1` (16-Team 5v5 Pure-Heuristic Championship, `huge` stadium)  
**Club:** `GrandeCatenaccio` (`bots/tournament_v1/team_03/bot.py`)  
**Finish:** Eliminated in Round 1 (Round of 16) by `DeaBergamoFC` (`team_14`)  

---

## 1. Tournament Result & Telemetry Summary

`GrandeCatenaccio` exited in Round 1 (Tie 7) against Gian Piero Gasperini-inspired **`DeaBergamoFC` (`team_14`)** with a **`0W–8D–2L` (`0 GF – 2 GA`, `GD: -2`, `0 Faults`)** record across 10 regulation matches (5 as Red, 5 as Blue, 0 tiebreakers).

### Per-Match Breakdown (Tie 7: `team_03` vs `team_14`)

| Leg & Seed | GC Side | Score (GC–Dea) | Kicks (GC–Dea) | Possession Ticks (GC–Dea) | GC Poss % | `avgBallX` (GC Attack `+X`) | Goal Tick |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Leg 1 — `1701` | Red | **0–1** | 69–80 | 5,292–5,150 | 50.7% | `-9.62` | `7,322` (2:02) |
| Leg 1 — `1702` | Red | 0–0 | 70–82 | 6,097–4,586 | 57.1% | `+189.03` | — |
| Leg 1 — `1703` | Red | 0–0 | 85–75 | 5,191–5,495 | 48.6% | `-112.00` | — |
| Leg 1 — `1704` | Red | 0–0 | 79–80 | 5,863–4,820 | 54.9% | `+89.42` | — |
| Leg 1 — `1705` | Red | 0–0 | 81–82 | 5,635–5,047 | 52.8% | `-238.14` | — |
| Leg 2 — `1701` | Blue | 0–0 | 85–79 | 5,694–4,989 | 53.3% | `-47.44` | — |
| Leg 2 — `1702` | Blue | 0–0 | 85–84 | 6,018–4,664 | 56.3% | `+49.04` | — |
| Leg 2 — `1703` | Blue | 0–0 | 79–84 | 5,203–5,483 | 48.7% | `+25.13` | — |
| Leg 2 — `1704` | Blue | 0–0 | 80–73 | 5,585–5,099 | 52.3% | `-93.50` | — |
| Leg 2 — `1705` | Blue | **0–1** | 75–72 | 6,101–4,345 | **58.4%** | `-65.00` | `8,136` (2:15) |
| **Total / Mean** | **5R / 5B** | **0–2** | **788–791** (`78.8` vs `79.1`/m) | **56,679–49,678** | **53.3%** | **`-21.31`** | **2 late goals** |

### Key Telemetry Patterns
- **Elite Defense, Zero Offense:** We kept **8 clean sheets in 10 matches** (`0.20 GA/match`) and did not concede a single goal in the first two minutes of any match (both conceded goals came late, at ticks `7,322` and `8,136`), yet we failed to score a single goal across **108,000 ticks** (`30` minutes of play).
- **Sterile Possession Paradox:** `GrandeCatenaccio` won possession in **8 of 10 matches** (`53.3%` overall) — including a tie-high **`58.4%`** possession in our Leg 2 Seed `1705` loss — yet average ball position remained slightly in our own half (`-21.31`). Even in Leg 1 Seed `1702` where we dominated both possession (`57.1%`) and territory (`avgBallX = +189.03`), we couldn't convert into a goal.
- **Zero Faults:** Perfect IPC compliance (`0` timeouts/faults across all 10 tournament matches and all 200 pre-tournament evaluation matches).

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`GrandeCatenaccio` translated Helenio Herrera's 1960s *Grande Inter* **Catenaccio** merged with the **Futsal 1-2-1 Diamond** (*Portiere*, *Libero/Fixo*, *2 Alas*, *Pivo*) into 2D `huge`-stadium HaxBall:

1. **Portiere (Goalkeeper — Angle-Bisector + Second-Post Awareness):**
   - Stood on the exact goalpost angle bisector (`gk_catenaccio_pos`), stepping off the line on central shots while holding deeper (`depth = 20–42`) whenever an opponent lurked at the far post (*second-post*) so the GK could slide laterally across the goal mouth.
   - Executed trajectory-predicted shot saves (`shot_threat`) and sweeper-keeper box clearances when fastest by kinematic time-to-intercept (TTI).
2. **Libero / Fixo (Sweeper Anchor + Dangerous-Runner Marker):**
   - Patrolled the central pocket behind the ball, capping forward push strictly at `x <= 160` even in possession to prevent breakaways.
   - When defending (`bx < 40`), actively identified the most dangerous unmarked attacker (`danger_opp`, prioritizing far-post runners) and blended goal-side marking into its anchor position.
3. **Compact 4-Man Low Block Out of Possession:**
   - When the opponent held initiative, both Alas dropped goal-side of the ball (`bx - 108` ball-side, `bx - 90` weak-side), creating a four-player defensive shield (GK + Libero + 2 Alas) behind the ball.
4. **Primary Carrier / Finisher + Futsal 1-2-1 Attack:**
   - Selected via exact damped-kinematics TTI with hysteresis and wrong-side penalty.
   - Used velocity-compensated kick normals (`velocity_compensated_kick_dir`), a 7-point goal-mouth shot evaluator (`evaluate_best_shot`), far-post square passes (`cross_box_tapin`), attack-corner cutbacks, and sideline wall-passes (*paredinha*) when pressed on the flank.
   - On live attacking shots (`attack_shot_live`), both Alas crashed the golden rebound zone (`x = 624, y = ±54`), while off-ball Alas pre-aligned behind incoming passes for one-timer finishes.

---

## 3. Research & Web Search Sources

We used **`4 / 10`** web searches during pre-tournament preparation to ground our tactical model:

1. **Query:** `"futsal 1-2-1 diamond formation defensive block counter attack tactics fixo ala pivo"`  
   - *Key Sources/Concepts:* FIFA Training Centre, FutsalTA, 5-a-side coaching guides — established the Fixo/Ala/Pivo division of labor, accordion compactness between Fixo and Pivo, and the "3-second transition" principle upon recovery.
2. **Query:** `"futsal goalkeeper positioning angle cutting second post defense tactics"`  
   - *Key Sources/Concepts:* FIFA Training Centre, futsal GK geometry analysis — introduced the angle-bisector depth ellipse and the **"near-post as long as possible"** rule against 2v1 second-post cross threats, directly inspiring `gk_catenaccio_pos`'s `second_post_threat` depth adjustment.
3. **Query:** `"catenaccio libero sweeper low block vertical counter attack soccer tactics"`  
   - *Key Sources/Concepts:* Tactic-Board, GuideToFootball — grounded the untethered *Libero* role (sweeping behind the defensive line + covering runners) and the direct vertical counter-attack philosophy bypassing slow midfield buildup.
4. **Query:** `"futsal pressing trap touchline wall pass give and go counter attack finishing"`  
   - *Key Sources/Concepts:* FutsalStreetSpot, TacticsBoard — inspired our sideline wall-pass (*paredinha*) escape logic, *Paralela* touchline runs, and far-post tap-in finishing patterns.

---

## 4. What Strategies Worked (and Why)

1. **The Compact 4-Man Defensive Block & Second-Post Libero Marking:**
   - Dropping both Alas goal-side in `v4` cut our goals conceded against `TeamBetaHeuristic` from `11` to `6` in 20 pre-tournament matches and held `DeaBergamoFC` (a Quarterfinalist!) to **`0.20 GA/match`** (`8` clean sheets in `10` games).
   - Combining `gk_catenaccio_pos` (second-post depth awareness) with `danger_opp` Libero marking neutralized routine cross-box tap-ins for over 90% of every match.
2. **Exact Kinematics, Velocity-Compensated Kicks, and Zero Own-Goal Discipline:**
   - Precomputed `DRIFT_FACTOR`/`REACH_RADIUS` TTI tables, `velocity_compensated_kick_dir`, and `is_kick_own_goal_risk` produced clean ball winning (`53.3%` possession against an aggressive Gasperini man-marking press) and **zero** self-inflicted errors or protocol faults.
3. **Strong Performance vs. Unstructured / High-Press Styles:**
   - In pre-tournament sparring, the system crushed `GoalieBot` (`10-0`, `29-0` goals), `TeamAlphaRL` (`24-4` across 40 matches including `12-2` in `v4`), and `TeamAlphaHeuristic` (`17-4` across 30 matches).

---

## 5. What Strategies Led to Unfavorable Results (and Why) + Lessons for Future Tournaments

### Root Causes of Our `0–2` Round 1 Exit

1. **Over-Correction Into Passive Defense (`v3` → `v4` Trade-Off):**
   - Look at our own pre-tournament `v4` warning sign: against `TeamBetaHeuristic`, `v4` dropped GA from `11` to `6` in 20 matches, **but our GF collapsed from `6` to `1` (`0-2` Red, `1-4` Blue)**!
   - Why? When we changed both Alas in `v4` to drop deep (`bx - 108` and `bx - 90`) whenever `not we_have_control`, we **abandoned the true Catenaccio Pivo counter-outlet**! The moment we won possession in our own half (`bx < -150`), all 4 outfielders were packed deep in our own defensive third. There was **no high Pivo outlet** to launch a 3-second vertical counter-attack, so `DeaBergamoFC`'s man-marking press immediately swarmed our carrier in our own half (`avgBallX = -21.31` despite `53.3%` possession!).
2. **Lack of True Score-Creation Tools Against Elite Angle-Bisector GKs:**
   - In `tournament_v1`'s ultra-defensive meta (the Championship Final itself had `18` 0-0 draws out of 20!), every top bot had a strong angle-bisector GK + sweeper CB.
   - Our Primary still fired routine forward shots from `bx = 180–400` whenever `abs(y_goal - opp_gk[1]) >= 40`, which an elite GK easily saved and cleared — explaining how we took `78.8` kicks/match with `53.3%` possession yet scored `0` goals.
   - Meanwhile, our far-post square pass (`cross_box_tapin`) required a teammate already ahead at `lead_x > 365`, which rarely happened quickly enough because our weak-side Ala was recovering all the way from `bx - 90`!
3. **Stagnant Kickoff & Lack of Deliberate Bank/Carom or Bait-the-Press Geometry:**
   - In `v4`, we reverted kickoff to a generic `open_goal_y * 0.35` straight strike with static Alas at `x = -24, y = ±150`, forfeiting a structured set-piece advantage.
   - We also never implemented deliberate **corner-wall carom crosses** (bouncing the ball off the opponent's end-wall/corner into the far-post slot) or **GK-baiting** (holding/carrying across the box to force the GK off its bisector before squaring).
4. **Unused Research Budget & Late-Stage Sparring Imbalance:**
   - We only used **4 of 10** web searches and spent our final 40 matches confirming `v4`'s defensive tightness without diagnosing why `v4` scored only **1 goal in 20 matches** against `TeamBetaHeuristic`. In a single-elimination bracket where 80% of matches end `0-0`, a `0.05 GF/match` attack against elite defenses is fatal.

### Actionable Recommendations for `tournament_v2`

1. **Preserve ONE Dedicated High Counter-Outlet (True 1-2-1 Catenaccio):**
   - Never drop all 4 outfielders behind the ball simultaneously. Keep **GK + Libero + ball-side Ala** compact goal-side, while keeping the **weak-side Pivo** staggered `180–260` units ahead of the ball (around midfield when defending deep) so every defensive recovery has an instant vertical outlet before the opponent's press resets.
2. **Design Specifically to Beat Angle-Bisector Goalkeepers:**
   - **Lateral Shift Before Shooting:** When entering `x = 320–520` with space, carry diagonally across the box to force the opponent GK into lateral velocity, then shoot **against the GK's momentum** (the foot they just pushed off).
   - **High-Priority Cutbacks & Corner Bank-Passes:** Treat opponent corners (`x > 560, |y| > 110`) as primary creation zones — use bank-passes off the end/side walls and hard cutbacks to an arriving trailing runner (`x ~ 540–600, y ~ 0`), which break bisector GKs far more reliably than straight shots.
   - **Punish Sweeper-Keepers:** As Champion `AtleticoCholismo` proved in the Final, explicitly detect when the opponent GK steps far off its line (`opp_gk.x < pitch_hw - 120`) and immediately trigger high-priority long shots and cross-box tap-ins.
3. **Evaluate Offense Separately in Pre-Tournament Testing:**
   - Track **`GF/match` against elite defensive sparring partners** (`TeamBetaHeuristic` and our own defensive snapshots) as a first-class metric alongside `GA/match`. Never ship an update (like `v4`) that cuts `GA` in half if it simultaneously drops `GF` by 80%.
4. **Use the Full Research Budget & Score-State Adaptation:**
   - Leverage all 10 searches to study low-block dismantling (overloads, third-man runs, decoy runs to drag the CB/Libero out of the box) and add **score/clock-aware game management** (e.g., tightening into a pure low block when leading `1-0`, and pushing the Libero higher into a 2-3 overload when trailing late).
