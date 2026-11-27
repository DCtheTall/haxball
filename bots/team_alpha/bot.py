#!/usr/bin/env python3
"""
Team Alpha 5v5 HaxBall Neural Policy Bot (Batched NDJSON IPC).

Loads NumPy weights exported by bots/team_alpha/train.py and runs pure neural
network inference in vectorized NumPy for ultra-low-latency batched execution.
Handles perspective mirroring for both Red (team == 0) and Blue (team == 1).
"""

from __future__ import annotations

import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from features import (
    VEL_NORM,
    decode_factored_actions,
    extract_features,
    mirror_bitmasks_x,
)


def _silu(x: np.ndarray) -> np.ndarray:
    return x / (1.0 + np.exp(-np.clip(x, -20.0, 20.0)))


def _layer_norm(x: np.ndarray, w: np.ndarray, b: np.ndarray, eps: float = 1e-5) -> np.ndarray:
    mean = x.mean(axis=-1, keepdims=True)
    var = ((x - mean) ** 2).mean(axis=-1, keepdims=True)
    return ((x - mean) / np.sqrt(var + eps)) * w + b


class NumpyPolicy:
    """Pure-NumPy forward pass matching ActorCritic in train.py."""

    def __init__(self, weights_path: str) -> None:
        d = np.load(weights_path)
        self.obs_mean = d["obs_mean"].astype(np.float32)
        self.obs_inv_std = d["obs_inv_std"].astype(np.float32)
        self.fc1_w = d["fc1.weight"].T.astype(np.float32)
        self.fc1_b = d["fc1.bias"].astype(np.float32)
        self.ln1_w = d["ln1.weight"].astype(np.float32)
        self.ln1_b = d["ln1.bias"].astype(np.float32)
        self.fc2_w = d["fc2.weight"].T.astype(np.float32)
        self.fc2_b = d["fc2.bias"].astype(np.float32)
        self.ln2_w = d["ln2.weight"].astype(np.float32)
        self.ln2_b = d["ln2.bias"].astype(np.float32)
        self.act_w = d["actor.weight"].T.astype(np.float32)
        self.act_b = d["actor.bias"].astype(np.float32)

    def act_batch(self, raw_obs: np.ndarray, team: int) -> np.ndarray:
        """
        raw_obs: float32 (B, 5, 44) perspective-normalized observations.
        Returns uint8 bitmasks of shape (B, 5), already mirrored if team == 1.
        """
        B, T, _ = raw_obs.shape
        feats = extract_features(raw_obs)
        x = np.clip((feats - self.obs_mean) * self.obs_inv_std, -8.0, 8.0)
        x = x.reshape(B * T, -1)

        h = _silu(_layer_norm(x @ self.fc1_w + self.fc1_b, self.ln1_w, self.ln1_b))
        h = _silu(_layer_norm(h @ self.fc2_w + self.fc2_b, self.ln2_w, self.ln2_b))
        logits = h @ self.act_w + self.act_b

        ax = np.argmax(logits[:, 0:3], axis=-1)
        ay = np.argmax(logits[:, 3:6], axis=-1)
        ak = np.argmax(logits[:, 6:8], axis=-1)

        bits = decode_factored_actions(ax, ay, ak).reshape(B, T)
        if team == 1:
            bits = mirror_bitmasks_x(bits)
        return bits


def build_raw_obs_batch(
    states: list[dict],
    team: int,
    team_size: int,
    pitch_hw: float,
    pitch_hh: float,
) -> np.ndarray:
    """
    Converts a batch of IpcMatchState dicts into (B, team_size, 4 + 4*(2*team_size))
    matching haxball_py's exact perspective-normalized observation layout.
    """
    B = len(states)
    active = team_size * 2
    obs_dim = 4 + 4 * active
    out = np.zeros((B, team_size, obs_dim), dtype=np.float32)

    mirror = 1.0 if team == 0 else -1.0
    inv_pw = 1.0 / max(1.0, pitch_hw)
    inv_ph = 1.0 / max(1.0, pitch_hh)
    inv_v = 1.0 / VEL_NORM

    my_base = 0 if team == 0 else team_size
    opp_base = team_size if team == 0 else 0

    for b_idx, st in enumerate(states):
        bx, by, bvx, bvy, _br = st["ball"]
        ball_vec = (mirror * bx * inv_pw, by * inv_ph, mirror * bvx * inv_v, bvy * inv_v)

        players = st["players"]
        # Pre-normalize all active players once per match
        p_norm = [
            (
                mirror * p["x"] * inv_pw,
                p["y"] * inv_ph,
                mirror * p["vx"] * inv_v,
                p["vy"] * inv_v,
            )
            for p in players
        ]

        for slot in range(team_size):
            me = my_base + slot
            row = out[b_idx, slot]
            row[0:4] = ball_vec
            row[4:8] = p_norm[me]
            cur = 8
            # Teammates in ascending index order, excluding self
            for j in range(my_base, my_base + team_size):
                if j != me:
                    row[cur : cur + 4] = p_norm[j]
                    cur += 4
            # Opponents in ascending index order
            for j in range(opp_base, opp_base + team_size):
                row[cur : cur + 4] = p_norm[j]
                cur += 4

    return out


def main() -> None:
    weights_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "weights.npz")
    policy = NumpyPolicy(weights_path)

    team = 0
    team_size = 5
    pitch_hw = 750.0
    pitch_hh = 320.0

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
            pitch_hh = float(msg.get("pitchHalfHeight", 320.0))
            sys.stdout.write(json.dumps({"type": "ready", "teamName": "TeamAlphaRL"}) + "\n")
            sys.stdout.flush()
        elif mtype == "reset_matches":
            pass
        elif mtype == "step_batch":
            states = msg["states"]
            if states:
                raw_obs = build_raw_obs_batch(states, team, team_size, pitch_hw, pitch_hh)
                bits = policy.act_batch(raw_obs, team)
                actions = [
                    {"matchId": st["matchId"], "inputs": bits[i].tolist()}
                    for i, st in enumerate(states)
                ]
            else:
                actions = []
            sys.stdout.write(
                json.dumps({"type": "act_batch", "batchSeq": msg["batchSeq"], "actions": actions})
                + "\n"
            )
            sys.stdout.flush()
        elif mtype == "shutdown":
            break


if __name__ == "__main__":
    main()
