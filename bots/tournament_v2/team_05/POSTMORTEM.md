# Coaching Postmortem — `BayerRheingold05` (`team_05`)

**Tournament:** Tournament v2 — 8-Team 5v5 Heuristic League & Playoffs (`huge` `1500×640` stadium, `2 × 3-minute` halves, `10` paired matches / `20` halves per Matchday)  
**Final Group Stage Finish:** **Seed #8** (`6 pts` | `1W–3D–3L` in series | `11W–46D–13L` across `70` matches / `140` halves | `12 GF / 16 GA`, `-4 GD` | **`0` IPC faults**)  
**Bot File:** [`bots/tournament_v2/team_05/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_05/bot.py) (Pure Python 3 stdlib heuristic, iterations `v1`–`v9b`)

---

## 1. Tournament Result & Group Stage Telemetry Summary

Across 7 Matchdays (**70 paired matches / 140 3-minute halves**), `BayerRheingold05` finished **8th** in a hyper-competitive 8-team league, posting **125 clean sheets in 140 halves (`89.3%`, `0.114 GA/half`)**, positive overall territorial tilt (`+3.83` canonical `avgBallX`), and **0 IPC faults**.

Our campaign was defined by two starkly contrasting halves: a rough 1-point opening (`MD1–MD3`: `4 GF / 10 GA`, `-6 GD`) followed by an elite final four Matchdays (`MD4–MD7`: **`8 GF / 6 GA`, `+2 GD`, `75/80` clean sheets [`93.8%`], `0.075 GA/half`** against Seeds #1, #2, #4, and #5) — highlighted by **the upset of the tournament (`4–0` shutout of #1 `HalfSpaceCityFC`, their ONLY loss of the Group Stage)** and **playing ultimate Decision Day spoiler (`1–1` vs `KaiserSweepFC`, denying them a Top-4 playoff spot by 1 point)**.

### Matchday-by-Matchday Breakdown

*(Canonical `avgBallX` is oriented in `BayerRheingold05`'s attacking direction: positive = opponent half, negative = own half.)*

| MD | Opponent (Final Seed) | Series Result (`W–D–L [GF–GA]`) | Red Split (`GF–GA`) | Blue Split (`GF–GA`) | Clean Sheets | Kicks/Half (Us vs Opp) | Possession | Canonical `avgBallX` | Faults |
| :-: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **MD1** | `IberiaPaloFS` (`#6`) | **L** `1W–5D–4L [1–4]` | `1–2` | `0–2` | `16 / 20` | `70.10` vs `74.90` | `44.04%` | **`+70.85`** | `0` |
| **MD2** | `Atletico CortoMuso` (`#3`) | **D** `1W–8D–1L [1–1]` | `1–0` | `0–1` | `19 / 20` | `78.35` vs `77.25` | `48.56%` | **`+43.96`** | `0` |
| **MD3** | `RicochetArenaFC` (`#7`) | **L** `1W–6D–3L [2–5]` | `1–2` | `1–3` | `15 / 20` | `77.75` vs `78.00` | `48.67%` | `-68.79` | `0` |
| **MD4** | `HalfSpaceCityFC` (`#1`) | **W** **`4W–6D–0L [4–0]`** | `1–0` | **`3–0`** | **`20 / 20`** | `77.10` vs `79.80` | `48.90%` | `+11.86` | `0` |
| **MD5** | `AlbionBlitz FC` (`#4`) | **L** `2W–5D–3L [2–3]` | `0–2` | `2–1` | `17 / 20` | `79.30` vs `79.10` | **`50.70%`** | `+19.69` | `0` |
| **MD6** | `RealSpecialismo` (`#2`) | **D** `1W–8D–1L [1–2]` | `0–2` | `1–0` | `19 / 20` | `78.40` vs `79.25` | `49.35%` | `-38.26` | `0` |
| **MD7** | `KaiserSweepFC` (`#5`) | **D** `1W–8D–1L [1–1]` | `1–0` | `0–1` | `19 / 20` | `77.15` vs `75.90` | `49.12%` | `-12.53` | `0` |
| **Total** | **7 Opponents** | **`1W–3D–3L` (`11W–46D–13L [12–16]`)** | **`5–8`** | **`7–8`** | **`125 / 140 (89.3%)`** | **`76.88` vs `77.74`** | **`48.48%`** | **`+3.83`** | **`0`** |

### Key Telemetry Highlights
- **Giant-Killer vs. Top-5 Contenders:** Across all 5 Matchdays vs. the league's Top 5 finishers (`HalfSpaceCityFC`, `RealSpecialismo`, `Atletico CortoMuso`, `AlbionBlitz FC`, `KaiserSweepFC` — `100` halves total), `BayerRheingold05` posted **`9 GF / 7 GA (+2 GD)`** with **`94 / 100` clean sheets (`0.070 GA/half`)**!
- **Two Costly Outliers (`MD1` & `MD3`):** Against the two teams directly above us (`IberiaPaloFS` and `RicochetArenaFC`), we conceded **`9` of our `16` total goals (`56.3%`)** while scoring just `3`, ultimately deciding our 8th-place finish.
- **Side Split:** `5 GF / 8 GA` as Red (`-3 GD`) vs. `7 GF / 8 GA` as Blue (`-1 GD`), including `3–0` as Blue vs. #1 `HalfSpaceCityFC` and `2–1` as Blue vs. #4 `AlbionBlitz FC`.
- **Budgets Used:**
  - *Pre-Season:* `4 / 20` web searches, `400 / 400` simulated halves.
  - *Between Matchdays (6 windows):* `0 / 12` web searches (1 search was run prior to the MD1 format rewind), `200 / 240` simulated halves (`40, 40, 40, 20, 40, 20`), `0` IPC faults in every solo validation and tournament match.

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`BayerRheingold05` translated **Xabi Alonso's 2023/24 Bayer Leverkusen 3-2-5 asymmetric half-space overload & *Restverteidigung*** into a physics-exact 5v5 `huge` HaxBall heuristic built on a dynamic **1-2-1 diamond + angle-bisecting Goleiro**:

1. **Goleiro (`best_gk`, hysteresis `-165.0`):**
   - Exact mathematical goalpost angle-bisector (`gk_angle_bisector_pos`) with full near-post seal (`±(goal_hh - 16.0)`) and Cholismo-proof depth caps (`19..52` deep, `28..78` midfield, fast-shot retreat `<= 24` when `bvx < -1.8`).
   - 58-tick damped wall-bounce trajectory predictor (`predict_ball_trajectory`) triggering snappy shot interception (`sx - 6.0`, `arrive_tau = 2.7`) and instant goal-side box sweeps (`arrive_tau = 3.2`, immediate safe clears whenever `vx_a > 0.85`).
2. **Fixo (*Restverteidigung* Pivot — `fixo_slot`, hysteresis `-50.0`):**
   - Hard-capped in-possession rest-defense pivot (`x <= 115.0` after MD2 `v7`, `80.0` when protecting a lead late, `230.0` when chasing late) positioned behind the ball (`bx - 230`) to choke vertical counter-attacks.
   - Out of possession, seals the central shooting corridor directly in front of the GK (`bx < -340`), guards the slot against dasherboard caroms (`bx < -250, |by| > 165`), and tracks the opponent's deepest counter-attacking lurker (`danger_opp`).
3. **Primary Ball-Winner / Carrier / Finisher (`best_prim`, hysteresis `-2.6`, wrong-side penalty `+3.6`):**
   - Selected by precomputed 58-tick kinematic Time-to-Intercept (`compute_tti` using `DRIFT_FACTOR` / `REACH_RADIUS` tables).
   - Uses contested-race acceleration (`arrive_tau = 2.0 / 2.6`), out-of-possession cover-shadow curving (`±0.18` funneling attackers wide), velocity-compensated strike normals (`velocity_compensated_kick_dir`), a 7-lane momentum-stacked shot scanner (`evaluate_best_shot`), a **restitution-exact 1-bounce sidewall bank-pass solver (`find_bank_pass_point`, `BALL_WALL_RESTITUTION = 0.5`)**, anti-sweeper-keeper early punishment (`opp_gk[0] < pitch_hw - 122`), and close-box rebound-generation shots (`rebound_shot`) when poachers are inside the box.
4. **Ball-Side Ala (`ala_overload` — Grimaldo/Wirtz Half-Space Underlapper & 3rd-Man Pivot):**
   - Underlaps inside (`|by| > 120` → `y = ±50`), holds the lethal inside half-space pocket (`|y| = 82..125`) when central (`bx > 280`), drops to the penalty spot for attacking-corner cutbacks, and executes **two-touch third-man layoffs** across to `ala_crasher` whenever its own shot is blocked or shaded by the GK. Out of possession, executes touchline pressing traps (`opp_ball_dist < 55`).
5. **Weak-Side Ala (`ala_crasher` — Frimpong Highway & *Segundo Palo* Box Crasher):**
   - Pins the backline high (`bx + 295` in transition, `pitch_hw - 96` in possession), crashes the far post using per-intercept open-corner scanning (`fast_open_goal_y`) for velocity-compensated one-timers, and tracks unmarked weak-side backdoor runners out of possession.
6. **Scoreline & Clock-Aware Game Management:**
   - Reads `state["score"]` and `tick` to tighten into an ultra-compact `protect_lead` shell (`score_diff >= 1, tick > 5200`) or push `Fixo` forward (`x <= 230`) + widen `rebound_shot` in `chase_late` (`score_diff <= -1, tick > 4800`).

---

## 3. Research & Web Search Sources

All **4 pre-season web searches** (`4 / 20` pre-season; `0 / 12` across the 6 reset between-matchday windows) directly informed concrete code mechanisms in `bot.py`:

1. **`"Xabi Alonso Bayer Leverkusen 3-2-5 asymmetric half-space overload Restverteidigung tactics"`** *(soccertutor.com, coach-os.com, renecollazos.com, medium.com)*
   - **Code Impact:** Grounded our asymmetric front-three spacing (`ala_overload` inverting into the half-space while `ala_crasher` pins the weak-side highway) and strict `Fixo` *Restverteidigung* cap behind the ball.
2. **`"Xabi Alonso Bayer Leverkusen sustained box pinning third-man layoff cutback low block breaking"`** *(soccertutor.com, coach-os.com, scribd.com)*
   - **Code Impact:** Directly shaped `ala_overload`'s **two-touch third-man layoff** to `ala_crasher` when blocked/shaded by the GK, penalty-spot cutback positioning (`pitch_hw - 155`), and the `+4.6` attacking-corner cutback pass priority.
3. **`"futsal 5v5 breaking compact low block rebound shot lateral goalkeeper displacement second post"`** *(fifatrainingcentre.com, teloframe.com, tacticsboard.app, coachingfutsal.com)*
   - **Code Impact:** Motivated our `+1.15` cross-face-of-goal GK-displacement square pass bonus (`lead_y * by < -1500`), deliberate `rebound_shot` trigger when `box_poachers >= 1`, and `fast_open_goal_y` per-intercept corner aiming on *segundo palo* one-timers.
4. **`"futsal 5v5 goalkeeper distribution under high press wide outlet wall bounce escape pin"`** *(iarreguifutsal.com, teloframe.com, halisaha.art)*
   - **Code Impact:** Reinforced our restitution-exact `find_bank_pass_point` (`0.5` restitution) sidewall escape pass solver and wide-angled defensive-third clearances (while pre-season sparring taught us to keep GK clears instant at `vx_a > 0.85` rather than hesitating on lane checks).

---

## 4. Matchday-by-Matchday Scouting Adjustments & Measured Impact

Across all 6 between-matchday windows, we enforced strict **Red/Blue self-play + boss-sparring GD gatekeeping** (`0` faults required on both sides):

### Cycle 1 — Pre-MD2 (`v6` → `v7`, vs `Atletico CortoMuso`)
- **Scouted:** In MD1 (`1–4` vs `IberiaPaloFS`), we dominated territory (`+70.85` `avgBallX`, positive in `17/20` halves) yet had the league's **lowest kick tempo (`70.1/half`) and possession (`44.04%`)**; all 4 GA were transition counters while camped forward (`+77.6` to `+173.1`). `Atletico CortoMuso` (`4–2` vs `RicochetArenaFC`) played a classic low-block counter system (`-11.06 avgBallX`, `48.9%` poss).
- **Changes Shipped (`v7`):** Tightened `we_have_control` (`+3 → +2`), lowered `Fixo` cap (`145 → 115`, `bx - 230`), accelerated `ala_crasher` recovery (`arrive_tau = 5.4` when `bx > 150`), cut `want_dribble` hesitation (`bx < 430 → 375`), lowered pass release (`best_pass_val > 1.55 → 1.38`), and sharpened box/rebound finishing (`bx > 465 → 425`).
- **Validation (`0/2` searches, `40/40` halves):** **Beat MD1 `v6` `3W–16D–1L [3–1]` (+2 GD)** in self-play; held `AtleticoCholismo` `1W–18D–1L [1–2]` (`10` straight Red clean sheets, `0` faults).
- **Next-MD Impact (MD2 vs `Atletico CortoMuso`: `1W–8D–1L [1–1]`):** **MAJOR SUCCESS.** Kick tempo jumped `+8.25` (`70.1 → 78.35/half`), possession rose `+4.5%` (`44.0% → 48.6%`), territory stayed strong (`+43.96`), and GA plunged from `4` → **`1` (`19/20` clean sheets)** against unbeaten `Atletico CortoMuso`.

### Cycle 2 — Pre-MD3 (`v7` → `v8`, vs `RicochetArenaFC`)
- **Scouted:** `RicochetArenaFC` (`0–0–2`, `4 GF / 7 GA`) had the leakiest defense in the league (`0.175 GA/half`) while playing open high-tempo wall-carom futsal (`78.0` kicks/half, `+10 avgBallX`).
- **Changes Shipped (`v8`):** Widened `Fixo` anti-board slot guard (`bx < -280, |by| > 175` → `-250, 165`), boosted fast-break switch bonus (`+1.25 → +1.50`), and accelerated attacking Ala sprints (`arrive_tau 6.4/6.6 → 4.8/5.2/5.4`).
- **Validation (`0/2` searches, `40/40` halves):** **Beat MD2 `v7` `3W–16D–1L [3–1]` (+2 GD)** in self-play; **beat `DasherboardDynamo` `2W–17D–1L [3–2]` (+1 GD)** (`0` faults).
- **Next-MD Impact (MD3 vs `RicochetArenaFC`: `1W–6D–3L [2–5]`):** **MIXED / DEFENSIVE DIP.** Offense doubled (`2 GF`), but we were pinned deep (`-68.79 avgBallX`) and conceded `5` goals (`4` when pinned below `-117 avgBallX`) — though `v8` proved its true ceiling immediately in MD4.

### Cycle 3 — Pre-MD4 (`v9` Tested & REJECTED → Kept `v8`, vs #1 `HalfSpaceCityFC`)
- **Scouted:** `HalfSpaceCityFC` (`3–0–0`, `9 GF / 6 GA`) led the league in kick tempo (`81.5/half`), scoring `3` goals every matchday via quick half-space triangles.
- **Tested & Rejected (`v9`):** Reverted `v8`'s fast Ala transitions (`arrive_tau → 6.2/6.4`) and narrowed central screen (`Fixo ±135`, `ala_crasher ±82`).
- **Validation (`0/2` searches, `40/40` halves):** `v9` **LOST self-play `0W–18D–2L [0–2]`** vs `v8` and lost `2–3` vs `BavariaSweeperFC` → **strictly rejected; kept `v8` unchanged.**
- **Next-MD Impact (MD4 vs #1 `HalfSpaceCityFC`: `4W–6D–0L [4–0]`):** **TOURNAMENT-DEFINING GATEKEEPING WIN.** Keeping `v8` delivered a **`4–0` clean-sheet upset (`20/20` clean sheets)** — the ONLY defeat #1 `HalfSpaceCityFC` suffered all group stage!

### Cycle 4 — Pre-MD5 (Kept `v8` Unchanged, vs #3 `AlbionBlitz FC`)
- **Scouted:** `AlbionBlitz FC` (`15 GF / 12 GA`) played high-tempo De Zerbi bait-and-blitz (`80.8` kicks/half, `-37.6 avgBallX`).
- **Validation (`0/2` searches, `20/40` halves):** Stress-tested `v8` vs `Albion Bait FC` (`team_09`) → **`3W–16D–1L [4–1]` (+3 GD, `3–0` shutout as Blue, `0` faults)** → kept red-hot `v8` unchanged.
- **Next-MD Impact (MD5 vs `AlbionBlitz FC`: `2W–5D–3L [2–3]`):** Won possession (`50.7%`), kicks (`79.3 vs 79.1`), and territory (`+19.69`), winning `2–1` as Blue in a razor-close 1-goal loss.

### Cycle 5 — Pre-MD6 (`v8` → `v9b`, vs #4 `RealSpecialismo`)
- **Scouted:** `RealSpecialismo` (`13 GF / 10 GA`) played pragmatic Mourinho counter-punching (`80.4` kicks/half, `+20.9 avgBallX`).
- **Changes Shipped (`v9b`):** Left `v8` core untouched; tightened late-game scoreline triggers (`protect_lead` `tick > 5400 → 5200`, `chase_late` `tick > 6000 → 4800`).
- **Validation (`0/2` searches, `40/40` halves):** Tied `v8` `2W–16D–2L [2–2]` in self-play and drew `SpecialOneFC` `2W–16D–2L [3–3]` (`3–1` Blue, `0` faults).
- **Next-MD Impact (MD6 vs `RealSpecialismo`: `1W–8D–1L [1–2]`):** Kept **`19/20` clean sheets** (only conceding in a single half, `seed 6310` `0–2`) and won `1–0` as Blue.

### Cycle 6 — Pre-MD7 (Kept `v9b` Unchanged, vs #5 `KaiserSweepFC`)
- **Scouted:** `KaiserSweepFC` (`15 GF / 13 GA`, fresh off `5–1` vs `RicochetArenaFC`) ran a high-line Sweeper-Keeper system (`79.0` kicks/half, `+47.9 avgBallX`).
- **Validation (`0/2` searches, `20/40` halves):** Verified `v9b` vs `BavariaSweeperFC` (`team_06`) → **`3W–15D–2L [3–2]` (+1 GD, `3–1` Red, `0` faults)** → kept `v9b` unchanged.
- **Next-MD Impact (MD7 vs `KaiserSweepFC`: `1W–8D–1L [1–1]`):** Kept **`19/20` clean sheets**, out-kicked them (`77.15 vs 75.90`), and played Decision Day spoiler to knock `KaiserSweepFC` out of the Top 4.

---

## 5. What Strategies Worked (and Why)

1. **Disciplined *Restverteidigung* (`Fixo x <= 115` + Angle-Bisector GK `<= 52/78`):**
   - Once `v7` tightened `Fixo` to `x <= 115` and `we_have_control` to `+2`, our defense became championship-grade: **`19/20` clean sheets** vs `Atletico CortoMuso`, **`20/20`** vs #1 `HalfSpaceCityFC`, **`19/20`** vs #2 `RealSpecialismo`, and **`19/20`** vs #5 `KaiserSweepFC` (`89.3%` clean-sheet rate overall).
2. **Pre-MD2 `v7` Tempo & Anti-Hesitation Fix:**
   - Eliminating final-third `want_dribble` stalls immediately lifted our kick volume from a league-worst `70.1/half` (MD1) to `77.1–79.3/half` across MD2–MD7 and raised our possession by `+5%`.
3. **Strict Self-Play Gatekeeping (Rejecting `v9` Before MD4):**
   - Refusing to ship `v9` after its `0–2` self-play loss against `v8` directly preserved the exact fast-transition build (`v8`) that shut out undefeated #1 `HalfSpaceCityFC` **`4–0`** the very next round.
4. **Per-Intercept Open-Corner One-Timers (`fast_open_goal_y`) & Anti-Sweeper-Keeper Triggers:**
   - Computing the Ala's shot corner from its *actual* intercept point `(ix, iy)` instead of `(bx, by)` paired with `opp_gk_off_line` punishment generated clean wins against `HalfSpaceCityFC` (`4–0`), `Albion Bait FC` (`4–1`), and `BavariaSweeperFC` (`3–2`), all with **0 IPC faults** across 140 tournament halves (`3,800–7,500 ticks/sec`).

---

## 6. What Strategies Led to Unfavorable Results (and Why) + Lessons for `tournament_v3`

### Why We Finished 8th (`6 pts`, `12 GF / 16 GA`) Despite Top-3 Defense vs. Top-5 Teams
1. **League-Lowest Scoring Output (`12 GF` in 140 Halves = `0.086 GF/half`, vs. `19–22 GF` for Playoff Teams):**
   - In a 10-match series format where `65–80%` of matches end `0–0`, our `0.114 GA/half` defense was strong enough for the Top 4 — **if** we had scored `17–20` goals instead of `12`. Across `MD1, MD2, MD6, MD7` (80 halves), we scored just **4 total goals (`1` per matchday)**, turning winnable defensive masterclasses (`19/20` clean sheets in MD2, MD6, MD7) into `1–1` / `1–2` draws instead of `3–1` wins!
   - *Root Cause:* Our `evaluate_best_shot` + `gk_dist > gk_reach` gate still left too many `bx = 340..440` half-chances un-shot when `box_poachers == 0`, and our single-dribbler `best_prim` model struggled to generate multi-touch horizontal GK displacements against organized 2-2 boxes without sacrificing `Fixo` support.
2. **Red-Side Kickoff & Attacking Deficit (`5 GF / 8 GA` as Red vs. `7 GF / 8 GA` as Blue):**
   - Our kickoff routine (`aim_x = pitch_hw * 0.62, aim_y = ±115`) launched the ball forward into the opponent's midfield blockers on Red kickoffs rather than playing a controlled **first-touch layoff to our supporting half-space Ala or Fixo**, ceding early possession and territory.
3. **MD1 Pre-Season Over-Filtering & MD3 Deep-Pin Vulnerability (`9` of `16` GA):**
   - Entering MD1 with `want_dribble` active up to `bx = 430` cost us a `1–4` opening loss despite `+70.85` `avgBallX`. Then in MD3 vs `RicochetArenaFC`, we lacked a **controlled lateral wall-bounce relief clear** out of our own box under sustained board pressure (`-68.79 avgBallX`, `2–5` loss).

### Concrete Lessons for `tournament_v3`
1. **Upgrade Offense from `0.09 GF/half` to `0.20+ GF/half` Without Loosening `Fixo`:**
   - Add a true **2-step give-and-go (`pared`) state machine** in `MatchMemory`: when Primary passes to `ala_overload`, Primary immediately bursts diagonally into the box (becoming the 3rd-man finisher!) instead of staying static as the ball-carrier.
   - Add **deliberate near-post dribble-drag → far-post square cutback**: when carrying unpressured inside `bx = 420..560, |by| = 40..130`, drive slightly wider to pull `opp_gk` past `|gk_y| > 45`, then fire an instant velocity-compensated square ball to `ala_crasher`.
2. **Controlled Kickoff Set-Piece (Fix Red-Side Deficit):**
   - Replace the hopeful forward kickoff blast with a crisp **angled back/side layoff** to a pre-positioned half-space runner who immediately switches wide or drives into a 3v2, converting Red kickoff possession into high-xG attacks.
3. **Board-Pressure Escape Protocol:**
   - When pinned deep (`bx < -420`) against high-tempo arena/carom presses, prioritize **angled sidewall bank-clears** into the weak-side highway (`ala_crasher`) over central clearances that rebound straight back into the opponent's midfield.
4. **Never Ship a `want_dribble` Cutoff Above `bx = 360`:**
   - Pre-season testing must explicitly track **kicks/half (`>= 76`)** alongside `GF/GA` so low-tempo possession traps like MD1 (`70.1` kicks/half) are caught before Matchday 1.
