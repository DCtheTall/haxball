#!/usr/bin/env python3
"""
IberiaPaloFS (team_04, v5) — Iberian Futsal 4-0 / 3-1 Hybrid & Segundo Palo Machine.
Pure Python stdlib heuristic 5v5 HaxBall bot for the `huge` stadium (1500x640).

Tactical Blueprint (Jorge Braz 4-0/3-1 Hybrid + Jesus Velasco Segundo Palo + Cholismo Equilibrio):
  - Portero (GK): Exact goalpost angle-bisector positioning with tight depth caps,
                  58-tick wall-bounce shot prediction, crisp goal-line perpendicular saves,
                  and lane-aware flank counter-distribution.
  - Cierre (Fixo): Sticky hysteresis (-50), disciplined rest-defense cap (x <= 145),
                   anti-counter lurker tracking, anti-board slot guard, deep low-block
                   central shot-blocking screen (bx < -340), and scoreline/clock adaptation.
  - Portador (Primary): Dynamic TTI with fast attacking-pass hand-off, contested-race turbo
                        closing (arrive_tau=2.0/2.6), defensive cover-shadow funneling,
                        drive-and-drag GK displacement, momentum-stacked rockets, 1-bounce
                        wall-bank (tabla) passes, cross-court accordion switches, sweeper-keeper
                        empty-net punishment, and deliberate rebound-generation shots.
  - Alas (2 Wingers): 4-0 width & Hybrid Pivo in build-up -> 3-1 Segundo Palo blind-side far-post
                      runs & penalty-spot cutbacks in attack, velocity-compensated one-timers,
                      third-man square layoffs, dual-zone rebound crashing, and compact 2-2 box +
                      far-post marking + coiled counter-outlet in defense.

Implements batched NDJSON stdio IPC (`init`, `reset_matches`, `step_batch`, `shutdown`).
Symmetric for Red (team=0) and Blue (team=1). Optimized for >7,000 ticks/sec & 0 faults.
"""

from __future__ import annotations

import json
import math
import sys

_sqrt = math.sqrt

# Action bitmask constants
NONE = 0
UP = 1 << 0
DOWN = 1 << 1
LEFT = 1 << 2
RIGHT = 1 << 3
KICK = 1 << 4

# Exact HaxBall physics constants (`huge` stadium)
PLAYER_ACCEL = 0.1
PLAYER_DAMPING = 0.96
BALL_DAMPING = 0.99
BALL_WALL_RESTITUTION = 0.5
KICK_STRENGTH = 5.0
GOALPOST_RADIUS = 8.0
MAX_PLAYER_SPEED = PLAYER_ACCEL / (1.0 - PLAYER_DAMPING)  # 2.5

INV_SQRT2 = 0.7071067811865475
MOVE_DIRS = (
    (NONE, 0.0, 0.0),
    (UP, 0.0, -PLAYER_ACCEL),
    (DOWN, 0.0, PLAYER_ACCEL),
    (LEFT, -PLAYER_ACCEL, 0.0),
    (RIGHT, PLAYER_ACCEL, 0.0),
    (UP | LEFT, -INV_SQRT2 * PLAYER_ACCEL, -INV_SQRT2 * PLAYER_ACCEL),
    (UP | RIGHT, INV_SQRT2 * PLAYER_ACCEL, -INV_SQRT2 * PLAYER_ACCEL),
    (DOWN | LEFT, -INV_SQRT2 * PLAYER_ACCEL, INV_SQRT2 * PLAYER_ACCEL),
    (DOWN | RIGHT, INV_SQRT2 * PLAYER_ACCEL, INV_SQRT2 * PLAYER_ACCEL),
)

# Precomputed player kinematics tables for t = 0..64 ticks
MAX_PRED_TICKS = 64
TRAJ_TICKS = 58
DRIFT_FACTOR = [0.0] * (MAX_PRED_TICKS + 1)
REACH_RADIUS = [0.0] * (MAX_PRED_TICKS + 1)
_d = 1.0
for _t in range(1, MAX_PRED_TICKS + 1):
    _d *= PLAYER_DAMPING
    DRIFT_FACTOR[_t] = (1.0 - _d) / (1.0 - PLAYER_DAMPING) * PLAYER_DAMPING
    REACH_RADIUS[_t] = MAX_PLAYER_SPEED * (_t - (1.0 - _d) / (1.0 - PLAYER_DAMPING))


def clamp(v: float, lo: float, hi: float) -> float:
    if v < lo:
        return lo
    if v > hi:
        return hi
    return v


def mirror_bits_x(bits: int) -> int:
    """Swap LEFT and RIGHT bits when converting canonical (+X) to Blue (-X)."""
    has_l = bits & LEFT
    has_r = bits & RIGHT
    out = bits & ~(LEFT | RIGHT)
    if has_l:
        out |= RIGHT
    if has_r:
        out |= LEFT
    return out


def steer_to_point(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    tx: float,
    ty: float,
    arrive_tau: float = 8.0,
    max_speed: float = 2.48,
    _dirs=MOVE_DIRS,
    _damp: float = PLAYER_DAMPING,
    _sq=_sqrt,
) -> int:
    """Physics-exact 8-way PD steering controller minimizing next-tick velocity error."""
    dx = tx - px
    dy = ty - py
    d2 = dx * dx + dy * dy
    if d2 < 1.69 and (pvx * pvx + pvy * pvy) < 0.025:
        return NONE

    dist = _sq(d2)
    speed = dist / arrive_tau
    if speed > max_speed:
        speed = max_speed
    if dist > 1e-6:
        inv_d = speed / dist
        vdx = dx * inv_d
        vdy = dy * inv_d
    else:
        vdx = 0.0
        vdy = 0.0

    best_bits = NONE
    best_err = 1e18
    for bits, dax, day in _dirs:
        ex = (pvx + dax) * _damp - vdx
        ey = (pvy + day) * _damp - vdy
        err = ex * ex + ey * ey
        if err < best_err:
            best_err = err
            best_bits = bits
    return best_bits


def predict_ball_trajectory(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    br: float,
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
    ticks: int = TRAJ_TICKS,
    _bd: float = BALL_DAMPING,
    _bwr: float = BALL_WALL_RESTITUTION,
) -> list[tuple[float, float, float, float]]:
    """Simulate ball forward with exact damping and wall restitution."""
    traj: list[tuple[float, float, float, float]] = [(bx, by, bvx, bvy)]
    x, y, vx, vy = bx, by, bvx, bvy
    max_x = pitch_hw - br
    max_y = pitch_hh - br
    neg_max_x = -max_x
    neg_max_y = -max_y
    goal_open_y = goal_hh - br * 0.5
    append = traj.append
    for _ in range(ticks):
        x += vx
        y += vy
        vx *= _bd
        vy *= _bd

        if y > max_y:
            y = max_y - (y - max_y) * _bwr
            vy = -abs(vy) * _bwr
        elif y < neg_max_y:
            y = neg_max_y + (neg_max_y - y) * _bwr
            vy = abs(vy) * _bwr

        if y > goal_open_y or y < -goal_open_y:
            if x > max_x:
                x = max_x - (x - max_x) * _bwr
                vx = -abs(vx) * _bwr
            elif x < neg_max_x:
                x = neg_max_x + (neg_max_x - x) * _bwr
                vx = abs(vx) * _bwr

        append((x, y, vx, vy))
    return traj


def compute_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    traj: list[tuple[float, float, float, float]],
    reach_bonus: float = 24.0,
    _df=DRIFT_FACTOR,
    _rr=REACH_RADIUS,
    _sq=_sqrt,
) -> tuple[int, float, float, float, float]:
    """Earliest tick t where player can reach traj[t]. Returns (t, bx, by, bvx, bvy)."""
    n = len(traj)
    b0x, b0y, b0vx, b0vy = traj[0]
    if (b0x - px) ** 2 + (b0y - py) ** 2 <= reach_bonus * reach_bonus:
        return 0, b0x, b0y, b0vx, b0vy

    for t in range(2, n, 2):
        bx, by, bvx, bvy = traj[t]
        df = _df[t]
        ex = bx - (px + pvx * df)
        ey = by - (py + pvy * df)
        r = _rr[t] + reach_bonus
        if ex * ex + ey * ey <= r * r:
            tm = t - 1
            bmx, bmy, bmvx, bmvy = traj[tm]
            dfm = _df[tm]
            emx = bmx - (px + pvx * dfm)
            emy = bmy - (py + pvy * dfm)
            rm = _rr[tm] + reach_bonus
            if emx * emx + emy * emy <= rm * rm:
                return tm, bmx, bmy, bmvx, bmvy
            return t, bx, by, bvx, bvy

    last_x, last_y, last_vx, last_vy = traj[-1]
    dist = _sq((last_x - px) ** 2 + (last_y - py) ** 2)
    est = int(dist / 2.25) + 4
    return (n if n > est else est), last_x, last_y, last_vx, last_vy


def ray_crosses_x(
    x0: float,
    y0: float,
    vx: float,
    vy: float,
    target_x: float,
    pitch_hh: float,
    br: float = 10.0,
    max_ticks: int = 70,
    _bd: float = BALL_DAMPING,
    _bwr: float = BALL_WALL_RESTITUTION,
) -> tuple[bool, float, int]:
    """Simulate a damped ball (with sideline bounces) to check if it crosses target_x."""
    going_right = target_x > x0
    if (going_right and vx <= 0.12) or ((not going_right) and vx >= -0.12):
        return False, y0, max_ticks
    x, y, cvx, cvy = x0, y0, vx, vy
    max_y = pitch_hh - br
    neg_max_y = -max_y
    for t in range(1, max_ticks + 1):
        x += cvx
        y += cvy
        cvx *= _bd
        cvy *= _bd
        if y > max_y:
            y = max_y - (y - max_y) * _bwr
            cvy = -abs(cvy) * _bwr
        elif y < neg_max_y:
            y = neg_max_y + (neg_max_y - y) * _bwr
            cvy = abs(cvy) * _bwr
        if (going_right and x >= target_x) or ((not going_right) and x <= target_x):
            return True, y, t
    return False, y, max_ticks


def is_kick_own_goal_risk(
    bx: float,
    by: float,
    vx_after: float,
    vy_after: float,
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
) -> bool:
    """Return True if post-kick velocity threatens our own goal (including wall bounces)."""
    if vx_after >= -0.15:
        return False
    hits, y_cross, _ = ray_crosses_x(bx, by, vx_after, vy_after, -pitch_hw + 12.0, pitch_hh, 10.0, 64)
    if hits and abs(y_cross) <= goal_hh + 42.0:
        return True
    if bx < -pitch_hw + 240.0 and vx_after < -1.0 and abs(by) < goal_hh + 82.0:
        return True
    return False


def lane_blocked_score(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opps: list[tuple[float, float, float, float]],
    corridor_r: float = 24.0,
    _sq=_sqrt,
) -> float:
    """Fast inlined blockage score along segment AB (0.0 = wide open, >=1.0 = blocked)."""
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 1e-6:
        return 0.0
    inv_len_sq = 1.0 / ab_len_sq
    block = 0.0
    for ox, oy, ovx, ovy in opps:
        pox = ox + ovx * 4.5
        poy = oy + ovy * 4.5
        t = ((pox - ax) * abx + (poy - ay) * aby) * inv_len_sq
        if 0.04 < t < 0.98:
            cx = ax + abx * t
            cy = ay + aby * t
            d2 = (pox - cx) ** 2 + (poy - cy) ** 2
            eff_r = corridor_r + t * 20.0
            if d2 < eff_r * eff_r:
                block += 1.0 - _sq(d2) / eff_r
                if block >= 1.2:
                    return block
    return block


def find_bank_pass_point(
    bx: float,
    by: float,
    tx: float,
    ty: float,
    opps: list[tuple[float, float, float, float]],
    pitch_hh: float,
    br: float = 10.0,
) -> tuple[float, float, float] | None:
    """Solve exact 1-bounce sidewall bank-pass point accounting for 0.5 wall restitution."""
    max_y = pitch_hh - br
    wall_y = -max_y if (by + ty) < 0.0 else max_y
    d1 = abs(wall_y - by)
    d2 = abs(wall_y - ty)
    if d1 < 18.0 or d2 < 18.0 or (d1 + d2) > 390.0:
        return None
    frac = d1 / (d1 + 2.0 * d2)
    if frac < 0.14 or frac > 0.86:
        return None
    bank_x = bx + (tx - bx) * frac
    bank_y = wall_y
    blk1 = lane_blocked_score(bx, by, bank_x, bank_y, opps, 21.0)
    if blk1 >= 0.42:
        return None
    blk2 = lane_blocked_score(bank_x, bank_y, tx, ty, opps, 21.0)
    if blk2 >= 0.42:
        return None
    return bank_x, bank_y, (blk1 + blk2) * 0.55


def velocity_compensated_kick_dir(
    aim_nx: float,
    aim_ny: float,
    bvx: float,
    bvy: float,
    _sq=_sqrt,
) -> tuple[float, float]:
    """Unit kick normal u so (bvel + KICK_STRENGTH * u) aligns with (aim_nx, aim_ny)."""
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny

    u_perp_x = -v_perp_x * 0.2  # 1 / KICK_STRENGTH
    u_perp_y = -v_perp_y * 0.2
    u_perp_mag = _sq(u_perp_x * u_perp_x + u_perp_y * u_perp_y)
    if u_perp_mag > 0.74:
        scale = 0.74 / u_perp_mag
        u_perp_x *= scale
        u_perp_y *= scale
        u_perp_mag = 0.74

    u_par = _sq(max(0.01, 1.0 - u_perp_mag * u_perp_mag))
    ux = u_par * aim_nx + u_perp_x
    uy = u_par * aim_ny + u_perp_y
    ul = _sq(ux * ux + uy * uy)
    if ul < 1e-6:
        return aim_nx, aim_ny
    inv_ul = 1.0 / ul
    return ux * inv_ul, uy * inv_ul


def evaluate_best_shot_corner(
    ix: float,
    iy: float,
    opps: list[tuple[float, float, float, float]],
    opp_gk: tuple[float, float, float, float],
    pitch_hw: float,
    aim_corner_y: float,
    fast: bool = False,
    _sq=_sqrt,
) -> tuple[float, float, float]:
    """Scan 5 (or fast 3) goal-mouth targets and pick the hardest-to-save corner.
    Returns (best_y, best_block_score, gk_margin).
    """
    if fast:
        candidates = (-aim_corner_y, 0.0, aim_corner_y)
    else:
        candidates = (
            -aim_corner_y,
            -aim_corner_y * 0.52,
            0.0,
            aim_corner_y * 0.52,
            aim_corner_y,
        )
    _, gky, _, gkvy = opp_gk
    pgky = gky + gkvy * 5.0
    best_y = -aim_corner_y if pgky >= 0.0 else aim_corner_y
    best_cost = 1e9
    best_blk = 1.0
    best_margin = -99.0
    inv_cy = 1.0 / max(1.0, aim_corner_y)
    dx_g = pitch_hw - ix
    dx_g2 = dx_g * dx_g

    for cy in candidates:
        blk = lane_blocked_score(ix, iy, pitch_hw, cy, opps, 22.5)
        dy_g = cy - iy
        t_flight = _sq(dx_g2 + dy_g * dy_g) * 0.206185567  # 1 / 4.85
        gk_reach = 22.0 + t_flight * 1.38
        gk_margin = abs(cy - pgky) - gk_reach
        gk_pen = (-gk_margin / (gk_reach if gk_reach > 30.0 else 30.0)) * 0.92 if gk_margin < 0.0 else 0.0
        cost = blk + gk_pen - 0.08 * (abs(cy) * inv_cy)
        if cost < best_cost:
            best_cost = cost
            best_y = cy
            best_blk = blk
            best_margin = gk_margin

    return best_y, best_blk, best_margin


def gk_angle_bisector_pos(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    pitch_hw: float,
    goal_hh: float,
    _sq=_sqrt,
) -> tuple[float, float]:
    """Tight Futsal angle-bisector GK positioning between own goalposts (-pitch_hw, +-goal_hh)."""
    d1x = -pitch_hw - bx
    d1y = (-goal_hh + 10.0) - by
    d2x = d1x
    d2y = (goal_hh - 10.0) - by
    l1 = max(1.0, _sq(d1x * d1x + d1y * d1y))
    l2 = max(1.0, _sq(d2x * d2x + d2y * d2y))
    bis_x = d1x / l1 + d2x / l2
    bis_y = d1y / l1 + d2y / l2
    bl = max(1e-4, _sq(bis_x * bis_x + bis_y * bis_y))
    bis_x /= bl
    bis_y /= bl

    ball_dist = _sq((bx + pitch_hw) ** 2 + by * by)
    if bx < -420.0:
        depth = clamp(20.0 + max(0.0, 210.0 - ball_dist) * 0.08, 19.0, 48.0)
    elif bx < -240.0:
        depth = clamp(23.0 + max(0.0, 250.0 - ball_dist) * 0.10 + (ball_dist - 120.0) * 0.04, 21.0, 56.0)
    else:
        depth = clamp(32.0 + (ball_dist - 240.0) * 0.05, 26.0, 72.0)

    if bvx < -1.6:
        depth = min(depth, 34.0)

    target_x = -pitch_hw + depth

    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    lead_y = bvy * (5.2 if bvx < -0.5 else 3.6)
    target_y = clamp(target_y + lead_y, -goal_hh + 16.0, goal_hh - 16.0)
    return target_x, target_y


def extract_score_diff(state: dict, team: int) -> int:
    """Safely extract (own_score - opp_score) from state dict if present."""
    score_raw = state.get("score")
    if isinstance(score_raw, (list, tuple)) and len(score_raw) >= 2:
        own_s = int(score_raw[0] if team == 0 else score_raw[1])
        opp_s = int(score_raw[1] if team == 0 else score_raw[0])
        return own_s - opp_s
    if isinstance(score_raw, dict):
        own_s = int(score_raw.get("red" if team == 0 else "blue", 0))
        opp_s = int(score_raw.get("blue" if team == 0 else "red", 0))
        return own_s - opp_s
    if "scoreRed" in state and "scoreBlue" in state:
        sr = int(state["scoreRed"])
        sb = int(state["scoreBlue"])
        return (sr - sb) if team == 0 else (sb - sr)
    return 0


class MatchMemory:
    """Lightweight per-match tactical state & role hysteresis."""

    __slots__ = ("gk_slot", "primary_slot", "cierre_slot", "last_tick", "kickoff_dir", "lost_ctrl_tick")

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.cierre_slot: int = 2
        self.last_tick: int = -1
        self.kickoff_dir: float = 1.0
        self.lost_ctrl_tick: int = -999


class IberiaPaloBot:
    def __init__(self) -> None:
        self.team: int = 0
        self.team_size: int = 5
        self.pitch_hw: float = 750.0
        self.pitch_hh: float = 320.0
        self.goal_hh: float = 105.0
        self.kick_margin: float = 4.0
        self.memories: dict[int, MatchMemory] = {}

    def on_init(self, msg: dict) -> dict:
        self.team = int(msg["team"])
        self.team_size = int(msg["teamSize"])
        self.pitch_hw = float(msg["pitchHalfWidth"])
        self.pitch_hh = float(msg.get("pitchHalfHeight", 320.0))
        self.goal_hh = float(msg["goalHalfHeight"])
        self.kick_margin = float(msg["kickMargin"])
        self.memories.clear()
        return {"type": "ready", "teamName": "IberiaPaloFS"}

    def on_reset_matches(self, msg: dict) -> None:
        for mid in msg.get("matchIds", []):
            self.memories.pop(int(mid), None)

    def _get_mem(self, match_id: int, tick: int) -> MatchMemory:
        mem = self.memories.get(match_id)
        if mem is None or tick < mem.last_tick:
            mem = MatchMemory()
            mem.kickoff_dir = 1.0 if (match_id % 2 == 0) else -1.0
            self.memories[match_id] = mem
        mem.last_tick = tick
        return mem

    def act_for_match(self, state: dict) -> list[int]:
        sq = _sqrt
        team = self.team
        team_size = self.team_size
        pitch_hw = self.pitch_hw
        pitch_hh = self.pitch_hh
        goal_hh = self.goal_hh
        kick_margin = self.kick_margin
        attack_dir = 1.0 if team == 0 else -1.0

        match_id = int(state["matchId"])
        tick = int(state.get("tick", 0))
        mem = self._get_mem(match_id, tick)

        score_diff = extract_score_diff(state, team)
        protect_lead = (score_diff >= 1) and (tick > 6000)
        chase_goal = (score_diff <= -1) and (tick > 6600)

        # Canonical ball state: always attack +X, defend -X
        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.5  # 85.5
        aim_corner_y = goal_hh - GOALPOST_RADIUS - br - 5.5  # 81.5

        players = state["players"]
        own_base = 0 if team == 0 else team_size
        opp_base = team_size if team == 0 else 0

        mates: list[tuple[float, float, float, float, float, int]] = []
        for i in range(team_size):
            p = players[own_base + i]
            mates.append(
                (
                    p["x"] * attack_dir,
                    p["y"],
                    p["vx"] * attack_dir,
                    p["vy"],
                    p["radius"],
                    int(p["kickCooldown"]),
                )
            )

        opps: list[tuple[float, float, float, float]] = []
        for i in range(team_size):
            p = players[opp_base + i]
            opps.append(
                (
                    p["x"] * attack_dir,
                    p["y"],
                    p["vx"] * attack_dir,
                    p["vy"],
                )
            )

        traj = predict_ball_trajectory(bx, by, bvx, bvy, br, pitch_hw, pitch_hh, goal_hh, TRAJ_TICKS)

        mate_tti = [compute_tti(m[0], m[1], m[2], m[3], traj, m[4] + br + 2.0) for m in mates]
        opp_tti = [compute_tti(o[0], o[1], o[2], o[3], traj, 15.0 + br + 2.0) for o in opps]
        best_opp_tti = min((t[0] for t in opp_tti), default=99)
        best_mate_tti = min((t[0] for t in mate_tti), default=99)
        we_have_control = best_mate_tti <= best_opp_tti + 3

        if we_have_control:
            mem.lost_ctrl_tick = tick

        opp_gk = min(opps, key=lambda o: (o[0] - pitch_hw) ** 2 + o[1] ** 2)
        opp_gk_off_line = (opp_gk[0] < pitch_hw - 120.0) or (abs(opp_gk[1]) > goal_hh - 10.0)
        opp_gk_rushing = opp_gk[0] < pitch_hw - 95.0

        # Detect incoming shot on our goal (58-tick horizon catches wall-bank shots)
        shot_threat = False
        shot_t = 99
        shot_y_at_line = by
        lim_x = -pitch_hw + 36.0
        lim_y = goal_hh + 34.0
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= lim_x and tvx_b < -0.15 and abs(ty_b) <= lim_y:
                shot_threat = True
                shot_t = t
                shot_y_at_line = ty_b
                break

        # Detect live attacking shot in flight (triggers dual-zone rebound crash)
        attack_shot_live = (bvx > 1.50) and (bx > 120.0) and (abs(by) < goal_hh + 145.0)

        # --- Dynamic Role Assignment (1 Portero + 1 Primary + 1 Sticky Cierre + 2 Alas) ---
        best_gk = 0
        best_gk_score = 1e18
        gk_ref_x = -pitch_hw + 35.0
        for i in range(team_size):
            mx, my = mates[i][0], mates[i][1]
            dx_g = mx - gk_ref_x
            dy_g = my * 1.15
            sc = sq(dx_g * dx_g + dy_g * dy_g)
            if i == mem.gk_slot:
                sc -= 160.0
            if sc < best_gk_score:
                best_gk_score = sc
                best_gk = i
        mem.gk_slot = best_gk

        outfield = [i for i in range(team_size) if i != best_gk]

        # Primary Ball-Winner / Carrier (fast hand-off on our own attacking passes!)
        hyst = 1.2 if (we_have_control and bvx > 1.75 and bx > 110.0) else 2.7
        best_prim = outfield[0] if outfield else 0
        best_prim_score = 1e18
        for i in outfield:
            tti = mate_tti[i][0]
            mx = mates[i][0]
            sc = float(tti) + (4.0 if mx > bx + 18.0 else 0.0)
            if i == mem.primary_slot:
                sc -= hyst
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        # Cierre / Fixo (Sticky Hysteresis -50 prevents transition role-thrashing!)
        cierre_max_x = 95.0 if protect_lead else (235.0 if chase_goal else 145.0)
        cb_slot = -1
        if others:
            cb_anchor_x = clamp(bx - 215.0, -pitch_hw + 145.0, cierre_max_x)
            cb_anchor_y = clamp(by * 0.45, -135.0, 135.0)
            best_cb_sc = 1e18
            for i in others:
                dx_c = mates[i][0] - cb_anchor_x
                dy_c = mates[i][1] - cb_anchor_y
                sc = sq(dx_c * dx_c + dy_c * dy_c)
                if i == mem.cierre_slot:
                    sc -= 50.0
                if sc < best_cb_sc:
                    best_cb_sc = sc
                    cb_slot = i
            mem.cierre_slot = cb_slot
            others = [i for i in others if i != cb_slot]

        # Two Alas (Top & Bottom Wingers)
        wing_top = -1
        wing_bot = -1
        if len(others) >= 2:
            if mates[others[0]][1] <= mates[others[1]][1]:
                wing_top, wing_bot = others[0], others[1]
            else:
                wing_top, wing_bot = others[1], others[0]
        elif len(others) == 1:
            wing_top = others[0]

        # Conditional counter-press: ONLY if Cierre is already goal-side & no lurker behind!
        deepest_opp_x = min((o[0] for o in opps), default=pitch_hw)
        cierre_goal_side = (cb_slot != -1) and (mates[cb_slot][0] < bx - 40.0) and (mates[cb_slot][0] < deepest_opp_x + 30.0)
        in_counter_press = (
            (not we_have_control)
            and (not protect_lead)
            and cierre_goal_side
            and (tick - mem.lost_ctrl_tick <= 44)
            and (bx > 60.0)
        )

        # Touchline pressing trap trigger
        nearest_opp_ball = min(opps, key=lambda o: (o[0] - bx) ** 2 + (o[1] - by) ** 2)
        opp_ball_dist = sq((nearest_opp_ball[0] - bx) ** 2 + (nearest_opp_ball[1] - by) ** 2)
        trap_active = (not we_have_control) and (bx < 120.0) and (abs(by) > 155.0) and (opp_ball_dist < 58.0)

        is_kickoff = (abs(bx) < 1.5 and abs(by) < 1.5 and (bvx * bvx + bvy * bvy) < 0.01)
        if is_kickoff and tick % 180 == 0:
            mem.kickoff_dir = -mem.kickoff_dir

        in_attack_corner = (bx > pitch_hw - 190.0) and (abs(by) > goal_hh + 2.0)

        # Count teammates poised in box for deliberate rebound-generation shots
        box_crashers = 0
        for i in outfield:
            if i == best_prim:
                continue
            if mates[i][0] > pitch_hw - 235.0 and abs(mates[i][1]) < goal_hh + 40.0:
                box_crashers += 1

        # --- Iberian Futsal Pass Target Finder (Segundo Palo + Pared + Bank-Pass + Switches) ---
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        best_pass_val = 0.0
        cross_box_tapin = False

        if bx > -pitch_hw * 0.68:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _ = mates[i]
                allow_recycle = (i == cb_slot) and (opp_ball_dist < 72.0) and (bx > 80.0) and (mx > -220.0)
                min_dx = -195.0 if in_attack_corner else (-250.0 if allow_recycle else (-55.0 if bx > 340.0 else 42.0))
                if mx < bx + min_dx:
                    continue
                dx_m = mx - bx
                dy_m = my - by
                raw_d2 = dx_m * dx_m + dy_m * dy_m
                if raw_d2 < 6724.0 or raw_d2 > 354025.0:  # 82^2 .. 595^2
                    continue
                raw_dist = sq(raw_d2)
                t_lead = clamp(raw_dist / 4.75, 3.5, 15.0)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 55.0, pitch_hw - 35.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 35.0, pitch_hh - 35.0)

                aim_px, aim_py = lead_x, lead_y
                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps, 23.0)
                used_bank = False
                if blk >= 0.56:
                    if bx < pitch_hw - 160.0 and lead_x > bx + 55.0:
                        bank = find_bank_pass_point(bx, by, lead_x, lead_y, opps, pitch_hh, br)
                        if bank is not None:
                            aim_px, aim_py, blk = bank
                            used_bank = True
                        else:
                            continue
                    else:
                        continue

                recv_opp_d2 = 90000.0
                for ox, oy, _, _ in opps:
                    d2o = (ox - lead_x) ** 2 + (oy - lead_y) ** 2
                    if d2o < recv_opp_d2:
                        recv_opp_d2 = d2o
                if recv_opp_d2 < 1296.0:  # 36^2
                    continue
                recv_opp_d = sq(recv_opp_d2)

                # Only run goal-mouth scanner for receivers in the attacking half (saves ~9 calls/tick!)
                if lead_x > 240.0:
                    _, min_gblk, gk_marg = evaluate_best_shot_corner(
                        lead_x, lead_y, opps, opp_gk, pitch_hw, aim_corner_y, fast=True
                    )
                else:
                    min_gblk = 0.35
                    gk_marg = -25.0

                val = (
                    (lead_x - bx) * 0.011
                    - blk * 2.35
                    - min_gblk * 1.15
                    + (150.0 if recv_opp_d > 150.0 else recv_opp_d) * 0.0085
                    + clamp(gk_marg * 0.015, -0.4, 0.95)
                    - (0.35 if used_bank else 0.0)
                )
                is_tapin = False
                if in_attack_corner and lead_x > pitch_hw - 295.0 and abs(lead_y) < goal_hh + 42.0:
                    val += 4.4
                    is_tapin = True
                elif (
                    lead_x > 335.0
                    and abs(lead_y) < goal_hh + 42.0
                    and abs(lead_y - opp_gk[1]) > 52.0
                    and (by * lead_y < 0.0 or abs(by - lead_y) > 80.0)
                ):
                    val += 3.8 + (1.4 if opp_gk_rushing else 0.0)
                    is_tapin = True
                elif lead_x > 300.0 and abs(lead_y) < goal_hh + 58.0 and min_gblk < 0.36:
                    val += 1.65

                if by * lead_y < 0.0 and abs(by - lead_y) > 130.0 and lead_x > 160.0 and blk < 0.40:
                    val += 1.55 if bx > 180.0 else 1.25

                if bx < 160.0 and (lead_x - bx) > 150.0 and recv_opp_d > 90.0 and blk < 0.34:
                    val += 1.45 if (by * lead_y < 0.0) else 1.15

                if allow_recycle and lead_x < bx and recv_opp_d > 95.0 and blk < 0.28:
                    val = max(val, 1.30)

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = (aim_px, aim_py)
                    cross_box_tapin = is_tapin

        # Precompute GK lane-aware counter-attack distribution target
        gk_dist_target = None
        if bx < -pitch_hw + 270.0:
            best_gkd_val = 0.0
            for i in outfield:
                mx, my, mvx, mvy, _, _ = mates[i]
                if mx < bx + 130.0 or mx > bx + 580.0:
                    continue
                lx = clamp(mx + mvx * 12.0, -pitch_hw + 85.0, pitch_hw - 60.0)
                ly = clamp(my + mvy * 12.0, -pitch_hh + 38.0, pitch_hh - 38.0)
                blk = lane_blocked_score(bx, by, lx, ly, opps, 25.0)
                if blk < 0.42:
                    v = (lx - bx) * 0.011 - blk * 2.2 + abs(ly) * 0.0045
                    if v > best_gkd_val:
                        best_gkd_val = v
                        gk_dist_target = (lx, ly)

        # --- Compute Action per Player ---
        out: list[int] = [NONE] * team_size

        for slot in range(team_size):
            px, py, pvx, pvy, pr, kick_cd = mates[slot]
            kick_range = pr + br + kick_margin
            dx_ball = bx - px
            dy_ball = by - py
            dist_ball = sq(dx_ball * dx_ball + dy_ball * dy_ball)
            can_kick = (dist_ball <= kick_range) and (kick_cd == 0)

            tx, ty = px, py
            arrive_tau = 8.0
            want_kick = False

            # =========================================================
            # ROLE 1: PORTERO (ANGLE-BISECTOR GK + LANE DISTRIBUTION)
            # =========================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_box = (bx < -pitch_hw + 230.0) and (abs(by) < goal_hh + 75.0)
                gk_is_fastest = (gk_tti <= best_mate_tti + 1) and (gk_tti <= best_opp_tti + 2)

                if shot_threat:
                    save_t = max(1, min(shot_t, gk_tti))
                    sx, sy, _, _ = traj[min(save_t, len(traj) - 1)]
                    if gk_tti <= shot_t:
                        tx = clamp(sx, -pitch_hw + 16.0, -pitch_hw + 96.0)
                        ty = clamp(sy, -goal_hh + 14.0, goal_hh - 14.0)
                    else:
                        tx = clamp(px, -pitch_hw + 16.0, -pitch_hw + 48.0)
                        ty = clamp(shot_y_at_line, -goal_hh + 14.0, goal_hh - 14.0)
                    arrive_tau = 2.5
                elif in_box and gk_is_fastest and bx < -pitch_hw + 195.0:
                    if gk_dist_target is not None:
                        gdx = gk_dist_target[0] - gk_ix
                        gdy = gk_dist_target[1] - gk_iy
                        gl = max(1e-4, sq(gdx * gdx + gdy * gdy))
                        tx = gk_ix - (gdx / gl) * 14.0
                        ty = gk_iy - (gdy / gl) * 14.0
                    else:
                        clear_y = -150.0 if by < 0.0 else 150.0
                        gdx = 300.0
                        gdy = clear_y - gk_iy
                        gl = max(1e-4, sq(gdx * gdx + gdy * gdy))
                        tx = gk_ix - (gdx / gl) * 14.0
                        ty = gk_iy - (gdy / gl) * 14.0
                    arrive_tau = 3.5
                else:
                    tx, ty = gk_angle_bisector_pos(bx, by, bvx, bvy, pitch_hw, goal_hh)
                    arrive_tau = 5.0 if (bx < -360.0 and not we_have_control) else 6.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.85:
                        want_kick = True

            # =========================================================
            # ROLE 2: PORTADOR (PRIMARY BALL-WINNER / ORCHESTRATOR)
            # =========================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = opp_ball_dist
                contested_race = (best_opp_tti <= p_tti + 5)

                if bx > 100.0 or opp_gk_off_line:
                    shot_y, shot_blk, shot_gk_marg = evaluate_best_shot_corner(
                        ix, iy, opps, opp_gk, pitch_hw, aim_corner_y
                    )
                else:
                    shot_y = -aim_corner_y if opp_gk[1] >= 0.0 else aim_corner_y
                    shot_blk = 1.0
                    shot_gk_marg = -50.0

                in_def_danger = (bx < -pitch_hw * 0.44) and (best_opp_tti <= p_tti + 10)
                shoot_min_x = 0.0 if opp_gk_off_line else 155.0
                in_shoot_zone = (bx > shoot_min_x) and (abs(by) < goal_hh + 155.0) and (not in_attack_corner)

                aiming_at_pass = False
                want_drive_dribble = False

                if is_kickoff:
                    aim_x = pitch_hw * 0.65
                    aim_y = mem.kickoff_dir * 120.0
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 95.0:
                        aim_x, aim_y = pass_target_pt
                        aiming_at_pass = True
                    else:
                        relief_sign = -1.0 if by < 0.0 else 1.0
                        if abs(by) < 40.0:
                            relief_sign = 1.0 if nearest_opp_ball[1] < by else -1.0
                        aim_x = bx + 420.0
                        aim_y = clamp(by + relief_sign * 135.0, -pitch_hh + 42.0, pitch_hh - 42.0)
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                        aiming_at_pass = True
                    else:
                        aim_x = pitch_hw - 125.0
                        aim_y = -40.0 if by > 0.0 else 40.0
                elif in_shoot_zone:
                    aim_x, aim_y = pitch_hw, shot_y
                    tapin_min_y = 42.0 if opp_gk_rushing else 54.0
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and abs(by) > tapin_min_y
                        and not (bx > 530.0 and shot_blk < 0.25 and shot_gk_marg > 15.0)
                    ):
                        aim_x, aim_y = pass_target_pt
                        aiming_at_pass = True
                    elif (
                        (shot_blk > 0.48 or (shot_gk_marg < -12.0 and bx < 445.0))
                        and pass_target_slot != -1
                        and pass_target_slot != cb_slot
                        and best_pass_val > 1.25
                    ):
                        aim_x, aim_y = pass_target_pt
                        aiming_at_pass = True
                    elif (
                        (not opp_gk_off_line)
                        and bx > 240.0
                        and bx < 445.0
                        and opp_close > 78.0
                        and shot_gk_marg < 6.0
                        and bvx < 1.35
                    ):
                        # TRUE DRIVE-AND-DRAG: carry ball to displace GK & stack velocity!
                        want_drive_dribble = True
                        drag_y = clamp(by * 0.72, -105.0, 105.0)
                        if abs(drag_y) < 35.0:
                            drag_y = -65.0 if opp_gk[1] >= 0.0 else 65.0
                        aim_x = pitch_hw - 80.0
                        aim_y = drag_y
                elif pass_target_slot != -1 and bx > -320.0 and (opp_close < 135.0 or best_pass_val > 1.55):
                    aim_x, aim_y = pass_target_pt
                    aiming_at_pass = True
                else:
                    if opp_close < 155.0 and nearest_opp_ball[0] > bx - 10.0 and bx > -120.0:
                        evade_sign = -1.0 if nearest_opp_ball[1] >= by else 1.0
                        aim_x = clamp(bx + 260.0, -200.0, pitch_hw)
                        aim_y = clamp(by + evade_sign * 130.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                    else:
                        aim_x, aim_y = pitch_hw, shot_y * 0.60

                gx = aim_x - ix
                gy = aim_y - iy
                g_len = max(1e-4, sq(gx * gx + gy * gy))
                aim_nx, aim_ny = gx / g_len, gy / g_len

                if (not we_have_control) and bx < 220.0 and abs(by) > 60.0:
                    shadow_y = -0.16 if by > 0.0 else 0.16
                    sn_x = aim_nx
                    sn_y = aim_ny + shadow_y
                    sl = max(1e-4, sq(sn_x * sn_x + sn_y * sn_y))
                    strike_nx, strike_ny = sn_x / sl, sn_y / sl
                else:
                    strike_nx, strike_ny = velocity_compensated_kick_dir(aim_nx, aim_ny, ivx, ivy)

                strike_dist = pr + br * 0.70
                app_x = ix - strike_nx * strike_dist
                app_y = iy - strike_ny * strike_dist

                behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
                perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

                if behind_ball > -4.0:
                    if perp_err < 14.0 and dist_ball < 85.0:
                        tx = ix + (strike_nx * 4.0 if contested_race else 0.0)
                        ty = iy + (strike_ny * 4.0 if contested_race else 0.0)
                        arrive_tau = 2.0 if contested_race else 2.8
                    else:
                        tx, ty = app_x, app_y
                        arrive_tau = 2.6 if contested_race else 3.7
                else:
                    side_sign = -1.0 if py < iy else 1.0
                    if abs(py - iy) < 8.0:
                        side_sign = -1.0 if iy > 0.0 else 1.0
                    arc_r = pr + br + 18.0
                    cand_y = iy - strike_ny * (strike_dist + 12.0) + strike_nx * (side_sign * arc_r)
                    if abs(cand_y) > pitch_hh - 22.0:
                        side_sign = -side_sign
                    tx = ix - strike_nx * (strike_dist + 12.0) - strike_ny * (side_sign * arc_r)
                    ty = iy - strike_ny * (strike_dist + 12.0) + strike_nx * (side_sign * arc_r)
                    arrive_tau = 3.5

                tx = clamp(tx, -pitch_hw - 32.0, pitch_hw + 32.0)
                ty = clamp(ty, -pitch_hh - 22.0, pitch_hh + 22.0)

                # --- Physics-Exact Kick Decision ---
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    v_mag = sq(vx_a * vx_a + vy_a * vy_a)

                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, t_goal = ray_crosses_x(
                            bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 70
                        )
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.40:
                            open_net_punish = opp_gk_off_line and (
                                lane_blocked_score(bx, by, pitch_hw, y_goal, opps, 20.0) < 0.34
                            )
                            rebound_shot_ok = (
                                (bx > (305.0 if chase_goal else 355.0))
                                and (box_crashers >= 1)
                                and (v_mag > 5.15)
                                and (abs(y_goal) > 40.0)
                            )
                            rocket_ok = (bx > 425.0 and v_mag > 5.8 and abs(y_goal - opp_gk[1]) > 35.0)
                            unsaveable_dy = 48.0 + max(0.0, (465.0 - bx) * 0.13)
                            gk_saves_easily = (
                                (not open_net_punish)
                                and (not rebound_shot_ok)
                                and (not rocket_ok)
                                and (bx < 465.0)
                                and (v_mag < 6.0)
                                and (abs(y_goal - opp_gk[1]) < unsaveable_dy)
                                and (opp_close > 66.0)
                                and (t_goal > 18)
                            )
                            if (not gk_saves_easily) and (not (aiming_at_pass and cross_box_tapin)):
                                want_kick = True

                        if not want_kick and in_def_danger and vx_a > 1.15:
                            want_kick = True

                        if (
                            not want_kick
                            and opp_close < 44.0
                            and (bvx * bvx + bvy * bvy) < 0.60
                            and vx_a > 0.65
                        ):
                            want_kick = True

                        if not want_kick and v_mag > 1.0:
                            cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                            if opp_close < 62.0 or best_opp_tti <= p_tti + 2:
                                pass_cos_thresh = 0.79
                            elif opp_close < 90.0:
                                pass_cos_thresh = 0.85
                            else:
                                pass_cos_thresh = 0.89

                            if in_attack_corner and cos_align > 0.80:
                                want_kick = True
                            elif aiming_at_pass and cos_align > pass_cos_thresh:
                                want_kick = True
                            elif (not want_drive_dribble) and bx > 260.0 and cos_align > 0.92 and opp_close < 92.0:
                                want_kick = True
                            elif opp_close < 72.0 and cos_align > 0.78 and vx_a > 0.75:
                                want_kick = True
                            elif is_kickoff and cos_align > 0.81:
                                want_kick = True

            # =========================================================
            # ROLE 3: CIERRE / FIXO (DISCIPLINED EQUILIBRIO ANCHOR)
            # =========================================================
            elif slot == cb_slot:
                cb_tti, cb_ix, cb_iy, _, _ = mate_tti[slot]
                if is_kickoff:
                    tx, ty = -220.0, 0.0
                    arrive_tau = 7.2
                elif cb_tti <= 10 and cb_tti <= best_opp_tti + 1 and bx < 165.0:
                    tx, ty = cb_ix - 10.0, cb_iy
                    arrive_tau = 3.2
                elif we_have_control:
                    tx = clamp(bx - 220.0, -pitch_hw + 145.0, cierre_max_x)
                    ty = clamp(by * 0.43, -142.0, 142.0)
                    if bx > 160.0:
                        lurker = None
                        lurker_x = 1e9
                        for ox, oy, _, _ in opps:
                            if ox < bx - 60.0 and ox < 180.0 and ox < lurker_x:
                                lurker_x = ox
                                lurker = (ox, oy)
                        if lurker is not None:
                            tx = min(tx, max(-pitch_hw + 145.0, lurker[0] - 35.0))
                            ty = clamp(ty * 0.55 + lurker[1] * 0.45, -155.0, 155.0)
                    arrive_tau = 6.8
                elif in_counter_press:
                    tx = clamp(bx - 180.0, -pitch_hw + 150.0, cierre_max_x)
                    ty = clamp(by * 0.48, -145.0, 145.0)
                    arrive_tau = 5.4
                else:
                    if bx < -280.0 and abs(by) > 175.0:
                        tx = clamp(bx - 95.0, -pitch_hw + 115.0, -240.0)
                        ty = clamp(by * 0.42, -95.0, 95.0)
                    elif bx < -340.0:
                        tx = clamp(bx - 125.0, -pitch_hw + 115.0, -200.0)
                        ty = clamp(by * 0.54, -115.0, 115.0)
                    else:
                        tx = clamp(bx * 0.62 + (-pitch_hw) * 0.38, -pitch_hw + 135.0, 68.0)
                        ty = clamp(by * 0.52, -148.0, 148.0)
                    most_dangerous_opp = None
                    best_d_x = 1e9
                    for ox, oy, _, _ in opps:
                        if ox < bx - 30.0 and ox < -60.0 and abs(oy) < 175.0:
                            if ox < best_d_x:
                                best_d_x = ox
                                most_dangerous_opp = (ox, oy)
                    if most_dangerous_opp is not None:
                        tx = min(tx, most_dangerous_opp[0] - 28.0)
                        ty = ty * 0.45 + most_dangerous_opp[1] * 0.55
                    arrive_tau = 5.4

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2:
                            want_kick = True
                        elif vx_a > 0.95:
                            want_kick = True

            # =========================================================
            # ROLE 4 & 5: ALAS (4-0/3-1 HYBRID + SEGUNDO PALO + 2-2 BOX)
            # =========================================================
            else:
                is_top = (slot == wing_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                if is_kickoff:
                    burst = (mem.kickoff_dir < 0.0 and is_top) or (mem.kickoff_dir > 0.0 and not is_top)
                    tx = 26.0 if burst else -42.0
                    ty = lane_sign * 145.0
                    arrive_tau = 5.6
                elif w_tti <= 14 and w_tti <= best_opp_tti + 2 and bx > 95.0:
                    w_shot_y, _, _ = evaluate_best_shot_corner(
                        w_ix, w_iy, opps, opp_gk, pitch_hw, aim_corner_y, fast=True
                    )
                    wgx = pitch_hw - w_ix
                    wgy = w_shot_y - w_iy
                    wgl = max(1e-4, sq(wgx * wgx + wgy * wgy))
                    wsnx, wsny = velocity_compensated_kick_dir(wgx / wgl, wgy / wgl, w_ivx, w_ivy)
                    tx = w_ix - wsnx * (pr + br * 0.65)
                    ty = w_iy - wsny * (pr + br * 0.65)
                    arrive_tau = 2.7
                elif attack_shot_live:
                    if not ball_on_my_side:
                        tx = pitch_hw - 106.0
                        ty = lane_sign * 52.0
                    else:
                        tx = pitch_hw - 148.0
                        ty = lane_sign * 26.0
                    arrive_tau = 3.9
                elif we_have_control:
                    if not ball_on_my_side:
                        if bx >= 120.0:
                            max_far_x = pitch_hw - 118.0 if bx > 520.0 else pitch_hw - 98.0
                            tx = clamp(bx + 185.0, 365.0, max_far_x)
                            ty = lane_sign * clamp(106.0 - max(0.0, (bx - 195.0) * 0.21), 48.0, 114.0)
                            arrive_tau = 5.4
                        else:
                            tx = clamp(bx + 275.0, -10.0, pitch_hw - 98.0)
                            ty = lane_sign * 142.0
                            arrive_tau = 6.2
                    else:
                        if in_attack_corner:
                            tx = pitch_hw - 164.0
                            ty = lane_sign * 26.0
                        elif bx >= 120.0:
                            tx = clamp(bx + 105.0, 260.0, pitch_hw - 145.0)
                            ty = lane_sign * 168.0
                        else:
                            tx = clamp(bx + 85.0, -220.0, pitch_hw - 155.0)
                            ty = lane_sign * 195.0
                        arrive_tau = 6.5
                else:
                    if ball_on_my_side:
                        if trap_active:
                            tx = clamp(bx - 52.0, -pitch_hw + 168.0, 198.0)
                            ty = clamp(by - lane_sign * 38.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                            arrive_tau = 4.4
                        elif in_counter_press:
                            tx = clamp(bx - 76.0, -pitch_hw + 185.0, 290.0)
                            ty = clamp(by - lane_sign * 32.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                            arrive_tau = 5.2
                        else:
                            tx = clamp(bx - 108.0, -pitch_hw + 185.0, 225.0)
                            ty = clamp(by * 0.72 + lane_sign * 30.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                            arrive_tau = 6.2
                    else:
                        far_post_runner = None
                        if bx < -140.0:
                            best_fp_x = 1e9
                            for ox, oy, _, _ in opps:
                                if ox < -40.0 and (oy * lane_sign > 12.0) and ox < best_fp_x:
                                    best_fp_x = ox
                                    far_post_runner = (ox, oy)
                        if far_post_runner is not None:
                            tx = clamp(far_post_runner[0] - 25.0, -pitch_hw + 135.0, -60.0)
                            ty = clamp(far_post_runner[1], -goal_hh - 32.0, goal_hh + 32.0)
                            arrive_tau = 5.2
                        elif bx < -180.0:
                            tx = clamp(bx + 205.0, -245.0, 145.0)
                            ty = lane_sign * 106.0
                            arrive_tau = 6.2
                        else:
                            tx = clamp(bx - 78.0, -pitch_hw + 205.0, 225.0)
                            ty = lane_sign * (86.0 if protect_lead else 92.0)
                            arrive_tau = 6.2

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.15:
                            want_kick = True
                        elif bx > 350.0 and abs(by) > 95.0:
                            other_ala = wing_bot if is_top else wing_top
                            if other_ala != -1:
                                omx, omy = mates[other_ala][0], mates[other_ala][1]
                                if omx > 400.0 and abs(omy) < goal_hh + 35.0 and (omy * by < 0.0):
                                    odx = omx - bx
                                    ody = omy - by
                                    ol = max(1e-4, sq(odx * odx + ody * ody))
                                    vm = max(1e-4, sq(vx_a * vx_a + vy_a * vy_a))
                                    if (vx_a * odx + vy_a * ody) / (vm * ol) > 0.85:
                                        want_kick = True
                        elif vx_a > 1.35 and bx < -120.0:
                            want_kick = True

            # --- Anti-Clumping Teammate Separation ---
            if slot != best_gk:
                sep_x = 0.0
                sep_y = 0.0
                min_sep = 48.0 if slot != best_prim else 34.0
                min_sep2 = min_sep * min_sep
                for j in range(team_size):
                    if j == slot:
                        continue
                    mx, my = mates[j][0], mates[j][1]
                    sdx = px - mx
                    sdy = py - my
                    sd2 = sdx * sdx + sdy * sdy
                    if 1e-6 < sd2 < min_sep2:
                        sd = sq(sd2)
                        push = (min_sep - sd) * 1.1
                        sep_x += (sdx / sd) * push
                        sep_y += (sdy / sd) * push
                tx += sep_x
                ty += sep_y

            bits = steer_to_point(px, py, pvx, pvy, tx, ty, arrive_tau=arrive_tau)
            if want_kick:
                bits |= KICK

            if team == 1:
                bits = mirror_bits_x(bits)

            out[slot] = bits

        return out


def main() -> None:
    bot = IberiaPaloBot()
    stdin = sys.stdin
    stdout = sys.stdout
    loads = json.loads
    dumps = json.dumps

    for raw in stdin:
        raw = raw.strip()
        if not raw:
            continue
        msg = loads(raw)
        mtype = msg.get("type")

        if mtype == "init":
            resp = bot.on_init(msg)
            stdout.write(dumps(resp) + "\n")
            stdout.flush()
        elif mtype == "reset_matches":
            bot.on_reset_matches(msg)
        elif mtype == "step_batch":
            actions = [
                {"matchId": st["matchId"], "inputs": bot.act_for_match(st)}
                for st in msg["states"]
            ]
            stdout.write(
                dumps({"type": "act_batch", "batchSeq": msg["batchSeq"], "actions": actions}) + "\n"
            )
            stdout.flush()
        elif mtype == "shutdown":
            break


if __name__ == "__main__":
    main()
