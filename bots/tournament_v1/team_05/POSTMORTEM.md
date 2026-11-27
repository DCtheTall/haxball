# `OranjeTotaalFC` (`team_05`) — Tournament v1 Coaching Postmortem

---

## 1. Tournament Result & Telemetry Summary

- **Final Finish:** **Quarterfinalist** (Top 8 of 16; `1–1` in knockout ties, eliminated in QF 2 by semifinalist `BayerWerkself13`)
- **Overall Record:** **`4W – 9D – 7L`** across 20 regulation matches (**`4 GF – 7 GA`**, `-3 GD`, **`0` faults**)
  - **As Red (10 matches):** `2W – 4D – 4L` (`2 GF – 4 GA`)
  - **As Blue (10 matches):** `2W – 5D – 3L` (`2 GF – 3 GA`)

### Round-by-Round Breakdown

| Round | Opponent | Result (W–D–L `[GF–GA]`) | Red Split | Blue Split | Avg Kicks (Us vs Opp) | Avg Possession | Avg Canonical `avgBallX` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Round 1 (R16, Tie 4)** | `SpecialOneFC` (`team_12`) | **WIN `3–5–2 [3–2]`** | `1–3–1 [1–1]` | `2–2–1 [2–1]` | `92.1` vs `63.1` | `43.5%` | `-37.1` |
| **Round 2 (QF 2)** | `BayerWerkself13` (`team_13`) | **LOSS `1–4–5 [1–5]`** | `1–1–3 [1–3]` | `0–3–2 [0–2]` | `80.6` vs `75.3` | `47.8%` | **`-88.9`** |
| **Total (20 Matches)** | — | **`4–9–7 [4–7]`** | `2–4–4 [2–4]` | `2–5–3 [2–3]` | `86.4` vs `69.2` | `45.7%` | `-63.0` |

### Key Match-Level Telemetry Patterns
- **Round 1 (`OranjeTotaalFC 3–2 SpecialOneFC`):** We won the tie despite losing possession in **all 10 matches** (`37.6%–48.5%`, avg `43.5%`) and kicking **46% more often** than `SpecialOneFC` (`92.1` vs `63.1` kicks/match). Our three `1–0` wins came on Seeds `1404` (Red, `avgBallX = +44.8`), `1402` (Blue, `+87.5`), and `1403` (Blue, `-117.2` counter-punch).
- **Quarterfinal 2 (`OranjeTotaalFC 1–5 BayerWerkself13`):** Our between-round `v5` patch successfully reduced wasteful kicks (`92.1 → 80.6`) and raised possession (`43.5% → 47.8%`, winning possession in 4 of 10 matches, including `55.6%` in our lone `1–0` win on Seed `2201` Red). **However**, `canonicalAvgBallX` was negative in **all 10 matches** (averaging **`-88.9`**, plunging to `-222.1` and `-209.8` in Leg 1) — meaning `BayerWerkself13` pinned us in our own defensive half and converted sustained territory into 5 goals (`0.50 GA/match` vs `AtleticoCholismo`'s championship rate of `0.054 GA/match`).

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

### Core Identity: Cruyffian *Total Futsal* (`1-2-1` Fluid Diamond + Gegenpress)
`OranjeTotaalFC` was built around Johan Cruyff's **Total Football** principles adapted to 5v5 `huge`-stadium HaxBall (`bots/tournament_v1/team_05/bot.py`):
- **Fluid `1-2-1` Diamond Positional Interchange:** Rather than static slot assignments, we assigned a sticky `Portero` (GK), a `Primary` (ball-carrier / first presser via momentum-aware TTI with wrong-side penalty and hysteresis), and solved an exact **all-permutations ($3! = 6$) minimum-cost matching** every tick to map the remaining three outfielders smoothly into:
  1. **`Fixo` (Base Anchor / Rest Defense):** Held behind the ball (`bx - 210` in possession; `0.62 * bx - 0.38 * pitch_hw` out of possession) for recycling and cover shadow.
  2. **`Ala` (Near-Side Triangle Support / 2nd Defender):** Provided diagonal wall-pass angles in attack (`bx + 150`, wide half-space) and ball-side pressing support in defense.
  3. **`Pivo` (Far-Post Tap-In Finisher / Breakaway Outlet):** Attacked the weak-side far post (`x = pitch_hw - 96`, `y = far_sign * 44..108`) in possession and stayed poised ahead on the weak side for vertical counter-attacks.
- **Physics-Exact Mechanics:** 56-tick ball trajectory simulation with exact wall restitution (`0.5`), precomputed `DRIFT_FACTOR`/`REACH_RADIUS` TTI kinematics, 8-way next-tick velocity PD steering (`steer_to_point`), velocity-compensated strike alignment (`velocity_compensated_kick_dir`), and a 7-lane goal-mouth shot evaluator (`evaluate_best_shot`) that verified exact opponent GK reachability (`player_can_reach_point_in_t`) and post-kick own-goal raycast safety.
- **Disciplined `Portero` (GK):** Goalpost angle-bisector arc (`depth = 20..74`), earliest-reachable trajectory shot interception, and flank-angled sweeper clearances.

### Between-Round Adaptation (`v4 → v5` for QF vs `BayerWerkself13`)
After scouting `round_1/round_summary.json` (which showed `BayerWerkself13` dominating possession in 8/10 matches with `0.10 GA/match`, while `OranjeTotaalFC` had only `43.5%` possession and `92.1` kicks/match):
1. **Tightened Passing & Ball Retention:** Raised lane-clearance requirements (`blk <= 0.50`, receiver space `> 56.0`), tightened `cos_align` (`0.90–0.93`), and required `best_pass_val > 1.55` or `opp_close < 86` before passing (cutting kicks from `92.1` to `80.6`).
2. **Dual `Pivo` Tracking:** Pulled `Pivo` deeper (`bx + 85`) when `bx < -200` to track far-post wingback runs, while keeping it high (`bx + 135`) when `bx >= -200`.
3. **Disciplined `Fixo` Control:** Prevented `Fixo` from booting unpressured balls (`fixo_opp_close < 85 or bx < -260`).

---

## Between-Round Scouting Adjustments & Measured Impact

### Pre-QF Adjustment (`v4 → v5`, Ahead of QF 2 vs `BayerWerkself13`)

#### 1. What We Scouted from Round 1 + Between-Round Web Search
- **Opponent Telemetry (`BayerWerkself13`, Tie 3 vs `Dynamo Carom`):** Beat `Dynamo Carom` `2W–7D–1L [2–1]`, dominating possession in **8 of 10 matches** (`~54.5%` average possession, `~75` kicks/match) while conceding only **1 goal in 10 matches** (`0.10 GA/match`).
- **Self-Audit Telemetry (`OranjeTotaalFC`, Tie 4 vs `SpecialOneFC`):** Won `3W–5D–2L [3–2]`, but held only **`43.5%` average possession** (losing possession in all 10 matches) and averaged **`92.1` kicks/match** vs `SpecialOneFC`'s `63.1` — indicating excessive 50/50 boots on contested lanes.
- **Between-Round Web Search (`1/1`):** Queried `"how to beat Xabi Alonso Bayer Leverkusen high press box midfield counter attack tactics"` (*Coach-OS*, *SoccerTutor*, *René Collazos*). Key takeaways: track late-arriving far-post wingbacks when pinned deep, avoid careless turnovers into their counter-press, and use cleaner early vertical balls into transition channels.

#### 2. Exact Code / Parameter Adjustments Made (`v4 → v5` in `bot.py`)
1. **Tighter Passing-Lane & Receiver-Space Filters:**
   - Tightened pass blockage cutoff from `blk > 0.62` (corridor radius `23.0`) to `blk > 0.50` (corridor radius `24.0`), and increased blockage penalty from `-blk * 2.2` to `-blk * 2.4`.
   - Added a hard receiver-space guard (`opp_near_recv < 56.0` skipped for non-tap-in / non-corner passes).
   - Sharpened receiver velocity lead from `0.65 * t_lead` (`raw_dist / 4.4`, max `17.0`) to `0.70 * t_lead` (`raw_dist / 4.35`, max `17.5`), and raised far-post tap-in bonus (`+3.2 → +3.3`, `blk < 0.35 → < 0.32`).
2. **Higher Ball-Retention / Dribble Thresholds for `Primary`:**
   - Tightened mid-pitch pass trigger from `opp_close < 135.0 or best_pass_val > 1.25` to `opp_close < 86.0 or best_pass_val > 1.55`.
   - Expanded dribble preference zone from `opp_close > 74.0 and bx > -120.0` to `opp_close > 68.0 and bx > -160.0`.
   - Tightened kick-alignment thresholds: `prefer_pass` `cos_align > 0.88 → 0.90`, general pass `> 0.91 → 0.93`, pressured forward drive `opp_close < 74.0 & cos_align > 0.80 → opp_close < 62.0 & cos_align > 0.82`.
3. **Disciplined `Fixo` Clearance Gate:**
   - Replaced unconditional forward kick (`vx_a > 1.0`) with a pressure/depth gate: `vx_a > 1.15 and (fixo_opp_close < 85.0 or bx < -260.0)`.
4. **Dual-Depth `Pivo` Anchor (Out of Possession):**
   - Changed deep-drop threshold from `bx > -370.0` (`bx + 125`, deep `bx + 150`) to `bx > -200.0` (`bx + 135`, deep `bx + 85` clamped to `[-555, 40]`, `far_sign * 105.0`) to track far-post runners when pinned deep.

#### 3. 20-Match Pre-QF Validation Results (`20/20` Budget, `0` Faults)
- **Self-Play (`v5` vs `v4`, 10 matches: 5 Red + 5 Blue):** **`1W – 9D – 0L [3–2]`** (unbeaten; Red `0W–5D–0L [0–0]`, Blue `1W–4D–0L [3–2]`, `0` faults).
- **Sparring (`v5` vs `TeamBetaHeuristic`, 10 matches: 5 Red + 5 Blue):** **`1W – 8D – 1L [3–3]`** (Red `0W–4D–1L [1–2]`, Blue `1W–4D–0L [2–1]`, `0` faults).

#### 4. Exact QF 2 Tournament Impact vs `BayerWerkself13` (R1 `v4` vs QF `v5`)

| Metric | R1 (`v4` vs `SpecialOneFC`) | QF 2 (`v5` vs `BayerWerkself13`) | Delta (`v4 → v5`) |
| :--- | :---: | :---: | :---: |
| **Record (W–D–L)** | `3W – 5D – 2L` (Win) | `1W – 4D – 5L` (Loss) | `-2W / +3L` |
| **Goals (GF – GA)** | `3 – 2` (`0.30 GF/m`, `0.20 GA/m`) | `1 – 5` (`0.10 GF/m`, `0.50 GA/m`) | `-2 GF / +3 GA` |
| **Avg Kicks (Us vs Opp)** | `92.1` vs `63.1` | `80.6` vs `75.3` | **`-11.5` kicks/match** |
| **Avg Possession** | `43.5%` (won 0/10) | `47.8%` (won 4/10; `55.6%` in `1–0` win) | **`+4.3%`** |
| **Avg Canonical `avgBallX`** | `-37.1` (3/10 positive) | **`-88.9`** (**0/10 positive**; `-222.1` & `-209.8` in Leg 1) | **`-51.8` units (pinned)** |

- **Honest Assessment — Net Backfire Against `BayerWerkself13`:**
  - *What helped:* `v5` achieved its surface-level possession goal (cutting kicks by `11.5`/match and raising possession by `+4.3%`, including our `1–0` win on Seed `2201` Red with `55.6%` possession).
  - *Why it backfired overall:* Raising kick/pass thresholds in our own half (`bx > -160` dribble preference for `Primary`, `bx < -260` clearance gate for `Fixo`) **invited `BayerWerkself13`'s counter-press** in midfield and our defensive third, collapsing `canonicalAvgBallX` from `-37.1` to `-88.9` (negative in all 10 matches!). Simultaneously, dropping `Pivo` at `bx < -200` left us **3v4 outnumbered in midfield** when `bx` sat at `-150..-50` and stripped away our vertical counter-attack outlet whenever we were pinned below `-200`. Our 20-match validation (`17/20` draws) masked this territorial collapse because we only tracked W–D–L rather than `avgBallX` and defensive-third pressure.

---

## 3. Research & Web Search Sources

We used **4 of 10** pre-tournament web searches and **1 of 1** between-round searches (5 total):

| Phase | Search Query | Key Concepts & Sources Used | How It Shaped `bot.py` |
| :--- | :--- | :--- | :--- |
| **Pre-Tournament (1/10)** | `Cruyff Total Football 5v5 futsal 1-2-1 diamond rotation triangles positional interchange tactics` | *Total Football Analysis*, *Guide to Football*, *VantaSports*: 1-2-1 Diamond (`Fixo`, 2 `Alas`, `Pivo`), Law of the Triangle (always 2 passing options), fluid positional interchange, third-man diagonals. | Inspired our $3! = 6$ minimum-cost diamond role assignment, hysteresis-smoothed role swapping, and diagonal pass bonus (`+0.50`) in the pass scanner. |
| **Pre-Tournament (2/10)** | `futsal defensive tactics cover shadow pressing trap ball-side overload rest defense 5v5` | *5-a-side.com*: First-defender immediate press, second-defender cover shadow, sideline traps, ball-side compression, and *Fixo* rest-defense. | Shaped `Fixo` cover-shadow positioning between ball and goal, `Ala` ball-side compression (`by + ball_sign * 42`), and aggressive first-defender pressing. |
| **Pre-Tournament (3/10)** | `futsal goalkeeper angle cutting positioning sweeper keeper distribution counter attack` | *FIFA Training Centre*, *Elite Sport Keepers*: Goalpost angle-bisector arc, dynamic depth control, sweeper-keeper through-ball interception, flank-angled distribution. | Implemented `gk_angle_bisector_pos`, earliest-reachable trajectory shot interception, and flank-angled sweeper clearances toward our `Pivo`. |
| **Pre-Tournament (4/10)** | `futsal attacking finishing far post tap-in bank shot wall pass kickoff tactics 5v5` | *TacticsBoard*, *Soccer Coach Weekly*, *RenderFoot*: Far-post (*segundo palo*) tap-in, one-two wall passes, moving-ball one-timers, rehearsed kickoffs. | Built `cross_box_tapin` (`+3.3` priority), `attack_shot_live` dual-box rebound crashing, active winger/pivo one-timer shot evaluation, and fast direct kickoff pinches. |
| **Between-Round (1/1)** | `how to beat Xabi Alonso Bayer Leverkusen high press box midfield counter attack tactics` | *Coach-OS*, *SoccerTutor*, *René Collazos*: Defending 3-2-5 wing-back far-post surges, avoiding blind central build-up turnovers into counter-press, early vertical balls behind high line. | Motivated `v5`'s deeper `Pivo` tracking at `bx < -200` and cleaner pass/Fixo retention thresholds (though, as analyzed below, holding the ball in our own half backfired territorially). |

---

## 4. What Strategies Worked (and Why)

1. **Exact-Kinematics Shot Solver & Moving-Ball One-Timers:**
   - Pre-tournament, `OranjeTotaalFC (v4)` went **`12W–6D–2L` (`16–3`)** against `TeamAlphaRL`, **`5W–10D–5L` (`6–6`)** against `tournament_v0` champion `TeamBetaHeuristic`, and **`10W–0D–0L` (`29–1`)** against `GoalieBot`.
   - In Round 1, our clinical finishing beat `SpecialOneFC`'s Mourinho mid-block **`3W–5D–2L` (`3–2`)** despite having only `43.5%` possession — proving that `evaluate_best_shot` (checking GK reachability via `player_can_reach_point_in_t`) + `velocity_compensated_kick_dir` converted scarce chances reliably.
2. **All-Permutations (`PERMS_3`) Fluid Diamond Role Matching + Hysteresis:**
   - Smooth role interchange eliminated cross-pitch thrashing and teammate collisions while keeping zero protocol faults (`0` faults across 20 tournament matches and 220 evaluation matches, running at `3,500–6,800` ticks/sec).
3. **Disciplined Angle-Bisector `Portero` (Baseline Shot-Stopping):**
   - Tightening GK depth from `v1` (`70..118`, which leaked long clearances) down to `20..74` held `SpecialOneFC` to `0.20 GA/match` and held `TeamBetaHeuristic` to `0.30 GA/match` in sparring.
4. **Kickoff & Scrum Escape Reliability:**
   - Fast direct kickoff pinches and sideline wall-pin pop-outs prevented cheap kickoff goals and kept our Red/Blue performance well-balanced (`2W–4D–4L` Red vs `2W–5D–3L` Blue across the tournament).

---

## 5. What Strategies Led to Unfavorable Results (and Why) + Lessons for Future Tournaments

### Root Causes of the `1–5` Quarterfinal Loss to `BayerWerkself13`
1. **Territorial Collapse Caused by `v5` "Ball-Retention" Tweaks (`avgBallX = -88.9` in all 10 QF matches):**
   - Our `v5` adjustment raised passing thresholds (`blk <= 0.50`, `best_pass_val > 1.55`, `opp_close < 86`) and prevented `Fixo` from clearing unless `fixo_opp_close < 85 or bx < -260`.
   - **Why it backfired:** Against `BayerWerkself13`'s aggressive counter-press and *Restverteidigung*, holding/dribbling the ball at `2.5` max player speed in our own half (`bx in [-260, 0]`) instead of immediately launching `5.0`-speed clearances/vertical passes **fed their press**, turning possession ticks into defensive-third scrambles (`avgBallX = -222.1` and `-209.8` in Leg 1!).
2. **Defensive Fragility vs. Half-Space Overloads (`0.50 GA/match` vs. Tournament Meta):**
   - Tournament v1's meta was overwhelmingly defensive: Champion `AtleticoCholismo` conceded **`0.054 GA/match`** (`3` goals in 56 matches) and the Final ended `2W–18D–0L (2–0)`.
   - Our defensive structure had three clear holes against elite half-space attackers:
     - **Single-Runner `Fixo` Tracking:** In `bot.py`, `Fixo` looped over opponents and broke on the *first* deep attacker (`ox < bx - 35 and ox < -75`), leaving a second half-space/far-post runner completely free for square tap-ins.
     - **No Coordinated Touchline Pressing Trap:** Our `Primary` pressed using attacking `strike_approach_point` (aiming `+X`) rather than a dedicated defensive angle that herds the carrier toward the touchline while sealing the interior passing lane.
     - **Awkward `Pivo` Defensive Depth:** Dropping `Pivo` only at `bx < -200` gave us the worst of both worlds — when `bx` hovered around `-150..-50` (our QF average was `-88.9`!), `Pivo` stood ahead at `+50`, leaving our defense **3v4 outnumbered in midfield**; when pinned below `-200`, `Pivo` dropped deep and killed our counter-attacking outlet.
3. **Offense Still Lacked a Low-Block / Compact-Defense Key:**
   - Scoring only **1 goal in 10 QF matches** (`0.10 GF/match`) exposed that our `evaluate_best_shot` only checked direct straight-line shots to the goal mouth — we never implemented **deliberate dasherboard bank-passes / wall caroms**, **one-two give-and-go state memory**, or **opportunistic long-range punishment** when opposing keepers stepped out.
4. **Pre-Tournament Sparring Bias:**
   - Sparring heavily against `TeamAlphaRL` and `TeamBetaHeuristic` rewarded open-field passing and high-line aggression, but under-represented compact low-blocks (`AtleticoCholismo`) and high-pressing *Restverteidigung* blocks (`BayerWerkself13`).

### Actionable Lessons for `tournament_v2`
1. **Defense Wins 5v5 `huge` Tournaments — Build a True `0.05–0.10 GA/match` Block First:**
   - Replace single-opponent `Fixo` marking with **threat-scored multi-attacker box screening** (prioritizing the open passing lane to the most dangerous far-post/central runner, not just the first opponent in list order).
   - Add a dedicated **goal-side touchline-herding presser** (`Primary`) paired with an interior **cover-shadow `Ala`** so opponents cannot play clean central half-space combinations.
2. **Territory > Cosmetics ("Clear Early in Own Half, Combine in Opponent Half"):**
   - Never apply high-retention dribble thresholds inside `bx < -100`. In the defensive half, prioritize **immediate `5.0`-speed vertical/flank progression** to keep `avgBallX > 0`; reserve *La Pausa* dribbling and tight passing filters strictly for `bx > 150`.
3. **Crack Low Blocks with Geometry & Second-Man Triggers:**
   - Add **sideline bank-pass / bank-shot raycasts** to bypass packed central corridors, **explicit 2-tick one-two wall-pass memory** (passer immediately sprints into space behind the marker), and **anti-sweeper long-shot triggers** whenever the opposing GK leaves the goalmouth (`opp_gk_x < pitch_hw - 110`).
4. **Validate Between-Round Changes on Territory & Conceded Chances, Not Just W–D–L:**
   - In 10-match between-round tests, `0–0` draws mask territorial collapse. Track `avgBallX`, defensive-third ticks, and shots conceded alongside W–D–L before deploying a between-round patch.
