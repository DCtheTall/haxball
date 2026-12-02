# Real Alborada FC (`team_03`) — Tournament v8 Post-Season Postmortem

**Club:** `Real Alborada FC` (`team_03`)  
**Finish:** **🥈 Runner-Up (2nd Place)** — **#1 Seed (`7-0-0`, `211 GF - 20 GA`, `+191 GD`, `21 pts`)**  
**Bot Path:** `bots/tournament_v8/team_03/bot.py` (`sdk/haxball_sdk.py` `v0.8.0`)

---

## 1. Season Arc, Results & 6-Stat Roster Evolution

### Tournament Results
- **Group Stage (`7-0-0`, `211-20`, `+191 GD`, #1 Seed):**
  - **MD1** vs `AtleticoValdemar (team_06)`: **W `15-1`** (`7W-3D-0L`)
  - **MD2** vs `Real Albufera FC (team_04)`: **W `57-7`** (`10W-0D-0L`)
  - **MD3** vs `UD Albufera (team_02)`: **W `8-5`** (`5W-3D-2L`)
  - **MD4** vs `Alborada CF (team_07)`: **W `43-0`** (`10W-0D-0L`)
  - **MD5** vs `Atletico Meridiano (team_05)`: **W `77-1`** (`10W-0D-0L`)
  - **MD6** vs `SierraVerdeCF (team_01)`: **W `7-4`** (`3W-5D-2L`)
  - **MD7** vs `Sporting Tramontana (team_08)`: **W `4-2`** (`3W-6D-1L`)
- **Knockout Stage:**
  - **Semifinal 1** vs `#4 UD Albufera (team_02)`: **W `15-0`** (`10W-0D-0L`, `avgBallX +107.0`)
  - **Championship Final** vs `#2 Real Albufera FC (team_04)`: **L `2-7`** (`2W-3D-5L`, `avgBallX -48.1`)

### 11v11 Tactical Identity & 1-Slot Stat Upgrades
`Real Alborada FC` was built around the engine's native 11v11 `4-3-3` kickoff lanes (`0: GK`, `1-4: LB/LCB/RCB/RB`, `5-7: LCM/CDM/RCM`, `8-10: LW/ST/RW`), shifting fluidly between:
- **In Possession (`3-2-5` Positional Play):** Ball-side fullback overlaps wide (`±505`), weak-side fullback inverts into a 3-man rest defense (`LCB/RCB/FB`), `CDM` + weak-side `CM` form a double-pivot triangle, and `LW/ST/RW` + ball-side `CM` attack the half-spaces, penalty spot, and *Segundo Palo* far post.
- **Out of Possession (`4-4-2` Compact Block & Offside Trap):** Synchronized flat back-4 steps up (`+55`) on pressing cues / opponent back-passes (`b.vx > 0.7`) and drops (`-85`) when an opponent carrier has unpressured time (`nearest_my_ball > 155, b.vx < -0.6`).

Across the four adjustment windows (`<= 1` slot changed per window), replay stamina forensics (`0.90–1.05` unused midfield/LB stamina) drove four targeted upgrades:
1. **Window 1 (`Slot 6 CDM`):** `sprint: -0.60 -> +0.20`, `kick: +0.90 -> +1.00`, `stamina: +0.30 -> -0.60` (`0.175` sprint, `7.20` kick, `0.88` stam) — tested `+1` (`1-0`, `0/0` faults) vs MD2.
2. **Window 2 (`Slot 7 RCM`):** `sprint: -0.50 -> +0.20`, `kick: +0.70 -> +1.00`, `stamina: +0.40 -> -0.60` — tested `+2` (`2-0`) vs MD4 and `51-2` vs `goalie`.
3. **Window 3 (`Slot 5 LCM`):** `sprint: -0.50 -> +0.20`, `kick: +0.70 -> +1.00`, `stamina: +0.40 -> -0.60` — completing an all-`0.175`-sprint / `7.20`-kick central midfield (`+1`, `4-3` vs MD6; `56-0`, `0/0` faults vs `goalie`).
4. **Pre-Knockout (`Slot 1 LB`):** `sprint: +0.40 -> +0.60`, `kick: +0.60 -> +0.80`, `stamina: 0.0 -> -0.40` (`0.1875` sprint, `6.76` kick, `0.92` stam) — tested `+3` (`5-2`, `5-0` Blue sweep) vs MD7 and `52-0` (`0/0` faults) vs `goalie`.

---

## 2. Transition from 5v5 Futsal to 11v11 Outdoor Soccer

Adapting from `1500×640` 5v5 wall-bank futsal to `2400×1200` 11v11 outdoor soccer (`32,400`-tick halves) required four fundamental architectural breaks:

1. **Positional Economy & 9-Minute Stamina (`deadband` Active Rest):**
   With identical stamina drain/regen rates on a 3× larger field, chasing/sprinting box-to-box empties a player in `3.5s`. Assigning strict 11-zone anchors with `sdk.steer_to_point(..., deadband=10..16)` (`INPUT_NONE` triggers `4×–8.5×` faster idle regen) and reserving sprint strictly for GK saves, defender recovery (`p.x > b.x + 90`), contested TTI races, and breakaways kept end-of-half stamina healthy throughout (`avg 0.63–0.96`, `min >= 0.29` in the Championship Final).
2. **No Wall Bank Shots — Outdoor OOB Discipline:**
   Using `BallPredictor(cfg)` (`soccer_rules_enabled=True`) eliminated phantom boundary bounces, and our custom stride-3 `_trace_outdoor_shot` immediately aborted trajectories crossing `|y| > ph + 5` (OOB) instead of scoring false wall-bank EV. Passing targets were clamped strictly inward (`|ty| <= ph - 65`), cutting sideline giveaways.
3. **FIFA Law 11 Offside Tracking & Traps:**
   Tracking `offside_line = max(0.0, ball.x, second_last_opp_x)` alongside open-play touch detection (`kick_cooldown` + velocity delta, accounting for `ThrowIn`/`CornerKick`/`GoalKick` exemptions) virtually eliminated offsides (`0` offsides conceded in MD6 vs `SierraVerdeCF` and `0` in all 7 Final replays; only `1`–`2` in SF1/MD1). However, clamping forwards conservatively (`<= offside_line - 12..18`) while defending deep also limited early outlet depth against aggressive high-pressing opponents.
4. **Set Pieces & 165-Unit Barrier Traps:**
   Pre-season replay forensics uncovered two critical outdoor set-piece traps that initially stalled halves for `20,000+` ticks:
   - **Barrier-wall lock:** Against chaser swarms pinned at `165`u on the pitch-side of a throw-in, a naive closest-slot taker got physically blocked trying to walk straight through the wall. Selecting unblocked takers (`lane_min_clearance > 10`) plus outside-barrier detour routing eliminated every stall (`max <= 6–9` keyframes).
   - **Passive body-touch OOB & apron fixed points:** Because Stage 4 disc-disc contact by the taker puts a set piece in play, approaching a throw-in/corner from inside the field bumped the ball right back out of bounds. Guaranteeing a strictly behind-the-ball apron arc (`(sx - ux*38, sy + sign_y*34)`) plus a `95`-tick fail-safe solved both throw-ins and corners (`Slot 0` Goal Kicks waited `30` ticks and banned cross-box passes).

---

## 3. Championship Final Forensics (`2-7` vs `Real Albufera FC`)

After beating `Real Albufera FC (team_04)` `57-7` in MD2, `team_04` rebuilt aggressively across Windows 1–3 (`23-2` vs `SierraVerdeCF`, `28-1` vs `UD Albufera`, `18-1` vs `SierraVerdeCF` in SF2) and flipped the Final `7-2` (`5W-3D-2L`). Inspecting all 7 saved Final replays reveals why:

1. **Territorial Compression Despite Lower Possession:**
   In the Final highlight (`seed8057`, `0-2`), `Real Alborada FC` held **`60.3%` possession (`16,259` vs `10,703` ticks)** and more kicks (`246` vs `213`), yet `Real Albufera FC` held **`+162.5` canonical `avgBallX`** (`-48.1` canonical `avgBallX` for us across the Final vs `+107.0` in SF1!). `team_04` pushed its midfield (`LCM/RCM = +47/+31`) and front three (`+199/+285/+226`) far higher into our build-up zone (`CBs` pushed to `-365` and GK to `-1117`, stepping up to `-1062` in possession), pinning our defensive line at `-403` (`-317` FBs) and converting clearances into `213` throw-ins and `16` corners in our half (vs only `6` corners for us).
2. **Box Cutbacks Overpowered Single-Corridor Coverage (`6/7` Conceded Goals):**
   Six of `team_04`'s seven Final goals (`seed8002@20517`, `seed8003@17893`, `seed8003@22395`, `seed8005@22228`, `seed8057@9908`, `seed8057@21197`) originated from rapid wide-to-central penetrations inside `x = -1017..-1196`, dragging our ball-side defender & GK toward the near post (`ourGK` at `±73..±100`) before sliding or cutting back into the central 6-yard mouth (`-1237, -49` / `-1238, -46`). Even after fixing our Window 1 `we_have_control` bug and Window 2 `-1145` fullback seal, our passive `4-4-2` line dropped too deep (`-403` avg) under high press, conceding territorial control of the flanks (`x = -900..-1150`) instead of contesting higher in midfield (`x = -250..0`) and forcing `team_04` backward.
3. **Final-Third Conversion Gap Under High Pressure:**
   We had beaten `team_04`'s high line twice on clean transitions (`seed8006@15626` curved rocket from `1048`, `seed8051@13342` central break), but generated only `6` corners and `2` goals across 7 Final halves. Our Pre-Knockout curved-blocker + `time_to_intercept` GK reach upgrade improved shooting willingness (`15-0` in SF1 vs `UD Albufera`), yet against `team_04`'s compact `-365` rest defense and `-1062` sweeper-GK, our single-carrier dribble + pass rhythm lacked fast 1-touch triangle layoffs in the `-200..+300` progression zone to bypass their front press cleanly.

---

## 4. `sdk/haxball_sdk.py` (`v0.8.0`) Retrospective

### What Worked Great
- **`run_bot` + `CanonicalState` (`zero_alloc=True`, `disable_gc=True`):** Eliminated GC pauses and per-tick allocations across 22-player batches. Paired with `cfg.batch_elapsed_ms()` adaptive guards and O(1) distance pre-filtering, `Real Alborada FC` benchmarked at **`p50 = 0.341 ms`, `p95 = 0.387 ms`, `max = 0.518 ms`** per 10-match batch (`220` players/tick) and recorded **`0` IPC faults** under normal host load (`0/0` in MD2, MD4, W1, W3, KO Run 2, SF1 half1, Final half2).
- **`BallPredictor` (`soccer_rules_enabled=True`) & `time_to_intercept` / `time_to_intercept_traj`:** Table-backed `_DRIFT_096`/`_REACH_096` made moving-ball TTI and opponent GK reachability fast and exact.
- **`lane_min_clearance` & `compute_kick_velocity`:** Crucial for OOB-safe passing lanes and Magnus curve evaluation.

### What Was Missing or Awkward for 11v11 Outdoor Soccer
1. **`BallPredictor.predict_shot_arc` Still Hardcodes Wall Bounces (`v7` Futsal Legacy):**
   `predict_shot_arc` unconditionally reflects off `±ph` sidelines and `pw` endlines even when `cfg.soccer_rules_enabled` is `True`. We had to write a custom `_trace_outdoor_shot` so curved shots going OOB returned `False` rather than hallucinating futsal wall banks, and check non-GK blockers inline along the curve.
2. **No Offside State or Last-Touch Metadata in `IpcMatchState`:**
   `CanonicalState` exposes `set_piece_kind` and `set_piece_spot`, but not `offsideFlagged` (for own players, or `lastTouchTeam` / `noOffsideRestart`). Every bot must reverse-engineer open-play touches from `kick_cooldown` spikes and ball velocity impulses.
3. **No Set-Piece Barrier Geometry / Routing Helper:**
   Navigating around `150 + 15 = 165`u opponent barrier arcs on throw-ins without passive-touching the ball out of bounds required custom apron-arc and barrier-detour logic.

### Concrete Suggestions for `sdk v0.9.0`
1. **Make `BallPredictor.predict_shot_arc(..., soccer_rules_enabled=...)` Outdoor-Aware:** Abort with `(False, x, y, t, 0)` on sideline/endline OOB when `soccer_rules_enabled=True`, and add optional `blockers` / `ignore_player` inline clearance checking along the curved arc.
2. **Expose `offsideLine` & `myOffsideFlagged` (or `lastTouchTeam`) in `IpcMatchState` / `CanonicalState`:** Removing guesswork on passive body-touches after exempt restarts prevents unnecessary conservative retreating.
3. **Expose `setPieceTakerSlot` (already `Some(0)` on Goal Kicks) & `steer_around_circle(...)`:** A lightweight tangent-avoidance helper for circling a static ball or `165`u barrier without accidental passive contact would save every coach boilerplate and eliminate set-piece deadlocks.
4. **Install `orjson` in the Default `.venv`:** Under concurrent multi-bot CPU spikes, `json.loads`/`json.dumps` on 22-player batch-10 payloads is the main remaining IPC bottleneck; having `orjson` present in `.venv` unlocks the SDK's existing fast path automatically.
