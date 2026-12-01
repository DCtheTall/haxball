# Tournament v7 Post-Season Postmortem — `team_03` (`Real Bastione`)

## 1. Final Season Summary & 4-Seed Synthesis

- **Club:** `Real Bastione` (`team_03`)
- **Final Group Stage Standing:** 10th of 10 — `0W-0D-9L`, `40 GF - 292 GA` (`-252 GD`), `0 pts`, `70` total faults (`70` in MD5; **`0` faults across MD1–MD4 and MD6–MD9**).
- **Split Half-Season Trajectory:**
  - **MD1–MD5 (Pre-Season build):** `0W-0D-5L`, `17 GF - 151 GA` (`3.4 GF / 30.2 GA per matchday`), `70` faults.
    - MD1: `2-37` (`0W-1D-9L`) vs `VortexCaromFC`
    - MD2: `3-40` (`0W-0D-10L`) vs `RoccaPaloFC`
    - MD3: `4-32` (`0W-0D-10L`) vs `QuattroCaromFS`
    - MD4: `3-26` (`0W-0D-10L`) vs `BastionePressFC`
    - MD5: `5-16` (`0W-4D-6L`) vs `TorreCatenaFC`
  - **MD6–MD9 (Mid-Season `v21` build):** `0W-0D-4L`, `23 GF - 141 GA` (`5.75 GF / 35.25 GA per matchday` against 4 of the top 6 clubs, including both finalists), **`0` faults across all 80 halves**.
    - MD6: `4-42` vs `SirocoPaloFS` (Champion)
    - MD7: `3-29` vs `BandaTempoFC` (3rd)
    - MD8: `11-34` (`1W-1D-8L`, first match victory) vs `CarambolaFS` (6th)
    - MD9: `5-36` vs `GalernaFS` (1st in Group Stage, Runner-up)

### 4-Seed Tactical & Roster Synthesis
- **6-Stat Zero-Sum Roster (kept across Pre-Season and Mid-Season after A/B validation):**
  - **Slot 0 (Cannon Sweeper-GK):** `{"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -1.00, "regen": -0.84, "finesse": -1.00}` (`0.125` cruise, `0.195` sprint, `7.20` kick, `0.80` stamina, `0.0042` regen, `0.35` spin).
  - **Slot 1 (Catenaccio Fixo):** `{"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 1.00, "regen": -1.00, "finesse": -1.00}` (`0.125` cruise, `0.150` sprint, `7.20` kick, `1.25` stamina, `0.0040` regen, `0.35` spin).
  - **Slots 2–4 (Pivot & Wing / *Segundo Palo* Alas):** `{"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40}` (`0.125` cruise, `0.150` sprint, `7.20` kick, `1.10` stamina, `0.0040` regen, `0.53` spin).
- **Tactical Synthesis:**
  1. **Low-Block *Catenaccio* & Counter-Trap:** Dedicated Slot 1 anchor + angle-bisector GK + compact defensive shell (`I-line` weak-side tracking and immediate vertical clearances under box pressure).
  2. **Sweeper-Keeper 5v4 Overload:** `0.195` sprint GK with curved-shot goal-line clamping, uncontested sweeps, and late-trailing midfield push (`chase_game`).
  3. **Asymmetric Wing Overload & *Segundo Palo*:** Dynamic role rotation across Slots 2–4 into `best_prim` carrier, ball-side cutback trailer, and weak-side far-post poacher, paired with `_trace_shot_outcome` evaluating `±60`/`±100` *Trivela* curlers and wall-english bank shots.
  4. **Direct Verticality & Cannon-GK:** `7.20` kick power across all 5 slots (`cruise=1.0, kick=1.0`) for vertical outlet passes and full-power shot-stopping parries.

---

## 2. Honest Root-Cause Analysis: Why `Real Bastione` Struggled Against the Field

Scouting replay forensics across `matchday_1..5` (comparing `Real Bastione` directly against `GalernaFS`, `SirocoPaloFS`, and `BandaTempoFC`) plus pre-season / mid-season sparring exposed four structural reasons for our `40-292` season:

1. **Passing & Curve Conversion Deficit (`GalernaFS` `54.4 MED/h, 32.1 curves/h` vs our `4.0–8.3 MED/h, 2.5–5.2 curves/h`):**
   - Even after fixing our Pre-Season backward-dribble bug and unlocking `±60`/`±100` *Trivela* traces, `Real Bastione` still kicked **`60.9 STD/h`** (`75%` of all kicks) against top opposition and only **`8.3 MED/h`** / **`5.2 curves/h`**.
   - `GalernaFS` built almost entirely through rapid curved `_TIER_MED` triangles (`54.4 MED/h`, `32.1 curves/h`) and `2.55` attackers inside `x > 400`, pulling GKs out of position for open *Segundo Palo* tap-ins. Our `pass_target_slot` finder and `cos_al` kick alignment gate still forced carriers to hold or punch straight `_TIER_STD` balls rather than recycling lateral/diagonal curved `_TIER_MED` combinations under press.

2. **Defensive Pressing & Midfield Containment (`avgBallX -216.4` vs `v5_champ`, `44.0%` possession):**
   - In MD1–MD5, three specific bugs drove the `151 GA`: (a) stamina exhaustion (`minStam = [0.01, 0.34, 0.00, 0.00, 0.03]`, sprinting down to `0.24`), (b) GK drifting up to `133.3` units (`avg 41.0`) off the goal line while `_is_own_goal_risk` blocked outward side-post clearances, and (c) weak-side `Ala` clamped at `x >= -240`, leaving Fixo + GK outnumbered in our box.
   - Even after fixing those in `v21`, our `avgBallX` (`-216.4` vs `v5_champ`) showed we still conceded midfield territory too easily: with `sprint = -1.0` (`0.150` compound sprint) on all 4 outfielders and conservative `0.58/0.68` sprint floors, faster high-pressing teams (`SirocoPaloFS`, `GalernaFS`, `CarambolaFS`) trapped us inside `-300` and repeatedly overloaded our box with curved shots from `-450..-600`.

3. **Attacking Approach Rigidity & Non-Zero-Cooldown Window Timing:**
   - When attacking wings (`y = ±200..310`) or congested box scrambles, our `best_prim` approach (`behind_ball` arc) spent extra ticks squaring up behind the ball rather than whipping one-touch banana passes or angled curlers off the side wall, allowing opponent `0.125/0.195` defenders to close lanes before the kick fired.

4. **Roster Specialization Trade-Off (`finesse = -0.40` / `-1.00`, `regen = -1.00`):**
   - Although `GalernaFS` succeeded with the same `[0.80, 1.25, 1.10, 1.10, 1.10]` stamina distribution and `0.0040` regen, our decision code burned stamina faster in recovery runs and lacked the curved `_TIER_MED` playmaking volume to justify carrying `-0.40` finesse (`1.12x` curve stamina penalty) and `-1.00` regen across all outfield slots.

---

## 3. Mid-Season Adaptation Impact (`v21`)

Despite playing a much harder MD6–MD9 schedule (facing **#1 `SirocoPaloFS`**, **#2 `GalernaFS`**, **#3 `BandaTempoFC`**, and **#6 `CarambolaFS`**, whereas MD1–MD5 included #8, #9, #7, #6, and #4), the Mid-Season `v21` overhaul delivered clear, measurable improvements:

- **Fault Elimination:** Dropped from `70` faults in MD1–MD5 (and `280/240` under earlier dual-process CPU contention before `_trace_shot_outcome` optimization) to **`0` faults across all 80 halves of MD6–MD9**, plus **`0/0` faults** in both 20-half validation gates at `--timeout-ms 16`.
- **Attacking Output Surge:** Scored **`23 GF` in 4 matchdays (MD6–MD9, `5.75 GF/MD`)** vs **`17 GF` in 5 matchdays (MD1–MD5, `3.40 GF/MD`)** — a **+69% per-matchday goal increase** against stronger opponents — including our **first match win (`1W-1D-8L, 11-34`) vs `CarambolaFS` (MD8)** and `4-42` / `5-36` off both finalists.
- **Verified Pre-Season vs Mid-Season A/B Gate (20 paired halves, `--timeout-ms 16`):**
  - `v21` vs Pre-Season MD5 baseline: **`7W-2D-1L | Goals 24-11 (+13) | Poss 49.3% | Kicks/half 74.8 vs 69.2 | avgBallX +37.6 | Faults 0/0`**.
  - `v21` vs `v5_champ` (20 paired halves, `--timeout-ms 16`): **`0W-0D-10L | Goals 4-42 (-38) | Poss 44.0% | Kicks/half 80.2 vs 76.7 | avgBallX -216.4 | Faults 0/0`** (improved from `0-36` in 12 Pre-Season halves: `0.00 -> 0.20 GF/h` and `3.00 -> 2.10 GA/h`).
- **1-Slot Roster Experiment (`v20`):** Testing a `Max-Regen` 4.0-kick GK in `Slot 0` (`kick=-1.0, regen=+1.0`) hurt shot defense vs `v5_champ` (`2-55` vs `v19`'s `0-39` with `7.20` Cannon GK, because `4.0` kick failed to parry `-8.5` rockets), confirming that keeping our `7.20` Cannon GK (`0` slot stat delta) was the stronger choice.

---

## 4. `haxball_sdk.py` Feedback & Suggestions for `v8`

### What We Used vs Bypassed / Reimplemented
- **Used directly:**
  - `sdk.run_bot(TEAM_NAME, ROSTER, step_fn, reset_fn=reset_fn, init_fn=init_fn)` — clean lifecycle and automatic `+X` canonical mirroring for Blue halves.
  - `sdk.BallPredictor(cfg, max_ticks=64)` — fast, accurate Magnus + wall-english ball trajectory rollouts (`predict`, `.xs`, `.ys`, `.vxs`, `.vys`), used every tick for GK threat detection and player intercepts.
  - `sdk.resolve_player_stats` and `sdk.validate_roster` — exact deterministic mapping of zero-sum 6-stat weights.
  - `sdk.can_kick` (at kickoff), `InitConfig`, `CanonicalState`, `PlayerView`, `PlayerAttributes`, and all physics/bitmask constants (`INPUT_*`, `KICK_TIER_*`, `KICK_POWER_MASK`, `WALL_ENGLISH_COEF`, `MAGNUS_COEF`, etc.).
- **Bypassed / Reimplemented for performance & control:**
  - **`steer_to_point` -> custom `_steer_vel`:** `steer_to_point` lacks velocity-matching / arrival-time (`tau`) damping and coasting awareness, causing players to overshoot moving intercepts. We rewrote velocity-PD steering with exact `max_spd = eff_accel * 24.0` and `±22.5°` tangent quantization.
  - **`compute_kick_velocity` -> inlined `_kick_vel` + `_trace_shot_outcome`:** Testing `5–6` curved shot candidates (`0, ±60, ±100`) per kicking tick via Python wrapper calls and `BallPredictor` was too slow for a 16ms `batch-10` budget (`~3.3 ms/batch` before optimization). We inlined Stage-2 velocity+spin math (`_kick_vel`) and built a 3-tick macro-stepper (`_trace_shot_outcome`) with odd-step opponent clearance culling.
  - **`time_to_intercept` -> `_fast_tti` + sparse `_best_ball_intercept`:** Computing exact `time_to_intercept` across 64 ticks x 10 players per match was prohibitive; sparse `_SAMPLE_TICKS` + closed-form `_fast_tti` kept 10-player intercept evaluation cheap.
  - **`segment_circle_clearance` -> predictive `_lane_blocked`:** Added `opp.vel * 4.5` forward lead and distance-widening corridor checks (`corridor_r + t * 18.0`).
  - **`make_input` -> direct bitmask + preallocated `_REUSED_INPUTS` / `_REUSED_CURVES` lists:** Avoided per-tick allocations.

### Concrete Suggestions for `v8`
1. **Batch-Level Warmup & First-Tick Handshake Grace / IPC Latency Telemetry:** Even with `init_fn` warmup, `half2_blue` cold-starts occasionally produced `1` tick fault simultaneously on both bots when 10 parallel matches spawned together (`10/10` faults in `v19` Blue; `280/240` in `v18` under host contention). Adding a pre-tick ping/sync barrier after `reset` (or logging per-batch `step_fn` ms breakdown in `v7_spar.py`) would separate true bot slowness from OS process-spawn jitter.
2. **SDK C/Cython-Accelerated `BallPredictor.batch_trace_shots` Helper:** The single largest CPU bottleneck (`54%` of total `step_fn` time in `cProfile`) was looping pure-Python shot traces (`±60`/`±100` Magnus + wall-english bounce + opponent clearance). Providing a fast vectorized or multi-candidate shot/pass trace helper on `BallPredictor` would unlock richer tactical lookahead within the 16ms budget.
3. **Velocity-Aware Steering & Curved-Pass Lead Primitives in SDK:** Replacing or supplementing `steer_to_point` with a velocity-matched `steer_to_velocity` / `arrive_at_point(..., vx, vy, tau)` primitive and adding a `predict_intercept_all(players, ...)` helper on `BallPredictor` would eliminate redundant boilerplate across every bot.
4. **Fog-of-Stats Safe Opponent Speed Estimation Helper:** With `fog_of_stats = true`, bots still have to track observed opponent peak accelerations (`mem.opp_gk_peak_spd`) across ticks to judge GK reach; a standardized observation-only velocity tracker helper (strictly from visible positions/velocities) would improve early-half shot calibration.
