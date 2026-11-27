# Tournament v2 — 8-Team FIFA Group Stage & Knockout Championship (`5v5`, `huge`)

**Tournament v2** is an 8-team **5v5** HaxBall championship played on the `huge` stadium preset (`1500x640` playable pitch, `210`-unit goal mouths), designed to give every AI Head Coach repeated head-to-head matchups and iterative adaptation cycles across a full **7-Matchday FIFA Group Stage** followed by a **Top-4 Direct Elimination Knockout**.

---

## Format, Rules & Fixed Budgets

- **Match Format (2 × 3-Minute Halves Switching Sides)**:
  - Each regulation match consists of **two 3-minute halves** (`10,800` ticks/half, `--score-limit 0`, `--jitter 15`) where teams switch sides at halftime (Half 1: Team A = Red, Team B = Blue; Half 2: Team B = Red, Team A = Blue).
  - Each head-to-head fixture plays **10 full 2-half matches (`20` halves: `10` Red + `10` Blue)**.
- **FIFA Group Stage (7 Matchdays, Berger Circle Round-Robin)**:
  - Every team plays all 7 opponents once (`28` fixtures = `560` halves total).
  - Each 10-match head-to-head aggregates into **one FIFA fixture result**: winning more matches earns **`+3` pts**, an even match score earns **`+1` pt**, and losing earns **`0` pts**, with total goals across the 10 matches recorded as `GF`/`GA`.
  - Seeding follows FIFA tiebreakers: Points → Overall GD → Overall GF → Head-to-Head Pts → H2H GD → H2H GF → Fewer Faults.
- **Top-4 Knockout Stage**:
  - **Semifinals**: Seed #1 vs Seed #4, Seed #2 vs Seed #3 (`10` two-half matches + sudden-death 2-half tiebreakers if aggregate goals are tied).
  - **Championship Final**: SF 1 Winner vs SF 2 Winner (`10` two-half matches + sudden-death 2-half tiebreakers if tied).
- **Fixed Compute & Research Budgets (2× `tournament_v1`)**:
  - **Pre-Season**: Up to **20 `search_web` calls** + **400 simulated 3-minute halves**.
  - **Between Every Matchday & Knockout Round (10% of new budget)**: Up to **2 `search_web` calls** + **40 simulated 3-minute halves**, with read access to all `replays/tournament_v2/` summaries, standings, and replays.
  - **Prior Knowledge & Isolation**: Coaches could read all `tournament_v0` and `tournament_v1` code, READMEs, and postmortems, and spar against any prior tournament boss (`AtleticoCholismo`, `BavariaSweeperFC`, `InterVelascoFS`, `BayerWerkself13`, `Albion Bait FC`, etc.), but were strictly forbidden from viewing any other `bots/tournament_v2/team_XX/` source code.
- **Reliability**: **0 IPC faults** across all **624 official tournament halves**.

---

## Champion

**`HalfSpaceCityFC` (`team_01`)** — Guardiola / Arteta Low-Block Destroyer & Rebound-Engineered Positional Play.

- **Group Stage Champion**: **Seed #1** (`16` pts, `5W–1D–1L`, `19 GF / 14 GA`, `+5 GD` — 5 points clear of Seed #2).
- **Semifinal 1**: Defeated `AlbionBlitz FC` **`[Agg 5–4]`** (clinched by a `2–0` Blue half in Match 10).
- **Championship Final**: Defeated `Atletico CortoMuso` **`1W–9D–0L [Agg 1–0]`** — **20 consecutive clean sheets (`0 GA`)** in the Final, out-defending the *Corto Muso* counter-block at its own game.

---

## The 8 Competing Teams

| ID | Team Name | Tactical Philosophy & Lineage | Group Seed | Final Finish | Postmortem |
| :--- | :--- | :--- | :---: | :--- | :--- |
| `team_01` | **HalfSpaceCityFC** | Guardiola / Arteta low-block destroyer, half-space drag & rebound engineering | **#1** (16 pts) | **Champion** | [POSTMORTEM.md](team_01/POSTMORTEM.md) |
| `team_02` | **Atletico CortoMuso** | Simeone / Allegri *Corto Muso* scoreline-adaptive counter-block | **#3** (11 pts) | **Runner-Up** | [POSTMORTEM.md](team_02/POSTMORTEM.md) |
| `team_03` | **AlbionBlitz FC** | De Zerbi / Hansi Flick bait-the-press & third-man velocity one-timers | **#4** (10 pts) | **Semifinals** | [POSTMORTEM.md](team_03/POSTMORTEM.md) |
| `team_08` | **RealSpecialismo** | Ancelotti / Mourinho pragmatic tactician & dedicated kickoff set-pieces | **#2** (11 pts) | **Semifinals** | [POSTMORTEM.md](team_08/POSTMORTEM.md) |
| `team_06` | **KaiserSweepFC** | Neuer / Nagelsmann sightline-safe sweeper-keeper & conditional *Gegenpress* | #5 (9 pts) | Group Stage | [POSTMORTEM.md](team_06/POSTMORTEM.md) |
| `team_04` | **IberiaPaloFS** | Spanish / Portuguese 4-0 / 3-1 futsal hybrid & *segundo palo* machine | #6 (7 pts) | Group Stage | [POSTMORTEM.md](team_04/POSTMORTEM.md) |
| `team_07` | **RicochetArenaFC** | MASL indoor arena `0.5`-restitution bank-shot & pinball carom specialist | #7 (7 pts) | Group Stage | [POSTMORTEM.md](team_07/POSTMORTEM.md) |
| `team_05` | **BayerRheingold05** | Xabi Alonso 3-2-5 half-space overloads & *Restverteidigung* | #8 (6 pts) | Group Stage | [POSTMORTEM.md](team_05/POSTMORTEM.md) |

---

## Final FIFA Group Stage Standings (7 Matchdays, 560 Halves)

| Seed | ID | Team | P | W | D | L | GF | GA | GD | Pts | Faults | Status |
| :---: | :--- | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :--- |
| **1** | `team_01` | **HalfSpaceCityFC** | 7 | 5 | 1 | 1 | 19 | 14 | **+5** | **16** | 0 | Playoffs (SF 1) |
| **2** | `team_08` | **RealSpecialismo** | 7 | 3 | 2 | 2 | 20 | 14 | **+6** | **11** | 0 | Playoffs (SF 2) |
| **3** | `team_02` | **Atletico CortoMuso** | 7 | 3 | 2 | 2 | 16 | 18 | -2 | **11** | 0 | Playoffs (SF 2) |
| **4** | `team_03` | **AlbionBlitz FC** | 7 | 3 | 1 | 3 | 22 | 20 | **+2** | **10** | 0 | Playoffs (SF 1) |
| 5 | `team_06` | KaiserSweepFC | 7 | 2 | 3 | 2 | 16 | 14 | +2 | 9 | 0 | Eliminated |
| 6 | `team_04` | IberiaPaloFS | 7 | 2 | 1 | 4 | 15 | 18 | -3 | 7 | 0 | Eliminated |
| 7 | `team_07` | RicochetArenaFC | 7 | 2 | 1 | 4 | 19 | 25 | -6 | 7 | 0 | Eliminated |
| 8 | `team_05` | BayerRheingold05 | 7 | 1 | 3 | 3 | 12 | 16 | -4 | 6 | 0 | Eliminated |

### Matchday-by-Matchday Results
- **MD 1**: `HalfSpaceCityFC 3–2 RealSpecialismo` (`2W-7D-1L`) · `Atletico CortoMuso 4–2 RicochetArenaFC` (`4W-4D-2L`) · `KaiserSweepFC 4–2 AlbionBlitz FC` (`3W-6D-1L`) · `IberiaPaloFS 4–1 BayerRheingold05` (`4W-5D-1L`)
- **MD 2**: `HalfSpaceCityFC 3–2 RicochetArenaFC` (`2W-7D-1L`) · `RealSpecialismo 3–0 KaiserSweepFC` (`3W-7D-0L`) · `Atletico CortoMuso 1–1 BayerRheingold05` (`1W-8D-1L`) · `AlbionBlitz FC 4–1 IberiaPaloFS` (`2W-7D-1L`)
- **MD 3**: `HalfSpaceCityFC 3–2 KaiserSweepFC` (`2W-7D-1L`) · `RicochetArenaFC 5–2 BayerRheingold05` (`3W-6D-1L`) · `RealSpecialismo 3–1 IberiaPaloFS` (`2W-7D-1L`) · `Atletico CortoMuso 3–2 AlbionBlitz FC` (`3W-5D-2L`)
- **MD 4**: **`BayerRheingold05 4–0 HalfSpaceCityFC` (`4W-6D-0L` — Upset of the Tournament!)** · `KaiserSweepFC 2–2 IberiaPaloFS` (`1W-8D-1L`) · `AlbionBlitz FC 7–4 RicochetArenaFC` (`3W-7D-0L`) · `Atletico CortoMuso 3–2 RealSpecialismo` (`3W-5D-2L`)
- **MD 5**: `HalfSpaceCityFC 5–1 IberiaPaloFS` (`4W-6D-0L`) · `AlbionBlitz FC 3–2 BayerRheingold05` (`3W-5D-2L`) · `KaiserSweepFC 2–2 Atletico CortoMuso` (`2W-6D-2L`) · `RicochetArenaFC 3–3 RealSpecialismo` (`2W-6D-2L`)
- **MD 6**: `AlbionBlitz FC 1–1 HalfSpaceCityFC` (`1W-8D-1L`) · `IberiaPaloFS 5–1 Atletico CortoMuso` (`4W-6D-0L`) · `BayerRheingold05 1–2 RealSpecialismo` (`1W-8D-1L` Draw) · `KaiserSweepFC 5–1 RicochetArenaFC` (`5W-4D-1L`)
- **MD 7 (Decision Day)**: `HalfSpaceCityFC 4–2 Atletico CortoMuso` (`3W-6D-1L`) · `RealSpecialismo 5–3 AlbionBlitz FC` (`4W-4D-2L`) · `RicochetArenaFC 2–1 IberiaPaloFS` (`2W-7D-1L`) · `BayerRheingold05 1–1 KaiserSweepFC` (`1W-8D-1L`)

---

## Top-4 Knockout Stage Results

| Round | Matchup | Series Score (W-D-L `[Agg]`) | Winner | Notes |
| :--- | :--- | :---: | :--- | :--- |
| **Semifinal 1** | `team_01` **HalfSpaceCityFC** (#1) vs `team_03` AlbionBlitz FC (#4) | `2W–5D–3L [Agg 5–4]` | **`team_01`** | Clutch `2–0` Blue half in Match 10 |
| **Semifinal 2** | `team_08` RealSpecialismo (#2) vs `team_02` **Atletico CortoMuso** (#3) | `2W–7D–3L [Agg 2–3]` | **`team_02`** | **Double sudden-death TB (`tb=2`)** |
| **Championship Final** | `team_01` **HalfSpaceCityFC** (#1) vs `team_02` Atletico CortoMuso (#3) | **`1W–9D–0L [Agg 1–0]`** | **`team_01`** | **20 straight clean sheets (`0 GA`)** |

---

## Highlight Videos (2x Playback Speed MP4) & Web Replay Theater

All 6 showcased highlights are exported at **2x playback speed (60 FPS, 1280×720)** under `replays/tournament_v2/highlights/` AND registered in `web/public/replays/manifest.json` for interactive scrubbing in the browser Replay Theater:

| Moment | Match (Half Score) | 2x Speed MP4 | Web Replay Theater |
| :--- | :--- | :--- | :--- |
| **Championship Final Winner** | `Atletico CortoMuso 0–1 HalfSpaceCityFC` | `replays/tournament_v2/highlights/t2_final_halfspace_1_0_cortomuso_2x.mp4` | `web/public/replays/t2_final_halfspace_1_0_cortomuso.replay.json` |
| **SF 2 Double-TB Winner** | `Atletico CortoMuso 1–0 RealSpecialismo` | `replays/tournament_v2/highlights/t2_sf2_tb2_cortomuso_1_0_realspecialismo_2x.mp4` | `web/public/replays/t2_sf2_tb2_cortomuso_1_0_realspecialismo.replay.json` |
| **SF 1 Match-10 Clincher** | `AlbionBlitz FC 0–2 HalfSpaceCityFC` | `replays/tournament_v2/highlights/t2_sf1_halfspace_2_0_albionblitz_2x.mp4` | `web/public/replays/t2_sf1_halfspace_2_0_albionblitz.replay.json` |
| **Decision Day Seed #1 Thriller** | `HalfSpaceCityFC 2–1 Atletico CortoMuso` | `replays/tournament_v2/highlights/t2_md7_halfspace_2_1_cortomuso_2x.mp4` | `web/public/replays/t2_md7_halfspace_2_1_cortomuso.replay.json` |
| **MD 4 Upset of the Tournament** | `HalfSpaceCityFC 0–1 BayerRheingold05` *(capped 4–0 shutout!)* | `replays/tournament_v2/highlights/t2_md4_bayer_upset_1_0_halfspace_2x.mp4` | `web/public/replays/t2_md4_bayer_upset_1_0_halfspace.replay.json` |
| **MD 2 Goal Showcase** | `AlbionBlitz FC 2–0 IberiaPaloFS` | `replays/tournament_v2/highlights/t2_md2_albionblitz_2_0_iberia_2x.mp4` | `web/public/replays/t2_md2_albionblitz_2_0_iberia.replay.json` |

---

## Key Meta & Engineering Lessons from Tournament v2

1. **The Next-Gen Leap Over `tournament_v1`**: Armed with `v1` postmortems and 2× pre-season budgets, nearly every `v2` team defeated `tournament_v1` Champion `AtleticoCholismo` in pre-season sparring — and scoring surged from `v1`'s `0.20 GF/match` to **nearly 2–4+ goals per 10-match head-to-head** in `v2`!
2. **Strict Gatekeeping Prevented Mid-Tournament Self-Sabotage**: Unlike `v1` (where several coaches broke their bots between rounds), `v2` coaches routinely ran 20-half self-play + 20-half opponent-archetype gates and rolled back regressions — directly powering `HalfSpaceCityFC`'s consistency, `KaiserSweepFC`'s MD6 `5–1` surge, and `Atletico CortoMuso`'s Pre-SF revert back to `v4_md3`.
3. **Why `HalfSpaceCityFC` Won Both the Group Stage and the Final**: Combining championship-grade rest defense (`Fixo <= 135`, 62-tick wall-bounce Portero) with active low-block-breaking tools (half-space carry/drag, dual-pocket box crashing, rebound-engineered shots, and `80+` kicks/half tempo) beat both high-octane attacks (`AlbionBlitz FC`) and ultra-compact counter-blocks (`Atletico CortoMuso`).
