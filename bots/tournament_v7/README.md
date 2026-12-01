# Tournament v7 — 10-Team All-Hydrogen Scratch-Built Meta Championship

**Tournament v7** expands the official HaxBall FIFA championship series to **10 teams**, all coached by isolated **Gemini 4 Hydrogen** sub-agents building **100% from scratch** on top of a **common, strategy-neutral Python SDK (`haxball_sdk.py`)**.

Unlike `v3`–`v6`, prior champion **code** from `v3`–`v6` is strictly withheld — coaches have full access to all prior **postmortems & documentation (`v0`–`v6`)**, engine physics source (`crates/haxball-core/`), early `v0`–`v2` reference code, web research, and black-box sparring (`scripts/v7_spar.py`). The goal is genuine tactical invention and meta diversity rather than copy-paste convergence.

---

## 1. Official Format & Physics Ruleset

- **Physics & Real-Time Flags (same FIFA ruleset as `v5`–`v6`):**
  `--preset huge --team-size 5 --max-ticks 10800 --score-limit 0 --jitter 15 --timeout-ms 16 --stamina --variable-kick --curve-shots --player-stats` (`fog_of_stats = true`).
- **10-Team FIFA Group Stage (9-Matchday Berger Circle, 0 Byes):**
  - 9 Matchdays × 5 fixtures = **45 unique fixtures** (every club plays every other club once).
  - Each fixture plays **10 two-half 6-minute matches** (`20` halves: `10` Red + `10` Blue) → **900 Group Stage halves**.
  - FIFA points (`+3` Win / `+1` Draw / `0` Loss) and tiebreakers (Points → GD → GF → H2H Pts → H2H GD → H2H GF → Fewer Faults).
- **Top-4 Knockout Stage:**
  - **Semifinals**: Seed `#1 vs #4` and `#2 vs #3` (`10` two-half matches + sudden-death 2-half tiebreakers if aggregate goals are tied).
  - **Championship Final**: SF1 Winner vs SF2 Winner (`10` two-half matches + sudden-death tiebreakers if tied).
- **Post-Final Exhibition Super Cup:**
  - `v7` Champion vs `v5` Champion (`TrivelaScatto`) — `20` halves (`10` two-half matches).
  - `v7` Champion vs `v6` Champion (`AtleticoVertigo`) — `20` halves (`10` two-half matches).

---

## 2. Compute & Adaptation Budgets

| Phase | Web Search Budget | Sparring Budget (`v7_spar.py`) | Code & Roster Rules |
| :--- | :---: | :---: | :--- |
| **Pre-Season Exploration** | Up to **10** `search_web` calls | Up to **300** halves (e.g., 6 × 50 halves) | Build from scratch on `haxball_sdk.py`; freely configure all 5 players' zero-sum 6-stat vectors. |
| **Mid-Season Adaptation Window** *(after Matchday 5)* | Up to **4** `search_web` calls | Up to **120** halves (e.g., 3 × 40 halves) | Unlimited code/tactical upgrades; modify **at most 1 player's** 6-stat vector. |
| **Pre-Knockout Window** *(Top 4 qualifiers only)* | Up to **2** `search_web` calls | Up to **40** halves | Unlimited code/tactical upgrades; modify **at most 1 player's** 6-stat vector. |

### Active Adaptation Mandate (Mid-Season & Pre-Knockout)
Coaches are **explicitly instructed NOT to default to `unchanged`** during the Mid-Season window:
1. **Scout the first 5 matchdays:** Inspect sanitized replays and `round_summary.json` files (`goalEvents`, `avgBallX`, `kicksPerHalf`, possession %, conceded shot angles and timings) to diagnose concrete weaknesses.
2. **Ship targeted tactical or 1-slot roster upgrades:** Fix kick-spam stamina drain, GK sweep depth, kickoff leaks, or transition gaps — or counter the emerging `v7` league meta.
3. **Gate every change with paired validation:** Test candidate builds over `>= 20` paired side-swapped halves against **both** your current MD5 build AND a strong black-box field benchmark (`v5_champ` / `v6_champ` via `scripts/v7_spar.py`) to avoid self-play mirages or regressions.

---

## 3. Strict Isolation & Tooling

- **Common SDK (`bots/tournament_v7/haxball_sdk.py`):**
  - 60 FPS batched NDJSON stdio loop (`run_bot`) with `gc.disable()`, verified `"roster"` handshake key, `scores`/`phase`/`maxStamina`/`ballOmega` parsing, and transparent Red/Blue canonical `+X` mirroring (`MIRROR_LUT` + automatic `ball_omega` and `curves` sign inversion).
  - Exact `crates/haxball-core` constants, zero-sum 6-stat water-filling (`normalize_stat_weights`), attribute resolver (`resolve_player_stats`), roster validator (`validate_roster`), preallocated 64-tick `BallPredictor` (Magnus + wall/goalpost english + damping), and low-level kinematics helpers (`steer_to_point`, `can_kick`, `compute_kick_velocity`, `time_to_intercept`, `segment_circle_clearance`).
  - Verified by `bots/tournament_v7/test_haxball_sdk.py` (unit tests + live Rust `haxball-cli` 64-tick Magnus & wall-english cross-verification + protocol & 60 FPS latency checks).
- **Sanitized Isolation Branch (`v7-clean-base`):**
  - Generated via `.venv/bin/python scripts/v7_organizer_tools.py build-clean-base`, removing `bots/tournament_v{3,4,5,6}/**/*.py` while keeping all `README.md` and `POSTMORTEM.md` files intact.
- **Black-Box Sparring (`scripts/v7_spar.py`):**
  - Supports `v6_champ`, `v6_runnerup`, `v5_champ`, `v5_runnerup`, `v4_champ`, `v3_champ`, `v2_champ`, `v1_champ`, `goalie`, `chaser`, `vX/team_YY`, or local A/B `.py` candidates under `fog_of_stats = true` with stat-scrubbed replays.
- **10-Team Organizer CLI (`scripts/v7_organizer_tools.py`):**
  - `generate-schedule`, `verify-submission`, `sanitize-replays`, and `build-clean-base`.

---

## 4. Exploratory Tactical Menus (4 Seeds per Coach)

Rather than assigning a single fixed tactic to each coach, every coach receives a **unique balanced menu of 4 tactical schools** to research via `search_web` alongside the `v2`–`v6` tournament notes and postmortems. Coaches freely synthesize, hybridize, or invent whichever elements work best under `v7` physics.

### Tactical School Pool
1. **Futsal 4-0 Fluid Rotation** — positionless 4-outfield interchange, short `SOFT`/`MEDIUM` passing triangles, constant off-ball drags
2. **High-Press Gegenpressing & Stamina Waves** — asymmetric 2-wave pressing traps with scheduled idle-regen recovery shifts
3. **Low-Block *Catenaccio* & Counter-Trap** — compact defensive shell absorbing pressure, spring-loaded direct vertical counters
4. **Sweeper-Keeper 5v4 Overload** — mobile ball-playing GK pushing into midfield to create numerical superiority
5. **Hockey Dump-and-Chase & Wall-English Billiards** — deliberate sideline/backboard caroms using `+finesse` wall english to bypass central blocks
6. **Set-Piece Kickoff & Dead-Ball Specialist** — engineered multi-player kickoff plays + instant transition traps after every restart
7. **Asymmetric Wing Overload & *Segundo Palo*** — lopsided 3v1 wide overloads creating open far-post tap-ins and curved cutbacks
8. **Magnus Curve-Shot Artillery** — high-`finesse` + high-`kick` bending shots around defenders and keepers from range
9. **Tempo Control & Fatigue-Exploit Possession** — deliberate possession & corner-pinning to drain opponent sprint stamina before late surges
10. **Direct Verticality & Cannon-GK Twin-Tower** — rocket GK clearances to physical target pivots with instant second-ball layoff finishes

### Per-Team Exploration Menus (Balanced Block Design)
| Team | 4-Seed Exploration Menu |
| :---: | :--- |
| `team_01` | Futsal 4-0 · Gegenpressing Waves · Wall-English Billiards · Magnus Artillery |
| `team_02` | Gegenpressing Waves · *Catenaccio* Counter-Trap · Set-Piece Kickoffs · Fatigue-Exploit Possession |
| `team_03` | *Catenaccio* Counter-Trap · Sweeper-Keeper 5v4 · Asymmetric *Segundo Palo* · Cannon-GK Twin-Tower |
| `team_04` | Sweeper-Keeper 5v4 · Wall-English Billiards · Magnus Artillery · Futsal 4-0 |
| `team_05` | Wall-English Billiards · Set-Piece Kickoffs · Fatigue-Exploit Possession · Gegenpressing Waves |
| `team_06` | Set-Piece Kickoffs · Asymmetric *Segundo Palo* · Cannon-GK Twin-Tower · *Catenaccio* Counter-Trap |
| `team_07` | Asymmetric *Segundo Palo* · Magnus Artillery · Futsal 4-0 · Sweeper-Keeper 5v4 |
| `team_08` | Magnus Artillery · Fatigue-Exploit Possession · Gegenpressing Waves · Wall-English Billiards |
| `team_09` | Fatigue-Exploit Possession · Cannon-GK Twin-Tower · *Catenaccio* Counter-Trap · Set-Piece Kickoffs |
| `team_10` | Cannon-GK Twin-Tower · Futsal 4-0 · Sweeper-Keeper 5v4 · Asymmetric *Segundo Palo* |
