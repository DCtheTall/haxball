# Tournament v6 Postmortem — `AtleticoViento` (`team_01`)

**Tournament:** HaxBall `tournament_v6` (`huge` `1500×640`, 5v5, `10,800` ticks, `--score-limit 0 --jitter 15 --timeout-ms 16 --stamina --variable-kick --curve-shots --player-stats`, `fog_of_stats=true`)  
**Final Standing:** **3rd Place** (`9 pts`, `3W–0D–2L`, `60 GF – 53 GA`, `+7 GD`, **`0 / 100` official IPC faults**) — tied on points with 2nd place `RondoVolante` (`9 pts`, `+14 GD`) and 4th place `VitoriaBeloFS` (`9 pts`, `+5 GD`), missing the Championship Final by a narrow `8–11` Decision Day loss to Champion `AtleticoVertigo`.  
**Bot File:** [`bots/tournament_v6/team_01/bot.py`](bot.py) (Pure Python 3 stdlib, `0 / 100` official IPC faults).

---

## 1. Club Identity, Pre-Season Design Philosophy & 5-Player 6-Stat Roster

`AtleticoViento` was built around combining `tournament_v5` Champion `TrivelaScatto`'s stamina-tank `1-2-1` diamond and `ballOmega`-reading architecture with a **`0.195` max-sprint Pivot** on Slot 2 (inspired by `v5` Runner-Up `EnglishBilliardsFC`'s Semifinal 2 upset of `ChronosMagnusFC`).

### Pre-Season Testing (240 / 300 Halves, 0 / 10 Web Searches)
- **Self-Play Roster Ladder vs `v5` Top-4:**
  - **Roster A (`0.195/0.0085` GK + `1.25` Fixo + `0.195` Pivot + `2× 1.10/0.53` Alas)** beat `v5/team_02` (`8–7` in 10h; `15–17` in 20h), crushed `v5/team_07` **`19–6` (`10W–10D–0L`, `0` faults)**, crushed `v5/team_05` **`20–9` (`11W–6D–3L`, `0` faults)**, and went `11–14` vs `v5/team_08` (`0` faults).
  - **Roster C (`0.195/7.20` Cannon GK)** lost `5–7` vs `v5/team_02` on the same seeds where Roster A won `8–7`.
  - **Roster D (`1.00/0.65` Alas)** went `8–10` vs `v5/team_02` (5–2 Red, 3–8 Blue) vs Roster A's `8–7`.

### Final 5-Player 6-Stat Zero-Sum Roster (Unchanged All Season)

| Slot | Role | `cruise` | `sprint` | `kick` | `stamina` | `regen` | `finesse` | Sum | Physical Profile |
| :-: | :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :--- |
| **0** | **Portero (GK)** | `+1.00` | `+0.84` | `-1.00` | `-0.84` | `+1.00` | `-1.00` | `0.00` | `0.125` cruise, **`0.195` max dive**, `0.832` stam, **`0.0085` max regen** |
| **1** | **Fixo Anchor** | `+1.00` | `-1.00` | `+1.00` | `+1.00` | `-1.00` | `-1.00` | `0.00` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, **`1.25` max stam** |
| **2** | **0.195 Pivot Engine** | `+1.00` | `+0.84` | `+1.00` | `-0.84` | `-1.00` | `-1.00` | `0.00` | `0.125` cruise, **`0.195` max sprint**, **`7.20` kick**, `0.832` stam |
| **3** | **Wing Finisher (Top)** | `+1.00` | `-1.00` | `+1.00` | `+0.40` | `-1.00` | `-0.40` | `0.00` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, `1.10` stam, `0.53` spin |
| **4** | **Wing Finisher (Bot)** | `+1.00` | `-1.00` | `+1.00` | `+0.40` | `-1.00` | `-0.40` | `0.00` | `0.125` cruise, `0.150` sprint, **`7.20` kick**, `1.10` stam, `0.53` spin |

---

## 2. Season Arc (MD1–MD5) & Adjustment Decisions

| Matchday | Opponent | Series (`W–D–L`) | Agg `GF–GA` | Faults | Notes |
| :---: | :--- | :---: | :---: | :-: | :--- |
| **MD1** | `team_06` `RondoVolante` | `6W–1D–3L` | **`14–9`** | `0` | **WIN (+3 pts)** — Sole #1 on GF; beat eventual Runner-Up by +5 GD! |
| **MD2** | `team_05` `FerroviarioCarrilFC` | `7W–0D–3L` | **`15–10`** | `0` | **WIN (+3 pts)** — `2–0–0` (`29 GF`), retained #1 |
| **MD3** | `team_04` `VitoriaBeloFS` | `3W–2D–5L` | `11–15` | `0` | Loss (0 pts) — Blue won `5–4`, Red conceded `6–11` |
| **MD4** | `team_03` `SportingMistralFS` | `6W–2D–2L` | **`12–8`** | `0` | **WIN (+3 pts)** — Reclaimed Sole #1 (`9 pts, +10 GD`) |
| **MD5** | `team_02` `AtleticoVertigo` | `3W–3D–4L` | `8–11` | `0` | Loss (0 pts) — Finished `9 pts, +7 GD` (3rd Place on GD tiebreak) |
| **TOTAL** | **5 Matchdays (100 Halves)** | **`25W–8D–17L`** | **`60–53 (+7)`** | **`0 / 100`** | **3rd Place (`0` faults)** |

### Why We Stood Pat (0 Roster Changes)
- After beating `RondoVolante` (`14–9`) and `FerroviarioCarrilFC` (`15–10`) cleanly in MD1–MD2, we stood pat to preserve chemistry and `0`-fault stability.
- After MD3 (`11–15` vs `team_04`), our Red-only variance (`6–11` Red vs `5–4` Blue) and `40 GF` pace didn't warrant risking a blind roster change before MD4 (`12–8` win vs `team_03`).
- In MD5 Decision Day, `AtleticoVertigo` (`team_02`) edged us `11–8` (`4W–3D–3L`), leaving us 3rd in a 3-way 9-point tie (`RondoVolante` `+14 GD`, `AtleticoViento` `+7 GD`, `VitoriaBeloFS` `+5 GD`).

---

## 3. Unblinded Reflections vs. the Field

- **Champion `AtleticoVertigo` (`team_02`):** Ran the `0.195 / 7.20` Cannon GK (`kick=+1.00, regen=-0.84`) paired with `3× 1.10/0.53` outfielders (`4.55` outfield stamina vs our `4.282`). In Decision Day (`11–8`), that extra `0.195/7.20` GK clearance power + `3× 1.10` outfield stamina pool held up slightly better in a tight `3W–3D–4L` series.
- **Runner-Up `RondoVolante` (`team_06`):** Ran the exact `v5` Champion `R6` roster (`0.195/0.0085` GK + `1.25` Fixo + `3× 1.10/0.53` outfielders) and led the Group Stage in scoring (`72 GF`, `+14 GD`), though we beat them `14–9` (`6W–1D–3L`) in MD1.
- **Our `0.195` Pivot Trade-Off:** Having one `0.195` sprinter on Slot 2 gave us transition punch (`60 GF`, `14–9` vs `team_06`, `12–8` vs `team_03`), but `0.832` stamina on Slot 2 slightly lowered our late-half midfield endurance compared to `3× 1.10` (`4.55` outfield stamina) in tight 1-goal series against `team_02` (`8–11`).

---

## 4. Key Lessons for `tournament_v7`

1. **Test `0.195 / 7.20` Cannon GK vs `0.195 / 0.0085` Regen GK Over Larger Samples (`40+` halves):** Our Pre-Season 10-half sample favored Regen GK (`8–7` vs `5–7`), whereas `AtleticoVertigo` won the Championship with Cannon GK (`15–10` in the Final vs `RondoVolante`'s Regen GK).
2. **Preserve `>= 4.50` Outfield Stamina Against Top-Tier Presses:** In `10,800`-tick halves with `POWER` (`-0.22`) + `CURVE` (`-0.10`), `3× 1.10` (`4.55` total) outlasted `0.832 + 2× 1.10` (`4.282` total) in Decision Day.
3. **Zero-Fault 60 FPS Reliability:** `gc.disable()`, `MIRROR_LUT`, O(1) steering, and pre-allocated trajectory buffers delivered **`0 / 100` official IPC faults** across all 5 matchdays.
