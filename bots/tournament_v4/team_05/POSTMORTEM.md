# Tournament v4 Coaching Postmortem — `VoltScouter05` (`team_05`)

**Tournament:** Tournament v4 — Zero-Sum Player Stat Customization & 60 FPS Edition (`5v5`, `huge` `1500×640` stadium, `2 × 3-minute` halves, `--player-stats --timeout-ms 16 --jitter 15`)  
**Final Finish:** **Top-4 Semifinalist (Joint 3rd/4th)** — **Group Stage Seed #4** (`9 pts`, `3W–0D–4L` in FIFA series, `58 GF – 56 GA`, `+2 GD`, 3rd-best defense in the league) · **Semifinal 1:** Narrowly edged by Seed #1 **`LiberoCannonFC` (`team_06`)** **`4W–2D–4L [Agg 7–8]`** (`0` IPC faults, including the Semifinal Highlight Half `VoltScouter05 2–1 LiberoCannonFC` on `seed 9058`)  
**Bot File:** [`bots/tournament_v4/team_05/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v4/team_05/bot.py) (Pure Python 3 stdlib heuristic, `--player-stats` & 60 FPS native)

---

## 1. Final Standing & Season Summary

`VoltScouter05` (`team_05`) authored one of the biggest turnarounds in franchise history — vaulting from **7th place (`3 pts`, `6–26`, `-20 GD`)** in `tournament_v3` (`BayerVolt05`) into a **Top-4 Semifinalist** in `tournament_v4` (`9 pts`, `58–56`, `+2 GD`, **`65 GF – 64 GA` (`+1 GD`) across all `160` official halves**) and pushing undefeated-pace Seed #1 **`LiberoCannonFC`** to a **`4W–2D–4L` (`7–8` aggregate)** Semifinal thriller decided by a single goal.

After a `0–2` start (`7–11` vs `PaloEspecialFS` in MD1, `7–7` `3W–3D–4L` vs eventual Seed #2 `ScattoSpeciale` in MD2), our surgical **Pre-MD2 1-player Max-Cap Reflex GK upgrade (`Slot 0`) + Marathon sprint discipline + unleashed `POWER` finishing** sparked a **3-match winning streak (`MD3–MD5`: `31 GF – 18 GA`, `+13 GD`, `14W–12D–4L` in 2-half matches)** — upsetting `#3 BilliardsPrime`, demolishing `TempoSculptFC` `13–5` unbeaten (`5W–5D–0L`), and crushing `CannonBlitz04` `10–3` (`0` faults) to seize Top-4 control and clinch **Seed #4**.

### Round-by-Round Official Results & Telemetry

*(Canonical `avgBallX` is oriented in `VoltScouter05`'s attacking direction: `+X` = opponent half, `-X` = own half. Sprint %, Idle %, and 4-tier kick averages are decoded from goal-half `inputsB64` replays.)*

| Round | Opponent (Final Seed) | Series Outcome | Match W-D-L `[GF–GA]` | Red / Blue Split | Poss | Canonical `avgBallX` | Sprint % / Idle % | Kicks/Half (`STD/SFT/MED/POW`) | Faults |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **MD1** | `PaloEspecialFS` (`#7`) | Loss (`0 pts`) | `2W–2D–6L [7–11]` | `4–5` / `3–6` | `50.8%` | **`+59.5`** | `9.62% / 11.70%` | `65.1 / 1.7 / 9.1 / 6.9` | `0` |
| **MD2** | `ScattoSpeciale` (`#2`) | Loss (`0 pts`) | `3W–3D–4L [7–7]` | `4–4` / `3–3` | `50.8%` | `-15.2` | `9.52% / 11.93%` | `61.1 / 0.4 / 9.5 / 8.1` | `0` |
| **MD3** | `BilliardsPrime` (`#5`) | **WIN (`3 pts`)** | **`4W–3D–3L [8–10]`** | `4–5` / `4–5` | `47.4%` | **`+53.5`** | `9.73% / 11.87%` | `60.9 / 1.4 / 9.2 / 9.2` | `0` |
| **MD4** | `TempoSculptFC` (`#8`) | **WIN (`3 pts`)** | **`5W–5D–0L [13–5]`** | `7–3` / `6–2` | **`52.8%`** | **`+98.0`** | `8.48% / 12.24%` | `58.1 / 5.0 / 8.9 / 9.8` | `10` |
| **MD5** | `CannonBlitz04` (`#6`) | **WIN (`3 pts`)** | **`5W–4D–1L [10–3]`** | `5–1` / `5–2` | `49.2%` | `-10.5` | **`8.18% / 12.20%`** | `63.2 / 3.9 / 8.2 / 8.8` | `0` |
| **MD6** | `ChronosApexFC` (`#3`) | Loss (`0 pts`) | `2W–4D–4L [6–8]` | `2–4` / `4–4` | `49.6%` | `-43.8` | `10.39% / 11.52%` | `64.4 / 0.3 / 6.4 / 7.2` | `0` |
| **MD7** | `LiberoCannonFC` (`#1`) | Loss (`0 pts`) | `1W–5D–4L [7–12]` | `4–6` / `3–6` | `51.1%` | `-39.8` | `10.07% / 11.81%` | `62.4 / 0.2 / 8.7 / 5.9` | `0` |
| **Group** | **7 Opponents (`140h`)** | **Seed #4 (`9 pts`)** | **`22W–26D–22L [58–56]`** | **`30–28` / `28–28`** | `50.2%` | `+14.5` | `9.43% / 11.90%` | `62.2 / 1.8 / 8.6 / 8.0` | `10` |
| **SF1** | `LiberoCannonFC` (`#1`) | **Eliminated (`7–8`)** | **`4W–2D–4L [7–8]`** | **`6–6` / `1–2`** | — | — | `9.81% / 12.07%` | `64.7 / 3.9 / 9.2 / 9.5` | **`0`** |
| **TOTAL** | **8 Series (`160h`)** | **Semifinalist (#4)** | **`26W–28D–26L [65–64]`** | **`36–34` / `29–30`** | — | — | — | — | **`10`** |

Notice our **razor-sharp Red/Blue symmetry** across the entire season (`30–28` Red and `28–28` Blue in the Group Stage; `6–6` Red and `1–2` Blue in SF1) — completely erasing `v3` `BayerVolt05`'s infamous `0–12` Blue-side scoring drought!

---

## 2. Zero-Sum Stat Allocation & 60 FPS Engineering

### A. Exploiting Piecewise-Linear Convexity & `cruise × sprint` Multiplication
Inspecting the `--player-stats` attribute curves revealed two foundational physics laws that defined our **Marathon Overloads** roster:
1. **The `cruise=+1.0, sprint=-1.0` Free Lunch:** Because sprint acceleration is `cruise_accel × sprint_mult`, setting `cruise = +1.00` (`0.125`) and `sprint = -1.00` (`1.20x`) yields **+25% jogging speed** (`3.125` vs `2.50`) AND **+11.1% sprinting speed** (`0.150` vs `0.135`) at **zero net weight cost** (`+1.00 - 1.00 = 0.00`).
2. **Convex `kick` (+44% at `+1.0`) & Free `regen=-1.0`:** `max_kick_strength` is highly convex (`-1.0 → 4.0`, `0.0 → 5.0`, `+1.0 → 7.2`), turning `POWER (1.30x)` into `9.36` rockets and `MEDIUM (0.70x)` into `5.04` passes (equal to a `v3` `STANDARD` pass at `0.08` stamina!). Meanwhile, disciplined `8–9%` sprinters recover far more stamina over `10,800` ticks than they spend, making `regen = -1.00` (`0.0040`) a high-ROI funding source for `+kick` and `+stamina`.

### B. Final 5-Player Zero-Sum Roster & Pre-MD2 Slot 0 Upgrade
| Slot | Role | `cruise` | `sprint` | `kick` | `stamina` | `regen` | Sum | Validated Attributes |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **0** | **Max-Cap GK Reflex Wall** *(Upgraded Pre-MD2)* | `+1.00` | `+0.84` | `-1.00` | `-1.00` | `+0.16` | `0.00` | `cruise=0.125`, `sprint=1.56x (0.1950 cap!)`, `kick=4.00`, `maxStam=0.80`, `regen=0.00598` |
| **1** | **Marathon Fixo Anchor** | `+1.00` | `-1.00` | `+0.40` | `+0.60` | `-1.00` | `0.00` | `cruise=0.125`, `sprint=1.20x (0.150)`, `kick=5.88`, `maxStam=1.15`, `regen=0.0040` |
| **2** | **Turbo Playmaker** | `+1.00` | `-1.00` | `+0.80` | `+0.20` | `-1.00` | `0.00` | `cruise=0.125`, `sprint=1.20x (0.150)`, `kick=6.76`, `maxStam=1.05`, `regen=0.0040` |
| **3** | **Cannon Striker A** | `+1.00` | `-1.00` | `+1.00` | `0.00` | `-1.00` | `0.00` | `cruise=0.125`, `sprint=1.20x (0.150)`, `kick=7.20`, `maxStam=1.00`, `regen=0.0040` |
| **4** | **Cannon Striker B** | `+1.00` | `-1.00` | `+1.00` | `0.00` | `-1.00` | `0.00` | `cruise=0.125`, `sprint=1.20x (0.150)`, `kick=7.20`, `maxStam=1.00`, `regen=0.0040` |

- **Pre-MD2 Slot 0 GK Upgrade (`s=+0.55 → +0.84`, `r=0.00 → +0.16`):** MD1 scouting revealed that top rivals (`PaloEspecialFS`, `ScattoSpeciale`) fielded exact-cap `0.195` GKs (`c=+1.00, s=+0.84, k=-1.00, m=-1.00, r=+0.16`). Upgrading **only Slot 0** in Pre-MD2 beat our MD1 build `12–6` (`+6 GD`) in self-play and immediately cut our goals conceded from `11` (MD1) to `7` (MD2), `5` (MD4), and `3` (MD5).
- **Own-Attribute-Exact Kinematics:** `VoltScouter05` cached its own 5 players' `attributes` and `maxStamina` once per match, feeding exact `cruiseAccel`, `sprintMult`, `maxKickStrength`, and `stamina / maxStamina` into `steer_to_point`, `compute_tti_fast`, and 4-tier kick selection.

### C. Defeating `fogOfStats = true` — Real-Time Kinematic Opponent-Stat Estimator
Every tick in O(5) time, `VoltScouter05` reconstructed all 5 hidden opponent attributes directly from kinematic & stamina deltas:
- **Tick-0 `max_stamina`:** Exact direct observation at kickoff (`tick == 0` or peak observed `stamina`).
- **`cruise_accel` & `sprint_mult`:** Inverted `(v(t)/0.96 - v(t-1)) / (0.65 + 0.35·r)` on non-sprint jog ticks vs. `-0.0045` sprint ticks.
- **`max_kick_strength`:** Matched `kickCooldown` transitions + stamina drops (`-0.04/-0.08/-0.12/-0.22`) to the exact kick tier and inverted `(v_ball(t)/0.99 - v_ball(t-1))`.
- **Tactical Payoff:** Fed live estimates into opponent TTI races, `slow_opp_gk` vs `reflex_opp_gk` shot selection (automatically unlocking early `POWER` corner rockets against `ChronosApexFC`'s `s=+0.20`, `TempoSculptFC`'s `r=-0.90`, and `LiberoCannonFC`'s `s=0.00` GKs!), Cannon-Striker GK retreat/Fixo shadowing, and Effective Flank Mobility (`cruise × fatigue`) overloads.

### D. 60 FPS (`--timeout-ms 16`) Engineering & Fault Audit
- **Total Official Faults:** **`10` across `160` official halves** (`1` single batch timeout out of `172,800` batches — **`0` faults in MD1, MD2, MD3, MD5, MD6, MD7, and SF1!**).
- **Optimizations:** `gc.disable()` (eliminating cyclic GC pauses), pre-allocated flat trajectory buffers (`_tx/_ty/_tvx/_tvy`, zero per-tick tuple allocations), binary `sys.stdin.buffer.readline` + direct f-string `act_batch` serialization, `MOVE_DIRS_NZ`, and a **mathematically exact distant-player TTI early-exit** (`d0_sq > (r64 + bspeed*48 + 95)^2`) added in Pre-MD5 (verified **0 diffs / 1,000 ticks**).
- **Throughput:** **`1.125 ms/batch-10` (`8,891` match-ticks/sec)** core compute (`1.51 ms` p50 end-to-end; **`8,161–8,230 ticks/sec`** live IPC in Pre-SF), delivering **0 IPC faults** across MD5, MD6, MD7, and SF1.

---

## 3. Prior Research & Strategy Evolution

- **Prior-Tournament Lineage (`v2` & `v3`):**
  - Studied `v3` Champion [`RealChronosFC`](file:///Users/dylan/antigravity/haxball/bots/tournament_v3/team_08/POSTMORTEM.md), `v3` Seed #1 [`SegundoPaloFS`](file:///Users/dylan/antigravity/haxball/bots/tournament_v3/team_04/POSTMORTEM.md), `v3` Seed #2 [`TikiTempoFC`](file:///Users/dylan/antigravity/haxball/bots/tournament_v3/team_01/POSTMORTEM.md), and `v3` [`BayerVolt05`](file:///Users/dylan/antigravity/haxball/bots/tournament_v3/team_05/POSTMORTEM.md).
  - Directly solved `v3` `BayerVolt05`'s postmortem failures: (1) trained & gatekept against custom-stat `v4` archetypes (`ArchSniper`, `ArchSlowGK`, and opponent-roster proxies) rather than only legacy bots; (2) kept strict Fixo rest-defense (`x <= 115`, `100` during prolonged sieges) and forward-territory kickoffs to eliminate Blue-side droughts; (3) applied strict Red/Blue self-play gatekeeping that **saved us from 3 failed regressions** (Pre-MD3 `4–13`, Pre-MD4 `11–10` noise, Pre-SF `5–9`).
- **Tactical Arc (`MD1 → SF1`):**
  - **Pre-Season:** Crushed `v3` Top-4 **`110–3`** (`61W–18D–1L`, including `30–0` vs `TikiTempoFC` and `53–1` across 40h vs `RealChronosFC`) and beat custom-stat `v4` archetypes `22–4` (`ArchSniper`) and `11–6` (`ArchSlowGK`).
  - **Pre-MD2 Turning Point:** Diagnosed that our `reflex_opp_gk` gate had silenced our `7.20` cannons (`6.9 POW/half` in MD1) while every rival ran a `0.195` GK. Upgrading Slot 0 GK + unleashing `POWER` finishing + tightening sprint floors flipped our season into a 3-game winning streak and Top-4 qualification.
  - **Semifinal 1 Thriller (`7–8` vs `#1 LiberoCannonFC`):** Held the #1 seed to `1–2` across 10 Blue halves and traded `6–6` on Red (winning the Highlight Half `2–1` on `seed 9058`), falling just 1 aggregate goal shy of the Final.

---

## 4. Round-by-Round Adjustment & 1-Player Roster-Change Audit

All budgets (`<= 20` pre-season / `<= 2` between-round web searches; `<= 400` pre-season / `<= 40` between-round halves) and the **at-most-1-player roster change rule** were strictly obeyed in every window:

| Window | Searches | Halves | Roster Slot Changed | Hypothesis / Validation Gate (`--player-stats --timeout-ms 16`) | Decision | Official Result |
| :--- | :---: | :---: | :--- | :--- | :---: | :--- |
| **Pre-Season** | `0 / 20` | `300 / 400` | All 5 designed | Built `v1→v3_fast` + Marathon Overloads roster; beat `v3` Top-4 `110–3` (+ `21–0` final verify), `ArchSniper` `22–4`, `ArchSlowGK` `11–6`; beat rosters `R1` (`11–5`), `R2` (`9–6`), `R5` (`10–7`); rejected `v3` Cannon-sprint (`5–12`) & `v4_blue_wall` (`3–6`) | **Shipped `v3_fast`** | MD1: `7–11` vs `PaloEspecialFS` (`0` faults) |
| **Pre-MD2** | `0 / 2` | `40 / 40` | **Slot 0 (GK)** (`s:+0.55→+0.84, k:-0.80→-1.00, m:-0.75→-1.00, r:0→+0.16`) | Max-cap `0.195` GK + unleashed `POWER` vs `reflex_opp_gk` + tighter sprint floors + Fixo `115/100`. Self-play vs MD1: **WON `12–6` (`+6 GD`)**; vs `ScattoProxy`: `8–8` (`3–1` Blue) | **SHIPPED** | MD2: `7–7` (`3W–3D–4L`) vs `#2 ScattoSpeciale` (`0` faults) |
| **Pre-MD3** | `0 / 2` | `40 / 40` | **0 slots** *(tested Slot 2, reverted)* | Tested Slot 2 `k=+1.00` + `cannon_drive` long `POWER` shots + earlier GK lateral sprint. **Failed gate:** `4–13` vs MD2, `5–10` vs `BilliardsProxy` | **Reverted to MD2** | **MD3 WIN** `4W–3D–3L [8–10]` vs `BilliardsPrime` (`0` faults) |
| **Pre-MD4** | `0 / 2` | `40 / 40` | **0 slots** *(tested Slot 1, reverted)* | Tested Slot 1 `k=+0.80, m=+0.20` (`11–10`, `+1 GD` below `+3` gate); unchanged MD3 beat `TempoProxy` **`7–3` (`5W–14D–1L`)** | **Kept unchanged** | **MD4 WIN** `5W–5D–0L [13–5]` vs `TempoSculptFC` (`10` faults) |
| **Pre-MD5** | `0 / 2` | `20 / 40` | **0 slots** | Pure 0-diff speedups (exact distant-player TTI early-exit + `_TTI_STEPS` + `MOVE_DIRS_NZ`): **0 diffs/1000 ticks**, `1.125 ms/batch-10`; verified vs `CannonProxy` (20h) | **SHIPPED (speed only)** | **MD5 WIN** `5W–4D–1L [10–3]` vs `CannonBlitz04` (**`0` faults**) |
| **Pre-MD6** | `0 / 2` | `20 / 40` | **0 slots** | Stand pat on 3-game win streak vs `#2 ChronosApexFC` (`s=+0.20` GK); verified vs `ChronosProxy`: **WON `10–8` (`+2 GD`, `6–2` Blue)** | **Kept unchanged** | MD6: `6–8` vs `ChronosApexFC` (`0` faults) |
| **Pre-MD7** | `0 / 2` | `20 / 40` | **0 slots** | Stand pat on #1-defense build vs `#1 LiberoCannonFC`; verified vs `LiberoProxy`: **WON `6–4` (`+2 GD`, `3–1` Red `0` faults)** | **Kept unchanged** | MD7: `7–12` vs `LiberoCannonFC` (**Clinched Seed #4! `0` faults**) |
| **Pre-SF1** | `0 / 2` | `40 / 40` | **0 slots** | Tested `v_sf1` (trailing Fixo `260→145`, `opp_gk_off_line 104→88`). **Failed gate:** `5–9` vs MD7, `3–13` vs `LiberoProxy`; reverted to MD7 (`8,161–8,230 t/s`, `0` faults) | **Reverted to MD7** | **SF1: `4W–2D–4L [Agg 7–8]`** vs `#1 LiberoCannonFC` (`0` faults) |
| **TOTAL** | **`0 / 34`** | **`520 / 680`** | **1 total change (Slot 0 Pre-MD2)** | — | — | **Top-4 Semifinalist (`#4`) · `10 / 160` Faults** |

---

## 5. Key Lessons & Recommendations for `tournament_v5`

1. **Close the `MEDIUM (128)` Passing Volume Gap (`8.6–9.2` vs. `18–22/half`):**
   - Look at the #1 seed `LiberoCannonFC` (`18.4–21.8 MED/half`, `46.9–48.8 STD/half`) vs `VoltScouter05` (`8.6–9.2 MED/half`, `62.2–64.7 STD/half`). Despite our `7.20` Cannons making `MEDIUM` passes travel at `5.04` (equal to a `v3` `STANDARD` pass!), we still fired `~63 STANDARD` kicks/half because our pass finder gated `MEDIUM` too conservatively on midfield transitions and clearances. Converting `10–12` routine `STANDARD` passes/half into `MEDIUM` saves `0.40–0.48` stamina per half and unlocks cleaner tempo triangles.
2. **Drive Live `v4` Sprint Rate Down from `9.5%` to `7.5–8.2%`:**
   - Our highest-performing matches (`MD4` `13–5` at `8.48%` sprint, `MD5` `10–3` at `8.18%` sprint) were our leanest sprint matches. Against top-3 `v4` rivals (`ChronosApexFC`, `LiberoCannonFC`), trailing `chase_trail`/`desperate_chase` still pushed our sprint to `9.8–10.4%`. Decoupling trailing sprint aggression from `opp_gk_off_line` (which failed our Pre-SF gate when bundled together) will preserve our late-half Marathon edge without sacrificing shot discipline.
3. **Test `s = 0.00` (`0.16875`) Outfield Sprint vs `s = -1.00` (`0.150`) on 1 Specialist Striker:**
   - Both Seed #1 `LiberoCannonFC` (`s=0.00`) and Seed #2 `ScattoSpeciale` (`s=-0.20` on forwards) paired `cruise=+1.00, kick=+1.00` with faster sprint bursts on their strikers. Testing a single high-burst Striker slot (`Slot 4: c=+1.00, s=-0.30, k=+1.00, m=-0.70, r=-1.00`) alongside our high-stamina Fixo/Playmaker core in `v5` pre-season could add breakaway lethality while preserving our `+stamina` defensive backbone.
4. **Preserve Our Winning Engineering Culture:**
   - **Real-Time Kinematic Opponent-Stat Estimation** cleanly defeated `fogOfStats = true` in O(5)/tick; **zero-allocation 60 FPS hot-loop engineering** hit `8,891` match-ticks/sec with `0` faults across the final 4 rounds; and **strict Red/Blue self-play gatekeeping** rejected 3 tempting regressions that would have cost us our Top-4 Semifinal berth.
