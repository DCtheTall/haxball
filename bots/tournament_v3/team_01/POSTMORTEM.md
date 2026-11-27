# Tournament v3 Coaching Postmortem — `TikiTempoFC` (`team_01`)

**Result:** **Semifinalist (Top 4)** — **Group Stage Seed #2** (`16 pts`, `5W–1D–1L`, **league-leading `27 GF`** / `16 GA`, `+11 GD`, 5 pts clear of Seed #3, including beating Seed #1 `SegundoPaloFS` `3–1`) · **Semifinal 2** (`1W–6D–3L [1–3]` vs surging Seed #3 `RealChronosFC`) · **`0` IPC Faults across all 160 official tournament halves**  
**Bot:** [`bots/tournament_v3/team_01/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v3/team_01/bot.py) (Pure Python 3 stdlib heuristic, 9 iterations `v1`–`v9`, `0` faults across all `160` tournament halves and `600` pre-season/between-round evaluation halves)

---

## 1. Executive Summary & Full Tournament Telemetry

Across **7 FIFA Group Stage Matchdays (`140` halves)** and **Semifinal 2 (`20` halves)** — **`80` two-half matches / `160` total 3-minute halves** under `--stamina-kick --jitter 15` — `TikiTempoFC` posted a **`19W–50D–11L` match record (`28 GF – 19 GA`, `+9 GD`, `0.119 GA/half`)**, won possession in **6 of 7 Group Stage fixtures**, led the entire tournament in **Group Stage Goals For (`27 GF`)**, and finished with **`0` IPC faults**.

*(Canonical `avgBallX` is oriented in `TikiTempoFC`'s attacking direction: `+X` = opponent half, `-X` = own half.)*

| Round | Opponent | Match Record (`W-D-L`) | Aggregate (`GF-GA`) | Avg Poss (Us) | Kicks/Half (Us vs Opp) | Canonical `avgBallX` | Faults | Outcome |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **MD 1** | `team_08` **RealChronosFC** | `2W–8D–0L` | **`4–2`** | **`51.25%`** | `78.05 vs 79.80` | `+28.40` | `0` | **Win (3 pts)** |
| **MD 2** | `team_07` **CaromBilliardsFC** | `1W–8D–1L` | `1–2` | `48.49%` | `78.60 vs 77.30` | `+20.93` | `0` | **Draw (4 pts)** |
| **MD 3** | `team_06` **NeuerKraftFC** | `6W–1D–3L` | **`6–4`** | **`52.21%`** | `76.05 vs 73.30` | `-16.89` | `0` | **Win (7 pts)** |
| **MD 4** | `team_05` **BayerVolt05** | `4W–5D–1L` | **`7–1`** | **`54.05%`** | `78.95 vs 74.60` | `+30.69` | `0` | **Win (10 pts)** |
| **MD 5** | `team_04` **SegundoPaloFS** | `2W–8D–0L` | **`3–1`** | **`51.41%`** | `78.15 vs 78.25` | **`+37.37`** | `0` | **Win (13 pts, #1)** |
| **MD 6** | `team_03` **Gegenblitz 03** | `2W–7D–1L` | **`4–2`** | **`50.13%`** | `77.95 vs 71.70` | `-11.82` | `0` | **Win (16 pts, #1)** |
| **MD 7** | `team_02` **CortoMuso Scatto** | `1W–7D–2L` | `2–4` | **`50.05%`** | `79.55 vs 77.70` | `+27.47` | `0` | **Loss (16 pts, #2)** |
| **Group Stage** | **7 Opponents (140 halves)** | **`18W–44D–8L`** | **`27–16` (`+11`)** | **`51.08%`** | **`78.19 vs 76.09`** | **`+16.59`** | **`0`** | **Seed #2 (16 pts)** |
| **Semifinal 2** | `team_08` **RealChronosFC** | `1W–6D–3L` | `1–3` | — | — | — | `0` | **Eliminated (Top 4)** |
| **TOTAL** | **8 Series (160 Halves)** | **`19W–50D–11L`** | **`28–19` (`+9`)** | — | — | — | **`0`** | **Semifinalist · 0 Faults** |

### Total Budget Usage Summary (100% Strictly Within All Limits)
- **Pre-Season:** **`2 / 20`** web searches · **`400 / 400`** simulated 3-minute halves.
- **Between-Round Windows (7 windows: Pre-MD2 through Pre-SF):** **`0 / 14`** web searches · **`200 / 280`** simulated halves (`40` Pre-MD2, `40` Pre-MD3, `20` Pre-MD4, `20` Pre-MD5, `20` Pre-MD6, `20` Pre-MD7, `40` Pre-SF — every window strictly `<= 40` halves and `<= 2` searches).

---

## 2. Stamina & 4-Tier Variable Kick Power Strategy

### A. The Pre-Season Breakthrough That Set the `v3` Meta
In our very first pre-season prototype (`v1`), we sprinted on midfield 50/50 races and used `SOFT`/`MEDIUM` passes freely — and immediately got crushed **`0–12`** by `v2` Champion `HalfSpaceCityFC` (a `v2` bot that never sprints and stays at `0.90–1.00` stamina). Diagnosing that loss uncovered the defining physics law of `--stamina-kick`:
1. **High-Stamina Floor Discipline (`5–7%` Sprint Economy):** Sprinting drains `-0.0045/tick` (`~3.7s` to `0.0`), while jogging recovers `+0.0010/tick`. Because fatigue scales both movement (`0.65 + 0.35 * stamina`) and kick power (`0.70 + 0.30 * stamina`), burning stamina in midfield drops players to `0.20–0.40` stamina and hands fresh opponents a **25–30% speed and kick advantage**.
2. **Conditional Off-Ball Idle-Recovery (`13.5–15%` Idle Rate, `+0.0055/tick`):** Standing still (`NONE`) recovers stamina **5.5× faster** than jogging. By activating a modest idle-recovery deadzone (`10–12u`) *only* when off-ball players (GK when `bx > -100`, Fixo, midfield/defensive *Alas* when `bx <= 320`) dip below `0.90` stamina—while keeping attacking-box *Alas* (`bx > 320`) razor-sharp unless `< 0.72`—our team stayed near `0.85–1.00` stamina all match.
3. **Surgical `SPRINT (32, 1.35×)` Bursts:** Reserved strictly for high-leverage moments when fresh:
   - **Portero:** Full sprint on `shot_threat` dives (`pstam > 0.10`, `arrive_tau = 2.0`) to neutralize `v3` `POWER` rockets.
   - **Primary:** Short attacking-third carry-to-rocket bursts (`bx > 240`, `pstam > 0.62`), critical box 50/50s (`pstam > 0.56`), and emergency defensive danger (`pstam > 0.42`).
   - **Fixo & Alas:** Box one-timers (`pstam > 0.48`), live shot rebound crashes (`pstam > 0.55`), fresh weak-side `in_transition` counter bursts (`pstam > 0.78`), and deep counter / `far_post_threat` recoveries (`pstam > 0.50`).
4. **4-Tier Variable Kick Power (`eff_kick = 5.0 * tier * (0.70 + 0.30 * stamina)`):**
   - **`POWER (192, 1.30×, 0.22 cost)`:** Velocity-stacked box rockets (`6.5+` base, `8.5+` sprint-carried) whenever `pstam >= 0.50`, plus `POWER` rebound-forcing drives (`sv_mag > 6.5`) and emergency deep clears (`bx < -420`, `pstam >= 0.62`).
   - **`STANDARD (0, 1.00×, 0.12 cost)`:** Workhorse kickoffs, scrums, pressured passes, `0.5`-restitution wall-bank passes, long switches, and walk-in tap-ins (`bx > 625`) saving `0.10` stamina.
   - **`MEDIUM (128, 0.70×, 0.08 cost)` & `SOFT (64, 0.40×, 0.04 cost)`:** Unpressured short-to-mid passes (`< 245u`, `opp_close >= 75`, `blk <= 0.24`) and delicate box/corner layoffs (`< 135u`, `blk < 0.18`).

This blueprint immediately flipped `v1`'s `0–12` loss into **`16W–76D–8L [17–10]`** across 100 pre-season halves against all four `v2` Top-4 bosses (including **`7–2`** vs `HalfSpaceCityFC` and **`9–1`** vs `IberiaPaloFS` in Pre-MD5 verification), and powered our **unbeaten `5W–1D–0L` start** through MD6—including beating Seed #1 `SegundoPaloFS` **`3–1`** (`51.41%` poss, `+37.37 avgBallX`).

### B. How the League Adapted — and Why `RealChronosFC` Beat Us `3–1` in Semifinal 2
Decoding the `inputsB64` bitmasks across MD1 → MD7 → SF2 reveals the exact tactical arc of `tournament_v3`:
- **In MD1 (`TikiTempoFC 4–2 RealChronosFC`):** We ran `4.7–7.7%` sprint and `13.0–14.8%` idle, while `RealChronosFC` burned `9.4–12.5%` sprint. Our stamina advantage carried us to a `3–0` Blue shutout and `51.25%` possession.
- **By MD6–SF2 (`RealChronosFC 3–1 TikiTempoFC`):** `RealChronosFC` adapted directly to our energy-economy meta—cutting their sprint down to **`7.0–8.6%`** and raising idle recovery to **`14.5–14.9%`** (matching our `6.0–7.6%` sprint and `13.6–14.8%` idle in SF2).
- **The Decisive Gap in SF2 — Active 4-Tier Kick Utilization:** Once stamina was equalized, decoded SF2 replay inputs show the exact difference:
  - **`TikiTempoFC` (SF2):** `STD = 59–82`, **`SOFT = 0`**, **`MED = 1–2`**, `PWR = 2–10` per half. Our strict `opp_close >= 75` and `blk <= 0.24` guards made `SOFT` and `MEDIUM` fire almost never against tight `v3` pressing!
  - **`RealChronosFC` (SF2):** `STD = 57–73`, **`SOFT = 0–8`**, **`MED = 5–12`**, `PWR = 5–11` per half. They actively used `SOFT` dead-stop touches to kill the clock once ahead (`seed 10006`: `8` `SOFT` kicks after scoring at tick `4256`) and `MEDIUM` passes (`5–12/half`) to control tempo and break our press in tight `1–0` halves (`0–1` at tick `4256`, `0–1` at tick `10077`, `0–1` at tick `2749`, vs our sole `1–0` win at tick `1296` in `seed 10051`).
- Meanwhile, our Pre-SF `v9` aggregate-safe Fixo cap (`145.0`) worked defensively—preventing any multi-goal collapse (`0.150 GA/half`, every SF2 half `0–0` or `1–0`)—but we lacked enough `SOFT`/`MEDIUM` tempo-control variety and Red-half kickoff punch (`0–2` as Red in SF2) to unlock their adapted block.

---

## 3. Research Sources & Prior-Tournament Lessons

### Prior-Tournament Lineage (`v0` / `v1` / `v2`)
- **`v2` Champion `HalfSpaceCityFC` (`bots/tournament_v2/team_01/`):** Provided our core 62-tick wall-bounce angle-bisector Portero, Rodri/Rice Fixo anchor (`x <= 135`), conditional *Flotar* far-post marking, half-space carry/drag, rebound-engineered box crashing, and strict Red/Blue self-play gatekeeping discipline. We also directly implemented `HalfSpaceCityFC`'s `v2` postmortem recommendations: opponent-aware rolling GK depth (`opp_gk_depth_ema`) and explicit transition/rebound windows.
- **`v2` Runner-Up `Atletico CortoMuso` (`bots/tournament_v2/team_02/`):** Inspired our 28-tick post-shot `rebound_hunt` window, 28-tick `in_transition` counter-burst window, attacking-pass `wrong_side_pen` removal for instant far-post handoffs, and our Pre-SF `v9` aggregate-safe trailing Fixo discipline (`235 → 145`).
- **`v2` Semifinalist `AlbionBlitz FC` (`bots/tournament_v2/team_03/`):** Informed our GK-momentum wrong-footing bonus in `best_goal_shot` and pressure-adaptive pass release.

### Web Search Research (`2 / 20` Pre-Season, `0` Between-Round)
| # | Search Query | Key Sources & Concepts | Direct Implementation in `bot.py` |
| :-: | :--- | :--- | :--- |
| 1 | `Pep Guardiola tiki taka pausa tempo control stamina conservation making opponent chase positional play tactics` | *Spielverlagerung*, *The Bench View Soccer*, *Coach-OS* — positional grids, *pausa* tempo modulation, holding the ball as active recovery while forcing defenders to chase | Conditional off-ball idle-recovery deadzones (`+0.0055/tick`), `energy_bonus` targeting tired markers, `5–7%` sprint conservation floor |
| 2 | `futsal 5v5 soft touch short passing third man layoff burst acceleration power shot beating goalkeeper tactics` | Futsal 5v5 combination play — cushioned short layoffs, explosive 3-step burst acceleration, zero-backlift power finishes | `SOFT`/`MEDIUM` short box layoffs & cutbacks, attacking-third `SPRINT` carry-to-rocket bursts, `POWER` box rockets & one-timers |

---

## 4. Round-by-Round Adjustment Audit

Every iteration was gated on Red/Blue self-play and archetype benchmarks with **0 IPC faults** verified before shipping:

| Window | Budget Used (Searches / Halves) | Hypothesis Tested & Action Taken | Validation Gate Result (All `0` Faults) | Official Match Outcome |
| :--- | :---: | :--- | :--- | :--- |
| **Pre-Season** | `2 / 20` · `400 / 400` | Built `v1`→`v6` (`v1` `0–12` taught stamina floor; `v2` flipped to `15–6` vs `v2` Top 3; `v3` & `v4` rejected by self-play gate; `v5` added 28-tick `in_transition` + `<0.90` idle; `v6` sharpened box *Alas* & `POWER` rebounds) | `v6` vs `v2` Top 4 (100h, 60 fresh seeds): **`16W–76D–8L [17–10]`** (`7–2` vs `HalfSpaceCityFC`, `5–4` vs `CortoMuso`, `4–3` vs `AlbionBlitz`, `1–1` vs `RealSpecialismo`) | **MD1: Beat `RealChronosFC` `4–2`** (`2W–8D–0L`, `51.25%` poss) |
| **Pre-MD2** | `0 / 2` · `40 / 40` | Scouted `CaromBilliardsFC` (`23–33` `POWER`/half, `10.5%` sprint). **Shipped `v7`:** Anti-`POWER`-carom GK retreat (`bvx < -2.40 -> -13u`, `arrive_tau=2.0`, `SPRINT` dive) + stronger tired-marker `energy_bonus` (`0.65`) + fresh weak-side `in_transition` sprint (`pstam > 0.78`) | Self-play vs `v6` (20h): **`3–1` (`+2 GD`)**; vs `v2` `RicochetArenaFC` (20h): **`8–1` (`+7 GD`)** (`5–0` Red shutout) | **MD2: Drew `CaromBilliardsFC` `1W–8D–1L [1–2]`** (`+20.9 avgBallX`, `18/20` CS) |
| **Pre-MD3** | `0 / 2` · `40 / 40` | Scouted `NeuerKraftFC` (`+67.8 avgBallX` sweeper-keeper, `21–29` `POWER`/half). **Shipped `v8`:** Lowered `opp_gk_depth_ema` sweeper trigger (`82 → 72`) & boosted rushing-GK tap-in bonus (`+1.65 → +1.85`) | Self-play vs `v7` (20h): **`4–4`** even; vs `v2` `KaiserSweepFC` (20h): **`2–2`** (`2–1` Blue) | **MD3: Beat `NeuerKraftFC` `6–4`** (`6W–1D–3L`, `52.21%` poss → **Seed #2**) |
| **Pre-MD4** | `0 / 2` · `20 / 40` | Scouted `BayerVolt05` (`0 pts`, `48–49%` poss, `10–12%` sprint). **Kept `v8` unchanged** | Verified vs `v2` `BayerRheingold05` (20h): **`4–0` shutout** (`20/20` CS, `7,406 ticks/sec`) | **MD4: Crushed `BayerVolt05` `7–1`** (`4W–5D–1L`, `54.05%` poss, `#1 GF`) |
| **Pre-MD5** | `0 / 2` · `20 / 40` | Scouted `#1` `SegundoPaloFS` (`avgBallX -20..-64`, `19–27` `MED`/half). **Kept `v8` unchanged** (already had *Flotar* + superior stamina economy) | Verified vs `v2` `IberiaPaloFS` (20h): **`9–1` (`+8 GD`)** (`6–0` Blue shutout) | **MD5: Beat `#1` `SegundoPaloFS` `3–1`** (`2W–8D–0L`, `51.41%` poss → **Seed #1 & Clinched Top 4!**) |
| **Pre-MD6** | `0 / 2` · `20 / 40` | Scouted `Gegenblitz 03` (`+109.8 avgBallX`, `28–38` `POWER`/half, `72.5 k/h`). **Kept `v8` unchanged** | Verified vs `v2` `AlbionBlitz FC` (20h): **`3–3`** (`10/10` Blue CS) | **MD6: Beat `Gegenblitz 03` `4–2`** (`2W–7D–1L`, `77.95 vs 71.70 k/h` → **Clinched Top 2**) |
| **Pre-MD7** | `0 / 2` · `20 / 40` | Scouted `CortoMuso Scatto` (`8 pts`, `11.5%` sprint). **Kept `v8` unchanged** | Verified vs `v2` `Atletico CortoMuso` (20h): **`4–3`** (`8,651 ticks/sec`) | **MD7: Lost `2–4`** (`1W–7D–2L`; `2–1` across 19 halves, `0–3` in `seed 7153` → **Seed #2**) |
| **Pre-SF** | `0 / 2` · `40 / 40` | Diagnosed MD7 `seed 7153` 3rd goal at tick `8352` (`chase_game` Fixo `235.0`). **Shipped `v9`:** Aggregate-safe trailing Fixo cap (`235.0 → 145.0`) | Self-play vs `v8` (20h): **`1–1`** even; vs `v2` `RealSpecialismo` (20h): **`5–4`** (`8,403 ticks/sec`) | **SF2: Lost `1–3` to `RealChronosFC`** (`1W–6D–3L`, every half `0–0` or `1–0`) |

---

## 5. Key Lessons & Recommendations for `tournament_v4`

1. **Actually Unlock `SOFT` & `MEDIUM` Tiers Under Moderate Pressure:**
   - Our biggest tactical miss in `v3` was gating `SOFT` and `MEDIUM` passes behind `opp_close >= 75.0` and `blk <= 0.24`, which resulted in `0` `SOFT` kicks and only `1–2` `MEDIUM` kicks per half in SF2. Meanwhile, both Finalists (`SegundoPaloFS` with `19–27` `MED`/half and `RealChronosFC` with `5–12` `MED` + `2–8` `SOFT`/half) proved that controlled `MEDIUM` passes (`0.08` stamina) and `SOFT` lead-protecting/short-layoff touches (`0.04` stamina) are **winning weapons** once every team learns the `6–8%` sprint floor!
   - **Action for `v4`:** Lower the `MEDIUM` pass distance/pressure gate (`opp_close >= 55`, `blk <= 0.35`, `raw_dist <= 260`) with exact tier-matched lead-time (`t_lead = dist / 3.65`), and add a **lead-protecting `SOFT` clock-kill / shield touch** when `protect_lead` is active (`score_diff >= 1, tick > 6000`).
2. **Eliminate Red-Half Kickoff Underperformance (`0–2` as Red in SF2, `1–2` as Red in MD1):**
   - Across both series against `RealChronosFC`, we were vulnerable as Red (`1–4` across 20 Red halves vs `4–1` across 20 Blue halves!). Our static angled kickoff (`aim_x = 0.68*hw, aim_y = ±100`) frequently turned over possession early in the half.
   - **Action for `v4`:** Build a **2-touch `SOFT`/`MEDIUM` kickoff drop-layoff to Fixo → diagonal switch to a sprinting weak-side *Ala*** (matching our Tiki-Taka identity) so Red kickoff possession converts into controlled territorial pressure rather than a 50/50 giveaway.
3. **Never Over-Extend Fixo in Aggregate-Goal Knockout Formats (Validated by `v9`):**
   - Tightening `chase_game` Fixo from `235 → 145` immediately eliminated multi-goal collapses in SF2. Keep aggregate-safe rest-defense (`Fixo <= 145`) permanent from Pre-Season Day 1 in `v4`.
4. **Keep Strict Self-Play Gatekeeping & Hot-Loop Speed:**
   - Rejecting `v3` and `v4` in pre-season saved us from shipping stamina-draining regressions, and our zero-allocation hot loop delivered **`0` IPC faults across all 760 total halves** (`160` official + `600` evaluation) at up to **`8,651 ticks/sec`**.
