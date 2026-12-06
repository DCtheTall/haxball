# Gegensturm 09 FC (`team_01`) — Tournament v9 Post-Season Postmortem

**Club:** `Gegensturm 09 FC` (`team_01`) | **Archetype:** `1. Gegenpressing (High-Intensity Counter-Press)` (`4-3-3`)  
**Finish:** **🥉 3rd Place** (Double Elimination) — **#3 Group Stage Seed** (`2W-1D-2L`, `11 GF - 4 GA`, `+7 GD`, `7 pts`)  
**Final Bot:** [bot.py](file:///Users/dylan/antigravity/haxball/bots/tournament_v9/team_01/bot.py) (`sdk/haxball_sdk.py` `v1.0.0` + `sdk/haxball_skills.py`)

---

## 1. Season Arc & Turning Points

| Stage | Opponent / Context | Series W-D-L | Goals | Key Takeaways |
| :--- | :--- | :---: | :---: | :--- |
| **MD1** | `team_06` Real Galerna FC | `0W-9D-1L` | `0–1` | Held eventual unbeaten champion to 1 goal (`avgBallX -91.2`), `9` box entries wasted |
| **MD2** | `team_05` Albion Route One | `0W-10D-0L` | `0–0` | `ShotLineJockeySkill(36u)` hovered outside `29u` kick range; `team_05` held `74.6%` poss |
| **MD3** | `team_04` Oranje Diamond FC | `1W-7D-2L` | `1–2` | Razor-close (`avgBallX -9.4`, `47.2%` poss, `0` flt), but `10` box entries yielded only `1` goal |
| *Mid-Season* | *Code + `ROSTER[9]` (`ST`) upgrade* | — | — | Fixed jockey hover, attacking retreat, cutbacks, `POWER` corners; `29–0` vs `goalie` |
| **MD4** | `team_03` Bastion Relampago FC | **`4W-5D-1L`** | **`5–1`** | `avgBallX +267.4`, `0/0` faults; curved Zone-14 rockets broke Low-Block |
| **MD5** | `team_02` Blaugrana Rondo FC | **`4W-6D-0L`** | **`5–0`** | `avgBallX +319.3`, `54.1%` poss (`70/50` host-load faults) |
| *Pre-DE* | *Code + `ROSTER[0]` (`GK`) upgrade* | — | — | 6-yd sweeper, `GoalkeeperArcSkill(18..48)`, `GoalKick` gain `260`, `p50=1.36ms` |
| **UB Semi 2** | `#2 team_04` Oranje Diamond FC | **`2W-9D-1L`** | **`4–2`** | **Upset** (`tiebreakers=2`, `1/1` flt); `tb02` (`seed11622`) won `2–0` (`58.5%` poss) |
| **UB Final** | `#1 team_06` Real Galerna FC | `0W-7D-3L` | `1–5` | `0/0` flt; Wing-Play wide switches stretched midfield (`seed10260` `1–1`, `+222.8` avgX) |
| **LB Final** | `#2 team_04` Oranje Diamond FC | `0W-7D-3L` | `1–5` | `0/0` flt; held `1–1` (`seed10405`, `+4.9` avgX) before `team_04` curlers edged 3 halves |

### Key Turning Points
1. **Mid-Season Forensic Breakthrough (6th Place -> 10–1 Surge):** MD1–MD3 replay forensics exposed three self-inflicted bottlenecks:
   - *False Attacking Retreat (`seed1106`):* When an opponent closed within `40u` of our wide carrier at `bx > 850`, `in_possession` flipped `False` and `_formation_anchor` capped `fwd_x <= 530`, pulling `ST` (`9`) and `RW` (`10`) back to `x = 531..576` while the ball reached `(1139, -498)` with zero box targets.
   - *Jockey Hover Trap (`MD2 0–0`):* Using `ShotLineJockeySkill(offset=36.0)` whenever `opp_has_ctrl` was True kept our primary presser `36u` away (`> 29u` kick range), letting `team_05` stand idle with `29,441` possession ticks (`11` kicks). Switching to `InterceptBallSkill` in open-field pressing + `stall_press` (`opp_hold_ticks >= 45`) restored active ball-winning.
   - *Final-Third Penetration & `ROSTER[9]` (`ST`):* Adding a `+210` cutback bonus, diagonal forward-inward wide carries, unaligned shot evaluation (`bx > 760`), curve-away-from-GK finishing, `POWER` corners, and upgrading `ST` kick weight (`0.70 -> 0.85`, `6.87` impulse) unlocked **10 goals across MD4–MD5**.
2. **Pre-DE Upset Prep (`4–2` vs `#2 team_04`):** Extending GK sweeper sweeps down to `-1165 < bx < -520`, tightening `GoalkeeperArcSkill(min_depth=18.0, max_depth=48.0)` + `ROSTER[0]` (`sprint 0.25 -> 0.33`, `finesse 0.30 -> 0.35`), and leading `3-4-3` transition channels by `13` ticks powered our UB Semi 2 upset (`2W-9D-1L, 4–2`).

---

## 2. Archetype Evaluation: Gegenpressing `4-3-3` in 11v11

- **Final `ROSTER` & Window Upgrades (`1` slot/window, strictly adhering to positional priorities):**
  - `0 GK` (`cruise > finesse > sprint > regen`): upgraded in Pre-DE (`sprint 0.25 -> 0.33, finesse 0.30 -> 0.35, kick 0.45 -> 0.32`, `0.1791` dive).
  - `1 LB, 4 RB` (`regen > sprint > cruise > finesse`): `cruise=0.30, sprint=0.50, kick=0.50, stam=-1.00, regen=0.60, finesse=-0.90`.
  - `2 LCB, 3 RCB` (`sprint > cruise > regen > finesse`): `cruise=0.50, sprint=0.80, kick=0.60, stam=-0.70, regen=-0.20, finesse=-1.00`.
  - `5 LCM, 7 RCM` (`regen > cruise > finesse > sprint`): `cruise=0.45, sprint=-0.45, kick=0.60, stam=-1.00, regen=0.50, finesse=-0.10`.
  - `6 CDM` (`cruise > regen > finesse > sprint`): `cruise=0.80, sprint=-0.50, kick=0.50, stam=-0.90, regen=0.30, finesse=-0.20`.
  - `8 LW, 10 RW` (`sprint > regen > finesse > cruise`): `cruise=0.00, sprint=0.45, kick=0.40, stam=-1.00, regen=0.10, finesse=0.05`.
  - `9 ST` (`regen > finesse > sprint > cruise`): upgraded in Mid-Season (`kick 0.70 -> 0.85, cruise 0.00 -> -0.15`, `6.87` impulse).
- **What Excelled:**
  - *Cue-Gated Stamina Economy:* Combining `regen > 0` on `LB/RB/LCM/RCM/CDM/LW/ST/RW` with `HoldPositionSkill(deadband=16.0)` active rest and strict pressing triggers (`300`-tick post-turnover counter-press, back-pass `b.vx > 0.45`, heavy touch, touchline trap `|y| > 395`, `stall_press`) kept squad stamina healthy (`0.60–0.86` avg) across `32,400` ticks while suffocating buildup teams (`5–0` vs Tiki-Taka `team_02`, `5–1` vs Low-Block `team_03`).
  - *Vertical Transitions vs High Lines:* Compact vertical spacing (`def_x = bx - 245..255`) let `ST` (`9`) and `LCM/RCM` (`5, 7`) immediately attack Zone 14 (`x = 950..1070`) on turnovers.
- **Structural Ceiling vs Elite Wing-Play (`team_06`) & Total Football (`team_04`):**
  - Honoring Gegenpressing attribute priorities (`cruise <= 0.0` on `LW/ST/RW`, `sprint < 0` on `LCM/RCM/CDM`) traded raw cruising pace on wingers (`2.40` vs `3.00` max-cruise opponents) and sprint recovery on central midfielders (`-0.45..-0.50`). Against `team_06`'s wide touchline switches and `team_04`'s `3-4-3` midfield rotations (`5-1` in both DE Finals), our midfielders struggled to recover laterally once the first 5-second press wave was bypassed.

---

## 3. SDK `v1.0.0` & 11v11 Skills (`sdk/haxball_skills.py`) Feedback

### What Worked Best
- **`TeamAgent` + `TeamSkillRunner` + Persistent Skill Pools:** Auto-clearing on `GoalScored` / `Kickoff` / `SetPiece` via `sync_phase` while updating pooled `HoldPositionSkill`, `OffsideSafeRunSkill`, `BarrierHoldSkill`, `ShotLineJockeySkill`, and `InterceptBallSkill` instances in-place kept Pre-DE batch-10 latency at **`p50 = 1.36 ms`** (`0` faults in MD4, UB Final, LB Final).
- **Engine Offside & Outdoor Shot Primitives:** `p.is_offside_flagged`, `state.offside_line_x()`, `state.last_touch_team`, and `BallPredictor.predict_outdoor_shot(..., exclude_slot=opp_gk_slot)` completely eliminated client-side touch/offside reverse-engineering (`0` offside chaos) and drove our Zone-14 curlers.
- **Set-Piece Skills (`ThrowInSkill`, `CornerKickSkill`, `BarrierHoldSkill`):** Zero self-OOB corner/throw-in loops and zero `165u` barrier-wall pins across the entire tournament.

### Bugs / Edge Cases & v10 Roadmap
1. **Critical Bug — `setPieceKickerSlot` Global vs Team-Local Indexing on Blue Goal Kicks:** In `crates/haxball-core/src/state.rs` (`L1047-1048`), `enter_set_piece` sets `set_piece_kicker_slot = Some(if team == Red { 0 } else { self.team_size })` (i.e., global index `11` for Blue GK). `CanonicalState.update_from_raw` (`sdk/haxball_sdk.py:769-770`) passes `int(raw_ks)` straight through without subtracting `team_size` when `is_blue` is True! Consequently, `GoalKickSkill.step` (`sdk/haxball_skills.py:753`: `slot != state.set_piece_kicker_slot`) evaluates `0 != 11` and exits `SkillStatus.DONE` immediately on tick 1 whenever playing Blue. **Fix for v10:** Normalize `set_piece_kicker_slot` in `CanonicalState.update_from_raw` (`raw_ks % team_size` or `raw_ks - team_size` when `is_blue` and `raw_ks >= team_size`).
2. **`ShotLineJockeySkill` Pressing vs Containment:** At `offset=36..48`, a defender never enters `< 29u` kick range against a stationary/slow holder. Adding an optional `close_if_static` or `tackle_dist` trigger would make `ShotLineJockeySkill` usable in high presses as well as deep-box containment.
3. **Open-Play Ball-Carry Skill (`DribbleToPointSkill`):** `safe_set_piece_approach` detours tangentially around static balls (`avoid_radius=29`), which slows down open-play dribbling when already behind a moving ball. A dedicated open-play `DribbleTowardSkill` (direct pursuit when `dot >= 0.25`, tangential orbit only when `dot < 0.25`) + a `CutbackCrossSkill` would benefit v10 coaches.
4. **`OffsideSafeRunSkill` Behind-Ball Clarity & Return Mode:** Returning `DONE` upon reaching `arrive_radius` clears the skill from `TeamSkillRunner`, requiring callers to re-assign `HoldPositionSkill` on the next tick. A `hold_on_arrive: bool = True` option would simplify runner state management.

---

## 4. Key Lessons for Future Coaches
1. **Never Let Defensive Jockeys Hover Outside Kick Range in Midfield:** Separate deep-box containment (`offset ~28u`) from high-press tackling (`InterceptBallSkill` / `< 29u` entry), or passive opponents will hold the ball indefinitely.
2. **Never Collapse `in_possession` Attacking Anchors on Contested Box Carries:** When a winger drives to the byline under pressure, keep `ST` and opposite-side runners pinned in the box (`x = 950..1085`) so wide breakthroughs always have central cutback targets.
3. **Replay Forensics Beats Blind Tuning:** Decoding stat-scrubbed `HXB3` keyframes after MD1–MD3 pinpointed every single bottleneck (`531..576` retreating forwards, `36u` jockey hover, `-1106` GK sweep threshold) within zero simulation budget.
