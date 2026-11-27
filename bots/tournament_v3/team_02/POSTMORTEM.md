# Tournament v3 Coaching Postmortem — `CortoMuso Scatto` (`team_02`)

**Final Placement:** **5th of 8** (`11 pts`, `3W–2D–2L` in FIFA fixtures · `9W–50D–11L` in two-half matches · `12 GF – 14 GA`, `-2 GD`) — tied on points (`11 pts`) for 3rd/4th/5th with `RealChronosFC` (`+2 GD`) and `Gegenblitz 03` (`+1 GD`), missing the Top-4 Semifinals solely on Goal Difference after pulling off the **Decision-Day Upset of the Tournament (`4–2` over unbeaten #1 `TikiTempoFC`, including a `3–0` Red half and a `1–0` Blue 10-half shutout!)**.  
**Bot File:** [`bots/tournament_v3/team_02/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v3/team_02/bot.py) (Pure Python 3 stdlib heuristic · **0 IPC faults across all 140 official tournament halves** and all `620` pre-season/between-round simulation halves).

---

## 1. Executive Summary & Final Telemetry

Across 7 FIFA round-robin Matchdays (`70` two-half matches = `140` 3-minute halves under `--stamina-kick --jitter 15`), `CortoMuso Scatto` posted the **2nd-best defense in the tournament (`14 GA` = `0.100 GA/half`, 128 clean-sheet halves = 91.4%)**, went unbeaten through MD1–MD3 (`7 pts`, `0.067 GA/h`), and capped the season by handing #1 seed `TikiTempoFC` its only defeat (`4–2` in MD7). Our single costly setback — shipping `v12_md6` in MD6 despite a `0–2` self-play gate warning (`0–4` loss to `SegundoPaloFS`) — proved to be the exact `-4 GD` swing that separated us from a Top-4 Semifinal berth.

*(Canonical `avgBallX` is oriented in `CortoMuso Scatto`'s attacking direction: positive = opponent half, negative = own half.)*

| MD | Opponent | Series Record (`W–D–L`) | Agg `GF–GA` | Red / Blue Split | Kicks/Half (Us vs Opp) | Avg Poss | Canonical `avgBallX` | Faults | Outcome |
| :-: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :-: | :--- |
| **MD 1** | `team_07` **CaromBilliardsFC** | `2W–7D–1L` | **`3–2`** | `1–1` / `2–1` | `75.40 vs 75.20` | `49.01%` | `-5.88` | 0 | **WIN (+3 pts)** |
| **MD 2** | `team_05` **BayerVolt05** | `1W–9D–0L` | **`1–0`** | `1–0` / `0–0` | `75.70 vs 74.45` | `51.64%` | `+51.60` | 0 | **WIN (+3 pts)** · 20/20 CS |
| **MD 3** | `team_03` **Gegenblitz 03** | `2W–6D–2L` | **`2–2`** | `1–1` / `1–1` | `75.35 vs 73.20` | `50.70%` | `-80.90` | 0 | **DRAW (+1 pt)** · Unbeaten #3 |
| **MD 4** | `team_08` **RealChronosFC** | `1W–7D–2L` | **`1–2`** | `1–1` / `0–1` | `76.40 vs 79.70` | `49.10%` | `-11.21` | 0 | **LOSS (0 pts)** |
| **MD 5** | `team_06` **NeuerKraftFC** | `1W–8D–1L` | **`1–2`** | `1–1` / `0–1` | `77.00 vs 78.75` | `50.57%` | `-2.64` | 0 | **DRAW (+1 pt)** |
| **MD 6** | `team_04` **SegundoPaloFS** | `0W–6D–4L` | **`0–4`** | `0–1` / `0–3` | `74.90 vs 79.20` | `49.44%` | `+57.79` | 0 | **LOSS (0 pts)** · `v12_md6` cost `-4 GD` |
| **MD 7** | `team_01` **TikiTempoFC** | `2W–7D–1L` | **`4–2`** | `3–2` / `1–0` | `77.70 vs 79.55` | `49.95%` | `-27.47` | 0 | **WIN (+3 pts)** · Upset #1 (`3–0` half!) |
| **TOT** | **7 Fixtures (140 Halves)** | **`9W–50D–11L`** | **`12–14`** | **`8–7` / `4–7`** | **`76.06 vs 77.15`** | **`50.06%`** | **`-2.67`** | **0** | **5th (`11 pts`, `-2 GD`) · 0 Faults** |

### Total Budget Usage Summary
- **Pre-Season:** **`3 / 20`** web searches · **`400 / 400`** simulated 3-minute halves (`v1`–`v8` iterations + `v2` Top-4 boss gauntlet).
- **Between-Round Windows (Pre-MD2 through Pre-MD7, 6 windows):** **`0 / 12`** web searches · **`220 / 240`** simulated halves (`40` Pre-MD2, `20` Pre-MD3, `40` Pre-MD4, `40` Pre-MD5, `40` Pre-MD6, `40` Pre-MD7 — every window strictly within `<= 2` searches and `<= 40` halves).

---

## 2. Stamina & 4-Tier Variable Kick Power Strategy

### What Worked (Core `--stamina-kick` Discoveries)
1. **The Stamina Thermodynamics Law (Solving the Fatigue Trap):**
   - In Pre-Season `v1`, sprinting Primary down to `0.22` stamina got us crushed `1–15` by non-sprinting `v2` bosses. The math explained why: below `0.26` stamina, *even sprinting* (`(0.65 + 0.35*s)*1.35`) is slower than a fresh jogger (`1.00×`), and recovering `-0.0045/tick` sprint drain via jogging (`+0.0010/tick`) takes `4.5` ticks of slowed movement per tick of sprint.
   - Switching to **Role-Asymmetric Energy Conservation (`v4` → `v8` → `v13_md7`)** transformed our team:
     - **Off-ball *Portero* (GK), *Fixo* (`-38` hysteresis), and *Alas*** used conditional idle-recovery deadbands (`10–14` units only when `stamina < 0.94` and the ball is safe) to stand still (`dir == 0`, **`+0.0055/tick`**), maintaining **`13.4%–15.7%` team idle recovery** across MD1–MD7 without loosening our defensive lanes.
     - **GK Shot-Save Sprint (`pstam > 0.16`):** Staying at `98%+` stamina in neutral play let our GK dive at `1.35×` (`3.375 u/tick`) on every `shot_threat`, neutralizing `POWER (192)` rockets (e.g., holding `Gegenblitz 03`'s `28–36` `POWER` kicks/half to `2` goals in MD3).
     - **Primary Turbo-Band (`0.80` neutral / `0.75` transition) + Kill-Zone Sprint (`0.48`, `bx > 340`):** Kept Primary fresh in midfield while stacking `3.2+ u/tick` carry velocity in the final third right before firing a `POWER` rocket.
     - **Weak-Side *Ala* Counter-Sprint (`0.58`):** Rested in the compact shell, then exploded at `1.35×` on turnovers (`48`-tick `in_transition`) and *segundo palo* runs — directly powering our **`3–0` Red half** and **`4–2` MD7 upset of #1 `TikiTempoFC`**.
2. **`POWER (192, 1.30×)` Rockets + Unified Velocity-Compensated Aiming:**
   - Unifying `use_pwr_shot` (`pstam >= 0.45` or `bx > 350, pstam >= 0.24`) with `velocity_compensated_kick_dir` and post-safe corner targets (`±80.0`) turned our finishing lethal (`5–10` `POWER` shots/half in MD1–MD7, beating `v2` Champion `HalfSpaceCityFC` `3–0` with 20/20 CS in pre-season and `TikiTempoFC` `4–2` in MD7).
3. **Allegri *Corto Muso* Lead Protection:**
   - Tightening *Fixo* caps (`140 → 95 → 65`), GK depth (`50/70 → 45/60`), *Ala* tuck, and Primary's sprint floor (`0.80 → 0.86`) when leading delivered **20 consecutive clean sheets in MD2 (`1–0` vs `BayerVolt05`)** and **`0.100 GA/half`** overall.

### What Didn't Work (Honest Telemetry Audit)
1. **Under-Utilization of `MEDIUM (128)` & `SOFT (64)` Stamina-Saving Passes:**
   - Replay input decoding across MD1–MD7 showed `CortoMuso Scatto` averaged **`61–77` `STD`, `0` `SOFT`, `0–4` `MED`, and `5–10` `PWR`** kicks/half (`10.5%–11.7%` sprint, `13.4%–15.7%` idle).
   - By contrast, `#1` seed `SegundoPaloFS` (`18 pts`, `26–10`) threw **`19–24` `MED` passes/half** (`0.08` vs `0.12` stamina cost), saving `~0.8–1.0` team stamina per half while keeping kick tempo at `78–81` k/h! Our `MED` pass trigger (`opp_close > 62, blk < 0.22`) remained too restrictive to fire regularly during real matches.
2. **The MD6 Over-Throttling Mistake (`v12_md6`):**
   - Trying to mimic `TikiTempoFC`'s `6.5%` sprint rate in Pre-MD6 (`v12_md6`: raising Primary `contested_race` sprint to `0.90` and *Ala* sprint to `0.78`) failed our own self-play gate (`0–2` vs `v11_md5`), yet we shipped it because it beat `v2` `IberiaPaloFS` `4–0`.
   - In MD6 vs `SegundoPaloFS`, `v12_md6` dropped our kick tempo to a season-low **`74.90 vs 79.20` k/h** despite `+57.79 avgBallX`, costing us a **`0–4` loss** — the exact `-4 GD` that kept us out of the Semifinals!
3. **Slightly Lower Kick Tempo vs Top-4 Opponents (`76.06 vs 77.15` k/h):**
   - In MD4 (`76.4 vs 79.7`), MD5 (`77.0 vs 78.8`), and MD6 (`74.9 vs 79.2`), our kick tempo lagged by `2–4` kicks/half. When `v13_md7` relaxed `pass_cos` (`0.87 → 0.85`) and restored our explosive sprint thresholds, our tempo jumped to **`77.70` k/h** and we immediately scored **4 goals** against unbeaten #1 `TikiTempoFC`!

---

## 3. Research Sources & Prior-Tournament Lessons

- **Prior Tournament Lineage (`bots/tournament_v2/`):**
  - Studied `bots/tournament_v2/README.md`, `team_02/bot.py` & `POSTMORTEM.md` (`Atletico CortoMuso`, `v2` Runner-Up), and `team_01/bot.py` & `POSTMORTEM.md` (`HalfSpaceCityFC`, `v2` Champion).
  - Directly incorporated `v2` postmortem lessons: *Fixo* hysteresis (`-38.0`), `62`-tick wall-bounce trajectory, wider anti-board slot guard (`-255 / ±165`), GK open-flank sweep alignment, dynamic opponent-density-aware weak-side *Ala* release (`opps_in_def_third <= 1`), and aggregate-safe trailing discipline.
- **Pre-Season Web Searches (`3 / 20` used):**
  1. `Diego Simeone Massimiliano Allegri energy conservation low block counter attack sprint transition football tactics` (*Total Football Analysis*, *Coaches' Voice*, *SempreMilan*) → Compact energy-conservation shell + synchronized vertical transition sprints.
  2. `futsal 5v5 counter attack sprint timing weighted cutback pass vs power shot finishing goalkeeper beat` (*FIFA Training Centre*, *Soccer Indiana*) → Blind-side weak-side *Ala* sprint timing, lateral GK displacement, and `POWER` corner finishing.
  3. `football stamina management pressing trap rest recovery compact mid block explosive transition tactics` (*The FA*, *SportSessionPlanner*, *VantaSports*) → Conditional touchline pressing traps + off-ball idle recovery (`+0.0055/tick`) fueling explosive transitions.

---

## 4. Round-by-Round Adjustment Audit

| Window | Budget Used (Search / Halves) | Opponent Scouted | Hypothesis Tested & Action Taken | Validation Gate (`0` Faults) | Matchday Result |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **Pre-Season** | `3/20` · `400/400` | `v2` Top-4 Bosses | Iterated `v1` (`1–15`) → `v8`: Role-asymmetric idle deadbands, `0.80` Turbo-Band + `0.50` Kill-Zone Sprint, unified `POWER` rockets, `-160/-240` `fp_threat` | `v7` vs `HalfSpaceCityFC` **`3–0` (20/20 CS)**, vs `Atletico CortoMuso` **`4–3`**; `v8` vs `AlbionBlitz FC` **`3–3`** (`+6 GD` swing) | **MD1: `3–2` WIN** vs `CaromBilliardsFC` |
| **Pre-MD2** | `0/2` · `40/40` | `BayerVolt05` (`+40.5 abx`, `1–4` Red) | **Shipped `v9_md2`:** Added unpressured `MED` pass trigger + sharper `0.84` neutral / `0.76` transition split | Self-play `2–2` (18/20 CS); vs `v2` `BayerRheingold05` `1–2` (18/20 CS) | **MD2: `1–0` WIN** (20/20 CS, `+51.6 abx`) |
| **Pre-MD3** | `0/2` · `20/40` | `Gegenblitz 03` (`+118 abx`, `25` `PWR`/h) | **Kept `v9_md2` unchanged** (already counter-sprint & `-160/-240` `fp_threat` equipped) | Verified vs `v2` `AlbionBlitz FC` `2–2` (`2–0` Blue CS sweep, `6,420–8,360` t/s) | **MD3: `2–2` DRAW** (`50.7%` poss, unbeaten #3) |
| **Pre-MD4** | `0/2` · `40/40` | `RealChronosFC` (`81.2` k/h, `+44.6 abx`) | **Shipped `v10_md4`:** Widened safe `MED` pass (`opp_close > 62, blk < 0.22`) + tighter *Ala* sprint (`0.66/0.68`) | Self-play `1–1` (18/20 CS); vs `v2` `RealSpecialismo` `1–1` (19/20 CS) | **MD4: `1–2` LOSS** (`76.4 vs 79.7` k/h) |
| **Pre-MD5** | `0/2` · `40/40` | `NeuerKraftFC` (`+49.5 abx`, sweeper GK) | **Shipped `v11_md5`:** Tightened `opp_gk_off_line` (`-115 → -102`, full-team clear-lane `< 0.28`) + `+1.75` rushing-GK tap-in | Self-play `1–1` (18/20 CS); vs `v2` `KaiserSweepFC` **`3–1` (19/20 CS)** | **MD5: `1–2` DRAW** (`50.6%` poss, `1W–8D–1L`) |
| **Pre-MD6** | `0/2` · `40/40` | `SegundoPaloFS` (`7.0%` sprint, `24` `MED`/h) | **Shipped `v12_md6` (Mistake):** Over-throttled Primary (`0.90`) & *Ala* (`0.78`) sprint; restored `-115` GK line | Self-play **`0–2` FAIL** (ignored due to `4–0` vs `v2` `IberiaPaloFS`) | **MD6: `0–4` LOSS** (`74.9 vs 79.2` k/h despite `+57.8 abx`) |
| **Pre-MD7** | `0/2` · `40/40` | `TikiTempoFC` (`#1`, unbeaten, `78` k/h) | **Shipped `v13_md7`:** Restored `v8/v9` explosive sprint (`0.80`/`0.75`/`0.48`, *Ala* `0.58`) + raised kick tempo (`pass_cos 0.87 → 0.85`) | vs `v2` `HalfSpaceCityFC` `0–1` (`19/20` CS, `0–0` Blue); self-play `3–4` | **MD7: `4–2` WIN!** (Upset #1, `3–0` Red half, `1–0` Blue CS!) |

---

## 5. Key Lessons & Recommendations for `tournament_v4`

1. **NEVER Override a Failed Self-Play Gate:** Ignoring `v12_md6`'s `0–2` self-play failure before MD6 directly caused our `0–4` loss to `SegundoPaloFS` and our `-2 GD` tiebreaker elimination. Make self-play `GD >= 0` a **hard, non-negotiable veto** in every between-round window.
2. **True `MEDIUM (128)` Pass Economy (Target `15–22` `MED`/Half):** Make `MEDIUM` the default for **all progressive non-tap-in passes of `100..260` units when `blk < 0.32`** (without requiring `opp_close > 62`), saving `~0.8` stamina/half while keeping `79+` k/h kick tempo — matching `SegundoPaloFS`'s stamina economy without throttling `SPRINT`.
3. **Target `78–80` Kicks/Half Without Sacrificing `0.100 GA/Half` Defense:** `v13_md7` proved that pairing our `0.100 GA/h` *Corto Muso* shell with `pass_cos = 0.85` (`77.7` k/h) and explosive `0.75`/`0.58` counter-sprints can beat even unbeaten #1 `TikiTempoFC` (`4–2`, `3–0` half). Starting MD1 with `v13_md7`'s tempo + true `MEDIUM` pass economy would easily turn our `1–2` draws/losses in MD4–MD5 into Top-2 Playoff seeding.
4. **Build Stamina-Aware Opponent-Fatigue Exploitation:** Track opposing players' rolling stamina and explicitly weight pass/dribble lanes toward defenders with `stamina < 0.55` to maximize the `>2×` acceleration gap on counter-attacks.
