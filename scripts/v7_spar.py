#!/usr/bin/env python3
"""Black-box sparring wrapper for Tournament v7.

Allows v7 coaches to benchmark their candidate `bot.py` against any prior
tournament bot (`v0`–`v6` aliases or `vX/team_YY`) or against another local
candidate `bot.py` (for A/B self-play) under official v7 physics & 16ms 60 FPS
IPC rules, with strict black-box isolation:

  - Runs with `fog_of_stats = true` (default; never passes `--open-stats`).
  - Runs paired side-swapped halves (half Red, half Blue).
  - Prints aggregate scores, W-D-L, goal diff, possession, kicks/half, avgBallX,
    and IPC faults only — never reveals opponent file paths or stat vectors.
  - Scrubs `metadata.playerStatWeights = null` on any saved `.replay.json`.

Usage:
  .venv/bin/python scripts/v7_spar.py --bot bots/tournament_v7/team_01/bot.py --opp v6_champ --halves 20
  .venv/bin/python scripts/v7_spar.py --bot candidate.py --opp baseline.py --halves 20 --seed 5000
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MAIN_REPO_ROOT = Path("/Users/dylan/antigravity/haxball")
BENCHMARK_ROOT = Path(
    os.environ.get(
        "HAXBALL_BENCHMARK_ROOT",
        "/Users/dylan/.gemini/antigravity/brain/e3f991ec-02ba-48da-bfef-24fb47fb3e12/scratch/v7_benchmarks",
    )
)

CLI_BIN = REPO_ROOT / "target" / "release" / "haxball-cli"
if not CLI_BIN.exists():
    CLI_BIN = MAIN_REPO_ROOT / "target" / "release" / "haxball-cli"

PYTHON_BIN = REPO_ROOT / ".venv" / "bin" / "python"
if not PYTHON_BIN.exists():
    PYTHON_BIN = MAIN_REPO_ROOT / ".venv" / "bin" / "python"
if not PYTHON_BIN.exists():
    PYTHON_BIN = Path(sys.executable)

BUILTIN_BOTS = {"goalie", "chaser"}

PRIOR_ALIASES: dict[str, str] = {
    "v6_champ": "bots/tournament_v6/team_02/bot.py",      # AtleticoVertigo
    "v6_runnerup": "bots/tournament_v6/team_06/bot.py",   # RondoVolante
    "v5_champ": "bots/tournament_v5/team_02/bot.py",      # TrivelaScatto
    "v5_runnerup": "bots/tournament_v5/team_07/bot.py",   # EnglishBilliardsFC
    "v4_champ": "bots/tournament_v4/team_08/bot.py",      # ChronosApexFC
    "v3_champ": "bots/tournament_v3/team_08/bot.py",      # RealChronosFC
    "v2_champ": "bots/tournament_v2/team_01/bot.py",      # HalfSpaceCityFC
    "v2_runnerup": "bots/tournament_v2/team_02/bot.py",   # Atletico CortoMuso
    "v1_champ": "bots/tournament_v1/team_01/bot.py",      # AtleticoCholismo
}


def _resolve_opponent(opp_spec: str) -> tuple[str, str]:
    """Resolve opponent spec to `(display_label, ipc_cmd_str)` without leaking paths."""
    if opp_spec in BUILTIN_BOTS:
        return opp_spec, shlex.join([str(CLI_BIN), "bot-stdio", "--bot", opp_spec])

    rel_target: str | None = None
    if opp_spec in PRIOR_ALIASES:
        rel_target = PRIOR_ALIASES[opp_spec]
    else:
        m = re.fullmatch(r"v([0-6])/([a-zA-Z0-9_]+)", opp_spec)
        if m:
            ver, team = m.group(1), m.group(2)
            rel_target = f"bots/tournament_v{ver}/{team}/bot.py"

    if rel_target is not None:
        for base in (REPO_ROOT, BENCHMARK_ROOT):
            candidate = base / rel_target
            if candidate.exists():
                return opp_spec, shlex.join([str(PYTHON_BIN), str(candidate)])
        print(f"ERROR: Benchmark opponent '{opp_spec}' is not available.", file=sys.stderr)
        sys.exit(2)

    # Local A/B candidate path (must exist within current workspace / path)
    local_p = Path(opp_spec).resolve()
    if not local_p.exists():
        print(
            f"ERROR: Unknown opponent '{opp_spec}'. Use one of {sorted(BUILTIN_BOTS | set(PRIOR_ALIASES))}, "
            f"'vX/team_YY', or a local .py file path.",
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


def _run_half_batch(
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
        "--preset", "huge",
        "--team-size", "5",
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
        "--out-dir", str(out_dir),
        "--save-replays", save_replays,
        "--stats-out", str(stats_path),
    ]
    proc = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)
    if proc.returncode != 0:
        print(f"ERROR: Sparring run failed (exit {proc.returncode}).", file=sys.stderr)
        if proc.stderr.strip():
            # Avoid printing opponent paths if any appeared in error text
            sanitized = proc.stderr.replace(str(BENCHMARK_ROOT), "<benchmark>")
            print(sanitized, file=sys.stderr)
        sys.exit(proc.returncode)
    return json.loads(stats_path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Tournament v7 black-box sparring wrapper")
    parser.add_argument("--bot", required=True, help="Path to your candidate bot.py")
    parser.add_argument(
        "--opp",
        required=True,
        help="Opponent alias (v6_champ, v5_champ, v5_runnerup, v4_champ, v3_champ, v2_champ, goalie, chaser, vX/team_YY) or local bot.py",
    )
    parser.add_argument("--halves", type=int, default=20, help="Total paired halves (must be even, default 20)")
    parser.add_argument("--seed", type=int, default=7001, help="Base seed (default 7001)")
    parser.add_argument("--max-ticks", type=int, default=10800, help="Ticks per half (default 10800 = 3 min)")
    parser.add_argument("--timeout-ms", type=int, default=16, help="IPC tick timeout in ms (default 16)")
    parser.add_argument("--save-replays", default=None, help="Optional dir to save stat-scrubbed replays")
    parser.add_argument("--json", action="store_true", help="Emit JSON summary to stdout")
    args = parser.parse_args()

    if args.halves < 2 or args.halves % 2 != 0:
        print("ERROR: --halves must be an even integer >= 2.", file=sys.stderr)
        sys.exit(2)

    bot_path = Path(args.bot).resolve()
    if not bot_path.exists():
        print(f"ERROR: Candidate bot not found: {bot_path}", file=sys.stderr)
        sys.exit(2)

    if not CLI_BIN.exists():
        print("ERROR: target/release/haxball-cli not found.", file=sys.stderr)
        sys.exit(2)

    opp_label, opp_cmd = _resolve_opponent(args.opp)
    bot_cmd = shlex.join([str(PYTHON_BIN), str(bot_path)])
    n_pairs = args.halves // 2
    save_mode = "goals" if args.save_replays else "none"

    with tempfile.TemporaryDirectory(prefix="v7_spar_") as tmp:
        tmp_dir = Path(tmp)
        h1_dir = tmp_dir / "half1"
        h2_dir = tmp_dir / "half2"
        h1_dir.mkdir()
        h2_dir.mkdir()

        h1 = _run_half_batch(
            bot_cmd, opp_cmd, n_pairs, args.seed, args.max_ticks, args.timeout_ms,
            h1_dir, tmp_dir / "h1_stats.json", save_mode,
        )
        h2 = _run_half_batch(
            opp_cmd, bot_cmd, n_pairs, args.seed + 500, args.max_ticks, args.timeout_ms,
            h2_dir, tmp_dir / "h2_stats.json", save_mode,
        )

        if args.save_replays:
            dst_root = Path(args.save_replays).resolve()
            if dst_root.exists():
                shutil.rmtree(dst_root)
            dst_root.mkdir(parents=True, exist_ok=True)
            for sub_name, sub_dir in (("half1_red", h1_dir), ("half2_blue", h2_dir)):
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

    for k in range(n_pairs):
        m1 = h1_list[k]
        m2 = h2_list[k]
        g_me = m1["finalScore"][0] + m2["finalScore"][1]
        g_opp = m1["finalScore"][1] + m2["finalScore"][0]
        gf += g_me
        ga += g_opp
        if g_me > g_opp:
            w += 1
        elif g_opp > g_me:
            l += 1
        else:
            d += 1

        my_faults += m1["redFaults"] + m2["blueFaults"]
        opp_faults += m1["blueFaults"] + m2["redFaults"]
        my_poss += m1["redPossessionTicks"] + m2["bluePossessionTicks"]
        opp_poss += m1["bluePossessionTicks"] + m2["redPossessionTicks"]
        my_kicks += m1["redKicks"] + m2["blueKicks"]
        opp_kicks += m1["blueKicks"] + m2["redKicks"]
        avg_ball_x_sum += (m1["avgBallX"] - m2["avgBallX"]) / 2.0

    tot_poss = max(1, my_poss + opp_poss)
    summary = {
        "bot": bot_name,
        "opponent": opp_label,
        "opponentName": opp_name,
        "halves": args.halves,
        "matches": n_pairs,
        "w": w,
        "d": d,
        "l": l,
        "gf": gf,
        "ga": ga,
        "gd": gf - ga,
        "possessionPct": round(100.0 * my_poss / tot_poss, 2),
        "kicksPerHalf": round(my_kicks / args.halves, 2),
        "oppKicksPerHalf": round(opp_kicks / args.halves, 2),
        "avgBallX": round(avg_ball_x_sum / n_pairs, 2),
        "faults": my_faults,
        "oppFaults": opp_faults,
    }

    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(
            f"[v7_spar] {bot_name} vs {opp_label} ({opp_name}) | "
            f"{n_pairs} matches ({args.halves} halves): "
            f"{w}W-{d}D-{l}L | Goals {gf}-{ga} ({gf - ga:+d}) | "
            f"Poss {summary['possessionPct']:.1f}% | "
            f"Kicks/half {summary['kicksPerHalf']:.1f} vs {summary['oppKicksPerHalf']:.1f} | "
            f"avgBallX {summary['avgBallX']:+.1f} | Faults {my_faults}/{opp_faults}"
        )


if __name__ == "__main__":
    main()
