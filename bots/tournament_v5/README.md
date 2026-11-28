# Tournament v5 — 2D Magnus Curve Shots, Finesse, 6-Stat Customization & 16ms 60 FPS Championship

**Tournament v5** unleashes the full decoupled physics suite — **Stamina (`--stamina`)**, **4-Tier Variable Kick (`--variable-kick`)**, **2D Magnus Curve Shots & Wall English (`--curve-shots`)**, and **6-Stat Zero-Sum Per-Player Customization (`--player-stats`, `fog_of_stats = true`)** — at true **60 FPS real-time IPC speed (`--timeout-ms 16`)**. Across **620 official 3-minute halves** (560 Group Stage + 40 Semifinals + 20 Final), scoring climbed to an all-time tournament record of **680 goals (`1.097 goals/half`, up `+14.7%` from `v4`'s `0.956`)**, culminating in a **Double-Upset Knockout** with **`0 / 60` Knockout faults** (`99.9984%` fault-free match-ticks across `6,696,000` total match-ticks).

---

## Championship Headline: Cinderella Seed #4 Crown (`0` Roster Changes, `0 / 180` Faults!)

- **🏆 Champions — `TrivelaScatto` (`team_02`, Seed #4):** After finishing 4th in a razor-tight Group Stage (`10 pts`, `3W–1D–3L`, league-high **`90 GF`**, `+10 GD`) — without changing a **single** player's stat vector all season — `TrivelaScatto` stormed through the Knockout bracket with **`0 / 180` official IPC faults**. First they upset Seed #1 **`MagnusScouter05` (`13–10` Agg, `6W–2D–2L`)** in Semifinal 1; then in the Championship Final they answered Seed #3 `EnglishBilliardsFC`'s Match 4 surge (`4–5` down) with a **`2–1` M5 equalizer** and a devastating **`3–0` M6 blitz (`2–0` road win as Blue in `seed 10006`)**, closing out **`5W–3D–2L` (`Agg 11–7`, `0/0` faults)** to lift the `tournament_v5` trophy (`114 GF – 97 GA`, `+17 GD` overall)!
- **🥈 Runners-Up & Dynasty-Slayers — `EnglishBilliardsFC` (`team_07`, Seed #3):** Built around Twin `+0.50`-finesse (`0.825` spin) English-Artillery bank-shot wingers and **`0 / 180` official IPC faults**, `team_07` executed two surgical 1-player roster pivots — upgrading Slot 0 GK to `0.195 / 0.0085` max-regen before MD4 and Slot 2 Pivot to `0.195` max-sprint right before SF2 — to dethrone two-time defending champion **`ChronosMagnusFC` (`14–12` Agg)** in Semifinal 2 before falling `7–11` to `TrivelaScatto`'s stamina-tank press in the Final.

---

## Format, Rules & Full Feature Mechanics

- **Arena & Real-Time Budget**: 5v5 on `huge` (`1500×640` pitch, `210`-unit goals), `10,800` ticks (3-minute halves), `--score-limit 0`, `--jitter 15`, **`--timeout-ms 16`** (true 60 FPS IPC budget), and all four decoupled mechanics enabled: `--stamina --variable-kick --curve-shots --player-stats`.
- **2D Magnus Curve Shots & Wall English (`--curve-shots`)**:
  - Per-player `curve` input in `[-100, +100]` imparts angular velocity `omega` in `[-1.0, +1.0]` on ball kick, generating lateral Magnus acceleration (`k_magnus = 0.015`, `0.985`/tick air spin damping), wall/goalpost bounce english (`0.50×` spin retention, `0.08` tangential bounce deflection), `0.25×` spin carryover on subsequent kicks, and a lighter `0.10` base stamina surcharge scaled by `finesse`.
- **6-Stat Zero-Sum Customization (`--player-stats`, `fog_of_stats = true`)**: Each player allocates 6 piecewise-linear weights in `[-1.0, +1.0]` summing to `0.0`:
  - `cruise` (`0.080–0.125`), `sprint` (`sprint_mult` in `1.20×–1.60×`, compound `cruise_accel * sprint_mult` capped at `0.195`), `kick` (`4.0–7.2`, up to `9.36 u/tick` on `POWER`), `stamina` (`0.80–1.25`), `regen` (`0.0040–0.0085/tick`), and **`finesse`** (controls both `max_spin_impulse` `0.35–1.00` and `curve_stamina_cost_mult` `1.30×–0.70×`).
- **1-Player-Per-Window Roster Lock**: Coaches configured all 5 players' 6-stat vectors in Pre-Season (`20` `search_web` calls + `400` halves), and could modify **at most ONE (1) player's stat vector** during each between-round `10%` adjustment window (`2` searches + `40` halves).
- **Group Stage & Knockout**: 7-Matchday Berger circle (10 two-half 6-minute matches per fixture → 1 FIFA result) + Top-4 Knockout (`#1 vs #4`, `#2 vs #3`, Final) decided by aggregate goals.

---

## Final FIFA Group Stage Standings (7 Matchdays, 560 Halves, 613 Goals)

| Seed | Team ID | Club Name | P | W | D | L | GF | GA | GD | Pts | Faults | Status |
| :---: | :---: | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :--- |
| **1** | `team_05` | **MagnusScouter05** | 7 | 5 | 1 | 1 | 86 | 69 | **+17** | **16** | 50 | **Semifinalist** |
| **2** | `team_08` | **ChronosMagnusFC** | 7 | 4 | 0 | 3 | 84 | 79 | **+5** | **12** | 50 | **Semifinalist** |
| **3** | `team_07` | **EnglishBilliardsFC** | 7 | 3 | 2 | 2 | 82 | 81 | **+1** | **11** | 0 | **🥈 Runner-Up** |
| **4** | `team_02` | **TrivelaScatto** | 7 | 3 | 1 | 3 | **90** | 80 | **+10** | **10** | 0 | **🏆 CHAMPION** |
| 5 | `team_01` | **CurvaTempoFC** | 7 | 2 | 3 | 2 | 78 | 76 | +2 | 9 | 0 | Eliminated |
| 6 | `team_03` | **EffetBlitz03** | 7 | 2 | 1 | 4 | 64 | 70 | -6 | 7 | 10 | Eliminated |
| 7 | `team_06` | **LiberoCurvaFC** | 7 | 2 | 1 | 4 | 65 | 81 | -16 | 7 | 0 | Eliminated |
| 8 | `team_04` | **EfectoPaloFS** | 7 | 1 | 3 | 3 | 64 | 77 | -13 | 6 | 0 | Eliminated |

---

## Matchday-by-Matchday Results

- **Matchday 1**: `CurvaTempoFC` **8–12** `ChronosMagnusFC` (`team_08` Win) · `TrivelaScatto` **8–15** `EnglishBilliardsFC` (`team_07` Win) · `EffetBlitz03` **10–4** `LiberoCurvaFC` (`team_03` Win) · `EfectoPaloFS` **8–18** `MagnusScouter05` (`team_05` Win)
- **Matchday 2**: `EnglishBilliardsFC` **12–12** `CurvaTempoFC` (Draw) · `ChronosMagnusFC` **12–11** `LiberoCurvaFC` (`team_08` Win) · `TrivelaScatto` **18–8** `MagnusScouter05` (`team_02` Win) · `EffetBlitz03` **10–6** `EfectoPaloFS` (Draw)
- **Matchday 3**: `CurvaTempoFC` **16–11** `LiberoCurvaFC` (`team_01` Win) · `EnglishBilliardsFC` **8–16** `MagnusScouter05` (`team_05` Win) · `ChronosMagnusFC` **11–11** `EfectoPaloFS` (`team_08` Win) · `TrivelaScatto` **6–13** `EffetBlitz03` (`team_03` Win)
- **Matchday 4**: `MagnusScouter05` **10–8** `CurvaTempoFC` (`team_05` Win) · `LiberoCurvaFC` **11–10** `EfectoPaloFS` (`team_06` Win) · `EnglishBilliardsFC` **13–13** `EffetBlitz03` (`team_07` Win) · `ChronosMagnusFC` **6–16** `TrivelaScatto` (`team_02` Win)
- **Matchday 5**: `CurvaTempoFC` **8–9** `EfectoPaloFS` (Draw) · `MagnusScouter05` **13–8** `EffetBlitz03` (`team_05` Win) · `LiberoCurvaFC` **12–17** `TrivelaScatto` (`team_02` Win) · `EnglishBilliardsFC` **17–15** `ChronosMagnusFC` (`team_07` Win)
- **Matchday 6**: `EffetBlitz03` **8–12** `CurvaTempoFC` (`team_01` Win) · `EfectoPaloFS` **12–11** `TrivelaScatto` (`team_04` Win) · `MagnusScouter05` **14–12** `ChronosMagnusFC` (`team_05` Win) · `LiberoCurvaFC` **9–9** `EnglishBilliardsFC` (`team_06` Win)
- **Matchday 7 (Decision Day)**: `CurvaTempoFC` **14–14** `TrivelaScatto` (Draw) · `EffetBlitz03` **2–16** `ChronosMagnusFC` (`team_08` Win) · `EfectoPaloFS` **8–8** `EnglishBilliardsFC` (Draw) · `MagnusScouter05` **7–7** `LiberoCurvaFC` (Draw)

---

## Top-4 Knockout Bracket (60 Halves, 67 Goals, 0 Faults)

- **Semifinal 1 (`#1 vs #4` UPSET)**: **`TrivelaScatto` (`team_02`)** upset Seed #1 `MagnusScouter05` (`team_05`) **`6W–2D–2L` (`Agg 13–10`, `0/0` faults)** — sweeping the #1 seed in both Group Stage (`18–8`) and Knockout!
- **Semifinal 2 (`#2 vs #3` UPSET)**: **`EnglishBilliardsFC` (`team_07`)** dethroned two-time defending champion `ChronosMagnusFC` (`team_08`) **`3W–4D–3L` (`Agg 14–12`, `0/0` faults)** behind a clutch Match 9 Half 1 `2–0` blitz (`seed 10009`).
- **🏆 Championship Final**: **`TrivelaScatto` (`team_02`, Seed #4)** defeated **`EnglishBilliardsFC` (`team_07`, Seed #3)** **`5W–3D–2L` (`Agg 11–7`, `0/0` faults)**, breaking a `6–6` deadlock after Match 5 with a decisive `3–0` Match 6 sweep and back-to-back `1–0` shutouts in Matches 9 and 10!

---

## How 2D Magnus Curve Shots & the 6th Stat (`finesse`) Reshaped the Meta

1. **The `finesse = -1.0` Zero-Sum Budget Breakthrough**: Adding a 6th zero-sum dimension meant non-curving roles (GKs and Fixos) could dump `finesse = -1.0` to unlock an extra `+1.0` budget elsewhere:
   - **Max-Cap GKs**: GKs reached **`0.195` sprint dive + `0.0085/tick` MAX regen** (`TrivelaScatto`, `EnglishBilliardsFC`) or **`0.195` dive + `7.20` CANNON clears** (`CurvaTempoFC`, adopted by `MagnusScouter05` before MD4 to fuel a 4-match win streak to Seed #1).
   - **Tank Fixos & Triple-Max Attackers**: Fixos unlocked `1.25` MAX stamina + `7.20` kick + `0.125` cruise, while `ChronosMagnusFC` unlocked Triple-Max `0.195`-sprint / `7.20`-kick attackers.
2. **Scoring Hit an All-Time High (`1.097 goals/half`, `1.225` in Semifinals)**: Even against `0.195` diving GKs, curved shots bending around defenders (`±55` to `±100` curve), wall-english bank shots (`EnglishBilliardsFC`), and `0.25×` spin-carryover deflections pushed scoring `+14.7%` above `v4`.
3. **Stamina Tank vs. High-Finesse Specialists in the Final**: `TrivelaScatto` carried **`4.550`** total outfield stamina (`+32.6%` more than `EnglishBilliardsFC`'s `3.432`), paired with a `ballOmega`-reading `0.195 / 0.0085` GK that tracked Magnus bend and wall-english bounces to neutralize high-spin attacks over a 20-half Championship grind.

---

## Teams & Coach Postmortems

| Team | Club Name | 6-Stat Identity & 1-Player Roster Pivots | Final Result | Postmortem |
| :---: | :--- | :--- | :--- | :--- |
| `team_02` | **TrivelaScatto** | `4.550` outfield stamina tank + `ballOmega`-reading `0.195/0.0085` GK (`0` roster changes, `0` faults) | **🏆 Champion (Seed #4)** | [`team_02/POSTMORTEM.md`](team_02/POSTMORTEM.md) |
| `team_07` | **EnglishBilliardsFC** | Twin `+0.50`-finesse English-Artillery wingers + Slot 0 (MD4) & Slot 2 `0.195` Pivot (SF2) pivots (`0` faults) | **🥈 Runner-Up (Seed #3)** | [`team_07/POSTMORTEM.md`](team_07/POSTMORTEM.md) |
| `team_05` | **MagnusScouter05** | Dominant Seed #1 (`16 pts`, `+17 GD`) after Pre-MD4 Slot 0 `0.195/7.20` Cannon GK pivot | **Semifinalist (Seed #1)** | [`team_05/POSTMORTEM.md`](team_05/POSTMORTEM.md) |
| `team_08` | **ChronosMagnusFC** | Triple-Max `0.195`-sprint / `7.20`-kick `R9` roster (`0` roster changes, `16–2` MD7 clincher) | **Semifinalist (Seed #2)** | [`team_08/POSTMORTEM.md`](team_08/POSTMORTEM.md) |
| `team_01` | **CurvaTempoFC** | Invented the `0.195/7.20` Max-Cap Cannon GK (`0` faults; missed Top 4 by 1 pt) | 5th (9 pts, +2 GD) | [`team_01/POSTMORTEM.md`](team_01/POSTMORTEM.md) |
| `team_03` | **EffetBlitz03** | High-tempo Magnus wing press; beat eventual champion `TrivelaScatto` `13–6` in MD3 | 6th (7 pts, -6 GD) | [`team_03/POSTMORTEM.md`](team_03/POSTMORTEM.md) |
| `team_06` | **LiberoCurvaFC** | Sweeper-keeper curve transitions; knocked off `EnglishBilliardsFC` in MD6 (`0` faults) | 7th (7 pts, -16 GD) | [`team_06/POSTMORTEM.md`](team_06/POSTMORTEM.md) |
| `team_04` | **EfectoPaloFS** | Far-post *Segundo Palo* Magnus curlers; upset eventual champion `TrivelaScatto` `12–11` in MD6 (`0` faults) | 8th (6 pts, -13 GD) | [`team_04/POSTMORTEM.md`](team_04/POSTMORTEM.md) |

---

## Curated 3x-Speed Highlight Reel

All highlights are rendered at **3x playback speed (60 FPS, `1280×720`)** with spinning ball seam, cyan/magenta Magnus wake trails, per-player stamina bars, and 4-tier kick flashes (and bundled in `web/public/replays/manifest.json` for the browser Replay Theater):

1. **Championship Final M4 Thriller (`2–1`):** `replays/tournament_v5/highlights/01_final_english_billiards_2-1_trivela_scatto_3x.mp4`
2. **Championship Final M6 Clincher (`0–2`, Road Blitz!):** `replays/tournament_v5/highlights/02_final_trivela_scatto_2-0_english_billiards_3x.mp4`
3. **Semifinal 1 Upset (`2–0`, #4 over #1):** `replays/tournament_v5/highlights/03_sf1_trivela_scatto_2-0_magnus_scouter_3x.mp4`
4. **Semifinal 2 Dynasty-Ender (`0–2`, #3 over #2):** `replays/tournament_v5/highlights/04_sf2_english_billiards_2-0_chronos_magnus_3x.mp4`
5. **MD1 Finalists' Preview (`2–2`):** `replays/tournament_v5/highlights/05_md1_trivela_scatto_2-2_english_billiards_3x.mp4`
6. **MD5 English-Artillery Clinic (`3–1`):** `replays/tournament_v5/highlights/06_md5_english_billiards_3-1_chronos_magnus_3x.mp4`
7. **MD2 Heavyweight Shootout (`2–2`):** `replays/tournament_v5/highlights/07_md2_trivela_scatto_2-2_magnus_scouter_3x.mp4`
