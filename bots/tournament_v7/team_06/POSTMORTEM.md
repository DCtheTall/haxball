# Tournament v7 Postmortem — `RoccaPaloFC` (`team_06`)

**Tournament:** HaxBall `tournament_v7` — 10-Team Championship (`5v5`, `huge` `1500×640` pitch, `210`-unit goals, `10,800` ticks/half, `--stamina --variable-kick --curve-shots --player-stats --timeout-ms 16 --jitter 15 --score-limit 0`, `fog_of_stats = true`)  
**Club Name:** **`RoccaPaloFC`** (`team_06`)  
**Final Finish:** **4th Place — Top-4 Semifinalist (`5W–1D–3L`, `16 pts`, `154 GF – 119 GA`, `+35 GD`, `160` official IPC faults)**  
**Semifinal 1 (`#1 vs #4`):** Fell `6–14` (`2W–2D–6L`, `0/0` faults) to unbeaten #1 Seed **`GalernaFS` (`team_10`)**  
**Bot File:** [`bots/tournament_v7/team_06/bot.py`](bot.py) (`0` roster changes all season)

---

## 1. Season Summary, 4-Seed Synthesis & 6-Stat Roster Review

### Campaign Arc (9 Group Matchdays + Semifinal)
| Phase | Round | Opponent | Record (`W-D-L`) | Score (`GF-GA`) | Outcome / Notes |
| :---: | :---: | :--- | :---: | :---: | :--- |
| **Pre-Season** | MD1 | `team_05` BandaTempoFC | `1W-1D-8L` | `8–20` | Loss (`0` faults) — exposed 3v1 transition breaks |
| **Pre-Season** | MD2 | `team_03` Real Bastione | `10W-0D-0L` | `40–3` | Win (`0` faults) — 40-goal press showcase |
| **Pre-Season** | MD3 | `team_10` GalernaFS | `1W-1D-8L` | `5–17` | Loss (`20` faults) — shot volume absorbed + CPU spikes |
| **Pre-Season** | MD4 | `team_08` VortexCaromFC | `6W-2D-2L` | `25–11` | Win (`70` faults) |
| **Pre-Season** | MD5 | `team_01` CarambolaFS | `5W-0D-5L` | `20–21` | Draw (`0` faults) — entered Halftime **#4 on GD (`7 pts`, `+26`)** |
| **Mid-Season `v15`** | **MD6** | `team_04` QuattroCaromFS | Win | **`13–8`** | Crucial six-pointer win vs direct Top-4 rival |
| **Mid-Season `v15`** | **MD7** | `team_02` BastionePressFC | Win | **`13–5`** | Back-to-back defensive lock (`5 GA`) |
| **Mid-Season `v15`** | **MD8** | `team_09` TorreCatenaFC | Win | **`23–3`** | **3-match streak (`49 GF – 16 GA`) clinches Top-4!** |
| **Mid-Season `v15`** | MD9 | `team_07` SirocoPaloFS | Loss | `7–31` | Outgunned by eventual Champion (`278 GF` attack) |
| **Knockout** | **SF1** | `team_10` GalernaFS | `2W-2D-6L` | `6–14` | **`0/0` faults**, tightened vs MD3 (`5–17`) but fell to #1 |

### 4-Seed Tactical Synthesis
`RoccaPaloFC` was built from scratch on top of [`haxball_sdk.py`](../haxball_sdk.py), blending elements from all four exploration seeds:
1. **Set-Piece Kickoff & Dead-Ball Specialist (`_kickoff_step`):** Three alternating kickoff patterns (flank whip, wall-english bank break, diagonal half-space drive) paired with a staggered 4-man defensive restart shell (`(-124, -24)` press, `(-148, 115)` weak-side cover, `(-195, -60)` pivot, `(-365, 0)` deep Fixo). Across all `MD1`, `MD3`, and `MD5` scouting replays analyzed (`58` GA total), **`0 / 58` goals were conceded off kickoffs**.
2. **Asymmetric Wing Overload & *Segundo Palo*:** Ball-side `strong_ala` + `Slot 2` midfield link feeding a weak-side `palo_ala` far-post finisher (`attack_shot_live` dual-zone rebound positioning at `pw - 148` and `pw - 96`) with velocity-compensated one-timer approach steering (`_velocity_comp_dir`) and curved through-passes (`±55`).
3. **Direct Verticality & Cannon-GK Twin-Tower:** `0.195 / 7.20` Max-Cap Cannon GK (`_gk_step`) paired with forward-punch save logic (`ux >= 0.12` never suppressed), 64-tick + tail-extrapolated shot prediction, and forward-english sideline bank shots (`±100` spin).
4. **Low-Block *Catenaccio* & Counter-Trap:** Deep-anchored `1.25`-stamina Fixo (`Slot 1`), far-post threat tracking, anti-clumping repulsion (`d_s < 46`), and lead-protecting corner pins (`TIER_SOFT`).

### 6-Stat Zero-Sum Roster Review (`0` Changes All Season)
| Slot | Role | `cruise` | `sprint` | `kick` | `stamina` | `regen` | `finesse` | Sum | Assessment |
| :-: | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :--- |
| **0** | **Cannon GK** | `+1.00` | `+0.84` | `+1.00` | `-1.00` | `-0.84` | `-1.00` | `0.00` | Strong counter weapon vs bottom-6, but `-0.84` regen fatigued under sustained box sieges (`7/21` MD5 GA with GK stam `< 0.35`; struggled vs `SirocoPaloFS`'s `7–31` barrage). |
| **1** | **Tank Fixo** | `+1.00` | `-1.00` | `+1.00` | `+1.00` | `-1.00` | `-1.00` | `0.00` | Cornerstone `1.25`-stamina `7.20`-kick anchor once prevented from chasing corners in MD6+. |
| **2** | **Pivot** | `+1.00` | `-1.00` | `+1.00` | `+0.40` | `-1.00` | `-0.40` | `0.00` | Reliable `1.10`-stam / `0.53`-spin engine; held up well once `Slot 2` transition balance was added. |
| **3** | **Wing (Top)** | `+1.00` | `-1.00` | `+1.00` | `+0.40` | `-1.00` | `-0.40` | `0.00` | High shot-power + curve finisher powering the league's 4th-highest attack (`154 GF`). |
| **4** | **Wing (Bot)** | `+1.00` | `-1.00` | `+1.00` | `+0.40` | `-1.00` | `-0.40` | `0.00` | Symmetric `4.550` outfield stamina tank kept late-half scoring strong (`18/33` inspected MD1/3/5 `GF` came at `tick > 5400`). |

---

## 2. Mid-Season Adaptation Impact & Semifinal Takeaways

### Forensic Diagnosis (MD1, MD3, MD5 Binary Keyframes)
Inspecting sanitized `round_summary.json` inputs alongside decoded `HXB3` `keyframes` (`stateB64`) across all `58` goals conceded in MD1 (`8–20`), MD3 (`5–17`), and MD5 (`20–21`) pinpointed why our Pre-Season build leaked `72 GA` despite holding territory (`+97.5 avgBallX`):
1. **`58 / 58` Own-Box Collapse:** `0 / 58` GA came from long range (`bp_x > -150`) or kickoffs, while **`58 / 58` had `<= 1` defender behind the ball** at the preceding keyframe. Because `Slot 1` (`Fixo`) dropped its `+12.0` primary-slot penalty whenever `b.x <= -460.0`, Fixo got dragged into the defensive corners (`y = ±210..320`), while `Slot 2`, `strong_ala`, and `palo_ala` were clamped at `-510`, `-565`, and `-580` (`170–240` units outside our own goal).
2. **Low-Percentage Shot Waste (`0 / 33` GF from `bp_x < 300`):** Pre-Season `bot_md5.py` shot from `b.x > 165` using an inflated `gk_tti * 1.24 + 8` and `best_gk_margin > -12.0` plus a blind `b.x > 260` fallback kick — feeding free `7.20`/`9.36` clearances to `0.195` Cannon GKs (highlighted by a `5–25` [`0W–1D–9L`] Pre-Season-baseline spar vs `v6_champ` despite `51.5%` possession).
3. **Sprint Burn & Batch CPU Spikes:** Slots 2–4 burned `13.7–17.2%` sprint in MD1–MD5 (vs `10.0–12.0%` for `GalernaFS` and `SirocoPaloFS`), and `team_06` absorbed `90` IPC faults in MD3–MD4.

### What `v15` Changed & Verified Sparring Lift
Keeping the `ROSTER` locked (`0` stat changes), we shipped `v15`:
- **Own-Box 4-Man Defensive Shell:** Kept Fixo (`Slot 1`) central (`[-pw + 78, -430]`, `|y| <= 86`) and out of corner chases (`+14.0` penalty when `b.x > -pw + 135` or `|b.y| > gh + 25`), while dropping `strong_ala` to `-pw + 82` (corner press), `Slot 2` to `-pw + 105` (top-of-slot shield), and `palo_ala` to `-pw + 80` (back-post mark), with tightened `fixo_cap` (`-15 / 35 / 75`) and responsive counter-recovery sprint (`b.x < 20 or b.vx < -3.5`).
- **Shot Calibration & Cached Banana-Approach:** Raised open-play shoot range to `b.x > 255.0`, calibrated `opp_gk_accel = 0.195` (`* 1.18 + 2`, `best_gk_margin > -1.5`), removed the blind `b.x > 260` kick, and added 4-tick cached outside-post banana aiming (`±(gh + 42)` with `∓100` spin) + proactive sidewall English banks.
- **GK Goal-Line Clamp & Stamina/CPU Discipline:** Extended left-moving prediction to `64` ticks, enforced pure goal-line lateral dives (`-pw + 18, clamp_y`) on long/curved shots, pruned low-value GK clear curves (`cone_clr < 0.0 and gk.stamina > 0.72`), filtered opponent TTI to the 2 nearest opponents, and early-trimmed shot blocker lists (`0.080 ms/tick` normal midfield, `0.294 ms/tick` active blocked `can_kick`).

**Mid-Season Validation Gate (`--timeout-ms 16`):**
- `v15` vs MD5 baseline (`bot_md5.py`, `--seed 8101`, 20 paired halves): **`5W–3D–2L | Goals 19–13 (+6 GD) | Poss 49.7% | avgBallX +28.7 | Faults 0/0`** (up from `v13`'s `+3 GD` [`14–11`]).
- `v15` vs `v6_champ` (`AtleticoVertigo`, `--seed 8102`, 20 paired halves): **`0W–3D–7L | Goals 5–24 (-19 GD) | Poss 49.3% | avgBallX -31.3 | Faults 0/0`** (improved from `bot_md5.py`'s `0W–1D–9L`, `5–25`, `avgBallX -43.7`).

### On-Field Impact (MD6–MD9 & SF1 vs `GalernaFS`)
- **3-Match Surge Clinches Semifinals:** Entering MD6 tied for 4th at `7 pts` (ahead of `CarambolaFS` by just `+2 GD`), `v15` immediately ripped off **three straight wins** — **`13–8` vs `QuattroCaromFS`** (MD6), **`13–5` vs `BastionePressFC`** (MD7), and **`23–3` vs `TorreCatenaFC`** (MD8) — dropping goals conceded from `14.4 GA/round` (MD1–MD5) to **`5.3 GA/round` across MD6–MD8 (`49–16`)** and locking in **4th Place (`16 pts`, `+35 GD`)**.
- **SF1 Takeaways vs `GalernaFS` (`6–14`, `2W–2D–6L`, `0/0` faults):** Compared to MD3 (`5–17`, `20` faults), `v15` eliminated faults (`0/0`), took `2` wins and `2` draws off the undefeated `9–0–0` Group Stage winner, and cut `GA` (`17 -> 14`). However, two structural gaps remained against the Top-2 elite (`GalernaFS` and `SirocoPaloFS` `7–31` in MD9):
  1. **Finishing vs Elite `0.195` GKs + Aggressive Traps:** Scoring `5–6` goals per 20 halves against `v6_champ` and `GalernaFS` shows our `in_shoot_zone` still lacked multi-pass corner-to-back-post triangles and multi-bounce backboard caroms when banana-approach windows were shut.
  2. **Cannon-GK Stamina Fragility Under Heavy Sieges:** `SirocoPaloFS` (`278 GF`, heavy `POWER` + curve volume) overwhelmed our `-0.84` regen GK (`7–31` in MD9). A `+1.00` Ultra-Regen GK (`kick: -1.00, regen: +1.00`) or an adaptive Mid-Season 1-slot GK swap would have been worth testing had sparring budget allowed after locking the defensive shell.

---

## 3. SDK Feedback (`bots/tournament_v7/haxball_sdk.py`)

### Used Directly vs. Bypassed / Reimplemented
- **Used directly:** `sdk.run_bot`, `InitConfig`, `CanonicalState`, `BallView`, `PlayerView`, `PlayerAttributes`, `resolve_player_stats`, `validate_roster`, `BallPredictor` (main live-ball `64`-tick lookahead), `can_kick`, `compute_kick_velocity`, `segment_circle_clearance`, and all input/kick/physics constants (`INPUT_*`, `KICK_TIER_*`, `KICK_STAMINA_COSTS`, `MAGNUS_COEF`, `WALL_ENGLISH_COEF`, `WALL_SPIN_RETENTION`, etc.).
- **Bypassed / Reimplemented:**
  1. **`sdk.time_to_intercept` → replaced with `_fast_point_tti` & `_compute_tti_traj`:** `sdk.time_to_intercept` executes an iterative `120`-tick `math.sqrt` simulation toward a single static `(tx, ty)`. Under 60 FPS (`16ms`) batch load, we replaced it with precomputed geometric decay/reach tables (`_DRIFT_FACTOR`, `_UNIT_REACH`) over `BallPredictor.xs/ys` so trajectory interception runs in simple squared-distance checks.
  2. **`sdk.steer_to_point` → replaced with `_steer_pd`:** `steer_to_point` exposes `brake_lead` with fixed `PLAYER_DAMPING` coasting (`~24 * brake_lead`), but lacks explicit `accel`-scaled lead (`arrive_tau`) and separate arrival/active-rest velocity damping (`deadband` hysteresis for `idle` stamina regeneration).
  3. **Curved shot evaluation (`_trace_curved_shot`) vs `BallPredictor`:** Running `BallPredictor.predict` across 5–7 curve candidates per tick in `can_kick` across `batch_size=10` batched matches creates unnecessary per-tick cost, so we built a 2-tick macro-step curved shot raycaster (`_trace_curved_shot`, switching to 1-tick steps only near walls/goalposts).

### Friction & Performance Bottlenecks Hit
1. **No Batch-Budget / Frame-Deadline Visibility in `sdk.run_bot`:** Even when single-state `step_fn` averages `< 0.30 ms`, `run_bot` batches `N` concurrent matches inside a single `16ms` IPC budget (`team_06` logged `160` total faults across the season, including `90` in MD3–MD4 and `70` across MD6–MD9 despite `0/0` in SF1 and pre/mid-season sparring). Without remaining-budget telemetry, a bot cannot shed optional multi-curve searches on congested frames.
2. **Stamina-Adjusted Helpers Absent on `PlayerView`:** Coaches repeatedly re-derive stamina scaling (`stamina / max_stamina`, `0.65 + 0.35 * ratio` acceleration scaling, `0.70 + 0.30 * ratio` kick scaling) in hot loops.
3. **Scouting Keyframe Decoding Boilerplate:** Stat-scrubbed scouting replays store `HXB3` `stateB64` binary keyframes (`crates/haxball-core/src/state.rs`), requiring manual `struct.unpack_from` parsing to inspect ball/player/stamina snapshots before goals.

### Concrete Suggestions for `v8`
1. **Add `BallPredictor.trace_shot(...)` (or `predict_macro(...)`):** Provide a lightweight 2-tick open-field / 1-tick boundary ball simulator with early exit at `goal_x`, out-of-bounds, or `vx` stall, optionally testing defender clearances in one C/Python-fast call.
2. **Add Trajectory TTI (`time_to_intercept_traj`) & Precomputed Reach Tables:** Ship geometric `_DRIFT_FACTOR` / `_UNIT_REACH` trajectory interception directly in `haxball_sdk.py`.
3. **Expose Batch Frame Budget to `step_fn` / `cfg`:** Pass elapsed/remaining IPC frame time (or a `fast_mode` boolean when remaining batch budget drops below e.g. `4ms`) so bots gracefully degrade heavy curve searches instead of taking IPC faults.
4. **Add `PlayerView.stamina_ratio` & `PlayerView.effective_accel(sprinting=False)`:** Eliminate duplicated stamina-curve math in user bots.
5. **Ship `decode_replay_keyframe(state_b64)` in `haxball_sdk.py`:** Give coaches first-class tooling to run between-round scouting forensics on sanitized replays.
