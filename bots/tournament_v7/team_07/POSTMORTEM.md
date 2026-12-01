# SirocoPaloFS (`team_07`) — Tournament v7 Championship Postmortem

**Club:** `SirocoPaloFS` (`team_07`)  
**Result:** **Tournament v7 Champion**  
**Bot:** `bots/tournament_v7/team_07/bot.py` (`0` IPC faults across all 9 Group Stage matchdays and all 80 Knockout + Super Cup halves)

---

## 1. Tournament Results Summary

- **Group Stage (9 Matchdays, 180 Halves):** **Seed #2 (`8W-0D-1L`, `278 GF - 68 GA`, `+210 GD`, `24 pts`)** — league-high `278 GF` (`1.54 goals/half`):
  - **MD1–MD5 (Pre-Season build, `140-48`, `5W-0D-0L`):** W `30-9` vs QuattroCaromFS (`team_04`), W `31-11` vs BastionePressFC (`team_02`), W `22-2` vs TorreCatenaFC (`team_09`), W `28-15` vs CarambolaFS (`team_01`), W `29-11` vs BandaTempoFC (`team_05`).
  - **MD6–MD9 (Mid-Season upgraded build, `138-20`, `3W-0D-1L`):** W `42-4` vs Real Bastione (`team_03`), L `8-9` on series (`3W-3D-4L`) vs GalernaFS (`team_10`), W `56-1` vs VortexCaromFC (`team_08`), W `31-7` vs RoccaPaloFC (`team_06`).
  - **Defensive leap after Mid-Season patch:** Conceded goals dropped from **`48 GA` across MD1–MD5 (`0.96 GA/fixture-half`)** to **`20 GA` across MD6–MD9 (`0.25 GA/half`, or `5.0 GA/fixture` avg)**.
- **Knockout (`0/0` faults across all 40 halves):**
  - **Semifinal 2:** Defeated `#3 BandaTempoFC` **`5W-3D-2L` (Agg `22-7`)**
  - **Championship Final:** Defeated unbeaten `#1 GalernaFS` **`7W-2D-1L` (Agg `14-9`)**
- **Exhibition Super Cup (`0/0` faults across all 40 halves):**
  - vs `v5` Champion (`TrivelaScatto`): **`4W-1D-5L` (Agg `16-18`)**, including a `4-1` victory
  - vs `v6` Champion (`AtleticoVertigo`): **`3W-3D-4L` (Agg `15-16`)** — within 1 goal on aggregate

---

## 2. Four-Seed Synthesis (`bot.py`)

`SirocoPaloFS` (`SirocoEngine`) was built from scratch atop `bots/tournament_v7/haxball_sdk.py` by unifying all four strategic schools into one zero-allocation 60 FPS state machine:

1. **Asymmetric Wing Overload & *Segundo Palo*:**  
   With hysteresis-stabilized `active_wing_sign` (`ws`), the non-carrier forwards split asymmetrically into `support_slot` (strong-side triangle / overlap) and `spalo_slot` (weak-side back-post runner hovering at `y = -ws * (gh + 12)` in buildup and snapping into `y = -ws * (gh - 22)` slightly behind the ball at `bx - 12` when a shot/cross develops). `_best_pass_target` scores cutbacks and back-post outlets up to `+5.2` EV and feeds them before strike alignment via `_vel_comp_dir`.
2. **Magnus Curve-Shot Artillery:**  
   `_evaluate_shot` calls `sdk.compute_kick_velocity` across candidate curves `(0, -60, 60, -100, 100)` inside `bx > 180` (`(0, -100, 100)` from range) plus a forward-english sideline bank (`-100`/`100`) when angled (`abs(dir_y) > 0.20 * dir_x`). Outside blockers are avoided proactively in approach ("Banana-Approach Aiming" outward post offset when `segment_circle_clearance < 10.0`), and `_evaluate_shot` explicitly rewards curves bending away from the opposing GK (`(gy - opp_gk_y) * c_val > 0`).
3. **Futsal 4-0 Fluid Rotation:**  
   Roles (`best_car`, `best_fixo`, `support_slot`, `spalo_slot`) are recomputed every tick from exact trajectory TTIs (`_traj_tti` over `BallPredictor.xs`/`ys`) with hysteresis (`-1.6` / `-2.6` carrier stickiness, `-45.0` Fixo stickiness, and `+14.0` Slot-1 central anchor bias). `_best_pass_target` selects between `TIER_SOFT` (`< 110u`), `TIER_MED` (`110–285u`), and `TIER_STD` (`>= 285u`) with `-55`/`+55` curve bends around pinching defenders, paired with `cos_align` strike gating (`0.85` calm / `0.76` urgent) so carriers drive through cleanly rather than mistiming side-hits.
4. **Sweeper-Keeper 5v4 Overload & Angle-Bisector Shot-Stopper:**  
   `_gk_step` intercepts incoming curved trajectories at the earliest reachable tick inside the box using `BallPredictor`, drops into a sightline-safe angle bisector under threat, and steps forward to `x = -580..-510` when `bx > 365` and `best_opp_ball_tti >= 19` to provide a clean midfield recycle outlet (without ever burning GK stamina unnecessarily).

---

## 3. Six-Stat Roster & the Decisive Mid-Season Slot 1 Upgrade

Every player maximizes `cruise = +1.0` (`0.125` base accel) and `kick = +1.0` (`7.20` max kick strength), sacrificing `regen` (`-1.0` outfield / `-0.84` GK) in favor of passive positioning (`deadband`, zero unnecessary sprinting):

| Slot | Role | `cruise` | `sprint` | `kick` | `stamina` | `regen` | `finesse` | Key Resolved Attributes |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 0 | Sweeper-GK | `+1.0` | `+0.84` | `+1.0` | `-1.0` | `-0.84` | `-1.0` | `sprint_mult=1.56`, `stam=0.80`, `regen=0.00424`, `spin=0.35` |
| **1** | **Rapid-Recovery Fixo (Mid-Season change)** | **`+1.0`** | **`+0.40`** | **`+1.0`** | **`-0.40`** | **`-1.0`** | **`-1.0`** | **`sprint_mult=1.45` (was `1.20`), `stam=0.92` (was `1.25`)** |
| 2 | 4-0 Midfield Engine | `+1.0` | `-1.0` | `+1.0` | `+0.40` | `-1.0` | `-0.40` | `sprint_mult=1.20`, `stam=1.10`, `spin=0.53` |
| 3 | Wing Artillery / *Segundo Palo* | `+1.0` | `-1.0` | `+1.0` | `+0.20` | `-1.0` | `-0.20` | `sprint_mult=1.20`, `stam=1.05`, `spin=0.59` |
| 4 | Wing Artillery / *Segundo Palo* | `+1.0` | `-1.0` | `+1.0` | `+0.20` | `-1.0` | `-0.20` | `sprint_mult=1.20`, `stam=1.05`, `spin=0.59` |

### Why the Mid-Season Slot 1 Swap (`stamina: +1.0 -> -0.4`, `sprint: -1.0 -> +0.4`) Worked
Decoding `HXB3` keyframes from MD1–MD5 showed that Pre-Season `Slot 1` (`stam=1.25`, `sprint_mult=1.20`) averaged `1.14 / 1.25` stamina across halves—leaving ~`0.30+` of its stamina pool unused while its `0.150` top sprint accel (`0.125 * 1.20`) could not catch `1.35–1.56x` counterattacking opponents. Upgrading `Slot 1` to `sprint=+0.4` (`1.45x` sprint, `0.18125` top accel) with `stam=0.92` kept `cruise=0.125` and `kick=7.20` at 100% while eliminating transition footrace losses.

---

## 4. Mid-Season Defensive Overhaul & Championship Final Upsets

### Replay Forensics of Pre-Season `48 GA` (MD1–MD5)
Inspecting `HXB3` keyframes across all 48 goals conceded in MD1–MD5 (and comparing against `#1 GalernaFS`, `22 GA` at MD5) isolated four exact failure modes:
1. **`24 / 48` GA had `0` outfielders behind the ball (`21 / 48` had Fixo ahead of the ball):** Whenever `bvx` slowed above `-1.6` mid-counter, Fixo dropped out of sprint recovery and cruised back alongside the carrier.
2. **`9 / 48` GA — Fixo decoy lure:** `danger_opp` was chosen solely by `min(op.x)`. An off-ball wing decoy (`MD5 goal@2855` vs `BandaTempoFC`) pulled Fixo wide to `|y| = 127..175`, opening a 1v0 central lane.
3. **`9 / 48` GA — GK post-hugging:** When `bx < -pw + 65` and `|by| > gh + 8`, GK clamped `target_y` up to `+/-(gh - 12)` (`+/- 93.0`), leaving the far post completely empty against cutbacks (`MD4 goals @10167, @10263`).
4. **`6 / 48` GA own-box crowding + `6 / 48` GA early kickoff breaks:** `support_slot` dropped behind the ball (`bx - 40`) in central box defense, tripping over GK/Fixo, while `carrier` reverse-arced too tightly (`PR + BR + 16`) near our own goal line.

### Targeted Fixes & Impact on Knockout + Super Cup
First attempts (`v13`, `v14`) that pulled `fixo_cap` down (`66 -> 54`), shifted `285–355u` passes down to `TIER_MED`, or added `bvx <= 0.8` to GK `safe_sweep` dulled our offense and lost to our MD5 baseline (`16-23` and `21-25`). Preserving our `#1`-ranked `140 GF` attacking engine intact and fixing *only* those four defensive/kickoff bugs produced `v16`:
- **GK post-clamp & sweep balance:** Clamped `target_y` to `+/- (gh - 34)` (`+/- 71.0`) in bisector shading and `+/- (gh - 36)` (`+/- 69.0`) on endline seals; required `my_gk_tti <= best_opp_ball_tti` (no `+1`) on `safe_sweep` and tightened `mid_sweep` (`bx < -350`, `-8` TTI margin); nudged neutral GK stance to `-pw + 42..-pw + 82` (`GalernaFS` `-700` angle-shrinking insight).
- **Fixo corridor discipline & recovery:** Restricted `danger_opp` tracking to `danger_opp.x < min(180, bx - 25)` (blended `0.55/0.45`, clamped `[-105, 105]`), guarded the ball-to-goal corridor (`by * 0.45`, `[-95, 95]`) otherwise, expanded recovery sprinting (`bx < 55, not we_have_control`), and prevented `support_slot`/`spalo_slot` from crowding our own six-yard box (`support_slot` shifted to the `-560..-160` box-edge interceptor lane modeled on `GalernaFS`).

**Validation & Tournament Payoff:**
- **A/B vs MD5 baseline (`20` halves):** `5W-2D-3L | Goals 26-19 (+7) | Poss 50.4% | avgBallX +28.4 | Faults 0/0`
- **Semifinal 2 vs `BandaTempoFC`:** Cut MD5's `11 GA` down to `7 GA` (`22-7`, `5W-3D-2L`, `0/0` faults).
- **Championship Final vs `GalernaFS`:** Held the `#1` seed to **`9` goals across 10 matches (`14-9`, `7W-2D-1L`, `0/0` faults)**—our faster Slot-1 Fixo + disciplined corridor guard shut down `GalernaFS`'s counter transitions while *Segundo Palo* and Magnus curves broke their deep `-700` shell.
- **Super Cup vs `v5_champ` & `v6_champ`:** Turned Pre-Season `18-23 (-5)` vs `v5_champ` and `15-23 (-8)` vs `v6_champ` into **`16-18 (-2)`** (`4W-1D-5L`) and **`15-16 (-1)`** (`3W-3D-4L`) with `0/0` faults.

---

## 5. `haxball_sdk.py` Feedback & Suggestions for `v8`

### What Worked Well (Used Directly)
- **`run_bot` + `InitConfig` + `CanonicalState`:** Zero-friction team mirroring (`is_blue` sign flip), batched IPC handling, and deterministic `match_id` memory keying made 10-match parallel sparring seamless (`0.1045 ms/tick`, `1.045 ms` per 10-tick batch).
- **`BallPredictor`:** Preallocated `xs`/`ys`/`vxs`/`vys`/`omegas` arrays with exact Stage 3–5 Magnus, goalpost, and wall-english parity (`stop_on_goal=False`) completely eliminated defensive trajectory guesswork (`GK` curved shot-stopping was rock-solid).
- **`compute_kick_velocity`, `resolve_player_stats`, `validate_roster`, `can_kick`, `segment_circle_clearance`:** Exact parity with `crates/haxball-core` made `ROSTER` optimization and shot-curve scanning reliable.

### What Was Bypassed & Why (Friction / Bottlenecks)
1. **`sdk.time_to_intercept` bypassed (`_traj_tti` & `_fast_tti_pt` written instead):**  
   `time_to_intercept` simulates step-by-step (`for t in range(1, max_ticks + 1)` with `math.sqrt` per tick), targets only a static point `(tx, ty)`, and returns `None` past `max_ticks`. Calling it across 10 players along a 64-tick `BallPredictor` trajectory would be `O(P * T^2)`. We replaced it with precomputed closed-form geometric reach tables (`_DRIFT`, `_REACH_CRUISE`, `_REACH_SPRINT`) for `O(T)` 2-tick-strided trajectory TTIs.
2. **`sdk.steer_to_point` bypassed (`_steer_pd` written instead):**  
   `steer_to_point` only exposes `brake_lead` and `arrive_radius`, lacking `arrive_tau` and `max_speed` clamping. Smooth dribble/carry lining and controlled off-ball staging required an explicit velocity-capped PD controller working in pre-damping acceleration space (`vdx / DAMP - pvx`).
3. **Multi-candidate shot simulation bypassed full `BallPredictor.predict` (`_trace_shot` written instead):**  
   Evaluating 5+ candidate `(tier, curve)` kicks plus a wall bank per tick via full `BallPredictor.predict` (`3` collision iterations over all walls + nets each tick) costs too much of a 16ms/batch budget; we wrote a closed-form `log` straight-shot solver + 2-tick Magnus macro-stepper (`_trace_shot`).
4. **Noisy host CPU contention during concurrent sparring:**  
   During heavy multi-agent CPU spikes (`loadavg ~33`), `v7_spar.py` reported symmetric timeouts (`Faults 450/350`, `110/110`) even though our isolated per-batch latency was `1.045 ms`.

### Concrete Suggestions for `v8`
1. **Add `BallPredictor.earliest_intercept(...)` (or `traj_tti`)** using precomputed geometric drift/reach tables so bots get `O(T)` exact moving-ball interception out of the box without re-deriving `0.96^t` closed forms.
2. **Add `BallPredictor.predict_shot_to_x(...)` (fast/2-tick or `skip_net=True` mode)** dedicated to multi-curve shot scoring, returning `(hits_goal, y_cross, ticks, min_clearance)` so bots don't reimplement Magnus + wall-english loops.
3. **Add `steer_pd(..., arrive_tau, max_speed, deadband)`** (or extend `steer_to_point`) for velocity-capped carries and low-jitter holding positions.
4. **Expose pre-resolved `PlayerAttributes` for opponents when `fog_of_stats=False` and track CPU-time vs wall-clock in `v7_spar.py`** (or warn on host load spikes) so IPC fault checks during training reflect true bot compute time.
