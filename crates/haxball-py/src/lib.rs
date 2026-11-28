//! High-throughput PyO3 + Rayon multi-threaded vectorized HaxBall environment (`VecHaxBallEnv`).
//!
//! Releases the Python GIL during parallel Rayon stepping and returns flat NumPy arrays
//! with perspective-normalized per-agent observations for self-play MARL.

use haxball_core::math::splitmix64;
use haxball_core::{
    GamePhase, GameState, PlayerInput, StadiumConfig, StatWeights, Team, MAX_PLAYERS,
};
use numpy::{
    IntoPyArray, PyArray1, PyArray2, PyArray3, PyArrayMethods, PyReadonlyArray2,
    PyUntypedArrayMethods,
};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use rayon::prelude::*;

const VEL_NORM: f32 = 10.0;
const PROGRESS_REWARD_SCALE: f32 = 0.002;

/// Derives a collision-free deterministic seed for `(base_seed, env_idx, episode)`.
#[inline]
const fn episode_seed(base_seed: u64, env_idx: usize, episode: u64) -> u64 {
    splitmix64(splitmix64(base_seed ^ (env_idx as u64)) ^ episode)
}

/// Swaps `LEFT` and `RIGHT` bits so a policy trained from Red's perspective can drive Blue.
#[inline]
fn mirror_input_x(bits: u8) -> u8 {
    let left = (bits & PlayerInput::LEFT) != 0;
    let right = (bits & PlayerInput::RIGHT) != 0;
    let mut out = bits & !(PlayerInput::LEFT | PlayerInput::RIGHT);
    if left {
        out |= PlayerInput::RIGHT;
    }
    if right {
        out |= PlayerInput::LEFT;
    }
    out
}

/// Writes perspective-normalized observations for all active players in `state` into `out_env`.
/// Layout per agent:
/// - Legacy (`stamina_kick_enabled = false`, `obs_dim = 4 + 4 * active_players`):
///   `[ball_x, ball_y, ball_vx, ball_vy, self(4), teammates(4 each), opponents(4 each)]`
/// - Stamina mode (`stamina_kick_enabled = true`, `obs_dim = 4 + 5 * active_players`):
///   each player tuple is `[x, y, vx, vy, stamina]`.
fn write_env_observations(state: &GameState, out_env: &mut [f32]) {
    let active = state.active_players;
    let include_stamina = state.config.stamina_enabled;
    let include_curve = state.config.curve_shots_enabled;
    let ball_dim = if include_curve { 5 } else { 4 };
    let per_player = if include_stamina { 5 } else { 4 };
    let obs_dim = ball_dim + per_player * active;
    let inv_pw = 1.0 / state.config.pitch_half_width.max(1.0);
    let inv_ph = 1.0 / state.config.pitch_half_height.max(1.0);
    let inv_v = 1.0 / VEL_NORM;

    for agent_idx in 0..active {
        let base = agent_idx * obs_dim;
        let agent_team = state.player_team(agent_idx);
        let mirror = if agent_team == Team::Red {
            1.0_f32
        } else {
            -1.0_f32
        };

        out_env[base] = mirror * state.ball.pos.x * inv_pw;
        out_env[base + 1] = state.ball.pos.y * inv_ph;
        out_env[base + 2] = mirror * state.ball.vel.x * inv_v;
        out_env[base + 3] = state.ball.vel.y * inv_v;
        if include_curve {
            out_env[base + 4] = mirror * state.ball.omega;
        }

        let mut cursor = base + ball_dim;
        let write_player = |buf: &mut [f32], cur: &mut usize, idx: usize| {
            let p = &state.players[idx];
            buf[*cur] = mirror * p.pos.x * inv_pw;
            buf[*cur + 1] = p.pos.y * inv_ph;
            buf[*cur + 2] = mirror * p.vel.x * inv_v;
            buf[*cur + 3] = p.vel.y * inv_v;
            if include_stamina {
                buf[*cur + 4] = state.stamina[idx];
                *cur += 5;
            } else {
                *cur += 4;
            }
        };

        // 1. Self
        write_player(out_env, &mut cursor, agent_idx);
        // 2. Teammates
        for j in 0..active {
            if j != agent_idx && state.player_team(j) == agent_team {
                write_player(out_env, &mut cursor, j);
            }
        }
        // 3. Opponents
        for j in 0..active {
            if state.player_team(j) != agent_team {
                write_player(out_env, &mut cursor, j);
            }
        }
    }
}

/// Multi-threaded vectorized HaxBall environment backed by `haxball-core` + `rayon`.
#[pyclass]
pub struct VecHaxBallEnv {
    envs: Vec<GameState>,
    episode_counts: Vec<u64>,
    num_envs: usize,
    team_size: usize,
    active_players: usize,
    obs_dim: usize,
    config: StadiumConfig,
    base_seed: u64,
    auto_reset: bool,
    mirror_blue_actions: bool,
}

#[pymethods]
impl VecHaxBallEnv {
    #[new]
    #[pyo3(signature = (
        num_envs,
        team_size = 1,
        preset = "classic",
        seed = 1,
        kickoff_jitter = 8.0,
        max_ticks = 3600,
        score_limit = 3,
        auto_reset = true,
        mirror_blue_actions = true,
        stamina_kick_enabled = false,
        stamina_enabled = false,
        variable_kick_enabled = false,
        curve_shots_enabled = false,
        player_stats_enabled = false
    ))]
    #[allow(clippy::too_many_arguments)]
    fn new(
        num_envs: usize,
        team_size: usize,
        preset: &str,
        seed: u64,
        kickoff_jitter: f32,
        max_ticks: u32,
        score_limit: u8,
        auto_reset: bool,
        mirror_blue_actions: bool,
        stamina_kick_enabled: bool,
        stamina_enabled: bool,
        variable_kick_enabled: bool,
        curve_shots_enabled: bool,
        player_stats_enabled: bool,
    ) -> PyResult<Self> {
        if num_envs == 0 {
            return Err(PyValueError::new_err("num_envs must be >= 1"));
        }
        if !(1..=MAX_PLAYERS / 2).contains(&team_size) {
            return Err(PyValueError::new_err(format!(
                "team_size must be in 1..={} (got {team_size})",
                MAX_PLAYERS / 2
            )));
        }
        let normalized_preset = match preset.to_ascii_lowercase().as_str() {
            "classic" => "classic",
            "big" => "big",
            "huge" => "huge",
            other => {
                return Err(PyValueError::new_err(format!(
                    "unknown preset '{other}' (available: classic, big, huge)"
                )));
            }
        };
        if !kickoff_jitter.is_finite() || !(0.0..=40.0).contains(&kickoff_jitter) {
            return Err(PyValueError::new_err(
                "kickoff_jitter must be finite in 0.0..=40.0",
            ));
        }

        let mut config = StadiumConfig::from_preset(normalized_preset);
        config.match_duration_ticks = max_ticks;
        config.score_limit = score_limit;
        config.kickoff_jitter = kickoff_jitter;
        config.stamina_kick_enabled = stamina_kick_enabled;
        config.stamina_enabled = stamina_enabled;
        config.variable_kick_enabled = variable_kick_enabled;
        config.curve_shots_enabled = curve_shots_enabled;
        config.player_stats_enabled = player_stats_enabled;
        config.sync_feature_flags();

        let active_players = team_size * 2;
        let ball_dim = if config.curve_shots_enabled { 5 } else { 4 };
        let per_player = if config.stamina_enabled { 5 } else { 4 };
        let obs_dim = ball_dim + per_player * active_players;

        let envs: Vec<GameState> = (0..num_envs)
            .map(|i| {
                let env_seed = episode_seed(seed, i, 0);
                GameState::with_config(env_seed, team_size, config)
            })
            .collect();

        Ok(Self {
            envs,
            episode_counts: vec![0; num_envs],
            num_envs,
            team_size,
            active_players,
            obs_dim,
            config,
            base_seed: seed,
            auto_reset,
            mirror_blue_actions,
        })
    }

    #[getter]
    fn num_envs(&self) -> usize {
        self.num_envs
    }

    #[getter]
    fn team_size(&self) -> usize {
        self.team_size
    }

    #[getter]
    fn active_players(&self) -> usize {
        self.active_players
    }

    #[getter]
    fn obs_dim(&self) -> usize {
        self.obs_dim
    }

    /// Resets all environments and returns observations of shape `(num_envs, active_players, obs_dim)`.
    #[pyo3(signature = (seed = None))]
    fn reset<'py>(
        &mut self,
        py: Python<'py>,
        seed: Option<u64>,
    ) -> PyResult<Bound<'py, PyArray3<f32>>> {
        if let Some(s) = seed {
            self.base_seed = s;
        }
        let base_seed = self.base_seed;
        let team_size = self.team_size;
        let config = self.config;
        let env_obs_stride = self.active_players * self.obs_dim;
        let mut obs_flat = vec![0.0_f32; self.num_envs * env_obs_stride];

        let envs = &mut self.envs;
        let ep_counts = &mut self.episode_counts;

        py.detach(|| {
            envs.par_iter_mut()
                .zip(ep_counts.par_iter_mut())
                .zip(obs_flat.par_chunks_mut(env_obs_stride))
                .enumerate()
                .for_each(|(i, ((env, ep), obs_slice))| {
                    *ep = 0;
                    let prev_weights = env.player_stat_weights;
                    let env_seed = episode_seed(base_seed, i, 0);
                    *env = GameState::with_config(env_seed, team_size, config);
                    if config.player_stats_enabled {
                        env.set_player_stat_weights(&prev_weights[..team_size * 2]);
                    }
                    write_env_observations(env, obs_slice);
                });
        });

        let arr = obs_flat.into_pyarray(py).reshape([
            self.num_envs,
            self.active_players,
            self.obs_dim,
        ])?;
        Ok(arr)
    }

    /// Steps all `num_envs` environments in parallel by `ticks` ticks (GIL released).
    ///
    /// `actions`: uint8 array of shape `(num_envs, active_players)` containing `PlayerInput` bitmasks.
    /// Returns `(obs, rewards, dones, scores)` where:
    /// - `obs`: float32 `(num_envs, active_players, obs_dim)`
    /// - `rewards`: float32 `(num_envs, active_players)`
    /// - `dones`: bool `(num_envs,)`
    /// - `scores`: uint8 `(num_envs, 2)`
    #[pyo3(signature = (actions, ticks = 1, curves = None))]
    #[allow(clippy::type_complexity)]
    fn step_batch<'py>(
        &mut self,
        py: Python<'py>,
        actions: PyReadonlyArray2<'py, u8>,
        ticks: u32,
        curves: Option<PyReadonlyArray2<'py, i8>>,
    ) -> PyResult<(
        Bound<'py, PyArray3<f32>>,
        Bound<'py, PyArray2<f32>>,
        Bound<'py, PyArray1<bool>>,
        Bound<'py, PyArray2<u8>>,
    )> {
        let shape = actions.shape();
        if shape.len() != 2 || shape[0] != self.num_envs || shape[1] != self.active_players {
            return Err(PyValueError::new_err(format!(
                "actions must have shape ({}, {}), got {:?}",
                self.num_envs, self.active_players, shape
            )));
        }
        let curves_vec: Option<Vec<i8>> = if let Some(c) = curves {
            let cshape = c.shape();
            if cshape.len() != 2 || cshape[0] != self.num_envs || cshape[1] != self.active_players {
                return Err(PyValueError::new_err(format!(
                    "curves must have shape ({}, {}), got {:?}",
                    self.num_envs, self.active_players, cshape
                )));
            }
            Some(c.as_array().iter().copied().collect())
        } else {
            None
        };
        if ticks == 0 {
            return Err(PyValueError::new_err("ticks must be >= 1"));
        }

        // Copy actions into a contiguous Vec<u8> so we can safely detach the GIL
        let actions_vec: Vec<u8> = actions.as_array().iter().copied().collect();

        let num_envs = self.num_envs;
        let team_size = self.team_size;
        let active = self.active_players;
        let env_obs_stride = active * self.obs_dim;
        let config = self.config;
        let base_seed = self.base_seed;
        let auto_reset = self.auto_reset;
        let mirror_blue = self.mirror_blue_actions;
        let inv_pw = 1.0 / config.pitch_half_width.max(1.0);

        let mut obs_flat = vec![0.0_f32; num_envs * env_obs_stride];
        let mut rewards_flat = vec![0.0_f32; num_envs * active];
        let mut dones = vec![false; num_envs];
        let mut scores_flat = vec![0_u8; num_envs * 2];

        let envs = &mut self.envs;
        let ep_counts = &mut self.episode_counts;

        py.detach(|| {
            envs.par_iter_mut()
                .zip(ep_counts.par_iter_mut())
                .zip(obs_flat.par_chunks_mut(env_obs_stride))
                .zip(rewards_flat.par_chunks_mut(active))
                .zip(dones.par_iter_mut())
                .zip(scores_flat.par_chunks_mut(2))
                .enumerate()
                .for_each(
                    |(env_idx, (((((env, ep), obs_slice), rew_slice), done_slot), score_slice))| {
                        let act_base = env_idx * active;
                        let mut parsed = [PlayerInput::default(); MAX_PLAYERS];
                        for p in 0..active {
                            let raw = actions_vec[act_base + p];
                            let bits = if mirror_blue && p >= team_size {
                                mirror_input_x(raw)
                            } else {
                                raw
                            };
                            let raw_curve = curves_vec
                                .as_ref()
                                .map(|cv| cv[act_base + p])
                                .unwrap_or(0);
                            let curve = if mirror_blue && p >= team_size {
                                raw_curve.saturating_neg()
                            } else {
                                raw_curve
                            };
                            parsed[p] = PlayerInput::with_curve(bits, curve);
                        }

                        let mut red_reward = 0.0_f32;

                        for _ in 0..ticks {
                            if env.phase == GamePhase::Finished {
                                break;
                            }
                            let prev_scores = env.scores;
                            let prev_ball_x = env.ball.pos.x;

                            env.step(&parsed[..active]);

                            if env.scores[0] > prev_scores[0] {
                                red_reward += 1.0;
                            } else if env.scores[1] > prev_scores[1] {
                                red_reward -= 1.0;
                            } else if env.phase == GamePhase::Playing {
                                let dx_norm = (env.ball.pos.x - prev_ball_x) * inv_pw;
                                red_reward += dx_norm * PROGRESS_REWARD_SCALE;
                            }
                        }

                        for (p, r_slot) in rew_slice.iter_mut().enumerate() {
                            *r_slot = if p < team_size {
                                red_reward
                            } else {
                                -red_reward
                            };
                        }

                        score_slice[0] = env.scores[0];
                        score_slice[1] = env.scores[1];

                        let is_done = env.phase == GamePhase::Finished;
                        *done_slot = is_done;

                        if is_done && auto_reset {
                            *ep = ep.wrapping_add(1);
                            let prev_weights = env.player_stat_weights;
                            let next_seed = episode_seed(base_seed, env_idx, *ep);
                            *env = GameState::with_config(next_seed, team_size, config);
                            if config.player_stats_enabled {
                                env.set_player_stat_weights(&prev_weights[..active]);
                            }
                        }

                        write_env_observations(env, obs_slice);
                    },
                );
        });

        let obs_arr = obs_flat
            .into_pyarray(py)
            .reshape([num_envs, active, self.obs_dim])?;
        let rew_arr = rewards_flat.into_pyarray(py).reshape([num_envs, active])?;
        let done_arr = dones.into_pyarray(py);
        let score_arr = scores_flat.into_pyarray(py).reshape([num_envs, 2])?;

        Ok((obs_arr, rew_arr, done_arr, score_arr))
    }

    /// Configures zero-sum stat weights `[cruise, sprint, kick, stamina, regen, (optional) finesse]` per player for one team (`0` = Red, `1` = Blue).
    fn set_team_stat_weights(&mut self, team: usize, weights: Vec<Vec<f32>>) -> PyResult<()> {
        let team_enum = match team {
            0 => Team::Red,
            1 => Team::Blue,
            _ => return Err(PyValueError::new_err("team must be 0 (Red) or 1 (Blue)")),
        };
        let mut core_weights = Vec::with_capacity(weights.len());
        for w in weights {
            if w.len() != 5 && w.len() != 6 {
                return Err(PyValueError::new_err(
                    "each player stat weight vector must have 5 or 6 floats",
                ));
            }
            core_weights.push(StatWeights {
                cruise: w[0],
                sprint: w[1],
                kick: w[2],
                stamina: w[3],
                regen: w[4],
                finesse: if w.len() == 6 { w[5] } else { 0.0 },
            });
        }
        for env in &mut self.envs {
            env.set_team_stat_weights(team_enum, &core_weights);
        }
        Ok(())
    }

    /// Returns 16-char hex state hashes for all environments (for determinism checks).
    fn state_hashes(&self) -> Vec<String> {
        self.envs
            .iter()
            .map(|e| format!("{:016x}", e.state_hash()))
            .collect()
    }
}

#[pymodule]
fn haxball_py(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<VecHaxBallEnv>()?;
    m.add("INPUT_NONE", PlayerInput::NONE)?;
    m.add("INPUT_UP", PlayerInput::UP)?;
    m.add("INPUT_DOWN", PlayerInput::DOWN)?;
    m.add("INPUT_LEFT", PlayerInput::LEFT)?;
    m.add("INPUT_RIGHT", PlayerInput::RIGHT)?;
    m.add("INPUT_KICK", PlayerInput::KICK)?;
    Ok(())
}
