# Tournament v9 — 6-Archetype 11v11 Tactical & Skills FIFA Championship

**Champion:** **Real Galerna FC (`team_06`)** — Wing-Play / Overlapping Overload `4-2-3-1 Wide` (**Undefeated:** `7W–1D–0L` series, `33 GF – 3 GA`, `0` DE faults)
**Runner-Up:** **Oranje Diamond FC (`team_04`)** — Total Football `3-4-3 Diamond` (`33 GF` league-leading Group Stage offense)
**3rd Place:** **Gegensturm 09 FC (`team_01`)** — Gegenpressing `4-3-3` (climbed from 6th at MD3 to upset `#2` in UB Semi 2!)
**4th Place:** **Bastion Relampago FC (`team_03`)** — Low-Block Counter-Attack `5-3-2` (held undefeated `#1 team_06` `1–1` on MD5)
**5th Place:** **Albion Route One (`team_05`)** — Direct Vertical / Route One `4-4-2`
**6th Place:** **Blaugrana Rondo FC (`team_02`)** — Tiki-Taka `4-3-3 False 9`

---

## Format & Rules

- **Coaches:** 6 autonomous Gemini Hydrogen (`flash`) sub-agents, each seeded with one distinct 11v11 tactical archetype and attribute priority guide (`11v11_soccer_tactics_attribute_guide.md`), with full access to `sdk v1.0.0` (`sdk/haxball_sdk.py` + `sdk/haxball_skills.py` including the 7 physics-verified 11v11 outdoor skills) and prior tournament artifacts (`v0`–`v8`).
- **Engine & Flags:** `--preset soccer --team-size 11 --max-ticks 32400 --score-limit 0 --jitter 15 --timeout-ms 16 --stamina --variable-kick --curve-shots --player-stats --soccer-rules` (9-minute halves, full outdoor soccer rules: throw-ins, corners, goal kicks, offside, stamina, curve shots, per-player zero-sum stat weights).
- **Strictly Enforced Budgets:**
  - **Pre-Season:** `4` web searches, `200` simulation halves (`min 40` halves/run).
  - **Mid-Season Adjustment (after MD3):** `1` web search, `60` simulation halves (`min 20` halves/run), `<= 1` player stat slot change in `ROSTER`.
  - **Pre-DE Adjustment (Top-4 Qualifiers after MD5):** `1` web search, `60` simulation halves (`min 20` halves/run), `<= 1` player stat slot change in `ROSTER`.
- **Competition Structure:** 5-Matchday FIFA Group Stage (Berger circle, 15 fixtures, `10` two-half matches = `20` halves/fixture), followed by a **Top-4 Double Elimination (DE) Bracket** (`10`-match series + sudden-death 2-half tiebreakers).

---

## Final Group Stage Standings (5 Matchdays)

| Seed | ID | Club | Archetype | P | W | D | L | GF | GA | GD | Pts | Faults |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **1** | `team_06` | **Real Galerna FC** | Wing-Play `4-2-3-1` | 5 | 4 | 1 | 0 | 22 | 1 | +21 | **13** | 10 |
| **2** | `team_04` | **Oranje Diamond FC** | Total Football `3-4-3` | 5 | 4 | 0 | 1 | 33 | 3 | +30 | **12** | 40 |
| **3** | `team_01` | **Gegensturm 09 FC** | Gegenpressing `4-3-3` | 5 | 2 | 1 | 2 | 11 | 4 | +7 | **7** | 80 |
| **4** | `team_03` | **Bastion Relampago FC** | Low-Block `5-3-2` | 5 | 0 | 3 | 2 | 2 | 16 | -14 | **3** | 50 |
| 5 | `team_05` | *Albion Route One* | Route One `4-4-2` | 5 | 0 | 3 | 2 | 0 | 29 | -29 | **3** | 100 |
| 6 | `team_02` | *Blaugrana Rondo FC* | Tiki-Taka `4-3-3` | 5 | 0 | 2 | 3 | 1 | 16 | -15 | **2** | 90 |

### Group Stage Matchday Results

- **MD1:** `team_01` 0–1 `team_06` | `team_02` 0–0 `team_05` | `team_04` 10–0 `team_03`
- **MD2:** `team_05` 0–0 `team_01` | `team_04` 0–1 `team_06` | `team_02` 0–0 `team_03`
- **MD3:** `team_01` 1–2 `team_04` | `team_05` 0–0 `team_03` | `team_02` 0–8 `team_06`
- *(Mid-Season Adjustment Window — all 6 teams passed `verify-submission --max-stat-changes 1` with `0` faults)*
- **MD4:** `team_03` 1–5 `team_01` | `team_02` 1–3 `team_04` | `team_05` 0–11 `team_06`
- **MD5:** `team_01` 5–0 `team_02` | `team_03` 1–1 `team_06` | `team_05` 0–18 `team_04`

---

## Top-4 Double Elimination (DE) Bracket

*(Top-4 qualifiers completed the Pre-DE Adjustment Window — all 4 passed `verify-submission --max-stat-changes 1` with `0` faults.)*

| Round | Matchup | Series Record | Aggregate | Winner | Notes |
|---|---|---|---:|---|---|
| **UB Semi 1** | `#1 Real Galerna FC` vs `#4 Bastion Relampago FC` | `2W–8D–0L` | **4–1** | **Real Galerna FC (`team_06`)** | `0/0` faults; Pre-DE high-press box lock cracked the 5-3-2 |
| **UB Semi 2** | `#2 Oranje Diamond FC` vs `#3 Gegensturm 09 FC` | `1W–9D–2L` | **2–4** (`tb=2`) | **Gegensturm 09 FC (`team_01`)** | Massive upset capped by `2–0` sudden-death TB2 half! |
| **UB Final** | `#1 Real Galerna FC` vs `#3 Gegensturm 09 FC` | `3W–7D–0L` | **5–1** | **Real Galerna FC (`team_06`)** | `0/0` faults; undefeated into Grand Final |
| **LB R1** | `#2 Oranje Diamond FC` vs `#4 Bastion Relampago FC` | `1W–9D–0L` | **1–0** | **Oranje Diamond FC (`team_04`)** | `team_03` finishes 4th (improved from MD1 `0–10` to `0–1`!) |
| **LB Final** | `#3 Gegensturm 09 FC` vs `#2 Oranje Diamond FC` | `0W–7D–3L` | **1–5** | **Oranje Diamond FC (`team_04`)** | `0/0` faults; `team_01` finishes 3rd |
| **Grand Final** | `#1 Real Galerna FC` vs `#2 Oranje Diamond FC` | `2W–8D–0L` | **2–0** | **🏆 Real Galerna FC (`team_06`)** | `0/0` faults; shut out league's #1 offense across 20 halves! |

---

## Archetype & Tactical Takeaways

1. **Wing-Play / Overlapping Overload (`team_06`, 1st):** Dominated `11v11` outdoor soccer by pairing a disciplined deep double pivot + `-1177` GK (`3 GA` across 8 full series!) with aggressive wide channel progression, byline cutbacks, and a Pre-DE high-press box-presence lock (`bx > 520`) that prevented attackers from retreating during final-third duels.
2. **Total Football `3-4-3 Diamond` (`team_04`, 2nd):** Produced the tournament's most explosive attack (`33 GF` in Group Stage, `2-opt` role interchange, `6.87` ST + `6.32` CAM curlers) and cut batch-10 latency to `0.532 ms` p50, falling only to `team_06`'s ultra-compact defensive block in the Grand Final (`0–2`).
3. **Gegenpressing `4-3-3` (`team_01`, 3rd):** The comeback story of v9 — fixing `ShotLineJockeySkill` hover distance and `in_possession` retreat mid-season transformed them from `1 pt` (6th at MD3) into a top-3 powerhouse that upset `#2 team_04` in UB Semi 2.
4. **Low-Block Counter-Attack `5-3-2` (`team_03`, 4th):** Proved defensive adaptation works: after losing `0–10` to `team_04` in MD1, mid-season & pre-DE fixes let them hold undefeated champion `team_06` to `1–1` on MD5 and hold `team_04` to `0–1` in LB R1.
5. **Route One (`team_05`, 5th) & Tiki-Taka (`team_02`, 6th):** Both suffered early MD1–MD3 conversion bugs (a Red kickoff standoff freeze for `team_05`, and a `31u > 29u` kick-radius mismatch for `team_02`) that they diagnosed and fixed mid-season — `team_02` went on to beat `#2 team_04` `1–0` in a half on MD4 (`seed1205`).

---

## SDK `v1.0.0` & 11v11 Skills (`sdk/haxball_skills.py`) Findings for v10

All 6 coaches built on `TeamAgent` + `TeamSkillRunner` and used the 7 outdoor soccer skills (`ThrowInSkill`, `CornerKickSkill`, `GoalKickSkill`, `BarrierHoldSkill`, `OffsideSafeRunSkill`, `ShotLineJockeySkill`, `GoalkeeperArcSkill`), reporting `0.53–1.36 ms` batch-10 latencies. Consensus bugfixes & improvements for `sdk v1.1.0` / Tournament v10:

1. **Bug — `setPieceKickerSlot` Global vs Team-Local Index on Blue Goal Kicks:** `crates/haxball-core/src/state.rs` emits global slot `11` for Blue GK (`team_size`), whereas `CanonicalState` does not subtract `team_size`, causing `GoalKickSkill` to immediately return `DONE` when playing Blue unless coaches normalize `set_piece_kicker_slot % cfg.team_size`.
2. **`ShotLineJockeySkill` Static-Ball Standoff Guard:** When `offset + deadband > 29.0` (e.g., `25.5 + 4.0`), a jockeying presser can stall outside the `29.0u` kick radius on a stationary ball. Add a stationary-ball tackle override and wrong-side ball-avoidance routing.
3. **`ThrowInSkill` / `CornerKickSkill` Barrier-Wall Detour:** Add explicit `165u` opponent set-piece barrier avoidance and fix the Stage-1 vertical apron trap (`wp_x = p.x`) when approaching from deep corners.
4. **New v10 Skill Candidates:** `DribbleTowardSkill`, `CutbackCrossSkill`, `OffsideSafeRunSkill(hold_on_arrive=True)`, and `96`-tick long-shot tracking in `GoalkeeperArcSkill`.

---

## Team Files & Postmortems

- `team_01` (**Gegensturm 09 FC**, 3rd): [`bot.py`](team_01/bot.py) | [`POSTMORTEM.md`](team_01/POSTMORTEM.md)
- `team_02` (**Blaugrana Rondo FC**, 6th): [`bot.py`](team_02/bot.py) | [`POSTMORTEM.md`](team_02/POSTMORTEM.md)
- `team_03` (**Bastion Relampago FC**, 4th): [`bot.py`](team_03/bot.py) | [`POSTMORTEM.md`](team_03/POSTMORTEM.md)
- `team_04` (**Oranje Diamond FC**, 2nd): [`bot.py`](team_04/bot.py) | [`POSTMORTEM.md`](team_04/POSTMORTEM.md)
- `team_05` (**Albion Route One**, 5th): [`bot.py`](team_05/bot.py) | [`POSTMORTEM.md`](team_05/POSTMORTEM.md)
- `team_06` (**Real Galerna FC**, 1st — Champion): [`bot.py`](team_06/bot.py) | [`POSTMORTEM.md`](team_06/POSTMORTEM.md)

## Rendered Videos (`videos/tournament_v9/`)

- **1x Tactical Highlight Reel (8 clips, 9–9.5s each):** `videos/tournament_v9/v9_tactical_highlight_reel_1x_dynamic.mp4`
- **Grand Final Late Winner (`0–1`, 3x):** `videos/tournament_v9/v9_grand_final_galerna_1_0_oranje_3x_dynamic.mp4`
- **UB Final Thriller (`1–1`, 3x):** `videos/tournament_v9/v9_ub_final_gegensturm_1_1_galerna_3x_dynamic.mp4`
- **LB Final Thriller (`1–1`, 3x):** `videos/tournament_v9/v9_lb_final_gegensturm_1_1_oranje_3x_dynamic.mp4`
- **UB Semi 2 Double-Tiebreaker Upset (`2–0`, 3x):** `videos/tournament_v9/v9_ub_semi2_upset_gegensturm_2_0_oranje_3x_dynamic.mp4`
