# Coaching Postmortem — `team_07` (`RicochetArenaFC`)

**Tournament:** HaxBall `tournament_v2` (8-Team Pure-Heuristic 5v5 Round-Robin Championship, `huge` stadium, 10 × 2-half matches per Matchday)  
**Final Finish:** **Seed #7** (`7 pts` · `2W–1D–4L` in fixtures · `11W–41D–18L` across 70 full matches / 140 halves · **`19 GF / 25 GA`** · `-6 GD`)  
**Bot File:** [`bots/tournament_v2/team_07/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_07/bot.py) (Pure Python 3 stdlib, final build `v8_restdef`)  
**Protocol Reliability:** **0 IPC faults** across all 140 tournament halves (and 0 faults across all sequential pre-season and between-round validation runs; `6,586 steps/sec` isolated Python throughput, up to `6,953 ticks/sec` batched IPC).

---

## 1. Tournament Result & Group Stage Telemetry Summary

### Final Group Stage Standings Context
`RicochetArenaFC` finished **Seed #7** on `7 pts` (tied with Seed #6 `IberiaPaloFS` on points, behind on GD `-6` vs `-3`), while **tying for #3 in league scoring (`19 GF`)** — matching #1 seed `HalfSpaceCityFC` (`19 GF`) and outscoring #3 `Atletico CortoMuso` (`16 GF`), #5 `KaiserSweepFC` (`16 GF`), #6 `IberiaPaloFS` (`15 GF`), and #8 `BayerRheingold05` (`12 GF`). However, a league-worst **`25 GA`** (including `16 GA` in MD1–MD4 before our `v8_restdef` patch) kept us 3 points short of the Top-4 playoffs (`10 pts`).

### Matchday-by-Matchday Telemetry (`team_07` — 70 Matches / 140 Halves)

*(Canonical `avgBallX` is oriented in `RicochetArenaFC`'s attacking direction: positive = opponent half, negative = own half.)*

| MD | Opponent | Fixture Result | Series (W–D–L) | Goals (GF–GA) | Red / Blue Split | Poss. (%) | Kicks/Half (Us vs Opp) | Canonical `avgBallX` | Faults | Build Shipped |
| :-: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **MD1** | `team_02` **Atletico CortoMuso** (#3) | LOSS | `2W–4D–4L` | `2–4` | `R 2–2 / B 0–2` | `51.08%` | `78.70 vs 76.80` | `+11.06` | `0` | `v6` |
| **MD2** | `team_01` **HalfSpaceCityFC** (#1) | LOSS | `1W–7D–2L` | `2–3` | `R 1–1 / B 1–2` | `50.19%` | `77.35 vs 79.95` | `+8.36` | `0` | `v6` |
| **MD3** | `team_05` **BayerRheingold05** (#8) | **WIN** | `3W–6D–1L` | **`5–2`** | `R 3–1 / B 2–1` | `51.33%` | `78.00 vs 77.75` | **`+68.79`** | `0` | `v6` |
| **MD4** | `team_03` **AlbionBlitz FC** (#4) | LOSS | `0W–7D–3L` | `4–7` | `R 3–5 / B 1–2` | `51.94%` | `77.85 vs 80.80` | `+37.59` | `0` | `v7_fixo` |
| **MD5** | `team_08` **RealSpecialismo** (#2) | **DRAW** | `2W–6D–2L` | `3–3` | `R 2–2 / B 1–1` | `49.78%` | `76.55 vs 80.40` | `-20.85` | `0` | `v8_restdef` |
| **MD6** | `team_06` **KaiserSweepFC** (#5) | LOSS | `1W–4D–5L` | `1–5` | `R 0–3 / B 1–2` | `48.92%` | `82.00 vs 78.95` | `-47.87` | `0` | `v8_restdef` |
| **MD7** | `team_04` **IberiaPaloFS** (#6) | **WIN** | `2W–7D–1L` | **`2–1`** | `R 1–0 / B 1–1` | `48.85%` | `77.40 vs 74.85` | **`+54.93`** | `0` | `v8_restdef` |
| **TOT** | **7 Opponents (140 Halves)** | **2W–1D–4L (7 pts)** | **`11W–41D–18L`** | **`19–25 (-6)`** | **`R 12–14 / B 7–11`** | **`50.30%`** | **`78.26 vs 78.50`** | **`+16.00`** | **`0`** | `v6` → `v8` |

**Key Telemetry Headline:** `RicochetArenaFC` won **possession (`50.30%` avg)** and **territorial field tilt (`+16.00` avg `avgBallX`, positive in 5 of 7 Matchdays)** while tying for **#3 in goals scored (`19 GF`)** — completely solving `tournament_v1` `DasherboardDynamo`'s sterile-possession trap (`-46.3` `avgBallX`, `0–4` vs `AtleticoCholismo`). Our undoing was defensive conversion against us: despite dominating territory in MD1, MD2, and MD4 (`+11.06`, `+8.36`, `+37.59`), we conceded `14` goals across those three fixtures alone (`0–3` record).

### Pre-Season & Between-Round Budget Usage (Honest Audit)
- **Pre-Season:** `6 / 20` web searches, `262 / 400` simulated halves (`v1` → `v6` self-play + `tournament_v1` Final Four & `DasherboardDynamo` boss sparring).
- **Between-Round (6 windows, Pre-MD2 through Pre-MD7):** `0 / 2` web searches per window (spatial `stateB64` replay decoding provided exact frame-level ground truth), `40 / 40` simulated halves per window (`240` total between-round validation halves, strictly gated on `--jitter 15`).

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`RicochetArenaFC` ([bot.py](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_07/bot.py)) was engineered as an **Indoor Arena Bank-Shot & Pinball Carom Specialist** blending **MASL dasherboard geometry**, **box-lacrosse dual-post crease poaching**, and **5v5 Futsal 1-2-1 Diamond rest defense**:

1. **Exact `0.5`-Restitution Arena Carom Geometry:**
   - **Sideline Dasherboard Bank-Passes (`compute_sideline_bank_point` / `find_sideline_bank_pass`):** Solves the exact restitution-corrected bounce coordinate `x_bounce = bx + (tx - bx) * d_in / (d_in + 2.0 * d_out)` to bend passes around pressing traps when direct lanes are clogged (`blk >= 0.48`, `dist < 510`).
   - **End-Wall Backboard Corner Caroms (`compute_endwall_carom_point`):** From deep wings/attacking corners (`bx > pitch_hw - 220`, `|by| > goal_hh - 5`), caroms passes and blind slot feeds off the solid end-wall backboard (`|y_bounce| > goal_hh + br + 5`) around near-post blockers straight into the crease.
   - **Wide Sideline Bank-Shot Scanner (`select_best_shot_target`):** Scans 5 direct goalmouth rays (modeling opponent GK velocity, lateral reach, mid-displacement wrong-footing, and far-post rebound setups) and falls back to a 1-bounce sideline bank-shot when wide (`bx > 350`, `|by| > 145`) and direct lanes are blocked.
2. **Carry-to-Rocket & Dual-Post Rebound Poaching:**
   - **Carry-to-Rocket Filter (`gk_saves_easily`):** Refuses saveable unpressured mid-range shots (`bx < 470`, `v_mag < 6.1`, `opp_close > 65`), carrying deeper to build velocity-stacked rockets (`v_mag >= 6.1`) or force lateral GK-displacing **cross-box tap-ins** (`+3.6`, plus `+1.6` against rushing sweeper-keepers `< pitch_hw - 98`).
   - **Dual-Post Rebound Crash (`attack_shot_live` + `rebound_setup`):** When a live shot is in flight, the weak-side *Ala* crashes the back pipe (`pitch_hw - 105, ±52`) with exact intercept-velocity one-timer alignment (`w_ivx, w_ivy`), while the ball-side *Ala* crashes the GK spill zone (`pitch_hw - 148, ±34`) and holds the penalty-spot cutback pocket (`bx - 55, ±105`).
   - **Dynamic Kick-Urgency Scaling + Scrum Pop-Out:** Scales kick alignment (`cos_align`) smoothly under tight pressure (`opp_close < 64` → `0.78–0.80`) and pops dead board scrums (`opp_close < 42, bspeed < 0.72`).
3. **Vertical Defensive-Third Relief Valve (Anti-Trap Breakout):**
   - Inside `bx < -165`, strictly forbids backward recycling (`dx_p >= 55`) and awards heavy bonuses for **weak-side diagonal switches** (`+1.65`) and **MASL sideline board breakout passes** (`+1.25`), falling back to open-channel diagonal clears.
4. **Dynamic 1-2-1 Diamond Rest Defense & Scoreline/Clock Management:**
   - **Portero (GK):** Sticky role (`-165` hysteresis), `60`-tick wall-bounce trajectory solver (`TRAJ_TICKS = 60`), goal-line-first shot interception, and ellipse-depth angle-bisector positioning (`gk_angle_bisector_pos`).
   - **Fixo (`Restverteidigung`):** Anchors centrally with `fixo_off_cap` (`135` → `90` in `v8_restdef`), 6-yard shot-threat rebound drop, anti-board slot guard (`bx < -275, |by| > 170`), anti-corner guard (`v7_fixo`), opponent lurker-shadowing in possession, and deep transition drop (`v8_restdef`).
   - **Scoreline/Clock Adaptation:** Tightens `Fixo` (`65`) and GK depth (`-4`) when protecting a lead after `tick > 6800`; unlocks `Fixo` (`155`) only when trailing after `tick > 8400`.

---

## 3. Research & Web Search Sources

We used **6 / 20** pre-season `search_web` calls (and `0` additional searches in between-round windows, relying on exact `stateB64` replay telemetry):

| # | Search Query | Key Sources & Concepts Used | Direct Implementation in `bot.py` |
| :-: | :--- | :--- | :--- |
| 1 | `MASL indoor arena soccer board play corner bank pass cutback wall rebound tactics` | *Empire Strykers*, *Cleveland Samba*, MASL coaching breakdowns — treating boards as an extra teammate, solo wall-passes, corner parabolic caroms, and deep cutbacks | `compute_sideline_bank_point`, `compute_endwall_carom_point`, corner cutback/carom fallback |
| 2 | `box lacrosse indoor hockey off-ball screens picks crease dual post rebound poaching tactics` | *LaxLibrary*, *LaxPlaybook*, *LacrosseDrive* — dual-post crease setup (back-pipe + spill-zone), reading goalie pad-save rebounds, sealing central defenders | `attack_shot_live` dual-post crash (`pitch_hw - 105` & `-148`), `rebound_setup` far-post shot-for-rebound |
| 3 | `indoor arena soccer futsal compact transition defense rest defense against counter attacks boards` | *SkillsFC*, *5-a-side.com*, *FutsalTA* — Fixo balance axis, collapsing centrally on turnovers, using boards as an extra defender via touchline traps | `trap_active` dasherboard double-team, Fixo counter-prevention cap, `v8_restdef` transition drop |
| 4 | `futsal indoor soccer breaking compact low block goalkeeper lateral displacement shot for rebound tactics` | *FIFA Training Centre*, *SkillsFC*, *Soccer Indiana* — shooting mid-displacement while GK slides laterally, blind-side *segundo palo* crash, spill-zone rebounds | `wrong_foot` GK momentum bonus in `select_best_shot_target`, `cross_box_tapin`, exact intercept-velocity *Ala* one-timers |
| 5 | `MASL indoor soccer breakout wall clear relief valve against high press touchline trap tactics` | *Baltimore Blast*, MASL breakout breakdowns — angled wall-clear relief valve around pinching pressers and weak-side third-man switches | `in_def_relief_zone` (`bx < -165`) weak-side switch (`+1.65`) + board relief breakout (`+1.25`) |
| 6 | `futsal indoor soccer kickoff set play routines and late game scoreline management tactics` | *FIFA Training Centre*, *FutsalMarin*, *FutsalSquad* — coordinated wing kickoff bursts, killing tempo / compacting block when leading late, pushing extra attacker when trailing late | Symmetric opponent-aware kickoff set-play, `protect_lead` (`tick > 6800`) and `chase_late` (`tick > 8400`) modes |

---

## 4. Matchday-by-Matchday Scouting Adjustments & Measured Impact

Every between-matchday window decoded `stateB64` keyframes directly from `replays/tournament_v2/` to inspect exact ball, GK, and Fixo coordinates on every goal scored and conceded, then strictly gated every candidate patch on `40` sequential `--jitter 15` halves (`0` faults required):

| Cycle | Opponent Scouted | Key Spatial Scouting Finding | Candidate Patch Tested | 40-Half Gate Result (`--jitter 15`) | Decision | Next-MD Outcome |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| **Pre-MD2** | `HalfSpaceCityFC` (`team_01`) | Own MD1 (`2–4` vs CortoMuso): won poss (`51.1%`) & `avgX` (`+11.1`), but GK retreated to `-732` on carries & Fixo chased corners. `HalfSpaceCityFC` conceded 2/2 goals via wide-to-slot feeds. | `v7`: board-to-slot `+2.2`, narrower Ala cut, delayed GK retreat (`bvx < -3.2`), Fixo anti-corner guard | Self-play vs `v6` (10h): **LOST `2W–4D–4L [3–6]`**; Bosses (30h): `4–1` Cholismo, `2–1` Bavaria, `0–1` Velasco | **REVERTED (`v6`)** | MD2: `1W–7D–2L [2–3]` vs #1 `HalfSpaceCityFC` (`+8.4 avgX`) |
| **Pre-MD3** | `BayerRheingold05` (`team_05`) | Own MD2: 2nd straight MD with Fixo pulled into deep corner (`Bfx = 703, 249` on `M3 H2`). `BayerRheingold05` pushed high (`+70.8` / `+44.0 avgX`) and conceded 4/5 goals to corner cutbacks/slot feeds. | `v7_clean`: Fixo anti-corner guard + board-to-slot `+2.2` + narrower Ala (`34..70`), GK untouched | Self-play vs `v6` (20h): **LOST `0W–16D–4L [0–4]`**; Bosses (20h): `1–1` Cholismo, `1–0` Werkself | **REVERTED (`v6`)** | **MD3: WON `3W–6D–1L [5–2]`** vs `BayerRheingold05` (`+68.8 avgX`)! |
| **Pre-MD4** | `AlbionBlitz FC` (`team_03`) | Own MD3: 3rd straight MD conceding a corner cutback (`M4 H1`) when Fixo chased into corner (`Rfx = -692, 147`). `AlbionBlitz FC` attacked fast into corners & conceded 6/8 goals to cutbacks. | `v7_fixo`: **isolated 1-line Fixo anti-corner guard** (`not (bx < -390 and abs(by) > 155)`) | Self-play vs `v6` (20h): **WON `4W–13D–3L [4–3]`**; `3–1` vs Albion Bait, `1–2` vs Cholismo | **SHIPPED (`v7_fixo`)** | MD4: `0W–7D–3L [4–7]` vs `AlbionBlitz FC` (`+37.6 avgX`, 4 GF) |
| **Pre-MD5** | `RealSpecialismo` (`team_08`) | Own MD4: on **5 of 7 GA**, our Fixo was caught **60–110px behind the ball** on fast counters (`fixo_off_cap = 135` vs league's #1 defenses at `65–90`, plus no transition drop for `bx >= -335`). | `v8_restdef`: `fixo_off_cap: 135 → 90` (`65` lead) + explicit Fixo **Transition Drop** (`bx*0.62 - 285` when `not we_have_control`) | Self-play vs `v7_fixo` (20h): **`1W–18D–1L [2–2]` (`0.10 GA/h`)**; `2–1` vs Albion Bait, `1–3` vs Cholismo | **SHIPPED (`v8_restdef`)** | **MD5: DREW `2W–6D–2L [3–3]`** vs #2 `RealSpecialismo` (cut GA from 7 → 3, 0 cutback GA!) |
| **Pre-MD6** | `KaiserSweepFC` (`team_06`) | `KaiserSweepFC`'s sweeper-keeper (`max = 214px`, `>100px = 3.4%`) conceded 4/4 MD4–5 goals at depth `57–95px`. | `v9_sweeper`: lowered `opp_gk_off_line` (`hw-108 → hw-88`) & tap-in bonus (`hw-98 → hw-82`) | Self-play vs `v8` (20h): **LOST `2W–15D–3L [2–3]`**; vs Bavaria (20h): `2–3` | **REVERTED (`v8_restdef`)** | MD6: `1W–4D–5L [1–5]` vs `KaiserSweepFC` (`-47.9 avgX`) |
| **Pre-MD7** | `IberiaPaloFS` (`team_04`) | `IberiaPaloFS` upset CortoMuso `5–1` with Fixo high (`139–145`) and 5/5 *segundo palo* slot finishes. | `v9_balanced`: raised `fixo_off_cap` (`90 → 115`) to boost midfield support while keeping transition drop | Self-play vs `v8` (20h): **LOST `1W–15D–4L [1–4]`**; vs Velasco (20h): `5–7` | **REVERTED (`v8_restdef`)** | **MD7: WON `2W–7D–1L [2–1]`** vs `IberiaPaloFS` (`+54.9 avgX`, only 1 GA!) |

**Measured Patch Impact Summary:**
- Our **4 strict rejections** (`Pre-MD2`, `Pre-MD3`, `Pre-MD6`, `Pre-MD7`) prevented clear self-play regressions (most notably rejecting `v7_clean` before our `5–2` MD3 blowout and rejecting `v9_balanced` before our `2–1` MD7 victory).
- Our **2 shipped defensive patches** (`v7_fixo` + `v8_restdef`) eliminated our corner-cutback Fixo leak (`0` corner-cutback goals conceded in MD5 and MD7) and held #2 `RealSpecialismo` to `3–3` and #6 `IberiaPaloFS` (who had just scored 5 on `Atletico CortoMuso`) to **`1` goal across 20 halves (`2–1` win)**.

---

## 5. What Strategies Worked (and Why)

1. **Solving `v1`'s Sterile-Possession Trap — Top-3 League Offense (`19 GF`, `+16.00 avgBallX`):**
   - In `tournament_v1`, indoor-arena specialist `DasherboardDynamo` averaged `-46.3` `avgBallX` and scored `0–4` against `AtleticoCholismo`. By combining our **Defensive-Third Vertical Relief Valve** (`bx < -165` weak-side switches + board breakouts) with **Carry-to-Rocket finishing**, **exact `0.5`-restitution dasherboard/end-wall caroms**, and **dual-post rebound poaching**, `RicochetArenaFC` posted `+16.00` mean `avgBallX`, `50.30%` possession, and **`19 GF`** (tied-#3 in the league, matching #1 seed `HalfSpaceCityFC`!).
   - In pre-season sparring, our architecture beat `tournament_v1` Champion `AtleticoCholismo` across multiple test sets (`9–0` at `jitter=0`, `7–2` and `4–1` at `jitter=12`), Runner-Up `BavariaSweeperFC` (`3–0`), Semifinalist `BayerWerkself13` (`2–1`), and `DasherboardDynamo` (`4–1`).
2. **Zero-Fault, High-Throughput Engineering (`0` Faults in 140 Tournament Halves):**
   - Optimizing `compute_tti` with step-4 coarse scan + 1-tick exact refinement boosted isolated Python speed from `2,793` → **`6,586 steps/sec`** (and batched IPC up to **`6,953 ticks/sec`**), producing **0 protocol faults** across all 140 Group Stage halves and all 240 between-round validation halves.
3. **Full `stateB64` Spatial Replay Decoding + Disciplined Self-Play Gatekeeping:**
   - Decoding the exact 21-byte player stride from `stateB64` keyframes let us diagnose exact spatial failures (Fixo corner abandonment in MD1–MD3, Fixo counter-attack lag in MD4) instead of guessing from box scores. And enforcing a strict 20-half `--jitter 15` self-play GD gate saved us from shipping four regressions.

---

## 6. What Strategies Led to Unfavorable Results (and Why) + Lessons for `tournament_v3`

### Root Causes of Finishing Seed #7 (`19 GF / 25 GA`)
1. **High Pre-Season `fixo_off_cap = 135` & Missing Transition Drop Cost Us MD1–MD4 (`16 GA` in 4 Matchdays):**
   - While our `v6` build crushed `tournament_v1` bots in pre-season, the `tournament_v2` field was dramatically faster and more vertical in transition (`AlbionBlitz FC` `22 GF`, `RealSpecialismo` `20 GF`, `HalfSpaceCityFC` `19 GF`). Because `v6` let our Fixo push up to `x = 135` (vs `65–90` for the league's #1 defenses) and lacked an immediate deep transition drop (`bx * 0.62 - 285`) until MD5, we conceded **`16 GA` in MD1–MD4** despite winning possession and territory in every single one of those four fixtures (`+11.1`, `+8.4`, `+68.8`, `+37.6`). By the time `v8_restdef` tightened our Fixo in MD5, we were already `1–0–3`.
2. **GK Over-Retreat to Goal Line (`-732`) on Moderate-Speed Slot Carries:**
   - Across MD1 (`M4 H1`, `M8 H2`), MD4 (`M3 H1`), MD5 (`M7 H1`, `M9 H1`), and MD6 (`M1 H1`, `M3 H2`, `M7 H2`), our Portero retreated all the way to `x = -732` (`18px` off the goal line) whenever `bvx < -1.8`, even on controlled dribbles from `bx = -450..-600`. Sitting `18px` off the line surrenders the shooting triangle to close-range slot finishers. (Our Pre-MD2 attempt to fix this bundled 4 changes at once and failed self-play; we never isolated a smooth, distance-scaled GK depth curve.)
3. **MD6 Tactical Mismatch vs Aggressive Sweeper-Keeper (`1–5`, `-47.87 avgBallX` vs `KaiserSweepFC`):**
   - Once `v8_restdef` pulled our Fixo back to `90.0` in MD5, `KaiserSweepFC`'s high sweeper-keeper (`max = 214px`) pushed our line backward (`avgX = -47.87`, our worst territorial half of the tournament) and forced our kick volume to spike to `82.0 k/h` (hurried clearances).
4. **Red vs. Blue Conversion Gap (`12 GF / 14 GA` as Red vs `7 GF / 11 GA` as Blue):**
   - Even with canonical coordinate mirroring, we scored `12` goals as Red vs only `7` as Blue across 70 matched pairs — pointing to subtle asymmetric behavior in kickoff diagonal selection (`match_id % 2`) and tie-breaking when players have equal `y`.

### Actionable Lessons for `tournament_v3`
1. **Start Pre-Season With Championship-Grade Rest Defense (`fixo_off_cap <= 90` + Immediate Transition Drop + Anti-Corner Slot Guard):** Never wait until MD5 to harden transition defense; benchmark pre-season builds against ultra-vertical counter-attacking sparring bots (`AlbionBlitz` / `RealSpecialismo` archetypes) in addition to `v1` low blocks.
2. **Upgrade GK Angle-Cutting From Binary Retreat (`bvx < -1.8`) to Velocity- & Distance-Scaled Depth:** Only drop to the goal line on genuine high-velocity shots (`bvx < -3.4` or `shot_threat`), while stepping out to `34–48px` on close-range slot carries (`bx < -420, bvx > -2.5`) to cut down the 1v1 shooting angle — and isolate-test the GK curve in 40-half self-play before shipping.
3. **Pair Tight Rest Defense With a Controlled Dribble-Carry Relief Mode:** When `fixo_off_cap = 90` widens the gap to the front 3 against high-pressing sweeper-keepers (`KaiserSweepFC`), add a short body-shield carry / 1-2 wall-pass outlet to our *Alas* so we don't spike to `82 k/h` in hurried clearances.
4. **Isolate Single-Variable Patches in Between-Round Windows:** Our biggest between-round wins (`v7_fixo`, `v8_restdef`) came from testing **1–2 clean, isolated variables** at a time, whereas bundled 4-change patches (`Pre-MD2 v7`, `Pre-MD3 v7_clean`) masked which individual lever helped vs. hurt.
5. **Audit Paired-Seed Red/Blue Symmetry Early:** Eliminate any `match_id % 2` or `<`/`<=` slot tie-break asymmetries during pre-season so Red and Blue conversion rates match identically.
