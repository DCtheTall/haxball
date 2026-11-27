#!/usr/bin/env python3
"""
Albion Bait FC (team_09, v4) — 5v5 HaxBall Pure Heuristic Controller for `huge` stadium.
Tactical Philosophy:
  - Roberto De Zerbi's Bait-the-Press & Artificial Transitions (including sideline wall-bank passes!)
  - Futsal Third-Man Far-Post Poaching, Cutback Layoffs, Rebound Spill-Zone Crashing & One-Touch Finishing
  - Unsaveable-Corner Multi-Ray Finishing (GK reach-time kinematics)
  - Adaptive 1-2-1 Diamond Press <-> Compact 2-2 Box Low Block with Far-Post Marking & Cover-Step
  - Exact-Trajectory Shot-Intercept & Angle-Cutting Sweeper-GK
Implements batched NDJSON stdio protocol (`init` -> `step_batch` -> `reset_matches` -> `shutdown`).
"""

from __future__ import annotations

import json
import math
import sys

# Action bitflags
NONE = 0
UP = 1 << 0
DOWN = 1 << 1
LEFT = 1 << 2
RIGHT = 1 << 3
KICK = 1 << 4

# HaxBall `huge` physics constants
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

# Precomputed exact player kinematic reach tables for t = 0..55 ticks
MAX_PRED_TICKS = 55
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
    arrive_tau: float = 8.2,
    max_speed: float = 2.47,
) -> int:
    """Velocity-matching 8-way PD steering controller with zero overshoot."""
    dx = tx - px
    dy = ty - py
    dist = math.hypot(dx, dy)
    if dist < 1.3 and (pvx * pvx + pvy * pvy) < 0.03:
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
    """Simulate ball forward with exact damping and wall restitution."""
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
    reach_bonus: float = 27.0,
) -> tuple[int, float, float, float, float]:
    """Earliest tick t where player can reach ball trajectory."""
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
    return max(n, int(dist / 2.25) + 4), last_x, last_y, last_vx, last_vy


def ray_crosses_x(
    x0: float,
    y0: float,
    vx: float,
    vy: float,
    target_x: float,
    pitch_hh: float,
    br: float = 10.0,
    max_ticks: int = 65,
) -> tuple[bool, float, int]:
    """Simulate a damped ball (with sideline bounces) to check if it crosses target_x."""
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
    hits, y_cross, _ = ray_crosses_x(bx, by, vx_after, vy_after, -pitch_hw + 12.0, pitch_hh, 10.0, 60)
    if hits and abs(y_cross) <= goal_hh + 38.0:
        return True
    if bx < -pitch_hw + 235.0 and vx_after < -1.05 and abs(by) < goal_hh + 78.0:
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
    block = 0.0
    for ox, oy, ovx, ovy in opps:
        pox = ox + ovx * 4.2
        poy = oy + ovy * 4.2
        d2, t = segment_point_dist_sq(ax, ay, bx, by, pox, poy)
        if 0.04 < t < 0.98:
            eff_r = corridor_r + t * 22.0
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
) -> tuple[float, float, float, bool]:
    """Scan 7 targets across opponent goal mouth, prioritizing unsaveable corners."""
    gx = pitch_hw
    flight_t = clamp((gx - bx) / 5.3, 3.0, 24.0)
    gk_y_pred = clamp(opp_gk[1] + opp_gk[3] * min(flight_t, 9.0), -aim_corner_y, aim_corner_y)
    gk_reach = 24.0 + flight_t * 1.12

    best_y = 0.0
    best_score = -1e9
    best_block = 99.0
    best_gk_gap = 0.0
    best_unsaveable = False

    for i in range(7):
        frac = -1.0 + (2.0 / 6.0) * i
        cy = frac * aim_corner_y
        blk = lane_blocked_score(bx, by, gx, cy, opps, 24.0)
        gk_gap = abs(cy - gk_y_pred)
        unsaveable = (gk_gap > gk_reach) and (blk < 0.35)
        score = (
            min(gk_gap, 135.0) * 0.022
            - blk * 2.25
            + abs(frac) * 0.25
            + (1.8 if unsaveable else 0.0)
        )
        if score > best_score:
            best_score = score
            best_y = cy
            best_block = blk
            best_gk_gap = gk_gap
            best_unsaveable = unsaveable
    return best_y, best_block, best_gk_gap, best_unsaveable


def gk_angle_bisector_pos(
    bx: float,
    by: float,
    bvy: float,
    pitch_hw: float,
    goal_hh: float,
    high_pressure_on_ball: bool,
) -> tuple[float, float]:
    """Futsal GK angle-bisector positioning between own goalposts."""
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

    ball_dist = math.hypot(bx - (-pitch_hw), by)
    if bx < -280.0:
        depth = clamp(24.0 + (ball_dist - 115.0) * 0.08, 22.0, 58.0)
        if high_pressure_on_ball and bx > -540.0:
            depth = min(64.0, depth + 6.0)
    else:
        depth = clamp(36.0 + (ball_dist - 240.0) * 0.06, 30.0, 88.0)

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


class AlbionBaitBot:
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
        return {"type": "ready", "teamName": "Albion Bait FC"}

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
        aim_corner_y = goal_hh - GOALPOST_RADIUS - br - 7.5  # 79.5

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

        opp_gk = min(opps, key=lambda o: (o[0] - pitch_hw) ** 2 + o[1] ** 2)

        traj = predict_ball_trajectory(bx, by, bvx, bvy, br, pitch_hw, pitch_hh, goal_hh, MAX_PRED_TICKS)

        mate_tti = [compute_tti(m[0], m[1], m[2], m[3], traj, m[4] + br + 2.0) for m in mates]
        opp_tti = [compute_tti(o[0], o[1], o[2], o[3], traj, 15.0 + br + 2.0) for o in opps]
        best_opp_tti = min(t[0] for t in opp_tti)
        best_mate_tti = min(t[0] for t in mate_tti)
        we_have_control = best_mate_tti <= best_opp_tti + 3

        # Exact trajectory check for incoming shot threat on our goal
        shot_threat = False
        shot_t = 99
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= -pitch_hw + 38.0 and tvx_b < -0.18 and abs(ty_b) <= goal_hh + 30.0:
                shot_threat = True
                shot_t = t
                break

        attack_shot_live = (bvx > 1.8) and (bx > 170.0) and (abs(by) < goal_hh + 135.0)
        is_kickoff = (abs(bx) < 2.0 and abs(by) < 2.0 and (bvx * bvx + bvy * bvy) < 0.02)
        in_attack_corner = (bx > pitch_hw - 175.0) and (abs(by) > goal_hh + 10.0)

        # --- Dynamic Role Assignment with Hysteresis ---
        gk_slot = 0
        best_gk_score = 1e18
        for i in range(team_size):
            mx, my = mates[i][0], mates[i][1]
            sc = math.hypot(mx - (-pitch_hw + 35.0), my * 1.15)
            if i == mem.gk_slot:
                sc -= 145.0
            if sc < best_gk_score:
                best_gk_score = sc
                gk_slot = i
        mem.gk_slot = gk_slot

        outfield = [i for i in range(team_size) if i != gk_slot]

        best_prim = outfield[0]
        best_prim_score = 1e18
        for i in outfield:
            tti = mate_tti[i][0]
            mx = mates[i][0]
            wrong_side_pen = 3.5 if mx > bx + 20.0 else 0.0
            sc = float(tti) + wrong_side_pen
            if i == mem.primary_slot:
                sc -= 2.8
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        # Fixo (Anchor / Rest Defense)
        fixo_anchor_x = clamp(bx - 210.0, -pitch_hw + 150.0, 165.0)
        fixo_anchor_y = clamp(by * 0.44, -135.0, 135.0)
        fixo_slot = min(
            others,
            key=lambda i: math.hypot(mates[i][0] - fixo_anchor_x, mates[i][1] - fixo_anchor_y),
        )
        rem2 = [i for i in others if i != fixo_slot]

        if len(rem2) >= 2:
            if mates[rem2[0]][1] <= mates[rem2[1]][1]:
                wing_top, wing_bot = rem2[0], rem2[1]
            else:
                wing_top, wing_bot = rem2[1], rem2[0]
        else:
            wing_top = rem2[0] if rem2 else fixo_slot
            wing_bot = rem2[-1] if rem2 else fixo_slot

        # Detect dangerous unmarked far-post runner when defending our half
        far_post_threat = None
        if (not we_have_control) and bx < -60.0:
            best_tx = -250.0
            for ox, oy, ovx, ovy in opps:
                if ox < best_tx and math.hypot(ox - bx, oy - by) > 75.0:
                    if (oy * by <= 0.0) or abs(oy) < goal_hh + 30.0:
                        best_tx = ox
                        far_post_threat = (ox, oy, ovx, ovy)

        prim_dist_ball = math.hypot(mates[best_prim][0] - bx, mates[best_prim][1] - by)
        high_pressure_on_ball = prim_dist_ball < 72.0
        prim_beaten = mates[best_prim][0] > bx + 28.0

        # --- De Zerbi & Futsal Pass / Cross-Box / Wall-Bank Finder ---
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        best_pass_val = 0.0
        cross_box_tapin = False

        if bx > -pitch_hw * 0.62:
            wall_max_y = pitch_hh - br
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _ = mates[i]
                min_dx = -175.0 if in_attack_corner else (-20.0 if bx > 330.0 else 50.0)
                if mx < bx + min_dx:
                    continue
                raw_dist = math.hypot(mx - bx, my - by)
                if raw_dist < 90.0 or raw_dist > 575.0:
                    continue
                t_lead = clamp(raw_dist / 4.5, 4.0, 16.0)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 50.0, pitch_hw - 35.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 34.0, pitch_hh - 34.0)

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps, 24.5)
                use_pt = (lead_x, lead_y)
                is_wall_bank = False

                # If direct lane is blocked near the touchline, check a Futsal Wall-Bank Pass!
                if blk >= 0.62 and (lead_x - bx) > 90.0 and (by * lead_y > 0.0) and abs(by) > 100.0:
                    wy = wall_max_y if by > 0.0 else -wall_max_y
                    d1 = abs(wy - by)
                    d2 = abs(wy - lead_y)
                    denom = d1 + d2 * 2.0  # accounts for 0.5 wall restitution
                    if denom > 15.0:
                        t_hit = d1 / denom
                        bank_x = bx + (lead_x - bx) * t_hit
                        b1 = lane_blocked_score(bx, by, bank_x, wy, opps, 22.0)
                        b2 = lane_blocked_score(bank_x, wy, lead_x, lead_y, opps, 22.0)
                        if b1 + b2 < 0.48:
                            blk = b1 + b2 + 0.12
                            use_pt = (bank_x, wy)
                            is_wall_bank = True

                if blk >= 0.62:
                    continue

                _, min_gblk, rec_gk_gap, _ = best_goal_aim(lead_x, lead_y, opps, opp_gk, pitch_hw, aim_corner_y)
                min_opp_rec = min(math.hypot(o[0] - lead_x, o[1] - lead_y) for o in opps)

                val = (lead_x - bx) * 0.0115 - blk * 2.4 - min_gblk * 0.95
                if (by * lead_y < 0.0) and abs(by - lead_y) > 135.0 and min_opp_rec > 65.0:
                    val += 0.70  # Switch of play bonus
                if is_wall_bank:
                    val += 0.25  # Bypass pressing defender cleanly!

                is_tapin = False
                if not is_wall_bank:
                    if in_attack_corner and lead_x > pitch_hw - 265.0 and abs(lead_y) < goal_hh + 35.0:
                        val += 3.6
                        is_tapin = True
                    elif (
                        lead_x > 375.0
                        and abs(lead_y) < goal_hh + 40.0
                        and abs(lead_y - opp_gk[1]) > 68.0
                        and rec_gk_gap > 38.0
                    ):
                        val += 2.8
                        is_tapin = True
                    elif lead_x > 325.0 and abs(lead_y) < goal_hh + 55.0:
                        val += 1.4

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = use_pt
                    cross_box_tapin = is_tapin

        # --- Compute Per-Player Actions ---
        out = [NONE] * team_size

        for slot in range(team_size):
            px, py, pvx, pvy, pr, kick_cd = mates[slot]
            kick_range = pr + br + kick_margin
            dx_ball = bx - px
            dy_ball = by - py
            dist_ball = math.hypot(dx_ball, dy_ball)
            can_kick = (kick_cd == 0) and (dist_ball <= kick_range)

            tx, ty = px, py
            arrive_tau = 8.2
            want_kick = False

            # =========================================================
            # ROLE 1: GOALKEEPER / SWEEPER-DISTRIBUTOR
            # =========================================================
            if slot == gk_slot:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_box = (bx < -pitch_hw + 225.0) and (abs(by) < goal_hh + 78.0)
                gk_is_fastest = (gk_tti <= best_mate_tti + 1) and (gk_tti <= best_opp_tti + 2)

                if shot_threat:
                    save_t = max(1, min(shot_t, gk_tti))
                    sx, sy, _, _ = traj[min(save_t, len(traj) - 1)]
                    tx = clamp(sx, -pitch_hw + 16.0, -pitch_hw + 145.0)
                    ty = clamp(sy, -goal_hh + 14.0, goal_hh - 14.0)
                    arrive_tau = 3.2
                elif in_box and gk_is_fastest and bx < -pitch_hw + 185.0:
                    tx = gk_ix - 12.0
                    ty = gk_iy
                    arrive_tau = 3.8
                else:
                    tx, ty = gk_angle_bisector_pos(bx, by, bvy, pitch_hw, goal_hh, high_pressure_on_ball)
                    arrive_tau = 6.2

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.85:
                        want_kick = True

            # =========================================================
            # ROLE 2: PRIMARY BALL CARRIER / PRESSER (De Zerbi Engine)
            # =========================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                opp_close = min(math.hypot(o[0] - bx, o[1] - by) for o in opps)

                in_def_danger = (bx < -pitch_hw * 0.44) and (best_opp_tti <= p_tti + 10)
                in_shoot_zone = (bx > 180.0) and (abs(by) < goal_hh + 150.0) and (not in_attack_corner)

                aim_x, aim_y = pitch_hw, 0.0
                if is_kickoff:
                    # Angled diagonal kickoff to avoid dead-center collision & feed advancing wing
                    aim_x = pitch_hw * 0.65
                    aim_y = -115.0 if ((match_id + tick // 120) % 2 == 0) else 115.0
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 105.0:
                        aim_x, aim_y = pass_target_pt
                    else:
                        aim_x = bx + 420.0
                        aim_y = clamp(by * 0.95, -pitch_hh + 55.0, pitch_hh - 55.0)
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                    else:
                        aim_x = pitch_hw - 150.0
                        aim_y = -36.0 if by > 0.0 else 36.0
                elif in_shoot_zone:
                    shot_y, shot_blk, shot_gk_gap, shot_unsaveable = best_goal_aim(
                        ix, iy, opps, opp_gk, pitch_hw, aim_corner_y
                    )
                    # Cross-box square ball to wide-open far-post striker beats contested shots!
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and abs(by) > 70.0
                        and not shot_unsaveable
                    ):
                        aim_x, aim_y = pass_target_pt
                    elif (not shot_unsaveable) and (shot_blk > 0.56 or shot_gk_gap < 34.0) and pass_target_slot != -1 and best_pass_val > 1.2:
                        aim_x, aim_y = pass_target_pt
                    else:
                        aim_x, aim_y = pitch_hw, shot_y
                elif pass_target_slot != -1 and bx > -270.0 and (opp_close < 125.0 or best_pass_val > 1.72):
                    aim_x, aim_y = pass_target_pt
                else:
                    shot_y, _, _, _ = best_goal_aim(ix, iy, opps, opp_gk, pitch_hw, aim_corner_y)
                    aim_x, aim_y = pitch_hw, shot_y * 0.55

                gx = aim_x - ix
                gy = aim_y - iy
                g_len = max(1e-4, math.hypot(gx, gy))
                aim_nx, aim_ny = gx / g_len, gy / g_len

                strike_nx, strike_ny = velocity_compensated_kick_dir(aim_nx, aim_ny, ivx, ivy)
                strike_dist = pr + br * 0.72
                app_x = ix - strike_nx * strike_dist
                app_y = iy - strike_ny * strike_dist

                behind_ball = (ix - px) * strike_nx + (iy - py) * strike_ny
                perp_err = abs((px - ix) * (-strike_ny) + (py - iy) * strike_nx)

                if behind_ball > -4.0:
                    if perp_err < 14.0 and dist_ball < 80.0:
                        tx, ty = ix, iy
                        arrive_tau = 3.0
                    else:
                        tx, ty = app_x, app_y
                        arrive_tau = 4.1
                else:
                    side_sign = -1.0 if py < iy else 1.0
                    if abs(py - iy) < 8.0:
                        side_sign = -1.0 if iy > 0.0 else 1.0
                    arc_r = pr + br + 18.0
                    tx = ix - strike_nx * (strike_dist + 12.0) - strike_ny * (side_sign * arc_r)
                    ty = iy - strike_ny * (strike_dist + 12.0) + strike_nx * (side_sign * arc_r)
                    arrive_tau = 4.4

                tx = clamp(tx, -pitch_hw - 35.0, pitch_hw + 35.0)
                ty = clamp(ty, -pitch_hh - 25.0, pitch_hh + 25.0)

                # --- Physics-Based Kick Decision ---
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    v_mag = math.hypot(vx_a, vy_a)

                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        # 1. Direct shot on opponent goal (checking GK intercept window)
                        hits_g, y_g, t_g = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                        if hits_g and abs(y_g) <= safe_goal_y and vx_a > 1.45:
                            gk_y_t = opp_gk[1] + opp_gk[3] * min(t_g, 8)
                            gk_straight = (bx < 430.0) and (abs(y_g - gk_y_t) < 38.0) and (opp_close > 65.0)
                            if not gk_straight:
                                want_kick = True

                        # 2. Defensive emergency clear
                        if not want_kick and in_def_danger and vx_a > 1.15:
                            want_kick = True

                        # 3. Scrum / wall-pin pop-out
                        if not want_kick and opp_close < 42.0 and (bvx * bvx + bvy * bvy) < 0.5 and vx_a > 0.7:
                            want_kick = True

                        # 4. Cutback / Pass / Wall-Bank / Forward drive under pressure
                        if not want_kick and v_mag > 1.0:
                            cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                            if in_attack_corner and cos_align > 0.84:
                                want_kick = True
                            elif pass_target_slot != -1 and cos_align > 0.89:
                                want_kick = True
                            elif bx > 460.0 and abs(by) < 135.0 and opp_close < 75.0 and cos_align > 0.88:
                                want_kick = True
                            elif bx > 260.0 and cos_align > 0.93 and opp_close < 92.0:
                                want_kick = True
                            elif opp_close < 75.0 and cos_align > 0.80 and vx_a > 0.8:
                                want_kick = True
                            elif is_kickoff and cos_align > 0.84:
                                want_kick = True

            # =========================================================
            # ROLE 3: FIXO / ANCHOR (Rest Defense + Sweeper + Cover-Step)
            # =========================================================
            elif slot == fixo_slot:
                f_tti, f_ix, f_iy, _, _ = mate_tti[slot]
                if is_kickoff:
                    tx, ty = -215.0, 0.0
                    arrive_tau = 7.8
                elif (f_tti <= 9 and f_tti <= best_opp_tti + 1 and bx < 150.0) or (
                    (not we_have_control) and prim_beaten and bx < -180.0 and f_tti <= 14
                ):
                    # Cover-step: immediately challenge if loose ball OR primary got beaten!
                    tx, ty = f_ix - 10.0, f_iy
                    arrive_tau = 3.5
                elif we_have_control:
                    tx = clamp(bx - 210.0, -pitch_hw + 155.0, 185.0)
                    ty = clamp(by * 0.44, -150.0, 150.0)
                    arrive_tau = 7.8
                else:
                    tx = clamp(bx * 0.64 + (-pitch_hw) * 0.36, -pitch_hw + 135.0, 85.0)
                    ty = clamp(by * 0.60, -175.0, 175.0)
                    for ox, oy, _, _ in opps:
                        if ox < bx - 40.0 and ox < -85.0 and abs(oy) < 175.0:
                            tx = min(tx, ox - 30.0)
                            ty = ty * 0.48 + oy * 0.52
                            break
                    arrive_tau = 6.2

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 1.0:
                        want_kick = True

            # =========================================================
            # ROLE 4 & 5: ALAS (Third-Man Far-Post Poacher + Cutback Link)
            # =========================================================
            else:
                is_top = (slot == wing_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                if is_kickoff:
                    tx = -14.0
                    ty = lane_sign * 145.0
                    arrive_tau = 6.5
                elif w_tti <= 10 and w_tti <= best_opp_tti + 1 and bx > 110.0:
                    # One-touch redirection aligned to unsaveable open corner!
                    shot_y, _, _, _ = best_goal_aim(w_ix, w_iy, opps, opp_gk, pitch_hw, aim_corner_y)
                    gx = pitch_hw - w_ix
                    gy = shot_y - w_iy
                    gl = max(1e-4, math.hypot(gx, gy))
                    snx, sny = velocity_compensated_kick_dir(gx / gl, gy / gl, w_ivx, w_ivy)
                    sdist = pr + br * 0.68
                    tx = w_ix - snx * sdist
                    ty = w_iy - sny * sdist
                    arrive_tau = 3.2
                elif attack_shot_live:
                    if not ball_on_my_side:
                        tx = pitch_hw - 112.0
                        ty = lane_sign * 54.0
                    else:
                        tx = pitch_hw - 155.0
                        ty = lane_sign * 26.0
                    arrive_tau = 4.6
                elif we_have_control:
                    if not ball_on_my_side:
                        if bx > 150.0:
                            tx = clamp(bx + 165.0, 355.0, pitch_hw - 106.0)
                            ty = lane_sign * clamp(114.0 - max(0.0, (bx - 210.0) * 0.24), 44.0, 124.0)
                        else:
                            tx = clamp(bx + 225.0, -75.0, pitch_hw - 115.0)
                            ty = lane_sign * 165.0
                    else:
                        if in_attack_corner:
                            tx = pitch_hw - 175.0
                            ty = lane_sign * 30.0
                        elif bx > 410.0:
                            tx = clamp(bx - 55.0, 290.0, pitch_hw - 190.0)
                            ty = lane_sign * 105.0
                        else:
                            tx = clamp(bx + 80.0, -220.0, pitch_hw - 155.0)
                            ty = lane_sign * 195.0
                    arrive_tau = 7.8
                else:
                    if ball_on_my_side:
                        tx = clamp(bx - 105.0, -pitch_hw + 185.0, 230.0)
                        ty = clamp(by + lane_sign * 42.0, -pitch_hh + 52.0, pitch_hh - 52.0)
                    else:
                        if far_post_threat is not None and (far_post_threat[1] * lane_sign > -25.0):
                            tx = clamp(far_post_threat[0] - 26.0, -pitch_hw + 125.0, 180.0)
                            ty = clamp(far_post_threat[1] * 0.90, -goal_hh - 55.0, goal_hh + 55.0)
                        else:
                            tx = clamp(bx - 95.0, -pitch_hw + 205.0, 240.0)
                            ty = lane_sign * 112.0
                    arrive_tau = 6.6

                # One-timer finish or emergency clear
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_g, y_g, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 65)
                        if hits_g and abs(y_g) <= safe_goal_y and vx_a > 1.2:
                            want_kick = True
                        elif vx_a > 1.4 and bx < -140.0:
                            want_kick = True

            # --- Anti-Clumping Teammate Separation ---
            if slot != gk_slot:
                sep_x = 0.0
                sep_y = 0.0
                min_sep = 48.0 if slot != best_prim else 34.0
                for j in range(team_size):
                    if j == slot:
                        continue
                    mx, my = mates[j][0], mates[j][1]
                    sdx = px - mx
                    sdy = py - my
                    sd = math.hypot(sdx, sdy)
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
    bot = AlbionBaitBot()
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
