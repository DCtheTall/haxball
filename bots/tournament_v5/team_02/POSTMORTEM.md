# Tournament v5 Champion's Postmortem — `TrivelaScatto` (`team_02`)

**🏆 TOURNAMENT v5 CHAMPION (`--stamina --variable-kick --curve-shots --player-stats --timeout-ms 16`)**
- **Group Stage Finish:** **Seed #4** (`10 pts`, `3W–1D–3L`, **league-leading `90 GF`** – `80 GA`, **`+10 GD`**, `0 / 140` official IPC faults)
- **Semifinal 1 (`#1 vs #4`):** Upset Seed #1 **`MagnusScouter05` (`team_05`)** **`6W–2D–2L` [Agg `13–10`]** (`0 / 20` faults — completing a **2–0 season sweep** over Seed #1!)
- **🏆 Championship Final (`#3 vs #4`):** Avenged Matchday 1 (`8–15`) by defeating Seed #3 **`EnglishBilliardsFC` (`team_07`)** **`5W–3D–2L` [Agg `11–7`]** (`Red 5–3`, `Blue 6–4`, `0 / 20` faults) — rallying from `4–5` down with a `3–0` Match 6 blitz and back-to-back `1–0` clean sheets in Matches 9 & 10!
- **Full Tournament Record (9 Rounds · 90 Two-Half Matches · 180 Official Halves):** **`114 GF – 97 GA` (`+17 GD`)**, **`0 / 180` official IPC faults** at `--timeout-ms 16`!
- **Roster Stability:** **`0` roster changes all season** — our Pre-Season `R6` 6-stat zero-sum roster went wire-to-wire from Matchday 1 to the Championship Trophy!
- **Bot File:** [`bots/tournament_v5/team_02/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v5/team_02/bot.py) (Pure Python 3 stdlib, `1.07 ms` p50 batch-10 compute latency, up to `9,997 ticks/sec`).

---

## 1. Championship Arc & Round-by-Round Results

Starting `0–1` after a `8–15` Matchday 1 loss to `EnglishBilliardsFC` (where our initial build burned a league-worst `12.1%` sprint), `TrivelaScatto` shipped three surgical, strictly self-play-gated tactical upgrades across MD1–MD3 (`sprint discipline + MEDIUM pass economy` Pre-MD2, `curve stamina tuning` Pre-MD3, and `±60 sweet-spot Trivela curlers + anti-0.195 Fixo tightening` Pre-MD4) and then **stood pat for the final 5 rounds (`MD4–MD7 + SF1 + FINAL`)**, erupting for **`82 GF – 61 GA` (`+21 GD`)** across the final 120 official halves!

| Round | Opponent | Series (`W–D–L`) | Agg `GF–GA` | Red / Blue | `spr%` | `idle%` | `kicks/h` (`S / M / St / P`) | `curves/h` | Faults | Outcome |
| :---: | :--- | :---: | :---: | :---: | :-: | :-: | :---: | :-: | :-: | :--- |
| **MD 1** | `team_07` EnglishBilliardsFC | `1W–3D–6L` | `8–15` | `2–8 / 6–7` | `12.1%` | `12.7%` | `75.7` (`0.3 / 5.9 / 59.3 / 10.2`) | `2.1` | 0 | Loss (0 pts) · Diagnosed sprint bloat |
| **MD 2** | `team_05` MagnusScouter05 (#1) | **`6W–2D–2L`** | **`18–8`** | `9–6 / 9–2` | `10.0%` | `13.6%` | `80.8` (`3.2 / 9.4 / 59.1 / 9.1`) | `3.1` | 0 | **WIN (+3 pts)** · Upset MD1 leader |
| **MD 3** | `team_03` EffetBlitz03 (#2) | `2W–3D–5L` | `6–13` | `5–5 / 1–8` | `10.2%` | `13.0%` | `79.2` (`1.5 / 10.5 / 57.8 / 9.4`) | `2.5` | 0 | Loss (0 pts) · Found `±60` skip bug |
| **MD 4** | `team_08` ChronosMagnusFC (#1) | **`5W–3D–2L`** | **`16–6`** | `6–3 / 10–3` | `9.9%` | `13.1%` | `80.6` (`5.3 / 9.4 / 55.1 / 10.8`) | `2.8` | 0 | **WIN (+3 pts)** · 10-goal upset! |
| **MD 5** | `team_06` LiberoCurvaFC | **`4W–3D–3L`** | **`17–12`** | `8–7 / 9–5` | `10.2%` | `13.5%` | `79.5` (`3.4 / 11.1 / 55.3 / 9.7`) | `2.7` | 0 | **WIN (+3 pts)** · Surged to 3rd |
| **MD 6** | `team_04` EfectoPaloFS | `4W–1D–5L` | `11–12` | `6–6 / 5–6` | `10.3%` | `12.6%` | `75.9` (`1.9 / 8.8 / 54.6 / 10.7`) | `3.1` | 0 | Loss (0 pts) · 1-goal heartbreaker |
| **MD 7** | `team_01` CurvaTempoFC | `4W–2D–4L` | **`14–14`** | `7–4 / 7–10` | `10.2%` | `13.0%` | `80.5` (`2.5 / 11.1 / 57.7 / 9.2`) | `3.8` | 0 | **DRAW (+1 pt)** · **Clinched Seed #4!** |
| **SF 1** | `team_05` MagnusScouter05 (#1) | **`6W–2D–2L`** | **`13–10`** | `9–6 / 4–4` | `10.0%` | `13.0%` | `77.4` (`2.3 / 8.1 / 57.1 / 9.9`) | `3.7` | 0 | **ADVANCE** · 2–0 sweep of #1! |
| **FINAL** | `team_07` EnglishBilliardsFC (#3) | **`5W–3D–2L`** | **`11–7`** | `5–3 / 6–4` | `10.3%` | `12.8%` | `78.4` (`2.5 / 11.3 / 53.8 / 10.8`) | `3.1` | 0 | **🏆 CHAMPION** · Avenged MD1! |
| **TOTAL** | **9 Series (180 Halves)** | **`37W–22D–31L`** | **`114–97`** | **`+17 GD`** | — | — | **League-High `90 GF` Group Stage** | — | **0 / 180** | **🏆 `tournament_v5` CHAMPION** |

---

## 2. The Unchanged `R6` 6-Stat Zero-Sum Roster (Pareto Frontier Discovery)

Through a controlled **160-half Pre-Season Self-Play Roster Ladder** (`R1`–`R8`), we mapped the exact interior maximum of the 6-stat zero-sum hyperplane (`cruise, sprint, kick, stamina, regen, finesse`, sum = `0.0`):
- **`R6` (`stamina = +0.40, finesse = -0.40`) dominated every extreme and midpoint:** beat `R3` (`0.00/0.00`) **`17–10` (+7 GD)**, beat `R7` (`+0.75/-0.75`) **`17–14` (+3 GD)**, and beat `R8` (`+1.00/-1.00`) **`13–9` (+4 GD)**, while `R3` beat `R2` (`-0.60/+0.60`, `17–11`), `R1` (`15–10`), and `R4` (`18–12`).
- By mid-season, multiple rivals (`LiberoCurvaFC`, `EfectoPaloFS`) copied our exact `+0.40 / -0.40` archetype!

| Slot | Role | `cruise` | `sprint` | `kick` | `stamina` | `regen` | `finesse` | Sum | Resolved Physical Attributes |
| :-: | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :--- |
| **0** | **0.195 Ultra-Regen Portero (GK)** | `+1.00` | `+0.84` | `-1.00` | `-0.84` | `+1.00` | `-1.00` | `0.00` | Exact **`0.195` dive cap (`4.875 u/t`)** + **max `+1.00` regen (`0.0085/t`)**, `0.832` stam |
| **1** | **1.25-Stamina Cannon-Fixo** | `+1.00` | `-1.00` | `+1.00` | `+1.00` | `-1.00` | `-1.00` | `0.00` | `3.125` jog, `3.75` sprint, **`7.20` kick (`9.36` PWR)**, **`1.25` max stam** |
| **2** | **Trivela Midfield Engine** | `+1.00` | `-1.00` | `+1.00` | `+0.40` | `-1.00` | `-0.40` | `0.00` | `3.125` jog, `3.75` sprint, **`7.20` kick**, **`1.10` stam**, **`0.53` spin** (`~18°` bend) |
| **3** | **Trivela Wing Finisher (Top)** | `+1.00` | `-1.00` | `+1.00` | `+0.40` | `-1.00` | `-0.40` | `0.00` | `3.125` jog, `3.75` sprint, **`7.20` kick**, **`1.10` stam**, **`0.53` spin** (`~18°` bend) |
| **4** | **Trivela Wing Finisher (Bot)** | `+1.00` | `-1.00` | `+1.00` | `+0.40` | `-1.00` | `-0.40` | `0.00` | `3.125` jog, `3.75` sprint, **`7.20` kick**, **`1.10` stam**, **`0.53` spin** (`~18°` bend) |

### Why `R6` Won the Championship Final (`11–7`)
1. **`+32.6%` Outfield Stamina Tank Superiority:** In the Final, `EnglishBilliardsFC` fielded `3.432` combined outfield stamina (`1.00` Fixo, `0.832` Slot 2 `0.195` sprinter, `0.80` Slots 3–4 `+0.50` finesse wingers) against `TrivelaScatto`'s **`4.550`** combined outfield stamina (`1.25 + 3 × 1.10`). That endurance gap powered our **`10.8 POWER/h` vs `7.2 POWER/h`** (`+50%` more rocket shots!) and fueled our comeback from `4–5` down (`M6 3–0`, `M9 1–0`, `M10 1–0`).
2. **Exploiting `finesse = -1.00` on GK & Fixo:** Dumping `-1.00` finesse on Slot 0 unlocked **both** the `0.195` compound dive ceiling AND maximum `+1.00` idle regen (`0.0085/t`) simultaneously — holding `EnglishBilliardsFC` to `0.35 GA/half` (5 clean sheets in 10 Final matches!) and outlasting `MagnusScouter05`'s `-0.84` regen Libero GK in SF1.
3. **Strict Self-Play Gates Prevented Mid-Season Traps:** We tested both a `0.195` Slot 2 glass-cannon sprinter (Pre-MD4: `7–11` FAIL) and a `7.20`-kick `-0.84`-regen Slot 0 GK (Pre-SF: `13–13` FAIL), rejecting both to keep our unbeaten-chemistry `R6` roster intact across all 9 rounds (`0` roster changes!).

---

## 3. Mastering 2D Magnus Curve Shots, `ballOmega`, & 16ms 60 FPS Engineering

- **Exact Red/Blue Symmetry Under X-Mirroring:** Because HaxBall uses Y-down coordinates and `v_perp = (-vy, vx)`, mirroring `x -> -x` requires negating **both** incoming `ballOmega` and outgoing `curves` for Blue (`team == 1`). Getting this sign transformation exact on Day 1 made `TrivelaScatto` deadly on both sides (`Blue 10–3` vs `ChronosMagnusFC`, `Blue 9–2` vs `MagnusScouter05`, `Blue 6–4` in the Final).
- **Exact Stage 3–5 Magnus + Wall-English Trajectory Predictor:** Our in-place `_traj_x/_y/_vx/_vy` buffer integrates `0.015` Magnus lateral force, `0.08` wall/post spin english, `0.50` bounce spin retention, and `0.985` spin damping directly into our `0.195` GK's `shot_threat` dive horizon and angle-bisector lead — neutralizing high-volume curlers (`CurvaTempoFC` `17.6/h`, `MagnusScouter05` `8.3/h`, `EnglishBilliardsFC` `5.7/h`).
- **Disciplined *Trivela* Shot Solver (`choose_trivela_shot`):** Evaluates `(0, -60, 60, -100, 100)` with exact linear-first stamina priority, `0.25×` spin carryover, curved-arc blockage checking, and `POWER+curve` vs `STD+curve` fallback. Strictly gating non-zero curves (`bx > 180`, `blk < 0.42`, open angle/unsaveable) eliminated midfield stamina waste while letting `0.53`-spin `±60` curlers bend around blockers and keepers on fast counters.
- **Anti-`0.195` Fixo Tightening (Pre-MD4):** Tightening `fixo_max_x` (`125 -> 108`, `88 -> 78`, `55 -> 50`) neutralized `0.195`-cap (`4.875 u/tick`) counter-sprinters across both `ChronosMagnusFC` (`16–6`) and `EnglishBilliardsFC` (`11–7`).
- **True 60 FPS (`16 ms`) Real-Time Architecture (`0 / 180` Official Faults):** O(1) octant PD steering (`tan(67.5°)`), O(1) closed-form uncurved ray fast path, `gc.disable()` + `reset_matches` collection, `MIRROR_LUT`, cached own `attributes`, and sparse `"curves"` omission on straight ticks achieved **`1.07 ms` median batch-10 compute latency** and **`9,997 ticks/sec`** peak throughput!

---

## 4. Round-by-Round Adjustment & Budget Audit

Every rule (strict code isolation, `<= 1` roster slot change per window, `<= 20` pre-season / `<= 2` per-window `search_web` calls, `<= 400` pre-season / `<= 40` per-window simulated halves) was strictly obeyed:

| Window | Searches | Halves | Roster Slot Changed (`<= 1`) | Hypothesis & Validation Gate (`--timeout-ms 16`) | Shipped? | Official Outcome |
| :--- | :-: | :-: | :---: | :--- | :-: | :--- |
| **Pre-Season** | `0 / 20` | `350 / 400` | Initial `R6` (5 slots) | 160h Roster Ladder (`R6` beat `R3` `17–10`, `R7` `17–14`, `R8` `13–9`); `v3` curve gating (`14–7` vs `v4/team_02`, `13–10` vs `v4/team_08`, `0` faults @ `4,520 t/s`) | **YES** | MD1 Loss `8–15` vs `EnglishBilliardsFC` |
| **Post-MD1** | `0 / 2` | `40 / 40` | **NONE (`0/1`)** | Sprint discipline (`12.1% -> ~10.0%`), wider `7.20` `MEDIUM` pass range, curve trigger tuning; `12–11` vs MD1 (`6,010 t/s`), **`19–8`** vs `v4/team_08` (`0` faults) | **YES** | **MD2 WIN `18–8`** vs #1 `MagnusScouter05` |
| **Post-MD2** | `0 / 2` | `40 / 40` | **NONE (`0/1`)** | Tighter Primary sprint & lower curve stam penalty (`18->10`); **`11–8`** (+3 GD) vs MD2 (`6,028 t/s`) | **YES** | MD3 Loss `6–13` vs `EffetBlitz03` |
| **Post-MD3** | `0 / 2` | `40 / 40` | **NONE (`0/1`)** | Rejected Slot 2 `0.195` (`7–11` FAIL); shipped **`MD4_tact`** (`±60` curve order + anti-`0.195` Fixo): **`16–9`** (+7 GD, won both sides!) vs MD3 | **YES** | **MD4 WIN `16–6`** vs #1 `ChronosMagnusFC` |
| **Post-MD4** | `0 / 2` | `20 / 40` | **NONE (`0/1`)** | Stood pat on `16–6` build; verified **`15–8`** vs `v4/team_06` | **Kept** | **MD5 WIN `17–12`** vs `LiberoCurvaFC` |
| **Post-MD5** | `0 / 2` | `20 / 40` | **NONE (`0/1`)** | Stood pat on 2-win streak; verified **`11–6`** vs `v4/team_04` | **Kept** | MD6 Loss `11–12` vs `EfectoPaloFS` |
| **Post-MD6** | `0 / 2` | `20 / 40` | **NONE (`0/1`)** | Stood pat for Decision Day; verified **`23–3`** (`13W–7D–0L`) vs `v4/team_01` | **Kept** | **MD7 DRAW `14–14`** → **Clinched Seed #4!** |
| **Pre-SF 1** | `0 / 2` | `40 / 40` | **NONE (`0/1`)** | Rejected Slot 0 `7.20`-kick GK (`13–13` FAIL); stood pat & verified **`16–7`** vs `v4/team_05` (`8,468 t/s`, `0` faults) | **Kept** | **SF1 WIN `13–10`** vs #1 `MagnusScouter05` |
| **Pre-Final** | `0 / 2` | `20 / 40` | **NONE (`0/1`)** | Stood pat on `R6` + `MD4_tact`; verified **`21–9`** vs `v4/team_07` (**`9,997 t/s`**, `0` faults) | **Kept** | **🏆 FINAL WIN `11–7`** vs `EnglishBilliardsFC`! |
| **TOTAL** | **`0 / 36`** | **`590 / 720`** | **`0` Roster Changes** | **`0 / 180` Official IPC Faults at `--timeout-ms 16`** | — | **🏆 `tournament_v5` CHAMPION** |

---

## 5. Key Takeaways for `tournament_v6`

1. **Stamina Tanks With Threshold Spin (`+0.40 / -0.40`) Beat High-Finesse Glass Cannons:** In a 6-stat zero-sum economy, `stamina` compounds on every single tick (both movement and kick fatigue curves), whereas `0.53` spin (`finesse = -0.40`) already crosses the geometric threshold needed to bend shots around keepers.
2. **Dumping One Low-ROI Stat on Specialists Breaks Old Trade-Offs:** Setting `finesse = -1.00` on GK and Fixo unlocked a `0.195` max-dive + `+1.00` max-regen GK and a `1.25`-stamina `7.20`-kick Fixo — both of which became mandatory league-wide templates by MD5.
3. **Never Neglect Curved-Shot Selection Order & Gating:** Fixing a single 3-line ordering bug (`±60` evaluated before early-exit) plus anti-`0.195` Fixo tightening produced a `+7 GD` self-play jump and launched our `71–54` + `11–7` Championship surge.
4. **Stand Pat Once Chemistry Peaks:** Disciplined self-play gating saved us from two tempting but negative-EV roster pivots (Pre-MD4 Slot 2 `0.195` and Pre-SF Slot 0 Libero GK), allowing us to carry peak consistency and `0 / 180` faults all the way to the trophy.
