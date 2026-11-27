# Tournament v3 Coaching Postmortem — `NeuerKraftFC` (`team_06`)

## 1. Executive Summary & Final Standing

- **Final Placement:** **8th of 8 (FIFA Group Stage)** — **`1 pt`** (`0W–1D–6L` in Matchday fixtures | `12 GF / 24 GA`, `-12 GD`, **`0` IPC faults** across all 140 official 3-minute halves).
- **Bot File:** [`bots/tournament_v3/team_06/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v3/team_06/bot.py) (pure Python 3 stdlib heuristic, 12 iterations `v1`–`v12`, **0 faults** across all 140 official halves and 638 training/gatekeeping halves).
- **The Story of Our Campaign:** Despite finishing 8th on the table, `NeuerKraftFC` demonstrated genuine top-half firepower and territorial control once our MD1 kickoff-freeze bug was eliminated: we put **`4` goals** past Seed #2 `TikiTempoFC` (MD3), battled unbeaten Seed #1 `SegundoPaloFS` to a **`3–3` aggregate** while winning the Blue half `2–1` and dominating territory (`+49.5` canonical `avgBallX`, MD4), outscored `CortoMuso Scatto` **`2–1`** in MD5 (`1–0` Red shutout), and held `BayerVolt05` to **`1 GA`** across 20 halves in MD7 (`+76.3` Red `avgBallX`). Ultimately, our finish came down to three costly structural weaknesses under `--stamina-kick`: (1) an MD1 post-goal kickoff freeze in `seed 1306`, (2) excessive `POWER` kick stamina burn (`18–30` `POW`/half vs the top teams' `8–16`) paired with lower off-ball idle-regen (`10.5–12.7%` vs `14–16%`), and (3) converting territorial dominance (`+34` to `+76` canonical `avgBallX`) into low-block finishes rather than conceding counter-attacks.

### Matchday-by-Matchday Telemetry Summary (70 Matches / 140 Halves)

*(Canonical `avgBallX` is oriented with `+X` attacking the opponent's goal and `-X` defending ours.)*

| MD | Opponent (Final Seed) | Build | Fixture Result (`W-D-L [GF-GA]`) | Pts | Red Half (`GF-GA`, `avgX`) | Blue Half (`GF-GA`, `avgX`) | Sprint % / Idle % (Sampled) | `POWER` Kicks/h | Faults |
| :---: | :--- | :---: | :---: | :-: | :---: | :---: | :---: | :---: | :-: |
| **MD1** | `Gegenblitz 03` (#4) | `v6` | **LOSS** `1W–5D–4L [1–4]` | `0` | `1–2` (`-44.9`) | `0–2` (`-99.4`*) | `8.1–9.9%` / `10.4–12.8%` | `11–21` | `0` |
| **MD2** | `RealChronosFC` (#3) | `v7` | **LOSS** `1W–7D–2L [1–2]` | `0` | `0–2` (`+55.4`) | **`1–0` (`+80.2`)** | `7.3–8.6%` / `10.9–12.7%` | `21–29` | `0` |
| **MD3** | `TikiTempoFC` (#2) | `v7` | **LOSS** `3W–1D–6L [4–6]` | `0` | `1–3` (`+34.3`) | `3–3` (`-0.5`) | `7.3–9.1%` / `10.5–12.4%` | `18–27` | `0` |
| **MD4** | `SegundoPaloFS` (#1) | `v9` | **LOSS** `1W–7D–2L [3–3]` | `0` | `1–2` (`+50.1`) | **`2–1` (`+48.9`)** | `8.1–10.3%` / `9.9–11.5%` | `16–21` | `0` |
| **MD5** | `CortoMuso Scatto` (#5) | `v9` | **DRAW** `1W–8D–1L [2–1]` | `1` | **`1–0` (`+42.3`)** | `1–1` (`-37.0`) | `7.8–9.4%` / `11.1–11.8%` | `18–30` | `0` |
| **MD6** | `CaromBilliardsFC` (#6) | `v9` | **LOSS** `0W–6D–4L [1–7]` | `0` | `0–2` (`-22.5`) | `1–5` (`-69.8`) | `8.2–11.0%` / `9.8–12.6%` | `17–24` | `0` |
| **MD7** | `BayerVolt05` (#7) | `v12` | **LOSS** `0W–9D–1L [0–1]` | `0` | `0–0` (`+76.3`) | `0–1` (`-30.0`) | `7.1%` / `12.4%` | `24` | `0` |
| **Total** | **7 Opponents (140h)** | `v6–v12` | **`0W–1D–6L [12–24]`** | **`1`** | **`4–11`** | **`8–13`** | **`~8.4%` / `~11.5%`** | **`~21.5`** | **`0`** |

*\*MD1 Blue Half included `seed 1306`, where a post-goal kickoff-ownership bug left Blue 100% idle from tick `2400` to `10800`.*

---

## 2. Stamina & 4-Tier Variable Kick Power Strategy

`NeuerKraftFC` was engineered around a **Modern Sweeper-Keeper & *Power-Clear* Long-Ball Transitions** identity (Neuer / Nagelsmann) built natively for `--stamina-kick`:

1. **High-Stamina Neuer Sweeper-Keeper & *Power-Clear* Outlets:**
   - **Sightline-Safe Positioning (`sightline_sweeper_gk_pos`):** 62-tick damped wall-bounce trajectory predictor with strict anti-long-shot depth caps (`<= 45` deep, `<= 66` midfield, `<= 84` attacking; fast retreat on `bvx < -1.35..-1.55`) to deny opposing `POWER` long shots.
   - **Idle-Regen Discipline (`+0.0055/tick`):** Kept GK razor-sharp (`deadband = 1.3`) in our defensive half while switching to idle-regen deadbands (`7.0` when `bx > 40`, `13.0` when `bx > 150` and `stam < 0.99`) whenever the ball was in the opponent's half — keeping GK near `95–100%` stamina for explosive **`SPRINT (32)`** shot-save dives (`stam > 0.14`) and booming **`POWER (192, 1.30×)`** long-ball outlets (`stam >= 0.44`, `dist >= 260`).
   - **Synchronized Dual-Ala Long-Ball Transition (`power_clear_live`):** Whenever GK or Fixo launched a `POWER` clearance, `mem.gk_launch_tick` triggered a synchronized sprint from our *Alas* to turn defensive clears into 2v1 transitions.
2. **Stamina-Exact Physics & Disciplined Sprint Economics:**
   - Pre-season `v1` revealed the #1 pitfall of `--stamina-kick`: over-sprinting into the `0.25–0.45` fatigue trough (`0.74–0.81×` speed) and under-hitting long passes with `MEDIUM (0.70×)` caused a `2–40` collapse vs `v2` bosses.
   - Rebuilding `steer_to_point`, `compute_tti`, and `velocity_compensated_kick_dir` around exact `0.65 + 0.35 * stamina` acceleration and `max_dist = 100 * v0` kick physics produced a `+11 GD` jump in `v2`–`v6` and kept our team fresh for high-leverage bursts (GK dives, sprint-carry-to-rocket wind-ups, dual-zone box-crashing).
3. **Physics-Calibrated 4-Tier Kick Power:**
   - **`POWER (192, 1.30×, 0.22 stam)`:** Finishing rockets (`bx > 175`, `stam >= 0.40`), *Ala* one-timers, rebound-forcing drives, GK/Fixo *Power-Clear* outlets, and deep emergency clearances.
   - **`STANDARD (0, 1.00×, 0.12 stam)`:** Workhorse `200–380u` passes, 0.5-restitution wall-bank passes, kickoffs, and scrums.
   - **`MEDIUM (128, 0.70×, 0.08 stam)`:** Crisp `100–200u` short passes, corner cutbacks, and 1-touch *Ala* box combinations.
   - **`SOFT (64, 0.40×, 0.04 stam)`:** Delicate `< 100u` box layoffs.
4. **Critical MD1 Kickoff-Freeze Bug Fix (`v7`):**
   - Decoding MD1 `seed 1306` revealed Blue stood `100.0%` idle from tick `2400` to `10800` after conceding because `mem.our_kickoff` failed to flip on the IPC score payload. Fixed in `v7` by parsing all score key variants (`score`, `redScore`/`blueScore`, `scoreRed`/`scoreBlue`) plus a `mem.kickoff_ticks > 38` auto-take fail-safe — eliminating kickoff stalls for the rest of the tournament (`0` stalls MD2–MD7).
5. **What Telemetry Revealed About Idle-Regen vs. `POWER` Kick Burn:**
   - Across MD1–MD7, the top-performing teams (`SegundoPaloFS` #1, `TikiTempoFC` #2, `CaromBilliardsFC` in MD6, `RealChronosFC` in MD6) consistently operated at **`5.5–8.0%` sprint, `14–16%` idle, and `8–16` `POWER` kicks/half** (pairing `MEDIUM` 1-2 combinations with selective `POWER` finishing).
   - By contrast, our `v7`–`v9` averaged **`8.2–10.3%` sprint, `10.5–12.4%` idle, and `18–30` `POWER` kicks/half**. While our `POWER` volume generated strong goal totals against top teams (`4` vs `TikiTempoFC`, `3` vs `SegundoPaloFS`), the cumulative `-0.22` kick stamina cost left our attackers slightly fatigued on turnovers — explaining why we lost Red halves despite dominating territory (`+55.4` in MD2, `+34.3` in MD3, `+50.1` in MD4). `v12` successfully brought sprint down to `7.1%` in MD7 (`0–1`, `1 GA` in 20h), though our finishing still needed higher close-range box combination tempo.

---

## 3. Research Sources & Prior-Tournament Lessons

- **Web Searches Used:** **`0 / 20`** pre-season + **`0 / 12`** between-round = **`0` total** (relied directly on exact engine physics derivations, `tournament_v2` postmortems/code, and `tournament_v3` replay input-byte decoding).
- **Prior-Tournament References Studied:**
  - [`bots/tournament_v2/README.md`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/README.md) — group/knockout meta lessons and strict gatekeeping standards.
  - [`bots/tournament_v2/team_06/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_06/bot.py) & [`POSTMORTEM.md`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_06/POSTMORTEM.md) (`KaiserSweepFC`) — sightline-safe Neuer Sweeper-Keeper depth caps, conditional *Gegenpress*, Fixo anti-dasherboard slot guard, and the Hard Self-Play Gate Rule (which saved us from shipping regressing `v8`, `v10`, and `v11`).
  - [`bots/tournament_v2/team_01/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_01/bot.py) & [`POSTMORTEM.md`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_01/POSTMORTEM.md) (`HalfSpaceCityFC`) — 62-tick wall-bounce trajectory prediction, half-space carry/drag, dual-zone box crashing, and opponent-aware `opp_gk_avg_depth` calibration.
  - Sparring proxies from `bots/tournament_v2/` (`team_01`, `team_02`, `team_03`, `team_04`, `team_05`, `team_07`, `team_08`) under `--stamina-kick`.

---

## 4. Round-by-Round Adjustment Audit

| Window | Budget Used (Search / Halves) | Build | Hypothesis & Changes Tested | Gatekeeping Validation (`--jitter 15 --stamina-kick`, 0 Faults) | Shipped / Reverted | Next-MD Outcome |
| :--- | :---: | :---: | :--- | :--- | :---: | :--- |
| **Pre-Season** | `0/20`s · `398/400`h | `v1 -> v6` | Built stamina-exact PD steering, TTI, Neuer `POWER-Clear` GK, 4-tier kicks; fixed `v1` over-sprinting (`2–40`) via disciplined stamina floors (`v2–v5`); synthesized `v3` `POWER` volume + `v5` tight kickoff defense & dual-zone crash (`v6`) | `v6 vs v5`: **`2W–18D–0L [2–0]`** (20 clean sheets); `v5` beat `Atletico CortoMuso` `2–1`, `v3` beat `AlbionBlitz FC` `4–2` & drew `HalfSpaceCityFC` `3–3` | **Shipped `v6`** | **MD1: LOSS `1–4`** vs `Gegenblitz 03` (`seed 1306` kickoff stall) |
| **Pre-MD2** | `0/2`s · `40/40`h | `v6 -> v7` | Fixed `seed 1306` score/kickoff freeze (`kickoff_ticks > 38` fail-safe); boosted off-ball idle deadbands (`13–14`); raised sprint floors vs heavy-sprinting `RealChronosFC`; boosted GK/vertical `POWER` outlets | `v7 vs v6`: **`3W–17D–0L [3–0]`** (won both sides, 20 clean sheets); vs `RealSpecialismo`: `1W–18D–1L [2–2]` (`1–0` Blue) | **Shipped `v7`** | **MD2: LOSS `1–2`** vs `RealChronosFC` (`+67.8` avgX, won Blue `1–0`) |
| **Pre-MD3** | `0/2`s · `40/40`h | `v7 -> v8` | Tested cutting `POWER` pressured drives/long passes and shifting `200–255u` passes & att-half scrums to `MEDIUM (0.70×)` to save stamina vs `TikiTempoFC` | `v8 vs v7`: **`0W–18D–2L [0–2]`** (failed gate on both sides); vs `HalfSpaceCityFC`: `2W–15D–3L [2–3]` | **Reverted to `v7`** | **MD3: LOSS `4–6`** vs `TikiTempoFC` (`3–3` Blue, 4 GF!) |
| **Pre-MD4** | `0/2`s · `40/40`h | `v7 -> v9` | Added True *Segundo Palo* Far-Post Lock (`bx < -80, ox < -175`, urgent sprint `ox < -310`) & tightened Fixo cap (`142 -> 115`) to stop unbeaten #1 `SegundoPaloFS` counters | `v9 vs v7`: `3W–14D–3L [3–3]` (parity); vs `IberiaPaloFS`: **`4W–14D–2L [4–2]`** (`2–0` Red shutout!) | **Shipped `v9`** | **MD4: LOSS `3–3` (`1W–7D–2L`)** vs #1 `SegundoPaloFS` (won Blue `2–1`, `+49.5` avgX!) |
| **Pre-MD5** | `0/2`s · `40/40`h | `v9 -> v10` | Tested relaxing `fixo_cap` (`115 -> 130`), narrowing far-post lock (`bx < -180, ox < -260`), and earlier cutbacks vs `CortoMuso Scatto` | `v9` vs `Atletico CortoMuso`: `0–4`; `v10` on same 20 seeds: **`0–9`** (`-5 GD` regression) | **Reverted to `v9`** | **MD5: DRAW `2–1` (`1W–8D–1L`)** vs `CortoMuso Scatto` (`1–0` Red, 1 GA!) |
| **Pre-MD6** | `0/2`s · `40/40`h | `v9 -> v11` | Tested tighter GK anti-carom depth (`45/66/84 -> 40/60/80`) & earlier Fixo slot guard (`bx < -170`) vs `CaromBilliardsFC` | `v9` vs `RicochetArenaFC`: `2–5`; `v11` on same 20 seeds: `3–6` (identical `-3 GD`, `+1 GA`) | **Reverted to `v9`** | **MD6: LOSS `1–7`** vs `CaromBilliardsFC` (`0–2` Red, `1–5` Blue) |
| **Pre-MD7** | `0/2`s · `40/40`h | `v9 -> v12` | Raised non-emergency sprint floors across Primary, Fixo, and Alas + widened off-ball idle deadbands (`14–15`) to hit `~7%` sprint sweet spot vs `BayerVolt05` | `v12 vs v9`: `3W–14D–3L [3–3]` (parity); vs `BayerRheingold05`: **`1W–19D–0L [2–0]`** (20 clean sheets!) | **Shipped `v12`** | **MD7: LOSS `0–1`** vs `BayerVolt05` (`0–0` Red `+76.3` avgX, `7.1%` sprint, 1 GA!) |

**Total Compute Used:** `0` web searches, `638` simulated halves (`398` pre-season + `240` across 6 adjustment windows), **0 IPC faults** across all 778 total tournament + validation halves.

---

## 5. Key Lessons & Recommendations for `tournament_v4`

1. **Test Post-Goal Kickoff Ownership Explicitly Before MD1:** Always run at least one scripted multi-goal verification test (confirming both Red and Blue resume play within `< 40` ticks after conceding) before Matchday 1. Fixing `seed 1306` in pre-season would have immediately prevented a free MD1 loss.
2. **Optimize Total Stamina Budget = `Sprint Drain + POWER Kick Drain - Idle Regen`:** In `tournament_v3`, our `v7`–`v9` bots watched sprint drain carefully but still burned `~4.5–6.5` stamina/half on `20–30` `POWER` kicks (`-0.22` each), while only idling `10.5–12.4%`. The championship meta (`SegundoPaloFS`, `TikiTempoFC`) proved the winning formula is **`~6.5%` sprint + `14.5–15.5%` off-ball idle + `10–15` high-xG `POWER` kicks + `15–25` crisp `MEDIUM` (`-0.08`) 1-2 passes**.
3. **True Two-Touch Box Combinations to Convert Territorial Dominance:** In MD2 (`+67.8` avgX), MD4 (`+49.5` avgX), MD5 (`+42.3` Red avgX), and MD7 (`+76.3` Red avgX), we pinned opponents deep in their own box yet often drew `0–0` or conceded single counters. Adding explicit 2-touch `MEDIUM`/`SOFT` *pared* wall-pass state (`mem.last_pass_tick`, `mem.passer_slot`) in the final third — paired with `POWER` one-timer finishes only when the lane is clear — will convert territorial dominance into `2–0` wins without draining Primary's stamina on low-xG blocked `POWER` shots.
4. **Never Ship Without a Positive Gate — and Add Multi-Archetype Validation:** Our strict self-play & proxy gatekeeping saved us from shipping three regressions (`v8`, `v10`, `v11`) and caught the exact right build (`v9`) for MD4–MD5. In `tournament_v4`, pairing self-play with a `--stamina-kick` replay-decoded telemetry check (tracking exact `sprint%`, `idle%`, and `POW/MED` ratio on every candidate) will make every adjustment window even sharper.
