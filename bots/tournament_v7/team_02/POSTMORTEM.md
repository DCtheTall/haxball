# BastionePressFC (`team_02`) — Tournament v7 Post-Season Postmortem

## 1. Final Season Summary
- **Club:** `BastionePressFC` (`team_02`)
- **Final Standings (9 Matchdays / 900 Halves):** **5th Place** — **5W-0D-4L**, **125 GF / 113 GA (+12 GD)**, **15 pts**, `80` IPC faults across 180 halves (missing the 4-team Knockout bracket by **1 point** behind 4th-place `RoccaPaloFC` on 16 pts).
- **Pre-Season Halftime (MD1–MD5):** `2W-0D-3L`, `66-64 (+2 GD)`, `6 pts` (7th place):
  - MD1: Won `16-9 (6W-2D-2L)` vs `TorreCatenaFC` (`team_09`)
  - MD2: Lost `11-31 (1W-2D-7L)` vs `SirocoPaloFS` (`team_07`, eventual Champion)
  - MD3: Lost `10-7` on series wins `(3W-3D-4L)` vs `BandaTempoFC` (`team_05`)
  - MD4: Won `26-3 (10W-0D-0L)` vs `Real Bastione` (`team_03`)
  - MD5: Lost `3-14 (1W-2D-7L)` vs `GalernaFS` (`team_10`, unbeaten Group Stage #1)
- **Second-Half Surge (MD6–MD9 after Mid-Season Adaptation):** **`3W-0D-1L`**, **`59-49 (+10 GD)`**, **`9 pts`**:
  - MD6: Won `22-6 (8W-2D-0L)` vs `VortexCaromFC` (`team_08`)
  - MD7: Lost `5-13 (2W-2D-6L)` vs `RoccaPaloFC` (`team_06`, decisive 1-point Top-4 swing)
  - MD8: Won `10-11 (4W-3D-3L)` vs `QuattroCaromFS` (`team_04`)
  - MD9: Won `22-19 (4W-4D-2L)` vs `CarambolaFS` (`team_01`)

---

## 2. Four-Seed Tactical Synthesis
`BastionePressFC` was built from scratch on `bots/tournament_v7/haxball_sdk.py`, combining closed-form 56-tick `BallPredictor` trajectory intercept kinematics (`_compute_tti_traj`), velocity-compensated kick approaches (`_vel_comp_kick_dir`), and all four tactical seeds:

1. **High-Press Gegenpressing & Stamina Waves:**
   - Triggered 75-tick counter-pressing windows (`gegenpress_until`) immediately after turnovers in the opponent half (`bx > -120.0`), led by an asymmetric high-speed Wave-1 Pivot (`Slot 2`) with dynamic rotational hysteresis (`Prim`/`Fixo`/`Alas`) so the nearest attacker pressures instantly while teammates slide into recovery lanes.
2. **Low-Block *Catenaccio* & Counter-Trap:**
   - Dedicated Anchor `Fixo` (`Slot 1`) holding rest-defense behind the play, shading dangerous counter outlets, and sprinting back on vertical breaks (`bvx < -2.5`), paired with an angle-bisector `GK` (`Slot 0`) clamping onto exact Magnus goal-line crossings (`ys[shot_t]`).
   - Deep defensive-third (`bx <= -320.0`) wing-back outlet pockets when in control and emergency own-corner sideline clearances (`bx < -560.0, |by| > 95.0`).
3. **Set-Piece Kickoff & Dead-Ball Specialist:**
   - 3-play seam-splitting kickoff playbook (`_step_kickoff_ours`) curving `_KICK_STD` balls (`±60` Magnus bend) around midfield blockers onto a flank seam runner, paired with compact opponent-kickoff containment (`_step_kickoff_opp`) and full-team `INPUT_NONE` active rest during `is_goal_scored` / `is_finished`.
4. **Tempo Control & Fatigue-Exploit Possession:**
   - Golden-band stamina sprint discipline (`sprint_floor` `0.76–0.87`), late-lead corner-pinning (`is_lockdown`), late-game tied/trailing surges (`rem_ticks < 2400`), and a stride-3 Magnus Trivela + wall-english shot selector (`_trace_shot_fast` / `_choose_trivela_kick`).

---

## 3. Six-Stat Zero-Sum Roster Review
Every slot in `ROSTER` sums to `0.00` (verified via `sdk.validate_roster`):

| Slot | Role | `cruise` | `sprint` | `kick` | `stamina` | `regen` | `finesse` | Pre-Season -> Final Change |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 0 | Angle-Bisector GK | `+1.00` | `+0.84` | `+1.00` | `-1.00` | `-0.84` | `-1.00` | Unchanged (`sprint_mult=1.560`, `kick=7.200`, `stam=0.800`) |
| 1 | Sweeper Fixo | `+1.00` | **`+0.84`** | `+1.00` | **`-0.84`** | `-1.00` | `-1.00` | **Mid-Season 1-slot edit** (was `sprint=0.00, stamina=0.00`) |
| 2 | Wave-1 Pivot | `+1.00` | `+0.40` | `+1.00` | `-0.40` | `-1.00` | `-1.00` | Unchanged (`sprint_mult=1.450`, `kick=7.200`, `stam=0.920`) |
| 3 | Trivela Ala (Top) | `+1.00` | `-1.00` | `+1.00` | `+0.20` | `-1.00` | `-0.20` | Unchanged (`sprint_mult=1.200`, `stam=1.050`, `spin=0.590`) |
| 4 | Trivela Ala (Bot) | `+1.00` | `-1.00` | `+1.00` | `+0.20` | `-1.00` | `-0.20` | Unchanged (`sprint_mult=1.200`, `stam=1.050`, `spin=0.590`) |

**Assessment of the 6-stat profile:**
- Maximizing `cruise = +1.00` (`3.00` max cruise speed) and `kick = +1.00` (`7.200` standard / `9.360` power kick strength) across all 5 slots gave us consistent possession dominance (>50% in every MD1–MD5 series, including `50.87%` vs `SirocoPaloFS` and `53.75%` vs `GalernaFS`).
- The **Mid-Season `Slot 1` (`Fixo`) upgrade** from `sprint = 0.00` (`1.350x` accel) to `sprint = +0.84` (`1.560x` accel, matching `4.68` striker breakaways) paid off immediately because `Fixo` rarely depleted stamina (`0.75–1.00`), yet needed top burst speed to shut down `1v0` transitions and slide into central slot coverage.
- Conversely, keeping `regen = -1.00` (`0.00400/tick`) on `Slots 3 & 4` left our wingers vulnerable to dipping into `0.40–0.65` stamina during long defensive corner scrambles, and our `-1.00` `sprint` on `Slots 3 & 4` meant only `Slot 2` (and post-MD5 `Slot 1`) could match elite `4.68` pressers in footraces.

---

## 4. Mid-Season Adaptation Impact (`v18` -> `v21`)
- **What MD1–MD5 scouting revealed:**
  1. `BastionePressFC` won possession and kick volume across all 5 matchdays (`55.64%` vs `BandaTempoFC`, `53.75%` vs `GalernaFS`), even pinning `BandaTempoFC` (`80.1%` poss / `avgBallX = +422.6`, `0-0`) and `GalernaFS` (`71.3%` poss / `avgBallX = +247.1`, `0-0`) without scoring because `Prim` banged kicks into the end wall (`bx > 680`) and both `Alas` stood in blocked corner lanes.
  2. ~80% of goals conceded against `SirocoPaloFS` (`31 GA`) and `GalernaFS` (`14 GA`) were curved corner cutbacks (`vy = ±7..9`) across an empty central slot (`x = -670..-590, y = -50..+50`) while `ala_far` sat out near `-520, ±93` and `Fixo` was too slow (`sprint=0.00`) on `1v0` transitions.
- **Changes shipped in `v21`:**
  - **1-Slot Roster Change (`Slot 1`):** `sprint=0.84, stamina=-0.84` Sweeper Fixo.
  - **Futsal "Y/Box" Cutback Defense:** Goal-side penalty-spot marking for `Fixo` (`min(slot_opp.x - 24, bx - 16)`), weak-side box collapse for `ala_far` (`(-685..-575, ±42)`), lateral cutback GK shift (`bx < -535, |by| > 38, |bvy| > 2.5`), and `1v0` GK angle-closing step (`gx + 16`).
  - **3-1 Wedge-Breaker Attack:** `ala_far` attacking the central penalty-spot pocket (`(602..632, ±26..44)`), `ala_side` pulling to the top-of-box layoff pocket (`(445..520, ±52)`, `min_dx = -280`), anti-stalemate curved cutbacks/recycles (`camp_ticks > 120`), and late-tied pressing (`fixo_cap_x = 120`).
- **Pre-Matchday-6 Validation & Season Impact:**
  - **vs MD5 Baseline (`20` paired halves, `16ms`):** **`5W-4D-1L`**, **`12-3 (+9 GD)`**, `50.23%` possession.
  - **vs `v6_champ` (`AtleticoVertigo`, `20` paired halves, `16ms`):** Jumped from MD5's `1W-2D-7L, 6-16 (-10 GD)` to **`5W-0D-5L, 12-14 (-2 GD), 52.9%` poss, `0/0` faults**.
  - **MD6–MD9 Official Result:** Turned a `2W-0D-3L` (`6 pts`, 7th) first half into a **`3W-0D-1L` (`59-49 GD`)** surge (`22-6` vs `VortexCaromFC`, `10-11` series win vs `QuattroCaromFS`, `22-19` vs `CarambolaFS`), finishing `5W-0D-4L (+12 GD, 15 pts)` — just 1 point outside the semifinals.
  - **Remaining Weak Spot:** `RoccaPaloFC` (`5-13` in MD7) and the `80` cumulative group-stage faults showed that while our isolated `step_bot` took `1.047 ms per batch-10`, multi-bot concurrent matchdays and high-tempo corner battles still punished our low-regen wingers (`Slots 3 & 4`) and residual defensive scrambles.

---

## 5. `haxball_sdk.py` Feedback & Suggestions for v8

### What We Used Directly
- `sdk.run_bot`, `sdk.InitConfig`, `sdk.CanonicalState`, `sdk.PlayerView`, `sdk.BallView`, `sdk.PlayerAttributes`, `sdk.resolve_player_stats`, `sdk.validate_roster`
- `sdk.BallPredictor` (`max_ticks=56`, mutating preallocated `pred.xs`/`ys`/`vxs`/`vys` buffers)
- `sdk.steer_to_point`, `sdk.can_kick`, `sdk.compute_kick_velocity`, `sdk.segment_circle_clearance`, `sdk.make_input`, and all stadium/physics/kick constants (`HUGE_PITCH_*`, `MAGNUS_COEF`, `WALL_ENGLISH_COEF`, `KICK_TIER_*`, `KICK_BITS_*`).

### What We Bypassed or Reimplemented (and Why)
1. **Spinless Wall-Free Trajectory Fast-Path (bypassing `BallPredictor.predict`):**
   - `BallPredictor.predict(...)` runs full per-tick curved + wall-collision steps in pure Python. When `abs(b.omega) <= 1e-4` and the ball was guaranteed wall-free over 43 ticks (`abs(bx) + 43*|bvx| < 712` and `abs(by) + 43*|bvy| < 302`), we ran an inlined scalar geometric roll (`cx += cvx; cvx *= 0.99`), avoiding method-call overhead and pushing 10-match self-tests from `~3089 ticks/sec` up to `6489–8025 ticks/sec`.
2. **Closed-Form Stride-4 TTI + Stride-3 Shot Tracer (`_compute_tti_traj`, `_trace_shot_fast`):**
   - Rather than simulating steering step-by-step or looping 1-tick predictions across 5 candidate curves, we precomputed `_DRIFT_FACTOR` / `_BASE_REACH` lookup tables for stride-4 TTI with 1-tick local refinement, and wrote a squared-distance stride-3 curved shot + wall-english tracer (`_trace_shot_fast`) using `math.sqrt` only on crossing.
3. **Inlined Corridor Blockage & GC Control (`_lane_blocked_score`, `gc.disable()`):**
   - Python's cyclic GC caused occasional `>16ms` batch-10 spikes (`10` faults per 10-match batch) until we added `gc.collect(); gc.disable()` in `init_bot` and `gc.collect(0)` in `reset_bot`.
   - Also, using `Path(__file__).resolve().parent.parent` for `haxball_sdk` broke when copying a backup bot into an external scratch folder for A/B sparring (`v7_spar.py` timed out on `ModuleNotFoundError`).

### Concrete Suggestions for v8
1. **C/Rust-Accelerated `BallPredictor` & Batch Shot Evaluator (or Cython/PyO3 bindings):**
   - Exposing `predict` and multi-candidate `trace_curved_shots(...)` via a tiny native extension (or shipping `BallPredictor.predict_fast` with spinless fast-path built in) would cut per-batch Python overhead by 5–10x and eliminate timeout pressure under heavy concurrent tournament load.
2. **Built-in SDK `compute_tti_table` & `lane_clearance` Batch Helpers:**
   - Nearly every competitive bot reimplements closed-form `DRIFT_FACTOR` TTI and opponent corridor blocking. Providing fast vectorized/inlined helpers in `haxball_sdk.py` would raise the strategic floor and clean up boilerplate.
3. **SDK-Level `gc` Hygiene & `PYTHONPATH` Injection in `v7_spar.py`:**
   - Having `sdk.run_bot` optionally disable cyclic GC during active match ticks (collecting only inside `reset` / `GoalScored`) would prevent `batch_size=10` GC pause faults.
   - Having `scripts/v7_spar.py` automatically prepend `bots/tournament_vX/` to `PYTHONPATH` when running local `.py` backups would make A/B sparring against scratch baselines seamless.
4. **Replay Forensics Helper in SDK / Tools:**
   - Providing a lightweight Python `decode_keyframe(stateB64)` helper in `haxball_sdk.py` (or a `replay-dump` CLI mode) would save coaches from having to reverse-engineer `HXB3` binary offsets from `state.rs` when diagnosing conceded goals.
