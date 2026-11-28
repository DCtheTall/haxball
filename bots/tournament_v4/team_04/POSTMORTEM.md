# Tournament v4 Coaching Postmortem — `PaloEspecialFS` (`team_04`)

**Tournament:** `tournament_v4` — Zero-Sum Player Stat Customization & 60 FPS Edition (`huge` `1500x640`, 5v5, 2 × 3-minute halves = `10,800` ticks/half, `--score-limit 0 --jitter 15 --player-stats --timeout-ms 16 --batch-size 10`)  
**Final Finish:** **7th Place (Group Stage)** — **`6 pts` (`2W–0D–5L`)**, **`64 GF – 70 GA` (`-6 GD`)**  
**Marquee Result:** Handed undefeated Seed #1 **`LiberoCannonFC` (`team_06`)** its **ONLY Group Stage loss (`13–8`, `6W–1D–3L`, winning BOTH Red `5–3` and Blue `8–5`)** in Matchday 4!  
**Reliability & 60 FPS Speed:** **`0 / 140` IPC faults across all 7 Matchdays at `--timeout-ms 16`** (`8,586 – 9,961 ticks/sec`, ~`1.0–1.16 ms` per 10-match batch — **14× faster** than the 16ms 60 FPS deadline!).  
**Bot File:** [`bots/tournament_v4/team_04/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v4/team_04/bot.py)

---

## 1. Executive Summary & Round-by-Round Official Telemetry

`PaloEspecialFS` evolved `v3` #1 Seed & Runner-Up `SegundoPaloFS` into an **Iberian Futsal *Segundo Palo* Asymmetric Specialist** club for `--player-stats`, pioneering the **Max-Dive `0.195` GK + Quad-`7.20` Railgun Outfield** archetype through three surgical 1-player between-round upgrades (Slots 2, 1, and 3) and a Pre-MD4 `opp_kickoff` Anti-Kickoff Wall that turned our Blue side into a **4-round undefeated machine (`22 GF – 14 GA` across MD4–MD7 Blue!)**.

Ultimately, our campaign was a tale of two halves of the pitch: our **Blue side surged to `22–14` (4 straight Blue wins in MD4–MD7)**, while our **Red side went `11–20` in MD5–MD7** (`3–5` vs `TempoSculptFC`, `5–8` vs `ScattoSpeciale`, `3–7` vs `BilliardsPrime`) because we stood pat on our static `KICK_MED` Red kickoff routine while opponents tightened their own anti-kickoff walls.

*(Canonical `avgBallX` is oriented in `PaloEspecialFS`'s attacking direction: `+X` = opponent half, `-X` = own half.)*

| Round | Opponent | Series Outcome | Aggregate (`GF–GA`) | Red (`GF–GA`) | Blue (`GF–GA`) | Sprint % (R / B) | Kicks/Half (`STD / SFT / MED / POW`) | Throughput (`t/s`) | Faults |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **MD1** | `VoltScouter05` (`team_05`) | **WIN (+3)** | **`11–7`** (`6W-2D-2L`) | **`6–3`** | **`5–4`** | `7.4% / 7.7%` | `38.5 / 5.2 / 26.9 / 16.5` | `8,734–8,957` | `0` |
| **MD2** | `CannonBlitz04` (`team_03`) | Loss (0) | `8–14` (`2W-3D-5L`) | `3–6` | `5–8` | `7.4% / 7.1%` | `37.0 / 3.1 / 27.1 / 16.2` | `~8,800` | `0` |
| **MD3** | `ChronosApexFC` (`team_08`) | Loss (0) | `7–12` (`2W-3D-5L`) | **`5–3`** | `2–9` | `7.9% / 7.3%` | `39.2 / 4.6 / 21.9 / 13.5` | `~8,900` | `0` |
| **MD4** | `LiberoCannonFC` (`team_06`, #1) | **UPSET WIN (+3)** | **`13–8`** (`6W-1D-3L`) | **`5–3`** | **`8–5`** | `7.7% / 7.7%` | `37.2 / 6.5 / 27.8 / 10.7` | `8,586–8,852` | `0` |
| **MD5** | `TempoSculptFC` (`team_01`) | Loss (0) | `8–8` (`2W-5D-3L`) | `3–5` | **`5–3`** | `8.3% / 8.5%` | `32.0 / 4.2 / 29.4 / 10.9` | `9,611–9,961` | `0` |
| **MD6** | `ScattoSpeciale` (`team_02`) | Loss (0) | `10–12` (`2W-4D-4L`) | `5–8` | **`5–4`** | `7.9% / 7.8%` | `39.7 / 5.7 / 25.3 / 8.7` | `9,550–9,743` | `0` |
| **MD7** | `BilliardsPrime` (`team_07`) | Loss (0) | `7–9` | `3–7` | **`4–2`** | `8.4% / 7.6%` | `36.9 / 7.3 / 27.3 / 10.7` | `8,618–8,811` | `0` |
| **TOTAL** | **7 Matchdays (140 Halves)** | **7th (`6 pts`)** | **`64–70` (`-6 GD`)** | **`30–35`** | **`34–35`** | **`7.8%`** | **`37.2 / 5.2 / 26.5 / 12.5`** | **`8,586–9,961`** | **`0 / 140`** |

---

## 2. Zero-Sum Player Stat Allocation & 60 FPS Engineering

### A. Discovering the `--player-stats` Physics Meta
1. **Piecewise-Linear Asymmetry (`+25%` Cruise & `+44%` Kick Power):**
   - `cruise = +1.0` (`0.125` accel, `+25%` on every movement tick at zero stamina cost) and `kick = +1.0` (`7.20` base, **`9.36` `POWER`**, **`7.20` `STANDARD`**, **`5.04` `MEDIUM`**) offer massive positive asymmetry compared to negative weights (`-20%` at `-1.0`).
   - In pre-season self-play (`160` halves), we discovered two decisive laws:
     - **Max-Dive `0.195` GK (`Slot 0: c=+1.00, s=+0.84, k=-1.00, st=-1.00, r=+0.16`)** hits the exact `0.195` compound sprint clamp (`0.125 × 1.56`) while keeping positive idle regen (`0.0060/tick`), beating a `0.175` GK **`11–5` (`+6 GD`)** in self-play.
     - **Outfield Sprint (`s = 0.00` = `0.169` vs `s = -1.00` = `0.150`)** won every head-to-head self-play test (`+3 GD` vs `RosterAB`, `+2 GD` vs `RosterF_Apex`), and pairing our `0.80–0.88` `maxStamina` bars with a **Golden Stamina Band** (`v5`: higher sprint floors `0.64 / 0.58 / 0.56 / 0.38`) won self-play **`8–4` (`+4 GD`)**.
2. **Evolution to the Quad-Railgun Outfield (Three 1-Player Upgrades):**
   - **Pre-MD3 (`Slot 2` Playmaker):** After MD2 (`8–14` vs `CannonBlitz04`), replay forensics showed top teams fielding three `7.20` Railguns while our `16.2–16.5 POW/half` drained our `0.80` stamina bars. Upgrading **Slot 2** to `7.20` Railgun + tightening GK/outfield `POWER` floors (`16.5 → 10.7 POW/h`) beat `v5_MD2` **`12–7` (`+5 GD`)** on both Red and Blue.
   - **Pre-MD4 (`Slot 1` *Cierre/Fixo* + `opp_kickoff` Anti-Kickoff Wall):** MD3 forensics exposed a catastrophic Blue-side bug (`2–9` Blue vs `5–3` Red against `ChronosApexFC`) — our bot had **no `opp_kickoff` detection**, so our Blue wing *Ala* sprinted forward to `tx = +64.0` on opponent kickoffs! Adding exact score-tracked `our_kickoff`/`opp_kickoff` + a compact Anti-Kickoff Wall (`Primary -92,0`, `Cierre -255,0`, `Alas -145,±128`) + upgrading **Slot 1** to `7.20` Railgun (`c=+1.0, s=-0.6, k=+1.0, st=-0.6, r=-0.8`) won self-play **`14–10` (`8–3` Blue!)** and immediately powered our **`13–8` upset over unbeaten #1 `LiberoCannonFC`** — followed by **4 straight Blue-side wins (`22–14` in MD4–MD7 Blue)**!
   - **Pre-MD5 (`Slot 3` Dual-Threat *Ala*):** Upgraded **Slot 3** from `k=+0.80` → `k=+1.00`, completing our final **Quad-`7.20` Railgun Outfield + `0.195` Max-Dive GK** roster:
     - **Slot 0 (GK):** `{"cruise": 1.0, "sprint": 0.84, "kick": -1.0, "stamina": -1.0, "regen": 0.16}`
     - **Slot 1 (*Cierre*):** `{"cruise": 1.0, "sprint": -0.6, "kick": 1.0, "stamina": -0.6, "regen": -0.8}`
     - **Slot 2 (Playmaker):** `{"cruise": 1.0, "sprint": 0.0, "kick": 1.0, "stamina": -1.0, "regen": -1.0}`
     - **Slot 3 (*Ala*):** `{"cruise": 1.0, "sprint": 0.0, "kick": 1.0, "stamina": -1.0, "regen": -1.0}`
     - **Slot 4 (*Segundo Palo*):** `{"cruise": 1.0, "sprint": 0.0, "kick": 1.0, "stamina": -1.0, "regen": -1.0}`

### B. 60 FPS Hot-Loop Engineering (`--timeout-ms 16`, `0 / 140` Faults)
- Rewrote `steer_to_point` from a 9-direction loop into an **exact O(1) analytical 8-way PD solver** (`tan(22.5°) = 0.41421356` quadrant check — 10× faster, 100% mathematically identical).
- Rewrote `compute_tti` to **coarse-to-fine (step 4 → 1)** with `max_t` early-exit across opponents.
- Pre-projected `opps_proj` once per tick for `lane_blocked_score`, deduplicated shot-lane checks, fast-pathed near-static ball trajectories, and disabled cyclic GC (`gc.disable()`).
- Result: **`8,586 – 9,961 ticks/sec`** (`~1.0–1.16 ms` per 10-match batch) and **`0 / 140` official IPC faults** at `--timeout-ms 16`!

---

## 3. Research Sources & Prior-Tournament Lessons (`v0`–`v3`)

- **Web Searches Used:** **`0`** (`0 / 20` Pre-Season, `0 / 12` Between Rounds). All tactical and kinematic innovations were derived from prior-tournament codebases/postmortems, exact Rust physics inspection (`crates/haxball-core/src/types.rs`), and byte-level `inputsB64` replay forensics.
- **Lineage from `v2` & `v3`:**
  - **`v3/team_04` (`SegundoPaloFS`, #1 Seed & Runner-Up):** Inherited the 1-2-1 Iberian Futsal *segundo palo* structure, active-rest parking, `MEDIUM` weighted cutbacks (`25–29/half`), and 64-tick wall-bounce angle-bisector Portero. Fixed `v3`'s `0` `SOFT` kicks/half by scaling `select_pass_tier` to custom `maxKickStrength` (unlocking **`4.2–7.3` `SOFT` kicks/half**!).
  - **`v3/team_08` (`RealChronosFC`, Champion):** Adopted Mourinho `LOCKDOWN_LATE` `SOFT` corner-pinning, Golden Stamina Band discipline, and (in Pre-MD4) the **`opp_kickoff` Anti-Kickoff Wall** that completely transformed our Blue side.
  - **`v3/team_01` & `v3/team_03`:** Applied strict Red/Blue self-play gatekeeping (rejecting `v3` and `v4` pre-season regressions) and aggregate-safe `chase_goal` Cierre caps (`140.0`).

---

## 4. Round-by-Round Adjustment & Roster-Change Audit

Total budget used: **`0 / 32` web searches** · **`560 / 640` simulated halves** (`400/400` pre-season + `160/240` across 6 between-round windows) · **`0 / 140` official IPC faults**.

| Window | Searches | Halves | Roster Slot Modified (`<= 1`) | Hypothesis & Code Changes | Validation Gate (`--player-stats --timeout-ms 16`) | Shipped? | Official Outcome |
| :--- | :---: | :---: | :--- | :--- | :--- | :---: | :--- |
| **Pre-Season** | `0 / 20` | `400 / 400` | All 5 designed | `v1`→`v5`: Attribute-exact O(1) kinematics, Max-Dive `0.195` GK (`+6 GD`), moderate outfield sprint `RosterD_Spr` (`+5 GD`), Golden Stamina Band `v5` (`+4 GD`); rejected `v3`/`v4` (`6–8`) | Final `v5` vs `v3` Top-4 (`80`h): **`93–1` (`54W-26D-0L`, 79/80 CS)** + `29–1` verify | **Shipped `v5`** | **MD1: WON `11–7`** vs `VoltScouter05` (`0` faults) |
| **Pre-MD2** | `0 / 2` | `20 / 40` | **None (`0/1`)** | Stood pat after MD1 `6W–2D–2L` win; `CannonBlitz04` lost `5–8` in MD1 | Verified vs `v3/team_03`: **`27–1`** (`13W-7D-0L`) | Kept `v5` | MD2: Lost `8–14` vs `CannonBlitz04` (`0` faults) |
| **Pre-MD3** | `0 / 2` | `40 / 40` | **Slot 2** (`k: 0.6→1.0, s: -0.2→0.0, st: -0.8→-1.0, r: -0.6→-1.0`) | `v6`: 3rd `7.20` Railgun + GK/outfield `POWER` stamina discipline (`0.35→0.48`) + tighter `cierre_max_x` (`165→135, 125→110`) | Self-play vs `v5_MD2` (`20`h): **`12–7` (`+5 GD`, won BOTH Red `8–4` & Blue `4–3`)**; vs `v3/team_08`: **`21–0` (`0/20` faults)** | **Shipped `v6`** | MD3: Lost `7–12` vs `ChronosApexFC` (**won Red `5–3`**, lost Blue `2–9`, `0` faults) |
| **Pre-MD4** | `0 / 2` | `40 / 40` | **Slot 1** (`k: 0.4→1.0, s: -0.4→-0.6, r: -0.4→-0.8`) | `v7`: Railgun Cierre + score-tracked **`opp_kickoff` Anti-Kickoff Wall** + tighter `sweeper_gk_thresh` (`104→90`) vs #1 `LiberoCannonFC` | Self-play vs `v6_MD3` (`20`h): **`14–10` (`8–3` Blue surge, `0/20` faults!)**; vs `v3/team_06`: **`26–0`** | **Shipped `v7`** | **MD4: UPSET WON `13–8`** vs #1 `LiberoCannonFC` (`5–3` R, `8–5` B, `0` faults!) |
| **Pre-MD5** | `0 / 2` | `20 / 40` | **Slot 3** (`k: 0.8→1.0, r: -0.8→-1.0`) | `v7b`: Completed Quad-`7.20` Railgun Outfield; kept `v7` code untouched | Verified vs `v3/team_01`: **`16–0`** (20/20 CS) | **Shipped `v7b`** | MD5: Lost `8–8` (`2W-5D-3L`, won Blue `5–3`, `9,961 t/s`, `0` faults) |
| **Pre-MD6** | `0 / 2` | `20 / 40` | **None (`0/1`)** | Stood pat on `v7b` (`+25` territory, `9.9k t/s`) for Top-4 six-pointer vs `ScattoSpeciale` | Verified vs `v3/team_02`: **`29–0`** (20/20 CS) | Kept `v7b` | MD6: Lost `10–12` vs `ScattoSpeciale` (won Blue `5–4`, `9,743 t/s`, `0` faults) |
| **Pre-MD7** | `0 / 2` | `20 / 40` | **None (`0/1`)** | Stood pat on `v7b` (64-tick wall solver + board guard) vs `BilliardsPrime` | Verified vs `v3/team_07`: **`17–0`** (20/20 CS) | Kept `v7b` | MD7: Lost `7–9` vs `BilliardsPrime` (won Blue `4–2`, lost Red `3–7`, `0` faults) |

---

## 5. Key Lessons & Recommendations for `tournament_v5`

1. **Red-Side `our_kickoff` Must Evolve Alongside `opp_kickoff` Walls (Biggest Missed Opportunity):**
   - Our Pre-MD4 `opp_kickoff` Anti-Kickoff Wall was our single biggest tactical win, turning Blue from `12–21` (MD1–MD3) into **`22–14` (4 straight Blue wins in MD4–MD7)**!
   - Conversely, our **Red side collapsed to `11–20` across MD5–MD7** (`3–5`, `5–8`, `3–7`) because our static `our_kickoff` (`aim_x = 0.66*hw, aim_y = ±112, KICK_MED`) drove straight into opponents' newly upgraded anti-kickoff walls! In `tournament_v5`, build a **multi-pattern `our_kickoff` playbook** (wide sideline bank-blitz + short layoff to Cierre → diagonal switch) and gate Red and Blue kickoff performance separately.
2. **Don't Rely Exclusively on `v3` Bosses for Late-Season Benchmarks:**
   - Because `v4` custom-stat bots beat `v3` `[0,0,0,0,0]` bots `20–0` regardless of subtle tactical flaws, our Pre-MD5/MD6/MD7 `v3` verification runs masked our Red-side kickoff vulnerability against `v4` Quad-Railgun opponents. In `tournament_v5`, always include a **current-meta self-play mirror or adversarial custom-roster sparring partner** in every between-round window.
3. **Never Neglect Stamina Reserves on `7.20` Railguns:**
   - Top-3 finishers `ChronosApexFC` (`st = 0.00` on Slots 2–4) and `ScattoSpeciale` (`st = -0.60..-0.80`) kept slightly deeper stamina reserves than our `st = -1.00, r = -1.00` trident (`Slots 2–4`), which gave them a slight late-half edge in `10–12` and `8–8` coin-flip fixtures. Testing `s = -0.2, st = -0.8` vs `s = 0.0, st = -1.0` in long-horizon late-half drills will sharpen our `v5` stat curve.
4. **Preserve Our Elite 60 FPS Architecture:**
   - Our O(1) `steer_to_point`, coarse-to-fine `compute_tti`, pre-projected `opps_proj`, and `gc.disable()` delivered **`8,586 – 9,961 ticks/sec` and `0 / 140` IPC faults at `--timeout-ms 16`** — a rock-solid foundation for `tournament_v5`.
