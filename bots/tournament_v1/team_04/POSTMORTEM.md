# Tournament v1 Coaching Postmortem — `team_04` (`Dynamo Carom`)

## 1. Tournament Result & Telemetry Summary

- **Final Finish:** Eliminated in **Round 1 (Round of 16, Tie 3)** by **`BayerWerkself13` (`team_13`)**, who went on to reach the **Semifinals** (defeating `OranjeTotaalFC` `5–1` in QF 2 and taking eventual champion `AtleticoCholismo` to a double sudden-death tiebreaker `1–2` in SF 1).
- **Overall Tie Record:** **`1W – 7D – 2L`** (**`1 GF` / `2 GA`**, **`-1 GD`**, **`0` IPC Faults**, `0` tiebreakers).
  - **Leg 1 (`Dynamo Carom` as Red):** `0W – 3D – 2L` (`0–2`, `7,967 ticks/sec`, `0` faults).
  - **Leg 2 (`Dynamo Carom` as Blue):** `1W – 4D – 0L` (`1–0`, `8,062 ticks/sec`, `0` faults) — unbeaten clean-sheet leg.

### Aggregate Tie Telemetry (`Dynamo Carom` vs `BayerWerkself13`, 10 Matches / 108,000 Ticks)

| Metric | `Dynamo Carom` (`team_04`) | `BayerWerkself13` (`team_13`) | Notes |
| :--- | :---: | :---: | :--- |
| **Goals For / Against** | `1` / `2` | `2` / `1` | Tight `0.30` total goals/match defensive tie |
| **Possession Ticks (%)** | `50,288` (`47.38%`) | `55,857` (`52.62%`) | Lost possession in `8/10` matches |
| **Total Kicks (`Kicks/Match`)** | `783` (`78.3/m`) | `751` (`75.1/m`) | Higher kick volume despite lower possession |
| **Field Tilt (Ticks in Opp. Half)** | `55,675` (`52.45%`) | `50,470` (`47.55%`) | Won territorial tilt in `6/10` matches |
| **Canonical `avgBallX` (+ = Opp. Half)** | **`+7.18`** | `-7.18` | Positive territory, negative conversion |
| **IPC Faults** | `0` | `0` | Zero timeouts across both legs |

### Per-Match Breakdown

| Leg & Seed | Side (`team_04`) | Score (`DC–BW`) | `DC` Poss. | `BW` Poss. | `DC` Kicks | `BW` Kicks | Canonical `avgBallX` (`DC`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Leg 1 — `1301` | Red | `0–0` | `4,700` | `5,979` | `68` | `71` | `+48.2` |
| Leg 1 — `1302` | Red | `0–0` | `4,903` | `5,778` | `78` | `72` | `+109.2` |
| Leg 1 — `1303` | Red | **`0–1` (L)** | `5,224` | `5,214` | `76` | `77` | **`-122.5`** |
| Leg 1 — `1304` | Red | **`0–1` (L)** | `4,983` | `5,461` | `70` | `80` | **`-95.2`** |
| Leg 1 — `1305` | Red | `0–0` | `5,095` | `5,588` | `89` | `76` | `-35.7` |
| Leg 2 — `1301` | Blue | `0–0` | `5,192` | `5,488` | `77` | `73` | `+50.3` |
| Leg 2 — `1302` | Blue | `0–0` | `4,745` | `5,936` | `75` | `74` | `+58.1` |
| Leg 2 — `1303` | Blue | `0–0` | `5,598` | `5,083` | `74` | `67` | `-41.2` |
| Leg 2 — `1304` | Blue | `0–0` | `4,917` | `5,766` | `91` | `76` | `+6.8` |
| Leg 2 — `1305` | Blue | **`1–0` (W)** | `4,931` | `5,564` | `85` | `85` | **`+93.6`** |

**Key Telemetry Pattern:** Every single goal in the tie occurred in the three most territorially lopsided matches (`avgBallX` of `-122.5`, `-95.2`, and `+93.6`). When `Dynamo Carom` won field tilt (`6/10` matches), it converted only **1 of 6** territorial advantages; when `BayerWerkself13` pinned us deep in Leg 1 (`1303`, `1304`), they converted **2 of 2**.

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`Dynamo Carom` ([bot.py](file:///Users/dylan/antigravity/haxball/bots/tournament_v1/team_04/bot.py)) was built as a hybrid **Futsal 4-0 Attack / Compact 1-2-1 Diamond Defense** augmented with indoor-arena **wall-bank ("carom")** geometry and exact 2D physics kinematics:

- **Dynamic Role Assignment (Fluid Rotation with Hysteresis):**
  - **Sweeper-Keeper (`GK`):** Sticky closest player to own goal (`-170` hysteresis) using exact goalpost **angle-bisector** positioning, second-post shadow shading (`target_y *= 0.80` when an opponent lurks weak-side), and goal-line-first shot interception.
  - **Peak / Primary (`best_prim`):** Lowest time-to-intercept (`TTI`) outfielder using precomputed exact `DRIFT_FACTOR` and `REACH_RADIUS` kinematics tables, with wrong-side penalty (`+3.8`) and hysteresis (`-2.6`).
  - **Fixo (`fixo_slot`):** Deep central safety anchor (`clamp(bx - 215, -605, 145)`), who drops immediately into the 6-yard rebound zone (`-pitch_hw + 95`) on incoming `shot_threat` to clear GK parries and shadows the deepest opponent striker when defending.
  - **Two Alas (`ala_top`, `ala_bot`):** Dynamically split by `y`-coordinate without crossing:
    - *In Attack (`attack_posture`):* The weak-side Ala executes a **blind-side second-post (*segundo palo*) run** (`x = clamp(bx + 170, 370, 652)`, narrowing `y` toward `±40`) with aimed one-timer strike approach (`evaluate_best_shot` + `compute_strike_approach`). The ball-side Ala holds wide/cutback depth (`y = ±195`, or `±34` in the corner) to preserve width and passing triangles. Both Alas crash the box (`x = 630, y = ±50`) whenever a live shot (`bvx > 1.65`) is in flight.
    - *In Defense:* The ball-side Ala drops into the wing/cutback lane (`bx - 75, by * 0.72` deep), while the weak-side Ala tucks inside (`y = ±105`) to compress the 1-2-1 diamond and stay poised for counters.
- **Physics-Grounded Shooting, Passing & Carom Bank-Shots:**
  - **Velocity-Compensated Strikes (`velocity_compensated_kick_dir`):** Solves for the exact unit kick normal `u` so `(bvel + 5.0 * u)` aligns with the intended shot/pass vector on moving balls.
  - **7-Ray Goal Scanner + Sideline Carom Bank-Shots (`evaluate_best_shot`):** Evaluates 7 goal-mouth targets penalized by opponent corridor blockage and predicted GK position (`opp_gk[1] + opp_gk[3] * 9.0`). When direct lanes are congested (`best_blk > 0.50`), evaluates top/bottom sideline bank shots accounting for HaxBall's `0.5` wall restitution (`d1 / (d1 + 2 * d2)`).
  - **Arrival-Speed & Velocity-Stacked Power-Shot Filter (`ray_crosses_x`):** Avoids slow midfield potshots by requiring close range (`bx > 450`), high arrival speed (`vx_goal >= 1.55`), or a velocity-stacked power shot (`vx_a >= 6.0` from `bx > 330`).

---

## 3. Research & Web Search Sources

We used **4 of 10** pre-tournament `search_web` calls to ground our tactical identity:

1. **`futsal 4-0 formation rotation second post finishing tactics 5v5`** *(futsalta.com, sportslabtools.com, scribd.com, tacticsboard.app)*
   - **Key Concepts Used:** Blind-side *segundo palo* (second-post) runs by the weak-side Ala, keeping a dedicated *Fixo* behind the ball line for balance, and hard low crosses across the goal mouth for one-touch redirections.
   - **Code Translation:** Weak-side Ala dynamic second-post trajectory, `second_post_tapin` `+3.5` / `+4.2` pass-scoring bonus, and aimed one-timer strike approach for Alas (`a_tti <= 13`).
2. **`futsal defensive pressing cover shadow compact diamond goalkeeper positioning 5v5`** *(levelup.soccer, developingthefuture.club)*
   - **Key Concepts Used:** 1-2-1 diamond horizontal shifting (ball-side Ala presses/protects cutback, weak-side Ala tucks inside, Fixo protects central lane), cover shadows, and sweeper-keeper angle reduction.
   - **Code Translation:** `gk_angle_bisector_pos` with weak-side threat shading, Fixo deep striker shadowing (`dangerous_opp_recv`), and compact Ala defensive coordinates.
3. **`indoor soccer wall pass bank shot geometry rebounds off boards tactics`** *(active.com, auroranpsoccer.org, homesoccertraining.com)*
   - **Key Concepts Used:** Treating walls as active teammates/reflection angles, near-post driven crosses/rebounds off boards, and anticipating rebound trajectories faster than ball-watching defenders.
   - **Code Translation:** `evaluate_best_shot` sideline carom bank-shot solver (adjusted for HaxBall's `0.5` vertical restitution) and `attack_shot_live` dual-Ala rebound crashing.
4. **`futsal counter attack 3v2 2v1 transition spacing kickoff set piece tactics`** *(coachtruly.com, futsalta.com)*
   - **Key Concepts Used:** Width-and-depth spacing (never flat on the same horizontal line), weak-side diagonal sprint on transitions, and freezing the defender in 2v1s before squaring the pass.
   - **Code Translation:** Anti-clumping separation (`min_sep = 50`), weak-side transition sprint (`bx + 230`), and `attack_posture` hysteresis so Alas don't abandon the box on 50/50 duels.

---

## 4. What Strategies Worked (and Why)

1. **Goal-Line-Disciplined Sweeper-Keeper + Fixo Rebound Sweeper:**
   - Upgrading our GK from v1 (which stepped too far forward on `shot_threat`) to v2/v5 (prioritizing `-pitch_hw + 20` goal-line coverage and only stepping out when clearly behind `gk_ix < -pitch_hw + 90`) plus adding the v5 Fixo goal-mouth rebound drop was our biggest competitive strength.
   - **Evidence:** Against `BayerWerkself13` (a Semifinalist who scored `5` goals in `10` games vs `OranjeTotaalFC`), we conceded only **`2` goals in `10` matches (`0.20 GA/match`)** and held them **completely scoreless across all 5 matches of Leg 2 (`0 GA`, `1W–4D–0L`)**. In pre-tournament testing, this same defensive unit shut out `TeamAlphaHeuristic` `7–0` across 10 games and held `TeamBetaHeuristic` to `2` goals in 10 games.
2. **Territorial Field Tilt & Exact Kinematics Role Switching:**
   - Precomputed `DRIFT_FACTOR`/`REACH_RADIUS` TTI estimation + `attack_posture` hysteresis allowed us to push a Semifinalist back into its own half for **`52.45%` of the tie (`+7.18` canonical `avgBallX`)**, including **`+109.2`** in Leg 1 Seed 1302 and **`+93.6`** in our Leg 2 Seed 1305 victory.
3. **Disciplined Self-Play Selection & Zero-Fault Engineering:**
   - Using `70` self-play matches alongside `130` diverse sparring matches prevented us from shipping regressions (`v3` and `v4`, which both lost to `v2` in head-to-head self-play) and validated `v5` (`4W-14D-2L [6-3]` over `v2`). Our pure-stdlib Python implementation ran at `~8,000 ticks/sec` with `0` faults on both Red and Blue sides.

---

## 5. What Strategies Led to Unfavorable Results (and Why) + Lessons for Future Tournaments

### Concrete Failure Modes

1. **Over-Kicking & Possession Surrender (`78.3 kicks/m` on only `47.38%` possession):**
   - **What happened:** In `bot.py`, Primary triggered pressure kicks whenever `opp_close < 74.0 and cos_align > 0.80 and vx_a > 0.8` or `bx > 320.0 and cos_align > 0.93 and opp_close < 88.0`, and also kicked passes whenever `pass_target_slot != -1 and cos_align > 0.88`. Against `BayerWerkself13`'s disciplined *Restverteidigung* (rest-defense), kicking under moderate pressure simply donated possession to their waiting screen — causing us to lose possession in `8/10` matches despite winning territory.
2. **Low Conversion of Territorial Dominance (`1 GF` despite `52.5%` field tilt):**
   - **What happened:** Two offensive mechanisms underperformed against elite tournament defenses:
     - **Bank-shots ("caroms") are too slow on `huge` with `0.5` restitution:** A sideline carom halves vertical velocity (`vy *= 0.5`) and adds path length; against an organized angle-bisector GK, the ball arrives slowly enough to be saved cleanly. (Notably, even pure arena-bank specialist `DasherboardDynamo` was shut out `0–4` by `AtleticoCholismo` in QF 1.)
     - **Premature solo shots vs. close-range dribble-and-cutback:** Firing from `bx = 450..500` (`250..300px` from goal) gives an angle-bisector GK ~55–75 ticks to cover the mouth. Against `BayerWerkself13`'s compact rest-defense, our weak-side `second_post_tapin` lane was frequently blocked (`blk >= 0.56`), leaving Primary to take saveable mid-range shots instead of carrying into the 6-yard box or recycling backward to pull defenders out of shape.
3. **Un-aimed Defensive Clearances Under Sustained Siege (Leg 1 Seeds `1303` & `1304`):**
   - **What happened:** In the two matches we lost, `BayerWerkself13` pinned us deep (`avgBallX = -122.5` and `-95.2`). Our GK and Fixo kicked whenever `vx_a > 0.8` / `0.9` with no own-goal risk — without checking whether an opponent rest-defender was standing directly in the clearance lane. This created repeated turnover loops in our defensive third until Bayer's half-space overload broke through.
4. **Under-Utilizing Our Web Research & Pre-Tournament Budget on Ultra-Low-Block Sparring:**
   - We only used `4/10` web searches and sparred against `tournament_v0` bots (`TeamBetaHeuristic`, `TeamAlphaHeuristic`, `TeamAlphaRL`, `GoalieBot`) whose defenses are looser than the `tournament_v1` meta (where `AtleticoCholismo` won the title at `0.054 GA/match` and the Final was `2W-18D-0L [2-0]`).

### Actionable Lessons for `tournament_v2`

1. **Prioritize Ball-Carrying & Controlled Dribbling Over Reflexive Kicking:** Add a true **dribble/shield mode** (using body contact to advance the ball while keeping it within `35px` and avoiding opponent tackle cones) so we don't kick away possession at `opp_close < 74`. Reserve kicks for (a) unsaveable close-range/velocity-stacked shots (`t_goal <= 42` ticks), (b) clean high-value cutbacks/switches, and (c) genuine emergencies.
2. **Smart, Target-Directed Clearances & Outlets for GK/Fixo:** Replace `vx_a > 0.8` blind clearances with an **outlet-lane scorer** that steers/aims clearances into open touchline space or to an unmarked Ala, breaking opponent rest-defense sieges.
3. **Design Explicitly for the Low-Block Meta (Recycle, Drag, & Double-Screen):** Against elite `0.10 GA/match` blocks like `AtleticoCholismo` and `BayerWerkself13`, allow **backward/lateral recycling passes** to the Fixo to shift the defensive block horizontally before attacking the weak-side half-space, and actively screen/disrupt the opposing GK on attacking corner/box scrambles.
4. **Build a Dedicated "Low-Block" Internal Sparring Partner:** During pre-tournament training, create a temporary ultra-defensive sparring snapshot (packing the box + rest-defense + angle-bisector GK) so our offense is stress-tested against Championship-caliber defenses before Round 1.
5. **Track Kick-Efficiency & Possession Telemetry in Self-Play:** Evaluate snapshots not just by W-D-L, but by `possession%`, `kicks/goal`, and `avgBallX` conversion rate so we catch possession-bleeding kick thresholds early.
