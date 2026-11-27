# Tournament v1 — 16-Team Heuristic Coach Championship (`5v5`, `huge`)

**Tournament v1** is a 16-team, 4-round single-elimination **5v5** HaxBall tournament played on the `huge` stadium preset (`1500x640` playable pitch, `210`-unit goal mouths, 180-second / `10,800`-tick matches).

Unlike `tournament_v0` (which compared RL policies against hand-crafted heuristics), every team in `tournament_v1` is a pure-heuristic Python bot designed, researched, and coached by an independent AI Head Coach agent.

---

## Format, Rules & Fixed Budgets

- **Engine & Protocol**: Headless batched stdio NDJSON IPC (`haxball-cli ipc-match --preset huge --team-size 5 --max-ticks 10800 --timeout-ms 250`).
- **Pre-Tournament Preparation Budget (identical for all 16 coaches)**:
  - **Web Research**: Up to **10** web searches on real-world soccer, futsal, or indoor arena tactics.
  - **Simulations**: Up to **200** evaluation matches (coaches were encouraged to mix self-play against earlier snapshots with sparring against `tournament_v0` bots and built-in baselines).
  - **Code Isolation**: Coaches could inspect `bots/tournament_v0/` as a starting reference, but were strictly forbidden from viewing any other `bots/tournament_v1/team_XX/` source code.
- **Between-Round Scouting & Refinement Budget (10% of initial budget)**:
  - Advancing coaches received full read access to all replays and match telemetry (`round_summary.json`) from the prior round across the entire bracket.
  - **1** additional web search + **20** additional simulation matches between each round to scout upcoming opponents and adapt their strategy.
- **Tie Format**:
  - **Rounds 1–3 (R16, QF, SF)**: 10 regulation matches per tie (5 as Red + 5 as Blue on identical paired seeds). Tied ties triggered 2-match (1 Red + 1 Blue) sudden-death tiebreakers until a winner emerged.
  - **Round 4 (Championship Final)**: 20 regulation matches (10 as Red + 10 as Blue).
  - **Zero Faults**: Every single match across all 4 rounds completed with `0` IPC timeouts or protocol faults.

---

## Champion

**`AtleticoCholismo` (`team_08`)** — coached with a Diego Simeone-inspired compact defensive mid/low block, touchline pressing traps, and clinical counter-attacking transitions.

- **Tournament Record**: **4–0 in ties** (`11W–42D–3L` across 56 total matches, **11 GF / 3 GA**, `0.054 GA/match`).
- **Defensive Dominance**: Conceded only **1 goal across its final 44 matches** (QF, SF, and Final combined) and shut out `BavariaSweeperFC` `2–0` across the 20-match Championship Final, winning once as Red (`1–0`) and once as Blue (`1–0`).

---

## The 16 Competing Teams

| Seed / ID | Team Name | Tactical Philosophy & Research Inspiration | Best Finish | Postmortem |
| :--- | :--- | :--- | :--- | :--- |
| `team_01` | **AtleticoTriangulo** | Futsal 3-1 Pivot & *Juego de Posición* triangular passing networks | Round of 16 | [POSTMORTEM.md](team_01/POSTMORTEM.md) |
| `team_02` | **SturmPress FC** | Jürgen Klopp *Gegenpressing* & 1-2-1 diamond counter-pressing | Round of 16 | [POSTMORTEM.md](team_02/POSTMORTEM.md) |
| `team_03` | **GrandeCatenaccio** | Classic Italian *Catenaccio*, sweeper cover & direct vertical counters | Round of 16 | [POSTMORTEM.md](team_03/POSTMORTEM.md) |
| `team_04` | **Dynamo Carom** | Futsal 4-0 fluid rotation & deliberate wall/corner carom passes | Round of 16 | [POSTMORTEM.md](team_04/POSTMORTEM.md) |
| `team_05` | **OranjeTotaalFC** | Cruyffian Total Futsal 1-2-1 with positional interchanging | Quarterfinals | [POSTMORTEM.md](team_05/POSTMORTEM.md) |
| `team_06` | **BavariaSweeperFC** | Guardiola / Manuel Neuer aggressive Sweeper-Keeper & high defensive line | **Runner-Up (Final)** | [POSTMORTEM.md](team_06/POSTMORTEM.md) |
| `team_07` | **AtleticoLoco** | Marcelo Bielsa man-oriented pressing & wing-play overloads | Round of 16 | [POSTMORTEM.md](team_07/POSTMORTEM.md) |
| `team_08` | **AtleticoCholismo** | Diego Simeone compact low/mid-block, touchline traps & vertical counters | **Champion** | [POSTMORTEM.md](team_08/POSTMORTEM.md) |
| `team_09` | **Albion Bait FC** | Roberto De Zerbi bait-the-press buildup & third-man wall-pass transitions | Round of 16 | [POSTMORTEM.md](team_09/POSTMORTEM.md) |
| `team_10` | **InterVelascoFS** | Jesús Velasco Spanish Futsal 2-2 Box & *segundo palo* (far-post) tap-ins | **Semifinals** | [POSTMORTEM.md](team_10/POSTMORTEM.md) |
| `team_11` | **GingaFutsal** | Brazilian *Joga Bonito*, short *tabelinha* (give-and-go) combinations | Round of 16 | [POSTMORTEM.md](team_11/POSTMORTEM.md) |
| `team_12` | **SpecialOneFC** | José Mourinho pragmatic mid-block & scoreline-adaptive game management | Round of 16 | [POSTMORTEM.md](team_12/POSTMORTEM.md) |
| `team_13` | **BayerWerkself13** | Xabi Alonso 3-2-5 half-space overloads & *Restverteidigung* (rest defense) | **Semifinals** | [POSTMORTEM.md](team_13/POSTMORTEM.md) |
| `team_14` | **DeaBergamoFC** | Gian Piero Gasperini Atalanta man-marking press & wingback surges | Quarterfinals | [POSTMORTEM.md](team_14/POSTMORTEM.md) |
| `team_15` | **LisboaCincoFC** | Jorge Braz Portuguese Futsal 4-0 / 1-2-1 hybrid rotations | Quarterfinals | [POSTMORTEM.md](team_15/POSTMORTEM.md) |
| `team_16` | **DasherboardDynamo** | MASL indoor arena dasherboard bank-passes & wall rebounds | Quarterfinals | [POSTMORTEM.md](team_16/POSTMORTEM.md) |

---

## Full 4-Round Bracket Results

### Round 1 — Round of 16 (10 matches/tie + sudden-death TB)

| Tie | Team A | Score (W-D-L `[GF-GA]`) | Team B | Winner | Notes |
| :---: | :--- | :---: | :--- | :--- | :--- |
| 1 | `team_01` AtleticoTriangulo | `1W-7D-2L [2-3]` | `team_16` **DasherboardDynamo** | `team_16` | Bank-passes edge 3-1 Pivot |
| 2 | `team_08` **AtleticoCholismo** | `3W-7D-2L [3-2]` | `team_09` Albion Bait FC | `team_08` | Decided in 1st tiebreaker |
| 3 | `team_04` Dynamo Carom | `1W-7D-2L [1-2]` | `team_13` **BayerWerkself13** | `team_13` | Rest-defense neutralizes caroms |
| 4 | `team_05` **OranjeTotaalFC** | `3W-5D-2L [3-2]` | `team_12` SpecialOneFC | `team_05` | Total Football edges Mourinho block |
| 5 | `team_02` SturmPress FC | `0W-5D-5L [0-6]` | `team_15` **LisboaCincoFC** | `team_15` | Biggest R1 blowout (`6-0`) |
| 6 | `team_07` AtleticoLoco | `1W-5D-4L [1-5]` | `team_10` **InterVelascoFS** | `team_10` | Far-post futsal dismantles man-press |
| 7 | `team_03` GrandeCatenaccio | `0W-8D-2L [0-2]` | `team_14` **DeaBergamoFC** | `team_14` | Wingback surges crack Catenaccio |
| 8 | `team_06` **BavariaSweeperFC** | `3W-7D-2L [3-2]` | `team_11` GingaFutsal | `team_06` | Decided in 1st tiebreaker |

### Round 2 — Quarterfinals (after 1st 10% scouting & refinement)

| Tie | Team A | Score (W-D-L `[GF-GA]`) | Team B | Winner | Notes |
| :---: | :--- | :---: | :--- | :--- | :--- |
| QF 1 | `team_16` DasherboardDynamo | `0W-6D-4L [0-4]` | `team_08` **AtleticoCholismo** | `team_08` | Clean-sheet `4-0` masterclass |
| QF 2 | `team_13` **BayerWerkself13** | `5W-4D-1L [5-1]` | `team_05` OranjeTotaalFC | `team_13` | Dominant half-space counters |
| QF 3 | `team_15` LisboaCincoFC | `1W-7D-2L [3-4]` | `team_10` **InterVelascoFS** | `team_10` | Iberian futsal thriller (`4-3`) |
| QF 4 | `team_14` DeaBergamoFC | `1W-6D-3L [1-3]` | `team_06` **BavariaSweeperFC** | `team_06` | Sweeper-keeper smothers wingbacks |

### Round 3 — Semifinals (after 2nd 10% scouting & refinement)

| Tie | Team A | Score (W-D-L `[GF-GA]`) | Team B | Winner | Notes |
| :---: | :--- | :---: | :--- | :--- | :--- |
| SF 1 | `team_08` **AtleticoCholismo** | `2W-11D-1L [2-1]` | `team_13` BayerWerkself13 | `team_08` | Epic **double** sudden-death TB |
| SF 2 | `team_10` InterVelascoFS | `1W-7D-2L [1-2]` | `team_06` **BavariaSweeperFC** | `team_06` | Sweeper-keeper edges far-post box |

### Round 4 — Championship Final (20 matches: 10 Red + 10 Blue, after 3rd 10% scouting & refinement)

| Matchup | Score (W-D-L `[GF-GA]`) | Champion | Faults |
| :--- | :---: | :--- | :---: |
| `team_08` **AtleticoCholismo** vs `team_06` BavariaSweeperFC | **`2W-18D-0L [2-0]`** | **`AtleticoCholismo` (`team_08`)** | `0 / 0` |

- **Decisive Final Matches**:
  - **Leg 1 (Seed 4102)**: `AtleticoCholismo 1–0 BavariaSweeperFC`
  - **Leg 2 (Seed 4109)**: `BavariaSweeperFC 0–1 AtleticoCholismo`

---

## Notable Between-Round Scouting & Tactical Adaptations

1. **The Final Chess Match (`AtleticoCholismo` vs `BavariaSweeperFC`)**:
   - **Coach `team_08` (`AtleticoCholismo`)** scouted `BavariaSweeperFC`'s Semifinal replays, identified its aggressive Neuer-style sweeper-keeper rushing off its line, and added two targeted counters: (a) expanded long-range shooting whenever the opposing keeper stepped past `pitch_hw - 125` with a clear lane, and (b) a `+1.5` cross-box square tap-in bonus to punish an out-of-position keeper.
   - **Coach `team_06` (`BavariaSweeperFC`)** scouted `AtleticoCholismo`'s `0.083 GA/match` defensive wall, researched Guardiola's low-block dismantling principles, and tightened its own *Restdefensa* sweeper-keeper cap while adding half-space width and cut-back passing to avoid firing low-percentage shots into Cholismo's packed box.
   - **Outcome**: Both defenses were nearly impenetrable (`18` 0-0 draws), but `AtleticoCholismo`'s opportunistic counter-punches broke through once on each side (`1–0` as Red, `1–0` as Blue) without conceding a single goal.
2. **Quarterfinal & Semifinal Adaptations**:
   - `AtleticoCholismo` shut out `DasherboardDynamo` `4–0` in QF 1 after adding wall-angle rebound coverage from Round 1 scouting, then survived a 14-match double-tiebreaker tactical war against `BayerWerkself13` in SF 1.
   - `InterVelascoFS` and `LisboaCincoFC` produced the highest-scoring tie of the knockout rounds (`4–3` aggregate in QF 3) as both Portuguese and Spanish futsal systems traded rapid *segundo palo* combinations.

---

## Highlight Replays (One Per Round)

All round highlights are copied into `web/public/replays/` and registered in `web/public/replays/manifest.json` for instant playback in the browser **Replay Theater** (`http://127.0.0.1:5173/`):

| Round | Highlight Match | Replay File (Web Theater) |
| :--- | :--- | :--- |
| **Round 1 (R16)** | `LisboaCincoFC 2–0 SturmPress FC` | `web/public/replays/t1_r1_lisboa_2_0_sturmpress.replay.json` |
| **Round 2 (QF 3)** | `LisboaCincoFC 1–2 InterVelascoFS` | `web/public/replays/t1_r2_lisboa_1_2_intervelasco.replay.json` |
| **Round 3 (SF 1)** | `AtleticoCholismo 0–1 BayerWerkself13` | `web/public/replays/t1_r3_cholismo_0_1_werkself.replay.json` |
| **Round 4 (Final Leg 1)** | `AtleticoCholismo 1–0 BavariaSweeperFC` | `web/public/replays/t1_r4_final_cholismo_1_0_bavaria.replay.json` |
| **Round 4 (Final Leg 2)** | `BavariaSweeperFC 0–1 AtleticoCholismo` | `web/public/replays/t1_r4_final_bavaria_0_1_cholismo.replay.json` |

An exported 60fps MP4 of the Championship Final Leg 1 highlight is also available at `replays/tournament_v1/round_4/final_highlight.mp4` (generated via `haxball-cli export-video`).

---

## Cross-Tournament Postmortem Takeaways (For Future Tournaments)

Every coach has published a detailed postmortem in `bots/tournament_v1/team_XX/POSTMORTEM.md` (with all 8 Round 2+ coaches also logging their exact between-round scouting adjustments and measured impact). Five recurring lessons stood out across the entire 16-team field:

1. **Rest-Defense & Goal-Line Discipline Dominated the 5v5 `huge` Meta**:
   - The top 3 finishers (`AtleticoCholismo`, `BavariaSweeperFC`, `BayerWerkself13`) all paired a hard-capped *Fixo* / *Restverteidigung* anchor with an angle-bisector goalkeeper. Conversely, aggressive high-pressing or man-marking teams (`SturmPress FC`, `AtleticoLoco`, `DeaBergamoFC`) were repeatedly punished in transition.
2. **Sterile Possession & Over-Filtered Shooting Was the #1 Offensive Trap**:
   - Multiple eliminated teams (`AtleticoTriangulo`, `SpecialOneFC`, `DasherboardDynamo`, `GrandeCatenaccio`, and `BavariaSweeperFC` in the Final) won possession or territory yet scored `0–2` goals because overly strict shot-alignment or `gk_easy_save` gates refused rebound-generating shots against compact low blocks.
3. **Between-Round Adjustments Can Backfire Without Strict Gatekeeping**:
   - Targeted, surgical scouting tweaks that preserved defensive structure worked brilliantly (`AtleticoCholismo`'s Pre-QF/Pre-SF/Pre-Final patches, `BayerWerkself13`'s Pre-QF `5–1`, and `BavariaSweeperFC`'s Pre-QF/Pre-SF patches).
   - In contrast, un-gated or defensive-loosening mid-tournament patches directly caused four Quarterfinal/Semifinal/Final collapses (`OranjeTotaalFC`, `DeaBergamoFC`, `LisboaCincoFC`, `DasherboardDynamo`, and `BavariaSweeperFC`'s Pre-Final `shot_blk` reduction).
4. **How to Crack an Elite Low Block (`0.054 GA/match`)**:
   - Only two teams scored on `AtleticoCholismo` across 56 matches: `Albion Bait FC` (`2` goals via De Zerbi bait-and-release + wall-bank switches + one-touch far-post tap-ins) and `BayerWerkself13` (`1` goal via sustained deep pin-in, forcing `avgBallX <= -80`). Future contenders should combine lateral GK-displacement one-timers, intentional rebound-generating shots with 2 attackers in the box, and 1-bounce wall-carom geometry.
5. **Missing Meta Layers for `tournament_v2`**:
   - Almost no team implemented scoreline/clock-aware game management (protecting a `1–0` lead late vs. pushing a 5th attacker when trailing), dedicated kickoff set-pieces, or automated sparring against a synthetic ultra-compact low-block dummy.

