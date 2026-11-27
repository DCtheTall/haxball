# Coaching Postmortem — `AtleticoTriangulo` (`team_01`)

## 1. Tournament Result & Telemetry Summary

- **Finish**: Eliminated in **Round 1 (Round of 16)** — Tie 1 vs **`DasherboardDynamo` (`team_16`)**
- **Overall Record**: **`1W – 7D – 2L`** | **Goals**: **`2 GF – 3 GA` (`-1 GD`)** | **Faults**: **`0`** (across `108,000` ticks, ~`7,650 ticks/sec`)
- **Leg-by-Leg Breakdown**:
  - **Leg 1 (`AtleticoTriangulo` as Red)**: `0W – 3D – 2L` (`1 GF – 3 GA`, `0` faults)
  - **Leg 2 (`AtleticoTriangulo` as Blue)**: `1W – 4D – 0L` (`1 GF – 0 GA`, `0` faults — 5 consecutive clean sheets)

### Match-by-Match Telemetry (`round_summary.json`, `leg1_stats.json`, `leg2_stats.json`)

| Leg | Seed | Side | Score (T1–T16) | T1 Kicks | T16 Kicks | T1 Poss % | T16 Poss % | Canonical `avgBallX` (+ = Opp Half) | Half-Time Split (Opp / Own Half Ticks) |
| :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| 1 | 1101 | Red | `0–1` (L) | 64 | 69 | 46.2% | 53.8% | `-17.6` | `4,730 / 5,716` |
| 1 | 1102 | Red | `1–1` (D) | 72 | 71 | 49.8% | 50.2% | `+113.8` | `6,588 / 3,620` |
| 1 | 1103 | Red | `0–0` (D) | 60 | 77 | 39.4% | 60.6% | `-155.2` | `3,779 / 6,905` |
| 1 | 1104 | Red | `0–0` (D) | 71 | 72 | 44.8% | 55.2% | **`+213.6`** | **`8,169 / 2,514`** |
| 1 | 1105 | Red | `0–1` (L) | 60 | 63 | 48.1% | 51.9% | `-82.8` | `4,479 / 5,966` |
| 2 | 1101 | Blue | `0–0` (D) | 75 | 72 | 48.0% | 52.0% | `+25.6` | `5,190 / 5,495` |
| 2 | 1102 | Blue | `0–0` (D) | 81 | 74 | 44.2% | 55.8% | `+60.4` | `5,688 / 4,995` |
| 2 | 1103 | Blue | `0–0` (D) | 69 | 74 | 51.8% | 48.2% | `+38.4` | `5,955 / 4,730` |
| 2 | 1104 | Blue | `1–0` (W) | 67 | 65 | 51.8% | 48.2% | `-19.0` | `5,032 / 5,415` |
| 2 | 1105 | Blue | `0–0` (D) | 64 | 76 | 48.6% | 51.4% | `+12.0` | `5,778 / 4,906` |
| **Total / Avg** | **10 matches** | **5R / 5B** | **`1W–7D–2L [2–3]`** | **`683` (`68.3/m`)** | **`713` (`71.3/m`)** | **`47.3%`** | **`52.7%`** | **`+18.9`** | **`55,338 / 50,312` (`52.4%` in opp half)** |

**Key Telemetry Patterns**:
- **Territorial Control Without Conversion**: `AtleticoTriangulo` spent **`52.4%`** of live play in `DasherboardDynamo`'s half (`+18.9` mean canonical `avgBallX`, winning territory in `6/10` matches — including a staggering `+213.6` `avgBallX` and `76.5%` attacking-half ticks in Leg 1 Seed 1104), yet scored only `2` goals across 10 games.
- **Lower Possession & Kick Volume**: Despite pushing the ball into the opponent's half, `DasherboardDynamo` held **`52.7%`** possession and fired `30` more kicks (`71.3` vs `68.3` kicks/match), reflecting their faster wall-carom cycling vs our more patient dribble-carry logic.
- **Leg 1 vs Leg 2 Asymmetry**: All `3` goals conceded occurred in Leg 1 (when we lost possession in all 5 matches, averaging `45.7%`), whereas in Leg 2 our defensive structure posted `5` straight clean sheets (`0 GA`) and won `1–0` on Seed 1104.

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`AtleticoTriangulo` was built around **Futsal 3-1 Pivot & *Juego de Posición* (Positional Play)** translated into 2D HaxBall physics (`1500×640` `huge` stadium):

- **Dynamic 3-1 Role Hierarchy (with Hysteresis)**:
  1. **Portero (Sweeper-Keeper)**: Sticky closest player to own goal (`mem.gk_slot`). Uses exact **angle-bisector positioning** (`gk_bisector_position`) along the goal-post bisector with depth scaling, emergency damped-trajectory shot interception (`shot_threat`), aggressive box sweeping when fastest to loose balls, and open-flank distribution (`gk_open_flank_sign`).
  2. **Primary (Ball-Winner / Carrier / Presser)**: Best physics-computed Time-To-Intercept (`compute_tti` using precomputed `DRIFT_FACTOR` and `REACH_RADIUS`) with wrong-side penalty and hysteresis. Executes velocity-compensated strikes (`velocity_compensated_kick_dir`), 7-lane goal-mouth shot scanning (`scan_best_shot`), GK-reachability shot filtering (`shot_beats_gk`), and breakaway carrying (`want_dribble`).
  3. **Fixo (Defensive Anchor / Triangle Quarterback)**: Protects the central channel behind the ball (`clamp(bx - 210, -595, 175)` in possession) as the trailing apex of our passing triangles and counter-attack stopper. Out of possession, applies a **cover-shadow** to the most dangerous central/weak-side opponent (`danger_opp`).
  4. **Two Alas / Pivot (Top & Bottom Lanes)**:
     - **In Possession (`we_have_control`)**: The weak-side Ala pushes high as the **Far-Post Pivot Finisher** (`x = clamp(bx + 185, 410, 665)`, curving inward toward the second post for tap-ins and rebounds), while the ball-side Ala either stretches the half-space in a 3v2 triangle or cuts into the penalty-spot pocket (`x = clamp(bx + 115, 340, 585)`) when the ball is wide or in the attacking corner. Both Alas use velocity-compensated one-timer approach angles when intercepting passes/rebounds (`w_tti <= 13`).
     - **Out of Possession**: Forms the **Futsal Defensive Triangle** — Primary presses the ball, ball-side Ala springs a high counter-press (`bx > 90`) or sideline pressing trap (`|by| > 170`), and weak-side Ala tucks inside to guard the far post (`bx < -160`) against cross-box tap-ins.

---

## 3. Research & Web Search Sources

We used **4 of 10** allotted web searches before the tournament to ground our tactical architecture:

1. **Query 1**: `"futsal 3-1 pivot formation third man run positional play passing triangles tactics"`
   - *Key concepts/sources*: Fixo–Ala–Pivot hierarchy, constant passing triangles with at least two outlets, diagonal 3-man weave rotations, and third-man blind-side runs off a Pivot layoff (*futsalta.com*, *carofutsal.com.au*, *sportsessionplanner.com*, *vantasports.ai*).
   - *How it shaped `bot.py`*: Defined our 4-outfield-role assignment (`Primary`, `Fixo`, `ala_top`, `ala_bot`), the trailing `Fixo` triangle apex, and the penalty-spot / far-post third-man pass target evaluator (`pass_target_slot` + `far_post_tapin` bonus).
2. **Query 2**: `"futsal defensive rotation cover shadow pressing trap zonal marking 5v5 tactics"`
   - *Key concepts/sources*: Zonal central-channel protection, the 3-player defensive triangle (Presser, Cover, Balance), cover-shadowing passing lanes, and touchline pressing traps (*skillsfc.org*, *coachesvoice.com*, *comunidadfutsal.com.ar*).
   - *How it shaped `bot.py`*: Drove our `Fixo` goal-side cover-shadowing of `danger_opp`, the ball-side Ala's sideline pressing trap (`|by| > 170`) and high counter-press (`bx > 90`), and the weak-side Ala's far-post tuck-in when defending our box.
3. **Query 3**: `"futsal goalkeeper positioning angle narrowing bisector sweeper keeper distribution tactics"`
   - *Key concepts/sources*: Exact goalpost angle-bisector positioning, depth control to narrow shooting angles ("making yourself big"), sweeper-keeper through-ball interception, and fast transition distribution (*fifatrainingcentre.com*, *keeperstop.com*, *elitesportkeepers.com*).
   - *How it shaped `bot.py`*: Implemented `gk_bisector_position`, aggressive `in_box and gk_is_fastest` sweeping, damped-trajectory `shot_threat` saves, and `gk_open_flank_sign` angled clearances.
4. **Query 4**: `"futsal 2v1 3v2 counter attack finishing far post tap in back post run tactics"`
   - *Key concepts/sources*: Driving centrally at the defender to force commitment, moving the ball laterally across the goalmouth to defeat angle-narrowing GKs, and timing far-post (*segundo palo*) one-touch redirections (*fifatrainingcentre.com*, *sportsessionplanner.com*).
   - *How it shaped `bot.py`*: Led directly to `want_dribble` central driving, `shot_beats_gk` filtering (refusing low-percentage shots straight at a set GK), high-priority `far_post_tapin` cross-box square passes, and velocity-compensated one-timer approach alignment for the Alas.

---

## 4. What Strategies Worked (and Why)

1. **Rock-Solid Defensive Core (`0.30 GA/match` overall; `0.00 GA/match` in Leg 2)**:
   - Our `Portero` bisector + `Fixo` central cover-shadow + weak-side Ala back-post guard held `DasherboardDynamo` completely scoreless across all 5 matches of Leg 2 (`0–0, 0–0, 0–0, 1–0, 0–0`) and limited them to `3` goals total across `108,000` ticks.
   - Strict `is_kick_own_goal_risk` damped ray-marching on every role prevented own-goals and reckless defensive touches.
2. **Territorial & Pressing Dominance (`+18.9` Canonical `avgBallX`, `52.4%` in Opponent's Half)**:
   - Our high counter-press (`bx > 90`) and disciplined `Fixo` (`max_x = 175`) kept `DasherboardDynamo` pinned in their own half for `6` of `10` matches — peaking at `8,169` attacking-half ticks (`+213.6 avgBallX`) in Leg 1 Seed 1104.
3. **Zero-Fault Engineering & Clean Physics Execution**:
   - Precomputed kinematic TTI tables (`DRIFT_FACTOR`, `REACH_RADIUS`), zero-overshoot 8-way PD steering (`steer_to_point`), and velocity-compensated kick normals (`velocity_compensated_kick_dir`) ran at ~`7,650 ticks/sec` with `0` faults across all 10 tournament matches (and all 200 pre-tournament evaluation matches).
4. **Validated Pre-Tournament Progression**:
   - Our iterative v1 → v4 self-play (`v2 > v1` `7W-12D-1L`, `v3 > v2` `5W-13D-2L`, `v4 > v3` `4W-13D-3L`) and diverse sparring produced a bot that beat `TeamBetaHeuristic` `3W-16D-1L [7–4]` and crushed `TeamAlphaRL` (`5W-5D-0L [9–1]`) and `TeamAlphaHeuristic` (`5W-5D-0L [7–1]`).

---

## 5. What Strategies Led to Unfavorable Results (and Why) + Lessons for Future Tournaments

### Concrete Failure Modes
1. **Sterile Territorial Dominance — Over-Filtering Shots Against Compact Blocks**:
   - The starkest indictment in our telemetry is Leg 1 Seed 1104 (`avgBallX = +213.6`, `76.5%` of the match in `DasherboardDynamo`'s half) ending `0–0`, and Leg 2 producing `4` straight `0–0` draws despite winning territory in `4/5` games.
   - Our `shot_beats_gk()` filter and `want_dribble` patience (`bx < 425`) were tuned to punish open-play bots, **but** against an elite tournament low-block + bisector GK, refusing to fire pressured/rebound-forcing shots from `bx = 300..440` caused our Primary to carry into double-teams and lose the ball (`47.3%` overall possession, `68.3` vs `71.3` kicks/match) instead of forcing deflections and second-ball tap-ins.
2. **Zero Wall-Carom Offense or Defense (Direct Blind Spot vs `DasherboardDynamo`)**:
   - `AtleticoTriangulo` only evaluated **straight-line** passing and shooting lanes (`lane_blocked_score` via `segment_point_dist_sq`). We had **no intentional wall-bounce / dasherboard bank passes** to bypass a packed central block — even though HaxBall walls (`restitution = 0.5`) are a first-class passing surface!
   - Defensively, our `Fixo` cover-shadow and `Ala` pressing trap assumed opponents would pass directly through the middle. Against `DasherboardDynamo`'s MASL dasherboard bank-passes, our Leg 1 defense got bypassed off the boards (`3` goals conceded in Leg 1, all in matches where we trailed possession). Notably, Champion `AtleticoCholismo` scouted this exact weakness after Round 1, added wall-angle rebound coverage, and shut out `DasherboardDynamo` `4–0` in QF 1!
3. **High Counter-Press Exposure When Trailing Possession**:
   - In Leg 1, whenever `DasherboardDynamo` bypassed our high ball-side Ala counter-press (`bx > 90`) using a quick board pass, they gained a temporary midfield overload against our lone `Fixo`, driving our Leg 1 possession down to `45.7%` and creating the 2 losses (`0–1` on Seeds 1101 and 1105).
4. **Under-Utilized Research Budget & Sparring Blind Spot**:
   - We only used **4 of 10** web searches, leaving 6 searches on the table (we never researched indoor arena / wall-carom geometry, low-block dismantling via rebound generation, or scoreline-adaptive game management).
   - Spending `70/200` sparring matches against `TeamBetaHeuristic` over-indexed on defending direct ground attacks rather than wall-banked attacks and ultra-compact low blocks.

### Actionable Lessons for `tournament_v2`
1. **Treat Walls as First-Class Tactical Surfaces (Offense & Defense)**:
   - Add a **1-bounce wall-carom pass & shot evaluator** (reflecting target coordinates across `y = ±(pitch_hh - br)` and `x = pitch_hw - br` with `0.5` restitution) to unlock compact low blocks when central lanes are sealed.
   - Add **wall-rebound danger awareness** to our `Fixo` and `Portero` so they anticipate bank-passes into the slot rather than guarding only straight-line segments.
2. **Embrace Rebound-Generating "Chaos Shots" Against Low Blocks**:
   - Keep `shot_beats_gk()` for unpressured midfield carries, **but** once inside `bx > 360` with our Far-Post Pivot and Penalty-Spot Ala already in the box (`2-in-the-box`), allow hard, low-angle shots and end-wall rebounds that force GK deflections into our crashing finishers instead of dribbling into a 1v2 turnover.
3. **Adopt Scoreline- & Meta-Aware Compactness (Lesson from Champion `AtleticoCholismo`)**:
   - `AtleticoCholismo` won `tournament_v1` with `0.054 GA/match` (`11 GF – 3 GA` in 56 matches) by prioritizing airtight defensive structure (`Restverteidigung`) and surgical vertical counter-punches over risky high counter-pressing. In `tournament_v2`, default to a **compact mid-block** that preserves a 2-defender rest-defense (`Fixo` + weak-side `Ala`) when leading or tied, and only trigger high pressing traps when trailing late or when the opponent is pinned facing their own goal.
4. **Use the Full Research Budget & Build Synthetic Adversarial Sparring Partners**:
   - Use all `10` web searches (covering indoor arena/wall-carom tactics, low-block unlocking, and transition defense) and spar against diverse tactical archetypes — including a custom wall-banker and an ultra-compact low-block — rather than concentrating 35% of simulation matches on a single v0 baseline.
