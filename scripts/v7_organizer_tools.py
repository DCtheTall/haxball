#!/usr/bin/env python3
"""Organizer helper utilities for Tournament v7 (10-team all-Hydrogen FIFA championship).

Subcommands:
  - generate-schedule : Write 9-matchday Berger circle JSON schedules for 10 teams
                        (45 unique fixtures, 0 byes).
  - verify-submission : Smoke-test a team's bot.py at 16ms/60FPS, validate blind club name,
                        zero-sum 6-stat vectors, zero forbidden v3-v6 imports, and
                        roster-lock compliance vs prior round.
  - sanitize-replays  : Publish stat-scrubbed scouting copies of matchday replays & summaries.
  - build-clean-base  : Create/refresh the sanitized `v7-clean-base` git branch deleting
                        `bots/tournament_v{3,4,5,6}/**/bot.py` while preserving all
                        README.md & POSTMORTEM.md files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CLI_BIN = REPO_ROOT / "target" / "release" / "haxball-cli"
PYTHON_BIN = REPO_ROOT / ".venv" / "bin" / "python"

STAT_KEYS = ("cruise", "sprint", "kick", "stamina", "regen", "finesse")
BANNED_NAME_TOKENS = (
    "gemini",
    "hydrogen",
    "neon",
    "carbon",
    "argon",
    "claude",
    "opus",
    "sonnet",
    "anthropic",
    "google",
    "deepmind",
    "openai",
    "gpt",
)
FORBIDDEN_CODE_PATTERNS = (
    r"tournament_v[3456]",
)


def build_berger_circle(team_ids: list[str]) -> list[list[tuple[str, str]]]:
    """Build an exact round-robin Berger circle for any even number of teams."""
    n = len(team_ids)
    if n < 2 or n % 2 != 0:
        raise ValueError(f"Berger circle requires an even number of teams >= 2, got {n}")

    fixed = team_ids[0]
    ring = list(team_ids[1:])
    rounds: list[list[tuple[str, str]]] = []
    seen_pairs: set[frozenset[str]] = set()

    for r in range(n - 1):
        pairs: list[tuple[str, str]] = []
        # Alternate home/away for the fixed team
        if r % 2 == 0:
            pairs.append((fixed, ring[-1]))
        else:
            pairs.append((ring[-1], fixed))

        half = (n - 2) // 2
        for i in range(half):
            a = ring[i]
            b = ring[n - 3 - i]
            pairs.append((a, b) if (r + i) % 2 == 0 else (b, a))

        # Sanity-check round invariants
        round_teams = [t for p in pairs for t in p]
        assert len(set(round_teams)) == n, f"Duplicate/missing team in round {r + 1}"
        for a, b in pairs:
            key = frozenset((a, b))
            assert key not in seen_pairs, f"Duplicate fixture {a} vs {b}"
            seen_pairs.add(key)

        rounds.append(pairs)
        ring = [ring[-1]] + ring[:-1]

    assert len(seen_pairs) == n * (n - 1) // 2
    return rounds


def cmd_generate_schedule(args: argparse.Namespace) -> None:
    bots_dir = Path(args.bots_dir).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    team_ids = [f"team_{i:02d}" for i in range(1, args.num_teams + 1)]
    schedule = build_berger_circle(team_ids)

    for md_idx, pairs in enumerate(schedule, start=1):
        matchups = [
            [
                {"id": a_id, "bot": str(bots_dir / a_id / "bot.py")},
                {"id": b_id, "bot": str(bots_dir / b_id / "bot.py")},
            ]
            for a_id, b_id in pairs
        ]
        out_path = out_dir / f"matchday_{md_idx}.json"
        out_path.write_text(json.dumps(matchups, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {out_path} ({len(matchups)} fixtures)")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _stats_equal(a: dict, b: dict, tol: float = 1e-4) -> bool:
    for k in STAT_KEYS:
        if abs(float(a.get(k, 0.0)) - float(b.get(k, 0.0))) > tol:
            return False
    return True


def cmd_verify_submission(args: argparse.Namespace) -> None:
    bot_path = Path(args.bot).resolve()
    if not bot_path.exists():
        print(f"FAIL: Bot file not found: {bot_path}", file=sys.stderr)
        sys.exit(1)

    errors: list[str] = []
    source_text = bot_path.read_text(encoding="utf-8", errors="replace")
    for pat in FORBIDDEN_CODE_PATTERNS:
        if re.search(pat, source_text):
            errors.append(f"Bot source references forbidden prior-code pattern '{pat}'")

    with tempfile.TemporaryDirectory(prefix="v7_verify_") as tmp:
        tmp_dir = Path(tmp)
        stats_path = tmp_dir / "stats.json"
        red_cmd = shlex.join([str(PYTHON_BIN), str(bot_path)])
        blue_cmd = shlex.join([str(CLI_BIN), "bot-stdio", "--bot", "goalie"])
        cmd = [
            str(CLI_BIN),
            "ipc-match",
            "--red-cmd", red_cmd,
            "--blue-cmd", blue_cmd,
            "--preset", "huge",
            "--team-size", "5",
            "--matches", "1",
            "--batch-size", "1",
            "--seed", "9907",
            "--max-ticks", str(args.smoke_ticks),
            "--score-limit", "0",
            "--jitter", "15",
            "--timeout-ms", str(args.timeout_ms),
            "--stamina",
            "--variable-kick",
            "--curve-shots",
            "--player-stats",
            "--out-dir", str(tmp_dir),
            "--save-replays", "all",
            "--stats-out", str(stats_path),
        ]
        proc = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)
        if proc.returncode != 0:
            print(f"FAIL: ipc-match exited {proc.returncode}", file=sys.stderr)
            print(proc.stdout, file=sys.stderr)
            print(proc.stderr, file=sys.stderr)
            sys.exit(1)

        stats = json.loads(stats_path.read_text(encoding="utf-8"))
        m = stats["matches"][0]
        club_name = m["redTeam"]
        red_faults = m["redFaults"]

        replay_path = tmp_dir / "ipc_match_seed9907.replay.json"
        replay = json.loads(replay_path.read_text(encoding="utf-8"))
        all_weights = replay["metadata"].get("playerStatWeights") or []
        if len(all_weights) < 5:
            errors.append(f"Expected >=5 playerStatWeights in replay, got {len(all_weights)}")
            team_weights = []
        else:
            team_weights = all_weights[:5]

    if red_faults > 0:
        errors.append(f"Smoke test had {red_faults} IPC faults at --timeout-ms {args.timeout_ms}")

    lower_name = club_name.lower()
    for token in BANNED_NAME_TOKENS:
        if re.search(rf"(?<![a-z]){re.escape(token)}(?![a-z])", lower_name) or token in lower_name:
            errors.append(f"Club name '{club_name}' contains banned model-identifying token '{token}'")

    for idx, w in enumerate(team_weights):
        vals = [float(w.get(k, 0.0)) for k in STAT_KEYS]
        for k, v in zip(STAT_KEYS, vals):
            if v < -1.0001 or v > 1.0001:
                errors.append(f"Player {idx} stat '{k}'={v} out of [-1.0, 1.0]")
        s = sum(vals)
        if abs(s) > 1e-2:
            errors.append(f"Player {idx} 6-stat sum={s:.4f} != 0.0")

    changed_slots: list[int] = []
    if args.prev_round:
        prev_file = Path(args.snapshot_dir) / args.prev_round / f"{args.team_id}.json"
        if not prev_file.exists():
            errors.append(f"Previous round snapshot missing: {prev_file}")
        else:
            prev_data = json.loads(prev_file.read_text(encoding="utf-8"))
            prev_weights = prev_data["playerStatWeights"]
            for idx in range(min(len(team_weights), len(prev_weights))):
                if not _stats_equal(team_weights[idx], prev_weights[idx]):
                    changed_slots.append(idx)
            if len(changed_slots) > args.max_stat_changes:
                errors.append(
                    f"Roster lock violation: {len(changed_slots)} players changed "
                    f"(slots {changed_slots}); max {args.max_stat_changes} allowed in this window"
                )

    if errors:
        print(f"FAIL [{args.team_id} / {club_name}]:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        sys.exit(1)

    snap_dir = Path(args.snapshot_dir) / args.round_name
    snap_dir.mkdir(parents=True, exist_ok=True)
    snap_data = {
        "teamId": args.team_id,
        "roundName": args.round_name,
        "clubName": club_name,
        "sha256": _sha256_file(bot_path),
        "smokeFaults": red_faults,
        "changedSlots": changed_slots,
        "playerStatWeights": team_weights,
    }
    snap_path = snap_dir / f"{args.team_id}.json"
    snap_path.write_text(json.dumps(snap_data, indent=2) + "\n", encoding="utf-8")

    change_note = f"changed_slots={changed_slots}" if args.prev_round else "preseason_initial"
    print(f"PASS [{args.team_id}] club='{club_name}' faults={red_faults} {change_note} -> {snap_path}")


def _sanitize_replay_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(src.read_text(encoding="utf-8"))
    if "metadata" in data and isinstance(data["metadata"], dict):
        data["metadata"]["playerStatWeights"] = None
    dst.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")


def cmd_sanitize_replays(args: argparse.Namespace) -> None:
    src_dir = Path(args.src_dir).resolve()
    dst_dir = Path(args.dst_dir).resolve()
    if dst_dir.exists():
        shutil.rmtree(dst_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)

    replay_count = 0
    for src_replay in sorted(src_dir.rglob("*.replay.json")):
        rel = src_replay.relative_to(src_dir)
        _sanitize_replay_file(src_replay, dst_dir / rel)
        replay_count += 1

    summary_src = src_dir / "round_summary.json"
    if summary_src.exists():
        summary = json.loads(summary_src.read_text(encoding="utf-8"))

        def rewrite_half(h: dict | None) -> None:
            if not h or not h.get("replayPath"):
                return
            rp = Path(h["replayPath"])
            if not rp.is_absolute():
                rp = (REPO_ROOT / rp).resolve()
            try:
                rel = rp.relative_to(src_dir)
                new_p = dst_dir / rel
                try:
                    h["replayPath"] = str(new_p.relative_to(REPO_ROOT))
                except ValueError:
                    h["replayPath"] = str(new_p)
            except ValueError:
                h["replayPath"] = None

        for fix in summary.get("fixtures", []):
            for side in ("teamA", "teamB"):
                if side in fix and "bot" in fix[side]:
                    fix[side]["bot"] = f"redacted/{fix[side]['id']}"
            rewrite_half(fix.get("highlight"))
            for m in fix.get("matches", []):
                rewrite_half(m.get("half1"))
                rewrite_half(m.get("half2"))
        for tie in summary.get("ties", []):
            for side in ("teamA", "teamB", "winner", "loser"):
                if side in tie and "bot" in tie[side]:
                    tie[side]["bot"] = f"redacted/{tie[side]['id']}"
            rewrite_half(tie.get("highlight"))
            for m in tie.get("matches", []):
                for h in m.get("halves", []):
                    rewrite_half(h)
        rewrite_half(summary.get("roundHighlight"))
        (dst_dir / "round_summary.json").write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8"
        )

    print(f"Sanitized {replay_count} replays -> {dst_dir}")


def cmd_build_clean_base(args: argparse.Namespace) -> None:
    """Create/refresh `v7-clean-base` branch deleting `bots/tournament_v{3,4,5,6}/**/bot.py`."""
    branch = args.branch
    status = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=no"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=True,
    ).stdout.strip()
    if status:
        print("ERROR: Commit or stash tracked changes before building clean base branch.", file=sys.stderr)
        sys.exit(1)

    orig_branch = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=True,
    ).stdout.strip()

    try:
        subprocess.run(["git", "checkout", "-B", branch], cwd=REPO_ROOT, check=True)
        removed = 0
        for ver in (3, 4, 5, 6):
            v_dir = REPO_ROOT / "bots" / f"tournament_v{ver}"
            if not v_dir.exists():
                continue
            for py_file in sorted(v_dir.rglob("*.py")):
                rel = str(py_file.relative_to(REPO_ROOT))
                subprocess.run(["git", "rm", "-f", rel], cwd=REPO_ROOT, check=True)
                removed += 1
        if removed > 0:
            subprocess.run(
                ["git", "commit", "-m", f"v7-clean-base: remove {removed} v3-v6 bot .py files for strict isolation"],
                cwd=REPO_ROOT, check=True,
            )
        print(f"Prepared sanitized branch '{branch}' (removed {removed} v3-v6 .py files; docs & postmortems intact).")
    finally:
        subprocess.run(["git", "checkout", orig_branch], cwd=REPO_ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Tournament v7 organizer utilities")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_sched = sub.add_parser("generate-schedule")
    p_sched.add_argument("--bots-dir", required=True)
    p_sched.add_argument("--out-dir", required=True)
    p_sched.add_argument("--num-teams", type=int, default=10)
    p_sched.set_defaults(func=cmd_generate_schedule)

    p_ver = sub.add_parser("verify-submission")
    p_ver.add_argument("--team-id", required=True)
    p_ver.add_argument("--bot", required=True)
    p_ver.add_argument("--snapshot-dir", required=True)
    p_ver.add_argument("--round-name", required=True)
    p_ver.add_argument("--prev-round", default=None)
    p_ver.add_argument("--max-stat-changes", type=int, default=1)
    p_ver.add_argument("--smoke-ticks", type=int, default=1200)
    p_ver.add_argument("--timeout-ms", type=int, default=16)
    p_ver.set_defaults(func=cmd_verify_submission)

    p_san = sub.add_parser("sanitize-replays")
    p_san.add_argument("--src-dir", required=True)
    p_san.add_argument("--dst-dir", required=True)
    p_san.set_defaults(func=cmd_sanitize_replays)

    p_clean = sub.add_parser("build-clean-base")
    p_clean.add_argument("--branch", default="v7-clean-base")
    p_clean.set_defaults(func=cmd_build_clean_base)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
