# Tournament v10-5v5 — SDK v1.1.0 Reusable Low-Level Skills Championship

**Champion:** **SirocoPaloFS (`team_07`)** — **Undefeated** (`8W–1D–0L` Group Stage, `22–6` SF1, **`12–9` Final** over `GalernaFS`, `0/0` faults across all 40 Knockout halves; also beat its own `v7` Champion predecessor **`19–15`**, `8W–6D–6L`, `0/0` faults in 20-half paired parity verification!)
**Runner-Up:** **GalernaFS (`team_10`)** — Undefeated Group Stage (`8W–1D–0L`, `174–39`), `24–3` SF2 over `CarambolaFS`, `9–12` Final (`0/0` faults)
**Semifinalists:** **CarambolaFS (`team_01`, 3rd)** & **BandaTempoFC (`team_05`, 4th)**

---

## Objective & SDK v1.1.0 Skills Parity Findings

Tournament `v10-5v5` re-implemented all 10 clubs from `bots/tournament_v7/` onto **`sdk v1.1.0`** (`TeamAgent`, `TeamSkillRunner`, and the 8 new reusable low-level skills: `NoOwnGoalGuardSkill`, `PassingSkill`, `DribbleCarrySkill`, `CurvedShotSkill`, `SafeClearanceSkill`, `OneTouchRedirectSkill`, `ShadowMarkSkill`, `KickoffSkill`, plus upgraded `GoalkeeperArcSkill` and `ShotLineJockeySkill`), while preserving each club's `v7` tactical brain and zero-sum `ROSTER`.

Iterative benchmarking against `v7` Champion `SirocoPaloFS` (`200` halves pre-season budget, `min 20`/run) surfaced three key SDK motor upgrades that closed the gap from `2–50` to **`19–15` (`+4 GD`, `0/0` faults)**:
1. **Physics-Exact `sdk.steer_pd`**: Replaced 24-tick coast-braking `steer_to_point` in all movement/ball skills.
2. **Drive-Through Intercept (`+6u` ahead of `(ix, iy)`)**: Ball-contact skills drive *through* the predicted intercept point instead of decelerating 22u behind the ball.
3. **Stamina Discipline & Live-Tick `CurvedShotSkill` / `GoalkeeperArcSkill`**: Preserving `0.80+` stamina on `sprint = -1.0` outfielders, earliest-intercept GK shot-stopping (`b.vx < -0.25`), and `NoOwnGoalGuardSkill` + `OneTouchRedirectSkill` box-rebound finishing.

---

## Final Group Stage Standings (9 Matchdays, Mid-Season Tuning after MD5)

| Seed | ID | Club | P | W | D | L | GF | GA | GD | Pts | Faults |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **1** | `team_07` | **SirocoPaloFS** | 9 | 8 | 1 | 0 | 294 | 37 | +257 | **25** | 200 |
| **2** | `team_10` | **GalernaFS** | 9 | 8 | 1 | 0 | 174 | 39 | +135 | **25** | 80 |
| **3** | `team_01` | **CarambolaFS** | 9 | 6 | 0 | 3 | 154 | 136 | +18 | **18** | 80 |
| **4** | `team_05` | **BandaTempoFC** | 9 | 5 | 0 | 4 | 82 | 99 | -17 | **15** | 390 |
| 5 | `team_06` | RoccaPaloFC | 9 | 4 | 2 | 3 | 154 | 100 | +54 | 14 | 30 |
| 6 | `team_04` | QuattroCaromFS | 9 | 4 | 1 | 4 | 123 | 115 | +8 | 13 | 0 |
| 7 | `team_02` | BastionePressFC | 9 | 4 | 1 | 4 | 110 | 107 | +3 | 13 | 20 |
| 8 | `team_08` | VortexCaromFC | 9 | 2 | 0 | 7 | 69 | 242 | -173 | 6 | 120 |
| 9 | `team_09` | TorreCatenaFC | 9 | 1 | 0 | 8 | 52 | 162 | -110 | 3 | 70 |
| 10 | `team_03` | Real Bastione | 9 | 0 | 0 | 9 | 63 | 238 | -175 | 0 | 20 |

---

## Top-4 Knockout (`0/0` Faults Across All 60 Halves)

| Round | Matchup | Series Record | Aggregate | Winner |
|---|---|---|---:|---|
| **Semifinal 1** | `#1 SirocoPaloFS` vs `#4 BandaTempoFC` | `8W–2D–0L` | **22–6** | **SirocoPaloFS (`team_07`)** |
| **Semifinal 2** | `#2 GalernaFS` vs `#3 CarambolaFS` | `9W–1D–0L` | **24–3** | **GalernaFS (`team_10`)** |
| **Championship Final** | `#1 SirocoPaloFS` vs `#2 GalernaFS` | `6W–1D–3L` | **12–9** | **🏆 SirocoPaloFS (`team_07`)** |
