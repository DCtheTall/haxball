# Tournament v4 Coaching Postmortem — `LiberoCannonFC` (`team_06`)

**Tournament:** `tournament_v4` — Zero-Sum Player Stat Customization & 60 FPS Edition (`huge` `1500×640`, 5v5, `--player-stats --timeout-ms 16 --jitter 15`)  
**Final Finish:** **🥈 Championship Runner-Up & Group Stage Seed #1 Champion**  
- **Historic Turnaround:** From **8th place (`1 pt`, `0W–1D–6L`, `-12 GD`)** in `tournament_v3` (`NeuerKraftFC`) to **Seed #1 (`18 pts`, `6W–0D–1L`, `74 GF – 53 GA`, `+21 GD`)** and **Championship Finalist** in `tournament_v4`!
- **Group Stage:** **#1 Seed** — **`18 pts` (`6W–0D–1L`)**, **`74 GF – 53 GA` (`+21 GD`, #1 in Points, #1 in Goal Difference)**
- **Semifinal 1 (`#1 vs #4`):** Defeated `VoltScouter05` (`team_05`) **`4W–2D–4L [Agg 8–7]`** (`0` faults)
- **Championship Final (`#1 vs #3`):** Fell by a single aggregate goal to defending champion `ChronosApexFC` (`team_08`) **`4W–3D–3L [Agg 9–10]`** — winning more matches than the champion (`4` vs `3`) and authoring the Final Highlight Half (`ChronosApexFC 0–2 LiberoCannonFC`, `seed 10058`, `56.0%` poss)!
- **Overall Official Record (9 Series · 90 Two-Half Matches · 180 Halves):** **`7–0–2` in series (`91 GF – 70 GA`, `+21 GD`)**, **`0 / 180` official IPC faults** at `--timeout-ms 16`.
- **Bot File:** [`bots/tournament_v4/team_06/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v4/team_06/bot.py) (Pure Python 3 stdlib, `--player-stats` native).

---

## 1. Final Standing & Season Summary

`LiberoCannonFC` (`team_06`) authored the single biggest leap in tournament history, evolving `v3`'s 8th-place `NeuerKraftFC` into `tournament_v4`'s **Seed #1 juggernaut** and taking defending champion `ChronosApexFC` to the final wire (`4W–3D–3L`, `9–10` aggregate). Across **180 official 3-minute halves** at strict 60 FPS (`--timeout-ms 16`), `LiberoCannonFC` logged **`0` IPC faults**, won **6 of 7 Group Stage fixtures** (beating every fellow Top-4 semifinalist in the Group Stage: `ChronosApexFC 9–8`, `ScattoSpeciale 10–3`, and `VoltScouter05 12–7`), and posted a **`+21` overall Goal Difference (`91 GF – 70 GA`)**.

| Round | Opponent | Build | Series Outcome | Match Record `[GF–GA]` | Red Split | Blue Split | Canonical `avgBallX` | Faults |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **MD 1** | `CannonBlitz04` (`team_03`) | `v4` | **WIN (`3 pts`)** | **`6W–1D–3L [8–5]`** | `4–2` | `4–3` | `+33.59` | `0` |
| **MD 2** | `ChronosApexFC` (`team_08`) | `v4` | **WIN (`3 pts`)** | **`4W–3D–3L [9–8]`** | `5–2` | `4–6` | `+4.68` | `0` |
| **MD 3** | `TempoSculptFC` (`team_01`) | `v4` | **WIN (`3 pts`)** | **`4W–4D–2L [13–10]`** | `8–6` | `5–4` | `+66.53` | `0` |
| **MD 4** | `PaloEspecialFS` (`team_04`) | `v4` | Loss (`0 pts`) | `3W–1D–6L [8–13]` | `5–8` | `3–5` | `+17.61` | `0` |
| **MD 5** | `ScattoSpeciale` (`team_02`) | `v5_md5` | **WIN (`3 pts`)** | **`6W–3D–1L [10–3]`** | `6–1` | `4–2` | `+30.51` | `0` |
| **MD 6** | `BilliardsPrime` (`team_07`) | `v5_md5` | **WIN (`3 pts`)** | **`5W–3D–2L [14–7]`** | `8–4` | `6–3` | `+60.99` | `0` |
| **MD 7** | `VoltScouter05` (`team_05`) | `v5_md5` | **WIN (`3 pts`)** | **`4W–5D–1L [12–7]`** | `6–3` | `6–4` | `+39.76` | `0` |
| **Group Stage** | **7 Opponents (140h)** | `v4→v5_md5` | **SEED #1 (`18 pts`)** | **`32W–20D–18L [74–53]`** | **`42–26`** | **`32–27`** | **`+36.24`** | **`0`** |
| **Semifinal 1** | `VoltScouter05` (`team_05`, #4) | `v5_md5` | **ADVANCE** | **`4W–2D–4L [8–7]`** | — | — | — | `0` |
| **FINAL** | `ChronosApexFC` (`team_08`, #3) | `v5_md5` | **🥈 Runner-Up** | **`4W–3D–3L [9–10]`** | — | — | — | `0` |
| **ALL-IN** | **9 Series (180 Halves)** | — | **Runner-Up (#1 Seed)** | **`40W–25D–25L [91–70]`** | — | — | — | **`0 / 180`** |

*(Notice our territorial dominance: positive canonical `avgBallX` in **all 7 Group Stage Matchdays**, averaging **`+36.24`**!)*

---

## 2. Zero-Sum Stat Allocation & 60 FPS Engineering

### The Only Attacking-Kick Libero GK in `tournament_v4`
While every other top team dumped GK `kick` to `-1.0` (`4.0` kick strength) in favor of pure dive-sprint/regen, `LiberoCannonFC` stayed true to our **Sweeper-Keeper Cannon Playmaker & Breakaway Wingers** identity — and mathematically exploited the asymmetric piecewise-linear bounds of `--player-stats`:

| Slot | Role | `cruise` | `sprint` | `kick` | `stamina` | `regen` | Derived Physical Attributes |
| :---: | :--- | :-: | :-: | :-: | :-: | :-: | :--- |
| **0** | **Libero Cannon GK** | `+1.0` | `0.0` | `+1.0` | `-1.0` | `-1.0` | `cruise=0.125`, `sprint_accel=0.16875`, **`kick=7.20 (POW 9.36)`**, `max_stam=0.80`, `regen=0.0040` |
| **1** | **Kaiser Fixo Anchor** | `+1.0` | `-0.2` | `+0.8` | `-0.6` | `-1.0` | `cruise=0.125`, `sprint_accel=0.16500`, **`kick=6.76 (POW 8.79)`**, **`max_stam=0.88`**, `regen=0.0040` |
| **2** | **Kimmich Cannon Pivot** | `+1.0` | `0.0` | `+1.0` | `-1.0` | `-1.0` | `cruise=0.125`, `sprint_accel=0.16875`, **`kick=7.20 (POW 9.36)`**, `max_stam=0.80`, `regen=0.0040` |
| **3** | **Breakaway Cannon Winger Top** | `+1.0` | `0.0` | `+1.0` | `-1.0` | `-1.0` | `cruise=0.125`, `sprint_accel=0.16875`, **`kick=7.20 (POW 9.36)`**, `max_stam=0.80`, `regen=0.0040` |
| **4** | **Breakaway Cannon Winger Bot** | `+1.0` | `0.0` | `+1.0` | `-1.0` | `-1.0` | `cruise=0.125`, `sprint_accel=0.16875`, **`kick=7.20 (POW 9.36)`**, `max_stam=0.80`, `regen=0.0040` |

**Why this roster dominated the Group Stage (`+21 GD`, `+36.2 avgBallX`):**
1. **Compounding `cruise (+1.0)` + `kick (+1.0)` ROI:** `cruise=+1.0` (`0.125`) boosts jogging (+25%), kicking acceleration (+25%), AND compound sprint (`0.16875`, +25% over `v3` even at `sprint=0.0`!). Meanwhile `kick=+1.0` (`7.20`, +44%!) turns **`MEDIUM (0.70×)` into `5.04`** (stronger than `v3` `STANDARD` for `-0.08` stamina), **`STANDARD (1.00×)` into `7.20`** (stronger than `v3` `POWER` for `-0.12` stamina), and **`POWER (1.30×)` into `9.36`**!
2. **True Libero GK Cannon Playmaking:** Fixed Slot `0` scanned upfield for wide-coiled breakaway wingers whenever gaining box control, launching `7.20` `STANDARD` and `9.36` `POWER-Clear` vertical outlets (`mem.libero_launch_tick`) that triggered synchronized winger sprints — flipping defensive box recoveries into instant opponent-half territory (`+36.2 avgBallX` across all 7 Matchdays!).
3. **100% Attribute-Native Kinematics & Blind-Scouting Inference:** Every own player's `attributes` (`cruiseAccel`, `sprintMult`, `maxKickStrength`, `maxStamina`) were cached once and fed directly into `steer_to_point`, `compute_tti`, `velocity_compensated_kick_dir`, `best_goal_shot`, `med_pass_max_dist`, and `stamina / maxStamina` fatigue ratios. Live blind scouting inferred enemy cannons (`bvx < -6.8 -> opp_cannon_seen` for `-6u` GK depth pull) and enemy GK mobility (`opp_gk_speed_scale`).
4. **Honest Analysis of the `9–10` Final Margin vs `ChronosApexFC`:**
   - We won more matches (`4W–3D–3L`) and dominated `seed 10058` (`2–0` Blue shutout, `56.0%` poss), proving our `7.2` Libero GK + `0.16875` sprint cannons were dead-even with the defending champions.
   - Where `ChronosApexFC` edged us by a single aggregate goal (`10–9`) was their **`1.00` `max_stamina` (`1.10` on Fixo)** vs our **`0.80` `max_stamina` (`0.88` on Fixo)** on prolonged multi-goal halves: because kick costs (`-0.22` `POWER`) and sprint drain (`-0.0045/tick`) are absolute rather than proportional to `max_stamina`, a `0.80` tank loses `27.5%` ratio per `POWER` shot vs `22.0%` for `1.00`, giving them a tiny late-half freshness edge when both teams traded heavy `POWER` exchanges.

### 60 FPS (`--timeout-ms 16`) Hot-Loop Engineering (`0 / 180` Official Faults)
- **`gc.disable()`**: Eliminated cyclic GC latency spikes completely (zero reference cycles thanks to `__slots__` on `MatchMemory`).
- **Coarse-to-Fine `compute_tti` (step 4 -> refine `-3..-1`) + Early-Exit `compute_opp_tti_capped`**: Cut our #1 `cProfile` hotspot (`38%` of runtime) by >2× with zero accuracy loss.
- **Precomputed Opponent Lookaheads (`opps_pred`) & Cached Own Attributes (`self.own_attrs`)**: Eliminated redundant per-tick dict lookups and vector multiplies inside `lane_blocked_score`.
- **Result**: **`1.34 ms` per 10-match batch (`7,439 ticks/sec` isolated; up to `7,089 ticks/sec` live IPC)** — a **12× safety margin** under `--timeout-ms 16`, yielding **`0 / 180` official IPC faults**!

---

## 3. Prior Research & Tactical Evolution

- **Direct Lineage from `v3` Postmortems & Code (`0` web searches needed):**
  - Studied `v3` Champion `RealChronosFC` (`team_08`), Runner-Up `SegundoPaloFS` (`team_04`), Semifinalist `TikiTempoFC` (`team_01`), and our direct predecessor `NeuerKraftFC` (`team_06`).
  - Solved every single `v3` `NeuerKraftFC` flaw from Pre-Season Day 1: eliminated kickoff-freeze bugs via direct `phase` tracking, replaced excessive `POWER`-kick stamina burn with attribute-scaled `MEDIUM` (`5.04` impulse at `-0.08` stam, firing `15–31/half`!), added Mourinho `LOCKDOWN_LATE` `SOFT` corner-pins (`4–11/half` closing out `1–0` and `2–0` wins!), and kept `12–13%` off-ball idle recovery.
- **The Pre-Season Self-Play Ladder (`v1 → v4`):**
  - Systematically climbed the zero-sum `kick` gradient via strict Red/Blue self-play gates: `v2` (anti-cannon GK + Libero wide channels) beat `v1` `9–5` (`+4 GD`), `v3` (`kick=+0.8` Wingers) beat `v2` `8–4` (`+4 GD`), and **`v4` (`kick=+1.0` `7.2` Full-Cannon Wingers + Pivot) crushed `v3` `13–1` (`+12 GD`, `9–0` Blue CS!)**.
  - Rejected `v5` (`0.88` tank / `-0.4` sprint, lost `6–9` vs `v4`) and `v6` (Slot 1 `7.2`/`0.84` stam + box `SOFT` evade, lost `5–10` vs `v4`), proving Slot 1 Fixo's `0.88` stamina tank was essential.
  - Final Pre-Season `v4` swept all four `v3` Top-4 bosses **`63W–17D–0L [89 GF – 0 GA]` (80/80 clean sheets!)**.
- **The Mid-Season Turning Point (`MD4 → v5_md5`):**
  - After starting `3–0–0` (`#1`), our MD4 `8–13` upset loss to `PaloEspecialFS` exposed a single structural flaw via `inputsB64` forensics: when trailing `0–1`, our `chase_trail`/`desperate_chase` Fixo caps (`220`/`320`) and `0.35` sprint floor (`12%` sprint) triggered `0–3` and `0–2` counter-attack collapses.
  - Shipping **`v5_md5`** (aggregate-safe Fixo caps `155`/`185`, `camp_ticks > 75 → 105`, always tracking `danger_opp`, `0.50` chase sprint floor) immediately beat our MD4 build **`7–4` (`+3 GD`, winning both sides)** in self-play and launched a **`4–0–0` tear** (`10–3` vs `#2 ScattoSpeciale`, `14–7` vs `BilliardsPrime`, `12–7` vs `#4 VoltScouter05`, `8–7` SF1 vs `#4 VoltScouter05` — **`44 GF – 24 GA`, `+20 GD`**, with zero multi-goal collapses in the Knockouts!).

---

## 4. Round-by-Round Adjustment & 1-Player Roster-Change Audit

Every budget limit (`<= 20` pre-season searches, `<= 400` pre-season halves; `<= 2` searches, `<= 40` halves, and `<= 1` player stat vector changed per between-round window) was strictly obeyed.

| Window | Searches | Halves | Roster Slot Changed (`<= 1`) | Hypothesis / Candidate Tested | Validation Gate (`--player-stats --jitter 15 --timeout-ms 16`) | Shipped? | Official Round Result |
| :--- | :---: | :---: | :---: | :--- | :--- | :---: | :--- |
| **Pre-Season** | `0 / 20` | `300 / 400` | All 5 designed | `v1`→`v2` (`9–5`)→`v3` (`8–4`)→**`v4`** (`13–1` vs `v3`!); rejected `v5` (`6–9`) & `v6` (`5–10`) | `v4` vs `v3` Top-4 (80h): **`63W–17D–0L [89–0]` (80/80 CS!)**, `1.34 ms/batch` | **`v4`** | MD1: **WIN `8–5`** vs `CannonBlitz04` |
| **Pre-MD2** | `0 / 2` | `40 / 40` | **0 slots** | Tested `v5_md2` tighter `0.82` sprint floors + wider idle parking vs `ChronosApexFC` | Self-play vs MD1 (20h): `9–12` (`-3 GD`, rejected); MD1 vs `v3/team_08` (20h): **`29–0` (20/20 CS)** | Reverted (`v4`) | MD2: **WIN `9–8`** vs `#1 ChronosApexFC` (→ **#1**) |
| **Pre-MD3** | `0 / 2` | `20 / 40` | **0 slots** | Stand pat on unbeaten `#1` build vs `0–2` `TempoSculptFC` | Verified vs `v3/team_01` (20h): **`18–2`** (`7,025 t/s`, `0` faults Red) | Kept (`v4`) | MD3: **WIN `13–10`** vs `TempoSculptFC` (`3–0–0` #1) |
| **Pre-MD4** | `0 / 2` | `20 / 40` | **0 slots** | Stand pat on unbeaten `3–0–0` build vs `PaloEspecialFS` | Verified vs `v3/team_04` (20h): **`26–0` (20/20 CS, `7,089 t/s`)** | Kept (`v4`) | MD4: Loss `8–13` vs `PaloEspecialFS` |
| **Pre-MD5** | `0 / 2` | `40 / 40` | **0 slots** | **`v5_md5`:** Aggregate-safe trailing Fixo (`155`/`185`, `camp>75→105`), `0.50` chase sprint floor | **Self-play vs MD4 (20h): `7–4` (`+3 GD`, won both sides!)**; vs `v3/team_02` (20h): **`19–0` (20/20 CS)** | **SHIPPED (`v5_md5`)** | MD5: **WIN `10–3`** vs `#2 ScattoSpeciale` (→ **Sole #1**) |
| **Pre-MD6** | `0 / 2` | `20 / 40` | **0 slots** | Stand pat on `v5_md5` vs `BilliardsPrime` (62-tick wall solver + board guard already live) | Verified vs `v3/team_07` (20h): **`17–0` (20/20 CS)** | Kept (`v5_md5`) | MD6: **WIN `14–7`** vs `BilliardsPrime` (**Clinched Top 4!**) |
| **Pre-MD7** | `0 / 2` | `20 / 40` | **0 slots** | Stand pat on `v5_md5` (`24–10` in MD5–MD6) vs `VoltScouter05` | Verified vs `v3/team_05` (20h): **`29–0` (20/20 CS)** | Kept (`v5_md5`) | MD7: **WIN `12–7`** vs `VoltScouter05` (**SEED #1!**) |
| **Pre-SF1** | `0 / 2` | `20 / 40` | **0 slots** | Strict playoff gatekeeping on `36–17` `v5_md5` for `VoltScouter05` rematch | Verified vs `v3/team_08` (20h): **`27–0` (20/20 CS, `6,447 t/s`)** | Kept (`v5_md5`) | SF1: **WIN `8–7` Agg** vs `#4 VoltScouter05` (**FINAL!**) |
| **Pre-Final** | `0 / 2` | `20 / 40` | **0 slots** | Keep `4–0–0` `v5_md5` untouched for `ChronosApexFC` rematch | Verified vs `v3/team_08` (20h): **`28–0` (20/20 CS, `5,906 t/s`)** | Kept (`v5_md5`) | FINAL: **Runner-Up `4W–3D–3L [9–10]`** (0 faults) |
| **TOTAL** | **`0 / 36`** | **`500 / 720`** | **`0` mid-season changes** | — | **`0 / 180` Official IPC Faults at `--timeout-ms 16`** | — | **Seed #1 & 🥈 Championship Runner-Up** |

---

## 5. Key Lessons & Recommendations for `tournament_v5`

1. **The Attacking-Kick Libero GK (`+1.0` `kick = 7.20`) Is a Genuine Championship Weapon:**
   - Being the sole team to invest `+1.0` `kick` in Slot `0` turned defensive box recoveries into `+36.2` canonical `avgBallX` and `#1 Seed (18 pts, +21 GD)` across the Group Stage. Preserve the `7.2` Libero Cannon GK as our signature identity!
2. **Test a Single-Slot Stamina-Tank Upgrade (`max_stamina = 0.90–1.00`) for Knockout Rematches Against `1.00`-Stamina Opponents:**
   - Our `0.80`-stamina wingers dominated 8 of 9 series, but in the `9–10` Final against `ChronosApexFC`'s `1.00`-stamina cannons, testing a 1-slot pre-Final tweak (e.g., Slot 2 Pivot at `cruise: 1.0, sprint: -0.6, kick: 1.0, stamina: -0.4, regen: -1.0` -> `0.92` tank) against a simulated `1.00`-stamina local mirror proxy could close that 1-goal late-half stamina margin!
3. **Never Neglect Aggregate-Safe Trailing Defense:**
   - Shipping `v5_md5` (`chase_trail` Fixo `220 → 155`, `desperate_chase` `320 → 185`) turned our season around immediately (`10–3`, `14–7`, `12–7`, `8–7`). Build aggregate-safe trailing caps into Pre-Season `v1` from Day 1 in `v5`.
4. **Keep `gc.disable()` + Coarse-to-Fine TTI + Strict Self-Play Gatekeeping:**
   - Our `1.34 ms/batch` hot loop delivered **`0 / 180` official IPC faults** at `--timeout-ms 16`, and our strict self-play gate rejected three subtle regressions (`v5`, `v6`, `v5_md2`) while validating every true upgrade (`v2`, `v3`, `v4`, `v5_md5`).
