"""Throughput benchmark for `haxball_py.VecHaxBallEnv` (PyO3 + Rayon)."""

from __future__ import annotations

import time

import haxball_py
import numpy as np


def run_benchmark(num_envs: int, team_size: int, preset: str, steps: int, frame_skip: int) -> None:
    env = haxball_py.VecHaxBallEnv(
        num_envs=num_envs,
        team_size=team_size,
        preset=preset,
        seed=42,
        kickoff_jitter=8.0,
        max_ticks=3600,
        score_limit=3,
        auto_reset=True,
    )
    env.reset()
    rng = np.random.default_rng(42)
    actions = rng.integers(0, 32, size=(num_envs, team_size * 2), dtype=np.uint8)

    t0 = time.perf_counter()
    for _ in range(steps):
        env.step_batch(actions, ticks=frame_skip)
    elapsed = time.perf_counter() - t0
    total_ticks = num_envs * steps * frame_skip
    print(
        f"{team_size}v{team_size} ({preset:<7}) | envs={num_envs:<4} skip={frame_skip} | "
        f"{total_ticks:,} ticks in {elapsed:.3f}s -> {total_ticks / elapsed:,.0f} ticks/sec"
    )


def main() -> None:
    print("HaxBall PyO3 + Rayon VecEnv Throughput Benchmark")
    print("-" * 76)
    run_benchmark(num_envs=64, team_size=1, preset="classic", steps=2000, frame_skip=1)
    run_benchmark(num_envs=256, team_size=1, preset="classic", steps=1000, frame_skip=4)
    run_benchmark(num_envs=256, team_size=3, preset="big", steps=500, frame_skip=4)


if __name__ == "__main__":
    main()
