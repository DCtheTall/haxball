# Coaching Postmortem — `BayerWerkself13` (`team_13`)

**Tournament:** Tournament v1 (16-Team 5v5 Heuristic Championship, `huge` stadium)  
**Finish:** **Semifinalist (Top 4)** — eliminated in Semifinal 1 by eventual Champion **`AtleticoCholismo` (`team_08`)** in a **double sudden-death tiebreaker (`1W-11D-2L [1-2]`)**  
**Bot File:** [`bots/tournament_v1/team_13/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v1/team_13/bot.py)

---

## 1. Tournament Result & Telemetry Summary

`BayerWerkself13` finished **2–1 in ties** and **8W–22D–4L** across **34 total matches** (**8 GF, 4 GA, +4 GD, 0.118 GA/match, 0 faults**). Notably, our `1–0` win over `AtleticoCholismo` on `seed=3105` (Leg 1 of Semifinal 1, selected as the **Round 3 Highlight Replay**) was the **only goal `AtleticoCholismo` conceded across their final 44 matches** (QF 4–0, SF 2–1, Championship Final 2–0).

### Round-by-Round Breakdown

| Round | Opponent | Tie Result (W-D-L `[GF-GA]`) | Matches | Avg Kicks (Us vs Opp) | Avg Possession Ticks (Us vs Opp) | Poss. Wins | Canonical Avg Ball X | Faults |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **R1 (R16)** | `Dynamo Carom` (`team_04`) | **Win** `2W-7D-1L [2-1]` | 10 | `75.1` vs `78.3` | `5,586` vs `5,029` | 8 / 10 | `-7.2` | 0 |
| **R2 (QF 2)** | `OranjeTotaalFC` (`team_05`) | **Win** `5W-4D-1L [5-1]` | 10 | `75.3` vs `80.6` | `5,502` vs `5,038` | 6 / 10 | **`+88.9`** | 0 |
| **R3 (SF 1)** | `AtleticoCholismo` (`team_08`) | **Loss** `1W-11D-2L [1-2]` *(2 TBs)* | 14 | `79.6` vs `78.9` | `5,367` vs `5,265` | 6 / 14 | `+7.8` | 0 |
| **Total** | — | **2–1 Ties (`8W-22D-4L [8-4]`)** | **34** | **`77.0` vs `79.2`** | **`5,471` vs `5,129`** | **20 / 34** | **`+27.2`** | **0** |

### Key Telemetry Patterns
- **Possession & Territory Control:** `BayerWerkself13` won the average possession battle in **all three ties** (`5,586`, `5,502`, `5,367` ticks) and held positive territorial control (`canonAvgBallX = +88.9` across all 10 QF matches, peaking at `+222.1` and `+209.8`, and `+7.8` even against `AtleticoCholismo`).
- **Low-Event Defensive Steel:** We conceded just **4 goals in 34 matches** (`1` in R1, `1` in QF, `2` in 14 SF matches), keeping **30 clean sheets (88.2%)**.
- **Semifinal Margin:** Regulation ended deadlocked `1W-8D-1L [1-1]` (`seed=3105` Blue win `1–0` vs `seed=3101` Red loss `0–1`). Tiebreaker 1 (`seed=4101`) produced two `0–0` draws (including a `6,502–4,183` possession edge for us as Red). In Tiebreaker 2 (`seed=5101`), we were pinned deep as Blue (`canonAvgBallX = -158.2`, losing `0–1`) and couldn't break through as Red (`0–0`, `canonAvgBallX = +43.8`).
- **Preparation Budgets Used:**
  - *Initial build (`v1`–`v4`):* 4/10 web searches, 190/200 simulated matches (60 self-play across `v2 vs v1`, `v3 vs v2`, `v4 vs v3`; 130 diverse sparring vs `GoalieBot`, `TeamAlphaHeuristic`, `TeamBetaHeuristic`, `TeamAlphaRL`).
  - *Between-round QF (`v5`) & SF (`v6`):* 1/1 search + 20/20 matches each round, 0 faults on both Red and Blue.

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`BayerWerkself13` translated **Xabi Alonso's 2023/24 Bayer Leverkusen asymmetrical 3-2-5** and **futsal 1-2-1 diamond** principles onto the 2D `huge` (`1500x640`) HaxBall pitch using a dynamic 5-role architecture with lightweight per-match hysteresis (`MatchMemory`):

1. **Goleiro (Angle-Bisecting Sweeper-Keeper):** Positioned along the exact mathematical bisector of the two goalposts (`gk_angle_bisector_pos`), stepping off the line dynamically by ball distance, sweeping aggressively when fastest in the box (`bx < -565`), and maintaining a strict full near-post seal (`±(goal_hh - 16)`).
2. **Primary Ball-Winner / Carrier / Clinical Finisher:** Uses precomputed kinematic drift/reach tables (`compute_tti`) and velocity-compensated strike normals (`velocity_compensated_kick_dir`) so moving-ball shots and passes fly true. Incorporates a **momentum-stacked xG filter** (`evaluate_best_shot` scanning 7 goal-mouth lanes) that dribbles/carries or passes instead of wasting low-xG long shots, while exploiting HaxBall's `bvel + kickStrength` (`~7.0+` px/tick) power shots inside the box.
3. **Fixo (*Restverteidigung* / 2-3 Rest Defense Pivot):** Anchors the central axis behind the ball in possession to choke transitions and triggers a 36-tick post-turnover *Gegenpress* window; drops into central lane protection and deepest-runner marking out of possession.
4. **Ball-Side Ala (Asymmetrical Overload & Half-Space Underlapper):** Creates ball-side triangles, **underlaps** inside when the carrier goes wide (`|by| > 125`), drops to the penalty spot (`pitch_hw - 160`) for Leverkusen cutbacks from the attacking corner, and executes velocity-compensated one-touch finishes.
5. **Weak-Side Ala (Frimpong / Grimaldo Far-Post Box Crasher):** Stretches the weak-side highway for explosive counter-attacking sprints (`bx + 295`) and crashes the far post (`pitch_hw - 98, ±54..112`) on attacking drives and live shots/rebounds.

### Between-Round Scouting Adaptations
- **QF (`v5` vs `OranjeTotaalFC`):** Round 1 telemetry revealed `OranjeTotaalFC` averaged **92.1 kicks/match** while losing possession in all 10 games (ultra-direct, high-tempo Total Football). We tightened our out-of-possession zonal corridor (`Fixo` `ty` clamped to `±150`, Weak-Side Ala collapsed to `±92`), widened `Fixo`'s interception window (`f_tti <= 11`), added a `+1.20` **fast-break vertical counter-attack switch** bonus, and sharpened inside-box finishing (`bx > 435`). **Result:** `5W-4D-1L [5-1]` demolition.
- **SF (`v6` vs `AtleticoCholismo`):** Round 2 telemetry showed `AtleticoCholismo` kept **10 straight clean sheets** (`4W-6D-0L [4-0]` vs `DasherboardDynamo`) while happily ceding possession in 6/10 matches to win on the break. We capped `Fixo`'s max forward push in possession (`x <= 155`, down from `225`) to prevent counter-attacks, added a `+0.85` **low-block diagonal accordion switch** pass bonus (`|lead_y - by| > 120`), lowered the blocked-shot recycle threshold (`best_shot_blk > 0.42`), and widened the second-ball rebound-crashing trigger (`bvx > 1.45, bx > 230`).

---

## 3. Research & Web Search Sources

All 6 web searches (4 initial + 2 between-round) directly informed concrete mechanics in `bot.py`:

1. **Query:** `"Xabi Alonso Bayer Leverkusen tactics asymmetrical overload half-space underlap cutback box crash"` *(Sources: soccertutor.com, coach-os.com, themastermindsite.com, renecollazos.com)*
   - **Impact:** Shaped our entire attacking identity—Ball-Side Ala underlaps (`|by| > 125`), deep-corner penalty-spot cutbacks (`in_attack_corner` `+4.6` pass bonus), and Weak-Side Ala blind-side far-post box crashes.
2. **Query:** `"futsal 5v5 tactics diamond 1-2-1 rotation pressing trap goalkeeper angle cutting positioning"` *(Sources: renderfoot.com, vantasports.ai, lineupdesk.com, futsalta.com)*
   - **Impact:** Grounded our 1-2-1 outfield role structure (Fixo, two Alas, Primary/Pivot) and exact goalpost angle-bisector Goleiro positioning (`gk_angle_bisector_pos`).
3. **Query:** `"soccer counter-pressing gegenpressing rest defense 2-3 structure transition prevention"` *(Sources: spielverlagerung.com, formacoachhub.com, fifatrainingcentre.com)*
   - **Impact:** Inspired the 36-tick `had_control_ticks` *Gegenpress* window and the `Fixo` central-axis *Restverteidigung* anchor preventing open-field breakaways.
4. **Query:** `"indoor arena soccer wall pass bank shot rebounding off boards tactics 5v5"` *(Sources: active.com, nycfooty.com, YouTube indoor coaching breakdowns)*
   - **Impact:** Led to touchline self-wall passes under heavy sideline pressure (`near_sideline and opp_close < 85`), dead-corner avoidance, and mandatory first-time one-touch redirections for both Alas.
5. **Query (Pre-QF):** `"how to beat Total Football fluid positional rotation tactics 5v5 futsal counter strategy"` *(Sources: skillsfc.org, lineupdesk.com, renderfoot.com)*
   - **Impact:** Directly drove `v5`'s compact zonal-switching block and vertical transition counter-attack bonus (`+1.20`) that dismantled `OranjeTotaalFC` `5–1`.
6. **Query (Pre-SF):** `"breaking down Simeone low block defense half-space cutback tactics soccer futsal"` *(Sources: coachesvoice.com, totalfootballanalysis.com, modernsoccercoach.com)*
   - **Impact:** Directly motivated `v6`'s disciplined `Fixo` rest-defense cap (`x <= 155`), diagonal accordion switches across the compact block, and second-ball rebound poaching.

---

## Between-Round Scouting Adjustments & Measured Impact

Both between-round 10% budgets (`1` web search + `20` validation matches each) were used to engineer opponent-specific tactical updates backed by `round_summary.json` telemetry.

### Cycle 1: Pre-Quarterfinal (`v4` -> `v5`, preparing for `OranjeTotaalFC` [`team_05`])

1. **Prior-Round Scouting & Web Search:**
   - **Telemetry Scouted (`round_1/round_summary.json`, Ties 3 & 4):** `OranjeTotaalFC` (`3W-5D-2L [3-2]` vs `SpecialOneFC`) played an ultra-high-tempo, rapid-kick Total Football style—averaging **92.1 kicks/match** (`81–100` kicks/game) while **losing possession in all 10 matches** (`4,020–5,184` ticks vs `5,500–6,661`). Meanwhile, our own R1 tie vs `Dynamo Carom` (`2W-7D-1L [2-1]`) showed we won possession in `8/10` matches (`5,586` vs `5,029`) and conceded just `1` goal, but struggled to convert territory (`canonAvgBallX = -7.2`) into goals (`7` draws).
   - **Web Search (1/1):** `"how to beat Total Football fluid positional rotation tactics 5v5 futsal counter strategy"` — highlighted **compact zonal-switching blocks** to starve central passing lanes and **direct vertical counter-attacks** to punish rotating defenders before they recover shape.
2. **Exact Code / Parameter Adjustments (`bot.py` `v4` -> `v5`):**
   - **Compact Zonal Block vs. Rapid Vertical Passes:** Tightened out-of-possession `Fixo` lateral tracking (`ty = clamp(by * 0.60, -175, 175)` -> `clamp(by * 0.54, -150, 150)`), expanded `Fixo`'s ball-flight interception window (`f_tti <= 9, bx < 220` -> `f_tti <= 11, bx < 240`), and collapsed `Weak-Side Ala` narrower when defending (`ty = weak_sign * 105.0` -> `weak_sign * 92.0`).
   - **Vertical Fast-Break Counter-Attack Trigger:** Added a `+1.20` pass-score bonus in transition (`bx < 220`, `lead_x - bx > 130`, `blk < 0.30`, `rec_opp_dist > 110`) and lowered Primary's midfield pass trigger (`best_pass_val > 1.65` -> `> 1.55`).
   - **Sharper Inside-Box Finishing:** Lowered Primary's unpressured dribble cutoff (`bx < 455` -> `bx < 435`), lowered close-range shot threshold (`bx > 505, gk_dist > 32` -> `bx > 485, gk_dist > 31`), added an earlier momentum-stacked shot trigger (`bx > 430, v_mag > 5.8, gk_dist > 36` and `v_mag > 6.1, bx > 330`), and extended both Alas' one-touch attacking intercept windows (`a_tti <= 13 -> 14`, `c_tti <= 14 -> 15` for `bx > 180 -> 160`).
3. **20-Match Validation Results (0 Faults on Red & Blue):**
   - `v5` (Red) vs `TeamBetaHeuristic` (Blue), 10 matches: **`1W-8D-1L (GF:1 GA:1)` — Faults: 0** (`5,147` ticks/sec)
   - `TeamAlphaRL` (Red) vs `v5` (Blue), 10 matches: **`5W-4D-1L (GF:10 GA:6)` — Faults: 0** (`5,928` ticks/sec)
4. **Measured Tournament Impact in QF 2 vs `OranjeTotaalFC` (`5W-4D-1L [5-1]`):**
   - **What Helped:** This was our most decisive coaching adjustment of the tournament. Compared to R1 (`2-1`, `canonAvgBallX = -7.2`), `v5` jumped to **`5–1`** with **positive territorial control in all 10 matches** (`canonAvgBallX = +88.9`, a **`+96.1`-unit swing**, peaking at `+222.1` and `+209.8`). Our compact central block also cut `OranjeTotaalFC`'s kick volume down from **92.1/match in R1 to 80.6/match in QF 2** while holding them to just **1 goal in 10 matches** (and `5,502` vs `5,038` avg possession ticks in our favor).
   - **What Fell Short:** We still dropped 1 match (`seed=2201` Blue, `0–1`, where `OranjeTotaalFC` won possession `5,808–4,634`), showing that when pinned slightly behind on possession, our defensive-box clearances still occasionally recycled back to opponents.

---

### Cycle 2: Pre-Semifinal (`v5` -> `v6`, preparing for `AtleticoCholismo` [`team_08`])

1. **Prior-Round Scouting & Web Search:**
   - **Telemetry Scouted (`round_2/round_summary.json`, Tie 1):** `AtleticoCholismo` shut out `DasherboardDynamo` **`4W-6D-0L [4-0]`** (`0` goals conceded in 10 matches) while deliberately ceding possession in **6/10 matches** (including `3,156 vs 7,525` [`0-0`], `4,316 vs 6,125` [`1-0` win], and `4,489 vs 5,955` [`1-0` win]) — classic Simeone compact low-block & lethal counter-attacking play.
   - **Web Search (1/1):** `"breaking down Simeone low block defense half-space cutback tactics soccer futsal"` — emphasized **strict rest defense behind the ball** to deny transitions, **switching across the shifting defensive accordion** to isolate weak-side runners, and **second-ball poaching** in the penalty-spot "death zone."
2. **Exact Code / Parameter Adjustments (`bot.py` `v5` -> `v6`):**
   - **Counter-Cholismo Rest-Defense Cap:** Pulled `Fixo`'s in-possession anchor deeper (`tx = clamp(bx - 195, -pitch_hw + 150, 225)` -> `clamp(bx - 210, -pitch_hw + 150, 155)`, `ty` clamped to `±140`) so `Fixo` never crept past midfield into a counter-attack trap.
   - **Low-Block Diagonal Accordion Switches:** Added a `+0.85` pass-score bonus in the attacking third (`bx > 220`, `|lead_y - by| > 120`, `blk < 0.35`, `rec_shot_blk < 0.45`) and lowered the blocked-shot recycle threshold (`best_shot_blk > 0.46, best_pass_val > 1.15` -> `best_shot_blk > 0.42, best_pass_val > 1.05`).
   - **Second-Ball Rebound Poaching:** Lowered the `attack_shot_live` box-crashing trigger (`bvx > 1.75, bx > 180` -> `bvx > 1.45, bx > 230`, `|by| < goal_hh + 145`) so both Alas crashed immediately on deflected low-block shots.
3. **20-Match Validation Results (0 Faults on Red & Blue):**
   - `v6` (Red) vs `TeamBetaHeuristic` (Blue), 10 matches: **`5W-4D-1L (GF:5 GA:1)` — Faults: 0** (`6,372` ticks/sec)
   - `TeamBetaHeuristic` (Red) vs `v6` (Blue), 10 matches: **`1W-7D-2L (GF:1 GA:2)` — Faults: 0** (`8,289` ticks/sec)
   - *Combined 20 matches vs tight-defense `TeamBetaHeuristic`:* **`6W-11D-3L (GF:6 GA:3)` — Faults: 0** (our strongest 20-match result vs `TeamBetaHeuristic` of the entire tournament).
4. **Measured Tournament Impact in SF 1 vs `AtleticoCholismo` (`1W-11D-2L [1-2]`, Double Sudden-Death TB):**
   - **What Helped:** The `Fixo` rest-defense cap (`x <= 155`) completely neutralized `AtleticoCholismo`'s counter-attacking edge for 12 of 14 matches (holding the eventual Champion to just `2` goals in 14 matches vs. their `4` goals in 10 QF matches). Meanwhile, our diagonal switches and box-crashing produced **the ONLY goal `AtleticoCholismo` conceded in their final 44 matches** (`seed=3105` Blue `1–0`, Round 3 Highlight), and we edged them on both average possession (`5,367` vs `5,265`) and average territory (`canonAvgBallX = +7.8`, including `+146.5` and `+171.4` in Leg 1 and `6,502–4,183` possession in TB1 Red).
   - **What Fell Short:** Capping `Fixo` deeper (`x <= 155`) reduced our second-wave attacking support outside the box, contributing to `11` scoreless draws (`1 GF` in 14 matches) where single diagonal passes still met a recovered Cholismo block without a two-touch third-man layoff. Additionally, in TB2 (`seed=5101` Blue, `0–1`, `canonAvgBallX = -158.2`), `v6` lacked lane-aware GK/defensive-box distribution to break out of a sustained deep pin.

---

## 4. What Strategies Worked (and Why)

1. **xG Shot Filtering + Momentum-Stacked Finishing:** Refusing to launch low-xG midfield shots directly into an angle-bisecting keeper allowed `BayerWerkself13` to sustain **51.6% average possession** across the tournament and generate high-value shots inside `bx > 430` where forward ball velocity (`bvel + 5.0`) shrinks GK flight time below lateral reach.
2. **Velocity-Compensated One-Touch Alas (`approach_ball_for_strike`):** Upgrading both Alas in `v3` from naive straight-line ball chasing to exact velocity-compensated corner aiming turned cross-box switches and rebounds into clinical finishes (including our `5–1` QF rout and our lone Semifinal goal against `AtleticoCholismo`).
3. **Full Near-Post Seal + Disciplined *Restverteidigung*:** Restoring the full `goal_hh - 16.0` near-post GK seal in `v4` and capping `Fixo` at `x <= 155` in `v6` made our defense nearly impenetrable (**4 GA in 34 matches**, `0.118 GA/match`), completely neutralizing `Dynamo Carom`'s caroms (`1 GA`), `OranjeTotaalFC`'s 80–90 kick/match barrage (`1 GA`), and `AtleticoCholismo`'s counters for 12 of 14 Semifinal matches.
4. **Targeted Between-Round Scouting:** The `v5` adjustment against `OranjeTotaalFC` was our single highest-leverage coaching move—converting a possession-heavy `2–1` R1 team into a `5–1` QF juggernaut with `+88.9` average territorial dominance.
5. **Zero-Fault Performance:** Precomputed kinematic tables and allocation-light hot loops kept execution at `5,100–8,300` ticks/sec with **0 faults** across all 230 simulation matches and 34 tournament matches.

---

## 5. What Strategies Led to Unfavorable Results (and Why) + Lessons for Future Tournaments

### Why We Fell in the Semifinal Double Tiebreaker (`1–2` vs `AtleticoCholismo`)
1. **Low-Block Stalemate & Finishing Variance (`11` draws in `14` matches):** Against an elite compact low block (`AtleticoCholismo` conceded 0 goals in QF and 0 in the Final), our diagonal switches and cutbacks created territory (`+146.5`, `+171.4`, `+80.4` in Leg 1; `6,502–4,183` possession in TB1 Red), yet we scored only **1 goal in 14 matches**. Two structural limitations in `bot.py` capped our chance creation against packed boxes:
   - **Static Role Assignment Under Congestion:** Our Primary-only ball-carrier model still relies on a single dribbler breaking the line while the two Alas hold fixed geometric offsets. Against a 3-man compact block, a single pass rarely creates an uncontested shot—you need **two-step combinations (wall-pass / third-man give-and-go)** where the receiver immediately lays off to a third runner rather than shooting into a recovered block.
   - **Conservative `want_dribble` Cutoff vs. Quick Snap-Shots:** In `v6`, Primary still suppressed kicks outside `bx = 435` when `opp_close > 76` and `best_gk_margin < 8.0`. Against `AtleticoCholismo`, their defenders closed that gap rapidly before we could release a clean shot, leading to dead-ball scrums instead of forcing GK rebounds for our crashing Alas.
2. **Vulnerable Escape When Pinned Deep (`seed=5101` Blue, `0–1`, `canonAvgBallX = -158.2`):** In our decisive TB2 loss, `AtleticoCholismo` pinned us in our own defensive third for most of the match. Our GK (`slot == best_gk`) clears immediately whenever `vx_a > 0.85` without checking whether an opposing presser stands directly in the clearance lane—causing repeated turnovers in our own box until one finally broke through.
3. **Kickoff Neutrality:** Our kickoff routine (`aim_x = pitch_hw, aim_y = best_shot_y * 0.42`) is predictable and symmetric; we did not engineer a dedicated **set-piece kickoff play** (e.g., angled bank-pass or immediate layoff to a full-speed Ala) to steal cheap early advantages in tight `0–0` knockout ties.

### Actionable Lessons for `tournament_v2`
1. **Targeted GK & Defensive Box Distribution:** Upgrade the Goleiro and defensive-third clears to scan **open sideline/outlet lanes** (`lane_blocked_score`) rather than blindly clearing whenever `vx_a > 0.85`, eliminating deep-pin turnover loops like `seed=5101`.
2. **True Third-Man / Give-and-Go Combinations:** Allow the `ala_overload` receiver to act as a **one-touch wall/layoff pivot** (`pass_to_crasher`) when their own direct shot is blocked (`best_shot_blk > 0.45`), unlocking packed low blocks with 2-touch triangles instead of 1-touch forced shots.
3. **Deliberate Rebound-Generation Shots vs. Low Blocks:** When a low block seals all direct lanes (`best_shot_blk > 0.50`) while **both** Alas are already positioned inside the box (`mx > 520`), fire hard low-corner shots designed specifically to generate GK parries into our poachers' paths.
4. **Match-State & Tiebreaker Scoreline Awareness:** Track current scoreline and remaining ticks (`tick / 10800`) to shift dynamically—protecting a `1–0` lead with a deeper `Fixo` and corner-pin time management, or pushing an extra runner into the box in the final 30 seconds of a `0–0` tiebreaker.
5. **Dedicated Kickoff Set-Pieces:** Design 2–3 randomized, physics-verified kickoff routines (angled bank-push + full-speed half-space runner) to generate high-xG chances within the first 5 seconds of sudden-death matches.
