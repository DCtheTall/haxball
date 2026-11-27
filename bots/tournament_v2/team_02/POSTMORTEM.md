# Tournament v2 Coaching Postmortem — `Atletico CortoMuso` (`team_02`)

**Final Placement:** **Runner-Up (2nd of 8)** — Group Stage **Seed #3** (`11 pts`, `3W–2D–2L`), **Semifinal 2 Winner** (`3W–7D–2L [3–2]` in Double Sudden-Death Tiebreaker vs Seed #2 `RealSpecialismo`), **Championship Final Runner-Up** (`0W–9D–1L [0–1]` vs Seed #1 `HalfSpaceCityFC`).  
**Bot File:** [`bots/tournament_v2/team_02/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v2/team_02/bot.py) (Pure Python 3 stdlib heuristic · **0 IPC faults across all 184 tournament halves**).

---

## 1. Tournament Result & Telemetry Summary

Across 7 Group Stage Matchdays (`140` halves) plus Semifinal 2 (`24` halves) and the Championship Final (`20` halves), `Atletico CortoMuso` played **92 two-half matches (184 halves total)** with **0 faults**, posting **`17W–56D–19L [19 GF – 21 GA]` (`0.114 GA/half`)** overall — and peaking in the Playoffs with **41 clean sheets in 44 knockout halves (`0.068 GA/half`, 93.2% clean-sheet rate)**, including **19 clean sheets in 20 Final halves (`0.050 GA/half`)**.

*(Canonical `avgBallX` is oriented in `Atletico CortoMuso`'s attacking direction: positive = opponent half, negative = own half.)*

| Stage | Opponent | Match Record (W–D–L) | Agg GF–GA | Kicks/Half (Us vs Opp) | Avg Poss (Us) | Canonical `avgBallX` | Notes / Outcome |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **MD 1** | `team_07` **RicochetArenaFC** | `4W–4D–2L` | **`4–2`** | `76.80 vs 78.70` | `48.92%` | `-11.06` | **Win (3 pts)** · 4 × `1–0` wins, 0 GA as Red |
| **MD 2** | `team_05` **BayerRheingold05** | `1W–8D–1L` | **`1–1`** | `77.25 vs 78.35` | `51.44%` | `-43.96` | **Draw (1 pt)** · 19/20 clean sheets |
| **MD 3** | `team_03` **AlbionBlitz FC** | `3W–5D–2L` | **`3–2`** | `78.85 vs 77.80` | `51.04%` | `-46.16` | **Win (3 pts)** · Pre-MD3 `v4_md3` debut |
| **MD 4** | `team_08` **RealSpecialismo** | `3W–5D–2L` | **`3–2`** | `75.70 vs 79.25` | `51.74%` | `-59.45` | **Win (3 pts)** · Took **Seed #1** (`10 pts`) |
| **MD 5** | `team_06` **KaiserSweepFC** | `2W–6D–2L` | **`2–2`** | `79.80 vs 77.00` | `49.06%` | `-29.57` | **Draw (1 pt)** · **Clinched Top-4 Playoffs** |
| **MD 6** | `team_04` **IberiaPaloFS** | `0W–6D–4L` | **`1–5`** | `77.40 vs 79.00` | `48.53%` | `+17.40` | **Loss (0 pts)** · First defeat (`1–5`) |
| **MD 7** | `team_01` **HalfSpaceCityFC** | `1W–6D–3L` | **`2–4`** | `77.90 vs 80.00` | `49.85%` | `-31.44` | **Loss (0 pts)** · `v4_md7` hurt Blue outlet; **Seed #3** |
| **SF 2** | `team_08` **RealSpecialismo** | `3W–7D–2L` | **`3–2`** | `75.83 vs 78.96` | `49.12%` | `-63.18` | **WIN (Double TB, `tb=2`)** · `v4_md3` restored, 22/24 CS |
| **Final** | `team_01` **HalfSpaceCityFC** | `0W–9D–1L` | **`0–1`** | `80.50 vs 79.90` | `50.48%` | `-28.78` | **Runner-Up** · 19/20 CS, out-kicked & out-possessed |
| **TOTAL** | **9 Series (184 Halves)** | **`17W–56D–19L`** | **`19–21`** | **`77.78 vs 78.77`** | **`49.95%`** | **`-32.91`** | **Runner-Up · `0` Faults (`0.114 GA/half`)** |

### Key Tournament Milestones & Telemetry Highlights
- **Unbeaten 5-Matchday Start (`3–2–0`, `11 pts`, `0.090 GA/half` across first 100 halves):** Clinched a Top-4 Playoff berth with two matchdays to spare while holding the league's #1 defense through MD5 (`9 GA` in 100 halves).
- **Semifinal 2 Double-TB Thriller (`3–2` vs `RealSpecialismo`):** Held the #2 seed to `2` goals across 24 halves (`0.083 GA/half`, `22` clean sheets), winning sudden-death `M12 H2` (`1–0` as Red, `84–81` kicks, absorbing `-47.69` `avgBallX`).
- **Razor-Thin Championship Final (`0–1` vs `HalfSpaceCityFC`):** After conceding `4` goals to `HalfSpaceCityFC` in MD7, our Pre-Final `v4_final` build held the Champion to just **1 goal across 20 halves (`0.050 GA/half`, 19 clean sheets)** — `M4 H2` (`seed 10054`, `0–1`, `85–75` kicks, `x = -35.07`) — while posting our tournament-high kick rate (**`80.50 vs 79.90 k/h`**) and winning possession (**`50.48%`**).

### Budget Usage Summary
- **Pre-Season:** `6 / 20` web searches · `340 / 400` simulated halves (`v1`–`v5` iterations + `v1` Top-4 boss gauntlet where final `v4` went `19W–72D–9L [22–12]` across 100 jittered halves).
- **Between-Round Windows (8 windows: MD2–MD7 + SF + Final):** `3 / 16` web searches · `280 / 320` simulated halves (strictly within `<=2` searches and `<=40` halves per window).

---

## 2. High-Level Soccer / Futsal Tactics Designed Around

`Atletico CortoMuso` fused **Diego Simeone's *Cholismo 2.0*** compact defensive block and vertical transitions with **Massimiliano Allegri's *Corto Muso*** scoreline-adaptive game management and **5v5 futsal GK-displacement finishing**:

1. **Championship Defensive Floor (Dynamic 1-2-1 Diamond + *Portero*):**
   - ***Portero* (Angle-Bisector GK):** Sticky hysteresis (`-165`), exact goalpost angle-bisector solver (`gk_angle_bisector_pos`) with anti-dasherboard depth discipline (`<= 50` deep, `<= 72` midfield, `-10` retreat on fast shots `bvx < -1.75`), 58-tick wall-bounce trajectory prediction (`predict_ball_trajectory`), and rapid `arrive_tau = 2.0` shot-threat diving.
   - ***Fixo* (Central Anchor & Anti-Counter Shield):** Enforces Simeone's non-negotiable counter-prevention cap (`x <= 145` neutral), anti-dasherboard slot guard (`bx < -280, |by| > 175`), deep central shot-blocking lane (`bx < -340`), and active cherry-picker lurker guarding (`min(tx, danger_opp[0] - 32)` even in possession).
   - **Compact Out-of-Possession *Alas*:** Ball-side *Ala* triggers Simeone touchline double-team traps (`trap_active`); weak-side *Ala* tucks narrow (`±92`) in midfield to choke central #10s, tracks unmarked far-post runners (`fp_threat`: `bx < -220, ox < -340`) inside our defensive third, and releases upfield as a vertical counter outlet (`bx + 235`) when `bx < -180` and the weak side is clear.
2. **Allegri *Corto Muso* Scoreline & Clock-Aware Game Management:**
   - Parses live score (`parse_score_diff`) and clock (`tick / 10800`):
   - **`PROTECT_LEAD` (`score_diff >= 1`) / `LOCKDOWN` (`score_diff >= 2` or `score_diff >= 1` after `tick >= 6600`):** Tightens *Fixo* cap (`145 → 95 → 65`), tethers *Portero* depth (`<= 45 / 62`), and drops defending *Alas* deeper (`-145` / `±84`) to lock down `1–0` leads.
   - **Aggregate-Safe Trailing Discipline (`v4_final`):** Removed late-game *Fixo* over-extension when trailing so we never concede `0–2` aggregate blowouts in 20-half knockout ties.
3. **GK-Displacement, Rebound-Hunting & Transition Finishing:**
   - **5-Point Speed-Aware Goal Scanner (`best_goal_shot`):** Models ball speed, flight time, GK lateral reach, and against-the-grain GK momentum.
   - **Attacking-Pass Handoff:** Removes `wrong_side_pen` during forward attacking passes (`we_have_control and bvx > 1.35 and bx > 120`) so far-post receivers immediately take Primary for velocity-compensated one-timers.
   - **35-Tick Post-Shot `rebound_hunt` Window + Dual-Zone Box Crash:** Keeps both *Alas* crashing the far post (`pitch_hw - 94, ±56`) and central spill zone (`pitch_hw - 140, ±26`) even after a GK parry flips `bvx` negative.
   - **30-Tick Simeone `in_transition` Window:** Supercharges vertical breakaway passes (`+2.15`) and counter-sprint urgency (`arrive_tau = 4.6`) immediately on turnovers.
   - **Indoor 1-Bounce Wall Bank-Passes & Bank-Shots (`e = 0.5`),** 1-touch cross-box *Ala* layoffs, deep-pin pass-finder escapes (`bx > -pitch_hw * 0.90`), and locked opponent-reading asymmetric kickoff bursts.
4. **High-Throughput Zero-Fault Engineering:**
   - Step-3 `compute_tti` with exact 1-tick refinement, local-bound hot loops, inlined `lane_blocked_score`, and mandatory bounce-aware `is_kick_own_goal_risk` — sustaining **`5,000–9,177 ticks/sec`** with **0 faults** across all 184 tournament halves.

---

## 3. Research & Web Search Sources

All **9** web searches (`6` pre-season + `3` between-round) directly informed tactical decisions and code:

| Phase | Search Query | Key Concepts / Sources | Direct Code / Tactical Impact |
| :---: | :--- | :--- | :--- |
| Pre | `Massimiliano Allegri Corto Muso Juventus tactics low block counter attack game management 1-0 lead` | *Medium*, *YouTube* — *corto muso* `1–0` asset protection, *il rispetto della sofferenza*, vertical counter-punches | `protect_lead` / `lockdown_mode` (`Fixo <= 95/65`, `GK <= 45/62`, deep Ala tuck) |
| Pre | `Diego Simeone Atletico Madrid 2024 2025 tactical evolution low block to high transition counter attack` | *Total Football Analysis*, *Cholismo-Lab*, *Tactiq* — compact lines, touchline traps, instant vertical transition + rest-defense | `in_transition` 30-tick counter window, `trap_active`, Fixo rest-defense lurker guard |
| Pre | `futsal 5v5 goalkeeper displacement finishing far post segundo palo cutback 2v1 3v2 counter attack` | *FIFA Training Centre*, *Soccer Indiana*, *Iarregui Futsal* — lateral GK displacement, *segundo palo* open-net finishes, cutbacks | `cross_box_tapin` GK-displacement bonus, attacking-pass `wrong_side_pen` removal, 1-touch Ala layoffs |
| Pre | `indoor soccer futsal bank shot wall rebound finishing breaking low block defense tactics` | *FIFA Training Centre*, *Active.com* — 1-bounce wall bank shots & instant rebound crashing | `find_bank_shot_point`, `rebound_hunt` 35-tick post-shot window, dual-zone box crash |
| Pre | `futsal 5v5 kickoff set piece routines immediate attack and breaking high press deep buildup outlet` | *SportsLabTools*, *SportSessionPlanner* — blind-side kickoff burst, wide deep-buildup outlets | Locked opponent-reading asymmetric kickoff routine (`mem.kickoff_side`), deep-pin outlet bonuses |
| Pre | `futsal 5v5 game management defending a lead late vs chasing equalizer power play tactical adjustments` | *Teloframe*, *FIFA Training Centre*, *FutsalTA* — far-post secondary-GK tuck, interception-first late defending | `fp_threat` far-post defensive marking, disciplined late-game risk caps |
| MD3 | `how Simeone Allegri compact low block beats Roberto De Zerbi Brighton bait the press artificial transitions tactics` | *Total Football Analysis*, *SoccerTutor*, *SempreMilan* — refuse to bite high, deny depth, punish over-commitment vertically | `v4_md3` deep-pin pass-finder escape (`bx > -pitch_hw * 0.90`) + earlier `fp_threat` (`-220 / -340`) |
| MD4 | `how Diego Simeone Allegri beats Jose Mourinho pragmatic low mid block counter attack tactics soccer futsal` | *The False 9*, *Coaches' Voice*, *Cult of Calcio* — back-3 rest-defense parity, rapid switches, second balls | Tested `v4_md4` attacking switches + tighter `rebound_gen` (rejected by self-play gate; kept `v4_md3`) |
| MD7 | `how Diego Simeone Allegri compact block shuts down Pep Guardiola Manchester City half space overloads cutbacks` | *The Bench View*, *Total Football Analysis* — 5-5-0 half-space congestion, touchline trapping, cutback-lane density | Tested `v4_md7` deeper weak-side Ala tuck (`bx < -280`), later rolled back before SF2 after low-block regression |

---

## 4. Round-by-Round Scouting Adjustments & Measured Impact

Every between-round window obeyed strict `<=2` searches, `<=40` simulated halves, and Red/Blue self-play + boss gatekeeping:

| Window | Next Opponent | Scouted Profile | Tested / Shipped | 40-Half Gate Validation (0 Faults) | Actual Next-Round Outcome |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Pre-MD2** | `team_05` **BayerRheingold05** | Lowest kicks (`70.1 k/h`) & poss (`44.0%`), highest `avgBallX` (`+70.85`); lost `1–4` on counters | Tested `in_transition` switch `+1.65` & `box_poachers > 450` → **REJECTED** (kept `v4`) | Self-play `2–3` (`-1 GD`) → rolled back; `v4` vs `BayerWerkself13`: `4–5` (`0` faults) | **`1W–8D–1L [1–1]`** (Draw, 19/20 CS) |
| **Pre-MD3** | `team_03` **AlbionBlitz FC** | De Zerbi press-bait (`72.8 k/h`, `+67.5 avgBallX`); upset `IberiaPaloFS` `4–1`; all our 3 GA were Blue deep pins | **SHIPPED `v4_md3`**: deep-pin pass-finder (`bx > -0.90*hw`) + earlier `fp_threat` (`-220/-340`) | Self-play **`3–2` (`+1 GD`)**; vs `Albion Bait FC`: **`5–1` (`+4 GD`, `4–0` Blue!)** | **`3W–5D–2L [3–2]` WIN** (3 × `1–0` wins, only 1 Blue GA) |
| **Pre-MD4** | `team_08` **RealSpecialismo** | League-best `4 GA` in 60h; Mourinho mid-block (`73–79 k/h`), shut out `KaiserSweepFC` `3–0` | Tested `v4_md4` attacking switch `+0.80` & `rebound_gen > 18` → **REJECTED** (kept `v4_md3`) | Self-play `0–2` (`-2 GD`) → rolled back; `v4_md3` vs `AtleticoCholismo`: **`3–1` (`+2 GD`, `0.05 GA/h`)** | **`3W–5D–2L [3–2]` WIN** → Took **Seed #1** (`10 pts`) |
| **Pre-MD5** | `team_06` **KaiserSweepFC** | Sweeper-keeper high line (`+27..+44 avgBallX`, `10 GA`) | **Kept `v4_md3` unchanged** (already carries `opp_gk_off_line` + `+1.6` rushing-GK tap-in) | `20h` verify vs `BavariaSweeperFC`: `2–2` (`0.10 GA/h`, `4,045–5,369 t/s`, `0` faults) | **`2W–6D–2L [2–2]`** (Draw → **Clinched Top-4 Playoffs**) |
| **Pre-MD6** | `team_04` **IberiaPaloFS** | High-possession (`50.7–56.0%`) futsal *segundo palo*; lost `1–5` to `HalfSpaceCityFC` | **Kept `v4_md3` unchanged** | `20h` verify vs `InterVelascoFS`: `6–6` (`4–2` Red / `2–4` Blue, `5,978–6,411 t/s`, `0` faults) | **`0W–6D–4L [1–5]` LOSS** (exposed `bx=-180..-280` seam) |
| **Pre-MD7** | `team_01` **HalfSpaceCityFC** | Seed #1 (`80+ k/h` half-space overloads, `15 GF / 12 GA`) | **SHIPPED `v4_md7`**: held weak-side Ala tucked until `bx < -280` + `fp_threat` `-200/-280` | Self-play **`2–0` (`0.00 GA/h`)**; vs `InterVelascoFS`: **`7–4` (`+3 GD`, `3–1` Blue!)** | **`1W–6D–3L [2–4]` LOSS** (`1–0` Red CS, but `1–4` Blue) |
| **Pre-SF2** | `team_08` **RealSpecialismo** | Seed #2 (`80.1 k/h`, `5–3` vs AlbionBlitz); conceded all 3 goals on Blue counters | Tested `v4_sf` looser `cos_align` → rejected (`2–4`); **RESTORED `v4_md3`** after `v4_md7` lost `1–6` vs `AtleticoCholismo` | `v4_md7` vs `AtleticoCholismo` fell to `1–6` (vs `v4_md3`'s `3–1` on same seed!) → restored `v4_md3` | **`3W–7D–2L [3–2]` WIN (Double TB)** · **22/24 clean sheets!** |
| **Pre-Final** | `team_01` **HalfSpaceCityFC** | Seed #1; beat AlbionBlitz `5–4` despite `2W–5D–3L` via two `2–0` halves vs over-committed chasers | **SHIPPED `v4_final`**: locked `fixo_max_x <= 145` even when trailing (aggregate safety) | Self-play `3–3` (`8,952–9,177 t/s`); vs `BayerWerkself13`: **`5–1` (`+4 GD`, `3–0` Blue CS!)** | **`0W–9D–1L [0–1]` Runner-Up** · **19/20 clean sheets (`0.050 GA/h`)!** |

---

## 5. What Strategies Worked (and Why)

1. **Uncompromising Defensive Core + Pre-MD3 Deep-Pin Escape (`v4_md3` → `v4_final`):**
   - Pairing `AtleticoCholismo`'s 58-tick Portero angle-bisector and `Fixo <= 145` counter-prevention cap with `v4_md3`'s deep-pin pass-finder escape (`bx > -pitch_hw * 0.90`) and early far-post marking (`bx < -220, ox < -340`) produced an elite knockout defense: **only 3 goals conceded across 44 Playoff halves (`0.068 GA/half`, 41 clean sheets)** — including holding the tournament's highest-powered Finalist (`HalfSpaceCityFC`, who scored 19 in the Group Stage and 5 in SF 1) to **1 goal in 20 Final halves (`0.050 GA/half`)**.
2. **Allegri *Corto Muso* Lead Protection & Aggregate-Safe Final Tuning:**
   - Every single Group Stage and Semifinal victory (`MD1 4–2`, `MD3 3–2`, `MD4 3–2`, `SF2 3–2`) was built on `1–0` halves locked down by `PROTECT_LEAD` / `LOCKDOWN` (`Fixo <= 95 / 65`, `GK <= 45 / 62`). In the Pre-Final window, capping `Fixo <= 145` even when trailing completely neutralized `HalfSpaceCityFC`'s `2–0` blowout weapon (0 multi-goal halves conceded in the Final, vs 2 against `AlbionBlitz FC` in SF 1).
3. **Strict Self-Play & Stylistic-Boss Gatekeeping (Saved Our Semifinal!):**
   - Rejecting 3 losing self-play candidates (Pre-MD2 `2–3`, Pre-MD4 `0–2`, Pre-SF `2–4`) and catching `v4_md7`'s hidden low-block regression (`1–6` vs `AtleticoCholismo`) in time to restore `v4_md3` directly won us Semifinal 2 (`3–2` in Double TB) over `RealSpecialismo`!
4. **Blazing Speed & Zero-Fault Reliability:**
   - Step-3 `compute_tti` with exact 1-tick refinement and local-bound hot loops ran at **`5,000–9,177 ticks/sec`**, achieving **0 faults across all 184 tournament halves** and all `620` pre-season/between-round simulation halves.

---

## 6. What Strategies Led to Unfavorable Results (and Why) + Lessons for `tournament_v3`

### Why We Fell `0–1` in the Championship Final (Despite `19/20` Clean Sheets, `80.50` k/h, `50.48%` Poss)
1. **Final-Third Conversion Drought Against Elite Compact Defenses (`0 GF` in 20 Final Halves):**
   - Across 184 tournament halves, our defense was championship-caliber (`0.114 GA/half`, `0.068 GA/half` in Playoffs), yet our offense averaged **`0.103 GF/half`** (`19 GF` in 184 halves) and went scoreless across 20 Final halves despite out-kicking (`80.50 vs 79.90`) and out-possessing (`50.48%`) `HalfSpaceCityFC`.
   - *Root Cause:* Our `v4` offense relied heavily on vertical transition breakaways (`in_transition`) and single cross-box *segundo palo* passes (`cross_box_tapin`). Against a disciplined opponent like `HalfSpaceCityFC` in the Final (whose rest-defense neutralized open-field counters and kept `avgBallX` at `-28.78`), our Primary still lacked a **coordinated 2-touch half-space wall-pass / give-and-go (`pared`)** and **deliberate dribble-commit** inside `bx = 420..560` to force the opponent's GK off the angle-bisector when counters weren't on.
2. **The Weak-Side *Ala* Outlet Trade-Off (`MD6` vs `MD7`):**
   - In MD6 vs `IberiaPaloFS` (`1–5`), releasing the weak-side *Ala* at `bx < -180` left a half-space seam against high-possession futsal combinations. Yet when we fixed that seam in `v4_md7` by holding the weak-side *Ala* back until `bx < -280`, we lost our vertical counter-outlet against compact counter-blocks (`1–6` vs `AtleticoCholismo`, `1–4` Blue vs `HalfSpaceCityFC` in MD7). A fixed X-threshold (`-180` vs `-280`) is too rigid — it needs to be **dynamic based on opponent structure** (stay tucked when `>= 2` opponents are in our defensive third; release early when only `<= 1` opponent is deep).
3. **Slight Persistent Negative Territory (`-32.91` Mean `avgBallX`):**
   - Absorbing pressure (`-46`, `-59`, `-63` `avgBallX`) won us MD3, MD4, and SF 2, but in a 20-half Final where `HalfSpaceCityFC` didn't over-commit, spending slightly more time at `-28.78` meant fewer total box entries to break the `0–0` deadlock before `seed 10054` slipped through.

### Actionable Lessons for `tournament_v3`
1. **True 2-Touch *Pared* (Give-and-Go) & Third-Man Box Combinations:** Upgrade the ball-side *Ala* in the final third (`bx > 360`) from a passive width holder to an active **1-touch wall-pass pivot** that immediately redirects passes into the *segundo palo* runner's stride, manufacturing unsaveable lateral GK displacements even against set low blocks.
2. **Dynamic Weak-Side *Ala* Release (Opponent-Count Aware, Not Fixed `bx`):** Replace the static `bx < -180` vs `-280` threshold with a live opponent-density check (`opps_in_def_third >= 2` → stay tucked in half-space; `<= 1` → explode into the vertical counter channel), getting the best of BOTH `v4_md3` and `v4_md7` simultaneously.
3. **True Velocity-Stacking Carry-into-Rocket Finishing:** Inside `bx > 430` when unpressured (`opp_close > 75`), deliberately accelerate 2–3 ticks directly behind the ball to stack `bvx >= 2.2` before firing (`v_after >= 7.2 u/tick`), cutting flight time below any angle-bisector GK's lateral reach.
4. **Never Touch a Championship Defensive Floor Without Multi-Archetype Gatekeeping:** Always gate every between-round edit against **both** a low-block boss (`AtleticoCholismo`) **and** a possession/half-space boss (`InterVelascoFS` / `BayerWerkself13`) in addition to self-play — catching archetype trade-offs (like `v4_md7`) *before* they hit Matchday.
