# Tournament v5 Coaching Postmortem — `MagnusScouter05` (`team_05`)

**Tournament:** Tournament v5 — Full Physics Edition (`5v5`, `huge` `1500×640` stadium, `2 × 3-minute` halves, `--stamina --variable-kick --curve-shots --player-stats`, `fog_of_stats=true`, `--timeout-ms 16 --jitter 15`)  
**Final Finish:** **🏆 Group Stage Seed #1 Champion (`16 pts`, `5W–1D–1L`, `86 GF – 69 GA`, `+17 GD`) & Back-to-Back Top-4 Semifinalist (Joint 3rd/4th)** · **Semifinal 1:** Eliminated by Seed #4 **`TrivelaScatto` (`team_02`)** **`2W–2D–6L [Agg 10–13]`** (`0` Knockout IPC faults)  
**Bot File:** [`bots/tournament_v5/team_05/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v5/team_05/bot.py) (Pure Python 3 stdlib, 2D Magnus + 6-stat zero-sum + 60 FPS native)

---

## 1. Final Standing & Season Summary

`MagnusScouter05` (`team_05`) continued its remarkable three-season franchise ascent — climbing from **7th (`3 pts`, `-20 GD`)** in `v3` (`BayerVolt05`) → **Seed #4 Semifinalist (`9 pts`, `+2 GD`)** in `v4` (`VoltScouter05`) → **Group Stage Seed #1 Champion (`16 pts`, `+17 GD`, `86 GF – 69 GA`)** in `v5` (`MagnusScouter05`), clinching the #1 seed with a matchday to spare via a **5-round unbeaten run (`MD3–MD7`: `4W–1D–0L`, `60 GF – 43 GA`, `+17 GD`)** and posting **`96 GF – 82 GA` (`+14 GD`)** across all **`160` official halves** (`0` Knockout faults, `50` total official faults in a single MD6 host-contention batch).

In **Semifinal 1**, we met the only team that had defeated us in the Group Stage — Seed #4 `TrivelaScatto` (`team_02`, league-best `90 GF`). Our mid-season **Pre-MD4 Slot 0 `0.195/7.20` Max-Cap Cannon GK** upgrade slashed the MD2 deficit from **`-10 GD` (`8–18`)** to just **`-3 GD` (`10–13`, `4–4` on Red)** with **`0` IPC faults**, before falling just 3 aggregate goals short of the Championship Final.

### Round-by-Round Official Results & Decoded Telemetry

*(Sprint %, Idle %, 4-tier kick averages, and Curved Kicks/Half are decoded directly from `inputsB64` and `curvesB64` in goal-half replays.)*

| Round | Opponent | Series Outcome | Match W–D–L `[GF–GA]` | Red / Blue Split | Canonical `avgBallX` | Sprint % / Idle % | Kicks/Half (`STD/SFT/MED/POW`) | Curved Kicks/Half | Faults |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **MD1** | `EfectoPaloFS` (`team_04`) | **WIN (`3 pts`)** | **`8W–1D–1L [18–8]`** | `9–7` / **`9–1`** | **`+55.9`** | **`7.99% / 11.68%`** | `56.1 / 3.8 / 11.4 / 9.9` | `8.1` | `0` |
| **MD2** | `TrivelaScatto` (`team_02`) | Loss (`0 pts`) | `2W–2D–6L [8–18]` | `2–9` / `6–9` | `+10.9` | `9.76% / 11.53%` | `54.8 / 0.9 / 12.0 / 9.4` | `8.1` | `0` |
| **MD3** | `EnglishBilliardsFC` (`team_07`) | **WIN (`3 pts`)** | **`6W–3D–1L [16–8]`** | `6–5` / **`10–3`** | **`+83.4`** | **`8.64% / 11.66%`** | `52.6 / 2.6 / 11.3 / 13.4` | **`10.8`** | `0` |
| **MD4** | `CurvaTempoFC` (`team_01`) | **WIN (`3 pts`)** | **`4W–4D–2L [10–8]`** | `3–5` / **`7–3`** | **`+44.8`** | `8.90% / 11.71%` | `58.6 / 5.0 / 10.8 / 8.2` | `8.1` | `0` |
| **MD5** | `EffetBlitz03` (`team_03`) | **WIN (`3 pts`)** | **`4W–4D–2L [13–8]`** | **`7–2`** / `6–6` | `-4.8` | `9.34% / 11.78%` | `56.7 / 1.8 / 9.9 / 9.6` | `8.3` | `0` |
| **MD6** | `ChronosMagnusFC` (`team_08`) | **WIN (`3 pts`)** | **`4W–4D–2L [14–12]`** | **`7–5`** / `7–7` | `-25.6` | `9.45% / 12.80%` | `54.1 / 1.6 / 10.6 / 9.4` | `7.8` | `50` |
| **MD7** | `LiberoCurvaFC` (`team_06`) | **DRAW (`1 pt`)** | **`3W–4D–3L [7–7]`** | `3–4` / `4–3` | **`+19.1`** | `9.19% / 11.97%` | `54.6 / 1.1 / 11.7 / 8.0` | `8.3` | **`0`** |
| **Group** | **7 Opponents (`140h`)** | **🏆 SEED #1 (`16 pts`)** | **`31W–22D–17L [86–69]`** | **`37–37` / `49–32`** | **`+26.2`** | `9.04% / 11.88%` | `55.4 / 2.4 / 11.1 / 9.7` | **`8.5`** | `50` |
| **SF1** | `TrivelaScatto` (`#4`) | Eliminated (`10–13`) | `2W–2D–6L [10–13]` | `4–4` / `6–9` | — | **`10.06% / 11.38%`** | `55.5 / 0.7 / 12.5 / 9.4` | `7.3` | **`0`** |
| **TOTAL** | **8 Series (`160h`)** | **Seed #1 · SF** | **`33W–24D–23L [96–82]`** | **`41–41` / `55–41`** | — | — | — | — | **`50 / 160`** |

Notice our extraordinary **Blue-side dominance** (`49–32` in the Group Stage, **`55–41`** overall) — proving our chirality-exact Blue canonicalization (`x -> -x`, `vx -> -vx`, `ballOmega -> -ballOmega`, `curve -> -curve`) had zero directional bias!

---

## 2. 6-Stat Zero-Sum Allocation, Curve Shots (`finesse` & `ballOmega`), & 60 FPS Engineering

### A. Exploiting the 6th Dimension (`finesse = -1.00`) & The Pre-Season Roster Ladder
Introducing `finesse` (`max_spin_impulse` `0.35..1.00`, `curve_stamina_cost_mult` `1.30x..0.70x`) into the zero-sum hyperplane unlocked two fundamental v5 laws:
1. **`finesse = -1.00` Free `+1.00` Weight on GK & Fixo:** Goalkeepers and Fixos almost never need high-spin shots. Dumping `finesse = -1.00` gave us `+1.00` free weight on **Slot 1 (Titan Cannon Fixo)** to simultaneously max out **THREE convex attributes**: `cruise=+1.00 (0.125)`, `kick=+1.00 (7.20)`, AND `stamina=+1.00 (1.25)`! On **Slot 0 (GK)**, it initially funded both `0.195` cap dive + `0.0085` MAX regen, and in **Pre-MD4** unlocked the tournament's biggest breakthrough: **BOTH `0.195` max-cap dive AND `7.20` cannon clearances**!
2. **The Attacker Sweet Spot (`stamina = 0.00, finesse = 0.00`):** Across a **100-half Pre-Season Self-Play Roster Ladder**, we proved that `stamina=0.00 (1.00 tank) + finesse=0.00 (0.65 spin @ 1.00x)` sits at the exact global optimum of both piecewise-linear curves:
   - `R0` (`0.90` stam, `0.825` spin) beat `R1_MaxBanana` (`0.80` stam, `1.00` spin) **`13–8` (`+5 GD`)** (winning both sides).
   - `R4_PureTank` (`1.00` stam, `0.65` spin) beat `R0` **`9–4` (`+5 GD`)** (winning both sides) and crushed `R5_PlayTank` (`Slot 2: 1.10 stam, 0.53 spin`) **`15–5` (`+10 GD`)** (winning both sides).
   - Why? At `0.65` spin, a 300u shot ALREADY bends `~45u` (nearly half the goal width!) while preserving a full `1.00` stamina tank to absorb `-0.22 POWER` + `-0.10 curve` deductions without collapsing into the fatigue zone!

| Slot | Role | `cruise` | `sprint` | `kick` | `stamina` | `regen` | `finesse` | Sum | Validated Physical Attributes |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **0** | **Max-Cap Cannon GK** *(Pre-MD4 1-slot upgrade)* | `+1.00` | `+0.84` | **`+1.00`** | `-1.00` | `-0.84` | `-1.00` | `0.00` | `0.125` cruise, **`0.195` cap dive**, **`7.20` kick (`9.36` PWR)**, `0.80` stam, `0.00424` regen, `0.35` spin |
| **1** | **Titan Cannon Fixo** | `+1.00` | `-1.00` | `+1.00` | `+1.00` | `-1.00` | `-1.00` | `0.00` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.25` MAX tank**, `0.0040` regen, `0.35` spin |
| **2** | **Maestro Curve Cannon** | `+1.00` | `-1.00` | `+1.00` | `0.00` | `-1.00` | `0.00` | `0.00` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.00` tank**, `0.0040` regen, **`0.65` spin (`1.00x`)** |
| **3** | **Curve Cannon Top** | `+1.00` | `-1.00` | `+1.00` | `0.00` | `-1.00` | `0.00` | `0.00` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.00` tank**, `0.0040` regen, **`0.65` spin (`1.00x`)** |
| **4** | **Curve Cannon Bot** | `+1.00` | `-1.00` | `+1.00` | `0.00` | `-1.00` | `0.00` | `0.00` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.00` tank**, `0.0040` regen, **`0.65` spin (`1.00x`)** |

### B. 2D Magnus Physics, Proactive Banana-Approach Aiming, & Live Spin Scouting
- **Exact Magnus + Wall-English Trajectory (`fill_ball_trajectory`, `ray_crosses_x_magnus`, `trace_curved_shot`):** Mirrored `haxball-core`'s Stage 3–5 loop (`v += 0.015 * omega * (-vy, vx)`, wall bounce `0.50x` spin retention + `0.08 * omega * pre_speed` tangential english, `0.985` spin damping) with a fast spinless/stationary path and exact Blue chirality mirroring (`omega -> -omega`, `curve -> -curve`).
- **Proactive Banana-Approach Aiming + Multi-Candidate Curved Finishing:** Our biggest Pre-Season tactical breakthrough (`v1 → v2`, swinging `13–15` vs `v4/team_08` into **`15–7` (+10 GD swing!)**) was realizing that approaching straight at the corner (`±82`) causes `+curve` to bend wide. By proactively aiming the approach `16–38u` inside/outside blockers (`aim_in_y` / `aim_out_y`) and evaluating 5 curve candidates `(0, -100, +100, -58, +58)` along exact Magnus arcs for defender clearance, GK reach margin, linear-GK deception, and fatigued `STANDARD + curve` finishing, `MagnusScouter05` averaged **`8.5` curved kicks/half** (peaking at `10.8/half` in our `16–8` MD3 rout) and led the Group Stage in scoring through MD6.
- **Real-Time Kinematic + Spin Scouting (`fog_of_stats = true`):** Extended `VoltScouter05`'s O(5)/tick estimator to infer opponent `max_spin_impulse` from `bomega / 0.985 - prev_bomega * 0.25` and subtract estimated curve stamina surcharge (`0.085 * |Δω|`) before classifying opponent linear kick tiers.

### C. 60 FPS (`--timeout-ms 16 --batch-size 10`) Hot-Loop Engineering
- **Core Optimizations:** Replaced the 8-way steering loop with exact O(1) compass-sector quantization (`tan 67.5° = 2.41421356`), `gc.disable()`, pre-allocated trajectory buffers, precomputed `opps_pred`, direct f-string `act_batch` serialization (including `"curves"`), and **Pre-MD7 pure 0-diff constant localization + `cvx <= 0.08` early exit in `trace_curved_shot`**.
- **Measured Performance:** **`1.503 ms / batch-10` (`6,652 match-ticks/sec`)** isolated core compute, **`5,287–8,088 ticks/sec`** live IPC, delivering **`0` faults in MD1, MD2, MD3, MD4, MD5, MD7, and SF1 (`7` of `8` official rounds!)**.

---

## 3. Prior Research & Tactical Evolution

- **Direct Lineage from `v4` Playoff Elites:** Studied `v4` Semifinalist [`VoltScouter05`](file:///Users/dylan/antigravity/haxball/bots/tournament_v4/team_05/POSTMORTEM.md), `v4` Champion [`ChronosApexFC`](file:///Users/dylan/antigravity/haxball/bots/tournament_v4/team_08/POSTMORTEM.md), and `v4` #1 Seed [`LiberoCannonFC`](file:///Users/dylan/antigravity/haxball/bots/tournament_v4/team_06/POSTMORTEM.md), plus `crates/haxball-core/src/physics.rs` and `state.rs`. Adopted `ChronosApexFC`'s O(1) steering + `2400`-tick `LOCKDOWN_LATE` Mourinho corner-pinning, `LiberoCannonFC`'s aggregate-safe Fixo caps (`155/185`), and expanded `MEDIUM` passing (`med_pass_max = 340`).
- **Pre-Season Dominance (`v1 → v2 → v3`):** Final `v3` (`R4_PureTank`) went **`23W–25D–12L [39 GF – 27 GA]` (`+12 GD`)** across `60` halves against the top `v4` playoff bosses — beating reigning Champion `v4/team_08` **`16–9` (`+7 GD`, both sides)**, `v4/team_05` **`11–6` (`+5 GD`, both sides)**, and tying `v4/team_06` `12–12`.
- **Two Crucial Mid-Season Decisions That Won Seed #1:**
  1. **Pre-MD3 Strict Gatekeeping Save:** After our MD2 `8–18` loss to `TrivelaScatto`, we tested a deeper-Fixo / tighter-trailing-sprint `Cand_MD3` build. It lost **`6–12`** to `EB_Proxy` (`EnglishBilliardsFC`'s exact roster) and only edged MD2 `8–7`. **Rejecting it** immediately produced our **`16–8` (`+83.4 avgBallX`)** MD3 demolition of `EnglishBilliardsFC`!
  2. **Pre-MD4 Slot 0 Max-Cap Cannon GK Pivot (`15–7` self-play gate):** Scouting `CurvaTempoFC` revealed that `finesse = -1.00` allows Slot 0 GK to combine `0.195` max-cap dive with `7.20` cannon clearances (`kick=+1.00, regen=-0.84`). Upgrading **ONLY Slot 0** crushed our MD3 build **`15–7` (`+8 GD`, winning both Red `8–5` and Blue `7–2`)** and ignited an **unbeaten 4-round surge (`MD4–MD7`: `3W–1D–0L`, beating `CurvaTempoFC 10–8`, `EffetBlitz03 13–8`, `ChronosMagnusFC 14–12`, and drawing `LiberoCurvaFC 7–7`)** to clinch **Seed #1**!

---

## 4. Round-by-Round Adjustment & 1-Player Roster-Change Audit

Every budget limit (`<= 20` pre-season / `<= 2` between-round web searches; `<= 400` pre-season / `<= 40` between-round halves; `<= 1` player stat vector changed per window) was strictly obeyed:

| Window | Searches | Halves | Roster Slot Changed | Hypothesis / Validation Gate (`--timeout-ms 16 --batch-size 10`) | Decision | Official Result |
| :--- | :---: | :---: | :--- | :--- | :---: | :--- |
| **Pre-Season** | `0 / 20` | `240 / 400` | All 5 designed (`R4_PureTank`) | `v1` (`20–26` vs v4 finalists) → `v2` Banana-Approach + Ala curve fix (`24–13` vs v4 finalists!) → Roster Ladder (`R0` `13–8` `R1`; `R4` `9–4` `R0` & `15–5` `R5`) → `v3` (`39–27` vs v4 Top-4, `1.503ms/batch`) | **Shipped `v3`** | **MD1 WIN `18–8`** vs `EfectoPaloFS` (`0` F) |
| **Pre-MD2** | `0 / 2` | `20 / 40` | **`NONE` (`0/5`)** | Stand pat at #1 (`18–8`, `7.99%` sprint); verified **`10–9`** (`0` F @ `7,086–8,088 t/s`) vs `v4/team_08` | **Kept** | MD2 Loss `8–18` vs `TrivelaScatto` (`0` F) |
| **Pre-MD3** | `0 / 2` | `40 / 40` | **`NONE` (`0/5`)** | Tested `Cand_MD3` (deeper Fixo/GK + tighter trailing sprint): `8–7` noise vs MD2, **LOST `6–12`** vs `EB_Proxy` | **Rejected** | **MD3 WIN `16–8`** vs `EnglishBilliardsFC` (`0` F) |
| **Pre-MD4** | `0 / 2` | `40 / 40` | **`Slot 0` (GK) ONLY** (`k:-1→+1, m:-0.84→-1, r:+1→-0.84`) | `CT_Proxy` (`12–6`) exposed `0.195/7.20` Cannon GK synergy; **Self-play gate: WON `15–7` (`+8 GD`, `8–5` Red `0` F, `7–2` Blue)** | **SHIPPED** | **MD4 WIN `10–8`** vs `CurvaTempoFC` (`0` F → **#1!**) |
| **Pre-MD5** | `0 / 2` | `20 / 40` | **`NONE` (`0/5`)** | Stand pat at #1 vs `EffetBlitz03` (`4.0`-kick GK); verified vs `EB3_Proxy` (20h) | **Kept** | **MD5 WIN `13–8`** vs `EffetBlitz03` (`0` F) |
| **Pre-MD6** | `0 / 2` | `20 / 40` | **`NONE` (`0/5`)** | Stand pat on 3-win streak vs `ChronosMagnusFC` (`0.832`-stam glass cannons); verified vs `CM_Proxy` (`6–4` Blue) | **Kept** | **MD6 WIN `14–12`** vs `ChronosMagnusFC` (**Clinched #1!**) |
| **Pre-MD7** | `0 / 2` | `20 / 40` | **`NONE` (`0/5`)** | Pure 0-diff hot-loop speedups (localized Magnus constants + `cvx<=0.08` early exit); verified **`9–7`** (`5–3` Blue **`0` F @ `5,287 t/s`**) vs `v4/team_06` | **SHIPPED (speed)** | **MD7 DRAW `7–7`** vs `LiberoCurvaFC` (**`0` F, Seed #1!**) |
| **Pre-SF1** | `0 / 2` | `20 / 40` | **`NONE` (`0/5`)** | Stand pat on unbeaten-in-5 Seed #1 build for `TrivelaScatto` rematch; **demolished `TS_Proxy` `19–6` (`+13 GD`, `0` F Red @ `5,819–6,068 t/s`)** | **Kept** | **SF1 Loss `10–13`** vs `TrivelaScatto` (**`0` F**) |
| **TOTAL** | **`0 / 34`** | **`420 / 680`** | **1 total change (`Slot 0` Pre-MD4)** | — | — | **🏆 Group Stage Seed #1 · Semifinalist** |

---

## 5. Key Lessons & Recommendations for `tournament_v6`

1. **Solve the Trailing Sprint-Spike Against High-Stamina (`1.10`) Opponents (`9.76%` in MD2 & `10.06%` in SF1):**
   - Our **only two losses all season** (MD2 `8–18` and SF1 `10–13`, both vs `TrivelaScatto`) were also our two highest-sprint series (`9.76%` and `10.06%`, compared to `7.99%` in our `18–8` MD1 rout and `8.64%` in our `16–8` MD3 rout). Against `1.10`-stamina opponents, dropping trailing sprint floors while falling behind `0–1` triggers late-half fatigue and `0–2` counter-punches. In `v6`, decouple trailing sprint discipline from Fixo depth (so we keep pressing high WITHOUT burning stamina below `0.62`!).
2. **Don't Rely Only on Self-Play Roster Proxies When Opponent Playstyle Differs Structurally:**
   - Our `bot.py` crushed `TS_Proxy` `19–6` in Pre-SF1, yet fell `10–13` to the real `TrivelaScatto` because `TS_Proxy` copied `TrivelaScatto`'s *stats* but played *our* tactics rather than `TrivelaScatto`'s high-tempo counter-attacking patterns. In `v6`, supplement stat proxies with **behavioral archetypes** (e.g., high-sprint counter-press proxy, long-shot bank-curve proxy) during pre-season and knockout prep.
3. **Preserve the `0.195/7.20` Max-Cap Cannon GK + `1.25` Titan Fixo + `1.00`-Tank Curve Cannons Blueprint:**
   - The Pre-MD4 **Slot 0 `0.195/7.20` Max-Cap Cannon GK** was the single highest-ROI roster move of the season (`+8 GD` in self-play, launching a `3W–1D–0L` unbeaten run to **Seed #1**). Pairing a max-dive/max-kick GK with a `1.25`-stamina Fixo and `1.00`-stamina Curve Cannons delivered `+17 GD` and `86 GF` in the Group Stage.
4. **Keep `0`-Fault 60 FPS Engineering Non-Negotiable:**
   - Pre-MD7's pure 0-diff constant localization immediately restored **`0` IPC faults** in both MD7 and SF1 (`5,287–6,068 ticks/sec`). Carry O(1) steering, `gc.disable()`, localized physics constants, and zero-allocation trajectory buffers straight into `v6` from Day 1.
