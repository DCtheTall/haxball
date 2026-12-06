# Albion Route One (`team_05`) — Tournament v9 Post-Season Postmortem

**Club:** `Albion Route One` (`team_05`) | **Archetype:** `4-4-2` Classic Flat — Direct Vertical / Route One  
**Final Standing:** **5th Place** (`0W–3D–2L`, `0 GF – 29 GA`, `3 pts`) — missed Double Elimination only on goal difference to `team_03` (`Bastion Relampago FC`, `3 pts`, `-14` GD).  
**Bot Path:** [bot.py](file:///Users/dylan/.gemini/antigravity/worktrees/e3f991ec-02ba-48da-bfef-24fb47fb3e12/subagent-v9-Coach-team-05--Route-One--v9-coach-8786d11c/bots/tournament_v9/team_05/bot.py) (`sdk/haxball_sdk.py` `v1.0.0`)

---

## 1. Season Arc & Turning Points

| Stage | Opponent / Result | Half W-D-L | Poss % | `avgBallX` | Kicks/h (Us/Opp) | Key Diagnostic |
|---|---|---:|---:|---:|---:|---|
| **Pre-Season R1** | `goalie` (`40h`) | `28-11-1` (`70–9`) | 52.9% | `+113.8` | `133.1 / 186.1` | Exposed `165u` set-piece barrier stalls (`19,320t`) & `ShotLineJockey` straight-line own-goals |
| **Pre-Season R2** | `chaser` (`40h`) | `23-15-2` (`44–8`) | 53.0% | `+26.9` | `123.3 / 179.7` | Fixed `offset=27` & `210u` detour; caught `165u` barrier ring vs `detour_r=199` |
| **Pre-Season R5** | v8 `team_03` (`40h`) | `0-0-40` (`3–166`) | 34.0% | `-342.0` | `133.8 / 213.8` | Max set piece down to `600t`; `0.1757` GK exposed by `0.1950` curved lasers |
| **MD1** | `team_02` Blaugrana (`20h`) | `0-10-0` (`0–0`) | 73.0% | `+420.5` | `7.8 / 12.8` | Red kickoff bump + `29.5u` standoff froze halves (`0/0` kicks on `m1–m4.half2`) |
| **MD2** | `team_01` Gegensturm (`20h`) | `0-10-0` (`0–0`) | 74.6% | `-187.4` | `3.4 / 4.5` | Same kickoff bump + `ShotLineJockey` deadband freeze (`32,285t` standoff) |
| **MD3** | `team_03` Bastion (`20h`) | `0-10-0` (`0–0`) | 91.5% | `-319.9` | `19.8 / 39.0` | Unbeaten `0 GA` across 60 halves, but `0 GF` left us at `3 pts` |
| **Mid-Season** | *Window Edits + `slot 9` stat* | `0-3-17` vs v8 `team_04` | 40.6% | `-413.9` | `126.5 / 186.4` | Fixed kickoff (`t=99` clean tap), `offset=23.5`, `96t` GK vision, `slot 9` upgrade |
| **MD4** | `team_06` Real Galerna (`20h`) | `0-3-7` (`0–11`) | 33.7% | `-31.4` | `123.8 / 122.7` | Held eventual unbeaten Champion to `0.55 GA/h`, `21.8%` ball in att third/box, `0/0` faults |
| **MD5** | `team_04` Oranje Diamond (`20h`) | `0-1-9` (`0–18`) | 40.1% | `-222.0` | `112.1 / 178.9` | `0.90–0.99` end-half stamina; unable to break down `team_04` final-third press |

### Critical Turning Points
1. **The MD1–MD3 Standoff Freeze (`3.4–19.8 kicks/h`):** Scouting `round_summary.json` after MD3 revealed that in nearly every half where we kicked off as Red (`poss=32,285/0, kicks=0/0, avgBallX≈30.8`), `KickTowardSkill` attempting to circle around `(0, 0)` for a backward kickoff pass grazed the ball without kicking (`t≈106..115`). Once `Playing` began, `ShotLineJockeySkill(offset=25.5)` with `deadband=4.0` halted our presser at `25.5 + 4.0 = 29.5u > 29.0u` (`can_kick` max range), creating a 32,000-tick stalemate whenever the opponent waited in containment.
2. **Mid-Season Unlock (MD4–MD5):** Switching kickoff to a `-X`-side `KICK_TIER_SOFT` diagonal tap to `10 RST` (`t=99` clean kick), lowering `ShotLineJockeySkill` `offset` to `23.5u` (`27.5 <= 29.0`), adding `96`-tick `predict_to_x` long-shot GK vision, and upgrading `slot 9 LST` (`cruise=0.80, kick=0.90, finesse=0.85`) immediately restored normal match tempo (`123.8 kicks/h` in MD4, `avgBallX = -31.4` against Champion `team_06`, `21.8%` attacking-third/box territory).
3. **Final-Third Conversion Gap:** Despite matching `team_06` territorially in MD4 (`-31.4 avgBallX`, `5` halves reaching `x = 1143..1200`), we finished the season `0 GF` across `100` official halves because our 1v1 speed deficit and isolated direct launches against deep back lines generated low-percentage entries without close triangle support inside `x = 880..1080`.

---

## 2. Archetype Evaluation: `4-4-2` Direct Vertical / Route One

- **Defensive Compactness & Stamina Economy (A-):** Two flat banks of four with tight line spacing (`def_x`, `mid_x = def_x + 215`), `RouteOneGoalkeeperSkill`, and `BarrierHoldSkill` produced an elite defensive floor: **`0` goals conceded in MD1–MD3 (`60` halves)** and only **`0.55` GA/half against undefeated Champion `team_06`** in MD4. Keeping `LST` centrally on `cruise` while staggering `RST` sprints kept MD4–MD5 end-half stamina extraordinarily healthy (`0.71–1.00` across all 11 slots; `RST` `0.85–0.87`).
- **Route One Offense & Stat-Priority Tradeoffs (C-):**
  - Strictly honoring position priorities (`Speed` lowest on `LCM/RCM/LST`, `Cruise` lowest on `LM/RM/RST`, and `Finesse > Speed > Cruise > Regen` on `0 GK`) imposed a real physical ceiling against unconstrained builds: our GK maxed out at `0.1757` compound sprint (vs `0.1950` meta GKs), our CMs at `0.1494` sprint, and our wingers/poacher at `0.097–0.099` cruise (`2.33–2.38` dribble speed).
  - In `2400×1200` outdoor soccer with no side walls, **pure Route One long balls into a high line frequently rolled harmlessly to the opponent's sweeper-keeper or CBs** (`dist > 500` `POWER` passes overshot `RST`/`LM`/`RM` until Mid-Season `lead_x` & `KICK_TIER_STANDARD` tuning). When `team_04` and `team_06` sat compactly in Zone 14, our central midfield pair (`5, 6`) was outnumbered 2v3, and `LST` (`-110` avg X in Run 2) lacked sustained box support to convert flick-ons.

---

## 3. SDK `v1.0.0` & `sdk/haxball_skills.py` Feedback

### What Worked Well
- **`TeamAgent` + `TeamSkillRunner` + `run_team_agent`:** Clean 60 Hz phase auto-clearing (`sync_phase`) and in-place skill parameter updates (`runner.active[slot].tx = ...`) kept batch-10 (220 players/tick) runtime at **`0.84–1.44 ms`** (`0/0` faults in MD4 vs `team_06` and Run 1 vs `team_04`).
- **`BallPredictor.predict_outdoor_shot` & `batch_time_to_intercept_traj`:** Eliminated indoor wall-bank hallucinations and evaluated curved shots cleanly around non-GK blockers (`exclude_slot`).
- **`BarrierHoldSkill`, `ThrowInSkill`, `CornerKickSkill`, `OffsideSafeRunSkill`:** With our `210u` outer-apron barrier bypass wrapper, set pieces had **zero deadlocks** (`max 600` ticks vs `28,320` pre-fix) and **`p.is_offside_flagged`** completely removed brittle client-side touch inference.

### Friction Points & Concrete Requests for SDK `v1.1.0 / v10`
1. **Normalize `CanonicalState.set_piece_kicker_slot` in `CanonicalState.update_from_raw`:** The Rust engine emits global player index (`11` for Blue GK), causing `GoalKickSkill` (`slot != state.set_piece_kicker_slot`) to silently exit on Blue unless bots manually apply `%= cfg.team_size`.
2. **`ShotLineJockeySkill` Standoff & Straight-Through-Ball Hazards:**
   - Default `deadband=4.0` means any `offset > 25.0` (`offset + deadband > 29.0`) halts the defender **outside `can_kick` (`29.0`)**, causing infinite standoffs against passive opponents. `ShotLineJockeySkill` should auto-close to `26.5` (with `deadband <= 1.5`) when `d <= 34.0` and `b.speed < 0.8`.
   - When the defender starts *ahead* of the ball (`p.x > b.x - 10`), `ShotLineJockeySkill` uses `steer_to_point` instead of `steer_around_circle`, dribbling the ball into its own net (our #1 conceded-goal bug in Pre-Season Run 1). Built-in ball-circle avoidance when `p.x > b.x - 8` would eliminate this trap.
3. **`ThrowInSkill` / `CornerKickSkill` `165u` Barrier-Wall Detour:** Both skills detour around the *ball* (`avoid_radius ≈ 41`), not the `165u` opposing player barrier ring. Adding an optional `barrier_avoid_radius = 210.0` apron-entry stage directly into `ThrowInSkill`/`CornerKickSkill` would prevent barrier pins out of the box.
4. **`GoalkeeperArcSkill` Long-Shot Horizon & Pre-Alignment Sprint:** On `2400×1200`, `7.20`-power midfield shots take `80–95` ticks to cross the line; `GoalkeeperArcSkill` should support a `long_shot_ticks=96` fallback via `predict_to_x` and sprint laterally when `b.x < -600` even before the shot is struck.
5. **`KickTowardSkill` on Kickoff:** Never walk around `(0, 0)` from `-X` to `+X` to pass backward on kickoff—`steer_around_circle` at `avoid_radius=27` will graze `(0, 0)` on momentum and trigger `Playing` prematurely.

---

## 4. Key Lessons for Future Coaches

1. **Check `kicks/h` and `poss` in Every Sparring/Scouting Summary:** A `0–0` draw with `3.4 kicks/h` and `91%` possession is not defensive mastery—it is a kickoff or `deadband` standoff bug. Always unit-test kickoff `t=0..150` with exact disc-disc collision physics before submitting.
2. **Respect the `25.0 .. 29.0` Kick Annulus:** `PLAYER_RADIUS + BALL_RADIUS = 25.0`, `can_kick = 29.0`. Any jockey/approach `offset + deadband > 29.0` stalls outside kick range; any `offset < 25.0` while `kick_cooldown > 0` bumps the ball backward. Aim inside `[26.0, 27.5]` with `deadband <= 1.5`.
3. **Never Out-Run Your Own Route One Passes:** On `2400×1200`, `KICK_TIER_POWER` (`6.5–7.2`) sends balls `700–900u` straight into the opponent keeper's arms. Reserve `POWER` for shots and `>620u` switches; use `STANDARD` (`5.0`) with modest lead (`+35..+95`) so your target man and poacher actually win the second ball inside the final third.
4. **Stay Above `210u` Around `165u` Set-Piece Walls:** Opponents parked at `165u` occupy `165..195u` with their body radius; detouring at `avoid_radius = 210+` along the outer apron wall (`|y| = ph + 56`) bypasses any barrier wall cleanly.
