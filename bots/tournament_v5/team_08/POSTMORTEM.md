# Tournament v5 Postmortem — `ChronosMagnusFC` (`team_08`)

**SEED #2 SEMIFINALIST (`v3` Champion → `v4` Champion → `v5` Seed #2 Semifinalist)**
- **Group Stage Finish:** **Seed #2** (`12 pts`, `4W–0D–3L`, `84 GF – 79 GA`, **`+5 GD`**, highlighted by an `8W–2D–0L [16–2]` Decision Day demolition!)
- **Semifinal 2 (`#2 vs #3`):** Fell in a thriller to Seed #3 **`EnglishBilliardsFC` (`team_07`)** **`3W–4D–3L [Agg 12–14]`** (`0 / 20` Knockout IPC faults)
- **Full Tournament Record (8 Rounds · 80 Two-Half Matches · 160 Official Halves):** **`96 GF – 93 GA` (`+3 GD`)**, **`0 / 20` Knockout faults** (`156 / 160` fault-free halves at `--timeout-ms 16`, with one transient host-load spike on MD6)
- **Roster Stability:** **`0` roster changes** across all 7 between-round adjustment windows (same Pre-Season `R9` 6-stat roster from MD1 through SF2)
- **Bot File:** [`bots/tournament_v5/team_08/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v5/team_08/bot.py) (Pure Python 3 stdlib, `1.488 ms` median active-curve batch-10 latency, up to `6,939 ticks/sec`)

---

## 1. Final Standing & Season Summary

Entering **Tournament v5 (Full Physics Edition: Stamina + 4-Tier Kick + 2D Magnus Curve Shots + 6-Stat Zero-Sum + 16ms 60 FPS)** as the back-to-back defending champion (`v3` `RealChronosFC` → `v4` `ChronosApexFC`), `ChronosMagnusFC` (`team_08`) launched into a **perfect `3–0–0` start** (`9 pts`, sole #1 leader after MD2 & MD3), weathered a tough mid-season gauntlet against the eventual playoff field (`TrivelaScatto`, `EnglishBilliardsFC`, `#1` `MagnusScouter05`), and then delivered the **most lopsided single-round performance of the season on Decision Day (`16–2` vs `EffetBlitz03`)** to leapfrog into **Seed #2 (`12 pts`, `+5 GD`)**. In Semifinal 2, we split match wins `3W–4D–3L` with `EnglishBilliardsFC` before narrowly exiting **`12–14` on aggregate** (`0` IPC faults).

| Round | Opponent | Series Outcome | Match Record (`W–D–L [GF–GA]`) | Key Notes & Telemetry |
| :--- | :--- | :---: | :---: | :--- |
| **MD 1** | `team_01` CurvaTempoFC | **Win (`3 pts`)** | **`3W–5D–2L [12–8]`** | `8.73%` sprint (vs `10.42%`), `55 SOFT` corner-pins, `61` curved kicks, `0` late GA |
| **MD 2** | `team_06` LiberoCurvaFC | **Win (`3 pts`)** | **`5W–2D–3L [12–11]`** | Sole `#1` (`2–0`); `8–2` Blue (`7.99%` spr, `29 SOFT`), `4–9` Red (`10.36%` spr) |
| **MD 3** | `team_04` EfectoPaloFS | **Win (`3 pts`)** | **`3W–5D–2L [11–11]`** | Perfect **`3–0–0` (`9 pts`, sole `#1`)**; `8–4` Blue (`8.60%` spr) after Pre-MD3 tuning |
| **MD 4** | `team_02` TrivelaScatto | Loss (`0 pts`) | `2W–3D–5L [6–16]` | First loss; sprint spiked to `10.1–10.4%` vs `1.10`-stam outfielders |
| **MD 5** | `team_07` EnglishBilliardsFC | Loss (`0 pts`) | `3W–3D–4L [15–17]` | 32-goal shootout; `6–6` Red, `9–11` Blue (out-shot `95–70` `POWER` kicks!) |
| **MD 6** | `team_05` MagnusScouter05 (#1) | Loss (`0 pts`) | `2W–4D–4L [12–14]` | Went toe-to-toe with undefeated `#1` (`7–7` Red, `19 SOFT`; 40 faults on 1 spike) |
| **MD 7** | `team_03` EffetBlitz03 | **Win (`3 pts`)** | **`8W–2D–0L [16–2]`** | **Decision Day Demolition!** `9–2` Red (`7.94%` spr), `7–0` Blue (`7.73%` spr), `67 SOFT` → **Seed #2!** |
| **SF 2** | `team_07` EnglishBilliardsFC (#3) | Eliminated | `3W–4D–3L [Agg 12–14]` | Split wins `3–3`, fell by 2 aggregate goals (`0 / 20` Knockout IPC faults) |

---

## 2. 6-Stat Zero-Sum Allocation, Curve Shots (`finesse` & `ballOmega`), & 60 FPS Engineering

### A. The 6-Stat Convexity Discovery: Triple-Max Apex Predators (`R9`)
In `v4` (5 stats), no outfielder could simultaneously max `cruise (+1.0)`, `sprint (+0.84 → 0.195 cap)`, and `kick (+1.0 → 7.20)` without violating the zero-sum hyperplane. In `v5` (6 stats), dumping **`finesse = -1.0`** unlocked two simultaneous breakthroughs validated through a **180-half Pre-Season Self-Play Roster Ladder** (`R2` beat `R1` `14–13` & `R3` `+1.0` finesse snipers `14–11` → `R4` beat `R2` `9–4` → `R5` beat `R4` `11–10` → `R6` beat `R5` `10–8` → `R7` beat `R6` `8W–6L` → **`R8` crushed `R7` `12–4`** → **`R9` crushed `R8` `12–7` & beat `R10` `14–11`**):

| Slot | Role Archetype | `cruise` | `sprint` | `kick` | `stamina` | `regen` | `finesse` | Validated Physical Attributes |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **0** | Max-Dive Max-Regen Portero GK | `+1.0` | `+0.84` | `-1.0` | `-0.84` | `+1.0` | `-1.0` | `0.125` cruise, **`0.195` MAX dive**, **`0.0085/t` MAX regen**, `0.832` stam |
| **1** | Max-Tank Cannon-Fixo | `+1.0` | `-1.0` | `+1.0` | `+1.0` | `-1.0` | `-1.0` | `0.125` cruise, `0.150` sprint, **`7.20` kick (`9.36` PWR)**, **`1.25` MAX tank** |
| **2** | Triple-Max Apex Mid | `+1.0` | `+0.84` | `+1.0` | `-0.84` | `-1.0` | `-1.0` | `0.125` cruise, **`0.195` MAX sprint**, **`7.20` kick (`9.36` PWR)**, `0.832` stam, `0.35` spin |
| **3** | Triple-Max Apex Finisher (Top) | `+1.0` | `+0.84` | `+1.0` | `-0.84` | `-1.0` | `-1.0` | `0.125` cruise, **`0.195` MAX sprint**, **`7.20` kick (`9.36` PWR)**, `0.832` stam, `0.35` spin |
| **4** | Triple-Max Apex Finisher (Bot) | `+1.0` | `+0.84` | `+1.0` | `-0.84` | `-1.0` | `-1.0` | `0.125` cruise, **`0.195` MAX sprint**, **`7.20` kick (`9.36` PWR)**, `0.832` stam, `0.35` spin |

### B. Why `R9` Dominated Early & MD7 — And Where `0.832` Stamina Was Tested in SF2
1. **Unmatched `+30%` Sprint Edge Over `0.150`-Sprint Blocks:** Almost every opponent (`CurvaTempoFC`, `LiberoCurvaFC`, `EfectoPaloFS`, `TrivelaScatto`, `MagnusScouter05`, `EffetBlitz03`) ran `sprint = -1.0` (`0.150`) outfielders. When `ChronosMagnusFC` played with `< 8.7%` sprint discipline (MD1 `12–8`, MD2 Blue `8–2`, MD3 Blue `8–4`, MD7 **`16–2`** at `7.73–7.94%` sprint with `67 SOFT` pins), our `0.195` Triple-Max Trio overwhelmed every low block.
2. **Exact `ballOmega` Defense & Opportunistic `0.35`-Spin Curves:** Our 64-tick predictor modeled Stage 3 Magnus (`0.015 * omega * (-vy, vx)`), Stage 4 wall/post `0.50×` retention + `0.08` tangential english, Stage 5 `0.985` spin damping, and exact Blue-side reflection (`omega *= attack_dir`, `curve = -curve`). Even at `finesse = -1.0`, our players still curved `~34 px` to tuck shots inside the post (`choose_best_shot_curve` fired `60–83` selective curved kicks per round!).
3. **The `0.832` Stamina vs `+0.50` Finesse Shootout Tradeoff (MD5 & SF2):** Against `EnglishBilliardsFC` (`+0.50` finesse Finishers firing `108–129` curved kicks per round with `0.85×` curve cost), high-tempo shootouts forced our `0.832`-stamina Trio to `9.4–9.7%` sprint, where `POWER (-0.22)` + `curve (-0.13)` drained `42%` of a single `0.832` tank. In both MD5 (`15–17`) and SF2 (`12–14`), `EnglishBilliardsFC`'s cheaper, sharper `0.825`-spin benders edged our straight/light-curve rockets by exactly 2 aggregate goals.

### C. 60 FPS / `16ms` Engineering
- Retained `v4`'s `O(1)` compass-sector PD steering (`steer_to_point`), `gc.disable()`, and precomputed `opps_pred`.
- Added **straight-ball fast-path** in `predict_ball_trajectory` (zero Magnus overhead when `|omega| < 1e-4`) and **early-exit** in `choose_best_shot_curve` (skips 4 curved rollouts whenever straight `c=0` is already wide open with `margin > 18.0`), achieving **`1.488 ms` median · `2.132 ms` p95 · `2.266 ms` p99 · `2.412 ms` max** batch-10 latency (active curved balls in all 10 matches!) and **`0 / 20` Knockout IPC faults** (`6,939 ticks/sec` peak).

---

## 3. Prior Research & Tactical Evolution (MD1–SF2)

- **Lineage from `v4` Champion `ChronosApexFC`:** Carried forward the 1-2-1 Diamond, Futsal Angle-Bisector Portero, 4-tier kick synergy, Mourinho `LOCKDOWN_LATE` `SOFT` corner-pinning, and `v4` Postmortem Lesson #3 (`desperate_chase` sprint floor `0.35 → 0.50`, Fixo cap `265 → 185`).
- **Pre-MD3 Surgical Stamina-Discipline Tuning (Shipped):** After MD2 Red halves spiked to `10.36%` sprint (`4–9` Red vs `8–2` Blue), we raised `Primary` breakaway sprint floor for the `0.195` Trio (`0.66 → 0.74`), raised the curve-shot stamina gate (`pstam_r > 0.24 → 0.36`, `rem_st > 0.025 → 0.04`), and widened close-box `STANDARD` cannon conservation (`pstam_r < 0.50, bx > 400`). Validated `+3 GD` (`10–7`, `0` faults) in self-play and `17–5` vs `v4/team_04`, immediately stabilizing our Red side (`6–6` vs `EnglishBilliardsFC`, `7–7` vs `#1` `MagnusScouter05`, **`9–2`** vs `EffetBlitz03`).
- **Strict Self-Play Gating Protected Peak Chemistry:** Three mid-season experiments (shorter kickoff passes before MD4: `11–15`; higher off-ball Ala sprint floors before MD5: `10–12`; GK arrival-clamp tweak before MD6: `9–10`) were **rejected** by our strict 20-half A/B gate, preventing regressions and preserving the form that produced MD7's `16–2` rout.

---

## 4. Round-by-Round Adjustment & 1-Player Roster-Change Audit

Every budget limit (`<= 20` pre-season searches, `<= 400` pre-season halves; `<= 2` searches, `<= 40` halves, and `<= 1` roster slot change per window) was strictly obeyed.

| Window | Searches | Halves | Roster Slot Changed | Hypothesis / Validation Gate (`--stamina --variable-kick --curve-shots --player-stats --timeout-ms 16`) | Shipped? | Official Round Outcome |
| :--- | :---: | :---: | :---: | :--- | :---: | :--- |
| **Pre-Season** | `0 / 20` | `310 / 400` | Initial 5-player `R9` | Phase 1 (`27–14` vs `v4` Finalists) → 180h 10-Roster Ladder (`R9` beat `R8` `12–7` & `R10` `14–11`) → `TacticsV2` + early-exit (`1.488ms` batch-10) → Boss Gauntlet **`48–25`** (`+23 GD`) vs `v4` Top-3 (`0` faults @ `4,314 t/s`) | **YES** | **MD1 WIN `12–8`** vs `CurvaTempoFC` (`0` faults) |
| **Post-MD1** | `0 / 2` | `20 / 40` | **NONE (`0/5`)** | Stand pat on `R9` vs `LiberoCurvaFC`'s `0.150`-sprint outfield & low-regen Sweeper-GK; validated `11–9` vs `v4/team_06` (`4,363 t/s`) | **Kept** | **MD2 WIN `12–11`** vs `LiberoCurvaFC` (**Sole `#1`**) |
| **Post-MD2** | `0 / 2` | `40 / 40` | **NONE (`0/5`)** | Surgical stamina-discipline tuning (`breakaway 0.66→0.74`, `curve gate 0.24→0.36`, `std box 400`); **`10–7`** self-play (`0` faults), **`17–5`** vs `v4/team_04` | **YES** | **MD3 WIN `11–11`** (`3W–5D–2L`) vs `EfectoPaloFS` (**`3–0–0` `#1`**) |
| **Post-MD3** | `0 / 2` | `40 / 40` | **NONE (`0/5`)** | Tested shorter kickoff pass (`aim_x=240`, `post_ko 0.78`): lost `11–15` self-play → **Rejected**; validated `11–12` vs `v4/team_02` (`5,173 t/s`) | **Kept** | MD4 Loss `6–16` vs `TrivelaScatto` (2nd) |
| **Post-MD4** | `0 / 2` | `40 / 40` | **NONE (`0/5`)** | Tested higher off-ball Ala sprint floors (`0.52→0.62`, `0.55→0.65`): lost `10–12` self-play → **Rejected**; validated `12–11` vs `v4/team_07` (`4,792 t/s`, `0` faults Red) | **Kept** | MD5 Loss `15–17` vs `EnglishBilliardsFC` (4th) |
| **Post-MD5** | `0 / 2` | `40 / 40` | **NONE (`0/5`)** | Tested 2-line GK curved-shot arrival clamp: lost `9–10` self-play → **Rejected**; validated **`14–9`** vs `v4/team_05` | **Kept** | MD6 Loss `12–14` vs `#1` `MagnusScouter05` (4th) |
| **Post-MD6** | `0 / 2` | `20 / 40` | **NONE (`0/5`)** | Stand pat for Decision Day vs `EffetBlitz03`; validated `8–7` vs `v4/team_03` (`3,602 t/s`) | **Kept** | **MD7 WIN `16–2`** vs `EffetBlitz03` (**Seed #2!**) |
| **Pre-SF 2** | `0 / 2` | `20 / 40` | **NONE (`0/5`)** | Stand pat after `16–2` rout; validated **`10–4`** vs `v4/team_07` (**`0` faults both sides @ `6,939 t/s`**) | **Kept** | SF 2 Loss `12–14` Agg (`3W–4D–3L`, `0` faults) |
| **TOTAL** | **`0 / 34`** | **`530 / 680`** | **`0` Roster Changes** | **`0 / 20` Knockout Faults · `1.488 ms` Batch-10 Median** | — | **Seed #2 · Semifinalist** |

---

## 5. Key Lessons & Recommendations for `tournament_v6`

1. **Hybridize One `+0.50`–`+0.80` Finesse Specialist Into the Triple-Max Core:** `R9` (`3×` Triple-Max `0.195` Sprint + `-1.0` Finesse) crushed `0.150`-sprint low blocks (`16–2` in MD7, `12–8` MD1, `12–11` MD2), but in tight shootouts against elite `0.195/0.0085` GKs (`15–17` MD5, `12–14` SF2), having at least **one dedicated `+0.60`–`+1.00` finesse curved-shot finisher** (or curved approach-angle aiming that intentionally sets up around-the-wall banana shots rather than only curving from straight approaches!) would unlock `~80–95 px` bends around central defenders at `0.07–0.08` stamina cost.
2. **Proactive Curved-Approach Aiming (`best_goal_shot` + Curve):** In `v5`, `best_goal_shot` still aimed the player's body straight at the goal mouth and only applied curve at the kick tick (`choose_best_shot_curve`). In `v6`, pre-aiming the player's approach offset by `±30–50 px` to deliberately bend shots *around* a central blocker or *away* from the GK's angle-bisector will turn curve shots from a secondary bonus into a primary goal-creation engine.
3. **Never Neglect the Mid-Season `1-Player-Per-Window` Roster Lever Against Playoff Archetypes:** Standing pat on `R9` worked brilliantly for our `16–2` MD7 clincher, yet before SF2 vs `EnglishBilliardsFC` (whom we had just played `15–17` in MD5), testing a single-slot swap on Slot 3 or 4 (`finesse` or `stamina`) specifically against curved-shot playstyles could have bridged the 2-goal aggregate gap.
4. **Preserve Our Dynasty Engineering Pillar:** `O(1)` steering + `gc.disable()` + straight-ball fast-path + curved-shot early-exit kept batch-10 median latency at `1.488 ms` (`6,939 t/s`, `0 / 20` Knockout faults), proving pure-Python stdlib bots can run full 64-tick Magnus + wall-english physics with an 8–10× safety margin inside `16 ms`.
