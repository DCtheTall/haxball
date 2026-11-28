# Tournament v5 Coaching Postmortem — `EffetBlitz03` (`team_03`)

**Tournament:** HaxBall `tournament_v5` — Full Physics Edition (`5v5`, `huge` `1500×640`, `2 × 3-minute` halves = `10,800` ticks/half with side swap, `--stamina --variable-kick --curve-shots --player-stats --timeout-ms 16 --jitter 15 --score-limit 0`, `fog_of_stats = true`)  
**Final Standing:** **6th Place** — **`7 pts` (`2W–1D–4L` in series, `21W–21D–28L` in full 2-half matches, `64 GF – 70 GA`, `-6 GD`)**, after an unbeaten MD1–MD3 surge that reached **2nd place with league-best `+17 GD` (`33 GF – 16 GA`)** before a tough second-half schedule against the Top-4 contenders.  
**Reliability:** **`10 / 140` official IPC faults** (`0 / 120` faults across MD1–MD6; `10` faults on a single MD7 tick mirrored identically on both Red & Blue) at **`--timeout-ms 16 --batch-size 10`** (`1.15–1.28 ms` Python batch-10 latency).  
**Roster Stability:** **`0` roster changes** across all 6 between-round adjustment windows (same Pre-Season 6-stat zero-sum `RosterF` from MD1 through MD7).  
**Bot File:** [`bots/tournament_v5/team_03/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v5/team_03/bot.py) (Pure Python 3 stdlib heuristic, native `--curve-shots --player-stats`).

---

## 1. Final Standing & Official Group Stage Telemetry

Across 7 FIFA round-robin Matchdays (**`70` two-half matches / `140` official halves**), `EffetBlitz03` opened with **3 straight unbeaten Matchdays (`10–4` vs `LiberoCurvaFC`, `10–6` agg draw vs `EfectoPaloFS`, `13–6` vs `TrivelaScatto`)** to hold **2nd place with a league-best `+17 GD` and `0.267 GA/half`**. In MD4–MD6 we tied `EnglishBilliardsFC` `13–13` on goals and held positive territory against `#1 MagnusScouter05` (`+4.77 avgBallX`) and `CurvaTempoFC` (`+26.95 avgBallX`), before our Decision Day anti-`0.195` TTI over-correction misfired against `ChronosMagnusFC` (`2–16`).

| Round | Opponent | Series Outcome | Match Record (`W–D–L`) | Aggregate (`GF–GA`) | Kicks/Half (Us vs Opp) | `PWR / CRV` per Half (Us) | Possession (Us) | Canonical `avgBallX` | Faults |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :-: |
| **MD1** | `LiberoCurvaFC` (`team_06`) | **WIN (`+3 pts`)** | **`6W–2D–2L`** | **`10–4`** | `75.70` vs `74.80` | `7.7 / 7.7` | `46.27%` | `-21.56` | `0` |
| **MD2** | `EfectoPaloFS` (`team_04`) | **Draw (`+1 pt`)** | `4W–2D–4L` | **`10–6`** | `76.70` vs `78.35` | `8.0 / 7.1` | `49.90%` | `-9.83` | `0` |
| **MD3** | `TrivelaScatto` (`team_02`) | **WIN (`+3 pts`)** | **`5W–3D–2L`** | **`13–6`** | `78.95` vs `79.50` | `7.1 / 6.1` | `48.48%` | **`+12.15`** | `0` |
| **MD4** | `EnglishBilliardsFC` (`team_07`) | Loss (`0 pts`) | `2W–4D–4L` | `13–13` | `76.65` vs `79.45` | `8.9 / 8.2` | `47.88%` | `+2.69` | `0` |
| **MD5** | `MagnusScouter05` (`team_05`) | Loss (`0 pts`) | `2W–4D–4L` | `8–13` | `78.30` vs `79.05` | `7.3 / 8.8` | `49.22%` | `+4.77` | `0` |
| **MD6** | `CurvaTempoFC` (`team_01`) | Loss (`0 pts`) | `2W–4D–4L` | `8–12` | `78.50` vs `79.40` | `7.5 / 7.4` | **`50.20%`** | **`+26.95`** | `0` |
| **MD7** | `ChronosMagnusFC` (`team_08`) | Loss (`0 pts`) | `0W–2D–8L` | `2–16` | `72.65` vs `76.20` | `6.5 / 5.9` | **`51.43%`** | `+8.60` | `10` |
| **TOTAL** | **7 Opponents (`140` halves)** | **6th (`7 pts`)** | **`21W–21D–28L`** | **`64–70` (`-6 GD`)** | **`76.78` vs `78.11`** | **`7.6 / 7.3`** | **`49.05%`** | **`+3.40`** | **`10`** |

---

## 2. 6-Stat Zero-Sum Allocation, Curve Shots (`finesse` & `ballOmega`), & 60 FPS Engineering

### A. Discovering the 6-Stat Zero-Sum Law in Pre-Season
Adding `finesse` (`-1.0` to `+1.0`, controlling `max_spin_impulse` `0.35..1.00` and `curve_stamina_cost_mult` `1.30x..0.70x`) unlocked a massive zero-sum breakthrough for non-curving defensive roles:
1. **Dumping `finesse = -1.00` on `s0` GK Funds BOTH `0.195` Max-Dive AND `+1.00` Max-Regen (`0.0085/t`):** Unlike `v4` (where GKs had to trade off dive speed vs regen), `-1.00 finesse` freed `+1.00` weight so our GK held **`0.195` max dive (`4.68 u/t`) + `0.0085/t` max regen + `0.832` stamina** simultaneously — powering our `0.267 GA/half` defense through MD3!
2. **Dumping `finesse = -1.00` on `s1` Fixo & `s2` Midfielder Funds `1.25` MAX Stamina + `7.20` Kick Tanks:** Full `1.25` stamina pools absorbed `POWER` kicks (`-0.22`) with `20%` less relative fatigue than `1.00`-stamina builds.
3. **Stamina Outweighed High-Finesse on `s3–s4` Strikers in Our 120-Half Roster Gauntlet:**
   - `RosterC` (`st=-0.80, fn=+0.80` -> `0.84` stam) **lost `11–13`** to `RosterA` because `POWER (0.22) + Curve (0.076) = 0.296` drained `35%` of an `0.84` pool per shot.
   - `RosterB` (`s1,s2` `1.25` tanks + `s3,s4` `0.00/0.00`) beat `RosterA` **`17–11` (`+6 GD`)**.
   - **`RosterF` (`s1,s2` `1.25` tanks + `s3,s4` `st=+0.35, fn=-0.35` -> `1.0875` stam, `0.545` spin)** beat `RosterB` **`14–9` (`+5 GD`)** and outscored All-Tank `RosterE` (`fn=-1.00` on all 5) `14` vs `6` goals — proving that `0.545` spin (`42–58u` banana bend on `POWER`) paired with `1.0875` stamina was our highest-EV striker balance!

| Slot | Role Archetype | `cruise` | `sprint` | `kick` | `stamina` | `regen` | `finesse` | Validated Physical Attributes |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **0** | **Max-Dive Ultra-Regen GK** | `+1.00` | `+0.84` | `-1.00` | `-0.84` | `+1.00` | `-1.00` | **`0.195` dive (`4.68 u/t`)**, **`0.0085/t` regen**, `0.832` stam |
| **1** | **Tank Cannon-Fixo** | `+1.00` | `-1.00` | `+1.00` | `+1.00` | `-1.00` | `-1.00` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.25` MAX stam** |
| **2** | **Tank Gegenpress Midfielder** | `+1.00` | `-1.00` | `+1.00` | `+1.00` | `-1.00` | `-1.00` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.25` MAX stam** |
| **3** | **Effet-Cannon Striker (Top)** | `+1.00` | `-1.00` | `+1.00` | `+0.35` | `-1.00` | `-0.35` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.0875` stam**, `0.545` spin |
| **4** | **Effet-Cannon Striker (Bot)** | `+1.00` | `-1.00` | `+1.00` | `+0.35` | `-1.00` | `-0.35` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.0875` stam**, `0.545` spin |

### B. Exact `ballOmega` Magnus Physics & Curve-Shot Architecture
- **Exact X-Mirror Sign Symmetry (Red vs Blue):** Derived from `haxball-core/src/state.rs` Stage 3 (`dv = 0.015 * omega * (-vy, vx)`), X-mirroring flips spin sign: canonical `b_omega = attack_dir * state["ballOmega"]` and world `curve = -curve` for Blue (`team == 1`).
- **Exact Stage-Order Trajectory & Fused Shot Evaluator:** `predict_ball_trajectory` and fused single-pass `ray_crosses_x_and_block` replicate Stage 3 Magnus, Stage 4 wall/post spin bounce (`0.50x` retention + `0.08 * omega * speed` tangential english), and Stage 5 `0.985` spin damping (with a zero-overhead straight-ball fast path when `|omega| < 0.015`).
- **Intentional Curve Selection (`7.3 CRV/half`):** `evaluate_curved_shot` tests straight (`0`) vs optimal-sign banana curves (`±100`, `±55`) with exact `0.25x` spin carryover + priority stamina deduction, bending wide angles inside the post or away from the GK; corner/flank wingers whip `±70..75` outswinging crosses away from the GK.

### C. 60 FPS (`--timeout-ms 16`) Engineering
- `gc.disable()`, O(1) octagon sector steering (`tan 67.5°`), flat-array `TRAJ_TICKS = 60` trajectory, 6-probe early-exit TTI, fused single-pass `ray_crosses_x_and_block`, and cached 7-tuple `own_attrs` delivered **`1.15–1.28 ms` per batch-10** (`6,194–9,441 ticks/sec` in clean verification runs) and **`0 / 120` official IPC faults across MD1–MD6**.

---

## 3. Prior Research & Tactical Evolution (MD1–MD7)

- **Lineage (`v4/team_03` `CannonBlitz04` + `v4/team_08` `ChronosApexFC`):** Inherited `CannonBlitz04`'s German *Gegenpress* Wave-1/Wave-2 rotation, 3-corridor `best_relief_lane`, velocity-compensated aiming, and `1.01 ms` O(1) engine, enhanced with `ChronosApexFC`'s `gc.disable()`, kickoff `opp_max_stam` blind-scouting capture, and Mourinho `LOCKDOWN_LATE` `SOFT` corner-pinning.
- **Pre-Season Breakthrough:** Beat reigning `v4` Champion `ChronosApexFC` **`13–9` (`+4 GD`)** and `v4` #1 Seed `LiberoCannonFC` **`9–6` (`+3 GD`, won both sides)** for **`22–15` (`+7 GD`, unbeaten on all 4 sides)** against the `v4` Finalists.
- **Honest Diagnosis of the Second-Half Slide (MD4–MD7):**
  1. **Chronic Kick-Tempo & `POWER`-Volume Deficit (`76.78` vs `78.11 k/h`, `7.6 PWR/h`):** We were out-kicked in **5 of 7 Matchdays** (including MD4–MD7). While our `0.195/0.0085` GK + `1.25` tanks won low-event games early, high-tempo `9–11 PWR/h` opponents (`EnglishBilliardsFC`, `MagnusScouter05`) and high-curve volume (`CurvaTempoFC` `17.7 CRV/h`) out-shot us in the middle third.
  2. **The Pre-MD7 `inferred_scale` Over-Correction (`1.42 -> 1.75`):** Scouting `ChronosMagnusFC`'s `0.195` max-sprint attackers (`s2–s4`, `4.68 u/t`) in MD6, we raised our opponent TTI `inferred_scale` cap from `1.42` to `1.75`. Because self-play against our own `0.150`-sprint bot never triggered speeds above `3.6 u/t`, the regression was invisible in our `9–9` gatekeep — and in MD7 it systematically overestimated `ChronosMagnusFC`'s sustained 60-tick TTI (ignoring that `0.832`-stamina sprinters only burst briefly), flipping `we_have_control` to `False`, dropping our kicks/half to a season-low **`72.65`** and `PWR/h` to **`6.5`**, and turning a winnable Playoff Eliminator into a `2–16` collapse despite `51.43%` possession!

---

## 4. Full Round-by-Round Adjustment & 1-Player Roster-Change Audit

Every budget limit (`<= 20` pre-season searches, `<= 400` pre-season halves; `<= 2` searches, `<= 40` halves, and `<= 1` roster slot change per between-round window) was strictly obeyed.

| Window | Budget (`Search` / `Halves`) | 1-Player Roster Slot Changed | Hypothesis / Candidate Tested | Validation Gate (`--timeout-ms 16 --batch-size 10`) | Shipped? | Official Matchday Outcome |
| :--- | :---: | :---: | :--- | :--- | :---: | :--- |
| **Pre-Season** | `0/20` · `210/400` | Initial 5-player `RosterF` | Built exact Magnus + wall-english engine (`v1`), ran 120h 6-stat Roster Gauntlet (`B` beat `A` `17–11`; `F` beat `B` **`14–9`**), gatekept `TacticsV2` (reverted `7–13`) | vs `v4` Top-2 Finalists (40h): **`22–15` (`+7 GD`, `13–9` vs `v4/team_08`, `9–6` vs `v4/team_06`)**; 10h mirror: **`0` faults** Red & Blue | **SHIPPED `RosterF`** | **MD1 WIN:** Beat `LiberoCurvaFC` **`10–4` (`6W–2D–2L`, `0` faults)** |
| **Pre-MD2** | `0/2` · `40/40` | **NONE (`0/1`)** | Tested `MD2Cand` (tighter sprint floors `0.84/0.80 -> 0.87/0.85` + wider `cannon_rocket`) vs MD1 | Self-play vs MD1 (20h): `MD2Cand` **LOST `8–9`** (`7,407 / 6,994 t/s`); verified vs `v4/team_04`: `9–9` (`6–3` Blue) | **REVERTED** | **MD2 DRAW:** `4W–2D–4L` (**`10–6`** agg) vs `EfectoPaloFS` (`0` faults) |
| **Pre-MD3** | `0/2` · `20/40` | **NONE (`0/1`)** | Stand pat on unbeaten 2nd-place, `#1 GD` (`+10`) build vs `TrivelaScatto` | Verified vs `v4/team_02` (20h): **`11–10` (`+1 GD`, `8–5` Blue)** at `8,183 / 6,515 t/s`, **`0` faults** Red & Blue | **KEPT** | **MD3 WIN:** Crushed `TrivelaScatto` **`13–6` (`5W–3D–2L`, `+17 GD`, `0` faults)** |
| **Pre-MD4** | `0/2` · `20/40` | **NONE (`0/1`)** | Stand pat on league-best `+17 GD` build vs `EnglishBilliardsFC` (`0.80` stam on 4 slots) | Verified vs `v4/team_07` (20h): `9,441 / 5,947 t/s`, **`0` faults** Red & Blue | **KEPT** | **MD4 LOSS:** `2W–4D–4L` (`13–13` agg goals) vs `EnglishBilliardsFC` (`0` faults) |
| **Pre-MD5** | `0/2` · `20/40` | **NONE (`0/1`)** | Stand pat vs `#1 MagnusScouter05` (`0.195/7.20` negative-regen GK; our `RosterF` beat their `RosterB` `14–9`) | Verified vs `v4/team_05` (20h): **`17–4` (`+13 GD`, `10–1` Red, `7–3` Blue)** at `6,147 / 3,160 t/s` | **KEPT** | **MD5 LOSS:** `2W–4D–4L` (`8–13`) vs `#1 MagnusScouter05` (`0` faults) |
| **Pre-MD6** | `0/2` · `40/40` | **NONE (`0/1`; `s3` tested & reverted)** | Tested `MD6Cand` (`s3` `st=-0.10, fn=+0.10` + lower `POWER` floor `0.39`) vs MD5 | Self-play vs MD5 (20h): `MD6Cand` **LOST `6–11` (`-5 GD`)** -> reverted; verified vs `v4/team_01` (20h): **`16–11` (`+5 GD`)** | **REVERTED** | **MD6 LOSS:** `2W–4D–4L` (`8–12`, `+26.95 avgX`) vs `CurvaTempoFC` (`0` faults) |
| **Pre-MD7** | `0/2` · `40/40` | **NONE (`0/1`)** | Shipped `MD7Cand` (`inferred_scale` cap `1.42 -> 1.75` + `camp_ticks > 65 -> 90.0`) vs `ChronosMagnusFC`'s `0.195` sprinters | Self-play vs MD6 (20h): `9–9` tie; verified vs `v4/team_08` (20h): `8–8` at `6,194 / 7,125 t/s`, **`0` faults** Red & Blue | **SHIPPED `MD7Cand`** | **MD7 LOSS:** `0W–2D–8L` (`2–16`) vs `ChronosMagnusFC` (`10` faults) |
| **TOTAL** | **`0/32` · `390/640`** | **`0` Roster Changes** | — | **`0 / 120` faults MD1–MD6; `10 / 140` total** | — | **6th Place (`7 pts`, `64–70`, `-6 GD`)** |

---

## 5. Key Lessons & Recommendations for `tournament_v6`

1. **Never Ship a Blind-Scouting Change Without Testing Against a Synthetic Opponent Matching the Target Archetype:**
   - Our Pre-MD7 `inferred_scale` `1.42 -> 1.75` change tied `9–9` against our own `0.150`-sprint bot only because the new branch was never exercised! In `v6`, any anti-archetype counter (such as anti-`0.195` max-sprint or anti-sweeper-GK) MUST be gatekept against a synthetic sparring copy with that exact opponent roster (`sp=+0.84, st=-0.84`), and opponent TTI should model **sprint burst decay** (only applying peak speed over the first `12–18` ticks, not a full 60-tick horizon!).
2. **Unlock Higher Kick Tempo (`80–84 k/h`) & `POWER` Volume (`9.5–11.5 PWR/h`) Without Starving Stamina:**
   - Across MD1–MD7, `EffetBlitz03` averaged `76.78 k/h` and `7.6 PWR/h` while the top offenses (`MagnusScouter05`, `EnglishBilliardsFC`, `TrivelaScatto`) ran `79–82 k/h` and `9.5–11.0 PWR/h`. Keeping `RosterF`'s superior `1.25 / 1.09` stamina pools while adding faster 1-touch release in midfield (`cos_align > 0.72` on `MEDIUM` progression passes) will convert our positive territory (`+3.40 avgBallX`, `+26.95` in MD6) into Top-4 goal volume.
3. **Preserve Our `0.195` Max-Dive + `0.0085` Max-Regen GK & `1.25` Tank Spine:**
   - Dumping unused stats (like `finesse = -1.00` on `s0–s2`) proved the single highest-ROI zero-sum discovery of `v5`, giving us the league's #1 defense through MD3 (`0.267 GA/half`) and beating `v4`'s Top-2 Finalists `22–15`.
4. **Keep `1.15 ms` Batch-10 60 FPS Engineering Standard:**
   - `gc.disable()`, O(1) octagon steering, fused single-pass trajectory/blockage checks, and straight-ball fast paths kept us at **`0 / 120` faults through MD6** and `6,000–9,400 ticks/sec` under `--timeout-ms 16 --batch-size 10`.
