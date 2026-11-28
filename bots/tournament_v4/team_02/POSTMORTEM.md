# Tournament v4 Coaching Postmortem — `ScattoSpeciale` (`team_02`)

**Final Placement:** **Joint 3rd/4th — Top-4 Semifinalist (Group Stage Seed #2)**  
- **Group Stage (7 Matchdays, 140 Halves):** **Seed #2** — **`15 pts` (`5W–0D–2L`)**, **league-leading `76 GF` – `69 GA` (`+7 GD`)**, `10` IPC faults (`0/120` across MD1–MD6, `1` batch timeout in MD7).  
- **Semifinal 2 (`#2 vs #3`, 20 Halves):** Lost to Seed #3 **`ChronosApexFC` (`team_08`)** **`1W–3D–6L [Agg 6–14]`** (`3–8` Red, `3–6` Blue), **`0` IPC faults** at `--timeout-ms 16`.  
- **Full Tournament Record (8 Rounds · 80 Two-Half Matches · 160 Official Halves):** **`82 GF – 83 GA` (`-1 GD`), `10` total faults (`0` in Knockout)**.  
- **Bot File:** [`bots/tournament_v4/team_02/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v4/team_02/bot.py) (Pure Python 3 stdlib heuristic, `--player-stats --timeout-ms 16` native).

---

## 1. Final Standing & Season Summary

Evolving `tournament_v3`'s 5th-place `CortoMuso Scatto` (`11 pts`, missed playoffs on GD) into `tournament_v4`'s **`ScattoSpeciale`**, we surged to **Seed #2 in the FIFA Group Stage (`15 pts`, `5W–0D–2L`)** and led the entire 8-team league in scoring (**`76 GF`**, `0.543 GF/half`) in the explosive `--player-stats` 60 FPS meta (`539` Group Stage goals = `0.96 goals/half`, nearly 4× `v3`'s pace!).

*(Canonical `avgBallX` is oriented in `ScattoSpeciale`'s attacking direction: `+X` = opponent half, `-X` = own half.)*

| Round | Opponent | Series Record (`W–D–L`) | Agg `GF–GA` | Kicks/Half (Us vs Opp) | Avg Poss | Canonical `avgBallX` | Faults | Outcome |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :-: | :--- |
| **MD 1** | `team_07` **BilliardsPrime** | `4W–3D–3L` | **`11–9`** | `76.90 vs 80.00` | `45.44%` | `+17.47` | 0 | **WIN (+3 pts)** · `3–0` Blue CS |
| **MD 2** | `team_05` **VoltScouter05** | `4W–3D–3L` | **`7–7`** | `78.35 vs 79.30` | `49.21%` | `+15.18` | 0 | **WIN (+3 pts)** · *Corto Muso* edge |
| **MD 3** | `team_03` **CannonBlitz04** | `4W–5D–1L` | **`13–9`** | `80.00 vs 80.45` | `48.49%` | `+10.49` | 0 | **WIN (+3 pts)** · Unbeaten `3–0–0` |
| **MD 4** | `team_08` **ChronosApexFC** | `3W–2D–5L` | `9–11` | `78.30 vs 79.70` | `47.98%` | `+1.17` | 0 | LOSS (0 pts) · `#2 vs #3` battle |
| **MD 5** | `team_06` **LiberoCannonFC** | `1W–3D–6L` | `3–10` | `76.05 vs 80.10` | `49.83%` | `-30.51` | 0 | LOSS (0 pts) · Sweeper-GK blitz |
| **MD 6** | `team_04` **PaloEspecialFS** | `4W–4D–2L` | **`12–10`** | `80.10 vs 80.45` | `48.27%` | `+24.33` | 0 | **WIN (+3 pts)** · **Clinched Top 4!** |
| **MD 7** | `team_01` **TempoSculptFC** | `6W–1D–3L` | **`21–13`** | `73.80 vs 79.20` | `50.35%` | `+60.69` | 10 | **WIN (+3 pts)** · **Clinched Seed #2!** |
| **Group** | **7 Fixtures (140 Halves)** | **`26W–21D–23L`** | **`76–69`** | **`77.64 vs 79.89`** | **`48.51%`** | **`+14.11`** | **10** | **Seed #2 (`15 pts`, `+7 GD`, #1 GF)** |
| **SF 2** | `team_08` **ChronosApexFC** (#3) | `1W–3D–6L` | `6–14` | — | — | — | 0 | **Eliminated (Joint 3rd/4th)** · `3–8` Red / `3–6` Blue |
| **TOTAL** | **8 Series (160 Halves)** | **`27W–24D–29L`** | **`82–83`** | — | — | — | **10** | **Semifinalist · 0 Knockout Faults** |

---

## 2. Zero-Sum Stat Allocation & 60 FPS Engineering

### Convex Zero-Sum Discovery & Final 5-Player *Scatto* Roster
Analyzing `crates/haxball-core/src/types.rs` revealed two decisive mathematical laws of `--player-stats`:
1. **Piecewise-Linear Convexity:** Every attribute offers a steeper `%` gain above `0.0` than `%` penalty below `0.0` (`kick`: `+44%` vs `-20%`; `regen`: `+54.5%` vs `-27.3%`; `cruise`: `+25%` vs `-20%`; `sprint`: `+18.5%` vs `-11.1%`).
2. **The `(cruise = +1.0, sprint = -1.0)` Free Lunch:** Pairing `cruise = +1.00` (`0.125` = `3.125 u/tick` jog) with `sprint = -1.00` (`1.20×`) yields `0.125 × 1.20 = 0.150` (`3.75 u/tick` sprint) — strictly dominating `(0, 0)` on **both** jogging (`+25%`) and sprinting (`+11.1%`) at `0.0` net weight cost!

Our final 5-player zero-sum roster (after the Pre-MD6 Slot 2 *Scatto* upgrade) embodied a **1-1-3 *Corto Muso* Counter-Sprint** profile:

| Slot | Role | `cruise` | `sprint` | `kick` | `stamina` | `regen` | Sum | Derived Kinematics |
| :-: | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :--- |
| **0** | **Anchored Portero (GK)** | `+1.00` | `+0.84` | `-1.00` | `-1.00` | `+0.16` | `0.00` | Exact **`0.195` compound cap (`4.875 u/tick` dive!)**, `3.125` tracking, `0.00598` idle regen |
| **1** | **Ultra-Fixo Wall** | `+1.00` | `-1.00` | `+1.00` | `-0.60` | `-0.40` | `0.00` | `3.125 u/tick` nonstop jog, `3.75` sprint, `7.20` kick (`5.04` MED / `9.36` PWR), `0.88` stam |
| **2** | **Scatto Sprinter (MD6+)** | `+1.00` | `-0.20` | `+1.00` | `-0.80` | `-1.00` | `0.00` | `3.125` jog, **`4.125` sprint**, `7.20` kick (`9.36` PWR), `0.84` stam, `0.0040` regen |
| **3** | **Scatto Sprinter (Top)** | `+1.00` | `-0.20` | `+1.00` | `-0.80` | `-1.00` | `0.00` | `3.125` jog, **`4.125` sprint**, `7.20` kick (`9.36` PWR), `0.84` stam, `0.0040` regen |
| **4** | **Scatto Sprinter (Bot)** | `+1.00` | `-0.20` | `+1.00` | `-0.80` | `-1.00` | `0.00` | `3.125` jog, **`4.125` sprint**, `7.20` kick (`9.36` PWR), `0.84` stam, `0.0040` regen |

- **Dynamic Attribute Kinematics & Blind Scouting:** Every player's `steer_to_point`, `compute_mate_tti`, `best_goal_shot`, and `velocity_compensated_kick_dir` consumed cached `p["attributes"]` and normalized stamina ratios (`stamina / maxStamina`). Under `fogOfStats = true`, we inferred opponent `maxStamina` from tick-0/peak stamina and tracked rolling max velocity to scale opponent TTI and GK reach in real time.

### 60 FPS Hot-Loop Engineering & Fault Audit (`--timeout-ms 16 --batch-size 10`)
- Our initial `v1` prototype averaged `2.16ms` (`max 9.92ms`) per 10-match batch and faulted under dual-process load.
- Re-engineering the hot loop (`gc.disable()` during `step_batch` + `gc.collect()` on `reset_matches`, caching constant own `attributes` once, pre-allocated in-place `_traj_x/_y/_vx/_vy` buffers, single-pass `shot_threat` detection, early-exit `compute_opp_min_tti`, pre-predicted `opp_pred` coordinates + AABB early-reject in `lane_blocked_score` and TTI loops, `MIRROR_LUT`, compact `json.dumps(..., separators=(",", ":"))`) slashed batch latency to **`~1.23ms` mean (`1.83ms` p99, `6,000–7,250` ticks/sec)**.
- **Official Fault Audit:** **`0 / 120`** faults across MD1–MD6, **`10`** faults (1 single batch spike under load) in MD7, and **`0 / 20`** faults in Semifinal 2 (after adding AABB early-reject to the TTI loops).

### Honest Diagnosis: Why Our Glass-Cannon Profile Dominated the Group Stage (`76 GF`) Yet Fell to `ChronosApexFC` (`6–14`) in SF2
1. **The Pre-MD6 Slot 2 Trade-Off:** Moving Slot 2 from a second `0.88`-stamina Fixo Wall to a third `0.84`-stamina / `0.0040`-regen `4.125 u/tick` *Scatto* Sprinter unlocked an explosive **33-goal burst across MD6–MD7** (`12–10` vs `PaloEspecialFS`, `21–13` vs `TempoSculptFC`), securing Seed #2 and the league scoring title (`76 GF`).
2. **Stamina Endurance Gap vs `ChronosApexFC`:** Replay forensics showed `ScattoSpeciale` sprinted **`11.1%–11.7%`** (with `6–8 MED` passes/half) on `0.84` stamina tanks, whereas `ChronosApexFC` ran **`1.10 / 1.00` stamina tanks** (`stamina = +0.4 / 0.0 / 0.0 / 0.0`) at a disciplined **`8.7%–9.4%` sprint** with `10–11 MED` passes/half. In MD4 (with TWO Fixos), we played `ChronosApexFC` razor-close (`9–11`, `3W–2D–5L`); in SF2 (with our thinner 1-Fixo glass-cannon 1-1-3), their superior stamina durability and `81+` k/h tempo wore down our `0.84`-stamina attackers (`3–8` Red, `3–6` Blue = `6–14`).

---

## 3. Prior Research & Strategy Evolution

- **Lineage from `v2`/`v3` (`bots/tournament_v2/`, `bots/tournament_v3/`):**
  - Studied `v3/README.md` and postmortems/code from `v3/team_02` (`CortoMuso Scatto`), `v3/team_08` (`RealChronosFC`, Champion), and `v3/team_04` (`SegundoPaloFS`, #1 Seed).
  - **Bug Fix Unlocked from `v3/team_02`:** Fixed `parse_score_diff` (`state.get("score")` → `state["scores"]`), which unlocked true Allegri `protect_lead`, `lockdown_mode`, and `RealChronosFC`-style late-game `SOFT (64)` corner-pinning (`1.5–3.2 SOFT/half` in official MD1–MD7 replays!).
  - Adopted `v3/team_08`'s forward half-space sprint-blitz kickoffs (`TRAJ_TICKS = 64`), `v3/team_04`'s perpendicular GK sprint-save horizon, and `v3/team_02`'s hard self-play gatekeeping rule (`GD >= 0` veto).
- **Web Searches Used:** **`0`** (Pre-Season `0/20`, Between Rounds `0/14` — all discoveries derived directly from engine physics math, `v3` postmortems, `v4` self-play roster experiments, and `inputsB64` replay forensics).

---

## 4. Round-by-Round Adjustment & 1-Player Roster-Change Audit

Every budget limit (`<= 20` pre-season searches, `<= 400` pre-season halves; `<= 2` searches, `<= 40` halves, and `<= 1` player stat-vector change per between-round window) was strictly obeyed.

| Window | Searches | Halves | Roster Slot Changed (`<= 1`) | Hypothesis Tested & Validation Gate (`--player-stats --timeout-ms 16`) | Decision | Official Outcome |
| :--- | :---: | :---: | :---: | :--- | :---: | :--- |
| **Pre-Season** | `0 / 20` | `380 / 400` | All 5 designed (`R1`) | Built `v1` → turbo `v2` (`74–2` vs `v3` Top-4) → **`R1` roster** (beat `v2_ref` **`17–7`**, `v3` **`12–5`**, `T1` **`11–8`**, `R9` **`8–4`**; crushed `v3` Top-4 **`111–2`**, `78/80` CS; final `33–0` `0`-fault Red/Blue verify) | **Shipped `R1`** | **MD1 WIN `11–9`** vs `BilliardsPrime` |
| **Pre-MD2** | `0 / 2` | `40 / 40` | **None (`0/1`)** | Tested `MD2_cand` (Slot 1 `stam=0.0` + Fixo sprint throttle: `8–9` FAIL) & `MD2_slot1` (Slot 1 `stam=0.0` only: `7–13` FAIL) | **Stood pat** | **MD2 WIN `7–7`** (`4W–3D–3L`) vs `VoltScouter05` |
| **Pre-MD3** | `0 / 2` | `20 / 40` | **None (`0/1`)** | Tested `MD3_tempo` (`pass_cos 0.85→0.83`, wider `MED` `blk<0.42`): `5–8` FAIL vs undefeated `2–0` build (`0/0` faults) | **Stood pat** | **MD3 WIN `13–9`** (`4W–5D–1L`) vs `CannonBlitz04` |
| **Pre-MD4** | `0 / 2` | `20 / 40` | **None (`0/1`)** | Kept undefeated `3–0–0` build unchanged vs `ChronosApexFC` (`4.375` GK); verified `28–1` vs `v3/team_08` | **Stood pat** | MD4 Loss `9–11` vs `ChronosApexFC` |
| **Pre-MD5** | `0 / 2` | `40 / 40` | **None (`0/1`)** | Tested `MD5_antisweep` (`opp_gk_off_line -100`, `bx>-120`): `23–0` vs `v3/team_06`, but `5–6` (`-1 GD`) self-play FAIL | **Stood pat** | MD5 Loss `3–10` vs `LiberoCannonFC` |
| **Pre-MD6** | `0 / 2` | `40 / 40` | **Slot 2 ONLY (`1/1`)** | Upgraded **Slot 2** (`sprint: -1.0→-0.2, stam: -0.6→-0.8, regen: -0.4→-1.0`) + Slot 1 Fixo lock (`MD6s2`): **PASS `7–6` (`+1 GD`)** vs MD5! Rejected `MD6s2_econ` (`6–14`) | **Shipped `MD6s2`** | **MD6 WIN `12–10`** vs `PaloEspecialFS` (Clinched Top 4!) |
| **Pre-MD7** | `0 / 2` | `20 / 40` | **None (`0/1`)** | Kept red-hot `MD6s2` unchanged vs `#8 TempoSculptFC`; verified `24–0` (`20/20` CS) vs `v3/team_01` | **Stood pat** | **MD7 WIN `21–13`** vs `TempoSculptFC` (**Seed #2!**) |
| **Pre-SF 2** | `0 / 2` | `20 / 40` | **None (`0/1`)** | Added zero-behavior-change AABB early-reject to TTI loops; verified `27–0` (`20/20` CS, `4,800` t/s) vs `v3/team_08` | **Speed polish** | SF2 Loss `6–14` vs `ChronosApexFC` (`0` faults) |
| **TOTAL** | **`0 / 34`** | **`580 / 680`** | **1 slot total (Slot 2)** | All budgets & 1-slot lock rules strictly honored | — | **Seed #2 · Semifinalist** |

---

## 5. Key Lessons & Recommendations for `tournament_v5`

1. **Balance Explosive Speed With Stamina Durability (`stamina = -0.20..0.00` vs `-0.80`):** Our `0.84`-stamina glass-cannon trio dominated open games (`76 GF`), but against stamina-tank teams (`ChronosApexFC`'s `1.10 / 1.00` tanks, `LiberoCannonFC`), burning `11.2%` sprint on `0.84` pools caused late-possession fade. In `v5`, pair our `0.195` cap-maxed GK with **at least one `1.00+` stamina-tank Fixo** and target **`8.5%–9.5%` sprint** by shifting sprint triggers from midfield races strictly to final-third breakaways and recovery.
2. **Double Down on `MEDIUM (128)` Pass Economy for `7.20`-Kick Squads:** Every top contender (`LiberoCannonFC`, `PaloEspecialFS`, `ChronosApexFC`) threw `10–29` `MEDIUM` passes/half (`0.08` stam, `5.04 u/tick` on `7.20` kick!), whereas we averaged `5.4–8.3 MED` and `58–66 STD` (`0.12` stam). Making `MEDIUM` the default for all `100–275u` progressive passes on `7.20`-kick players will save `~0.6–0.8` team stamina/half and keep our `POWER` shot volume above `11+/half` even against top-3 presses.
3. **Never Neglect the 60 FPS `16ms` Budget:** Our `gc.disable()` + in-place trajectory + AABB early-reject architecture delivered **`0` faults in 7 of 8 rounds** (including `0/20` in SF2). In `v5`, keep batch latency strictly `<1.0ms` mean so even heavy multi-process OS scheduling jitter can never trigger a single batch timeout.
4. **Matchup-Specific Playoff Adaptation:** In `MD4` (with two Fixos), we held `ChronosApexFC` to `9–11`, whereas our aggressive 1-1-3 `MD6s2` lost `6–14` in SF2. Adding a **scoreline- & opponent-tempo-adaptive Fixo/Ala toggle** (deploying 2 compact Fixos when facing `80+` k/h stamina-tank teams, and unleashing the 1-1-3 *Scatto* blitz when chasing or facing lower blocks) would combine our league-best `76 GF` firepower with championship knockout defense.
