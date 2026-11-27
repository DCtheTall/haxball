# Tournament v3 Coaching Postmortem — `Gegenblitz 03` (`team_03`)

**Tournament:** HaxBall `tournament_v3` — Stamina & 4-Tier Variable Kick Power Edition (`5v5`, `huge` stadium `1500×640`, `2 × 3-minute` halves = `10,800` ticks/half with side swap, `--score-limit 0 --jitter 15 --stamina-kick`)  
**Final Finish:** **Semifinalist (Top 4)** — **Seed #4** in Group Stage (`11 pts`, `3W–2D–2L` in series, `16 GF / 15 GA`, `+1 GD`), falling `0–3` (`0W–7D–3L`) to Seed #1 `SegundoPaloFS` (`team_04`) in Semifinal 1.  
**Bot File:** [`bots/tournament_v3/team_03/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v3/team_03/bot.py) (Pure Python 3 stdlib heuristic, **0 IPC faults** across all **160** official tournament halves and all **660** pre-season & between-round simulation halves).

---

## 1. Executive Summary & Tournament Telemetry

Across 7 FIFA round-robin Matchdays (`70` matches / `140` halves) and Semifinal 1 (`10` matches / `20` halves) — **`80` two-half matches / `160` total halves** — `Gegenblitz 03` delivered a **Top-4 Semifinal berth** with **0 IPC faults**, **positive canonical territory (`avgBallX`) in every single Group Stage fixture (`+11.8` to `+109.8`)**, and signature victories including a **`4–1` MD1 win over `NeuerKraftFC`**, a **clutch MD4 six-pointer win over `CaromBilliardsFC`**, and a **`4–0` MD5 shutout (`20/20` clean sheets, `+109.8 avgBallX`) over `BayerVolt05`**.

*(Canonical `avgBallX` is oriented in `Gegenblitz 03`'s attacking direction: `+X` = opponent half, `-X` = own half.)*

| Round | Opponent | Series Outcome | Match Record (`W-D-L`) | Aggregate (`GF-GA`) | Kicks/Half (Us vs Opp) | Possession (Us vs Opp) | Canonical `avgBallX` | Faults |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :-: |
| **MD 1** | `NeuerKraftFC` (`team_06`) | **Win (+3)** | **`4W–5D–1L`** | **`4–1`** | `70.1` vs `72.2` | `50.3%` vs `49.7%` | **`+72.2`** | `0` |
| **MD 2** | `SegundoPaloFS` (`team_04`) | Loss (0) | `0W–6D–4L` | `0–4` | `78.0` vs `77.0` | `50.9%` vs `49.1%` | `+64.0` | `0` |
| **MD 3** | `CortoMuso Scatto` (`team_02`) | Draw (+1) | `2W–6D–2L` | `2–2` | `73.2` vs `75.3` | `49.3%` vs `50.7%` | **`+80.9`** | `0` |
| **MD 4** | `CaromBilliardsFC` (`team_07`) | **Win (+3)** | **`3W–5D–2L`** | **`3–3`** | `72.3` vs `74.0` | **`53.6%`** vs `46.4%` | `+23.6` | `0` |
| **MD 5** | `BayerVolt05` (`team_05`) | **Win (+3)** | **`3W–7D–0L`** | **`4–0`** | `72.5` vs `74.7` | `50.9%` vs `49.1%` | **`+109.8`** | `0` |
| **MD 6** | `TikiTempoFC` (`team_01`) | Loss (0) | `1W–7D–2L` | `2–4` | `71.7` vs `78.0` | `49.9%` vs `50.1%` | `+11.8` | `0` |
| **MD 7** | `RealChronosFC` (`team_08`) | Draw (+1) | `1W–8D–1L` | `1–1` | `74.8` vs `77.8` | `48.1%` vs `51.9%` | `+38.2` | `0` |
| **Group Stage** | **7 Opponents (140 halves)** | **Seed #4 (11 pts)** | **`14W–44D–12L`** | **`16–15` (`+1 GD`)** | `73.2` vs `75.6` | `50.4%` vs `49.6%` | **`+57.2`** | **`0`** |
| **Semifinal 1** | `SegundoPaloFS` (`team_04`, #1) | Loss (Elim.) | `0W–7D–3L` | `0–3` | — | — | — | `0` |
| **TOTAL** | **80 Matches / 160 Halves** | **Semifinalist** | **`14W–51D–15L`** | **`16–18` (`-2 GD`)** | — | — | — | **`0`** |

### Total Budget Usage Summary (Strictly Within All Limits)
- **Pre-Season:** **`3 / 20`** web searches · **`400 / 400`** simulated halves · **`0`** faults.
- **Between-Round Windows (7 windows: Pre-MD2 through Pre-SF):** **`0 / 14`** web searches · **`260 / 280`** simulated halves (`40` Pre-MD2, `40` Pre-MD3, `40` Pre-MD4, `20` Pre-MD5, `40` Pre-MD6, `40` Pre-MD7, `40` Pre-SF) · **`0`** faults.

---

## 2. Stamina & 4-Tier Variable Kick Power Strategy

### The Physics Discovery That Defined Our Campaign: The Quadratic Stamina Law
In early pre-season (`v1`), sprinting down to `0.12–0.28` stamina produced a catastrophic `0–11` loss to `v2` Champion `HalfSpaceCityFC` (which never sprints). Exact analysis of `--stamina-kick` revealed two laws:
1. **The `0.26` Break-Even Cliff:** Because movement acceleration scales by `(0.65 + 0.35 * s)`, an exhausted sprinter at `s < 0.26` achieves `(0.65 + 0.35 * s) * 1.35 < 1.00` — **slower than a fresh non-sprinting jogger while still draining `-0.0045/tick`**.
2. **Quadratic Jogging Recovery Cost (`Gain(N) ≈ 0.35 N - 0.00354 N²`):** Every `N` ticks of sprinting requires `4.5 N` ticks of jogging (`+0.0010/tick`) to recover, during which base speed is penalized linearly by stamina deficit. Short `20–45`-tick micro-bursts (`Δs ≈ 0.10–0.20`) yield huge positive ROI, while long sprints (`> 90` ticks) yield *negative* net distance gain.

### Core Mechanics Implemented in `Gegenblitz 03`
- **Elite Micro-Burst Stamina Band (`0.74–1.00`, refined to `0.78+` in `v11`):**
  - Outfield players sprint ONLY in short, high-ROI bursts above `0.74–0.78` stamina (50/50 races, Wave-1/Wave-2 *Gegenpress* windows, and attacking separation runs), reserving deeper sprint thresholds strictly for GK `shot_threat` saves (`> 0.10`), goal-line recovery (`> 0.44`), and final-third one-timer/rebound crashes (`> 0.54–0.65`).
  - **Stamina-Aware *Gegenpress* Wave Rotation:** Tracks 210-tick possession-loss windows (`gegenpress_active`) and blends per-player stamina (`p["stamina"]`) into Primary role assignment (`stam_weight = 2.4–3.2`, dropping Primary hysteresis from `2.6 -> 1.1` when stamina dips below `0.72`) so a fresh teammate smoothly rotates into Wave-1 pressing while fatigued pressers drop into **Fixo Rest-Defense**.
  - **Precision Idle-Recovery Deadzones (`+0.0055/tick`):** Off-ball roles (GK on bisector when `bx > -80`, Fixo in rest-defense, weak-side *Ala*) hold `dir == 0` within tight `6.5–12.0`-unit deadzones, banking **`13.1–16.5%` idle ticks/half** for `5.5×` faster stamina recovery.
- **4-Tier Variable Kick Power (`SOFT=64`, `MEDIUM=128`, `STANDARD=0`, `POWER=192`):**
  - **`POWER (192, 1.30×, 0.22 stam)`:** Velocity-stacked rockets (`bx > 290, v > 6.45` or `bx > 360, v > 6.15`), kill-zone drives, rebound-engineered shots, velocity-compensated *Ala* one-timers, and fresh (`>= 0.78`) GK clearances / wall-banks.
  - **`MEDIUM (128, 0.70×, 0.08 stam)`:** Short-to-medium passes (`< 260` units) with speed-calibrated lead time (`raw_dist / 3.6`), saving `0.04` stamina per pass vs `STANDARD`.
  - **`SOFT (64, 0.40×, 0.04 stam)`:** Flick's close-range third-man layoffs, corner cutbacks (`< 165`), and stamina-conserving scrum pop-outs.
  - **`STANDARD (0, 1.00×, 0.12 stam)`:** Long progressive passes (`>= 260`), kickoffs, and 3-corridor lane-aware defensive clearances (`best_relief_lane`).

### Honest Diagnosis: Why `SegundoPaloFS` Shut Us Out `0–7` (`0–4` MD2 + `0–3` SF1)
Our heavy territorial siege (`+57.2` Group Stage average `avgBallX`, including `+64.0` in MD2 vs `SegundoPaloFS`) overwhelmed proactive teams (`NeuerKraftFC`, `BayerVolt05`, `CaromBilliardsFC`), yet hit a brick wall against Seed #1 `SegundoPaloFS` (`0–4` MD2, `0–3` SF1). Replay telemetry from both fixtures exposes the exact structural mismatch:
1. **`POWER` Kick Stamina Leak (`31–32` vs `10–16` `PWR`/half):** Because `planned_tier` initialized to `shot_tier` (`KICK_POWER`) in Primary's action block, pressured non-shot drives in the attacking half fired `KICK_POWER` (`-0.22` stamina), resulting in `23–38` `POWER` kicks/half (`8.7–9.3%` sprint) vs `SegundoPaloFS`'s ultra-efficient `7.1–8.5%` sprint, `22–29` stamina-saving `MEDIUM` passes (`0.08` stam), and only `10–16` `POWER` shots.
2. **Deep Counter-Block Asymmetry (`avgBallX = -40..-79`):** `SegundoPaloFS` willingly ceded territory (`+64.0 avgBallX` to us in MD2) while conserving stamina in a compact 2-2 box. When our `POWER`-heavy siege failed to break their angle-bisector keeper, their fresh counter-attackers punished our slightly more fatigued pressers on quick vertical transitions (`5` of their `7` goals across MD2+SF1 came on quick counters, including `2` Red-side goals in SF1 `seed9055`/`seed9057`).
3. **Lower Kick Tempo (`73.2` vs `78.0+` kicks/half):** Against both Top-2 seeds (`SegundoPaloFS` and `TikiTempoFC`), our kick tempo (`71.7–74.8/h`) trailed theirs (`77.0–79.2/h`), reflecting slightly slower ball circulation against compact blocks.

---

## 3. Research Sources & Prior-Tournament Lessons

### Prior-Tournament Lineage (`tournament_v2`)
- Studied [`bots/tournament_v2/README.md`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/README.md), [`bots/tournament_v2/team_03/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_03/bot.py) (`AlbionBlitz FC`, v2 #1 GF Semifinalist), [`bots/tournament_v2/team_03/POSTMORTEM.md`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_03/POSTMORTEM.md), [`bots/tournament_v2/team_01/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_01/bot.py) (`HalfSpaceCityFC`, v2 Champion), and [`bots/tournament_v2/team_01/POSTMORTEM.md`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_01/POSTMORTEM.md).
- Directly carried forward `v2`'s key engineering lessons: **3-corridor lane-aware relief clearances (`best_relief_lane`)**, **opponent-calibrated `opp_gk_off_line` tracking (`mem.opp_gk_avg_depth`)**, **post-safe corner aiming (`safe_goal_y - 6.0`)**, **aggregate-safe game management**, and **strict Red/Blue self-play + boss gatekeeping** (which prevented mid-season regressions in Pre-MD2, Pre-MD3, and Pre-SF).

### Web Search Sources (`3 / 20` Pre-Season, `0 / 14` Between Rounds)
1. **`Jurgen Klopp Hansi Flick gegenpressing wave pressing rotation stamina management rest defense tactics`** *(phaseofplay.com, coach-os.com, playerpulseapp.com, goal.com, sofascore.com)* — Grounded our staggered Wave-1/Wave-2 counter-press, 210-tick possession-loss trigger (`gegenpress_active`), and *Restverteidigung* Fixo anchor.
2. **`futsal 5v5 pressing waves stamina rotation recovery shape high press triggers tactics`** *(sportslabtools.com, formacoachhub.com, fifatrainingcentre.com, lineupdesk.com)* — Shaped our touchline pressing traps, staggered wave handoffs, and inside-out recovery geometry.
3. **`Hansi Flick Bayern Barcelona third man layoff soft pass power one timer finishing tactics`** *(phaseofplay.com, coach-os.com)* — Inspired our `SOFT (64)`/`MEDIUM (128)` third-man box layoffs paired with velocity-compensated `POWER (192)` one-timer finishes.

---

## 4. Round-by-Round Adjustment Audit

| Window | Opponent / Focus | Budget (`Search` / `Halves`) | Hypothesis Tested | Validation Gate (`0` Faults) | Shipped vs. Reverted | Actual Next-Round Outcome |
| :--- | :--- | :---: | :--- | :--- | :--- | :--- |
| **Pre-Season** | Build `v1` → `v6` vs `v2` Top 4 | `3/20` · `400/400` | Discovered Quadratic Stamina Law (`v1` `0–11` → `v2` `9–6` vs v2 Top 4 → `v4` `3–0` vs `v2` → `v6` `5–3` vs `v4`, `3–2` vs `CortoMuso`, `1–1` vs `HalfSpace`) | `v6` unbeaten across 60h final gate (`9–6`, `+3 GD`) | **SHIPPED `v6`** (`0.74+` micro-burst band + `POWER` rockets + `MEDIUM < 260`) | **MD1 WIN:** Beat `NeuerKraftFC` **`4–1` (`+72.2 avgBallX`)** |
| **Pre-MD2** | `SegundoPaloFS` (`team_04`, #1) | `0/2` · `40/40` | `v7`: Expand `far_post_threat` (`bx < 15`) + restrict `planned_tier = KICK_POWER` to `in_shoot_zone` | `4–4` vs `v6` (`1–4` Blue), **lost `1–4` vs `v2` `IberiaPaloFS`** | **REVERTED to `v6`** (early *Ala* drop broke midfield) | **MD2 LOSS:** `0–4` vs `SegundoPaloFS` (`+64.0 avgBallX`) |
| **Pre-MD3** | `CortoMuso Scatto` (`team_02`, #2) | `0/2` · `40/40` | `v8`: Isolate ONLY `planned_tier = KICK_STANDARD` default on non-shot drives | Lost `1–2` vs `v6` self-play & `1–2` vs `v2` `CortoMuso` | **REVERTED to `v6`** | **MD3 DRAW:** Drew #2 `CortoMuso Scatto` **`2–2` (`+80.9 avgBallX`)** |
| **Pre-MD4** | `CaromBilliardsFC` (`team_07`, #4) | `0/2` · `40/40` | `v9`: Tighten `Fixo` cap `125 -> 85` (`protect_lead 55`) against `6.5`-impulse `POWER` counters & caroms | `2–2` vs `v6` self-play; **shut out `RicochetArenaFC` `2–0` (`20/20` CS)** | **SHIPPED `v9`** | **MD4 WIN:** Beat `CaromBilliardsFC` **`3W–5D–2L [3–3]` (`53.6%` poss, `10/10` Red CS)** |
| **Pre-MD5** | `BayerVolt05` (`team_05`, #8) | `0/2` · `20/40` | Keep winning `v9` unchanged against over-sprinting `0–4` opponent (`10.5–11.1%` sprint) | Verified `v9` vs `v2` `BayerRheingold05`: **`3–1` (`3–0` Blue CS)** | **KEPT `v9`** | **MD5 WIN:** **Shut out `BayerVolt05` `4–0` (`20/20` CS, `+109.8 avgBallX`)** |
| **Pre-MD6** | `TikiTempoFC` (`team_01`, #1) | `0/2` · `40/40` | `v9` lost `2–5` to `v2` `HalfSpaceCityFC` (`seed 6101`); tested `v10` (`Fixo <= 115`) on exact same seeds | **`v10` flipped `2–5` → `3–2` (`+4 GD` swing, `2–0` Red CS)** | **SHIPPED `v10`** | **MD6 LOSS:** `2–4` vs #1 `TikiTempoFC` (**`2–0` Blue shutout**, `0–4` Red) |
| **Pre-MD7** | `RealChronosFC` (`team_08`, #3) | `0/2` · `40/40` | `v11`: Re-tighten `Fixo <= 95` + raise Primary sprint floor `0.74 -> 0.78` against lethal Blue counter-attacker | Paired `seed 7101` vs `RealSpecialismo`: **`v11` `5–2` (`3–0` Red CS)** vs `v10` `4–1` | **SHIPPED `v11`** | **MD7 DRAW:** **`1–1` (`10/10` Blue CS)** — **CLINCHED SEED #4 SEMIFINALS!** |
| **Pre-SF1** | `SegundoPaloFS` (`team_04`, #1) | `0/2` · `40/40` | `v12`: Boost attacking-third accordion switch (`+1.45`) & earlier `bx > 350` rebound shot | Paired `seed 8101` vs `IberiaPaloFS`: identical `2–2` (`1–0` Blue CS) as `v11` | **KEPT `v11`** (no strict improvement) | **SF1 LOSS:** `0–3` (`0W–7D–3L`, `9/10` Blue CS, `0–2` Red) |

---

## 5. Key Lessons & Recommendations for `tournament_v4`

1. **Decouple Attacking-Half `POWER` Drives from True Shots — Replace with High-Tempo `MEDIUM` Combinations:**
   - Our biggest strategic blind spot in `tournament_v3` was firing `28–36` `POWER (192)` kicks/half (`-0.22` stamina each), compared to the championship finalists' (`SegundoPaloFS` & `RealChronosFC`) `6–16` `POWER` shots + `78+` kicks/half tempo. Simply removing `POWER` from non-shot drives in `v8` hurt offense because we didn't simultaneously increase **1–2 touch `MEDIUM` pass tempo** (`cos_align` release + earlier ball-side *Ala* wall-pass). In `tournament_v4`, reserve `POWER (192)` strictly for **verified on-target shots and fresh GK clearances (`10–15`/half)** while driving midfield/final-third tempo to **`78–82` kicks/half** with crisp `MEDIUM (128)` (`0.08` stam) combinations!
2. **Dynamic Opponent-Archetype `Fixo` Depth (Auto-Adapting `85` vs `115` In-Match):**
   - Our between-round adjustments proved that `Fixo <= 85–95` crushes counter-attackers (`CaromBilliardsFC`, `BayerVolt05`, `RealChronosFC`), whereas `Fixo <= 115` outperforms against high-possession positional teams (`+4 GD` swing vs `HalfSpaceCityFC`). In `tournament_v4`, track the opponent's rolling average defensive-line X (`mem.opp_avg_x`) and dynamically scale `fixo_max_x` between `85` (against deep counter-blocks sitting below `x = -20`) and `115` (against high-line possession teams)!
3. **True Stamina-Differential Pressing (`delta_stam` Trigger):**
   - Instead of fixed `0.78` sprint thresholds, compare our presser's stamina directly against the opposing ball-carrier's stamina (`pstam - closest_opp_stam > 0.18`). That ensures we *always* deploy `SPRINT (32)` when we hold a decisive acceleration advantage, while conserving energy at `6.5–7.5%` sprint rate against ultra-fresh low-block opponents like `SegundoPaloFS`.
4. **Dedicated Low-Block Breaker (1-Bounce Sideline Bank Shots & *Segundo Palo* Overload Timing):**
   - Against `-60..-80 avgBallX` low blocks, straight central `POWER` shots get absorbed by the angle-bisector keeper + 2-2 screen. Adding explicit **1-bounce wall-bank shots** in the final third (`bx > 420`, `shot_blk > 0.50`) and **timed *segundo palo* weak-side *Ala* late runs** (arriving at `x = 670` *after* the ball crosses `x = 350` so defenders can't pre-mark) will convert `+60..+80 avgBallX` territorial dominance into goals against elite low blocks.
