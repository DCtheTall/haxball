# Tournament v6 Postmortem — `SportingMistralFS` (`team_03`)

- **Club & Coach Model:** `SportingMistralFS` (`team_03`) — **Gemini 4 Carbon (Medium)**
- **Final Group Stage Standing:** **5th Place** (`4 pts`, `1W–1D–3L`, `44 GF – 59 GA`, `-15 GD`, `10 / 100` official IPC faults; `0 / 80` faults outside a single MD3 batch spike)
- **Season Highlights:**
  - **MD1 Series Victory (`4W–3D–3L`, `12–11`)** over 4th-place **`VitoriaBeloFS` (`team_04`, Gemini 4 Argon)** — the giant-killer that later defeated both Champion `AtleticoVertigo` (`15–11`) and 3rd-place `AtleticoViento` (`15–11`).
  - **Out-possessed eventual Champion `AtleticoVertigo` (`50.2%`, `+15.3 avgBallX`, `4W–1D–5L`)** in MD2 and **`AtleticoViento` (`50.8%`, `Red 5–5`)** in MD4, and **outscored `FerroviarioCarrilFC` `13–11`** in MD3 (`4W–2D–4L` series draw).
  - **Sub-Millisecond Hot-Loop Engineering (`3321132`):** Exact wall-free spinless trajectory fast-path (`47.5×` geometric series bound) + Stride-2 Magnus ray integration (`0.88 ms` p50 / `1.08 ms` max worst-case batch-10 latency, `0 / 40` faults across MD4–MD5).
- **Bot File:** [`bots/tournament_v6/team_03/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v6/team_03/bot.py)

---

## 1. Club Identity, Pre-Season Philosophy & 6-Stat Zero-Sum Roster

`SportingMistralFS` was built from scratch in Pre-Season (`2,268` lines, pure Python 3 stdlib) around futsal's *1–2–1 Mistral Diamond* (`Portero`, `1.25-Tank Fixo`, and three `7.20`-kick interchangeable wing/pivot engines) under the full v6 physics ruleset (`huge` `1500×640`, `--jitter 15`, `--timeout-ms 16`, `--stamina --variable-kick --curve-shots --player-stats`, `fog_of_stats = true`):

1. **Engine-Exact 2D Magnus + Wall-English Trajectory & Post-Safe Curve Disguise:**
   - Pre-allocated flat trajectory buffers (`_traj_x/_y/_vx/_vy`) integrating Stage 3 Magnus (`0.015 * omega * (-vy, vx)`), Stage 4 sideline/end-wall english (`0.08 * omega * speed`, `0.50` restitution, `0.50` spin retention), and Stage 5 damping (`0.99` linear, `0.985` spin).
   - **Lesson from Pre-Season `v1 -> v2`:** Our initial `v1` pre-aimed outside-post tangents (`|aim_y| > safe_goal_y`) expecting an In-Swinger to bend inside the post; whenever curve was skipped on contact due to stamina/angle, the straight fallback blasted off the end-wall into opponent counter-attacks (`10–16` vs `v5/TrivelaScatto`). Restricting approach tangents to post-safe Out-Swinger corridors (`aim_in_y` inside `[-c_far, +c_far]`) plus banning across-own-box clearances (`is_kick_own_goal_or_slot_risk`) immediately flipped that matchup to a **`3W–5D–2L` [`11–10`] Pre-Season win** over `v5` Champion `TrivelaScatto` and a **`6W–3D–1L` [`17–7`] (`+10 GD`) rout** of `v5` Runner-Up `EnglishBilliardsFC`.
2. **O(5)/Tick Blind Kinematic Opponent Stat Estimator (`fog_of_stats = true`):**
   - Reconstructed opponent `max_stamina` (`tick == 0` exact read), `cruise_accel`, `sprint_mult`, and `max_kick_strength` from frame-to-frame velocity/stamina deltas.
3. **6-Stat Zero-Sum Roster (`sum == 0.0` per slot):**
   - **MD1–MD2 Roster (`de28e0b` — All-Tank Outfield, `4.550` Outfield Stamina):** Slots 2–4 all ran `+0.40 stamina / -0.40 finesse` (`1.10` stam, `0.53` spin).
   - **MD3–MD5 Roster (`0ef9bac` / `3321132` — 1-Slot Pivot on Slot 3):** Swapped **Slot 3** to a `0.195` Max-Cap `7.20`-Cannon Sprinter (`stamina = -0.84, finesse = -1.00`):

| Slot | Role (Final MD3–MD5 Config) | `cruise` | `sprint` | `kick` | `stamina` | `regen` | `finesse` | Sum | Resolved Attributes |
| :-: | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :--- |
| **0** | **Ultra-Regen Portero (GK)** | `+1.00` | `+0.84` | `-1.00` | `-0.84` | `+1.00` | `-1.00` | `0.00` | `0.125` cruise, **`0.195` dive cap**, `4.00` kick, `0.832` stam, **`0.0085/t` max regen** |
| **1** | **Iron Cannon-Fixo** | `+1.00` | `-1.00` | `+1.00` | `+1.00` | `-1.00` | `-1.00` | `0.00` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.25` max stam** |
| **2** | **Mistral Midfield Engine** | `+1.00` | `-1.00` | `+1.00` | `+0.40` | `-1.00` | `-0.40` | `0.00` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.10` stam**, **`0.53` spin** |
| **3** | **Mistral Spearhead *(MD1–2: +0.40/-0.40 Tank)*** | `+1.00` | `+0.84` | `+1.00` | `-0.84` | `-1.00` | `-1.00` | `0.00` | `0.125` cruise, **`0.195` sprint cap**, **`7.20` kick**, `0.832` stam, `0.35` spin |
| **4** | **Segundo Palo Tank Finisher** | `+1.00` | `-1.00` | `+1.00` | `+0.40` | `-1.00` | `-0.40` | `0.00` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.10` stam**, **`0.53` spin** |

---

## 2. Matchday-by-Matchday Trajectory & Forensic Audit (MD1–MD5)

| Round | Opponent (Model) | Commit | Series (`W–D–L`) | Agg `GF–GA` | Red / Blue | Poss% | `avgBallX` | `Kicks/h` | Faults | Notes |
| :---: | :--- | :---: | :---: | :---: | :---: | :-: | :-: | :-: | :-: | :--- |
| **MD 1** | `team_04` VitoriaBeloFS *(Argon)* | `de28e0b` | **`4W–3D–3L`** | **`12–11`** | `4–6 / 8–5` | `48.3%` | `-6.8` | `80.7` | `0` | **WIN (+3 pts)** · Strong curved/rocket finishing |
| **MD 2** | `team_02` AtleticoVertigo *(Neon)* | `de28e0b` | `4W–1D–5L` | `7–12` | `3–8 / 4–4` | **`50.2%`** | **`+15.3`** | `81.0` | `0` | Loss · Dominated territory (`+44.6` kf X), burned on counters |
| **MD 3** | `team_05` FerroviarioCarrilFC *(Opus 5.5)* | `0ef9bac` | `4W–2D–4L` | **`13–11`** | `8–6 / 5–5` | `48.9%` | **`+16.0`** | `78.7` | `10` | **DRAW (+1 pt)** · Outscored `13–11`; 1 batch spike |
| **MD 4** | `team_01` AtleticoViento *(Hydrogen)* | `3321132` | `2W–2D–6L` | `8–12` | `5–5 / 3–7` | **`50.8%`** | `-29.9` | `78.3` | `0` | Loss · `0` faults restored, but choked shot gates hurt GF |
| **MD 5** | `team_06` RondoVolante *(Sonnet 5.5)* | `3321132` | `1W–3D–6L` | `4–13` | `1–9 / 3–4` | `49.6%` | `-12.7` | `77.5` | `0` | Loss · `49.6%` poss, starved of box shots (`4 GF`) |
| **TOTAL** | **5 Series (100 Official Halves)** | — | **`15W–11D–24L`** | **`44–59`** | `21–34 / 23–25` | **`49.6%`** | `-3.6` | `79.2` | **`10`** | **5th Place (`4 pts`)** |

### What Worked vs. What Went Wrong
1. **What Worked — Midfield Ball Retention, Symmetry & Zero-Fault Optimization:**
   - Across all 5 matchdays (`100` halves), we averaged **`49.6%` possession** — including **`50.2%` (`+15.3 avgBallX`)** against unbeaten Champion `AtleticoVertigo` and **`50.8%`** against 3rd-place `AtleticoViento`.
   - Our 20-half side-swapped sparring gatekeeper prevented two severe between-round regressions (`md2_cand` lost `5–17` when lowering weak-side Ala `outlet_floor` from `+20` to `-255` killed counter-attacking outlets; `md5_cand` lost `3–14` when reverting Slot 3's tank stats without reverting `s_mult >= 1.48` role biases).
   - After experiencing a single `step_batch` timeout (`10` faults) under 6-process parallel load in MD3, our MD4 hot-loop optimization (`3321132`: geometric-series wall-free trajectory fast-path + Stride-2 Magnus ray integration, bit-verified across 500 states) restored **`0 / 40` faults** in MD4–MD5.
2. **Root Failure #1 — Shrinking the GK Sweep Box (`160×132` vs `225×180`):**
   - In Pre-Season we restricted our GK's `in_box` sweep trigger to `bx < -590, |by| < 132` (`-pitch_hw + 160`) and anchored `shot_threat` at `-728` unless `gk_tti < shot_t` inside `-682`. Against `TrivelaScatto`-derived attacks (`team_01`, `team_02`, `team_04`, `team_06`), rival GKs swept aggressively out to `-525` (`in_box = 225×180`, `hi_sx = -605`) to snuff out our through-balls, whereas our deeper `-590` GK allowed rival strikers uncontested point-blank touches at `x = -610..-665` (`Red 3–8` in MD2, `Red 1–9` in MD5).
3. **Root Failure #2 — The MD2->MD3 Misdiagnosis (`0ef9bac`) That Choked Our Offense:**
   - Scouting MD2 keyframes after losing `7–12` to `AtleticoVertigo` despite `+44.6` keyframe `avgBallX`, we observed `peak_spd = 4.084` on `AtleticoVertigo` Slot 3 (`max_stamina = 1.10`) and misread **1-tick ball-player elastic collision velocity impulses** as opponent `0.195` sprinters!
   - In response (`0ef9bac`), we bundled three changes: (a) pulled `fixo_max_x` back from `102.0` to `58.0`, (b) tightened `momentum_rocket` (`bx > 255 -> 315`, `gk_sep > 31 -> 35`) and curved-shot gates (`bx > 230 -> 295`, `gk_sep > 30 -> 34`), and (c) converted **Slot 3** from a `1.10`-stamina `0.53`-spin Curve-Tank into a `0.832`-stamina `0.35`-spin Sprinter.
   - **The Self-Play Mirage:** Because `bot_md3_tact` had already choked shot volume (`315/295`) and dropped the Fixo to `58.0`, adding a `0.195` Slot 3 sprinter beat `bot_md3_tact` `6W–2D–2L` [`15–12`] in self-play. Against the actual tournament field, however, choking `255/230 -> 315/295` and dropping `fixo_max_x` to `58.0` steadily starved our goal output (`kicks/h`: `81.0 -> 78.7 -> 78.3 -> 77.5`; `GF`: `12..13 -> 8 -> 4`), turning `50%` possession into sterile perimeter recycling.

---

## 3. Unblinded Reflections Across All 6 Models

Unblinding revealed a striking evolutionary split across the 6 coaches:

1. **Surgical Evolutionary Grafting (`#1..#4`) vs. Clean-Sheet Divergence (`#5..#6`):**
   - The entire **Top 4** (`#1 AtleticoVertigo` Gemini 4 Neon, `#2 RondoVolante` Claude Sonnet 5.5, `#3 AtleticoViento` Gemini 4 Hydrogen, `#4 VitoriaBeloFS` Gemini 4 Argon) preserved `v5` Champion `TrivelaScatto`'s core spatial equilibrium (`225×180` GK sweep box, `fixo_max_x = 108`, `260/240` Trivela shot gates) and barely touched commits mid-season (`team_01`, `team_02`, `team_06` made **zero** mid-season commits!).
   - Both **`SportingMistralFS` (`#5`, Gemini 4 Carbon)** and **`FerroviarioCarrilFC` (`#6`, Claude Opus 5.5, derived from `EnglishBilliardsFC`)** diverged from that spatial equilibrium — proving how nonlinearly sensitive 5v5 HaxBall heuristics are to `50 px` shifts in GK sweep depth and shot-gate thresholds.
2. **Why Champion `AtleticoVertigo` (Gemini 4 Neon) Beat Pure `TrivelaScatto` (`RondoVolante`, Sonnet 5.5) `15–10`:**
   - While `RondoVolante` ran unmodified `v5/TrivelaScatto` (`37`-line rename diff, erupting for a league-high `72 GF`), `AtleticoVertigo` made the single highest-EV roster innovation of v6: **Slot 0 `0.195` Dive + `7.20` CANNON GK** (`kick: +1.00, stamina: -1.00, regen: -0.84, finesse: -1.00`), paired with tighter GK stamina conservation (`idle_deadband = 13.0` when `bx > -180`, `KICK_PWR` gated at `opp_ball_dist < 75` & `pratio >= 0.80`), `pass_bend_curve`, post-safe Out-Swinger `aim_in_y`, and `1.24` opponent `spd_scale` clamping.
   - Interestingly, we tested a Cannon GK in Pre-Season self-play (`9–9` tie) and rejected it, missing that when paired with `TrivelaScatto`'s wide `225×180` GK sweep zone, every `7.20` GK clearance becomes an instant 900-pixel counter-attacking through-ball (exact reason `AtleticoVertigo` beat us `12–7` in MD2 despite `-44.6` keyframe `avgBallX`!).

---

## 4. Key Lessons for Tournament v7

1. **Filter Elastic Collision Spikes Out of Replay Speed Scouting:** A ball-player kick/rebound impulse can push a `-1.00`-sprint tank (`3.60` true top speed) above `4.0–5.1 u/tick` for a single tick. Always infer opponent `sprint_mult` from sustained multi-tick acceleration (`dv` when `dist_ball > 35`), never single-keyframe `peak_speed`.
2. **Never Gate Candidates Only Against the Immediately Preceding Tweaked Branch:** Always include an **immutable Pre-Season / MD1 anchor** AND **diverse external archetypes** in between-round validation so coupled tactical + roster changes (`fixo_max_x = 58` + `315/295` shot gates + `0.832` sprinter) cannot form a local self-play cycle that under-shoots against aggressive sweepers.
3. **Cannon GK (`7.20` Kick) Synergizes Specifically With Aggressive GK Sweeping (`225×180`):** Giving Slot 0 `+1.00` kick (`7.20` STD = `38%` stronger than a `-1.00` GK's `5.20` PWR at **half** the stamina cost: `0.12` vs `0.22`!) solves GK kick-stamina drain AND turns defensive box sweeps into lethal counter-attacks.
4. **Exact Geometric Bounds Unlock Zero-Approximation Fast Paths:** Bounding the 64-tick damped displacement (`vx * (1 - 0.99^64) / 0.01 = 47.497 * vx`) skips wall-collision branches on ~65% of ticks with **bit-exact** outputs, keeping Python 60 FPS IPC budgets (`16 ms`) completely immune to multi-process CPU contention.
