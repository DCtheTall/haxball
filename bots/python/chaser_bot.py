#!/usr/bin/env python3
"""
Reference external HaxBall team bot implementing the 1-process-per-team
batched NDJSON stdio protocol (`init` -> `step_batch` -> `reset_matches` -> `shutdown`).

Usage with haxball-cli:
  cargo run --release -p haxball-cli -- ipc-match \
    --red-cmd "python3 bots/python/chaser_bot.py" \
    --blue-cmd "python3 bots/python/chaser_bot.py" \
    --matches 8 --batch-size 4 --team-size 3 --preset big --jitter 8.0
"""

import json
import math
import sys

NONE = 0
UP = 1 << 0
DOWN = 1 << 1
LEFT = 1 << 2
RIGHT = 1 << 3
KICK = 1 << 4


def move_bits(dx: float, dy: float, deadzone: float = 2.5) -> int:
    bits = NONE
    if dx < -deadzone:
        bits |= LEFT
    elif dx > deadzone:
        bits |= RIGHT
    if dy < -deadzone:
        bits |= UP
    elif dy > deadzone:
        bits |= DOWN
    return bits


def act_for_match(
    state: dict,
    team: int,
    team_size: int,
    pitch_hw: float,
    goal_hh: float,
    kick_margin: float,
) -> list[int]:
    attack_dir = 1.0 if team == 0 else -1.0
    own_goal_x = -attack_dir * pitch_hw
    opp_goal_x = attack_dir * pitch_hw
    bx, by, _bvx, _bvy, br = state["ball"]
    players = state["players"]
    base = 0 if team == 0 else team_size

    out: list[int] = []
    for slot in range(team_size):
        p = players[base + slot]
        px, py, pr = p["x"], p["y"], p["radius"]
        dx_ball = bx - px
        dy_ball = by - py
        dist_sq = dx_ball * dx_ball + dy_ball * dy_ball
        kick_range = pr + br + kick_margin

        # In 2v2 / 3v3, slot 0 plays goalkeeper; remaining slots play chasers
        if team_size >= 2 and slot == 0 and abs(bx - own_goal_x) >= pitch_hw * 0.55:
            tx = own_goal_x + attack_dir * (pr + 16.0)
            clamp_y = max(10.0, goal_hh - pr * 0.6)
            ty = max(-clamp_y, min(clamp_y, by))
        else:
            target_goal_y = (28.0 if slot % 2 == 0 else -28.0) if abs(by) < 12.0 else 0.0
            gx = opp_goal_x - bx
            gy = target_goal_y - by
            g_len = max(1e-4, math.hypot(gx, gy))
            aim_nx, aim_ny = gx / g_len, gy / g_len
            strike = pr + br * 0.7
            approach_x = bx - aim_nx * strike
            approach_y = by - aim_ny * strike

            if (bx - px) * attack_dir > -2.0:
                perp = abs((px - bx) * (-aim_ny) + (py - by) * aim_nx)
                tx, ty = (bx, by) if perp < 10.0 else (approach_x, approach_y)
            else:
                y_off = -28.0 if py <= by else 28.0
                tx, ty = approach_x, by + y_off

        bits = move_bits(tx - px, ty - py)
        if dist_sq <= kick_range * kick_range and (dx_ball * attack_dir) > 0.0 and p["kickCooldown"] == 0:
            bits |= KICK
        out.append(bits)

    return out


def main() -> None:
    team = 0
    team_size = 1
    pitch_hw = 370.0
    goal_hh = 64.0
    kick_margin = 4.0

    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        msg = json.loads(raw)
        mtype = msg.get("type")

        if mtype == "init":
            team = int(msg["team"])
            team_size = int(msg["teamSize"])
            pitch_hw = float(msg["pitchHalfWidth"])
            goal_hh = float(msg["goalHalfHeight"])
            kick_margin = float(msg["kickMargin"])
            sys.stdout.write(json.dumps({"type": "ready", "teamName": "PythonChaserBot"}) + "\n")
            sys.stdout.flush()
        elif mtype == "reset_matches":
            pass
        elif mtype == "step_batch":
            actions = [
                {
                    "matchId": st["matchId"],
                    "inputs": act_for_match(st, team, team_size, pitch_hw, goal_hh, kick_margin),
                }
                for st in msg["states"]
            ]
            sys.stdout.write(
                json.dumps({"type": "act_batch", "batchSeq": msg["batchSeq"], "actions": actions})
                + "\n"
            )
            sys.stdout.flush()
        elif mtype == "shutdown":
            break


if __name__ == "__main__":
    main()
