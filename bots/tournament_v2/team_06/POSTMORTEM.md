# Tournament v2 Coaching Postmortem — `KaiserSweepFC` (`team_06`)

**Final Placement:** **5th of 8 (Group Stage)** — `9 pts` (`2W–3D–2L` in Matchdays | `13W–46D–11L` across 70 full 2-half matches / 140 halves | **`16 GF / 14 GA`, `+2 GD`**, **`0` IPC faults**), finishing **1 point shy of the Top-4 Playoffs** despite **tying for the #1 best defense (`14 GA`, `0.100 GA/half`)** in the entire Group Stage.  
**Bot File:** [`bots/tournament_v2/team_06/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_06/bot.py) (pure Python stdlib heuristic, 9 iterations `v1`–`v9`, **0 faults** across all 140 Group Stage halves).

---

## 1. Tournament Result & Group Stage Telemetry Summary

Across 7 round-robin Matchdays (**70 full 2-half matches / 140 three-minute halves**), `KaiserSweepFC` posted **`13W–46D–11L`** (`16 GF / 14 GA`, `+2 GD`), **tied for the fewest goals conceded (`14 GA`)** in the league alongside Seed #1 `HalfSpaceCityFC` (`14 GA`) and Seed #2 `RealSpecialismo` (`14 GA`), and held **positive territorial control (`avgBallX > 0`) in all 7 Matchdays** (`+28.19` overall).

| MD | Opponent | Version | Matchday Result (`W-D-L [GF-GA]`) | Pts | Kicks/Half (Us vs Opp) | Possession | Canonical `avgBallX` | Faults |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **MD1** | `team_03` **AlbionBlitz FC** (Seed #4) | `v4` | **WIN** `3W–6D–1L [4–2]` | `3` | `71.25` vs `72.95` | `49.89%` | `+3.57` | `0` |
| **MD2** | `team_08` **RealSpecialismo** (Seed #2) | `v5` | **LOSS** `0W–7D–3L [0–3]` | `0` | `72.40` vs `77.25` | `48.84%` | `+32.46` | `0` |
| **MD3** | `team_01` **HalfSpaceCityFC** (Seed #1) | `v6` | **LOSS** `1W–7D–2L [2–3]` | `0` | `79.25` vs `81.50` | `48.59%` | `+27.17` | `0` |
| **MD4** | `team_04` **IberiaPaloFS** (Seed #6) | `v7` | **DRAW** `1W–8D–1L [2–2]` | `1` | `74.05` vs `77.80` | `46.73%` | `+44.15` | `0` |
| **MD5** | `team_02` **Atletico CortoMuso** (Seed #3) | `v8` | **DRAW** `2W–6D–2L [2–2]` | `1` | `77.00` vs `79.80` | `50.94%` | `+29.57` | `0` |
| **MD6** | `team_07` **RicochetArenaFC** (Seed #7) | `v9` | **WIN** `5W–4D–1L [5–1]` | `3` | `78.95` vs `82.00` | `51.08%` | `+47.87` | `0` |
| **MD7** | `team_05` **BayerRheingold05** (Seed #8) | `v9` | **DRAW** `1W–8D–1L [1–1]` | `1` | `75.90` vs `77.15` | `50.88%` | `+12.53` | `0` |
| **Total** | **7 Opponents (70 Matches / 140 Halves)** | `v4`–`v9` | **`2W–3D–2L` (`13W–46D–11L [16–14]`)** | **`9`** | **`75.54` vs `78.35`** | **`49.56%`** | **`+28.19`** | **`0`** |

*(Canonical `avgBallX` is oriented with `+X` attacking the opponent's goal and `-X` defending our own goal.)*

### Key Telemetry Highlights
- **Unbeaten Final 4 Matchdays (`MD4–MD7`):** Finished **`1W–3D–0L` (`10 GF / 6 GA`, `+4 GD`)**, including a `5W–4D–1L [5–1]` demolition of `RicochetArenaFC` (MD6) and a `2W–6D–2L [2–2]` draw against then-unbeaten Seed #1 `Atletico CortoMuso` (MD5).
- **Playoff Margin:** Beat Seed #4 `AlbionBlitz FC` head-to-head (`4–2` in MD1) and conceded `6` fewer goals than them (`14` vs `20`), yet finished `1` point behind (`9` vs `10`) due to three Matchday draws (`MD4`, `MD5`, `MD7`) and the `0–3` MD2 stumble.
- **Total Budgets Used:**
  - *Pre-Season (`v1`–`v4`):* `5 / 20` web searches, `380 / 400` simulated halves (`0` faults on all 100 final `v4` verification halves).
  - *Between-Matchday Adjustments (6 windows):* `3 / 12` web searches, `220 / 240` simulated halves (`40 + 40 + 40 + 40 + 40 + 20`), `0` faults across all verification runs.

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`KaiserSweepFC` implemented a **Modern Sweeper-Keeper & Conditional *Gegenpress* Trap** architecture on the `huge` (`1500x640`) pitch, directly evolving `tournament_v1` Runner-Up `BavariaSweeperFC` (`team_06`) and Champion `AtleticoCholismo` (`team_08`):

1. **Sightline-Safe Modern Sweeper-Keeper (`sightline_sweeper_gk_pos`, hysteresis `-165.0`):**
   - Exact goalpost angle-bisector arc paired with a 58-tick damped wall-bounce trajectory predictor (`TRAJ_TICKS = 58`).
   - **Anti-Long-Shot Depth Cap:** Solved `BavariaSweeperFC`'s v1 Final vulnerability by keeping midfield/attack depth strictly tethered (`<= 46` deep, `<= 68` midfield, `<= 88` attacking in `v9`, with fast-shot retreat on `bvx < -1.55`), denying opposing anti-sweeper triggers (`> 110–125` off line).
   - **"Seatbelt" High Sweeper Line & `+1` Distribution:** Steps up to `-535.0` only during deep sustained control (`bx > 410, best_opp_tti > 18, bvx > -0.2, not protect_lead`), and actively sweeps box loose balls with lane-aware `+1` flank distribution (`lane_blocked_score`) while retaining instant safe clears under pressure (`opp_close_ball < 80` or `shot_threat`).
2. **Conditional *Gegenpress* & Mid-Block Touchline Trap (`in_gegenpress`, `trap_active`):**
   - **Conditional *Gegenpress*:** 28-tick post-turnover counter-press in the opponent's half (`bx > 40`) **strictly gated on `rest_def_intact`** (Fixo goal-side behind `bx - 45` with no opponent striker behind him); aborts immediately into a compact 1-2-1 block if rest-defense is compromised.
   - **Touchline 2v1 Pressing Trap:** Primary curves an inside cover shadow (`shadow_y = ±0.18`) to herd ball-carriers onto the sideline while ball-side *Ala* pinches inward-goal-side (`bx - 52, by - lane_sign * 42`).
3. **Ironclad *Restverteidigung* (`fixo_slot`) & True *Flotar* Weak-Side Shadow (`ala_top`, `ala_bot`):**
   - **Fixo:** Strictly capped at `x <= 145.0` in neutral play (`<= 75.0` when protecting a lead, unlocking only when trailing late), actively shadows the deepest opposing lurker (`danger_opp`), and deploys an **anti-dasherboard slot guard** (`bx < -240, |by| > 160` in `v9`) to clear sidewall caroms.
   - **Weak-Side *Flotar* Ala:** Always stays goal-side (`bx - 102, ±86`) to seal central half-spaces and tracks weak-side back-door runners (`ox < bx - 25`).
4. **Anti-Passivity Low-Block Breaker (Primary + Dual-Ala Box Attack):**
   - **Rebound-Generating Shot Volume:** 5-point goal-mouth scan (`best_goal_shot`) with a healthy `shot_blk = 0.56` threshold (avoiding v1's `0.38` passivity trap), a deliberate `rebound_shot_ok` override (`bx > 340, poachers_in_box >= 1, v_mag > 5.0`), and anti-sweeper-keeper long shots (`opp_gk[0] < pitch_hw - 120`).
   - **Lateral GK-Displacement & 1-Bounce Wall Geometry:** Prioritizes far-post *segundo palo* cross-box tap-ins (`|by| > 48` when `shot_blk > 0.35`), Ala one-touch cross-box layoffs, dual-Ala box-crashing (`attack_shot_live`), and exact `BALL_WALL_RESTITUTION = 0.5` 1-bounce bank passes (`find_bank_pass_point`) and bank shots (`find_bank_shot_point`).
   - **Kickoff Ownership Separation & Scoreline/Clock Management:** Tracks `mem.our_kickoff` so attacking kickoffs run an alternating asymmetric burst while defending kickoffs hold compact outside the center circle; adapts block depth when protecting a lead (`tick > 5400`) or chasing a deficit (`tick > 6000 / 8700`).

---

## 3. Research & Web Search Sources

Total web searches used: **8** (`5 / 20` pre-season + `3 / 12` between matchdays).

| Phase | Search Query | Key Sources / Concepts Used | Direct Implementation in `bot.py` |
| :---: | :--- | :--- | :--- |
| Pre | `Manuel Neuer Julian Nagelsmann sweeper keeper positioning sightline safety build up +1 distribution tactics` | *Tactical Football Analysis*, *Get Football News Germany*, *Ground Glory* — Neuer's "seatbelt" proactive sweeping, `+1` auxiliary CB build-up | `sightline_sweeper_gk_pos`, `in_sweep_zone` lane-aware `+1` distribution |
| Pre | `conditional gegenpressing touchline pressing trap triggers rest defense transition prevention soccer tactics` | *Coaches' Voice*, *Forma Coach Hub*, *Soccer Coach Lab* — conditional counter-pressing gated on rest-defense, touchline as extra defender | `rest_def_intact`-gated `in_gegenpress` (28-tick window), `trap_active` 2v1 sideline pinch |
| Pre | `futsal 5v5 flotar cover shadow weak side defending back door cuts diagonal switch prevention` | *SportSessionPlanner*, *The FA*, *Comunidad Futsal* — *flotar* floating cushion, weak-side far-post lock, back-door cut prevention | Weak-side *Ala* goal-side *flotar* shadow (`bx - 102, ±86`) + back-door runner tracking |
| Pre | `breaking compact low block rebound shots lateral goalkeeper displacement cutback wall bank pass futsal indoor soccer` | *FIFA Training Centre*, *Active.com*, *Soccer Indiana* — cutbacks forcing lateral GK displacement, 1-touch rebounds, indoor board bank-passes | `rebound_shot_ok`, `cross_box_tapin`, `attack_shot_live` dual box-crash, `find_bank_pass_point` & `find_bank_shot_point` |
| Pre | `futsal 5v5 kickoff set piece routines immediate attack and late game scoreline management tactics` | *Teloframe*, futsal tactical breakdowns — blind-side kickoff bursts, late-game low-block protection vs fly-keeper chase | `mem.our_kickoff` asymmetric kickoff routine, `protect_lead` / `chase_deficit` / `desperate_chase` modes |
| Pre-MD2 | `how Klopp Nagelsmann Guardiola beat Jose Mourinho Real Madrid direct vertical counter attack tactics rest defense sweeper keeper` | *Coach-OS*, vertical transition denial — suffocating the pass-initiator, vertical counter-launches | Vertical breakaway pass bonus (`+1.55`), Fixo interception test (`v5`, later reverted) |
| Pre-MD3 | `how to beat Guardiola half space overloads compact defensive block sweeper keeper vertical counter attack tactics` | *Spielverlagerung*, *SoccerTutor*, *The Bench View* — narrow half-space tuck, weak-side switches out of ball-side tilts | `v6` narrow weak-side half-space tuck (`±86`), boosted weak-side diagonal switch (`+1.35`) |
| Pre-MD4 | `high press trapping Spanish Portuguese futsal 4-0 build up in defensive third counter press steals far post defense` | *Iarregui Futsal*, *SportsLabTools*, *SportsMatchPro* — high-zone sideline traps against 4-0 build-up with locked far post | `v7` high-zone conditional touchline trap (`bx < 560` gated on `rest_def_intact`) |

---

## 4. Matchday-by-Matchday Scouting Adjustments & Measured Impact

| Window | Opponent Scouted | Build | Exact Changes Tested / Shipped | Budget (Search / Halves) | Gatekeeping Validation (`--jitter 15`, 0 Faults) | Next-MD Outcome & Verdict |
| :---: | :--- | :---: | :--- | :---: | :--- | :--- |
| **Pre-MD2** | `team_08` `RealSpecialismo` (`2-3` MD1; `0 GF / 3 GA` as Red, `2 GF / 0 GA` as Blue) | `v4 -> v5` | Lowered `rebound_shot_ok` `v_mag > 5.0 -> 4.2`, `poachers_in_box` `465 -> 435`; boosted vertical counter `+1.30 -> +1.55`; widened Fixo intercept `f_tti 10 -> 12, bx < 200` | `1 / 2`s, `40 / 40`h | Self-play `v5 vs v4`: `3W-14D-3L [3-3]` (`v5` Red lost `1-2`); vs `AtleticoCholismo`: `3W-13D-4L [3-4]` | **MD2: LOSS `0-3`** (`avgX +32.46`). **BACKFIRED** — weak `4.2` shots killed finishing & Fixo `f_tti=12` leaked counters! |
| **Pre-MD3** | `team_01` `HalfSpaceCityFC` (Seed #1, `80` kicks/h, `4 GA` in MD1-2) | `v5 -> v6` | Reverted `v5`'s harmful shot/Fixo tweaks back to `v4`; kept vertical counter (`+1.50`), boosted diagonal switch (`+1.15 -> +1.35`), tucked weak-side *flotar* Ala (`±92 -> ±86`) | `1 / 2`s, `40 / 40`h | Self-play `v6 vs v4`: `1W-18D-1L [1-1]`; vs `BayerWerkself13`: **`3W-16D-1L [5-3]`** (`+2 GD`) | **MD3: LOSS `2-3`** vs Seed #1 (`k/h` surged `72.4 -> 79.25`, `avgX +27.17`). **POSITIVE RECOVERY** (competitive vs #1). |
| **Pre-MD4** | `team_04` `IberiaPaloFS` (`52-56%` poss, pinned deep `-70` avgX all 3 MDs) | `v6 -> v7` | Extended `trap_active` into opp defensive third (`bx < 560`, `trap_max_x = 625`) strictly gated on `rest_def_intact and not protect_lead` | `1 / 2`s, `40 / 40`h | Self-play `v7 vs v6`: `1W-18D-1L [2-2]`; vs `InterVelascoFS`: **`4W-15D-1L [4-1]`** (`+3 GD`, `3-0` Blue) | **MD4: DRAW `2-2`** (`avgX +44.15`, won M3 `2-0`). **SOLID** — pinned Iberia deep as planned. |
| **Pre-MD5** | `team_02` `Atletico CortoMuso` (Seed #1, unbeaten, `avgX -59.5` low-block counters) | `v7 -> v8` | Pulled `trap_active` back to disciplined mid-block (`bx < 245`, `trap_max_x = 260`); earlier blocked-angle far-post cutback (`|by| > 48` when `shot_blk > 0.35`); faster far-post Ala (`tau 3.8`) | `0 / 2`s, `40 / 40`h | Self-play `v8 vs v7`: `2W-16D-2L [2-2]`; vs `AtleticoCholismo`: **`2W-16D-2L [2-2]`** (`2-1` Blue, best ever!) | **MD5: DRAW `2-2`** (`2W-6D-2L`, `50.9%` poss, `avgX +29.57`) vs unbeaten #1! **STRONG SUCCESS.** |
| **Pre-MD6** | `team_07` `RicochetArenaFC` (`16 GF / 19 GA`, indoor arena wall-carom specialist) | `v8 -> v9` | Tightened GK anti-carom depth (`deep 50 -> 46`, `mid 74 -> 68`, `att 92 -> 88`, retreat `bvx < -1.55`); expanded Fixo anti-dasherboard slot guard (`bx < -240, |by| > 160`) | `0 / 2`s, `40 / 40`h | Self-play `v9 vs v8`: **`4W-14D-2L [4-2]`** (`2-1` BOTH sides!); vs `DasherboardDynamo`: **`5W-14D-1L [5-1]`** (`+4 GD`) | **MD6: WIN `5-1`** (`5W-4D-1L`, `avgX +47.87`)! **TACTICAL MASTERCLASS.** |
| **Pre-MD7** | `team_05` `BayerRheingold05` (Seed #7, Leverkusen half-space archetype) | `v9` (Unchanged) | **Kept `v9` 100% unchanged** after verifying it shut out the Leverkusen proxy `1-0` across 20 halves | `0 / 2`s, `20 / 40`h | vs `BayerWerkself13`: **`1W-19D-0L [1-0]`** (20 straight clean sheets, `0.00 GA/half`) | **MD7: DRAW `1-1`** (`1W-8D-1L`, `50.9%` poss, `avgX +12.53`). **DEFENSIVE WALL, 1 GOAL SHY OF PLAYOFFS.** |

---

## 5. What Strategies Worked (and Why)

1. **Championship-Grade Defensive Floor (`14 GA` in 140 Halves = `0.100 GA/half`, Tied #1 in League):**
   - Pairing our Sightline-Safe Sweeper-Keeper (`depth <= 46/68/88` in `v9`, 58-tick wall-bounce prediction) with the ironclad Fixo rest-defense cap (`x <= 145`), Fixo anti-dasherboard slot guard, and goal-side *flotar* weak-side Ala (`±86`) neutralized every major attacking archetype in the tournament — conceding only `1` goal to `RicochetArenaFC` (who scored `19` overall), `1` goal to `BayerRheingold05`, `2` to `AlbionBlitz FC` (who scored `22` overall!), and `2` to `Atletico CortoMuso`.
2. **Pre-Season & Pre-MD6 Surgical Engineering (`v4` & `v9`):**
   - Fixing kickoff ownership separation (`mem.our_kickoff`) and replacing `v1`'s `bx + 225` weak-side box abandonment with true *flotar* defense transformed `KaiserSweepFC` from `11W-57D-12L [13-14]` (`v1`) to `18W-70D-12L [20-14]` (`v4`) against `tournament_v1`'s Top-5 bosses.
   - Pre-MD6 `v9`'s two-parameter anti-dasherboard upgrade beat `v8` on both sides (`4-2`), crushed `DasherboardDynamo` `5-1` in validation, and translated directly to our `5W-4D-1L [5-1]` MD6 rout of `RicochetArenaFC`.
3. **Territorial Control & Zero-Fault Reliability:**
   - Posted positive `avgBallX` in **all 7 Matchdays** (`+28.19` overall) while running at `3,500–7,700 ticks/sec` with **0 IPC faults** across all 140 tournament halves and all 600 pre-season + between-round validation halves.

---

## 6. What Strategies Led to Unfavorable Results (and Why) + Lessons for `tournament_v3`

### Why We Finished 1 Point Short of Top 4 (`9 pts` vs `10 pts`)
1. **Shipping Un-Gated `v5` Before MD2 (`0–3` Loss to `RealSpecialismo`):**
   - In Pre-MD2 self-play, `v5` went `3–3` against `v4` and **lost `1–2` as Red**. Shipping it anyway directly cost us MD2 (`0–3` despite `+32.46` `avgBallX`): lowering `rebound_shot_ok` to `v_mag > 4.2` triggered weak backward-rolling shots into `RealSpecialismo`'s keeper, while extending Fixo's interception window to `f_tti <= 12` pulled our anchor out of rest-defense on counters. Simply holding `v4` in MD2 would likely have earned the 1–3 points needed to reach the Semifinals.
2. **Low-Block Finishing Variance & Draw Rate (`46 / 70 = 65.7%` Draws):**
   - We dominated territory in **every** Matchday (`+28.19` avg `avgBallX`), yet averaged `75.54` kicks/half vs our opponents' `78.35` and drew three winnable Matchdays (`MD4` `2–2` at `+44.15` avgX, `MD5` `2–2` at `+29.57` avgX, `MD7` `1–1` at `+12.53` avgX).
   - Against ultra-compact defenses (`RealSpecialismo`, `BayerRheingold05`, `Atletico CortoMuso`), our Primary still relied primarily on 1-step shots or single passes, whereas the league's top-scoring teams (`AlbionBlitz FC` `22 GF`, `RealSpecialismo` `20 GF`, `HalfSpaceCityFC` `19 GF`) maintained higher final-third kick pressure (`79–82` kicks/half) and faster multi-touch box combinations.

### Actionable Lessons for `tournament_v3`
1. **Hard Self-Play Gate Rule (Zero Exceptions):** Never ship a between-round change unless it posts a **strictly positive GD** against `v_prev` across 20 paired halves (just like `v9` beating `v8` `4–2` on both sides before our `5–1` MD6 win!). If self-play is `0 GD` (`v5`'s `3–3`), **keep `v_prev`**.
2. **True Two-Touch Box Combinations & Dynamic Tempo:** Raise offensive kick tempo from `~75.5` to `~80+` kicks/half by allowing the ball-side *Ala* to execute **first-time 1-2 wall-passes (*pared*) back to a surging Primary or far-post Ala** whenever its own shot lane is blocked, rather than waiting for Primary to re-collect.
3. **Aggressive Trailing / Must-Win Mode in 2-Half Format:** In a 2-half aggregate match (`score_limit = 0`), our `chase_deficit` only triggered after `tick > 6000` (and `desperate_chase` after `tick > 8700`) within a single half. Adding an earlier `tick > 4500` controlled push (and a dedicated **penalty-spot third-man shooter** when tied `0–0` late in Decision Day scenarios) will convert tight `0–0` territorial dominations into decisive `1–0` wins without sacrificing our league-best `0.100 GA/half` defensive floor.
