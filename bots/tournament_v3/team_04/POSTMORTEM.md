# Tournament v3 Coaching Postmortem — `SegundoPaloFS` (`team_04`)

**Tournament:** `tournament_v3` (Stamina & 4-Tier Variable Kick Power Edition) — 8-Team 5v5 HaxBall Heuristic Championship (`huge` `1500x640`, 2 × 3-minute halves per match, `--score-limit 0 --jitter 15 --stamina-kick`)  
**Final Finish:** **Tournament v3 Runner-Up & Group Stage Seed #1 Champion**  
- **Group Stage:** **#1 Seed** — **`18 pts` (`6W–0D–1L`)**, **`26 GF – 10 GA` (`+16 GD`, #1 in Points, #1 in Defense, #1 in Goal Difference)**  
- **Semifinal 1:** Defeated `Gegenblitz 03` (`team_03`, #4) **`3W–7D–0L [Agg 3–0]`** (**20/20 clean sheets**; `7–0` combined across 40 halves in MD2 + SF1!)  
- **Championship Final:** Lost to `RealChronosFC` (`team_08`, #3) **`1W–5D–4L [Agg 2–5]`**  
- **Overall Official Record:** **`7–0–2` in series (`23W–59D–8L` in full 2-half matches, `31 GF – 15 GA`, `+16 GD`, `0.083 GA/half`, 165/180 clean-sheet halves = `91.7%`)**  
- **Reliability:** **`0` IPC faults across all `180` official tournament halves** (and `0` faults across all `580` pre-season + between-round evaluation halves)  
- **Bot File:** [`bots/tournament_v3/team_04/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v3/team_04/bot.py)

---

## 1. Executive Summary & Campaign Telemetry

`SegundoPaloFS` evolved `tournament_v2`'s `IberiaPaloFS` (Seed #6, `7 pts`) into a **Seed #1 Group Stage juggernaut and Championship Finalist** by mastering the `--stamina-kick` economy: active-rest "parking" (`+0.0055/tick`), `MEDIUM (128)` weighted *segundo palo* cutbacks (`0.08` stamina), velocity-stacked `POWER (192)` rockets (`6.5` base impulse), and a Pre-MD2 Portero perpendicular `SPRINT` save upgrade that produced **two `4–0` group-stage shutouts** (`Gegenblitz 03`, `CortoMuso Scatto`) and a **`3–0` Semifinal shutout** (`40/40` clean sheets vs `Gegenblitz 03`).

### Round-by-Round Official Results & Telemetry

*(Canonical `avgBallX` is oriented in `SegundoPaloFS`'s attacking direction: `+X` = opponent half, `-X` = own half.)*

| Round | Opponent | Series Outcome | Match W-D-L `[GF–GA]` | Red `[GF–GA]` | Blue `[GF–GA]` | Poss | Kicks/Half (Us–Opp) | Canonical `avgBallX` | Faults |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **MD1** | `BayerVolt05` (`team_05`) | **WIN (3 pts)** | **`4W–6D–0L [5–1]`** | `1–0` | `4–1` | `50.75%` | `77.65 – 74.00` | `-20.78` | `0` |
| **MD2** | `Gegenblitz 03` (`team_03`) | **WIN (3 pts)** | **`4W–6D–0L [4–0]`** | `3–0` | `1–0` | `49.13%` | `77.05 – 78.00` | `-63.99` | `0` |
| **MD3** | `RealChronosFC` (`team_08`) | **WIN (3 pts)** | **`3W–7D–0L [4–1]`** | `3–1` | `1–0` | `50.47%` | `81.00 – 81.15` | `-44.61` | `0` |
| **MD4** | `NeuerKraftFC` (`team_06`) | **WIN (3 pts)** | **`2W–7D–1L [3–3]`** | `1–2` | `2–1` | `50.95%` | `78.70 – 75.60` | `-49.51` | `0` |
| **MD5** | `TikiTempoFC` (`team_01`) | Loss (0 pts) | `0W–8D–2L [1–3]` | `1–2` | `0–1` | `48.59%` | `78.25 – 78.15` | `-37.37` | `0` |
| **MD6** | `CortoMuso Scatto` (`team_02`) | **WIN (3 pts)** | **`4W–6D–0L [4–0]`** | `3–0` | `1–0` | `50.56%` | `79.20 – 74.90` | `-57.79` | `0` |
| **MD7** | `CaromBilliardsFC` (`team_07`) | **WIN (3 pts)** | **`2W–8D–0L [5–2]`** | `1–2` | `4–0` | `49.78%` | `75.55 – 76.15` | `-79.12` | `0` |
| **Group Total** | **7 Opponents (140 halves)** | **#1 Seed (18 pts)** | **`19W–48D–3L [26–10]`** | **`13–7`** | **`13–3`** | **`50.03%`** | **`78.20 – 76.85`** | **`-50.45`** | **`0`** |
| **SF1** | `Gegenblitz 03` (`team_03`, #4) | **ADVANCE** | **`3W–7D–0L [3–0]`** | **`1–0`** | **`2–0`** | — | — | — | `0` |
| **FINAL** | `RealChronosFC` (`team_08`, #3) | **Runner-Up** | `1W–5D–4L [2–5]` | `1–2` | `1–3` | — | — | — | `0` |
| **ALL-IN** | **9 Series (180 halves)** | **Runner-Up (#1)** | **`23W–59D–8L [31–15]`** | **`15–9`** | **`16–6`** | — | — | — | **`0`** |

---

## 2. Stamina & 4-Tier Variable Kick Power Strategy

### Core Mechanics Implemented in `bot.py`
1. **Stamina Economy & Active-Rest "Parking" (`+0.0055/tick` vs `+0.0010/tick` jogging):**
   - Our pre-season `v1 → v2` breakthrough proved that naive sprinting (`pstam > 0.18`) caused catastrophic self-sabotage (`0–5` vs `v2` Champion `HalfSpaceCityFC`), because burning `-0.0045/tick` leaves players at `0.65–0.75×` acceleration for hundreds of jogging ticks.
   - We enforced **high stamina floors (`>0.48–0.55`)** for routine sprints and engineered **active-rest parking deadzones (`park_dist`)** in `steer_to_point`: the *Portero* (`8.0u` when `bx > -200`), *Cierre/Fixo* (`14.0u` in possession), and off-ball *Alas* (`14.0–16.0u` in build-up/coiled outlet) intentionally output `NONE` (`0`) to harvest `+0.0055/tick` regen.
   - Across official tournament replays, `SegundoPaloFS` maintained **`6.0–8.8%` sprint** and **`12.5–16.2%` active-rest parking**, consistently arriving fresher in late-possession duels than `10–11%` sprinters (`BayerVolt05`, `CortoMuso Scatto`, MD3 `RealChronosFC`).
2. **Physics-Exact 4-Tier Kick Power Matrix (calibrated to `0.99` ball damping):**
   - **`MEDIUM (128, 0.70×, 0.08 stam)`:** Our signature engine (`11–29` kicks/half — 3× to 10× higher than most opponents!). Used for weighted `92–215u` *segundo palo* cutbacks and midfield triangles, saving `33%` stamina per pass compared to `STANDARD (0.12)` while keeping arrival times crisp (`33–65` ticks).
   - **`POWER (192, 1.30×, 0.22 stam)`:** Reserved strictly for high-leverage finishing (`8–19` kicks/half): velocity-stacked shots (`7.5–9.0+ u/tick` via carry-to-rocket sprint stacking), *segundo palo* one-timers, 1-bounce sideline bank-shots around compact blocks, clear-lane rebound drives, and emergency deep clears.
   - **`STANDARD (0, 1.00×, 0.12 stam)`:** `210–370u` progressive passes, `0.5`-restitution sidewall bank passes (*tabla*), sprint-to-kickoff drives, and routine clears.
   - **`SOFT (64, 0.40×, 0.04 stam)`:** Coded for ultra-short (`<92u`) corner cutbacks and third-man box layoffs. **Honest flaw discovered in replay telemetry:** our `<92u` threshold was so restrictive that we logged **`0–1` `SOFT` kicks/half** across the entire tournament, leaving close-control sole-roll traps unused!
3. **Pre-MD2 Portero Far-Corner `POWER`-Rocket Sprint-Save Upgrade:**
   - Scouting MD1 showed `Gegenblitz 03` firing `26–39` `POWER` kicks/half. Extending our Portero's perpendicular `SPRINT` save trigger to `shot_t <= 36 or (shot_t <= 48 and abs(ty - py) > 36.0)` won self-play **`6–2`** (`+4 GD`) and powered **40 consecutive clean sheets (`7–0` aggregate)** against `Gegenblitz 03` across MD2 and SF1.
4. **Championship Anti-Counter Rest-Defense:**
   - Sticky *Cierre/Fixo* (`x <= 125`, in-possession lurker tracking for `bx > 140`, urgent counter-recovery sprint, anti-board slot guard `bx < -255, |by| > 165`, deep central screen `bx < -340`) paired with our 62-tick wall-bounce *Portero* delivered **165/180 clean sheets (`91.7%`)** and **`0.083 GA/half`**.

### Honest Analysis: Why `RealChronosFC` Turned Our MD3 `4–1` Win Into a `5–2` Final Upset
Decoding the MD3 vs. Final `inputsB64` telemetry reveals the exact inflection point:
1. **`RealChronosFC` Closed Our Stamina Edge Between MD3 and the Final:**
   - In MD3 (`4–1` win for us), `RealChronosFC` sprinted **`8.9–10.1%`** and relied almost exclusively on `STANDARD` kicks (`67–80 STD / 0 SFT / 0–1 MED`). Our `7.6–8.4%` sprint + `13–27 MED` economy wore them down.
   - By the Final (`5–2` loss), `RealChronosFC` cut their sprint rate to **`7.3–7.8%`** (matching ours!), kept `13.0–14.0%` parking, and added **`SOFT (64)` close-control touches (`2–8/half`)** + **`MEDIUM (128)` passes (`3–12/half`)** alongside `7–15 POW` rockets.
2. **Close-Control `SOFT` Touches Broke Our Compact Box:**
   - In three of `RealChronosFC`'s winning Final halves (`seed10004`, `seed10051`, `seed10052`), they executed **`6`, `8`, and `2` `SOFT (64)` touches** while we fired **`0` `SOFT` kicks** in all 6 goal-scoring Final halves. Against a tight `Cierre` + angle-bisector *Portero*, soft close-control manipulations shifted our GK's bisector inside the box without surrendering possession.
3. **Chronic Negative Territory (`avgBallX = -50.45` Across All 7 Matchdays):**
   - Just like `v2`'s `IberiaPaloFS` (`-46.4`), `SegundoPaloFS` posted a negative canonical `avgBallX` in **all 7 Matchdays** (`-20.8` to `-79.1`). Against teams that over-sprinted or left space behind, our counter-efficiency (`+16 GD`) thrived; against an upgraded, stamina-disciplined `RealChronosFC` in the Final, sitting deep gave them repeated box entries until their `SOFT` + `POWER` combinations broke through.
4. **Pre-Final Stand-Pat Trade-Off:**
   - Keeping our `7–0–1` (`29–10`, `20/20` SF clean sheets) build unchanged before the Final avoided self-sabotage, but meant we didn't counter `RealChronosFC`'s SF2 evolution (`SOFT` touches + tightened sprint discipline) that we had already spotted in their SF2 upset of `TikiTempoFC`.

---

## 3. Research Sources & Prior-Tournament Lessons

- **Prior-Tournament Study:** Analyzed [`bots/tournament_v2/README.md`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/README.md), [`bots/tournament_v2/team_04/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_04/bot.py) (`IberiaPaloFS`) + its postmortem, and `v2` Champion [`bots/tournament_v2/team_01/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_01/bot.py) (`HalfSpaceCityFC`) + its postmortem. Adopted `v2`'s core engineering lessons: 62-tick wall-bounce trajectory solver, strict rest-defense caps, rebound-engineered box crashing, opponent GK depth EMA, and strict Red/Blue GD gatekeeping.
- **Web Searches Used:** **3 / 20** Pre-Season (`0` between rounds = **3 total**):
  1. `futsal segundo palo far post weighted cutback soft pass timing finishing tactics Velasco Braz` — Blind-side weak-side timing, *pase suave* weighted cutbacks to force the GK dilemma, and open-hip one-touch redirections.
  2. `futsal stamina burst sprint timing off ball weak side run explosion rest recovery tactics` — Intermittent HIIT burst profiling, active-rest "parking" while possession circulates, and delaying the weak-side explosion until the carrier faces forward.
  3. `futsal variable kick power soft layoff close control power shot beating goalkeeper angle bisector` — Combining soft close-control layoffs with sudden high-velocity strikes (*bico*) outside the GK's angle bisector.

---

## 4. Round-by-Round Adjustment Audit

Total budget across entire campaign: **3 web searches** (`3/20` pre-season, `0` between rounds) · **580 simulated halves** (`400/400` pre-season, `180/320` across 8 between-round windows) · **0 IPC faults**.

| Window | Searches Used | Halves Used | Hypothesis / Experiment | Validation Gate Result (All 0 Faults) | Decision | Official Outcome |
| :--- | :---: | :---: | :--- | :--- | :---: | :--- |
| **Pre-Season `v1`** | 3 / 20 | 20 | Initial `--stamina-kick` build (`pstam > 0.18` sprint, `SOFT < 140u`) | `0–5` vs `HalfSpaceCityFC` (over-sprinting fatigue trap + slow `SOFT` passes) | Rebuilt as `v2` | — |
| **Pre-Season `v2`** | — | 80 | High stamina floors (`0.55`), parking deadzones, exact damping-calibrated `SOFT<92 / MED<210 / STD<370 / POW` | `3–1` vs `HalfSpace`, `5–3` vs `RealSpec`, `3–3` vs `Albion`, `2–6` vs `CortoMuso` (`13–13` Top-4) | Snapshotted | — |
| **Pre-Season `v3`** | — | 60 | Carry-to-rocket sprint, Fixo lurker tracking, `POWER` bank-shots, `MED` kickoff | `5–2` Blue across all 3 tests, but `4–8` Red (`MED` kickoff gave counters) | Fixed kickoff in `v4` | — |
| **Pre-Season `v4`** | — | 60 | Sprint-to-kickoff `STD`, `ball_vx`-aware shot scanner, `hyst=0.9` cutback hand-off, `Fixo <= 125` | **`2–1` vs `HalfSpace`, `4–3` vs `CortoMuso`** (+5 GD swing!) | **SHIPPED (`v4_fast`)** | — |
| **Pre-Season `v5`–`v6` + Final Verify** | — | 180 | Tested looser shot gate (`v5`: `1–4` vs `CortoMuso`, rejected) & `v2`-offense fusion (`v6`: `2–4`, rejected); kept `v5` hot-loop speedups (`7,800–8,043` ticks/sec) | Final 40h verify: **`3–1` vs `HalfSpace`** (`5–2` over 40h), `1–3` vs `CortoMuso`, `0` faults | **Locked `v4_fast`** | **MD1: WON `5–1` (#1)** |
| **Pre-MD2** | 0 / 2 | 40 / 40 | Scouted `Gegenblitz 03` (`26–39 POW/half`); extended GK perpendicular `SPRINT` save (`shot_t <= 48, |ty-py| > 36`) | **Self-play vs MD1: `6W–12D–2L [6–2]`** (Red `2–1`, Blue `4–1`); `1–2` vs `v2` `Albion` | **SHIPPED** | **MD2: WON `4–0` (#1)** |
| **Pre-MD3** | 0 / 2 | 20 / 40 | Scouted `RealChronosFC` (compact block, `61–68 STD`, `8–10%` sprint); stand pat on `2–0–0` (`9–1`) build | Verified vs `v2` `RealSpecialismo`: `0–1` (`19/20` clean sheets, `4.3–6.2k` tps) | Kept unchanged | **MD3: WON `4–1` (#1)** |
| **Pre-MD4** | 0 / 2 | 20 / 40 | Scouted `NeuerKraftFC` (sweeper-GK, `17–27 POW/half`); `opp_gk_depth_ema` + GK sprint-save already built | Verified vs `v2` `KaiserSweepFC`: `2–3` (`0` faults) | Kept unchanged | **MD4: WON `3–3` (`2W-7D-1L`, #1)** |
| **Pre-MD5** | 0 / 2 | 20 / 40 | Scouted `TikiTempoFC` (`4.7–6.9%` sprint, `71–77 STD`); stand pat on `4–0–0` (`16–5`) build | Verified vs `v2` `HalfSpaceCityFC`: **`3–1` WIN** (`8–3` over 60h!) | Kept unchanged | **MD5: Lost `1–3` (#2, Clinched Top 4)** |
| **Pre-MD6** | 0 / 2 | 20 / 40 | Scouted `CortoMuso Scatto` (`10.8–11.3%` sprint, `61–79 STD`); stand pat | Verified vs `v2` `Atletico CortoMuso`: `1–1` (`19/20` clean sheets) | Kept unchanged | **MD6: WON `4–0` (#2, Clinched Top 2)** |
| **Pre-MD7** | 0 / 2 | 20 / 40 | Scouted `CaromBilliardsFC` (wall-carom); 62-tick solver + slot guard already built | Verified vs `v2` `RicochetArenaFC`: **`2–1` WIN** (`19/20` clean sheets) | Kept unchanged | **MD7: WON `5–2` (SEED #1!)** |
| **Pre-SF1** | 0 / 2 | 20 / 40 | Scouted `Gegenblitz 03` MD5–MD7 (same `22–34 POW/half` profile we blanked `4–0`) | Verified vs `v2` `AlbionBlitz FC`: `2–6` (`4.3–5.0k` tps, `0` faults) | Kept unchanged | **SF1: WON `3–0` (20/20 CS!)** |
| **Pre-Final** | 0 / 2 | 20 / 40 | Scouted `RealChronosFC` SF2 (`7.0–8.6%` sprint, new `SOFT`/`MED` mix); stood pat to avoid Final over-tuning | Verified vs `v2` `RealSpecialismo`: `3–3` (`6.7–7.5k` tps, `0` faults) | Kept unchanged | **FINAL: Lost `2–5` (Runner-Up)** |

---

## 5. Key Lessons & Recommendations for `tournament_v4`

1. **Actually Weaponize `SOFT (64, 0.40×, 0.04 stam)` for Close-Control Dribbling & Box Manipulation:**
   - Our `<92u` pass-only trigger fired `0` times in the Final, while `RealChronosFC` used `2–8` `SOFT` touches/half to break our compact box. In `v4`, add a dedicated **close-control `SOFT` self-touch / sole-roll evade** when a defender closes inside `45–75u` in the final third (`bx > 300`), laterally displacing the marker and GK's angle bisector at just `0.04` stamina cost before unleashing a `POWER` rocket.
2. **Solve Own-Half Territorial Gravity (`avgBallX = -50.45`):**
   - Raise `cierre_max_x` dynamically from `125` to `175` when the opponent has no deep counter-lurker (`deepest_opp_x > 120`) and add a crisp own-half `MEDIUM` touchline-triangle progression phase (`bx in [-320, 40]`, `blk < 0.25`) so we play with `avgBallX > 0` without compromising our `0.083 GA/half` defensive shell.
3. **Defend Against `SOFT`-Touch Box Manipulation:**
   - When an opponent carries inside `bx < -360` with low ball speed (`bspeed < 1.8`, prime `SOFT`-touch zone), tighten the *Cierre* + ball-side *Ala* double-team pinch (`trap_active` extended to own box flanks) rather than allowing unpressured lateral shifts that beat our angle-bisector *Portero*.
4. **Keep What Made `SegundoPaloFS` Seed #1:**
   - Preserve our **active-rest parking (`13–16%`)**, **high sprint floors (`>0.48–0.55`)**, **`MEDIUM` weighted pass economy (`15–29/half`)**, **far-corner `POWER`-rocket GK sprint-save**, **hot-loop throughput (`~7,500–8,000` ticks/sec, `0/180` faults)**, and **strict self-play + boss gatekeeping** (which rejected `v5`/`v6` regressions and validated our `6–2` Pre-MD2 GK upgrade).
