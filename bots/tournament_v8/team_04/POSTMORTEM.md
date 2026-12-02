# Real Albufera FC (`team_04`) — Tournament v8 Championship Postmortem

**Result:** **Inaugural 11v11 FIFA Outdoor Soccer Champions**  
**Club:** `Real Albufera FC` (`team_04`) | **Bot:** `bots/tournament_v8/team_04/bot.py` | **Formation:** `4-3-3` (`3-2-5` attack / `4-4-2` compact block)

---

## 1. The Comeback Arc & Winning 11v11 Blueprint

After opening Tournament v8 with an `8W-2D-0L` (`16-2`) win over `team_05` in MD1, we were dismantled `0W-0D-10L` (`7-57`) by `#1 Real Alborada FC (team_03)` in MD2. From that nadir, we rebuilt systematically across four adjustment windows and closed the season on a **7-0 series streak** (`121-10` aggregate across 140 halves):

| Stage | Opponent | Series W-D-L | Goals | Notes |
|---|---|---|---|---|
| MD1 | `team_05` Atletico Meridiano | `8W-2D-0L` | `16-2` | Pre-Season baseline |
| MD2 | `team_03` Real Alborada FC | `0W-0D-10L` | `7-57` | Exposed defensive line, GK depth, & corner OOB leaks |
| MD3 (post-W1) | `team_08` Sporting Tramontana | `10W-0D-0L` | `22-0` | W1 defensive/GK rebuild (`faults=20`) |
| MD4 (post-W1) | `team_06` AtleticoValdemar | `8W-2D-0L` | `14-1` | Only 1 GA across 20 matches (`faults=10`) |
| MD5 (post-W2) | `team_01` SierraVerdeCF | `9W-1D-0L` | `23-2` | Dominated central progression (`faults=60`) |
| MD6 (post-W2) | `team_02` UD Albufera | `10W-0D-0L` | `28-1` | `0/10` corner turnovers (`faults=20`) |
| MD7 (post-W3) | `team_07` Alborada CF | `5W-4D-1L` | `9-3` | Clinched `#2` Seed (`18 pts`, `0` faults) |
| **Semifinal 2** | `#3 team_01` SierraVerdeCF | **`8W-2D-0L`** | **`18-1`** | Shut down `team_01`'s `35.4/h` curler blitz |
| **Championship Final** | `#1 team_03` Real Alborada FC | **`5W-3D-2L`** | **`7-2`** | Reversed `7-57` MD2 defeat (`0` tiebreakers) |

### Key Tactical Evolution Across Windows
1. **Window 1 -> MD3–MD4 (`36-1`):** Repaired the structural vulnerabilities exposed in the `7-57` loss to `team_03` — enforcing goal-side physical jockeying (`blk_x`/`blk_y` between ball and own net so defenders never "escort" carriers), `would_hit_own_goal` clearance vetoes, tighter `4-4-2` horizontal/vertical compactness, and true post-to-post angle-bisector GK positioning.
2. **Window 2 -> MD5–MD6 (`51-3`):** Solved corner-kick OOB traps with a **2-stage L-bracket corner apron routing** (`in_corner_quad` + `stage_dist = 27.2`), turning corners from `~50%` self-OOB turnovers into `0/10` immediate turnovers in MD6 and direct inswinging corner goals. Added Zone 14 (`915, ±95`) late CM arrivals and early long-shot triggers (`bx > 420.0`) whenever the opponent GK played high (`< pw - 75.0`).
3. **Window 3 -> MD7 (`9-3`, `0` faults):** Clamped GK shot-stopping depth (`-pw + 18.0 .. -pw + 54.0`), eliminated backward defensive-third throw-ins (`sx < -350.0` -> forward-only wide outlets), added a `+45.0` vertical channel pass bonus (`_choose_best_pass`), and upgraded `ROSTER[6]` (`CDM`).
4. **Pre-Knockout -> Semifinal (`18-1`) & Final (`7-2`):**
   - Scouted `team_01`'s MD7 surge (`24-3` vs `team_02` via `27.8/h` `±85` curve shots and a `-1052.4` sweeper-keeper) and our own MD7 metrics (`0.945` avg stamina, `3.0` curved shots/half).
   - Expanded `_CURVE_CANDS` to `(0, -65, 65, -85, 85, -100, 100)`, extended `_eval_outdoor_shot` ray-tracing to `72` ticks (`range(1, 25)`), added **Align-to-Curled-Corner staging** (`bx > 740, |by| < 275`), tightened GK intercept depth (`-pw + 46.0` for `b.x < -580.0`, pulling back at `b.x < -640.0`), anchored `slot 6` (`CDM`) on Zone 14 cutbacks with weak-side CM pinching (`bx < -420.0`), and invested surplus stamina into third-man attacking bursts (`p.stamina > 0.62`) and midfielder recovery (`p.stamina > 0.48`).

### Final 11-Player `ROSTER` & Verified Late-Season Stat Upgrades
All 11 weights are zero-sum in `[-1.0, 1.0]` (`validate_roster(..., team_size=11)`):
- `slot 0 (GK)`: `cruise=1.00, sprint=0.84, kick=1.00, stamina=-1.00, regen=-0.84, finesse=-1.00` (max `0.1950` dive speed, `7.20` goal kick cannon)
- `slots 1, 4 (LB, RB)`: `cruise=1.00, sprint=0.00, kick=0.60, stamina=0.40, regen=-1.00, finesse=-1.00`
- `slot 2 (LCB)`: `cruise=1.00, sprint=-0.20, kick=0.80, stamina=0.40, regen=-1.00, finesse=-1.00`
- `slot 3 (RCB — Pre-Knockout upgrade)`: `sprint: -0.20 -> 0.40`, `stamina: 0.40 -> -0.20` (`cruise=1.00, kick=0.80, regen=-1.00, finesse=-1.00`). Boosted recovery pace (`0.1625 -> 0.18125`) after MD7 showed `slot 3` never dropped below `0.440` stamina (`avg 1.089`).
- `slots 5, 7 (LCM, RCM)`: `cruise=1.00, sprint=-0.20, kick=0.60, stamina=0.20, regen=-1.00, finesse=-0.60`
- `slot 6 (CDM — Window 3 upgrade)`: `sprint: -0.60 -> 0.20`, `stamina: 0.80 -> 0.00` (`cruise=1.00, kick=0.80, regen=-1.00, finesse=-1.00`). Gave our screening pivot true `0.1575` sprint speed to plug Zone 14 cutbacks.
- `slots 8, 10 (LW, RW)`: `cruise=1.00, sprint=0.40, kick=0.60, stamina=-0.80, regen=-1.00, finesse=-0.20`
- `slot 9 (ST)`: `cruise=1.00, sprint=0.84, kick=1.00, stamina=-1.00, regen=-1.00, finesse=-0.84`

---

## 2. Transition from 5v5 Futsal (`v0`–`v7`) to 11v11 Outdoor Soccer

1. **9-Minute (`32,400`-tick) Stamina Economy:** With `2400×1200` pitch area and identical stamina drain/regen rates to 5v5, sprinting while dribbling or aimlessly pressing mid-pitch exhausts players by minute 6. Keeping ball-carrying strictly at `cruise=1.00` (`sprint=False`) and gating sprints to high-ROI moments (`p.stamina > 0.62` for third-man attacking runs, `p.stamina > 0.48` for defensive recovery) yielded **`0.894` avg stamina in SF2** (vs `team_01` `0.765`) and **`0.916` in the Final** (vs `team_03` `0.798`).
2. **No-Wall Finishing & OOB Discipline:** Without `5v5` wall-bank rebounds, wide passes/shots near `±600` sideline or `±1200` endline hand possession away immediately. We stripped wall-bounce logic out of `_eval_outdoor_shot`, required wide final-third carriers (`bx > 880, |by| > 210`) to cut inside toward `(pw - 165, ±60)`, and banned backward throw-ins in our defensive third (`sx < -350`).
3. **FIFA Law 11 Offside & Behind-Ball Exemption:** Tracking `MatchBrain` per-player offside flags kept flagged attackers clear of the ball while clamping support runs to `max(b.x - 1.0, offside_line - 14.0)`. Crucially, honoring the **behind-ball exemption** (`bx - 1.0`) preserved lethal square box cutbacks even against high traps, while exploiting restart exemptions (`ThrowIn`, `CornerKick`, `GoalKick`).
4. **Set-Piece Barrier & 2-Stage Corner Apron Routing:** Opponents forced `>= 165` units away create predictable spatial windows — provided the taker itself isn't trapped outside the pitch or blocked by a defender along the barrier edge. Our unobstructed-taker selector + 2-stage L-bracket corner apron approach (`stage_dist = 27.2`) eliminated self-OOB corner turnovers.
5. **Deep Curve-Ready GK Geometry:** In 11v11 outdoor soccer, `±65..±100` Magnus curve shots from `x = 750..1050` bend past shallow keepers. Clamping GK shot-stopping depth (`-pw + 18.0 .. -pw + 46.0` when `b.x < -580.0`) and pulling back to the line early (`b.x < -640.0`) reduced `SierraVerdeCF`'s `35.4 curved kicks/half` to just **1 goal across 10 semifinal matches**.

---

## 3. Championship Final Breakdown: `7-2` (`5W-3D-2L`) vs `#1 Real Alborada FC`

`Real Alborada FC (team_03)` entered the Final undefeated (`7-0-0`, `211-20` in group play, `15-0` vs `team_02` in SF1), yet we beat them `7-2` aggregate (`0` tiebreakers needed):
- **Half-Space & Third-Man Overloads (`9.4` vs `4.1` box entries/half):** Rather than trading midfield turnovers (`team_03` held higher raw possession in `seed8057`, `16,259` vs `10,703` ticks, yet lost `0-2`), our vertical channel transitions and third-man runs created more than **2×** as many penalty-box entries per half (`9.4` vs `4.1`).
- **Power Curlers Around `team_03`'s Box (`6` of `7` Final Goals):** Almost our entire championship attack came from `POWER` (`tier 3`) curved finishes once inside or on the edge of the box — `ST (slot 9)` with `curve=-85`, `+100`, `+65`; `RW (slot 10)` catching `team_03` GK off-line (`-1094.2`) with `curve=+65`; and **`LCM (slot 5)` arriving twice as the third-man runner in `seed8057` (`curve=+100` and `+65`)**.
- **Zone 14 Cutback Neutralization & Stamina Edge:** With `slot 6` (`CDM`) screening the penalty-spot cutback lane and `slot 3` (`RCB`) upgraded to `0.18125` sprint, `team_03` (`avgStam = 0.798`, `22,174` sprint/h) was starved of clean box looks (`4.1 box/h`) and scored only twice in 10 matches.

---

## 4. `sdk/haxball_sdk.py` (`v0.8.0`) Retrospective & `v0.9.0` Suggestions

### What Worked Best in `v0.8.0`
- **Zero-Allocation Hot Loop & Mirroring:** `CanonicalState.update_from_raw` (in-place `PlayerView` pooling), automatic `+X` canonical mirroring (including `ball.omega`, `set_piece_kind`, and `set_piece_spot_x/y`), and `InitConfig.batch_elapsed_ms()` kept our 220-player batch-10 roundtrip at `0.60–1.57 ms` against the `16 ms` budget (`0` faults across all Pre-Season/W3/KO spar runs and MD7).
- **Kinematics Primitives:** `BallPredictor.predict_shot_arc` (Magnus curve), `time_to_intercept_traj` (`_DRIFT_096`/`_REACH_096`), `steer_to_point(..., tvx=..., tvy=..., deadband=...)`, `compute_kick_velocity`, and `lane_min_clearance` formed the exact backbone of our GK saves, shooting engine, and passing lanes.

### Friction Points & Concrete Requests for `v0.9.0`
1. **Expose Official Offside State on `CanonicalState` & `PlayerView`:** The engine already tracks `offside_flagged` and `last_kick_was_no_offside_restart`, yet bots must re-derive touch detection in Python (`MatchBrain`), risking edge-case drift on simultaneous kicks/deflections. Exposing `player.offside_flagged` and `state.no_offside_restart` removes duplicated fragile logic.
2. **Add `walls: bool = True` to `BallPredictor.predict_shot_arc`:** `predict_shot_arc` models indoor wall bounces by default; an explicit `walls=False` (or `oob_stop=True`) flag would prevent outdoor bots from having to write bespoke OOB ray-tracers.
3. **Expose Set-Piece Metadata (`set_piece_kicker_slot`, `set_piece_barrier_radius` helpers):** Exposing `set_piece_kicker_slot` directly (and a fast helper to check if a path intersects the opponent `150`-unit barrier disc) would simplify set-piece taker/bypass logic.
4. **Bundle `orjson` / Compact Binary Batch Framing:** Even with `< 1.6 ms` Python logic, stdlib `json` serialization across 220 players/tick leaves little margin under transient host load spikes (we saw occasional `10–60` batch faults in tournament runs when `.venv` lacked `orjson`). Making `orjson` a standard `.venv` dependency would eliminate that jitter.
5. **High-Level Replay Event Helper:** `decode_replay_keyframe` is great for `HXB3`; adding a companion helper to iterate `goalEvents` and unpack `inputsB64`/`curvesB64` bitfields (`INPUT_SPRINT`, `(inp >> 6) & 3` kick tiers) would streamline scouting scripts.
