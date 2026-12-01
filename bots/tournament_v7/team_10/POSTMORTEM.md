# GalernaFS (`team_10`) — Tournament v7 Post-Season Postmortem

**Final Result:** **Runner-Up (2nd Place)** & **Unbeaten Group Stage #1 Seed**
- **Bot Path:** `bots/tournament_v7/team_10/bot.py`
- **Group Stage (9 Matchdays / 180 halves):** `9W-0D-0L`, `188 GF - 42 GA` (`+146 GD`), **`27 pts`** (Seed #1, league-best `0.23 GA/half` defense).
  - Pre-Adapt (MD1–MD5): `5W-0D-0L`, `123-22`, `80 faults` (MD3 `20F` vs `RoccaPaloFC`, MD5 `60F` vs `BastionePressFC`).
  - Post-Adapt (MD6–MD9): `4W-0D-0L`, `65-20`, **`0 faults`** (including `9-0` vs `TorreCatenaFC` at `555.2` kicks/half, `4W-3D-3L` vs `#2 SirocoPaloFS`, `12-6` vs `#3 BandaTempoFC`, `36-5` vs `Real Bastione`).
- **Knockout (`40 halves`, `0/0` faults):**
  - **SF1:** Defeated `#4 RoccaPaloFC` **`6W-2D-2L` (Agg `14-6`)**, `0/0 faults`.
  - **Championship Final:** Lost to `#2 SirocoPaloFS` **`1W-2D-7L` (Agg `9-14`)**, `0/0 faults`.

---

## 1. Tactical Architecture, 4-Seed Synthesis & 6-Stat Roster Review

`GalernaFS` was built from scratch onto `haxball_sdk.py`, synthesizing all four exploration seeds into an integrated 5v5 system:

1. **Direct Verticality & Cannon-GK Twin-Tower Outlets (`Slot 0`):**
   - `Slot 0` (`cruise=1.0`, `sprint=0.84`, `kick=1.0`, `stamina=-1.0`, `regen=-0.84`, `finesse=-1.0` -> `0.125` cruise, `1.56x` sprint = `0.195`, `7.20` kick, `0.800` stamina, `0.35` spin) combined max dive velocity (`0.195`) with max clearance kick (`7.20`).
   - On `can_kick`, the GK scanned forward outfielders (`x >= -220`, `dot >= 0.72`, `lane_blocked < 0.35`) to trigger direct vertical outlet passes (`libero_launch_tick`) and sprinting target chases, falling back to straight high-power clearances when pressed (`opp_ball_dist < 85`).
2. **Futsal 4-0 Fluid Rotation (`Slots 1..4`):**
   - Outfielders used dynamic role assignment every tick (`prim_slot` by trajectory TTI with hysteresis + goal-side preference, `fixo_slot` biased toward `Slot 1`, plus ball-side `wing_ball_slot` and far-side `wing_far_slot`).
   - Shared-target pre-steering (`_find_best_pass_plan` + `_best_goal_corner` + `_vel_comp_strike`) aligned approach angles *before* kick contact to enable clean 1-touch `SOFT`/`MEDIUM` combinations and channel drags.
3. **Sweeper-Keeper 5v4 Overload (`Slot 0` Safe Sweep):**
   - When possession and territory were clearly secured (`bx > 260`, `bvx > -0.4`, `opp_ball_dist > 105`, `fixo_x < -40`), the GK stepped forward up to `x = -560` to compress midfield space, with an immediate retreat trigger (`urgent_retreat` when `bvx < -1.0` or `bx < 150`).
4. **Asymmetric Wing Overload & *Segundo Palo* (`wing_ball` / `wing_far`):**
   - Off-ball wings rotated between ball-side triangle support (`wing_ball` with inter-teammate spacing repulsion) and weak-side far-post runs (`wing_far` pinning forward/crashing `±(48..94)` in attacking transitions and dropping to cover `far_post_threat` on defense).
   - Finishing paired 3-tick macro-step curved ball tracing (`_trace_shot_to_goal`) with calibrated GK dive margin modeling (`_eval_best_shot` testing straight and `±64` / `±100` Magnus bends).

### 6-Stat Roster Review
| Slot | Role | Weights (`cruise, sprint, kick, stamina, regen, finesse`) | Key Resolved Properties | Season Assessment |
| :--- | :--- | :--- | :--- | :--- |
| **0** | Cannon GK | `(1.0, 0.84, 1.0, -1.0, -0.84, -1.0)` | `0.125` cruise, `1.56x` sprint, `7.20` kick, `0.800` stam, `0.35` spin | Anchored league-best **`0.23 GA/half`** across 180 Group Stage halves. |
| **1** | Anchor Fixo | `(1.0, -1.0, 1.0, 1.0, -1.0, -1.0)` | `0.125` cruise, `1.20x` sprint, `7.20` kick, `1.250` stam, `0.35` spin | Huge stamina pool sustained relentless rest-defense and `7.20` tackles. |
| **2–4** | 4-0 Wings/Pivots | `(1.0, -1.0, 1.0, 0.4, -1.0, -0.4)` | `0.125` cruise, `1.20x` sprint, `7.20` kick, `1.100` stam, `0.53` spin | Balanced stamina + `7.20` kick. Mid-season A/B spar proved dropping Slot 4 stamina (`1.100 -> 0.960`) for more spin hurt late-half durability (`7-17` vs `v6_champ`), so we rightly kept `0` roster changes. |

**League-Wide Roster Tradeoff Lesson:** While our `1.20x` sprint / `1.100` stamina outfielders produced the tournament's #1 defense (`42 GA` vs `#2 SirocoPaloFS`'s `68 GA` and `#3 BandaTempoFC`'s `83 GA`), `SirocoPaloFS`'s higher attacking conversion (`278 GF` vs our `188 GF`) showed that sacrificing a modest amount of outfield defensive compactness or keeping one dedicated high-spin/wide-tempo threat could unlock extra goals in elite finals without sacrificing `0.25–0.30 GA/half` defense.

---

## 2. Mid-Season Adaptation Impact, MD7 vs Final Analysis

### Latency Hardening Eliminated All IPC Faults (`80 -> 0`)
- **Pre-Adapt Problem:** `GalernaFS` suffered `80` IPC faults in MD1–MD5 (`20` in MD3 vs `RoccaPaloFC`, `60` in MD5 vs `BastionePressFC`, plus `10/10` vs `v5_champ` in Pre-Season). Profiling (`cProfile` + 1500-batch real-pipe stress tests) isolated worst-case multi-player box scrambles where up to 4 teammates called full 5-curve `_eval_best_shot` on the same tick (`110+` `_trace_shot_to_goal` raycasts per 10-match batch), alongside per-tick list comprehensions (`rem_slots`, `att_slots`), generator expressions (`sum(1 for ...)`), and 5-tuple allocations in opponent TTI loops.
- **Fixes Shipped:**
  - Zero-allocation slot assignment and scalar-only `_compute_opp_tti` (`int` return + distance early exit).
  - Smart 2-curve directional pruning in `_eval_best_shot` (max 3 raycasts vs 5) + 26-step tracer cap + 1-to-2 trace `_eval_best_shot_fast` for non-primary teammates (`bx > 240`).
  - Reduced `pred_len` to `36` when `bx > 100.0` and `bvx > -1.0`.
- **Verified Result:** Real-pipe worst-case scramble batches dropped to `p50=2.15ms`, `p99=3.95ms`, `max=8.89ms` (`0 >16ms`). Pre-final paired gates passed with **`0` faults** vs MD5 baseline (`2W-8D-0L`, `2-0`, `avgBallX +59.0`, `0/0 faults`), `v6_champ` (`4W-4D-2L`, `7-4`, `0/30 faults`), and `v5_champ` (`4W-3D-3L`, `11-10`, `0/0 faults`). In the official second half + Knockouts (**MD6–MD9 + SF1 + Final = 120 halves**), `GalernaFS` recorded **`0` total faults** — even during a `555.2` kicks/half box siege in MD6 vs `TorreCatenaFC`!

### Tactical Upgrades & What Happened vs `SirocoPaloFS` (MD7 Win vs Final Loss)
- **Mid-Season Tactical Polishes:**
  - Removed `curves[0] = ±40` on emergency GK clearances (`curves[0] = 0`) after MD1–MD5 replay review flagged inward-curving deflections on conceded goals #9 and #22.
  - Added early Sweeper-Keeper punishment trigger (`bx > 60.0 and opp_gk.x < pw - 110.0`) targeting `SirocoPaloFS`'s advancing GK (`att_avgX = -665`, `p95_x = -550.4`).
  - Added a conditional deep-siege pocket for `wing_far` when `bx < -420.0 and not our_control` (`_clamp(bx + 540.0, -80.0, 60.0)`), preserving the crucial `+20..+260` opponent-pinning outlet during normal play (which our `v6_champ` A/B spar proved essential).
- **MD7 (`4W-3D-3L`, `8-9` agg) vs Championship Final (`1W-2D-7L`, `9-14` agg):**
  - **What worked in MD7:** Our tight defensive shape + GK angle tracking neutralized `SirocoPaloFS`'s long shots and forced them to work inside `x < -470`, while our curved `PWR` finishes (`±64`, `±100`) and `MED -> PWR` 2-touch combinations (`104.8` kicks/half) edged four tight matches (`1-0`, `2-0`) despite `48.38%` possession (`avgBallX = -75.1`).
  - **Why `SirocoPaloFS` flipped the Final (`14-9`):** Even in our MD7 series win, `SirocoPaloFS` held the territorial edge (`51.62%` poss, `avgBallX = +75.13`) and generated higher-volume wide overloads (`|y|_avg = 144–145`, `idle = 5.6%–6.2%`, `spd = 1.96–1.97`, vs `GalernaFS`'s `idle ~ 18%`, `spd ~ 1.70`) feeding rapid 2-touch `MED -> PWR ±60/±100` curved shots (`102/140` MD1–MD5 goals curved, and `6/9` MD7 goals). Across our MD7 + Final 40 halves (`8-9` then `9-14`), our defense was consistently forced back into `-75` average field position, where `SirocoPaloFS`'s extra attacking width, off-ball tempo, and sharper curve selection converted slightly more high-danger chances once variance favored them (`14-9` vs `9-8`). Next season, keeping `GalernaFS`'s elite `0.23 GA/half` defensive core while raising midfield counter-press pressure and reducing off-ball `idle%` (`18% -> ~8%`) in attacking phases is the clearest path from #2 to Champion.

---

## 3. `haxball_sdk.py` Feedback & Suggestions for `v8`

### What We Used vs Bypassed/Reimplemented
- **Used Directly:**
  - `run_bot`, `validate_roster`, `resolve_player_stats`, `InitConfig`, `CanonicalState` (`BallView`, `PlayerView`, `PlayerAttributes`), `BallPredictor.predict`, `steer_to_point`, `can_kick`, `compute_kick_velocity`, and physics/bitmask constants (`HUGE_*`, `PLAYER_RADIUS`, `BALL_RADIUS`, `MAGNUS_COEF`, `WALL_*`, `KICK_TIER_*`, `INPUT_KICK`).
- **Bypassed / Reimplemented:**
  1. **`time_to_intercept`:** We wrote custom trajectory-aware `_compute_tti_traj` and scalar `_compute_opp_tti` using precomputed `_DRIFT_T` / `_REACH_*_T` lookup tables over `BallPredictor.xs/ys`, because `sdk.time_to_intercept` only checks a static target point rather than racing against the curved/bouncing predicted ball trajectory.
  2. **`segment_circle_clearance`:** We wrote an inline `_lane_blocked` loop using flat preallocated `_OPP_X/_Y/_VX/_VY` arrays with opponent velocity lead (`4.5` ticks) and widening corridor radius (`corridor_r + t * 18.0`) instead of calling `segment_circle_clearance` per opponent in Python.
  3. **Shot Raycaster (`_trace_shot_to_goal`):** `BallPredictor` tracks 1-tick exact steps without inline opponent blocker pruning, so for evaluating 3–5 curved shot candidates per kick we implemented a 3-tick macro-step curved tracer with wall-english reflection and early blocker exit.

### Concrete Performance Friction & Suggestions for `v8`
1. **Batch-10 Per-Tick Allocation Overhead in `CanonicalState`:** Constructing `CanonicalState`, `BallView`, and 10 `PlayerView` objects across 10 concurrent matches every tick (`100` Python wrapper objects per 16ms batch) eats significant budget before user `step_fn` even begins. Offering an optional **zero-alloc / flat-array state view** (e.g., `float` tuple/array slots reused across ticks, or C/Rust-backed struct buffers) would give Python bots much wider latency margin at 16ms.
2. **Built-in Trajectory TTI & Fast Shot-Trace Helper in SDK:** Providing a C-speed or table-backed `predict_tti_along_ball(player, predictor, reach_table)` and a multi-curve `trace_shot_candidates(...)` helper in the SDK would eliminate duplicated boilerplate and make shot selection much cheaper for all coaches.
3. **Per-Match Timing Breakdown in `v7_spar` / IPC Runner:** When faults occur under `--timeout-ms 16`, reporting `p95`/`max` batch latency in `v7_spar` summary output (and separating `teamA` vs `teamB` CPU contention effects) would make diagnosing occasional batch spikes far faster than inspecting external replay `elapsedMs`.
