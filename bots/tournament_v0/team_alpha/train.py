#!/usr/bin/env python3
"""
Team Alpha 5v5 HaxBall Self-Play PPO Trainer (huge stadium).

- Strict 90-second wall-clock budget (TRAIN_BUDGET_SECS = 90.0)
- torch.set_num_threads(4), seed = 1001
- Factored MultiDiscrete policy [3 (X), 3 (Y), 2 (Kick)] with shared MLP + LayerNorm
- Pure self-play RL with historical checkpoint pool (50% latest vs latest, 50% latest vs pool)
- Role-aware dense reward shaping (GK + 2 defenders + 2 wingers/strikers)
- Exports NumPy weights to bots/team_alpha/weights.npz for ultra-fast IPC inference
"""

from __future__ import annotations

import copy
import os
import random
import sys
import time
from collections import deque

import haxball_py
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from features import FEAT_DIM, decode_factored_actions, extract_features_with_aux

TRAIN_BUDGET_SECS = 90.0
SEED = 1001


class RunningNorm:
    """Online mean/std tracker for input normalization (saved into weights.npz)."""

    def __init__(self, dim: int, eps: float = 1e-4) -> None:
        self.mean = np.zeros(dim, dtype=np.float64)
        self.var = np.ones(dim, dtype=np.float64)
        self.count = eps

    def update(self, x: np.ndarray) -> None:
        flat = x.reshape(-1, x.shape[-1]).astype(np.float64)
        batch_mean = flat.mean(axis=0)
        batch_var = flat.var(axis=0)
        batch_count = flat.shape[0]
        delta = batch_mean - self.mean
        tot = self.count + batch_count
        new_mean = self.mean + delta * (batch_count / tot)
        m_a = self.var * self.count
        m_b = batch_var * batch_count
        m2 = m_a + m_b + (delta ** 2) * (self.count * batch_count / tot)
        self.mean = new_mean
        self.var = m2 / tot
        self.count = tot

    def normalize(self, x: np.ndarray) -> np.ndarray:
        std = np.sqrt(self.var + 1e-6)
        return np.clip((x - self.mean) / std, -8.0, 8.0).astype(np.float32)


class ActorCritic(nn.Module):
    """Compact, high-throughput MLP Actor-Critic with factored [3, 3, 2] action heads."""

    def __init__(self, in_dim: int = FEAT_DIM, hidden: int = 128) -> None:
        super().__init__()
        self.fc1 = nn.Linear(in_dim, hidden)
        self.ln1 = nn.LayerNorm(hidden)
        self.fc2 = nn.Linear(hidden, hidden)
        self.ln2 = nn.LayerNorm(hidden)
        self.actor = nn.Linear(hidden, 8)  # [3 x-logits, 3 y-logits, 2 kick-logits]
        self.critic = nn.Linear(hidden, 1)

        for layer in (self.fc1, self.fc2):
            nn.init.orthogonal_(layer.weight, gain=np.sqrt(2.0))
            nn.init.zeros_(layer.bias)
        nn.init.orthogonal_(self.actor.weight, gain=0.01)
        nn.init.zeros_(self.actor.bias)
        nn.init.orthogonal_(self.critic.weight, gain=1.0)
        nn.init.zeros_(self.critic.bias)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        h = F.silu(self.ln1(self.fc1(x)))
        h = F.silu(self.ln2(self.fc2(h)))
        return self.actor(h), self.critic(h).squeeze(-1)

    @torch.no_grad()
    def act(
        self, x: torch.Tensor, deterministic: bool = False
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        logits, val = self.forward(x)
        lx, ly, lk = logits[:, 0:3], logits[:, 3:6], logits[:, 6:8]
        if deterministic:
            ax = lx.argmax(dim=-1)
            ay = ly.argmax(dim=-1)
            ak = lk.argmax(dim=-1)
            lp = torch.zeros_like(val)
            return ax, ay, ak, lp, val

        dx = torch.distributions.Categorical(logits=lx)
        dy = torch.distributions.Categorical(logits=ly)
        dk = torch.distributions.Categorical(logits=lk)
        ax = dx.sample()
        ay = dy.sample()
        ak = dk.sample()
        lp = dx.log_prob(ax) + dy.log_prob(ay) + dk.log_prob(ak)
        return ax, ay, ak, lp, val

    def evaluate(
        self, x: torch.Tensor, ax: torch.Tensor, ay: torch.Tensor, ak: torch.Tensor
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        logits, val = self.forward(x)
        dx = torch.distributions.Categorical(logits=logits[:, 0:3])
        dy = torch.distributions.Categorical(logits=logits[:, 3:6])
        dk = torch.distributions.Categorical(logits=logits[:, 6:8])
        lp = dx.log_prob(ax) + dy.log_prob(ay) + dk.log_prob(ak)
        ent = dx.entropy() + dy.entropy() + dk.entropy()
        return lp, ent, val


def save_numpy_weights(path: str, model: ActorCritic, obs_norm: RunningNorm) -> None:
    """Exports policy weights & normalization stats as a compact .npz for fast NumPy inference."""
    sd = {k: v.detach().cpu().numpy().astype(np.float32) for k, v in model.state_dict().items()}
    sd["obs_mean"] = obs_norm.mean.astype(np.float32)
    sd["obs_inv_std"] = (1.0 / np.sqrt(obs_norm.var + 1e-6)).astype(np.float32)
    np.savez(path, **sd)


def compute_shaped_reward(
    prev_aux: dict[str, np.ndarray],
    next_aux: dict[str, np.ndarray],
    ak: np.ndarray,
    goal_diff: np.ndarray,
    dones: np.ndarray,
) -> np.ndarray:
    """
    Role-aware dense reward shaping for a 5-player team.
    prev_aux / next_aux: dicts of (B, 5) arrays
    ak: kick action taken (B, 5) in {0, 1}
    goal_diff: (B,) integer net goals scored this step (+1 scored, -1 conceded, 0 none)
    dones: (B,) bool episode done
    Returns: float32 rewards of shape (B, 5)
    """
    B = goal_diff.shape[0]
    # Mask out step-to-step potential deltas when a goal or episode reset jumped the ball
    ball_jump = np.abs(next_aux["bx"][:, 0] - prev_aux["bx"][:, 0]) > 0.35
    valid = (~dones & (goal_diff == 0) & ~ball_jump).astype(np.float32)[:, None]

    # 1. Strong goal reward (+10 / -10)
    r = (goal_diff.astype(np.float32)[:, None]) * 10.0

    # 2. Ball progress toward opponent goal + attacking pressure & velocity
    ball_prog = (next_aux["bx"] - prev_aux["bx"]) * valid
    r = r + 6.5 * ball_prog
    r = r + 0.06 * next_aux["bvx"] * valid
    # Extra reward for driving ball into opponent's penalty box (bx > 0.45, |by| < 0.5)
    in_opp_box = ((next_aux["bx"] > 0.45) & (np.abs(next_aux["by"]) < 0.55)).astype(np.float32)
    r = r + 0.04 * in_opp_box * valid

    # 3. Strike-point & ball approach: top-2 closest outfielders press/attack (plus GK in own box)
    is_gk = np.zeros((B, 5), dtype=np.float32)
    is_gk[:, 0] = 1.0
    is_outfield = 1.0 - is_gk
    # Rank outfielders by distance to ball (slots 1..4)
    out_dists = prev_aux["dist_bs"][:, 1:5]
    second_best = np.partition(out_dists, 1, axis=1)[:, 1:2]
    is_top2_out = np.zeros((B, 5), dtype=np.float32)
    is_top2_out[:, 1:5] = (out_dists <= second_best + 1e-5).astype(np.float32)

    ball_in_box = (prev_aux["bx"] < -0.35).astype(np.float32)
    chaser_mask = np.maximum(is_top2_out, is_gk * ball_in_box)

    strike_delta = (prev_aux["strike_dist"] - next_aux["strike_dist"]) * valid
    dist_delta = (prev_aux["dist_bs"] - next_aux["dist_bs"]) * valid
    r = r + (2.8 * strike_delta + 1.0 * dist_delta) * chaser_mask

    # 4. Aimed touch / shot bonus: in kick range, aligned toward opp goal, ball accelerates forward
    bvx_gain = np.maximum(0.0, next_aux["bvx"] - prev_aux["bvx"]) * valid
    good_align = np.maximum(0.0, prev_aux["align_dot"])
    r = r + 2.5 * prev_aux["in_kick"] * good_align * bvx_gain

    # Bonus for kicking when aligned & in range; penalty for kick-spam when far (slows accel)
    r = r + 0.22 * (ak * prev_aux["in_kick"] * (prev_aux["align_dot"] > 0.20).astype(np.float32))
    r = r - 0.025 * (ak * (prev_aux["dist_bs"] > 0.08).astype(np.float32))
    # Discourage kicking ball backward toward own goal
    r = r - 0.15 * (ak * prev_aux["in_kick"] * (prev_aux["align_dot"] < -0.25).astype(np.float32))

    # 5. Role positioning & spacing (anti-clumping)
    anchor_delta = (prev_aux["anchor_dist"] - next_aux["anchor_dist"]) * valid
    hold_mask = np.maximum((1.0 - is_top2_out) * is_outfield, is_gk * (1.0 - ball_in_box))
    r = r + 1.0 * anchor_delta * hold_mask
    r = r - 0.012 * next_aux["anchor_dist"] * hold_mask

    # GK discipline: discourage wandering past midfield
    gk_wander = np.maximum(0.0, next_aux["sx"] + 0.15) * is_gk
    r = r - 0.04 * gk_wander

    # Anti-clumping penalty when teammates overlap closely
    clump = np.maximum(0.0, 0.14 - next_aux["ntm_d"])
    r = r - 0.06 * clump

    return r.astype(np.float32)


def main() -> None:
    start_time = time.monotonic()
    torch.set_num_threads(4)
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)

    # Hyperparameters tuned for 90s CPU budget on huge 5v5
    num_envs = 64
    team_size = 5
    frame_skip = 4
    rollout_steps = 64
    gamma = 0.99
    gae_lambda = 0.95
    clip_eps = 0.2
    vf_coef = 0.5
    ent_coef_start = 0.004
    ent_coef_end = 0.0005
    lr_start = 2.0e-3
    lr_end = 3.0e-4
    ppo_epochs = 4
    minibatch_size = 2048
    max_grad_norm = 0.5

    env = haxball_py.VecHaxBallEnv(
        num_envs=num_envs,
        team_size=team_size,
        preset="huge",
        seed=SEED,
        kickoff_jitter=10.0,
        max_ticks=1800,
        score_limit=3,
        auto_reset=True,
        mirror_blue_actions=True,
    )

    policy = ActorCritic(in_dim=FEAT_DIM, hidden=128)
    optimizer = torch.optim.Adam(policy.parameters(), lr=lr_start, eps=1e-5)
    obs_norm = RunningNorm(FEAT_DIM)

    # Opponent checkpoint pool (stores (state_dict, obs_mean, obs_inv_std))
    opp_pool: deque[tuple[dict[str, torch.Tensor], np.ndarray, np.ndarray]] = deque(maxlen=12)
    opp_policy = ActorCritic(in_dim=FEAT_DIM, hidden=128)
    opp_policy.load_state_dict(copy.deepcopy(policy.state_dict()))
    opp_mean = np.zeros(FEAT_DIM, dtype=np.float32)
    opp_inv_std = np.ones(FEAT_DIM, dtype=np.float32)

    raw_obs = env.reset(seed=SEED)
    prev_scores = np.zeros((num_envs, 2), dtype=np.int32)

    # Split envs: first half = latest vs latest (collect both teams!), second half = latest vs pool
    half = num_envs // 2

    # Rollout buffers for active learners:
    # From first half (32 envs): Red (32*5) + Blue (32*5) = 64*5 = 320 agents
    # From second half (32 envs): Red (32*5) = 160 agents
    # Total learning agents per step = 480 (96 teams of 5)!
    n_learn = (half * 2 + (num_envs - half)) * team_size  # 480

    buf_obs = np.zeros((rollout_steps, n_learn, FEAT_DIM), dtype=np.float32)
    buf_ax = np.zeros((rollout_steps, n_learn), dtype=np.int64)
    buf_ay = np.zeros((rollout_steps, n_learn), dtype=np.int64)
    buf_ak = np.zeros((rollout_steps, n_learn), dtype=np.int64)
    buf_lp = np.zeros((rollout_steps, n_learn), dtype=np.float32)
    buf_val = np.zeros((rollout_steps, n_learn), dtype=np.float32)
    buf_rew = np.zeros((rollout_steps, n_learn), dtype=np.float32)
    buf_done = np.zeros((rollout_steps, n_learn), dtype=np.float32)

    update_idx = 0
    total_sim_ticks = 0
    total_goals_red = 0
    total_goals_blue = 0
    pool_wins = 0
    pool_losses = 0

    out_dir = os.path.dirname(os.path.abspath(__file__))
    weights_path = os.path.join(out_dir, "weights.npz")

    print(
        f"[TeamAlpha] Starting 5v5 huge self-play PPO | envs={num_envs} skip={frame_skip} "
        f"rollout={rollout_steps} n_learn={n_learn} budget={TRAIN_BUDGET_SECS:.1f}s",
        flush=True,
    )

    # Reserve ~1.5s margin for final save so wall-clock stays strictly < 90.0s
    while time.monotonic() - start_time < TRAIN_BUDGET_SECS - 1.5:
        progress = min(1.0, (time.monotonic() - start_time) / TRAIN_BUDGET_SECS)
        lr = lr_start + (lr_end - lr_start) * progress
        ent_coef = ent_coef_start + (ent_coef_end - ent_coef_start) * progress
        for pg in optimizer.param_groups:
            pg["lr"] = lr

        # Sample a historical opponent from pool for the second half of envs
        if len(opp_pool) > 0:
            sd, om, ois = random.choice(opp_pool)
            opp_policy.load_state_dict(sd)
            opp_mean = om
            opp_inv_std = ois
        else:
            opp_policy.load_state_dict(policy.state_dict())
            opp_mean = obs_norm.mean.astype(np.float32)
            opp_inv_std = (1.0 / np.sqrt(obs_norm.var + 1e-6)).astype(np.float32)

        # Precompute features for current obs
        red_feats, red_aux = extract_features_with_aux(raw_obs[:, 0:5, :])
        blue_feats, blue_aux = extract_features_with_aux(raw_obs[:, 5:10, :])

        for step in range(rollout_steps):
            if time.monotonic() - start_time >= TRAIN_BUDGET_SECS - 1.5:
                break

            # Update running norm only during initial warm-up so input distribution stays stationary
            if update_idx < 15 and step % 4 == 0:
                obs_norm.update(red_feats)

            # Build learning batch: Red(all 64) + Blue(first 32) -> (96, 5, 77)
            learn_raw = np.concatenate([red_feats, blue_feats[:half]], axis=0)
            learn_norm = obs_norm.normalize(learn_raw).reshape(n_learn, FEAT_DIM)

            with torch.no_grad():
                ax_t, ay_t, ak_t, lp_t, val_t = policy.act(torch.from_numpy(learn_norm))

            ax_np = ax_t.numpy()
            ay_np = ay_t.numpy()
            ak_np = ak_t.numpy()

            # Opponent batch: Blue(second 32) -> (32, 5, 77)
            opp_in = np.clip(
                (blue_feats[half:] - opp_mean) * opp_inv_std, -8.0, 8.0
            ).astype(np.float32).reshape((num_envs - half) * team_size, FEAT_DIM)
            with torch.no_grad():
                oax_t, oay_t, oak_t, _, _ = opp_policy.act(torch.from_numpy(opp_in))

            # Assemble full (num_envs, 10) bitmask array
            red_ax = ax_np[: num_envs * team_size].reshape(num_envs, team_size)
            red_ay = ay_np[: num_envs * team_size].reshape(num_envs, team_size)
            red_ak = ak_np[: num_envs * team_size].reshape(num_envs, team_size)

            blue_ax = np.concatenate(
                [
                    ax_np[num_envs * team_size :].reshape(half, team_size),
                    oax_t.numpy().reshape(num_envs - half, team_size),
                ],
                axis=0,
            )
            blue_ay = np.concatenate(
                [
                    ay_np[num_envs * team_size :].reshape(half, team_size),
                    oay_t.numpy().reshape(num_envs - half, team_size),
                ],
                axis=0,
            )
            blue_ak = np.concatenate(
                [
                    ak_np[num_envs * team_size :].reshape(half, team_size),
                    oak_t.numpy().reshape(num_envs - half, team_size),
                ],
                axis=0,
            )

            full_bits = np.concatenate(
                [
                    decode_factored_actions(red_ax, red_ay, red_ak),
                    decode_factored_actions(blue_ax, blue_ay, blue_ak),
                ],
                axis=1,
            )

            next_raw_obs, _env_rew, dones, scores = env.step_batch(full_bits, ticks=frame_skip)
            total_sim_ticks += num_envs * frame_skip

            scores_i = scores.astype(np.int32)
            # Detect goals scored during this step
            d_red = np.maximum(0, scores_i[:, 0] - prev_scores[:, 0])
            d_blue = np.maximum(0, scores_i[:, 1] - prev_scores[:, 1])
            red_goal_diff = d_red - d_blue
            total_goals_red += int(d_red.sum())
            total_goals_blue += int(d_blue.sum())

            # Track win/loss vs pool on second half when episodes finish
            if dones[half:].any():
                fin_s = scores_i[half:][dones[half:]]
                pool_wins += int((fin_s[:, 0] > fin_s[:, 1]).sum())
                pool_losses += int((fin_s[:, 1] > fin_s[:, 0]).sum())

            prev_scores = np.where(dones[:, None], 0, scores_i)

            next_red_feats, next_red_aux = extract_features_with_aux(next_raw_obs[:, 0:5, :])
            next_blue_feats, next_blue_aux = extract_features_with_aux(next_raw_obs[:, 5:10, :])

            # Shaped rewards for Red (all 64) and Blue (first 32)
            r_red = compute_shaped_reward(red_aux, next_red_aux, red_ak, red_goal_diff, dones)
            r_blue_self = compute_shaped_reward(
                {k: v[:half] for k, v in blue_aux.items()},
                {k: v[:half] for k, v in next_blue_aux.items()},
                blue_ak[:half],
                -red_goal_diff[:half],
                dones[:half],
            )
            r_learn = np.concatenate([r_red, r_blue_self], axis=0).reshape(n_learn)
            d_learn = np.concatenate(
                [
                    np.repeat(dones, team_size),
                    np.repeat(dones[:half], team_size),
                ],
                axis=0,
            ).astype(np.float32)

            buf_obs[step] = learn_norm
            buf_ax[step] = ax_np
            buf_ay[step] = ay_np
            buf_ak[step] = ak_np
            buf_lp[step] = lp_t.numpy()
            buf_val[step] = val_t.numpy()
            buf_rew[step] = r_learn
            buf_done[step] = d_learn

            raw_obs = next_raw_obs
            red_feats, red_aux = next_red_feats, next_red_aux
            blue_feats, blue_aux = next_blue_feats, next_blue_aux

        if time.monotonic() - start_time >= TRAIN_BUDGET_SECS - 1.5:
            break

        # Bootstrap last values
        last_raw = np.concatenate([red_feats, blue_feats[:half]], axis=0)
        last_norm = obs_norm.normalize(last_raw).reshape(n_learn, FEAT_DIM)
        with torch.no_grad():
            _, last_val_t = policy.forward(torch.from_numpy(last_norm))
        last_val = last_val_t.numpy()

        # GAE
        adv = np.zeros_like(buf_rew)
        last_gae = np.zeros(n_learn, dtype=np.float32)
        for t in reversed(range(rollout_steps)):
            nonterm = 1.0 - buf_done[t]
            next_v = last_val if t == rollout_steps - 1 else buf_val[t + 1]
            delta = buf_rew[t] + gamma * next_v * nonterm - buf_val[t]
            last_gae = delta + gamma * gae_lambda * nonterm * last_gae
            adv[t] = last_gae
        ret = adv + buf_val

        # Flatten batch
        N = rollout_steps * n_learn
        b_obs = torch.from_numpy(buf_obs.reshape(N, FEAT_DIM))
        b_ax = torch.from_numpy(buf_ax.reshape(N))
        b_ay = torch.from_numpy(buf_ay.reshape(N))
        b_ak = torch.from_numpy(buf_ak.reshape(N))
        b_lp = torch.from_numpy(buf_lp.reshape(N))
        b_adv = torch.from_numpy(adv.reshape(N))
        b_ret = torch.from_numpy(ret.reshape(N))
        b_adv = (b_adv - b_adv.mean()) / (b_adv.std() + 1e-8)

        # PPO update
        perm = np.arange(N)
        last_loss = 0.0
        last_ent = 0.0
        for _ in range(ppo_epochs):
            np.random.shuffle(perm)
            for start in range(0, N, minibatch_size):
                if time.monotonic() - start_time >= TRAIN_BUDGET_SECS - 1.2:
                    break
                mb = perm[start : start + minibatch_size]
                new_lp, ent, new_v = policy.evaluate(b_obs[mb], b_ax[mb], b_ay[mb], b_ak[mb])
                ratio = torch.exp(new_lp - b_lp[mb])
                surr1 = ratio * b_adv[mb]
                surr2 = torch.clamp(ratio, 1.0 - clip_eps, 1.0 + clip_eps) * b_adv[mb]
                pg_loss = -torch.min(surr1, surr2).mean()
                vf_loss = F.mse_loss(new_v, b_ret[mb])
                ent_mean = ent.mean()
                loss = pg_loss + vf_coef * vf_loss - ent_coef * ent_mean

                optimizer.zero_grad(set_to_none=True)
                loss.backward()
                nn.utils.clip_grad_norm_(policy.parameters(), max_grad_norm)
                optimizer.step()
                last_loss = float(loss.item())
                last_ent = float(ent_mean.item())

        update_idx += 1

        # Snapshot to opponent pool periodically
        if update_idx % 8 == 0:
            opp_pool.append(
                (
                    copy.deepcopy(policy.state_dict()),
                    obs_norm.mean.astype(np.float32).copy(),
                    (1.0 / np.sqrt(obs_norm.var + 1e-6)).astype(np.float32).copy(),
                )
            )

        if update_idx % 10 == 0:
            elapsed = time.monotonic() - start_time
            mean_r = float(buf_rew.mean())
            print(
                f"[upd {update_idx:3d} | {elapsed:5.1f}s] ticks={total_sim_ticks/1e6:.2f}M "
                f"mean_r={mean_r:+.4f} ent={last_ent:.3f} loss={last_loss:.3f} "
                f"goals={total_goals_red}:{total_goals_blue} pool_W/L={pool_wins}/{pool_losses}",
                flush=True,
            )

    save_numpy_weights(weights_path, policy, obs_norm)
    elapsed = time.monotonic() - start_time
    print(
        f"[TeamAlpha] Done in {elapsed:.2f}s | updates={update_idx} "
        f"sim_ticks={total_sim_ticks:,} total_goals={total_goals_red}:{total_goals_blue} "
        f"pool_W/L={pool_wins}/{pool_losses} | saved {weights_path}",
        flush=True,
    )


if __name__ == "__main__":
    main()
