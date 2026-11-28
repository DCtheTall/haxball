# Tournament v4 Coaching Postmortem — `TempoSculptFC` (`team_01`)

**Tournament:** `tournament_v4` — Zero-Sum Player Stat Customization & 60 FPS Edition (`huge` `1500×640`, 5v5, `--player-stats --timeout-ms 16 --jitter 15`)  
**Final Finish:** **8th Place** — **`3 pts` (`1W–0D–6L` in series)** · **`59 GF – 101 GA` (`-42 GD`)** · **Highlighted by our MD5 upset victory over `PaloEspecialFS` (`3W–5D–2L [8–8]`)**  
**Reliability:** **`0` IPC Faults across all `140` official tournament halves (`0 / 140`)** at `--timeout-ms 16 --batch-size 10` (`~0.59 ms` pure-Python batch latency)  
**Bot File:** [`bots/tournament_v4/team_01/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v4/team_01/bot.py) (Pure Python 3 stdlib, 14 iterations `v1`–`v14`)

---

## 1. Executive Summary & Full Group Stage Telemetry

Across **7 FIFA Group Stage Matchdays (`70` two-half matches / `140` total 3-minute halves)** under `--player-stats --timeout-ms 16 --jitter 15`, **`TempoSculptFC`** posted **`1W–0D–6L` (`3 pts`, `59 GF – 101 GA`, `-42 GD`)** with **`0` IPC faults across all 140 official halves**. While our pre-season build (`v9`) annihilated all four `tournament_v3` Top-4 bosses (`98–3` over 80 halves, and `51–0` with `40/40` clean sheets in final 40-half verification against `v3` Champion `RealChronosFC` and Runner-Up `SegundoPaloFS`), the true `v4` meta—defined by **`3–4` outfielders running `kick = +1.00` (`7.20` base, `9.36` POWER)**, **ceiling-maxed `0.195` reflex GKs**, and **`15–29` `MEDIUM (128)` passes per half**—exposed three structural flaws in our early roster and midfield progression.

*(Canonical `avgBallX` is oriented in `TempoSculptFC`'s attacking direction: `+X` = opponent half, `-X` = own half.)*

| Round | Opponent | Series Outcome | Red Half (`GF–GA`) | Blue Half (`GF–GA`) | Aggregate (`GF–GA`) | Avg Poss (Us) | Kicks/Half (Us vs Opp) | Canonical `avgBallX` | Faults |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **MD 1** | `team_08` **ChronosApexFC** | Loss (`0 pts`, `2W–2D–6L`) | `3–5` | `4–8` | `7–13` | `47.2%` | `81.5 vs 77.5` | `-108.5` | `0` |
| **MD 2** | `team_07` **BilliardsPrime** | Loss (`0 pts`, `2W–3D–5L`) | `2–8` | `6–8` | `8–16` | `46.6%` | `81.6 vs 80.3` | `-35.1` | `0` |
| **MD 3** | `team_06` **LiberoCannonFC** | Loss (`0 pts`, `2W–4D–4L`) | `4–5` | `6–8` | `10–13` | `48.3%` | `81.0 vs 76.7` | `-66.6` | `0` |
| **MD 4** | `team_05` **VoltScouter05** | Loss (`0 pts`, `0W–5D–5L`) | `2–6` | `3–7` | `5–13` | `47.2%` | `80.5 vs 79.8` | `-98.1` | `0` |
| **MD 5** | `team_04` **PaloEspecialFS** | **WIN (`3 pts`, `3W–5D–2L`)** | `3–5` | **`5–3`** | **`8–8`** | `48.7%` | `80.5 vs 78.1` | `-24.8` | `0` |
| **MD 6** | `team_03` **CannonBlitz04** | Loss (`0 pts`, `1W–2D–7L`) | `4–9` | `4–8` | `8–17` | `48.1%` | `81.6 vs 77.1` | `-74.3` | `0` |
| **MD 7** | `team_02` **ScattoSpeciale** | Loss (`0 pts`) | `9–11` | `4–10` | `13–21` | `49.7%` | `79.2 vs 73.8` | `-60.7` | `0` |
| **TOTAL** | **7 Opponents (140 Halves)** | **8th (`3 pts`, `1W–0D–6L`)** | **`27–49`** | **`32–52`** | **`59–101` (`-42`)** | **`48.0%`** | **`80.8 vs 77.6`** | **`-66.9`** | **`0`** |

### Total Budget Usage Summary (100% Strictly Within All Limits)
- **Pre-Season:** **`0 / 20`** web searches · **`400 / 400`** simulated 3-minute halves.
- **Between-Round 10% Adjustment Windows (`Pre-MD2` through `Pre-MD7`):** **`0 / 12`** web searches · **`220 / 240`** simulated halves (`40` Pre-MD2, `40` Pre-MD3, `40` Pre-MD4, `40` Pre-MD5, `20` Pre-MD6, `40` Pre-MD7 — every window strictly `<= 40` halves and `<= 1` player stat vector modified).

---

## 2. Zero-Sum Player Stat Allocation & 60 FPS Engineering

### A. What We Got Right
1. **The `cruise = +1.00, sprint = -1.00` Mathematical Arbitrage:** We immediately identified the convex kink in the piecewise-linear attribute curves: `cruise = +1.00` yields `0.125` accel (`+25%` nonstop while jogging/recovering), while `sprint = -1.00` only reduces `sprint_mult` from `1.35x → 1.20x` (`-11.1%`), leaving sprint accel at `0.150` (`+11%` faster than baseline `0.135`!) for `0.00` net stat budget.
2. **Sub-1ms 60 FPS Pure-Python Engineering (`0 / 140` Official Faults):**
   - Early pre-season runs hit `1.99 ms` per 10-match batch (`cProfile` showed `compute_tti` consumed 36% of total CPU).
   - We engineered an **early-exit, step-4 binary-refined `compute_tti`**, cached static `attributes` once per match (`mem.own_attrs`), pre-projected `opps_pred` once per tick, inlined `clamp`, and added `gc.disable()` (safe with `__slots__` and zero circular references).
   - Batch latency dropped **3.36×** from `1.990 ms → 0.592 ms` (`16,901 ticks/sec` theoretical, `7,899–8,512 ticks/sec` live), delivering **`0` IPC faults across all 140 official tournament halves** at `--timeout-ms 16 --batch-size 10`.
3. **Methodical 1-Slot Mid-Season Upgrades (Slots 2, 3, and 1):**
   - Using our 1-player-per-window roster rule, we upgraded our outfield firepower step-by-step from `1` cannon in MD1 (`Slot 4`) to `2` cannons in MD2 (`Slot 2`), `3` cannons in MD3 (`Slot 3`), and all `4` outfield cannons in MD7 (`Slot 1`), which lifted our scoring from `7–8 GF/series` in MD1–MD2 up to `10 GF` vs #1 `LiberoCannonFC` in MD3 and `13 GF` (`9–11` Red half!) vs #3 `ScattoSpeciale` in MD7.

### B. Honest Diagnosis: Why We Finished 8th (`59–101`, `-42 GD`)
1. **Under-Gunned Early Outfield (`MD1–MD2`) & Sub-Ceiling, Low-Regen GK (`Slot 0`) All Season:**
   - We entered MD1 with conservative outfield kick weights (`Slot 1: +0.50`, `Slot 2: +0.50`, `Slot 3: +0.70`, `Slot 4: +1.00`), while top contenders (`ChronosApexFC`, `LiberoCannonFC`, `PaloEspecialFS`, `ScattoSpeciale`) started Day 1 with **`3` or `4` players at `kick = +1.00` (`7.20` base, `9.36` POWER)**. Because the roster-lock rule only allowed 1 player change per round, it took us until MD3–MD7 to catch up in team firepower.
   - More critically, our **Slot 0 Anchored GK** stayed at `{"cruise": 0.90, "sprint": 0.80, "kick": 0.00, "stamina": -0.80, "regen": -0.90}` (`0.1225` cruise, `0.1899` sprint, `0.00415` regen) all season—while nearly every other team ran the **exact `0.195` ceiling GK (`cruise +1.00, sprint +0.84`)** AND dumped `kick = -1.00` to buy **`regen = +0.16` (`0.0060/tick`)**! Because our GK had `kick = 0.00` instead of `-1.00`, we left both ceiling dive speed (`0.195`) AND fast GK idle recovery (`+0.16` regen) on the table, contributing directly to conceding **`101 GA` (`0.721 GA/half`)**.
2. **Chronic Negative Territory (`avgBallX = -66.9` Across All 7 Matchdays) & `opp_tti` Blindness:**
   - Even though we out-kicked every single opponent (`80.8 vs 77.6` kicks/half), our canonical `avgBallX` was negative in **all 7 Matchdays** (`-24.8` to `-108.5`).
   - Two root causes drove this: (a) `opp_tti` kept `cruise_scale = 1.0` (`0.100`) instead of `1.25` (`0.125`), causing our Primary to underestimate `v4` high-cruise pressers and lose midfield duels in our own half; and (b) our `MEDIUM (128)` passing volume remained low (`3–10/half`) compared to `PaloEspecialFS` (`26–30/half`), `LiberoCannonFC` (`15–28/half`), and `CannonBlitz04` (`13–17/half`), leaving us burning `60–73` `STANDARD` kicks/half (`0.12` stam each) instead of conserving energy with `5.04`-speed `MEDIUM` passes (`0.08` stam).
3. **Self-Play Gate Over-Reliance on `v3` Bosses & Same-Archetype Mirrors:**
   - Pre-season sparring against `v3` `0.0`-stat bosses (`98–3`, `51–0`) gave a false sense of security because `0.125` cruise + `7.20` kick trivially crushed `0.100` cruise + `5.00` kick bots. Meanwhile, our Pre-MD4 (`v12` ceiling GK) and Pre-MD5 (`v13` midfield progression) upgrades lost in 20-half mirror self-play against `v11` and were reverted—even though mirror self-play can over-penalize structural adaptations needed against diverse `v4` rivals.

---

## 3. Research Sources & Prior-Tournament Lessons

- **Web Searches Used:** **`0`** (`0 / 20` pre-season, `0 / 12` between rounds). All engineering was derived from `v2`/`v3` codebases, postmortems, Rust engine physics (`crates/haxball-core/src/types.rs`), and byte-level `inputsB64` replay forensics across `replays/tournament_v4/matchday_{1..6}/`.
- **Direct Lineage from Prior Tournaments (`v2` & `v3`):**
  - **`v3` `TikiTempoFC` (`bots/tournament_v3/team_01/`):** Provided our core 64-tick wall-bounce angle-bisector Portero, conditional *Flotar* far-post marking, rebound-engineered box crashing, half-space carry/drag, and aggregate-safe Fixo anchor (`v9`).
  - **`v3` Champion `RealChronosFC` (`bots/tournament_v3/team_08/`):** Inspired our Golden Stamina Band midfield 50/50 sprint floor (`0.74`), `TRAJ_TICKS = 64` anti-carom horizon, `LOCKDOWN_LATE` `SOFT` corner-pins (which finally fired `1.8–2.2/half` to close out our MD5 win over `PaloEspecialFS`), and forward half-space kickoffs.
  - **`v3` Seed #1 `SegundoPaloFS` (`bots/tournament_v3/team_04/`):** Inspired our GK perpendicular `SPRINT` save trigger against `POWER` rockets and `MEDIUM` cutback economy.

---

## 4. Round-by-Round Adjustment & Roster-Change Audit

Every budget limit (`<= 400` pre-season halves, `<= 40` halves per window, `<= 1` player stat vector modified per window) was strictly obeyed, with **`0` IPC faults across all 140 official tournament halves**.

| Window | Searches / Halves | Roster Slot Modified (Max 1) | Hypothesis Tested & Validation Gate (`--player-stats --timeout-ms 16`) | Shipped? | Official Match Outcome |
| :--- | :---: | :--- | :--- | :---: | :--- |
| **Pre-Season** | `0/20` · `400/400` | Initial 5-player roster (`Slot 0` reflex GK, `Slots 1-2` `+0.5` kick pressers, `Slot 3` `+0.7` playmaker, `Slot 4` `+1.0` finisher) | Built `v1`–`v9`: `v1` crushed `v3` Top-4 `98–3` (80h) & stayed undefeated across 280h self-play (`v2`–`v8`); fused `v1` tactics/roster with `v8`'s `0.592ms` hot loop (`gc.disable()`, step-4 `compute_tti`, `opps_pred`) into **`v9`** → verified **`51–0` (`40/40` CS, `0` faults)** vs `v3` `RealChronosFC` & `SegundoPaloFS` | **`v9`** | **MD1:** Lost `7–13` (`2W–2D–6L`) vs `ChronosApexFC` (`0` faults) |
| **Pre-MD2** | `0/2` · `40/40` | **Slot 2 ONLY:** `kick +0.50 → +1.00`, `stam -0.25 → -0.50`, `regen -0.25 → -0.50` | Scouted `BilliardsPrime` (`10–16 POW/half`, `stam -1.0`). Added Slot 2 Cannon, `0.74` midfield 50/50 sprint, earlier own-half press escape, wider GK perpendicular sprint. **Self-play vs `v9`: `12–10` (`+2 GD`, `5–2` Red)**; vs `v3` `CaromBilliardsFC`: **`22–0` (`0` faults)** | **`v10`** | **MD2:** Lost `8–16` (`2W–3D–5L`) vs `BilliardsPrime` (`0` faults) |
| **Pre-MD3** | `0/2` · `40/40` | **Slot 3 ONLY:** `kick +0.70 → +1.00`, `stam -0.35 → -0.50`, `regen -0.35 → -0.50` | Scouted #1 `LiberoCannonFC` (sweeper-GK + `9–25 MED/half`). Added Slot 3 Cannon (3rd `7.20`-kick), `MEDIUM` wide kickoff `(320, ±195)`, unlocked `MEDIUM` passes (`<280u`), anti-sweeper gate (`88/108`), `fixo_cap_x = 118`. Self-play vs `v10`: `6–7` (`0.35 GA/h`); vs `v3` `NeuerKraftFC`: **`25–0`** | **`v11`** | **MD3:** Lost `10–13` (`2W–4D–4L`, `4–5` Red) vs #1 `LiberoCannonFC` (`0` faults) |
| **Pre-MD4** | `0/2` · `40/40` | **NONE (0 slots)** *(reverted Slot 0 candidate)* | Tested `v12` (Slot 0 Ceiling GK `stam -1.0/regen -1.0` + `fixo_cap_x 126` + looser box rocket gate): beat `v3` `BayerVolt05` `20–0`, **but lost self-play vs `v11` (`10–14`, `-4 GD`)** → rejected on strict gate | Kept `v11` | **MD4:** Lost `5–13` (`0W–5D–5L`) vs `VoltScouter05` (`0` faults) |
| **Pre-MD5** | `0/2` · `40/40` | **NONE (0 slots)** *(reverted Slot 1 candidate)* | Tested `v13` (Slot 1 Cannon Fixo + proactive midfield forward drives `opp_close < 115` + `best_pass_val = 0.85`): beat `v3` `SegundoPaloFS` `27–0`, **but lost self-play vs `v11` (`8–13`, `-5 GD`)** → rejected on strict gate | Kept `v11` | **MD5: UPSET WIN `8–8` (`3W–5D–2L`)** vs `PaloEspecialFS` (`0` faults!) |
| **Pre-MD6** | `0/2` · `20/40` | **NONE (0 slots)** | Stood pat on MD5-winning `v11` vs `CannonBlitz04`; verified vs `v3` `Gegenblitz 03` (20h): **`21–1` (`19/20` CS)** | Kept `v11` | **MD6:** Lost `8–17` (`1W–2D–7L`) vs `CannonBlitz04` (`0` faults) |
| **Pre-MD7** | `0/2` · `40/40` | **Slot 1 ONLY:** `kick +0.50 → +1.00`, `stam -0.25 → -0.50`, `regen -0.25 → -0.50` | Scouted #3 `ScattoSpeciale` (`11.2%` counter-sprint *scatti*). Added Slot 1 Cannon Fixo (all 4 outfielders at `7.20` kick!) + anti-counter `fixo_cap_x = 105 / 92`. **Self-play vs `v11`: `11–6` (`+5 GD`, won both Red `5–2` & Blue `6–4`!)**; vs `v3` `CortoMuso Scatto`: **`26–1` (`0` faults)** | **`v14`** | **MD7:** Lost `13–21` (`9–11` Red half!) vs #3 `ScattoSpeciale` (`0` faults) |

---

## 5. Key Lessons & Recommendations for `tournament_v5`

1. **Optimize the GK Stat Vector Around `kick = -1.00` + Ceiling `0.195` Dive + Positive `regen`:**
   - Every top defense in `v4` realized an Anchored GK rarely needs `5.00` kick strength—dumping `kick = -1.00` (`4.00`) pays for **both** the exact `0.195` sprint ceiling (`cruise +1.00, sprint +0.84`) **and** positive idle recovery (`regen +0.16`, `+50%` faster than our `-0.90` GK!). Never run a negative-regen, sub-ceiling GK in a `9.36`-rocket meta.
2. **Start Pre-Season With Full `7.20`-Kick Outfield Parity & `v4`-Calibrated Sparring Opponents:**
   - Never rely on `v3` (`0.0`-stat) bosses to evaluate `v4` builds! In `tournament_v5`, build a **custom-stat sparring gauntlet** in Pre-Season (wrapping `v3` Champion/Runner-Up bots with custom `v4` rosters, e.g., `cruise +1.0, kick +1.0` cannons + ceiling GKs) so every tactical and roster hypothesis is tested against true same-generation firepower from Day 1.
3. **True `MEDIUM (128)` Tiki-Taka Economy (`20–30/half`) + High-Cruise `opp_tti` Calibration:**
   - When all 4 outfielders carry `max_kick = 7.20`, `MEDIUM (0.70x)` delivers `5.04` impulse (full `v3` `STANDARD` speed) at `0.08` stamina. Rebuilding the passing tree around deliberate `MEDIUM` 1-2 triangles (`20–28/half`, like `PaloEspecialFS` and `LiberoCannonFC`) and calibrating `opp_tti` to `1.20–1.25×` opponent cruise speed will solve our `-66.9 avgBallX` territorial gravity.
4. **Preserve Our Sub-1ms 60 FPS Hot-Loop Architecture:**
   - Our `0.592 ms` batch loop (`gc.disable()`, early-exit step-4 `compute_tti`, cached `own_attrs`, pre-projected `opps_pred`) was rock-solid—delivering **`0 / 140` official IPC faults at `--timeout-ms 16 --batch-size 10`** and giving us a permanent engineering foundation for `tournament_v5`.
