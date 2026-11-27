"""Shared vectorized feature engineering for Team Beta 5v5 HaxBall RL.

Used identically in both `train.py` (VecHaxBallEnv) and `bot.py` (IPC) so there is
zero train/serve skew.
"""

from __future__ import annotations

import numpy as np

# Huge stadium geometry constants (matches haxball_core::StadiumConfig::huge)
PITCH_HW = 750.0
PITCH_HH = 320.0
ASPECT = PITCH_HH / PITCH_HW  # 320 / 750 = 0.4266667
VEL_NORM = 10.0

FEAT_DIM = 50
TEAM_SIZE = 5

# PlayerInput bitmasks
NONE = 0
UP = 1 << 0
DOWN = 1 << 1
LEFT = 1 << 2
RIGHT = 1 << 3
KICK = 1 << 4

_X_BITS = np.array([0, LEFT, RIGHT], dtype=np.uint8)
_Y_BITS = np.array([0, UP, DOWN], dtype=np.uint8)


def factored_to_bitmask(ax: np.ndarray, ay: np.ndarray, ak: np.ndarray) -> np.ndarray:
    """Maps factored discrete actions (x in 0..2, y in 0..2, kick in 0..1) to uint8 bitmasks."""
    return (_X_BITS[ax] | _Y_BITS[ay] | (ak.astype(np.uint8) * KICK)).astype(np.uint8)


def mirror_bitmask_x(bits: np.ndarray) -> np.ndarray:
    """Swaps LEFT and RIGHT bits so Red-perspective actions drive Blue."""
    left = (bits & LEFT) != 0
    right = (bits & RIGHT) != 0
    out = bits & np.uint8(~(LEFT | RIGHT) & 0xFF)
    out = np.where(left, out | RIGHT, out)
    out = np.where(right, out | LEFT, out)
    return out.astype(np.uint8)


def compute_role_anchors(bx: np.ndarray, by: np.ndarray, slots: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Computes dynamic formation anchor (ax, ay) in normalized pitch coords for each slot 0..4.

    Slots:
      0: Goalkeeper (GK)
      1: Sweeper / Defender (DEF)
      2: Left Wing / Midfielder (LW)
      3: Right Wing / Midfielder (RW)
      4: Center Striker (ST)
    """
    ax = np.empty_like(bx)
    ay = np.empty_like(by)

    # Slot 0: GK — protects goal line, tracks ball y within goal mouth
    m0 = slots == 0
    ax = np.where(m0, np.clip(bx * 0.12 - 0.88, -0.94, -0.78), ax)
    ay = np.where(m0, np.clip(by * 0.50, -0.32, 0.32), ay)

    # Slot 1: DEF — sits between ball and own goal
    m1 = slots == 1
    ax = np.where(m1, np.clip(bx - 0.36, -0.76, 0.15), ax)
    ay = np.where(m1, np.clip(by * 0.55, -0.55, 0.55), ay)

    # Slot 2: LW — upper/left lane support & attack
    m2 = slots == 2
    ax = np.where(m2, np.clip(bx + 0.06, -0.45, 0.72), ax)
    ay = np.where(m2, np.clip(by * 0.35 - 0.42, -0.82, 0.45), ay)

    # Slot 3: RW — lower/right lane support & attack
    m3 = slots == 3
    ax = np.where(m3, np.clip(bx + 0.06, -0.45, 0.72), ax)
    ay = np.where(m3, np.clip(by * 0.35 + 0.42, -0.45, 0.82), ay)

    # Slot 4: ST — central striker ahead/around ball
    m4 = slots == 4
    ax = np.where(m4, np.clip(bx + 0.18, -0.25, 0.82), ax)
    ay = np.where(m4, np.clip(by * 0.45, -0.50, 0.50), ay)

    return ax, ay


def extract_features(
    raw_obs: np.ndarray,
    slot_ids: np.ndarray,
    return_aux: bool = False,
) -> np.ndarray | tuple[np.ndarray, dict[str, np.ndarray]]:
    """Extracts 50-dim perspective-normalized geometric + role features.

    Args:
        raw_obs: float32 array of shape `(..., 44)` with layout
            `[ball(4), self(4), teammates(4*4), opponents(5*4)]`.
        slot_ids: int array broadcastable to `raw_obs.shape[:-1]` with values in `0..4`.
        return_aux: if True, also returns aux dict for dense reward shaping in training.

    Returns:
        feats: float32 array of shape `(..., 50)`.
    """
    orig_shape = raw_obs.shape[:-1]
    obs = raw_obs.reshape(-1, 44)
    slots = np.broadcast_to(slot_ids, orig_shape).reshape(-1)
    n = obs.shape[0]

    bx = obs[:, 0]
    by = obs[:, 1]
    bvx = obs[:, 2]
    bvy = obs[:, 3]

    px = obs[:, 4]
    py = obs[:, 5]
    pvx = obs[:, 6]
    pvy = obs[:, 7]

    # Teammates: (N, 4, 4), Opponents: (N, 5, 4)
    tms = obs[:, 8:24].reshape(n, 4, 4)
    opps = obs[:, 24:44].reshape(n, 5, 4)

    # Isotropic (pitch-width-normalized) relative vector from self to ball
    rel_bx = bx - px
    rel_by = (by - py) * ASPECT
    dist_b = np.sqrt(rel_bx * rel_bx + rel_by * rel_by + 1e-8)
    dir_bx = rel_bx / dist_b
    dir_by = rel_by / dist_b
    kick_prox = np.clip(1.0 - dist_b / 0.065, 0.0, 1.0)
    rel_bvx = bvx - pvx
    rel_bvy = bvy - pvy

    # Vector from ball to opponent goal (1.0, 0.0) in isotropic units
    g_dx = 1.0 - bx
    g_dy = -by * ASPECT
    g_dist = np.sqrt(g_dx * g_dx + g_dy * g_dy + 1e-8)
    g_dir_x = g_dx / g_dist
    g_dir_y = g_dy / g_dist

    # Alignment: +1 when self is directly behind ball facing opponent goal
    align_attack = dir_bx * g_dir_x + dir_by * g_dir_y

    # Strike point just behind ball along opp-goal line (~28px = 0.0373 of 750)
    strike_x = bx - 0.036 * g_dir_x
    strike_y_iso = by * ASPECT - 0.036 * g_dir_y
    strike_dx = strike_x - px
    strike_dy = strike_y_iso - py * ASPECT
    dist_strike = np.sqrt(strike_dx * strike_dx + strike_dy * strike_dy + 1e-8)

    # Own goal geometry (-1.0, 0.0)
    og_dx = -1.0 - px
    og_dy = -py * ASPECT
    ball_og_dist = np.sqrt((-1.0 - bx) ** 2 + (by * ASPECT) ** 2 + 1e-8)

    # Role anchors & one-hot slot IDs
    anc_x, anc_y = compute_role_anchors(bx, by, slots)
    anc_dx = anc_x - px
    anc_dy = (anc_y - py) * ASPECT
    dist_anc = np.sqrt(anc_dx * anc_dx + anc_dy * anc_dy + 1e-8)

    slot_oh = np.zeros((n, 5), dtype=np.float32)
    slot_oh[np.arange(n), slots] = 1.0

    # Teammate distances to ball -> rank & is_closest_to_ball
    tm_b_dx = bx[:, None] - tms[:, :, 0]
    tm_b_dy = (by[:, None] - tms[:, :, 1]) * ASPECT
    tm_b_dist = np.sqrt(tm_b_dx * tm_b_dx + tm_b_dy * tm_b_dy + 1e-8)
    closer_tms = np.sum(tm_b_dist < dist_b[:, None], axis=1).astype(np.float32)
    is_closest = (closer_tms == 0.0).astype(np.float32)
    rank_to_ball = closer_tms * 0.25  # 0.0 (closest) .. 1.0 (furthest)

    # Nearest & 2nd-nearest teammate relative to self
    tm_s_dx = tms[:, :, 0] - px[:, None]
    tm_s_dy = (tms[:, :, 1] - py[:, None]) * ASPECT
    tm_s_dist = np.sqrt(tm_s_dx * tm_s_dx + tm_s_dy * tm_s_dy + 1e-8)
    tm_order = np.argsort(tm_s_dist, axis=1)
    idx_n = np.arange(n)
    tm0 = tm_order[:, 0]
    tm1 = tm_order[:, 1]
    ntm0_dx = tm_s_dx[idx_n, tm0]
    ntm0_dy = tm_s_dy[idx_n, tm0]
    ntm0_dist = tm_s_dist[idx_n, tm0]
    ntm1_dx = tm_s_dx[idx_n, tm1]
    ntm1_dy = tm_s_dy[idx_n, tm1]

    # Nearest opponent relative to self
    opp_s_dx = opps[:, :, 0] - px[:, None]
    opp_s_dy = (opps[:, :, 1] - py[:, None]) * ASPECT
    opp_s_dist = np.sqrt(opp_s_dx * opp_s_dx + opp_s_dy * opp_s_dy + 1e-8)
    opp0 = np.argmin(opp_s_dist, axis=1)
    nopp_dx = opp_s_dx[idx_n, opp0]
    nopp_dy = opp_s_dy[idx_n, opp0]
    nopp_dist = opp_s_dist[idx_n, opp0]

    # Nearest opponent to ball (relative to ball)
    opp_b_dx = opps[:, :, 0] - bx[:, None]
    opp_b_dy = (opps[:, :, 1] - by[:, None]) * ASPECT
    opp_b_dist = np.sqrt(opp_b_dx * opp_b_dx + opp_b_dy * opp_b_dy + 1e-8)
    oppb0 = np.argmin(opp_b_dist, axis=1)
    oppb_dx = opp_b_dx[idx_n, oppb0]
    oppb_dy = opp_b_dy[idx_n, oppb0]
    oppb_dist = opp_b_dist[idx_n, oppb0]

    # Team & opponent centroids
    tm_cx = np.mean(tms[:, :, 0], axis=1) - px
    tm_cy = (np.mean(tms[:, :, 1], axis=1) - py) * ASPECT
    opp_cx = np.mean(opps[:, :, 0], axis=1) - bx
    opp_cy = (np.mean(opps[:, :, 1], axis=1) - by) * ASPECT

    ball_speed = np.sqrt(bvx * bvx + bvy * bvy + 1e-8)

    feats = np.empty((n, FEAT_DIM), dtype=np.float32)
    # 0..4: ball
    feats[:, 0] = bx
    feats[:, 1] = by
    feats[:, 2] = bvx
    feats[:, 3] = bvy
    # 4..8: self
    feats[:, 4] = px
    feats[:, 5] = py
    feats[:, 6] = pvx
    feats[:, 7] = pvy
    # 8..16: ball-relative-to-self (8)
    feats[:, 8] = rel_bx
    feats[:, 9] = rel_by
    feats[:, 10] = dist_b
    feats[:, 11] = dir_bx
    feats[:, 12] = dir_by
    feats[:, 13] = kick_prox
    feats[:, 14] = rel_bvx
    feats[:, 15] = rel_bvy
    # 16..25: goal & strike geometry (9)
    feats[:, 16] = g_dir_x
    feats[:, 17] = g_dir_y
    feats[:, 18] = g_dist
    feats[:, 19] = align_attack
    feats[:, 20] = strike_dx
    feats[:, 21] = strike_dy
    feats[:, 22] = og_dx
    feats[:, 23] = og_dy
    feats[:, 24] = ball_og_dist
    # 25..34: role & pressing (9)
    feats[:, 25:30] = slot_oh
    feats[:, 30] = anc_dx
    feats[:, 31] = anc_dy
    feats[:, 32] = is_closest
    feats[:, 33] = rank_to_ball
    # 34..50: teammates, opponents, centroids, ball speed (16)
    feats[:, 34] = ntm0_dx
    feats[:, 35] = ntm0_dy
    feats[:, 36] = ntm0_dist
    feats[:, 37] = ntm1_dx
    feats[:, 38] = ntm1_dy
    feats[:, 39] = nopp_dx
    feats[:, 40] = nopp_dy
    feats[:, 41] = nopp_dist
    feats[:, 42] = oppb_dx
    feats[:, 43] = oppb_dy
    feats[:, 44] = oppb_dist
    feats[:, 45] = tm_cx
    feats[:, 46] = tm_cy
    feats[:, 47] = opp_cx
    feats[:, 48] = opp_cy
    feats[:, 49] = ball_speed

    feats = feats.reshape(*orig_shape, FEAT_DIM)
    if not return_aux:
        return feats

    aux = {
        "bx": bx.reshape(orig_shape),
        "by": by.reshape(orig_shape),
        "bvx": bvx.reshape(orig_shape),
        "bvy": bvy.reshape(orig_shape),
        "g_dist": g_dist.reshape(orig_shape),
        "dist_b": dist_b.reshape(orig_shape),
        "dist_strike": dist_strike.reshape(orig_shape),
        "align_attack": align_attack.reshape(orig_shape),
        "dist_anc": dist_anc.reshape(orig_shape),
        "is_closest": is_closest.reshape(orig_shape),
        "rank_to_ball": rank_to_ball.reshape(orig_shape),
        "ntm0_dist": ntm0_dist.reshape(orig_shape),
    }
    return feats, aux


def ipc_states_to_raw_obs(
    states: list[dict],
    team: int,
    team_size: int,
    pitch_hw: float,
    pitch_hh: float,
) -> np.ndarray:
    """Converts a batch of `IpcMatchState` dicts into `(B, team_size, 44)` raw obs
    matching `haxball_py.VecHaxBallEnv`'s exact perspective-normalized layout.
    """
    b_size = len(states)
    obs = np.empty((b_size, team_size, 44), dtype=np.float32)
    mirror = 1.0 if team == 0 else -1.0
    inv_pw = 1.0 / max(1.0, pitch_hw)
    inv_ph = 1.0 / max(1.0, pitch_hh)
    inv_v = 1.0 / VEL_NORM
    my_base = 0 if team == 0 else team_size
    opp_base = team_size if team == 0 else 0

    for m, st in enumerate(states):
        ball = st["ball"]
        bx = mirror * float(ball[0]) * inv_pw
        by = float(ball[1]) * inv_ph
        bvx = mirror * float(ball[2]) * inv_v
        bvy = float(ball[3]) * inv_v

        players = st["players"]
        # Pre-normalize all 10 players once per match
        my_p = np.empty((team_size, 4), dtype=np.float32)
        for s in range(team_size):
            p = players[my_base + s]
            my_p[s, 0] = mirror * float(p["x"]) * inv_pw
            my_p[s, 1] = float(p["y"]) * inv_ph
            my_p[s, 2] = mirror * float(p["vx"]) * inv_v
            my_p[s, 3] = float(p["vy"]) * inv_v

        opp_p = np.empty((team_size, 4), dtype=np.float32)
        for s in range(team_size):
            p = players[opp_base + s]
            opp_p[s, 0] = mirror * float(p["x"]) * inv_pw
            opp_p[s, 1] = float(p["y"]) * inv_ph
            opp_p[s, 2] = mirror * float(p["vx"]) * inv_v
            opp_p[s, 3] = float(p["vy"]) * inv_v
        opp_flat = opp_p.reshape(-1)

        for s in range(team_size):
            row = obs[m, s]
            row[0] = bx
            row[1] = by
            row[2] = bvx
            row[3] = bvy
            row[4:8] = my_p[s]
            cur = 8
            for j in range(team_size):
                if j != s:
                    row[cur : cur + 4] = my_p[j]
                    cur += 4
            row[24:44] = opp_flat

    return obs
