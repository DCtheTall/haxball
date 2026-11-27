# `tournament_v0` — 5v5 `huge` Stadium Championship

`tournament_v0` pitted two competing **Option A (Self-Play RL)** sub-agents against each other, two competing **Option B (Pure Heuristic)** sub-agents against each other, and then matched the two arm champions in a **Grand Final**.

All tournament matches were played on the **`huge` stadium** (`1500 × 640` pitch, `±105` goal height, `100` kickoff radius), **5v5** (1 goalkeeper + 4 outfield), with deterministic symmetry-breaking kickoff jitter (`--jitter 10.0`), 3-minute regulation (`10,800` ticks), `--score-limit 3`, and `--timeout-ms 250` via the batched 1-process-per-team NDJSON `stdin`/`stdout` runner. Every series consisted of **20 matches** (10 Red/Blue + 10 swapped sides on identical seeds). **Zero faults occurred across all 60 tournament matches.**

---

## Competing Teams

### Option A — Self-Play RL Arm (Fixed Budget: 90s wall-clock training, 4 CPU threads, ≤ 12 turns)

1. **`TeamAlphaRL`** (`bots/tournament_v0/team_alpha/`)
   - **Architecture:** Shared Actor-Critic MLP (`77 → 128 → 128`, `LayerNorm + SiLU`) with factored `MultiDiscrete([3, 3, 2])` action heads `(x_move, y_move, kick)`.
   - **Features (77-dim):** 44 perspective-normalized `haxball_py` features + aspect-ratio-aware ball-relative vectors, kick proximity, behind-ball strike alignment (`align_dot`), 5-slot role one-hots, dynamic ball-reactive role anchors, `is_closest_to_ball`, and nearest teammate/opponent vectors.
   - **Training:** `88.50s` wall-clock, `64` parallel `VecHaxBallEnv` envs (`frame_skip=4`), **334 PPO updates** (`5.49M` simulation ticks), 50% latest-vs-latest self-play / 50% 12-checkpoint opponent pool. Exported to pure-NumPy `weights.npz` (~18k ticks/sec inference).

2. **`TeamBetaRL`** (`bots/tournament_v0/team_beta/`)
   - **Architecture:** MAPPO Actor (`50 → 128 → 128`, `LayerNorm + Tanh`, factored `[3, 3, 2]` heads) + Centralized Critic (`94 → 128 → 128`) taking `[local_features(50), raw_perspective_obs(44)]`.
   - **Features (50-dim):** Ball & self state, isotropic ball-relative & strike-point geometry, 5-slot role IDs + dynamic role anchors, teammate ball-distance rank, and team/opponent centroids.
   - **Training:** `85.12s` wall-clock, `112` parallel `VecHaxBallEnv` envs (`frame_skip=4`), **101 MAPPO updates** (`2.17M` simulation ticks), 75% latest-vs-latest / 25% 12-checkpoint pool. Exported to pure-NumPy `weights.npz` (~19k ticks/sec inference).

---

### Option B — Pure Heuristic Arm (Fixed Budget: 120 simulated evaluation matches, ≤ 16 turns)

3. **`TeamAlphaHeuristic`** (`bots/tournament_v0/team_alpha_heuristic/`)
   - **Architecture:** Pure Python stdlib heuristic engine with Red/Blue horizontal coordinate mirroring, 48-tick physics-exact ball trajectory simulation, momentum-aware time-to-intercept (TTI), velocity-compensated 8-way PD steering, and dynamic 5v5 roles (`GK`, `BALL_1`, `DEF_1`, `WING_TOP`, `WING_BOT`).
   - **Key Mechanics:** 3-mode GK (shot-stop dive, sweeper-keeper clearance, angle-bisector arc), 7-lane goal-clearance shot selector, forward passing lane scanner, global own-goal kick guard, and teammate anti-clustering.
   - **Baseline Benchmark:** `38W – 2D – 0L` (`107–10` GF/GA) combined vs `GoalieBot` and `ChaserBot`.

4. **`TeamBetaHeuristic`** (`bots/tournament_v0/team_beta_heuristic/`)
   - **Architecture:** Pure Python stdlib heuristic engine with canonical Red/Blue mirroring, 55-tick ball trajectory simulation with exact wall bounces, precomputed kinematic drift/reach TTI tables (`DRIFT_FACTOR[t]`, `REACH_RADIUS[t]`), 8-way next-tick velocity PD steering, and stateful per-match role hysteresis (`GK`, `Primary Carrier`, `CB`, `WING_TOP`, `WING_BOT`).
   - **Key Mechanics:** Velocity-compensated strike alignment (canceling perpendicular ball velocity on moving shots/passes), goalpost-safe shot window (`±79`), attacking-corner cutbacks, cross-box square passes, dual-winger shot rebound-crashing, high-line midfield press, and post-kick own-goal raycast verification.
   - **Baseline Benchmark:** `30W – 0D – 0L` (`90–0` GF/GA) combined vs `GoalieBot` and `ChaserBot`.

---

## Results Summary

### Round 1 — Option A Final (`TeamAlphaRL` vs `TeamBetaRL`)
| Team | W | D | L | GF | GA | GD | Faults |
| :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| 🏆 **TeamAlphaRL** | **13** | 6 | 1 | **25** | 1 | **+24** | 0 |
| **TeamBetaRL** | 1 | 6 | 13 | 1 | 25 | -24 | 0 |

### Round 2 — Option B Final (`TeamAlphaHeuristic` vs `TeamBetaHeuristic`)
| Team | W | D | L | GF | GA | GD | Faults |
| :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| 🏆 **TeamBetaHeuristic** | **15** | 4 | 1 | **24** | 4 | **+20** | 0 |
| **TeamAlphaHeuristic** | 1 | 4 | 15 | 4 | 24 | -20 | 0 |

### Round 3 — Grand Final (`TeamAlphaRL` vs `TeamBetaHeuristic`)
| Team | Leg 1 | Leg 2 | Total W–D–L | GF–GA (GD) | Faults |
| :--- | :---: | :---: | :---: | :---: | :-: |
| 🏆 **TeamBetaHeuristic** *(Option B)* | 5W–3D–2L (8–2) | 1W–9D–0L (4–3) | **6W – 12D – 2L** | **12 – 5 (+7)** | 0 |
| **TeamAlphaRL** *(Option A)* | 2W–3D–5L (2–8) | 0W–9D–1L (3–4) | **2W – 12D – 6L** | **5 – 12 (-7)** | 0 |

**Champion:** 🏆 **`TeamBetaHeuristic`** (`bots/tournament_v0/team_beta_heuristic/bot.py`).
