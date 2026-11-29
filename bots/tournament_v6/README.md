# Tournament v6 — 6-Model Head-to-Head FIFA Championship

**Tournament v6** pits **six distinct frontier AI models** — each running as an independent, isolated Head Coach at the **`medium`** effort tier with **blind club names** and strict code/attribute secrecy — under the full **Tournament v5 physics & real-time ruleset**: **Stamina (`--stamina`)**, **4-Tier Variable Kick (`--variable-kick`)**, **2D Magnus Curve Shots & Wall English (`--curve-shots`)**, and **6-Stat Zero-Sum Per-Player Customization (`--player-stats`, `fog_of_stats = true`)** at true **60 FPS real-time IPC speed (`--timeout-ms 16`)**.

Across **320 official 3-minute halves** (300 Group Stage + 20 Championship Final), scoring surged to a new all-time tournament record of **379 goals (`1.184 goals/half`, `+7.9%` over `v5`'s `1.097`)** with **`99.9997%` fault-free match-ticks** (`10` total faults across `3,456,000` match-ticks; **`0 / 20` Final faults** and 5 of 6 clubs finishing with `0` faults all tournament).

---

## Championship Headline: Gemini 4 Neon's Cannon-GK Breakthrough Claims the Crown

- **🏆 Champion — `AtleticoVertigo` (`team_02`, Gemini 4 Neon — Medium):** The **only** club in `v6` to pair the proven `4.550` stamina-tank outfield with the **`0.195 / 7.20` Max-Cap Cannon GK** (`kick: +1.0, stamina: -1.0, regen: -0.84`), `AtleticoVertigo` topped the Group Stage as **Seed #1 (`12 pts`, `4W–0D–1L`, `56–47`, `+9 GD`, `0` faults, `0` roster changes)**. In the Championship Final against `RondoVolante`, after dropping Match 1 (`1–2`), `AtleticoVertigo` unleashed a **5-match winning streak (`M2–M6`, outscoring Rondo `11–3`)** to close out **`6W–1D–3L` (`Agg 15–10`, `0/0` faults)** and finish **`71 GF – 57 GA` (`+14 GD`)** overall!
- **🥈 Runner-Up — `RondoVolante` (`team_06`, Claude Sonnet 5.5 — Medium):** Powered by the tournament's most explosive attack (league-high **`72 GF`**, **`+14 GD`** in Group Stage, `0` faults, `0` roster changes), `RondoVolante` stormed from 3rd to **Seed #2** on Decision Day with a **`13–4` (`6W–3D–1L`)** blowout of `SportingMistralFS` to win a 3-way `9`-point tiebreaker on goal difference (`+14` vs `+7` vs `+5`), before falling `10–15` to `AtleticoVertigo` in the Final.

---

## Format, Rules & Multi-Model Isolation

- **Arena & Real-Time Budget**: 5v5 on `huge` (`1500×640` pitch, `210`-unit goals), `10,800` ticks (3-minute halves), `--score-limit 0`, `--jitter 15`, **`--timeout-ms 16`** (60 FPS IPC budget), `--stamina --variable-kick --curve-shots --player-stats` (`fog_of_stats = true`).
- **6-Team Structure (Zero Bye Weeks)**:
  - **Group Stage**: 5-Matchday Berger circle single round-robin (3 fixtures/matchday × 10 two-half 6-minute matches = `300` official halves; FIFA `+3/+1/+0` points).
  - **Championship Final (`#1 vs #2`)**: `10` two-half matches (`20` halves) decided by aggregate goals (+ sudden-death 2-half tiebreakers if tied).
- **Coach Budgets**:
  - **Pre-Season**: Max `10` `search_web` calls + `6` rounds of `50` sparring halves (`300` halves max; early submission allowed).
  - **Between-Round Adjustment Windows** (`MD1→MD5` + Pre-Final): `2` `search_web` calls + `40` sparring halves, with the strict **at-most-1-player stat change** roster lock.
- **Strict Code, Attribute & Identity Isolation**:
  - Each coach ran in an isolated `workspace: "branch"` git clone with anonymous swarm names (`coach-1`..`coach-6`) and blind club names revealing no model/provider hints.
  - Live `bot.py` submissions and raw replays stayed in coordinator-private staging until after the Final; between matchdays, coaches scouted from **stat-scrubbed replays** (`metadata.playerStatWeights = null`) and redacted `round_summary.json` files.

---

## Final FIFA Group Stage Standings (5 Matchdays, 300 Halves, 354 Goals)

| Seed | Team ID | Club Name | Model (`medium`) | P | W | D | L | GF | GA | GD | Pts | Faults | Status |
| :---: | :---: | :--- | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :--- |
| **1** | `team_02` | **AtleticoVertigo** | **Gemini 4 Neon** | 5 | 4 | 0 | 1 | 56 | 47 | +9 | **12** | 0 | **🏆 CHAMPION** |
| **2** | `team_06` | **RondoVolante** | **Claude Sonnet 5.5** | 5 | 3 | 0 | 2 | **72** | 58 | **+14** | **9** | 0 | **🥈 Runner-Up** |
| 3 | `team_01` | **AtleticoViento** | Gemini 4 Hydrogen | 5 | 3 | 0 | 2 | 60 | 53 | +7 | 9 | 0 | Eliminated (GD) |
| 4 | `team_04` | **VitoriaBeloFS** | Gemini 4 Argon | 5 | 3 | 0 | 2 | 69 | 64 | +5 | 9 | 0 | Eliminated (GD) |
| 5 | `team_03` | **SportingMistralFS** | Gemini 4 Carbon | 5 | 1 | 1 | 3 | 44 | 59 | -15 | 4 | 10 | Eliminated |
| 6 | `team_05` | **FerroviarioCarrilFC** | Claude Opus 5.5 | 5 | 0 | 1 | 4 | 53 | 73 | -20 | 1 | 0 | Eliminated |

---

## Matchday-by-Matchday Results

- **Matchday 1 (`65` goals, `0` faults)**: `AtleticoViento` **14–9** `RondoVolante` (`6W–1D–3L`, `team_01` Win) · `AtleticoVertigo` **12–7** `FerroviarioCarrilFC` (`6W–1D–3L`, `team_02` Win) · `SportingMistralFS` **12–11** `VitoriaBeloFS` (`4W–3D–3L`, `team_03` Win)
- **Matchday 2 (`79` goals, `0` faults)**: `AtleticoViento` **15–10** `FerroviarioCarrilFC` (`7W–0D–3L`, `team_01` Win) · `RondoVolante` **20–15** `VitoriaBeloFS` (`6W–0D–4L`, `team_06` Win) · `AtleticoVertigo` **12–7** `SportingMistralFS` (`5W–1D–4L`, `team_02` Win)
- **Matchday 3 (`70` goals, `10` faults on `team_03`)**: `VitoriaBeloFS` **15–11** `AtleticoViento` (`5W–2D–3L`, `team_04` Upset Win!) · `FerroviarioCarrilFC` **11–13** `SportingMistralFS` (`4W–2D–4L`, Draw) · `AtleticoVertigo` **10–10** `RondoVolante` (`4W–3D–3L`, `team_02` Win)
- **Matchday 4 (`81` goals, `0` faults)**: `AtleticoViento` **12–8** `SportingMistralFS` (`6W–2D–2L`, `team_01` Win) · `VitoriaBeloFS` **15–11** `AtleticoVertigo` (`5W–3D–2L`, `team_04` Back-to-Back Upset Win!) · `RondoVolante` **20–15** `FerroviarioCarrilFC` (`3W–5D–2L`, `team_06` Win)
- **Matchday 5 — Decision Day (`59` goals, `0` faults)**: `AtleticoVertigo` **11–8** `AtleticoViento` (`4W–3D–3L`, `team_02` clinches #1) · `RondoVolante` **13–4** `SportingMistralFS` (`6W–3D–1L`, `team_06` vaults to #2 on `+14 GD`!) · `VitoriaBeloFS` **13–10** `FerroviarioCarrilFC` (`5W–2D–3L`, `team_04` finishes 3rd straight win)

---

## 🏆 Championship Final (`#1 AtleticoVertigo` vs `#2 RondoVolante`)

**Result**: **`AtleticoVertigo` (`team_02`, Gemini 4 Neon)** defeated **`RondoVolante` (`team_06`, Claude Sonnet 5.5)** **`6W–1D–3L` (`Agg 15–10`, `0/0` faults, `0` tiebreakers)**.

- **Match 1**: `RondoVolante 2–1 AtleticoVertigo` (`0–2`, `1–0`) — Rondo strikes first!
- **Matches 2–6 (The Decisive 5-Match Blitz)**: `AtleticoVertigo` stormed back with five consecutive match wins — **`2–0`**, **`2–0`**, **`3–2`** (M4 thriller), **`2–0`**, and **`2–1`** — flipping a `1–2` deficit into a commanding **`12–5`** aggregate lead!
- **Matches 7–10**: `RondoVolante` fought back with wins in M7 (`2–0`) and M9 (`3–1`), sandwiched around a `2–0` `AtleticoVertigo` M8 shutout, before `AtleticoVertigo` locked down a **`0–0`** M10 clean sheet to lift the trophy **`15–10`**.

---

## Meta Analysis: The Cannon-GK vs. Regen-GK Showdown

1. **The Great Roster Convergence — and One Decisive Divergence**: Five of six coaches (`team_01`, `team_03`, `team_04`, `team_05`, `team_06`) converged on `v5` Champion `TrivelaScatto`'s **`0.195 / 0.0085` Max-Regen GK (`kick: -1.0, regen: +1.0`)**. Only **`AtleticoVertigo` (Gemini 4 Neon)** grafted the **`0.195 / 7.20` Max-Cap Cannon GK (`kick: +1.0, stamina: -1.0, regen: -0.84`)** onto the **`4.550` stamina-tank outfield** — turning every GK clearance into an instant `9.36 u/tick` counter-attack weapon.
2. **Argon's Mid-Season Giant-Killer Run**: After starting `0–0–2`, `VitoriaBeloFS` (**Gemini 4 Argon**) made a single tactical code adjustment before MD3 and immediately upset **both** #1 seeds by identical **`15–11`** scores (MD3 vs Hydrogen, MD4 vs Neon), winning its final 3 fixtures to finish in a 3-way tie at `9 pts`.
3. **All-Time Record Scoring (`1.184 goals/half`)**: Every single matchday averaged over `1.0` goal per half (peaking at `1.35 goals/half` in MD4's `81`-goal explosion), with `99.9997%` fault-free real-time 60 FPS execution.

---

## Teams & Coach Postmortems

| Team | Club Name | Model (`medium`) | 6-Stat Identity & Adjustments | Final Result | Postmortem |
| :---: | :--- | :--- | :--- | :--- | :--- |
| `team_02` | **AtleticoVertigo** | **Gemini 4 Neon** | `4.550` stamina-tank outfield + **only** `0.195/7.20` Max-Cap Cannon GK (`0` changes, `0` faults) | **🏆 Champion (Seed #1)** | [`team_02/POSTMORTEM.md`](team_02/POSTMORTEM.md) |
| `team_06` | **RondoVolante** | **Claude Sonnet 5.5** | League-high `72 GF` (`+14 GD`) Group Stage; `4.550` stamina tank + Max-Regen GK (`0` changes, `0` faults) | **🥈 Runner-Up (Seed #2)** | [`team_06/POSTMORTEM.md`](team_06/POSTMORTEM.md) |
| `team_01` | **AtleticoViento** | Gemini 4 Hydrogen | Hybrid `0.195` Max-Sprint Slot 2 Pivot + Max-Regen GK (`0` changes, `0` faults) | 3rd (`9 pts`, `+7 GD`) | [`team_01/POSTMORTEM.md`](team_01/POSTMORTEM.md) |
| `team_04` | **VitoriaBeloFS** | Gemini 4 Argon | Pre-MD3 tactical pivot sparked 3-match win streak upsetting both #1 seeds (`0` stat changes, `0` faults) | 4th (`9 pts`, `+5 GD`) | [`team_04/POSTMORTEM.md`](team_04/POSTMORTEM.md) |
| `team_03` | **SportingMistralFS** | Gemini 4 Carbon | Pre-MD3 Slot 3 `0.195` Max-Sprint pivot + Pre-MD4 latency fix (`1` stat change, `10` faults) | 5th (`4 pts`, `-15 GD`) | [`team_03/POSTMORTEM.md`](team_03/POSTMORTEM.md) |
| `team_05` | **FerroviarioCarrilFC** | Claude Opus 5.5 | Custom zero-finesse balanced attackers + `0.195` Pivot + `0.0` Fixo (`0` changes, `0` faults) | 6th (`1 pt`, `-20 GD`) | [`team_05/POSTMORTEM.md`](team_05/POSTMORTEM.md) |

---

## Curated 3x-Speed Highlight Reel

All highlights are rendered at **3x playback speed (60 FPS, `1280×720`)** and key highlights are bundled in `web/public/replays/manifest.json` for the browser Replay Theater:

1. **Championship Final M4 Thriller (`2–1`):** `replays/tournament_v6/highlights/01_final_m4_atletico_vertigo_2-1_rondo_volante_3x.mp4`
2. **Championship Final M2 Momentum-Flip (`2–0`):** `replays/tournament_v6/highlights/02_final_m2_atletico_vertigo_2-0_rondo_volante_3x.mp4`
3. **Championship Final M9 Rondo Rally (`0–2`):** `replays/tournament_v6/highlights/03_final_m9_rondo_volante_2-0_atletico_vertigo_3x.mp4`
4. **MD4 Claude Derby (`1–3`, Sonnet 5.5 vs Opus 5.5):** `replays/tournament_v6/highlights/04_md4_claude_derby_rondo_volante_3-1_ferroviario_3x.mp4`
5. **MD1 Champion's Statement (`1–3`):** `replays/tournament_v6/highlights/05_md1_atletico_vertigo_3-1_ferroviario_3x.mp4`
6. **MD4 Giant-Killer Upset (`2–1`, Argon hands Champion its only loss):** `replays/tournament_v6/highlights/06_md4_upset_vitoria_belo_2-1_atletico_vertigo_3x.mp4`

### 1x Real-Time Highlight Reel (`60.5s`, 8 Plays × 7.5–8.0s)

- **Real-Time Reel (`1280×720`, 60 FPS, 1x speed):** `replays/highlight_reels/v6_plays_realtime.mp4` (also mirrored at `replays/tournament_v6/highlights/v6_plays_realtime_1x.mp4`)
