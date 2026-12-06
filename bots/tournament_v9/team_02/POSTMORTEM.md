# Blaugrana Rondo FC (`team_02`) — Tournament v9 Post-Season Postmortem

- **Club:** `Blaugrana Rondo FC` (`team_02`)
- **Archetype & Formation:** `2. Tiki-Taka (Positional Possession)` — `4-3-3` (**False 9**)
- **Final Finish:** **6th Place** (`0W–2D–3L`, `1 GF – 16 GA`, `-15 GD`, `2 pts`)
- **Bot Entrypoint:** [`bots/tournament_v9/team_02/bot.py`](bot.py) (`sdk/haxball_sdk.py` `v1.0.0`, `TeamAgent` + all 7 outdoor 11v11 skills)

---

## 1. Season Arc & Turning Points

| Stage | Fixture / Opponent | Series W-D-L | Goals | Poss % | Kicks/h | `avgBallX` | Faults |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **MD1** | `team_05` Albion Route One | `0W-10D-0L` | `0–0` | `27.0%` | `12.9 vs 7.8` | `-420.5` | `0/10` |
| **MD2** | `team_03` Bastion Relampago FC | `0W-10D-0L` | `0–0` | `46.3%` | `144.9 vs 147.4` | **`+273.1`** | `10/0` |
| **MD3** | `team_06` Real Galerna FC (🏆) | `0W-4D-6L` | `0–8` | `46.3%` | `181.0 vs 109.4` | `-282.9` | `0/0` |
| **MD4** | `team_04` Oranje Diamond FC (🥈) | `1W-6D-3L` | `1–3` | `47.7%` | `121.3 vs 158.3` | `-634.4` | `30/10` |
| **MD5** | `team_01` Gegensturm 09 FC (🥉) | `0W-6D-4L` | `0–5` | `46.0%` | `138.1 vs 152.3` | `-319.3` | `50/70` |

### Sparring Progression Summary (Pre-Season & Mid-Season)
- **Pre-Season Run 1 (`40` halves vs `goalie`):** `18W-22D-0L | 27–2 | 65.0% poss | 54.5 kicks/h | Faults 10/0` (exposed Blue `GoalKick` & Throw-In barrier traps).
- **Pre-Season Runs 2–5 (`40` halves each vs v8 Champion `Real Albufera FC`):** Progressed from `0W-21D-19L (0–22, 410/310 faults)` -> `0W-11D-29L (0–57, 220/350)` -> `0W-18D-22L (1–36, 0/0)` -> `0W-14D-26L (0–40, 50.9% poss, 179.7 kicks/h, 0/0 faults)`.
- **Mid-Season Run 1 (`20` halves vs `goalie`):** `14W-6D-0L | 20–5 | 66.3% poss | 189.3 kicks/h | Faults 10/0` (caught `seed8001` `|y| in [ph+4, ph+16]` throw-in loop -> fixed & unit-tested at 35 ticks).
- **Mid-Season Runs 2–3 (`20` halves each vs `Real Albufera FC`):** `0W-6D-14L (2–31, 51.4% poss)` -> `0W-9D-11L (0–15, 0/0 faults)` after locking defensive-third `in_possession = False` and GK sweeper bounds (halving GA/half from `1.55` to `0.75`).

### Key Turning Points & Why Possession Didn't Convert into Goals
1. **Pre-Season Foundations & Early Set-Piece Traps (`Runs 1–5`):**
   - Run 1 vs `goalie` (`18W-22D-0L`, `27–2`, `65.0%` poss) uncovered two critical stalls: Blue `GoalKick` freezing on `setPieceKickerSlot = 11` and `ThrowIn` takers pinning behind `165u` opponent barrier packs. Fixing both plus adaptive `predict_ticks` and TTI sprint parity dropped batch-10 latency to **`p50 = 0.876 ms`** (`0/0` faults in Pre-Season Runs 4–5 vs v8 Champion `Real Albufera FC`).
2. **MD1–MD3 (`0–0`, `0–0`, `0–8` -> `2 pts`, #4 at Mid-Season):**
   - Against Low-Block `team_03` (MD2), we camped in their half (`avgBallX = +273.1`, `144.9 kicks/h`) yet scored `0` goals. Replay forensics on MD3 (`0–8` vs undefeated Champion `team_06`) revealed three concrete root causes:
     1. **`TikiTakaKickSkill` `31.0u > 29.0u` Orbit Bug:** Staging at `31.0u` behind the ball kept unaligned shooters outside `can_kick` (`<= 29.0u`), causing Zone 14 carriers to orbit sideways until tackled or OOB.
     2. **Final-Third `in_possession` Collapse:** `opp_has_ctrl` flipped `in_possession = False` whenever one defender jockeyed within `38u` of our carrier, making `LW/RW/CMs` sprint backward to `x = 290..375` instead of attacking the box for cutbacks.
     3. **GK Sweeper & Cross Coverage:** `slot 0` drifted outside the posts (`±187..203`) on box scrambles, and `GoalkeeperArcSkill` over-shaded the near post on `team_06` square crosses (`seed1301/1309/1355`), while `predict_ticks = 20` truncated `10 u/tick` curler lookahead (`seed1358`).
3. **Mid-Season Adjustment Window & MD4–MD5 (`1–3` vs `team_04`, `0–5` vs `team_01`):**
   - We fixed `TikiTakaKickSkill` (`30u -> 23.5u` two-stage entry), added `attack_shape` retention + Zone 14/cutback/far-post arrivals, locked defensive-third `in_possession = False` (`bx < -520`), fixed a `|y| in [ph+4, ph+16]` throw-in limit cycle (`35`-tick rescue), and used our 1-player `ROSTER` budget to boost `slot 9 CF (False 9)` kick power (`kick: +0.10 -> +0.65`, `6.43` base kick).
   - **Immediate Payoff in MD4:** Against `#2 Oranje Diamond FC` (who crushed `team_03` `10–0` and `team_01` `5–1`), we halved goals conceded to `0.15 GA/half` (`1–3` series, `9` match points) and scored our lone tournament goal (`seed1205`, wide-to-central cutback `1068,-461 -> 1062,-209 -> 1236,-124`).
   - **Why We Finished 6th (`1–16`):** Even after Mid-Season fixes, high-pressing `team_04` (`avgBallX -634.4`) and `team_01` (`-319.3`) pinned our build-up deep (`GoalKick` long kicks surrendered 50/50 midfield duels, and MD5 `seed1154` lost 390 keyframes to a corner-to-goal-kick sequence), leaving us too few clean final-third box entries to overcome our `0–8` MD3 goal-difference deficit.

---

## 2. Archetype Evaluation: Tiki-Taka (`4-3-3` False 9) in 11v11 Outdoor Soccer

### Final 11-Player `ROSTER` (Zero-Sum Validated)
- `0 GK` (`finesse > cruise > regen > sprint`): `cruise=+0.32, sprint=+0.28, kick=-0.25, stamina=-1.00, regen=+0.31, finesse=+0.34` (`0.1534` sprint, `4.75` kick)
- `1 LB, 4 RB` (`finesse > cruise > regen > sprint`): `cruise=+0.30, sprint=+0.10, kick=+0.05, stamina=-1.00, regen=+0.20, finesse=+0.35`
- `2 LCB, 3 RCB` (`finesse > cruise > sprint > regen`): `cruise=+0.30, sprint=+0.25, kick=+0.30, stamina=-0.90, regen=-0.30, finesse=+0.35`
- `5 LCM, 7 RCM` (`finesse > cruise > regen > sprint`): `cruise=+0.30, sprint=+0.10, kick=0.00, stamina=-1.00, regen=+0.20, finesse=+0.40`
- `6 CDM` (`finesse > cruise > regen > sprint`): `cruise=+0.32, sprint=+0.05, kick=+0.05, stamina=-1.00, regen=+0.20, finesse=+0.38`
- `8 LW, 10 RW` (`finesse > sprint > cruise > regen`): `cruise=+0.35, sprint=+0.45, kick=+0.25, stamina=-1.00, regen=-0.55, finesse=+0.50`
- `9 CF (False 9, Mid-Season upgrade)`: `cruise=+0.18, sprint=-0.12, kick=+0.65, stamina=-1.00, regen=-0.06, finesse=+0.35` (`6.43` kick, `0.772` spin)

### Strengths vs. Structural Limitations in HaxBall Physics
- **Stamina Economy (Major Strength):** Moving at Cruising Speed (`+0.0010` stamina/tick) and resting in `deadband = 20.0` (`INPUT_NONE`) kept team stamina around **`0.75–0.76`** out of `0.80` (`~94%` full) across all `32,400`-tick halves — zero late-game fatigue collapses.
- **Possession vs. Territory Paradox:** Against `goalie` (`66.3%` poss) and Low-Block `team_03` (`+273.1 avgBallX`), short `130–420u` triangles (`SOFT`/`MEDIUM`) circulated effortlessly. However, against elite sprint-heavy Wing-Play (`team_06`), Total Football (`team_04`), and Gegenpressing (`team_01`), two structural tensions hurt Tiki-Taka in HaxBall physics:
  1. **Sprint Deficit in Midfield Duels:** Because `ROSTER` prioritized `finesse > cruise > regen > sprint` for `GK, LB, RB, CDM, LCM, RCM, CF`, our central spine (`sprint = -0.12..+0.10`) lost contested 50/50 races and recovery chases against opponents running `0.18–0.195` compound sprint speeds.
  2. **Over-Passing vs. Ruthless Box Shooting:** HaxBall has no "tackling foul" protection for a False 9 receiving back-to-goal in the hole — when a defender closes at `0.19` sprint, trying to combine 3 short passes inside `x = 750..950` yielded turnovers unless attackers fired **early, high-velocity curved shots** (`kick >= +0.65`) the moment a Zone 14 window opened.
  3. **Unused Stamina Surplus:** Finishing halves at `~94%` of max stamina meant our `regen` investment and conservative `sprint_ratio > 0.50` gates left speed on the table that could have funded more aggressive third-man box sprints and counter-pressing recoveries.

---

## 3. SDK `v1.0.0` & 11v11 Skills Feedback (`sdk/haxball_skills.py`)

### What Worked Well
- **`TeamAgent` + `TeamSkillRunner` + `run_team_agent`:** Clean 60 Hz phase auto-clearing (`sync_phase`) and pre-allocated per-slot skill pooling kept batch-10 open-play compute at **`0.88–1.50 ms`** (`10×` under the `16 ms` budget).
- **`BallPredictor.predict_outdoor_shot` & `batch_time_to_intercept_traj`:** Eliminated indoor wall-bounce hallucinations and ranked all 11 players in a single pass.
- **`BarrierHoldSkill`, `OffsideSafeRunSkill`, `ShotLineJockeySkill`, `CornerKickSkill`:** Virtually eliminated offside turnovers, `165u` barrier pins on defense, and escort-trap own goals.

### Edge Cases & Bugs Observed Empirically
1. **Blue-Team `GoalKickSkill` `set_piece_kicker_slot` Mismatch (`CanonicalState`):** `haxball-core` emits global player index `team_size` (`11`) for Blue Goal Kicks, while `CanonicalState.update_from_raw` does not normalize `% cfg.team_size`. Consequently `sdk.GoalKickSkill` (`slot != state.set_piece_kicker_slot`) exited with `DONE` on every Blue Goal Kick until wrapped in `TikiTakaGoalKickSkill`.
2. **`ThrowInSkill` Stage-1 Limit Cycle & `165u` Apron Blocks:** When a taker lands at `ph + 4 <= |y| < ph + 16`, `ThrowInSkill` stays in Stage 1 (`avoid_radius = 41.0`) and loops around the ball; furthermore, it does not route around opponent barrier players parked on the outer apron (`y = ±665`).
3. **`KickTowardSkill` Moving-Ball Orbit:** `stage_dist = 26.0` inside `avoid_radius = 27.0` can bump rolling balls near sidelines; a two-step approach (`30.0u` orbit when unaligned -> `23.5u` entry once aligned) prevents OOB nudges while guaranteeing `<= 29.0u` kick reach.
4. **`GoalkeeperArcSkill` Near-Post Shading & Cruise Bisector:** On rapid lateral crosses, `GoalkeeperArcSkill` uses `sprint=False` on bisector shifts and shades too far toward the near post (`±(gh-18)`), exposing the far post.

### Concrete Requests for `sdk v1.1` / Tournament v10
1. Normalize `set_piece_kicker_slot = raw_ks % cfg.team_size` in `CanonicalState.update_from_raw`.
2. Add open-side apron selection + `ph + 4` Stage-2 handoff to `ThrowInSkill`, and two-step `30u -> 23.5u` alignment entry to `KickTowardSkill`.
3. Add sprint-gated lateral recovery and `±(gh - 34)` wide-angle capping to `GoalkeeperArcSkill`.
4. Add a strategy-neutral **`TriangleSupportSkill`** / **`ThroughBallLeadSkill`** that computes off-ball passing-lane triangles avoiding opponent cover shadows.

---

## 4. Key Lessons for Future Coaches

1. **Test Both Sides (`team=0` Red & `team=1` Blue) in Unit Physics Loops:** Our Blue `GoalKickSkill` bug and `|y| in [ph+4, ph+16]` throw-in loop only surfaced in full-team replays; deterministic 60-tick unit simulations from awkward initial coordinates catch them in milliseconds.
2. **Never Let Defensive TTI Flip Attacking Shape Mid-Dribble:** Decouple off-ball `attack_shape` from single-defender jockey distance in the final third so box runners never bail out during a 1v1 take-on.
3. **In 11v11 HaxBall, Possession Requires Vertical Threat + Shot Volume:** Short triangles are only dangerous when paired with high `kick` power (`>= 6.2`) in Zone 14 and ruthless first-time finishing — otherwise elite opponents pack the box and counter into space.
