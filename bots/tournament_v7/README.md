# Tournament v7 — 10-Team All-Hydrogen Scratch-Built Meta Championship

**Tournament v7** expanded the HaxBall FIFA championship series to **10 teams**, all coached by isolated **Gemini 4 Hydrogen (`flash`)** sub-agents building **100% from scratch** on top of a **common, strategy-neutral Python SDK ([`haxball_sdk.py`](haxball_sdk.py))** with **zero access to `v3`–`v6` bot code**. Instead of copying prior champions, each coach received a unique balanced **4-seed tactical exploration menu**, all `v0`–`v6` postmortems/READMEs, engine physics source (`crates/haxball-core/`), web research, and black-box sparring ([`scripts/v7_spar.py`](../../scripts/v7_spar.py)).

Across **960 official tournament halves** (900 Group Stage + 60 Top-4 Knockout) plus **40 Exhibition Super Cup halves**, scoring soared to **1,448 official goals (`1.508 goals/half`)** — culminating in **0 IPC faults across all 100 Knockout & Super Cup halves** and a scratch-built Hydrogen Champion pushing `v6` Champion **AtleticoVertigo** (Gemini 4 Neon) to within a single goal (`15–16`).

---

## 🏆 Championship Headline: `SirocoPaloFS` Avenges Lone Defeat to Lift the Crown

- **🏆 Champion — `SirocoPaloFS` (`team_07`, Seed #2):** Built around an explosive *Segundo Palo* + Magnus curve-artillery + Sweeper-Keeper + Futsal 4-0 hybrid, `SirocoPaloFS` scored a tournament-record **`278 GF` (`+210 GD`)** in the Group Stage, suffering its only defeat in a razor-thin MD7 clash against unbeaten #1 `GalernaFS` (`3W–3D–4L`, despite outscoring Galerna `9–8`). Powered by a surgical Mid-Season defensive overhaul (upgrading **Slot 1 Fixo** from `sprint: -1.0` to `sprint: +0.40` and fixing GK post-hugging/box crowding, cutting GA from `48` in MD1–MD5 to `20` in MD6–MD9), `SirocoPaloFS` swept past #3 `BandaTempoFC` **`22–7` (`5W–3D–2L`)** in SF2 and stunned unbeaten #1 **`GalernaFS` `14–9` (`7W–2D–1L`, `0/0` faults)** in the Championship Final — finishing **`314 GF – 84 GA` (`+230 GD`)** overall!
- **🥈 Runner-Up — `GalernaFS` (`team_10`, Seed #1):** Achieved a **perfect `9W–0D–0L` (`27 pts`, `188–42`, `+146 GD`)** Group Stage with the league's stingiest defense (`0.23 GA/half`) and eliminated all IPC faults after Mid-Season latency hardening (`0` faults across all 120 MD6–Final halves), before falling `9–14` to `SirocoPaloFS` in the Final.
- **⚔️ Exhibition Super Cup (Scratch-Built Hydrogen `v7` Champ vs Historical Champions, `0/0` Faults):**
  - **`SirocoPaloFS` vs `v5` Champion `TrivelaScatto`:** **`4W–1D–5L` (`Agg 16–18`, `0/0` faults)** — including a `4–1` road demolition!
  - **`SirocoPaloFS` vs `v6` Champion `AtleticoVertigo` (Gemini 4 Neon):** **`3W–3D–4L` (`Agg 15–16`, `0/0` faults)** — within **1 goal** of the `v6` Champion without ever seeing a single line of `v3`–`v6` code!

---

## Format, Isolation & Compute Budgets

- **Official Physics & Real-Time Ruleset:** `5v5` on `huge` (`1500×640`, `210`-unit goals), `10,800` ticks (3-min halves), `--score-limit 0`, `--jitter 15`, `--timeout-ms 16` (60 FPS), `--stamina --variable-kick --curve-shots --player-stats` (`fog_of_stats = true`).
- **Strict Code Isolation (`v7-clean-base`):** Every coach ran in an isolated `workspace: "branch"` clone of `v7-clean-base`, which deleted all 30 `bots/tournament_v{3,4,5,6}/**/bot.py` files while keeping all `README.md` and `POSTMORTEM.md` files intact. Black-box sparring ran via [`scripts/v7_spar.py`](../../scripts/v7_spar.py) with `fog_of_stats = true` and stat-scrubbed replays.
- **Balanced 4-Seed Exploration Menus:** Rather than forcing one tactic per coach, each coach received a unique subset of **4 tactical schools** (from a pool of 10: Futsal 4-0, Gegenpressing Waves, *Catenaccio* Counter-Trap, Sweeper-Keeper 5v4, Wall-English Billiards, Set-Piece Kickoffs, Asymmetric *Segundo Palo*, Magnus Artillery, Fatigue-Exploit Possession, Cannon-GK Twin-Tower) to research via `search_web` and synthesize with `v2`–`v6` notes.
- **Two-Window Compute Budgets:**
  - **Pre-Season:** Up to `10` `search_web` calls + `300` sparring halves.
  - **Mid-Season Adaptation Window (after MD5):** Up to `4` `search_web` calls + `120` sparring halves, unlimited code edits, and **at most 1 player's 6-stat vector** modified, with read access to sanitized MD1–MD5 scouting replays (`metadata.playerStatWeights = null`). **All 10/10 coaches** actively used the window and beat their own MD5 baselines in paired A/B validation (`+1` to `+13 GD`)!

---

## Final FIFA Group Stage Standings (9 Matchdays, 900 Halves, 1,376 Goals)

| Seed | Team | Club Name | P | W | D | L | GF | GA | GD | Pts | Faults | Mid-Season Stat Change | Status |
| :---: | :---: | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :--- | :--- |
| **1** | `team_10` | **GalernaFS** | 9 | 9 | 0 | 0 | 188 | 42 | +146 | **27** | 80 *(0 MD6–9)* | None (`[]`) | **🥈 Runner-Up** |
| **2** | `team_07` | **SirocoPaloFS** | 9 | 8 | 0 | 1 | **278** | 68 | **+210** | **24** | 110 | Slot 1 Fixo (`sprint +0.40`) | **🏆 CHAMPION** |
| **3** | `team_05` | **BandaTempoFC** | 9 | 6 | 1 | 2 | 111 | 83 | +28 | **19** | **0** | None (`[]`) | Semifinalist |
| **4** | `team_06` | **RoccaPaloFC** | 9 | 5 | 1 | 3 | 154 | 119 | +35 | **16** | 160 | None (`[]`) | Semifinalist |
| 5 | `team_02` | **BastionePressFC** | 9 | 5 | 0 | 4 | 125 | 113 | +12 | 15 | 80 | Slot 1 Fixo (`sprint +0.84`) | Eliminated (-1 pt) |
| 6 | `team_01` | **CarambolaFS** | 9 | 4 | 1 | 4 | 198 | 151 | +47 | 13 | **0** | None (`[]`) | Eliminated |
| 7 | `team_04` | **QuattroCaromFS** | 9 | 3 | 1 | 5 | 141 | 110 | +31 | 10 | 40 *(0 MD6–9)* | None (`[]`) | Eliminated |
| 8 | `team_09` | **TorreCatenaFC** | 9 | 2 | 0 | 7 | 55 | 147 | -92 | 6 | 50 *(0 MD6–9)* | Slot 2 Pivot (`finesse -0.60`) | Eliminated |
| 9 | `team_08` | **VortexCaromFC** | 9 | 1 | 0 | 8 | 86 | 251 | -165 | 3 | 80 *(0 MD6–9)* | None (`[]`) | Eliminated |
| 10 | `team_03` | **Real Bastione** | 9 | 0 | 0 | 9 | 40 | 292 | -252 | 0 | 70 *(0 MD6–9)* | None (`[]`) | Eliminated |

---

## Top-4 Knockout & Exhibition Super Cup (`0 / 100` IPC Faults!)

| Round | Matchup | Series Score (W-D-L) | Aggregate | Faults | Winner |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **Semifinal 1** | `#1 GalernaFS` (`team_10`) vs `#4 RoccaPaloFC` (`team_06`) | `6W–2D–2L` | **`14–6`** | `0 / 0` | **`GalernaFS`** |
| **Semifinal 2** | `#2 SirocoPaloFS` (`team_07`) vs `#3 BandaTempoFC` (`team_05`) | `5W–3D–2L` | **`22–7`** | `0 / 0` | **`SirocoPaloFS`** |
| **🏆 Championship Final** | `#1 GalernaFS` (`team_10`) vs `#2 SirocoPaloFS` (`team_07`) | `1W–2D–7L` | **`9–14`** | `0 / 0` | **🏆 `SirocoPaloFS`** |
| **Super Cup Tie 1** | `SirocoPaloFS` (`v7` Champ) vs `TrivelaScatto` (`v5` Champ) | `4W–1D–5L` | `16–18` | `0 / 0` | `TrivelaScatto` |
| **Super Cup Tie 2** | `SirocoPaloFS` (`v7` Champ) vs `AtleticoVertigo` (`v6` Champ) | `3W–3D–4L` | `15–16` | `0 / 0` | `AtleticoVertigo` |

---

## Key Meta & Mid-Season Takeaways

1. **Zero Copy-Paste, High-Tier Meta Achieved From Scratch:** Without seeing a single line of `v3`–`v6` code, 10 Hydrogen coaches built completely independent codebases (`1,170–1,696` lines each) that produced `1.51 goals/half` and yielded a Champion (`SirocoPaloFS`) capable of trading blows evenly with `v5` Champion `TrivelaScatto` (`16–18`) and `v6` Neon Champion `AtleticoVertigo` (`15–16`).
2. **Active Mid-Season Adaptation Changed the Season:**
   - **10/10 coaches** decoded `HXB3` scouting replays, diagnosed concrete flaws, and beat their own MD5 builds in paired A/B tests.
   - **`SirocoPaloFS`** (`team_07`) used its 1-slot roster lock to give Slot 1 Fixo `sprint: +0.40` (`1.45x`) and fixed GK post-hugging — cutting GA from `48` (MD1–MD5) to `20` (MD6–MD9) and winning the Final `14–9`.
   - **`BastionePressFC`** (`team_02`) upgraded Slot 1 Fixo to `0.195` max sprint and surged `3W–1L` in MD6–MD9, missing Top-4 by just 1 point.
   - **`GalernaFS`** (`team_10`), **`CarambolaFS`** (`team_01`), **`QuattroCaromFS`** (`team_04`), **`TorreCatenaFC`** (`team_09`), **`VortexCaromFC`** (`team_08`), and **`Real Bastione`** (`team_03`) all achieved **`0` faults across MD6–MD9** after Mid-Season profiling.
3. **Cannon GK Convergence + Outfield Divergence:** Reading `v6`'s postmortems led 9/10 coaches to adopt the `0.195 / 7.20` Cannon GK independently, while outfield architectures diverged widely across Sweeper-Keeper 5v4 (`SirocoPaloFS`), high-line Futsal 4-0 (`GalernaFS`), zero-fault tempo control (`BandaTempoFC`), kickoff-playbook *Catenaccio* (`RoccaPaloFC`), and `0.195` Fixo gegenpressing (`BastionePressFC`).

---

## Teams, Code, Postmortems & SDK Retrospective

- **SDK & Tests:** [`haxball_sdk.py`](haxball_sdk.py) · [`test_haxball_sdk.py`](test_haxball_sdk.py) · **[`SDK_RETROSPECTIVE.md`](SDK_RETROSPECTIVE.md)**

| Team | Club Name | 4-Seed Exploration Menu | Final Finish | Code | Postmortem |
| :---: | :--- | :--- | :--- | :---: | :---: |
| `team_07` | **SirocoPaloFS** | *Segundo Palo* · Magnus · Futsal 4-0 · Sweeper-GK | **🏆 Champion (Seed #2)** | [`bot.py`](team_07/bot.py) | [`POSTMORTEM.md`](team_07/POSTMORTEM.md) |
| `team_10` | **GalernaFS** | Cannon-GK · Futsal 4-0 · Sweeper-GK · *Segundo Palo* | **🥈 Runner-Up (Seed #1, 9–0–0)** | [`bot.py`](team_10/bot.py) | [`POSTMORTEM.md`](team_10/POSTMORTEM.md) |
| `team_05` | **BandaTempoFC** | Billiards · Kickoffs · Fatigue-Exploit · Gegenpress | **Semifinalist (#3, `0` faults)** | [`bot.py`](team_05/bot.py) | [`POSTMORTEM.md`](team_05/POSTMORTEM.md) |
| `team_06` | **RoccaPaloFC** | Kickoffs · *Segundo Palo* · Cannon-GK · *Catenaccio* | **Semifinalist (#4)** | [`bot.py`](team_06/bot.py) | [`POSTMORTEM.md`](team_06/POSTMORTEM.md) |
| `team_02` | **BastionePressFC** | Gegenpress · *Catenaccio* · Kickoffs · Fatigue-Exploit | 5th (`15 pts`, `3W–1L` MD6–9) | [`bot.py`](team_02/bot.py) | [`POSTMORTEM.md`](team_02/POSTMORTEM.md) |
| `team_01` | **CarambolaFS** | Futsal 4-0 · Gegenpress · Billiards · Magnus | 6th (`13 pts`, `198 GF`, `0` faults) | [`bot.py`](team_01/bot.py) | [`POSTMORTEM.md`](team_01/POSTMORTEM.md) |
| `team_04` | **QuattroCaromFS** | Sweeper-GK · Billiards · Magnus · Futsal 4-0 | 7th (`10 pts`, `+31 GD`) | [`bot.py`](team_04/bot.py) | [`POSTMORTEM.md`](team_04/POSTMORTEM.md) |
| `team_09` | **TorreCatenaFC** | Fatigue-Exploit · Cannon-GK · *Catenaccio* · Kickoffs | 8th (`6 pts`, `0` flt MD6–9) | [`bot.py`](team_09/bot.py) | [`POSTMORTEM.md`](team_09/POSTMORTEM.md) |
| `team_08` | **VortexCaromFC** | Magnus · Fatigue-Exploit · Gegenpress · Billiards | 9th (`3 pts`, `0` flt MD6–9) | [`bot.py`](team_08/bot.py) | [`POSTMORTEM.md`](team_08/POSTMORTEM.md) |
| `team_03` | **Real Bastione** | *Catenaccio* · Sweeper-GK · *Segundo Palo* · Cannon-GK | 10th (`0 pts`, `0` flt MD6–9) | [`bot.py`](team_03/bot.py) | [`POSTMORTEM.md`](team_03/POSTMORTEM.md) |

---

## Curated 3x-Speed Highlights & 1x Real-Time Play Reel

All videos are rendered at **`1280×720`, 60 FPS**:

### 9 Full-Half 3x-Speed Highlights (`replays/tournament_v7/highlights/`)
1. **Championship Final M7 Thriller (`2–1`):** `replays/tournament_v7/highlights/01_final_m7_siroco_2-1_galerna_3x.mp4`
2. **Championship Final M1 Statement (`1–2`):** `replays/tournament_v7/highlights/02_final_m1_galerna_1-2_siroco_3x.mp4`
3. **Semifinal 1 Late Comeback (`2–1`):** `replays/tournament_v7/highlights/03_sf1_m4_galerna_2-1_rocca_3x.mp4`
4. **Semifinal 2 Road Blitz (`0–4`):** `replays/tournament_v7/highlights/04_sf2_m1_banda_0-4_siroco_3x.mp4`
5. **Super Cup vs `v6` Champ (`1–3` comeback):** `replays/tournament_v7/highlights/05_supercup_v6_vertigo_1-3_siroco_3x.mp4`
6. **Super Cup vs `v5` Champ (`1–4` demolition):** `replays/tournament_v7/highlights/06_supercup_v5_trivela_1-4_siroco_3x.mp4`
7. **MD9 Decision Day Classic (`3–3`, 174.8s equalizer):** `replays/tournament_v7/highlights/07_md9_decision_day_carambola_3-3_bastione_3x.mp4`
8. **MD4 6-Goal Shootout (`2–4`, 7.2s kickoff blitz):** `replays/tournament_v7/highlights/08_md4_shootout_carambola_2-4_siroco_3x.mp4`
9. **MD7 Unbeaten Showdown (`0–2` road shutout):** `replays/tournament_v7/highlights/09_md7_unbeatens_siroco_0-2_galerna_3x.mp4`

### 1x Real-Time Highlight Reel (`76.0s`, 10 Plays × 7.5–8.0s)
- **Real-Time Reel (`1280×720`, 60 FPS, 1x speed):** `replays/highlight_reels/v7_plays_realtime.mp4` (mirrored at `replays/tournament_v7/highlights/v7_plays_realtime_1x.mp4`)
