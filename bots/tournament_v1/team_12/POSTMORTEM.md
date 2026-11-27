# Tournament v1 Coaching Postmortem — `SpecialOneFC` (`team_12`)

**Head Coach:** `team_12`  
**Final Finish:** Round of 16 (Eliminated in Tie 4 by `OranjeTotaalFC` [`team_05`])  
**Bot File:** [`bots/tournament_v1/team_12/bot.py`](/Users/dylan/antigravity/haxball/bots/tournament_v1/team_12/bot.py)

---

## 1. Tournament Result & Telemetry Summary

`SpecialOneFC` competed in **Round 1 (Tie 4)** against **`OranjeTotaalFC` (`team_05`)** across 10 regulation matches (5 as Blue in Leg 1, 5 as Red in Leg 2, identical paired seeds `1401–1405`, `10,800` ticks/match, `huge` stadium, `0` faults).

### Overall Tie Record
- **Result:** **`2W – 5D – 3L`** (**`2 GF – 3 GA`**, **`-1 GD`**, **`0` Faults**)
  - **Leg 1 (`SpecialOneFC` as Blue):** `1W – 3D – 1L` (`1 GF – 1 GA`)
  - **Leg 2 (`SpecialOneFC` as Red):** `1W – 2D – 2L` (`1 GF – 2 GA`)
- **Possession:** `59,677` ticks (**56.5%**) vs `OranjeTotaalFC`'s `45,960` ticks (**43.5%**) — **`SpecialOneFC` won possession in all 10 matches (10/10)**.
- **Territory (Canonical Attacking `avgBallX`, where `+X` = opponent's half):** **`+37.11` units** mean across 10 matches (`+36.34` in Leg 1, `+37.89` in Leg 2) — positive attacking territory in **7 of 10 matches**.
- **Kick Volume:** **`631` kicks (`63.1/match`)** vs `OranjeTotaalFC`'s **`921` kicks (`92.1/match`)** — **`SpecialOneFC` was out-kicked in all 10 matches (0/10)** by **`-29.0` kicks/match (-31.5%)**.

### Match-by-Match Telemetry (`replays/tournament_v1/round_1/round_summary.json`)

| Leg | Seed | Side | Result (`SOFC–OTFC`) | SOFC Kicks | OTFC Kicks | SOFC Poss. | OTFC Poss. | Canonical `avgBallX` (SOFC `+X`) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | 1401 | Blue | `0–0` (D) | 65 | 87 | 5,500 (51.5%) | 5,184 (48.5%) | `-11.57` |
| 1 | 1402 | Blue | `0–0` (D) | 68 | 100 | 6,418 (60.1%) | 4,258 (39.9%) | `+110.44` |
| 1 | 1403 | Blue | `0–0` (D) | 61 | 100 | 6,010 (56.3%) | 4,674 (43.7%) | `+35.04` |
| 1 | 1404 | Blue | `0–1` (L) | 60 | 82 | 5,548 (53.1%) | 4,898 (46.9%) | `-44.78` |
| 1 | 1405 | Blue | **`1–0` (W)** | 66 | 96 | 6,003 (57.5%) | 4,442 (42.5%) | `+92.56` |
| 2 | 1401 | Red | `0–0` (D) | 72 | 100 | 6,301 (59.0%) | 4,383 (41.0%) | `+135.97` |
| 2 | 1402 | Red | `0–1` (L) | 53 | 91 | 5,567 (53.3%) | 4,879 (46.7%) | `-87.47` |
| 2 | 1403 | Red | `0–1` (L) | 58 | 96 | 5,882 (56.3%) | 4,564 (43.7%) | `+117.20` |
| 2 | 1404 | Red | **`1–0` (W)** | 63 | 81 | 5,787 (55.4%) | 4,658 (44.6%) | `-52.81` |
| 2 | 1405 | Red | `0–0` (D) | 65 | 88 | 6,661 (62.4%) | 4,020 (37.6%) | `+76.58` |
| **Total** | — | — | **`2W–5D–3L [2–3]`** | **631 (63.1/m)** | **921 (92.1/m)** | **59,677 (56.5%)** | **45,960 (43.5%)** | **`+37.11`** |

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`SpecialOneFC` was designed as a hybrid of **José Mourinho's pragmatic mid-block & vertical transition football** and **5v5 futsal 1-2-1 diamond attacking geometry**, translated into exact 2D HaxBall physics (`1500x640` pitch, `ballDamping=0.99`, `playerDamping=0.96`, `kickStrength=5.0`):

1. **Dynamic 1-1-2-1 Formation with Hysteresis:**
   - **Goalkeeper (*Arquero*):** Assigned by proximity to own goal with `95`-unit hysteresis. Uses exact **goalpost angle-bisector positioning** (`gk_angle_bisector_pos`), 56-tick damped trajectory intercept with wall bounces (`e=0.5`) for incoming shots, a disciplined central-box sweeper-keeper rush (`bx < -565, |by| < 150, gk_tti <= best_opp_tti - 2`), and a near-post lock when defending corners.
   - **Fixo (Deep Mid-Block Anchor):** Mourinho's central shield protecting the "house." Out of possession, screens the central lane between the ball and own goal while blending toward the most advanced opponent. In possession, caps forward movement at `x <= 185` (`bx - 260`) as strict rest-defense to prevent counter-attacks.
   - **Primary Ball-Carrier / Presser:** Dynamically selected by lowest time-to-intercept (TTI) with hysteresis. Executes a 4-mode state machine (`clear`, `shoot`, `pass`, `dribble`) with velocity-compensated kick normals (`velocity_compensated_kick_dir`), wrong-side orbiting to avoid own-goals, and goal-side containment pressing when out of possession.
   - **Top & Bottom Alas (Overload-to-Isolate Wingers):**
     - *In possession:* Weak-side *Ala* sprints to the **far post** (`x` up to `658`, pinching to `|y| = 45..118`) and pre-aligns behind incoming crosses toward the open corner away from the opposing GK for one-timer finishes. Ball-side *Ala* drops into the **penalty-spot cutback pocket** in the final third or stretches the touchline in midfield.
     - *Out of possession:* Ball-side *Ala* drops deep (`x` down to `-605`) to double-team cutbacks, while weak-side *Ala* tucks inside to guard the center while staying poised (`x >= -460`) as the instant vertical counter-attack outlet.
2. **Scoreline-Adaptive Pragmatism (`pragmatic_shift`):**
   - Automatically shifts the defensive block `-55` units deeper when leading by `>= 1` goal and `+55` units higher when trailing.
3. **Geometric Finishing & Passing:**
   - 9-point goal-mouth scan (`best_shot_target`) scoring GK drift/momentum (`against_grain` bonus) and defender corridor blockage (`lane_blocked_score`).
   - "Draw and Lay" 2v1 vs GK logic prioritizing far-post cutbacks and attacking-corner crosses, plus sideline **wall-bounce passes** when direct passing lanes are blocked.
   - Physics-exact 9-action PD steering (`steer_to_point`) and strict own-goal raycasting (`is_kick_own_goal_risk`) on every kick.

---

## 3. Research & Web Search Sources

We used **5 of 10** budgeted pre-tournament web searches to ground the bot's tactical blueprint:

1. **Query 1:** `"Jose Mourinho pragmatic mid-block transition football counter-attack tactics overload to isolate"`
   - *Key sources/concepts:* Coach-OS, The Mastermind Site, SoccerTutor — Mourinho's reactive mid-block inviting opponents into the middle third, the non-negotiable holding shield denying central lanes, instant vertical transition on ball recovery, and weak-side overload-to-isolate switches.
   - *Translation to `bot.py`:* Drove the `fixo` rest-defense cap, scoreline-adaptive `pragmatic_shift`, weak-side switch bonus (`+65`) in `best_pass_or_switch`, and weak-side *Ala* counter-attack poise.
2. **Query 2:** `"futsal 5v5 tactics 1-2-1 diamond far post tap-in wall pass diagonal movement defensive shape"`
   - *Key sources/concepts:* FIFA Training Centre, FutsalGuide, SportNgin — 1-2-1 diamond roles (*Fixo*, *Alas*, *Pivot*), protecting the central "house," give-and-go wall passes, and the futsal golden rule of crashing the far post for tap-ins.
   - *Translation to `bot.py`:* Directly shaped the 1-1-2-1 role assignment, far-post *Ala* runs, and box-crashing on live attacking shots (`attack_shot_live`).
3. **Query 3:** `"futsal goalkeeper positioning angle bisector sweeper keeper distribution counter-attack"`
   - *Key sources/concepts:* FIFA Training Centre, Iarregui Futsal, KeeperStop — positioning along the exact angle bisector of the ball-to-goalposts triangle, proactive sweeping of through-balls, and treating the GK as the first attacker for counter-attacks.
   - *Translation to `bot.py`:* Implemented `gk_angle_bisector_pos`, trajectory shot-interception, disciplined central-box sweeper rushes, and forward outlet clearances.
4. **Query 4:** `"haxball 4v4 5v5 big huge tactics wall bounce pass kickoff positioning defense"`
   - *Key sources/concepts:* HaxBall 4v4/5v5 tactical guides — kickoff blocker + collector geometry, sideline wall-bounce one-twos to bypass pressing defenders, orbiting the ball under pressure, and avoiding clumping on huge maps.
   - *Translation to `bot.py`:* Implemented the kickoff blocker (`fixo` at `-165, 0`) + wide collectors, mirror-wall bounce passing in `best_pass_or_switch`, wrong-side ball orbiting, and anti-clumping teammate repulsion (`min_sep = 54.0`).
5. **Query 5:** `"futsal 2v1 against goalkeeper cutback far post finishing angle tactics"`
   - *Key sources/concepts:* Aspire Soccer Development, Rockstar Academy, Sport Session Planner — "Draw and Lay" against an advancing GK, ground cutbacks behind the keeper, and first-time redirects into the open corner.
   - *Translation to `bot.py`:* Shaped our `v2–v5` attacking-corner cutback priority, one-timer corner pre-alignment for receiving *Alas*, and `best_shot_target` against-the-grain GK momentum scoring.

---

## 4. What Strategies Worked (and Why)

1. **Ball Control, Field Tilt & Mid-Block Structure:**
   - Winning possession in **10/10 matches (`56.5%` average)** and holding **`+37.11` mean attacking territory** against a strong Quarterfinalist (`OranjeTotaalFC`) proved that our exact TTI interception, PD steering, anti-clumping 1-2-1 spacing, and Fixo rest-defense reliably controlled the pitch.
2. **Defensive Solidity & Game Management:**
   - Conceding only **3 goals across 10 matches (`0.30 GA/match`)** with **5 clean sheets** (including a classic Mourinho `1–0` win in Leg 2 Seed 1404 despite `-52.81` territory) validated our angle-bisector GK, disciplined sweeper-rush cap, near-post corner lock, and zero own-goal raycasting.
   - In pre-tournament sparring (`200` matches total: `60` self-play + `140` sparring), this same defensive foundation held `TeamAlphaHeuristic` to `0` goals (`6–0` in 10m), held `TeamBetaHeuristic` to `2–2` across 20m, and crushed `GoalieBot` `27–1` — all with **`0` IPC faults** at `5,500–8,500 ticks/sec`.
3. **Symmetric Red/Blue Execution:**
   - Canonical coordinate mirroring worked cleanly: Leg 1 (Blue: `1W–3D–1L`, `55.7%` poss., `+36.34` territory) and Leg 2 (Red: `1W–2D–2L`, `57.3%` poss., `+37.89` territory) showed near-identical underlying control.

---

## 5. What Strategies Led to Unfavorable Results (and Why) + Lessons for Future Tournaments

### Why We Fell `2–3` to `OranjeTotaalFC`
The telemetry exposes one glaring structural flaw: **we won possession 10/10 times (`56.5%`) and territory 7/10 times (`+37.11`), yet were out-kicked 631 to 921 (`-31.5%`) in every single match.** Even in Leg 2 Seed 1403, where we dominated territory (`+117.20`) and possession (`56.3%`), we registered only `58` kicks to Oranje's `96` and lost `0–1`.

Three specific code-level decisions caused this passive, low-tempo bottleneck:

1. **Overly Strict Kick Alignment & Non-Bumping Hover Offset (`bot.py` lines 853–930):**
   - In `v4/v5`, to avoid accidentally body-bumping the ball off-line, we set the primary approach offset to `pr + br + 0.8` (`25.8` units — outside `25.0` contact, barely inside `29.0` kick range) and gated kicks behind tight dot-product thresholds (`align > 0.83` for shots, `> 0.82` for passes, `> 0.90` for dribble-shots).
   - **Consequence:** Our ball-carrier repeatedly hovered and micro-adjusted around the ball for extra ticks instead of releasing crisp 1-touch passes or shots. That artificially inflated our possession ticks while allowing `OranjeTotaalFC`'s high-tempo interchanging players (`92.1` kicks/match) to close down, win 50/50 challenges, and counter before we ever pulled the trigger.
2. **Passive Dribble-Carry Under Pressure:**
   - In `dribble` mode, we only kicked past a defender if `opp_close` (`dist < 72`) *and* `align > 0.78`. Against a fast-pressing Total Football team, waiting for `0.78` alignment while being tackled meant losing the kick duel (`53` and `58` kicks in our two Leg 2 losses). By contrast, eventual Champion **`AtleticoCholismo`** combined a compact block with **high-tempo kicking (`~80–90` kicks/match)** to force turnovers and fire rapid vertical transitions.
3. **Pre-Tournament Self-Play Blind Spot (59/60 `0–0` Draws):**
   - Because our own defense was so strong, `59` of our `60` self-play evaluation matches (`v2 vs v1`, `v3 vs v2`, `v4 vs v3`) ended `0–0`. That masked our low offensive tempo and gave us almost no signal on how to break down organized defenses or survive high-kick-rate pressing.

### Actionable Recommendations for `tournament_v2`
1. **Increase Ball-Release Tempo & 50/50 Kick Aggression:**
   - Lower alignment thresholds dynamically when an opponent is closing (`best_opp_tti <= 6` -> allow `align > 0.65` for forward passes/clearances/shots) and drive smoothly through `pr + br - 1.0` once aligned rather than hovering at `pr + br + 0.8`. Target **`80–95` kicks/match** instead of `63`.
2. **Upgrade 1-Touch Combinations & Momentum-Stacked Shots:**
   - Add explicit **one-touch wall-pass ("tabelinha") triggers** for non-primary teammates when `can_kick` is true in the attacking half (currently Alas only kick if a direct goal shot is on or `bx < -120`, missing instant one-touch layoffs across the box!).
   - Punish aggressive sweeper-keepers directly (as Champion `AtleticoCholismo` did in the Final): expand long-range shooting whenever `opp_gk[0] < pitch_hw - 125` with a clear lane.
3. **Smarter Pre-Tournament Evaluation Protocol:**
   - Track **kick rate, shots-on-target, and xG/box-entries** in addition to raw W-D-L during pre-tournament tuning so `0–0` self-play draws still yield clear offensive optimization signals, and spar specifically against high-press / high-kick-volume bots to stress-test transition speed.
