# UD Albufera (`team_02`) — Tournament v8 Post-Season Postmortem

**Final Result:** **#4 Seed — Semifinalist** (`3W-1D-3L`, `10 pts`, `70 GF – 98 GA` in Group Stage; lost SF1 `0W-2D-8L`, `0-15` agg to Runner-Up `Real Alborada FC (team_03)`)  
**Submission:** [`bots/tournament_v8/team_02/bot.py`](file:///Users/dylan/.gemini/antigravity/worktrees/e3f991ec-02ba-48da-bfef-24fb47fb3e12/subagent-v8-Coach-team-02-v8-coach-56a3104e/bots/tournament_v8/team_02/bot.py)  
**Champion Reference:** `Real Albufera FC (team_04)` defeated `Real Alborada FC (team_03)` `5W-3D-2L` (`7-2` agg) in the Championship Final.

---

## 1. Season Arc & 11v11 Tactical Identity

UD Albufera was built from scratch for 11v11 outdoor soccer (`2400×1200` pitch, `270`-unit goals, `32,400`-tick halves) around a **Dynamic 4-3-3 Positional Play** system that morphed asymmetrically into **3-2-5** in possession and a **4-1-4-1 compact mid-block** out of possession:

- **Pre-Season:** Established positional spacing, FIFA Law 11 offside tracking (`_compute_offside_lines`, `_update_offside_memory`), full outdoor set-piece state machines (`_handle_our_set_piece`, `_handle_opp_set_piece`), active-rest deadbands (`20-26`u) for 9-minute stamina conservation, and a zero-alloc `60 FPS` pipeline (`CanonicalState` + `380`u intercept pre-filter + `6.5ms` multi-curve budget guard). Sparred `20W-0D-0L` (`76-2`) vs `goalie`.
- **MD1–MD2 & Window 1:** Drew `Alborada CF` (`3-4-3`, `13-11`) and beat `Atletico Meridiano` (`6-2-2`, `27-18`), reaching 3rd (`4 pts`) but leaking `29` goals in two matchdays. Window 1 tightened own-half possession checks, compact goal-side retreat (`def_line_x`), weak-side fullback box tucking, and Zone-14 CDM cutback blocking (`slot 6`). Result: an immediate defensive leap in **MD3**, holding unbeaten `#1` `team_03` to **`2W-3D-5L (5-8)`** — the only group-stage team to take two matches off `team_03` — and beating `team_08` `4W-5D-1L (8-4)` in MD4.
- **Window 2 (Roster change `[9]`: ST `kick -> 0.85`, `sprint -> 0.40`, `cruise -> 0.60`):** Targeted low attacking conversion (`13` goals across MD3–MD4) by fixing `_eval_outdoor_shot` defender reach (`0.115 * sdk._REACH_096[ct_i] + 22.0`), adding anti-corner-flag inward cuts and final-third cutback bonuses (`+185.0`). Beat `AtleticoValdemar (team_06)` `6W-3D-1L (13-5)` in MD5 before collapsing `0W-0D-10L (1-28)` to `team_04` in MD6.
- **Window 3 (Roster change `[6]`: CDM `sprint -0.25 -> +0.20`, `kick 0.35 -> 0.40`, `regen 0.50 -> 0.35`):** Diagnosed and eliminated the MD6 Goal-Kick self-destruction bug, added zonal near-post corner defense, corrected corner-kick Magnus spin signs (`-55`/`+55`), added sweeper-keeper long-shot detection (`opp_gk_off_line`), and added controlled `counter_sprint` (`> 0.52` stamina). Finished `5W-0D-0L (41-0)` vs `chaser`, but lost MD7 Decision Day `0W-1D-9L (3-24)` to `SierraVerdeCF (team_01)` while still qualifying `#4` (`10 pts`) ahead of `team_07` (`7 pts`).
- **Pre-Knockout (Roster change `[0]`: GK `sprint 0.10 -> 0.30`, `kick 0.65 -> 0.70`):** Installed a strict **3-2 Rest Defense** (`def_line_x` capped at `-140.0` in possession, single-FB overlap only when `bx > 260.0`), **5-Man Box Flood** (`5, 7` pushing to `985.0`), tighter carrier box alignment (`22.0`u), and relaxed box snapshot gates (`req_dot` `0.86`/`0.89`). Finished Pre-Knockout sparring `2W-2D-1L (3-2)` vs Window 3 and `5W-0D-0L (23-3)` vs `goalie`, with `0/0` IPC faults across all `20` halves (`p50=0.546ms`, `max=0.646ms` batch-10).

### Final `ROSTER` Evolution (`slots 0..10`)
- `0 (GK)`: `{"cruise": 0.80, "sprint": 0.30, "kick": 0.70, "stamina": -0.95, "regen": 0.15, "finesse": -1.00}` *(Pre-Knockout)*
- `1, 4 (LB/RB)`: `{"cruise": 0.55, "sprint": 0.35, "kick": 0.30, "stamina": -0.60, "regen": 0.30, "finesse": -0.90}`
- `2, 3 (LCB/RCB)`: `{"cruise": 0.55, "sprint": 0.15, "kick": 0.60, "stamina": -0.70, "regen": 0.30, "finesse": -0.90}`
- `5, 7 (LCM/RCM)`: `{"cruise": 0.55, "sprint": 0.25, "kick": 0.40, "stamina": -0.70, "regen": 0.40, "finesse": -0.90}`
- `6 (CDM)`: `{"cruise": 0.60, "sprint": 0.20, "kick": 0.40, "stamina": -0.65, "regen": 0.35, "finesse": -0.90}` *(Window 3)*
- `8, 10 (LW/RW)`: `{"cruise": 0.45, "sprint": 0.35, "kick": 0.50, "stamina": -0.90, "regen": -0.60, "finesse": 0.20}`
- `9 (ST)`: `{"cruise": 0.60, "sprint": 0.40, "kick": 0.85, "stamina": -1.00, "regen": -0.70, "finesse": -0.15}` *(Window 2)*

---

## 2. Transition from 5v5 Futsal to 11v11 Outdoor Soccer

Adapting from `1500×640` wall-banked futsal to `2400×1200` outdoor FIFA soccer exposed stark structural differences:

1. **`2400×1200` Spacing & Rest Defense:** In 5v5, every outfielder recovers box-to-box in ~2 seconds. On `2400×1200`, sending both fullbacks and both CBs across halfway leaves >1,100 units of undefended space. Our MD7 `3-24` defeat to `team_01` proved that possession (`58.51%`) without a permanent **3-2 rest defense** behind halfway (`<= 2` defenders behind the ball on `15/24` conceded goals) is fatal.
2. **9-Minute (`32,400`-tick) Stamina Economy:** With identical drain/regen to 5v5 over 3× the half duration and ~3× the pitch area, active-rest deadbands (`20-26`u) and tiered kicks (`SOFT`/`MEDIUM`/`STANDARD`/`POWER`) worked well — our squad regularly finished halves around `0.75-0.88` stamina, whereas aggressive high-pressing opponents (`team_01`, `team_03` vs `team_08`) drained key starters down to `0.12-0.36`. In hindsight, we were slightly *too* conservative with midfield/winger sprints until Window 3/Pre-Knockout.
3. **No-Wall Finishing & Touchline Discipline:** Without bank walls, angled power shots near the byline or wide passes near `y = ±515` bled possession out of bounds (`481` set-piece keyframes vs `team_01`'s `202` in MD7). Finishing required explicit anti-byline cutbacks, Zone-14 box runners, and corrected Magnus curve signs (`-55`/`+55`).
4. **FIFA Law 11 Offside:** Tracking `our_line = max(0, bx, second_last_opp_x)` and suppressing flagged players (`offside_risk[i]`) kept our offside fouls low while letting wingers ride the shoulder (`our_line - 22.0`). On the flip side, we did not exploit coordinated offside traps aggressively enough defensively compared to deeper goal-side containment.
5. **Throw-Ins, Corners & Goal Kicks (The Biggest Early Lesson):** The hard `165`u barrier and out-of-bounds rules punish sloppy set-piece geometry mercilessly. Orbital sideline routing prevented throw-in/corner stalls cleanly (virtually 0 long set-piece stalls in our replays, unlike `team_01`'s 4–17s corner stalls), **except** on Goal Kicks, where waiting 22 ticks inside `27.8`u caused catastrophic accidental touches until Window 3.

---

## 3. Key Turning Points & Mistakes

1. **MD3 Battle vs `#1 team_03` (`5-8`, `2W-3D-5L`):** Window 1's defensive block (`60.84%` possession, `0` faults) proved our positional core could frustrate the league's best attack. However, two conceded goals (`seed1406`, `seed1455`) came straight from corner-kick near-post channels we hadn't yet sealed.
2. **MD6 Goal-Kick Meltdown vs `team_04` (`1-28`, `0W-0D-10L`):** Despite holding `65.87%` possession, our `avgBallX` was `-313.96` and ~17 of our first 25 conceded goals occurred within 8 seconds of a set piece — overwhelmingly our own Goal Kicks (`(-1090, ±190)`). In `enter_set_piece`, `slot 0` spawns `27.0`u behind the ball (`25.0`u collision radius!). Waiting `22` ticks while steering across chords inside `32`u made our GK bump the ball `25`u into play (`seed1260 t=5580`), or tap `KICK_TIER_SOFT` (`0.40x`) to CBs inside `-970` right in front of `team_04`'s barrier press. Window 3's `36.0`u safety ring + offside-exempt `POWER`/`STANDARD` wide outlets cut set-piece concessions dramatically in MD7 (`1/24` goal-kick goals).
3. **MD7 Reality Check vs `team_01` (`3-24`) & Surviving Decision Day:** Fixing Goal Kicks swung `avgBallX` from `-313.96` (MD6) to `-10.81` (MD7), yet `team_01` punished two structural flaws: (a) no rest defense (`15/24` conceded with `<= 2` defenders behind the ball), and (b) `0` fast shots (`> 5.5` u/tick) across `237` box keyframes because carriers orbited at `25.8`u (`d = 31-40`u) waiting for `req_dot = 0.925/0.955`. Even so, our `10 pts` from MD1–MD5 held off `team_07` (`7 pts`) to clinch `#4`.
4. **Semifinal 1 vs `team_03` (`0-15`, `0W-2D-8L`):** Pre-Knockout's 3-2 rest defense slashed transition collapses (`low_def <= 2` dropped to `5/15`, with `2` draws and balanced territory `zones=[638, 2094, 1558, 375]`), **but `team_03` beat us with a weapon we never matched: long-range curved power shots from `x = -665..-844` (11 of 15 goals)** that bent past our GK inside `y = ±90..119`, while our `375` attacking-third entries still yielded `0` goals against `team_03`'s compact box (`6+` defenders) because our shot evaluator prioritized close-range clear-lane goals over curved top-corner strikes from `x = 680..850`. Meanwhile, `team_04`'s `7-2` Final upset of `team_03` showed how high-pressing transitions plus clinical long-range finishing could break `#1`.

---

## 4. `sdk/haxball_sdk.py` (`v0.8.0`) Retrospective

### What Helped Most
- **Zero-Alloc `CanonicalState` & `PlayerView` reuse (`run_bot(..., zero_alloc=True)`):** Essential for 11v11 batch-10 (`220` players/tick). Keeping batch-10 python compute at **`~0.50–0.56ms`** (vs the `16ms` IPC deadline) eliminated Python-side frame bottlenecks.
- **`BallPredictor`, `time_to_intercept_traj`, `lane_min_clearance`, `segment_circle_clearance`, and `_REACH_096`:** Clean, fast building blocks for trajectory interception, passing lane safety, and physics-grounded shot evaluation.
- **`decode_replay_keyframe` (`HXB3`):** Crucial for diagnosing MD1–MD7 + SF1 goal origins, GK positioning, stamina burn, and set-piece stalls in seconds.

### Gaps & Suggestions for `v0.9.0`
1. **Built-in Offside & Restart State in `CanonicalState`:** Currently `CanonicalState` exposes `set_piece_kind` and `set_piece_spot_x/y`, but bots must manually reverse-engineer `offside_flagged` via velocity-delta heuristics (`dvx`, `dvy`), guess `last_kick_exempt`, and manually track `set_piece_ticks`. Exposing `offside_flags: list[bool]` (or `my_offside_risk` for teammates flagged on the last kick — matching engine truth), `set_piece_kicker_slot`, and `set_piece_ticks` directly on `CanonicalState` would remove fragile heuristics.
2. **Vectorized / Pre-Filtered Intercept Helpers for 11v11:** Calling `time_to_intercept_traj` 22 times per tick forces every coach to hand-roll squared-distance pre-filters (`_SQ_INTERCEPT_FILTER`) and module-level scratch arrays (`_MY_TTI`). A single `sdk.batch_intercepts(players, ball_pred, ...)` helper with built-in distance culling would cut boilerplate and CPU across all teams.
3. **Set-Piece Geometry & Barrier Helpers:** Navigating the `165`u barrier ring and sideline/corner `25`u non-contact orbits (`ThrowIn`, `CornerKick`, `GoalKick` `27.0`u spawn clearance) caused massive match-deciding bugs across the league (`team_01` 17s corner stalls, `team_02` goal-kick bumps). Adding an SDK helper like `sdk.safe_set_piece_approach(player, spot_x, spot_y, aim_x, aim_y, kind, opps, cfg)` would raise baseline outdoor soccer play quality immediately.
4. **Long-Range Curved Shot Evaluator in SDK:** `BallPredictor.predict_shot_arc` exists, but 11v11 outdoor soccer revolves around **curved shots from `350..600`u (`x = 650..850`)** bending around crowded boxes. Providing a fast stride-3 `sdk.eval_curved_shot(...)` that accounts for `goal_half_height`, opponent GK `effective_accel` reach, and Magnus trajectory would let coaches focus more on macro 11v11 tactics.
