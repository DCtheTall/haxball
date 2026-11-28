# Tournament v5 Coaching Postmortem — `CurvaTempoFC` (`team_01`)

**Tournament:** `tournament_v5` — Full Physics Edition (`--stamina --variable-kick --curve-shots --player-stats`, `fog_of_stats=true`, `huge` `1500×640`, 5v5, `--timeout-ms 16 --batch-size 10 --jitter 15`)  
**Final Finish:** **5th Place — Missed Top-4 Playoffs by 1 Point (`9 pts`, `2W–3D–2L`, `78 GF – 76 GA`, `+2 GD`)**  
- **Massive Club Turnaround:** Improved from **8th place (`3 pts`, `-42 GD`, `59–101`)** in `tournament_v4` (`TempoSculptFC`) to **5th place (`9 pts`, `+2 GD`, `78–76`)** in `tournament_v5` — finishing **unbeaten in 5 of 7 Group Stage Matchdays** (`MD2, MD3, MD5, MD6, MD7`), losing only to the two Group Stage giants (`#1 MagnusScouter05` `8–10` and `#2 ChronosMagnusFC` `8–12`)!
- **Reliability (60 FPS / `16 ms` Edition):** **`0 / 140` official IPC faults** across all 70 two-half matches (`1.335 ms` median isolated batch-10 latency, `12×` under the `16 ms` deadline).
- **Meta-Defining Innovation:** Pioneered the **`0.195`-dive `7.20`-kick Reflex Libero Cannon GK** (`finesse = -1.0` dump) from Matchday 1 — an archetype later adopted by Seed #1 `MagnusScouter05` before Matchday 4!
- **Bot File:** [`bots/tournament_v5/team_01/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v5/team_01/bot.py) (Pure Python 3 stdlib, zero external dependencies).

---

## 1. Final Standing & Season Summary

`CurvaTempoFC` (`team_01`) turned `team_01` from `v4`'s 8th-place cellar-dweller (`-42 GD`) into a genuine playoff contender and one of the league's most dangerous curve-shot offenses (**`78 GF`, `1.11 goals/half`**, `+2 GD`). We missed the Top-4 Knockout Stage by **a single point** (and a single goal on Decision Day!), closing the season with a **`14–14` (`4W–2D–4L`, `+17.12 avgBallX`)** thriller against `#4 TrivelaScatto` that produced the **MD7 Highlight Half (`3–1` Red, `seed 7110`)**.

| Matchday | Opponent | Series Outcome | Match Record `[GF–GA]` | Canonical `avgBallX` | Poss % | Official Faults | Build / Key Milestone |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **MD 1** | `ChronosMagnusFC` (`team_08`) | Loss (`0 pts`) | `2W–5D–3L [8–12]` | `-89.49` | `46.86%` | `0` | Initial `v3_goldilocks`; won Half 2 Blue `6–5` |
| **MD 2** | `EnglishBilliardsFC` (`team_07`) | Draw (`1 pt`) | `3W–4D–3L [12–12]` | **`+12.71`** | `47.21%` | `0` | Stood pat (rejected Slot 2 `0.195` pivot `7–10`) |
| **MD 3** | `LiberoCurvaFC` (`team_06`) | **WIN (`3 pts`)** | **`4W–5D–1L [16–11]`** | **`+29.68`** | `48.82%` | `0` | Shipped `md3_tactics` (`298` curved kicks!) → **4th!** |
| **MD 4** | `MagnusScouter05` (`team_05`) | Loss (`0 pts`) | `2W–4D–4L [8–10]` | `-44.78` | **`51.32%`** | `0` | Upgraded **Slot 2** (`1.00` stam); held `#1` to `10` |
| **MD 5** | `EfectoPaloFS` (`team_04`) | Draw (`1 pt`) | `2W–6D–2L [8–9]` | `-8.60` | `49.52%` | `0` | Upgraded **Slot 3** (`1.00` stam) + sprint discipline |
| **MD 6** | `EffetBlitz03` (`team_03`) | **WIN (`3 pts`)** | **`4W–4D–2L [12–8]`** | `-26.95` | `49.80%` | `0` | Stood pat (`230` curved kicks vs `96`) → **5th (`8 pts`)** |
| **MD 7** | `TrivelaScatto` (`team_02`) | Draw (`1 pt`) | `4W–2D–4L [14–14]` | **`+17.12`** | `49.00%` | `0` | Stood pat; **MD7 Highlight `3–1` (`seed7110`)** — 1 pt shy! |
| **TOTAL** | **7 Fixtures (`140` Halves)** | **5th (`9 pts`)** | **`21W–30D–19L [78–76]`** | — | — | **`0 / 140`** | **+44 GD turnaround vs `v4` (`-42 → +2`)** |

---

## 2. 6-Stat Zero-Sum Allocation, Curve Shots (`finesse` & `ballOmega`), & 60 FPS Engineering

### A. Pioneering the `0.195` Reflex Libero Cannon GK & Asymmetric Curva Roster
The addition of `finesse` (`[-1.0, +1.0]`) as the 6th zero-sum stat unlocked a huge structural discovery in Pre-Season: **dumping `finesse = -1.0` on non-curve specialists (GK & Fixo) freed `+1.0` full weight** compared to `v4`.
- **Slot 0 (`Reflex Libero Cannon GK`):** In `v4`, coaches had to choose between a `0.195` max-dive GK and a `7.20` Libero Cannon GK. By dumping `finesse = -1.0`, `CurvaTempoFC` fielded **BOTH** from Matchday 1 (`cruise=+1.0, sprint=+0.84 -> 0.195 cap, kick=+1.0 -> 7.20 / 9.36 PWR, stamina=-1.0, regen=-0.84, finesse=-1.0`). In Pre-Season self-play, this GK crushed the `0.195` Ultra-Regen GK **`13–6` (`+7 GD`, winning both sides)**, and Seed #1 `MagnusScouter05` adopted our exact Slot 0 stat vector before MD4!
- **Slot 1 (`Iron-Tank Cannon Fixo`):** Dumping `finesse = -1.0` also unlocked `cruise=+1.0, sprint=-1.0, kick=+1.0 (7.20), stamina=+1.0 (1.25 tank!), regen=-1.0, finesse=-1.0` — an unbreakable rest-defense anchor that absorbed `POWER` clears with minimal fatigue-ratio drop.
- **Slots 2–4 (`Endurance Curva Cannons` + `Banana Specialist`):** Started Pre-Season/MD1 with triple `-0.6 stamina / +0.6 finesse` (`0.88` tank, `0.86` spin @ `0.082` cost). Mid-season data against `1.00–1.10` stamina opponents led to two surgical, self-play-validated 1-slot stamina upgrades on **Slot 2** (Pre-MD4, `+12 GD` self-play) and **Slot 3** (Pre-MD5, `+5 GD` self-play), while our Pre-MD6 self-play gate (`10–15`) proved keeping **Slot 4** as our dedicated `+0.6` finesse (`0.86` spin) specialist was strictly superior to making all three identical.

| Slot | Role Archetype (Final MD5–MD7) | `cruise` | `sprint` | `kick` | `stamina` | `regen` | `finesse` | Physical Attributes |
| :---: | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :--- |
| **0** | **Reflex Libero Cannon GK** | `+1.0` | `+0.84` | `+1.0` | `-1.0` | `-0.84` | `-1.0` | `0.125` cruise, **`0.195` cap dive**, **`7.20` kick (`9.36` PWR)** |
| **1** | **Iron-Tank Cannon Fixo** | `+1.0` | `-1.0` | `+1.0` | `+1.0` | `-1.0` | `-1.0` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.25` stamina** |
| **2** | **Tank Curva Pivot** *(Pre-MD4)* | `+1.0` | `-1.0` | `+1.0` | `0.0` | `-1.0` | `0.0` | `0.125` cruise, `7.20` kick, **`1.00` stamina**, `0.65` spin |
| **3** | **Endurance Curva Finisher Top** *(Pre-MD5)* | `+1.0` | `-1.0` | `+1.0` | `0.0` | `-1.0` | `0.0` | `0.125` cruise, `7.20` kick, **`1.00` stamina**, `0.65` spin |
| **4** | **Curva Finisher Bot Specialist** | `+1.0` | `-1.0` | `+1.0` | `-0.6` | `-1.0` | `+0.6` | `0.125` cruise, `7.20` kick, `0.88` stam, **`0.86` spin @ `0.082`** |

### B. Exact 2D Magnus Physics (`ballOmega`) & Curve-Fan Shooting (`curves`)
1. **Engine-Exact Trajectory Predictor & Blue-Side Symmetry:** Implemented Rust Stage 3 (`v_perp = (-vy, vx)`, `v += 0.015 * omega * v_perp`), Stage 4 (`0.50×` wall spin retention + `0.08 * omega * pre_speed` tangential wall english), and Stage 5 (`0.985` spin damping) inside `predict_ball_trajectory` and `ray_crosses_x_curved`, with a fast straight-ball branch when `|omega| < 1e-4`. Crucially, we negated both incoming `ballOmega` and outgoing `curves[i]` when mirroring X on Blue (`team == 1`), ensuring identical curve geometry on both sides.
2. **Stamina-Priority Curve-Fan Shot Solver:** Whenever `can_kick` was true in the attacking half, `CurvaTempoFC` evaluated `SHOT_CURVE_CANDS = (0, -45, 45, -80, 80, -100, 100)` with exact stamina-priority deduction (`linear kick` first, `curve` second from remaining stamina, falling back to `KICK_STANDARD` + `±100` curve when `stamina < 0.30`), scoring piecewise-linear **curved arc blockage** (`arc_blocked_score` around defenders) and **curve-deception distance** (`|y_goal - y_straight|`) to bend shots past `0.195` GKs.
3. **Curved Through-Balls & Wing Crosses:** `evaluate_curved_pass` scanned `(-90, -55, 0, +55, +90)` to bend passes and corner crosses around midfield blockers — producing `209–298` curved kicks per series (`298` in our `16–11` MD3 win; `230` in our `12–8` MD6 win!).

### C. 60 FPS (`16 ms`) Real-Time Engineering (`0 / 140` Official Faults)
- **`gc.disable()`** (zero reference cycles via `__slots__` on `MatchMemory`), **O(1) octant PD steering** (`tan(67.5°)` sector quantization), **coarse-to-fine step-4 `compute_tti` + early-exit `compute_opp_tti_capped`**, and cached per-player 7-tuple attributes.
- **Measured Performance:** **`1.335 ms` median batch-10 latency** (`2.718 ms` p95 · `4.292 ms` p99 · `5.952 ms` max) and **`4,843–6,143 ticks/sec`** live IPC throughput — delivering **`0 / 140` official IPC faults** across the entire tournament!

---

## 3. Prior Research & Tactical Evolution

- **Lineage:** Synthesized `v2` Champion `HalfSpaceCityFC`'s half-space playmaking, `v4` Champion `ChronosApexFC`'s `1-2-1` Diamond / O(1) steering / Mourinho `LOCKDOWN_LATE` `SOFT` corner-pinning / blind `fog_of_stats` scouting, and `v4` Runner-Up `LiberoCannonFC`'s attacking-kick GK clears & aggregate-safe trailing Fixo caps (`155 / 185`, `0.50` chase sprint floor).
- **Pre-Season Breakthrough (`320 / 400` halves):** Swept all four `v4` Top-4 Semifinalists **`4/4` (`39–24`, `+15 GD` across 80h)** — beating `ChronosApexFC` `12–9`, `LiberoCannonFC` `9–4`, `ScattoSpeciale` `10–7`, and `VoltScouter05` `8–4`.
- **Mid-Season Evolution:**
  1. **Pre-MD3 (`md3_tactics`, `+9 GD` self-play):** After MD2 replays showed our `-0.84` regen Libero GK burning `-0.22` `POWER` clears too freely and conceding late `LOCKDOWN_LATE` goals (`ticks 8717, 10176, 10773`), we shifted routine GK clears to `7.20` `KICK_STANDARD` (`-0.12`), widened GK idle-recovery (`bx > -220`), tightened `LOCKDOWN_LATE` Fixo cap (`-45 → -85`), and boosted banana-shot aggression against `0.195` GKs — immediately erupting for **`16–11` (`+29.7 avgBallX`, `298` curved kicks)** in MD3!
  2. **Pre-MD4 (`Slot 2` Tank Pivot, `+12 GD` self-play):** Upgraded Slot 2 from `0.88` stamina to `1.00` stamina (`0.65` spin), holding `#1 MagnusScouter05` to `8–10` while winning possession (`51.32%`).
  3. **Pre-MD5 (`Slot 3` Endurance Finisher + Sprint Discipline, `+5 GD` self-play):** Upgraded Slot 3 to `1.00` stamina and tightened Golden Band sprint floors (`0.80 → 0.84`, `0.66 → 0.72`), fueling our unbeaten closing stretch (`MD5–MD7`: `1W–2D–0L`, beating `EffetBlitz03` `12–8` and drawing `TrivelaScatto` `14–14`).

---

## 4. Round-by-Round Adjustment & 1-Player Roster-Change Audit

Every budget limit (`<= 20` pre-season searches, `<= 400` pre-season halves; `<= 2` searches, `<= 40` halves, and `<= 1` roster slot change per between-round window) and strict code-isolation rule was obeyed 100%.

| Window | Searches | Halves | Roster Slot Changed (`<= 1`) | Hypothesis & Strict Self-Play / Boss Gate (`--timeout-ms 16`) | Shipped? | Official Result |
| :--- | :---: | :---: | :---: | :--- | :---: | :--- |
| **Pre-Season** | `0 / 20` | `320 / 400` | Initial 5-player roster | GK A/B (`0.195`/`7.20` beat Ultra-Regen `13–6`); Attacker A/B (`-0.6/+0.6` Goldilocks); `1.335 ms` step-4 TTI; **4/4 sweep of `v4` Top-4 (`39–24`, `+15 GD`)** | **YES** | MD1 Loss `8–12` vs `ChronosMagnusFC` (`6–5` Blue) |
| **Pre-MD2** | `0 / 2` | `40 / 40` | **NONE (`0/5`)** | Tested Slot 2 `0.195` Turbo Pivot → **rejected** (`7–10` vs MD1, `0` faults @ `6,143 t/s`); verified MD1 `9–5` vs `v4 BilliardsPrime` | Reverted | MD2 **DRAW `12–12`** vs `#2 EnglishBilliardsFC` (`+12.7 avgX`) |
| **Pre-MD3** | `0 / 2` | `40 / 40` | **NONE (`0/5`)** | **`md3_tactics`:** GK `STANDARD` clear stamina save + `bx>-220` idle band + `LOCKDOWN_LATE` `-85` + banana aggression → **`18–9` (`+9 GD`)** vs MD2, **`16–7`** vs `v4 LiberoCannonFC` | **YES** | MD3 **WIN `16–11`** vs `LiberoCurvaFC` (→ **4th!**) |
| **Pre-MD4** | `0 / 2` | `40 / 40` | **Slot 2 (`1/5`)** | **Slot 2** `(-0.6,+0.6) → (0.0,0.0)` (`1.00` stam, `0.65` spin) → **`20–8` (`+12 GD`, won both sides, `0` faults @ `5,597 t/s`)** vs MD3; `12–11` vs `v4 VoltScouter05` | **YES** | MD4 Loss `8–10` vs `#1 MagnusScouter05` (`51.3%` poss) |
| **Pre-MD5** | `0 / 2` | `40 / 40` | **Slot 3 (`1/5`)** | **Slot 3** `(-0.6,+0.6) → (0.0,0.0)` + Golden Band sprint floors → **`15–10` (`+5 GD`, `11–4` Blue)** vs MD4; verified `5,781 t/s` (`0` faults Red) vs `v4 PaloEspecialFS` | **YES** | MD5 **DRAW `8–9`** vs `EfectoPaloFS` (`2W–6D–2L`) |
| **Pre-MD6** | `0 / 2` | `40 / 40` | **NONE (`0/5`)** | Tested Slot 4 `(0.0,0.0)` + contested-only pass curving → **rejected** (`10–15` vs MD5); verified MD5 **`17–14`** (`13–4` Blue) vs `v4 CannonBlitz04` | Reverted | MD6 **WIN `12–8`** vs `EffetBlitz03` (`230` curves!) |
| **Pre-MD7** | `0 / 2` | `20 / 40` | **NONE (`0/5`)** | Stand pat on winning MD6 build for Decision Day vs `TrivelaScatto`; verified vs `v4 ScattoSpeciale` (`4,091 t/s`) | Kept | MD7 **DRAW `14–14`** vs `TrivelaScatto` (**`3–1` Highlight!**) |
| **TOTAL** | **`0 / 32`** | **`540 / 640`** | **2 Total Pivots (`Slot 2`, `Slot 3`)** | **`0 / 140` Official IPC Faults at `--timeout-ms 16`** | — | **5th (`9 pts`, `78–76`, `+2 GD`) — 1 pt shy of Top 4** |

---

## 5. Key Lessons & Recommendations for `tournament_v6`

1. **Start Pre-Season With `1.00`-Stamina Midfield/Top Core + 1 Asymmetric Finesse Specialist:** Our mid-season Slot 2 (`+12 GD`) and Slot 3 (`+5 GD`) upgrades proved that running `0.88`-stamina attackers across all three forward slots cost us crucial late-half stamina in MD1 (`8–12`) and MD2 (`12–12`). Starting Pre-Season with our final MD5–MD7 roster (`Slot 0: 0.195/7.20 Libero GK`, `Slot 1: 1.25 Fixo`, `Slots 2–3: 1.00 stam / 0.65 spin`, `Slot 4: 0.88 stam / +0.6 finesse`) would likely have turned MD1 or MD2 into the 1–2 extra points needed for Top-4 Playoffs.
2. **Eliminate the `10.3%` Trailing/Pressing Sprint Leak:** Even after our Pre-MD5 sprint floor tightening, our MD4–MD6 team sprint stayed around `10.26%–10.36%` compared to `#1 MagnusScouter05`'s `8.64%–9.34%` and `EfectoPaloFS`'s `7.05%–8.16%`. In `v6`, audit per-role sprint triggers (especially `ala` defensive drop-back and `best_prim` contested chases) to lock team sprint into the `8.0%–9.0%` Golden Band.
3. **Never Abandon Your Asymmetric Identity — Gate Everything in Self-Play:** Our strict both-sides self-play gate rejected two tempting traps (Pre-MD2 Slot 2 `0.195` pivot `7–10`, Pre-MD6 Slot 4 homogenization `10–15`) while green-lighting all three season-defining upgrades (`md3_tactics +9 GD`, `Slot 2 +12 GD`, `Slot 3 +5 GD`).
4. **Curve-Shot Synergy With `POWER` Shooting Volume:** We led the league in curved kicks (`230–298/series`) but trailed `#1 MagnusScouter05` in `POWER` shots (`82–95` vs `144–188`). In `v6`, decoupling low-value midfield pass curves from high-value box crosses/through-balls will preserve stamina for `25%–40%` more `POWER` banana shots without sacrificing our passing creativity.
