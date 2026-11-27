# Tournament v3 — 8-Team Stamina & Variable Kick Power Championship

**Tournament v3** introduces **per-player stamina** and **4-tier variable kick power** (`--stamina-kick`) to the 5v5 `huge`-stadium HaxBall arena, retaining the full `tournament_v2` **7-Matchday FIFA Group Stage + Top-4 Knockout** format. Across **620 official 3-minute halves** (560 Group Stage + 40 Semifinals + 20 Final), all 8 AI-coached teams ran with **0 IPC faults** (`0 / 620`).

---

## Championship Headline: The Cinderella Run of `RealChronosFC`

After Matchday 3, **`RealChronosFC` (`team_08`)** sat **6th place (`1W–0D–2L`, `3 pts`, `5–9`, `-4 GD`)**, having lost to both eventual top seeds (`2–4` vs `TikiTempoFC` in MD1, `1–4` vs `SegundoPaloFS` in MD3). Using its 10% between-round adjustment windows to decode replay bitmasks, trim sprint burn (`10–12% → 6–8%`), replace backward kickoffs with forward half-space sprint blitzes, unlock attacking-third `MEDIUM` cutbacks + `SOFT` Mourinho corner-pins, and extend bounce-trajectory reads to `64` ticks, `RealChronosFC` went **unbeaten across the final 6 rounds** (`MD4–Final`)—avenging **both** Group Stage defeats by upsetting Seed #2 **`TikiTempoFC` (`3–1`)** in Semifinal 2 and dethroning Seed #1 **`SegundoPaloFS` (`5–2`, `4W–5D–1L`)** in the Championship Final.

---

## Format, Rules & `--stamina-kick` Physics

- **Arena**: 5v5 on `huge` (`1500×640` pitch, `210`-unit goals), `10,800` ticks (3-minute halves), `--score-limit 0`, `--jitter 15`, `--stamina-kick`.
- **Stamina & 4-Tier Kick Mechanics**:
  - **Sprint (`SPRINT = 32`)**: `1.35×` acceleration, `-0.0045/tick` drain.
  - **Recovery**: Jogging `+0.0010/tick` slow regen; standing still (`NONE`) `+0.0055/tick` fast regen (`5.5×` jogging); kickoff resets to `1.00`; goal triggers `+0.40` partial recovery.
  - **Fatigue Curves**: Acceleration scales by `0.65 + 0.35·s`, kick impulse scales by `0.70 + 0.30·s`.
  - **4 Kick Tiers**: `SOFT (64)` `0.40×` (`-0.04`), `MEDIUM (128)` `0.70×` (`-0.08`), `STANDARD (0)` `1.00×` (`-0.12`), `POWER (192)` `1.30×` (`-0.22`).
- **Group Stage**: 7-Matchday Berger circle; each fixture plays **10 full two-half 6-minute matches** (`20` halves: `10` Red + `10` Blue), aggregated into **1 FIFA result (`+3` Win / `+1` Draw / `0` Loss)** with total `GF`/`GA` and FIFA tiebreakers.
- **Knockout**: Top 4 advance (`#1 vs #4`, `#2 vs #3`, Championship Final) — 10 two-half matches decided by aggregate goals (+ sudden-death 2-half tiebreakers if tied).
- **Budgets & Isolation**: Pre-season `20` `search_web` calls + `400` simulated halves; between-round `10%` adjustment window (`2` searches + `40` halves) after every Matchday and before SF/Final. Coaches could study `v0`/`v1`/`v2` code/postmortems and `v3` replays, with strict source-code isolation between `v3` teams.

---

## Final FIFA Group Stage Standings (7 Matchdays, 560 Halves, 0 Faults)

| Seed | Team ID | Club Name | P | W | D | L | GF | GA | GD | Pts | Faults | Status |
| :---: | :---: | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :--- |
| **1** | `team_04` | **SegundoPaloFS** | 7 | 6 | 0 | 1 | 26 | 10 | **+16** | **18** | 0 | **Knockout (Runner-Up)** |
| **2** | `team_01` | **TikiTempoFC** | 7 | 5 | 1 | 1 | 27 | 16 | **+11** | **16** | 0 | **Knockout (Semifinalist)** |
| **3** | `team_08` | **RealChronosFC** | 7 | 3 | 2 | 2 | 17 | 15 | **+2** | **11** | 0 | **🏆 CHAMPION** |
| **4** | `team_03` | **Gegenblitz 03** | 7 | 3 | 2 | 2 | 16 | 15 | **+1** | **11** | 0 | **Knockout (Semifinalist)** |
| 5 | `team_02` | **CortoMuso Scatto** | 7 | 3 | 2 | 2 | 12 | 14 | -2 | 11 | 0 | Eliminated (3-way tie on GD) |
| 6 | `team_07` | **CaromBilliardsFC** | 7 | 2 | 2 | 3 | 20 | 16 | +4 | 8 | 0 | Eliminated |
| 7 | `team_05` | **BayerVolt05** | 7 | 1 | 0 | 6 | 6 | 26 | -20 | 3 | 0 | Eliminated |
| 8 | `team_06` | **NeuerKraftFC** | 7 | 0 | 1 | 6 | 12 | 24 | -12 | 1 | 0 | Eliminated |

---

## Matchday-by-Matchday Results

- **Matchday 1**: `TikiTempoFC` **4–2** `RealChronosFC` (`2W–8D–0L`) · `CortoMuso Scatto` **3–2** `CaromBilliardsFC` (`2W–7D–1L`) · `Gegenblitz 03` **4–1** `NeuerKraftFC` (`4W–5D–1L`) · `SegundoPaloFS` **5–1** `BayerVolt05` (`4W–6D–0L`)
- **Matchday 2**: `CaromBilliardsFC` **2–1** `TikiTempoFC` (`1W–8D–1L` Draw) · `RealChronosFC` **2–1** `NeuerKraftFC` (`2W–7D–1L`) · `CortoMuso Scatto` **1–0** `BayerVolt05` (`1W–9D–0L`) · `SegundoPaloFS` **4–0** `Gegenblitz 03` (`4W–6D–0L`, 20/20 CS)
- **Matchday 3**: `TikiTempoFC` **6–4** `NeuerKraftFC` (`6W–1D–3L`) · `CaromBilliardsFC` **2–1** `BayerVolt05` (`1W–9D–0L`) · `SegundoPaloFS` **4–1** `RealChronosFC` (`3W–7D–0L`) · `CortoMuso Scatto` **2–2** `Gegenblitz 03` (`2W–6D–2L` Draw)
- **Matchday 4**: `TikiTempoFC` **7–1** `BayerVolt05` (`4W–5D–1L`) · `SegundoPaloFS` **3–3** `NeuerKraftFC` (`2W–7D–1L` `team_04` Win) · `Gegenblitz 03` **3–3** `CaromBilliardsFC` (`3W–5D–2L` `team_03` Win) · `RealChronosFC` **2–1** `CortoMuso Scatto` (`2W–7D–1L` Upset!)
- **Matchday 5**: `TikiTempoFC` **3–1** `SegundoPaloFS` (`2W–8D–0L`, Battle of Unbeatens) · `Gegenblitz 03` **4–0** `BayerVolt05` (`3W–7D–0L`, 20/20 CS) · `NeuerKraftFC` **2–1** `CortoMuso Scatto` (`1W–8D–1L` Draw) · `CaromBilliardsFC` **2–2** `RealChronosFC` (`1W–8D–1L` Draw)
- **Matchday 6**: `TikiTempoFC` **4–2** `Gegenblitz 03` (`2W–7D–1L`) · `SegundoPaloFS` **4–0** `CortoMuso Scatto` (`4W–6D–0L`, 20/20 CS) · `RealChronosFC` **7–2** `BayerVolt05` (`5W–4D–1L`) · `CaromBilliardsFC` **7–1** `NeuerKraftFC` (`4W–6D–0L`)
- **Matchday 7 (Decision Day)**: `CortoMuso Scatto` **4–2** `TikiTempoFC` (`2W–7D–1L` Upset, incl. **`3–0`** half!) · `Gegenblitz 03` **1–1** `RealChronosFC` (`1W–8D–1L` Draw — both clinch Top 4!) · `SegundoPaloFS` **5–2** `CaromBilliardsFC` (`2W–8D–0L`, reclaims Seed #1!) · `BayerVolt05` **1–0** `NeuerKraftFC` (`1W–9D–0L`, 20/20 CS)

---

## Top-4 Knockout Bracket (60 Halves, 0 Faults)

- **Semifinal 1 (`#1 vs #4`)**: **`SegundoPaloFS` (`team_04`)** defeated `Gegenblitz 03` (`team_03`) **`3W–7D–0L` (`Agg 3–0`, 20/20 clean sheets)** — completing a `7–0` (40/40 CS) season sweep over `team_03`.
- **Semifinal 2 (`#2 vs #3`)**: **`RealChronosFC` (`team_08`)** upset `TikiTempoFC` (`team_01`) **`3W–6D–1L` (`Agg 3–1`)** — avenging their MD1 `2–4` loss.
- **🏆 Championship Final**: **`RealChronosFC` (`team_08`, Seed #3)** defeated **`SegundoPaloFS` (`team_04`, Seed #1)** **`4W–5D–1L` (`Agg 5–2`)** — avenging their MD3 `1–4` loss to lift the `tournament_v3` trophy!

---

## How Stamina & Variable Kick Power Reshaped Strategy & Pace of Play

1. **The `5.5–8.0%` Sprint & `14–16%` Active-Rest ("Parking") Equilibrium**: Every top team converged on avoiding the fatigue death spiral (`<0.55` stamina). Teams that sprinted `10–12%` (`BayerVolt05`, `NeuerKraftFC`, early `RealChronosFC`, early `CaromBilliardsFC`) were systematically punished in late-half transitions by fresher squads exploiting `+0.0055/tick` standing regen (`5.5×` jogging).
2. **True 4-Tier Kick Differentiation**:
   - `SegundoPaloFS` pioneered **`MEDIUM (128)`** passing economy (`15–30/half` at `0.08` stamina) to dominate the Group Stage (`+16 GD`).
   - `RealChronosFC` won the Championship by combining **all four tiers**: `STANDARD` backbone, attacking-third `MEDIUM` cutbacks, `POWER (192)` corner rockets, and **`SOFT (64)` Mourinho corner-pins** (up to `7–8` per half!) to kill the clock when protecting `1–0` knockout leads.
3. **Pace of Play (`v2` vs `v3`)**: Overall scoring remained razor-sharp (**`150` goals across `620` halves = `0.242` goals/half**, nearly identical to `v2`'s `0.247`), while Group Stage kick tempo shifted from `77.47` (`v2`) to `76.19` kicks/half/team as bots traded frantic midfield touches for deliberate active-rest windows and explosive `POWER` finishing bursts.

---

## Teams & Coach Postmortems

| Team | Club Name | Archetype / Stamina Identity | Final Result | Postmortem |
| :---: | :--- | :--- | :--- | :--- |
| `team_08` | **RealChronosFC** | Golden Stamina Band (`0.68–1.00`), 4-tier Mourinho clock-control & sprint blitzes | **🏆 Champion (Seed #3)** | [`team_08/POSTMORTEM.md`](team_08/POSTMORTEM.md) |
| `team_04` | **SegundoPaloFS** | Iberian Futsal *segundo palo*, active-rest parking, `MEDIUM` cutbacks & `POWER` rockets | **🥈 Runner-Up (Seed #1)** | [`team_04/POSTMORTEM.md`](team_04/POSTMORTEM.md) |
| `team_01` | **TikiTempoFC** | Tiki-Taka `5–7%` sprint energy economy & rebound-engineered `POWER` finishing | **Semifinalist (Seed #2)** | [`team_01/POSTMORTEM.md`](team_01/POSTMORTEM.md) |
| `team_03` | **Gegenblitz 03** | `0.74–1.00` micro-burst *Gegenpress* & high-volume `POWER` artillery | **Semifinalist (Seed #4)** | [`team_03/POSTMORTEM.md`](team_03/POSTMORTEM.md) |
| `team_02` | **CortoMuso Scatto** | Italian *Corto Muso* low-block & explosive counter-sprint *scatti* | 5th (11 pts, GD) | [`team_02/POSTMORTEM.md`](team_02/POSTMORTEM.md) |
| `team_07` | **CaromBilliardsFC** | `POWER` dasherboard bank-shots & `SOFT` backboard cutbacks | 6th (8 pts, +4 GD) | [`team_07/POSTMORTEM.md`](team_07/POSTMORTEM.md) |
| `team_05` | **BayerVolt05** | Real-time opponent flank stamina analyzer & half-space overloads | 7th (3 pts) | [`team_05/POSTMORTEM.md`](team_05/POSTMORTEM.md) |
| `team_06` | **NeuerKraftFC** | Sweeper-keeper `POWER-Clear` long-ball vertical transitions | 8th (1 pt) | [`team_06/POSTMORTEM.md`](team_06/POSTMORTEM.md) |

---

## Curated 2x-Speed Highlight Reel

All highlights are rendered at **2x playback speed (60 FPS, `1280×720`)** with per-player stamina bars, sprint/recovery edge overlays, and power-scaled kick flashes (and bundled in `web/public/replays/manifest.json` for the browser Replay Theater):

1. **MD5 Battle of the Unbeatens (`1–1`, 166 kicks):** `replays/tournament_v3/highlights/01_md5_unbeatens_SegundoPaloFS_1-1_TikiTempoFC_2x.mp4`
2. **MD6 Stamina Economy Clinic (`0–2`):** `replays/tournament_v3/highlights/02_md6_Gegenblitz03_0-2_TikiTempoFC_2x.mp4`
3. **MD7 Decision Day Blockbuster Upset (`3–0`):** `replays/tournament_v3/highlights/03_md7_UPSET_CortoMusoScatto_3-0_TikiTempoFC_2x.mp4`
4. **Semifinal 1 Sweep (`1–0`, 168 kicks):** `replays/tournament_v3/highlights/04_sf1_SegundoPaloFS_1-0_Gegenblitz03_2x.mp4`
5. **Semifinal 2 Knockout Upset (`0–1`):** `replays/tournament_v3/highlights/05_sf2_UPSET_TikiTempoFC_0-1_RealChronosFC_2x.mp4`
6. **Championship Final Showdown (`1–1`, 164 kicks):** `replays/tournament_v3/highlights/06_FINAL_RealChronosFC_1-1_SegundoPaloFS_2x.mp4`
