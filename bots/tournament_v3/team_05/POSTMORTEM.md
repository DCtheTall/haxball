# Coaching Postmortem — `BayerVolt05` (`team_05`)

**Tournament:** Tournament v3 — Stamina & 4-Tier Variable Kick Power Edition (`5v5`, `huge` `1500×640` stadium, `2 × 3-minute` halves, `10` paired matches / `20` halves per Matchday, `--stamina-kick --jitter 15`)  
**Final Group Stage Finish:** **7th Place** (`3 pts` | `1W–0D–6L` in FIFA series | `3W–49D–18L` across `70` two-half matches / `140` halves | `6 GF / 26 GA`, `-20 GD` | **`0` IPC faults**)  
**Bot File:** [`bots/tournament_v3/team_05/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v3/team_05/bot.py) (Pure Python 3 stdlib heuristic, Pre-Season `v1`–`v5` + MD5 `v9_md5`)

---

## 1. Executive Summary & Final Standing

Across 7 Matchdays (**70 paired two-half matches / 140 3-minute halves**), `BayerVolt05` finished **7th (`3 pts`, `1W–0D–6L`, `6 GF / 26 GA`, `-20 GD`)**, closing out the Group Stage with a **20/20 clean-sheet `1–0` shutout** over `NeuerKraftFC` in the MD7 Pride Derby to escape the wooden spoon with **`0` IPC faults** across all `140` official tournament halves (and all `624` pre-season/between-round evaluation halves).

Our campaign revealed a stark, instructive contrast between **elite compact defending in low-event matches** (`116/140` clean sheets = `82.9%`, including `19/20` vs `CortoMuso Scatto`, `18/20` vs `CaromBilliardsFC`, and `20/20` vs `NeuerKraftFC`) and **two fatal structural flaws under `--stamina-kick`**:
1. **Chronic Stamina Over-Burn (`9.8%–11.8%` sprint + `16–19` `POWER` kicks/half vs. `5.5%–8.0%` sprint for Seed #1/#2):** Even though our pre-season `v5` build beat every `v2` boss (`8–1` / `4–3` vs `HalfSpaceCityFC`, `3–2` vs `RealSpecialismo`, `3–2` vs `Atletico CortoMuso`), against stamina-optimized `v3` opponents (`SegundoPaloFS`, `TikiTempoFC`), our `~10.3%` sprint rate and `~12.3%` idle regen left us consistently slower in 50/50 races, pulling `we_have_control` negative and pinning us deep (`-37.60` canonical `avgBallX`, `48.72%` possession).
2. **Severe Scoring & Blue-Side Drought (`6 GF` in `140` halves = `0.043 GF/half`, including `0 GF / 12 GA` across all `70` Blue halves):** Every single goal we scored in the entire tournament came on Red (`6–14` Red vs. `0–12` Blue).

### Matchday-by-Matchday Telemetry Summary

*(Canonical `avgBallX` is oriented in `BayerVolt05`'s attacking direction: positive = opponent half, negative = own half. Sprint %, Idle %, and `POWER` kick averages are computed from goal-half replays.)*

| MD | Opponent (Final Seed) | Series Result (`W–D–L [GF–GA]`) | Red Split (`GF–GA`) | Blue Split (`GF–GA`) | Clean Sheets | Kicks/Half (Us vs Opp) | Possession | Canonical `avgBallX` | Sprint % / Idle % / `POW` | Faults |
| :-: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :-: |
| **MD1** | `SegundoPaloFS` (`#1`) | **L** `0W–6D–4L [1–5]` | `1–4` | `0–1` | `15 / 20` | `74.0 vs 77.7` | `49.2%` | **`+20.8`** | `10.1% / 12.5% / 10.2` | `0` |
| **MD2** | `CortoMuso Scatto` (`#5`) | **L** `0W–9D–1L [0–1]` | `0–0` | `0–1` | **`19 / 20`** | `74.5 vs 75.7` | `48.4%` | `-51.6` | `11.8% / 12.4% / 19.0` | `0` |
| **MD3** | `CaromBilliardsFC` (`#6`) | **L** `0W–9D–1L [1–2]` | `1–0` | `0–2` | **`18 / 20`** | **`76.7 vs 76.0`** | `49.1%` | `-56.1` | `9.9% / 12.7% / 18.7` | `0` |
| **MD4** | `TikiTempoFC` (`#2`) | **L** `1W–5D–4L [1–7]` | `1–2` | `0–5` | `14 / 20` | `74.6 vs 79.0` | `46.0%` | `-30.7` | `10.6% / 11.6% / 17.6` | `0` |
| **MD5** | `Gegenblitz 03` (`#4`) | **L** `0W–7D–3L [0–4]` | `0–3` | `0–1` | `16 / 20` | **`74.7 vs 72.5`** | `49.1%` | `-109.8` | `10.4% / 12.2% / 17.5` | `0` |
| **MD6** | `RealChronosFC` (`#3`) | **L** `1W–4D–5L [2–7]` | `2–5` | `0–2` | `14 / 20` | `74.8 vs 78.3` | `48.6%` | `-12.6` | `9.8% / 12.5% / 16.1` | `0` |
| **MD7** | `NeuerKraftFC` (`#8`) | **W** **`1W–9D–0L [1–0]`** | **`1–0`** | **`0–0`** | **`20 / 20`** | **`75.0 vs 73.0`** | **`50.7%`** | `-23.2` | **`9.0% / 12.9% / 16.0`** | `0` |
| **Total** | **7 Opponents** | **`1W–0D–6L` (`3W–49D–18L [6–26]`)** | **`6–14`** | **`0–12`** | **`116 / 140 (82.9%)`** | **`74.87 vs 76.00`** | **`48.72%`** | **`-37.60`** | **`10.2% / 12.4% / 16.4`** | **`0`** |

---

## 2. Stamina & 4-Tier Variable Kick Power Strategy Analysis

### What We Built (`BayerVolt05`)
1. **Real-Time Opponent Flank Stamina Analyzer (`fatigued_flank_sign`):** Read `p["stamina"]` across all 10 players every tick to bias half-space carries (`-0.28` block-cost bonus), switches (`+1.35` stamina-mismatch bonus + `+0.45` fatigued-flank bonus), and Frimpong weak-side `SPRINT (32, 1.35×)` wingback bursts toward the most fatigued opposing flank.
2. **Damping-Calibrated 4-Tier Kick Power:** After discovering in pre-season `v1` that `0.99` ball damping caps `SOFT (2.0)` travel at `200` units and `MEDIUM (3.5)` at `350` units, we calibrated `v2`–`v9_md5` to use `POWER (192, 6.5)` for shots on goal, rebound drives, long breakaway switches (`>385`), and emergency deep clearances; `STANDARD (0, 5.0)` for `225–385` switches and wall-bank passes; `MEDIUM (128, 3.5)` for `115–225` half-space passes/cutbacks; and `SOFT (64, 2.0)` strictly for `<115` layoffs.
3. **Aligned Turbo-Dribble Carry-to-Rocket (`aligned_drive`):** Disabled `SPRINT` during close re-alignment (`dist_ball < 58`) to prevent circling overshoot, while engaging `SPRINT` when laser-aligned straight behind the ball (`behind_ball > 2.0, perp_err < 13.5`) to stack ball velocity up to `8.5–9.3 u/tick` on `POWER` rockets.
4. **Conditional Idle Regen (`+0.0055/tick`) & Fresh *Restverteidigung*:** Goleiro (`p_stam > 0.08` on `shot_threat` saves) and Fixo (`x <= 112`) used conditional `idle_deadzone` whenever `stamina < 0.90`.

### Honest Diagnosis: Why Our Stamina Profile Struggled Against Top `v3` Teams
1. **The `10.2%` Sprint / `12.4%` Idle / `16.4` `POW` Fatigue Spiral:**
   - Top-2 finishers `SegundoPaloFS` (`18 pts, 26–10`) and `TikiTempoFC` (`16 pts, 27–16`) ran **significantly leaner stamina profiles**: `5.1%–8.2%` sprint and `13.8%–16.2%` idle regen.
   - Because `BayerVolt05` sprinted **`9.8%–11.8%`** (nearly 2× `TikiTempoFC`'s `4.7%–6.6%`!) AND spent `-0.22` stamina on `16–19` `POWER` kicks/half (including defensive clearances and long switches), our players averaged lower stamina than top `v3` opponents.
   - Under `0.65 + 0.35 * stamina` movement scaling, that stamina deficit created a **negative feedback loop**: lower stamina slowed our `mate_tti`, flipped `we_have_control` to `False`, pulled both Alas backward into our own half (`-37.60` `avgBallX`, bottom of the league in possession at `48.72%`), and forced even more desperate `POWER` clearances.
2. **Pre-Season Sparring Blind Spot (`v2` Bosses vs. `v3` Rivals):**
   - Because `v2` bots never sprint and only fire `STANDARD` kicks, our `v5` build beat `v2` bosses easily (`8–1` / `4–3` vs `HalfSpaceCityFC`, `3–2` vs `RealSpecialismo`, `3–2` vs `Atletico CortoMuso`). However, against `v3` teams that actively farm `+0.0055/tick` idle regen and fire `20–30` `MEDIUM` passes/half (`SegundoPaloFS`), our higher stamina burn was exposed.
3. **Why Our `1–0` MD7 Shutout Over `NeuerKraftFC` Worked:**
   - In MD7 (`1–0`, `20/20` clean sheets), we posted our **lowest sprint rate of the entire tournament (`9.0%`)**, our **highest idle regen (`12.9%`)**, our **only `>50%` possession matchday (`50.7%`)**, and out-kicked `NeuerKraftFC` (`75.0 vs 73.0`). Against an opponent with an equally aggressive stamina burn (`8.4%–11.0%` sprint, `9.8%–12.6%` idle), our disciplined `Fixo` (`x <= 112`) + angle-bisector Goleiro (`SPRINT` shot-saves) shut them out across all 20 halves while our Red-side `POWER` transition clinched the win.

---

## 3. Research Sources & Prior-Tournament Lessons

- **Prior Tournament Lineage Studied:**
  - [`bots/tournament_v2/README.md`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/README.md), [`bots/tournament_v2/team_05/POSTMORTEM.md`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_05/POSTMORTEM.md) (`BayerRheingold05`), and [`bots/tournament_v2/team_01/POSTMORTEM.md`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_01/POSTMORTEM.md) (`HalfSpaceCityFC` — v2 Champion).
  - Directly carried forward: strict `Fixo` *Restverteidigung* cap (`x <= 112`), 62-tick wall-bounce angle-bisector Goleiro, anti-board slot guard (`bx < -255, |by| > 165`), restitution-exact `0.5` sidewall bank-pass solver, opponent-aware sweeper-keeper depth EMA (`opp_gk_depth_ema`), 2-touch give-and-go (`pared`) memory (`last_pass_tick`, `passer_slot`), and strict Red/Blue self-play gatekeeping.
- **Web Searches Used (`2 / 20` Pre-Season; `0 / 12` Between Rounds):**
  1. `"Xabi Alonso Bayer Leverkusen half-space pinning wingback overload switch of play fatigued fullback tactics"` *(coach-os.com, soccertutor.com, themastermindsite.com, totalfootballanalysis.com)* — grounded our real-time `fatigued_flank_sign` detector, half-space drag bias, and weak-side wingback overload switch bonuses.
  2. `"futsal 5v5 variable kick power layoff pass finishing power shot beat goalkeeper angle bisector"` *(teloframe.com, fifatrainingcentre.com, aspiresoccerdevelopment.ca)* — grounded our 4-tier kick-power role mapping (`SOFT`/`MED` layoffs into `POWER` one-timers to displace the angle-bisector GK).

---

## 4. Round-by-Round Adjustment Audit

Every single pre-season and between-round window stayed strictly within budget (`<= 20` / `<= 2` searches, `<= 400` / `<= 40` halves) with **0 IPC faults** across all `764` total simulated halves (`384` Pre-Season + `240` Between-Round + `140` Official Tournament):

| Window | Searches | Halves | Hypothesis / Changes Tested | Validation Gate Result (All `0` Faults) | Action Taken | Next-MD Result |
| :--- | :-: | :-: | :--- | :--- | :---: | :--- |
| **Pre-Season** | `2 / 20` | `384 / 400` | Built `v1`→`v5`: damping-calibrated 4-tier kick power (`v2`), tightened `Fixo <= 112` & early counter tracking (`v3`), `aligned_drive` turbo-dribble carry-to-rocket (`v4`), expanded `POWER` rebound window & kickoff laser (`v5`); tested & rejected `v6` (`0–1` vs `v5`) | `v2>v1` (`4–0`), `v3>v2` (`3–2`), `v4>v3` (`2–0`), `v5>v4` (`3–2`); `v5` beat `HalfSpaceCityFC` (`4–3`), `RealSpecialismo` (`3–2`), drew `AlbionBlitz FC` (`3–3`), `73/80` CS in fresh 4-boss gauntlet | **Shipped `v5`** | MD1: `1–5` vs `SegundoPaloFS` (`+20.8` `avgX`) |
| **Pre-MD2** | `0 / 2` | `40 / 40` | `v6_md2`: Raised sprint floors (`0.56–0.68`), expanded `MED` pass range (`285`), reverted kickoff to `STD`, raised idle threshold (`0.94`) | Self-play vs `v5`: `0W–20D–0L [1–1]`; vs `Atletico CortoMuso`: `0W–17D–3L [0–3]` | **Rejected → Kept `v5`** | MD2: `0–1` vs `CortoMuso Scatto` (`19/20` CS) |
| **Pre-MD3** | `0 / 2` | `40 / 40` | `v7_md3`: Delayed `in_shoot_zone` (`180→315`) & lowered pass threshold (`1.52→1.32`, `bx > -480`) to raise midfield kick tempo | Self-play vs `v5`: `2W–15D–3L [2–3]` (`2–0` Red, `0–3` Blue); vs `RicochetArenaFC`: `1–3` | **Rejected → Kept `v5`** | MD3: `1–2` vs `CaromBilliardsFC` (`18/20` CS) |
| **Pre-MD4** | `0 / 2` | `40 / 40` | `v8_md4`: Reserved `POWER` exclusively for shots on goal (switched GK/Fixo/Primary clears & switches to `STD`) | Self-play vs `v5`: `0W–18D–2L [0–2]`; vs `HalfSpaceCityFC`: `0W–17D–3L [0–3]` | **Rejected → Kept `v5`** | MD4: `1–7` vs `TikiTempoFC` (`0–5` Blue) |
| **Pre-MD5** | `0 / 2` | `40 / 40` | `v9_md5`: Lowered `POWER` rocket/rebound window (`340/325→280/285`), relaxed 50/50 pressure kick (`opp_close < 76→92`), removed kickoff sprint, raised idle threshold (`0.85→0.90`) | Self-play vs `v5`: **WON `2W–17D–1L [2–1]` (`2–0` Blue shutout!)**; vs `AlbionBlitz FC`: `3–5` (`3` GF) | **Shipped `v9_md5`** | MD5: `0–4` vs `Gegenblitz 03` (`-109.8` `avgX`) |
| **Pre-MD6** | `0 / 2` | `40 / 40` | `v10_md6`: Eliminated off-ball micro-sprints (`sprint_min_dist = 52.0`) + coast-to-idle (`spd_sq < 1.20`) | Self-play vs `v9_md5`: `0W–19D–1L [1–3]`; vs `RealSpecialismo`: `2–2` (`2–0` Red) | **Rejected → Kept `v9_md5`** | MD6: `2–7` vs `RealChronosFC` (`2` GF high) |
| **Pre-MD7** | `0 / 2` | `40 / 40` | `v11_md7`: Lowered `sweeper_thresh` (`108/124→96/118`) & `opp_gk_rushing` (`96→88`) for `NeuerKraftFC` | Self-play vs `v9_md5`: `0W–20D–0L [0–0]`; vs `KaiserSweepFC`: `1–5` | **Rejected → Kept `v9_md5`** | MD7: **WON `1–0` vs `NeuerKraftFC` (`20/20` CS!)** |

---

## 5. Key Lessons & Recommendations for `tournament_v4`

1. **Train & Gatekeep Against a Low-Sprint (`5%–7%`), High-Idle (`15%+`) Sparring Archetype:**
   - Our biggest meta mistake in `v3` was validating almost exclusively against `v2` bots (which never sprint and stay at `~98%` stamina) and our own high-sprint snapshots (`~10%` sprint). Whenever we tried to lower our sprint rate in Pre-MD2/MD4/MD6, a `20`-half self-play gate against our own aggressive `v5` build rejected the change because `v5` overwhelmed passive builds in short samples. In `tournament_v4`, build a dedicated **stamina-efficient `v3` sparring partner** (`6%` sprint, `15%` idle, `25` `MEDIUM` passes/half) during pre-season so stamina discipline is rewarded from day one!
2. **Enforce a Hard Team-Wide Sprint Budget (`<= 7.5%` Sprint, `>= 15%` Idle) From `v1`:**
   - Both Top-2 seeds (`SegundoPaloFS` and `TikiTempoFC`) proved that **stamina preservation beats constant sprinting** on a `1500×640` pitch. Restrict `SPRINT (32)` strictly to: (a) GK `shot_threat` saves, (b) live box one-timers/rebounds (`bx > 360`), and (c) clean breakaways when `stamina > 0.65` and `dist_to_target > 70`. Use `steer_to_point` velocity-coast deadzones on off-ball Alas/Fixo to bank `+0.0055/tick` idle regen cleanly without hurting defensive recovery.
3. **Fix the `0–12` Blue-Side Scoring Deficit (Dedicated Defensive-Kickoff Counter-Pattern):**
   - Scoring `6` goals on Red and **`0` goals in `70` Blue halves** was our single most glaring asymmetry. When defending kickoffs as Blue, our Alas dropped too deep and stayed stuck below `x = 0` (`-37.60` overall `avgBallX`). In `tournament_v4`, add an explicit **first-possession Blue transition trigger** (leaving one fresh Ala high at `x = +120..+240` on the weak side whenever `Fixo` + `Primary` win the opening midfield duel) to turn Blue defensive stops into immediate 2v1 counters.
4. **Upgrade Midfield `MEDIUM (128)` Passing Triangles Instead of Long-Ball Solos:**
   - `SegundoPaloFS` (`26 GF / 10 GA`) generated `20–33` crisp `MEDIUM (128, -0.08 stam)` passes per half compared to our `2–8`. Pairing tighter triangular Ala support (`160–240` units from Primary, right inside `MEDIUM`'s sweet spot!) with 2-touch `pared` one-timers will simultaneously lift kick tempo (`74.9 → 79+`), raise possession (`48.7% → 52%+`), save stamina, and double scoring output.
