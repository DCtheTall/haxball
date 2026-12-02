# Sporting Tramontana (`team_08`) — Tournament v8 Post-Season Postmortem

**Club:** Sporting Tramontana (`team_08`)  
**Format:** 11v11 Full Outdoor Soccer Championship (`2400×1200` pitch, `270`-unit goals, `32,400` ticks/half, `--timeout-ms 16`, `--stamina --variable-kick --curve-shots --player-stats --soccer-rules`)  
**Final Group Stage Finish:** 7th — `3 pts` (`1-0-6`, `97-94` goals, **`+3` GD**)  
**Bot Artifact:** [`bots/tournament_v8/team_08/bot.py`](bot.py)

---

## 1. Season Arc & 11v11 Tactical Identity

Sporting Tramontana played a **4-2-3-1 / 4-3-3 Hybrid** out of possession (compact 4-1-4-1 mid-block with a coordinated offside line) morphing into an asymmetric **3-2-5** in possession: the ball-side fullback (`LB` or `RB`) pushed wide up the touchline while the weak-side fullback tucked alongside `LCB` and `RCB` as a back-3 rest defense, flanked by a single pivot (`CDM`, slot 6), two arriving half-space No. 8s (`LCM`/`RCM`, slots 5 & 7), two wide forwards (`LW`/`RW`, slots 8 & 10), and a focal striker (`ST`, slot 9).

### Matchday Progression
| Round | Opponent | Series (W-D-L) | Goals | Kicks/h | Poss % | `avgBallX` | Faults | Adjustment Window Applied |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **MD1** | `SierraVerdeCF (team_01)` | `0-2-8` | `3-29` | — | — | — | `0` | Pre-Season baseline |
| **MD2** | `AtleticoValdemar (team_06)` | `1-2-7` | `4-20` | `133.7` vs `252.4` | `42.2%` | `-341.9` | `0` | Pre-Season baseline |
| **MD3** | `Real Albufera FC (team_04)` *(Champion)* | `0-0-10` | `0-22` | `150.3` vs `239.6` | `48.1%` | `-398.7` | `40/20` | **Window 1:** higher defensive line, `slot 6 (CDM)` upgrade |
| **MD4** | `UD Albufera (team_02)` *(Semifinalist)* | `1-5-4` | `4-8` | `110.0` vs `109.7` | `34.3%` | `+25.4` | `110/90` | **Window 1** |
| **MD5** | `Alborada CF (team_07)` | `1-4-5` | `5-7` | `295.6` vs `160.5` | `56.0%` | `-240.4` | `40/40` | **Window 2:** `slot 9 (ST)` upgrade, hot-loop tuning |
| **MD6** | `Atletico Meridiano (team_05)` | **`10-0-0`** | **`79-4`** | `263.5` vs `186.3` | `56.1%` | `+8.7` | `0/0` | **Window 2** |
| **MD7** | `Real Alborada FC (team_03)` *(7-0-0, Runner-Up)* | `1-6-3` | `2-4` | `128.9` vs `183.1` | `45.4%` | `+24.5` | `50/70` | **Window 3:** zonal corner shield, escape filter, finishing, `slot 8 (LW)` upgrade |

After starting `0-2` with a `7-49` (`-42`) goal differential in MD1–MD2, incremental tactical repairs and single-slot roster upgrades turned Sporting Tramontana into a genuinely difficult side to break down:
- Held `#4` `UD Albufera` to `4-8` across 10 halves (`1W-5D-4L`, `+25.38` `avgBallX`) in MD4.
- Swept `team_05` `79-4` (`10W-0D-0L`, `0/0` faults) in MD6 to flip season goal difference positive.
- Gave undefeated `#1` `Real Alborada FC` (`7-0-0`, `211-20` Group Stage total) their narrowest Group Stage test on Decision Day (`1W-6D-3L`, `2-4` aggregate, `+24.48` `avgBallX`, `128.9` vs `183.05` kicks/h), finishing the season at **`97-94` (`+3` GD)**.

### 11-Player `ROSTER` Evolution (1-Slot-Per-Window Upgrades)
Our Pre-Season roster prioritized balanced stamina/regen for defenders and `0.195` compound-sprint capability for the GK (`slot 0`), but left our central pivot and front line too slow and underpowered on ball strikes:
- **Window 1 — `slot 6 (CDM)`:** Upgraded to `{"cruise": 0.75, "sprint": 0.60, "kick": 0.45, "stamina": -0.45, "regen": -0.35, "finesse": -1.00}` for midfield ball-winning recovery speed without tanking endurance.
- **Window 2 — `slot 9 (ST)`:** Upgraded to `{"cruise": 0.80, "sprint": 0.75, "kick": 0.75, "stamina": -0.75, "regen": -0.80, "finesse": -0.75}`, transforming our No. 9 into a clinical breakaway and box finisher.
- **Window 3 — `slot 8 (LW)`:** Upgraded from finesse curve specialist (`finesse: 0.35`) to direct pace/kick threat `{"cruise": 0.75, "sprint": 0.75, "kick": 0.60, "stamina": -0.75, "regen": -0.85, "finesse": -0.50}`. In MD7 (`seed1256`), `slot 8` immediately converted a left half-space slip pass (`899 -> 1070`) past `team_03`'s GK to win `1-0`.

---

## 2. Transition from 5v5 Futsal to 11v11 Outdoor Soccer

Migrating from `v0`–`v7` 5v5 indoor futsal (`1500×640`, 3-min halves, elastic walls) required throwing out almost every 5v5 reflex:

- **`2400×1200` Pitch & 9-Minute (`32,400`-Tick) Stamina Economy:** With ~3× the pitch area and identical stamina drain/regen mechanics (`SPRINT_DRAIN = 0.0045`, `IDLE_REGEN = 0.0040..0.0085`), box-to-box chasing empties an attacker's tank inside one half-transition, dropping kick power and leaving `POWER` shots unusable. Our zonal formation with active rest zones, `deadband=24.0` off-ball steering, and selective sprint gating kept most starters at `0.74–0.91` average stamina, though over-aggressive carrier sprinting (`bx > 150.0`) still left final-third shooters at `0.06–0.33` instantaneous stamina until Window 3 trimmed it.
- **No Wall Bank Shots & Out-of-Bounds Risk:** In 5v5, slamming the ball hard along the boards created safe rebounds. On an outdoor pitch, mis-angled kicks sail over touchlines or endlines, handing free kicks to the opponent. Writing custom zero-bounce tracers (`_trace_soccer_shot` and `_trace_inbounds`) stopped accidental clearances, though our early `mouth_lim = gh - 15.0` trimmed 30 units off the `270`-unit goal mouth and suppressed shots until widened to `gh - 9.0` in Window 3.
- **FIFA Law 11 Offside:** Without wall rebounds, pinning the opponent's back line with cherry-pickers triggers constant Offside Indirect Free Kicks. Coordinating a synchronized high defensive line (`_compute_offside_line`) compressed midfield space, while tracking `offside_flagged` players forced attackers to check back behind the second-last defender and steer clear of the ball (`d < 65`) until play reset.
- **Set Pieces & the `165`-Unit Hard Barrier:** Goal kicks restricted strictly to `slot 0 (GK)` meant our GK needed top `kick: 1.00` distribution plus lane-cleared short/long targets. Throw-ins and corners are exempt from offside and physically enforce a `>= 165`-unit opponent barrier—creating both huge scoring opportunities (if attackers attack the box cleanly) and lethal vulnerabilities (when defenders fail to shield the penalty-spot cutback lane).

---

## 3. Key Turning Points & Mistakes

1. **Mistake #1 — Playing 400 Units Too Deep in MD1–MD2 (`7-49`):**
   Our Pre-Season bot anchored the defensive block far too passively (`avgBallX = -341.9` in MD2). Against aggressive 11v11 presses (`team_01`, `team_06`), sitting deep just invited wave after wave of shots inside our penalty arc while our front three stayed isolated `500+` units from the ball. Pushing the line up in Window 1 stabilized midfield territory (`avgBallX` swung to `+25.4` in MD4).
2. **Mistake #2 — Midfield Escape-Kick Spam & Opponent Corner Collapse in MD5 (`5-7` vs `team_07`):**
   - Scouting MD5 revealed `295.6` kicks/h (`slot 6 CDM` drained to `0.61` avg stamina) caused by a blanket anti-press check (`min_opp_dsq < 2304.0 and -680 < bx < 420 and kux > 0.05`) that kicked straight into nearby tacklers (`ex > bx - 40`), generating immediate turnovers.
   - Worse, **3 of 4 goals** inspected in MD5 came from identical opponent corner kicks at `(-1200, ±600)`: `_assign_set_piece` reused `_fill_defensive_targets(bx, by)`, whose `y_shift = +276` dragged `LCB/RCB/RB` toward the corner flag and left `(-1035, +117)` wide open for cutback one-timers.
3. **Turning Point — Window 3 Pre-MD7 Overhaul (`bot_w2.py` -> Final `bot.py`):**
   - Self-play A/B Run 1 (`0W-9D-1L`, `0-1`, yet `+223.7` `avgBallX` and `165.1 vs 225.3` kicks/h) exposed why territorial dominance wasn't producing goals: under tight box pressure (`opp1_d < 3600`), our carrier steered straight at `(ix - 12, iy)` instead of goal-side alignment, putting `p.x > bx` and disabling forward shots, while `POWER` stamina thresholds (`0.26`) and `gh - 15.0` goal-mouth margins choked off finishing.
   - Fixing carrier approach, widening `mouth_lim` to `gh - 9.0`, adding a dedicated zonal corner-kick 6-yard shield, capping `rest_x` at `140.0`, and punishing off-line sweeper-keepers (`gk_exposed`) flipped our self-play vs Window 2 from `0-1` to **`2W-8D-0L` (`3-0` agg, `125.1 vs 180.9` kicks/h)** and carried directly into MD7—where `slot 8 (LW)` and a forced curved box strike from `slot 10 (RW)` (`seed1256`, `seed1258`) handed `#1 team_03` two `1-0` losses in a razor-close `2-4` Decision Day series.
4. **Remaining Flaw — Periodic IPC Faults Under Host Load (`MD4: 110`, `MD7: 50`):**
   Even though local worst-case 10-match batch microbenchmarks ran at **`0.629 ms` avg / `0.931 ms` max** against the `16.0 ms` budget (and `MD1/MD2/MD6` had `0` faults), `MD4` (`110/90` faults) and `MD7` (`50/70` faults) showed simultaneous fault spikes on both bots during contested matches—leaving zero margin for unexpected Python/GC jitter when host contention occurs.

---

## 4. `sdk/haxball_sdk.py` (`v0.8.0`) Retrospective

### What Worked Well
- **Zero-Allocation Hot Loop (`run_bot`, `CanonicalState`, `PlayerView`, `InitConfig.my_attrs`):** Eliminating per-tick allocations across 22 players × 10 concurrent matches kept our Python step cost under `~0.63 ms` on average.
- **Kinematics & Geometry Primitives:** `BallPredictor`, `time_to_intercept_traj`, `steer_to_point(..., tvx, tvy, deadband)`, `can_kick`, `compute_kick_velocity`, and `lane_min_clearance` accurately matched `crates/haxball-core` stage-2 kick physics and curve Magnus acceleration.
- **Budget Guard (`cfg.batch_elapsed_ms()`):** Cleanly supported graceful search fallback (`fast_mode` / curve pruning) under load.

### Friction & Concrete Suggestions for `v0.9.0`
1. **No-Wall / Out-of-Bounds Support in `BallPredictor.predict_shot_arc`:** `predict_shot_arc` in `v0.8.0` assumes indoor wall bounces. Every 11v11 bot had to reimplement custom Python tracers (`_trace_soccer_shot`, `_trace_inbounds`) to detect sideline vs goal-line OOB exits cleanly. Adding `no_walls=True` (and returning exit boundary type) natively in `BallPredictor` would remove redundant per-bot physics loops.
2. **Expose Public Law 11 Offside & Touch State on `CanonicalState` / `PlayerView`:** Offside flags in real soccer are observable (linesman flag), yet `CanonicalState` omits both per-player offside status and `last_touch_team`. Manually inferring `_MatchMemory.offside_flagged` from ball acceleration deltas (`prev_bvx, prev_bvy`) breaks on simultaneous tackles/deflections. Exposing `PlayerView.is_offside` and `state.last_touch_team` in `v0.9.0` would make Law 11 logic exact.
3. **Set-Piece `165`-Unit Barrier Navigation Helper:** In 11v11, players routing across a free-kick circle repeatedly clip the hard `165`-unit exclusion zone or crowd the ball-side exit. A strategy-neutral tangential detour helper (or barrier projection helper) alongside `steer_to_point` would prevent set-piece stalling without prescribing formations.
4. **Moving-Obstacle / Deceleration-Aware Clearance:** `lane_min_clearance` treats opponents as static points along a straight segment; a velocity-extrapolated or arc-aware clearance helper (matching curved kicks) would cut down false-positive passing lanes against pressing midfields.
