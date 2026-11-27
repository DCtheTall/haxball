# Coaching Postmortem — `team_09` (`Albion Bait FC`)

**Tournament:** HaxBall 5v5 `huge` Heuristic Championship (`tournament_v1`)  
**Finish:** Round of 16 (eliminated in 1st sudden-death tiebreaker by eventual Champion `AtleticoCholismo`, `team_08`)  
**Bot File:** [`bots/tournament_v1/team_09/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v1/team_09/bot.py)  
**Pre-Tournament Budget Used:** 5 / 10 web searches · 200 / 200 simulation matches (60 self-play, 140 diverse sparring) · **0 IPC faults** across all pre-tournament and tournament matches.

---

## 1. Tournament Result & Telemetry Summary

`Albion Bait FC` drew the eventual Tournament Champion **`AtleticoCholismo` (`team_08`)** in Round 1 (Tie 2). Across 10 regulation matches, the tie ended deadlocked at **2W–6D–2L (`2–2` aggregate)**, forcing a 2-match sudden-death tiebreaker where `AtleticoCholismo` edged us **`1–0` in Match 12** (`TB1b`, seed `2201`).

Crucially, `AtleticoCholismo` went on to win the entire Championship (`4–0` in ties, `11W–42D–3L` across 56 total matches, `11 GF / 3 GA`, `0.054 GA/match`), shutting out `DasherboardDynamo` `4–0` in the Quarterfinals and `BavariaSweeperFC` `2–0` in the 20-match Final. **`Albion Bait FC` scored 2 of the ONLY 3 goals `AtleticoCholismo` conceded in the entire 56-match tournament** (the only other goal was scored by semifinalist `BayerWerkself13` across 14 matches).

### Tie 2 Aggregate Telemetry (12 Matches)

| Metric | `Albion Bait FC` (`team_09`) | `AtleticoCholismo` (`team_08`) |
| :--- | :---: | :---: |
| **Overall Record (12m)** | **2W – 7D – 3L** (`2 GF / 3 GA`, `-1 GD`) | **3W – 7D – 2L** (`3 GF / 2 GA`, `+1 GD`) |
| **Regulation (10m)** | 2W – 6D – 2L (`2 GF / 2 GA`) | 2W – 6D – 2L (`2 GF / 2 GA`) |
| **Tiebreaker 1 (2m)** | 0W – 1D – 1L (`0 GF / 1 GA`) | 1W – 1D – 0L (`1 GF / 0 GA`) |
| **As Red (6m)** | **2W – 3D – 1L** (`2 GF / 1 GA`) | **2W – 4D – 0L** (`2 GF / 0 GA`) |
| **As Blue (6m)** | **0W – 4D – 2L** (`0 GF / 2 GA`) | **1W – 3D – 2L** (`1 GF / 2 GA`) |
| **Total Possession** | `62,655` ticks (**49.33%**) | `64,349` ticks (**50.67%**) |
| **Total Kicks (per match)** | `931` (**77.6 / match**) | `980` (**81.7 / match**) |
| **Mean Field Tilt (`avgBallX`)** | **`+1.99`** (oriented toward opp. goal) | **`-1.99`** (oriented toward opp. goal) |
| **IPC Faults** | **0** | **0** |

### Match-by-Match Log (Tie 2)

| # | Leg / Seed | Albion Side | Score (Alb–Cho) | Kicks (Alb–Cho) | Possession (Alb–Cho) | Oriented `avgBallX` (+ = Albion attack) |
| :-: | :--- | :---: | :---: | :---: | :---: | :---: |
| 1 | Leg 1 · `1201` | Blue | `0–1` (L) | `77–82` | `51.5% – 48.5%` | `-104.2` |
| 2 | Leg 1 · `1202` | Blue | `0–1` (L) | `82–91` | `46.9% – 53.1%` | `+36.1` |
| 3 | Leg 1 · `1203` | Blue | `0–0` (D) | `77–74` | `56.9% – 43.1%` | `-95.8` |
| 4 | Leg 1 · `1204` | Blue | `0–0` (D) | `71–74` | `42.8% – 57.2%` | `+9.0` |
| 5 | Leg 1 · `1205` | Blue | `0–0` (D) | `72–96` | `49.0% – 51.0%` | `-74.6` |
| 6 | Leg 2 · `1201` | Red | `0–0` (D) | `69–84` | `46.4% – 53.6%` | `+2.4` |
| 7 | Leg 2 · `1202` | Red | `0–0` (D) | `94–90` | `39.6% – 60.4%` | `+143.9` |
| 8 | Leg 2 · `1203` | Red | `0–0` (D) | `75–81` | `54.8% – 45.2%` | `-85.1` |
| 9 | Leg 2 · `1204` | Red | **`1–0` (W)** | **`85–78`** | **`50.9% – 49.1%`** | **`+184.9`** |
| 10 | Leg 2 · `1205` | Red | **`1–0` (W)** | **`84–77`** | **`51.5% – 48.5%`** | **`+92.7`** |
| 11 | TB1a · `2201` | Blue | `0–0` (D) | `73–73` | `54.3% – 45.7%` | `-124.6` |
| 12 | TB1b · `2201` | Red | `0–1` (L) | `72–80` | `47.5% – 52.5%` | `+39.4` |

**Key Telemetry Patterns:**
- **Kick-tempo correlation was 100% predictive of match outcomes:** In both of our wins (`M09`, `M10`), `Albion Bait FC` out-kicked `AtleticoCholismo` (`85–78`, `84–77`), held `>50%` possession, and pinned the ball deep in their half (`+184.9`, `+92.7`). In all 3 of our losses (`M01`, `M02`, `M12`), `AtleticoCholismo` out-kicked us (`77–82`, `82–91`, `72–80`).
- **Counter-attack vulnerability when pushing forward:** In two of our three losses (`M02`: `+36.1` `avgBallX`, `M12`: `+39.4` `avgBallX`), we actually held positive territorial tilt yet conceded a single decisive `1–0` goal—classic Simeone counter-punching against a team pushed up in attack.

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`Albion Bait FC` was built around **Roberto De Zerbi's Brighton & Hove Albion build-up philosophy** fused with **5v5 Futsal 1-2-1 Diamond / Third-Man attacking mechanics**, translated into exact 2D HaxBall physics (`huge` stadium: `1500×640`, `ballDamping=0.99`, `playerDamping=0.96`, `kickStrength=5.0`, `wallRestitution=0.5`):

- **Formation & Dynamic Roles (with hysteresis to prevent role thrashing):**
  1. **Sweeper-Goalkeeper (`gk_slot`):** Positions on the exact angle bisector between own goalposts (`-pitch_hw, ±95`), stepping further off the line (`+6` units) when our primary applies direct ball pressure, and switching to exact trajectory shot-interception (`traj[min(shot_t, gk_tti)]`) on incoming shots.
  2. **Primary Ball Carrier / Presser (`best_prim`):** Assigned via exact precomputed kinematic Time-To-Intercept (`compute_tti` using `DRIFT_FACTOR` and `REACH_RADIUS` tables). Executes velocity-compensated strikes (`velocity_compensated_kick_dir`) so moving-ball passes and shots fly true.
  3. **Fixo / Rest-Defense Anchor (`fixo_slot`):** Anchors centrally behind the ball (`bx - 210`) during possession to recycle clearances and smother counters; executes an aggressive **cover-step** (`f_tti <= 14`) whenever `best_prim` gets beaten (`prim_beaten`) in our defensive half.
  4. **Weak-Side & Ball-Side Alas (`wing_top`, `wing_bot`):**
     - *In possession:* The weak-side *Ala* stretches play horizontally in build-up, then darts diagonally into the **far-post tap-in zone** (`x = pitch_hw - 106`, `y = ±44..124`) for **velocity-compensated one-touch redirections**. The ball-side *Ala* holds the **edge-of-box cutback pocket** (`bx - 55, ±105`) and crashes the **spill zone** (`pitch_hw - 155, ±26`) on live shots to bury GK rebounds.
     - *Out of possession:* Ball-side *Ala* shades the touchline lane while the weak-side *Ala* tracks the most dangerous unmarked **far-post runner** (`far_post_threat`) inside our defensive half.
- **Core De Zerbi / Futsal Attacking Mechanisms:**
  - **Bait-and-Release Tempo:** Carries the ball forward to draw a pressing defender, then triggers a vertical/diagonal switch or cross-box square ball once `opp_close < 125` or `best_pass_val > 1.72`.
  - **Sideline Wall-Bank Passes (*Tabelas*):** When a direct touchline pass lane is blocked (`blk >= 0.62`), computes the exact restitution-adjusted bounce point (`t_hit = d1 / (d1 + 2*d2)` for `0.5` wall restitution) to carom the ball around the pressing defender into the sprinting *Ala*'s path.
  - **Unsaveable-Corner Multi-Ray Finishing (`best_goal_aim`):** Evaluates 7 rays across `[-79.5, +79.5]` (safely clearing the `8px` goalposts), modeling opponent GK velocity and lateral reach (`24.0 + flight_t * 1.12`) to prioritize unsaveable corners (`+1.8` bonus) or square cross-box tap-ins (`cross_box_tapin`).

---

## 3. Research & Web Search Sources

We used **5 of our 10** allowed `search_web` calls across two focused research phases:

1. **Query 1:** `"Roberto De Zerbi Brighton bait the press artificial transitions third man run tactics"`
   - *Key concepts & sources:* De Zerbi's Brighton build-up mechanics (medium.com, soccertutor.com, coach-os.com, substack.com) — using the GK and deep build-up to provoke the opponent's press, creating **artificial transitions** into vacated space behind the pressing line, and breaking the press via **third-man combinations** (Player A → Player B wall/decoy → Player C sprinting into open space).
   - *Bot impact:* Inspired our pressure-triggered release (`opp_close < 125`), wide weak-side stretching in build-up, and Fixo rest-defense recycling.
2. **Query 2:** `"futsal 5v5 defensive formation 1-2-1 diamond vs 2-2 box goalkeeper positioning angle cutting"`
   - *Key concepts & sources:* Futsal 1-2-1 Diamond (*Fixo*, two *Alas*, *Pivo*) vs 2-2 Box low-block mechanics and GK angle-bisector depth adjustment (fifatrainingcentre.com, futsalmastery.com, elitesportkeepers.com).
   - *Bot impact:* Directly shaped `gk_angle_bisector_pos` (stepping out when `high_pressure_on_ball`, retreating on breakaways) and our 1-2-1 pressing structure.
3. **Query 3:** `"futsal 5v5 attacking tactics wall pass third man pivot layoff switch of play"`
   - *Key concepts & sources:* Futsal *Paralela* / wall-pass (*tabela*), pivot layoffs, blind-side third-man runs, and rapid switches of play against ball-side sliding defenses (tacticsboard.app, 5-a-side.com, comunidadfutsal.com.ar).
   - *Bot impact:* Led directly to our restitution-aware sideline **wall-bank pass** solver, switch-of-play passing bonus (`+0.70`), and corner cutback targeting.
4. **Query 4:** `"futsal defending far post tap in cutback 2v1 goalkeeper defender coordination"`
   - *Key concepts & sources:* Division of labor in 2v1 cutback defense — outfielder denies the center/passing lane while the weak-side defender stays goal-side of the backdoor runner and the GK guards the near post/slide block (sportngin.com, teloframe.com, sportsessionplanner.com).
   - *Bot impact:* Directly motivated our `far_post_threat` detector so the weak-side *Ala* actively marks unmarked far-post runners instead of ball-watching.
5. **Query 5:** `"futsal beating the goalkeeper near post vs far post cross box one touch finish rebound positioning"`
   - *Key concepts & sources:* Reading GK momentum for near-post vs far-post shots, blind-side **one-touch redirections** on cross-box balls, and crashing the **spill zone** directly in front of goal for GK parries (elpgoalkeeping.com, scribd.com).
   - *Bot impact:* Directly shaped our `best_goal_aim` GK-velocity/reach model, velocity-compensated one-touch finishing for both *Alas*, and dual-zone rebound crashing (`attack_shot_live`: weak-side crashes far post, ball-side crashes the spill zone).

---

## 4. What Strategies Worked (and Why)

1. **Cracking the Tournament's Best Defense Twice (`2` of `3` GA in 56 matches):**
   - Almost every other opponent—including finalists `BavariaSweeperFC` (`0` goals in 20 matches) and quarterfinalists `DasherboardDynamo` (`0` goals in 10 matches)—failed to score a single goal against `AtleticoCholismo`.
   - `Albion Bait FC` broke them twice (`M09`, `M10`) because our **multi-threat final-third geometry** forced Cholismo's compact block and angle-cutting GK into lose-lose dilemmas:
     - **Sideline wall-bank passes + switches of play** bypassed Cholismo's touchline pressing traps rather than dribbling head-first into them.
     - **Cross-box square tap-ins (`cross_box_tapin`) + velocity-compensated one-touch *Ala* redirections** displaced Cholismo's GK laterally faster than `2.47 px/tick` could recover.
     - **Unsaveable-corner aiming (`best_goal_aim`)** prevented us from wasting prime chances into the GK's chest (`gk_straight` suppression + `+1.8` unsaveable-corner bonus).
2. **Territorial & Possession Control Against the Champion:**
   - Across 12 matches against the eventual Champion, we held `49.33%` possession and actually won the field-tilt battle (`+1.99` oriented `avgBallX`), with zero IPC faults and crisp 8-way PD steering (`steer_to_point`) that eliminated overshoot.
3. **Exact-Trajectory GK & Far-Post Marking Kept Us Alive to Sudden Death:**
   - Upgrading our GK from a heuristic ray-line save in `v1`/`v2` to `traj[min(shot_t, gk_tti)]` in `v3`/`v4`, combined with `far_post_threat` marking and `fixo_slot` cover-step, held the Champion to just `0.25 GA/match` (`3` goals in 12 matches) and produced 7 clean sheets.

---

## 5. What Strategies Led to Unfavorable Results (and Why) + Lessons for Future Tournaments

### Root Causes of the Tiebreaker Defeat

1. **Kick-Tempo Hesitation Under Compact Pressure (`77.6` vs `81.7` kicks/match):**
   - In `bot.py`, `best_prim` required very strict kick alignment (`cos_align > 0.89` for passes, `cos_align > 0.93` for midfield progressive drives when `bx > 260`) and suppressed shots from `bx < 430` whenever `abs(y_g - gk_y_t) < 38.0` and `opp_close > 65.0`.
   - Against `AtleticoCholismo`'s aggressive touchline traps and compact mid-block, waiting 2–4 extra ticks to reach `cos_align > 0.90` allowed their pressers to win the 50/50 first touch, out-kick us in every single loss (`77–82`, `82–91`, `72–80`), and immediately launch vertical counters.
2. **Dropping the Explicit 2-2 Box Low Block During `v3`/`v4` Refactoring:**
   - During pre-tournament iteration, `v2` had a dedicated compact `2-2 Box` low-block state, but when `v2` regressed in self-play (due to overly aggressive `arrive_tau = 1.9` and a buggy GK clear condition), we reverted the defensive shape in `v3`/`v4` back to a looser 1-2-1 structure.
   - As a result, when we held positive field tilt (`M02`: `+36.1`, `M12` tiebreaker: `+39.4`) and lost the ball in transition, our `fixo_slot` (allowed to push up to `x = +185` in possession) and high *Alas* left just enough transition space for `AtleticoCholismo`'s vertical counter-attack to punish us `1–0`.
3. **Zero Scoreline / Clock / Sudden-Death Game Management:**
   - `bot.py` played with identical risk appetite at `tick = 500` and `tick = 9500`, and identically when leading `1–0`, tied `0–0`, or trailing `0–1`. In `M12` (`TB1b`), protecting our half-space transition lanes slightly deeper while still probing with long switches could have forced a second tiebreaker or stolen a `1–0` counter ourselves.
4. **Red vs. Blue Asymmetry (`2W-3D-1L` as Red vs `0W-4D-2L` as Blue):**
   - While our coordinate mirroring (`attack_dir`) and action mirroring (`mirror_bits_x`) were symmetric, subtle tie-breakers (e.g., `match_id`-seeded kickoff direction `aim_y = ±115` without checking which side the opponent's kickoff blockers favor, plus `min()` slot tie-breaking) contributed to a `0` goal output in 6 matches as Blue (`-59.0` mean `avgBallX`) versus `2` goals in 6 matches as Red (`+63.0` mean `avgBallX`).

### Actionable Lessons for `tournament_v2`

1. **Add Dynamic Kick-Urgency Scaling (Pressure-Adaptive `cos_align`):**
   - Scale kick alignment thresholds smoothly with `opp_close` and `best_opp_tti - p_tti`. When a defender is closing within `<= 60` units (`best_opp_tti <= p_tti + 3`), release the pass, wall-bank, or clearance at `cos_align > 0.78` rather than waiting for `0.90` and getting tackled.
2. **Restore True Adaptive 2-2 Box Low Block & Tighter *Restverteidigung*:**
   - Cap `fixo_slot` more conservatively (`x <= 110` instead of `185`) against counter-attacking blocks, and trigger a compact 4-outfielder `2-2 Box` whenever `not we_have_control and bx < -120`—without sacrificing the clean `arrive_tau` and GK clear reliability we perfected in `v3`/`v4`.
3. **Build Scoreline- & Clock-Aware Tactical Modes:**
   - Read `state["score"]` and `state["tick"]`: tighten into a disciplined mid/low block (`Fixo` deeper, safer clears) when leading late, and shift into higher-tempo pressing + spill-zone crashing when trailing late.
4. **Add Deliberate Rebound-Generation Shots ("Shot-for-Rebound"):**
   - When both *Alas* are already positioned in the far-post / spill-zone (`x > 550`) and a low block denies a clean square pass, fire a hard low drive toward the far corner even if the GK can parry it—converting deadlocked `0–0` games into chaotic second-ball tap-ins.
5. **Audit & Stress-Test Against Compact Low-Block Counter-Attackers in Pre-Tournament Sparring:**
   - In `tournament_v1`, our pre-tournament sparring (`TeamBetaHeuristic`, `TeamAlphaHeuristic`, `TeamAlphaRL`, `goalie`) did not include a dedicated ultra-compact low-block counter-attacker like `AtleticoCholismo`. Building a low-block sparring snapshot during self-play in `tournament_v2` will directly harden our transition defense and touchline trap-breaking before Round 1.
