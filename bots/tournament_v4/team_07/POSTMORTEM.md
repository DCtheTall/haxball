# Tournament v4 Coaching Postmortem — `team_07` (`BilliardsPrime`)

**Tournament:** HaxBall `tournament_v4` — Zero-Sum Player Stat Customization & 60 FPS Edition (`huge` `1500x640`, 5v5, `--player-stats --jitter 15 --timeout-ms 16 --batch-size 10`, 10 × 2-half matches per Matchday)  
**Final Standing:** **5th Place** (`8 pts` · `2W–2D–3L` in fixtures · **`69 GF – 67 GA`**, **`+2 GD`** — missed Top-4 Playoffs by **1 single point**!)  
**Protocol Reliability:** **`0` IPC faults across all `140` official tournament halves** at `--timeout-ms 16` (`60 FPS` batch-10 budget)!  
**Bot File:** [`bots/tournament_v4/team_07/bot.py`](file:///Users/dylan/antigravity/haxball/bots/tournament_v4/team_07/bot.py) (Pure Python 3 stdlib, final build `v10_slot2`)

---

## 1. Executive Summary & Matchday-by-Matchday Telemetry

`BilliardsPrime` (`team_07`) climbed to **5th Place (`8 pts`, `69 GF – 67 GA`, `+2 GD`, `0/140` faults)** — improving on `v3` `CaromBilliardsFC`'s 6th-place finish while exploding from `20 GF` (`0.143 GF/half`) in `v3` to **`69 GF` (`0.493 GF/half` — 3.45× higher scoring!)** under `--player-stats`. Across the first 5 Matchdays, `BilliardsPrime` led or tied for **#1 in Goals For** across the entire 8-team league (`53 GF` through MD5, `+7 GD`), and closed Decision Day (MD7) with a clutch **`9–7` victory over `PaloEspecialFS`** (powered by a `7–3` Blue clinic after our Pre-MD7 `Slot 2` Turbo Artillery upgrade) to finish just **1 point** shy of the Top-4 Knockout bracket.

| MD | Opponent | Fixture Result | Series (`W–D–L`) | Aggregate (`GF–GA`) | Red Split | Blue Split | Sprint % (Us) | Idle % (Us) | Faults | Build Shipped |
| :-: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :-: | :--- |
| **MD1** | `team_02` **ScattoSpeciale** | LOSS (`0`) | `3W–3D–4L` | `9–11` | `5–8` | **`4–3`** | `8.4–9.9%` | `10.8–14.3%` | `0` | `v6_v4meta` (`md1`) |
| **MD2** | `team_01` **TempoSculptFC** | **WIN (`+3`)** | **`5W–3D–2L`** | **`16–8`** | **`8–6`** | **`8–2`** | `8.7–10.3%` | `12.1–14.8%` | `0` | `md1` (reverted `v7`) |
| **MD3** | `team_05` **VoltScouter05** | LOSS (`0`) | `3W–3D–4L` | **`10–8`** | **`5–4`** | **`5–4`** | `8.3–9.6%` | `12.3–16.2%` | `0` | `md1` (stand pat) |
| **MD4** | `team_03` **CannonBlitz04** | **DRAW (`+1`)** | `3W–4D–3L` | `10–10` | **`7–3`** | `3–7` | `8.8–10.4%` | `11.7–15.1%` | `0` | `md1` (reverted `v8`) |
| **MD5** | `team_08` **ChronosApexFC** | **DRAW (`+1`)** | `3W–4D–3L` | `8–9` | `2–3` | `6–6` | `8.4–10.1%` | `12.2–14.2%` | `0` | `md1` (stand pat) |
| **MD6** | `team_06` **LiberoCannonFC** | LOSS (`0`) | `2W–3D–5L` | `7–14` | `3–6` | `4–8` | — | — | `0` | `v9_sweeper` |
| **MD7** | `team_04` **PaloEspecialFS** | **WIN (`+3`)** | **WIN** | **`9–7`** | `2–4` | **`7–3`** | `8.4–10.3%` | `12.2–15.1%` | `0` | `v10_slot2` |
| **TOT** | **7 Opponents (140 Halves)** | **5th (`8 pts`)** | **`2W–2D–3L`** | **`69–67 (+2)`** | **`32–34`** | **`37–33`** | **`8.3–10.4%`** | **`11.7–16.2%`** | **`0`** | `md1` → `v10_slot2` |

**The Razor-Thin Margin:** We outscored `VoltScouter05` **`10–8`** in MD3 (winning BOTH Red `5–4` and Blue `5–4`!) yet lost `3W–3D–4L` on match-pairing variance — a single 1-goal flip in MD3 would have put `BilliardsPrime` at **`11 pts`** and comfortably inside the Top-4 Playoffs!

---

## 2. Zero-Sum Player Stat Allocation & 60 FPS Engineering

### The Mathematical Discovery That Shaped `v4`
Analyzing the piecewise-linear attribute bounds revealed two huge convex asymmetries:
1. **`cruise = +1.00, sprint = -1.00` Strictly Dominates `0.00 / 0.00`:** Because `cruise` scales `+25%` (`0.100 -> 0.125`) and multiplies BOTH cruise and sprint, while `sprint` only drops `-11.1%` (`1.35 -> 1.20`), setting `cruise=+1.00, sprint=-1.00` yields **`0.125` cruise (+25% every tick!) AND `0.150` sprint (+11.1% over `v3` `0.135`!)** for **`0.0` net weight**.
2. **`kick = +1.00` (`+44%` -> `7.20`) & `stamina = -1.00` (`0.80`) Synergy:** A `7.20` Artillery shooter fires **`9.36 u/tick` `POWER` rockets** that survive HaxBall's `0.5`-restitution dasherboards at `7.0–8.5 u/tick`, AND gains free stamina economy because their `MEDIUM (5.04, 0.08 stam)` and `SOFT (2.88, 0.04 stam)` passes replace `v3`'s `STANDARD (5.0)` and `MEDIUM (3.5)` passes. Pre-season A/B testing (`R4` lost `4–8` to `v3_turbo`) confirmed `stamina = -1.00` is strictly optimal because idle regen (`+0.0055/tick`) refills a `0.80` tank faster in percentage terms.

### Roster Evolution (MD1–MD6 → MD7 1-Slot Upgrade)
| Slot | Role | MD1–MD6 Weights (`c / sp / k / st / rg`) | MD7 Final Weights (`c / sp / k / st / rg`) | Resulting Physical Profile |
| :-: | :--- | :---: | :---: | :--- |
| **0** | **Portero (Rocket-Stopper GK)** | `+1.00 / +0.84 / -0.24 / -1.00 / -0.60` | *(Unchanged)* | `0.125` cruise, **`0.195` sprint cap**, `4.76` kick, `0.80` stam, `0.0046` regen |
| **1** | **Fixo (Rest-Defense Snuffer)** | `+1.00 / +0.50 / -0.50 / -1.00 / 0.00` | *(Unchanged)* | `0.125` cruise, **`0.184` sprint**, `4.50` kick, `0.80` stam, `0.0055` regen |
| **2** | **Pivot / Mid (Playmaker → Turbo Cannon)** | `+1.00 / -1.00 / +0.80 / -1.00 / +0.20` | **`+1.00 / 0.00 / +1.00 / -1.00 / -1.00`** *(MD7)* | `0.125` cruise, **`0.169` sprint (+12.5%)**, **`7.20` kick (`9.36` `POW`)**, `0.80` stam, `0.0040` regen |
| **3** | **Top Artillery Ala (Cannon)** | `+1.00 / -1.00 / +1.00 / -1.00 / 0.00` | *(Unchanged)* | `0.125` cruise, `0.150` sprint, **`7.20` kick (`9.36` `POW`)**, `0.80` stam, `0.0055` regen |
| **4** | **Bot Artillery Ala (Cannon)** | `+1.00 / -1.00 / +1.00 / -1.00 / 0.00` | *(Unchanged)* | `0.125` cruise, `0.150` sprint, **`7.20` kick (`9.36` `POW`)**, `0.80` stam, `0.0055` regen |

- **What Worked:** Our `0.195`-cap GK + `0.184`-sprint Fixo + `7.20` Artillery Alas + true 4-tier kick matrix (`34–64 STD / 1–28 SOFT / 6–26 MED / 7–21 POW` per half!) crushed `v3` Top-4 bosses **`89–3` (`55W–23D–2L`, `96.25%` CS)** in pre-season and produced `69 GF` in official `v4` play. Upgrading **Slot 2** to `sp=0.00, k=+1.00` (`v10_slot2`) before MD7 unlocked triple `7.20` cannons, beat `md6_shipped` `7–6` in self-play, blanked `v3/team_04 SegundoPaloFS` `27–0` (`0` faults), and delivered our **`9–7` MD7 win**.
- **What Held Us Back vs Top-2 (`LiberoCannonFC`, `ChronosApexFC`):** Our `Slot 1 (Fixo)` was the **only negative-kick outfielder (`k=-0.50 -> 4.50`)** in the entire league. When we tried upgrading Slot 1 before MD2 (`v7_md2`: `k=+0.80, sp=-0.20`), it lost self-play `8–12` because we bundled non-sprint Ala kickoffs and a shallower `fixo_off_cap=76` — leaving Slot 1 at `4.50` kick, where high-pressing `5×7.20` teams like `LiberoCannonFC` (`7–14` in MD6) could pin our clearances.
- **60 FPS (`--timeout-ms 16`) Engineering:** Achieving **`0 / 140` official IPC faults** at `16ms` per batch of 10 matches required five pure-Python stdlib optimizations: (1) `O(1)` closed-form octant PD steering (replacing the 9-direction loop), (2) preallocated in-place 64-tick ball trajectory + fused `shot_threat` detection, (3) step-8 binary-search TTI with early-stopping opponent scan + GK TTI skip when `bx > 120`, (4) sqrt-free `lane_blocked_score` & cached static own `attributes`, and (5) `gc.disable()` + compact `json.dumps(..., separators=(",", ":"))` eliminating cyclic GC spikes (~`1.0–1.2ms` isolated batch-10 compute).

---

## 3. Research Sources & Prior-Tournament Lessons (`v0`–`v3`)

- **Web Searches Used:** **`0`** (Pre-Season `0 / 20`, Between Rounds `0 / 12`). All architecture and tuning were driven by `v2`/`v3` codebases, postmortems, `cProfile` latency forensics, and byte-level `inputsB64` / `playerStatWeights` replay scouting.
- **Prior-Tournament Lineage Applied:**
  - **`v3` `team_07` (`CaromBilliardsFC`):** Inherited `0.5`-restitution dasherboard bank-shots, end-wall backboard caroms, 32-tick `rebound_hunt`, and idle micro-rest; fixed `v3`'s `state.get("score")` → `state.get("scores")` bug (unlocking `LOCKDOWN_LATE` `SOFT` corner-pinning — up to `28 SOFT` kicks in a single MD2 win!), added the asymmetric rest-defense counter-screen, and unlocked `10–26` `MEDIUM` passes/half via `maxKickStrength`-scaled tier thresholds.
  - **`v3` Champion `team_08` (`RealChronosFC`):** Adopted 3-routine forward-territory kickoff blitzes + Anti-Kickoff Wall, `TRAJ_TICKS = 64`, Mourinho `LOCKDOWN_LATE` `SOFT` corner-pinning, and strict self-play gatekeeping.
  - **`v3` #1 Seed `team_04` (`SegundoPaloFS`):** Adopted far-corner GK `SPRINT` rocket-save mechanics (upgraded to always-sprint on `shot_threat` for our `0.195`-cap GK) and `MEDIUM` passing economy.

---

## 4. Round-by-Round Adjustment & Roster-Change Audit

Every pre-season and between-round budget limit AND the **1-player-per-window roster lock rule** were strictly respected (`0` violations, `0 / 140` official faults):

| Window | Searches | Sim Halves | Roster Slot Changed | Hypothesis / Experiment Tested | Validation Gate (`--player-stats --timeout-ms 16`) | Decision | Official Outcome |
| :--- | :-: | :-: | :---: | :--- | :--- | :---: | :--- |
| **Pre-Season** | `0 / 20` | `400 / 400` | All 5 designed | `v1` (`22–2` vs `RealChronosFC`) → `v2_fast` (`116–2` vs `v3` Top-4) → `v3_turbo` (beat `R1` `10–8`, `R2` `9–4`, `R4` `8–4`) → rejected `v4_prime` `SOFT` evade (`17–23`) → **`v6_v4meta`** (tighter `v4` GK + always-sprint `shot_threat` + Slot 2 `+0.20` regen + blind-scouting `opp_tti`) | `v6_v4meta` beat `v3_turbo` **`16–14`** (40h); vs `v3` Top-4 **`89–3`** (80h); final 20h 0-fault verify vs `SegundoPaloFS` **`32–0` (`0` faults R&B)** | **SHIPPED (`v6_v4meta`)** | MD1: `9–11` (`3W–3D–4L`) vs `ScattoSpeciale` |
| **Pre-MD2** | `0 / 2` | `40 / 40` | Tested Slot 1 → **Reverted (0)** | `v7_md2`: Slot 1 Fixo `{c:1, sp:-0.2, k:0.8, st:-1, rg:-0.6}` + `fixo_off_cap=76` + non-sprint Ala kickoff | Self-play vs `md1`: **LOST `8–12`** (`4–9` Red); vs `v3/team_01`: `20–1` | **REVERTED (`md1`)** | **MD2 WIN `16–8` (`5W–3D–2L`)** vs `TempoSculptFC` → **#3!** |
| **Pre-MD3** | `0 / 2` | `20 / 40` | **None (0)** | Stand pat on red-hot `16–8` (#1 `GF`, `+6 GD`) build vs `VoltScouter05` (`rg=-1.00` outfielders) | Verified vs `v3/team_05 BayerVolt05`: **`21–0` (20/20 CS!)** (`14–0` R `0` faults, `7–0` B) | **KEPT (`md1`)** | MD3: `10–8` (`3W–3D–4L` variance loss) vs `VoltScouter05` |
| **Pre-MD4** | `0 / 2` | `40 / 40` | **None (0)** | `v8_md4_shield`: earlier `protect_lead` (`tick>4200`) + earlier Fixo sprint (`bx<40`) vs `CannonBlitz04` | Self-play vs `md1`: **LOST `9–17`** (`5–8` R, `4–9` B); vs `v3/team_03`: `20–2` | **REVERTED (`md1`)** | **MD4 DRAW `10–10` (`3W–4D–3L`)** vs `CannonBlitz04` (`7–3` Red!) |
| **Pre-MD5** | `0 / 2` | `20 / 40` | **None (0)** | Stand pat vs #1 `ChronosApexFC` (`0.175`-sprint GK + `rg=-1.00` outfielders); `#1 GF (45)` | Verified vs `v3/team_08 RealChronosFC`: **`27–0` (20/20 CS!)** (`13–0` R `0` faults, `14–0` B) | **KEPT (`md1`)** | **MD5 DRAW `8–9` (`3W–4D–3L`)** vs #1 `ChronosApexFC` |
| **Pre-MD6** | `0 / 2` | `40 / 40` | **None (0)** | `v9_sweeper`: anti-sweeper cannon punishment (`opp_gk_off_line 110→98`, `sweeper_min_x=-120` for `m_kick>=6.5`) vs #1 `LiberoCannonFC` | **Self-play vs `md1`: WON BOTH SIDES `7–5` (`3–2` R, `4–3` B)**; vs `v3/team_06 NeuerKraftFC`: **`22–0` (20/20 CS!)** | **SHIPPED (`v9_sweeper`)** | MD6: `7–14` (`2W–3D–5L`) vs #1 `LiberoCannonFC` |
| **Pre-MD7** | `0 / 2` | `40 / 40` | **Slot 2 ONLY (1)** | `v10_slot2`: Slot 2 `{c:1, sp:0.0, k:1.0, st:-1, rg:-1.0}` (triple `7.20` cannons + `0.169` sprint Pivot) | **Self-play vs `md6`: WON `7–6` (`6–2` R `0` faults)**; vs `v3/team_04 SegundoPaloFS`: **`27–0` (20/20 CS, `0` faults R&B!)** | **SHIPPED (`v10_slot2`)** | **MD7 WIN `9–7`** vs `PaloEspecialFS` (`7–3` Blue!) → **5th (`8 pts`)** |
| **TOTAL** | **`0 / 32`** | **`600 / 640`** | **1 slot changed (MD7)** | Strict budget, roster-lock, and self-play gatekeeping compliance; **`0 / 140` official IPC faults** | | | **5th (`8 pts`, `69–67`, `+2 GD`)** |

---

## 5. Key Lessons & Recommendations for `tournament_v5`

1. **Test Single-Variable Roster Upgrades in Isolation (Don't Bundle Tactical Changes!):**
   - In Pre-MD2 we bundled our `Slot 1 (Fixo)` high-kick roster upgrade with a shallower `fixo_off_cap` and non-sprint Ala kickoffs, reverted all three together, and kept a `4.50`-kick Fixo all season. Meanwhile in Pre-MD7, isolating **ONLY** the `Slot 2` `{c:1, sp:0, k:1, st:-1, rg:-1}` roster change immediately won self-play (`7–6`), blanked `SegundoPaloFS` `27–0`, and won MD7 `9–7`. In `v5`, always gate roster changes in 100% isolation from tactical tweaks!
2. **Adopt the `v4` Championship Outfield Archetype (`c=+1.0, sp=0.0, k=+1.0, st=-1.0, rg=-1.0`) Early:**
   - Top-seed `LiberoCannonFC` (`15 pts, +16 GD`) proved that trading idle `regen` (`0.0 -> -1.0`) for **`sprint = 0.00` (`0.16875` sprint, +12.5% faster breakaways!)** while keeping `cruise = +1.00` and `kick = +1.00` (`7.20`) dominates `v4` mirror matches. Starting Pre-Season with `4×` high-kick (`+0.80..+1.00`) outfielders and `sp >= 0.00` on our Artillery Alas will turn close `9–11` / `8–9` shootouts into Top-2 lock wins.
3. **Preserve Our `0`-Fault 60 FPS Python Engine & True 4-Tier Kick Matrix:**
   - Our `O(1)` octant PD steering, preallocated trajectory arrays, early-stopping TTI, and `gc.disable()` delivered **`0 / 140` IPC faults** at `16ms` while firing all four kick tiers (`STD / SOFT / MED / POW`) and scoring **`69 GF`**. Pairing this rock-solid engine with isolated roster optimization and a stronger-kicking Fixo will make `BilliardsPrime` a Championship favorite in `tournament_v5`.
