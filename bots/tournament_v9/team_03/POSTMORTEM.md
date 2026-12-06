# Bastion Relampago FC (`team_03`) — Tournament v9 Postmortem

**Club:** `Bastion Relampago FC` (`team_03`) | **Seed / Finish:** `#4` Group Stage -> **4th Place (Top-4 Double Elimination)**  
**Archetype:** `3. Low-Block Counter-Attack` (`5-3-2`) | **Bot:** `bots/tournament_v9/team_03/bot.py` (`sdk/haxball_sdk.py` `v1.0.0`)

---

## 1. Season Arc & Turning Points

| Stage | Opponent / Context | Result (W-D-L / Score) | Key Takeaways & Metrics |
| :--- | :--- | :---: | :--- |
| **Pre-Season** | Sparring (`200` halves: `goalie`, v8 `team_03`) | `0W-18D-22L` (`0–30`, `0/0` flt) in Run 5 | Fixed Blue `GoalKickSkill` global-slot bug, ThrowIn taker ping-pong loop, wrong-sided `ShotLineJockey` own-goal dribbles, and `low_block_hold` aborting live through-balls; reached `51.7%` poss, `0.746 ms/batch`. |
| **MD1** | `team_04` Oranje Diamond FC | `0W-2D-8L` (`0–10`, `0/0` flt) | `9/10` conceded goals were identical wide cutbacks from `x = -1120..-1155` while our Back-5 stayed clamped at `x = -935` and left the 6-yard box open on corners. |
| **MD2** | `team_02` Blaugrana Rondo FC | `0W-10D-0L` (`0–0`, `0/10` flt) | Compact `5-3-2` shell neutralized Tiki-Taka (`53.7%` poss), but `0` goals despite `avgBallX = -273.1`. |
| **MD3** | `team_05` Albion Route One | `0W-10D-0L` (`0–0`, `50/60` flt) | Zero high pressing conceded `91.5%` ball to `team_05` stalling in their own half (`avgBallX = +319.9`). |
| **Mid-Season Fix** | `slot 9 LST` + Box & Cutback Rebuild | Spar: `1W-16D-3L` (`1–5`) vs v8 `team_03`; `0W-16D-4L` (`0–4`) vs v8 `team_04` | Bounded `low_block_hold` to `160 < bx < 640`, locked `att_phase` box support (`bx >= 620`), lowered Back-5 clamp to `-1135`, added dedicated opposing corner-kick 6-yard marking, and upgraded `slot 9 LST` (`kick: -0.70 -> -0.15`, `6.31` POWER). |
| **MD4** | `team_01` Gegensturm 09 FC | `1W-5D-4L` (`1–5`, `0/0` flt) | Scored first official goal (`seed1158`), but `seed1153@4020` exposed short Goal-Kick press turnovers. |
| **MD5** | `#1 team_06` Real Galerna FC | **`1W-8D-1L` (`1–1`, `0/0` flt)** | **Only team in v9 to score on or take points off unbeaten `#1 team_06`** (`49.9%` poss, `214.1` vs `102.3` kicks/h), clinching `#4` DE qualification! |
| **Pre-DE Fix** | `slot 10 RST` + Channel & GoalKick | Spar: `1W-12D-7L` (`1–10`, `52.5%` poss) vs v8 `team_03` | Upgraded `slot 10 RST` (`6.12` POWER, `3.91` sprint), added press-resistant `GoalKick` diagonal switch checks (`lane_min_clearance >= 8.0`), wide channel breakaway bonus (`+80`), and `460` high-GK shot trigger. |
| **DE UB Semi 1** | `#1 team_06` Real Galerna FC | `0W-8D-2L` (`1–4`, `0/0` flt) | Held Champion `team_06` to `8` draws across `10` two-half ties and scored 1 of only 3 goals `team_06` conceded all season (`33–3`). |
| **DE LB R1** | `#2 team_04` Oranje Diamond FC | **`0W-9D-1L` (`0–1`, `40/30` flt)** | **Turned MD1 `0–10` rout into a `0–1` defensive clinic (`9` clean sheets in `10` ties)**, eliminated cleanly in a single-goal series. |

---

## 2. Archetype Evaluation: `5-3-2` Low-Block Counter-Attack

- **Defensive Shell & Stamina Economy (Elite):** Keeping 5 defenders (`1 LWB, 2 LCB, 6 CCB, 3 RCB, 4 RWB`) and 3 CMs (`5 LCM, 8 CCM, 7 RCM`) shifting zonally via `HoldPositionSkill(..., deadband=18.0)` with zero high pressing produced `65%–90%` shutout rates against v9's strongest attacks (`0–0` vs `team_02`, `1–1` & `1–4` vs `team_06`, `0–1` in LB R1 vs `team_04`). Across `32,400`-tick halves, Back-3 and CM stamina consistently averaged `0.72–0.80 / 0.80` (`90–99%`), leaving `LWB/RWB` (`regen=0.80`) and `LST/RST` fresh for vertical bursts.
- **Twin-Finisher `ROSTER` Profile:** Strictly preserving `Speed > Finesse > Stamina Regen > Cruising Speed` on `9 LST` and `10 RST` initially forced `kick = -0.70` (`4.30` base / `5.59` POWER), starving final-third conversion (`0` goals in MD1–MD3). Splitting our two allowed 1-slot adjustments to raise `9 LST` (`POWER 6.31`, `sprintSpd 3.82`) and `10 RST` (`POWER 6.12`, `sprintSpd 3.91`) immediately unlocked goals in MD4 (`1`), MD5 (`1`), and UB Semi 1 (`1`).
- **Structural Limitation (`0W` in LB/UB Ties):** Conceding possession in the opponent's half compressed average ball position (`avgBallX = -136..-310`), so each counter required beating a compact rest defense across `700+` units. Without an extra midfield overload in the final third, 10-match series against elite `4-2-3-1` / `3-4-3` sides trended toward `0–0` draws (`8/10` vs `team_06`, `9/10` vs `team_04`), where one conceded goal decided the tie.

---

## 3. SDK `v1.0.0` & 11v11 Skills (`sdk/haxball_skills.py`) Feedback

- **What Worked Great:**
  - `TeamAgent` + `TeamSkillRunner` + `CanonicalState` (`zero_alloc=True`): Updating skill targets in-place kept 220-player batch-10 latency at **`0.689–0.996 ms/batch`** (`0/0` faults across MD1, MD4, MD5, and UB Semi 1).
  - `BallPredictor.predict_outdoor_shot`, `batch_time_to_intercept_traj`, `p.is_offside_flagged`, and `state.last_touch_team` eliminated brittle client-side offside/OOB heuristics (`OffsideSafeRunSkill` kept our flagged strikers clean).
  - `BarrierHoldSkill` (`clearance=185.0`) and `GoalkeeperArcSkill` (`min_depth=18.0, max_depth=36.0`) anchored our low-block set-piece and shot-stopping defense cleanly.
- **Observed Edge Cases & Bugs in `sdk/haxball_skills.py`:**
  1. **`GoalKickSkill` Blue-Team `setPieceKickerSlot` Bug:** `haxball-core` (`state.rs`) sets `setPieceKickerSlot` to the **global** player index (`0` for Red, `team_size = 11` for Blue), whereas `GoalKickSkill.step` checks `slot != state.set_piece_kicker_slot` (`0 != 11`), causing Blue Goal Kicks to immediately exit with `SkillStatus.DONE` and freeze the half! We had to wrap it in `TeamGoalKickSkill` normalizing `orig_ks % cfg.team_size`.
  2. **`ShotLineJockeySkill` Wrong-Sided Own-Goal Dribble:** When a defender is caught ahead of the ball (`p.x > b.x - 12`), `ShotLineJockeySkill` calls `steer_to_point` directly toward `(b.x - offset)` without avoiding the ball disc, dribbling straight into own goal (`Pre-Season Run 1 seed8013`). Wrapping wrong-sided approach with `steer_around_circle` fixed it.
  3. **`ThrowInSkill` / `CornerKickSkill` Barrier-Wall Detours:** Against 165u barrier walls spanning out to the apron (`seed8003`, `seed8018`), `ThrowInSkill` and `CornerKickSkill` walked straight into the wall unless preempted by an open-side `steer_around_circle(..., avoid_radius=172.0)` apron exit (`BastionThrowInSkill`, `BastionCornerKickSkill`).
- **Concrete Requests for `sdk v1.1` / `v10`:**
  1. Normalize `state.set_piece_kicker_slot` to team-relative `0..team_size-1` in `CanonicalState.update_from_raw` (and fix `GoalKickSkill`!).
  2. Add ball-circle avoidance (`steer_around_circle`) inside `ShotLineJockeySkill` whenever `p.x > b.x - 10.0`.
  3. Add built-in barrier-edge lateral detouring to `ThrowInSkill` / `CornerKickSkill` when `lane_min_clearance(..., radius=34.0) < 0.0`.

---

## 4. Key Lessons for Future 11v11 Coaches

1. **Test Both Sides (`Red` and `Blue`) & Set-Piece Barrier Walls Early:** A single team-index mismatch on Blue Goal Kicks or an apron wall pin on Throw-Ins can stall matches for `20,000+` ticks.
2. **Never Clamp Your Back-5 Above the Box on Byline Drives:** Clamping `def_x` at `-935` cost us `9` identical cutback goals in MD1 (`0–10`); allowing `-1135` box drops plus dedicated corner-kick 6-yard marks turned the same matchup into `0–1` (`9/10` clean sheets) in LB R1.
3. **Never Abort Live Transitions with Midfield Hold Rules:** Guard `low_block_hold` with `last_touch_team`, `b.vx`, and an upper `x` bound (`< 640`), and keep attackers in `att_phase` box support during final-third challenges so strikers don't retreat off crosses.
4. **Balance Compound Sprint (`cruise * sprint`) vs Kick Power:** Because `effective_sprint = cruise_accel * sprint_mult`, dumping `kick` slightly while keeping positive `cruise` gives strikers both breakaway pace and `> 6.0` `POWER` finishing.
