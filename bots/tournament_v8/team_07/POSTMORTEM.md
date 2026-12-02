# Alborada CF (`team_07`) — Tournament v8 Post-Season Postmortem

**Club:** Alborada CF (`team_07`)  
**Bot:** `bots/tournament_v8/team_07/bot.py`  
**Final Standing:** 6th Place — Group Stage `2-1-4` (`7 pts`, `87-98` GF-GA, `-11` GD across 70 halves)

---

## 1. Season Arc & 11v11 Tactical Identity

### Matchday-by-Matchday Record
| Matchday | Opponent | Result | Score | Poss | Kicks/h | Faults | Window Before |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| MD1 | `team_02` UD Albufera | Draw (`3W-4D-3L`) | `11-13` | — | — | — | Pre-Season |
| MD2 | `team_01` SierraVerdeCF | Loss (`2W-2D-6L`) | `8-16` | `32.94%` | `98.45` | `80` | Pre-Season |
| MD3 | `team_05` Atletico Meridiano | Win (`10W-0D-0L`) | `54-0` | `52.35%` | `151.05` | `50` | Window 1 |
| MD4 | `team_03` Real Alborada FC | Loss (`0W-0D-10L`) | `0-43` | `31.01%` | `134.60` | `0` | Window 1 |
| MD5 | `team_08` Sporting Tramontana | Win (`5W-4D-1L`) | `7-5` | `44.04%` | `160.50` | `40` | Window 2 |
| MD6 | `team_06` AtleticoValdemar | Loss (`1W-3D-6L`) | `4-12` | `39.77%` | `123.35` | `70` | Window 2 |
| MD7 | `team_04` Real Albufera FC | Loss (`1W-4D-5L`) | `3-9` | `43.03%` | `146.15` | `0` | Window 3 |

### Tactical Evolution (`4-3-3 -> 3-2-5 / 4-5-1`)
- **Base Alignment:** `Alborada CF` anchored its 11 slots to the engine's 4-3-3 kickoff spawns (`0: GK`, `1: LB`, `2: LCB`, `3: RCB`, `4: RB`, `5: LCM`, `6: CDM`, `7: RCM`, `8: LW`, `9: ST`, `10: RW`).
- **In-Possession `3-2-5`:** When `we_have_control` was true, the ball-side fullback (`LB` or `RB`) pushed wide into attack (`|y| = 445`) while the opposite fullback tucked in with `LCB`/`RCB` (`def_line_x`), `CDM` screened behind the ball (`bx - 180`), and the `#8`s + front three formed five attacking lanes with explicit *Segundo Palo* back-post cutback bonuses (`+85.0` EV in `_best_pass_target`) and 5-curve Magnus finishing (`_SHOT_CURVES_5`).
- **Out-of-Possession Compact `4-5-1`:** Without the ball, wingers (`LW`/`RW`) dropped onto the midfield line (`mid_line_x`) to screen wide lanes while `LCB`/`RCB` pinched narrow (`cb_y = 66` inside `low_box_def`), `blocker_slot` stepped into Zone 14 (`tx = bx - 42`) to contest edge-of-box shots, and `press2_slot` cover-shadowed the opponent's deepest outlet.
- **Final 11-Player `ROSTER` & Window 3 Upgrade:** Window 3 used its single permitted roster edit on **Slot 7 (`RCM #8`)**, raising sprint acceleration and stamina capacity (`sprint: 0.15 -> 0.30`, `stamina: -0.60 -> -0.25`, `finesse: -0.30 -> -0.80`) after MD6 scouting showed our midfield engine draining down to `0.59` average stamina. Final validated `ROSTER`:
  - `0 (GK)`: `cruise +1.00, sprint +0.84, kick +1.00, stam -1.00, regen -0.84, fin -1.00`
  - `1, 4 (FBs)`: `+1.00, +0.40, +0.80, -0.40, -1.00, -0.80`
  - `2, 3 (CBs)`: `+1.00, +0.50, +0.90, -0.50, -1.00, -0.90`
  - `5 (LCM)`: `+1.00, +0.15, +0.75, -0.60, -1.00, -0.30`
  - `6 (CDM)`: `+1.00, +0.64, +0.86, -0.50, -1.00, -1.00`
  - `7 (RCM)`: `+1.00, +0.30, +0.75, -0.25, -1.00, -0.80` *(Window 3 upgrade)*
  - `8, 10 (LW/RW)`: `+1.00, +0.15, +0.75, -0.90, -1.00, 0.00`
  - `9 (ST)`: `+1.00, +0.40, +0.80, -0.80, -1.00, -0.40`

---

## 2. Transition from 5v5 Futsal to 11v11 Outdoor Soccer

- **Pitch Scale (`2400×1200`) & 9-Minute (`32,400`-Tick) Stamina Economy:** With the exact same per-tick sprint drain (`0.0045`) and idle regen (`0.0055`) over a ~3x larger field, naive box-to-box sprinting crippled late-half pressing and shot power (`MIN_FATIGUE_ACCEL_MULT = 0.65`, `MIN_FATIGUE_KICK_MULT = 0.70`). Gating sprints on defensive/race urgency, using `deadband=16..20` cruise-resting zones, and delegating progression to midfield triangles worked cleanly, though keeping stamina penalties (`-0.80` to `-0.90`) on our front three left our forwards vulnerable in sustained pressing battles against higher-tempo possession teams.
- **No-Wall Finishing & OOB Discipline:** Replacing 5v5 wall-bank heuristics with an outdoor Magnus tracer (`_trace_outdoor_shot`, terminating on `|y| > ph - r`) eliminated phantom bank-shot passes and wasted wide clearances. Combining Magnus spin (`_SHOT_CURVES_3` / `_SHOT_CURVES_5`) with goalkeeper-separation scoring (`gk_sep * 0.55`) gave reliable finishing once inside the box (`30-0` vs `goalie` in Window 3 sparring).
- **FIFA Law 11 Offside Tracking:** Because `CanonicalState` does not expose engine offside flags, we tracked `offside_line = max(0.0, bx, opp_max2)`, velocity-discontinuity touch attribution (`dvx^2 + dvy^2 > 0.02` / `kick_cooldown >= 11`), `next_touch_exempt` after throw-ins/corners/goal kicks, proactive `onside_cap` clamping, and retreat recovery for flagged runners (`ctx.est_offside[i]`). That produced `0` offside calls across our Window 3 sparring replays while preserving fast transitions.
- **Set Pieces, Corner-Kick Bump-Loops & Kickoff Stalls:**
  - *Corner-kick bump-loop fix:* Early set-piece positioning steered straight toward the corner spot `(±pw, ±ph)`, causing takers to clip the stationary ball or stall behind the corner arc. We resolved this with two-stage apron staging (`stance_x = pw - 68.0` -> `pw + 20.0` -> `pw + 18.0`), tangential ball-avoidance routing (`cdx^2 + cdy^2 < 1225.0`, detouring `52u` around `(sx, sy)`), a strict position check before kicking (`b_dx > -10.0 or b_dy * side > -10.0`), and a `24`-tick progress stall-mask (`ctx.sp_stalled_mask`) that rotates deadlocked takers.
  - *Kickoff freeze fix:* On `state.is_our_kickoff`, gating immediate `KICK_BITS_MEDIUM` behind `cp.x < bx - 6.0` (otherwise `_steer_behind_ball` with fixed `(0.86, 0.51)` restart aim) eliminated kickoff hesitation/freezes and ensured clean first-tick progression into midfield.
  - *Zero set-piece deadlocks:* Once those fixes landed, MD5–MD7 recorded `0` set-piece stalls, and `slot 0` goal kicks reliably found open outlets via `_fast_lane_clr`.

---

## 3. Key Turning Points & Mistakes

1. **MD4 `0-43` vs `team_03` (`Real Alborada FC`):** Our worst collapse (`31.01%` poss, `134.60` vs `192.15` kicks/h). Against a relentless high-tempo side, our midfield failed to hold central lanes or press Zone 14 (`bx = -450..-260`), allowing repeated clean entries and high-volume shooting while our front three stayed isolated on low-stamina builds. Adding `blocker_slot` and compacting our defensive `y_shift` in Window 2–3 stabilized our box shape afterward.
2. **MD6 `4-12` vs `team_06` (`AtleticoValdemar`):** Dropping a winnable mid-table clash (`39.77%` poss, `123.35` vs `234.85` kicks/h, `70` faults) effectively ended our realistic Top-4 cushion. Scouting revealed two self-inflicted flaws:
   - `my_tti` used `_CRUISE_ACCELS` against sprint-calibrated `_fast_opp_tti`, underestimating our reach and collapsing into 4-5-1 on 50/50 balls, while `align >= 0.87 / 0.89` gates forced the carrier to orbit for extra ticks and lose possession.
   - Our GK bisector `by * (tx + pw) / max(bx + pw, 100.0) * 1.42` collapsed toward `y=0` on close-range box dribbles (`bx < -930`), leaving the near post exposed.
3. **MD7 `3-9` (`1W-4D-5L`) vs eventual Champion `team_04` (`Real Albufera FC`):** Our Window 3 overhaul (sprint-matched TTI, half-split `we_have_control` so defensive `blocker_slot` never turned off in our half, direct inside-lane tackling, GK near-post seal + deeper curve shading, faster `0.62/0.78` pass release, and `ROSTER[7]` stamina upgrade) produced an immediate step change. We posted **`0` IPC faults** (matching MD4's `0` faults) and took **`1W-4D-5L` (`3-9`, `43.03%` poss)** off the same `team_04` squad that dominated `team_01` (`23-2` MD5, `18-1` SF2), `team_02` (`28-1` MD6), and beat `#1 team_03` `7-2` in the Final. Ultimately, MD2/MD6 points dropped and `team_04`'s superior midfield kick volume (`209.25` vs `146.15` kicks/h) kept us at `#6`.

---

## 4. `sdk/haxball_sdk.py` (`v0.8.0`) Retrospective

### What Helped Most
- **Zero-Allocation Infrastructure (`run_bot`, `CanonicalState.update_from_raw`, `BallPredictor`, `cfg.batch_elapsed_ms()`):** Keeping 220-player batch-10 steps in Python under `16 ms` would have been very fragile without in-place state mutation, `MIRROR_LUT`, `orjson`, and an explicit per-batch elapsed timer for graceful degradation (`low_budget`).
- **Exact Physics Constants & Helpers (`PlayerAttributes`, `validate_roster`, `steer_to_point`, `can_kick`, `decode_replay_keyframe`):** Having `tvx`/`tvy` velocity matching, exact `compute_kick_velocity` / Magnus constants, and replay decoding made local sparring and scouting reproducible.

### What Was Missing or Awkward for 11v11 Outdoor Soccer
1. **No Engine Offside State in IPC / `CanonicalState`:** `CanonicalState` exposes `set_piece_kind` and `set_piece_spot_x/y`, but not `offside_line`, per-player `is_offside_flagged` booleans, or `set_piece_touch_exempt`. Every team had to reverse-engineer Law 11 touch attribution in Python from velocity deltas (`dvx, dvy`) and `kick_cooldown`.
2. **`BallPredictor.predict_shot_arc` Assumes Indoor Walls:** `predict_shot_arc` unconditionally reflects the ball off `top_lim`/`bot_lim` using `WALL_ENGLISH_COEF` instead of stopping on sideline out-of-bounds when `cfg.soccer_rules_enabled` is true, forcing custom outdoor tracers in `bot.py`.
3. **11v11 OOB & Corner/Barrier Geometry Helpers:** Set pieces suffered from ball-collision deadlocks and `150u` barrier interference (`SOCCER_SET_PIECE_BARRIER_RADIUS`); the SDK lacks an outdoor ball-detour steering primitive or corner-apron entry helper.
4. **Python Loop Overhead at 22 Players × 10 Matches:** Even with `BallPredictor`, running trajectory TTI (`time_to_intercept_traj` / `_fast_traj_tti`) and multi-target clearance loops in pure Python across 22 players still leaves bots sensitive to host GC/CPU spikes (`70–80` faults in MD2/MD6 before tightening `low_budget` to `4.2 ms`).

### Concrete Suggestions for `v0.9.0`
1. **Expose Authoritative Offside & Touch Metadata on `CanonicalState`:** Add `offside_line: float`, `my_offside_flags: list[bool]`, and `next_touch_offside_exempt: bool` (or `last_touch_team/slot`) to the IPC state and canonical mirror.
2. **Add `soccer_rules_enabled` / `oob_stop=True` Mode to `BallPredictor.predict_shot_arc`:** Terminate and return an OOB outcome on sideline/endline crossings when outdoor soccer rules are active.
3. **Vectorized / C-Backed Batch TTI & Lane-Clearance Helper:** Provide a fast batch helper (computing all `my_tti` + intercept `(x, y)` and `opp_tti` over `pred.xs/ys` in one call) to eliminate Python loop overhead for 11v11 `--timeout-ms 16` budgets.
4. **Set-Piece Taker Routing Helper:** Add a lightweight `steer_around_ball_to_stance(player, spot_x, spot_y, aim_dx, aim_dy, pw, ph)` helper so outdoor bots do not reinvent corner-apron and tangential ball-avoidance routing from scratch.
