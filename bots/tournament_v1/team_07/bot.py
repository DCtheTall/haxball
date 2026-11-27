#!/usr/bin/env python3
"""
Atletico Loco (team_07, v3) — 5v5 HaxBall Heuristic Bot for `huge` stadium.
Tactical Philosophy: Marcelo Bielsa Wing-Play Overload, Diagonal Switches,
Third-Man Runs, Wall-Bounce Paredes, Tight Defensive Back-Post Coverage & Man-Oriented Pressing.
"""

from __future__ import annotations

import json
import math
import sys

# Action bitmask constants
NONE = 0
UP = 1 << 0
DOWN = 1 << 1
LEFT = 1 << 2
RIGHT = 1 << 3
KICK = 1 << 4

# Physics constants (huge stadium)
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
    (UP, 0.0, -1.0),
    (DOWN, 0.0, 1.0),
    (LEFT, -1.0, 0.0),
    (RIGHT, 1.0, 0.0),
    (UP | LEFT, -INV_SQRT2, -INV_SQRT2),
    (UP | RIGHT, INV_SQRT2, -INV_SQRT2),
    (DOWN | LEFT, -INV_SQRT2, INV_SQRT2),
    (DOWN | RIGHT, INV_SQRT2, INV_SQRT2),
)

MAX_PRED_TICKS = 56
DRIFT_FACTOR = [0.0] * (MAX_PRED_TICKS + 1)
REACH_RADIUS = [0.0] * (MAX_PRED_TICKS + 1)
_d = 1.0
for _t in range(1, MAX_PRED_TICKS + 1):
    _d *= PLAYER_DAMPING
    DRIFT_FACTOR[_t] = (1.0 - _d) / (1.0 - PLAYER_DAMPING) * PLAYER_DAMPING
    REACH_RADIUS[_t] = MAX_PLAYER_SPEED * (_t - (1.0 - _d) / (1.0 - PLAYER_DAMPING))


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def mirror_bits_x(bits: int) -> int:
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
) -> int:
    """Physics-exact 8-way PD steering controller."""
    dx = tx - px
    dy = ty - py
    dist = math.hypot(dx, dy)
    if dist < 1.5 and (pvx * pvx + pvy * pvy) < 0.03:
        return NONE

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
    for bits, ax, ay in MOVE_DIRS:
        nvx = (pvx + ax * PLAYER_ACCEL) * PLAYER_DAMPING
        nvy = (pvy + ay * PLAYER_ACCEL) * PLAYER_DAMPING
        ex = nvx - vdx
        ey = nvy - vdy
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
    ticks: int = MAX_PRED_TICKS,
) -> list[tuple[float, float, float, float]]:
    """Simulate ball forward with damping and wall bounces."""
    traj: list[tuple[float, float, float, float]] = [(bx, by, bvx, bvy)]
    x, y, vx, vy = bx, by, bvx, bvy
    max_x = pitch_hw - br
    max_y = pitch_hh - br
    goal_open_y = goal_hh - br * 0.5
    for _ in range(ticks):
        x += vx
        y += vy
        vx *= BALL_DAMPING
        vy *= BALL_DAMPING

        if y > max_y:
            y = max_y - (y - max_y) * BALL_WALL_RESTITUTION
            vy = -abs(vy) * BALL_WALL_RESTITUTION
        elif y < -max_y:
            y = -max_y + (-max_y - y) * BALL_WALL_RESTITUTION
            vy = abs(vy) * BALL_WALL_RESTITUTION

        if abs(y) > goal_open_y:
            if x > max_x:
                x = max_x - (x - max_x) * BALL_WALL_RESTITUTION
                vx = -abs(vx) * BALL_WALL_RESTITUTION
            elif x < -max_x:
                x = -max_x + (-max_x - x) * BALL_WALL_RESTITUTION
                vx = abs(vx) * BALL_WALL_RESTITUTION

        traj.append((x, y, vx, vy))
    return traj


def compute_tti(
    px: float,
    py: float,
    pvx: float,
    pvy: float,
    traj: list[tuple[float, float, float, float]],
    reach_bonus: float = 24.0,
) -> tuple[int, float, float, float, float]:
    """Earliest tick t where player can reach traj[t]."""
    n = len(traj)
    b0x, b0y, b0vx, b0vy = traj[0]
    if (b0x - px) ** 2 + (b0y - py) ** 2 <= reach_bonus * reach_bonus:
        return 0, b0x, b0y, b0vx, b0vy

    for t in range(2, n, 2):
        bx, by, bvx, bvy = traj[t]
        df = DRIFT_FACTOR[t]
        ex = bx - (px + pvx * df)
        ey = by - (py + pvy * df)
        r = REACH_RADIUS[t] + reach_bonus
        if ex * ex + ey * ey <= r * r:
            tm = t - 1
            bmx, bmy, bmvx, bmvy = traj[tm]
            dfm = DRIFT_FACTOR[tm]
            emx = bmx - (px + pvx * dfm)
            emy = bmy - (py + pvy * dfm)
            rm = REACH_RADIUS[tm] + reach_bonus
            if emx * emx + emy * emy <= rm * rm:
                return tm, bmx, bmy, bmvx, bmvy
            return t, bx, by, bvx, bvy

    last_x, last_y, last_vx, last_vy = traj[-1]
    dist = math.hypot(last_x - px, last_y - py)
    est = int(dist / 2.25) + 4
    return max(n, est), last_x, last_y, last_vx, last_vy


def ray_crosses_x(
    x0: float,
    y0: float,
    vx: float,
    vy: float,
    target_x: float,
    pitch_hh: float,
    br: float = 10.0,
    max_ticks: int = 72,
) -> tuple[bool, float, int]:
    """Simulate damped ball (with sideline bounces) to see if it crosses target_x."""
    if (target_x > x0 and vx <= 0.1) or (target_x < x0 and vx >= -0.1):
        return False, y0, max_ticks
    x, y, cvx, cvy = x0, y0, vx, vy
    going_right = target_x > x0
    max_y = pitch_hh - br
    for t in range(1, max_ticks + 1):
        x += cvx
        y += cvy
        cvx *= BALL_DAMPING
        cvy *= BALL_DAMPING
        if y > max_y:
            y = max_y - (y - max_y) * BALL_WALL_RESTITUTION
            cvy = -abs(cvy) * BALL_WALL_RESTITUTION
        elif y < -max_y:
            y = -max_y + (-max_y - y) * BALL_WALL_RESTITUTION
            cvy = abs(cvy) * BALL_WALL_RESTITUTION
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
    if vx_after >= -0.18:
        return False
    hits, y_cross, _ = ray_crosses_x(bx, by, vx_after, vy_after, -pitch_hw + 12.0, pitch_hh, 10.0, 65)
    if hits and abs(y_cross) <= goal_hh + 40.0:
        return True
    if bx < -pitch_hw + 240.0 and vx_after < -1.0 and abs(by) < goal_hh + 80.0:
        return True
    return False


def segment_point_dist_sq(
    ax: float, ay: float, bx: float, by: float, px: float, py: float
) -> tuple[float, float]:
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq < 1e-8:
        return (px - ax) ** 2 + (py - ay) ** 2, 0.0
    t = ((px - ax) * abx + (py - ay) * aby) / ab_len_sq
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    cx = ax + abx * t
    cy = ay + aby * t
    return (px - cx) ** 2 + (py - cy) ** 2, t


def lane_blocked_score(
    ax: float,
    ay: float,
    bx: float,
    by: float,
    opps: list[tuple[float, float, float, float]],
    corridor_r: float = 25.0,
) -> float:
    """Return blockage score (0.0 = clear, >=1.0 = blocked)."""
    block = 0.0
    for ox, oy, ovx, ovy in opps:
        pox = ox + ovx * 4.5
        poy = oy + ovy * 4.5
        d2, t = segment_point_dist_sq(ax, ay, bx, by, pox, poy)
        if 0.04 < t < 0.98:
            eff_r = corridor_r + t * 21.0
            if d2 < eff_r * eff_r:
                block += 1.0 - math.sqrt(d2) / eff_r
    return block


def velocity_compensated_kick_dir(
    aim_nx: float,
    aim_ny: float,
    bvx: float,
    bvy: float,
) -> tuple[float, float]:
    """Compute exact unit kick normal u so (bvel + KICK_STRENGTH * u) aligns with (aim_nx, aim_ny)."""
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny

    u_perp_x = -v_perp_x / KICK_STRENGTH
    u_perp_y = -v_perp_y / KICK_STRENGTH
    u_perp_mag = math.hypot(u_perp_x, u_perp_y)
    if u_perp_mag > 0.72:
        scale = 0.72 / u_perp_mag
        u_perp_x *= scale
        u_perp_y *= scale
        u_perp_mag = 0.72

    u_par = math.sqrt(max(0.01, 1.0 - u_perp_mag * u_perp_mag))
    ux = u_par * aim_nx + u_perp_x
    uy = u_par * aim_ny + u_perp_y
    ul = max(1e-6, math.hypot(ux, uy))
    return ux / ul, uy / ul


def best_goal_aim(
    bx: float,
    by: float,
    opps: list[tuple[float, float, float, float]],
    opp_gk: tuple[float, float, float, float],
    pitch_hw: float,
    aim_corner_y: float,
) -> tuple[float, float]:
    """Scan 7 targets across opponent goal mouth, return (best_y, best_block_score)."""
    candidates = (
        -aim_corner_y,
        -aim_corner_y * 0.67,
        -aim_corner_y * 0.33,
        0.0,
        aim_corner_y * 0.33,
        aim_corner_y * 0.67,
        aim_corner_y,
    )
    best_y = -aim_corner_y if opp_gk[1] >= 0.0 else aim_corner_y
    best_cost = 1e9
    best_blk = 1.0
    gk_y = opp_gk[1] + opp_gk[3] * 5.0
    for cy in candidates:
        blk = lane_blocked_score(bx, by, pitch_hw, cy, opps, 23.0)
        gk_dist = abs(cy - gk_y)
        gk_pen = max(0.0, (74.0 - gk_dist) / 74.0) * 0.95
        corner_bonus = -0.08 * (abs(cy) / max(1.0, aim_corner_y))
        cost = blk + gk_pen + corner_bonus
        if cost < best_cost:
            best_cost = cost
            best_y = cy
            best_blk = blk
    return best_y, best_blk


def gk_ellipse_bisector_pos(
    bx: float,
    by: float,
    bvy: float,
    pitch_hw: float,
    goal_hh: float,
) -> tuple[float, float]:
    """Futsal angle-cutting ellipse/bisector GK positioning."""
    p1x, p1y = -pitch_hw, -goal_hh + 10.0
    p2x, p2y = -pitch_hw, goal_hh - 10.0
    d1x, d1y = p1x - bx, p1y - by
    d2x, d2y = p2x - bx, p2y - by
    l1 = max(1.0, math.hypot(d1x, d1y))
    l2 = max(1.0, math.hypot(d2x, d2y))
    bis_x = d1x / l1 + d2x / l2
    bis_y = d1y / l1 + d2y / l2
    bl = max(1e-4, math.hypot(bis_x, bis_y))
    bis_x /= bl
    bis_y /= bl

    ball_dist = math.hypot(bx + pitch_hw, by)
    centrality = max(0.0, 1.0 - abs(by) / 260.0)
    if bx < -260.0:
        depth = clamp(22.0 + centrality * 26.0 + (ball_dist - 120.0) * 0.06, 20.0, 62.0)
    else:
        depth = clamp(34.0 + centrality * 22.0 + (ball_dist - 240.0) * 0.05, 28.0, 88.0)
    target_x = -pitch_hw + depth

    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    target_y = clamp(target_y + bvy * 4.5, -goal_hh + 16.0, goal_hh - 16.0)
    return target_x, target_y


class MatchMemory:
    __slots__ = ("gk_slot", "primary_slot", "last_tick")

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.last_tick: int = -1


class AtleticoLocoBot:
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
        return {"type": "ready", "teamName": "AtleticoLoco"}

    def on_reset_matches(self, msg: dict) -> None:
        for mid in msg.get("matchIds", []):
            self.memories.pop(int(mid), None)

    def _get_mem(self, match_id: int, tick: int) -> MatchMemory:
        mem = self.memories.get(match_id)
        if mem is None or tick < mem.last_tick:
            mem = MatchMemory()
            self.memories[match_id] = mem
        mem.last_tick = tick
        return mem

    def act_for_match(self, state: dict) -> list[int]:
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

        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.0  # 86.0
        aim_corner_y = goal_hh - GOALPOST_RADIUS - br - 7.0  # 80.0

        players = state["players"]
        own_base = 0 if team == 0 else team_size
        opp_base = team_size if team == 0 else 0

        mates: list[tuple[float, float, float, float, float, int]] = []
        for i in range(team_size):
            p = players[own_base + i]
            mates.append((
                p["x"] * attack_dir,
                p["y"],
                p["vx"] * attack_dir,
                p["vy"],
                p["radius"],
                int(p["kickCooldown"]),
            ))

        opps: list[tuple[float, float, float, float]] = []
        for i in range(team_size):
            p = players[opp_base + i]
            opps.append((
                p["x"] * attack_dir,
                p["y"],
                p["vx"] * attack_dir,
                p["vy"],
            ))

        traj = predict_ball_trajectory(bx, by, bvx, bvy, br, pitch_hw, pitch_hh, goal_hh, MAX_PRED_TICKS)

        mate_tti = [compute_tti(m[0], m[1], m[2], m[3], traj, m[4] + br + 2.0) for m in mates]
        opp_tti = [compute_tti(o[0], o[1], o[2], o[3], traj, 15.0 + br + 2.0) for o in opps]
        best_opp_tti = min((t[0] for t in opp_tti), default=99)
        best_mate_tti = min((t[0] for t in mate_tti), default=99)
        we_have_control = best_mate_tti <= best_opp_tti + 3

        opp_gk = min(opps, key=lambda o: (o[0] - pitch_hw) ** 2 + o[1] ** 2)

        # Detect incoming shot on our goal
        shot_threat = False
        shot_t = 99
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= -pitch_hw + 40.0 and tvx_b < -0.16 and abs(ty_b) <= goal_hh + 32.0:
                shot_threat = True
                shot_t = t
                break

        attack_shot_live = (bvx > 1.7) and (bx > 170.0) and (abs(by) < goal_hh + 135.0)
        is_kickoff = (abs(bx) < 1.5 and abs(by) < 1.5 and (bvx * bvx + bvy * bvy) < 0.01)
        in_attack_corner = (bx > pitch_hw - 180.0) and (abs(by) > goal_hh + 4.0)
        kick_sign = -1.0 if (match_id % 2 == 0) else 1.0

        # --- Dynamic Bielsa Role Assignment ---
        # 1. GK (Sweeper-Keeper): sticky closest to own goal
        best_gk = 0
        best_gk_score = 1e18
        for i in range(team_size):
            mx, my = mates[i][0], mates[i][1]
            sc = math.hypot(mx - (-pitch_hw + 35.0), my * 1.15)
            if i == mem.gk_slot:
                sc -= 155.0
            if sc < best_gk_score:
                best_gk_score = sc
                best_gk = i
        mem.gk_slot = best_gk

        outfield = [i for i in range(team_size) if i != best_gk]

        # 2. Primary (El Loco Presser / Carrier): best TTI with balanced hysteresis
        best_prim = outfield[0] if outfield else 0
        best_prim_score = 1e18
        for i in outfield:
            tti = mate_tti[i][0]
            mx = mates[i][0]
            wrong_side_pen = 3.6 if mx > bx + 20.0 else 0.0
            sc = float(tti) + wrong_side_pen
            if i == mem.primary_slot:
                sc -= 2.4
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        # 3. Fixo (Bielsa's Spare Sweeper / Overload Anchor)
        fixo_slot = -1
        if others:
            fixo_anchor_x = clamp(bx - 215.0, -pitch_hw + 145.0, 145.0)
            fixo_anchor_y = clamp(by * 0.48, -135.0, 135.0)
            fixo_slot = min(
                others,
                key=lambda i: math.hypot(mates[i][0] - fixo_anchor_x, mates[i][1] - fixo_anchor_y),
            )
            others = [i for i in others if i != fixo_slot]

        # 4. Wingers (Top & Bottom Alas)
        wing_top = -1
        wing_bot = -1
        if len(others) >= 2:
            if mates[others[0]][1] <= mates[others[1]][1]:
                wing_top, wing_bot = others[0], others[1]
            else:
                wing_top, wing_bot = others[1], others[0]
        elif len(others) == 1:
            wing_top = others[0]

        # --- Bielsa Pass, Diagonal Switch & Cutback Target Finder ---
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        best_pass_val = 0.0
        is_cutback_or_switch = False

        if bx > -pitch_hw * 0.62:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _ = mates[i]
                min_dx = -190.0 if in_attack_corner else (-35.0 if bx > 280.0 else 45.0)
                if mx < bx + min_dx:
                    continue
                raw_dist = math.hypot(mx - bx, my - by)
                if raw_dist < 85.0 or raw_dist > 650.0:
                    continue
                t_lead = clamp(raw_dist / 4.5, 4.0, 16.0)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 35.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 32.0, pitch_hh - 32.0)

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps, 23.0)
                if blk >= 0.56:
                    continue

                recv_opp_d = min((math.hypot(ox - lead_x, oy - lead_y) for ox, oy, _, _ in opps), default=999.0)
                _, min_gblk = best_goal_aim(lead_x, lead_y, opps, opp_gk, pitch_hw, aim_corner_y)

                val = (lead_x - bx) * 0.011 - blk * 2.5 - min_gblk * 1.15 + min(recv_opp_d, 170.0) * 0.009
                special = False

                # A. Cutback from corner/byline to central/far-post striker
                if in_attack_corner and lead_x > pitch_hw - 290.0 and abs(lead_y) < goal_hh + 42.0:
                    val += 4.2
                    special = True
                # B. Cross-box far-post tap-in (forces GK lateral travel!)
                elif lead_x > 340.0 and abs(lead_y) < goal_hh + 42.0 and abs(lead_y - opp_gk[1]) > 58.0:
                    val += 3.3
                    special = True
                # C. Bielsa Diagonal Switch to isolated weak-side winger!
                elif abs(by) > 90.0 and (lead_y * by < 0.0) and abs(lead_y - by) > 160.0 and recv_opp_d > 105.0 and lead_x > bx + 35.0:
                    val += 2.7
                    special = True
                # D. Third-man forward pocket pass
                elif lead_x > 290.0 and abs(lead_y) < goal_hh + 62.0:
                    val += 1.6

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = (lead_x, lead_y)
                    is_cutback_or_switch = special

        opp_carrier_idx = min(range(len(opps)), key=lambda idx: opp_tti[idx][0]) if opps else -1

        out: list[int] = [NONE] * team_size

        for slot in range(team_size):
            px, py, pvx, pvy, pr, kick_cd = mates[slot]
            kick_range = pr + br + kick_margin
            dx_ball = bx - px
            dy_ball = by - py
            dist_ball = math.hypot(dx_ball, dy_ball)
            can_kick = (dist_ball <= kick_range) and (kick_cd == 0)

            tx, ty = px, py
            arrive_tau = 8.0
            want_kick = False

            # =========================================================
            # ROLE 1: SWEEPER-KEEPER (FUTSAL ANGLE-CUTTER)
            # =========================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_box = (bx < -pitch_hw + 225.0) and (abs(by) < goal_hh + 76.0)
                gk_is_fastest = gk_tti <= best_mate_tti + 1 and gk_tti <= best_opp_tti + 2

                if shot_threat:
                    save_t = max(1, min(shot_t, gk_tti))
                    sx, sy, _, _ = traj[min(save_t, len(traj) - 1)]
                    tx = clamp(sx, -pitch_hw + 16.0, -pitch_hw + 145.0)
                    ty = clamp(sy, -goal_hh + 14.0, goal_hh - 14.0)
                    arrive_tau = 3.1
                elif in_box and gk_is_fastest and bx < -pitch_hw + 185.0:
                    # Goal-side wrap-around protection so GK never bumps ball into own net
                    if px > gk_ix + 4.0:
                        tx = max(-pitch_hw + 16.0, gk_ix - 26.0)
                        ty = gk_iy + (26.0 if py >= gk_iy else -26.0)
                    else:
                        tx = gk_ix - 12.0
                        ty = gk_iy
                    arrive_tau = 3.7
                else:
                    tx, ty = gk_ellipse_bisector_pos(bx, by, bvy, pitch_hw, goal_hh)
                    arrive_tau = 6.2

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.75:
                        want_kick = True

            # =========================================================
            # ROLE 2: PRIMARY (EL LOCO PRESSER / CARRIER / FINISHER)
            # =========================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = min(
                    (math.hypot(ox - bx, oy - by) for ox, oy, _, _ in opps),
                    default=999.0,
                )

                in_def_danger = (bx < -pitch_hw * 0.44) and (best_opp_tti <= p_tti + 10)
                in_shoot_zone = (bx > 165.0) and (abs(by) < goal_hh + 155.0) and (not in_attack_corner)
                shot_y, shot_blk = best_goal_aim(ix, iy, opps, opp_gk, pitch_hw, aim_corner_y)

                intent_is_pass = False
                is_pared = False
                if is_kickoff:
                    aim_x, aim_y = 260.0, kick_sign * 185.0
                    intent_is_pass = True
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 100.0:
                        aim_x, aim_y = pass_target_pt
                        intent_is_pass = True
                    else:
                        aim_x = bx + 440.0
                        aim_y = clamp(
                            by * 1.15 if abs(by) > 35.0 else (180.0 if by >= 0.0 else -180.0),
                            -pitch_hh + 50.0,
                            pitch_hh - 50.0,
                        )
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                        intent_is_pass = True
                    else:
                        aim_x = pitch_hw - 145.0
                        aim_y = -42.0 if by > 0.0 else 42.0
                        intent_is_pass = True
                elif in_shoot_zone:
                    aim_x, aim_y = pitch_hw, shot_y
                    if (
                        pass_target_slot != -1
                        and is_cutback_or_switch
                        and (abs(by) > 64.0 or shot_blk > 0.36)
                        and not (bx > 540.0 and shot_blk < 0.28 and abs(shot_y - opp_gk[1]) > 48.0)
                    ):
                        aim_x, aim_y = pass_target_pt
                        intent_is_pass = True
                    elif shot_blk > 0.48 and pass_target_slot != -1 and best_pass_val > 1.15:
                        aim_x, aim_y = pass_target_pt
                        intent_is_pass = True
                elif pass_target_slot != -1 and bx > -280.0 and (
                    is_cutback_or_switch or opp_close < 135.0 or best_pass_val > 1.65
                ):
                    aim_x, aim_y = pass_target_pt
                    intent_is_pass = True
                elif abs(by) > 180.0 and -120.0 < bx < 420.0 and opp_close < 105.0 and lane_blocked_score(bx, by, bx + 180.0, by, opps, 26.0) > 0.55:
                    # HaxBall Sideline Wall-Bounce (Pared) to bypass pressing defender!
                    wall_y = pitch_hh if by > 0.0 else -pitch_hh
                    aim_x, aim_y = bx + 165.0, wall_y
                    intent_is_pass = True
                    is_pared = True
                else:
                    if bx > 40.0 and abs(by) < 120.0 and shot_blk > 0.45 and opp_close > 70.0:
                        flank_sign = -1.0 if opp_gk[1] >= 0.0 else 1.0
                        aim_x, aim_y = pitch_hw - 90.0, flank_sign * 165.0
                    else:
                        aim_x, aim_y = pitch_hw, shot_y * 0.65

                gx = aim_x - ix
                gy = aim_y - iy
                g_len = max(1e-4, math.hypot(gx, gy))
                aim_nx, aim_ny = gx / g_len, gy / g_len

                strike_nx, strike_ny = velocity_compensated_kick_dir(aim_nx, aim_ny, ivx, ivy)

                strike_dist = pr + br * 0.72
                app_x = ix - strike_nx * strike_dist
                app_y = iy - strike_ny * strike_dist

                # Sideline pressing trap: curve from inside to block center
                if (not we_have_control) and best_opp_tti + 2 < p_tti and abs(iy) > 75.0 and -450.0 < ix < 450.0:
                    inward_sign = -1.0 if iy > 0.0 else 1.0
                    app_y = clamp(app_y + inward_sign * 16.0, -pitch_hh + 24.0, pitch_hh - 24.0)

                behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
                perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

                if behind_ball > -4.0:
                    if perp_err < 14.0 and dist_ball < 80.0:
                        tx, ty = ix, iy
                        arrive_tau = 3.0
                    else:
                        tx, ty = app_x, app_y
                        arrive_tau = 4.0
                else:
                    side_sign = -1.0 if py < iy else 1.0
                    if abs(py - iy) < 8.0:
                        side_sign = -1.0 if iy > 0.0 else 1.0
                    test_y = iy - strike_ny * (strike_dist + 12.0) + strike_nx * (side_sign * (pr + br + 18.0))
                    if abs(test_y) > pitch_hh - 20.0:
                        side_sign = -side_sign
                    arc_r = pr + br + 18.0
                    tx = ix - strike_nx * (strike_dist + 12.0) - strike_ny * (side_sign * arc_r)
                    ty = iy - strike_ny * (strike_dist + 12.0) + strike_nx * (side_sign * arc_r)
                    arrive_tau = 4.3

                tx = clamp(tx, -pitch_hw - 35.0, pitch_hw + 35.0)
                ty = clamp(ty, -pitch_hh - 25.0, pitch_hh + 25.0)

                # --- Physics-Based Kick Decision (Calibrated Shot-Saveability Filter) ---
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    v_mag = math.hypot(vx_a, vy_a)

                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        # 1. Direct shot on opponent goal
                        hits_goal, y_goal, t_goal = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 70)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.5:
                            gk_pred_y = opp_gk[1] + opp_gk[3] * min(7.0, float(t_goal))
                            gk_reach_y = min(78.0, 22.0 + max(0.0, float(t_goal) - 12.0) * 1.05)
                            gk_easy_save = abs(y_goal - gk_pred_y) < gk_reach_y and (bx < 520.0)
                            shot_blocked_now = lane_blocked_score(bx, by, pitch_hw, y_goal, opps, 19.0) > 0.72
                            if (not gk_easy_save and not shot_blocked_now) or (bx > 540.0 and not shot_blocked_now) or (opp_close < 62.0 and not intent_is_pass):
                                want_kick = True

                        # 2. Defensive emergency clear
                        if not want_kick and in_def_danger and vx_a > 1.15:
                            want_kick = True

                        # 3. Scrum / wall-pin pop-out
                        if (
                            not want_kick
                            and opp_close < 42.0
                            and (bvx * bvx + bvy * bvy) < 0.5
                            and vx_a > 0.65
                        ):
                            want_kick = True

                        # 4. Cutback / Diagonal Switch / Pared / Pass / Drive under pressure
                        if not want_kick and v_mag > 1.0:
                            cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                            if in_attack_corner and cos_align > 0.83:
                                want_kick = True
                            elif is_pared and cos_align > 0.86:
                                want_kick = True
                            elif intent_is_pass and is_cutback_or_switch and cos_align > 0.87:
                                want_kick = True
                            elif intent_is_pass and pass_target_slot != -1 and cos_align > 0.90:
                                want_kick = True
                            elif bx > 260.0 and cos_align > 0.93 and opp_close < 90.0:
                                want_kick = True
                            elif opp_close < 75.0 and cos_align > 0.80 and vx_a > 0.8:
                                want_kick = True
                            elif is_kickoff and cos_align > 0.84:
                                want_kick = True

            # =========================================================
            # ROLE 3: FIXO (BIELSA SPARE SWEEPER & OVERLOAD ANCHOR)
            # =========================================================
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                if is_kickoff:
                    tx, ty = -215.0, 0.0
                    arrive_tau = 7.5
                elif f_tti <= 9 and f_tti <= best_opp_tti + 1 and bx < 160.0:
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 3.6
                elif we_have_control:
                    # Wing Overload support: shift toward ball-side half-space behind carrier
                    tx = clamp(bx - 195.0, -pitch_hw + 155.0, 185.0)
                    ty = clamp(by * 0.55, -170.0, 170.0)
                    arrive_tau = 7.5
                else:
                    # True Bielsa Spare Sweeper: NEVER overcommit when opponent has control!
                    if bx < -230.0 and abs(by) > 95.0:
                        # Ball wide in our half: GK seals near post, Fixo guards back post / cutback!
                        tx = clamp(-pitch_hw + 145.0, -pitch_hw + 120.0, bx - 40.0)
                        ty = -28.0 if by > 0.0 else 28.0
                    else:
                        tx = clamp(bx * 0.62 + (-pitch_hw) * 0.38, -pitch_hw + 135.0, 68.0)
                        ty = clamp(by * 0.58, -165.0, 165.0)
                    # Track deepest lurking opponent striker
                    deepest_opp = None
                    for oi, (ox, oy, _, _) in enumerate(opps):
                        if oi == opp_carrier_idx:
                            continue
                        if ox < bx - 30.0 and ox < -60.0 and abs(oy) < 185.0:
                            if deepest_opp is None or ox < deepest_opp[0]:
                                deepest_opp = (ox, oy)
                    if deepest_opp is not None:
                        tx = min(tx, deepest_opp[0] - 32.0)
                        ty = ty * 0.42 + deepest_opp[1] * 0.58
                    arrive_tau = 6.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.95:
                        want_kick = True

            # =========================================================
            # ROLE 4 & 5: BIELSA WINGERS (OVERLOAD / SWITCH / MAN-PRESS)
            # =========================================================
            else:
                is_top = (slot == wing_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                if is_kickoff:
                    if (kick_sign < 0.0 and is_top) or (kick_sign > 0.0 and not is_top):
                        tx = -16.0
                        ty = lane_sign * 175.0
                    else:
                        tx = -30.0
                        ty = lane_sign * 155.0
                    arrive_tau = 6.0
                elif w_tti <= 13 and w_tti <= best_opp_tti + 2 and bx > 130.0:
                    # Active one-timer reception on open-corner strike vector!
                    w_shot_y, _ = best_goal_aim(w_ix, w_iy, opps, opp_gk, pitch_hw, aim_corner_y)
                    wgx = pitch_hw - w_ix
                    wgy = w_shot_y - w_iy
                    wgl = max(1e-4, math.hypot(wgx, wgy))
                    wsnx, wsny = velocity_compensated_kick_dir(wgx / wgl, wgy / wgl, w_ivx, w_ivy)
                    tx = clamp(w_ix - wsnx * (pr + br * 0.72), -pitch_hw + 20.0, pitch_hw - 20.0)
                    ty = clamp(w_iy - wsny * (pr + br * 0.72), -pitch_hh + 20.0, pitch_hh - 20.0)
                    arrive_tau = 3.2
                elif attack_shot_live:
                    tx = pitch_hw - 122.0
                    ty = lane_sign * 52.0
                    arrive_tau = 4.4
                elif we_have_control:
                    if not ball_on_my_side:
                        if bx > 165.0:
                            tx = clamp(bx + 155.0, 360.0, pitch_hw - 108.0)
                            ty = lane_sign * clamp(118.0 - max(0.0, (bx - 200.0) * 0.25), 42.0, 128.0)
                        else:
                            tx = clamp(bx + 235.0, -70.0, pitch_hw - 120.0)
                            ty = lane_sign * 212.0
                    else:
                        if in_attack_corner:
                            tx = pitch_hw - 180.0
                            ty = lane_sign * 34.0
                        else:
                            tx = clamp(bx + 100.0, -220.0, pitch_hw - 145.0)
                            ty = lane_sign * 208.0
                    arrive_tau = 7.2
                else:
                    # Defensive Box-Edge Cover & Bielsa Man-Oriented Pressing
                    if bx < -200.0 and ball_on_my_side:
                        # Ball deep in our half on our side: shut down cutback & flank double-team!
                        tx = clamp(bx + 55.0, -pitch_hw + 175.0, -100.0)
                        ty = clamp(by * 0.72, -195.0, 195.0)
                    else:
                        mark_target = None
                        best_md = 300.0
                        for oi, (ox, oy, ovx, ovy) in enumerate(opps):
                            if oi == opp_carrier_idx:
                                continue
                            if ox > pitch_hw - 140.0:
                                continue
                            same_half = (oy < 30.0 and is_top) or (oy > -30.0 and not is_top)
                            if same_half:
                                md = math.hypot(ox - px, oy - py)
                                if md < best_md:
                                    best_md = md
                                    mark_target = (ox + ovx * 6.0, oy + ovy * 6.0)

                        if mark_target is not None and bx < 260.0:
                            tx = clamp(mark_target[0] - 32.0, -pitch_hw + 175.0, 260.0)
                            ty = clamp(mark_target[1] * 0.92, -pitch_hh + 45.0, pitch_hh - 45.0)
                        elif ball_on_my_side:
                            tx = clamp(bx - 105.0, -pitch_hw + 185.0, 235.0)
                            ty = clamp(by + lane_sign * 45.0, -pitch_hh + 50.0, pitch_hh - 50.0)
                        else:
                            tx = clamp(bx - 85.0, -pitch_hw + 210.0, 245.0)
                            ty = lane_sign * 125.0
                    arrive_tau = 6.3

                # One-timer finish or clear
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 70)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2:
                            want_kick = True
                        elif vx_a > 1.35 and bx < -140.0:
                            want_kick = True

            # --- Anti-Clumping Teammate Separation ---
            if slot != best_gk:
                sep_x = 0.0
                sep_y = 0.0
                for j in range(team_size):
                    if j == slot:
                        continue
                    mx, my = mates[j][0], mates[j][1]
                    sdx = px - mx
                    sdy = py - my
                    sd = math.hypot(sdx, sdy)
                    min_sep = 50.0 if slot != best_prim else 34.0
                    if 1e-4 < sd < min_sep:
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
    bot = AtleticoLocoBot()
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
