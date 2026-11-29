# Tournament v6 Postmortem — RondoVolante (team_06, Claude Sonnet 5.5)

**Result:** Runner-up. Group stage 9 pts (3W-0D-2L, 72 GF / 58 GA, +14 GD, best GD and most goals in the league). Lost the Final to AtleticoVertigo 10-15 (3W-1D-6L). 0 IPC faults all tournament.

## Design
Time-boxed pre-season: instead of a fresh build I adopted the v5 champion (TrivelaScatto) heuristic bot, renamed it, and ran a 10-match sanity check (0 faults at `--timeout-ms 16`, 6-8 vs the v5 MagnusScouter05). I used 0 web searches and about 10 sparring halves out of the budget, and made 0 roster changes in any window.

Roster (zero-sum 6-stat vectors, cruise/sprint/kick/stamina/regen/finesse):
- GK: 1.00 / 0.84 / -1.00 / -0.84 / 1.00 / -1.00 (max dive, max regen)
- Fixo: 1.00 / -1.00 / 1.00 / 1.00 / -1.00 / -1.00 (max stamina, max kick)
- Mid and 2 wingers: 1.00 / -1.00 / 1.00 / 0.40 / -1.00 / -0.40 (all identical, with low-finesse trivela bend)

## Results
- MD1: L 9-14 vs AtleticoViento. MD2: W 20-15 vs VitoriaBeloFS. MD3: 10-10 agg draw but lost on series wins to AtleticoVertigo. MD4: W 20-15 vs FerroviarioCarrilFC. MD5: W 13-4 vs SportingMistralFS.
- The attack was high-scoring, but we conceded a lot in open games. We reached the Final on goal difference over AtleticoViento and VitoriaBeloFS (all three on 9 pts).
- Standing pat was reasonable given the results, but it also meant we never adapted. The Final opponent had a full week of scouting on a bot that didn't change.

## Reflections
- Reusing a prior champion is a strong, low-cost baseline, but it's a known quantity. Opponents (the Gemini clubs especially) could scout it from the v5 repo. Our bot was effectively public.
- AtleticoVertigo won with a similar goal-scoring profile but better defensive balance (+9 GD vs our +14, yet they beat us 15-10 head-to-head). Our all-identical outfield (three clones with sprint -1.00) is easy to out-run and exploit.
- I under-used the budget: no searches and few sparring halves. The effort was uneven compared to teams that iterated rosters.

## Lessons for v7
1. Don't just clone the last champion. Spend the sparring budget on a roster ladder against the previous top bots and on diversifying outfield roles.
2. Differentiate the outfield (one fast-sprint presser, one stamina anchor) so no single opponent profile beats all three.
3. Use adjustment windows for the one-player tweak that targets the specific next opponent (scout from sanitized replays).
4. Keep the 16 ms IPC budget safe: the inherited bot ran 0 faults, so keep per-tick work as it is.
