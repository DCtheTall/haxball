# Tournament v5 Coaching Postmortem — `team_07` (`EnglishBilliardsFC`)

**Tournament:** HaxBall `tournament_v5` — Full Physics Edition (`huge` `1500×640`, 5v5, `--stamina --variable-kick --curve-shots --player-stats`, `fog_of_stats=true`, `--jitter 15 --timeout-ms 16 --batch-size 10`)  
**Final Standing:** **🥈 CHAMPIONSHIP RUNNER-UP** — Franchise-Best Finish (6th in `v3` → 5th in `v4` → **Finalist in `v5`**!)  
- **Group Stage:** **Seed #3** (`11 pts`, `3W–2D–2L`, `82 GF – 81 GA`, `+1 GD`, `0 / 140` faults)  
- **Semifinal 2 (`#2 vs #3`):** Dethroned back-to-back defending champion **`ChronosMagnusFC` (`team_08`)** **`3W–4D–3L` [Agg `14–12`]** (`0 / 20` faults)  
- **Championship Final (`#3 vs #4`):** Fell to **`TrivelaScatto` (`team_02`)** **`2W–3D–5L` [Agg `7–11`]** (`0 / 20` faults) after taking a `5–4` lead in Match 4 (`3–1` including the `2–1` highlight half `ipc_match_seed10004.replay.json`)  
- **Overall Official Record (9 Rounds · 90 Two-Half Matches · 180 Official Halves):** **`103 GF – 104 GA` (`-1 GD`)**, **`0 / 180` official IPC faults** at `--timeout-ms 16` (`7,390–10,425 ticks/sec` live IPC; `0.869 ms` isolated batch-10 median)!  
- **Bot File:** [`bots/tournament_v5/team_07/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v5/team_07/bot.py) (Pure Python 3 stdlib, final build `v5_slot2`)

---

## 1. Season Summary & Round-by-Round Results

`EnglishBilliardsFC` (`team_07`) delivered a historic breakthrough in **Tournament v5**, climbing from 5th place in `v4` to **Seed #3**, dethroning the two-time defending champion `ChronosMagnusFC` (`team_08`) twice (MD5 `17–15` and SF2 `14–12`), handing unbeaten `EffetBlitz03` (`team_03`) their first loss of the season in MD4, and reaching the **Championship Final** with **`0 / 180` official IPC faults** at strict 60 FPS (`--timeout-ms 16`).

| Round | Opponent | Series Outcome | Match Record (`W–D–L`) | Aggregate (`GF–GA`) | Red Split | Blue Split | Poss (R / B) | Faults | Build Shipped |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :-: | :--- |
| **MD 1** | `team_02` `TrivelaScatto` | **WIN (`+3`)** | **`6W–3D–1L`** | **`15–8`** | `7–6` | **`8–2`** | — | `0` | `v3` (`R4`) |
| **MD 2** | `team_01` `CurvaTempoFC` | **DRAW (`+1`)** | `3W–4D–3L` | `12–12` | `7–8` | **`5–4`** | — | `0` | `v3` (stand pat) |
| **MD 3** | `team_05` `MagnusScouter05` | Loss (`0`) | `1W–3D–6L` | `8–16` | `3–10` | `5–6` | `51.7% / 48.4%` | `0` | `v3` (stand pat) |
| **MD 4** | `team_03` `EffetBlitz03` | **WIN (`+3`)** | **`4W–4D–2L`** | **`13–13`** | **`7–6`** | `6–7` | **`50.2% / 54.0%`** | `0` | **`v4_md4` (Slot 0)** |
| **MD 5** | `team_08` `ChronosMagnusFC` | **WIN (`+3`)** | **`4W–3D–3L`** | **`17–15`** | **`11–9`** | `6–6` | **`51.5% / 51.0%`** | `0` | `v4_md4` (stand pat) |
| **MD 6** | `team_06` `LiberoCurvaFC` | Loss (`0`) | `2W–5D–3L` | `9–9` | **`8–2`** | `1–7` | **`52.3% / 50.2%`** | `0` | `v4_md4` (stand pat) |
| **MD 7** | `team_04` `EfectoPaloFS` | **DRAW (`+1`)** | `3W–4D–3L` | `8–8` | **`5–4`** | `3–4` | `50.6% / 49.6%` | `0` | `v4_md4` (stand pat) |
| **SF 2** | `team_08` `ChronosMagnusFC` (#2) | **ADVANCE** | **`3W–4D–3L`** | **`14–12`** | — | — | — | `0` | **`v5_slot2` (Slot 2)** |
| **FINAL** | `team_02` `TrivelaScatto` (#4) | **🥈 Runner-Up** | `2W–3D–5L` | `7–11` | `4–6` | `3–5` | **`51.6% / 50.6%`** | `0` | `v5_slot2` (stand pat) |
| **TOTAL** | **9 Rounds (180 Halves)** | **🥈 Runner-Up** | **`28W–33D–29L`** | **`103–104 (-1)`** | — | — | — | **`0 / 180`** | `v3` → `v4_md4` → `v5_slot2` |

---

## 2. 6-Stat Zero-Sum Roster Design, English-Artillery System & Two Surgical Pivots

### A. Core v5 Engineering (`EnglishBilliardsFC`)
1. **Exact Chirality-Invariant Magnus + Wall-English Physics:** Canonical Red transformation with exact angular-momentum chirality flip (`omega_c = attack_dir * ballOmega`, `curve_world = curve_c * curve_sign`) guaranteed 100% Red/Blue symmetry for both 2D Magnus bend (`0.015 * omega * (-vy, vx)`) and 4-wall rebound english (`0.08 * omega * pre_speed` + `0.50×` spin retention).
2. **Preallocated 64-Tick Curved Trajectory & GK Curve-Reader:** `predict_ball_trajectory` integrated Magnus bend, spin damping (`0.985`), and 4-wall english rebounds in-place with fused `shot_threat` detection so our `0.195`-dive GK read both banana curlers and spinning bank rebounds.
3. **Sign-Pruned 2-Tick Step Contact Curve Solver (`0.869 ms` Batch-10 Median):** `evaluate_curved_shot_on_contact` scanned `(0, ±35, ±70, ±100)` using fast 2-tick integration and sign-pruning, paired with proactive In-Swinger/Out-Swinger curler aiming, forward-english compensated dasherboard bank-shots (`+100` bottom wall / `-100` top wall), spin-assisted end-wall backboard caroms, and `TIER_STD` (`7.20`) full-curve fallback when `0.19 < raw_stam < 0.29`.

### B. 5-Player 6-Stat Zero-Sum Roster Evolution (Strictly 2 Surgical 1-Player Pivots!)
Pre-Season self-play (`R2` beat `R0` Max-Finesse `16–10` and `R3` All-Sprint `10–7`; `R4` Kick-GK beat `R2` `13–12`) established our opening roster, followed by **two championship-defining, strictly isolated 1-player pivots**:

| Slot | Role | Pre-Season (`R4`, MD1–MD3) | Final Roster (`v5_slot2`, SF2–FINAL) | Resulting Physical Profile |
| :-: | :--- | :---: | :---: | :--- |
| **0** | **Portero GK** | `c:+1 sp:+0.84 k:+0.16 st:-1 rg:0 fin:-1` | **`c:+1 sp:+0.84 k:-1 st:-0.84 rg:+1 fin:-1`** *(Pre-MD4)* | `0.125` cruise, **`0.195` max dive**, `0.832` stam, **`0.0085` max regen** |
| **1** | **Fixo Anchor** | `c:+1 sp:0 k:+1 st:0 rg:-1 fin:-1` | *(Unchanged)* | `0.125` cruise, `0.16875` sprint, **`7.20` kick**, **`1.00` stam** |
| **2** | **Pivot / Mid** | `c:+1 sp:0 k:+1 st:-1 rg:-1 fin:0` | **`c:+1 sp:+0.84 k:+1 st:-0.84 rg:-1 fin:-1`** *(Pre-SF2)* | `0.125` cruise, **`0.195` max sprint**, **`7.20` kick**, `0.832` stam |
| **3** | **Top Artillery Ala** | `c:+1 sp:-0.5 k:+1 st:-1 rg:-1 fin:+0.5` | *(Unchanged)* | `0.125` cruise, `0.1594` sprint, **`7.20` kick**, `0.80` stam, **`0.825` spin** |
| **4** | **Bot Artillery Ala** | `c:+1 sp:-0.5 k:+1 st:-1 rg:-1 fin:+0.5` | *(Unchanged)* | `0.125` cruise, `0.1594` sprint, **`7.20` kick**, `0.80` stam, **`0.825` spin** |

- **Pivot #1 (Pre-MD4 — Slot 0 GK ONLY + `opp_gk_spd_scale` cap `1.45 → 1.22`):** After MD3 telemetry revealed we won possession (`51.7%`) vs `MagnusScouter05` yet only fired `23` `POWER` shots (vs their `49`) while our `0.0055`-regen GK fatigued on consecutive dives, upgrading Slot 0 to `0.0085` max regen and unlocking edge-of-box `POWER`/curved shots beat `md3` **`14–8`** in self-play, immediately upset unbeaten #2 `EffetBlitz03` (`4W–4D–2L [13–13]`), and beat `ChronosMagnusFC` (`17–15`) in MD5!
- **Pivot #2 (Pre-SF2 — Slot 2 Pivot ONLY):** Scouting `ChronosMagnusFC`'s `16–2` MD7 win showed their `0.195`-sprint midfielders dominating transitions. Upgrading Slot 2 to `0.195` max sprint (`+15.6%`) crushed `v4_md4` **`16–9`** on both sides (`0` faults) in isolated self-play and directly powered our **`14–12` Semifinal 2 upset** over the defending champions (`37` `POWER`, `26` curved, `27` Mourinho `SOFT` corner-pins)!

---

## 3. Championship Final Analysis (`7–11` vs `TrivelaScatto`)

In the Championship Final (`replays/tournament_v5/knockout/final/round_summary.json`), `EnglishBilliardsFC` **won possession on both halves (`51.6%` Red, `50.6%` Blue)**, maintained cleaner sprint discipline (`9.3%` vs `10.3%`), higher idle recovery (`13.0%` vs `12.8%`), fired **2.4× more curved shots (`17` vs `7`)**, and surged to a **`5–4` lead through Match 4 (`3–1` including the `2–1` highlight half `ipc_match_seed10004.replay.json`)**.

Two structural advantages carried `TrivelaScatto` across the 10-match marathon (`M5–M10: 2–7`):
1. **Outfield Stamina-Tank Gap (`4.550` vs `3.432`):** `TrivelaScatto` ran `1.25` stamina on Fixo (Slot 1) and `1.10` stamina on Slots 2–4 (`4.550` total outfield pool), whereas our outfield pool totaled `3.432` (`1.00` Fixo + `0.832` Pivot + `2 × 0.80` Alas). Because `POWER` (`-0.22`) and `CURVE` (`-0.085`) costs are absolute rather than proportional to `max_stamina`, `TrivelaScatto` absorbed a `10.3%` sprint press and `28` `POWER` kicks while preserving late-half kick/accel fatigue ratios — closing out tight `1–0` halves in M9 and M10.
2. **Curve-Reading GK Parity:** Unlike MD1 (`15–8`), `TrivelaScatto`'s upgraded `0.195/0.0085` `ballOmega`-reading GK neutralized our `17` curved shots from mid-range, turning the Final into a battle of high-percentage box rebounds and late-half stamina reserves.

---

## 4. Round-by-Round Adjustment & Budget Audit

Every budget limit and the **1-player-per-window roster lock** were strictly obeyed (`0` violations, `0 / 180` official faults):

| Window | Searches | Sim Halves | Roster Slot Changed | Hypothesis / Validation Gate (`--timeout-ms 16 --batch-size 10`) | Decision | Official Result |
| :--- | :-: | :-: | :---: | :--- | :---: | :--- |
| **Pre-Season** | `0 / 20` | `260 / 400` | All 5 (`R4`) | `v1` (`21–20` vs v4 Finalists) → `v2` (`15–11` vs `v1`) → Roster Ladder (`R2` `16–10` vs `R0`, `10–7` vs `R3`; `R4` `13–12` vs `R2`) → `v3` (`14–11` vs `v2+R4`; **`49–27`** sweep of `v4/team_08`, `v4/team_06`, `v4/team_07`) | **SHIPPED (`v3`)** | **MD1 WIN `15–8`** vs `TrivelaScatto` |
| **Pre-MD2** | `0 / 2` | `20 / 40` | **NONE (`0`)** | Stand pat on `15–8` (`+7 GD`, `10,425 t/s`); verified **`21–11`** vs `v4/team_01` | Kept (`v3`) | **MD2 DRAW `12–12`** vs `CurvaTempoFC` |
| **Pre-MD3** | `0 / 2` | `20 / 40` | **NONE (`0`)** | Stand pat (unbeaten #3, `#1 GF=27`); verified **`9–8`** vs `v4/team_05` | Kept (`v3`) | MD3 Loss `8–16` vs `MagnusScouter05` |
| **Pre-MD4** | `0 / 2` | `40 / 40` | **Slot `0` ONLY** | **`v4_md4`:** Slot 0 `0.0085` max-regen GK + `opp_gk_spd_scale` cap `1.22` + box/curve rockets; self-play **`14–8`** vs `md3`, **`19–5`** vs `v4/team_03` | **SHIPPED (`v4_md4`)** | **MD4 WIN `13–13 (4W–4D–2L)`** vs `#2 EffetBlitz03` |
| **Pre-MD5** | `0 / 2` | `20 / 40` | **NONE (`0`)** | Stand pat on `v4_md4`; verified **`16–7`** vs `v4/team_08` | Kept (`v4_md4`) | **MD5 WIN `17–15`** vs `#2 ChronosMagnusFC` |
| **Pre-MD6** | `0 / 2` | `20 / 40` | **NONE (`0`)** | Stand pat (Sole 2nd, `10 pts`); verified **`9–7`** (`8–1` Red) vs `v4/team_06` | Kept (`v4_md4`) | MD6 Loss `9–9 (2W–5D–3L)` vs `LiberoCurvaFC` |
| **Pre-MD7** | `0 / 2` | `20 / 40` | **NONE (`0`)** | Stand pat on Decision Day; verified **`10–6`** both sides vs `v4/team_04` | Kept (`v4_md4`) | **MD7 DRAW `8–8`** → **CLINCHED SEED #3!** |
| **Pre-SF2** | `0 / 2` | `40 / 40` | **Slot `2` ONLY** | **`v5_slot2`:** Slot 2 `0.195` max-sprint Pivot; isolated self-play **`16–9`** (both sides, `0` faults) vs `v4_md4`; **`13–12`** (`0` faults) vs `v4/team_08` | **SHIPPED (`v5_slot2`)** | **SF2 WIN `14–12`** vs `#2 ChronosMagnusFC`! |
| **Pre-Final** | `0 / 2` | `20 / 40` | **NONE (`0`)** | Stand pat on `v5_slot2`; verified **`14–10`** (`0` faults R&B, `7,283–8,948 t/s`) vs `v4/team_02` | Kept (`v5_slot2`) | **🥈 FINAL `7–11`** vs `TrivelaScatto` |
| **TOTAL** | **`0 / 36`** | **`460 / 720`** | **2 slots total** | **0 / 180 Official IPC Faults at `--timeout-ms 16`** | — | **🥈 TOURNAMENT v5 RUNNER-UP** |

---

## 5. Key Takeaways for `tournament_v6`

1. **Preserve a `4.0+` Outfield Stamina Floor Alongside Sprint & Finesse:** Our `0.195` Pivot + `+0.50`-finesse Wingers dominated possession (`51.6% / 50.6%`) and dethroned `ChronosMagnusFC`, but `0.80`-stamina Alas paid a steep fatigue tax on `POWER + CURVE` (`-0.305` stam = `38%` of tank) against `TrivelaScatto`'s `4.550` outfield stamina pool. In `v6`, testing **`stamina >= 0.00` (`1.00`+) on Slots 1–4** (funding it via `-1.0` `regen` + selective `sprint`/`finesse` trade-offs) will combine our curve/speed identity with late-half stamina invulnerability.
2. **Isolated Single-Slot Self-Play Gates Are Gold:** Both mid-season 1-player pivots (`Slot 0` in Pre-MD4 → `14–8` self-play → upset `#2 EffetBlitz03` & `#2 ChronosMagnusFC`; `Slot 2` in Pre-SF2 → `16–9` self-play → dethroned `ChronosMagnusFC` `14–12`) delivered immediate official breakthroughs.
3. **Keep the `0.869 ms` 60 FPS Python Architecture:** Preallocated in-place trajectory arrays, 2-tick sign-pruned curved raycasting, `O(1)` octant PD steering, cached own attributes, and `gc.disable()` delivered **`0 / 180` official IPC faults** at `7,390–10,425 ticks/sec` — a championship-grade foundation for `tournament_v6`.
