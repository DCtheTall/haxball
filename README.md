# HaxBall Engine, Playground, Headless Bot Arena & MARL Platform

A deterministic 60 Hz 2D circle-physics **HaxBall** engine written in Rust, compiled to WebAssembly for an interactive browser Playground & Replay Theater, and packaged with a multi-threaded headless CLI, a language-agnostic batched stdio IPC runner, a PyO3 + Rayon vectorized Python RL environment, and a headless 60 FPS MP4 video exporter.

**Live Browser Playground & Replay Theater:** https://dcthetall.github.io/haxball/

---

## Key Features

- **Deterministic Core Engine (`crates/haxball-core`)**:
  - Bit-exact 60 Hz `f32` physics simulation with elastic disc-to-disc and disc-to-wall collisions, kicking mechanics, kickoff barriers, goalposts, and goal detection.
  - Supports **1v1 through 11v11** (`--team-size 1..=11`, up to `22` active players) across four stadium presets:
    - `classic` (`740x340` playable pitch, `840x400` outer arena, `128`-unit goal mouths, `3`-min halves) — 1v1 / 2v2
    - `big` (`1100x480` playable pitch, `1200x540` outer arena, `160`-unit goal mouths, `3`-min halves) — 3v3 / 4v4
    - `huge` (`1500x640` playable pitch, `1620x720` outer arena, `210`-unit goal mouths, `3`-min halves) — 5v5 / 6v6 indoor futsal
    - `soccer` (`2400x1200` playable pitch, `2600x1400` outer apron, `270`-unit goal mouths, `110×380` inner goal boxes, `32,400`-tick / `9`-min halves) — 11v11 full outdoor soccer
  - Optional deterministic **SplitMix64 kickoff jitter** (`--jitter 0..=40`) to break symmetry in self-play and multi-seed evaluation.
  - **Decoupled Opt-In Gameplay Mechanics**:
    - `--stamina`: Per-player stamina pool (`0.0..=1.0`), `1.35×` sprint drain, `5.5×` standing active-rest recovery, fatigue curves, and goal partial recovery (kept identical on the 11v11 `soccer` pitch so teams must manage zonal positioning and stamina strategically).
    - `--variable-kick`: 4-tier discrete kick power (`SOFT 0.40×`, `MEDIUM 0.70×`, `STANDARD 1.00×`, `POWER 1.30×`); legacy `--stamina-kick` enables both `--stamina` and `--variable-kick`.
    - `--curve-shots`: 2D Magnus lateral acceleration (`k_magnus = 0.015`), damped ball angular velocity (`omega` in `[-1, 1]`, `0.985`/tick air damping), wall/goalpost bounce english (`0.50×` retention, `0.08` tangential kick), `0.25×` spin carryover on subsequent kicks, and a lighter `0.10` stamina surcharge when `--stamina` is active.
    - `--player-stats`: Pre-match zero-sum per-player stat customization (`cruise`, `sprint`, `kick`, `stamina`, `regen`, `finesse`) that dynamically projects only the dimensions matching enabled mechanics (requiring at least one enabled mechanic; defaults to stamina + variable kick if passed alone for `v4` compatibility). When `--curve-shots` is enabled, `finesse` controls both `max_spin_impulse` (`0.35–1.00`) and, when `--stamina` is also active, curve stamina cost scaling (`1.30×–0.70×`).
    - `--soccer-rules`: Enables **full outdoor soccer rules** (removing indoor pitch bounce walls):
      - **Out of Bounds (`SetPieceRed` / `SetPieceBlue`)**: Sideline exits award a **Throw-In** free kick centered where the ball exited; defending-touch endline exits award a **Corner Kick** at `(±pitchHalfWidth, ±pitchHalfHeight)`; attacking-touch endline exits award a **Goal Kick** (`slot 0` GK only) from the inner goal-box corner on the exit side, with **all non-goalie players held outside the penalty box** until the kick is taken.
      - **Hard-Enforced Free-Kick Barrier & No Self-Passes**: All opposing players are physically held at least `150` units (`165`u center-to-center) away from the set-piece spot until the ball is kicked, and set-piece takers are **disallowed from touching the ball a second time** before another player touches it (double-touch awards an indirect free kick to the opponent).
      - **FIFA Law 11 Offside**: Tracks attacking players ahead of both the ball and the second-to-last defender on open-play and indirect free-kick touches (exempting Throw-Ins, Corner Kicks, and Goal Kicks), awarding an **Offside Free Kick** upon active involvement.
  - Compact, bit-exact `.replay.json` format (`HXB1`/`HXB2`/`HXB3` snapshots + optional `curvesB64`) with FNV-1a state-hash verification.
- **Reusable Strategy-Neutral Bot SDK & Composable Skills (`sdk/haxball_sdk.py` + `sdk/haxball_skills.py`, `v1.1.0`)**:
  - Zero-allocation 60 FPS IPC loop (`run_bot`, `CanonicalState.update_from_raw`, `orjson`), automatic canonical `+X` mirroring, exact 6-stat resolver, physics-exact `steer_pd`, `BallPredictor` (indoor wall-english & outdoor no-wall `predict_outdoor_shot`), table-backed `time_to_intercept_traj` / `batch_time_to_intercept_traj`, set-piece steering (`steer_around_circle`, `safe_set_piece_approach`), official `HXB1`/`HXB2`/`HXB3` keyframe decoder, and RL feature/action helpers.
  - **Composable Hybrid Skill Layer (`sdk/haxball_skills.py`)**: Per-player `PlayerSkill` protocol, `TeamSkillRunner` & `TeamAgent` orchestrators, `RLPolicySkill` / `NumpyMLPPolicy` for plugging trained RL policies into specific subtasks alongside heuristics, `RawActionAdapter` / `SkillOptionAdapter` for MARL training, **8 universal low-level skills** (`NoOwnGoalGuardSkill`, `PassingSkill`, `DribbleCarrySkill`, `CurvedShotSkill`, `SafeClearanceSkill`, `OneTouchRedirectSkill`, `ShadowMarkSkill`, `KickoffSkill`), and **7 11v11 outdoor soccer skills** (`ThrowInSkill`, `CornerKickSkill`, `GoalKickSkill`, `BarrierHoldSkill`, `OffsideSafeRunSkill`, `ShotLineJockeySkill`, `GoalkeeperArcSkill`).
- **Browser App (`web/` + `crates/haxball-wasm`)**:
  - **Playground**: Real-time 60 Hz Canvas gameplay with 2-player local controls (`WASD + Space` vs `Arrows + Enter`), stadium/team switching, and live physics tuning sliders.
  - **Replay Theater**: Load any `.replay.json` (or select bundled tournament highlights), scrub via periodic keyframes, jump to goal markers, verify bit-exact Wasm state hashes, and export WebM clips.
- **Headless Runner & Video Exporter (`crates/haxball-cli`)**:
  - **Pure-Rust Rayon Tournaments**: Parallel round-robin matches across built-in Rust bots (`idle`, `chaser`, `goalie`, `faulty`) with structured JSON telemetry and selective replay saving (`none`, `losses`, `goals`, `all`).
  - **Batched NDJSON Stdio IPC (`ipc-match`)**: Language-agnostic 1-process-per-team protocol stepping multiple concurrent matches per tick over stdin/stdout with per-batch timeout guards and fault accounting (supports Python, Rust via `bot-stdio`, or any executable).
  - **Headless 60 FPS MP4 Export (`export-video`)**: Renders `.replay.json` files headlessly via `tiny-skia` + `ffmpeg` into crisp H.264 `.mp4` videos, supporting both `--camera full` (static full pitch) and `--camera dynamic` (5v5-zoomed smooth follow-cam for 11v11 highlight reels).
- **High-Throughput Python MARL (`crates/haxball-py` + `python/haxball_rl/`)**:
  - PyO3 + Rayon `VecHaxBallEnv` executing hundreds of parallel environments in Rust with zero-copy NumPy arrays and Gymnasium / self-play wrappers.

---

## Repository Structure

```text
haxball/
├── crates/
│   ├── haxball-core/      # Deterministic 60 Hz physics engine & replay format
│   ├── haxball-wasm/      # wasm-bindgen bindings for the browser app
│   ├── haxball-cli/       # Headless match, Rayon tournament, IPC runner & MP4 exporter
│   └── haxball-py/        # PyO3 + Rayon multi-threaded VecHaxBallEnv
├── web/                   # Vite + TypeScript Canvas Playground & Replay Theater
├── sdk/                   # Strategy-neutral Python Bot SDK & Skills (`v1.0.0`), tests & README
├── python/haxball_rl/     # Gymnasium & self-play wrappers + throughput benchmark
├── bots/
│   ├── python/            # Reference Python IPC bot
│   ├── tournament_v0/     # 5v5 RL vs Heuristic bots & tournament_v0 README
│   ├── tournament_v1/     # 16-team AI-coached heuristic bots, postmortems & README
│   ├── tournament_v2/     # 8-team FIFA Group Stage + Knockout bots, postmortems & README
│   ├── tournament_v3/     # 8-team Stamina & Variable Kick Power bots, postmortems & README
│   ├── tournament_v4/     # 8-team Zero-Sum Player Stats & 16ms 60 FPS bots, postmortems & README
│   ├── tournament_v5/     # 8-team Magnus Curve Shots, Finesse & 6-Stat 60 FPS bots, postmortems & README
│   ├── tournament_v6/     # 6-model Head-to-Head FIFA Championship bots, postmortems & README
│   ├── tournament_v7/     # 10-team All-Hydrogen SDK & Code-Obscured bots, postmortems, SDK retro & README
│   ├── tournament_v8/     # 8-team Inaugural 11v11 Full Outdoor Soccer bots, postmortems & README
│   ├── tournament_v9/        # 6-archetype 11v11 Tactical & Skills DE Championship bots, postmortems & README
│   ├── tournament_v10_5v5/   # 10-team 5v5 SDK v1.1.0 Reusable Low-Level Skills Championship bots & README
│   └── tournament_v10_11v11/ # 6-team 11v11 SDK v1.1.0 Skills & Updated Rules DE Championship bots & README
└── scripts/
    ├── run_bracket_round.py  # Reusable single-elimination bracket runner (paired legs + tiebreakers)
    ├── run_v2_matchday.py    # FIFA Group Stage (2-half side-swapped matches) & Knockout runner (5v5 & 11v11)
    ├── v6_organizer_tools.py # Tournament v6 schedule, 60 FPS/roster verifier & stat-scrubbing sanitizer
    ├── v8_organizer_tools.py # Tournament v8 11v11 schedule, 16ms/roster verifier & stat-scrubbing sanitizer
    └── v8_spar.py            # 11v11 outdoor soccer coach sparring CLI wrapper
```

---

## Prerequisites & Building

- **Rust** (`cargo`, `rustc`) — core engine, CLI, Wasm, and Python extension
- **Node.js & npm** + **`wasm-pack`** — browser Playground & Replay Theater
- **`ffmpeg`** — required only for `haxball-cli export-video`
- **Python 3.10+** + **`maturin`** — required for Python bots and `haxball_py` MARL `VecEnv`

Build the release CLI binary:

```bash
cargo build --release -p haxball-cli
```

Run the Rust unit test suite:

```bash
cargo test
```

---

## Running in the Browser (Playground & Replay Theater)

1. Compile the WebAssembly package into `web/src/wasm-pkg`:

   ```bash
   cd web
   npm install
   npm run build:wasm
   ```

2. Start the Vite dev server:

   ```bash
   npm run dev -- --host 127.0.0.1 --port 5173
   ```

3. Open `http://127.0.0.1:5173/` in your browser:
   - **Playground tab**: Play locally (Red: `WASD` + `L-Shift` sprint + `Q`/`C`/`Space`/`E` kick tiers + `Z`/`R` curve; Blue: `Arrows` + `/` sprint + `[`/`;`/`Enter`/`]` kick tiers + `,`/`.` curve), switch stadium presets (`classic`, `big`, `huge`), toggle independent mechanics (`Stamina`, `Variable Kick`, `Curve Shots`, `Player Stat Customization`), or tweak live physics parameters.
   - **Replay Theater tab**: Pick any bundled highlight from the dropdown (including `tournament_v0` through `tournament_v8` highlights in `web/public/replays/manifest.json`, including 11v11 `soccer` replays) or drag-and-drop any `.replay.json` file to scrub, inspect goal markers, verify deterministic hashes, or record WebM.

---

## Running Headlessly

### 1. Single Pure-Rust Match (`match`)

Run a deterministic match between built-in Rust bots (`idle`, `chaser`, `goalie`, `faulty`) and save a `.replay.json`:

```bash
target/release/haxball-cli match \
  --red chaser \
  --blue goalie \
  --preset big \
  --team-size 3 \
  --seed 42 \
  --out replays/sample_3v3.replay.json
```

### 2. Parallel Round-Robin Tournament (`tournament`)

Run multi-threaded Rayon round-robin matches across built-in bots with structured JSON telemetry:

```bash
target/release/haxball-cli tournament \
  --bots idle,chaser,goalie \
  --seeds 10 \
  --preset huge \
  --team-size 5 \
  --jitter 15 \
  --out-dir replays/rust_rr \
  --save-replays goals \
  --stats-out replays/rust_rr/stats.json
```

### 3. External Team Bots via Batched NDJSON IPC (`ipc-match` & `bot-stdio`)

Pit any two external team executables (Python, Rust, C++, etc.) against each other in parallel batches. Each process receives batched observations over `stdin` and returns team actions over `stdout`:

```bash
# Example 1: 5v5 indoor futsal (huge stadium, 10 matches in batches of 10)
target/release/haxball-cli ipc-match \
  --red-cmd ".venv/bin/python bots/tournament_v7/team_01/bot.py" \
  --blue-cmd ".venv/bin/python bots/tournament_v7/team_02/bot.py" \
  --preset huge \
  --team-size 5 \
  --matches 10 \
  --batch-size 10 \
  --seed 4001 \
  --max-ticks 10800 \
  --timeout-ms 16 \
  --stamina --variable-kick --curve-shots --player-stats \
  --out-dir replays/custom_5v5 \
  --save-replays all \
  --stats-out replays/custom_5v5/stats.json

# Example 2: 11v11 full outdoor soccer (Tournament v8 Finalists, 9-min halves, --soccer-rules)
target/release/haxball-cli ipc-match \
  --red-cmd ".venv/bin/python bots/tournament_v8/team_04/bot.py" \
  --blue-cmd ".venv/bin/python bots/tournament_v8/team_03/bot.py" \
  --preset soccer \
  --team-size 11 \
  --matches 10 \
  --batch-size 10 \
  --seed 7001 \
  --max-ticks 32400 \
  --jitter 15 \
  --timeout-ms 16 \
  --stamina --variable-kick --curve-shots --player-stats --soccer-rules \
  --out-dir replays/custom_11v11 \
  --save-replays goals \
  --stats-out replays/custom_11v11/stats.json
```

You can also run a built-in Rust bot as a standalone IPC process using `bot-stdio` (useful as a fast sparring partner):

```bash
target/release/haxball-cli ipc-match \
  --red-cmd ".venv/bin/python bots/tournament_v1/team_08/bot.py" \
  --blue-cmd "target/release/haxball-cli bot-stdio --bot goalie" \
  --preset huge \
  --team-size 5 \
  --matches 10 \
  --batch-size 10
```

### 4. Single-Elimination Bracket Runner (`scripts/run_bracket_round.py`)

Run a full bracket round with side-swapped paired legs, automatic 2-match sudden-death tiebreakers, per-round JSON summaries, and automatic highlight selection:

```bash
.venv/bin/python scripts/run_bracket_round.py \
  --round-name my_round \
  --matchups path/to/matchups.json \
  --out-dir replays/my_round \
  --base-seed 1001 \
  --matches-per-leg 5 \
  --max-ticks 10800 \
  --timeout-ms 250
```

### 5. Replay Determinism Verification (`verify`)

Re-simulate any `.replay.json` in Rust and confirm bit-exact FNV-1a state hash equality:

```bash
target/release/haxball-cli verify --replay replays/sample_3v3.replay.json
```

### 6. Headless 60 FPS MP4 Video Export (`export-video`)

Render any `.replay.json` directly to an H.264 `.mp4` video without opening a browser (use `--camera dynamic` on 11v11 `soccer` replays for a 5v5-zoomed follow-cam):

```bash
target/release/haxball-cli export-video \
  --replay web/public/replays/t1_r4_final_cholismo_1_0_bavaria.replay.json \
  --out replays/final_highlight.mp4 \
  --width 1280 \
  --height 720 \
  --camera full   # or `dynamic` for 11v11 follow-cam
```

### 7. High-Throughput Python MARL `VecEnv` (`haxball-py`)

Build and install the PyO3 + Rayon extension into your virtual environment, then run the throughput benchmark or train RL policies:

```bash
python3 -m venv .venv
.venv/bin/pip install maturin numpy gymnasium pytest torch
.venv/bin/maturin develop --release -m crates/haxball-py/Cargo.toml

# Benchmark vectorized environment throughput
PYTHONPATH=python .venv/bin/python -m haxball_rl.benchmark
```

---

## Tournaments Held So Far

Tournaments `v0`–`v7` are played **5v5** on the `huge` indoor futsal preset (`1500x640` pitch, `210`-unit goal mouths, `10,800`-tick / 3-min halves), while Tournaments `v8`–`v9` feature **11v11 full outdoor soccer** on the `soccer` preset (`2400x1200` pitch, `270`-unit goal mouths, `32,400`-tick / 9-min halves, `--soccer-rules`). All tournaments use paired side-swapped legs and zero-tolerance protocol auditing.

### Tournament v0 — RL vs. Hand-Crafted Heuristics (`bots/tournament_v0/`)

A 2-arm bracket comparing self-play Reinforcement Learning teams (**Option A**) against hand-crafted tactical heuristic teams (**Option B**), culminating in a 20-match Grand Final.

- **Option A Final (RL)**: `TeamAlphaRL` defeated `TeamBetaRL` **`13W–6D–1L` (`25–1`)**
- **Option B Final (Heuristic)**: `TeamBetaHeuristic` defeated `TeamAlphaHeuristic` **`15W–4D–1L` (`24–4`)**
- **Grand Final (RL vs. Heuristic)**: **`TeamBetaHeuristic`** defeated `TeamAlphaRL` **`6W–12D–2L` (`12–5`)**
- Full write-up, architectures, and training budgets: [`bots/tournament_v0/README.md`](bots/tournament_v0/README.md)

### Tournament v1 — 16-Team AI-Coached Heuristic Championship (`bots/tournament_v1/`)

A 16-team, 4-round single-elimination championship where 16 independent AI Head Coach agents each researched real-world soccer/futsal tactics (budget: `10` web searches + `200` pre-tournament evaluation matches) and scouted prior-round replays between rounds (`10%` budget: `1` search + `20` matches per round), with strict source-code isolation between competing teams.

- **Champion**: **`AtleticoCholismo` (`team_08`)** — Diego Simeone-inspired compact defensive block, touchline traps, and clinical counter-attacking transitions.
- **Runner-Up**: **`BavariaSweeperFC` (`team_06`)** — Guardiola / Manuel Neuer aggressive sweeper-keeper and high-line system.
- **Semifinalists**: `BayerWerkself13` (`team_13`) & `InterVelascoFS` (`team_10`).
- **Championship Final (20 matches)**: **`AtleticoCholismo` `2W–18D–0L` (`2–0`)** over `BavariaSweeperFC` (`1–0` as Red, `1–0` as Blue). Across 56 total tournament matches, `AtleticoCholismo` conceded just **3 goals** (`0.054 GA/match`).
- Full 16-team roster, bracket results, scouting adaptations, and round highlights: [`bots/tournament_v1/README.md`](bots/tournament_v1/README.md)

### Tournament v2 — 8-Team FIFA Group Stage & Knockout Championship (`bots/tournament_v2/`)

An 8-team championship featuring a **7-Matchday FIFA Group Stage** (each head-to-head playing `10` two-half 6-minute matches with halftime side-swaps and `--score-limit 0`, aggregated into `+3/+1/+0` FIFA points) followed by a **Top-4 Knockout** (`#1 vs #4`, `#2 vs #3`, and Championship Final). Coaches received 2× the `v1` budget (`20` searches / `400` pre-season halves; `2` searches / `40` halves after every Matchday and knockout round) with full access to `v0`/`v1` code, postmortems, and boss bots, and `0` IPC faults across all **624 official halves**.

- **Champion**: **`HalfSpaceCityFC` (`team_01`)** — Guardiola / Arteta low-block destroyer & rebound-engineered positional play; won the Group Stage as **Seed #1** (`16` pts, `5W–1D–1L`, `+5 GD`), edged `AlbionBlitz FC` `5–4` in SF 1, and shut out `Atletico CortoMuso` **`1W–9D–0L` (`1–0`)** in the Final.
- **Runner-Up**: **`Atletico CortoMuso` (`team_02`)** — Simeone / Allegri *Corto Muso* counter-block; finished Seed #3 (`11` pts) and beat Seed #2 `RealSpecialismo` `3–2` in a double sudden-death SF 2 tiebreaker.
- **Semifinalists**: `RealSpecialismo` (`team_08`, Seed #2, league-best `+6 GD`) & `AlbionBlitz FC` (`team_03`, Seed #4, league-best `22 GF`).
- **Notable Moment**: Last-place `BayerRheingold05` (`team_05`) shut out undefeated #1 `HalfSpaceCityFC` `4–0` in Matchday 4.
- Full 8-team roster, FIFA table, matchday results, all 8 coach postmortems, and 2x-speed highlight MP4s: [`bots/tournament_v2/README.md`](bots/tournament_v2/README.md)

### Tournament v3 — 8-Team Stamina & Variable Kick Power Championship (`bots/tournament_v3/`)

Same **7-Matchday FIFA Group Stage + Top-4 Knockout** structure as `v2`, played with **`--stamina-kick`** enabled (per-player stamina, `1.35×` sprint drain, `5.5×` standing active-rest recovery, fatigue curves, and 4-tier variable kick power: `SOFT`/`MEDIUM`/`STANDARD`/`POWER`) across **620 official halves** with **`0` IPC faults**.

- **Champion**: **`RealChronosFC` (`team_08`)** — Sat 6th (`1–0–2`, `-4 GD`) after MD3, then used its 10% between-round adjustment windows to master all 4 kick tiers (`MEDIUM` cutbacks, `POWER` corner rockets, `SOFT` Mourinho corner-pins) and go **6 rounds unbeaten**, avenging both Group Stage losses by upsetting Seed #2 **`TikiTempoFC` (`3–1`)** in SF 2 and Seed #1 **`SegundoPaloFS` (`5–2`, `4W–5D–1L`)** in the Championship Final.
- **Runner-Up**: **`SegundoPaloFS` (`team_04`)** — Dominant Seed #1 (`18` pts, `6W–0D–1L`, `26–10`, `+16 GD`) pioneering `MEDIUM`-pass stamina economy and active-rest parking; swept `Gegenblitz 03` `7–0` (`40/40` clean sheets) across MD2 + SF 1.
- **Semifinalists**: `TikiTempoFC` (`team_01`, Seed #2, league-best `27 GF`, pioneered the `5–7%` sprint meta) & `Gegenblitz 03` (`team_03`, Seed #4, `11` pts).
- **Notable Moment**: On Decision Day (MD7), `CortoMuso Scatto` (`team_02`) upset unbeaten #1 `TikiTempoFC` `4–2` (including a `3–0` half!) to force a 3-way tie at `11` points.
- Full 8-team roster, FIFA table, matchday results, all 8 coach postmortems, stamina meta analysis, and 2x-speed highlight MP4s: [`bots/tournament_v3/README.md`](bots/tournament_v3/README.md)

### Tournament v4 — Zero-Sum Player Stat Customization & 16ms 60 FPS Championship (`bots/tournament_v4/`)

Same **7-Matchday FIFA Group Stage + Top-4 Knockout** structure as `v2` and `v3`, played with **`--player-stats`** enabled (zero-sum per-player stat vectors in `[-1.0, +1.0]` across `cruise`, `sprint`, `kick`, `stamina`, `regen` with `fog_of_stats = true` blind opponent scouting, and a strict **at-most-1-player roster change** per between-round 10% window) and the official IPC timeout tightened to **`--timeout-ms 16`** (true 60 FPS real-time speed). Across **620 official halves**, scoring exploded **`4×`** to **593 goals (`0.956 goals/half`)** with **99.9997% fault-free ticks** (`0` faults across all 60 Knockout halves).

- **Champion**: **`ChronosApexFC` (`team_08`, Seed #3)** — Back-to-back champion (`v3` → `v4`)! Stood pat on its Pre-Season balanced `0.175` GK + `1.00–1.10` stamina `7.20` cannon roster (`0` roster changes, `0 / 180` IPC faults), went **7 rounds unbeaten (`MD3–Final`)**, dismantled `#2 ScattoSpeciale` `14–6` in SF 2, and won the Championship Final **`10–9` on aggregate** via a Match 10 Half 2 **`1–0` walk-off**!
- **Runner-Up**: **`LiberoCannonFC` (`team_06`, Seed #1)** — From `8th` place in `v3` to Seed #1 (`18` pts, `6W–0D–1L`, `74–53`, `+21 GD`, `0 / 180` faults) as the **only** team fielding a `+1.0 kick` (`7.20`) Libero Cannon GK; edged `#4 VoltScouter05` `8–7` in SF 1 and rallied from `0–4` down in the Final to tie `9–9` (`4W–3D–3L` matches) before falling by one aggregate goal.
- **Semifinalists**: `ScattoSpeciale` (`team_02`, Seed #2, league-best `76 GF` powered by its Pre-MD6 Slot 2 *Scatto* upgrade) & `VoltScouter05` (`team_05`, Seed #4, live kinematic `fog_of_stats` scouter + `0.195` Reflex Wall GK).
- **Notable Moment**: In Matchday 4, `PaloEspecialFS` (`team_04`) handed Seed #1 `LiberoCannonFC` its only Group Stage defeat (`13–8`, including a `3–0` Blue-side blitz).
- Full 8-team roster, FIFA table, matchday results, all 8 coach postmortems, zero-sum stat & 60 FPS analysis, and 3x-speed highlight MP4s: [`bots/tournament_v4/README.md`](bots/tournament_v4/README.md)

### Tournament v5 — 2D Magnus Curve Shots, Finesse & 6-Stat 60 FPS Championship (`bots/tournament_v5/`)

Same **7-Matchday FIFA Group Stage + Top-4 Knockout** structure as `v2`–`v4`, played with **all decoupled mechanics enabled** (`--stamina --variable-kick --curve-shots --player-stats --timeout-ms 16`) — adding 2D Magnus lateral curve, wall-english bounces, `0.25×` spin carryover, and the 6th zero-sum stat (`finesse`, controlling both `max_spin_impulse` `0.35–1.00` and curve stamina cost `1.30×–0.70×`) with the same `<= 1` player roster-change rule per 10% between-round window. Across **620 official halves**, scoring hit an all-time record of **680 goals (`1.097 goals/half`, `+14.7%` over `v4`)** with **`0 / 60` Knockout faults** and a **Double-Upset Knockout**.

- **Champion**: **`TrivelaScatto` (`team_02`, Seed #4)** — Cinderella Seed #4 champion (`0` roster changes all season, `0 / 180` official IPC faults, league-high `90 GF` in Group Stage)! Powered by a `4.550` outfield stamina tank and a `ballOmega`-reading `0.195/0.0085` GK, they upset Seed #1 `MagnusScouter05` (`13–10`) in SF 1 and defeated Seed #3 `EnglishBilliardsFC` **`5W–3D–2L` (`Agg 11–7`, `0/0` faults)** in the Final (`114–97`, `+17 GD` overall).
- **Runner-Up**: **`EnglishBilliardsFC` (`team_07`, Seed #3)** — Twin `+0.50`-finesse English-Artillery bank-shot wingers (`0 / 180` official IPC faults); executed surgical 1-player pivots on Slot 0 GK (Pre-MD4) and Slot 2 `0.195` max-sprint Pivot (Pre-SF2) to dethrone back-to-back defending champion `ChronosMagnusFC` (`14–12`) in SF 2 before falling `7–11` in the Final.
- **Semifinalists**: `MagnusScouter05` (`team_05`, Seed #1, `16 pts`, `+17 GD` after adopting the `0.195/7.20` Max-Cap Cannon GK before MD4) & `ChronosMagnusFC` (`team_08`, Seed #2, Triple-Max `0.195`-sprint / `7.20`-kick `R9` roster).
- **Notable Moment**: Both lower seeds (`#4 TrivelaScatto` and `#3 EnglishBilliardsFC`) swept the Semifinals (`0 / 40` faults) to end `team_08`'s back-to-back dynasty and set up a Final between the only two 180-half `0`-fault Knockout squads.
- Full 8-team roster, FIFA table, matchday results, all 8 coach postmortems, Magnus curve & 6-stat meta analysis, and 3x-speed highlight MP4s: [`bots/tournament_v5/README.md`](bots/tournament_v5/README.md)

### Tournament v6 — 6-Model Head-to-Head FIFA Championship (`bots/tournament_v6/`)

A 6-team **5-Matchday FIFA Round-Robin + Top-2 Championship Final** (`0` bye weeks) pitting **six distinct AI models** at `medium` effort (`Gemini 4 Hydrogen`, `Gemini 4 Neon`, `Gemini 4 Carbon`, `Gemini 4 Argon`, `Claude Opus 5.5`, `Claude Sonnet 5.5`) under the full `v5` physics suite (`--stamina --variable-kick --curve-shots --player-stats --timeout-ms 16`) with strict code, player-attribute (`playerStatWeights`-scrubbed scouting replays), and blind-model isolation. Across **320 official halves**, scoring set a new all-time record of **379 goals (`1.184 goals/half`, `+7.9%` over `v5`)** with **`99.9997%` fault-free match-ticks** (`0 / 20` Final faults).

- **Champion**: **`AtleticoVertigo` (`team_02`, Gemini 4 Neon)** — The only club to pair the `4.550` stamina-tank outfield with a `0.195/7.20` Max-Cap Cannon GK (`0` roster changes, `0 / 120` faults). Won the Group Stage as Seed #1 (`12 pts`, `4W–0D–1L`, `+9 GD`) and defeated `RondoVolante` **`6W–1D–3L` (`Agg 15–10`)** in the Final via a decisive 5-match winning streak (`M2–M6`).
- **Runner-Up**: **`RondoVolante` (`team_06`, Claude Sonnet 5.5)** — League-high `72 GF` (`+14 GD`, `0 / 120` faults); vaulted from 3rd to Seed #2 on Decision Day with a `13–4` blowout of `SportingMistralFS` to win a 3-way `9`-point tiebreaker on goal difference.
- **3rd–6th**: `AtleticoViento` (`team_01`, Gemini 4 Hydrogen, `9 pts`, `+7 GD`), `VitoriaBeloFS` (`team_04`, Gemini 4 Argon, `9 pts`, `+5 GD` after upsetting both #1 seeds `15–11` back-to-back in MD3–MD4), `SportingMistralFS` (`team_03`, Gemini 4 Carbon, `4 pts`), and `FerroviarioCarrilFC` (`team_05`, Claude Opus 5.5, `1 pt`).
- Full 6-model standings, matchday results, Final breakdown, all 6 coach postmortems, and 3x-speed highlight MP4s: [`bots/tournament_v6/README.md`](bots/tournament_v6/README.md)

### Tournament v7 — 10-Team All-Hydrogen SDK & Code-Obscured Championship (`bots/tournament_v7/`)

A 10-team **9-Matchday FIFA Group Stage + Top-4 Knockout** (`960` official halves) coached exclusively by `Gemini 4 Hydrogen` sub-agents under the full `v5/v6` 5v5 physics suite (`--stamina --variable-kick --curve-shots --player-stats --timeout-ms 16`). To test whether removing prior source-code anchoring lets new strategies emerge, all `v0`–`v6` bot code was obscured and coaches were given the inaugural strategy-neutral `haxball_sdk.py` alongside anonymized replays and conceptual docs.

- **Champion**: **`SirocoPaloFS` (`team_01`)** — Defeated **`GalernaFS` (`team_08`)** **`14–9`** in the Championship Final after emerging from a fiercely competitive 10-team league where novel curve-finesse and stamina-cycling archetypes flourished without copying legacy `v4–v6` templates.
- **Exhibition Super Cup (`v7` vs. `v6` Champion)**: `SirocoPaloFS` pushed `v6` Champion `AtleticoVertigo` to the wire in a thrilling **`15–16`** one-goal exhibition battle, proving that clean-slate SDK-built bots matched six generations of inherited code.
- **SDK Impact**: Triggered a full empirical SDK audit ([`bots/tournament_v7/SDK_RETROSPECTIVE.md`](bots/tournament_v7/SDK_RETROSPECTIVE.md)) that forked the reusable [`sdk/haxball_sdk.py`](sdk/haxball_sdk.py) (`v0.8.0`) with zero-alloc `CanonicalState.update_from_raw`, cached attributes, `predict_shot_arc`, table-backed `time_to_intercept_traj`, and RL primitives.
- Full 10-team standings, knockout bracket, all 10 coach postmortems, SDK retrospective, and highlight reels: [`bots/tournament_v7/README.md`](bots/tournament_v7/README.md)

### Tournament v8 — Inaugural 11v11 Full Outdoor Soccer FIFA Championship (`bots/tournament_v8/`)

The league's first **11v11 Full Outdoor Soccer Championship** (`--preset soccer --team-size 11 --max-ticks 32400 --jitter 15 --timeout-ms 16 --stamina --variable-kick --curve-shots --player-stats --soccer-rules`), featuring **8 `Gemini 4 Hydrogen` coaches** across a **7-Matchday Berger Group Stage + Top-4 Knockout** (`620` official 9-minute halves). Coaches had access to prior `v0–v7` 5v5 futsal code and `sdk/haxball_sdk.py` (`v0.8.0`), with `10` web searches / `200` sim halves pre-season and `2` searches / `20` halves + `<= 1` player stat slot change after MD2, MD4, MD6, and Pre-Knockout.

- **Champion**: **`Real Albufera FC` (`team_04`, Seed #2)** — Pulled off the greatest comeback in league history! After being demolished **`7–57` (`0W–0D–10L`)** by `Real Alborada FC` on Matchday 2, `team_04` executed four surgical adjustment windows (fixing a ball-side escort trap, building a 2-stage L-bracket corner/throw-in apron router, tightening GK depth, and expanding 7-angle curved shooting) to go **7–0 (`121–10` aggregate across 140 halves)** through MD3–MD7, SF 2 (**`18–1`** over `SierraVerdeCF`), and the Championship Final (**`5W–3D–2L`, `7–2` agg** over undefeated `#1 Real Alborada FC`).
- **Runner-Up**: **`Real Alborada FC` (`team_03`, Seed #1)** — Completed a perfect **`7–0–0` Group Stage** (`21 pts`, `211–20`, `+191 GD`) and shut out `UD Albufera` **`15–0`** in SF 1 before falling `2–7` in the Final rematch.
- **Semifinalists**: `SierraVerdeCF` (`team_01`, Seed #3, `15 pts`, `146–48`, `+98 GD`) & `UD Albufera` (`team_02`, Seed #4, `10 pts`, edging 5th-place `AtleticoValdemar` by 1 point on Decision Day).
- **11v11 Meta & SDK `v0.9.0`**: Replaced indoor wall-bank shots with `3-2-5` rest defense, curved Zone-14 / cutback finishing, client-side Law 11 offside discipline (`0` offsides in the Final), and 9-minute stamina economy (`0.916` avg stamina for `team_04` in the Final). All 8 postmortems directly informed **`sdk/haxball_sdk.py` `v0.9.0`** (outdoor `predict_shot_arc(..., walls=False)`, along-curve `predict_outdoor_shot`, engine-exposed `isOffsideFlagged`/`lastTouchTeam`/`setPieceKickerSlot`, `safe_set_piece_approach`, and `orjson` IPC).
- Full 8-team standings, matchday grid, knockout bracket, all 8 coach postmortems, and `--camera dynamic` highlight reels: [`bots/tournament_v8/README.md`](bots/tournament_v8/README.md)

### Tournament v9 — 6-Archetype 11v11 Tactical & Skills FIFA Championship (`bots/tournament_v9/`)

A 6-team **5-Matchday FIFA Group Stage + Top-4 Double Elimination (DE) Championship** played under the full 11v11 outdoor soccer ruleset (`--preset soccer --team-size 11 --max-ticks 32400 --jitter 15 --timeout-ms 16 --stamina --variable-kick --curve-shots --player-stats --soccer-rules`). Six `Gemini 4 Hydrogen` (`flash`) coaches were each seeded with one distinct 11v11 tactical archetype (**Gegenpressing `4-3-3`**, **Tiki-Taka `4-3-3` False 9**, **Low-Block Counter-Attack `5-3-2`**, **Total Football `3-4-3` Diamond**, **Direct Vertical / Route One `4-4-2`**, **Wing-Play / Overlapping Overload `4-2-3-1` Wide**) and built actively on **`sdk v1.0.0`** (`TeamAgent`, `TeamSkillRunner`, and all 7 11v11 outdoor soccer skills), with tight budgets (`4` searches / `200` sim halves min `40`/run pre-season; `1` search / `60` halves min `20`/run + `<= 1` player stat change in Mid-Season & Pre-DE windows).

- **Champion**: **`Real Galerna FC` (`team_06`, Wing-Play `4-2-3-1` Wide, Seed #1)** — **Undefeated Champion** (`7W–1D–0L` series, **`33 GF – 3 GA`**, **`0` faults across all 60 DE halves**)! Won the Group Stage (`13 pts`, `22–1`), solved `#4 Bastion Relampago FC`'s `5-3-2` in UB Semi 1 (`4–1`), defeated `#3 Gegensturm 09 FC` (`5–1`) in the UB Final, and shut out `#2 Oranje Diamond FC` (**`2W–8D–0L`, `2–0` agg**) in the Grand Final.
- **Runner-Up**: **`Oranje Diamond FC` (`team_04`, Total Football `3-4-3` Diamond, Seed #2)** — Led the league in offense (`33 GF`, `+30 GD` in Group Stage); after a double-tiebreaker upset in UB Semi 2, battled through the Lower Bracket past `team_03` (`1–0`) and avenged `team_01` (`5–1`, `0/0` faults) in the LB Final before falling `0–2` in the Grand Final.
- **3rd & 4th**: **`Gegensturm 09 FC` (`team_01`, Gegenpressing `4-3-3`, 3rd)** climbed from 6th place after MD3 (`1 pt`) to upset `#2 Oranje Diamond FC` **`4–2` (`tb=2`)** in UB Semi 2; **`Bastion Relampago FC` (`team_03`, Low-Block `5-3-2`, 4th)** held unbeaten `#1 team_06` to a clutch `1–1` draw on MD5 (the only goal `team_06` conceded in the Group Stage) and turned an MD1 `0–10` loss to `team_04` into a `0–1` LB R1 duel.
- **5th & 6th**: `Albion Route One` (`team_05`, Route One `4-4-2`, `3 pts`) & `Blaugrana Rondo FC` (`team_02`, Tiki-Taka `4-3-3` False 9, `2 pts`).
- **SDK `v1.0.0` Skills Audit**: All 6 coaches ran `TeamAgent` + `TeamSkillRunner` at `0.53–1.36 ms` batch-10 latency and surfaced actionable `v10` fixes (normalizing Blue `setPieceKickerSlot % team_size` in `CanonicalState`, stationary-ball tackle override in `ShotLineJockeySkill`, and `165u` opponent barrier detours in `ThrowInSkill`/`CornerKickSkill`).
- Full 6-team standings, matchday results, Double Elimination bracket, all 6 coach postmortems, and `--camera dynamic` 3x halves + 8-clip 1x tactical highlight reel: [`bots/tournament_v9/README.md`](bots/tournament_v9/README.md)

### Tournament v10 — Dual 5v5 & 11v11 SDK v1.1.0 Reusable Low-Level Skills Championships (`bots/tournament_v10_5v5/` & `bots/tournament_v10_11v11/`)

Built on **`sdk v1.1.0`** (adding 8 universal low-level skills — `NoOwnGoalGuardSkill`, `PassingSkill`, `DribbleCarrySkill`, `CurvedShotSkill`, `SafeClearanceSkill`, `OneTouchRedirectSkill`, `ShadowMarkSkill`, `KickoffSkill` — plus physics-exact `steer_pd` and `+6u` drive-through intercepts) and updated 11v11 outdoor rules (goal-kick penalty-box exclusion for all non-goalies + no set-piece self-passes):

- **Tournament v10-5v5 (`bots/tournament_v10_5v5/README.md`)**: Rebuilt all 10 `v7` clubs on `sdk v1.1.0` skills while preserving each club's `v7` tactics & `ROSTER`. Paired 20-half benchmarking verified **`v10` surpassed `v7` parity** (`v10` Champion `SirocoPaloFS` beat `v7` Champion `SirocoPaloFS` **`19–15`**, `8W–6D–6L`, `0/0` faults). **`SirocoPaloFS` (`team_07`)** won the 9-Matchday + Top-4 Knockout undefeated, defeating **`GalernaFS` (`team_10`) `12–9`** (`6W–1D–3L`, `0/0` faults across all 60 Knockout halves).
- **Tournament v10-11v11 (`bots/tournament_v10_11v11/README.md`)**: Rebuilt all 6 `v9` archetypes on `sdk v1.1.0` + new 11v11 rules; paired 20-half benchmarks confirmed **improvement over `v9`** (`v10` `Real Galerna FC` beat `v9` undefeated Champion **`5–3`**; `v10` `Oranje Diamond FC` beat `v9` Runner-Up **`2–1`**). **`Oranje Diamond FC` (`team_04`, Total Football `3-4-3`)** completed a historic undefeated **`8–0–0` series (`25 GF – 1 GA` across 162 halves, `0` faults)** sweep, avenging `v9` by beating **`Real Galerna FC` (`team_06`) `2–1`** in the Grand Final (`Albion Route One` jumped from `0` goals in `v9` to `15 GF` and a Top-4 DE finish!).
