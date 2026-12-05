# Tournament v7 Playbook — Scratch-Built Meta & Common SDK Ruleset

This playbook captures the rule changes, isolation design, SDK requirements, and organizer lessons from our `v7` dry run so that when Gemini quota resets, we can launch a larger league (6–8 teams) of **Gemini 4 Hydrogen** coaches to explore genuinely new metas and benchmark the winner against the `v5` and `v6` champions.

---

## 1. Core Objective

- **Stop copy-paste convergence:** In `v6`, several coaches inherited or lightly patched `v5` Champion `TrivelaScatto`'s codebase instead of inventing new strategies.
- **Force original strategy & meta exploration:** Every `v7` coach builds its own formation, tactical brain, and 6-stat roster from scratch on top of a **common, strategy-neutral Python SDK**, supported by web research and black-box sparring.
- **Benchmark against history:** After the `v7` Championship Final concludes, the `v7` Champion (and optionally Runner-Up) plays official 20-half **Exhibition Super Cup** series against the `v5` Champion (`TrivelaScatto`) and `v6` Champion (`AtleticoVertigo`).

---

## 2. Code vs. Tactics Access Rules (Strict Isolation)

### What Coaches MAY Access
1. **Common Strategy-Neutral Python SDK (`bots/tournament_v7/haxball_sdk.py`):** Full IPC, mirroring, physics constants, 6-stat resolver, and low-level kinematics helpers.
2. **Engine Physics Source (`crates/haxball-core/`):** Exact math for `--stamina`, `--variable-kick`, `--curve-shots` (Magnus & wall english), and `--player-stats`.
3. **Prior Code (`v0`–`v2` ONLY):** `bots/tournament_v0/`, `bots/tournament_v1/`, and `bots/tournament_v2/` (basic heuristic & RL era before stamina, variable kick, player stats, and curve shots existed).
4. **All Prior Non-Code Documentation (`v0`–`v6`):** Every `README.md` and `POSTMORTEM.md` from `v0` through `v6`, so coaches can learn prior meta concepts, physics insights, and failure modes without copying code.
5. **Black-Box Sparring (`scripts/v7_spar.py`):** Coaches may spar against **any** prior tournament bot (`v0`–`v6` aliases like `v6_champ`, `v5_champ`, `v5_runnerup`, `v2_champ`, `goalie`, `chaser`, or `vX/team_YY`) as well as their own local A/B candidates. The wrapper prints aggregate scores/possession/faults only, runs with `fog_of_stats = true`, and scrubs `metadata.playerStatWeights = null` on any saved replays.

### What Coaches STRICTLY MAY NOT Access
1. **No `v3`–`v6` Bot Code:** Before spawning coach worktrees (`workspace: "branch"`), the organizer creates a sanitized branch (`v7-clean-base`) that deletes `bots/tournament_v{3,4,5,6}/**/bot.py` while keeping all `README.md` and `POSTMORTEM.md` files intact. Coach briefs also strictly forbid inspecting `git log`/`git show` for `v3`–`v6` code or reading `v3`–`v6` `.py` files in the main workspace.
2. **No Rival `v7` Code or Player Attributes:**
   - Live `v7` `bot.py` submissions and raw `.replay.json` files stay in a coordinator-private staging directory until the Championship Final concludes.
   - Between-round scouting replays are published to `replays/tournament_v7/scouting/matchday_X/` with `metadata.playerStatWeights` scrubbed to `null` and bot paths redacted in `round_summary.json`.
3. **Zero-Leak Board Protocol & Blind Identities:**
   - Coaches use anonymous swarm roster names (`v7-coach-1`..`v7-coach-N`) and invent original club names with no model/provider hints.
   - Coaches must NEVER post code, stat vectors, sparring scores, or tactical plans to the shared swarm board (only minimal readiness pings: `@coordinator team_0X ready — club: <ClubName>, commit: <short-sha>`).
   - Coaches must NEVER call `swarm{action:"status"}` or `swarm{action:"models"}`.

---

## 3. Common Python Bot SDK Specification (`haxball_sdk.py`)

The SDK eliminates boilerplate so coaches spend 100% of their tokens on strategy, while keeping **zero tactical bias**:

- **Included:**
  - `run_bot(...)`: 60 FPS batched NDJSON stdio loop with `gc.disable()`.
  - Automatic canonical `+X` side-mirroring (`CanonicalState`, `PlayerView`, `BallView`, `MIRROR_LUT`, and automatic sign inversion of `ballOmega` and output `curves` when playing Blue).
  - Exact `crates/haxball-core` physics constants, `resolve_player_stats`, and `validate_roster`.
  - Low-level kinematics & geometry helpers: preallocated 64-tick `BallPredictor` (Stage-3 Magnus, Stage-4 wall-english, Stage-5 damping), `steer_to_point`, `can_kick`, `compute_kick_velocity`, `time_to_intercept`, and `segment_circle_clearance`.
- **Explicitly Excluded:**
  - No formations, role assignments, GK positioning heuristics, shot-selection logic, or default stat vectors.

> [!IMPORTANT]
> **Protocol Verification Checklist (Lessons from v7 Dry Run):**
> Before spawning any coaches, verify all three IPC details in a real smoke-test `.replay.json`:
> 1. The `ready` handshake MUST send the 5-player stat array under key **`"roster"`** (matching `BotMessage::Ready { team_name, roster }` in `crates/haxball-cli/src/ipc.rs` — **NOT** `"playerStats"`, which serde silently ignores!).
> 2. `step_batch` states use **`"scores"`** (not `"score"`), **`"phase"`** (`0` KickoffRed, `1` KickoffBlue, `2` Playing, `3` GoalScored, `4` Finished — there is no `"kickoffTeam"`), and **`"maxStamina"`**.
> 3. Confirm `replay["metadata"]["playerStatWeights"]` contains non-zero custom weights from a test SDK bot before launching the swarm.

---

## 4. Coach Prompting Guidelines (Active Adaptation & Meta Diversity)

### Encourage Coaches to Actively Use Their Compute Budget
In our `v7` dry run, a coach that lost Matchday 1 `50–1` replied `unchanged` in 7 seconds without inspecting a single scouting replay or editing its code. Future coach briefs MUST explicitly instruct coaches:

- **Do not default to `unchanged`:** Actively use your Pre-Season and between-round budgets (web searches, scouting replays, and sparring halves). Standing pat on a weak or unoptimized build will get you left behind and lose.
- **Scout and diagnose between rounds:** Read the sanitized scouting replays (`goalEvents`, `avgBallX`, `kicksPerHalf`, possession, conceded shot angles/timings) to identify concrete weaknesses — e.g., excessive kick spam draining stamina, GK sweep depth, or transition vulnerabilities — and ship targeted code or 1-slot roster upgrades.
- **Gate every change with paired self-play AND a field benchmark:** Validate candidate updates over `>= 20` paired side-swapped halves against both your current build AND a strong black-box benchmark (e.g., `v5_champ` / `v6_champ` via `v7_spar.py`) so you don't fall into a local self-play mirage or ship a regression.

### Encouraging Meta Diversity in an All-Hydrogen League
When running a larger league (6–8 teams) where every coach is **Gemini 4 Hydrogen**:
- Explicitly encourage each coach to use `search_web` to study a **distinct real-world tactical school** (e.g., futsal 4-0 rotations, high-press gegenpressing, low-block *catenaccio* counter-traps, sweeper-keeper 5v4 overloads, hockey-style dump-and-chase / backboard caroms, set-piece kickoff plays, or asymmetric stamina-cycle waves) rather than converging on the same `v6` blueprint on Day 1.
- Optionally assign each team a unique tactical theme or web-research prompt seed in its private brief to guarantee wide architectural exploration across the league.

---

## 5. Recommended Format & Budgets (All-Hydrogen League)

- **Official Physics Flags:** `--preset huge --team-size 5 --max-ticks 10800 --score-limit 0 --jitter 15 --timeout-ms 16 --stamina --variable-kick --curve-shots --player-stats` (`fog_of_stats = true`).
- **League Size:**
  - **6 Teams (Recommended):** 5-Matchday Berger circle (0 byes, 15 fixtures / 300 halves) + Top-2 Championship Final (20 halves + sudden-death tiebreakers).
  - **8 Teams (Full FIFA):** 7-Matchday Berger circle (28 fixtures / 560 halves) + Top-4 Knockout (Semifinals + Final).
- **Per-Coach Budgets:**
  - **Pre-Season:** Max `10` `search_web` calls + `6` rounds of `50` sparring halves (`300` halves max; early submission allowed once beating benchmarks cleanly).
  - **Between-Round Adjustment Windows:** Max `2` `search_web` calls + `40` sparring halves, unlimited code/tactical edits, and **at most ONE (1) player's 6-stat vector** modified per window (every matchday, or 2–3 milestone windows if conserving quota).
- **Post-Final Exhibition Super Cup:**
  - `v7` Champion vs. `v5` Champion (`TrivelaScatto`) — 10 two-half matches (`20` halves).
  - `v7` Champion vs. `v6` Champion (`AtleticoVertigo`) — 10 two-half matches (`20` halves).
