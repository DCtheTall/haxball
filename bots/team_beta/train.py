#!/usr/bin/env python3
"""Team Beta 5v5 HaxBall Self-Play MAPPO Trainer (`huge` stadium, 90s budget).

Trains a factored MultiDiscrete (x, y, kick) neural policy via self-play RL with:
- Centralized critic (MAPPO) + role-conditioned 50-dim geometric features
- Mixed symmetric self-play (75%) + historical opponent checkpoint pool (25%)
- Potential-based role & strike-point dense reward shaping
- Strict 90-second wall-clock training cap & 4 CPU threads
- Exports both `weights.pt` and fast pure-NumPy `weights.npz` for zero-timeout IPC
"""

from __future__ import annotations

import copy
import os
import random
import time
from pathlib import Path

import haxball_py
import numpy as np
import torch
import torch.nn as nn
from torch.distributions import Categorical

from features import FEAT_DIM, TEAM_SIZE, extract_features, factored_to_bitmask

TRAIN_BUDGET_SECS = 90.0
SAFE_STOP_SECS = 85.0
SEED = 2002

NUM_ENVS = 112
SELF_PLAY_ENVS = 84
POOL_ENVS = NUM_ENVS - SELF_PLAY_ENVS
ACTIVE_PLAYERS = TEAM_SIZE * 2  # 10
FRAME_SKIP = 4
ROLLOUT_STEPS = 48

HIDDEN_DIM = 128
CRITIC_IN_DIM = FEAT_DIM + 44  # local features + raw global perspective obs

LR_START = 1.5e-3
LR_END = 2.0e-4
GAMMA = 0.99
GAE_LAMBDA = 0.95
CLIP_EPS = 0.2
VF_COEF = 0.5
ENT_START = 0.0035
ENT_END = 0.0004
MAX_GRAD_NORM = 0.5
PPO_EPOCHS = 4
MINIBATCH_SIZE = 1024


def orthogonal_init(layer: nn.Linear, gain: float = np.sqrt(2.0)) -> nn.Linear:
    nn.init.orthogonal_(layer.weight, gain=gain)
    nn.init.constant_(layer.bias, 0.0)
    return layer


class ActorNet(nn.Module):
    """Lightweight role-conditioned MLP outputting factored (x:3, y:3, kick:2) logits."""

    def __init__(self, in_dim: int = FEAT_DIM, hidden: int = HIDDEN_DIM) -> None:
        super().__init__()
        self.norm = nn.LayerNorm(in_dim)
        self.fc1 = orthogonal_init(nn.Linear(in_dim, hidden))
        self.fc2 = orthogonal_init(nn.Linear(hidden, hidden))
        self.head = orthogonal_init(nn.Linear(hidden, 8), gain=0.01)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        h = torch.tanh(self.fc1(self.norm(x)))
        h = torch.tanh(self.fc2(h))
        logits = self.head(h)
        return logits[..., 0:3], logits[..., 3:6], logits[..., 6:8]

    @torch.no_grad()
    def act(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        lx, ly, lk = self.forward(x)
        dx, dy, dk = Categorical(logits=lx), Categorical(logits=ly), Categorical(logits=lk)
        ax, ay, ak = dx.sample(), dy.sample(), dk.sample()
        logp = dx.log_prob(ax) + dy.log_prob(ay) + dk.log_prob(ak)
        return ax, ay, ak, logp

    def evaluate(
        self,
        x: torch.Tensor,
        ax: torch.Tensor,
        ay: torch.Tensor,
        ak: torch.Tensor,
    ) -> tuple[torch.Tensor, torch.Tensor]:
        lx, ly, lk = self.forward(x)
        dx, dy, dk = Categorical(logits=lx), Categorical(logits=ly), Categorical(logits=lk)
        logp = dx.log_prob(ax) + dy.log_prob(ay) + dk.log_prob(ak)
        ent = dx.entropy() + dy.entropy() + dk.entropy()
        return logp, ent


class CriticNet(nn.Module):
    """Centralized MAPPO value network taking [agent_features(50), raw_obs(44)]."""

    def __init__(self, in_dim: int = CRITIC_IN_DIM, hidden: int = HIDDEN_DIM) -> None:
        super().__init__()
        self.norm = nn.LayerNorm(in_dim)
        self.fc1 = orthogonal_init(nn.Linear(in_dim, hidden))
        self.fc2 = orthogonal_init(nn.Linear(hidden, hidden))
        self.v_head = orthogonal_init(nn.Linear(hidden, 1), gain=1.0)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = torch.tanh(self.fc1(self.norm(x)))
        h = torch.tanh(self.fc2(h))
        return self.v_head(h).squeeze(-1)


def export_numpy_weights(actor: ActorNet, path: Path) -> None:
    """Exports ActorNet weights to `.npz` for ultra-fast NumPy-only inference in `bot.py`."""
    sd = actor.state_dict()
    np.savez(
        path,
        norm_w=sd["norm.weight"].cpu().numpy().astype(np.float32),
        norm_b=sd["norm.bias"].cpu().numpy().astype(np.float32),
        fc1_w=sd["fc1.weight"].cpu().numpy().astype(np.float32),
        fc1_b=sd["fc1.bias"].cpu().numpy().astype(np.float32),
        fc2_w=sd["fc2.weight"].cpu().numpy().astype(np.float32),
        fc2_b=sd["fc2.bias"].cpu().numpy().astype(np.float32),
        head_w=sd["head.weight"].cpu().numpy().astype(np.float32),
        head_b=sd["head.bias"].cpu().numpy().astype(np.float32),
    )


def compute_shaped_rewards(
    env_rew: np.ndarray,
    dones: np.ndarray,
    prev_aux: dict[str, np.ndarray],
    cur_aux: dict[str, np.ndarray],
    slot_grid: np.ndarray,
    kicked_mask: np.ndarray,
) -> tuple[np.ndarray, int, int]:
    """Computes dense role-aware multi-agent rewards for all `(NUM_ENVS, 10)` agents."""
    goal_scored = env_rew >= 0.5
    goal_conceded = env_rew <= -0.5
    red_goals = int(np.sum(goal_scored[:, 0]))
    blue_goals = int(np.sum(goal_conceded[:, 0]))

    reset_mask = dones[:, None] | goal_scored | goal_conceded
    valid = (~reset_mask).astype(np.float32)

    bx = cur_aux["bx"]
    by = cur_aux["by"]
    bvx = cur_aux["bvx"]
    g_dist = cur_aux["g_dist"]
    dist_b = cur_aux["dist_b"]
    dist_strike = cur_aux["dist_strike"]
    align_attack = cur_aux["align_attack"]
    dist_anc = cur_aux["dist_anc"]
    rank = cur_aux["rank_to_ball"]  # 0.0, 0.25, 0.50, 0.75, 1.0
    ntm0_dist = cur_aux["ntm0_dist"]

    # 1. Dominant team goal reward
    r = np.zeros_like(env_rew, dtype=np.float32)
    r += goal_scored.astype(np.float32) * 6.0
    r -= goal_conceded.astype(np.float32) * 6.0

    # 2. Ball progress toward opponent goal mouth (1.0, 0.0)
    delta_g = (prev_aux["g_dist"] - g_dist) * valid
    r += 2.8 * delta_g

    # 3. Forward ball velocity bonus (encourages crisp shots/passes toward opp goal)
    r += 0.012 * bvx * np.where(np.abs(by) < 0.48, 1.0, 0.35) * valid

    # 4. Role-specific pressing (top-2 outfielders) vs formation positioning
    is_gk = slot_grid == 0
    is_primary = (rank < 0.1) & ((~is_gk) | (bx <= -0.30))
    is_support = (rank >= 0.1) & (rank < 0.35) & (~is_gk)

    # Primary presser: strong potential-based sprint to strike point behind ball
    delta_strike = (prev_aux["dist_strike"] - dist_strike) * valid
    r += 1.35 * delta_strike * is_primary.astype(np.float32)
    r += 0.45 * delta_strike * is_support.astype(np.float32)

    # Touch / kick alignment & forward impulse when in kick range
    near_ball = (dist_b < 0.062).astype(np.float32)
    r += 0.025 * np.clip(align_attack, -0.5, 1.0) * near_ball
    delta_bvx = (bvx - prev_aux["bvx"]) * valid
    r += 0.32 * np.clip(delta_bvx, 0.0, 1.5) * near_ball
    r -= 0.14 * np.clip(-delta_bvx, 0.0, 1.5) * near_ball * (bx < 0.15).astype(np.float32)

    # Kick discipline: in HaxBall holding KICK slows player acceleration!
    # Penalize holding kick when far from ball; reward kicking when in range & aligned.
    r -= 0.005 * (kicked_mask & (dist_b > 0.065)).astype(np.float32)
    r += 0.020 * (kicked_mask & (dist_b <= 0.055) & (align_attack > 0.25)).astype(np.float32)

    # Goalkeeper anchor discipline when not primary presser
    gk_hold = (is_gk & (~is_primary)).astype(np.float32)
    delta_anc = (prev_aux["dist_anc"] - dist_anc) * valid
    r += (0.65 * delta_anc - 0.008 * dist_anc) * gk_hold

    # Remaining outfielders hold formation lanes
    out_hold = ((~is_gk) & (~is_primary) & (~is_support)).astype(np.float32)
    r += (0.40 * delta_anc - 0.004 * dist_anc) * out_hold

    # Mild anti-clumping penalty
    r -= 0.005 * (ntm0_dist < 0.075).astype(np.float32)

    return r, red_goals, blue_goals


def main() -> None:
    start_time = time.monotonic()
    torch.set_num_threads(4)
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)

    out_dir = Path(__file__).resolve().parent
    weights_pt = out_dir / "weights.pt"
    weights_npz = out_dir / "weights.npz"

    env = haxball_py.VecHaxBallEnv(
        num_envs=NUM_ENVS,
        team_size=TEAM_SIZE,
        preset="huge",
        seed=SEED,
        kickoff_jitter=10.0,
        max_ticks=2400,
        score_limit=3,
        auto_reset=True,
        mirror_blue_actions=True,
    )

    actor = ActorNet()
    critic = CriticNet()
    opp_actor = ActorNet()
    opp_actor.load_state_dict(actor.state_dict())
    opp_actor.eval()

    optimizer = torch.optim.Adam(
        list(actor.parameters()) + list(critic.parameters()),
        lr=LR_START,
        eps=1e-5,
    )

    # Opponent checkpoint pool for diverse self-play
    opp_pool: list[dict[str, torch.Tensor]] = [copy.deepcopy(actor.state_dict())]

    # Slot IDs: [0,1,2,3,4, 0,1,2,3,4] broadcast across NUM_ENVS
    slot_row = np.array([0, 1, 2, 3, 4, 0, 1, 2, 3, 4], dtype=np.int64)
    slot_grid = np.broadcast_to(slot_row[None, :], (NUM_ENVS, ACTIVE_PLAYERS))

    # Flat index mask for learning agents:
    # Self-play envs (0..SELF_PLAY_ENVS): all 10 agents learn
    # Pool envs (SELF_PLAY_ENVS..NUM_ENVS): Red (0..5) learns, Blue (5..10) uses opp_actor
    learn_mask = np.zeros((NUM_ENVS, ACTIVE_PLAYERS), dtype=bool)
    learn_mask[:SELF_PLAY_ENVS, :] = True
    learn_mask[SELF_PLAY_ENVS:, :TEAM_SIZE] = True
    n_learn = int(np.sum(learn_mask))  # 72*10 + 24*5 = 840

    # Pre-allocated rollout buffers for learning agents
    buf_feat = np.empty((ROLLOUT_STEPS, n_learn, FEAT_DIM), dtype=np.float32)
    buf_c_in = np.empty((ROLLOUT_STEPS, n_learn, CRITIC_IN_DIM), dtype=np.float32)
    buf_ax = np.empty((ROLLOUT_STEPS, n_learn), dtype=np.int64)
    buf_ay = np.empty((ROLLOUT_STEPS, n_learn), dtype=np.int64)
    buf_ak = np.empty((ROLLOUT_STEPS, n_learn), dtype=np.int64)
    buf_logp = np.empty((ROLLOUT_STEPS, n_learn), dtype=np.float32)
    buf_val = np.empty((ROLLOUT_STEPS, n_learn), dtype=np.float32)
    buf_rew = np.empty((ROLLOUT_STEPS, n_learn), dtype=np.float32)
    buf_done = np.empty((ROLLOUT_STEPS, n_learn), dtype=np.float32)

    raw_obs = env.reset(seed=SEED)
    cur_feats, cur_aux = extract_features(raw_obs, slot_grid, return_aux=True)

    update = 0
    total_env_ticks = 0
    total_goals = 0
    recent_goals = 0

    print(
        f"[TeamBeta] Starting 5v5 huge MAPPO self-play | envs={NUM_ENVS} "
        f"(sp={SELF_PLAY_ENVS}, pool={POOL_ENVS}) | frame_skip={FRAME_SKIP} | "
        f"budget={TRAIN_BUDGET_SECS:.0f}s | threads={torch.get_num_threads()}",
        flush=True,
    )

    while (time.monotonic() - start_time) < SAFE_STOP_SECS:
        update += 1
        elapsed = time.monotonic() - start_time
        frac = min(1.0, elapsed / SAFE_STOP_SECS)
        lr = LR_START + (LR_END - LR_START) * frac
        ent_coef = ENT_START + (ENT_END - ENT_START) * frac
        for pg in optimizer.param_groups:
            pg["lr"] = lr

        # Refresh pool opponent every 2 updates
        if update % 2 == 0 and len(opp_pool) > 0:
            # 60% latest half of pool, 40% uniform across all history
            if len(opp_pool) >= 4 and random.random() < 0.6:
                chosen = random.choice(opp_pool[len(opp_pool) // 2 :])
            else:
                chosen = random.choice(opp_pool)
            opp_actor.load_state_dict(chosen)

        # ---- Rollout collection ----
        ep_rew_sum = 0.0
        for step in range(ROLLOUT_STEPS):
            learn_feats = cur_feats[learn_mask]  # (n_learn, 50)
            learn_raw = raw_obs[learn_mask]  # (n_learn, 44)
            learn_c_in = np.concatenate([learn_feats, learn_raw], axis=-1)

            opp_feats = cur_feats[SELF_PLAY_ENVS:, TEAM_SIZE:, :].reshape(-1, FEAT_DIM)

            with torch.no_grad():
                f_t = torch.from_numpy(learn_feats)
                c_t = torch.from_numpy(learn_c_in)
                ax_t, ay_t, ak_t, logp_t = actor.act(f_t)
                val_t = critic(c_t)

                oax_t, oay_t, oak_t, _ = opp_actor.act(torch.from_numpy(opp_feats))

            ax_np = ax_t.numpy()
            ay_np = ay_t.numpy()
            ak_np = ak_t.numpy()

            buf_feat[step] = learn_feats
            buf_c_in[step] = learn_c_in
            buf_ax[step] = ax_np
            buf_ay[step] = ay_np
            buf_ak[step] = ak_np
            buf_logp[step] = logp_t.numpy()
            buf_val[step] = val_t.numpy()

            # Assemble bitmask actions for all (NUM_ENVS, 10)
            all_bits = np.empty((NUM_ENVS, ACTIVE_PLAYERS), dtype=np.uint8)
            all_bits[learn_mask] = factored_to_bitmask(ax_np, ay_np, ak_np)
            all_bits[SELF_PLAY_ENVS:, TEAM_SIZE:] = factored_to_bitmask(
                oax_t.numpy(), oay_t.numpy(), oak_t.numpy()
            ).reshape(POOL_ENVS, TEAM_SIZE)

            prev_aux = cur_aux
            raw_obs, env_rew, dones, _scores = env.step_batch(all_bits, ticks=FRAME_SKIP)
            cur_feats, cur_aux = extract_features(raw_obs, slot_grid, return_aux=True)

            kicked_mask = (all_bits & 16) != 0
            shaped_rew, rg, bg = compute_shaped_rewards(
                env_rew, dones, prev_aux, cur_aux, slot_grid, kicked_mask
            )
            total_goals += rg + bg
            recent_goals += rg + bg
            total_env_ticks += NUM_ENVS * FRAME_SKIP

            buf_rew[step] = shaped_rew[learn_mask]
            # Broadcast env-level done to learning agents
            done_grid = np.broadcast_to(dones[:, None], (NUM_ENVS, ACTIVE_PLAYERS))
            buf_done[step] = done_grid[learn_mask].astype(np.float32)
            ep_rew_sum += float(np.mean(buf_rew[step]))

        # Check time budget before PPO update
        if (time.monotonic() - start_time) >= SAFE_STOP_SECS:
            break

        # ---- Bootstrap value & GAE ----
        with torch.no_grad():
            last_c_in = np.concatenate([cur_feats[learn_mask], raw_obs[learn_mask]], axis=-1)
            next_val = critic(torch.from_numpy(last_c_in)).numpy()

        adv = np.zeros_like(buf_rew)
        last_gae = np.zeros(n_learn, dtype=np.float32)
        for t in reversed(range(ROLLOUT_STEPS)):
            non_term = 1.0 - buf_done[t]
            next_v = next_val if t == ROLLOUT_STEPS - 1 else buf_val[t + 1]
            delta = buf_rew[t] + GAMMA * next_v * non_term - buf_val[t]
            last_gae = delta + GAMMA * GAE_LAMBDA * non_term * last_gae
            adv[t] = last_gae
        ret = adv + buf_val

        # Flatten batch: (ROLLOUT_STEPS * n_learn, ...)
        b_feat = torch.from_numpy(buf_feat.reshape(-1, FEAT_DIM))
        b_c_in = torch.from_numpy(buf_c_in.reshape(-1, CRITIC_IN_DIM))
        b_ax = torch.from_numpy(buf_ax.reshape(-1))
        b_ay = torch.from_numpy(buf_ay.reshape(-1))
        b_ak = torch.from_numpy(buf_ak.reshape(-1))
        b_logp = torch.from_numpy(buf_logp.reshape(-1))
        b_adv = torch.from_numpy(adv.reshape(-1))
        b_ret = torch.from_numpy(ret.reshape(-1))

        total_samples = b_feat.shape[0]
        inds = np.arange(total_samples)

        pg_loss_acc = 0.0
        vf_loss_acc = 0.0
        ent_acc = 0.0
        n_mb = 0

        for _epoch in range(PPO_EPOCHS):
            if (time.monotonic() - start_time) >= SAFE_STOP_SECS:
                break
            np.random.shuffle(inds)
            for start in range(0, total_samples, MINIBATCH_SIZE):
                mb = inds[start : start + MINIBATCH_SIZE]
                mb_adv = b_adv[mb]
                mb_adv = (mb_adv - mb_adv.mean()) / (mb_adv.std() + 1e-8)

                new_logp, ent = actor.evaluate(b_feat[mb], b_ax[mb], b_ay[mb], b_ak[mb])
                ratio = torch.exp(new_logp - b_logp[mb])
                surr1 = ratio * mb_adv
                surr2 = torch.clamp(ratio, 1.0 - CLIP_EPS, 1.0 + CLIP_EPS) * mb_adv
                pg_loss = -torch.min(surr1, surr2).mean()

                v_pred = critic(b_c_in[mb])
                vf_loss = 0.5 * ((v_pred - b_ret[mb]) ** 2).mean()
                ent_mean = ent.mean()

                loss = pg_loss + VF_COEF * vf_loss - ent_coef * ent_mean

                optimizer.zero_grad(set_to_none=True)
                loss.backward()
                nn.utils.clip_grad_norm_(
                    list(actor.parameters()) + list(critic.parameters()),
                    MAX_GRAD_NORM,
                )
                optimizer.step()

                pg_loss_acc += float(pg_loss.item())
                vf_loss_acc += float(vf_loss.item())
                ent_acc += float(ent_mean.item())
                n_mb += 1

        # Snapshot to opponent pool every 5 updates
        if update % 5 == 0:
            opp_pool.append(copy.deepcopy(actor.state_dict()))
            if len(opp_pool) > 12:
                opp_pool.pop(1)  # keep earliest + most recent 11

        if update % 5 == 0 or update == 1:
            dt = time.monotonic() - start_time
            denom = max(1, n_mb)
            print(
                f"upd={update:3d} | t={dt:5.1f}s | ticks={total_env_ticks/1e6:5.2f}M | "
                f"goals={recent_goals:3d} (tot={total_goals}) | "
                f"rew={ep_rew_sum:+.3f} | pg={pg_loss_acc/denom:+.4f} | "
                f"vf={vf_loss_acc/denom:.4f} | ent={ent_acc/denom:.3f} | pool={len(opp_pool)}",
                flush=True,
            )
            recent_goals = 0

    # Export pure-NumPy inference weights
    export_numpy_weights(actor, weights_npz)

    elapsed = time.monotonic() - start_time
    print(
        f"[TeamBeta] Finished training in {elapsed:.2f}s (limit {TRAIN_BUDGET_SECS:.0f}s) | "
        f"updates={update} | ticks={total_env_ticks/1e6:.2f}M | total_goals={total_goals} | "
        f"saved={weights_npz.name}",
        flush=True,
    )


if __name__ == "__main__":
    main()
