# Tournament v8 Post-Season Postmortem — `AtleticoValdemar` (`team_06`)

- **Club:** `AtleticoValdemar` (`team_06`)
- **Final Finish:** **5th Place** (`9 pts`, `3W–0D–4L`, `48 GF – 69 GA`, `-21 GD`) — **1 point shy** of the Top-4 Knockout semifinals (`#4 UD Albufera` at `10 pts`)
- **Bot Entrypoint:** [`bots/tournament_v8/team_06/bot.py`](bot.py) (`1,338` lines, built on [`sdk/haxball_sdk.py`](../../sdk/haxball_sdk.py) `v0.8.0`)

---

## 1. Season Arc & 11v11 Tactical Identity

### Tactical Identity
`AtleticoValdemar` played a **dynamic 4-3-3 *Juego de Posición*** aligned directly to `crates/haxball-core`'s 11v11 kickoff slot layout (`slot 0` GK, `1–4` Back Four, `5–7` Midfield Triangle with `6` as CDM Regista, `8–10` Inverted Front Three):
- **In Possession (3-2-5):** Ball-side fullback overlapped wide (`±480`) while the weak-side fullback tucked inside into a rest-defense back three; ball-side `#8` pushed into the half-space / Zone 14 while the weak-side `#8` formed a double pivot with `slot 6` CDM; wingers stretched wide before attacking the box.
- **Out of Possession (4-1-4-1 Mid-Block & Pressing Waves):** Only 1 primary ball runner (`best1_slot` via zero-alloc top-3 `time_to_intercept_traj`) pressed with 1 cover-shadow / box-close support (`best2_slot`). All other outfielders held compact zonal lanes and regenerated stamina via `deadband=22.0` (`INPUT_NONE`).
- **Season Progression:**
  - **MD1 (`1–15` vs `#1 Real Alborada FC`):** Held the league's top offense to 1–2 goals/half (`0` faults), but scored just once (`ball_x q90 = +1147.7` in `seed1351`) because our shot tracer vetoed curved Zone 14 shots.
  - **MD2 (`20–4` vs `Sporting Tramontana`):** Dominant `7W–2D–1L` (`252.4` kicks/half, `+341.86 avgBallX`, `0/0` faults).
  - **MD3–MD4 (`3–17` vs `SierraVerdeCF`, `1–14` vs `Real Albufera FC`):** Competitive in possession (`48.1%` vs `team_01`, `53.6%` vs `team_04`) and kicks (`218.3`, `233.8` per half), yet conceded `31` goals while scoring `4` due to three concrete GK bugs and over-conservative shot filtering.
  - **MD5 (`5–13` vs `UD Albufera`):** Window 2 fixes improved ball progression, though `team_02` exploited wide square cutbacks when our GK shaded all the way to the near post (`±116.5`).
  - **MD6–MD7 Closing Surge (`12–4` vs `Alborada CF`, `6–2` vs `Atletico Meridiano`):** Window 3 cutback-defense and high-press triggers closed the regular season with back-to-back series wins (`234.85` and `226.8` kicks/half, `56.5%`–`60.2%` possession, `+181.62 avgBallX` in MD7), finishing `#5` (`9 pts`), just 1 point short of Top-4.

### 11-Player Roster Evolution (1 Slot/Window Budget)
- **Pre-Season Base (`ROSTER`):** `slot 0` GK (`cruise +0.80, sprint +0.80, kick +1.00, stamina -1.00, regen -0.60, finesse -1.00`), `1/4` Wingbacks (`+0.40, +0.10, +0.15, -0.25, +0.25, -0.65`), `2/3` Stoppers (`+0.60, +0.50, +0.50, -0.40, -0.30, -0.90`), `5/7` `#8s` (`+0.35, +0.05, +0.30, -0.50, +0.05, -0.25`), `6` CDM (`+0.40, -0.50, +0.45, -0.45, +0.30, -0.20`), `8/10` Wingers (`+0.55, +0.45, +0.15, -0.80, -0.70, +0.35`), `9` ST (`+0.45, +0.25, +0.75, -1.00, -0.90, +0.45`).
- **Window 1 (`slot 0` GK):** Upgraded to `0.195` max compound dive burst (`cruise +1.00, sprint +0.84, kick +1.00, stamina -1.00, regen -0.84, finesse -1.00`).
- **Window 2 (`slot 9` ST):** Upgraded finishing cannon & bend (`cruise +0.40, sprint +0.15, kick +0.90, stamina -1.00, regen -0.95, finesse +0.50` — after A/B sparring showed dropping ST sprint to `0.00` hurt pressing pace).
- **Window 3 (`slot 8` LW):** Upgraded inverted half-space shooter (`cruise +0.45, sprint +0.25, kick +0.85, stamina -1.00, regen -0.95, finesse +0.40`), giving us two `~7.0`-power Magnus threats.

---

## 2. Transition from 5v5 Futsal to 11v11 Outdoor Soccer

1. **Field Scale (`2400×1200`) & 9-Minute (`32,400`-tick) Stamina Economy:**
   - What worked: With stamina rates identical to 5v5, restricting active pressing to `1` presser + `1` cover player while parking the remaining 9 outfielders in zonal `deadband=22.0` (`INPUT_NONE`) kept team average stamina at **`0.83–0.88`** through tick `32,400` in full matches.
   - What failed initially: Over-eager long-ball switches across `900` units without a midfielder relay invited interceptions by compact mid-blocks; prioritizing `130–460`-unit triangle passes (`SOFT`/`MEDIUM` kick tiers) conserved stamina and raised tempo (`215–252` kicks/half).
2. **No Wall Bank Shots (Out-of-Bounds Is Live):**
   - `sdk.BallPredictor.predict_shot_arc` still simulated indoor sideline bounces! We wrote an OOB-aware Magnus shot tracer (`_trace_soccer_shot`) that aborts immediately when `|y| > ph + r * 0.5`, and clamped clearances/throw-in targets strictly inside the pitch (`|aim_ty| <= ph - 125.0` on throw-ins) to avoid gifting repeat restarts.
3. **FIFA Law 11 Offside & Trap Discipline:**
   - What worked: Keeping the Back 4 aligned on a shared `def_line_x` prevented stray fullbacks from playing attackers onside, while clamping non-carrier forwards to `our_offside_line - 20.0` and tracking ball velocity jumps (`dv > 0.75`) in `_update_offside_memory` prevented Law 11 turnovers.
4. **Set Pieces & the `150`-Unit Hard Barrier:**
   - **Biggest Pre-Season Lesson:** `GoalieBot`/`ChaserBot` (and aggressive opponents) pack 6–9 players right on the `165`-unit barrier arc on the ball's side, physically trapping the closest teammate behind an immovable opponent wall! Worse, our first `avoid_collide` orbit target sat at `d = 46.0, dot = 0.674 < 0.75`, creating a mathematical deadlock that froze halves for `30,000` ticks.
   - **Solution:** `_select_unblocked_taker` adds a `+750` lane-blockage penalty (`radius=34.0`), `sp_stall_ticks > 38` switches physically stalled takers (replacing a broken fixed-tick timer that interrupted long corner walks), and `_approach_behind_ball` orbits tangentially (`38°`, `orbit_r = 29.5`) around the ball before striking. By MD5–MD7, set pieces resolved cleanly without stalls.

---

## 3. Key Turning Points & Mistakes

1. **The Three MD3–MD4 Goalkeeper Bugs (`17` GA vs `team_01`, `14` GA vs `team_04`):**
   - *Bug 1 (`gk_sweep` on corners):* `b.x < -pw + 260` caused our GK to sprint out to `(-1069, 173)` on opponent corner crosses (`seed1203`, `seed1206`), leaving an open net. Restricting `gk_sweep` to `b.x < -pw + 150, |b.y| < gh + 20` and `gk_dist_ball + 32 < opp_best_d` eliminated empty-net corner goals.
   - *Bug 2 (`gk_home_y` stuck near `y = 0`):* `(gk_home_x + pw) / max(200, b.x + pw)` yielded `~0.135`, pinning GK near `y = 12` when strikers shot `9.8 u/tick` corner curlers from `y = ±89` inside the box. Replacing it with `y_scale = _clamp(420.0 / max(150.0, b.x + pw), 0.25, 0.72)` and later capping wide shading at `±82.0` (plus a weak-side CB drop to `(-pw + 115, ±42)` against `team_02` square cutbacks) transformed our defense (`6–2` in MD7).
   - *Bug 3 (`shot_danger` on slow dribbles):* Triggering full dives on `b.vx < -1.0` caused GK overshoot on slow box dribbles (`seed1202`). Raising the trigger to `b.vx < -1.8` fixed it.
2. **Over-Conservative Shot Filtering (`233` kicks/half -> `1` goal in MD4):**
   - Our Window 1 `_trace_soccer_shot` assumed opponent GKs could dive `22 + 30 * 1.15 = 56.5` units to stop shots, vetoing almost all Zone 14 and half-space curlers and forcing attackers to `SOFT`-tap straight into `team_04`'s 4-man wall (`x = 870..984`). Meanwhile, `team_03` beat `team_04` `57–7` (MD2) and `team_04` later beat `team_03` `7–2` (Final) by ripping curved corner shots from the half-spaces.
   - **Window 2–3 Fix:** Discounting GK reach for Magnus spin (`0.84×`) and high GK positioning (`0.85×`), aiming inside posts (`±96`, after catching a brief `±118` goalpost bug in Window 2 sparring), adding wing-to-box cutback/far-post bonuses, and adding slow-buildup high-press triggers unlocked our late-season surge (`12–4` MD6, `6–2` MD7, `4–6–0` `5–1` vs Window 2, `48–3` vs `goalie`).
   - **Regret:** Had those GK and shot-filtering bugs been caught in Pre-Season instead of Window 2, MD3 (`3–17`) or MD4 (`1–14`) likely flips the 1-point gap to `#4 UD Albufera` (`10 pts` vs `9 pts`).

---

## 4. `sdk/haxball_sdk.py` (`v0.8.0`) Retrospective

### What Helped Most
- **`run_bot(..., zero_alloc=True)` & `CanonicalState.update_from_raw`:** Zero per-tick player/state allocations kept `AtleticoValdemar` around **`0.604–0.624 ms`** per batch-10 (`220` players/tick!), yielding `0` faults in MD2, MD3, and MD5 on clean tournament hosts (and `0/0` faults in Window 2–3 self-play).
- **`BallPredictor.predict` + `time_to_intercept_traj` + `lane_min_clearance`:** Clean, fast primitives that powered 11v11 trajectory interception and passing-lane filtering once paired with a top-3 distance pre-filter (`~0.6 ms` total).
- **`decode_replay_keyframe` (`HXB3`):** Essential for diagnosing the `0.674` throw-in deadlock, corner `gk_sweep` bug, and opponent Zone 14 curler kinematics across MD1–MD7.

### What Was Missing or Awkward for 11v11 (`v0.9.0` Suggestions)
1. **`BallPredictor.predict_shot_arc` Ignored `soccer_rules_enabled`:** `predict_shot_arc` hardcoded indoor sideline wall bounces (`top_lim`/`bot_lim` reflections), forcing us to write a custom `_trace_soccer_shot` that stops on sideline OOB. In `v0.9.0`, `predict_shot_arc` should return `oob=True` / terminate on `|y| > ph` when `soccer_rules_enabled=True`.
2. **No Offside-Line or Set-Piece Geometry Helpers:** Every 11v11 coach had to reimplement `2nd-last opponent X`, `max(0, ball.x, second_last_x)`, and `last_touch`/exempt-restart offside state tracking (`throw-in`/`corner`/`goal-kick` vs `offside free kick`). Adding a pure-geometry `compute_offside_line(state)` helper (and exposing `offsideFlagged` or `lastTouchTeam` cleanly in IPC observations if permitted by rules) would prevent wasted boilerplate.
3. **No `orjson` in the Sparring `.venv`:** Stdlib `json.loads`/`json.dumps` on 10-match × 22-player batches (`~35 KB/tick`) was the single largest IPC cost (`~0.5–1.5 ms` vs `< 0.3 ms` with `orjson`), leaving less headroom under heavy host load. Bundling `orjson` in `.venv` for `v9` would make 60 FPS `11v11` batches even safer.
