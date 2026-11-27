"""Shared vectorized feature engineering & action decoding for Team Alpha 5v5 HaxBall RL."""

from __future__ import annotations

import numpy as np

PITCH_HW = 750.0
PITCH_HH = 320.0
ASPECT_Y = PITCH_HH / PITCH_HW
VEL_NORM = 10.0
KICK_RANGE_NORM = 29.5 / PITCH_HW  # (player_r 15 + ball_r 10 + kick_margin 4) / 750
STRIKE_OFFSET_NORM = 22.0 / PITCH_HW

FEAT_DIM = 77

# PlayerInput bitmask constants
INPUT_NONE = 0
INPUT_UP = 1 << 0
INPUT_DOWN = 1 << 1
INPUT_LEFT = 1 << 2
INPUT_RIGHT = 1 << 3
INPUT_KICK = 1 << 4

X_BITS = np.array([0, INPUT_LEFT, INPUT_RIGHT], dtype=np.uint8)
Y_BITS = np.array([0, INPUT_UP, INPUT_DOWN], dtype=np.uint8)
K_BITS = np.array([0, INPUT_KICK], dtype=np.uint8)

_SLOT_ONEHOT = np.eye(5, dtype=np.float32)


def decode_factored_actions(ax: np.ndarray, ay: np.ndarray, ak: np.ndarray) -> np.ndarray:
    """Maps factored discrete actions (ax in 0..3, ay in 0..3, ak in 0..2) to uint8 bitmasks."""
    return (X_BITS[ax] | Y_BITS[ay] | K_BITS[ak]).astype(np.uint8)


def mirror_bitmasks_x(bits: np.ndarray) -> np.ndarray:
    """Swaps LEFT and RIGHT bits for Blue team perspective."""
    left = (bits & INPUT_LEFT) != 0
    right = (bits & INPUT_RIGHT) != 0
    out = bits & np.uint8(~(INPUT_LEFT | INPUT_RIGHT) & 0xFF)
    out = np.where(left, out | np.uint8(INPUT_RIGHT), out)
    out = np.where(right, out | np.uint8(INPUT_LEFT), out)
    return out.astype(np.uint8)


def compute_role_anchors(bx: np.ndarray, by: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """
    Computes dynamic role anchor (ax, ay) in normalized pitch coords for slots 0..4.
    Inputs bx, by have shape (B, 5). Returns (ax, ay) each of shape (B, 5).
    """
    b0 = bx[:, 0:1]
    y0 = by[:, 0:1]

    # Slot 0: GK, 1: LD, 2: RD, 3: LW, 4: RW
    ax0 = np.full_like(b0, -0.88)
    ay0 = np.clip(y0 * 0.60, -0.30, 0.30)

    ax1 = np.clip(-0.45 + b0 * 0.35, -0.75, 0.25)
    ay1 = np.clip(-0.42 + y0 * 0.30, -0.80, 0.20)

    ax2 = np.clip(-0.45 + b0 * 0.35, -0.75, 0.25)
    ay2 = np.clip(0.42 + y0 * 0.30, -0.20, 0.80)

    ax3 = np.clip(0.10 + b0 * 0.45, -0.40, 0.80)
    ay3 = np.clip(-0.38 + y0 * 0.35, -0.80, 0.30)

    ax4 = np.clip(0.10 + b0 * 0.45, -0.40, 0.80)
    ay4 = np.clip(0.38 + y0 * 0.35, -0.30, 0.80)

    ax = np.concatenate([ax0, ax1, ax2, ax3, ax4], axis=1)
    ay = np.concatenate([ay0, ay1, ay2, ay3, ay4], axis=1)
    return ax, ay


def extract_features_with_aux(raw_obs: np.ndarray) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """
    Vectorized feature extraction for a batch of 5-player teams.
    raw_obs: float32 array of shape (B, 5, 44).
    Returns:
        feats: float32 array of shape (B, 5, FEAT_DIM)
        aux: dict of auxiliary arrays (B, 5) useful for reward shaping
    """
    B = raw_obs.shape[0]
    bx = raw_obs[:, :, 0]
    by = raw_obs[:, :, 1]
    bvx = raw_obs[:, :, 2]
    bvy = raw_obs[:, :, 3]

    sx = raw_obs[:, :, 4]
    sy = raw_obs[:, :, 5]
    svx = raw_obs[:, :, 6]
    svy = raw_obs[:, :, 7]

    # 1. Ball-self geometry (9)
    dx_bs = bx - sx
    dy_bs = (by - sy) * ASPECT_Y
    dist_bs = np.sqrt(dx_bs * dx_bs + dy_bs * dy_bs + 1e-8)
    ux_bs = dx_bs / dist_bs
    uy_bs = dy_bs / dist_bs
    dvx_bs = bvx - svx
    dvy_bs = bvy - svy
    in_kick = (dist_bs <= KICK_RANGE_NORM).astype(np.float32)
    kick_prox = np.exp(-dist_bs * 12.0).astype(np.float32)

    # 2. Goal & strike geometry (9)
    gx = 1.0 - bx
    gy = (0.0 - by) * ASPECT_Y
    g_dist = np.sqrt(gx * gx + gy * gy + 1e-8)
    ugx = gx / g_dist
    ugy = gy / g_dist
    align_dot = ux_bs * ugx + uy_bs * ugy

    strike_x = bx - ugx * STRIKE_OFFSET_NORM
    strike_y = by - (ugy / ASPECT_Y) * STRIKE_OFFSET_NORM
    strike_dx = strike_x - sx
    strike_dy = (strike_y - sy) * ASPECT_Y
    strike_dist = np.sqrt(strike_dx * strike_dx + strike_dy * strike_dy + 1e-8)

    own_g_ball_dist = np.sqrt((bx + 1.0) ** 2 + (by * ASPECT_Y) ** 2 + 1e-8)
    self_to_own_gx = -1.0 - sx
    self_to_own_gy = (0.0 - sy) * ASPECT_Y

    # 3. Role & team coordination (15)
    slot_oh = np.broadcast_to(_SLOT_ONEHOT[None, :, :], (B, 5, 5))
    ax, ay = compute_role_anchors(bx, by)
    anchor_dx = ax - sx
    anchor_dy = (ay - sy) * ASPECT_Y
    anchor_dist = np.sqrt(anchor_dx * anchor_dx + anchor_dy * anchor_dy + 1e-8)

    min_team_dist = np.min(dist_bs, axis=1, keepdims=True)
    is_closest = (dist_bs <= min_team_dist + 1e-5).astype(np.float32)
    dist_above_closest = dist_bs - min_team_dist

    # Nearest teammate (4 teammates in raw_obs[:, :, 8:24])
    tms = raw_obs[:, :, 8:24].reshape(B, 5, 4, 4)
    tm_dx = tms[:, :, :, 0] - sx[:, :, None]
    tm_dy = (tms[:, :, :, 1] - sy[:, :, None]) * ASPECT_Y
    tm_d = np.sqrt(tm_dx * tm_dx + tm_dy * tm_dy + 1e-8)
    tm_idx = np.argmin(tm_d, axis=2)  # (B, 5)
    b_idx = np.arange(B)[:, None]
    s_idx = np.arange(5)[None, :]
    ntm_dx = tm_dx[b_idx, s_idx, tm_idx]
    ntm_dy = tm_dy[b_idx, s_idx, tm_idx]
    ntm_d = tm_d[b_idx, s_idx, tm_idx]

    # Nearest opponent (5 opponents in raw_obs[:, :, 24:44])
    opps = raw_obs[:, :, 24:44].reshape(B, 5, 5, 4)
    opp_dx = opps[:, :, :, 0] - sx[:, :, None]
    opp_dy = (opps[:, :, :, 1] - sy[:, :, None]) * ASPECT_Y
    opp_d = np.sqrt(opp_dx * opp_dx + opp_dy * opp_dy + 1e-8)
    opp_idx = np.argmin(opp_d, axis=2)
    nopp_dx = opp_dx[b_idx, s_idx, opp_idx]
    nopp_dy = opp_dy[b_idx, s_idx, opp_idx]
    nopp_d = opp_d[b_idx, s_idx, opp_idx]

    extra = np.stack(
        [
            dx_bs,
            dy_bs,
            dist_bs,
            ux_bs,
            uy_bs,
            dvx_bs,
            dvy_bs,
            in_kick,
            kick_prox,
            ugx,
            ugy,
            g_dist,
            align_dot,
            strike_dx,
            strike_dy,
            own_g_ball_dist,
            self_to_own_gx,
            self_to_own_gy,
            anchor_dx,
            anchor_dy,
            is_closest,
            dist_above_closest,
            ntm_dx,
            ntm_dy,
            ntm_d,
            nopp_dx,
            nopp_dy,
            nopp_d,
        ],
        axis=-1,
    )

    feats = np.concatenate([raw_obs, slot_oh, extra], axis=-1).astype(np.float32, copy=False)
    aux = {
        "dist_bs": dist_bs,
        "strike_dist": strike_dist,
        "in_kick": in_kick,
        "align_dot": align_dot,
        "anchor_dist": anchor_dist,
        "is_closest": is_closest,
        "ntm_d": ntm_d,
        "bx": bx,
        "by": by,
        "bvx": bvx,
        "sx": sx,
    }
    return feats, aux


def extract_features(raw_obs: np.ndarray) -> np.ndarray:
    """Fast inference-only feature extraction returning (B, 5, FEAT_DIM) float32."""
    feats, _ = extract_features_with_aux(raw_obs)
    return feats
