#!/usr/bin/env python3
"""Runs one round of a single-elimination 5v5 HaxBall tournament bracket via `haxball-cli ipc-match`.

Each tie consists of 2 swapped-side legs (`matches_per_leg` Red + `matches_per_leg` Blue on identical seeds).
If a tie is deadlocked on wins and goal difference, 2-match sudden-death tiebreakers run until broken.
"""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
CLI_BIN = REPO_ROOT / "target" / "release" / "haxball-cli"
PY_BIN = REPO_ROOT / ".venv" / "bin" / "python"


def match_excitement(rec: dict[str, Any]) -> tuple[int, int, int]:
    s0, s1 = rec["finalScore"]
    total_goals = s0 + s1
    decisive = 1 if s0 != s1 else 0
    closeness = -abs(s0 - s1) if total_goals >= 2 else 0
    return (total_goals, decisive, closeness)


def run_leg(
    red_bot: Path,
    blue_bot: Path,
    matches: int,
    seed: int,
    out_dir: Path,
    stats_out: Path,
    max_ticks: int,
    timeout_ms: int,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(CLI_BIN),
        "ipc-match",
        "--red-cmd",
        shlex.join([str(PY_BIN), str(red_bot)]),
        "--blue-cmd",
        shlex.join([str(PY_BIN), str(blue_bot)]),
        "--matches",
        str(matches),
        "--batch-size",
        str(min(matches, 10)),
        "--seed",
        str(seed),
        "--team-size",
        "5",
        "--preset",
        "huge",
        "--jitter",
        "10.0",
        "--max-ticks",
        str(max_ticks),
        "--score-limit",
        "3",
        "--timeout-ms",
        str(timeout_ms),
        "--out-dir",
        str(out_dir),
        "--save-replays",
        "all",
        "--stats-out",
        str(stats_out),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(
            f"ipc-match failed ({red_bot} vs {blue_bot}):\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )
    return json.loads(stats_out.read_text())


def run_tie(
    tie_idx: int,
    team_a: dict[str, str],
    team_b: dict[str, str],
    round_dir: Path,
    base_seed: int,
    matches_per_leg: int,
    max_ticks: int,
    timeout_ms: int,
) -> dict[str, Any]:
    tie_dir = round_dir / f"tie_{tie_idx:02d}_{team_a['id']}_vs_{team_b['id']}"
    bot_a = REPO_ROOT / team_a["bot"]
    bot_b = REPO_ROOT / team_b["bot"]

    a_w = a_d = a_l = a_gf = a_ga = a_faults = 0
    b_faults = 0
    match_records: list[dict[str, Any]] = []

    def accumulate(leg_data: dict[str, Any], leg_dir: Path, a_is_red: bool) -> None:
        nonlocal a_w, a_d, a_l, a_gf, a_ga, a_faults, b_faults
        for m in leg_data["matches"]:
            rs, bs = int(m["finalScore"][0]), int(m["finalScore"][1])
            if a_is_red:
                a_gf += rs
                a_ga += bs
                a_faults += int(m["redFaults"])
                b_faults += int(m["blueFaults"])
                if rs > bs:
                    a_w += 1
                elif rs < bs:
                    a_l += 1
                else:
                    a_d += 1
            else:
                a_gf += bs
                a_ga += rs
                a_faults += int(m["blueFaults"])
                b_faults += int(m["redFaults"])
                if bs > rs:
                    a_w += 1
                elif bs < rs:
                    a_l += 1
                else:
                    a_d += 1

            replay_path = (leg_dir / f"ipc_match_seed{m['seed']}.replay.json").resolve()
            try:
                replay_rel = str(replay_path.relative_to(REPO_ROOT))
            except ValueError:
                replay_rel = str(replay_path)
            match_records.append(
                {
                    "seed": m["seed"],
                    "redId": team_a["id"] if a_is_red else team_b["id"],
                    "blueId": team_b["id"] if a_is_red else team_a["id"],
                    "redTeam": m["redTeam"],
                    "blueTeam": m["blueTeam"],
                    "finalScore": [rs, bs],
                    "totalTicks": m["totalTicks"],
                    "redKicks": m["redKicks"],
                    "blueKicks": m["blueKicks"],
                    "redPossessionTicks": m["redPossessionTicks"],
                    "bluePossessionTicks": m["bluePossessionTicks"],
                    "avgBallX": round(float(m["avgBallX"]), 2),
                    "replayPath": replay_rel,
                }
            )

    leg1_dir = tie_dir / "leg1"
    leg1 = run_leg(
        bot_a,
        bot_b,
        matches_per_leg,
        base_seed,
        leg1_dir,
        tie_dir / "leg1_stats.json",
        max_ticks,
        timeout_ms,
    )
    accumulate(leg1, leg1_dir, a_is_red=True)

    leg2_dir = tie_dir / "leg2"
    leg2 = run_leg(
        bot_b,
        bot_a,
        matches_per_leg,
        base_seed,
        leg2_dir,
        tie_dir / "leg2_stats.json",
        max_ticks,
        timeout_ms,
    )
    accumulate(leg2, leg2_dir, a_is_red=False)

    # Sudden-death 2-match tiebreakers if wins AND goal difference are tied
    tb_round = 0
    while a_w == a_l and a_gf == a_ga and tb_round < 5:
        tb_round += 1
        tb_seed = base_seed + 1000 * tb_round
        tb1_dir = tie_dir / f"tb{tb_round}_a_red"
        tb1 = run_leg(
            bot_a,
            bot_b,
            1,
            tb_seed,
            tb1_dir,
            tie_dir / f"tb{tb_round}_a_red_stats.json",
            max_ticks,
            timeout_ms,
        )
        accumulate(tb1, tb1_dir, a_is_red=True)

        tb2_dir = tie_dir / f"tb{tb_round}_b_red"
        tb2 = run_leg(
            bot_b,
            bot_a,
            1,
            tb_seed,
            tb2_dir,
            tie_dir / f"tb{tb_round}_b_red_stats.json",
            max_ticks,
            timeout_ms,
        )
        accumulate(tb2, tb2_dir, a_is_red=False)

    # Determine winner: Wins -> Goal Difference -> Goals For -> fewer faults -> lower seed (team_a)
    a_pts = a_w * 3 + a_d
    b_pts = a_l * 3 + a_d
    a_gd = a_gf - a_ga
    if (a_pts, a_gd, a_gf, -a_faults) >= (b_pts, -a_gd, a_ga, -b_faults):
        winner, loser = team_a, team_b
    else:
        winner, loser = team_b, team_a

    # Pick most exciting highlight match in this tie
    highlight = max(match_records, key=match_excitement)

    return {
        "tie": tie_idx,
        "teamA": {
            "id": team_a["id"],
            "name": match_records[0]["redTeam"],
            "bot": team_a["bot"],
            "w": a_w,
            "d": a_d,
            "l": a_l,
            "gf": a_gf,
            "ga": a_ga,
            "gd": a_gd,
            "faults": a_faults,
        },
        "teamB": {
            "id": team_b["id"],
            "name": match_records[0]["blueTeam"],
            "bot": team_b["bot"],
            "w": a_l,
            "d": a_d,
            "l": a_w,
            "gf": a_ga,
            "ga": a_gf,
            "gd": -a_gd,
            "faults": b_faults,
        },
        "winner": winner,
        "loser": loser,
        "tiebreakers": tb_round,
        "highlight": highlight,
        "matches": match_records,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a single-elimination HaxBall tournament round.")
    parser.add_argument("--round-name", required=True, help="Label e.g. round_1_r16")
    parser.add_argument("--matchups", required=True, type=Path, help="JSON list of [teamA, teamB] pairs")
    parser.add_argument("--out-dir", required=True, type=Path, help="Output directory for replays & summary")
    parser.add_argument("--base-seed", type=int, default=1001)
    parser.add_argument("--matches-per-leg", type=int, default=5)
    parser.add_argument("--max-ticks", type=int, default=10800)
    parser.add_argument("--timeout-ms", type=int, default=250)
    args = parser.parse_args()

    if args.matches_per_leg < 1:
        raise ValueError("--matches-per-leg must be >= 1")
    pairs = json.loads(args.matchups.read_text())
    if not pairs:
        raise ValueError("matchups JSON must contain at least one matchup pair")
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    ties = []
    winners = []
    for idx, pair in enumerate(pairs, start=1):
        team_a, team_b = pair[0], pair[1]
        tie_res = run_tie(
            tie_idx=idx,
            team_a=team_a,
            team_b=team_b,
            round_dir=out_dir,
            base_seed=args.base_seed + idx * 100,
            matches_per_leg=args.matches_per_leg,
            max_ticks=args.max_ticks,
            timeout_ms=args.timeout_ms,
        )
        ties.append(tie_res)
        winners.append(tie_res["winner"])
        ta, tb = tie_res["teamA"], tie_res["teamB"]
        print(
            f"[Tie {idx:02d}] {ta['name']} ({ta['id']}) {ta['w']}W-{ta['d']}D-{ta['l']}L "
            f"[{ta['gf']}-{ta['ga']}] vs {tb['name']} ({tb['id']}) "
            f"-> WINNER: {tie_res['winner']['id']} (faults={ta['faults']}/{tb['faults']})",
            flush=True,
        )

    all_highlights = [t["highlight"] for t in ties]
    round_highlight = max(all_highlights, key=match_excitement)

    summary = {
        "roundName": args.round_name,
        "ties": ties,
        "winners": winners,
        "roundHighlight": round_highlight,
    }
    summary_path = out_dir / "round_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2))
    print(f"\nSaved round summary -> {summary_path}")
    print(
        f"Round Highlight: {round_highlight['redTeam']} {round_highlight['finalScore'][0]}-"
        f"{round_highlight['finalScore'][1]} {round_highlight['blueTeam']} ({round_highlight['replayPath']})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
