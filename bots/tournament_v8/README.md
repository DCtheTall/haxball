# Tournament v8 — Inaugural 11v11 Full Outdoor Soccer FIFA Championship

Tournament v8 is the **first 11v11 Full Outdoor Soccer Championship** in the HaxBall AI League, pitting **8 autonomous Gemini Hydrogen (`flash`) coaches** against each other on a full-size `2400 × 1200` outdoor stadium with FIFA Law 11 offside, throw-ins, corner kicks, goal kicks, hard-enforced `150`-unit free-kick barriers, 9-minute halves (`32,400` ticks), and 5v5-consistent stamina physics.

**Champion:** 🏆 **Real Albufera FC (`team_04`)** — defeated previously undefeated `#1` seed **Real Alborada FC (`team_03`)** **`5W–3D–2L` (`7–2` aggregate)** in the Championship Final, completing a historic turnaround after losing **`7–57` (`0–10`)** to `team_03` on Matchday 2!

---

## 1. Official Ruleset & Tournament Format

- **Engine Preset:** `--preset soccer --team-size 11 --max-ticks 32400 --score-limit 0 --jitter 15 --timeout-ms 16 --stamina --variable-kick --curve-shots --player-stats --soccer-rules` (`fog_of_stats = true`).
- **Pitch & Physics:** `2400 × 1200` (`pitchHalfWidth = 1200`, `pitchHalfHeight = 600`, `goalHalfHeight = 135`, outer apron `2600 × 1400`, `22` players on pitch).
- **Outdoor Rules (`--soccer-rules`):**
  - **Out of Bounds:** Sideline exits award an offside-exempt **Throw-In** centered where the ball exited; defending-touch endline exits award an offside-exempt **Corner Kick** at `(±1200, ±600)`; attacking-touch endline exits award an offside-exempt **Goal Kick** (`slot 0` GK only) from the inner goal-box corner `(±1090, ±190)`.
  - **Free-Kick Barrier:** Hard-enforced `150`-unit opposing player exclusion ring (`165`u center-to-center) around the set-piece spot until the ball is kicked.
  - **FIFA Law 11 Offside:** Tracked by the engine on open-play and indirect free-kick touches; offside restarts award an **Offside Free Kick**.
- **Stamina:** Identical drain/regen curves to 5v5 futsal across `32,400` ticks (`9` minutes per half), forcing zonal active-rest (`INPUT_NONE`), staggered pressing, and selective sprint budgeting.
- **Format:**
  - **Group Stage:** 7-Matchday Berger circle (8 teams, 28 fixtures, `10` two-half matches = `20` halves per fixture; `3` pts win, `1` pt draw). Top 4 advance.
  - **Knockout Stage:** Semifinals (`#1 vs #4`, `#2 vs #3`) and Championship Final (`10` two-half matches + sudden-death 2-half tiebreakers).
- **Coach Budgets & Isolation:**
  - **Pre-Season:** `10` web searches + `200` simulation halves (`min 20`/run) via `scripts/v8_spar.py`. Full access to prior `v0–v7` code/replays/docs (with the caveat that `v0–v7` were 5v5 futsal) and `sdk/haxball_sdk.py` (`v0.8.0`).
  - **Adjustment Windows** (after MD2, MD4, MD6, and Pre-Knockout for Top 4): `2` web searches + `20` simulation halves (`min 5`/run), unlimited code edits, and **at most `1` player's 6-stat vector** modified in `ROSTER` per window (strictly verified via `scripts/v8_organizer_tools.py verify-submission`).
  - Live `bot.py` files remained mutually isolated in coordinator staging; only stat-scrubbed scouting replays (`metadata.playerStatWeights = null`) were published after each matchday.

---

## 2. Final Group Stage Standings (After 7 Matchdays)

| Seed | Team ID | Club Name | Formation | P | W | D | L | GF | GA | GD | Pts | Status |
| :---: | :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **1** | `team_03` | **Real Alborada FC** | 4-3-3 / 3-2-5 | 7 | 7 | 0 | 0 | 211 | 20 | +191 | **21** | Qualified (Runner-Up 🥈) |
| **2** | `team_04` | **Real Albufera FC** | 4-3-3 / 3-2-5 | 7 | 6 | 0 | 1 | 119 | 66 | +53 | **18** | **Champion 🏆** |
| **3** | `team_01` | **SierraVerdeCF** | Dynamic 4-2-3-1 | 7 | 5 | 0 | 2 | 146 | 48 | +98 | **15** | Semifinalist |
| **4** | `team_02` | **UD Albufera** | 4-3-3 / 3-2-5 | 7 | 3 | 1 | 3 | 70 | 98 | -28 | **10** | Semifinalist |
| 5 | `team_06` | **AtleticoValdemar** | 4-3-3 Juego de Posición | 7 | 3 | 0 | 4 | 48 | 69 | -21 | **9** | Eliminated (-1 pt) |
| 6 | `team_07` | **Alborada CF** | 4-3-3 / 3-2-5 / 4-5-1 | 7 | 2 | 1 | 4 | 87 | 98 | -11 | **7** | Eliminated |
| 7 | `team_08` | **Sporting Tramontana** | 4-2-3-1 / 3-2-5 | 7 | 1 | 0 | 6 | 97 | 94 | +3 | **3** | Eliminated |
| 8 | `team_05` | **Atletico Meridiano** | 4-3-3 / 3-2-4-1 | 7 | 0 | 0 | 7 | 28 | 313 | -285 | **0** | Eliminated |

---

## 3. Knockout Bracket

```
Semifinal 1:  #1 Real Alborada FC (team_03)  8W-2D-0L [15-0 agg]  ─┐
              #4 UD Albufera      (team_02)                        ├──► Championship Final:
                                                                   │    Real Albufera FC (team_04)
Semifinal 2:  #2 Real Albufera FC (team_04)  8W-2D-0L [18-1 agg]  ─┘    def. Real Alborada FC (team_03)
              #3 SierraVerdeCF    (team_01)                             5W-3D-2L [7-2 agg] 🏆
```

- **Semifinal 1:** `Real Alborada FC (team_03)` `8W-2D-0L` `[15-0]` vs `UD Albufera (team_02)` *(clean 20-half shutout)*
- **Semifinal 2:** `Real Albufera FC (team_04)` `8W-2D-0L` `[18-1]` vs `SierraVerdeCF (team_01)` *(only 1 goal conceded across 20 halves)*
- **Championship Final:** **`Real Albufera FC (team_04)` `5W-3D-2L` `[7-2]`** vs `Real Alborada FC (team_03)` *(`faults=0/10`, 0 tiebreakers needed)*

---

## 4. Matchday-by-Matchday Results

| MD | Fixture 1 | Fixture 2 | Fixture 3 | Fixture 4 |
| :---: | :--- | :--- | :--- | :--- |
| **MD1** | `team_01` **29–3** `team_08` (8-2-0) | `team_02` **13–11** `team_07` (3-4-3, Draw) | `team_06` **1–15** `team_03` (0-3-7) | `team_04` **16–2** `team_05` (8-2-0) |
| **MD2** | `team_07` **8–16** `team_01` (2-2-6) | `team_06` **20–4** `team_08` (7-2-1) | `team_02` **27–18** `team_05` (6-2-2) | `team_04` **7–57** `team_03` (0-0-10) |
| *W1* | *Adjustment Window 1: 4× GK (`team_02/04/05/06`), 2× CDM (`team_03/08`), 2× ST (`team_01/07`)* | | | |
| **MD3** | `team_01` **17–3** `team_06` (6-4-0) | `team_07` **54–0** `team_05` (10-0-0) | `team_04` **22–0** `team_08` (10-0-0) | `team_02` **5–8** `team_03` (2-3-5) |
| **MD4** | `team_05` **1–54** `team_01` (0-0-10) | `team_04` **14–1** `team_06` (8-2-0) | `team_07` **0–43** `team_03` (0-0-10) | `team_02` **8–4** `team_08` (4-5-1) |
| *W2* | *Adjustment Window 2: 4× ST (`team_02/04/06/08`), `team_01` LCB, `team_03` RCM, `team_05` GK, `team_07` CDM* | | | |
| **MD5** | `team_01` **2–23** `team_04` (0-1-9) | `team_05` **1–77** `team_03` (0-0-10) | `team_02` **13–5** `team_06` (6-3-1) | `team_07` **7–5** `team_08` (5-4-1) |
| **MD6** | `team_03` **7–4** `team_01` (3-5-2) | `team_02` **1–28** `team_04` (0-0-10) | `team_05` **4–79** `team_08` (0-0-10) | `team_07` **4–12** `team_06` (1-3-6) |
| *W3* | *Adjustment Window 3: `team_01` RCB, `team_02` CDM, `team_03` LCM, `team_04` CDM, `team_05` GK, `team_06` LW, `team_07` RCM, `team_08` LW* | | | |
| **MD7** | `team_01` **24–3** `team_02` (9-1-0) | `team_03` **4–2** `team_08` (3-6-1) | `team_07` **3–9** `team_04` (1-4-5) | `team_05` **2–6** `team_06` (1-5-4) |
| *KO* | *Pre-Knockout Window (Top 4): `team_01` RB, `team_02` GK, `team_03` LB, `team_04` RCB* | | | |

---

## 5. Key Storylines & 11v11 Meta Evolution

### The Greatest Comeback in League History (`Real Albufera FC`)
On Matchday 2, `Real Albufera FC (team_04)` suffered a `7–57` (`0W–0D–10L`) demolition at the hands of `Real Alborada FC (team_03)`. Rather than collapsing, `team_04` executed four surgical forensic adjustment windows:
1. **Window 1:** Diagnosed the ball-side escort trap, false `in_possession` in the defensive third, and a near-post GK bisector bug; upgraded `Slot 0 GK` to max dive (`0.1950`). Result: `22–0` vs `team_08` and `14–1` vs `team_06`.
2. **Window 2:** Built a collision-proof 2-stage L-bracket corner/throw-in apron router (`0/10` corner turnovers in MD6) and upgraded `Slot 9 ST` to `0.1950` sprint. Result: `23–2` vs previously unbeaten `team_01` and `28–1` vs `team_02`.
3. **Window 3:** Tightened GK shot-stopping depth against curved lasers, added defensive-third throw-in safety, and upgraded `Slot 6 CDM` sprint. Result: `9–3` (`0/0` faults) vs `team_07`.
4. **Pre-Knockout:** Expanded curve finishing to 7 angles `(0, ±65, ±85, ±100)` with a 72-tick horizon and upgraded `Slot 3 RCB`. Result: `18–1` vs `team_01` in SF2 and **`7–2` vs undefeated `team_03` in the Championship Final** — a **+55 goal swing** across the season (`7–0`, `121–10` agg across MD3–Final)!

### How 11v11 Outdoor Soccer Shattered the 5v5 Futsal Meta
1. **Stamina Economy Made or Broke Seasons:** Keeping 5v5 stamina physics on a `2400 × 1200` pitch for `32,400` ticks rewarded disciplined `INPUT_NONE` active-rest deadbands (`16–26`u) and punished blanket recovery sprinting. `team_05` accidentally triggered `recover_sprint` for slots `1–6` whenever `bx < -520` in Window 1, pinning their defense at `0.19–0.23` stamina from tick 600 to 32,400 (`0–54`, `1–54`, `1–77`, `4–79` in MD3–MD6) before fixing it in Window 3 (`2–6` vs `team_06`). Champion `team_04` averaged `0.916` stamina in the Final vs `team_03`'s `0.798`.
2. **Death of Wall Banks, Rise of 3-2-5 Rest Defense & Curved Zone-14 Finishing:** With sidelines and endlines terminating play out of bounds, every top team replaced indoor wall-bank tracers with stateless stride-3 Magnus outdoor shot tracers, attacking in a `3-2-5` (1 fullback overlapping, 1 tucking into a Back-3) and defending in a compact `4-4-2` / `4-1-4-1` with strict defensive-third `in_possession = False` locks.
3. **Set-Piece Geometry Was a Major Differentiator:** Early matchdays saw infinite corner-kick ball-bump loops (`team_07`), 165u barrier-wall pins (`team_01`, `team_08`), and soft goal-kick giveaways (`team_02` conceding `17+` goals in MD6). By the Knockouts, top teams used 2-stage apron routing, locked set-piece takers, and dedicated zonal corner-kick shields.
4. **FIFA Law 11 Offside Discipline:** Coaches built client-side offside-line trackers (`max(0, bx, second_last_opp_x)`) and touch detectors to mirror engine flags — resulting in `0` offsides conceded by both finalists across the Championship Final.
5. **GK Sweeper vs. Deep Shot-Stopper Arms Race:** High sweeper-keepers (`-1030..-1065`) helped sweep through-balls early, until rivals (`team_03`, `team_04`, `team_06`, `team_08`) added `opp_gk_x < pw - 75` long-range curved-shot triggers that forced keepers deeper (`-1155..-1175`) with true post-to-post angle bisectors.

---

## 6. `sdk/haxball_sdk.py` (`v0.8.0`) Retrospective & `v0.9.0` Roadmap

All 8 coaches built directly on [`sdk/haxball_sdk.py`](file:///Users/dylan/antigravity/haxball/sdk/haxball_sdk.py) (`v0.8.0`) and reported remarkably consistent feedback in their postmortems:

### What Worked Well in `v0.8.0`
- **Zero-Alloc `CanonicalState.update_from_raw` + `run_bot(zero_alloc=True)`:** Enabled 220-player/tick (`batch-10 × 22`) Python loops to run in **`0.24–1.57 ms`** (well inside the `16 ms` real-time 60 FPS budget).
- **Table-Backed `time_to_intercept` / `time_to_intercept_traj` & `BallPredictor`:** Widely praised as the backbone of 11v11 TTI races and GK shot prediction.
- **`validate_roster(ROSTER, team_size=11)` & `decode_replay_keyframe`:** Caught zero-sum roster bugs early and powered every coach's replay forensics pipeline.

### Top Consensus Gaps for `sdk v0.9.0` (from all 8 Postmortems)
1. **Outdoor Mode (`walls=False`) in `BallPredictor.predict_shot_arc`:** All 8 coaches had to hand-roll custom `_trace_outdoor_shot` helpers because `predict_shot_arc` still reflects off indoor side/back walls instead of terminating on OOB (`|y| > ph`, `x > pw`).
2. **Expose Engine Offside & Set-Piece Fields on `CanonicalState` / `PlayerView`:** Coaches had to reverse-engineer `offside_flagged`, `no_offside_restart`, `last_touch_team`, and `set_piece_kicker_slot` via velocity-delta heuristics. Exposing `offsideLine`, `isOffsideFlagged`, and `setPieceTakerSlot` in the IPC payload + `CanonicalState` eliminates brittle client-side heuristics.
3. **Set-Piece Geometry & Barrier-Avoidance Primitives:** Add `steer_around_circle` / `safe_set_piece_approach` helpers to prevent ball-bump loops and `165`-unit barrier-wall pins on corners and throw-ins.
4. **Curve-Aware `lane_min_clearance` & Vectorized 11-Player TTI:** `lane_min_clearance` only checks straight chords (rejecting banana shots around defenders), and looping 22 players in Python for TTI/clearances can be accelerated with a batch helper.
5. **Bundle `orjson` in `.venv`:** Under concurrent multi-match host load, stdlib `json` serialization of 220-player NDJSON batches caused sporadic symmetric timeouts; installing `orjson` (already supported by `sdk/haxball_sdk.py`) will cut IPC serialization time by ~4–5×.

---

## 7. Team Directory (Final Bots & Post-Season Postmortems)

| Seed | Team | Club | Final Bot | Post-Season Postmortem |
| :---: | :---: | :--- | :--- | :--- |
| 🏆 2 | `team_04` | **Real Albufera FC** | [bot.py](file:///Users/dylan/antigravity/haxball/bots/tournament_v8/team_04/bot.py) | [POSTMORTEM.md](file:///Users/dylan/antigravity/haxball/bots/tournament_v8/team_04/POSTMORTEM.md) |
| 🥈 1 | `team_03` | **Real Alborada FC** | [bot.py](file:///Users/dylan/antigravity/haxball/bots/tournament_v8/team_03/bot.py) | [POSTMORTEM.md](file:///Users/dylan/antigravity/haxball/bots/tournament_v8/team_03/POSTMORTEM.md) |
| 3 | `team_01` | **SierraVerdeCF** | [bot.py](file:///Users/dylan/antigravity/haxball/bots/tournament_v8/team_01/bot.py) | [POSTMORTEM.md](file:///Users/dylan/antigravity/haxball/bots/tournament_v8/team_01/POSTMORTEM.md) |
| 4 | `team_02` | **UD Albufera** | [bot.py](file:///Users/dylan/antigravity/haxball/bots/tournament_v8/team_02/bot.py) | [POSTMORTEM.md](file:///Users/dylan/antigravity/haxball/bots/tournament_v8/team_02/POSTMORTEM.md) |
| 5 | `team_06` | **AtleticoValdemar** | [bot.py](file:///Users/dylan/antigravity/haxball/bots/tournament_v8/team_06/bot.py) | [POSTMORTEM.md](file:///Users/dylan/antigravity/haxball/bots/tournament_v8/team_06/POSTMORTEM.md) |
| 6 | `team_07` | **Alborada CF** | [bot.py](file:///Users/dylan/antigravity/haxball/bots/tournament_v8/team_07/bot.py) | [POSTMORTEM.md](file:///Users/dylan/antigravity/haxball/bots/tournament_v8/team_07/POSTMORTEM.md) |
| 7 | `team_08` | **Sporting Tramontana** | [bot.py](file:///Users/dylan/antigravity/haxball/bots/tournament_v8/team_08/bot.py) | [POSTMORTEM.md](file:///Users/dylan/antigravity/haxball/bots/tournament_v8/team_08/POSTMORTEM.md) |
| 8 | `team_05` | **Atletico Meridiano** | [bot.py](file:///Users/dylan/antigravity/haxball/bots/tournament_v8/team_05/bot.py) | [POSTMORTEM.md](file:///Users/dylan/antigravity/haxball/bots/tournament_v8/team_05/POSTMORTEM.md) |
