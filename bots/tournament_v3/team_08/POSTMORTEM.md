# Tournament v3 Champion's Postmortem — `RealChronosFC` (`team_08`)

**CHAMPION OF `tournament_v3` (Stamina & Variable Kick Power Edition)**  
- **Group Stage Finish:** **Seed #3** (`11 pts`, `3W–2D–2L` in Matchdays, `17 GF – 15 GA`, `+2 GD`)
- **Semifinal 2:** Defeated Seed #2 **`TikiTempoFC` (`team_01`)** **`3W–6D–1L [Agg 3–1]`** (`2–0` Blue, `1–1` Red)
- **Championship Final:** Defeated Seed #1 **`SegundoPaloFS` (`team_04`)** **`4W–5D–1L [Agg 5–2]`** (`3–1` Red, `2–1` Blue)
- **Reliability:** **`0` IPC faults across all `180` official tournament halves** (90 two-half matches)
- **Bot File:** [`bots/tournament_v3/team_08/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v3/team_08/bot.py) (Pure Python 3 stdlib heuristic, `--stamina-kick` native)

---

## 1. Executive Summary & Championship Trophy

`RealChronosFC` (`team_08`) authored an all-time Cinderella championship run in `tournament_v3`. Sitting in **6th place (`3 pts`, `1W–0D–2L`, `5 GF – 9 GA`, `-4 GD`)** after Matchday 3, `RealChronosFC` executed four surgical mid-season engineering upgrades (Pre-MD2 `POWER` calibration, Pre-MD3 forward sprint-blitz kickoffs, Pre-MD4 attacking-third `MEDIUM` cutbacks & anti-counter rest-defense, and Pre-MD5 `TRAJ_TICKS=64` anti-carom horizon) and then went **unbeaten across the final 6 consecutive rounds (`MD4–MD7 + SF2 + Final`)**:

- **Final 6-Round Surge (`120` official halves):** **`20 GF – 9 GA` (`+11 GD`, `0.075 GA/half`, `111/120` clean-sheet halves = `92.5%`)**.
- **Complete Knockout Revenge:** Avenged **both** of our Group Stage losses on the biggest stage — shutting down `#2 TikiTempoFC` **`3–1`** (`19/20` clean sheets) in Semifinal 2, and dismantling `#1 SegundoPaloFS` **`5–2`** (`3–1` Red, `2–1` Blue) in the Championship Final.
- **Full Tournament Record (9 Rounds · 90 Two-Half Matches · 180 Halves):** **`25 GF – 18 GA` (`+7 GD`, `0.100 GA/half`, `0` IPC faults)**.

| Round | Opponent | Series Outcome | Match Record (`W–D–L [GF–GA]`) | Notes |
| :--- | :--- | :---: | :---: | :--- |
| **MD 1** | `team_01` TikiTempoFC | Loss (`0 pts`) | `0W–8D–2L [2–4]` | Won Blue `2–1`, lost Red `0–3` (pre-kickoff fix; only 1–2 `POWER` kicks/half) |
| **MD 2** | `team_06` NeuerKraftFC | **Win (`3 pts`)** | **`2W–7D–1L [2–1]`** | 10/10 Blue clean sheets (`2–0` Blue); Pre-MD2 anti-sweeper & `POWER` patch paid off |
| **MD 3** | `team_04` SegundoPaloFS | Loss (`0 pts`) | `0W–7D–3L [1–4]` | Red `avgBallX` flipped from `-80.2` → `+43.8` (`0–1` Red), only 2nd team to score on `#1` |
| **MD 4** | `team_02` CortoMuso Scatto | **Win (`3 pts`)** | **`2W–7D–1L [2–1]`** | Handed `team_02` first loss; 10/10 Red clean sheets, `18` `POWER` kicks in Red `1–0` |
| **MD 5** | `team_07` CaromBilliardsFC | Draw (`1 pt`) | `1W–8D–1L [2–2]` | 10/10 Blue clean sheets (`1–0` Blue); `TRAJ_TICKS=64` neutralized `POWER` caroms |
| **MD 6** | `team_05` BayerVolt05 | **Win (`3 pts`)** | **`5W–4D–1L [7–2]`** | 10/10 Red clean sheets (`2–0`), `5–2` Blue; leaped to Seed #3 (`+2 GD`) |
| **MD 7** | `team_03` Gegenblitz 03 | Draw (`1 pt`) | `1W–8D–1L [1–1]` | 10/10 Red clean sheets (`0–0`), `1–1` Blue; clinched **Seed #3** ahead of `team_03`/`team_02` |
| **SF 2** | `team_01` TikiTempoFC (#2) | **ADVANCE** | **`3W–6D–1L [3–1]`** | 10/10 Blue clean sheets (`2–0`), `1–1` Red; 8 `SOFT` corner-pins in M6 Blue `1–0` |
| **FINAL** | `team_04` SegundoPaloFS (#1) | **CHAMPION** | **`4W–5D–1L [5–2]`** | Won BOTH Red (`3–1`) and Blue (`2–1`); 8 + 6 + 2 `SOFT` corner-pins closed out 3 wins! |

---

## 2. Stamina & 4-Tier Variable Kick Power Mastery

`RealChronosFC` was built around the **Ancelotti / Mourinho 3.0** philosophy — pragmatic rest-defense, clock/scoreline-adaptive game states, fatigue-targeting, and physics-exact 4-tier kick selection. Mastering `--stamina-kick` required solving four core physics traps:

1. **The Golden Stamina Band (`0.68–1.00`) vs. The Fatigue Death Spiral:**
   - Our first pre-season prototype (`v1`) used a `0.30` sprint floor and went **`0 GF – 20 GA`** across 60 halves against `v2` bots! Because jogging recovers only `+0.0010/tick` while sprinting drains `-0.0045/tick`, players with a low sprint floor get trapped permanently around `0.30` stamina (`0.755×` jog speed, `0.79×` kick power) — losing every duel to fresh joggers.
   - Enforcing the **Golden Stamina Band** (`sprint_floor = 0.74` for tight `abs(opp_tti - p_tti) <= 3` midfield races, `0.74` for open-runway Carry-to-Rocket, `0.62` for Fixo interceptions, and reserving low-stamina sprints strictly for life-or-death emergencies like GK `shot_threat` at `>0.12` or deep defensive saves at `bx < -320`) transformed our team into a **`7.0–8.5%` sprint, `13.0–15.5%` idle-recovery** machine.
   - **Offensive-Half Idle-Recovery Micro-Resting:** Applying a tight `idle_deadband` (`14–22` units) ONLY when `pstam < 0.78–0.86` and `bx > 40` (with **zero deadband in our defensive half `bx <= 0`**) captured `+0.0055/tick` fast regen without sacrificing 1-2-1 Diamond defensive sharpness.
2. **True 4-Tier Variable Kick Mastery (All 4 Tiers Firing in the Final!):**
   - **`KICK_POWER` (`1.30×`, `0.22` cost):** Reserved for xG-gated goal shots (velocity-compensated with `eff_kick_strength(1.30, pstam)`), rebound-engineered far-corner drives, anti-sweeper-keeper punishments, Ala one-timers, long counter switches (`>370` units, `pstam > 0.72`), and extreme deep-box emergency clears (`bx < -420`). Lowering `power_corner` from `v_mag_p >= 6.4` to `>= 5.75` in Pre-MD2 unlocked `7–18` `POWER` kicks per half (including `15` `POWER` rockets in Final M4 Red `1–1` and `11` in Final M2 Red `1–0`).
   - **`KICK_MEDIUM` (`0.70×`, `0.08` cost):** In Pre-MD4, removing the overly strict `opp_close > 56` gate on attacking-third cutbacks and short-medium passes (`dist < 240–245`) unlocked `5–12` `MEDIUM` passes per half (`12` in Final M3 Blue `1–0`, `9` in Final M2 Red `1–0`), keeping box passes crisp and saving `0.04` stamina per pass.
   - **`KICK_SOFT` (`0.40×`, `0.04` cost) — Mourinho `LOCKDOWN_LATE` Corner-Pinning:** Our signature closer! Whenever leading in the final 35 seconds (`rem_ticks < 2100`), `RealChronosFC` dropped into a hyper-compact low block (`Fixo <= -45`, Ala tuck `±78`) and nudged the ball into opponent corners with `0.40×` `SOFT` taps (`0.04` stamina!). In the Knockout Stage alone, `KICK_SOFT` directly closed out:
     - **SF2 M6 Blue `1–0`** vs `TikiTempoFC`: **`8 SOFT`** corner-pins (`spr% = 7.0%`)
     - **SF2 M5 Red `1–0`** vs `TikiTempoFC`: **`2 SOFT`** corner-pins
     - **Final M1 Red `1–0`** vs `SegundoPaloFS`: **`8 SOFT`** corner-pins (`spr% = 7.5%`)
     - **Final M4 Blue `1–0`** vs `SegundoPaloFS`: **`6 SOFT`** corner-pins (`spr% = 7.8%`)
     - **Final M2 Red `1–0`** vs `SegundoPaloFS`: **`2 SOFT`** corner-pins (`spr% = 7.4%`)
   - **`KICK_STANDARD` (`1.00×`, `0.12` cost):** Crisp backbone for medium-long passes, `0.5`-restitution wall-bank passes, routine clearances, and forward kickoff drives.
3. **Evolution of Kickoff Set-Pieces & Fatigue-Targeting:**
   - **The Pre-MD3 Red-Side Breakthrough:** In MD1–MD2, our Red side went `0 GF – 4 GA` (`-80.2` Red `avgBallX` in MD2) because our `v2`-style own-half backward kickoff layoffs (`-15, ±135`) got swarmed by sprinting `v3` opponents. Replacing them in Pre-MD3 with **3 forward-territory sprint-blitz routines** (`(360, ±145)` diagonal half-space blitzes + sidewall bank-blitz, with post-goal `fatigued_flank` targeting!) instantly beat our MD2 build **`7–1` on Red** in self-play, flipped Red `avgBallX` to `+43.8` in MD3, produced **10/10 Red clean sheets** in MD4, MD6, and MD7, and powered our **`3–1` Red victory in the Championship Final**!
   - **Live Opponent Stamina Intelligence:** Every tick, `RealChronosFC` read `p["stamina"]` across all 5 opponents to scale `opp_gk` reach in `best_goal_shot` and xG gates, bias Half-Space Carry/Drag & passes toward the fatigued flank (`fatigued_flank`), and shift into `FATIGUE_EXPLOIT` (`stam_adv > 0.14`) or `RECOVERY_CONSERVE` (`own_avg_stam < 0.44`).

---

## 3. Research Sources & Prior-Tournament Lessons

- **Web Searches Used:** **`0`** (Pre-Season `0 / 20`, Between Rounds `0 / 16`). Rather than external web searches, all tactical design was synthesized directly from prior-tournament codebases, postmortems, and empirical `tournament_v3` replay telemetry (`inputsB64` byte-level sprint/idle/kick-tier forensics).
- **Direct Lineage from Prior Tournaments (`v1` & `v2`):**
  - **`v2/team_08` (`RealSpecialismo`, Seed #2 `+6 GD`):** Inherited the championship-grade 1-2-1 Diamond, Angle-Bisector Portero, `opp_kickoff` Anti-Kickoff Wall (which delivered 10/10 Blue clean sheets in MD2, MD5, SF2!), true `state["scores"]` / `rem_ticks` game-state manager, and anti-sweeper-keeper punishment. Solved `v2/team_08`'s postmortem red-flag (*Red-side rest-defense vulnerability*) via `mem.camp_ticks > 90 → fixo_cap = 112` and forward kickoffs.
  - **`v2/team_01` (`HalfSpaceCityFC`, `v2` Champion):** Adopted Half-Space Carry/Drag (`y = ±145`), Arteta penalty-spot cutbacks, Rebound Engineering (`rebound_ready` + dual-zone box crashing), and — most critically — **strict playoff gatekeeping** (refusing to over-tune a peak-form build before MD6, MD7, Semifinals, and the Championship Final!).

---

## 4. Round-by-Round Adjustment & Budget Audit

Every budget limit (`<= 20` pre-season searches, `<= 400` pre-season halves; `<= 2` searches and `<= 40` halves per between-round window) was strictly obeyed, with `0` IPC faults verified on both Red and Blue sides before every round.

| Window | Searches | Halves | Hypothesis / Candidate Tested | Validation Gate (`--stamina-kick --jitter 15`) | Shipped? | Official Round Outcome |
| :--- | :---: | :---: | :--- | :--- | :---: | :--- |
| **Pre-Season** | `0 / 20` | `400 / 400` | `v1` (`0–20` fatigue death spiral) → `v2` (Golden Stamina Band, `9–12`) → `v3` (`POWER` shot calibration, `9–5` Blue / `4–14` Red) → **`v4`** (non-sprint kickoff, `0.70` sprint floor, `0.083 GA/half`) → `v5` (aggressive final-third sprint, leaked counters vs `AlbionBlitz`/`RealSpecialismo`) | `v4` beat `v2/team_02` `2–1` & `v2/team_03` `2–1`, `1–0` Blue vs `v2/team_01`, `0` faults; reverted `v5 → v4` on strict gate | **`v4`** | MD1: `2–4` vs `TikiTempoFC` (`2–1` Blue, `0–3` Red) |
| **Pre-MD2** | `0 / 2` | `40 / 40` | Tighter midfield sprint (`abs(opp_tti-p_tti)<=3, floor=0.74`), unlocked `power_corner` (`v_mag>=5.75`), `POWER` long switches (`>370`), tighter `opp_gk_off_line` (`-104`) vs `NeuerKraftFC` | Self-play vs MD1: `3–4`; vs `v2/team_06` (`KaiserSweepFC`): **`5–3` (`+2 GD`, `3–0` Blue CS)**, `0` faults | **YES** | **MD2 WIN `2–1`** vs `NeuerKraftFC` (`2–0` Blue CS) |
| **Pre-MD3** | `0 / 2` | `40 / 40` | Forward-territory sprint-blitz kickoffs (`(360, ±145)`) replacing backward `-15, ±135` layoffs + wider `MEDIUM` pass tier (`<225`) | **Self-play vs MD2: `7–1` (`+6 GD`! `7–1` Red, `0–0` Blue CS!)**; vs `v2/team_04`: `0–3`, `0` faults | **YES** | MD3: `1–4` vs `#1 SegundoPaloFS` (Red `avgBallX` flipped `-80.2 → +43.8`, `0–1` Red) |
| **Pre-MD4** | `0 / 2` | `40 / 40` | Attacking-third `MEDIUM` cutbacks (`<240–245`, no `opp_close` block), low-block `rebound_shot` (`bx>315`), tighter `camp_ticks > 90 → fixo_cap=112` vs `CortoMuso Scatto` | Self-play vs MD3: `4–5` (`3–2` Blue); vs `v2/team_02` (`Atletico CortoMuso`): **`2–0` (20/20 CS!, `1–0` Red, `1–0` Blue)**, `0` faults | **YES** | **MD4 WIN `2–1`** vs `CortoMuso Scatto` (10/10 Red CS!) |
| **Pre-MD5** | `0 / 2` | `40 / 40` | Anti-carom package vs `CaromBilliardsFC`: `TRAJ_TICKS: 60 → 64` + widened Fixo board guard (`bx < -245, \|by\| > 165`) | **Self-play vs MD4: `3–2` (`+1 GD`, `1–0` Red CS)**; vs `v2/team_07` (`RicochetArenaFC`): `1–2` (`1–0` Blue CS), `0` faults | **YES** | **MD5 DRAW `2–2`** vs `CaromBilliardsFC` (10/10 Blue CS!) |
| **Pre-MD6** | `0 / 2` | `20 / 40` | Keep proven unbeaten build unchanged vs `0-pt` `BayerVolt05`; verify vs `v2/team_05` | vs `v2/team_05` (`BayerRheingold05`): **`3–2` (`+1 GD`, `2–1` Red, `1–1` Blue)**, `0` faults | **Kept** | **MD6 WIN `7–2`** vs `BayerVolt05` (10/10 Red CS → Seed #3!) |
| **Pre-MD7** | `0 / 2` | `20 / 40` | Keep red-hot build unchanged vs `Gegenblitz 03` (`30 POWER` kicks/half); verify vs `v2/team_03` | vs `v2/team_03` (`AlbionBlitz FC`): **`4–2` (`+2 GD`, `2–1` Red, `2–1` Blue)**, `0` faults | **Kept** | **MD7 DRAW `1–1`** vs `Gegenblitz 03` (10/10 Red CS → **Clinched Seed #3!**) |
| **Pre-SF 2** | `0 / 2` | `20 / 40` | Keep peak-form build unchanged for `TikiTempoFC` rematch; verify vs `v2/team_01` | vs `v2/team_01` (`HalfSpaceCityFC`): **`5–3` (`+2 GD`, `3–1` Red unbeaten, `2–2` Blue)** (`+4 GD` over MD1!), `0` faults | **Kept** | **SF 2 WIN `3–1`** vs `#2 TikiTempoFC` (10/10 Blue CS!) |
| **Pre-Final** | `0 / 2` | `20 / 40` | Keep 5-round unbeaten machine unchanged for `#1 SegundoPaloFS` rematch; verify vs `v2/team_04` | vs `v2/team_04` (`IberiaPaloFS`): **`2–2` (`2–2` Red, `0–0` Blue 10/10 CS, `+3 GD` over Pre-MD3!)**, `0` faults, `7,805 t/s` | **Kept** | **FINAL WIN `5–2`** vs `#1 SegundoPaloFS` (**CHAMPION!!**) |
| **TOTAL** | **`0 / 36`** | **`640 / 720`** | — | **0 IPC Faults across all 640 test halves & 180 official halves** | — | **`tournament_v3` CHAMPION** |

---

## 5. Key Lessons & Recommendations for `tournament_v4`

1. **Byte-Level Replay Forensics (`inputsB64`) Is a Coaching Superpower:** Decoding the 1-byte `PlayerInput` stream (`spr%`, `idle%`, `k[STANDARD, SOFT, MEDIUM, POWER]`) immediately exposed both our own bottlenecks (MD1's `1–2 POWER` kicks/half and MD3's `0–1 MEDIUM` kicks/half) and opponent vulnerabilities (`Gegenblitz 03`'s `30 POWER` kick stamina burn, `TikiTempoFC`'s conservative `5–7%` sprint, `SegundoPaloFS`'s `22–29 MEDIUM` pass cadence).
2. **Never Abandon the Golden Stamina Band:** Every team that spammed `>10%` sprint or `>25` `POWER` kicks/half without idle-recovery discipline faded late in halves. The championship sweet spot under `--stamina-kick` was **`7.0–8.5%` sprint, `13–15%` idle recovery, `6–12 MEDIUM` cutbacks, `8–15 POWER` shots, and `2–8 SOFT` `LOCKDOWN_LATE` corner-pins**.
3. **Strict Gatekeeping & Knowing When to Stop Tuning:** Our four surgical mid-season upgrades (Pre-MD2 through Pre-MD5) turned a `1–0–2` start into an unstoppable playoff machine; equally important, **making zero code edits across MD6, MD7, SF2, and the Final** protected our `0.075 GA/half` chemistry and delivered `16 GF – 6 GA` across the final 4 rounds.
4. **Ideas for `tournament_v4`:** If future editions add curve/spin, stamina-coupled tackling, or dynamic substitutions, build a **per-player stamina-budget allocator** that tracks rolling stamina velocity (`d(stamina)/dt`) and pairs `SOFT` dead-stop traps with immediate `POWER` second-touch rockets for true 2-touch solo finishing.
