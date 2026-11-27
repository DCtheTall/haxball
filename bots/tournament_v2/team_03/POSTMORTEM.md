# Tournament v2 Coaching Postmortem — `AlbionBlitz FC` (`team_03`)

**Tournament:** HaxBall `tournament_v2` — 8-Team 5v5 Heuristic Championship (`huge` stadium `1500×640`, `2 × 3-minute` halves = `10,800` ticks/half with side swap, `--score-limit 0`)  
**Final Finish:** **Semifinalist (Top 4)** — **Seed #4** in Group Stage (`10 pts`, `3W–1D–3L` in series, **league-best `22 GF`** / `20 GA`, `+2 GD`), edged **`4–5` on aggregate** (winning the match count **`3W–5D–2L`**) by Seed #1 `HalfSpaceCityFC` in Semifinal 1 after leading `4–3` entering the 20th and final half (`M10 H2`).  
**Bot File:** [`bots/tournament_v2/team_03/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_03/bot.py) (Pure Python 3 stdlib heuristic, **0 IPC faults** across all 160 official tournament halves and all 524 pre-season/between-round simulation halves).

---

## 1. Tournament Result & Telemetry Summary

Across 7 Group Stage Matchdays (`70` matches / `140` halves) and Semifinal 1 (`10` matches / `20` halves) — **`80` two-half matches / `160` total halves** — `AlbionBlitz FC` posted a winning match record of **`17W–47D–16L` (`26 GF / 25 GA`, `+1 GD`, `0.163 GF/half`, `0.156 GA/half`)** with **0 IPC faults**.

*(Canonical `avgBallX` is oriented in `AlbionBlitz FC`'s attacking direction: positive = opponent half, negative = own half.)*

| Round | Opponent | Series Outcome | Match Record (`W-D-L`) | Aggregate (`GF-GA`) | Kicks/Half (Us vs Opp) | Possession (Us vs Opp) | Canonical `avgBallX` | Faults |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **MD 1** | `KaiserSweepFC` (`team_06`) | Loss | `1W–6D–3L` | `2–4` | `72.95` vs `71.25` | `50.11%` vs `49.89%` | `-3.57` | `0` |
| **MD 2** | `IberiaPaloFS` (`team_04`) | **Win** | **`2W–7D–1L`** | **`4–1`** | `72.80` vs `76.30` | `45.36%` vs `54.64%` | **`+67.50`** | `0` |
| **MD 3** | `Atletico CortoMuso` (`team_02`) | Loss | `2W–5D–3L` | `2–3` | `77.80` vs `78.85` | `48.96%` vs `51.04%` | `+46.16` | `0` |
| **MD 4** | `RicochetArenaFC` (`team_07`) | **Win** | **`3W–7D–0L`** | **`7–4`** | **`80.80`** vs `77.85` | `48.06%` vs `51.94%` | `-37.59` | `0` |
| **MD 5** | `BayerRheingold05` (`team_05`) | **Win** | **`3W–5D–2L`** | **`3–2`** | `79.10` vs `79.30` | `49.30%` vs `50.70%` | `-19.69` | `0` |
| **MD 6** | `HalfSpaceCityFC` (`team_01`) | Draw | `1W–8D–1L` | `1–1` | `79.90` vs `80.45` | `49.81%` vs `50.19%` | `-39.86` | `0` |
| **MD 7** | `RealSpecialismo` (`team_08`) | Loss | `2W–4D–4L` | `3–5` | `78.75` vs `80.10` | `50.26%` vs `49.74%` | `-53.50` | `0` |
| **Group Stage** | **7 Opponents (140 halves)** | **Seed #4 (10 pts)** | **`14W–42D–14L`** | **`22–20` (`#1 GF`)** | **`77.44`** vs `77.73` | `48.84%` vs `51.16%` | `-5.79` | **`0`** |
| **Semifinal 1** | `HalfSpaceCityFC` (`team_01`, #1) | Loss (Agg) | **`3W–5D–2L`** | `4–5` | `79.20` vs `79.60` | `48.20%` vs `51.80%` | `-22.01` | `0` |
| **TOTAL** | **80 Matches / 160 Halves** | **Semifinalist** | **`17W–47D–16L`** | **`26–25` (`+1 GD`)** | **`77.66`** vs `77.96` | `48.76%` vs `51.24%` | `-7.82` | **`0`** |

### Semifinal 1 Heartbreaker (`AlbionBlitz FC 4–5 HalfSpaceCityFC`, Match Record `3W–5D–2L`)
- **Matches 1–9:** We won **3** matches (`M1 H2` `1–0` Red, `M2 H2` `1–0` Red, `M9 H2` `1–0` Red), drew `M5` (`1–1` Blue), and lost only `M8` (`0–2` Blue) — carrying a **`4–3` aggregate lead** into the 20th and final half (`M10 H2`, `seed 9060`).
- **Final Half (`M10 H2`, `seed 9060`):** `HalfSpaceCityFC` pinned us deep (`avgBallX = -110.57`, `3933–6269` possession, `74–84` kicks) and scored twice as Blue (`0–2`) to flip the tie `4–5` at the death.

### Budget Usage Summary (Strictly Within All Limits)
- **Pre-Season:** `6 / 20` web searches · `314 / 400` simulated halves · `0` faults.
- **Between Rounds (7 windows):** `1 / 14` web searches (`1` Pre-SF; plus `1` Iberian 2-2 search prior to MD1 format rewind) · `210 / 280` simulated halves (`40` Pre-MD2, `40` Pre-MD3, `40` Pre-MD4, `20` Pre-MD5, `20` Pre-MD6, `10` Pre-MD7, `40` Pre-SF) · `0` faults.

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`AlbionBlitz FC` fused **Roberto De Zerbi's Brighton bait-the-press & artificial transitions** with **Hansi Flick's hyper-vertical one-touch combinations & third-man velocity one-timers**, anchored by **Simeone/Alonso *Restverteidigung*** on the `huge` (`1500×640`) HaxBall pitch:

1. **Dynamic 1-2-1 Diamond + Portero with Role Hysteresis (`MatchMemory`):**
   - **Portero (58-Tick Exact-Trajectory Angle-Bisector GK):** Uses exact 58-tick damped trajectory prediction (`predict_ball_trajectory`, `BALL_WALL_RESTITUTION = 0.5`) to intercept direct and banked shots (`traj[min(shot_t, gk_tti)]`, `arrive_tau = 2.8`), enforces anti-long-shot depth discipline (`depth <= 48` deep, `<= 72` midfield, retreating earlier on `bvx < -1.8`), and executes **targeted De Zerbi flank distribution** when sweeping unpressured (`opp_ball_dist >= 65`).
   - **Primary (De Zerbi Playmaker / Flick Finisher):** Assigned via precomputed 65-tick kinematic Time-to-Intercept (`compute_tti` with `DRIFT_FACTOR`/`REACH_RADIUS` tables) with **instant attacking-pass receiver hand-off** (hysteresis drops `2.6 -> 1.4` when `bvx > 1.8 and bx > 80`). Uses **velocity-compensated kick normals** (`velocity_compensated_kick_dir`) and **pressure-adaptive `cos_align` urgency scaling** so moving-ball passes and rockets release cleanly under tight pressing.
   - **Fixo (*Restverteidigung* Anchor & Anti-Board Guard):** Obeys a strict counter-prevention cap (`x <= 120` in possession, tightening to `90` when protecting a late lead, unlocking to `175` only in the final 35 seconds if trailing), tracks the deepest opposing lurker (`bx > 110`), guards the central carom slot (`bx < -280, |by| > 175`), and cover-steps whenever Primary is beaten (`prim_beaten`).
   - **Two *Alas* (Third-Man One-Timer Poachers & Pressing-Trap Wingers):**
     - *In possession:* Weak-side *Ala* sprints into the **far-post tap-in zone** (`x = 440..672, y = ±46..102`) with an expanded **18-tick velocity-compensated one-timer alignment** (`w_tti <= 18`), executes **true third-man one-touch layoffs** across the box when a direct shot isn't open, and crashes the far post while ball-side *Ala* crashes the spill zone on live shots (`attack_shot_live`).
     - *Out of possession:* Ball-side *Ala* springs **touchline pressing traps** (`trap_active`), while weak-side *Ala* tracks unmarked **`far_post_threat` (*segundo palo*) runners** (`ox < -110`), tucks into compact 2-2 box protection when `bx < -180`, and narrows to `±92` in midfield to choke central #10s.
2. **Low-Block Breaking Arsenal:**
   - **Exact 0.5-Restitution Sideline Wall-Bank Passes (`find_bank_pass_point`)** + **MASL Short-Corner Backboard Bank-Crosses** when direct corner cutbacks are blocked (`lane_blocked_score > 0.55`).
   - **Dual Diagonal Switches:** Midfield De Zerbi switch (`+1.25`, `bx < 240`) + **Attacking-Third Accordion Switch (`+1.15`, `bx >= 200`)** to punish over-shifted 2-2 boxes.
   - **Exact Damped Flight-Time 5-Ray Finishing (`best_goal_aim`):** Computes exact damped ball flight time (`-ln(1 - dist / (100*v_est))*100`) against opponent GK reach, adds a **wrong-footing GK-momentum bonus (`+0.35`)**, detects exposed sweeper-keepers (`opp_gk[0] < pitch_hw - 125`), and pairs a guarded final-third **micro-carry velocity boost** with **deliberate rebound-generating shots** when 1–2 teammates are in the box.
3. **Scoreline- & Clock-Aware Game Management:** Protects late leads (`score_diff >= 1 and tick > 4800`) by tightening Fixo (`90`) and GK midfield depth (`62`), while avoiding premature panic-chasing when down `0–1` (`chase_deficit` only triggers at `tick > 8700`).

---

## 3. Research & Web Search Sources

We used **7 total web searches** (6 pre-season + 1 Pre-Semifinal; plus 1 Iberian 2-2 search prior to the MD1 10-match format rewind):

1. **`Roberto De Zerbi artificial transitions bait the press third man combination tactics`** *(soccertutor.com, kharasportsdaily.com, coach-os.com, substack.com, the-footballanalyst.com)* — Shaped our pressure-adaptive release, targeted GK flank distribution, and weak-side diagonal transition switches.
2. **`Hansi Flick Barcelona Bayern vertical combinations one touch passing third man runs tactics`** *(phaseofplay.com, coach-os.com, coachesvoice.com, themastermindsite.com, onside-training.com)* — Drove our instant attacking-pass receiver hand-off (`prim_hyst = 1.4`), 18-tick velocity-compensated *Ala* one-timer alignment, and third-man *Ala* layoffs.
3. **`compact rest defense Restverteidigung counter prevention against low block counter attack tactics`** *(spielverlagerung.com, thefalse9.com, formacoachhub.com, areacopa.com, coachesvoice.com)* — Directly grounded our Fixo counter-prevention cap (`x <= 120`), anti-counter lurker tracking, and staggered midfield rest-defense.
4. **`futsal breaking compact low block wall pass one timer far post rebound tactics`** *(fifatrainingcentre.com, sportslabtools.com, teloframe.com, tacticsboard.app, sportsessionplanner.com)* — Inspired our attacking-third accordion switches, far-post poaching geometry, and deliberate rebound-generating shots with dual-zone box crashing.
5. **`futsal 5v5 kickoff set piece routines attacking combinations tactics`** *(sportslabtools.com, halisaha.art, futsalmarin.com, renderfoot.com, futsalta.com)* — Shaped our symmetric angled kickoff feeding the bursting top *Ala* (`aim_x = 0.68*hw, aim_y = -95`).
6. **`indoor soccer MASL wall bounce bank shot off boards beating goalkeeper rebound tactics`** *(active.com, baltimoreblast.com)* — Directly inspired our exact `0.5`-restitution sideline wall-bank solver and MASL short-corner backboard bank-crosses.
7. **`how to beat Pep Guardiola Manchester City half space overloads compact block counter attack transition tactics`** *(thebenchviewsoccer.com, soccertutor.com, goal.com, medium.com, spielverlagerung.com, totalfootballanalysis.com)* — Guided our Pre-Semifinal analysis against `HalfSpaceCityFC` (confirming the value of narrow `±92` half-space denial and testing a deep-pin counter outlet before strictly gating it on self-play).

---

## 4. Round-by-Round Scouting Adjustments & Measured Impact

Strict pre-round gatekeeping (requiring Red/Blue GD validation and **0 faults**) was the defining coaching discipline of our campaign:

| Cycle | Next Opponent | Key Scouting Insight | Action Taken (Shipped vs. Rejected) | Budget & Validation Result | Actual Next-Round Outcome |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Pre-MD2** | `IberiaPaloFS` (`team_04`, Seed #1) | MD1: we conceded 3/4 goals holding `54–57%` poss; `IberiaPaloFS` won `4–1` via `56%` deep poss (`-70.9 avgBallX`) + *segundo palo* counters. | **SHIPPED:** Earlier `far_post_threat` (`-220 -> -110`), compact `bx < -180` weak-side 2-2 tuck (`bx+235 -> bx+115`), Fixo cap `135 -> 120` (lurker `bx > 110`), `+1.15` attacking-third accordion switch, tighter `micro_carry`, sharper pressing (`arrive_tau 2.8 -> 2.4`). | `0/2` searches, `40/40`h: Beat `_md1` **`3–2`** (`+1 GD`), beat `t06` **`2–1`**, `1–3` vs `t10` (`0` faults). | **MAJOR WIN:** Beat Seed #1 `IberiaPaloFS` **`2W–7D–1L [4–1]`** (`0.050 GA/half`, `+67.5 avgBallX`)! |
| **Pre-MD3** | `Atletico CortoMuso` (`team_02`, Seed #2) | Unbeaten Simeone/Allegri low block (`avgBallX = -44`, `77.3` kicks/h); all 3 GA came when pinned deep. | **SHIPPED (Offense only, defense untouched):** Slightly faster pass release (`pass_thresh 0.85 -> 0.83`, bank `0.90 -> 0.88`) + earlier 2-attacker rebound shot (`bx > 355, mates_in_box >= 2`). | `0/2` searches, `40/40`h: Crushed `AtleticoCholismo` **`6–1` (`+5 GD`)**, `1–2` vs `_md2` (`+4 GD` combined, `0` faults). | Close `2–3` loss (`0 GA` on Red, kick tempo jumped `72.8 -> 77.8/h`, `+46.2 avgBallX`). |
| **Pre-MD4** | `RicochetArenaFC` (`team_07`, Seed #4) | High-event MASL wall-carom team (`9 GF / 9 GA`, `+68.8 avgBallX` in MD3); vulnerable to counters. | **TESTED & REJECTED:** Deeper GK mid-cap (`72 -> 66`), wider Fixo board guard (`-280 -> -240`), higher breakaway (`+1.55`). Reverted to proven MD3 build. | `0/2` searches, `40/40`h: `2–2` vs `_md3`, **regressed `2–4` (`-2 GD`) vs `DasherboardDynamo`** -> **REJECTED**. | **MAJOR WIN:** Unbeaten **`3W–7D–0L [7–4]`** vs `RicochetArenaFC` (`80.8` kicks/h, vaulted to Seed #3, `#1 GF`)! |
| **Pre-MD5** | `BayerRheingold05` (`team_05`, Seed #7) | Just shut out #1 `HalfSpaceCityFC` `4–0` via 3-2-5 half-space & *Restverteidigung*. | **KEPT UNCHANGED:** Current build already had `±92` half-space tuck, `+290` channel runs, and `Fixo <= 120`. | `0/2` searches, `20/40`h: Beat `BayerWerkself13` **`6–3` (`+3 GD`)** winning both Red (`4–2`) & Blue (`2–1`), `0` faults. | **WIN:** Beat `BayerRheingold05` **`3W–5D–2L [3–2]`** (`0 GA` across all 10 Blue halves)! |
| **Pre-MD6** | `HalfSpaceCityFC` (`team_01`, Seed #1) | Patient Guardiola half-space system (`73.2` kicks/h in MD5 `5–1`, previously shut out `0–4` by Bayer's high-tempo block). | **KEPT UNCHANGED:** Our build already out-tempoed them (`79–81/h`) and choked half-spaces (`±92`). | `0/2` searches, `20/40`h: Shut out `BavariaSweeperFC` **`3–0` (`+3 GD`)**, `4–4` vs `t08`, `0` faults. | **CLINCHED PLAYOFFS:** Drew **`1W–8D–1L [1–1]`** vs #1 `HalfSpaceCityFC` (`0.050 GA/half`)! |
| **Pre-MD7** | `RealSpecialismo` (`team_08`, Seed #4) | League's stingiest defense (`11 GA`), high-tempo Mourinho mid-block (`79–80` kicks/h). | **KEPT UNCHANGED:** Unbeaten in 3 straight matchdays, league-best `19 GF` & `+4 GD`. | `0/2` searches, `10/40`h: Shut out `SpecialOneFC` **`4–0` (`+4 GD`)** winning Red (`3–0`) & Blue (`1–0`), `0` faults. | `2W–4D–4L [3–5]` loss (pinned deep `-53.5 avgBallX` on Blue); finished Seed #4 (`#1 GF = 22`). |
| **Pre-SF1** | `HalfSpaceCityFC` (`team_01`, Seed #1) | MD7 (`4–2` vs CortoMuso): all 4 GF came on Red via deep pin-ins (`+73..+90 avgBallX`); vulnerable to Blue counters. | **TESTED & REJECTED:** Higher `bx < -180` weak-side outlet (`bx+115 -> bx+175`) + deep-pin diagonal escape (`+1.35`). Reverted to proven playoff build. | `1/2` searches, `40/40`h: Beat `t06` `3–0` & `t13` `2–1`, but **lost `3–6` (`-3 GD`) vs `_md7` self-play** -> **REJECTED**. | **THRILLER:** Won match count **`3W–5D–2L`**, led `4–3` into 20th half, edged `4–5` on aggregate (`0` faults). |

---

## 5. What Strategies Worked (and Why)

1. **League-Leading Multi-Threat Offense (`22 GF` in Group Stage, `26 GF` Total):**
   - Combining **exact damped flight-time finishing (`best_goal_aim`)**, **velocity-compensated 18-tick *Ala* one-timers**, **instant attacking-pass receiver hand-off (`prim_hyst = 1.4`)**, **sideline wall-bank & MASL backboard bank-crosses**, and **attacking-third accordion switches (`+1.15`)** produced the highest-scoring Group Stage attack in `tournament_v2` (`22 GF`, including `4–1` over `IberiaPaloFS`, `7–4` over `RicochetArenaFC`, and `3` match wins over Seed #1 `HalfSpaceCityFC` in SF 1).
2. **Surgical Pre-MD2 Defensive Tightening (`GA/half` cut sharply & propelled our 3-matchday surge):**
   - Adding earlier `far_post_threat` marking (`-110`), compact `bx < -180` weak-side 2-2 tuck (`bx + 115`), and `Fixo <= 120` with `bx > 110` lurker tracking turned an MD1 `2–4` loss into an immediate **`4–1` demolition of Seed #1 `IberiaPaloFS`** and a 5-matchday playoff run.
3. **Disciplined Strict Gatekeeping (Zero Self-Inflicted Regressions):**
   - Rejecting our Pre-MD4 (`-2 GD` vs `DasherboardDynamo`) and Pre-SF1 (`-3 GD` vs `_md7`) candidates directly prevented late-season defensive collapses — paying off immediately with our unbeaten `7–4` MD4 win and our `3W–5D–2L` Semifinal battle.
4. **High-Throughput, Zero-Fault Engineering:**
   - Precomputed 65-tick kinematic tables, local-bound math hot loops (`_sqrt`, `_hypot`), and 5-ray goal scanning delivered **`4,500–8,159` ticks/sec** solo and **0 IPC faults across all 160 official tournament halves**.

---

## 6. What Strategies Led to Unfavorable Results (and Why) + Lessons for `tournament_v3`

### Root Causes of Our Group Stage Losses & Semifinal `4–5` Exit
1. **Vulnerability to Sustained Deep Pin-Ins Against Elite `80+` Kick/Half Teams (`MD7` & `SF1 M10 H2`):**
   - Both our MD7 loss to `RealSpecialismo` (`3–5`, `avgBallX = -53.5`) and the decisive 20th-half `0–2` collapse in Semifinal 1 vs `HalfSpaceCityFC` (`M10 H2`, `avgBallX = -110.57`, `3933–6269` possession, `74–84` kicks) followed the exact same script: when pinned deep in our own defensive third (`bx < -320`), our `Fixo` (`vx_a > 0.95`) and pressured `Primary` (`in_def_danger`, `vx_a > 1.1`) cleared straight upfield without checking `lane_blocked_score` — feeding immediate second-wave attacks back into our box.
   - Notably, in Pre-SF1 we tried fixing deep pin-ins by pushing our weak-side *Ala* higher (`bx + 175`), which backfired defensively (`3–6` self-play) because it weakened our 2-2 box instead of fixing the **clearance quality** itself!
2. **Conceding `2` Goals in Single Halves (Aggregate-Format Killer):**
   - In Semifinal 1 we won **3** matches (`1–0`, `1–0`, `1–0`) to `HalfSpaceCityFC`'s **2** matches (`2–0` in `M8 H1`, `2–0` in `M10 H2`), yet lost `4–5` on aggregate because we conceded **two-goal halves** twice. Even though we pushed `chase_deficit` back to `tick > 8700`, once down `0–1` in a deep pin-in half, our bot had no "stabilize & reset tempo" mode to prevent a rapid `0–2` spiral.
3. **Slightly Elevated `GA/half` (`0.156`) Relative to the Top-2 Defenses (`RealSpecialismo` `0.100`, `HalfSpaceCityFC` `0.100`):**
   - While our offense led the league (`22 GF`), our `20 GA` in Group Stage (including `4` vs `KaiserSweepFC`, `4` vs `RicochetArenaFC`, `5` vs `RealSpecialismo`) put us at Seed #4 instead of Seed #1/2.

### Actionable Lessons for `tournament_v3`
1. **Lane-Aware Relief Clearances & Wall-Bank Escapes From the Defensive Third:**
   - Upgrade `Fixo`, `GK`, and `in_def_danger` Primary clearances to evaluate `lane_blocked_score` across 3 escape lanes (top sideline/wall-bank, center-channel, bottom sideline/wall-bank) instead of blindly kicking whenever `vx_a > 0.95..1.1` — breaking deep pin-in loops (`M10 H2`) **without** pulling the weak-side *Ala* out of our 2-2 defensive box!
2. **Aggregate-Aware "Anti-Spiral" Game Management When Trailing `0–1`:**
   - In 2-half aggregate ties, losing a half `0–1` is completely recoverable in the other half, whereas conceding a 2nd goal (`0–2`) is often fatal (as in `SF1 M8 H1` and `M10 H2`). When `score_diff == -1`, keep `Fixo` strictly capped (`<= 120`) and prioritize clean possession/territory recovery rather than unlocking an extra attacker too early.
3. **Add Dedicated Two-Touch Midfield Wall-Pass (*Pared*) Trigger Under `80+` Kick/Half Pressure:**
   - Against elite `80+` kick/half teams (`HalfSpaceCityFC`, `RealSpecialismo`), add a dedicated ball-side *Ala* bounce-pass option at `bx = -250..150` so Primary can escape midfield swarms in two touches (`Primary -> ball-side Ala -> weak-side third-man Ala`) without surrendering territory (`avgBallX = -39..-53`).
