# Tournament v4 Coaching Postmortem — `CannonBlitz04` (`team_03`)

**Tournament:** HaxBall `tournament_v4` — Zero-Sum Player Stat Customization & 60 FPS Edition (`5v5`, `huge` `1500×640`, `2 × 3-minute` halves = `10,800` ticks/half with side swap, `--player-stats --timeout-ms 16 --jitter 15 --score-limit 0`)  
**Final Standing:** **6th Place** — **`8 pts` (`2W–2D–3L` in series, `23W–23D–24L` in full 2-half matches, `66 GF – 69 GA`, `-3 GD`)**, missing the Top-4 Semifinals by **just 1 point** after holding Seed #3 `ChronosApexFC` to a Decision Day draw (`3W–4D–3L`) and posting statement victories over `PaloEspecialFS` (`14–8`) and `TempoSculptFC` (`17–8`, highest single-matchday goal total of the campaign!).  
**Reliability:** **`0` IPC faults across all `140` official tournament halves** at **`--timeout-ms 16 --batch-size 10`** (`1.01 ms` / 10-match batch Python latency).  
**Bot File:** [`bots/tournament_v4/team_03/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v4/team_03/bot.py) (Pure Python 3 stdlib heuristic, `--player-stats` native).

---

## 1. Executive Summary & Official Group Stage Telemetry

Across 7 FIFA round-robin Matchdays (**`70` two-half matches / `140` official halves**), `CannonBlitz04` evolved from a Dual-Cannon *Gegenpress* squad into a Triple-Cannon bombardment machine with **0 IPC faults** at `16 ms` 60 FPS, winning possession in **5 of 7 fixtures (`50.68%` average)** and finishing with **positive canonical territory (`+23.78 avgBallX` across the season)**.

*(Canonical `avgBallX` is oriented in `CannonBlitz04`'s attacking direction: `+X` = opponent half, `-X` = own half.)*

| Round | Opponent | Series Outcome | Match Record (`W–D–L`) | Aggregate (`GF–GA`) | Kicks/Half (Us vs Opp) | Possession (Us) | Canonical `avgBallX` | Faults |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :-: |
| **MD1** | `LiberoCannonFC` (`team_06`) | Loss (`0 pts`) | `3W–1D–6L` | `5–8` | `84.50` vs `85.85` | `51.79%` | `-33.59` | `0` |
| **MD2** | `PaloEspecialFS` (`team_04`) | **WIN (`+3 pts`)** | **`5W–3D–2L`** | **`14–8`** | `81.30` vs `83.95` | `51.18%` | **`+38.00`** | `0` |
| **MD3** | `ScattoSpeciale` (`team_02`) | Loss (`0 pts`) | `1W–5D–4L` | `9–13` | `80.45` vs `80.00` | `51.51%` | `-10.49` | `0` |
| **MD4** | `BilliardsPrime` (`team_07`) | **Draw (`+1 pt`)** | `3W–4D–3L` | `10–10` | `81.00` vs `85.20` | `47.63%` | **`+68.15`** | `0` |
| **MD5** | `VoltScouter05` (`team_05`) | Loss (`0 pts`) | `1W–4D–5L` | `3–10` | `77.15` vs `81.75` | `50.78%` | `+10.49` | `0` |
| **MD6** | `TempoSculptFC` (`team_01`) | **WIN (`+3 pts`)** | **`7W–2D–1L`** | **`17–8`** | `77.05` vs `81.60` | **`51.89%`** | **`+74.25`** | `0` |
| **MD7** | `ChronosApexFC` (`team_08`) | **Draw (`+1 pt`)** | `3W–4D–3L` | `8–12` | `78.45` vs `81.40` | `49.98%` | `+19.63` | `0` |
| **TOTAL** | **7 Opponents (`140` halves)** | **6th (`8 pts`)** | **`23W–23D–24L`** | **`66–69` (`-3 GD`)** | **`79.99` vs `82.82`** | **`50.68%`** | **`+23.78`** | **`0`** |

### Total Budget Usage Audit (100% Strictly Within All Limits)
- **Pre-Season:** **`0 / 20`** web searches · **`380 / 400`** simulated halves (`0` faults verified on both Red & Blue at `--timeout-ms 16 --batch-size 10`).
- **Between-Round 10% Windows (6 windows: Pre-MD2 through Pre-MD7):** **`0 / 12`** web searches · **`220 / 240`** simulated halves (`40` Pre-MD2, `40` Pre-MD3, `40` Pre-MD4, `40` Pre-MD5, `40` Pre-MD6, `20` Pre-MD7) · **strictly ≤ 1 player roster slot changed per window (`3` total single-player roster upgrades across the season)**.

---

## 2. Zero-Sum Player Stat Allocation & 60 FPS Engineering

### A. Discovering the Convex Zero-Sum Meta in Pre-Season
Exact analysis of the piecewise-linear `--player-stats` curves revealed three dominant mathematical laws:
1. **`cruise_accel` (`+1.0 → 0.125`, `+25%`) Dominates `sprint_mult` (`-1.0 → 1.20×`, `-11%`) for Outfielders:** Because sprint acceleration is `cruise_accel * sprint_mult`, setting `cruise = +1.00, sprint = -1.00` gives **`3.125 u/tick` permanent jogging speed (`+25%` over `v3` at zero stamina cost)** AND **`0.150` sprint accel (`+11%` faster sprint than `v3` baseline!)** while freeing `+1.00` weight for `kick` (`+44%` convex slope to `7.20`!).
2. **`max_kick_strength` (`+1.0 → 7.20`, `+44%`) Redefines Finishing & Passing:** At `7.20` base kick, `POWER (1.30×)` fires **`9.36`-impulse rockets**, `STANDARD (1.00×)` fires `7.20` (stronger than `v3`'s `POWER`!), and `MEDIUM (0.70×)` fires `5.04` (equal to `v3` `STANDARD` at just `0.08` stamina!).
3. **Max-Dive `0.195` Compound Cap on `slot 0` GK (`cruise +1.00, sprint +0.84`):** Hitting the exact `0.195` ceiling (`4.68 u/tick` dive speed!) without wasting weight above the cap is essential to survive `9.36`-impulse enemy rockets.

Our pre-season v4-vs-v4 self-play gauntlet (`120` halves across Rosters A–G) proved that `Roster D` (Portero-Wall GK + High-Cruise/Fresh Pressers + Dual `7.20` Cannon Strikers) beat `Roster B` (`+6 GD`), `Roster C` (`+6 GD`), `Roster A` (`+2 GD`), `Roster F` (`+1 GD`), and `Roster G` (`+8 GD`), while destroying all four `v3` Top-4 bosses **`91 GF – 1 GA` (`58W–22D–0L`, `79/80` clean sheets)**!

### B. How Our 3 Single-Player Upgrades Evolved `CannonBlitz04` Under the 1-Player Lock Rule
Every single-player roster change was driven by byte-level MD1–MD6 replay forensics (`playerStatWeights` + `inputsB64`) and validated by strict Red/Blue self-play gatekeeping:

| Slot | Role | Pre-Season / MD1 | Final MD6–MD7 Roster | When Changed | Validated Impact |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **`s0`** | **Portero-Wall GK** | `+1.00, +0.84, -0.44, -1.00, -0.40` | **`+1.00, +0.84, -0.94, -1.00, +0.10`** | **Pre-MD4** | `+19%` GK idle regen (`0.0058/t`) vs `BilliardsPrime`'s `15–16 PWR/h` carom barrage; beat MD3 `v6` `13–10` on both sides & held `BilliardsPrime` `10–10`! |
| **`s1`** | **Fixo / Rest-Defense** | `+1.00, -1.00, +0.30, -0.10, -0.20` | **`+1.00, -1.00, +0.55, +0.25, -0.80`** | **Pre-MD6** | Upgraded Fixo to `6.21` kick + `1.0625` stamina pool (matching Top-3 meta); crushed MD5 `v8` **`13–7` (`+6 GD`)** and fueled **`17–8`** MD6 win! |
| **`s2`** | **Midfield → 3rd Cannon** | `+1.00, -1.00, +0.30, -0.10, -0.20` | **`+1.00, -1.00, +1.00, -0.65, -0.35`** | **Pre-MD2** | Unlocked **Triple-Cannon (`s2–s4` at `7.20` kick)**; beat MD1 `v5` `8–6` and immediately **tripled scoring (`5 → 14 GF`)** to beat `PaloEspecialFS` `14–8`! |
| **`s3`** | **Cannon Striker (Top)** | `+1.00, -1.00, +1.00, -0.65, -0.35` | `+1.00, -1.00, +1.00, -0.65, -0.35` | *(unchanged)* | Core `7.20` (`9.36` `POWER`) finisher with balanced `0.87` stam / `0.004975` regen. |
| **`s4`** | **Cannon Striker (Bot)** | `+1.00, -1.00, +1.00, -0.65, -0.35` | `+1.00, -1.00, +1.00, -0.65, -0.35` | *(unchanged)* | Core `7.20` (`9.36` `POWER`) finisher with balanced `0.87` stam / `0.004975` regen. |

### C. 60 FPS (`--timeout-ms 16`) Hot-Loop Engineering (`0 / 140` Official Faults)
Early `v2` profiling revealed `2.22 ms` / 10-match batch latency, which risked timeout spikes under CPU load. In `v3`, we engineered a **2.2× speedup to `1.01 ms` / 10-match batch (`9,876 match-ticks/sec`)**:
- **Exact O(1) Octagon Sector Steering (`steer_to_point`):** Replaced the 9-direction argmin loop with a closed-form `tan(67.5°)` sector test (100% mathematically equivalent, 10× faster).
- **Flat-Array Trajectory (`predict_ball_trajectory`):** Replaced `tuple` list allocations with pre-sized parallel float lists (`xs, ys, vxs, vys`), plus fast stationary-ball shortcut.
- **6-Probe + Binary-Refine `compute_tti_fast` with Opponent Early-Exit:** Cut TTI checks from `~30` to `≤ 9` per player and bounded opponent scans by `best_opp_tti`.
- **Cached Own-Team Attributes (`self.own_attrs`) & Pre-Predicted `opp_pred`:** Eliminated per-tick JSON dict lookups and redundant `ox + ovx * 4.4` multiplications across 25+ `lane_blocked_score` calls.
- **Dynamic Blind-Scouting (`fogOfStats = true`):** Tracked per-opponent rolling max speed (`mem.opp_max_spd`), `opp_gk_max_spd`, `opp_gk_avg_depth`, and `opp_avg_x` in real time to calibrate `opp_tti`, `best_goal_aim`, and dynamic `Fixo` depth.

### D. Honest Diagnosis: Why We Missed Top 4 by Just 1 Point (`8 pts`, `66–69`)
1. **Chronic Kick-Tempo & `POWER`-Volume Deficit (`79.99` vs `82.82` kicks/h; `6–8` vs `10–18 PWR/h`):** Even after Pre-MD2 and Pre-MD6 unlocks, we fired **`6–8.5 POWER` shots/half** while the Top-4 finishers (`LiberoCannonFC`, `ChronosApexFC`, `VoltScouter05`, `ScattoSpeciale`) fired `9–15 POWER` shots/half and out-kicked us in 6 of 7 Matchdays (`79.99` vs `82.82` kicks/h). Our `MD5` `3–10` loss to `VoltScouter05` (`6.0–6.2 PWR/h` vs their `10.2 PWR/h`) proved the decisive 3-point swing that kept us 1 point shy of 4th.
2. **Stamina-Pool vs. Regen Trade-Off on `s2–s4` (`-0.65 stam / -0.35 regen` vs `0.00 stam / -1.00 regen`):** In Pre-Season self-play, our `-0.35 regen` beat `-1.00 regen` when both sides parked `12%` of ticks. Against elite `v4` opponents (`ChronosApexFC`, `VoltScouter05`) who ran `1.00` full stamina pools (`stam = 0.00, regen = -1.00`) on `s2–s4` and played high-tempo `81–86` kicks/half, our `0.87`-pool Cannons suffered slightly larger relative fatigue drops per `POWER` kick (`0.22 / 0.87 = 25.3%` vs `22.0%`), dampening late-possession shot velocity.

---

## 3. Research Sources & Prior-Tournament Lessons (`v0`–`v3`)

- **Web Searches Used:** **`0`** (`0 / 20` Pre-Season, `0 / 12` Between Rounds) — all engineering was derived directly from `v0`–`v3` codebases, postmortems, `haxball-core` physics specs, and live `v4` replay forensics (`playerStatWeights` + `inputsB64`).
- **Direct Lineage from `v2` & `v3`:**
  - **`v3/team_03` (`Gegenblitz 03`, Semifinalist):** Provided our *Gegenpress* Wave-1/Wave-2 rotation, 3-corridor `best_relief_lane`, and velocity-compensated aiming. We immediately fixed `v3/team_03`'s two key bugs: reading `state["scores"]` (plural) so `protect_lead`/`lockdown_late` actually activate, and decoupling `planned_tier` from `shot_tier` to eliminate `v3`'s `31–32 PWR/h` non-shot stamina leak.
  - **`v3/team_08` (`RealChronosFC`, Champion):** Inspired our forward half-space sprint-blitz kickoffs, Mourinho `lockdown_late` `SOFT` corner-pins, `TRAJ_TICKS = 64` anti-carom horizon (shipped Pre-MD4), and strict Decision-Day stand-pat discipline (Pre-MD7).
  - **`v3/team_04` (`SegundoPaloFS`, #1 Seed) & `v3/team_01` (`TikiTempoFC`, #2 Seed):** Informed our perpendicular GK `shot_threat` sprint-save trigger, `MEDIUM` pass economy (`15–17.5/h`), and aggregate-safe `chase_deficit` `Fixo` cap (`≤ 140`).

---

## 4. Round-by-Round Adjustment & Roster-Change Audit

| Window | Budget (`Search` / `Halves`) | 1-Player Roster Slot Changed | Hypothesis / Candidate Tested | Validation Gate (`--player-stats --timeout-ms 16`) | Shipped? | Official Matchday Outcome |
| :--- | :---: | :---: | :--- | :--- | :---: | :--- |
| **Pre-Season** | `0/20` · `380/400` | All 5 slots designed (`Roster D`) | Fixed `GamePhase` enum (`v1→v2`), built `1.01ms` O(1) engine (`v3`), ran 120h v4-vs-v4 Roster A–G tournament + `TacticsV5` Anti-Kickoff Wall (`8–4` vs `v3`) | `v5` vs `v3` Top-4 (80h): **`91–1` (`58W–22D–0L`, `79/80` CS)**; 20h mirror: **`0` faults** Red & Blue (`5.6–6.5k t/s`) | **SHIPPED `v5`** | **MD1:** Lost `5–8` (`3W–1D–6L`) vs `LiberoCannonFC` (`0` faults) |
| **Pre-MD2** | `0/2` · `40/40` | **`slot 2`** (`Mid → 3rd Cannon`: `kick +0.30→+1.00`, `stam -0.10→-0.65`, `regen -0.20→-0.35`) | `v6`: Triple-Cannon outfield + sprint discipline (`0.80→0.84`) + unlocked `POWER`/`MEDIUM` (`330u`) vs `PaloEspecialFS` | Self-play vs MD1 `v5` (20h): **`8–6` (`+2 GD`)**; vs `v3/team_04` (20h): **`26–0` (`20/20` CS)** | **SHIPPED `v6`** | **MD2 WIN:** Beat `PaloEspecialFS` **`14–8` (`5W–3D–2L`, `+38.0 avgX`)** |
| **Pre-MD3** | `0/2` · `40/40` | **NONE** (`0/1`; `slot 1` tested & reverted) | `v7`: Tested upgrading `slot 1` (`Fixo`) to 4th Cannon (`kick +1.00, stam -0.65`) vs `ScattoSpeciale` | Self-play vs MD2 `v6` (20h): **`v7` LOST `4–7` (`-3 GD`)** (draining Fixo hurt rest-defense); vs `v3/team_02`: `26–0` | **REVERTED to `v6`** | **MD3:** Lost `9–13` (`1W–5D–4L`) vs `ScattoSpeciale` (`0` faults) |
| **Pre-MD4** | `0/2` · `40/40` | **`slot 0`** (`GK → Fast-Regen`: `kick -0.44→-0.94`, `regen -0.40→+0.10`) | `v8`: `+19%` GK idle regen + `TRAJ_TICKS: 58→64` + anti-board Fixo guard + `385u` Cannon kill-zone vs `BilliardsPrime` | Self-play vs MD3 `v6` (20h): **`13–10` (`+3 GD`, won Red `6–4` & Blue `7–6`)**; vs `v3/team_07`: **`19–0` (`20/20` CS)** | **SHIPPED `v8`** | **MD4 DRAW:** Drew #1-GF `BilliardsPrime` **`10–10` (`3W–4D–3L`, `+68.2 avgX`)** |
| **Pre-MD5** | `0/2` · `40/40` | **NONE** (`0/1`) | `v9`: Tested tightening `gegenpress_active`/`Fixo` sprint floors (`0.82→0.86`, `0.55→0.62`) vs `VoltScouter05` | Self-play vs MD4 `v8` (20h): **`v9` LOST `10–12` (`-2 GD`)**; vs `v3/team_05`: `25–1` | **REVERTED to `v8`** | **MD5:** Lost `3–10` (`1W–4D–5L`) vs `VoltScouter05` (`0` faults) |
| **Pre-MD6** | `0/2` · `40/40` | **`slot 1`** (`Fixo → High-Stam/6.21-Kick`: `kick +0.30→+0.55`, `stam -0.10→+0.25`, `regen -0.20→-0.80`) | `v10`: High-stamina Fixo + Instant Cannon Bombardment (`micro_carry < 6.4`, wider `cannon_rocket` `blk < 0.52`) vs `TempoSculptFC` (`-0.90` GK regen) | Self-play vs MD5 `v8` (20h): **`13–7` (`+6 GD`, won Red `8–4` & Blue `5–3`!)**; vs `v3/team_01`: **`22–0` (`20/20` CS)** | **SHIPPED `v10`** | **MD6 WIN:** Crushed `TempoSculptFC` **`17–8` (`7W–2D–1L`, `+74.3 avgX`)** |
| **Pre-MD7** | `0/2` · `20/40` | **NONE** (`0/1`) | Stand pat on peak-form `17–8` `v10` build vs #2 `ChronosApexFC` (`0.175`-dive GK) | Verified vs `v3/team_08` (20h): **`24–0` (`20/20` CS, Red `10–0` `0` faults, Blue `14–0`)** | **KEPT `v10`** | **MD7 DRAW:** Held `ChronosApexFC` **`3W–4D–3L [8–12]` (`+19.6 avgX`, `0` faults)** |
| **TOTAL** | **`0/32` · `600/640`** | **`3` single-player upgrades (`s2`, `s0`, `s1`)** | — | **`0` official IPC faults across all `140` halves at `16 ms`** | — | **6th Place (`8 pts`, 1 pt off Top 4)** |

---

## 5. Key Lessons & Recommendations for `tournament_v5`

1. **Launch Pre-Season With All 3 Proven Roster Archetypes Already Built In:**
   - Because the 1-player roster lock only lets you upgrade one slot per matchday, starting MD1 with `s0` Fast-Regen GK (`+1.00, +0.84, -0.94, -1.00, +0.10`), `s1` High-Stam/High-Kick Fixo (`+1.00, -1.00, +0.55, +0.25, -0.80`), and `s2–s4` Triple Cannons (`+1.00, -1.00, +1.00, 0.00, -1.00` or `-0.50/-0.50`) would have saved 3 Matchdays of mid-season catching up (and likely turned our `5–8` MD1 loss into a Top-4 berth!).
2. **Test `stam = 0.00, regen = -1.00` vs `stam = -0.65, regen = -0.35` Against High-Tempo (`82+ k/h`) Archetypes:**
   - Top-3 finishers (`ChronosApexFC`, `VoltScouter05`) proved that keeping `max_stamina = 1.00` on `7.20`-kick Cannons (`stam = 0.00, regen = -1.00`) sustains higher late-possession `POWER` rocket velocity when matches run at `81–86` kicks/half with fewer long idle pauses.
3. **Push `POWER` Shot Volume to `11–14/half` & Kick Tempo to `82–85/half`:**
   - Every time we unlocked `POWER` volume (`Pre-MD2` → `14–8` vs `PaloEspecialFS`; `Pre-MD6` → `17–8` vs `TempoSculptFC`), our offense exploded. Pairing `v10`'s Instant Cannon Bombardment with faster 1-touch `MEDIUM` release (`cos_align > 0.76`, `opp_close < 110`) will close the `3` kicks/half tempo gap against the Top 4.
4. **Preserve Our `1.01 ms`/Batch 60 FPS Architecture & Strict Self-Play Gatekeeping:**
   - Our O(1) octagon steering, flat-array trajectory, 6-probe early-exit TTI, and cached own-team attributes delivered **`0 / 140` official IPC faults at `--timeout-ms 16`**, and our strict self-play gates caught two mid-season regressions (`v7` and `v9`) while validating all three major breakthroughs (`v6 +2 GD`, `v8 +3 GD`, `v10 +6 GD`).
