# Tournament v4 Champion's Postmortem — `ChronosApexFC` (`team_08`)

**BACK-TO-BACK CHAMPIONS (`tournament_v3` `RealChronosFC` → `tournament_v4` `ChronosApexFC`)**  
- **Group Stage Finish:** **Seed #3** (`14 pts`, `4W–2D–1L`, `73 GF – 54 GA`, **`+19 GD`**, `0 / 140` IPC faults)
- **Semifinal 2 (`#2 vs #3`):** Defeated Seed #2 **`ScattoSpeciale` (`team_02`)** **`6W–3D–1L [Agg 14–6]`** (`+8 GD`, `0 / 20` IPC faults)
- **🏆 Championship Final (`#1 vs #3`):** Defeated Seed #1 **`LiberoCannonFC` (`team_06`)** **`3W–3D–4L [Agg 10–9]`** (`0 / 20` IPC faults) — clinched in Match 10 (`1–0` Red with **`15 SOFT` Mourinho corner-pins**!)
- **Reliability (60 FPS / 16ms Edition):** **`0 / 180` official IPC faults** across all 90 two-half matches (`--player-stats --timeout-ms 16 --jitter 15`)
- **Roster Stability:** **`0` roster changes** across all 8 between-round adjustment windows (same Pre-Season 5-player zero-sum roster from MD1 through the Championship Trophy!)
- **Bot File:** [`bots/tournament_v4/team_08/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v4/team_08/bot.py) (Pure Python 3 stdlib, `1.295 ms` median batch-10 latency)

---

## 1. Championship Summary & Season Arc

`ChronosApexFC` (`team_08`) defended the `team_08` dynasty crown in **Tournament v4 — Zero-Sum Player Stat Customization & 60 FPS Edition**, completing an almost uncanny mirror of `v3` Champion `RealChronosFC`'s path: qualifying as **Seed #3**, crushing **Seed #2** in Semifinal 2, and avenging our **only** Group Stage defeat by dethroning **Seed #1** in the Championship Final!

- **7-Round Unbeaten Championship Run (`MD3–MD7 + SF2 + FINAL`, `140` official halves):** **`76 GF – 53 GA` (`+23 GD`)**, unbeaten across the final 7 consecutive rounds of the tournament!
- **Full Tournament Record (9 Rounds · 90 Two-Half Matches · 180 Official Halves):** **`97 GF – 69 GA` (`+28 GD`)**, **`0 / 180` IPC faults** at `--timeout-ms 16`.

| Round | Opponent | Series Outcome | Match Record (`W–D–L [GF–GA]`) | Notes |
| :--- | :--- | :---: | :---: | :--- |
| **MD 1** | `team_01` TempoSculptFC | **Win (`3 pts`)** | **`6W–2D–2L [13–7]`** | `#1` after MD1; `52.83%` poss, `+108.5 avgBallX`, Red `8–4`, Blue `5–3` |
| **MD 2** | `team_06` LiberoCannonFC | Loss (`0 pts`) | `3W–3D–4L [8–9]` | Lone loss all season; won poss (`51.11%`) & Red (`6–4`), lost Blue (`2–5`) |
| **MD 3** | `team_04` PaloEspecialFS | **Win (`3 pts`)** | **`5W–3D–2L [12–7]`** | Pre-MD3 `fatigue_exploit` sprint discipline shipped; Red **`9–2`**, `+64.5 avgBallX` |
| **MD 4** | `team_02` ScattoSpeciale | **Win (`3 pts`)** | **`5W–2D–3L [11–9]`** | Pre-MD4 Fixo anti-counter tightening shipped; handed `#2` first loss → **Reclaimed #1!** |
| **MD 5** | `team_07` BilliardsPrime | Draw (`1 pt`) | `3W–4D–3L [9–8]` | Outscored `#1` offense `9–8` (`+39.0 avgBallX`, `3–2` Blue) — stood pat |
| **MD 6** | `team_05` VoltScouter05 | **Win (`3 pts`)** | **`4W–4D–2L [8–6]`** | Snapped `#3`'s 3-win streak (`+43.8 avgBallX`, `4–2` Blue) → **Clinched Top 4!** |
| **MD 7** | `team_03` CannonBlitz04 | Draw (`1 pt`) | `3W–4D–3L [12–8]` | Outscored desperate `#5` `12–8` (`6–2` Red, `6–6` Blue) → **Seed #3 (`+19 GD`)** |
| **SF 2** | `team_02` ScattoSpeciale (#2) | **ADVANCE** | **`6W–3D–1L [Agg 14–6]`** | Dominated `#2` by `+8 GD` (`9` & `5 SOFT` corner-pins closed out `1–0` wins!) |
| **FINAL** | `team_06` LiberoCannonFC (#1) | **🏆 CHAMPION** | **`3W–3D–4L [Agg 10–9]`** | Avenged MD2! **`15 SOFT`** corner-pins in Match 10 (`seed10060`, `1–0`) sealed the trophy! |

---

## 2. Zero-Sum Stat Allocation & 60 FPS Engineering

### A. The Convex Asymmetry Discovery & Our Unchanged 5-Player Roster
Analyzing the piecewise-linear `--player-stats` mappings in `haxball-core` revealed two decisive mathematical laws:
1. **Every attribute is convex** (positive weights yield `1.25×` to `2.20×` more gain per unit than negative weights lose — with **`max_kick_strength` (`+44%` at `+1.0`: `5.0 → 7.20`)** and **`stamina_regen_max` (`+54.5%` at `+1.0`: `0.0055 → 0.0085`)** offering the steepest convex ROI).
2. **`(cruise = +1.0, sprint = -1.0)` strictly dominates `(0.0, 0.0)`** at zero net weight cost: `cruise_accel = 0.125` (`+25%` speed 100% of the match with zero stamina drain) AND `cruise_accel * sprint_mult = 0.125 * 1.20 = 0.150` (`+11.1%` faster sprint than `v3`'s `0.135`!).

Through a strictly-gated **120-half Pre-Season Self-Play Roster Ladder** (`RosterE` beat `RosterA` **`14–6`**, `RosterE2` beat `RosterE` **`12–4`** and `RosterE3` **`10–9`**), we converged on our championship 5-player zero-sum roster — **and never changed a single weight from MD1 to the Championship Trophy**:

| Slot | Role Archetype | `cruise` | `sprint` | `kick` | `stamina` | `regen` | Validated Physical Attributes |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **0** | Anchored Ultra-Regen Portero GK | `+1.0` | `+0.2` | `-1.0` | `-1.0` | `+0.8` | `0.125` cruise, `0.175` dive, `4.0` kick, `0.80` stam, **`0.0079/t` regen** |
| **1** | High-Stamina Cannon-Fixo | `+1.0` | `-1.0` | `+0.6` | `+0.4` | `-1.0` | `0.125` cruise, `0.150` sprint, **`6.32` kick (`8.22` PWR)**, **`1.10` stam** |
| **2** | Midfield Controller / Cannon | `+1.0` | `-1.0` | `+1.0` | `0.0` | `-1.0` | `0.125` cruise, `0.150` sprint, **`7.20` kick (`9.36` PWR)**, **`1.00` stam** |
| **3** | Corner-Rocket Finisher (Top) | `+1.0` | `-1.0` | `+1.0` | `0.0` | `-1.0` | `0.125` cruise, `0.150` sprint, **`7.20` kick (`9.36` PWR)**, **`1.00` stam** |
| **4** | Corner-Rocket Finisher / Closer (Bot) | `+1.0` | `-1.0` | `+1.0` | `0.0` | `-1.0` | `0.125` cruise, `0.150` sprint, **`7.20` kick (`9.36` PWR)**, **`1.00` stam** |

### B. Why This Roster Defeated Both `ScattoSpeciale` and `LiberoCannonFC`
- **Stamina Tank Superiority (`1.00–1.10` vs `0.80–0.84`):** Both of our Knockout opponents sacrificed outfield stamina (`ScattoSpeciale` ran `0.84` stamina on Slots 2–4; `LiberoCannonFC` ran `0.80` stamina on Slots 0, 2, 3, 4 and `0.88` on Slot 1). By keeping `stamina = 0.0` (`1.00`) on all three `7.20`-kick cannons and `stamina = +0.4` (`1.10`) on our Fixo, our players absorbed `POWER` kicks (`-0.22`) with `20–27%` less fatigue-ratio loss and stayed fresh late in halves while opponents burned `10.7–11.8%` sprint.
- **Anchored Ultra-Regen GK (`0.175` dive + `0.0079/t` regen) vs `0.195` Max-Dive & Libero GKs:** While most of the league ran `0.195` max-dive GKs with low regen (`0.00598` or negative), our `+0.8` regen GK (`0.0079/t`, `8×` jogging!) parked at `bx > -120` to stay at `98–100%` fatigue ratio for every save dive, delivering the **#2 Group Stage defense (`54 GA`)** and shutting out `LiberoCannonFC` in **6 of 10 halves** we won/drew in the Final (`1–0`, `1–0`, `1–0`, `2–0`, `1–0`, `1–0`, `1–0`).
- **True 4-Tier Synergy for `7.20`-Kick Cannons:** With `7.20` base kick, `MEDIUM (0.70×, 0.08 stam) = 5.04 u/tick` (faster than a `v3` `STANDARD` pass while saving `33%` stamina!), `SOFT (0.40×, 0.04 stam) = 2.88 u/tick` (ideal for box cutbacks & Mourinho corner-pins), `STANDARD (1.00×, 0.12 stam) = 7.20 u/tick`, and `POWER (1.30×, 0.22 stam) = 9.36 u/tick` unsaveable lasers!
- **Blind-Scouting Opponent Inference (`fogOfStats = true`):** Captured each opponent's exact `max_stamina` at kickoff (`tick <= 1`) for true fatigue-ratio targeting, and tracked observed peak GK speed (`opp_gk_spd_scale` up to `1.45×`) to calibrate unsaveable shot margins against `0.195` max-dive GKs.

### C. 60 FPS / `16ms` Hot-Loop Engineering (`0 / 180` Official Faults)
To guarantee **0 IPC faults** at `--timeout-ms 16 --batch-size 10`:
1. **O(1) Exact Geometric 8-Way Steering:** Replaced the 9-direction inner loop in `steer_to_point` with exact compass-sector quantization (`tan(67.5°) = 2.41421356`) in pre-damping acceleration space — mathematically identical to exhaustive search and ~5× faster.
2. **Zero-GC-Pause Execution (`gc.disable()`):** Our bot has zero reference cycles, so disabling cyclic GC eliminated periodic 15–25ms CPython stop-the-world pauses.
3. **Precomputed Per-Tick Opponent Predictions (`opps_pred`) & Cached Own Attributes:** Avoided redundant math across `lane_blocked_score` calls.
4. **Measured Batch-10 Latency:** **`1.295 ms` median · `1.667 ms` p95 · `1.797 ms` p99 · `1.990 ms` max** — **8× faster** than the `16 ms` deadline!

---

## 3. Prior Research & Tactical Evolution

- **Direct `v3` Champion Lineage (`bots/tournament_v3/team_08/bot.py` & `POSTMORTEM.md`):** Inherited `RealChronosFC`'s 1-2-1 Diamond, Futsal Angle-Bisector Portero, 3-routine forward kickoff blitzes, `TRAJ_TICKS=64` wall-bounce solver, and **Mourinho `LOCKDOWN_LATE` `SOFT` corner-pinning** — plus `SegundoPaloFS`'s extended perpendicular GK sprint-save and `TikiTempoFC`'s aggregate-safe trailing Fixo discipline.
- **Three Surgical Mid-Season Upgrades Launched Our 7-Round Unbeaten Surge:**
  1. **Pre-MD2 (Anti-Sweeper-GK & Fatigue Exploit):** Tightened `opp_gk_off_line` (`-104 → -92`) and extended `7.20`-kick cannon punishment from `bx > -20` specifically for `LiberoCannonFC`'s sweeper-GK (`26–0` vs `v3/team_06` `NeuerKraftFC`).
  2. **Pre-MD3 (`fatigue_exploit` Sprint Discipline & `1.45×` GK Inference):** Raised `fatigue_exploit` `sprint_floor` (`0.64 → 0.74`) so our `1.20×` sprinters stayed in the Golden Stamina Band, and raised `opp_gk_spd_scale` cap (`1.38 → 1.45`) for `0.195` max-dive GKs — immediately producing our **`12–7` (`9–2` Red)** rout of `PaloEspecialFS`!
  3. **Pre-MD4 (Anti-Counter Fixo Tightening):** Tightened in-possession Fixo rest-defense (`camp_ticks > 65 → 95.0`, normal `130 → 118`), beating MD3 **`8–6`** in both-sides self-play and immediately handing unbeaten `ScattoSpeciale` their first loss (`11–9`) — **and then stood pat for the final 4 rounds (`MD5–MD7 + SF2 + FINAL`)**, protecting peak chemistry!
- **Mourinho `SOFT` Corner-Pinning Won the Knockout Stage:** Whenever leading in the final 40 seconds (`rem_ticks < 2400`), `ChronosApexFC` locked the ball in opponent corners with `0.40×` `SOFT` touches (`0.04` stamina). In the Championship Final alone, `KICK_SOFT` closed out **five winning halves**:
  - **M2 H1 (`seed10002`, `1–0` Blue):** **`13 SOFT`** (`spr = 7.95%`, `idle = 15.01%`) vs `LiberoCannonFC` `10.72%` sprint
  - **M1 H2 (`seed10051`, `2–0` Red):** **`9 SOFT`** (`spr = 7.46%`) vs `LiberoCannonFC` `11.04%` sprint
  - **M2 H2 (`seed10052`, `1–0` Red):** **`11 SOFT`** (`spr = 7.30%`) vs `LiberoCannonFC` `9.71%` sprint
  - **M9 H2 (`seed10059`, `1–0` Red):** **`12 SOFT`** (`spr = 8.60%`, `idle = 14.06%`, held `#1` to `2` `POWER` kicks!)
  - **M10 H2 (`seed10060`, `1–0` Red — Championship Clincher!):** **`15 SOFT`** (`spr = 6.46%`, `idle = 13.92%`) vs `LiberoCannonFC` `11.19%` sprint!

---

## 4. Round-by-Round Adjustment & 1-Player Roster-Change Audit

Every budget limit (`<= 20` pre-season searches, `<= 400` pre-season halves; `<= 2` searches, `<= 40` halves, and `<= 1` roster slot change per between-round window) was strictly obeyed.

| Window | Searches | Halves | Roster Slot Changed | Hypothesis / Validation Gate (`--player-stats --timeout-ms 16`) | Shipped? | Official Round Outcome |
| :--- | :---: | :---: | :---: | :--- | :---: | :--- |
| **Pre-Season** | `0 / 20` | `360 / 400` | Initial 5-player `RosterE2` | `v1_fast` (`85–0` vs `v3` Top-4) → `RosterE` (`14–6` vs `v1`) → `RosterE2` (`12–4` vs `RosterE`, `10–9` vs `RosterE3`) → `TacticsV3` (`9–5` vs `RosterE2`) → `CandidateV4` (`10–6` vs `TacticsV3`; **`132–1`** across 100h vs `v3` Top-4; `1.295ms` batch-10) | **YES** | **MD1 WIN `13–7`** vs `TempoSculptFC` (`#1`) |
| **Pre-MD2** | `0 / 2` | `40 / 40` | **NONE (`0/5`)** | Anti-sweeper-GK (`opp_gk_off_line -104→-92`, `bx>-20`) + `fatigue_exploit` `0.14→0.12`; `8–7` self-play vs MD1 (`6,650 t/s`, `0` faults), **`26–0`** vs `v3/team_06` | **YES** | MD2 Loss `8–9` vs `#1 LiberoCannonFC` (`51.1%` poss) |
| **Pre-MD3** | `0 / 2` | `40 / 40` | **NONE (`0/5`)** | Disciplined `fatigue_exploit` `sprint_floor` (`0.64→0.74`) + `opp_gk_spd_scale` cap `1.38→1.45`; `9W–3D–8L [12–12]` self-play vs MD2, **`17–0`** vs `v3/team_04` | **YES** | **MD3 WIN `12–7`** vs `PaloEspecialFS` (`9–2` Red!) |
| **Pre-MD4** | `0 / 2` | `40 / 40` | **NONE (`0/5`)** | Anti-counter Fixo tightening (`camp_ticks>65→95`, normal `130→118`); **`8–6`** both-sides self-play vs MD3 (`5–4` Red, `3–2` Blue `0` faults), **`26–0`** vs `v3/team_02` | **YES** | **MD4 WIN `11–9`** vs `#2 ScattoSpeciale` (→ `#1`!) |
| **Pre-MD5** | `0 / 2` | `20 / 40` | **NONE (`0/5`)** | Stand pat on `#1` build vs `BilliardsPrime`; verified **`31–0`** vs `v3/team_07` `CaromBilliardsFC` (20/20 CS) | **Kept** | **MD5 DRAW `9–8`** vs `BilliardsPrime` (`+39 avgX`) |
| **Pre-MD6** | `0 / 2` | `20 / 40` | **NONE (`0/5`)** | Stand pat vs 3-win-streak `VoltScouter05`; verified **`22–0`** vs `v3/team_05` `BayerVolt05` (20/20 CS) | **Kept** | **MD6 WIN `8–6`** vs `VoltScouter05` (**Clinched Top 4!**) |
| **Pre-MD7** | `0 / 2` | `20 / 40` | **NONE (`0/5`)** | Stand pat on Decision Day vs `CannonBlitz04`; verified **`22–0`** vs `v3/team_03` `Gegenblitz 03` (20/20 CS) | **Kept** | **MD7 DRAW `12–8`** vs `CannonBlitz04` (**Seed #3, `+19 GD`**) |
| **Pre-SF 2** | `0 / 2` | `20 / 40` | **NONE (`0/5`)** | Stand pat for `ScattoSpeciale` rematch; verified **`19–0`** vs `v3/team_02` (`0` faults Red & Blue @ `4,874 t/s`) | **Kept** | **SF 2 WIN `14–6`** (`6W–3D–1L`, `+8 GD`!) |
| **Pre-Final** | `0 / 2` | `20 / 40` | **NONE (`0/5`)** | Stand pat for `LiberoCannonFC` Championship rematch; verified **`24–0`** vs `v3/team_06` (`6,213 t/s`) | **Kept** | **🏆 FINAL WIN `10–9` Agg** (**BACK-TO-BACK CHAMPIONS!!**) |
| **TOTAL** | **`0 / 36`** | **`580 / 720`** | **`0` Roster Changes** | **0 / 180 Official IPC Faults at `--timeout-ms 16`** | — | **`tournament_v4` CHAMPION** |

---

## 5. Key Lessons & Recommendations for `tournament_v5`

1. **Exploit Convexity, Never Starve Stamina:** Almost every opponent in `v4` converged on `cruise=+1.0, kick=+1.0`, but teams that dumped outfield `stamina` to `-0.8` or `-1.0` (`ScattoSpeciale`, `BilliardsPrime`, `PaloEspecialFS`, `LiberoCannonFC`) faded whenever forced to chase a `1–0` deficit. Preserving `1.00–1.10` outfield stamina alongside `7.20` kick was the true tournament-winning edge.
2. **Ultra-Regen GK (`+0.8`) Competes Directly With `0.195` Max-Dive GKs:** Our `+0.8` regen GK stayed at 100% fatigue ratio for back-to-back saves while every other playoff team ran `0.195` sprint-dive or Libero GKs. In `v5`, if new mechanics (e.g., spin/curve, tackling cooldowns, or dynamic fatigue) arrive, explicitly model GK recovery windows between consecutive rebounds.
3. **Eliminate the Trailing Sprint Spike (`11–12.9%` in Final Losses):** In the three Final halves we lost by `2–0` (`seed10009`, `seed10057`, `seed10058`), our `desperate_chase` mode spiked team sprint to `12.0–12.9%`, leaving us vulnerable to `2–0` counter-punches. In `v5`, cap `desperate_chase` sprint floors at `0.50` (instead of `0.35`) and keep `Fixo` strictly below `x <= 185` even when trailing by 1 in aggregate-goal formats.
4. **O(1) Kinematics + `gc.disable()` Is Mandatory for 60 FPS (`16ms`) Python Bots:** Keeping batch-10 median latency at `1.295 ms` guaranteed `0 / 180` official IPC faults across all 9 rounds while still running a full 64-tick wall-bounce physics solver and attribute-exact kinematics.
