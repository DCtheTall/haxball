# Tournament v7 Post-Season Postmortem — `team_09` (`TorreCatenaFC`)

**Final Bot Path:** `bots/tournament_v7/team_09/bot.py`  
**Club Name:** `TorreCatenaFC`  
**Final Standing:** **8th / 10** (`2W-0D-7L`, `55-147` GD `-92`, `6 pts`, `50` total faults; **`0` faults in MD6–MD9**)

---

## 1. Season Summary & Matchday Progression

| Matchday | Opponent | Result | Score (GF-GA) | Faults | Notes |
|---|---|---|---|---|---|
| MD1 | `team_02` BastionePressFC | L | 9-16 (2W-2D-6L) | 10 | Slow midfield progression (`avgBX -198.6`) |
| MD2 | `team_01` CarambolaFS | L | 7-25 (0W-2D-8L) | 0 | Outshot `32` vs `95` fast forward keyframes |
| MD3 | `team_07` SirocoPaloFS | L | 2-22 (0W-0D-10L) | 0 | Eventual Champion; `avgBX -221.1`, `4.7` curves/h |
| MD4 | `team_05` BandaTempoFC | L | 4-11 (0W-5D-5L) | 0 | `52.0%` poss, 5 draws, `7` vs `72` fast fwd keyframes |
| MD5 | `team_03` Real Bastione | W | 16-5 (6W-4D-0L) | 40 | Dominant control (`54.8%` poss, `avgBX +13.7`) |
| **Mid-Season Window** | *Adaptation applied* | — | — | — | Slot 2 finesse upgrade + curved box-cross/triangle tactical overhaul |
| MD6 | `team_10` GalernaFS | L | 0-9 (0W-4D-6L) | **0** | Held #1-seeded regular-season leader to 4 draws & only 9 GA |
| MD7 | `team_08` VortexCaromFC | **W** | **11-9 (4W-4D-2L)** | **0** | Clean mid-season win |
| MD8 | `team_06` RoccaPaloFC | L | 3-23 | **0** | Conceded high volume after turnovers in transition |
| MD9 | `team_04` QuattroCaromFS | L | 3-27 | **0** | Attack couldn't convert enough in `x > 250` |

---

## 2. Four-Seed Synthesis & 6-Stat Roster Review

`TorreCatenaFC` was built from scratch on `bots/tournament_v7/haxball_sdk.py` around a **1-2-1 Diamond (`GK + Fixo + Pivot + 2 Alas`)**:

1. **Low-Block *Catenaccio* & Counter-Trap:**
   - Angle-bisector Goalkeeper (`_gk_angle_bisector`) with 64-tick `BallPredictor` shot interception, goal-line crossing clamp (`[-pw + 26, -pw + 92]`), and post-hugging near corners.
   - Anchor `Fixo` guarding the goal-mouth slot against slot runners, plus midfield loose-ball rotation (`-360` / `-200`), `Primary` goal-side shadow tackling in `bx < -40` (suppressing wide `arc_around` detours), ball-side `Ala` sealing the interior cutback lane `(bx + 85, ±72..175)`, and wide-channel emergency clears (`open_clear_y = ±195`).
   - *Result:* Defense was a clear strength through MD6 (`79 GA` in MD1–MD5; held `#1` `GalernaFS` to `0-9` with `4` draws in MD6).
2. **Direct Verticality & Cannon-GK Twin-Tower:**
   - `7.20` kick strength on GK, Fixo, and Pivot for long clearances past high presses, 2-touch progressive passes, dual-zone `rebound_hunt_ticks` crashing, and calibrated `1.24x` `_GK_REACH`-aware shot selection (`_trace_curved_shot` + `_choose_shot`).
3. **Tempo Control & Fatigue-Exploit Possession:**
   - Sprint stamina floors (`0.64–0.72`, `0.80` when team-fatigued), `idle_deadband` active rest, 4-tier kick economy (`SOFT`/`MED`/`STD`/`PWR`), fatigued-flank targeting, and late lead corner-pinning (`lockdown_late`).
4. **Set-Piece Kickoff & Dead-Ball Specialist:**
   - 3 inward-curving half-space kickoff plays (`(215, ±105)` / `(185, -145)`) paired with a compact 3-man anti-kickoff wall.

### 6-Stat `ROSTER` Evolution (`R_C` Pre-Season -> `R_C_MidSeason`)

- **Pre-Season (`R_C`):**
  - `Slot 0` (**Cannon GK**): `c:+1.00, sp:+0.84, k:+1.00, st:-1.00, rg:-0.84, fn:-1.00` (`spd=3.00, sp=4.68, kick=7.20, stam=0.80, regen=0.00424, spin=0.35`)
  - `Slot 1` (**Catenaccio Fixo**): `c:+1.00, sp:-0.40, k:+1.00, st:+0.40, rg:-1.00, fn:-1.00` (`spd=3.00, sp=3.87, kick=7.20, stam=1.10, regen=0.00400, spin=0.35`)
  - `Slot 2` (**Pivot**): `c:+1.00, sp:+0.84, k:+1.00, st:-0.84, rg:-1.00, fn:-1.00` (`spd=3.00, sp=4.68, kick=7.20, stam=0.83, regen=0.00400, spin=0.35`)
  - `Slots 3 & 4` (**Alas**): `c:+1.00, sp:+0.40, k:+0.60, st:0.00, rg:-1.00, fn:-1.00` (`spd=3.00, sp=4.35, kick=6.32, stam=1.00, regen=0.00400, spin=0.35`)
- **Mid-Season 1-Slot Modification (`Slot 2` Only):**
  - Changed `Slot 2` to `c:+1.00, sp:+0.44, k:+1.00, st:-0.84, rg:-1.00, fn:-0.60` (`sp=4.38, kick=7.20, stam=0.83, spin=0.47`).
  - *Review:* Moving `Slot 2` finesse from `-1.00` (`0.35` spin, `1.30x` curve cost) to `-0.60` (`0.47` spin, `1.18x` cost) sharpened Pivot curved shots and box passes without compromising defensive recovery. In hindsight, having `finesse=-1.00` and `kick=6.32` on **both** `Slots 3 & 4` (`Alas`) from Pre-Season capped our wing finishers' ability to bend shots around `1.24x` GKs—something top teams (`GalernaFS`, `SirocoPaloFS`) exploited heavily (`17–31` curves/half).

---

## 3. Mid-Season Adaptation Impact & Root Cause of `55 GF`

### What Improved
- **Zero IPC Faults (`0` in MD6–MD9):** Preallocated `_MatchMem` (`__slots__`), O(1) PD steering, and `0.2862 ms/tick` average (`1.8492 ms` worst in 5,000-tick synthetic benchmark) held `0` faults across all 400 halves of MD6–MD9.
- **Tactical & Sparring Gains:** In pre-lock validation, our Mid-Season build defeated `md5_baseline.py` `4W-4D-2L (11-8)` over 20 paired halves and improved `avgBallX` vs `v5_champ` by `+47.1` units (`-291.0 -> -243.9`, `0W-2D-8L`, `5-36`, `0/0` faults). Against `#1`-seeded `GalernaFS` in MD6, our defensive block + curved box-cross updates held them to `0-9` with `4` draws across 10 matches. We also beat `VortexCaromFC` `11-9` (`4W-4D-2L`) in MD7.

### Why Offense Remained Low-Scoring (`55 GF`, `0.55 GF/half`)
1. **Structural Territory Deficit (`avgBallX ≈ -220..-290`):** Even with ~50% possession, our low-block positioning dropped 4 players (`GK + Fixo + Primary + ball-side Ala`) deep behind `-200`, while our `1.00`-`1.10` stamina/cannon clearances mostly aimed up the wings (`±195`), where pressing opponents (`RoccaPaloFC`, `QuattroCaromFS`) trapped us or quickly forced the ball back into `x < -300`.
2. **Low `Ala` Finishing Threat (`6.32` kick, `0.35` spin):** Although our 2-Ala box triangle (`(_clamp(bx - 55, 320, pw - 155), ±34)` and `(_clamp(bx + 95, 420, pw - 110), ∓38..74)`) regularly put receivers in the box, `Slots 3 & 4` only had `6.32` kick and `0.35` spin—against top GKs (`1.24x` reach, `7.20` kick), non-central `6.32`-power shots were routinely saved or deflected.
3. **Pass-vs-Dribble Alignment Friction:** Requiring the ball carrier to physically orbit behind the ball to meet `cos_a >= 0.48..0.82` for cutbacks from the wing/touchline gave closing defenders extra ticks to tackle before the pass triggered; top attackers (`SirocoPaloFS`, `GalernaFS`) transitioned from midfield into 3-man triangles at higher tempo and fired far more `MEDIUM (±55)` / `POWER (±100)` curved attempts (`17–31/half`).

---

## 4. SDK Feedback (`bots/tournament_v7/haxball_sdk.py`)

### Used vs. Bypassed / Reimplemented
- **Used directly:** `run_bot`, `CanonicalState`, `BallView`, `PlayerView`, `InitConfig`, `PlayerAttributes`, `BallPredictor` (`predict` for 64-tick live trajectory & GK shot detection), `resolve_player_stats`, `validate_roster`, `can_kick`, and all action/physics constants (`INPUT_*`, `KICK_TIER_*`, `KICK_POWER_MULTS`, `KICK_STAMINA_COSTS`, `MAGNUS_COEF`, etc.).
- **Bypassed / Reimplemented:**
  1. `steer_to_point` -> replaced with O(1) `_steer_pd`: `steer_to_point` uses a single fixed `coast = 24.0 * brake_lead` with no `arrive_tau`, `max_speed`, or `deadband` parameter, causing premature braking on approach and lacking idle active-rest hysteresis.
  2. `time_to_intercept` -> replaced with analytical O(1) `_approx_tti` for outfield assignment and a trimmed `_fast_tti` (`max_ticks=58`) strictly for GK saves: running `time_to_intercept` (120-tick loop) per candidate intercept across 5 outfielders inside `--batch-size 10` pushed CPU time close to the `16ms` ceiling earlier in Pre-Season (`v4` faults).
  3. `compute_kick_velocity` -> replaced with `_sim_kick_vel` + `_trace_curved_shot` + precomputed `_GK_REACH`: `compute_kick_velocity` allocates a 4-tuple with keyword-heavy Python dispatch and does not simulate Magnus flight/blocker clearance/GK reach.
  4. `segment_circle_clearance` -> replaced with `_seg_clearance_min` looping over all 5 opponents once to avoid repeated `ab_sq` division and per-call overhead.

### Friction Points & Concrete `v8` SDK Suggestions
1. **Fast Candidate-Shot / Pass Arc Evaluator (`BallPredictor.trace_shot`):** Bots shouldn't have to duplicate Magnus (`nvx = vx - k*vy`) and sideline bounce math in `_trace_curved_shot` just to test 5 curve candidates per tick. Adding a fast, allocation-free `BallPredictor.trace_arc(...)` returning `(hits_goal, goal_y, arrival_tick, min_opp_clearance)` would save ~150 lines of error-prone physics duplication.
2. **Velocity-Matched Steering & Analytical TTI in SDK:** Upgrading `steer_to_point` to optionally accept `(arrive_tau, max_speed, deadband)` and adding an O(1) `approx_time_to_intercept(...)` helper would eliminate universal coach boilerplate.
3. **Lower `run_bot` Per-Batch Allocation Overhead:** Under `--batch-size 10`, deserializing JSON and instantiating `CanonicalState` + `10 x PlayerView` objects every tick creates significant allocation pressure on shared hosts. Reusing mutable preallocated `CanonicalState` / `PlayerView` instances across steps (or offering a zero-alloc / compact binary IPC option) would give Python bots much cleaner `16ms` tail-latency headroom.
