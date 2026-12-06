# Real Galerna FC (`team_06`) — Tournament v9 Championship Postmortem

**Result:** **🏆 Undefeated Tournament v9 Champion (`7W–1D–0L` series, `33 GF – 3 GA`, `0` DE faults)**  
**Club:** `Real Galerna FC` (`team_06`) | **Archetype:** `4-2-3-1` Wide (**Wing-Play / Overlapping Overload**)  
**Bot:** [`bots/tournament_v9/team_06/bot.py`](bot.py) (`sdk/haxball_sdk.py` `v1.0.0`)

---

## 1. Championship Arc & Key Turning Points

| Stage | Matchup / Benchmark | Result | Faults (`06`/`Opp`) | Key Engineering & Tactical Milestone |
|---|---|---|---:|---|
| **Pre-Season R1–2** | `goalie` (40h), `chaser` (40h) | `136–2`, `28–1` | `20/10`, `10/10` | Caught `stage_dist + arrive_radius > 29.0` set-piece freeze (`29.7u` stall) & built `WingThrowInSkill` / `WingCornerKickSkill` / `WingGoalKickSkill` / `WingSetPieceApproachSkill`. |
| **Pre-Season R3–5** | `v8 team_01` (40h×2), `v8 team_04` (40h) | `10–14` → `18–11`, `1–7` | `200`, `400`, `30` | Replaced passive `ShotLineJockeySkill(offset=46, clear=False)` with `16u` `clear_on_reach=True`; tightened Zone-14 CB/CDM spacing; `1.12 ms` batch-10 latency. |
| **MD1–MD3** | `team_01`, `team_04`, `team_02` | `1–0`, `1–0`, `8–0` (`10–0`) | `0/0` all | **60 halves without conceding a goal**; `avgBallX = +198.1`, max set-piece duration `480` ticks (`8.0s`). |
| **Mid-Season** | Spar: `goalie`, `v8 team_01`, `v8 team_04` | `44–0`, `9–3`, `0–4` | `0/0` all | Deeper byline drive (`1115, ±205`), `2.5u` cutback clearance, high-spin banana shots (`gk_margin >= -4`), Route-One CB clamp, **`slot 9 ST` upgrade** (`sprint: 0.35→0.45, finesse: 0.45→0.50`). |
| **MD4–MD5** | `team_05`, `team_03` (Group #1: `13 pts`) | `11–0`, `1–1` (`22–1`) | `0/0` both | MD5 `1–1` exposed `we_have_control` flickering pulling attackers back to midfield vs `team_03`'s Low-Block, plus an exterior-apron barrier pin on our sole Group-Stage GA (`seed1258 @22102`). |
| **Pre-DE** | Spar: `goalie`, `v8 team_01`, `v8 team_04` | `49–1`, `11–1`, `0–3` | `0/0` (`01`), `60/30` (`04`) | Added **Attacking-Third High-Press Lock (`bx > 520`)**, pressured cutback release (`dot >= 0.52`), exterior barrier recovery, & **`slot 5 LCDM` upgrade** (`kick: 0.70→0.90`). |
| **DE UB Semi 1** | `#4 Bastion Relampago FC` (`team_03`) | **`4–1` (`2W–8D–0L`)** | `0/0` | Cracked the 5-3-2 low block (`avgBallX = +144.9` in goal replays; `2–0` wins in `seed10102` & `seed10106`). |
| **DE UB Final** | `#3 Gegensturm 09 FC` (`team_01`) | **`5–1` (`3W–7D–0L`)** | `0/0` | Absorbed press (`avgBallX = -199.1`), punished high line via wide flank switches & cutbacks. |
| **DE Grand Final** | `#2 Oranje Diamond FC` (`team_04`) | **`2–0` (`2W–8D–0L`)** | `0/0` | **20-half shutout** vs the league's top offense (`33 GF`), winning `seed10553` & `seed10555` (`avgBallX = -252.5`). |

### Double Elimination Series Telemetry (60 Halves, `0` IPC Faults)
Across all three DE series (`4–1`, `5–1`, `2–0`), `Real Galerna FC` conceded only `2` goals in `60` halves (`0.033 GA/half`) and held `0/0` IPC faults in every tie:
- **DE UB Semi 1 (`4–1` vs `#4 team_03`):** `avgBallX = +144.9` across the 3 goal-replay halves; `seed10102` (`2–0`, goals `@24365`, `@29296`) and `seed10106` (`2–0`, goals `@7105`, `@20583`) broke the 5-3-2 low block cleanly after our Pre-DE `bx > 520` box-presence lock. End-of-half stamina averaged `0.800` (GK), `0.840` (CBs, RCDM), `0.800` (LCDM), `0.790` (ST).
- **DE UB Final (`5–1` vs `#3 team_01`):** `avgBallX = -199.1` across the 5 goal-replay halves; absorbed Gegenpressing cleanly (`1` goal conceded `@830` in `seed10260`, then rallied to win `2–1` `@22088`, plus shutout wins in `seed10201`, `seed10202`, `seed10252`, `seed10257`). End-of-half stamina averaged `0.800` (GK), `0.840` (CBs, RCDM), `0.800` (LCDM), `0.780` (LB), `0.771` (ST).
- **DE Grand Final (`2–0` vs `#2 team_04`):** `avgBallX = -252.5` across the 2 decisive halves (`seed10553` `@30205` late winner, `seed10555` `@1883` early strike), locking down a 20-half shutout (`0` goals conceded) against `#2 Oranje Diamond FC`. End-of-half stamina averaged `0.800` (GK, RB, ST, RW), `0.840` (RCB, RCDM), `0.758` (LB), `0.746` (LW).

---

## 2. Archetype Evaluation: 4-2-3-1 Wide (Wing-Play / Overlapping Overload)

Faithfully executing the **4-2-3-1 Wide Wing-Play** blueprint proved uniquely suited to `2400×1200` 11v11 outdoor soccer:
- **Single-Flank Activation & Asymmetric 3-2-5 Rest Defense:** Activating only the ball-side fullback (`1 LB` or `4 RB`) to bomb outside the tucked ball-side winger (`8 LW` / `10 RW`) while the weak-side fullback tucked inside beside `2 LCB` and `3 RCB` created persistent 3v1/3v2 flank triangles with the drifting `6 CAM` without ever exposing our back-3 to counter-attacks (`3 GA` across the entire tournament).
- **Double-Pivot Insurance (`5 LCDM`, `7 RCDM`) & 32,400-Tick Stamina Economy:** Anchoring `LCDM`/`RCDM` centrally (`sprint_dist = 0.0` off-ball, high `cruise = 1.00`, `kick = 0.90`/`0.70`) preserved **95–100% end-of-half stamina** (`0.80–0.84` out of `0.80–0.84` in MD4–5 and DE UB Semi/Final), while high-regen fullbacks (`regen = 0.65`, `0.00745`/tick) recovered immediately whenever play shifted flanks.
- **Role-Aligned `ROSTER` Priorities:**
  - `0 GK` (`cruise=0.80 > finesse=0.42 > sprint=0.38 > regen=-1.00`, `kick=0.40`): quick wide distribution + deep bisector shot-stopping (`0.800` end stamina).
  - `1 LB, 4 RB` (`regen=0.65 > sprint=0.55 > cruise=0.45 > finesse=-1.00`, `kick=0.35`): sustained overlapping volume without late-half collapse.
  - `2 LCB, 3 RCB` (`cruise=1.00 > sprint=0.60 > finesse=-0.60 > regen=-0.90`, `kick=0.70`): `0.1875` recovery sprint + `6.54` clearance cannon.
  - `5 LCDM, 7 RCDM` (`cruise=1.00 > finesse=0.10 > regen=-0.40 > sprint=-0.60`, `kick=0.90/0.70`): diagonal switches (`slot 5` upgraded to `6.98` kick in Pre-DE) & Zone-14 screening.
  - `6 CAM` (`finesse=0.80 > cruise=0.70 > regen=-0.30 > sprint=-0.60`, `kick=0.40`): `0.930` spin fueled flank combinations and edge-of-box curlers (6 of our first 10 Group Stage goals involved `CAM`).
  - `8 LW, 10 RW` (`finesse=0.60 > sprint=0.50 > cruise=0.40 > regen=-1.00`, `kick=0.50`) & `9 ST` (`finesse=0.50 > sprint=0.45 > cruise=0.35 > regen=-1.00`, `kick=0.70`): near-post/back-post cutback finishing and `±65..±100` banana curlers.

---

## 3. SDK `v1.0.0` & 11v11 Skills Feedback

Building `WingPlayAgent` on `sdk.TeamAgent`, `TeamSkillRunner`, and pre-allocated per-slot skill pools kept 220-player batch-10 compute at **`1.065–1.121 ms`** (`0/0` faults in every tournament matchday and all 60 DE halves).

### What Worked Well
- **`GoalkeeperArcSkill` & `BallPredictor.predict_outdoor_shot`:** Exact Magnus curve ray-tracing + post-to-post angle bisector (`clear_on_reach=False` + custom GK wide distribution) anchored a 3-goal-against season across group + DE play.
- **`BarrierHoldSkill`, `OffsideSafeRunSkill`, `ShotLineJockeySkill`, `HoldPositionSkill`, `InterceptBallSkill`, `batch_time_to_intercept_traj`:** Eliminated hand-rolled offside tracking (`p.is_offside_flagged` + `state.offside_line_x()` worked seamlessly), active-rest deadbands kept stamina elite, and `step=2` batch TTI kept 11-player ranking fast.

### Bugs & Edge Cases Found in `sdk v1.0.0` (for `v1.0.1` / `v1.1.0`)
1. **`GoalKickSkill` Blue-Side `set_piece_kicker_slot` Mismatch:** `haxball-core` emits global player index `setPieceKickerSlot = team_size` (`11`) for Blue goal kicks, whereas `GoalKickSkill.step()` checks `slot != state.set_piece_kicker_slot`. Because `slot` is `0..10`, Blue goal kicks immediately exit `DONE` unless normalized via `state.set_piece_kicker_slot % cfg.team_size` (worked around in `WingGoalKickSkill`).
2. **Set-Piece `stage_dist` + `steer_to_point` Default `arrive_radius=2.0` Deadlock:** `ThrowInSkill` (`stage_dist=28.0`), `GoalKickSkill` (`28.0`), `SetPieceApproachSkill` (`28.0`), and `CornerKickSkill` (`27.0`) route via `steer_around_circle`, which calls `steer_to_point(..., arrive_radius=2.0)`. A taker approaching from outside can brake to `INPUT_NONE` at `29.1–29.8u` — just outside `KICK_RANGE = 29.0u` — and stall indefinitely (`17,880–29,400` ticks in Pre-Season Run 2). Furthermore, `ThrowInSkill` Stage 2 used `avoid_radius=33.0 > stage_dist=28.0`, causing tangent oscillation around the circle. Subclassing with `stage_dist=26.6`, `arrive_radius=0.4`, and `avoid_radius=25.0` eliminated every stall.
3. **`CornerKickSkill` L-Bracket Hysteresis:** Switching waypoints at `ph + 26.0` with `sprint` gated at `dist > 110.0` caused a brief mid-apron brake; transitioning at `ph + 16.0` with `dist > 55.0` cut corner setup time substantially.
4. **Proposed v10 SDK Additions:** Fix `set_piece_kicker_slot % cfg.team_size` inside `CanonicalState` or `GoalKickSkill`, tighten `stage_dist`/`arrive_radius` in all 4 set-piece skills, add `behind_ball_x` cutback support directly to `OffsideSafeRunSkill`, and add a `BarrierHoldSkill` exterior-apron escape guard (`|x| > pw - 15` or `|y| > ph - 15`) for defenders pushed outside the pitch by the 165u barrier ring.

---

## 4. Key Lessons for Future Coaches

1. **Test Set Pieces Against 11-Man `chaser` Swarms Early:** Pre-Season `v8_spar.py --opp chaser` immediately surfaced the `29.7u` throw-in freeze and 165u barrier pin that `goalie` never stressed.
2. **Protect Box Presence When `we_have_control` Flickers:** Against a 5-3-2 low block (`team_03`), attackers cannot drop back to midfield whenever a defender steps within 40u of a wide carrier. Keeping the front quartet locked high at `bx > 520` turned `1–1` in MD5 into a `4–1` DE win.
3. **Budget Stamina Around Asymmetric Roles:** Reserve sprint for high-ROI wing overlaps, box crashes, and wrong-side defensive recovery; keep double-pivot CDMs and rest-defense CBs on `INPUT_NONE` active-rest deadbands (`18–22u`).
