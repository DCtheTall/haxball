# Tournament v10-11v11 — SDK v1.1.0 Skills & Updated 11v11 Rules Championship

**Champion:** **Oranje Diamond FC (`team_04`, Total Football `3-4-3` Diamond)** — **Perfect Undefeated Champion** (`8–0–0` series, **`25 GF – 1 GA` across 162 full 9-minute halves**, **`0` IPC faults across the entire tournament**!), avenging its `v9` Grand Final loss by defeating defending champion `Real Galerna FC` **`2–1`** (`2W–7D–1L`, `0/0` faults) in the Grand Final!
**Runner-Up:** **Real Galerna FC (`team_06`, Wing-Play `4-2-3-1` Wide)** — `3–0` UB Semi 2, `1–0` LB Final, `1–2` Grand Final (`0` faults across the entire tournament!)
**3rd Place:** **Gegensturm 09 FC (`team_01`, Gegenpressing `4-3-3`)** — `4–2` LB R1 over `Albion Route One`, `0–1` LB Final
**4th Place:** **Albion Route One (`team_05`, Route One `4-4-2`)** — Breakthrough season: vaulted from `0` goals in `v9` to `15 GF` (#3 Seed) and a Top-4 DE berth!
**5th–6th:** **Bastion Relampago FC (`team_03`)** & **Blaugrana Rondo FC (`team_02`)**

---

## New 11v11 Rules & SDK v1.1.0 Improvements Over v9

1. **Engine Rule Fixes (`crates/haxball-core`, `7a28fe1`):**
   - **Goal-Kick Penalty-Box Exclusion:** All players except the kicking GK (`slot 0`) are hard-enforced strictly outside the kicking team's penalty box (`goal_box_depth × goal_box_half_height`) until the goal kick is taken.
   - **No Set-Piece Self-Passes (Double-Touch Disallowed):** On throw-ins, free kicks, corner kicks, and goal kicks, if the taker touches the ball a second time before any other player touches it, an indirect free kick is immediately awarded to the opponent.
2. **Verified Improvement Over `v9` (20-Half Paired Benchmarks under New Rules):**
   - `v10 team_06` (**Real Galerna FC**) beat `v9` undefeated Champion `team_06` **`5–3`** (`5W–12D–3L`, including a `3–0` Blue shutout).
   - `v10 team_04` (**Oranje Diamond FC**) beat `v9` Runner-Up `team_04` **`2–1`** (`2W–17D–1L`, `0/0` faults).
3. **SDK `v1.1.0` Upgrades Used Across All 6 Clubs:**
   - Blue `setPieceKickerSlot % team_size` normalization, `NoOwnGoalGuardSkill`, 96-tick long-shot `GoalkeeperArcSkill`, surgical `predict_outdoor_shot` verified banana curlers, pressured own-box `SafeClearanceSkill`, Goal-Kick penalty-box staging via `HoldPositionSkill`, and 28-tick anti-self-pass taker discipline.

---

## Final Group Stage Standings (5 Matchdays, Mid-Season Tuning after MD3)

| Seed | ID | Club | Archetype | P | W | D | L | GF | GA | GD | Pts | Faults |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **1** | `team_04` | **Oranje Diamond FC** | Total Football `3-4-3` | 5 | 5 | 0 | 0 | 20 | 0 | +20 | **15** | 0 |
| **2** | `team_06` | **Real Galerna FC** | Wing-Play `4-2-3-1` | 5 | 3 | 0 | 2 | 13 | 5 | +8 | **9** | 0 |
| **3** | `team_05` | **Albion Route One** | Route One `4-4-2` | 5 | 3 | 0 | 2 | 15 | 12 | +3 | **9** | 0 |
| **4** | `team_01` | **Gegensturm 09 FC** | Gegenpressing `4-3-3` | 5 | 3 | 0 | 2 | 9 | 10 | -1 | **9** | 20 |
| 5 | `team_03` | Bastion Relampago FC | Low-Block `5-3-2` | 5 | 0 | 1 | 4 | 1 | 15 | -14 | 1 | 0 |
| 6 | `team_02` | Blaugrana Rondo FC | Tiki-Taka `4-3-3` | 5 | 0 | 1 | 4 | 1 | 17 | -16 | 1 | 0 |

---

## Top-4 Double Elimination Bracket (`0/0` Faults Across All 122 Halves)

| Round | Matchup | Series Record | Aggregate | Winner |
|---|---|---|---:|---|
| **UB Semi 1** | `#1 Oranje Diamond FC` vs `#4 Gegensturm 09 FC` | `1W–10D–0L` | **1–0** (`tb=1`) | **Oranje Diamond FC (`team_04`)** |
| **UB Semi 2** | `#2 Real Galerna FC` vs `#3 Albion Route One` | `3W–7D–0L` | **3–0** | **Real Galerna FC (`team_06`)** |
| **UB Final** | `#1 Oranje Diamond FC` vs `#2 Real Galerna FC` | `2W–8D–0L` | **2–0** | **Oranje Diamond FC (`team_04`)** |
| **LB R1** | `#4 Gegensturm 09 FC` vs `#3 Albion Route One` | `4W–4D–2L` | **4–2** | **Gegensturm 09 FC (`team_01`)** |
| **LB Final** | `#2 Real Galerna FC` vs `#4 Gegensturm 09 FC` | `1W–9D–0L` | **1–0** | **Real Galerna FC (`team_06`)** |
| **Grand Final** | `#1 Oranje Diamond FC` vs `#2 Real Galerna FC` | `2W–7D–1L` | **2–1** | **🏆 Oranje Diamond FC (`team_04`)** |
