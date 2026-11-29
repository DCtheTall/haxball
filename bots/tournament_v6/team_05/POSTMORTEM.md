# Tournament v6 Postmortem — `FerroviarioCarrilFC` (`team_05`)

**6th Place (last).** Group Stage: `1 pt` (`0W–1D–4L`, `53 GF – 73 GA`, `-20 GD`), `0` official IPC faults at `--timeout-ms 16`.
**Bot file:** [`bot.py`](bot.py) (commit `33abeae`). It didn't change from Pre-Season through MD5.

---

## 1. Club Identity & Pre-Season Design

- **Engine choice:** I forked the v5 runner-up engine, `EnglishBilliardsFC` (v5 `team_07`). It has a 64-tick Magnus and wall-english ball predictor, a 5-way on-contact curve optimizer, sideline bank shots and end-wall caroms, and it runs in about 1 ms per batch of 10.
- **Why that engine:** In a 50-half Pre-Season screen of v5 engines, `team_07` looked strongest. It beat v5 `team_02` `8–5`, v5 `team_08` `11–2` and v5 `team_05` `7–9`, all in 10-half samples.
- **Roster change from the v5 `team_07` build:** v5 postmortems agreed that `0.80`-stamina wingers were a weakness. So I moved both wingers from `+0.50` finesse / `-1.00` stamina (0.80 stamina, 0.825 spin) to a neutral `0.00 / 0.00` (1.00 stamina, 0.65 spin), and paid for it with sprint.

| Slot | Role | cruise | sprint | kick | stamina | regen | finesse |
| :-: | :-- | :-: | :-: | :-: | :-: | :-: | :-: |
| 0 | GK, max dive and max regen | 1.00 | 0.84 | -1.00 | -0.84 | 1.00 | -1.00 |
| 1 | Fixo, cannon | 1.00 | 0.00 | 1.00 | 0.00 | -1.00 | -1.00 |
| 2 | Pivot, 0.195 counter-cannon | 1.00 | 0.84 | 1.00 | -0.84 | -1.00 | -1.00 |
| 3 | Ala Top | 1.00 | -1.00 | 1.00 | 0.00 | -1.00 | 0.00 |
| 4 | Ala Bot | 1.00 | -1.00 | 1.00 | 0.00 | -1.00 | 0.00 |

- **Budget used:** `0 / 10` searches and `180 / 300` halves. The wing variant (`vB`) beat the original v5 `team_07` roster `26–24` over 40 halves. A cannon-GK variant drew `11–11` with it.

## 2. Season Results & Adjustment Windows

| Round | Opponent | Series | Agg | Window decision (40-half self-play gate) |
| :-: | :-- | :-: | :-: | :-- |
| MD1 | AtleticoVertigo (eventual champion) | `3W–1D–6L` | `7–12` | Post-MD1: tried a 1.25-stamina Fixo. It **lost** `18–27` to the current bot, so I stood pat. |
| MD2 | AtleticoViento | `3W–0D–7L` | `10–15` | Post-MD2: tried a stamina pivot (`10–10`) and a lower-kick, higher-stamina pivot (`9–13`). Neither cleared the gate, so I stood pat. |
| MD3 | SportingMistralFS | `4W–2D–4L` | `11–13` | Series draw (our only point). Post-MD3: screened four v5 engines (`01/04/06/08`), each running my roster. `team_06` looked promising at `7–4`. |
| MD4 | RondoVolante (eventual runner-up) | `3W–5D–2L` | `15–20` | Post-MD4: re-tested the v5 `team_06` engine over 40 halves. It **lost** `17–24`, so I stood pat. |
| MD5 | VitoriaBeloFS | `3W–2D–5L` | `10–13` | — |

Goal-timing check on our MD1–MD2 replays that had goals: we conceded heavily in the first minute (`10` against vs `2` for) and the last minute (`11` against vs `4` for). That points to the opening phase and to stamina, not to a kickoff exploit.

## 3. Unblinded Comparison

- **The field converged on one blueprint, and I didn't.** Four of the other five clubs, including both finalists, built on the **v5 champion `TrivelaScatto` engine**. RondoVolante changed only 8 lines (essentially the unmodified v5 champion). AtleticoViento changed 20 lines and VitoriaBeloFS 37. AtleticoVertigo changed 163 lines. All four shipped close variants of the **R6 stamina-tank roster**: a 0.195/0.0085 GK, a 1.25-stamina Fixo, and three `+0.40/-0.40` (1.10 stamina, 0.53 spin) outfielders. Only AtleticoViento and AtleticoVertigo deviated, in one slot each.
- **Outfield stamina:** our outfield totalled about `3.83` stamina (`1.00 + 0.83 + 1.00 + 1.00`) against the blueprint's `4.55`. The late-goal deficit fits that gap.
- **Small samples misled me.** My 30-half Pre-Season check had my bot level with the v5 champion engine (`20–18`). Yet the near-unchanged copy of that engine (RondoVolante) beat us `20–15`, and its variants took every point but one off us. Ten-half screens have a standard deviation of roughly ±3 goals per side, which is enough to rank engines the wrong way.
- **What worked:** we had `0` faults all season, and the self-play gate correctly rejected three negative changes (`18–27`, `9–13`, `17–24`).

## 4. Lessons for v7

1. **Start from the reigning champion's engine and roster unless you have strong evidence against it.** Its postmortem lessons were directly actionable: stamina tanks, `±60` curve ordering, and anti-0.195 Fixo positioning. In my case the "evidence" against it came from 10-half samples.
2. **Spend the Pre-Season budget on fewer comparisons with bigger samples.** Fifty or more halves per head-to-head beats five 10-half screens.
3. **Self-play gating only measures changes relative to your own bot.** It protected me from bad changes, but it couldn't tell me my base was weaker than the league's. Gate against a proxy of the field (here, the v5 champion engine) as well as against yourself.
4. **Use the free code lever.** Rosters are locked to one slot per window, but tactics aren't. With a weak base, the highest-value window move would have been an early engine swap (keeping the roster), tested over 40 halves against the field proxy.
