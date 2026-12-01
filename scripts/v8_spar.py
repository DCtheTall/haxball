#!/usr/bin/env python3
"""11v11 Full Outdoor Soccer sparring wrapper for Tournament v8.

Runs official v8 physics & ruleset:
  --preset soccer --team-size 11 --max-ticks 32400 --score-limit 0 --jitter 15
  --timeout-ms 16 --stamina --variable-kick --curve-shots --player-stats --soccer-rules
  (fog_of_stats = true)

Supports built-in Rust opponents (`goalie`, `chaser`, `idle`) or any local 11v11
candidate `bot.py` (for A/B self-play against your baseline/variants).
Accepts any `--halves >= 5` (splitting halves as evenly as possible between Red and Blue).
"""

from __future__ import annotations

import argparse
import json
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MAIN_REPO_ROOT = Path("/Users/dylan/antigravity/haxball")

CLI_BIN = REPO_ROOT / "target" / "release" / "haxball-cli"
if not CLI_BIN.exists():
    CLI_BIN = MAIN_REPO_ROOT / "target" / "release" / "haxball-cli"

PYTHON_BIN = REPO_ROOT / ".venv" / "bin" / "python"
if not PYTHON_BIN.exists():
    PYTHON_BIN = MAIN_REPO_ROOT / ".venv" / "bin" / "python"
if not PYTHON_BIN.exists():
    PYTHON_BIN = Path(sys.executable)

BUILTIN_BOTS = {"goalie", "chaser", "idle"}


def _resolve_opponent(opp_spec: str) -> tuple[str, str]:
    if opp_spec in BUILTIN_BOTS:
        return opp_spec, shlex.join([str(CLI_BIN), "bot-stdio", "--bot", opp_spec])
    local_p = Path(opp_spec).resolve()
    if not local_p.exists():
        print(
            f"ERROR: Opponent '{opp_spec}' not found. Use one of {sorted(BUILTIN_BOTS)} "
            f"or a local 11v11 bot.py path.",
            file=sys.stderr,
        )
        sys.exit(2)
    return local_p.name, shlex.join([str(PYTHON_BIN), str(local_p)])


def _scrub_replay(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(src.read_text(encoding="utf-8"))
    if isinstance(data.get("metadata"), dict):
        data["metadata"]["playerStatWeights"] = None
    dst.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")


def _run_batch(
    red_cmd: str,
    blue_cmd: str,
    matches: int,
    seed: int,
    max_ticks: int,
    timeout_ms: int,
    out_dir: Path,
    stats_path: Path,
    save_replays: str,
) -> dict:
    cmd = [
        str(CLI_BIN),
        "ipc-match",
        "--red-cmd", red_cmd,
        "--blue-cmd", blue_cmd,
        "--preset", "soccer",
        "--team-size", "11",
        "--matches", str(matches),
        "--batch-size", str(min(matches, 10)),
        "--seed", str(seed),
        "--max-ticks", str(max_ticks),
        "--score-limit", "0",
        "--jitter", "15",
        "--timeout-ms", str(timeout_ms),
        "--stamina",
        "--variable-kick",
        "--curve-shots",
        "--player-stats",
        "--soccer-rules",
        "--out-dir", str(out_dir),
        "--save-replays", save_replays,
        "--stats-out", str(stats_path),
    ]
    proc = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)
    if proc.returncode != 0:
        print(f"ERROR: v8_spar run failed (exit {proc.returncode}).", file=sys.stderr)
        if proc.stderr.strip():
            print(proc.stderr, file=sys.stderr)
        sys.exit(proc.returncode)
    return json.loads(stats_path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Tournament v8 11v11 outdoor soccer sparring wrapper")
    parser.add_argument("--bot", required=True, help="Path to your 11v11 candidate bot.py")
    parser.add_argument("--opp", required=True, help="Opponent (`goalie`, `chaser`, `idle`, or local 11v11 bot.py)")
    parser.add_argument("--halves", type=int, default=20, help="Total halves to simulate (min 5; default 20)")
    parser.add_argument("--seed", type=int, default=8001, help="Base seed (default 8001)")
    parser.add_argument("--max-ticks", type=int, default=32400, help="Ticks per half (default 32400 = 9 min)")
    parser.add_argument("--timeout-ms", type=int, default=16, help="IPC tick timeout in ms (default 16)")
    parser.add_argument("--save-replays", default=None, help="Optional dir to save stat-scrubbed replays")
    parser.add_argument("--json", action="store_true", help="Emit JSON summary")
    args = parser.parse_args()

    if args.halves < 5:
        print("ERROR: --halves must be >= 5 (minimum 20 per run in Pre-Season, 5 per run in adjustment windows).", file=sys.stderr)
        sys.exit(2)

    bot_path = Path(args.bot).resolve()
    if not bot_path.exists():
        print(f"ERROR: Candidate bot not found: {bot_path}", file=sys.stderr)
        sys.exit(2)

    opp_label, opp_cmd = _resolve_opponent(args.opp)
    bot_cmd = shlex.join([str(PYTHON_BIN), str(bot_path)])
    n_red = (args.halves + 1) // 2
    n_blue = args.halves // 2
    save_mode = "goals" if args.save_replays else "none"

    with tempfile.TemporaryDirectory(prefix="v8_spar_") as tmp:
        tmp_dir = Path(tmp)
        h1_dir = tmp_dir / "red"
        h2_dir = tmp_dir / "blue"
        h1_dir.mkdir()
        h2_dir.mkdir()

        h1 = _run_batch(bot_cmd, opp_cmd, n_red, args.seed, args.max_ticks, args.timeout_ms, h1_dir, tmp_dir / "h1.json", save_mode)
        h2 = _run_batch(opp_cmd, bot_cmd, n_blue, args.seed + 500, args.max_ticks, args.timeout_ms, h2_dir, tmp_dir / "h2.json", save_mode)

        if args.save_replays:
            dst_root = Path(args.save_replays).resolve()
            if dst_root.exists():
                shutil.rmtree(dst_root)
            dst_root.mkdir(parents=True, exist_ok=True)
            for sub_name, sub_dir in (("red", h1_dir), ("blue", h2_dir)):
                for rf in sorted(sub_dir.glob("*.replay.json")):
                    _scrub_replay(rf, dst_root / sub_name / rf.name)

    h1_list = h1["matches"]
    h2_list = h2["matches"]
    bot_name = h1_list[0]["redTeam"]
    opp_name = h1_list[0]["blueTeam"]

    w = d = l = 0
    gf = ga = 0
    my_faults = opp_faults = 0
    my_poss = opp_poss = 0
    my_kicks = opp_kicks = 0
    avg_ball_x_sum = 0.0

    for m in h1_list:
        g_me, g_opp = m["finalScore"][0], m["finalScore"][1]
        gf += g_me; ga += g_opp
        if g_me > g_opp: w += 1
        elif g_opp > g_me: l += 1
        else: d += 1
        my_faults += m["redFaults"]; opp_faults += m["blueFaults"]
        my_poss += m["redPossessionTicks"]; opp_poss += m["bluePossessionTicks"]
        my_kicks += m["redKicks"]; opp_kicks += m["blueKicks"]
        avg_ball_x_sum += m["avgBallX"]

    for m in h2_list:
        g_me, g_opp = m["finalScore"][1], m["finalScore"][0]
        gf += g_me; ga += g_opp
        if g_me > g_opp: w += 1
        elif g_opp > g_me: l += 1
        else: d += 1
        my_faults += m["blueFaults"]; opp_faults += m["redFaults"]
        my_poss += m["bluePossessionTicks"]; opp_poss += m["redPossessionTicks"]
        my_kicks += m["blueKicks"]; opp_kicks += m["redKicks"]
        avg_ball_x_sum += -m["avgBallX"]

    tot_poss = max(1, my_poss + opp_poss)
    summary = {
        "bot": bot_name,
        "opponent": opp_label,
        "opponentName": opp_name,
        "halves": args.halves,
        "halfW": w, "halfD": d, "halfL": l,
        "gf": gf, "ga": ga, "gd": gf - ga,
        "possessionPct": round(100.0 * my_poss / tot_poss, 2),
        "kicksPerHalf": round(my_kicks / args.halves, 2),
        "oppKicksPerHalf": round(opp_kicks / args.halves, 2),
        "avgBallX": round(avg_ball_x_sum / args.halves, 2),
        "faults": my_faults,
        "oppFaults": opp_faults,
    }
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(
            f"[v8_spar 11v11] {bot_name} vs {opp_label} ({opp_name}) | "
            f"{args.halves} halves ({n_red}R/{n_blue}B): {w}W-{d}D-{l}L | "
            f"Goals {gf}-{ga} ({gf - ga:+d}) | Poss {summary['possessionPct']:.1f}% | "
            f"Kicks/h {summary['kicksPerHalf']:.1f} vs {summary['oppKicksPerHalf']:.1f} | "
            f"avgBallX {summary['avgBallX']:+.1f} | Faults {my_faults}/{opp_faults}"
        )


if __name__ == "__main__":
    main()
