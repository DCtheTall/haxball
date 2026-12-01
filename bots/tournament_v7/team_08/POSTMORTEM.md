# VortexCaromFC (`team_08`) — Tournament v7 Post-Season Postmortem

## 1. Final Season Summary

- **Club:** `VortexCaromFC` (`team_08`)
- **Final Standing:** **9th place** (`1W-0D-8L`, `86 GF - 251 GA`, `-165 GD`, `3 pts`, `80` total faults; **`0` faults across MD6–MD9**)
- **Champion Context:** `SirocoPaloFS` (`team_07`) won the Knockout Final over `GalernaFS` (`team_10`) `7W-2D-1L (Agg 14-9)` and pushed `v5_champ` (`16-18`) and `v6_champ` (`15-16`) in the Super Cup.

| Phase | Matchday | Opponent | Result (W-D-L) | Score | Poss% | avgBallX | Faults |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Pre-Midseason | MD1 | Real Bastione (`team_03`) | W (9-1-0) | 37-2 | 54.5% | +101.7 | 0* |
| Pre-Midseason | MD2 | GalernaFS (`team_10`) | L (0-1-9) | 5-38 | 46.3% | -118.2 | 0* |
| Pre-Midseason | MD3 | CarambolaFS (`team_01`) | L (0-0-10) | 6-54 | 46.0% | -55.2 | 0* |
| Pre-Midseason | MD4 | RoccaPaloFC (`team_06`) | L (2-2-6) | 11-25 | 49.4% | -155.2 | 0* |
| Pre-Midseason | MD5 | QuattroCaromFS (`team_04`) | L (0-1-9) | 8-33 | 47.9% | -39.9 | 0* |
| Post-Adaptation | MD6 | BastionePressFC (`team_02`) | L (0-2-8) | 6-22 | 42.73% | -131.57 | 0 |
| Post-Adaptation | MD7 | TorreCatenaFC (`team_09`) | L (2-4-4) | 9-11 | 51.54% | +172.16 | 0 |
| Post-Adaptation | MD8 | SirocoPaloFS (`team_07`) | L (0-0-10) | 1-56 | 46.41% | -155.73 | 0 |
| Post-Adaptation | MD9 | BandaTempoFC (`team_05`) | L (1-4-5) | 3-10 | 26.82% | -424.58 | 0 |

*\*Note: League standings recorded `80` cumulative faults for `team_08` during the MD1–MD5 window (`0` in MD6–MD9 scouting summaries).*

---

## 2. Four-Seed Tactical Synthesis & Roster Review

### 4-Seed Synthesis (`bots/tournament_v7/team_08/bot.py`)
1. **Magnus Curve-Shot Artillery:** `_evaluate_kick` searched `(0, -60, 60, -100, 100)` spin tiers with a 4-tick-stride trajectory simulator (`_trace_shot_fast`) scoring opponent blocker clearance (`min_def_clr`) and calibrated GK dive margin (`gk_tick_margin`), prioritizing `POWER` (`1.30x`) curve shots when `s_ratio >= 0.42` and using banana-approach offsets (`±30u`) when shooting lanes were occluded.
2. **Hockey Dump-and-Chase & Wall-English Billiards:** When wide in the attacking zone under pressure (`bx > 260, |by| > 105`), `_trace_corner_carom` simulated `±100` spin corner caroms off the endboard into the central slot (`x > pw - 235, |y| <= 115`), plus bank-shot mirror aiming off top/bottom sidelines (`|by| > 95`).
3. **High-Press Gegenpressing & Stamina Waves:** Tracked possession turnovers in `MatchMem.turnover_tick` for 45-tick pressing bursts (`gegenpress_active`) paired with TTI-assigned `W1`/`W2`/`W3` waves and larger off-ball `dead2`/`dead3` arrival deadbands (`256–400` px²) to trigger `INPUT_NONE` idle regeneration.
4. **Tempo Control & Kick-Tier Economy:** Used `SOFT` (none in MD8—zero soft dribbles!), `MEDIUM` (`14.4/half`), `STANDARD` (`53.5/half`), and `POWER` (`9.7/half`) tiers gated on stamina ratio, plus half-space dragging (`±85u`) and cross-box `tap-in` cutback detection.

### 6-Stat Roster Review (`R_CannonTank`)
- **Slot 0 (GK):** `{"cruise": 1.00, "sprint": 0.84, "kick": 1.00, "stamina": -1.00, "regen": -0.84, "finesse": -1.00}` (`0.195` max accel, `7.20` kick, `0.80` stamina, `0.00424` regen)
- **Slot 1 (Fixo):** `{"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 1.00, "regen": -1.00, "finesse": -1.00}` (`0.125` cruise / `0.150` sprint, `7.20` kick, `1.25` stamina)
- **Slots 2–4 (Artillery Outfielders):** `{"cruise": 1.00, "sprint": -1.00, "kick": 1.00, "stamina": 0.40, "regen": -1.00, "finesse": -0.40}` (`0.150` max accel, `7.20` kick, `1.10` stamina, `0.530` spin)

**Verdict on Roster:**
- Keeping `0` stat changes at Mid-Season respected the 1-slot lock (an A/B test of moving Slot 2 to a `0.195` `0.832`-stamina spear with `-1.00` finesse in `v3.3` lost `3W-1D-6L (9-18)` against our MD5 baseline, so we kept `R_CannonTank`).
- However, in hindsight against top-4 opponents (`GalernaFS`, `SirocoPaloFS`, `CarambolaFS`, `v6_champ`), running **all three outfielders at `0.150` top sprint accel** (`sprint = -1.00`) gave up `30%` peak acceleration vs `0.195` opponents on breakaways, kickoffs, and defensive recoveries, while `1.10` stamina frequently stayed underutilized around `~0.90` mean stamina. A dedicated `0.195` presser/striker would only have worked if paired with an aggressive front-foot GK and better pressing mechanics.

---

## 3. Mid-Season Adaptation Impact & MD8 (`1-56`) Diagnosis

### What Improved in MD6–MD9
- **Zero IPC Faults (`0/0` across all 80 halves in MD6–MD9):** Local profiling confirmed `bot.step()` executes in `0.0021 ms/tick` (`0.0209 ms` per 10-tick batch), and VortexCaromFC recorded `0` faults across every matchday after the mid-season patch.
- **Improved Floor vs Mid-Table & Tempo Sides:**
  - In **MD7 vs `TorreCatenaFC`**, we controlled territory (`51.54%` poss, `+172.16` `avgBallX`) and pushed the series to a competitive `9-11 (2W-4D-4L)`.
  - In **MD9 vs 3rd-place `BandaTempoFC`**, despite `BandaTempoFC` pinning the ball for `73.18%` possession (`-424.58` `avgBallX`), our clamped GK (`abs(by) < gh - 15` no-sweep, `y` inside `[-85, +85]`), Fixo cutback guard, and compact deadbands held them to just **`10` goals across 10 matches (`1W-4D-5L`)** — taking `1-0` and `0-0` results instead of collapsing as we had against top-half teams in MD2–MD5 (`38`, `54`, `25`, `33` GA).
  - Validated `v3.2` over 20 paired halves against our MD5 baseline (`5W-3D-2L`, `12-8 (+4)`, `Poss 51.8%`, `avgBallX +32.8`, `0/0` faults).

### Honest Diagnosis of the MD8 (`1-56`) Collapse vs `SirocoPaloFS`
Inspecting all `19` MD8 replays (`replays/tournament_v7/scouting/matchday_8`) reveals that stamina and sprint parity were **not** the culprit (`VortexCaromFC` vs `SirocoPaloFS` mean stamina: `[0.786, 1.204, 0.912, 0.882, 0.917]` vs `[0.794, 0.879, 0.938, 0.902, 0.907]`; sprint%: `[1.9, 4.7, 12.7, 13.3, 12.8]` vs `[1.8, 3.0, 10.8, 10.0, 10.2]`). Instead, three concrete flaws caused the `1-56` blowout:

1. **`W1` Defensive Approach Hesitation (`tx1 = ix - 8.0`):** In `v3.2`, when `!we_have_control and bx < 80.0 and p1.x <= bx + 4.0`, `W1` steered to `(ix - 8.0, iy)` instead of driving through the ball (`ix + strike_nx * 7`). Against fast `v6_champ` / `SirocoPaloFS` ball carriers, `W1` repeatedly stalled 8px behind the intercept point instead of tackling/clearing cleanly, explaining both our `0-46`/`0-50` vs `v6_champ` in sparring and our inability to relieve pressure in MD8.
2. **Severe Kick-Tier & Curve Deficit (`5.1` vs `15.9` curves/half, `0.0` vs `5.2` `SOFT` kicks/half):**
   - `VortexCaromFC` MD8 kicks/half (`STD/SOFT/MED/PWR/Curve`): `53.5 / 0.0 / 14.4 / 9.7 / 5.1`
   - `SirocoPaloFS` MD8 kicks/half (`STD/SOFT/MED/PWR/Curve`): `35.2 / 5.2 / 19.4 / 15.1 / 15.9`
   - `SirocoPaloFS` fired **3.1x more curved shots**, **56% more `POWER` shots**, **35% more `MEDIUM` passes**, and used `SOFT` close-control touches (`5.2/h`) while our bot never used `SOFT` (`0.0/h`) and over-relied on straight `STD` clears (`53.5/h`) that turned straight back over.
3. **Passive GK Depth (`-726.9` vs `-706.7` median X) & Fixo Box Standoff:**
   - Our GK sat `20u` deeper (`-726.9` vs `SirocoPaloFS` `-706.7`), leaving wide near/far-post angles open for `15.9/h` high-spin curlers (`15.1/h` rockets), while Fixo's `fixo.x < bx + 10.0` tackle gate prevented stepping up when the ball entered `x in [-750, -615]` and Fixo waited on `-615` (`-pw + 135`).

---

## 4. SDK Feedback (`bots/tournament_v7/haxball_sdk.py`)

### Used vs Bypassed Helpers
- **Used:** `run_bot`, `InitConfig`, `CanonicalState`, `PlayerView`, `PlayerAttributes`, `resolve_player_stats`, `can_kick`, `validate_roster` (pre-match validation), and all physics/bitmask constants (`INPUT_*`, `KICK_TIER_*`, `KICK_BITS_*`, `KICK_POWER_MULTS`, `KICK_STAMINA_COSTS`, `MAGNUS_COEF`, `BALL_DAMPING`, `SPIN_DAMPING`, `WALL_SPIN_RETENTION`, `WALL_ENGLISH_COEF`, `KICK_SPIN_CARRYOVER`, `MAX_CURVE_STAMINA_COST`, `MIN_FATIGUE_KICK_MULT`, `PLAYER_DAMPING`).
- **Bypassed / Reimplemented:** Bypassed `BallPredictor`, `compute_kick_velocity`, `steer_to_point`, `time_to_intercept`, and `segment_circle_clearance` inside the 60 FPS hot path. Instead we implemented zero-allocation scalar functions (`_predict_ball_fast` with preallocated `_TX/_TY/_TVX/_TVY/_TOM` lists, `_trace_shot_fast`, `_trace_corner_carom`, `_steer_fast`, `_tti_traj`, `_tti_point_o1`, `_lane_blocked`) to eliminate per-tick object churn (`0.0209 ms` per 10-tick batch).

### Friction & Concrete Suggestions for `v8`
1. **Zero-Allocation `BallPredictor` & Built-in Shot/Carom Evaluator:** `BallPredictor` allocates trajectory tuples/lists per call if invoked across multiple curve candidates. Providing a reusable buffer API (`predict_into(x_buf, y_buf, ...)`) and a fast vectorized shot-and-blocker tracer in Cython/Rust/pure-scalar SDK helpers would remove hundreds of lines of duplicated physics code across teams.
2. **`fog_of_stats` Kinematic Estimator Helper:** Because `CanonicalState` masks opponent `attributes=None`, every team has to write ad-hoc acceleration/kick observers (`MatchMem.opp_gk_fast`, `opp_gk_cannon`). Shipping an optional `OpponentTracker` in the SDK that infers observed max accel and max kick impulse over a match would make `fog_of_stats` scouting cleaner and less error-prone.
3. **Official `HXB3` Replay Decoder + CPU-Isolated Sparring (`v7_spar.py`):** Debugging `inputsB64`/`curvesB64` and `HXB3` `stateB64` snapshots required cross-referencing Rust struct offsets (`44 + idx*28 + 21` for stamina). An official `sdk.decode_replay()` iterator plus CPU-pinned/lower-concurrency sparring in `v7_spar.py` (during busy parallel coaching runs on `--timeout-ms 16`, `v7_spar.py` produced symmetric host-contention faults like `90/110` and `80/100` on both `bot_md5_baseline` and `v6_champ` despite sub-0.03ms/batch bot runtimes) would improve validation reliability.
