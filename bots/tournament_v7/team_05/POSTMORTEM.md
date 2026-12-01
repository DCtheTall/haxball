# Tournament v7 Post-Season Postmortem — `team_05` (`BandaTempoFC`)

## 1. Final Season Summary

- **Club:** `BandaTempoFC` (`team_05`)
- **Final Standing:** **3rd Place (Group Stage) & Semifinalist** — `6W-1D-2L`, `111 GF / 83 GA (+28 GD)`, **`19 pts`** across 9 matchdays (`900` total league halves).
- **IPC Reliability:** **`0` faults across all `200` official tournament halves** (one of only two clubs in the top 6 with zero IPC faults under the 16ms / 60 FPS real-time budget). Local 2,000-tick microbenchmark of `BotBrain.step()` averaged **`0.1265 ms/tick`**.
- **Matchday & Knockout Results:**
  - **MD1–MD5 (Pre-Season Build):** `3W-1D-1L`, `55-57 (-2)`, `10 pts` — W `20-8` vs `RoccaPaloFC`, D `6-6` vs `QuattroCaromFS`, W `7-10` (series `4W-3D-3L`) vs `BastionePressFC`, W `11-4` vs `TorreCatenaFC`, L `11-29` (`0W-1D-9L`) vs `SirocoPaloFS`.
  - **MD6–MD9 (Mid-Season Adaptation Build):** `3W-0D-1L`, `56-26 (+30)`, `9 pts` — W `11-8` vs `CarambolaFS`, W `29-3` vs `Real Bastione`, L `6-12` (`0W-5D-5L`) vs undefeated #1 `GalernaFS`, W `10-3` vs `VortexCaromFC`.
  - **Semifinal (SF2):** L `7-22` (`2W-3D-5L`, `0/0` faults) vs eventual Tournament Champion `SirocoPaloFS`.

---

## 2. Four-Seed Synthesis & Architecture

`BandaTempoFC` (`bots/tournament_v7/team_05/bot.py`) was built from scratch on `bots/tournament_v7/haxball_sdk.py`, synthesizing all four Pre-Season tactical seeds:

1. **Hockey Dump-and-Chase & Wall-English Billiards:**
   - Implemented a 48-tick forward shot & carom tracer (`_trace_shot`) modeling `MAGNUS_COEF`, `BALL_DAMPING`, `SPIN_DAMPING`, `WALL_ENGLISH_COEF`, and `WALL_SPIN_RETENTION` alongside `COAST_LUT` / `ACCEL_REACH_LUT` blocker checks.
   - `_best_goal_aim` and `_choose_curve_shot` evaluated direct corner shots, banana curve shots (`±60`, `±100`), and bank-pass caroms off side walls (`±(ph - BALL_RADIUS)`), while `in_def_danger` clears enforced **outward-only** board-rim english (`by * ny > 0.0`) after early sparring revealed inward-curved clears crossed back in front of our own box.
2. **Set-Piece Kickoff & Dead-Ball Specialist:**
   - Rotated a 3-play `MEDIUM`-tier kickoff playbook (`kickoff_seq` `0..2`: sideline wall-english bank, opposite-flank diagonal, and central curved through-ball) with an immediate 2nd-wing follow-through sprint (`ko_follow_ticks`), paired with a zero-sprint 1-1-3 opponent-kickoff defensive trap (`is_opp_kickoff`).
3. **Tempo Control & Fatigue-Exploit Possession:**
   - Used `O(1)` velocity-aware PD steering (`steer_pd`) with zero pursuit braking (`behind > -4.0` drive-through and arc-around when wrong-side), idle-regen deadbands (`INPUT_NONE` for `1.5x` stamina recovery), Golden Stamina Band sprint gating (`>= 0.76`), 4-tier kick economy (`SOFT`/`MEDIUM`/`STANDARD`/`POWER`), live opponent GK acceleration estimation (`opp_gk_accel_est`) and carrier stamina targeting (`stam_edge > 0.16`), plus late-lead `SOFT` corner-pinning (`is_late_pin`).
4. **High-Press Gegenpressing & Stamina Waves:**
   - Triggered a 55-tick pressing window (`gegenpress_ticks`) on possession losses above `bx > -120.0`, rotating outfield roles (`primary`, `fixo`, `f2_supp`, `f3_weak`) with stamina and hysteresis scoring (`primary_slot`) while keeping `Slot 1` anchored in rest defense (`fixo_slot`).

---

## 3. Six-Stat Zero-Sum Roster Review

Every slot summed to `0.00` (`sdk.validate_roster(ROSTER)`):

| Slot | Role | `cruise` | `sprint` | `kick` | `stamina` | `regen` | `finesse` | Season Assessment |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 0 | Cannon Sweeper GK | `+1.00` | `+0.40` | `+1.00` | `-1.00` | `-0.40` | `-1.00` | `6.50` Cannon kick + `0.1885` sprint cut box scrambles dramatically vs our early `-1.00`/`+0.40` GK spar experiments (`17 GA` vs `27 GA` against `v5_champ`), though `regen=-0.40` required careful sprint/kick-tier code discipline. |
| 1 | `1.25`-Stamina Cannon Fixo | `+1.00` | `-1.00` | `+1.00` | `+1.00` | `-1.00` | `-1.00` | Held `~1.07–1.10` average stamina all match as the rest-defense anchor (`AvgX ~ -294`), absorbing long defensive sieges cleanly. |
| 2 | `1.10`-Stamina Pressing Pivot | `+1.00` | `-0.40` | `+1.00` | `+0.40` | `-1.00` | `-1.00` | Added `+14%` sprint burst (`0.1625` vs `0.143`) over the wingers while sustaining `0.95` average stamina. |
| 3 | `1.10`-Stamina Wing Finisher (Top) | `+1.00` | `-1.00` | `+1.00` | `+0.40` | `-1.00` | `-0.40` | `1.10` tank + `0.57` spin + `6.50` kick stayed at `0.95` average stamina; A/B testing a `0.90`-stamina / `-1.00`-finesse sprinter here regressed (`0.80` avg stam, `4-11` vs baseline). |
| 4 | `1.10`-Stamina Wing Finisher (Bot) | `+1.00` | `-1.00` | `+1.00` | `+0.40` | `-1.00` | `-0.40` | Balanced weak-side poacher and curved finisher (`0.96` average stamina). |

**Takeaway:** With `1.10`–`1.25` outfield tanks and `cruise = +1.00`, `BandaTempoFC` almost never ran fatigued (`0.95–0.96` avg stamina), which made us tough to break down (`83 GA` — 3rd fewest in the league). However, keeping `sprint = -1.00` (`0.143`) on both wingers capped our breakaway speed and high-tempo scoring output compared to `SirocoPaloFS` (`278 GF`) and `GalernaFS` (`188 GF`).

---

## 4. Mid-Season Adaptation Impact (`MD6–MD9` & `SF2`)

### Scouting Diagnosis (MD1–MD5 Sanitized Replays)
Inspecting `scouting/matchday_5` (`11-29` loss vs `SirocoPaloFS` and `GalernaFS`'s `fixture_05`) pinpointed three concrete bottlenecks behind our halftime `55 GF` (lowest in top 7) and MD5 defensive collapse:
1. **GK Stamina Bleed under Barrage:** On 10 of 15 inspected goals conceded vs `SirocoPaloFS`, our GK had dropped to `0.63–0.77` stamina due to `TIER_PWR` (`0.22` stam) clears and `gk_in_box` sweep sprints.
2. **Corner Stacking & Endline Trap:** In attacking corners (`bx > 565, |by| > 111`), `f2_supp` and `f3_weak` stacked around `y = -15`, while `min_dx = -175` and `blk < 0.56` rejected cutbacks, forcing the carrier to loop behind `pw` (`behind <= -4`).
3. **Fixo Sideline Drift & Uncontested Box Runners:** When `Slot 1` (`0.143` sprint) was selected as `primary` on wide defensive-half balls, the central slot opened up.

### Shipped Adaptation & A/B Verification
Rather than altering the roster (an A/B test reducing GK sprint from `0.40` to `-0.40` for `+0.40` regen lost `8-13`, and reducing `Slot 3` stamina to `-0.40` lost `4-11`), we shipped pure tactical fixes while keeping the MD5 roster (`0` slots changed):
- **GK Stamina Discipline:** Disabled `gk_in_box` sprinting, tightened shot-save sprinting (`shot_t <= 24, |ty_gk - gk.y| > 22`), widened idle-regen deadbands (`16.0` in attack, `11.0` in midfield), and restricted `TIER_PWR` GK clears to `< 56u` pressure with `>= 0.78` stamina (`0.79` avg GK stamina in subsequent 20-half validation).
- **Separated Cutback Triangle & Endline Guard:** Separated `f2_supp` (penalty spot `pw - 178, ±42`) from `f3_weak` (back post `pw - 102, ∓58`), widened corner cutback search (`min_dx = -240`, `max_blk = 0.76`) with `MEDIUM` `±80` curved centering passes, and added an endline arc guard (`bx > pw - 85`).
- **Fixo Sideline Guard, Breakaway Sprints & Emergency Box Drop:** Penalized `Slot 1` (`+7.0`) from chasing wide defensive balls, added genuine breakaway sprinting (`bx > 240, p_t >= 11, best_opp_t >= p_t + 3`), raised attacking `Fixo` cap to `115.0`, and added weak-side emergency back-post drop at `bx < -535`.
- **Pre-Matchday Gates:** Beat our MD5 baseline `4W-3D-3L` (`6-5`, `54.4%` poss, `103.7 vs 65.3` kicks/half, `0/0` faults) over 20 paired halves, and verified `0/0` faults over 20 paired halves vs `v6_champ` (`0.1265 ms/tick`).

### Second-Half Payoff
- **MD6–MD9 Turnaround:** Went **`3W-0D-1L`** (`56-26`, **+30 GD** vs `-2` in MD1–MD5), jumping from `11.0` GF / `11.4` GA per matchday to **`14.0` GF / `6.5` GA per matchday** — including beating `CarambolaFS` (`11-8`) and holding undefeated `#1 GalernaFS` (`9W-0D-0L, 188-42`) to **5 draws (`0W-5D-5L`, `6-12`)** in MD8.
- **SF2 vs `SirocoPaloFS` (`2W-3D-5L`, `7-22`, `0/0` faults):** Improved substantially over MD5 (`0W-1D-9L`, `11-29`), taking 2 wins and 3 draws off the eventual Champion, though `SirocoPaloFS`'s multi-player `POWER + curve` shot volume still outscored our conservative `56`-goal attack over 10 matches.

---

## 5. SDK Feedback (`bots/tournament_v7/haxball_sdk.py`)

### What Worked Great
- **`sdk.run_bot`, `sdk.BallPredictor`, `sdk.can_kick`, `sdk.make_input`, `sdk.resolve_player_stats`, `sdk.validate_roster`:** Clean, allocation-light, and physics-exact. `BallPredictor.predict(..., ticks=64, stop_on_goal=False)` matched Rust physics cleanly and let our entire `step()` run in **`0.1265 ms/tick`** with **`0 / 200` official tournament faults**.
- **Precomputed constants (`PLAYER_DAMPING`, `MAGNUS_COEF`, `WALL_ENGLISH_COEF`, `WALL_SPIN_RETENTION`, `KICK_POWER_MULTS`, `KICK_STAMINA_COSTS`):** Eliminated physics guesswork in our shot/carom tracer.

### What We Bypassed or Reimplemented (and Why)
1. **Bypassed `sdk.steer_to_point` -> Built `steer_pd`:** `sdk.steer_to_point` uses a single `brake_lead` parameter (`coast = 24 * brake_lead`), which causes players chasing loose balls to brake ~40u early or overshoot on curved approaches. Our `steer_pd` computes `v_desired = clamp((target - pos) / arrive_tau, max_speed)` and `a = v_desired - vel * PLAYER_DAMPING` with a true velocity-checked `INPUT_NONE` deadband for `1.5x` idle regen.
2. **Bypassed `sdk.time_to_intercept` -> Built `_fast_intercept`:** Calling `time_to_intercept` 10 times per tick inside Python loops added per-call overhead and didn't support `kick_cooldown` `start_t` offsets or 2-tick coarse-to-fine stepping against shared `COAST_LUT` / `ACCEL_REACH_LUT` tables.
3. **Bypassed `sdk.segment_circle_clearance` & `sdk.compute_kick_velocity` -> Built `lane_blocked` & `_trace_shot`:** Straight-line segment clearance ignores opponent velocity drift and curved/wall-english ball arcs. We needed a fast velocity-lead blockage score (`lane_blocked`) and a 48-tick spin+wall-bounce simulator (`_trace_shot`).

### Concrete Suggestions for `v8`
1. **Add `sdk.steer_pd(...)` and batch `BallPredictor` helpers:** Providing an exact PD arrival/pursuit helper (with `arrive_tau` + `INPUT_NONE` idle-regen deadband) and a vectorized/batch `predict_intercepts(players, accels, reach_r)` in `haxball_sdk.py` would save every coach from rewriting the same LUTs.
2. **Expose `opponent_stamina` / `kick_cooldown` cleanly on `PlayerView` (already helpful) + `BallPredictor.simulate_kick(...)`:** A built-in lightweight C/Python-fast curved-shot tracer (`simulate_shot` returning goal hit, wall bounce, and GK margin) would make `curve_shots` much easier to adopt out of the box.
3. **Local Sparring CPU Contention Warning / Worker Flag in `v7_spar.py`:** During Pre-Season/Mid-Season, running 10 IPC match workers simultaneously on a busy host caused sporadic dual-side `Faults` (`100/120` when host CPU spiked) even for `0.12ms/tick` bots. Adding a `--workers` cap or warning in `v7_spar.py` would make local `--timeout-ms 16` fault verification deterministic.
