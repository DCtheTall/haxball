#!/usr/bin/env python3
"""Team Beta batched NDJSON IPC bot (`TeamBetaRL`).

Runs the trained neural policy (`weights.npz`) purely in vectorized NumPy for
sub-millisecond batched inference (0 timeouts at `--batch-size 10 --timeout-ms 200`).
Handles perspective mirroring for both Red (`team == 0`) and Blue (`team == 1`).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from features import (
    TEAM_SIZE,
    extract_features,
    factored_to_bitmask,
    ipc_states_to_raw_obs,
    mirror_bitmask_x,
)


class FastNumpyActor:
    """Exact NumPy forward pass matching `ActorNet` (LayerNorm -> 128 Tanh -> 128 Tanh -> 8)."""

    def __init__(self, weights_path: Path) -> None:
        data = np.load(weights_path)
        self.norm_w = data["norm_w"].astype(np.float32)
        self.norm_b = data["norm_b"].astype(np.float32)
        self.fc1_w_t = np.ascontiguousarray(data["fc1_w"].T, dtype=np.float32)
        self.fc1_b = data["fc1_b"].astype(np.float32)
        self.fc2_w_t = np.ascontiguousarray(data["fc2_w"].T, dtype=np.float32)
        self.fc2_b = data["fc2_b"].astype(np.float32)
        self.head_w_t = np.ascontiguousarray(data["head_w"].T, dtype=np.float32)
        self.head_b = data["head_b"].astype(np.float32)

    def predict_bitmasks(self, feats: np.ndarray) -> np.ndarray:
        """Runs greedy argmax on factored (x:3, y:3, kick:2) logits -> uint8 bitmasks."""
        orig_shape = feats.shape[:-1]
        x = feats.reshape(-1, feats.shape[-1])

        # LayerNorm (eps=1e-5, exact PyTorch match)
        mean = x.mean(axis=-1, keepdims=True)
        var = ((x - mean) ** 2).mean(axis=-1, keepdims=True)
        x = (x - mean) / np.sqrt(var + 1e-5) * self.norm_w + self.norm_b

        h = np.tanh(x @ self.fc1_w_t + self.fc1_b)
        h = np.tanh(h @ self.fc2_w_t + self.fc2_b)
        logits = h @ self.head_w_t + self.head_b

        ax = np.argmax(logits[:, 0:3], axis=-1)
        ay = np.argmax(logits[:, 3:6], axis=-1)
        ak = np.argmax(logits[:, 6:8], axis=-1)
        bits = factored_to_bitmask(ax, ay, ak)
        return bits.reshape(orig_shape)


def main() -> None:
    weights_path = Path(__file__).resolve().parent / "weights.npz"
    actor = FastNumpyActor(weights_path)

    team = 0
    team_size = TEAM_SIZE
    pitch_hw = 750.0
    pitch_hh = 320.0
    slot_ids = np.arange(TEAM_SIZE, dtype=np.int64)[None, :]

    write = sys.stdout.write
    flush = sys.stdout.flush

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
            slot_ids = np.arange(team_size, dtype=np.int64)[None, :]
            write(json.dumps({"type": "ready", "teamName": "TeamBetaRL"}) + "\n")
            flush()
        elif mtype == "reset_matches":
            pass
        elif mtype == "step_batch":
            states = msg["states"]
            if states:
                raw_obs = ipc_states_to_raw_obs(states, team, team_size, pitch_hw, pitch_hh)
                feats = extract_features(raw_obs, slot_ids, return_aux=False)
                bits = actor.predict_bitmasks(feats)
                if team == 1:
                    bits = mirror_bitmask_x(bits)
                bits_list = bits.tolist()
                actions = [
                    {"matchId": st["matchId"], "inputs": bits_list[i]}
                    for i, st in enumerate(states)
                ]
            else:
                actions = []
            write(
                json.dumps({"type": "act_batch", "batchSeq": msg["batchSeq"], "actions": actions})
                + "\n"
            )
            flush()
        elif mtype == "shutdown":
            break


if __name__ == "__main__":
    main()
