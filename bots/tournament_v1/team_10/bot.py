#!/usr/bin/env python3
"""
InterVelascoFS (team_10, v3) — Spanish Futsal 5v5 HaxBall Heuristic Bot for `huge` stadium.
Tactical Identity (Jesús Velasco Blueprint):
  - Defense: Compact 2-2 / 2-1-1 Zonal Box, Disciplined Cierre Rest-Defense,
             Sideline Pressing Traps & Immediate Counter-Press.
  - Offense: 3-1 Pivot Rotation, 1-2 Wall-Passes (Pared), Pre-Aligned One-Timer
             Segundo Palo Far-Post Tap-Ins, Unsaveable-Only Shot Selection & Box Dribble Penetration.
  - Goalkeeper: Angle-Bisector Sweeper-Keeper with Perpendicular Shot Interception & Counter Distribution.
Pure Python stdlib, batched NDJSON stdio protocol.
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
    (UP, 0.0, -1.0),
    (DOWN, 0.0, 1.0),
    (LEFT, -1.0, 0.0),
    (RIGHT, 1.0, 0.0),
    (UP | LEFT, -INV_SQRT2, -INV_SQRT2),
    (UP | RIGHT, INV_SQRT2, -INV_SQRT2),
    (DOWN | LEFT, -INV_SQRT2, INV_SQRT2),
    (DOWN | RIGHT, INV_SQRT2, INV_SQRT2),
)

# Precomputed player kinematics tables for t = 0..56 ticks
MAX_PRED_TICKS = 56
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
) -> int:
    """Physics-exact 8-way PD velocity controller minimizing next-tick velocity error."""
    dx = tx - px
    dy = ty - py
    dist = math.hypot(dx, dy)
    if dist < 1.3 and (pvx * pvx + pvy * pvy) < 0.025:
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
    """Simulate ball forward with damping and wall restitution."""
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
    """Earliest tick t where player can reach traj[t]. Returns (t, bx, by, bvx, bvy)."""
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
    """Simulate a damped ball (with sideline bounces) to see if it crosses target_x."""
    if (target_x > x0 and vx <= 0.12) or (target_x < x0 and vx >= -0.12):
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
    """Return True if post-kick ball velocity threatens our own goal."""
    if vx_after >= -0.15:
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
    """Returns (squared distance from P to segment AB, projection t in [0,1])."""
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
    """Blockage score along segment AB (0.0 = wide open, >=1.0 = blocked)."""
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
    """Unit kick normal u so (bvel + KICK_STRENGTH * u) aligns with (aim_nx, aim_ny)."""
    v_par = bvx * aim_nx + bvy * aim_ny
    v_perp_x = bvx - v_par * aim_nx
    v_perp_y = bvy - v_par * aim_ny

    u_perp_x = -v_perp_x / KICK_STRENGTH
    u_perp_y = -v_perp_y / KICK_STRENGTH
    u_perp_mag = math.hypot(u_perp_x, u_perp_y)
    if u_perp_mag > 0.74:
        scale = 0.74 / u_perp_mag
        u_perp_x *= scale
        u_perp_y *= scale
        u_perp_mag = 0.74

    u_par = math.sqrt(max(0.01, 1.0 - u_perp_mag * u_perp_mag))
    ux = u_par * aim_nx + u_perp_x
    uy = u_par * aim_ny + u_perp_y
    ul = max(1e-6, math.hypot(ux, uy))
    return ux / ul, uy / ul


def evaluate_best_shot_corner(
    ix: float,
    iy: float,
    opps: list[tuple[float, float, float, float]],
    opp_gk: tuple[float, float, float, float],
    pitch_hw: float,
    aim_corner_y: float,
) -> tuple[float, float, float]:
    """Scan 7 goal-mouth targets and pick the hardest-to-save corner.
    Returns (best_y, best_block_score, gk_margin).
    """
    candidates = (
        -aim_corner_y,
        -aim_corner_y * 0.70,
        -aim_corner_y * 0.35,
        0.0,
        aim_corner_y * 0.35,
        aim_corner_y * 0.70,
        aim_corner_y,
    )
    gkx, gky, gkvx, gkvy = opp_gk
    pgky = gky + gkvy * 5.0
    best_y = -aim_corner_y if pgky >= 0.0 else aim_corner_y
    best_cost = 1e9
    best_blk = 1.0
    best_margin = -99.0

    for cy in candidates:
        blk = lane_blocked_score(ix, iy, pitch_hw, cy, opps, 23.0)
        dist_shot = math.hypot(pitch_hw - ix, cy - iy)
        t_flight = dist_shot / 4.8
        gk_reach = 22.0 + t_flight * 1.40
        gk_dy = abs(cy - pgky)
        gk_margin = gk_dy - gk_reach
        gk_pen = max(0.0, -gk_margin / max(30.0, gk_reach)) * 0.90
        corner_bonus = -0.07 * (abs(cy) / max(1.0, aim_corner_y))
        cost = blk + gk_pen + corner_bonus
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
) -> tuple[float, float]:
    """Futsal angle-bisector GK positioning between own goalposts (-pitch_hw, +-goal_hh)."""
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
    if bx < -420.0:
        depth = clamp(21.0 + max(0.0, 220.0 - ball_dist) * 0.08, 20.0, 48.0)
    elif bx < -260.0:
        depth = clamp(24.0 + max(0.0, 260.0 - ball_dist) * 0.11 + (ball_dist - 120.0) * 0.04, 22.0, 58.0)
    else:
        depth = clamp(34.0 + (ball_dist - 240.0) * 0.055, 28.0, 82.0)
    target_x = -pitch_hw + depth

    if bis_x < -1e-3 and bx > target_x:
        s = (target_x - bx) / bis_x
        target_y = by + bis_y * s
    else:
        target_y = by * (depth / max(40.0, ball_dist))

    lead_y = bvy * (5.2 if bvx < -0.5 else 3.8)
    target_y = clamp(target_y + lead_y, -goal_hh + 16.0, goal_hh - 16.0)
    return target_x, target_y


class MatchMemory:
    """Lightweight per-match tactical state & role hysteresis."""

    __slots__ = ("gk_slot", "primary_slot", "last_tick", "kickoff_dir", "lost_ctrl_tick")

    def __init__(self) -> None:
        self.gk_slot: int = 0
        self.primary_slot: int = 1
        self.last_tick: int = -1
        self.kickoff_dir: float = 1.0
        self.lost_ctrl_tick: int = -999


class InterVelascoBot:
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
        return {"type": "ready", "teamName": "InterVelascoFS"}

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

        # Canonical ball state: always attack +X, defend -X
        raw_bx, raw_by, raw_bvx, raw_bvy, br = state["ball"]
        bx = raw_bx * attack_dir
        by = raw_by
        bvx = raw_bvx * attack_dir
        bvy = raw_bvy

        safe_goal_y = goal_hh - GOALPOST_RADIUS - br - 1.5  # 85.5
        aim_corner_y = goal_hh - GOALPOST_RADIUS - br - 7.0  # 80.0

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

        traj = predict_ball_trajectory(bx, by, bvx, bvy, br, pitch_hw, pitch_hh, goal_hh, MAX_PRED_TICKS)

        mate_tti = [compute_tti(m[0], m[1], m[2], m[3], traj, m[4] + br + 2.0) for m in mates]
        opp_tti = [compute_tti(o[0], o[1], o[2], o[3], traj, 15.0 + br + 2.0) for o in opps]
        best_opp_tti = min((t[0] for t in opp_tti), default=99)
        best_mate_tti = min((t[0] for t in mate_tti), default=99)
        we_have_control = best_mate_tti <= best_opp_tti + 3

        # Velasco counter-press window (immediate pressure after losing ball in opp half)
        if we_have_control:
            mem.lost_ctrl_tick = tick
        in_counter_press = (not we_have_control) and (tick - mem.lost_ctrl_tick <= 70) and (bx > 40.0)

        opp_gk = min(opps, key=lambda o: (o[0] - pitch_hw) ** 2 + o[1] ** 2)
        opp_gk_off_line = (opp_gk[0] < pitch_hw - 115.0) or (abs(opp_gk[1]) > goal_hh - 10.0)
        opp_gk_rushing = opp_gk[0] < pitch_hw - 85.0

        # Detect incoming shot on our goal
        shot_threat = False
        shot_t = 99
        shot_y_at_line = by
        for t in range(1, len(traj)):
            tx_b, ty_b, tvx_b, _ = traj[t]
            if tx_b <= -pitch_hw + 36.0 and tvx_b < -0.15 and abs(ty_b) <= goal_hh + 32.0:
                shot_threat = True
                shot_t = t
                shot_y_at_line = ty_b
                break

        # Detect live attacking shot in flight (triggers double rebound-crash by Alas)
        attack_shot_live = (bvx > 1.55) and (bx > 110.0) and (abs(by) < goal_hh + 145.0)

        # --- Dynamic Role Assignment (Velasco 1-1-2-1 / 2-2 hybrid) ---
        # 1. Portero (GK): sticky closest to own goal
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

        # 2. Primary Ball-Winner / Carrier (fast hand-off ONLY on our own forward attacking passes!)
        hyst = 1.3 if (we_have_control and bvx > 1.8 and bx > 120.0) else 2.8
        best_prim = outfield[0] if outfield else 0
        best_prim_score = 1e18
        for i in outfield:
            tti = mate_tti[i][0]
            mx = mates[i][0]
            wrong_side_pen = 4.0 if mx > bx + 18.0 else 0.0
            sc = float(tti) + wrong_side_pen
            if i == mem.primary_slot:
                sc -= hyst
            if sc < best_prim_score:
                best_prim_score = sc
                best_prim = i
        mem.primary_slot = best_prim

        others = [i for i in outfield if i != best_prim]

        # 3. Cierre / Fixo (Disciplined Defensive Anchor — NEVER stranded upfield!)
        cb_slot = -1
        if others:
            cb_anchor_x = clamp(bx - 215.0, -pitch_hw + 145.0, 160.0)
            cb_anchor_y = clamp(by * 0.45, -135.0, 135.0)
            cb_slot = min(
                others,
                key=lambda i: math.hypot(mates[i][0] - cb_anchor_x, mates[i][1] - cb_anchor_y),
            )
            others = [i for i in others if i != cb_slot]

        # 4. Two Alas (Top & Bottom Wingers / Pivô & Segundo Palo Poacher)
        wing_top = -1
        wing_bot = -1
        if len(others) >= 2:
            if mates[others[0]][1] <= mates[others[1]][1]:
                wing_top, wing_bot = others[0], others[1]
            else:
                wing_top, wing_bot = others[1], others[0]
        elif len(others) == 1:
            wing_top = others[0]

        is_kickoff = (abs(bx) < 1.5 and abs(by) < 1.5 and (bvx * bvx + bvy * bvy) < 0.01)
        if is_kickoff and tick % 180 == 0:
            mem.kickoff_dir = -mem.kickoff_dir

        in_attack_corner = (bx > pitch_hw - 190.0) and (abs(by) > goal_hh + 2.0)

        # --- Spanish Futsal Pass Target Finder (Pared + Segundo Palo) ---
        pass_target_slot = -1
        pass_target_pt = (pitch_hw, 0.0)
        best_pass_val = 0.0
        cross_box_tapin = False

        if bx > -pitch_hw * 0.62:
            for i in outfield:
                if i == best_prim:
                    continue
                mx, my, mvx, mvy, _, _ = mates[i]
                min_dx = -195.0 if in_attack_corner else (-55.0 if bx > 350.0 else 45.0)
                if mx < bx + min_dx:
                    continue
                raw_dist = math.hypot(mx - bx, my - by)
                if raw_dist < 82.0 or raw_dist > 590.0:
                    continue
                t_lead = clamp(raw_dist / 4.7, 3.5, 15.0)
                lead_x = clamp(mx + mvx * t_lead, -pitch_hw + 45.0, pitch_hw - 35.0)
                lead_y = clamp(my + mvy * t_lead, -pitch_hh + 35.0, pitch_hh - 35.0)

                blk = lane_blocked_score(bx, by, lead_x, lead_y, opps, 23.5)
                if blk >= 0.56:
                    continue

                recv_opp_d = min((math.hypot(ox - lead_x, oy - lead_y) for ox, oy, _, _ in opps), default=300.0)
                if recv_opp_d < 36.0:
                    continue

                _, min_gblk, gk_marg = evaluate_best_shot_corner(lead_x, lead_y, opps, opp_gk, pitch_hw, aim_corner_y)

                val = (
                    (lead_x - bx) * 0.011
                    - blk * 2.4
                    - min_gblk * 1.15
                    + min(recv_opp_d, 150.0) * 0.008
                    + clamp(gk_marg * 0.015, -0.4, 0.9)
                )
                is_tapin = False
                if in_attack_corner and lead_x > pitch_hw - 290.0 and abs(lead_y) < goal_hh + 40.0:
                    val += 4.2
                    is_tapin = True
                elif (
                    lead_x > 340.0
                    and abs(lead_y) < goal_hh + 42.0
                    and abs(lead_y - opp_gk[1]) > 58.0
                    and (by * lead_y < 0.0 or abs(by - lead_y) > 85.0)
                ):
                    val += 3.5
                    is_tapin = True
                elif lead_x > 300.0 and abs(lead_y) < goal_hh + 58.0 and min_gblk < 0.35:
                    val += 1.6
                # Cross-court switch against compact low blocks (isolates weak-side 1v1!)
                if by * lead_y < 0.0 and abs(by - lead_y) > 135.0 and lead_x > 160.0 and blk < 0.42:
                    val += 1.15

                if val > best_pass_val:
                    best_pass_val = val
                    pass_target_slot = i
                    pass_target_pt = (lead_x, lead_y)
                    cross_box_tapin = is_tapin

        # Precompute GK counter-attack distribution target
        gk_dist_target = None
        if bx < -pitch_hw + 260.0:
            best_gkd_val = 0.0
            for i in outfield:
                mx, my, mvx, mvy, _, _ = mates[i]
                if mx < bx + 135.0 or mx > bx + 560.0:
                    continue
                lx = clamp(mx + mvx * 12.0, -pitch_hw + 80.0, pitch_hw - 60.0)
                ly = clamp(my + mvy * 12.0, -pitch_hh + 40.0, pitch_hh - 40.0)
                blk = lane_blocked_score(bx, by, lx, ly, opps, 25.0)
                if blk < 0.45:
                    v = (lx - bx) * 0.01 - blk * 2.0 + abs(ly) * 0.004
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
            dist_ball = math.hypot(dx_ball, dy_ball)
            can_kick = (dist_ball <= kick_range) and (kick_cd == 0)

            tx, ty = px, py
            arrive_tau = 8.0
            want_kick = False

            # =========================================================
            # ROLE 1: PORTERO (SWEEPER-KEEPER + PERPENDICULAR SAVE)
            # =========================================================
            if slot == best_gk:
                gk_tti, gk_ix, gk_iy, _, _ = mate_tti[slot]
                in_box = (bx < -pitch_hw + 235.0) and (abs(by) < goal_hh + 75.0)
                gk_is_fastest = (gk_tti <= best_mate_tti + 1) and (gk_tti <= best_opp_tti + 2)

                if shot_threat:
                    save_t = max(1, min(shot_t, gk_tti))
                    sx, sy, _, _ = traj[min(save_t, len(traj) - 1)]
                    # Perpendicular block along goal line if shot is fast, else meet it cleanly
                    if gk_tti <= shot_t:
                        tx = clamp(sx, -pitch_hw + 16.0, -pitch_hw + 130.0)
                        ty = clamp(sy, -goal_hh + 14.0, goal_hh - 14.0)
                    else:
                        tx = clamp(px, -pitch_hw + 16.0, -pitch_hw + 55.0)
                        ty = clamp(shot_y_at_line, -goal_hh + 14.0, goal_hh - 14.0)
                    arrive_tau = 2.8
                elif in_box and gk_is_fastest and bx < -pitch_hw + 195.0:
                    if gk_dist_target is not None:
                        gdx = gk_dist_target[0] - gk_ix
                        gdy = gk_dist_target[1] - gk_iy
                        gl = max(1e-4, math.hypot(gdx, gdy))
                        tx = gk_ix - (gdx / gl) * 14.0
                        ty = gk_iy - (gdy / gl) * 14.0
                    else:
                        tx = gk_ix - 13.0
                        ty = gk_iy
                    arrive_tau = 3.8
                else:
                    tx, ty = gk_angle_bisector_pos(bx, by, bvx, bvy, pitch_hw, goal_hh)
                    arrive_tau = 5.2 if (bx < -360.0 and not we_have_control) else 6.2

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.85:
                        want_kick = True

            # =========================================================
            # ROLE 2: PRIMARY (BALL-WINNER / CARRIER / CLINICAL FINISHER)
            # =========================================================
            elif slot == best_prim:
                p_tti, ix, iy, ivx, ivy = mate_tti[slot]
                nearest_opp = min(opps, key=lambda o: (o[0] - bx) ** 2 + (o[1] - by) ** 2)
                opp_close = math.hypot(nearest_opp[0] - bx, nearest_opp[1] - by)

                shot_y, shot_blk, shot_gk_marg = evaluate_best_shot_corner(ix, iy, opps, opp_gk, pitch_hw, aim_corner_y)
                in_def_danger = (bx < -pitch_hw * 0.44) and (best_opp_tti <= p_tti + 10)
                shoot_min_x = 40.0 if opp_gk_off_line else 155.0
                in_shoot_zone = (bx > shoot_min_x) and (abs(by) < goal_hh + 155.0) and (not in_attack_corner)

                if is_kickoff:
                    aim_x = pitch_hw * 0.65
                    aim_y = mem.kickoff_dir * 135.0
                elif in_def_danger:
                    if pass_target_slot != -1 and pass_target_pt[0] > bx + 105.0:
                        aim_x, aim_y = pass_target_pt
                    else:
                        aim_x = bx + 440.0
                        aim_y = clamp(by * 1.05, -pitch_hh + 50.0, pitch_hh - 50.0)
                elif in_attack_corner:
                    if pass_target_slot != -1:
                        aim_x, aim_y = pass_target_pt
                    else:
                        aim_x = pitch_hw - 145.0
                        aim_y = -48.0 if by > 0.0 else 48.0
                elif in_shoot_zone:
                    aim_x, aim_y = pitch_hw, shot_y
                    # Segundo Palo priority when wide or when opp sweeper-keeper rushes out!
                    tapin_min_y = 45.0 if opp_gk_rushing else 58.0
                    if (
                        pass_target_slot != -1
                        and cross_box_tapin
                        and abs(by) > tapin_min_y
                        and not (bx > 530.0 and shot_blk < 0.25 and shot_gk_marg > 15.0)
                    ):
                        aim_x, aim_y = pass_target_pt
                    elif (shot_blk > 0.48 or shot_gk_marg < -10.0) and pass_target_slot != -1 and best_pass_val > 1.15:
                        aim_x, aim_y = pass_target_pt
                elif pass_target_slot != -1 and bx > -290.0 and (opp_close < 138.0 or best_pass_val > 1.60):
                    aim_x, aim_y = pass_target_pt
                else:
                    # Angled 1v1 Futsal Dribble: steer around pressing defender into open space
                    if opp_close < 155.0 and nearest_opp[0] > bx - 10.0 and bx > -100.0:
                        evade_sign = -1.0 if nearest_opp[1] >= by else 1.0
                        aim_x = clamp(bx + 260.0, -200.0, pitch_hw)
                        aim_y = clamp(by + evade_sign * 130.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                    else:
                        aim_x, aim_y = pitch_hw, shot_y * 0.62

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
                    if perp_err < 14.0 and dist_ball < 82.0:
                        tx, ty = ix, iy
                        arrive_tau = 2.9
                    else:
                        tx, ty = app_x, app_y
                        arrive_tau = 3.9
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
                    arrive_tau = 4.1

                tx = clamp(tx, -pitch_hw - 32.0, pitch_hw + 32.0)
                ty = clamp(ty, -pitch_hh - 22.0, pitch_hh + 22.0)

                # --- Physics-Exact Kick Decision ---
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    v_mag = math.hypot(vx_a, vy_a)

                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        # 1. Clinical Direct Shot: don't waste unpressured saveable long shots!
                        hits_goal, y_goal, t_goal = ray_crosses_x(
                            bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68
                        )
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.45:
                            # Punish high sweeper-keeper immediately if lane to open net is clear!
                            open_net_punish = opp_gk_off_line and (
                                lane_blocked_score(bx, by, pitch_hw, y_goal, opps, 20.0) < 0.35
                            )
                            unsaveable_dy = 52.0 + max(0.0, (475.0 - bx) * 0.13)
                            gk_saves_easily = (
                                (not open_net_punish)
                                and (bx < 475.0)
                                and (v_mag < 6.1)
                                and (abs(y_goal - opp_gk[1]) < unsaveable_dy)
                                and (opp_close > 66.0)
                                and (t_goal > 18)
                            )
                            if not gk_saves_easily:
                                want_kick = True

                        # 2. Defensive emergency clear
                        if not want_kick and in_def_danger and vx_a > 1.15:
                            want_kick = True

                        # 3. Scrum / touchline-pin pop-out
                        if (
                            not want_kick
                            and opp_close < 42.0
                            and (bvx * bvx + bvy * bvy) < 0.55
                            and vx_a > 0.65
                        ):
                            want_kick = True

                        # 4. Segundo Palo / Pared Pass / Kickoff / Pressured drive
                        if not want_kick and v_mag > 1.0:
                            cos_align = (vx_a * aim_nx + vy_a * aim_ny) / v_mag
                            pass_cos_thresh = 0.85 if opp_close < 75.0 else 0.89
                            if in_attack_corner and cos_align > 0.83:
                                want_kick = True
                            elif pass_target_slot != -1 and cos_align > pass_cos_thresh:
                                want_kick = True
                            elif bx > 260.0 and cos_align > 0.92 and opp_close < 92.0:
                                want_kick = True
                            elif opp_close < 75.0 and cos_align > 0.80 and vx_a > 0.75:
                                want_kick = True
                            elif is_kickoff and cos_align > 0.82:
                                want_kick = True

            # =========================================================
            # ROLE 3: CIERRE / FIXO (DISCIPLINED VELASCO BOX ANCHOR)
            # =========================================================
            elif slot == cb_slot:
                cb_tti, cb_ix, cb_iy, _, _ = mate_tti[slot]
                if is_kickoff:
                    tx, ty = -215.0, 0.0
                    arrive_tau = 7.5
                elif cb_tti <= 9 and cb_tti <= best_opp_tti + 1 and bx < 165.0:
                    tx, ty = cb_ix - 10.0, cb_iy
                    arrive_tau = 3.5
                elif we_have_control:
                    # Disciplined rest-defense: stay goal-side of any lurking counter-attacker!
                    tx = clamp(bx - 215.0, -pitch_hw + 150.0, 170.0)
                    ty = clamp(by * 0.44, -150.0, 150.0)
                    if bx > 180.0:
                        lurker = None
                        lurker_x = 1e9
                        for ox, oy, _, _ in opps:
                            if ox < bx - 60.0 and ox < 180.0 and ox < lurker_x:
                                lurker_x = ox
                                lurker = (ox, oy)
                        if lurker is not None:
                            tx = min(tx, max(-pitch_hw + 150.0, lurker[0] - 35.0))
                            ty = clamp(ty * 0.55 + lurker[1] * 0.45, -165.0, 165.0)
                    arrive_tau = 7.4
                elif in_counter_press:
                    tx = clamp(bx - 175.0, -pitch_hw + 155.0, 180.0)
                    ty = clamp(by * 0.50, -155.0, 155.0)
                    arrive_tau = 5.5
                else:
                    tx = clamp(bx * 0.64 + (-pitch_hw) * 0.36, -pitch_hw + 135.0, 85.0)
                    ty = clamp(by * 0.60, -175.0, 175.0)
                    most_dangerous_opp = None
                    best_d_x = 1e9
                    for ox, oy, _, _ in opps:
                        if ox < bx - 35.0 and ox < -75.0 and abs(oy) < 175.0:
                            if ox < best_d_x:
                                best_d_x = ox
                                most_dangerous_opp = (ox, oy)
                    if most_dangerous_opp is not None:
                        tx = min(tx, most_dangerous_opp[0] - 28.0)
                        ty = ty * 0.48 + most_dangerous_opp[1] * 0.52
                    arrive_tau = 6.0

                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if (not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh)) and vx_a > 0.95:
                        want_kick = True

            # =========================================================
            # ROLE 4 & 5: ALAS (SEGUNDO PALO ONE-TIMER + BALANCED REST-DEFENSE)
            # =========================================================
            else:
                is_top = (slot == wing_top)
                lane_sign = -1.0 if is_top else 1.0
                ball_on_my_side = (by < 0.0 and is_top) or (by >= 0.0 and not is_top)
                w_tti, w_ix, w_iy, w_ivx, w_ivy = mate_tti[slot]

                if is_kickoff:
                    tx = -22.0
                    ty = lane_sign * 145.0
                    arrive_tau = 6.5
                elif w_tti <= 15 and w_tti <= best_opp_tti + 2 and bx > 95.0:
                    # PRE-ALIGNED VELOCITY-COMPENSATED ONE-TIMER FINISH!
                    w_shot_y, _, _ = evaluate_best_shot_corner(w_ix, w_iy, opps, opp_gk, pitch_hw, aim_corner_y)
                    wgx = pitch_hw - w_ix
                    wgy = w_shot_y - w_iy
                    wgl = max(1e-4, math.hypot(wgx, wgy))
                    wsnx, wsny = velocity_compensated_kick_dir(wgx / wgl, wgy / wgl, w_ivx, w_ivy)
                    tx = w_ix - wsnx * (pr + br * 0.65)
                    ty = w_iy - wsny * (pr + br * 0.65)
                    arrive_tau = 3.0
                elif attack_shot_live:
                    tx = pitch_hw - 122.0
                    ty = lane_sign * 52.0
                    arrive_tau = 4.5
                elif we_have_control:
                    if not ball_on_my_side:
                        # WEAK-SIDE ALA: SEGUNDO PALO (Far-Post Tap-In Run with wide finishing angle!)
                        if bx > 145.0:
                            max_far_x = pitch_hw - 135.0 if bx > 520.0 else pitch_hw - 112.0
                            tx = clamp(bx + 170.0, 355.0, max_far_x)
                            ty = lane_sign * clamp(110.0 - max(0.0, (bx - 205.0) * 0.19), 58.0, 120.0)
                        else:
                            tx = clamp(bx + 225.0, -75.0, pitch_hw - 112.0)
                            ty = lane_sign * 146.0
                    else:
                        # BALL-SIDE ALA: Balanced support / penalty-spot cutback (keeps rest-defense intact!)
                        if in_attack_corner:
                            tx = pitch_hw - 175.0
                            ty = lane_sign * 34.0
                        elif bx > 280.0:
                            tx = clamp(bx + 115.0, 310.0, pitch_hw - 145.0)
                            ty = lane_sign * 155.0
                        else:
                            tx = clamp(bx + 90.0, -220.0, pitch_hw - 155.0)
                            ty = lane_sign * 185.0
                    arrive_tau = 7.4
                else:
                    # VELASCO 2-2 BOX DEFENSE & SIDELINE PRESSING TRAP
                    if ball_on_my_side:
                        if in_counter_press:
                            tx = clamp(bx - 78.0, -pitch_hw + 185.0, 310.0)
                            ty = clamp(by - lane_sign * 35.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                        else:
                            tx = clamp(bx - 108.0, -pitch_hw + 185.0, 230.0)
                            ty = clamp(by * 0.72 + lane_sign * 25.0, -pitch_hh + 55.0, pitch_hh - 55.0)
                    else:
                        if bx < -140.0:
                            # Coiled wide counter-attack outlet to break high presses!
                            tx = clamp(bx + 140.0, -pitch_hw + 255.0, 185.0)
                            ty = lane_sign * 150.0
                        else:
                            tx = clamp(bx - 90.0, -pitch_hw + 210.0, 240.0)
                            ty = lane_sign * 112.0
                    arrive_tau = 6.5

                # One-timer finish or defensive clear
                if can_kick and dist_ball > 1e-4:
                    nx = dx_ball / dist_ball
                    ny = dy_ball / dist_ball
                    vx_a = bvx + KICK_STRENGTH * nx
                    vy_a = bvy + KICK_STRENGTH * ny
                    if not is_kick_own_goal_risk(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, goal_hh):
                        hits_goal, y_goal, _ = ray_crosses_x(bx, by, vx_a, vy_a, pitch_hw, pitch_hh, br, 68)
                        if hits_goal and abs(y_goal) <= safe_goal_y and vx_a > 1.2:
                            want_kick = True
                        elif vx_a > 1.35 and bx < -130.0:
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
    bot = InterVelascoBot()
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
