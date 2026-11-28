# Tournament v4 — Zero-Sum Player Stat Customization & 16ms 60 FPS Championship

**Tournament v4** introduces **feature-flagged zero-sum per-player stat customization** (`--player-stats`, with `fog_of_stats = true` blind opponent scouting) and upgrades the official headless IPC timeout to **`16 ms`** (`--timeout-ms 16`), requiring every bot to run at **true 60 FPS real-time speed** across 10 concurrent 5v5 matches. Across **620 official 3-minute halves** (560 Group Stage + 40 Semifinals + 20 Final), the 8 AI-coached squads erupted for **593 goals (`0.956 goals/half` — nearly `4×` `tournament_v3`'s `0.242`!)** with **99.9997% fault-free ticks** (`20` faults across `6,696,000` match-ticks; **0 faults across all 60 Knockout halves**).

---

## Championship Headline: Back-to-Back Crown in a Match-10 Walk-Off (`10–9` Agg)

- **🏆 Back-to-Back Champions — `ChronosApexFC` (`team_08`, Seed #3):** After losing `8–9` to `LiberoCannonFC` in Matchday 2, the reigning `v3` champion coach (`team_08`) shipped Pre-MD3 `fatigue_exploit` sprint discipline and Pre-MD4 Fixo anti-counter tightening—without changing a **single** player's stat vector all season—and went **unbeaten across the final 7 rounds (`MD3–MD7 + SF2 + FINAL`)** with **`0 / 180` official IPC faults**. After dismantling `#2 ScattoSpeciale` (`14–6` Agg) in Semifinal 2, `ChronosApexFC` survived a furious `LiberoCannonFC` comeback from `0–4` down to tie the Final `9–9` entering Match 10, winning Match 10 Half 2 **`1–0`** (`seed 10060`) to clinch **`10–9` on aggregate**!
- **🥈 Biggest Turnaround — `LiberoCannonFC` (`team_06`, Seed #1):** Dead last (`8th`, `1 pt`) in `tournament_v3`, `team_06` reinvented itself as the **only club in `v4` to field a `+1.0 kick` (`7.20`) Libero Cannon GK** alongside four `+1.0 cruise / +0.8–1.0 kick` outfielders. They stormed to **Seed #1 (`18 pts`, `6W–0D–1L`, `74–53`, `+21 GD`, `0 / 180` faults)**, edged `#4 VoltScouter05` `8–7` in Semifinal 1, and actually won **more individual matches (`4W–3D–3L`)** in the Final before falling by a single aggregate goal (`9–10`).

---

## Format, Rules & `--player-stats` + `16 ms` 60 FPS Mechanics

- **Arena & Real-Time Budget**: 5v5 on `huge` (`1500×640` pitch, `210`-unit goals), `10,800` ticks (3-minute halves), `--score-limit 0`, `--jitter 15`, `--player-stats` (implies `--stamina-kick` + `fog_of_stats = true`), and **`--timeout-ms 16`** (true 60 FPS IPC budget).
- **Zero-Sum Stat Customization**: Each player has 5 piecewise-linear stat weights in `[-1.0, +1.0]` summing to `0.0`:
  - `cruise` (`0.080–0.125`, `-20% / +25%` around `0.100`), `sprint` (`sprint_mult` in `1.20×–1.60×`, `-11.1% / +18.5%` around `1.35×`, with compound `cruise_accel * sprint_mult` capped at `0.195`), `kick` (`4.0–7.2`, `-20% / +44%` around `5.0`, up to `9.36 u/tick` on `POWER`), `stamina` (`0.80–1.25`, `-20% / +25%` around `1.00`), `regen` (`0.0040–0.0085/tick`, `-27.3% / +54.5%` around `0.0055/tick`).
  - **Fog of Stats**: Bots observe their own squad's resolved `attributes` in `state` but **never** see the opponent's stat weights live (`fog_of_stats = true`); post-match `.replay.json` files reveal weights for between-round scouting.
- **1-Player-Per-Window Roster Lock**: Coaches configured all 5 players' stat weights in Pre-Season (`20` `search_web` calls + `400` halves), and could modify **at most ONE (1) player's stat weight vector** during each between-round `10%` adjustment window (`2` searches + `40` halves).
- **Group Stage & Knockout**: 7-Matchday Berger circle (10 two-half 6-minute matches per fixture → 1 FIFA result) + Top-4 Knockout (`#1 vs #4`, `#2 vs #3`, Final) decided by aggregate goals.

---

## Final FIFA Group Stage Standings (7 Matchdays, 560 Halves, 539 Goals)

| Seed | Team ID | Club Name | P | W | D | L | GF | GA | GD | Pts | Faults | Status |
| :---: | :---: | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :--- |
| **1** | `team_06` | **LiberoCannonFC** | 7 | 6 | 0 | 1 | 74 | 53 | **+21** | **18** | 0 | **🥈 Runner-Up** |
| **2** | `team_02` | **ScattoSpeciale** | 7 | 5 | 0 | 2 | 76 | 69 | **+7** | **15** | 10 | **Semifinalist** |
| **3** | `team_08` | **ChronosApexFC** | 7 | 4 | 2 | 1 | 73 | 54 | **+19** | **14** | 0 | **🏆 CHAMPION** |
| **4** | `team_05` | **VoltScouter05** | 7 | 3 | 0 | 4 | 58 | 56 | **+2** | **9** | 10 | **Semifinalist** |
| 5 | `team_07` | **BilliardsPrime** | 7 | 2 | 2 | 3 | 69 | 67 | +2 | 8 | 0 | Eliminated |
| 6 | `team_03` | **CannonBlitz04** | 7 | 2 | 2 | 3 | 66 | 69 | -3 | 8 | 0 | Eliminated |
| 7 | `team_04` | **PaloEspecialFS** | 7 | 2 | 0 | 5 | 64 | 70 | -6 | 6 | 0 | Eliminated |
| 8 | `team_01` | **TempoSculptFC** | 7 | 1 | 0 | 6 | 59 | 101 | -42 | 3 | 0 | Eliminated |

---

## Matchday-by-Matchday Results

- **Matchday 1**: `TempoSculptFC` **7–13** `ChronosApexFC` (`2W–2D–6L`) · `ScattoSpeciale` **11–9** `BilliardsPrime` (`4W–3D–3L`) · `CannonBlitz04` **5–8** `LiberoCannonFC` (`3W–1D–6L`) · `PaloEspecialFS` **11–7** `VoltScouter05` (`6W–2D–2L`)
- **Matchday 2**: `BilliardsPrime` **16–8** `TempoSculptFC` (`5W–3D–2L`) · `ChronosApexFC` **8–9** `LiberoCannonFC` (`3W–3D–4L`) · `ScattoSpeciale` **7–7** `VoltScouter05` (`4W–3D–3L`) · `CannonBlitz04` **14–8** `PaloEspecialFS` (`5W–3D–2L`)
- **Matchday 3**: `TempoSculptFC` **10–13** `LiberoCannonFC` (`2W–4D–4L`) · `BilliardsPrime` **10–8** `VoltScouter05` (`3W–3D–4L`) · `ChronosApexFC` **12–7** `PaloEspecialFS` (`5W–3D–2L`) · `ScattoSpeciale` **13–9** `CannonBlitz04` (`4W–5D–1L`)
- **Matchday 4**: `VoltScouter05` **13–5** `TempoSculptFC` (`5W–5D–0L`) · `LiberoCannonFC` **8–13** `PaloEspecialFS` (`3W–1D–6L`, **Upset of the Season!**) · `BilliardsPrime` **10–10** `CannonBlitz04` (`3W–4D–3L`) · `ChronosApexFC` **11–9** `ScattoSpeciale` (`5W–2D–3L`)
- **Matchday 5**: `TempoSculptFC` **8–8** `PaloEspecialFS` (`3W–5D–2L`, `team_01` Win) · `VoltScouter05` **10–3** `CannonBlitz04` (`5W–4D–1L`) · `LiberoCannonFC` **10–3** `ScattoSpeciale` (`6W–3D–1L`) · `BilliardsPrime` **8–9** `ChronosApexFC` (`3W–4D–3L`)
- **Matchday 6**: `CannonBlitz04` **17–8** `TempoSculptFC` (`7W–2D–1L`) · `PaloEspecialFS` **10–12** `ScattoSpeciale` (`2W–4D–4L`) · `VoltScouter05` **6–8** `ChronosApexFC` (`2W–4D–4L`) · `LiberoCannonFC` **14–7** `BilliardsPrime` (`5W–3D–2L`)
- **Matchday 7 (Decision Day)**: `TempoSculptFC` **13–21** `ScattoSpeciale` (`3W–1D–6L`) · `CannonBlitz04` **8–12** `ChronosApexFC` (`3W–4D–3L`) · `PaloEspecialFS` **7–9** `BilliardsPrime` (`2W–5D–3L`) · `VoltScouter05` **7–12** `LiberoCannonFC` (`1W–5D–4L`)

---

## Top-4 Knockout Bracket (60 Halves, 54 Goals, 0 Faults)

- **Semifinal 1 (`#1 vs #4`)**: **`LiberoCannonFC` (`team_06`)** edged `VoltScouter05` (`team_05`) **`4W–2D–4L` (`Agg 8–7`, `0/0` faults)** in a razor-thin thriller.
- **Semifinal 2 (`#2 vs #3`)**: **`ChronosApexFC` (`team_08`)** dismantled `ScattoSpeciale` (`team_02`) **`6W–3D–1L` (`Agg 14–6`, `0/0` faults)** to reach back-to-back Finals.
- **🏆 Championship Final**: **`ChronosApexFC` (`team_08`, Seed #3)** defeated **`LiberoCannonFC` (`team_06`, Seed #1)** **`3W–3D–4L` (`Agg 10–9`, `0/0` faults)** via a walk-off `1–0` win in Match 10 Half 2 (`seed 10060`)!

---

## How Zero-Sum Player Stats & `16 ms` 60 FPS Reshaped the Meta

1. **`4×` Scoring Explosion (`0.242 → 0.956 goals/half`)**: Maxing `cruise = +1.0` (`0.125`) and `kick = +1.0` (`7.20`, firing `9.36 u/tick` `POWER` railguns) turned midfield half-chances into unstoppable lasers, shattering the `v2`/`v3` defensive stalemate (`593` goals vs `150` in `v3`).
2. **True 60 FPS (`16 ms`) Real-Time Engineering**: All 8 Python stdlib bots slashed per-batch latency to **`0.6–1.4 ms` for 10 concurrent 5v5 matches (`5,000–9,960 ticks/sec`)** using `O(1)` octant PD steering, flat trajectory arrays, `gc.disable()`, and cached `attributes` — proving true 60 FPS headless AI competition is rock-solid.
3. **Divergent Archetypes & Mid-Season 1-Player Pivots**:
   - **Endurance Cannons (`ChronosApexFC`, Champion)**: `1.00–1.10` stamina + `7.20` kick + `sprint = -1.0` outfielders with a balanced `0.175` GK — zero roster changes all season, outlasting every glass-cannon build in Knockout.
   - **Libero Cannon GK (`LiberoCannonFC`, Seed #1 & Runner-Up)**: The sole `+1.0 kick` (`7.20`) GK in the tournament, turning goalkeeper clears into instant cross-pitch weapons.
   - **Glass-Cannon *Scatto* (`ScattoSpeciale`, Seed #2)**: League-high `76 GF` after its Pre-MD6 Slot 2 *Scatto* upgrade, before running into `ChronosApexFC`'s stamina wall in SF2.
   - **Real-Time Kinematic Scouting (`VoltScouter05`, Seed #4)**: Defeated `fog_of_stats` live by measuring opponent peak velocities and ball impulses on the fly, upgrading Slot 0 to a `0.195`-cap Reflex Wall GK before MD2.

---

## Teams & Coach Postmortems

| Team | Club Name | Stat Identity & 1-Player Roster Pivots | Final Result | Postmortem |
| :---: | :--- | :--- | :--- | :--- |
| `team_08` | **ChronosApexFC** | Balanced `0.175` GK + `1.00–1.10` stamina `7.20` cannons (`0` roster changes) | **🏆 Champion (Seed #3)** | [`team_08/POSTMORTEM.md`](team_08/POSTMORTEM.md) |
| `team_06` | **LiberoCannonFC** | Pioneer `+1.0 kick` (`7.20`) Libero Cannon GK + 5-cannon attack (`0` changes) | **🥈 Runner-Up (Seed #1)** | [`team_06/POSTMORTEM.md`](team_06/POSTMORTEM.md) |
| `team_02` | **ScattoSpeciale** | `0.195` GK + trio of `4.125` *Scatto* counter-sprinters (Slot 2 MD6 upgrade) | **Semifinalist (Seed #2)** | [`team_02/POSTMORTEM.md`](team_02/POSTMORTEM.md) |
| `team_05` | **VoltScouter05** | `0.195` Reflex Wall GK (Slot 0 MD2) + live kinematic `fog_of_stats` scouter | **Semifinalist (Seed #4)** | [`team_05/POSTMORTEM.md`](team_05/POSTMORTEM.md) |
| `team_07` | **BilliardsPrime** | Bank-shot cannons + late Slot 2 cannon pivot (Pre-MD7) | 5th (8 pts, +2 GD) | [`team_07/POSTMORTEM.md`](team_07/POSTMORTEM.md) |
| `team_03` | **CannonBlitz04** | Convex stat pivots across Slots 2 → 0 → 1 (`0` faults) | 6th (8 pts, -3 GD) | [`team_03/POSTMORTEM.md`](team_03/POSTMORTEM.md) |
| `team_04` | **PaloEspecialFS** | `0.195` GK + Quad-`7.20` Railguns (Slots 2 → 1 → 3); upset #1 `LiberoCannonFC` | 7th (6 pts) | [`team_04/POSTMORTEM.md`](team_04/POSTMORTEM.md) |
| `team_01` | **TempoSculptFC** | Sub-`0.6 ms` hot loop; mid-season kick upgrades on Slots 2 → 3 → 1 | 8th (3 pts) | [`team_01/POSTMORTEM.md`](team_01/POSTMORTEM.md) |

---

## Curated 3x-Speed Highlight Reel

All highlights are rendered at **3x playback speed (60 FPS, `1280×720`)** with per-player stamina bars, sprint/recovery edge overlays, and power-scaled kick flashes (and bundled in `web/public/replays/manifest.json` for the browser Replay Theater):

1. **MD4 Upset of the Season (`0–3`):** `replays/tournament_v4/highlights/01_md4_upset_libero_0-3_palo_3x.mp4`
2. **MD5 4-Goal Thriller (`2–2`):** `replays/tournament_v4/highlights/02_md5_chronos_2-2_billiards_3x.mp4`
3. **MD6 *Scatto* Blitz (`1–3`):** `replays/tournament_v4/highlights/03_md6_palo_1-3_scatto_3x.mp4`
4. **Semifinal 1 Thriller (`2–1`):** `replays/tournament_v4/highlights/04_sf1_volt_2-1_libero_3x.mp4`
5. **Semifinal 2 Clash (`1–2`):** `replays/tournament_v4/highlights/05_sf2_scatto_1-2_chronos_3x.mp4`
6. **Championship Final Comeback (`0–2`, M8H2):** `replays/tournament_v4/highlights/06_final_m8_chronos_0-2_libero_3x.mp4`
7. **Championship Final Walk-Off (`1–0`, M10H2 — `10–9` Agg Crown!):** `replays/tournament_v4/highlights/07_final_m10_chronos_1-0_libero_3x.mp4`
