# Tournament v2 Coaching Postmortem — `RealSpecialismo` (`team_08`)

**Final Finish:** **Semifinalist (Top 4 · Seed #2 in Group Stage)** — Finished **Seed #2** in the 8-team Round-Robin (`11 pts`, `3W–2D–2L` in Matchdays, `20 GF / 14 GA`, **league-best `+6 GD`**, **tied-#1 defense**), before falling to `Atletico CortoMuso` (`team_02`) **`2–3` in a double sudden-death tiebreaker (`tb=2`)** in Semifinal 2.  
**Bot File:** [`bots/tournament_v2/team_08/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_08/bot.py) (Pure Python stdlib heuristic, **`0` IPC faults** across all 164 official tournament halves).

---

## 1. Tournament Result & Telemetry Summary

Across **7 Matchdays (70 two-half matches / 140 halves)** plus **Semifinal 2 (12 two-half matches / 24 halves)** — **82 two-half matches / 164 total halves** — `RealSpecialismo` posted **`17W–51D–14L` (`22 GF – 17 GA`, `+5 GD`, `0.104 GA/half`, `0` faults)**.

*(Canonical `avgBallX` is oriented in `RealSpecialismo`'s attacking direction: positive = opponent half, negative = own half.)*

| Round | Opponent | Series Outcome | Match Record (`W-D-L [GF-GA]`) | Red Split (`GF-GA`) | Blue Split (`GF-GA`) | Avg Poss | Kicks/Half (Us vs Opp) | Canonical `avgBallX` | Faults |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **MD 1** | `team_01` **HalfSpaceCityFC** | Loss (`0 pts`) | `1W–7D–2L [2–3]` | `0–3` | `2–0` | `50.19%` | `78.65` vs `78.55` | `+3.33` | `0` |
| **MD 2** | `team_06` **KaiserSweepFC** | **Win (`3 pts`)** | **`3W–7D–0L [3–0]`** | `2–0` | `1–0` | `51.16%` | `77.25` vs `72.40` | `-32.46` | `0` |
| **MD 3** | `team_04` **IberiaPaloFS** | **Win (`3 pts`)** | **`2W–7D–1L [3–1]`** | `2–1` | `1–0` | `48.23%` | `73.05` vs `76.80` | `+72.44` | `0` |
| **MD 4** | `team_02` **Atletico CortoMuso** | Loss (`0 pts`) | `2W–5D–3L [2–3]` | `1–2` | `1–1` | `48.26%` | `79.25` vs `75.70` | `+59.45` | `0` |
| **MD 5** | `team_07` **RicochetArenaFC** | Draw (`1 pt`) | `2W–6D–2L [3–3]` | `1–1` | `2–2` | `50.22%` | `80.40` vs `76.55` | `+20.85` | `0` |
| **MD 6** | `team_05` **BayerRheingold05** | Draw (`1 pt`) | `1W–8D–1L [2–1]` | `0–1` | `2–0` | `50.65%` | `79.25` vs `78.40` | `+38.26` | `0` |
| **MD 7** | `team_03` **AlbionBlitz FC** | **Win (`3 pts`)** | **`4W–4D–2L [5–3]`** | `4–3` | `1–0` | `49.74%` | `80.10` vs `78.75` | `+53.50` | `0` |
| **Group Total** | **7 Opponents (Seed #2)** | **`3W–2D–2L (11 pts)`** | **`15W–44D–11L [20–14]`** | **`10–11`** | **`10–3`** | **`49.78%`** | **`78.28` vs `76.74`** | **`+30.77`** | **`0`** |
| **Semifinal 2** | `team_02` **Atletico CortoMuso** | Loss (`TB2`) | `2W–7D–3L [2–3]` | `1–1` | `1–2` | `50.88%` | `78.96` vs `75.83` | `+63.18` | `0` |
| **GRAND TOTAL** | **82 Matches (164 Halves)** | **Semifinalist** | **`17W–51D–14L [22–17]`** | **`11–12`** | **`11–5`** | **`49.94%`** | **`78.38` vs `76.61`** | **`+35.51`** | **`0`** |

### Key Telemetry Highlights
- **Elite Blue-Side Fortress:** Across all 82 Blue halves in the tournament, `RealSpecialismo` went **`11 GF – 5 GA` (`+6 GD`, `0.061 GA/half`)**, including **0 GA in all 10 Blue halves** vs `HalfSpaceCityFC` (MD1), `KaiserSweepFC` (MD2), `IberiaPaloFS` (MD3), `BayerRheingold05` (MD6), and league-leading attack `AlbionBlitz FC` (MD7)!
- **Sustained High Tempo & Territorial Dominance:** We out-kicked our opponents in **7 of 8 rounds** (`78.38 vs 76.61 k/h`, peaking at `80.4 k/h` vs `RicochetArenaFC` and `80.1 k/h` vs `AlbionBlitz FC`) and posted positive canonical territory in **7 of 8 rounds** (`+35.51` mean `avgBallX`, including `+63.18` in Semifinal 2).
- **Semifinal 2 Double-Tiebreaker Margin:** Regulation finished deadlocked `2W–6D–2L [2–2]` (wins in M4 Blue `0–1` and M7 Red `1–0`; losses in M5 Blue `1–0` and M9 Red `0–1`), Tiebreaker 1 (M11) ended `0–0`, and Tiebreaker 2 (M12) was decided by a single `0–1` Blue counter-attack (`avgBallX = +47.7` in our attacking half).

### Budget Usage Audit
- **Pre-Season:** `6 / 20` web searches · `366 / 400` simulated 3-minute halves (`v1`–`v5`).
- **Between-Round Windows (7 cycles: Pre-MD2 through Pre-SF):** `3 / 14` web searches · `240 / 280` simulated halves (`40` Pre-MD2, `40` Pre-MD3, `40` Pre-MD4, `40` Pre-MD5, `20` Pre-MD6, `20` Pre-MD7, `40` Pre-SF).

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`RealSpecialismo` was engineered as an **Ancelotti / Mourinho Hybrid — Pragmatic Tournament Tactician & Set-Piece Specialist**, built on a championship-grade 1-2-1 Diamond defensive floor and pioneering four untapped `tournament_v2` meta layers:

1. **Dedicated Phase-Aware Kickoff Set-Piece Engine (`state["phase"]`):**
   - Explicitly detects `our_kickoff` (`phase == 0` Red / `phase == 1` Blue) and `opp_kickoff` rather than treating kickoff as open play.
   - Rotates **3 physics-verified `our_kickoff` routines** (seeded deterministically with jitter so single-match fixtures rotate across all 3):
     - *Routines 0 & 1:* Unpressable own-half short diagonal layoffs (`aim = (-15, ±135)`) to an Ala positioned at `(-45, ±135)`, triggering a synchronized weak-side Ala diagonal sprint (`post_kickoff_ticks = 35`) into the opposite half-space.
     - *Routine 2:* Sidewall bank-blitz off the top board (`aim = (115, -(pitch_hh - br))`) into the sprinting touchline Ala's stride while the opposite Ala holds midfield balance.
   - Pairs with an aggressive **`opp_kickoff` Anti-Kickoff Wall** (`Primary` hugging `-114` on the kickoff circle edge with `arrive_tau = 2.0`, compact `Alas` at `(-122, ±122)`, `Fixo` at `(-245, 0)`), which powered our **`11–5` (`0.061 GA/half`)** Blue-side record.
2. **True Scoreline & Clock-Adaptive Game-State Manager (`state["scores"]`, `state["tick"]`):**
   - Reads exact `scores[team]` and `rem_ticks = 10800 - tick` (fixing `v1` `SpecialOneFC`'s `state.get("score")` bug) to shift across 4 tactical gears:
     - `LOCKDOWN_LATE` (`lead >= 1`, `<30s`): ultra-compact Mourinho low-block (`Fixo <= -45`), corner-pin time management in opponent corners, deeper Portero caps (`<=46` deep / `<=64` midfield), and weak-side Ala midfield shield.
     - `PROTECT_LEAD` (`lead >= 1`, `<80s` or `lead >= 2`): tightened `Fixo <= 45`, narrower defensive Ala tuck (`±78`), deeper block shift (`-45`).
     - `CHASE_TRAIL` / `DESPERATE_CHASE` (`trail >= 1`, `<90s` / `<40s`): Ancelotti comeback mode unlocking `Fixo` as a late-surging box trailer (`265` / `395`), earlier shooting zone (`bx > 120`), and deeper weak-side runs (`bx + 325`).
3. **Championship-Grade 1-2-1 Diamond + Angle-Bisector Portero:**
   - **Portero (`gk_slot`, hysteresis `-165`):** Exact goalpost angle-bisector positioning with anti-dasherboard depth caps (`<=50` deep, `<=72` midfield), `58`-tick wall-bounce trajectory shot interception (`e=0.5`), and lane-aware box clearance biasing toward the open flank when unpressured.
   - **Fixo (`fixo_slot`):** Balanced rest-defense cap (`x <= 130`), anti-counter lurker guarding, deep low-block shot screen, `prim_beaten` cover-step (`f_tti <= 14`), and anti-board slot guard (`bx < -280, |by| > 175`).
   - **Alas (`ala_top`, `ala_bot`):** Defensively execute touchline traps (`trap_active`), `±92` half-space tucking, and active `far_post_threat` marking. Offensively execute fast far-post runs (`arrive_tau = 4.6`), conditional penalty-spot cutbacks (`bx > 430`, strong control), and **dual-zone rebound crashing** (weak-side far post + ball-side GK spill zone).
4. **Pressure-Adaptive 1-Touch Tempo & Low-Block Breakers:**
   - Dynamic pressure-scaled `cos_align` kick gates (`0.72–0.78` under `high_press` vs `0.86–0.91` unpressured), eliminating `SpecialOneFC`'s low-tempo hovering (`63 k/h`) and sustaining **`78.4 k/h`** across the tournament.
   - Exact kinematic `gk_reach` shot filtering paired with momentum-stacked `rocket_corner` triggers (`v_mag >= 6.1`), `rebound_shot` triggers when `box_crashers >= 1`, anti-sweeper-keeper early punishment (`opp_gk_off_line < pitch_hw - 108`, `opp_gk_rushing < pitch_hw - 95`), velocity-compensated Ala one-timers, **relational 1-touch cross-box Ala layoffs**, indoor wall-bank passes (`e=0.5`), and end-wall far-post wraps.

---

## 3. Research & Web Search Sources

Total web searches used: **9** (6 pre-season out of 20 allowed + 3 between-round out of 14 allowed). Every search translated directly into concrete mechanics:

| Phase | Search Query | Key Sources / Concepts Used | Direct Implementation in `bot.py` |
| :---: | :--- | :--- | :--- |
| Pre | `Carlo Ancelotti Real Madrid pragmatic transition tactics relational football box overloads counter attack` | *Total Football Analysis*, *Tactically Speaking*, *Holding Midfield* — bulletproof rest-defense + vertical transitions + late box overloads | `Fixo <= 130` rest-defense, `+1.35` vertical transition bonus, late-surging `Fixo` in `chase_trail`, dual box-crashers |
| Pre | `Jose Mourinho game state management protecting 1-0 lead low block time wasting corner pin tactics` | *Coaches' Voice*, *akhan.me* — hyper-compact late low-block, scoreboard-as-presser, opponent corner-pinning | `PROTECT_LEAD` & `LOCKDOWN_LATE` (`Fixo <= -45`, `±78` Ala tuck, opponent corner-pin in final 30s) |
| Pre | `futsal 5v5 kickoff set piece routines plays diagonal layoff fake shot immediate goal tactics` | *Soccer Indiana*, *Sport Session Planner* — unpressable diagonal layoff + weak-side blindside sprint | 3-routine `our_kickoff` engine (`(-15, ±135)` own-half diagonal layoffs + sidewall bank-blitz + `post_kickoff_ticks`) |
| Pre | `futsal breaking down compact low block one touch layoff third man combination far post rebound tactics` | *TacticsBoard*, *Total Football Analysis* — 1-touch pivot/Ala layoffs, far-post blindside runs, spill-zone rebounds | Relational 1-touch cross-box Ala layoffs, dual-zone rebound crashing, `rebound_shot` trigger |
| Pre | `indoor soccer arena wall bank shot rebound generation tactics beating angle cutting goalkeeper` | *Active.com*, indoor coaching breakdowns — far-post wrap caroms off end-walls behind angle-cutting GKs | End-wall far-post wrap (`aim = (pitch_hw - 10, ±(goal_hh + 34))`) + sidewall bank-pass solver (`e=0.5`) |
| Pre | `futsal escaping deep press pin in goalkeeper distribution sideline outlet clear tactics` | *FIFA Training Centre*, *Iarregui Futsal*, *MisterFutbol* — pre-scanning open sideline outlets instead of central clears | Lane-aware GK box approach bias + deep-pin open-sideline relief clears (`top_c_blk` vs `bot_c_blk`) |
| Pre-MD2 | `how to beat patient sweeper keeper build up high tempo transition early long shot far post cutback futsal soccer` | *EverybodySoccer*, *Elite Soccer Coaching*, *Sparkle Soccer Academy* — early shots into empty nets + instant square cutbacks vs rushing GKs | `v6` tightened `opp_gk_off_line` (`pitch_hw - 108`), `opp_gk_rushing` (`-95`), `+1.7` tap-in bonus, `abs(by) > 42` cutback |
| Pre-MD3 | `how to defend Spanish futsal 3-1 pivot segundo palo far post tap in counter attack transition tactics` | Futsal coaching breakdowns — goal-side diagonal recovery on *segundo palo* runners + vertical counters | Tested in `v7` candidate (`bx < 40` early `far_post_threat`), rejected on strict self-play gate |
| Pre-MD4 | `how to beat Allegri Corto Muso Simeone low block counter attack rest defense diagonal switch cutback tactics` | *Coaches' Voice*, *The Mastermind Site*, *FIFA Training Centre* — 3+2 rest-defense, accordion switches, volume zone-14 shots | Tested in `v7_md4` candidate (`+0.85` attacking-third switch + `Fixo <= 118`), rejected on opponent-archetype gate |

---

## 4. Round-by-Round Scouting Adjustments & Measured Impact

Every between-round cycle followed strict Red/Blue GD gatekeeping against both self-play and the upcoming opponent's `tournament_v1` stylistic proxy (`0` faults verified on both sides):

| Cycle | Next Opponent | Scouted Signal | Candidate Tested | Validation Gate (`--jitter 15`) | Shipped? | Next-Round Outcome |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| **Pre-MD2** | `KaiserSweepFC` (`team_06`) | Low-tempo (`71.25 k/h`) sweeper-keeper; conceded when pushed up (`+106` avgX); our MD1 `match_id==0` locked kickoff to Routine 1 | **`v6`:** `opp_gk_off_line` `-125→-108`, `opp_gk_rushing` `-95`, `+1.7` tap-in bonus, `abs(by)>42` cutback, jitter-seeded 3-routine kickoff rotation | Self-play vs `v5`: **`5W–11D–4L [6–5]` (+1 GD)**; vs `BavariaSweeperFC` (20h): **`4W–16D–0L [4–0]` (+4 GD, 20/20 CS)** | **YES (`v6`)** | **WIN `3W–7D–0L [3–0]`** (20/20 clean sheets, 14-kick early strike in M1 H1!) |
| **Pre-MD3** | `IberiaPaloFS` (`team_04`) | `55%` possession futsal rotation; lost MD2 `1–4` to `AlbionBlitz` on vertical counters | `v7_md3`: earlier midfield `far_post_threat` (`bx<40, ox<-55`) + `+0.45` breakaway counter bonus | vs `InterVelascoFS` (20h): `5W–13D–2L [6–3]`; **Self-play vs `v6`: `2W–15D–3L [2–3]` (-1 GD)** | **NO (Kept `v6`)** | **WIN `2W–7D–1L [3–1]`** (`+72.44 avgBallX`, 1 GA in 20 halves!) |
| **Pre-MD4** | `Atletico CortoMuso` (`team_02`) | Deep *Corto Muso* low-block (`avgBallX` `-11` to `-46`); 7 of 8 goals on counters | `v7_md4`: `+0.85` attacking-third accordion switch (`bx>=260`) + `Fixo <= 118` | Self-play vs `v6`: `3W–16D–1L [3–1]`; **vs `AtleticoCholismo` (20h): `2W–15D–3L [3–5]` (-2 GD)** | **NO (Kept `v6`)** | Loss `2W–5D–3L [2–3]` (`+59.45 avgBallX`, `79.25 vs 75.7 k/h`) |
| **Pre-MD5** | `RicochetArenaFC` (`team_07`) | High-event carom offense (`13 GF / 16 GA`), `51%+` poss in all 4 MDs | **`v7`:** `TRAJ_TICKS: 58→62` + widened Fixo anti-board slot guard (`bx<-220, \|by\|>160`) | Self-play vs `v6`: **`3W–16D–1L [3–1]` (+2 GD)**; vs `DasherboardDynamo` (20h): **`6W–13D–1L [6–1]` (+5 GD)** | **YES (`v7`)** | **DRAW `2W–6D–2L [3–3]`** (`80.4 vs 76.55 k/h`, `+20.85 avgBallX`) |
| **Pre-MD6** | `BayerRheingold05` (`team_05`) | Alonso 3-2-5 half-space press (`4–0` vs HalfSpaceCity in MD4), `13 GA` behind wing-backs | Benchmarked `v7` directly vs `BayerWerkself13` (20h) | vs `BayerWerkself13`: **`4W–14D–2L [4–2]` (+2 GD, 0 faults)** | **Kept `v7`** | **DRAW `1W–8D–1L [2–1]`** (outscored Bayer `2–1`, `+38.26 avgBallX`) |
| **Pre-MD7** | `AlbionBlitz FC` (`team_03`) | League-best `19 GF`, `80 k/h` bait-the-press transitions, `15 GA` | Benchmarked `v7` directly vs `Albion Bait FC` (20h) | vs `Albion Bait FC`: **`4W–15D–1L [5–2]` (+3 GD, Red `3–1`, Blue `2–1`)** | **Kept `v7`** | **WIN `4W–4D–2L [5–3]`** (0 GA in 10 Blue halves → **Seed #2!**) |
| **Pre-SF 2** | `Atletico CortoMuso` (`team_02`) | Rematch vs low-block counter-attacker (`9 GA` in MD6–MD7); paired A/B exposed MD5's widened Fixo trigger hurting vs low blocks | **Reverted MD5 carom tweak (`v7` → `v6`):** `TRAJ_TICKS=58`, tight Fixo slot guard (`bx<-280, \|by\|>175`) | Paired `seed 9811` vs `AtleticoCholismo` (20h): `v7` `1–6` → **`v6` `3–6` (`+2 GD` paired-seed gain, Blue `0–3 → 2–3`)** | **YES (`v6`)** | **SF 2 `2W–7D–3L [2–3]` (`tb=2`)** (`+63.18 avgBallX`, `50.88%` poss, `78.96 vs 75.83 k/h`) |

---

## 5. What Strategies Worked (and Why)

1. **The Anti-Kickoff Wall + Blue-Side Defensive Fortress (`11–5`, `0.061 GA/half` across 82 Blue halves):**
   - Explicitly recognizing `opp_kickoff` via `state["phase"]` and posting `Primary` aggressively at `(-114, clamp(by*0.35, -28, 28))` (`arrive_tau = 2.0`) with compact `Alas` (`-122, ±122`) and `Fixo` (`-245, 0`) completely neutralized opponent kickoffs. Combined with `Fixo <= 130` rest-defense, `prim_beaten` cover-step, and `far_post_threat` marking, we kept **50 clean sheets across our 50 Group-Stage Blue halves vs HalfSpaceCity, KaiserSweep, IberiaPalo, BayerRheingold, and AlbionBlitz**!
2. **Surgical Pre-MD2 Anti-Sweeper-Keeper Patch (`v5` → `v6`):**
   - Tightening `opp_gk_off_line` to `pitch_hw - 108` and `opp_gk_rushing` to `pitch_hw - 95` with jitter-seeded 3-routine kickoff rotation turned `KaiserSweepFC` into a **`3–0` (20/20 clean-sheet)** demolition and powered back-to-back Matchday wins (`3–0` MD2, `3–1` MD3).
3. **Strict Self-Play & Opponent-Archetype Gatekeeping:**
   - Rejecting `v7_md3` (`-1 GD` self-play) and `v7_md4` (`-2 GD` vs `AtleticoCholismo`), keeping `v7` unchanged when it already beat `BayerWerkself13` (`4–2`) and `Albion Bait FC` (`5–2`), and running a paired-seed A/B before Semifinal 2 kept our build consistently at **#1 GD (`+6`)** and **`0` IPC faults** across all 164 halves (`4,100–8,470 ticks/sec`).
4. **Solving `SpecialOneFC`'s Tempo Bottleneck:**
   - Replacing `v1` `SpecialOneFC`'s hovering offset and rigid `0.83–0.90` kick gates with pressure-adaptive `cos_align` (`0.72–0.78` under press) lifted kick tempo from `63.1 k/h` to **`78.38 k/h`**, winning the kick battle in 7 of 8 rounds and powering our `20 GF` Group Stage (including `5–3` vs `AlbionBlitz FC`).

---

## 6. What Strategies Led to Unfavorable Results (and Why) + Lessons for `tournament_v3`

1. **Red-Side Counter-Attack Vulnerability Against Elite Low Blocks (`11–12` Red vs `11–5` Blue):**
   - While our Blue side was nearly impenetrable (`11–5`), our Red side finished `-1 GD` (`11–12`) — including `0–3` on Red vs `HalfSpaceCityFC` in MD1 and `1–2` on Red vs `Atletico CortoMuso` in MD4.
   - *Why:* When `RealSpecialismo` dominates territory (`+59.45 avgBallX` in MD4, `+63.18` in SF 2), our `our_kickoff` weak-side burst (`post_kickoff_ticks = 35`) and high pressing line occasionally leave a single vertical seam behind our ball-side Ala when a final-third pass is intercepted.
2. **Territorial Dominance Without Enough Low-Block Conversion in Semifinal 2 (`+63.18 avgBallX`, `2–3` in `tb=2`):**
   - Across both MD4 (`+59.45 avgBallX`, `2–3`) and Semifinal 2 (`+63.18 avgBallX`, `50.88%` poss, `78.96 vs 75.83 k/h`, `2–3` in Double TB) against `Atletico CortoMuso`, we **dominated territory, possession, and kicks**, yet scored only **4 goals in 44 halves (`0.091 GF/half`)** against their parked low block while conceding **6 transition goals**.
   - *Why:* Against an ultra-compact low block with a disciplined angle-bisector GK, straight-line passes and single rebound shots still get screened out at `bx = 340..460`. Our `v6` lacked a true **2-touch third-man wall-pass combination** where a pinned Ala immediately bounces the ball back to an arriving **second-wave shooter** (`Fixo` or trailing `Primary`) with a momentum-stacked `7.5+ u/tick` one-timer.
3. **Why `v7` Regressed vs Low Blocks (Paired-Seed Lesson):**
   - Widening the Fixo anti-board slot guard from `bx < -280, |by| > 175` to `bx < -220, |by| > 160` worked brilliantly against `DasherboardDynamo` (`6–1`), but hurt by `-2 GD` against `AtleticoCholismo` because pulling Fixo into a board-guard posture at `bx = -220` briefly opened central vertical passing lanes.

### Actionable Lessons for `tournament_v3`
1. **True 2-Touch Third-Man "Bounce-and-Blast" Against Low Blocks:** When `Primary` drives into a compact low block (`bx > 360, shot_blk > 0.45`) and passes to a marked `Ala` near the corner/byline, program the `Ala` to execute an immediate **velocity-compensated pullback** to the penalty-spot runner (`bx - 120, y * 0.2`) for a `7.5+ u/tick` moving one-timer before the low block can reset.
2. **Tighten Red-Side Rest-Defense Parity:** Mirror our Blue-side `0.061 GA/half` compactness on Red by reducing `post_kickoff_ticks` from `35` to `20` and enforcing a strict `fixo_cap <= 115` whenever we hold sustained attacking territory (`bx > 280` for `> 120` consecutive ticks) so prolonged camp-ins against *Corto Muso* low blocks never gift a single counter-attack.
3. **Opponent-Adaptive Pre-Match Profile Selection:** In a round-robin + knockout format, maintain two strictly validated, zero-fault defensive profiles — a **Compact Central Shell (`v6`)** for low-block counter-attackers and an **Anti-Carom Board Shell (`v7`)** specifically for indoor-ricochet opponents — rather than trying to force one Fixo trigger to cover both.
4. **Dedicated Low-Block Finishing Harness:** Track **final-third box entries, cross-box tap-ins attempted, and GK-displacement distance** in pre-season sparring against `AtleticoCholismo` so `v3` pushes low-block scoring from `~0.10 GF/half` to `>0.25 GF/half` while preserving our `<=0.08 GA/half` championship defensive floor.
