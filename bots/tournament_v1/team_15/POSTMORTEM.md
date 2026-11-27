# Coaching Postmortem — `team_15` (`LisboaCincoFC`)

**Tournament:** HaxBall 5v5 `huge` Heuristic Championship (`tournament_v1`)  
**Final Finish:** **Quarterfinals** (Round 1 Winner `5W-5D-0L [6-0]`, Quarterfinal 3 `1W-7D-2L [3-4]`)  
**Bot:** [`bots/tournament_v1/team_15/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v1/team_15/bot.py)  
**Faults Across All 20 Tournament Matches:** `0`

---

## 1. Tournament Result & Telemetry Summary

Across 20 regulation tournament matches (`10` in Round 1 + `10` in Quarterfinal 3), `LisboaCincoFC` finished **`6W–12D–2L`** (**`9 GF / 4 GA`**, **`+5 GD`**, `0` faults). We produced the **biggest blowout of Round 1** (`6–0` aggregate vs `SturmPress FC`, including the Round 1 Highlight `2–0` victory on seed `1502`) and the **highest-scoring tie of the knockout rounds** (`3–4` aggregate vs `InterVelascoFS`, including the Round 2 Highlight `1–2` thriller on seed `2301`).

### Round-by-Round Aggregate Summary

| Round | Opponent | Record (W-D-L) | Score `[GF-GA]` | Red `[GF-GA]` | Blue `[GF-GA]` | Avg Poss | Avg Kicks (Us-Opp) | Avg Canon Ball X | Faults |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Round 1 (R16, Tie 5)** | `SturmPress FC` (`team_02`) | **`5W–5D–0L`** | **`6–0`** | `4–0` | `2–0` | **`52.6%`** (`5547`–`4992`) | `77.0`–`76.9` | `+17.5` | `0` |
| **Round 2 (QF 3, Tie 3)** | `InterVelascoFS` (`team_10`) | `1W–7D–2L` | `3–4` | `1–2` | `2–2` | `45.8%` (`4819`–`5695`) | `72.9`–`77.3` | `-2.1` | `0` |
| **Tournament Total** | **2 Ties (20 Matches)** | **`6W–12D–2L`** | **`9–4`** | **`5–2`** | **`4–2`** | **`49.2%`** | **`75.0`–`77.1`** | **`+7.7`** | **`0`** |

*(Canonical Ball X is oriented so `+X` is `LisboaCincoFC`'s attacking direction.)*

### Match-by-Match Telemetry

#### Round 1 — `LisboaCincoFC` (v4) vs `SturmPress FC` (`team_02`)
| Match | Side | Seed | Result | Kicks (Us-Opp) | Possession (Us%) | Canon `avgBallX` |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| M01 | Blue | 1501 | **W `1–0`** | 73–71 | 54.9% (`5734`–`4705`) | `-49.5` |
| M02 | Blue | 1502 | **W `1–0`** | 90–81 | 56.4% (`5892`–`4551`) | `+6.4` |
| M03 | Blue | 1503 | D `0–0` | 71–68 | 50.9% (`5441`–`5242`) | `-42.0` |
| M04 | Blue | 1504 | D `0–0` | 71–73 | 57.4% (`6128`–`4555`) | `-84.8` |
| M05 | Blue | 1505 | D `0–0` | 84–75 | 53.8% (`5747`–`4937`) | `+170.3` |
| M06 | Red | 1501 | **W `1–0`** | 78–84 | 53.0% (`5532`–`4910`) | `-64.3` |
| M07 | Red | 1502 | **W `2–0`** *(R1 Highlight)* | 72–77 | 47.8% (`4882`–`5322`) | `+38.0` |
| M08 | Red | 1503 | **W `1–0`** | 76–68 | 47.1% (`4921`–`5521`) | `+108.0` |
| M09 | Red | 1504 | D `0–0` | 72–91 | 48.7% (`5198`–`5485`) | `+133.4` |
| M10 | Red | 1505 | D `0–0` | 83–81 | 56.1% (`5994`–`4690`) | `-40.5` |

#### Quarterfinal 3 — `LisboaCincoFC` (v5) vs `InterVelascoFS` (`team_10`)
| Match | Side | Seed | Result | Kicks (Us-Opp) | Possession (Us%) | Canon `avgBallX` |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| M01 | Red | 2301 | **L `1–2`** *(R2 Highlight)* | 84–93 | **39.4%** (`3922`–`6032`) | **`-104.0`** |
| M02 | Red | 2302 | D `0–0` | 76–78 | 50.8% (`5422`–`5260`) | `-4.0` |
| M03 | Red | 2303 | D `0–0` | 81–81 | 45.5% (`4859`–`5824`) | `+157.0` |
| M04 | Red | 2304 | D `0–0` | 67–78 | 48.2% (`5151`–`5526`) | `+22.1` |
| M05 | Red | 2305 | D `0–0` | 83–69 | **37.7%** (`4027`–`6657`) | `-96.8` |
| M06 | Blue | 2301 | D `0–0` | 68–79 | 51.1% (`5459`–`5220`) | `-20.1` |
| M07 | Blue | 2302 | **W `1–0`** | 72–71 | 40.3% (`4207`–`6233`) | `+52.9` |
| M08 | Blue | 2303 | **L `0–1`** | 65–79 | 52.6% (`5495`–`4954`) | `+62.7` |
| M09 | Blue | 2304 | D `0–0` | 66–66 | 45.5% (`4864`–`5815`) | `-149.4` |
| M10 | Blue | 2305 | D `1–1` | 67–79 | 46.9% (`4786`–`5425`) | `+58.3` |

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`LisboaCincoFC` was built around **Jorge Braz's World Cup- and Euro-winning Portuguese Futsal system**, translated directly into 2D HaxBall physics on the `huge` stadium (`1500x640`):

1. **Fluid 4-0 Build-Up $\leftrightarrow$ 1-2-1 Diamond Penetration**:
   - **Phase A (4-0 Build-Up, `bx < 120`)**: The two *Alas* (wingers) stretch wide (`|y| ≈ 215`) and stagger vertically—with the weak-side *Ala* morphing into a **Hybrid Pivô** target outlet (`bx + 255`)—while the *Fixo* anchors centrally behind the ball (`bx - 220`) to create passing triangles and prevent counter-turnovers.
   - **Phase B (1-2-1 Diamond Penetration & Dual Cutbacks, `bx >= 120`)**: The weak-side *Ala* aggressively attacks the **second post** (`x ≈ pitch_hw - 108`, `y ≈ ±46..114`), while on deep wide/corner entries (`bx > 480, |by| > 95`) the strong-side *Ala* holds the **penalty spot** (`x = pitch_hw - 170, y = ±18`), giving the carrier two cutback tap-in targets.
2. **Dynamic Role Assignment with Hysteresis**:
   - **Portero (Sweeper-Keeper)**: Sticky closest to own goal (`-170` hysteresis); uses ellipse angle-bisector positioning (`portero_ellipse_pos`), steps out more aggressively on 1v1s, parries desperate shots, avoids kicking directly into nearby opponents, and distributes long outlet passes to open outfielders.
   - **Primary (1st Attacker / 1st Presser)**: Fastest physics-exact Time-to-Intercept (TTI) with goal-side bias (`+4.0` penalty if wrong-sided) and hysteresis (`-3.0`), using velocity-compensated kick normals (`velocity_compensated_kick_dir`) and a 7-ray goal-mouth scanner (`scan_best_goal_target`).
   - **Fixo (Cover / Anchor)**: Protects the central lane behind the ball (`bx * 0.64 + (-pitch_hw) * 0.36` defensively), tracks central runners behind the ball, and recycles clearances.
   - **Pressão Alta (High Counter-Press Trap)**: When the opponent has the ball deep in their own third (`bx > 280`), the ball-side *Ala* stays high (`bx - 45`) to intercept clearances and rifle velocity-compensated one-timers into the open corner.
3. **Physics-Specific Micro-Mechanics**:
   - **Power-Shot Momentum Carry**: Delays kicking by 1–2 ticks when unpressured in midfield (`bx < 380, opp_close > 78, bvx < 1.1`) to impart forward velocity before striking (`7+` speed shots).
   - **Wall-Scrum Pop-Out**: Breaks sideline deadlocks (`|by| > 255, speed < 0.65`) by popping the ball inward and forward.
4. **Between-Round Scouting Adaptation (v4 $\rightarrow$ v5 for QF 3 vs `InterVelascoFS`)**:
   - Scouting `round_1/round_summary.json` showed `InterVelascoFS` (`4W–5D–1L [5–1]`) dominated possession (`~54.5%`) and pushed `avgBallX` aggressively forward (`+141` to `+163`), with their lone R1 loss coming when `avgBallX = +163.29`.
   - In response, **v5** added two changes: (a) a **+1.6 pass-value bonus for weak-side diagonal switches** (`bx > 80`, `|lead_y - by| > 150`, `recv_opp_d > 80`), and (b) a **spring-loaded weak-side counter outlet**, pushing the weak-side *Ala* upfield (`clamp(bx + 65, -150, 265)`) whenever `bx >= -340` (shifting our far-post tracking threshold back from `bx < -150` to `bx < -340`).

---

## 3. Research & Web Search Sources

We used **5 total web searches** (4 pre-tournament out of 10 allowed, plus 1 between-round out of 1 allowed):

1. **`"Jorge Braz Portugal futsal tactics 1-2-1 diamond 4-0 hybrid rotation pivot"`** (Pre-tournament)
   - *Key Concepts & Sources*: FIFA Training Centre & Portuguese futsal tactical analyses of Jorge Braz's fluid morphing between 4-0 (stretching blocks) and 1-2-1 diamond (central penetration), *dualities* (pairs), and the hybrid/searching pivot.
   - *Impact on Bot*: Directly shaped our two-phase offensive geometry (`bx < 120` 4-0 width + Hybrid Pivô vs. `bx >= 120` 1-2-1 diamond + second-post crash).
2. **`"futsal 5v5 defensive principles cover balance pressing trap goalkeeper positioning"`** (Pre-tournament)
   - *Key Concepts & Sources*: The FA, SportSessionPlanner, and futsal coaching guides on the 4-pillar defensive hierarchy (1st Defender Pressure, 2nd Defender Cover, Weak-Side Balance, Sideline Trapping) and the *Portero* ball-line & ellipse positioning concepts.
   - *Impact on Bot*: Shaped `portero_ellipse_pos`, our *Fixo* central cover/runner-tracking role, and our Round 1 weak-side far-post balance.
3. **`"futsal second post cutback passing triangles wall pass quick transition counterattack"`** (Pre-tournament)
   - *Key Concepts & Sources*: Futsal combination-play guides on passing triangles, *paredes* (wall passes), crashing the second post, and baseline cutbacks against sliding goalkeepers.
   - *Impact on Bot*: Drove our `is_second_post_cutback` pass-scoring bonuses (`+3.2` to `+4.0`), dual cutback positioning (second post + penalty spot), and live-shot rebound crashing.
4. **`"indoor soccer wall pass bank shot corner trap breakout futsal kickoff set piece tactics"`** (Pre-tournament)
   - *Key Concepts & Sources*: Indoor arena soccer / futsal guides on using boards as passing lanes, avoiding dead-corner traps, and structured kickoff routines.
   - *Impact on Bot*: Influenced our staggered alternating kickoff routine (`mem.kickoff_side`), wall-scrum inward pop-outs, and bounce-aware `ray_crosses_x` shot/own-goal verification.
5. **`"how to beat Jesus Velasco Inter Movistar futsal 4-0 3-1 high press counterattack tactics"`** (Between R1 & QF)
   - *Key Concepts & Sources*: Tactical breakdowns of countering Inter Movistar's 2-1-1 / man-marking high press via quick cross-court switches, *equilibrio* (rest defense), and accelerating past the first press wave.
   - *Impact on Bot*: Motivated v5's diagonal switch bonus (`+1.6`) and high weak-side counter-outlet—though as analyzed below, we over-committed on the outlet at the expense of *equilibrio*.

---

## 4. What Strategies Worked (and Why)

1. **Pre-Tournament v4 Architecture & Defensive Steel (R1: `6–0`, 10/10 Clean Sheets)**:
   - Against `SturmPress FC`'s Klopp-style *Gegenpressing*, our v4 bot was practically untouchable: **0 goals conceded in 10 matches**, `52.6%` possession, and 5 wins across both Red (`4–0`) and Blue (`2–0`).
   - Our **v4 Portero + Fixo + v4 Weak-Side Balance** trio neutralized high pressing cleanly: the *Portero*'s non-blocked outlet clears and desperate close-range parries prevented cheap rebounds, while the *Fixo* consistently screened the central lane.
2. **Velocity-Compensated One-Timers & Dual Cutback Finishing (9 GF in 20 Matches)**:
   - We scored **9 goals across 20 tournament matches** (`0.45 GF/match`), one of the highest attacking outputs in the field—including **3 goals against `InterVelascoFS`** (who only conceded `1` goal in Round 1 and `2` goals in the Semifinals!).
   - Aligning wingers along the velocity-compensated open-corner strike vector (`velocity_compensated_kick_dir`) during rebounds and cutbacks turned loose balls in the box into clinical finishes (e.g., our `2–0` R1 Highlight and `1–0` M07 QF win).
3. **Disciplined Pre-Tournament Self-Play & Diverse Sparring (200 Matches)**:
   - Iterating from v1 $\rightarrow$ v2 (failed experiment: holding shots too long + pushing *Fixo* too high) $\rightarrow$ v3 (beat v1 `7W–11D–2L [8–3]` in self-play) $\rightarrow$ v4 (beat `TeamBetaHeuristic` `7W–11D–2L [8–3]` across Red & Blue) gave us a genuinely strong, generalizable base with **0 faults** across all 200 prep matches and all 20 tournament matches.

---

## 5. What Strategies Led to Unfavorable Results (and Why) + Lessons for Future Tournaments

### Why We Fell `3–4` to `InterVelascoFS` in Quarterfinal 3

1. **The v5 Between-Round Over-Adjustment Backfired Against a Far-Post Specialist**:
   - In Round 1 (`v4`), our weak-side *Ala* tracked back to mark dangerous far-post opponents whenever `bx < -150.0` and stayed compact (`bx - 80`) otherwise. That produced **10 straight clean sheets (`0 GA`)**.
   - Before QF 3, we tried to punish `InterVelascoFS`'s high `avgBallX` by pushing our weak-side *Ala* upfield (`clamp(bx + 65, -150, 265)`) whenever `bx >= -340.0`—leaving only the *Primary* and *Fixo* to contest the entire midfield and edge of the box (`[-340, -150]`).
   - **The telemetry confirms the cost**:
     - Our possession collapsed from **`52.6%` in R1 to `45.8%` in QF 3** (dropping to `39.4%` in the decisive `1–2` M01 loss and `37.7%` in M05).
     - Our goals conceded jumped from **`0.00 GA/match` (0 in 10) to `0.40 GA/match` (4 in 10)**—and `InterVelascoFS`'s exact specialty was Spanish Futsal **2-2 Box & *segundo palo* (far-post) tap-ins**! Pulling our weak-side *Ala* upfield handed them the exact midfield control and far-post transition window they thrived on.
   - In hindsight, our 20-match between-round self-play test (`v5` vs `R1`: `4W–13D–3L [5–4]`, `+1 GD`) was within noise and did **not** test `v5` against an aggressive possession/far-post sparring opponent before shipping it.
2. **Kick-Volume & Transition Deficit in Red Leg (`1–2` across 5 matches)**:
   - As Red in QF 3, `InterVelascoFS` out-kicked us `399–391` and held `55.7%` possession (`29,299` vs `23,381` ticks), pinning us in M01 (`canonAvgBallX = -104.0`, `1–2` loss). Even when we played well as Blue (`2–2`, including a `1–0` win in M07 and `1–1` in M10), losing M08 (`0–1` despite `52.6%` possession and `+62.7 avgBallX`) sealed the `3–4` aggregate defeat.
3. **Broader Tournament Meta Lesson (`AtleticoCholismo`'s Championship Blueprint)**:
   - Champion `AtleticoCholismo` (`team_08`) won the tournament by conceding only **3 goals in 56 matches (`0.054 GA/match`)** and shutting out `BavariaSweeperFC` `2–0` in the 20-match Final. In 5v5 `huge` HaxBall, **defensive compactness and zero-leakage transition cover win titles** far more reliably than trading defense for high outlets.

### Actionable Recommendations for `tournament_v2`

1. **Never Sacrifice Defensive Balance for a High Outlet**: Keep all 4 outfielders compactly connected in defensive transition (`bx < 0`); only release a weak-side counter-runner *after* possession is actually won (`we_have_control`), never while the opponent still controls the ball in `[-340, -150]`.
2. **Require Higher Statistical Confidence Before Shipping Between-Round Tweaks**: With only 20 between-round matches, split them **10 vs prior-round snapshot + 10 vs a diverse defensive/possession benchmark**, and only ship changes that preserve defensive GA (e.g., `GA <= baseline`) rather than chasing a `+1 GD` self-play edge.
3. **Add Scoreline-Aware Game Management**: In regulation matches (especially when leading `1–0` late in the clock), shift into a tighter mid/low-block (*Cholismo*-style *equilibrio*) to lock down wins—turning matches like M10 (`1–1`) or M01 (`1–2`) into clean `1–0` victories.
4. **Upgrade Possession Retention Under High Press**: Add explicit **safe back-pass recycling to the *Fixo* or *Portero*** when the primary carrier is double-teamed (`opp_close < 75` with forward lanes blocked), rather than forcing contested 50/50 clearances that surrender possession (`45.8%` in QF 3).

---

## Between-Round Scouting Adjustments & Measured Impact

### Pre-QF Adjustment (`v4` $\rightarrow$ `v5`, targeting `InterVelascoFS` in Quarterfinal 3)

#### 1. Round 1 Scouting Findings & Between-Round Web Search
- **Round 1 Telemetry Scouted (`replays/tournament_v1/round_1/round_summary.json`, Tie 6: `AtleticoLoco` vs `InterVelascoFS`)**:
  - `InterVelascoFS` (`team_10`) won Round 1 **`4W–5D–1L [5–1]`** (`0` faults), winning possession in **7 of 10 matches** (`~54.5%` average possession) with disciplined kick volume (`~72.8` kicks/match).
  - They pushed their block aggressively into the opponent's half (`avgBallX` reaching `+141.18`, `+103.33`, and `+163.29` as Red, and `-88.31` / `-76.42` as Blue).
  - Their **lone Round 1 defeat (`0–1`)** came in their highest-line match (`avgBallX = +163.29`, `4891` vs `5555` possession ticks), which we interpreted as a counterattack vulnerability behind an over-committed high press.
- **Between-Round Web Search (1/1 budget)**:
  - Query: `"how to beat Jesus Velasco Inter Movistar futsal 4-0 3-1 high press counterattack tactics"`
  - Key takeaways applied: break aggressive 2-1-1 / ball-side shifting pressure with **rapid cross-court diagonal switches** to isolate the weak side, and accelerate immediately into vertical transitions behind the first press wave.

#### 2. Exact Code & Parameter Adjustments (`v4` $\rightarrow$ `v5`)
Only two targeted blocks were modified in [`bots/tournament_v1/team_15/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v1/team_15/bot.py):

1. **Weak-Side Diagonal Switch Bonus (Pass Valuation Engine)**:
   - Added a new pass-scoring branch (`val += 1.6`) whenever:
     - `bx > 80.0` and `lead_x > 200.0` (attacking half),
     - `lead_y * by < 0.0` and `abs(lead_y - by) > 150.0` (cross-court switch to opposite flank),
     - `recv_opp_d > 80.0` and `blk < 0.45` (receiver wide open with a clean passing lane).
2. **Spring-Loaded Weak-Side Counter Outlet (Defensive Weak-Side *Ala* Positioning)**:
   - Shifted the deep far-post emergency marking threshold back from **`bx < -150.0`** (tracking opponents at `ox < -120.0`, clamping `tx` to `[-pitch_hw + 160, -80]`) to **`bx < -340.0`** (tracking opponents at `ox < -180.0`, clamping `tx` to `[-pitch_hw + 160, -100]`, fallback `bx - 50.0`).
   - Whenever **`bx >= -340.0`** while defending (`not we_have_control`), changed the weak-side *Ala*'s target from compact balance **`tx = clamp(bx - 80.0, -pitch_hw + 220.0, 250.0), ty = lane_sign * 110.0`** to a high counter-outlet **`tx = clamp(bx + 65.0, -150.0, 265.0), ty = lane_sign * 150.0`** (a `+145`-unit forward shift in midfield!).

#### 3. Pre-QF 20-Match Validation Results (20/20 Between-Round Budget)
Evaluated via `haxball-cli ipc-match --batch-size 10 --team-size 5 --preset huge --jitter 10.0 --timeout-ms 250` against our Round 1 (`v4`) snapshot:

| Validation Matchup | Matches | `v5` Record (W-D-L) | `v5` `[GF-GA]` | `v5` Faults |
| :--- | :---: | :---: | :---: | :---: |
| `v5` (Red) vs `R1/v4` (Blue) — seed `501` | 10 | **`3W–7D–0L`** | **`4–1`** | `0` |
| `R1/v4` (Red) vs `v5` (Blue) — seed `502` | 10 | `1W–6D–3L` | `1–3` | `0` |
| **Combined `v5` vs `R1/v4`** | **20** | **`4W–13D–3L`** | **`5–4` (`+1 GD`)** | **`0`** |

Because `v5` edged `R1/v4` by `+1 GD` overall with `0` faults on both sides, we shipped `v5` into Quarterfinal 3.

#### 4. Measured Tournament Impact: Round 1 (`v4`) vs Quarterfinal 3 (`v5`)

| Metric | Round 1 (`v4` vs `SturmPress FC`) | Quarterfinal 3 (`v5` vs `InterVelascoFS`) | Delta (`QF - R1`) |
| :--- | :---: | :---: | :---: |
| **Tie Record (W-D-L)** | **`5W–5D–0L`** | `1W–7D–2L` | `-4W, +2D, +2L` |
| **Goals For / Against `[GF-GA]`** | **`6–0` (`+6 GD`)** | `3–4` (`-1 GD`) | `-3 GF, +4 GA` |
| **Red / Blue Splits `[GF-GA]`** | Red `4–0` / Blue `2–0` | Red `1–2` / Blue `2–2` | Red `-3/-2`, Blue `0/-2` |
| **Average Possession** | **`52.6%`** (`5547` vs `4992` ticks) | **`45.8%`** (`4819` vs `5695` ticks) | **`-6.8%`** (`-728` ticks/match) |
| **Average Kicks (Us vs Opp)** | `77.0` vs `76.9` (`+0.1`) | `72.9` vs `77.3` (`-4.4`) | `-4.1` kicks/match |
| **Avg Canonical `avgBallX`** | **`+17.5`** | **`-2.1`** | **`-19.6`** units |
| **Faults** | `0` | `0` | `0` |

#### Honest Assessment: What Helped vs. What Backfired
- **What Helped (Diagonal Switch Bonus)**: `v5` remained genuinely dangerous going forward—scoring **3 goals** against `InterVelascoFS` (more than `AtleticoLoco`'s `1` in R1 and `BavariaSweeperFC`'s `2` in SF 2!), including a `1–0` counter-punch win in M07 despite only `40.3%` possession and `1–1` in M10.
- **What Backfired (Weak-Side Counter Outlet `+145`-unit Shift & `-150` $\rightarrow$ `-340` Far-Post Threshold)**:
  - Shifting the weak-side *Ala* from `bx - 80` to `bx + 65` whenever `bx >= -340` **directly undermined both midfield possession and far-post transition defense**.
  - Our possession cratered from `52.6%` to `45.8%` (falling to `39.4%` in the decisive `1–2` M01 loss and `37.7%` in M05), and our defensive record flipped from `0.00 GA/match` (10/10 clean sheets in R1) to `0.40 GA/match` (4 GA in QF 3)—against a Spanish Futsal opponent specifically built around **2-2 Box & *segundo palo* (far-post) tap-ins**.
  - **Key Takeaway**: The `v5` vs `R1/v4` `+1 GD` (`5–4`) self-play margin was far too small to justify weakening a proven `0.00 GA/match` defensive block. Keeping `v4`'s compact `-150` weak-side balance while adding *only* the `+1.6` diagonal switch bonus would likely have given us a much stronger chance to advance past `InterVelascoFS`.
