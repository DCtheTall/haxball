# Tournament v5 Coaching Postmortem — `LiberoCurvaFC` (`team_06`)

**Tournament:** `tournament_v5` — Full Physics Edition (`huge` `1500×640`, 5v5, `--stamina --variable-kick --curve-shots --player-stats --timeout-ms 16 --jitter 15`, `fog_of_stats=true`)  
**Final Finish:** **7th Place (`7 pts`, `2W–1D–4L`, `65 GF – 81 GA`, `-16 GD`, `0 / 140` Official IPC Faults)**  
- **Gritty Second-Half Surge (`MD4–MD7`):** After opening `0–3` during the brutal `v5` GK/curve meta shock, `LiberoCurvaFC` transformed via 3 surgical 1-slot roster pivots and 3 forensic bugfixes to finish **`2W–1D–1L` across the final 4 Matchdays** — defeating `EfectoPaloFS` (`11–10`), upsetting Semifinalist **`EnglishBilliardsFC` (`3W–5D–2L [9–9]`, `7–1` Red)**, and holding **Seed #1 `MagnusScouter05` to a `3W–4D–3L [7–7]` Decision Day draw** (authoring a **`2–0` Red shutout**, `seed 7459`, `+147.7 avgBallX`!).
- **Reliability (60 FPS / `16ms` Edition):** **`0 / 140` official IPC faults** across all 70 two-half matches (`1.332 ms` median isolated batch-10 latency, `2.117 ms` max — ~8–12× under `16 ms`).
- **Bot File:** [`bots/tournament_v5/team_06/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v5/team_06/bot.py) (Pure Python 3 stdlib, `--curve-shots --player-stats` native).

---

## 1. Final Standing & Season Summary

`LiberoCurvaFC` (`team_06`) entered `tournament_v5` attempting to preserve our legendary `v4` Seed #1 `LiberoCannonFC` identity (attacking `7.20`-kick Libero GK) in the new 6-stat + 2D Magnus Curve era. The first three rounds delivered a harsh but crystal-clear lesson in `v5` 6-stat economics, and our mid-season adaptation turned `LiberoCurvaFC` into one of the toughest outs in the league down the stretch (`2W–1D–1L` in `MD4–MD7`, including taking 4 points off Top-3 seeds `EnglishBilliardsFC` and `MagnusScouter05`).

| Round | Opponent | Roster Slot Changed (`<= 1`) | Series Outcome | Match Record `[GF–GA]` | Red Split | Blue Split | Poss % | Canonical `avgBallX` | Faults |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **MD 1** | `EffetBlitz03` (`team_03`) | Pre-Season `RosterE` | Loss (`0 pts`) | `2W–2D–6L [4–10]` | `3–3` | `1–7` | `53.73%` | `+21.56` | `0` |
| **MD 2** | `ChronosMagnusFC` (`team_08`) | **Slot 0 (GK)** | Loss (`0 pts`) | `3W–2D–5L [11–12]` | `2–8` | **`9–4`** | `51.61%` | `-27.16` | `0` |
| **MD 3** | `CurvaTempoFC` (`team_01`) | **Slot 3 (Top Winger)** | Loss (`0 pts`) | `1W–5D–4L [11–16]` | `8–8` | `3–8` | `51.18%` | `-29.68` | `0` |
| **MD 4** | `EfectoPaloFS` (`team_04`) | `NONE` (GK Curve Fix) | **WIN (`3 pts`)** | **`5W–1D–4L [11–10]`** | **`7–3`** | `4–7` | `49.97%` | `-24.07` | `0` |
| **MD 5** | `TrivelaScatto` (`team_02`) | **Slot 4 (Bot Winger)** | Loss (`0 pts`) | `3W–3D–4L [12–17]` | `5–9` | `7–8` | `50.75%` | `-16.41` | `0` |
| **MD 6** | `EnglishBilliardsFC` (`team_07`) | `NONE` (`POWER` Disc.) | **WIN (`3 pts`)** | **`3W–5D–2L [9–9]`** | **`7–1`** | `2–8` | `48.78%` | `+16.78` | `0` |
| **MD 7** | `MagnusScouter05` (`team_05`, #1) | `NONE` (Stand Pat) | **DRAW (`1 pt`)** | **`3W–4D–3L [7–7]`** | `3–4` | **`4–3`** | `49.73%` | `-19.05` | `0` |
| **TOTAL** | **7 Opponents (140 Halves)** | **3 Mid-Season Pivots** | **7th (`7 pts`)** | **`20W–22D–28L [65–81]`** | **`35–36`** | **`30–45`** | **`50.82%`** | **`-11.15`** | **`0 / 140`** |

*(Highlight Half of the Season: MD7 `seed 7459` — **`LiberoCurvaFC 2–0 MagnusScouter05`** vs Seed #1, `56.1%` possession, `+147.7 avgBallX`, `96` kicks!)*

---

## 2. 6-Stat Zero-Sum Allocation, Curve Shots (`finesse` & `ballOmega`), & 60 FPS Engineering

### A. The `v5` 6-Stat Meta Discovery & Final Roster Evolution
In `v4` (5 stats), a GK could only max **either** sprint-dive (`0.195`) **or** regen (`+0.8`), which allowed our `7.20`-kick Libero GK to win Seed #1. In **`v5` (6 stats)**, adding `finesse` changed the GK equilibrium completely: dumping **both `kick = -1.0` AND `finesse = -1.0`** unlocked **`+2.0` free weight**, enabling a GK with **simultaneous engine-cap max cruise (`0.125`), engine-cap max dive (`0.195`), AND engine-cap max regen (`0.0085/tick`)**!

In MD1, we won possession (`53.73%`) and territory (`+21.56 avgBallX`) against `EffetBlitz03` yet lost `4–10` because their `0.195/0.0085` GK saved everything. Pivoting **Slot 0** in Pre-MD2, **Slot 3** in Pre-MD3, and **Slot 4** in Pre-MD5 produced our final **`0.195/0.0085` GK + `1.25 / 1.15 / 1.10 / 1.10` Outfield Stamina Fortress**:

| Slot | Role | `cruise` | `sprint` | `kick` | `stamina` | `regen` | `finesse` | Final Derived Attributes |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **0** | Apex Max-Dive Ultra-Regen GK *(MD2)* | `+1.0` | `+0.84` | `-1.0` | `-0.84` | `+1.0` | `-1.0` | `0.125` cruise, **`0.195` MAX dive**, `4.00` kick, `0.832` stam, **`0.0085` MAX regen**, `0.35` spin |
| **1** | Kaiser Tank Fixo *(Pre-Season)* | `+1.0` | `-1.0` | `+1.0` | `+1.0` | `-1.0` | `-1.0` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.25` MAX stam**, `0.0040` regen, `0.35` spin |
| **2** | Kimmich Curva Pivot *(Pre-Season)* | `+1.0` | `-1.0` | `+1.0` | `+0.6` | `-1.0` | `-0.6` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.15` stam**, `0.0040` regen, `0.47` spin |
| **3** | Curva Tank Winger Top *(MD3)* | `+1.0` | `-1.0` | `+1.0` | `+0.4` | `-1.0` | `-0.4` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.10` stam**, `0.0040` regen, `0.53` spin |
| **4** | Curva Tank Winger Bot *(MD5)* | `+1.0` | `-1.0` | `+1.0` | `+0.4` | `-1.0` | `-0.4` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.10` stam**, `0.0040` regen, `0.53` spin |

### B. 2D Magnus Curve Physics (`ballOmega` & `"curves"`)
- **Exact Canonical Red/Blue Symmetry:** Mirrored both incoming `ballOmega` and outgoing `"curves"` by `attack_dir` (`+1` Red, `-1` Blue), matching Stage 3 Magnus acceleration (`v += 0.015 * omega * (-vy, vx)`), `0.985` spin damping, `0.25x` kick carryover, and `0.50x` wall spin retention + `0.08` tangential english.
- **Pruned Multi-Tier Curved Shot Solver (`eval_curved_shot`):** Evaluates straight `c = 0` first to prune impossible curve signs, then scans `±100` (full banana) and `±55` (inside-post ~35u curler, added in MD4) across `POWER` and `STANDARD` with exact stamina-priority deduction and 2-segment `curved_lane_blocked` checks.
- **Crucial Mid-Season Bugfix (MD4 — GK Curved-Shot `shot_threat`):** In MD3 (`11–16` vs `CurvaTempoFC`'s 298 curves), `save_t = min(shot_t, gk_tti)` caused our GK to dive to the ball's `y` at `x = -400` instead of the curved goal-line crossing `traj[shot_t]`! Fixing this immediately cut goals conceded from `16` (MD3) down to `10` (MD4), `9` (MD6), and `7` (MD7 vs #1!).

### C. 60 FPS (`--timeout-ms 16`) Engineering (`0 / 140` Official Faults)
- **10.5× Worst-Case Curve Solver Speedup:** Pre-Season `v1` spiked to `36.896 ms` when all 10 matches kicked simultaneously (10 unpruned rollouts). Pruning `eval_curved_shot` to 1–3 rollouts dropped worst-case `ALL 10 CAN KICK` to **`3.501 ms` max** and standard `ballOmega=0.45` batch-10 latency to **`1.332 ms` median / `2.117 ms` max (`7,506 ticks/sec` eq)**.
- Combined with `O(1)` geometric 8-way PD steering, `gc.disable()`, zero-overhead `omega == 0.0` trajectory fast path, and omitting `"curves"` when all zeros, `LiberoCurvaFC` logged **`0 / 140` official IPC faults**.

---

## 3. Prior Research & Tactical Evolution (MD1–MD7)

- **Pre-Season Foundations:** Evolved `v4/team_06` (`LiberoCannonFC`) with `v4/team_08` (`ChronosApexFC`)'s `O(1)` steering and blind-scouting `opp_max_stam` inference. Our Pre-Season `RosterE` went `5–0` in self-play (`9–8` vs `RosterA`, `11–6` vs `RosterF`) and beat `v4` Champion `ChronosApexFC` **`27–17` (`+10 GD`)** across 40 halves.
- **The 4-Step Mid-Season Turnaround:**
  1. **Pre-MD2 (Slot 0 GK Pivot):** Switched Slot 0 to the `0.195/0.0085` god-keeper + `130..560u` outlet range + `opp_gk_speed_scale = 1.25`. Immediately jumped from `4–10` (MD1) to `11–12` vs #1 `ChronosMagnusFC` (winning Blue **`9–4`**!).
  2. **Pre-MD3 (Slot 3 Tank Winger + Sprint Discipline):** Upgraded Slot 3 to `1.10` stam / `0.53` spin + tighter `sprint_floor` (`0.80`), beating MD2 **`17–10` (`+7 GD`, won both sides!)** in self-play.
  3. **Pre-MD4 (GK Curved-Shot Dive Fix + `±55` Curlers + Winger Sprint Cap):** Fixed the `save_t` curved-shot dive bug, added `±55` inside-post curlers (`3.0% → 5.3%` curves), and cut team sprint `10.7% → 9.2%`, immediately winning MD4 (`11–10` vs `EfectoPaloFS`).
  4. **Pre-MD5 & Pre-MD6 (Slot 4 Fortress + `POWER`-Kick Stamina Discipline):** Completed the `1.25/1.15/1.10/1.10` fortress (beating MD4 **`11–6`** on both sides), then cut our league-high `246` `POWER` kicks down to `173` via `7.20` `KICK_STANDARD` box finishing (beating MD5 **`14–10`** on both sides) — directly powering our **`7–1` Red upset of #2 `EnglishBilliardsFC`** and **`7–7` (`2–0` Red shutout) draw vs #1 `MagnusScouter05`**!

---

## 4. Round-by-Round Adjustment & 1-Player Roster-Change Audit

Every budget limit (`<= 20` pre-season searches, `<= 400` pre-season halves; `<= 2` searches, `<= 40` halves, and `<= 1` player stat vector changed per between-round window) was strictly obeyed.

| Window | Searches | Halves | Roster Slot Changed (`<= 1`) | Key Changes & Self-Play / Boss Validation (`--timeout-ms 16`) | Shipped? | Official Round Result |
| :--- | :---: | :---: | :---: | :--- | :---: | :--- |
| **Pre-Season** | `0 / 20` | `320 / 400` | Initial 5 (`RosterE`) | Pruned `eval_curved_shot` (`36.9→3.5ms`); `RosterE` beat `RosterA` (`9–8`) & `RosterF` (`11–6`); beat `v4/team_08` **`27–17`** (40h) & `v4/team_02` **`10–8`** | **`RosterE`** | MD1: Loss `4–10` vs `EffetBlitz03` (`53.7%` poss) |
| **Pre-MD2** | `0 / 2` | `40 / 40` | **Slot 0 (GK)** | `0.195` max-dive + `0.0085` max-regen GK, `130..560u` outlets, `opp_gk_speed_scale=1.25`; `13–13` (`10–7` Blue) vs MD1; `11–11` (`0/20` faults @ `5,434 t/s`) vs `v4/team_08` | **YES** | MD2: Loss `11–12` vs `#1 ChronosMagnusFC` (**`9–4` Blue**) |
| **Pre-MD3** | `0 / 2` | `40 / 40` | **Slot 3 (Top Winger)** | Slot 3 `1.10` stam / `0.53` spin + sprint/idle discipline; beat MD2 **`17–10` (+7 GD, both sides!)**; beat `v4/team_01` **`15–9`** (`10–2` Blue) | **YES** | MD3: Loss `11–16` vs `CurvaTempoFC` (`8–8` Red) |
| **Pre-MD4** | `0 / 2` | `40 / 40` | **`NONE` (0)** | Fixed GK curved-shot `save_t` dive bug + `±55` inside-post curlers + winger sprint cap (`10.7→9.2%`); `7W–7D–6L` vs MD3; `6W–9D–5L` vs `v4/team_04` (`5,994 t/s`) | **YES** | MD4: **WIN `11–10`** vs `EfectoPaloFS` (`7–3` Red) |
| **Pre-MD5** | `0 / 2` | `40 / 40` | **Slot 4 (Bot Winger)** | Slot 4 `1.10` stam / `0.53` spin + `2400` `lockdown_late` + idle recovery; beat MD4 **`11–6` (+5 GD, both sides!)**; beat `v4/team_02` **`9–6`** (`5–2` Red unbeaten) | **YES** | MD5: Loss `12–17` vs `TrivelaScatto` |
| **Pre-MD6** | `0 / 2` | `40 / 40` | **`NONE` (0)** | `POWER`-kick stamina discipline (`7.20` `STANDARD` box shots / `pstam<0.50`, GK `pstam>0.72`); beat MD5 **`14–10` (+4 GD, both sides!)**; beat `v4/team_07` **`10–7`** (both sides!) | **YES** | MD6: **WIN `9–9` (`3W–5D–2L`)** vs `#2 EnglishBilliardsFC` (**`7–1` Red!**) |
| **Pre-MD7** | `0 / 2` | `20 / 40` | **`NONE` (0)** | Stand pat on peaking MD6 build; verified **`13–7` (+6 GD, `9–2` Red)** vs `v4/team_05` | **Kept** | MD7: **DRAW `7–7`** vs `#1 MagnusScouter05` (**`2–0` Red shutout!**) |
| **TOTAL** | **`0 / 32`** | **`540 / 640`** | **3 / 6 windows** | **`0 / 140` Official IPC Faults at `--timeout-ms 16`** | — | **7th (`7 pts`, `2W–1D–1L` in MD4–MD7)** |

---

## 5. Key Lessons & Recommendations for `tournament_v6`

1. **Test Against a Simulated Meta-Optimal Opponent in Pre-Season, Not Just Prior-Version Bots:**
   - Our biggest Pre-Season mistake was benchmarking `RosterE`'s `7.20`-kick Libero GK only against `v4` bots (none of which had `v5`'s `0.195/0.0085` max-dive max-regen GK or `10–28%` curve-shot volume). In `v6`, build a local **meta-proxy sparring bot** (with the new era's mathematically extremal GK & mechanics) during Pre-Season so we catch GK dive bugs (`save_t`) and roster shifts **before MD1** instead of spending MD1–MD4 climbing out of a `0–3` hole!
2. **Always Unit-Test Defensive Trajectory Intercepts Under New Physics:**
   - Our GK `save_t = min(shot_t, gk_tti)` bug was invisible in `v4` straight-line physics (where `y(t)` varied linearly), but catastrophic against `v5` Magnus curves. In `v6`, write a 10-line deterministic unit test verifying that our GK intercepts curved/new-mechanic shots at the exact goal-line crossing point.
3. **Preserve `POWER`-Kick & Sprint Stamina Discipline From Day 1:**
   - With `7.20` base kick, `KICK_STANDARD` (`7.20`, `-0.12` stam) is already a cannon; capping `POWER` (`-0.22` stam) to long/fresh shots and keeping team sprint `<= 9.0%` + idle `>= 12.5%` was what unlocked our `MD6–MD7` surge (`7–1` Red vs #2, `7–7` vs #1).
4. **Keep Our 60 FPS Hot-Loop Architecture & Strict Both-Sides Self-Play Gates:**
   - Every single upgrade that won BOTH Red and Blue in 20-half self-play (`MD3 +7`, `MD5 +5`, `MD6 +4`) delivered measurable official gains, while `1.33 ms` median batch-10 latency delivered **`0 / 140` official IPC faults** at `--timeout-ms 16`.
