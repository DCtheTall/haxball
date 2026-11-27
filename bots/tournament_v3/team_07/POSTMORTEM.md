# Tournament v3 Coaching Postmortem — `team_07` (`CaromBilliardsFC`)

**Tournament:** HaxBall `tournament_v3` (8-Team Pure-Heuristic 5v5 Championship, `huge` stadium `1500x640`, `--stamina-kick --jitter 15`, 10 × 2-half matches per Matchday)  
**Final Standing:** **6th Place** (`8 pts` · `2W–2D–3L` in fixtures · **`10W–51D–9L`** across 70 full matches / 140 halves · **`20 GF – 16 GA`**, **`+4 GD`** — **#3 Goal Differential** and **#3 Goals For** in the league!)  
**Bot File:** [`bots/tournament_v3/team_07/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v3/team_07/bot.py) (Pure Python 3 stdlib, final build `v9_counter_blitz`)  
**Protocol Reliability:** **`0` IPC faults** across all **140 official tournament halves** (and `0` faults across all `572` pre-season and between-round simulation halves).

---

## 1. Executive Summary & Matchday-by-Matchday Telemetry

`CaromBilliardsFC` made a massive **+10 Goal Differential leap** over `tournament_v2`'s `team_07` (`RicochetArenaFC`: `7 pts, 19–25, -6 GD`), finishing with **`20 GF – 16 GA (+4 GD)`** and a **winning overall match record (`10W–51D–9L`)** while posting **0 faults**. Despite finishing 6th on points (`8 pts`), our **`+4 GD`** ranked **#3 in the entire 8-team championship** — ahead of Seed #3 `RealChronosFC` (`+2`), Seed #4 `Gegenblitz 03` (`+1`), and #5 `CortoMuso Scatto` (`-2`). Highlights included a **`7–1` (`4W–6D–0L`) demolition of `NeuerKraftFC`**, outscoring #2 seed `TikiTempoFC` **`2–1`** (`19/20` clean sheets), and holding a **`0.050 GA/half`** defensive floor across MD2, MD3, and MD6.

*(Canonical `avgBallX` is oriented in `CaromBilliardsFC`'s attacking direction: `+X` = opponent half, `-X` = own half.)*

| MD | Opponent | Fixture Result | Series (W–D–L) | Goals (GF–GA) | Poss (%) | Kicks/Half (Us vs Opp) | Canonical `avgBallX` | Faults | Build Shipped |
| :-: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :-: | :--- |
| **MD1** | `team_02` **CortoMuso Scatto** (#5) | LOSS | `1W–7D–2L` | `2–3` | `50.99%` | `75.20 vs 75.40` | `+5.88` | `0` | `v7b` |
| **MD2** | `team_01` **TikiTempoFC** (#2) | **DRAW** | `1W–8D–1L` | **`2–1`** | `51.51%` | `77.30 vs 78.60` | `-20.93` | `0` | `v8_stamina_precision` |
| **MD3** | `team_05` **BayerVolt05** (#7) | **WIN** | `1W–9D–0L` | **`2–1`** | `50.95%` | `75.95 vs 76.65` | **`+56.10`** | `0` | `v8_stamina_precision` |
| **MD4** | `team_03` **Gegenblitz 03** (#4) | LOSS | `2W–5D–3L` | `3–3` | `46.44%` | `74.05 vs 72.30` | `-23.65` | `0` | `v9_counter_blitz` |
| **MD5** | `team_08` **RealChronosFC** (#3) | **DRAW** | `1W–8D–1L` | `2–2` | `49.94%` | `75.15 vs 76.15` | `+29.20` | `0` | `v9_counter_blitz` |
| **MD6** | `team_06` **NeuerKraftFC** (#8) | **WIN** | `4W–6D–0L` | **`7–1`** | **`53.64%`** | `75.40 vs 74.60` | **`+46.17`** | `0` | `v9_counter_blitz` |
| **MD7** | `team_04` **SegundoPaloFS** (#1) | LOSS | `0W–8D–2L` | `2–5` | `50.22%` | `76.15 vs 75.55` | **`+79.12`** | `0` | `v9_counter_blitz` |
| **TOT** | **7 Opponents (140 Halves)** | **2W–2D–3L (8 pts)** | **`10W–51D–9L`** | **`20–16 (+4)`** | **`50.53%`** | **`75.60 vs 75.61`** | **`+24.56`** | **`0`** | `v7b` → `v9_cb` |

**Key Telemetry Headline:** We won possession (`50.53%`, winning 5 of 7 Matchdays) and dominated territory (`+24.56` mean `avgBallX`, positive in 5 of 7 Matchdays) while posting the league's #3 defense (`0.114 GA/half`, **124 clean-sheet halves in 140**). We missed the Top-4 playoffs by razor-thin match-split variance: in MD2 (`2–1` vs `TikiTempoFC`) and MD4 (`3–3` vs `Gegenblitz 03`), we outscored or tied our opponents on aggregate goals yet took only `1` point total across those two fixtures; and in MD7 vs #1 `SegundoPaloFS`, we **won the Blue halves `2–1`** before conceding four `0–1` counter-punches while dominating Red territory (`+79.12 avgBallX`).

---

## 2. Stamina & 4-Tier Variable Kick Power Strategy (`--stamina-kick`)

`CaromBilliardsFC` transformed `team_07`'s **Indoor Arena Carom & Pinball Geometry** around two core `--stamina-kick` physics discoveries:

1. **The Stamina Calculus (High-Floor Micro-Bursts + Idle Micro-Rest):**
   - Because sprint drain (`-0.0045/tick`) is `4.5×` faster than jogging regen (`+0.0010/tick`) and fatigue scales acceleration linearly (`0.65 + 0.35 * stamina`), draining below `0.60` creates a severe negative-EV fatigue death spiral (our initial `v1` lost `0–10` at `-287 avgBallX` to non-sprinting `v2` `HalfSpaceCityFC`!).
   - **Solution (`v8_stamina_precision`):** We restricted routine 50/50 sprints to tight near-ball duels above `0.84` stamina, restricted `Fixo` sprints to true defensive emergencies (`shot_threat`, `prim_beaten`, high counter recovery), and reserved deep sprints strictly for goal-deciding moments: **Portero `shot_threat` (`>0.10`)**, **Primary final-third carry-to-rocket (`bx > 390, >0.48`)**, and **Dual-Ala `rebound_hunt` / one-timer crashes (`>0.48`)**.
   - **Standing Idle Micro-Rest (`NONE` → `+0.0055/tick`, `5.5×` jogging regen):** Added role-calibrated idle deadzones (`9px` GK when ball is in opponent half, `14px` Fixo in rest-defense, `12px` stationary Alas) that lifted our team idle recovery to **`14.0–17.2%`** across MD2–MD7 (consistently fresher than `RealChronosFC` `12.3–14.2%`, `NeuerKraftFC` `9.8–12.6%`, `BayerVolt05` `12.2–13.1%`, and `SegundoPaloFS` `12.2–14.2%`).
2. **Exact `max_dist = 100 * v0` 4-Tier Variable Kick Power Calibration:**
   - With `BALL_DAMPING = 0.99`, a kick of initial speed `v0` has a hard maximum range of `100 * v0` (`SOFT 0.40× = 200px`, `MED 0.70× = 350px`, `STD 1.00× = 500px`, `POW 1.30× = 650px`). Every `velocity_compensated_kick_dir`, `ray_crosses_x`, and `is_kick_own_goal_risk` check uses the exact fatigue-scaled impulse `5.0 * tier_mult * (0.70 + 0.30 * stamina)`.
   - **`POWER (192, 1.30×)`:** Thunderous carry-to-rocket shots on goal, dual-corner MASL sideline dasherboard bank-shots (surviving `0.5` wall restitution with pace), long sideline bank-passes (`>260px`), shot-for-rebound far-corner drives, and (`v9_counter_blitz`) vertical transition breakaway passes over high presses.
   - **`STANDARD (0, 1.00×)`:** Territory-winning midfield/defensive build-up and end-wall backboard caroms (arriving crisply at `~2.4 u/tick` off the `0.5` glass).
   - **`MEDIUM (128, 0.70×)`:** Controlled wing-Ala kickoff layoff (eliminating Red kickoff turnovers while keeping Primary at `0.92` stamina), attacking-third passes (`110–230px`), and corner-to-slot cutbacks.
   - **`SOFT (64, 0.40×)`:** Ultra-tight (`<110px`) box cutbacks and one-touch third-man crease layoffs.

### Observed MD1–MD7 `inputsB64` Stamina & Kick-Tier Telemetry (Goal-Bearing Halves)

| Matchday (Build) | Sprint % (Us) | Idle % (Us) | Kick-Tier Mix per Half (`STD / SOFT / MED / POW`) | Key Tactical Takeaway |
| :--- | :---: | :---: | :---: | :--- |
| **MD1** (`v7b`) | `10.1–10.7%` | `12.5–16.1%` | `38–48 STD / 0 SOFT / 2–8 MED / 23–33 POW` | Over-burned stamina (`~40%` `POW`, `10.3%` sprint); lost `2–3` to `CortoMuso Scatto` |
| **MD2** (`v8`) | `8.0–8.8%` | `12.5–15.6%` | `55–68 STD / 0 SOFT / 0–7 MED / 10–18 POW` | Cut `POW` in half & sprint `-2.3%` → outscored `TikiTempoFC` `2–1` (`19/20` CS!) |
| **MD3** (`v8`) | `6.8–7.7%` | `15.2–15.9%` | `47–68 STD / 0 SOFT / 1–10 MED / 12–14 POW` | Peak stamina discipline (`+56.1 avgBallX`, `19/20` CS, `2–1` unbeaten win) |
| **MD4** (`v9_cb`) | `7.5–9.1%` | `14.1–17.2%` | `54–70 STD / 0 SOFT / 0–6 MED / 9–18 POW` | `POWER` transition counters unlocked `3 GF` (`2–0` Red win) vs `Gegenblitz 03` |
| **MD5** (`v9_cb`) | `7.5–9.7%` | `13.8–15.7%` | `50–57 STD / 0 SOFT / 2–11 MED / 9–22 POW` | `+29.2 avgBallX`, `18/20` CS (`2–2` draw vs `RealChronosFC`) |
| **MD6** (`v9_cb`) | `7.1–8.3%` | `13.2–16.4%` | `54–81 STD / 0 SOFT / 2–6 MED / 7–18 POW` | **`7–1` blowout** (`+46.2 avgBallX`, `53.6%` poss, `19/20` CS) vs `NeuerKraftFC` |
| **MD7** (`v9_cb`) | `7.7–9.2%` | `13.8–16.0%` | `51–67 STD / 0 SOFT / 3–9 MED / 8–18 POW` | Won Blue `2–1` vs #1 `SegundoPaloFS`; conceded 4 Red counters at `+79.1 avgBallX` |

*(Note: `SOFT` registered `0` across goal-bearing halves because our `<110px` box-layoff trigger was rarely met before a `MED`/`POW` finish — a clear optimization target for `tournament_v4`!)*

---

## 3. Research Sources & Prior-Tournament Lessons

### Prior-Tournament Lineage (`v0` / `v1` / `v2`)
- **`v2` `team_07` (`RicochetArenaFC`):** Inherited exact `0.5`-restitution dasherboard/end-wall carom geometry, defensive-third vertical relief valve, Fixo anti-corner guard, and transition drop; fixed `v2`'s pre-season `fixo_off_cap = 135` leak (tightened to `<= 92` from Day 1!) and eliminated `match_id % 2` kickoff asymmetry.
- **`v2` Champion `team_01` (`HalfSpaceCityFC`):** Adopted `62`-tick wall-bounce Portero trajectory solver, `185px` GK box-sweep cap, Half-Space Carry/Drag against low blocks, sharper dual-post crease coordinates (`pitch_hw - 86`), and strict self-play gatekeeping.
- **`v2` Runner-Up `team_02` (`Atletico CortoMuso`):** Adopted the **32-tick post-shot `rebound_hunt` window** (keeping both Alas crashing after GK parries flip `bvx < 0`), instant attacking-pass Primary handoff (`wrong_side_pen = 0`), deep-pin pass-finder (`-0.90 * pitch_hw`), 30-tick `in_transition` counter window, and aggregate-safe trailing Fixo cap (`<= 115`).

### Web Searches (`3 / 20` Pre-Season, `0` Between Rounds)
| # | Search Query | Key Tactical Takeaways Implemented |
| :-: | :--- | :--- |
| 1 | `MASL indoor arena soccer power bank pass soft corner board tap cutback rebound poaching tactics` | Power dasherboard bank-passes around pressers, weighted corner board feeds into crease, dual-post rebound poaching |
| 2 | `futsal 5v5 sprint economy fatigue management off-ball recovery explosive third man run tactics` | Micro-rest idle recovery, sprint as finite currency for third-man runs & recovery tackles, high-floor pacing |
| 3 | `indoor hockey box lacrosse power shot vs soft touch pass corner backboard carom rebound crease tactics` | Mixing heavy `POWER` outside drives/rebound-creators with weighted `MED`/`SOFT` slot cutbacks and crease mobility |

---

## 4. Round-by-Round Adjustment Audit & Honest Budget Accounting

| Window | Searches | Sim Halves | Key Diagnostic & Hypothesis Tested | Gate Result (`--stamina-kick --jitter 15`, `0` Faults) | Decision | Next-MD Outcome |
| :--- | :-: | :-: | :--- | :--- | :---: | :--- |
| **Pre-Season** | `3 / 20` | `392 / 400` | Built `v1`→`v7b`: discovered high-floor stamina calculus (`v1` `0–10` → `v4` **`3–2`** vs `HalfSpaceCityFC`), `100*v0` tier calibration, `rebound_hunt`, wing-Ala `MED` kickoff | `v3` vs `v2` **`7–0`**; `v7` vs `v6` **`3–1`**; `v4` **`4–0`** `RealSpecialismo`, **`3–2`** `HalfSpaceCityFC`; `v7b` **`4–3`** `AlbionBlitz`, `1–1` `CortoMuso` | **SHIPPED (`v7b`)** | MD1: `2–3` (`1W–7D–2L`, `+5.9 avgX`) vs `CortoMuso Scatto` |
| **Pre-MD2** | `0 / 2` | `40 / 40` | `inputsB64` revealed `10.3%` sprint & `28 POW/h` vs `TikiTempoFC`'s `5.4%` sprint & `4 POW/h`. Built `v8_stamina_precision` | vs `v2` `HalfSpaceCityFC`: **WON `3–2`** (`2–0` Blue CS); self-play vs `v7b`: `4–5` (`3–2` Red) | **SHIPPED (`v8`)** | **MD2: `1W–8D–1L [2–1]`** vs #2 `TikiTempoFC` (`19/20` CS!) |
| **Pre-MD3** | `0 / 2` | `40 / 40` | Scouted `BayerVolt05` (`11.8%` sprint, `-51.6 avgX`). Tested `v9` (`MED` `bx>120` + `fixo_off_cap 105`) | vs `v2` `BayerRheingold05`: `5–2`; self-play vs `v8`: **LOST `4–5`** (`0–1` Red) | **REVERTED (`v8`)** | **MD3: WON `1W–9D–0L [2–1]`** vs `BayerVolt05` (`+56.1 avgX`, `19/20` CS!) |
| **Pre-MD4** | `0 / 2` | `40 / 40` | `Gegenblitz 03` pushed `+80.9 avgX` (`32 POW/h`); `v8` went `0–3` vs `v2` `AlbionBlitz`. Built `v9_counter_blitz` (`POWER` transition pass + Ala counter-sprint) | Apples-to-apples vs `v2` `AlbionBlitz` (`seed 3301`): `0–3` → **WON `5–3` (`5W–13D–2L`)**! | **SHIPPED (`v9_cb`)** | MD4: `2W–5D–3L [3–3]` vs `Gegenblitz 03` (`2–0` Red win, `9/10` Blue CS) |
| **Pre-MD5** | `0 / 2` | `20 / 40` | Scouted `RealChronosFC` (`79.7 k/h`, low `12.3–14.2%` idle). Verified `v9_cb` vs `v2` `RealSpecialismo` | vs `v2` `RealSpecialismo`: **WON `5–2`** (`4W–14D–2L`, `10/10` Red CS!) | **KEPT (`v9_cb`)** | **MD5: `1W–8D–1L [2–2]`** vs `RealChronosFC` (`+29.2 avgX`, `18/20` CS) |
| **Pre-MD6** | `0 / 2` | `20 / 40` | Scouted `NeuerKraftFC` (sweeper-keeper, `11.4%` idle, `16 GA`). Verified `v9_cb` vs `v2` `KaiserSweepFC` | vs `v2` `KaiserSweepFC`: **CRUSHED `5–1`** (`3W–16D–1L`, `10/10` Blue CS!) | **KEPT (`v9_cb`)** | **MD6: WON `4W–6D–0L [7–1]`** vs `NeuerKraftFC` (`+46.2 avgX`, `19/20` CS!) |
| **Pre-MD7** | `0 / 2` | `20 / 40` | Scouted #1 `SegundoPaloFS` (`-57.8 avgX`, `15–37 MED/h`, `8.6–9.9%` sprint). Verified `v9_cb` vs `v2` `IberiaPaloFS` | vs `v2` `IberiaPaloFS`: **DEMOLISHED `7–2`** (`4W–15D–1L`, unbeaten Blue!) | **KEPT (`v9_cb`)** | MD7: `0W–8D–2L [2–5]` vs #1 `SegundoPaloFS` (`2–1` Blue win, `+79.1 avgX`) |
| **TOTAL** | **`3 / 32`** | **`572 / 640`** | Strictly within every budget window; `0` IPC faults across all 572 test halves + 140 official halves | | | **6th (`8 pts`, `+4 GD` #3 in league)** |

---

## 5. Key Lessons & Recommendations for `tournament_v4`

1. **Close the Red High-Territory Counter-Trap (What Cost Us MD7 `0–4` Red vs `SegundoPaloFS`):**
   - In MD7, we beat #1 `SegundoPaloFS` **`2–1` as Blue**, yet lost **`0–4` as Red** while pinning them at `+79.12 avgBallX`! When dominating territory against deep counter-blocks (`SegundoPaloFS`, `CortoMuso Scatto`), our `Primary` and both `Alas` push deep into `x > 400`, leaving `Fixo` (`x <= 92`) isolated 1v2 on rapid vertical counters.
   - **Fix for `v4`:** Add an **Asymmetric Rest-Defense Trigger** — whenever `avg_opp_x` is deep (`>= 3` opponents in `x > 250`) and `bx > 350`, keep the ball-side `Ala` slightly deeper (`x <= 360`) as a second counter-pressing screen while the weak-side `Ala` attacks the far post, preventing 2v1 breaks against our `Fixo`.
2. **Unlock `MEDIUM` (`15–25/half`) & `SOFT` (`2–5/half`) Combination Play:**
   - Champion-contender `SegundoPaloFS` (`18 pts, 26–10`) fired **`15–37` `MEDIUM (0.70×)` passes/half** (saving `0.04` stamina per pass and keeping possession tight in the final third), whereas `CaromBilliardsFC` averaged only `3–9 MED/half` and `0 SOFT/half`.
   - **Fix for `v4`:** Decouple `MEDIUM` passing from `fixo_off_cap` (in Pre-MD3 we bundled both and reverted `v9` because of the `Fixo` change!) and add an explicit **2-touch `SOFT`/`MEDIUM` corner-glass wall-pass (`pared`)** so our `SOFT` tier actively creates point-blank crease tap-ins instead of sitting at `0/half`.
3. **Convert Territory & Clean Sheets into 3-Point Series Wins:**
   - Our `v8`→`v9_counter_blitz` defense was elite (`0.114 GA/half`, `124/140` clean sheets, `+4 GD`), and our `inputsB64` telemetry decoding + strict self-play gatekeeping gave us massive mid-tournament wins (Pre-MD2 `v8` → `2–1` vs `TikiTempoFC`; Pre-MD4 `v9_cb` → `+5` GD swing vs blitz teams and `7–1` vs `NeuerKraftFC`). Carrying this exact stamina-calculus discipline into `tournament_v4` while upgrading final-third `MED`/`SOFT` low-block combination play will turn `1–1` draws into `3`-point Top-4 locks.
