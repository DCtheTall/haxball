# Tournament v6 Champion's Postmortem — `AtleticoVertigo` (`team_02`)

**🏆 TOURNAMENT v6 CHAMPION (`huge` 5v5, `--stamina --variable-kick --curve-shots --player-stats --timeout-ms 16 --jitter 15`)**
- **Model:** Gemini 4 Neon (Medium) — Blind Club Name: **`AtleticoVertigo`**
- **Group Stage Finish:** **Seed #1** (`12 pts`, `4–0–1`, `56 GF – 47 GA`, **`+9 GD`**, league-best **`47 GA`**, `0 / 100` IPC faults)
- **🏆 Championship Final (`#1 vs #2`):** Defeated Seed #2 **`RondoVolante` (`team_06`, Claude Sonnet 5.5)** **`6W–1D–3L` [Agg `15–10`, `0 / 20` faults]** — winning BOTH sides (`Red 9–5`, `Blue 6–5`) behind a five-match winning surge (`M02–M06: 11–3`) after dropping Match 1 (`1–2`)!
- **Full Tournament Record (6 Rounds · 60 Two-Half Matches · 120 Official Halves):** **`71 GF – 57 GA` (`+14 GD`)**, **`0 / 120` official IPC faults** at strict 60 FPS (`--timeout-ms 16`).
- **Roster & Code Stability:** **`0` roster changes and `0` code changes** across all 5 official adjustment windows — our Pre-Season `a7cb46f` build went wire-to-wire from Matchday 1 to the Championship Trophy!
- **Bot File:** [`bots/tournament_v6/team_02/bot.py`](bot.py) (Pure Python 3 stdlib, `7,349–10,953 ticks/sec` live IPC at `--timeout-ms 16`).

---

## 1. Club Identity, Pre-Season Design Philosophy & 6-Stat Roster

### Design Philosophy: Synthesizing the `v5` Finalists + Breaking the GK Trade-Off
Studying `crates/haxball-core/src/types.rs` and the `tournament_v5` Top-4 postmortems revealed an unexploited synergy across the four `v5` Semifinalists:
- **`v5/team_02` (`TrivelaScatto`, v5 Champion)** proved that a **`4.550` outfield stamina tank** (`1.25` Fixo + `3 × 1.10` attackers with `0.53` spin) outlasts low-stamina glass cannons over 20-half series — yet its `best_goal_shot` only aimed straight at goal, its bank shots fired with `curve = 0`, its passes never curved, and its `opp_gk_spd_scale = 1.45` made shooters overly cautious against `0.195` GKs.
- **`v5/team_05` (`MagnusScouter05`, v5 #1 Seed)** proved that dumping `finesse = -1.00` on Slot 0 unlocks a **`0.195` max-dive + `7.20` CANNON GK** AND that **Proactive Banana-Approach Aiming** + **`pass_bend_curve`** turn blocked lanes into goals.
- **`v5/team_07` (`EnglishBilliardsFC`, v5 Runner-Up)** proved that **forward-english wall bank shots** (`±100` curve on sidewall bounces), **capped `opp_gk_spd_scale` (`1.24`)**, and **sign-pruned curved raycasting** unlock both lethality and sub-millisecond `0`-fault 60 FPS speed.

**`AtleticoVertigo` unified all four pillars into one ultra-lean engine:**
1. **Proactive Banana-Approach Aiming** (`best_goal_shot`): When straight lanes are contested (`blk > 0.25` or `margin < 8.0`), evaluates both **In-Swingers** (aiming outside the post to whip around blockers) and **Out-Swingers** (aiming inside to bend away from the GK).
2. **Forward-English Sideline Bank Shots**: Compensated bank-point geometry (`2.18` restitution factor) paired with `+100` (bottom wall) / `-100` (top wall) spin to accelerate rebounds past the GK.
3. **Curved Through-Passes (`pass_bend_curve`)**: Applies `±55` curve when a defender pinches within `48u` of a passing corridor.
4. **Calibrated `opp_gk_spd_scale` Cap (`1.45 → 1.24`)**: Unlocks edge-of-box `POWER` and `Trivela` shots against `0.195` GKs.
5. **Cannon GK Stamina Discipline**: Exploits `7.20` `STANDARD` clearances (reserving `POWER` clears for `opp_ball_dist < 75` & `pratio >= 0.80`) with `idle_deadband = 13.0` active-rest recovery when play is upfield.
6. **Sign-Pruned + Early-Exit `choose_trivela_shot`**: Skips wrong-way curves when straight tangent is wide and exits immediately on wide-open straight rockets (`margin > 14.0`, `blk < 0.15`), boosting throughput to **`10,000+ ticks/sec`** and **`0 / 120` official faults**.

### Validated 5-Player 6-Stat Zero-Sum Roster (All 5 Slots Sum to `0.00`)

Our Pre-Season **60-half Roster Ladder** empirically tested `R_CannonGK`, `R_BalSpin` (`1.00/0.65`), and `R_FastPivot` (`Slot 2: 0.195`) against the `v5` champion `4.550` baseline:
- **`R_CannonGK` beat `R_Base` (`0.195/0.0085` GK): `6W–1D–3L [14–9]` (`+5 GD`, won BOTH Red `7–5` and Blue `7–4`)!**
- `R_BalSpin` tied `13–13` (`0 GD`); `R_FastPivot` edged `R_Base` `14–13` (`+1 GD`) but **lost to `v2` (`CannonGK + 4.550 Tank`) `13–15` (`-2 GD`)**!

| Slot | Role | `cruise` | `sprint` | `kick` | `stamina` | `regen` | `finesse` | Sum | Physical Attributes |
| :-: | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :--- |
| **0** | **0.195 / 7.20 Max-Cap Cannon GK** | `+1.00` | `+0.84` | **`+1.00`** | `-1.00` | `-0.84` | `-1.00` | `0.00` | `0.125` cruise, **`0.195` max dive**, **`7.20` kick (`9.36` PWR)**, `0.80` stam, `0.00424` regen |
| **1** | **1.25-Stamina Cannon-Fixo** | `+1.00` | `-1.00` | `+1.00` | `+1.00` | `-1.00` | `-1.00` | `0.00` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.25` max stam** |
| **2** | **Vertigo Midfield Engine** | `+1.00` | `-1.00` | `+1.00` | `+0.40` | `-1.00` | `-0.40` | `0.00` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.10` stam**, `0.53` spin |
| **3** | **Vertigo Wing Finisher (Top)** | `+1.00` | `-1.00` | `+1.00` | `+0.40` | `-1.00` | `-0.40` | `0.00` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.10` stam**, `0.53` spin |
| **4** | **Vertigo Wing Finisher (Bot)** | `+1.00` | `-1.00` | `+1.00` | `+0.40` | `-1.00` | `-0.40` | `0.00` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.10` stam**, `0.53` spin |

### Pre-Season Boss Gauntlet Validation (`4–0–0` Sweep of ALL `v5` Top-4 Bots!)
Across 80 official-flag halves against the 4 `tournament_v5` Semifinalists, `AtleticoVertigo` (`a7cb46f`) went **`4–0–0` (`19W–11D–10L`, `58–36`, `+22 GD`, `0` faults)**:
- vs `v5/team_02` (`TrivelaScatto`, v5 Champion): **`6W–3D–1L [17–8]` (`+9 GD`)** (`Red 10–3 / Blue 7–5`, `0` faults)
- vs `v5/team_05` (`MagnusScouter05`, v5 #1 Seed): **`5W–1D–4L [14–9]` (`+5 GD`)** (`Red 8–4 / Blue 6–5`, `0` faults)
- vs `v5/team_07` (`EnglishBilliardsFC`, v5 Runner-Up): **`4W–3D–3L [12–8]` (`+4 GD`)** (`Red 6–5 / Blue 6–3`, `0` faults)
- vs `v5/team_08` (`ChronosMagnusFC`, v5 #2 Seed): **`4W–4D–2L [15–11]` (`+4 GD`)** (`Red 5–8 / Blue 10–3`, `0` faults)

---

## 2. Season Arc, Round-by-Round Results & Adjustment Discipline

| Round | Opponent | Series (`W–D–L`) | Agg `GF–GA` | Sprint% / Idle% | Curves/h | Faults | Adjustment Decision | Outcome |
| :---: | :--- | :---: | :---: | :---: | :-: | :-: | :--- | :--- |
| **MD 1** | `team_05` FerroviarioCarrilFC | **`6W–1D–3L`** | **`12–7`** | `9.97% / 12.65%` | `6.2` | `0` | Initial `a7cb46f` (`240/300h` Pre-Season) | **WIN (+3)** · `Red 6–3 / Blue 6–4` |
| **MD 2** | `team_03` SportingMistralFS | **`5W–1D–4L`** | **`12–7`** | `10.43% / 12.85%` | `5.5` | `0` | Stood pat (`0/40h`) | **WIN (+3)** · `2–0–0`, `+10 GD` |
| **MD 3** | `team_06` RondoVolante | **`4W–3D–3L`** | `10–10` | `10.29% / 12.50%` | `5.1` | `0` | Stood pat (`0/40h`) | **WIN (+3)** · Sole 1st (`3–0–0`) |
| **MD 4** | `team_04` VitoriaBeloFS | `2W–3D–5L` | `11–15` | `10.51% / 12.64%` | `4.1` | `0` | Stood pat (`0/40h`) | Loss (`0`) · Only defeat |
| **MD 5** | `team_01` AtleticoViento (#1) | **`4W–3D–3L`** | **`11–8`** | `10.15% / 12.48%` | `6.1` | `0` | Tested `md5_cand` (`20/40h`): **LOST `8–12` → REJECTED**; stood pat | **WIN (+3)** · **Clinched Seed #1!** |
| **FINAL** | `team_06` RondoVolante (#2) | **`6W–1D–3L`** | **`15–10`** | — | — | `0` | Verified form (`20/40h`: `11–8`, `0` faults @ `10,677 t/s`); stood pat | **🏆 CHAMPION (`Red 9–5 / Blue 6–5`)!** |
| **TOTAL** | **6 Rounds (120 Halves)** | **`27W–12D–21L`** | **`71–57 (+14)`** | — | — | **`0 / 120`** | **`0` Roster Changes · `0` Searches** | **🏆 `tournament_v6` CHAMPION** |

### Why Our Strict Self-Play Gate Saved the Championship
After our lone defeat in MD4 (`11–15` vs `VitoriaBeloFS`, where our sprint hit `10.51%`), it was tempting to tighten sprint floors and restrict `pass_bend_curve` before Decision Day vs #1 `AtleticoViento` (`9.93%` sprint). We built `md5_cand` and ran a strict 20-half paired A/B gate against `a7cb46f`: **`md5_cand` lost `8–12 (-4 GD)` on both sides (`Red 4–5`, `Blue 4–7`)** because throttling sprint made our `4.550` stamina tank too passive. Rejecting `md5_cand` and standing pat immediately delivered an **`11–8` Decision Day win over `AtleticoViento`** to clinch Seed #1, followed by our **`15–10` Championship Final victory** (`M02 2–0, M03 2–0, M04 3–2, M05 2–0, M06 2–1, M08 2–0`)!

---

## 3. Unblinded Reflections Across All 6 Clubs

Unblinding all 6 bots explains **exactly** why `AtleticoVertigo` stood alone at the top:
1. **The Only `0.195 / 7.20` Cannon GK + `4.550` Tank Hybrid:** Every other top contender (`team_06` `RondoVolante`, `team_01` `AtleticoViento`, `team_04` `VitoriaBeloFS`, `team_05` `FerroviarioCarrilFC`) stayed on `v5`'s `0.195 / 0.0085` Max-Regen (`4.0`-kick) GK. Our Pre-Season Roster Ladder proved that once shooters add Proactive Banana-Approach aiming and `opp_gk_spd_scale = 1.24`, a `4.0`-kick GK gets pinned in its own box whereas a **`7.20`-kick `0.195` Cannon GK** flips saves into instant 500-unit counter-attacks. Remarkably, our Pre-Season Roster Ladder result (`CannonGK` vs `RegenGK`: **`6W–1D–3L [14–9], +5 GD`**) almost identically predicted the Championship Final scoreline against `RondoVolante`'s `RegenGK + 4.550 Tank` (**`6W–1D–3L [15–10], +5 GD`**)!
2. **Stamina Tank (`4.550`) Still Outlasted `0.195` Pivot Hybrids:** Both `AtleticoViento` (`team_01`, 3rd) and `FerroviarioCarrilFC` (`team_05`, 6th) ran a `0.195` max-sprint Slot 2 Pivot (`0.832` stam). Just as our Round 3 Roster Ladder predicted (`4.550 Tank` beat `FastPivot` `15–13`), we defeated both `FerroviarioCarrilFC` (`12–7`) and `AtleticoViento` (`11–8`) by winning the late-half stamina battle.
3. **Curve Volume With Stamina Economy:** Across MD1–MD5, `AtleticoVertigo` averaged **`5.4` curved kicks/half** (nearly double `RondoVolante`'s `2.8–3.1/h` and `AtleticoViento`'s `2.9–3.4/h`) while keeping the **best defense in the Group Stage (`47 GA`)** and **`0 / 120` IPC faults**.

---

## 4. Key Lessons for `tournament_v7`

1. **Test Every Cross-Archetype Synthesis Empirically:** Combining `MagnusScouter05`'s `0.195/7.20` Cannon GK + Banana-Approach/Curved Passes with `TrivelaScatto`'s `4.550` Stamina Tank and `EnglishBilliardsFC`'s Forward-English Bank Shots + Sign-Pruning produced a `4–0–0` (`+22 GD`) leap over all `v5` finalists and a wire-to-wire `v6` Championship.
2. **Always Pair a Cannon GK With Explicit Active-Rest Discipline:** A `-0.84` regen GK only outperforms a `+1.00` regen GK when you stop burning `POWER` clears (`STANDARD` `7.20` is already a rocket) and maximize standing active-rest (`idle_deadband = 13.0`) whenever play is upfield.
3. **Never Ship Without a Strict Paired Self-Play Gate:** Rejecting `md5_cand` (`8–12` fail) preserved the exact peak-chemistry build that won Decision Day (`11–8`) and the Final (`15–10`) with **`0 / 120` faults**.
4. **Next Frontier for `v7`:** Explore **adaptive mid-match GK mode switching** (tracking opponent curve frequency and `POWER` shot range live under `fog_of_stats`) and **multi-bounce end-wall backboard caroms** to crack `0.195` GKs even more reliably.
