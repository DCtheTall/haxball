from __future__ import annotations

import haxball_py
import numpy as np
import pytest
from gymnasium.utils.env_checker import check_env

from haxball_rl import HaxBallSingleAgentEnv, HaxBallVecSelfPlayEnv


def test_vec_env_shapes_dtypes_and_determinism() -> None:
    e1 = haxball_py.VecHaxBallEnv(num_envs=8, team_size=3, preset="big", seed=123, kickoff_jitter=8.0)
    e2 = haxball_py.VecHaxBallEnv(num_envs=8, team_size=3, preset="big", seed=123, kickoff_jitter=8.0)

    obs1 = e1.reset()
    obs2 = e2.reset()
    assert obs1.shape == (8, 6, 4 + 4 * 6)
    assert obs1.dtype == np.float32
    np.testing.assert_array_equal(obs1, obs2)

    actions = np.full((8, 6), haxball_py.INPUT_RIGHT, dtype=np.uint8)
    o1, r1, d1, s1 = e1.step_batch(actions, ticks=10)
    o2, r2, d2, s2 = e2.step_batch(actions, ticks=10)

    assert o1.shape == (8, 6, 28)
    assert r1.shape == (8, 6) and r1.dtype == np.float32
    assert d1.shape == (8,) and d1.dtype == np.bool_
    assert s1.shape == (8, 2) and s1.dtype == np.uint8

    np.testing.assert_array_equal(o1, o2)
    np.testing.assert_array_equal(r1, r2)
    np.testing.assert_array_equal(d1, d2)
    np.testing.assert_array_equal(s1, s2)
    assert e1.state_hashes() == e2.state_hashes()


def test_perspective_symmetry_and_action_mirroring() -> None:
    env = haxball_py.VecHaxBallEnv(
        num_envs=1,
        team_size=1,
        preset="classic",
        seed=1,
        kickoff_jitter=0.0,
        mirror_blue_actions=True,
    )
    obs = env.reset()
    # With zero jitter, Red and Blue see identical mirrored initial observations
    np.testing.assert_allclose(obs[0, 0], obs[0, 1], atol=1e-6)

    # Both agents press "RIGHT" in their own perspective (toward opponent goal)
    actions = np.array([[haxball_py.INPUT_RIGHT, haxball_py.INPUT_RIGHT]], dtype=np.uint8)
    obs_after, _, _, _ = env.step_batch(actions, ticks=10)
    # Both should move toward +X in their own mirrored coordinates (self_vx > 0)
    assert obs_after[0, 0, 6] > 0.0
    assert obs_after[0, 1, 6] > 0.0


def test_auto_reset_triggers_on_duration_limit() -> None:
    env = haxball_py.VecHaxBallEnv(
        num_envs=4,
        team_size=1,
        preset="classic",
        seed=7,
        kickoff_jitter=10.0,
        max_ticks=5,
        score_limit=0,
        auto_reset=True,
    )
    obs_init = env.reset()
    hashes_init = env.state_hashes()

    actions = np.zeros((4, 2), dtype=np.uint8)
    obs_after_reset, _, dones, _ = env.step_batch(actions, ticks=5)
    assert bool(np.all(dones))
    # Auto-reset must pick a distinct seed for env 0 (no collision with episode 0)
    assert env.state_hashes()[0] != hashes_init[0]
    assert not np.allclose(obs_after_reset[0], obs_init[0])

    # Next step runs cleanly on freshly reset episodes
    _, _, dones2, _ = env.step_batch(actions, ticks=1)
    assert not bool(np.any(dones2))


def test_invalid_arguments_raise_value_error() -> None:
    with pytest.raises(ValueError):
        haxball_py.VecHaxBallEnv(num_envs=0)
    with pytest.raises(ValueError):
        haxball_py.VecHaxBallEnv(num_envs=2, team_size=7)
    with pytest.raises(ValueError):
        haxball_py.VecHaxBallEnv(num_envs=2, preset="invalid")

    env = haxball_py.VecHaxBallEnv(num_envs=2, team_size=1)
    with pytest.raises(ValueError):
        env.step_batch(np.zeros((3, 2), dtype=np.uint8))
    with pytest.raises(ValueError):
        env.step_batch(np.zeros((2, 2), dtype=np.uint8), ticks=0)


def test_gymnasium_wrapper_passes_env_checker_and_vec_self_play() -> None:
    gym_env = HaxBallSingleAgentEnv(seed=11, max_ticks=60, frame_skip=2)
    check_env(gym_env, skip_render_check=True)

    # Time-limit expiry with 0-0 score must set terminated=False, truncated=True
    short_env = HaxBallSingleAgentEnv(seed=11, max_ticks=4, score_limit=3, frame_skip=2)
    short_env.reset()
    _, _, term1, trunc1, _ = short_env.step(0)
    assert not term1 and not trunc1
    _, _, term2, trunc2, _ = short_env.step(0)
    assert not term2 and trunc2

    with pytest.raises(ValueError):
        short_env.step(-1)

    vec = HaxBallVecSelfPlayEnv(num_envs=4, team_size=2, preset="big", seed=5, frame_skip=2)
    obs = vec.reset()
    assert obs.shape == (4, 4, 20)
    act_ids = np.zeros((4, 4), dtype=np.int64)
    obs2, rew, dones, scores = vec.step_discrete(act_ids)
    assert obs2.shape == (4, 4, 20)
    assert rew.shape == (4, 4)
    assert dones.shape == (4,)
    assert scores.shape == (4, 2)
