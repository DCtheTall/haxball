#!/usr/bin/env python3
"""
Reusable FIFA Group Stage (2-half side-swapped matches) and Knockout runner for tournament_v2.

Each fixture plays two 3-minute halves (10,800 ticks each, score_limit=0) switching sides at halftime:
  - Half 1: Team A (Red) vs Team B (Blue)
  - Half 2: Team B (Red) vs Team A (Blue)
Aggregate goals across both halves decide the fixture (FIFA points: Win=3, Draw=1, Loss=0).
"""

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
CLI_BIN = REPO_ROOT / "target" / "release" / "haxball-cli"
PYTHON_BIN = REPO_ROOT / ".venv" / "bin" / "python"


def run_half_batch(
    red_bot: str,
    blue_bot: str,
    matches: int,
    seed: int,
    max_ticks: int,
    timeout_ms: int,
    out_dir: Path,
    stats_path: Path,
    preset: str = "huge",
    team_size: int = 5,
    jitter: float = 0.0,
    save_replays: str = "goals",
    stamina_kick: bool = False,
    stamina: bool = False,
    variable_kick: bool = False,
    curve_shots: bool = False,
    player_stats: bool = False,
    open_stats: bool = False,
    soccer_rules: bool = False,
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    red_cmd = shlex.join([str(PYTHON_BIN), red_bot])
    blue_cmd = shlex.join([str(PYTHON_BIN), blue_bot])
    cmd = [
        str(CLI_BIN),
        "ipc-match",
        "--red-cmd", red_cmd,
        "--blue-cmd", blue_cmd,
        "--preset", preset,
        "--team-size", str(team_size),
        "--matches", str(matches),
        "--batch-size", str(min(matches, 10)),
        "--seed", str(seed),
        "--max-ticks", str(max_ticks),
        "--score-limit", "0",
        "--timeout-ms", str(timeout_ms),
        "--out-dir", str(out_dir),
        "--save-replays", save_replays,
        "--stats-out", str(stats_path),
    ]
    if jitter > 0.0:
        cmd.extend(["--jitter", str(jitter)])
    if stamina_kick:
        cmd.append("--stamina-kick")
    if stamina:
        cmd.append("--stamina")
    if variable_kick:
        cmd.append("--variable-kick")
    if curve_shots:
        cmd.append("--curve-shots")
    if player_stats:
        cmd.append("--player-stats")
    if open_stats:
        cmd.append("--open-stats")
    if soccer_rules:
        cmd.append("--soccer-rules")

    proc = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)
    if proc.returncode != 0:
        print(f"ERROR running ipc-match: {' '.join(cmd)}", file=sys.stderr)
        print(proc.stdout, file=sys.stderr)
        print(proc.stderr, file=sys.stderr)
        sys.exit(proc.returncode)

    with open(stats_path, "r", encoding="utf-8") as f:
        return json.load(f)


def rel_path(p: Path) -> str:
    try:
        return str(p.relative_to(REPO_ROOT))
    except ValueError:
        return str(p)


def extract_half_record(m: dict, red_id: str, blue_id: str, replay_dir: Path) -> dict:
    seed = m["seed"]
    replay_file = replay_dir / f"ipc_match_seed{seed}.replay.json"
    return {
        "seed": seed,
        "redId": red_id,
        "blueId": blue_id,
        "redTeam": m["redTeam"],
        "blueTeam": m["blueTeam"],
        "finalScore": m["finalScore"],
        "totalTicks": m["totalTicks"],
        "redKicks": m["redKicks"],
        "blueKicks": m["blueKicks"],
        "redPossessionTicks": m["redPossessionTicks"],
        "bluePossessionTicks": m["bluePossessionTicks"],
        "avgBallX": round(m["avgBallX"], 2),
        "replayPath": rel_path(replay_file) if replay_file.exists() else None,
    }


def score_half_excitement(h: dict) -> tuple:
    r, b = h["finalScore"]
    total = r + b
    diff = abs(r - b)
    decisive = 1 if r != b else 0
    has_replay = 1 if h.get("replayPath") else 0
    kicks = h.get("redKicks", 0) + h.get("blueKicks", 0)
    return (has_replay, total, decisive, -diff, kicks)


def cmd_matchday(args) -> None:
    with open(args.matchups, "r", encoding="utf-8") as f:
        matchups = json.load(f)

    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = (REPO_ROOT / out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    n_matches = args.matches_per_fixture
    fixtures = []
    all_halves = []

    for idx, pair in enumerate(matchups, start=1):
        a, b = pair[0], pair[1]
        a_id, a_bot = a["id"], a["bot"]
        b_id, b_bot = b["id"], b["bot"]
        fix_dir = out_dir / f"fixture_{idx:02d}_{a_id}_vs_{b_id}"
        h1_dir = fix_dir / "half1"
        h2_dir = fix_dir / "half2"

        seed_h1 = args.base_seed + idx * 100 + 1
        seed_h2 = args.base_seed + idx * 100 + 51

        h1_stats = run_half_batch(
            a_bot, b_bot, n_matches, seed_h1, args.max_ticks, args.timeout_ms,
            h1_dir, fix_dir / "half1_stats.json", preset=args.preset, team_size=args.team_size,
            jitter=args.jitter,
            save_replays="goals", stamina_kick=args.stamina_kick,
            stamina=args.stamina, variable_kick=args.variable_kick,
            curve_shots=args.curve_shots,
            player_stats=args.player_stats, open_stats=args.open_stats,
            soccer_rules=args.soccer_rules,
        )
        h2_stats = run_half_batch(
            b_bot, a_bot, n_matches, seed_h2, args.max_ticks, args.timeout_ms,
            h2_dir, fix_dir / "half2_stats.json", preset=args.preset, team_size=args.team_size,
            jitter=args.jitter,
            save_replays="goals", stamina_kick=args.stamina_kick,
            stamina=args.stamina, variable_kick=args.variable_kick,
            curve_shots=args.curve_shots,
            player_stats=args.player_stats, open_stats=args.open_stats,
            soccer_rules=args.soccer_rules,
        )

        h1_list = h1_stats["matches"]
        h2_list = h2_stats["matches"]
        a_name = h1_list[0]["redTeam"]
        b_name = h1_list[0]["blueTeam"]

        a_w = b_w = draws = 0
        a_gf = b_gf = 0
        a_pts = b_pts = 0
        a_faults = b_faults = 0
        a_poss = b_poss = 0
        a_kicks = b_kicks = 0
        avg_ball_x_sum = 0.0
        matches_detail = []
        fixture_halves = []

        for k in range(n_matches):
            h1_m = h1_list[k]
            h2_m = h2_list[k]
            h1_rec = extract_half_record(h1_m, a_id, b_id, h1_dir)
            h2_rec = extract_half_record(h2_m, b_id, a_id, h2_dir)
            fixture_halves.extend([h1_rec, h2_rec])
            all_halves.extend([h1_rec, h2_rec])

            ga = h1_m["finalScore"][0] + h2_m["finalScore"][1]
            gb = h1_m["finalScore"][1] + h2_m["finalScore"][0]
            a_gf += ga
            b_gf += gb
            if ga > gb:
                a_w += 1
                a_pts += 3
            elif gb > ga:
                b_w += 1
                b_pts += 3
            else:
                draws += 1
                a_pts += 1
                b_pts += 1

            a_faults += h1_m["redFaults"] + h2_m["blueFaults"]
            b_faults += h1_m["blueFaults"] + h2_m["redFaults"]
            a_poss += h1_m["redPossessionTicks"] + h2_m["bluePossessionTicks"]
            b_poss += h1_m["bluePossessionTicks"] + h2_m["redPossessionTicks"]
            a_kicks += h1_m["redKicks"] + h2_m["blueKicks"]
            b_kicks += h1_m["blueKicks"] + h2_m["redKicks"]
            avg_ball_x_sum += (h1_m["avgBallX"] - h2_m["avgBallX"]) / 2.0

            matches_detail.append({
                "match": k + 1,
                "scoreA": ga,
                "scoreB": gb,
                "half1": h1_rec,
                "half2": h2_rec,
            })

        total_poss = max(1, a_poss + b_poss)
        a_avg_ball_x = round(avg_ball_x_sum / max(1, n_matches), 2)
        if a_pts > b_pts:
            result_str = f"{a_id} SERIES WIN"
        elif b_pts > a_pts:
            result_str = f"{b_id} SERIES WIN"
        else:
            result_str = "SERIES DRAW"

        fixture_hl = max(fixture_halves, key=score_half_excitement) if fixture_halves else None
        fixture_summary = {
            "fixture": idx,
            "matchesPlayed": n_matches,
            "teamA": {
                "id": a_id,
                "name": a_name,
                "bot": a_bot,
                "w": a_w,
                "d": draws,
                "l": b_w,
                "goals": a_gf,
                "points": a_pts,
                "kicks": a_kicks,
                "kicksPerHalf": round(a_kicks / (2.0 * n_matches), 2),
                "possessionPct": round(100.0 * a_poss / total_poss, 2),
                "avgBallX": a_avg_ball_x,
                "faults": a_faults,
            },
            "teamB": {
                "id": b_id,
                "name": b_name,
                "bot": b_bot,
                "w": b_w,
                "d": draws,
                "l": a_w,
                "goals": b_gf,
                "points": b_pts,
                "kicks": b_kicks,
                "kicksPerHalf": round(b_kicks / (2.0 * n_matches), 2),
                "possessionPct": round(100.0 * b_poss / total_poss, 2),
                "avgBallX": round(-a_avg_ball_x, 2),
                "faults": b_faults,
            },
            "result": result_str,
            "highlight": fixture_hl,
            "matches": matches_detail,
        }
        fixtures.append(fixture_summary)

        print(
            f"[MD{args.matchday} F{idx:02d}] {a_name} ({a_id}) {a_w}W-{draws}D-{b_w}L "
            f"[{a_gf}-{b_gf}, {a_pts}-{b_pts} pts] vs {b_name} ({b_id}) "
            f"-> {result_str} (faults={a_faults}/{b_faults})"
        )

    highlight = max(all_halves, key=score_half_excitement) if all_halves else None
    summary = {
        "roundName": f"matchday_{args.matchday}",
        "matchday": args.matchday,
        "format": f"{n_matches}_matches_x_2x3min_halves_side_swap_score_limit_0",
        "fixtures": fixtures,
        "roundHighlight": highlight,
    }
    summary_path = out_dir / "round_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"\nSaved matchday summary -> {summary_path}")
    if highlight:
        print(
            f"Matchday Highlight Half: {highlight['redTeam']} "
            f"{highlight['finalScore'][0]}-{highlight['finalScore'][1]} "
            f"{highlight['blueTeam']} ({highlight['replayPath']})"
        )


def compute_fifa_standings(matchday_dirs: list[Path]) -> dict:
    teams: dict[str, dict] = {}
    all_fixtures = []

    for md_dir in sorted(matchday_dirs):
        summary_file = md_dir / "round_summary.json"
        if not summary_file.exists():
            continue
        with open(summary_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        for fix in data.get("fixtures", []):
            all_fixtures.append(fix)
            a, b = fix["teamA"], fix["teamB"]
            for t, opp in ((a, b), (b, a)):
                tid = t["id"]
                if tid not in teams:
                    teams[tid] = {
                        "id": tid,
                        "name": t["name"],
                        "bot": t["bot"],
                        "played": 0,
                        "w": 0,
                        "d": 0,
                        "l": 0,
                        "gf": 0,
                        "ga": 0,
                        "gd": 0,
                        "pts": 0,
                        "faults": 0,
                    }
                rec = teams[tid]
                rec["name"] = t["name"]
                rec["played"] += 1
                rec["gf"] += t["goals"]
                rec["ga"] += opp["goals"]
                rec["gd"] = rec["gf"] - rec["ga"]
                rec["faults"] += t["faults"]
                # Aggregate 10-match series into 1 FIFA fixture result (+3/+1/+0)
                t_w = t.get("w", t["goals"])
                o_w = opp.get("w", opp["goals"])
                if t_w > o_w:
                    rec["w"] += 1
                    rec["pts"] += 3
                elif t_w < o_w:
                    rec["l"] += 1
                else:
                    rec["d"] += 1
                    rec["pts"] += 1

    # FIFA tiebreakers:
    # 1. Points, 2. Overall GD, 3. Overall GF
    # 4. Head-to-head points among tied teams, 5. H2H GD, 6. H2H GF
    # 7. Fewer faults, 8. Team ID
    def fixture_pts(t: dict, opp: dict) -> int:
        t_w = t.get("w", t["goals"])
        o_w = opp.get("w", opp["goals"])
        if t_w > o_w:
            return 3
        if t_w < o_w:
            return 0
        return 1

    def h2h_stats(tid: str, group_ids: set[str]) -> tuple[int, int, int]:
        pts = gd = gf = 0
        for fix in all_fixtures:
            a, b = fix["teamA"], fix["teamB"]
            if a["id"] in group_ids and b["id"] in group_ids:
                if a["id"] == tid:
                    pts += fixture_pts(a, b)
                    gf += a["goals"]
                    gd += a["goals"] - b["goals"]
                elif b["id"] == tid:
                    pts += fixture_pts(b, a)
                    gf += b["goals"]
                    gd += b["goals"] - a["goals"]
        return (pts, gd, gf)

    # Group by (pts, gd, gf) first, then apply H2H within tied groups
    buckets: dict[tuple, list[str]] = {}
    for tid, rec in teams.items():
        key = (rec["pts"], rec["gd"], rec["gf"])
        buckets.setdefault(key, []).append(tid)

    ordered = []
    for key in sorted(buckets.keys(), reverse=True):
        group = buckets[key]
        if len(group) == 1:
            ordered.append(teams[group[0]])
        else:
            gset = set(group)
            group.sort(
                key=lambda tid: (
                    h2h_stats(tid, gset),
                    -teams[tid]["faults"],
                    -int(tid.split("_")[-1]) if "_" in tid and tid.split("_")[-1].isdigit() else 0,
                ),
                reverse=True,
            )
            for tid in group:
                ordered.append(teams[tid])

    for rank, rec in enumerate(ordered, start=1):
        rec["seed"] = rank

    return {
        "matchdaysCompleted": len(
            [d for d in matchday_dirs if (d / "round_summary.json").exists()]
        ),
        "standings": ordered,
    }


def cmd_standings(args) -> None:
    root = Path(args.root_dir)
    if not root.is_absolute():
        root = (REPO_ROOT / root).resolve()
    md_dirs = sorted(root.glob("matchday_*"))
    result = compute_fifa_standings(md_dirs)
    out_path = root / "standings.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)

    print(f"\n=== FIFA Group Stage Standings (after {result['matchdaysCompleted']} Matchdays) ===")
    print(f"{'Seed':>4}  {'ID':<8} {'Team':<22} {'P':>2} {'W':>2} {'D':>2} {'L':>2} {'GF':>3} {'GA':>3} {'GD':>4} {'Pts':>3} {'Flt':>3}")
    print("-" * 74)
    for r in result["standings"]:
        print(
            f"{r['seed']:>4}  {r['id']:<8} {r['name']:<22} "
            f"{r['played']:>2} {r['w']:>2} {r['d']:>2} {r['l']:>2} "
            f"{r['gf']:>3} {r['ga']:>3} {r['gd']:>+4} {r['pts']:>3} {r['faults']:>3}"
        )
    print(f"\nSaved standings -> {out_path}")


def cmd_knockout(args) -> None:
    with open(args.matchups, "r", encoding="utf-8") as f:
        matchups = json.load(f)

    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = (REPO_ROOT / out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    ties = []
    winners = []
    all_halves = []

    for idx, pair in enumerate(matchups, start=1):
        a, b = pair[0], pair[1]
        a_id, a_bot = a["id"], a["bot"]
        b_id, b_bot = b["id"], b["bot"]
        tie_dir = out_dir / f"tie_{idx:02d}_{a_id}_vs_{b_id}"

        a_gf = b_gf = 0
        a_mw = b_mw = draws = 0
        a_faults = b_faults = 0
        a_name, b_name = a_id, b_id
        matches_list = []
        tie_halves = []

        # Run args.series_matches two-half matches in 2 fast batches (Half 1 batch + Half 2 batch)
        h1_dir = tie_dir / "reg_half1"
        h2_dir = tie_dir / "reg_half2"
        seed_h1 = args.base_seed + idx * 1000 + 1
        seed_h2 = args.base_seed + idx * 1000 + 51

        h1_stats = run_half_batch(
            a_bot, b_bot, args.series_matches, seed_h1, args.max_ticks, args.timeout_ms,
            h1_dir, tie_dir / "reg_half1_stats.json", preset=args.preset, team_size=args.team_size,
            jitter=args.jitter,
            save_replays="goals", stamina_kick=args.stamina_kick,
            stamina=args.stamina, variable_kick=args.variable_kick,
            curve_shots=args.curve_shots,
            player_stats=args.player_stats, open_stats=args.open_stats,
            soccer_rules=args.soccer_rules,
        )
        h2_stats = run_half_batch(
            b_bot, a_bot, args.series_matches, seed_h2, args.max_ticks, args.timeout_ms,
            h2_dir, tie_dir / "reg_half2_stats.json", preset=args.preset, team_size=args.team_size,
            jitter=args.jitter,
            save_replays="goals", stamina_kick=args.stamina_kick,
            stamina=args.stamina, variable_kick=args.variable_kick,
            curve_shots=args.curve_shots,
            player_stats=args.player_stats, open_stats=args.open_stats,
            soccer_rules=args.soccer_rules,
        )
        for m_idx in range(args.series_matches):
            h1_m = h1_stats["matches"][m_idx]
            h2_m = h2_stats["matches"][m_idx]
            a_name = h1_m["redTeam"]
            b_name = h1_m["blueTeam"]

            h1_rec = extract_half_record(h1_m, a_id, b_id, h1_dir)
            h2_rec = extract_half_record(h2_m, b_id, a_id, h2_dir)
            tie_halves.extend([h1_rec, h2_rec])
            all_halves.extend([h1_rec, h2_rec])

            mg_a = h1_m["finalScore"][0] + h2_m["finalScore"][1]
            mg_b = h1_m["finalScore"][1] + h2_m["finalScore"][0]
            a_gf += mg_a
            b_gf += mg_b
            a_faults += h1_m["redFaults"] + h2_m["blueFaults"]
            b_faults += h1_m["blueFaults"] + h2_m["redFaults"]
            if mg_a > mg_b:
                a_mw += 1
            elif mg_b > mg_a:
                b_mw += 1
            else:
                draws += 1

            matches_list.append({
                "match": m_idx + 1,
                "isTiebreaker": False,
                "scoreA": mg_a,
                "scoreB": mg_b,
                "halves": [h1_rec, h2_rec],
            })

        # Sudden-death 2-half tiebreakers if aggregate goals are tied
        tb_round = 0
        while a_gf == b_gf and tb_round < 10:
            tb_round += 1
            h1_dir = tie_dir / f"tb{tb_round:02d}_half1"
            h2_dir = tie_dir / f"tb{tb_round:02d}_half2"
            seed_h1 = args.base_seed + idx * 1000 + 500 + tb_round * 10 + 1
            seed_h2 = args.base_seed + idx * 1000 + 500 + tb_round * 10 + 2

            h1_stats = run_half_batch(
                a_bot, b_bot, 1, seed_h1, args.max_ticks, args.timeout_ms,
                h1_dir, tie_dir / f"tb{tb_round:02d}_half1_stats.json",
                preset=args.preset, team_size=args.team_size, jitter=args.jitter,
                stamina_kick=args.stamina_kick,
                stamina=args.stamina, variable_kick=args.variable_kick,
                curve_shots=args.curve_shots,
                player_stats=args.player_stats, open_stats=args.open_stats,
                soccer_rules=args.soccer_rules,
            )
            h2_stats = run_half_batch(
                b_bot, a_bot, 1, seed_h2, args.max_ticks, args.timeout_ms,
                h2_dir, tie_dir / f"tb{tb_round:02d}_half2_stats.json",
                preset=args.preset, team_size=args.team_size, jitter=args.jitter,
                stamina_kick=args.stamina_kick,
                stamina=args.stamina, variable_kick=args.variable_kick,
                curve_shots=args.curve_shots,
                player_stats=args.player_stats, open_stats=args.open_stats,
                soccer_rules=args.soccer_rules,
            )
            h1_m = h1_stats["matches"][0]
            h2_m = h2_stats["matches"][0]
            h1_rec = extract_half_record(h1_m, a_id, b_id, h1_dir)
            h2_rec = extract_half_record(h2_m, b_id, a_id, h2_dir)
            tie_halves.extend([h1_rec, h2_rec])
            all_halves.extend([h1_rec, h2_rec])

            mg_a = h1_m["finalScore"][0] + h2_m["finalScore"][1]
            mg_b = h1_m["finalScore"][1] + h2_m["finalScore"][0]
            a_gf += mg_a
            b_gf += mg_b
            a_faults += h1_m["redFaults"] + h2_m["blueFaults"]
            b_faults += h1_m["blueFaults"] + h2_m["redFaults"]
            if mg_a > mg_b:
                a_mw += 1
            elif mg_b > mg_a:
                b_mw += 1
            else:
                draws += 1

            matches_list.append({
                "match": args.series_matches + tb_round,
                "isTiebreaker": True,
                "scoreA": mg_a,
                "scoreB": mg_b,
                "halves": [h1_rec, h2_rec],
            })

        winner = a if a_gf >= b_gf else b
        loser = b if winner is a else a
        winners.append(winner)

        highlight = max(tie_halves, key=score_half_excitement) if tie_halves else None
        tie_summary = {
            "tie": idx,
            "teamA": {
                "id": a_id, "name": a_name, "bot": a_bot,
                "w": a_mw, "d": draws, "l": b_mw,
                "gf": a_gf, "ga": b_gf, "gd": a_gf - b_gf, "faults": a_faults,
            },
            "teamB": {
                "id": b_id, "name": b_name, "bot": b_bot,
                "w": b_mw, "d": draws, "l": a_mw,
                "gf": b_gf, "ga": a_gf, "gd": b_gf - a_gf, "faults": b_faults,
            },
            "winner": winner,
            "loser": loser,
            "tiebreakers": tb_round,
            "highlight": highlight,
            "matches": matches_list,
        }
        ties.append(tie_summary)
        print(
            f"[{args.round_name} Tie {idx:02d}] {a_name} ({a_id}) "
            f"{a_mw}W-{draws}D-{b_mw}L [Agg {a_gf}-{b_gf}] vs {b_name} ({b_id}) "
            f"-> WINNER: {winner['id']} (tb={tb_round}, faults={a_faults}/{b_faults})"
        )

    round_hl = max(all_halves, key=score_half_excitement) if all_halves else None
    summary = {
        "roundName": args.round_name,
        "format": f"{args.series_matches}_two_half_matches_plus_tb",
        "ties": ties,
        "winners": winners,
        "roundHighlight": round_hl,
    }
    summary_path = out_dir / "round_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"\nSaved knockout summary -> {summary_path}")
    if round_hl:
        print(
            f"Round Highlight Half: {round_hl['redTeam']} "
            f"{round_hl['finalScore'][0]}-{round_hl['finalScore'][1]} "
            f"{round_hl['blueTeam']} ({round_hl['replayPath']})"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Tournament v2 FIFA Group Stage & Knockout runner")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_md = sub.add_parser("matchday", help="Run one group stage matchday (N x 2x3-min halves per fixture)")
    p_md.add_argument("--matchday", type=int, required=True)
    p_md.add_argument("--matchups", required=True)
    p_md.add_argument("--out-dir", required=True)
    p_md.add_argument("--matches-per-fixture", type=int, default=10)
    p_md.add_argument("--base-seed", type=int, default=1000)
    p_md.add_argument("--max-ticks", type=int, default=10800)
    p_md.add_argument("--timeout-ms", type=int, default=16, help="Per-batch IPC timeout in ms (default: 16ms = 60 FPS real-time budget)")
    p_md.add_argument("--jitter", type=float, default=0.0)
    p_md.add_argument("--stamina-kick", action="store_true", default=False)
    p_md.add_argument("--stamina", action="store_true", default=False)
    p_md.add_argument("--variable-kick", action="store_true", default=False)
    p_md.add_argument("--curve-shots", action="store_true", default=False)
    p_md.add_argument("--player-stats", action="store_true", default=False)
    p_md.add_argument("--preset", default="huge")
    p_md.add_argument("--team-size", type=int, default=5)
    p_md.add_argument("--open-stats", action="store_true", default=False)
    p_md.add_argument("--soccer-rules", action="store_true", default=False)
    p_md.set_defaults(func=cmd_matchday)

    p_st = sub.add_parser("standings", help="Compute FIFA group stage standings from completed matchdays")
    p_st.add_argument("--root-dir", required=True)
    p_st.set_defaults(func=cmd_standings)

    p_ko = sub.add_parser("knockout", help="Run a knockout round (series of 2-half matches + sudden-death TB)")
    p_ko.add_argument("--round-name", required=True)
    p_ko.add_argument("--matchups", required=True)
    p_ko.add_argument("--out-dir", required=True)
    p_ko.add_argument("--base-seed", type=int, default=8000)
    p_ko.add_argument("--series-matches", type=int, default=10)
    p_ko.add_argument("--max-ticks", type=int, default=10800)
    p_ko.add_argument("--timeout-ms", type=int, default=16, help="Per-batch IPC timeout in ms (default: 16ms = 60 FPS real-time budget)")
    p_ko.add_argument("--jitter", type=float, default=0.0)
    p_ko.add_argument("--stamina-kick", action="store_true", default=False)
    p_ko.add_argument("--stamina", action="store_true", default=False)
    p_ko.add_argument("--variable-kick", action="store_true", default=False)
    p_ko.add_argument("--curve-shots", action="store_true", default=False)
    p_ko.add_argument("--player-stats", action="store_true", default=False)
    p_ko.add_argument("--preset", default="huge")
    p_ko.add_argument("--team-size", type=int, default=5)
    p_ko.add_argument("--open-stats", action="store_true", default=False)
    p_ko.add_argument("--soccer-rules", action="store_true", default=False)
    p_ko.set_defaults(func=cmd_knockout)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
