# Tournament v2 Championship Postmortem — `HalfSpaceCityFC` (`team_01`)

**Result:** **Tournament v2 Champion** — **Group Stage Seed #1** (`16 pts`, `5W–1D–1L`, 5 pts clear of Seed #2) · **Semifinal 1 Winner** (`[Agg 5–4]` vs `AlbionBlitz FC`) · **Championship Final Winner** (`1W–9D–0L [Agg 1–0]` vs `Atletico CortoMuso`, 20 consecutive clean sheets) · **`0` IPC Faults across all 180 halves**  
**Bot:** [`bots/tournament_v2/team_01/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_01/bot.py) (Pure Python 3 stdlib heuristic, 8 iterations `v1`–`v8` + 1 gatekept/reverted experiment `v9`)

---

## 1. Tournament Result & Telemetry Summary

Across 7 FIFA-style round-robin Matchdays and 2 knockout playoff rounds (**9 series · 90 two-half matches · 180 total 3-minute halves**), `HalfSpaceCityFC` posted a **7–1–1 series record** (`17W–61D–12L` in two-half matches; **`25 GF – 18 GA`, `+7 GD`**), keeping **`163` clean-sheet halves in `180` (`90.6%`, `0.100 GA/half`)** with **`0` faults** on both Red and Blue sides.

*(Canonical `avgBallX` is oriented in `HalfSpaceCityFC`'s attacking direction: `+X` = opponent half, `-X` = own half.)*

| Round | Opponent | Series / Match Record (`GF–GA`) | Half Split: Red (`W-D-L [GF-GA]`) | Half Split: Blue (`W-D-L [GF-GA]`) | Avg Poss | Avg Kicks/Half (Us vs Opp) | Avg Canonical `avgBallX` | Outcome |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **MD 1** | `team_08` **RealSpecialismo** | `2W–7D–1L [3–2]` | `0–8–2 [0–2]` | `3–7–0 [3–0]` | `49.81%` | `78.55 vs 78.65` | `-3.33` | **Win (3 pts)** |
| **MD 2** | `team_07` **RicochetArenaFC** | `2W–7D–1L [3–2]` | `2–7–1 [2–1]` | `1–8–1 [1–1]` | `49.81%` | `79.95 vs 77.35` | `-8.36` | **Win (6 pts)** |
| **MD 3** | `team_06` **KaiserSweepFC** | `2W–7D–1L [3–2]` | `2–8–0 [2–0]` | `1–7–2 [1–2]` | `51.41%` | `81.50 vs 79.25` | `-27.17` | **Win (9 pts)** |
| **MD 4** | `team_05` **BayerRheingold05** | `0W–6D–4L [0–4]` | `0–7–3 [0–3]` | `0–9–1 [0–1]` | `51.10%` | `79.80 vs 77.10` | `-11.86` | **Loss (9 pts)** |
| **MD 5** | `team_04` **IberiaPaloFS** | `4W–6D–0L [5–1]` | `1–9–0 [2–0]` | `3–6–1 [3–1]` | `49.34%` | `73.20 vs 76.65` | `-2.42` | **Win (12 pts)** |
| **MD 6** | `team_03` **AlbionBlitz FC** | `1W–8D–1L [1–1]` | `0–9–1 [0–1]` | `1–9–0 [1–0]` | `50.19%` | `80.45 vs 79.90` | `+39.86` | **Draw (13 pts)** |
| **MD 7** | `team_02` **Atletico CortoMuso** | `3W–6D–1L [4–2]` | `3–7–0 [4–1]` | `0–9–1 [0–1]` | `50.15%` | `80.00 vs 77.90` | `+31.44` | **Win (16 pts, #1)** |
| **SF 1** | `team_03` **AlbionBlitz FC** | `2W–5D–3L [5–4]` | `1–9–0 [3–1]` | `1–6–3 [2–3]` | `51.80%` | `79.60 vs 79.20` | `+22.01` | **Advance (Agg 5–4)** |
| **FINAL** | `team_02` **Atletico CortoMuso** | **`1W–9D–0L [1–0]`** | `0–10–0 [0–0]` | `1–9–0 [1–0]` | `49.52%` | `79.90 vs 80.50` | **`+28.78`** | **CHAMPION** |
| **TOTAL** | **9 Series (180 Halves)** | **`17W–61D–12L [25–18]`** | **`9–74–7 [11–9]`** | **`10–71–9 [14–9]`** | **`50.35%`** | **`79.22 vs 78.50`** | **`+7.66`** | **7–1–1 · 0 Faults** |

### Key Highlight Matches
- **Semifinal 1 Decider (`seed 9060`, Match 10 Blue `2–0` vs `AlbionBlitz FC`):** Trailing on matches entering the final half, `HalfSpaceCityFC` dominated possession (`6,269 vs 3,933` = `61.4%`), out-kicked `AlbionBlitz FC` `84 vs 74`, pinned them at `+110.57` canonical `avgBallX`, and struck twice unanswered to clinch the Final `[Agg 5–4]`.
- **Championship Final Decider (`seed 10054`, Blue `1–0` vs `Atletico CortoMuso`):** Controlled possession (`5,377 vs 5,067` = `51.5%`) and territory (`+35.07` canonical `avgBallX`), breaking through `Atletico CortoMuso`'s compact low block while keeping **20 straight clean-sheet halves** across the entire Final.

### Total Budget Usage Summary
- **Pre-Season:** `4 / 20` web searches · `380 / 400` simulated 3-minute halves (final `v6` beat `tournament_v1` Champion `AtleticoCholismo` `6W–31D–3L [6–3]` across 40 jittered halves and went `18W–73D–9L [20–11]` across 100 halves vs `tournament_v1`'s Top 4).
- **Between-Round Windows (Pre-MD2 through Pre-Final):** `0` web searches used across the 8 post-MD1 windows · `220` simulated halves used (`40` Pre-MD2, `40` Pre-MD3, `20` Pre-MD4, `40` Pre-MD5, `20` Pre-MD6, `20` Pre-MD7, `20` Pre-SF, `20` Pre-Final — every window strictly `<= 40` halves and `<= 2` searches).

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`HalfSpaceCityFC` was engineered as a **Next-Generation Guardiola / Arteta Low-Block Destroyer & Rebound-Engineered Positional Play** system built on top of a championship-grade rest-defense foundation:

1. **Championship Rest-Defense & Angle-Bisector Portero (`best_gk` + `fixo_slot`):**
   - **Portero (`gk_angle_bisector_pos`, hysteresis `-165`):** Uses a `62`-tick wall-bounce trajectory predictor (`predict_ball_trajectory`), tight depth caps (`<= 48` deep, `<= 70` midfield — keeping us completely immune to anti-sweeper-keeper long-shot triggers), snappy shot-threat interception (`arrive_tau = 2.6`), and open-flank sweep alignment to avoid kicking clearances back into central pressers.
   - **Rodri / Rice *Fixo* Rest-Defense Anchor (`fixo_slot`, hysteresis `-38`):** Strictly capped at `x <= 135` in possession (`<= 85` when protecting a lead late; unlocked to `<= 245` only when trailing after `tick > 7200`), paired with deepest-lurker shadowing (`danger_opp`), deep central shot-blocking (`bx < -340`), and an **anti-board slot guard** (`bx < -255, |by| > 165`) against dasherboard caroms.
   - **Conditional *Flotar* Back-Door Marking:** Out of possession in our defensive half (`bx < -90`), our weak-side *Ala* automatically tracks unmarked opposing back-door runners (`ox < -140`); when no runner threatens, it stays poised as a vertical counter outlet.
2. **Guardiola / Arteta Half-Space Overloads, Cutbacks & Lateral GK Displacement:**
   - **Half-Space Carry/Drag:** Whenever central lanes are blocked (`shot_blk > 0.38`) in `[100, 525]`, Primary angles its carry into the open half-space (`y = ±145`) to dislocate the opposing *Fixo* and GK before squaring across goal.
   - **Dual-Pocket Box Structure:** Weak-side *Ala* locks onto the *segundo palo* (`x = 668, y = ±42..98`) for 14-tick velocity-compensated one-timers; ball-side *Ala* drops into the Arteta penalty-spot cutback / spill pocket (`x = 390..595, y = ±72`) with one-touch third-man square layoffs.
   - **Restitution-Exact Wall-Bank Passes & Pressure-Adaptive Kick Urgency:** Solves exact `0.5`-restitution sidewall carom passes (`find_bank_pass_point`) and relaxes `cos_align` under tight pressure (`opp_close < 62`) so we win 50/50 kick-tempo battles (`79.22 vs 78.50` kicks/half).
3. **Rebound Engineering & Physics xG Shot Gate:**
   - **True Flight-Time vs. GK-Reach Shot Gate:** Replaced naive corner shooting with an exact `t_goal` vs. `REACH_RADIUS` check, eliminating wasted long shots from `x = 160..420` and instead driving through the ball (`carry-to-rocket`) to stack ball velocity (`7.0+ u/tick`).
   - **Shot-for-Rebound + Dual-Zone Box Crashing:** Whenever `>= 1` *Ala* is in the box (`bx > 360`), fires far-corner drives (`rebound_shot_ok`) to force GK parries while both *Alas* crash dual zones (`attack_shot_live` at `bvx > 1.48`: far post + spill zone).
   - **Sweet-Spot 5-Candidate Goal Scanner (`±79.6, ±53.2, 0.0`):** Targets wide-of-GK pockets that never clip the `8`-unit goalposts while maintaining `6,000–9,400 ticks/sec` throughput.

---

## 3. Research & Web Search Sources

All **4 pre-season web searches** (`4 / 20` allowed) directly translated into concrete code mechanisms in `bot.py`:

| # | Search Query | Key Concepts & Sources | Direct Code Implementation in `bot.py` |
| :-: | :--- | :--- | :--- |
| 1 | `Pep Guardiola Mikel Arteta breaking down low block half space cutbacks positional play 3-2-5 tactics` | *The Bench View Soccer* — 3-2-5 shape, half-space overloads to dislocate compact blocks, byline/half-space cutbacks into the vacated penalty spot | Half-space carry/drag (`y = ±145`), Arteta penalty-spot cutback pocket (`x = 390..595, y = ±72`), `+3.4/+4.5` cutback pass bonuses |
| 2 | `soccer futsal rebound engineering shot for rebound second ball box crashing goalkeeper parry tactics` | *East York Soccer*, futsal GK parry mechanics — driven far-corner shots to force cross-box parries, dual-zone box crashing, one-touch redirection | `rebound_ready` / `rebound_shot_ok`, `rebound_bias` in `best_goal_shot`, dual-zone `attack_shot_live` crashing (far post + spill zone), velocity-compensated one-timers |
| 3 | `Guardiola Arteta rest defense 2-3 3-2 counter pressing preventing transition counter attacks` | *Spielverlagerung*, *Total Football Analysis*, *The Mastermind Site* — prophylactic central marking, asymmetric rest-defense behind the ball | *Fixo* counter-prevention cap (`x <= 135`, scoreline-adaptive `85/245`), `danger_opp` shadowing, compact half-space *Ala* tuck (`±92`) |
| 4 | `futsal 5v5 beating low block lateral goalkeeper displacement far post tap in wall pass third man` | *FIFA Training Centre*, *SportSessionPlanner*, *Soccer Indiana* — lateral GK arc displacement, 1-2 wall passes, blind-side third-man runs to the far post | `cross_box_tapin` (`|lead_y - opp_gk[1]| > 52`), `find_bank_pass_point` (`0.5` restitution), *Ala* one-touch third-man square layoff in the box |

---

## 4. Round-by-Round Scouting Adjustments & Measured Impact

Every between-round window enforced strict Red/Blue GD gatekeeping (`<= 2` searches, `<= 40` simulated halves, `0` faults verified):

| Window | Next Opponent | Scouting Findings | Action Taken (`bot.py`) | Validation Gate Result (All `0` Faults) | Next-Round Measured Outcome |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Pre-MD2** | `RicochetArenaFC` (`team_07`) | Held `51.1%` poss with wall-carom attacks, lost `2–4` to `Atletico CortoMuso` on counters (`avgBallX +216` in `0–1` loss) | **Shipped `v7`:** Extended `TRAJ_TICKS: 58 → 62`, widened Fixo anti-board slot guard (`-255 / ±165`), boosted vertical breakaway bonus (`+1.45 → +1.70`) | Self-play vs `v6`: `3–14–3 [3–4]`; vs `DasherboardDynamo`: **`7W–11D–2L [8–2]`** (`6–0` Blue) (`40/40` halves) | **Won MD2 `2W–7D–1L [3–2]`** → **Seed #1 (6 pts)** |
| **Pre-MD3** | `KaiserSweepFC` (`team_06`) | Lower kick tempo (`71.3–72.4/half`), sweeper-keeper / high line; lost `0–3` to `RealSpecialismo` despite `+32.5` `avgBallX` | **Shipped `v8`:** Tightened `opp_gk_off_line` (`pitch_hw - 120 → -105`, full-team clear-lane check `< 0.30`) & rushing-GK tap-in bonus (`-110 → -92`, `+1.65`) | Self-play vs `v7`: **`4W–12D–4L [4–4]`**; vs `BavariaSweeperFC`: **`6W–12D–2L [6–2]`** (`4–0` Blue) (`40/40` halves) | **Won MD3 `2W–7D–1L [3–2]`** (`51.4%` poss, `81.5` k/h) → **Seed #1 (9 pts)** |
| **Pre-MD4** | `BayerRheingold05` (`team_05`) | Seed #8 (`1 pt`, `4 GF / 10 GA`), lost poss in all 3 MDs (`44–49%`), high wingback pushes | **Kept `v8` unchanged** (avoiding over-tuning a `3–0–0` build) | Verified vs `BayerWerkself13`: `3W–12D–5L [6–6]` (`8,165+` ticks/sec, `20/40` halves) | **Lost MD4 `0W–6D–4L [0–4]`** (sole tournament loss; won poss `51.1%` & kicks `79.8 vs 77.1`) |
| **Pre-MD5** | `IberiaPaloFS` (`team_04`) | Wins poss every MD (`51.8–56.0%`) while sitting deep (`avgBallX -44..-72`); Iberian *segundo palo* transitions | **Tested `v9` → REJECTED & REVERTED to `v8`:** Widened *Flotar* (`bx < -30, ox < -60`) & tightened defensive `arrive_tau` | Self-play vs `v8`: `1W–17D–2L [1–2]`; vs `InterVelascoFS`: `2W–14D–4L [2–5]` — **failed gate, reverted** (`40/40` halves) | **Won MD5 `4W–6D–0L [5–1]`** → **Reclaimed Seed #1 & Clinched Playoffs!** |
| **Pre-MD6** | `AlbionBlitz FC` (`team_03`) | League-best `18 GF` (`79–81` k/h) De Zerbi blitz, but `14 GA` and lost to compact defenses | **Kept `v8` unchanged** | Verified vs `Albion Bait FC`: **`7W–12D–1L [7–1]`** (`5–0` Red, `2–1` Blue, `20/40` halves) | **Drew MD6 `1W–8D–1L [1–1]`** (held #1 attack to `0.050 GA/half`, `+39.86` `avgBallX`) |
| **Pre-MD7** | `Atletico CortoMuso` (`team_02`) | Seed #2 (`11 pts`), compact low-block counter-attacker (`avgBallX -11..-59`), coming off `1–5` loss to `IberiaPaloFS` | **Kept `v8` unchanged** (purpose-built low-block destroyer) | Verified vs `AtleticoCholismo`: `2W–15D–3L [2–3]` (`20/40` halves) | **Won MD7 `3W–6D–1L [4–2]`** → **Won Group Stage as Seed #1 (16 pts)!** |
| **Pre-SF1** | `AlbionBlitz FC` (`team_03`) | Rematch of MD6 (`1–1`, `+39.86` `avgBallX` for us); conceded `5` to `RealSpecialismo` in MD7 (`20 GA` total) | **Kept `v8` unchanged** | Verified vs `Albion Bait FC` (seed 9701): **`5W–12D–3L [5–3]`** (`3–2` Red, `2–1` Blue, `20/40` halves) | **Won SF1 `[Agg 5–4]`** (clutched `2–0` Blue in Match 10, `61.4%` poss) |
| **Pre-Final** | `Atletico CortoMuso` (`team_02`) | Survived double-TB SF2 (`3–2`, `avgBallX -47.7` in decider); we beat them `4–2` in MD7 | **Kept `v8` unchanged** (avoiding `tournament_v1` Final over-tuning trap) | Verified vs `AtleticoCholismo` (seed 9901): `1W–16D–3L [1–4]`, `8,583–9,385` ticks/sec (`20/40` halves) | **WON CHAMPIONSHIP FINAL `1W–9D–0L [1–0]`** (20/20 clean sheets, `+28.78` `avgBallX`) |

---

## 5. What Strategies Worked (and Why)

1. **True Physics xG Shot Gate + Rebound Engineering + Half-Space Drag (Cracking Elite Low Blocks):**
   - Early in pre-season (`v1`), naive corner shooting from `x = 160..420` produced `0` goals in `40` halves against `AtleticoCholismo` and `BavariaSweeperFC`. Switching to an exact `t_goal` vs. `REACH_RADIUS` shot gate paired with **Half-Space Carry/Drag**, **Velocity-Stacked Carry-to-Rockets**, and **Rebound-Engineered Far-Corner Drives** immediately transformed our attack — allowing us to beat `Atletico CortoMuso` **`4–2`** in MD7 and **`1–0`** in the Final while dominating territory (`+31.44` and `+28.78` `avgBallX`).
2. **Championship-Grade Rest-Defense (`0.100 GA/half`, 20/20 Final Clean Sheets):**
   - Keeping our Portero strictly capped (`<= 48` deep, `<= 70` midfield) and locking our *Fixo* strictly behind `x <= 135` (tightening to `x <= 85` when protecting late leads) produced **163 clean-sheet halves in 180 (`90.6%`)** — including shutting out `Atletico CortoMuso` across **all 20 halves of the Championship Final** and holding `22`-goal `AlbionBlitz FC` to `1` goal in `20` MD6 halves.
3. **Disciplined Surgical Adjustments & Strict GD Gatekeeping:**
   - Our two shipped upgrades (`v7` anti-carom before MD2, `v8` anti-sweeper-keeper before MD3) both passed validation and delivered immediate `3–2` series wins. Equally important, **rejecting and reverting `v9` before MD5** after it failed self-play (`1–2`) directly preceded our biggest win of the tournament (`5–1` over `IberiaPaloFS`) and our unbeaten `3–1–0` run to the title.
4. **Zero-Fault Hot-Loop Performance:**
   - Binding math/physics constants as default-argument locals, using a 5-candidate sweet-spot goal scanner, and avoiding per-tick allocations kept throughput at `6,000–9,400 ticks/sec` with **`0` faults across all 180 tournament halves** and all `600` pre-season/between-round evaluation halves.

---

## 6. What Strategies Led to Unfavorable Results (and Why) + Lessons for `tournament_v3`

1. **MD4 Shutout Loss (`0–4` vs `BayerRheingold05`) — Vulnerability to High-Press Midfield Turnovers:**
   - Our lone loss of the entire tournament came in MD4 (`0W–6D–4L [0–4]` vs `BayerRheingold05`) despite winning possession (`51.10%`) and kicks (`79.80 vs 77.10`). Notice that in MD1–MD4 our canonical `avgBallX` was negative (`-3.3` to `-27.2`), and in MD4 our `v8` `opp_gk_off_line` (`pitch_hw - 105`) occasionally fired early medium-range shots into a retreating midfield while leaving our high *Alas* caught ahead of the ball on fast vertical counters.
2. **Single-Goal Margins & Red/Blue Half Variance:**
   - While our Blue side was dominant (`10W–71D–9L [14–9]`, including `3–0` in MD1, `2–0` in SF1 Match 10, and `1–0` in the Final), we had several `0–0` Red stretches (MD1 `0–2`, MD4 `0–3`, MD6 `0–1`, Final `0–0`) where kickoff possession didn't convert into an early territorial advantage.
3. **Why `v9` Regressed (Over-Pulling Weak-Side *Ala* Deep):**
   - Expanding `far_post_threat` up to `bx < -30, ox < -60` pulled our weak-side *Ala* out of counter-attacking position too early, costing us transition goals without reducing GA (`1–2` in self-play, `2–5` vs `InterVelascoFS`).

### Concrete Lessons for `tournament_v3`
1. **Explicit 2-Touch "Wall-Pass & Third-Man" Sequence State:** Track when Primary passes to a wing *Ala* (`mem.last_pass_tick`, `mem.passer_slot`) so the receiving *Ala* immediately evaluates a 1-touch square/return layoff to the third runner before the opponent's *Fixo* can shift.
2. **Adaptive Kickoff Set-Piece Library:** Add 2–3 verified kickoff routines (e.g., short drop-layoff to *Fixo* → immediate diagonal switch to a full-speed weak-side *Ala*) to convert Red kickoff possession into higher early-half `avgBallX` and goals.
3. **Opponent-Aware `opp_gk_off_line` Calibration:** Track the opponent GK's rolling average X-depth per match (`mem.opp_gk_avg_depth`); only activate aggressive long-range sweeper punishment (`pitch_hw - 105`) against confirmed sweeper-keepers (`avg_depth > 85`), keeping `pitch_hw - 125` against orthodox keepers to eliminate wasted shots like in MD4.
4. **Deliberate 1-Bounce Endline/Sideline Carom Shots:** Extend `best_goal_shot` in the final third (`bx > 420`, `shot_blk > 0.55`) to explicitly scan 1-bounce sideline bank-shot trajectories into the far corner when straight lanes are sealed.
