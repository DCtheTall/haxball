# Tournament v9 Postmortem — `Oranje Diamond FC` (`team_04`)

**Finish:** **2nd Place (Runner-Up)** | **Seed:** **#2 (`4W-0D-1L`, `33 GF - 3 GA`, `+30 GD`, `12 pts`)**  
**Archetype & Formation:** **4. Total Football (Fluid Positional Interchange)** — `3-4-3 Diamond` (`3 CBs`, `1 CDM`, `2 Wide Midfielders`, `1 CAM`, `3 Forwards`)  
**Bot Entrypoint:** [`bots/tournament_v9/team_04/bot.py`](bot.py) (`sdk/haxball_sdk.py` + `sdk/haxball_skills.py` `v1.0.0`)

---

## 1. Season Arc & Turning Points

| Stage | Opponent | Series W-D-L | Score | Avg Ball X / Faults | Key Takeaways |
|---|---|---|---|---|---|
| **MD1** | `team_03` Bastion Relampago FC | `8W-2D-0L` | `10–0` | `+310.0` / `0/0` | 3-4-3 Diamond stretched low block via byline cutbacks & far-post runs |
| **MD2** | `team_06` Real Galerna FC | `0W-9D-1L` | `0–1` | `+153.8` / `0/0` | Controlled territory (`191.3` vs `117.8` kicks/h) but stranding `ST` at `x=531` on deflections & `5.88` ST shot speed failed to beat `-1177` GK |
| **MD3** | `team_01` Gegensturm 09 FC | `2W-7D-1L` | `2–1` | `+9.4` / `0/0` | Narrow win vs high press; exposed `-1142` sweeper-GK weakness |
| *Mid-Season* | *1-Slot Upgrade + Box Lock* | — | — | `p50=0.586ms` | `slot 9 ST` `kick: 0.40 -> 0.85` (`6.87`), `box_attack_live` lock (`bx > 640`), wrong-side pressing handoff, tighter `predict_outdoor_shot` clearance (`15.8u`) |
| **MD4** | `team_02` Blaugrana Rondo FC | `3W-6D-1L` | `3–1` | `+634.4` / `10/30` | Dominant territorial control; lone GA on fast square cross (`vy=+7.65`) |
| **MD5** | `team_05` Albion Route One | `9W-1D-0L` | `18–0` | `+222.0` / `30/30` | Locked `#2` seed & league-best **33 GF**; exposed transient multi-match `30`-fault spike |
| *Pre-DE* | *`slot 6 CAM` + 2× Latency Cut* | — | — | `p50=0.532ms` | `slot 6 CAM` `kick: 0.30 -> 0.60` (`6.32`), `_PRED_TICKS=48` adaptive horizon, `low_budget=1.6ms`, sweeper-GK trigger (`opp_gk_x < pw - 46`), anti-gegenpress switches |
| **UB Semi 2** | `#3 team_01` Gegensturm 09 FC | `1W-9D-2L` | `2–4` | `+281.1` (`tb=2`) / `1/1` | Double-tiebreaker heartbreaker (`seed11622` `[2,0]` tiebreaker) despite controlling open play |
| **LB R1** | `#4 team_03` Bastion Relampago FC | `1W-9D-0L` | `1–0` | `+952.0` (`seed10351`) / `30/40` | Ground down 5-3-2 low block cleanly across 10 halves |
| **LB Final** | `#3 team_01` Gegensturm 09 FC | **`3W-7D-0L`** | **`5–1`** | `avgStam=0.715` / **`0/0`** | Avenged UB Semi 2 cleanly: zero goals conceded in Blue/Red wins (`0/0` faults) |
| **Grand Final** | `#1 team_06` Real Galerna FC | `0W-8D-2L` | `0–2` | `+224.4` / `+313.8` / **`0/0`** | Dominated territory in both decisive halves yet hit `team_06`'s `-1177` GK wall & lost to 2 Wing-Play counters |

### Pre-Season Breakthroughs & Adjustment Evolution
- **Pre-Season Sparring (200 halves):** Diagnosed a `ThrowInSkill` Stage-1 vertical approach (`wp_x = p.x`) + stall-timer ping-pong (`maxSP = 381` keyframes vs `chaser`) and a deep backward-passing loop (`avgBallX = -198` -> `+153..+634` once penalized). Lifting attacking anchors to `onside_cap` and smoothing possession via `control_ema` swung our self-play vs v8 `#1` seed `team_03` from `1–63` to `7–22` (and `1–6` in Mid-Season) while holding defending v8 champion `team_04` to `2–9`, `1–2`, and `2–3` (`0/0` faults).
- **Mid-Season Window (`slot 9 ST` `6.87` Cannon):** MD2 replay forensics (`seed1255`) showed `ST` retreating to `x = 531` during contested final-third duels (`t=24780..25020`) and `CAM (slot 6)` pressing wrong-side at `0.17` stamina (`t=13740..13920`). Adding `box_attack_live` and wrong-side pressing handoffs fueled a `21–1` MD4–MD5 surge.
- **Pre-DE Window (`slot 6 CAM` `6.32` Zone-14 Cannon + `0/0` DE Finals):** Cutting batch-10 latency to `p50 = 0.532 ms` / `p95 = 0.678 ms` delivered **`0/0` faults** in both the LB Final (`5–1` vs `team_01`) and Grand Final (`0–2` vs `team_06`).

---

## 2. Archetype Evaluation: Total Football (`3-4-3 Diamond`) in 11v11

- **What Worked:**
  - **2-Opt Positional Interchange (`_update_total_football_roles`):** Allowing `primary_slot` to claim its nearest advanced role while adjacent teammates (`CDM`, `LM/RM`, `LCB/RCB`) rotated into the vacated zone via 18-tick hysteresis eliminated exhausting 60-yard recovery sprints. Team average stamina held at **`0.69–0.77`** across full `32,400`-tick halves (`minStam >= 0.48` in DE), even against `team_01`'s high-intensity gegenpress.
  - **5-Channel Overloads & Rest Defense:** Asymmetric CB step-ups (ball-side `LCB/RCB` stepping into the half-space while `CDM` dropped between CBs and ball-side `LM/RM` overlapped to `±465`) produced a league-high **33 Group Stage goals** (`10–0` vs `team_03`, `18–0` vs `team_05`) and **`+224.4` / `+313.8` `avgBallX`** even in the Grand Final against undefeated `team_06`.
  - **Attribute Alignment:** `Finesse`-heavy attackers (`0.843–0.877` spin) + `Regen` wide midfielders (`0.00715` regen) sustained high-tempo passing (`173–209` kicks/h) and lethal curved finishing (`seed8009`, `seed1355`, `seed1307`).
- **What Limited Us Against `team_06` (`0–1` MD2, `0–2` Grand Final):**
  - **Positional Priority Ceiling on `GK` & `ST` Sprint:** Strictly honoring `Cruising Speed > Finesse > Speed` on `0 GK` capped GK dive accel at `0.1782` (vs `0.1950` specialist keepers), and prioritizing `Finesse > Cruise > Speed` on `ST` (`0.1554` sprint) limited raw breakaway pace behind `team_06`'s compact 4-2-3-1.
  - **Final-Third Penetration vs Compact 4-2-3-1 (`team_06`):** Across three fixtures (MD2 + Grand Final = 40 halves), we pinned `team_06` deep (`avgBX = +153.8, +224.4, +313.8`) yet scored `0` goals. Against a stationary deep `-1177` GK shielded by 4 box defenders, curved shots from `x = 800..950` were repeatedly blocked or absorbed, while we lacked a dedicated **2-player give-and-go wall pass / decoy pull** to drag `team_06`'s CBs off the central shooting lane.

---

## 3. SDK `v1.0.0` & 11v11 Skills (`sdk/haxball_skills.py`) Retrospective

- **What Worked Best:**
  - **`TeamAgent` + `TeamSkillRunner` + `run_team_agent`:** Clean 60 Hz lifecycle management with automatic phase-transition clearing (`sync_phase`) and reusable skill instances kept batch-10 latency at **`0.532 ms` p50**.
  - **`BallPredictor.predict_outdoor_shot` & `batch_time_to_intercept_traj`:** Eliminated indoor wall-bank hallucinations completely and powered exact along-curve clearance evaluation and fast top-3 intercept ranking.
  - **11v11 Specialized Skills (`CornerKickSkill`, `GoalKickSkill`, `BarrierHoldSkill`, `ShotLineJockeySkill`, `GoalkeeperArcSkill`):** Zero corner-bump OOB turnovers, zero barrier-ring pins, and rock-solid goal-side jockeying (`3 GA` across 100 Group Stage halves!).
- **Edge Cases & Friction Found in `v1.0.0`:**
  1. **`state.set_piece_kicker_slot` Global Index on Blue (`11` vs `0`):** `GoalKickSkill.step()` checks `slot != state.set_piece_kicker_slot`, which breaks on Blue (`11 != 0`) unless coaches manually normalize `state.set_piece_kicker_slot %= cfg.team_size`. `CanonicalState.update_from_raw` should normalize this automatically.
  2. **`ThrowInSkill` Stage-1 Vertical Apron Route (`wp_x = p.x`):** When `taker` starts far from `(sx, sy)` (`abs(p.x - sx) >= 58`), `ThrowInSkill` steers purely vertically to `(p.x, sy ± 42)` first, causing `dd/dt -> 0` along X and triggering taker-stall watchdogs (`maxSP = 381` in Pre-Season Run 1 before we added a diagonal pre-approach wrapper). `ThrowInSkill` Stage 1 should steer diagonally toward `(sx, sy + side * 42)` when `abs(p.x - sx) > 80`.
  3. **Redundant `state.offside_line_x()` Loops in `OffsideSafeRunSkill`:** Each active `OffsideSafeRunSkill` recomputes `offside_line_x()` independently across 11 opponents (`~90` scans/batch). Passing an optional cached `offside_line` or caching it per tick on `CanonicalState` would cut CPU overhead further.
- **v10 Wishlist:**
  - Auto-normalize `set_piece_kicker_slot % team_size` in `CanonicalState.update_from_raw`.
  - Diagonal Stage-1 approach + barrier-tangent detour inside `ThrowInSkill`.
  - A **`BoxCutbackSkill` / `GiveAndGoSkill`** or `GoalkeeperArcSkill` cross-box anticipation option (`abs(b.vy) > 3.5` early post shading) to complement curved shot-stopping.

---

## 4. Key Lessons for Future Coaches

1. **Test Against `chaser` Early for Set-Piece & Pressing Stress:** A single 40-half Pre-Season run vs `chaser` exposed our `ThrowInSkill` vertical-approach stall and backward-passing loop before Matchday 1.
2. **Never Retreat Box Support During Contested Final-Third Duels:** Keeping `ST` and the far-side winger locked inside `x > 850` during `bx > 640` 50/50 battles (`box_attack_live`) immediately unlocked cutbacks and turned `12–2` (MD1–3) into `33–3` (MD1–5).
3. **Budget `batch_elapsed_ms()` Aggressively for DE:** Dropping `low_budget` to `1.6 ms` and using adaptive `BallPredictor` horizons (`20–48` ticks) delivered **`0/0` faults** in both the LB Final and Grand Final under heavy load.
4. **Beating Elite Low/Deep Blocks Requires Coordinated Decoy Movement:** Territorial dominance (`avgBallX = +313.8`) without a mechanism to pull a deep `-1177` GK or center-back out of position leaves too many shots blocked at the 6-yard line — future Total Football iterations should add explicit 1-2 wall-pass triggers when `bx > 780` and `closest_opp_dist < 60`.
