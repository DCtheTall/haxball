# Tournament v1 Postmortem — `AtleticoLoco` (`team_07`)

---

## 1. Tournament Result & Telemetry Summary

- **Final Finish:** Eliminated in **Round 1 (Round of 16, Tie 6)**
- **Opponent:** `InterVelascoFS` (`team_10`, Spanish Futsal 2-2 Box & *segundo palo* — eventual **Semifinalist**)
- **Aggregate Record:** **`1W–5D–4L`** (`1 GF – 5 GA`, `-4 GD`, **`0` IPC faults** across all 10 matches / 108,000 ticks, ~7,560 ticks/sec)
  - **Leg 1 (`AtleticoLoco` as Red):** `0W–3D–2L` (`0 GF – 2 GA`)
  - **Leg 2 (`AtleticoLoco` as Blue):** `1W–2D–2L` (`1 GF – 3 GA`)

### Match-by-Match Telemetry (Tie 6)

| Leg | Seed | Side | Score (Loco–Opp) | Loco Poss % | Loco / Opp Kicks | Canonical `avgBallX` (+ = Opp Half) | Goal Timestamps (ticks) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| Leg 1 | 1601 | Red | `0–0` | 44.8% | 74 / 76 | `-76.4` | — |
| Leg 1 | 1602 | Red | `0–0` | 43.0% | 73 / 79 | `-88.3` | — |
| Leg 1 | 1603 | Red | `0–1` | 51.0% | 67 / 67 | `-14.2` | Opp @ `7993` |
| Leg 1 | 1604 | Red | `0–1` | 38.4% | 67 / 65 | `-40.2` | Opp @ `2141` |
| Leg 1 | 1605 | Red | `0–0` | 49.1% | 79 / 72 | `+49.6` | — |
| Leg 2 | 1601 | Blue | `0–2` | 47.8% | 70 / 73 | `-141.2` | Opp @ `3960`, `10699` |
| Leg 2 | 1602 | Blue | `0–0` | 54.2% | 74 / 73 | `-103.3` | — |
| Leg 2 | 1603 | Blue | `0–1` | 49.4% | 79 / 85 | `-54.4` | Opp @ `9279` |
| Leg 2 | 1604 | Blue | `0–0` | 51.2% | 72 / 79 | `+43.9` | — |
| Leg 2 | 1605 | Blue | `1–0` | 53.2% | 78 / 77 | `-163.3` | **Loco @ `9507`** |
| **Total** | **10** | **5R/5B** | **`1–5`** | **48.2%** (`50,879` vs `54,644`) | **733 / 746** (`73.3` vs `74.6`/m) | **`-58.8` mean** | **55.0% Own Half / 45.0% Opp Half** |

### Key Telemetry Patterns
1. **Competitive Possession & Kick Volume, Severe Territorial Deficit:** `AtleticoLoco` nearly matched `InterVelascoFS` in possession (`48.2%` vs `51.8%`, winning possession in 4 of 10 matches) and kick volume (`73.3` vs `74.6` kicks/match), yet spent **55.0% of the tie in its own half** (`avgBallX = -58.8`, negative in 8 of 10 matches).
2. **Late-Match Attrition:** Three of the five conceded goals occurred after tick `7900` (`7993`, `9279`, `10699`), reflecting sustained territorial pinning rather than early kickoff collapses.
3. **Counter-Attack Only Scoring:** Our lone win (Leg 2, seed 1605, `1–0` @ tick `9507`) came despite our deepest territorial pinning (`avgBallX = -163.3`), confirming that `AtleticoLoco` could score on broken-field transitions but struggled to manufacture goals through sustained attacking-third possession.

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`AtleticoLoco` was designed around **Marcelo Bielsa's Wing-Play Overload, Diagonal Switches & Man-Oriented Pressing**, fused with **5v5 Futsal 1-2-1 Diamond** principles for the `huge` (`1500x640`) pitch:

- **Dynamic 1–1–1–2 / 1–2–1 Role Architecture** (with per-match hysteresis in `MatchMemory`):
  1. **Sweeper-Keeper (`best_gk`):** Futsal angle-cutting ellipse/bisector positioning (`gk_ellipse_bisector_pos`)—stepping higher when the ball is central, sealing the near post when wide—paired with forward trajectory shot interception (`shot_threat`) and goal-side wrap-around protection to prevent accidental own-goals in the box.
  2. **Primary Ball-Winner / Carrier (`best_prim`):** Selected via exact precomputed player-kinematics Time-to-Intercept (`compute_tti`) with hysteresis. Out of possession, approaches flank carriers from an **inside-out curve** to block central passing lanes and enforce a sideline pressing trap. In possession, executes velocity-compensated kicks (`velocity_compensated_kick_dir`) across a 7-ray open-corner goal scanner (`best_goal_aim`), diagonal switches, cutbacks, and sideline wall-bounce passes (*paredes*).
  3. **Fixo / Bielsa Spare Sweeper (`fixo_slot`):** Serves as Bielsa's free central defender out of possession—covering the central corridor, shifting to the **back post / cutback lane** when the ball is wide in our half (`bx < -230, |by| > 95`), and tracking the deepest opponent attacker. In possession, shifts into the ball-side half-space behind the carrier to complete a 3v2 wing overload triangle.
  4. **Wing Overload Runners (`wing_top`, `wing_bot`):**
     - *In possession:* Ball-side winger holds width (`|y| ≈ 208`) to stretch the defense and provide a wing overload/cutback outlet; weak-side winger holds maximum width (`|y| ≈ 212`) as a **Bielsa diagonal-switch target**, then slashes diagonally toward the far post (`|y| ≈ 42–128`) once the ball crosses `x > 165` or crashes the box on live shots (`attack_shot_live`).
     - *Out of possession:* Ball-side winger drops to cover the box-edge cutback when `bx < -200`; otherwise both wingers perform **man-oriented goal-side marking** on the nearest opposing outfield player in their vertical half (`mark_target`).

---

## 3. Research & Web Search Sources

We used **4 of our 10** pre-tournament web searches to ground `AtleticoLoco`'s tactical design:

1. **Query 1:** *"Marcelo Bielsa wing overload diagonal switch third man run man oriented pressing tactics"*
   - **Sources:** SoccerTutor, The Coaches' Voice, Total Football Analysis, Keep It On The Deck.
   - **Translation to `bot.py`:** Directly inspired our 3v2 ball-side wing overload (Primary + Ball-Side Winger + Fixo half-space support), the weak-side diagonal switch bonus (`abs(by) > 90`, opposite sign `lead_y * by < 0`, `recv_opp_d > 105`), and the Bielsa defensive structure (man-oriented wing marking backed by one free spare sweeper, `fixo_slot`).
2. **Query 2:** *"futsal 5v5 1-2-1 diamond rotation wing cutback finishing pressing trap tactics"*
   - **Sources:** FIFA Training Centre, SportNgin, RenderFoot, LineupDesk, Soccer Indiana.
   - **Translation to `bot.py`:** Shaped our 1-2-1 role split (Fixo, Alas, Primary/Pivo), the inside-out **sideline pressing trap** (`inward_sign` curve when pressing flank carriers), and the cutback/far-post finishing priority (`is_cutback_or_switch` bonus for corner cutbacks and far-post tap-ins).
3. **Query 3:** *"futsal goalkeeper angle cutting sweeper keeper positioning 1v1 shot blocking"*
   - **Sources:** Elite Sport Keepers, SportNgin, futsal goalkeeping coaching guides.
   - **Translation to `bot.py`:** Implemented directly in `gk_ellipse_bisector_pos` (using `centrality` to step higher along the ellipse when the ball is central and drop to seal the near post when wide) plus proactive sweeper-keeper box clearances (`in_box and gk_is_fastest`).
4. **Query 4:** *"HaxBall 4v4 huge stadium tactics wall bounce pass kickoff defense positioning"*
   - **Sources:** HaxBall competitive `huge` stadium strategy guides.
   - **Translation to `bot.py`:** Informed three HaxBall-specific mechanics: (a) **controlled diagonal kickoff release** toward a flank winger rather than a blind center smash, (b) **sideline wall-bounce passes (*paredes*)** when pressed near `|by| > 180` with a blocked forward lane, and (c) **GK near-post / Fixo back-post** defensive split on wide attacks.

---

## 4. What Strategies Worked (and Why)

1. **Rock-Solid Execution & Zero-Fault Physics Control:**
   - Precomputed kinematics (`DRIFT_FACTOR`, `REACH_RADIUS`), exact 8-way PD steering (`steer_to_point`), and velocity-compensated strike normals ran at **~7,560 ticks/sec** with **0 faults** across all 200 pre-tournament matches and all 10 Round 1 matches.
2. **High-Level Defensive Resilience in 5 of 10 Matches (5 Clean Sheets):**
   - Holding eventual Semifinalist `InterVelascoFS` to **five `0–0` draws** and only `0.50 GA/match` overall—while conceding only **1 goal in 30 pre-tournament sparring matches** in v3 against `TeamBetaHeuristic`, `TeamAlphaRL`, and `TeamAlphaHeuristic`—proved that our core defensive spine (ellipse-bisector GK + disciplined Fixo spare sweeper + box-edge ball-side cover) was genuinely tournament-caliber.
3. **Effective Transition Counter-Attacking:**
   - Our victory in Leg 2 (seed 1605, `1–0`) and our dominant pre-tournament record against open/chaotic teams (`11W–8D–1L [11–3]` vs `TeamAlphaRL`, `6W–13D–1L [9–2]` vs `TeamAlphaHeuristic`) showed that `AtleticoLoco`'s wide weak-side wingers and velocity-compensated one-timer receptions (`w_tti <= 13`) punished opponents cleanly whenever space opened behind them.
4. **Disciplined Self-Play & Regression Testing:**
   - Using self-play (`v2 vs v1`: `3–1`, `v3 vs v2`: `3–1`) and rejecting `v4` after A/B sparring exposed its defensive regression prevented us from entering Round 1 with a leaky bot.

---

## 5. What Strategies Led to Unfavorable Results (and Why) + Lessons for Future Tournaments

### Root Causes of the `1–5` Round 1 Exit

1. **Over-Filtered Shot Selection & Strict Pass-Release Thresholds Starved Our Offense (`1 GF` in 10 R1 matches; `0 GF` in 20 pre-tournament matches vs `TeamBetaHeuristic`):**
   - The warning sign was already visible before Round 1: our final `v3` bot scored **0 goals in 20 matches** against `TeamBetaHeuristic` (`0W–18D–2L [0–2]`).
   - In `bot.py`, our shot-saveability filter (`gk_reach_y = min(78.0, 22.0 + max(0, t_goal - 12) * 1.05)` for `bx < 520.0`) suppressed almost every mid-range and half-space shot. At the same time, passing required very tight alignment (`cos_align > 0.87` for cutbacks/switches, `0.90` for forward passes). Against an aggressive, structured 5v5 opponent like `InterVelascoFS`, our carrier was routinely tackled *while trying to line up* the pass or dribble past `x = 520`, turning promising entries into turnovers instead of forcing GK rebounds.
2. **Man-Oriented Wing Marking Was Structurally Exploited by 2-2 Box Rotations & *Segundo Palo* Tap-Ins:**
   - Out of possession (`bx < 260`), our wingers chased the nearest opponent in their half (`mark_target`, `best_md = 300.0`). Against `InterVelascoFS`'s 2-2 futsal box rotations, this man-marking pulled our weak-side winger away from central/far-post danger zones. When `InterVelascoFS` swung the ball laterally across our box, our lone Fixo was overloaded 2v1 on the far post—explaining why a team that kept `TeamBetaHeuristic` to `0.10 GA/match` conceded `0.50 GA/match` to a *segundo palo* specialist.
3. **Chronic Territorial Pinning (`avgBallX = -58.8`, 55% Own-Half Time):**
   - When `not we_have_control`, our Fixo dropped deeply (`bx * 0.62 - 285`) and our clearances under defensive danger lacked a targeted weak-side outlet check (`aim_x = bx + 440` simply booted the ball down the same congested flank). `InterVelascoFS` easily collected those flank clearances and pinned us in our own half, generating wave after wave of box entries until late-match breakthroughs (`7993`, `9279`, `10699`).
4. **Zero Scoreline-Adaptive Game Management:**
   - `AtleticoLoco` never read the match score or clock. Trailing `0–1` in Leg 1 (`1604` from tick `2141` onward) and Leg 2 (`1601` from tick `3960` onward), we kept the exact same conservative Fixo depth and strict shot-suppression thresholds instead of pushing numbers forward or increasing shot volume to chase an equalizer.
5. **Pre-Tournament Budget Imbalance (Stopped Iterating After `v4` Reverted):**
   - We spent 40 matches on final verification of `v3` even though we already knew `v3` had `0 GF` in 20 matches vs `TeamBetaHeuristic`. In a tournament meta where the champion (`AtleticoCholismo`) conceded `0.054 GA/match` and nearly every Round 1 tie was decided by 1–2 goals, entering with a low-scoring offense meant any defensive slip was fatal.

### Actionable Lessons for `tournament_v2`

1. **Replace Pure Man-Marking with Hybrid Zonal-Pressing & Dedicated Far-Post Protection:** Never allow the weak-side winger to be dragged wide/high by a decoy rotation when the ball is in our defensive half; assign explicit **back-post / penalty-spot zonal coverage** whenever the ball is on the opposite flank so *segundo palo* tap-ins are physically blocked.
2. **Generate High-Danger Rebounds Instead of Over-Suppressing Shots:** Lower the shot-suppression threshold in the half-space (`x > 380`) whenever a teammate is already crashing the box (`attack_shot_live`). Against elite angle-bisector GKs (like `AtleticoCholismo` and `BavariaSweeperFC`), hard driven shots to the far corner create chaotic rebounds that break 0–0 deadlocks far better than trying to dribble past 3 defenders to `x = 540`.
3. **Add Deliberate Cross-Field Clearances & Midfield Outlet Retention:** When clearing under pressure in our defensive third, check the weak-side winger's lane first (true Bielsa diagonal exit) instead of blindly kicking up the congested ball-side wall into the opponent's counter-press.
4. **Implement Scoreline & Clock-Aware Tactical Modes:** Shift dynamically between *Standard*, *Chase Goal* (trailing in the final 40% of the match: push Fixo higher, trigger earlier half-space shots), and *Protect Lead* (ahead late: tighten compact low/mid-block and prioritize safe wall-clears).
5. **Benchmark Offense Against Elite Low Blocks Before Locking Final Code:** Reserve at least 30% of the pre-tournament simulation budget specifically for iterating on **goal-scoring efficiency against defensive blocks** (`TeamBetaHeuristic` or self-play low-block variants), treating `0 GF / 10 matches` against a structured block as a hard blocker before entering the bracket.
