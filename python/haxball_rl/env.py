"""Gymnasium & batched self-play wrappers around the native `haxball_py` Rust extension."""

from __future__ import annotations

from typing import Any, Callable

import gymnasium as gym
import haxball_py
import numpy as np
from gymnasium import spaces

# 18 discrete actions: 9 movement directions (3x3) x 2 kick states (off/on)
_X_BITS = (0, haxball_py.INPUT_LEFT, haxball_py.INPUT_RIGHT)
_Y_BITS = (0, haxball_py.INPUT_UP, haxball_py.INPUT_DOWN)
ACTION_TABLE = np.array(
    [
        xb | yb | (haxball_py.INPUT_KICK if kick else 0)
        for kick in (0, 1)
        for yb in _Y_BITS
        for xb in _X_BITS
    ],
    dtype=np.uint8,
)


def discrete_to_bitmask(action_indices: np.ndarray | int) -> np.ndarray:
    """Maps discrete action IDs in `0..18` to 1-byte `PlayerInput` bitmasks."""
    return ACTION_TABLE[action_indices]


class HaxBallSingleAgentEnv(gym.Env[np.ndarray, int]):
    """Standard Gymnasium 1v1 environment (Red = RL agent, Blue = pluggable opponent)."""

    metadata = {"render_modes": []}

    def __init__(
        self,
        preset: str = "classic",
        seed: int = 1,
        kickoff_jitter: float = 8.0,
        max_ticks: int = 3600,
        score_limit: int = 3,
        frame_skip: int = 1,
        opponent_policy: Callable[[np.ndarray], int] | None = None,
    ) -> None:
        super().__init__()
        self._frame_skip = max(1, int(frame_skip))
        self._score_limit = int(score_limit)
        self._opponent_policy = opponent_policy
        self._vec = haxball_py.VecHaxBallEnv(
            num_envs=1,
            team_size=1,
            preset=preset,
            seed=seed,
            kickoff_jitter=kickoff_jitter,
            max_ticks=max_ticks,
            score_limit=score_limit,
            auto_reset=False,
            mirror_blue_actions=True,
        )
        self._last_blue_obs = np.zeros(self._vec.obs_dim, dtype=np.float32)

        self.observation_space = spaces.Box(
            low=-5.0,
            high=5.0,
            shape=(self._vec.obs_dim,),
            dtype=np.float32,
        )
        self.action_space = spaces.Discrete(len(ACTION_TABLE))

    def reset(
        self,
        *,
        seed: int | None = None,
        options: dict[str, Any] | None = None,
    ) -> tuple[np.ndarray, dict[str, Any]]:
        super().reset(seed=seed)
        obs_batch = self._vec.reset(seed=seed)
        self._last_blue_obs = obs_batch[0, 1].copy()
        return obs_batch[0, 0].copy(), {}

    def step(
        self,
        action: int,
    ) -> tuple[np.ndarray, float, bool, bool, dict[str, Any]]:
        act_idx = int(action)
        if not (0 <= act_idx < len(ACTION_TABLE)):
            raise ValueError(f"action {act_idx} out of range 0..{len(ACTION_TABLE)}")
        red_mask = int(ACTION_TABLE[act_idx])
        blue_mask = (
            int(ACTION_TABLE[int(self._opponent_policy(self._last_blue_obs))])
            if self._opponent_policy is not None
            else 0
        )
        actions = np.array([[red_mask, blue_mask]], dtype=np.uint8)
        obs_batch, rew_batch, dones, scores = self._vec.step_batch(actions, ticks=self._frame_skip)

        self._last_blue_obs = obs_batch[0, 1].copy()
        s0, s1 = int(scores[0, 0]), int(scores[0, 1])
        done = bool(dones[0])
        won_by_score = self._score_limit > 0 and (
            s0 >= self._score_limit or s1 >= self._score_limit
        )
        terminated = done and won_by_score
        truncated = done and not won_by_score
        info = {"scores": (s0, s1)}
        return obs_batch[0, 0].copy(), float(rew_batch[0, 0]), terminated, truncated, info


class HaxBallVecSelfPlayEnv:
    """High-throughput batched MARL self-play wrapper over `haxball_py.VecHaxBallEnv`."""

    def __init__(
        self,
        num_envs: int = 64,
        team_size: int = 1,
        preset: str = "classic",
        seed: int = 1,
        kickoff_jitter: float = 8.0,
        max_ticks: int = 3600,
        score_limit: int = 3,
        frame_skip: int = 1,
    ) -> None:
        self.num_envs = num_envs
        self.team_size = team_size
        self.frame_skip = max(1, int(frame_skip))
        self._vec = haxball_py.VecHaxBallEnv(
            num_envs=num_envs,
            team_size=team_size,
            preset=preset,
            seed=seed,
            kickoff_jitter=kickoff_jitter,
            max_ticks=max_ticks,
            score_limit=score_limit,
            auto_reset=True,
            mirror_blue_actions=True,
        )
        self.active_players = self._vec.active_players
        self.obs_dim = self._vec.obs_dim

    def reset(self, seed: int | None = None) -> np.ndarray:
        return self._vec.reset(seed=seed)

    def step_discrete(
        self,
        action_ids: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Steps all envs using discrete action IDs (`0..18`) of shape `(num_envs, active_players)`."""
        bitmasks = discrete_to_bitmask(action_ids)
        return self._vec.step_batch(bitmasks, ticks=self.frame_skip)

    def step_bitmasks(
        self,
        bitmasks: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Steps all envs using raw uint8 `PlayerInput` bitmasks of shape `(num_envs, active_players)`."""
        return self._vec.step_batch(bitmasks, ticks=self.frame_skip)

    def state_hashes(self) -> list[str]:
        return self._vec.state_hashes()
