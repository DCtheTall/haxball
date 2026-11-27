#!/usr/bin/env python3
"""
Team Alpha Heuristic - 5v5 HaxBall Pure Algorithmic/Heuristic Bot
Implements the batched NDJSON stdio protocol (`init` -> `step_batch` -> `reset_matches` -> `shutdown`).
"""

import json
import math
import sys

# Input bitflags
NONE = 0
UP = 1 << 0
DOWN = 1 << 1
LEFT = 1 << 2
RIGHT = 1 << 3
KICK = 1 << 4

# Physics constants (huge stadium defaults, updated on init)
BALL_DAMPING = 0.99
PLAYER_DAMPING = 0.96
PLAYER_ACCEL = 0.1
MAX_PLAYER_SPEED = 2.45
WALL_RESTITUTION = 0.5  # ball_b_coef (0.5) * wall_b_coef (1.0)
TAN_22_5 = 0.41421356237309503
INV_TAN_22_5 = 2.414213562373095


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def move_bits_8dir(dx: float, dy: float, deadzone: float = 2.5) -> int:
    """Optimal 8-directional movement aligned to nearest 45-degree sector."""
    if dx * dx + dy * dy <= deadzone * deadzone:
        return NONE
    ax = abs(dx)
    ay = abs(dy)
    bits = NONE
    if ax > ay * INV_TAN_22_5:
        bits |= RIGHT if dx > 0.0 else LEFT
    elif ay > ax * INV_TAN_22_5:
        bits |= DOWN if dy > 0.0 else UP
    else:
        bits |= RIGHT if dx > 0.0 else LEFT
        bits |= DOWN if dy > 0.0 else UP
    return bits


def steer_to(px: float, py: float, pvx: float, pvy: float, tx: float, ty: float, lead_k: float = 6.0, deadzone: float = 3.0) -> int:
    """Velocity-compensated PD steering to prevent overshoot."""
    ex = tx - (px + pvx * lead_k)
    ey = ty - (py + pvy * lead_k)
    return move_bits_8dir(ex, ey, deadzone)


def predict_ball_trajectory(
    bx: float,
    by: float,
    bvx: float,
    bvy: float,
    br: float,
    pitch_hw: float,
    pitch_hh: float,
    goal_hh: float,
    steps: int = 48,
):
    """
    Simulate ball forward with exact damping and wall restitution.
    Returns (traj, own_goal_tick, own_goal_y) where traj[t] = (x, y, vx, vy).
    """
    traj = [(bx, by, bvx, bvy)]
    x, y, vx, vy = bx, by, bvx, bvy
    max_x = pitch_hw - br
    max_y = pitch_hh - br
    goal_open_y = goal_hh - br + 4.0

    own_goal_tick = -1
    own_goal_y = 0.0

    for t in range(1, steps + 1):
        x += vx
        y += vy
        vx *= BALL_DAMPING
        vy *= BALL_DAMPING

        # Sideline bounce
        if y < -max_y:
            y = -max_y
            if vy < 0.0:
                vy = -vy * WALL_RESTITUTION
        elif y > max_y:
            y = max_y
            if vy > 0.0:
                vy = -vy * WALL_RESTITUTION

        # Endline / Goal check
        if x < -max_x:
            if abs(y) <= goal_open_y:
                if own_goal_tick == -1:
                    own_goal_tick = t
                    own_goal_y = y
            else:
                x = -max_x
                if vx < 0.0:
                    vx = -vx * WALL_RESTITUTION
        elif x > max_x:
            if abs(y) > goal_open_y:
                x = max_x
                if vx > 0.0:
                    vx = -vx * WALL_RESTITUTION

        traj.append((x, y, vx, vy))

    return traj, own_goal_tick, own_goal_y


def estimate_intercept(px: float, py: float, pvx: float, pvy: float, traj, reach: float = 24.0):
    """
    Find earliest tick t in traj where player can reach within `reach` of ball.
    Returns (t_int, ix, iy).
    """
    # Account for initial velocity slightly
    best_t = len(traj) - 1
    bx_end, by_end, _, _ = traj[best_t]
    for t in range(0, len(traj), 2):
        tx, ty, _, _ = traj[t]
        # Approximate player position with momentum decay + acceleration
        # Distance reachable in t ticks: ~ 2.15 * t + initial velocity projection
        dx = tx - px
        dy = ty - py
        dist = math.hypot(dx, dy)
        # Effective distance player can cover in t ticks
        if t == 0:
            if dist <= reach:
                return 0, tx, ty
        else:
            # Momentum bonus along target direction
            if dist > 1e-4:
                v_proj = (pvx * dx + pvy * dy) / dist
            else:
                v_proj = 0.0
            # Ramp-up approximation
            eff_speed = 2.25 if t > 12 else (1.45 + 0.065 * t)
            max_cover = eff_speed * t + max(-15.0, min(25.0, v_proj * min(t, 10) * 0.6)) + reach
            if dist <= max_cover:
                return t, tx, ty
    return best_t + int(math.hypot(bx_end - px, by_end - py) / 2.3), bx_end, by_end


def point_to_segment_dist_sq(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq <= 1e-6:
        dx = px - ax
        dy = py - ay
        return dx * dx + dy * dy
    t = ((px - ax) * abx + (py - ay) * aby) / ab_len_sq
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    cx = ax + abx * t
    cy = ay + aby * t
    dx = px - cx
    dy = py - cy
    return dx * dx + dy * dy


def ray_hits_own_goal(bx: float, by: float, dir_x: float, dir_y: float, pitch_hw: float, goal_hh: float) -> bool:
    """Check if kicking along (dir_x, dir_y) risks sending ball toward own goal."""
    if dir_x >= -0.05:
        return False
    # Distance to own goal line x = -pitch_hw
    t = (-pitch_hw - bx) / dir_x
    if t < 0.0 or t > 650.0:
        return False
    y_at_goal = by + dir_y * t
    return abs(y_at_goal) <= goal_hh + 35.0


def best_shot_target_y(bx: float, by: float, opp_players, pitch_hw: float, goal_hh: float) -> tuple[float, float]:
    """
    Scan candidate Y positions across opponent goal mouth and pick the one with
    the largest clearance from opponent players. Returns (best_y, best_clearance).
    """
    safe_gh = max(20.0, goal_hh - 20.0)
    candidates = (
        -safe_gh,
        -safe_gh * 0.66,
        -safe_gh * 0.33,
        0.0,
        safe_gh * 0.33,
        safe_gh * 0.66,
        safe_gh,
    )
    best_y = 0.0
    best_score = -1e9
    best_clear = 0.0
    gx = pitch_hw

    for cy in candidates:
        min_d = 9999.0
        for op in opp_players:
            ox, oy = op[0], op[1]
            # Only opponents between ball and goal matter
            if ox >= bx - 25.0:
                d = math.sqrt(point_to_segment_dist_sq(ox, oy, bx, by, gx, cy))
                if d < min_d:
                    min_d = d
        # Slight preference for corners away from center when equally clear, and slight penalty for extreme angles
        center_pen = abs(cy - by * 0.15) * 0.05
        score = min(min_d, 95.0) - center_pen
        if score > best_score:
            best_score = score
            best_y = cy
            best_clear = min_d

    return best_y, best_clear


def find_best_pass_target(
    shooter_idx: int,
    bx: float,
    by: float,
    my_players,
    opp_players,
    pitch_hw: float,
):
    """
    Look for an open forward teammate to pass to.
    Returns (target_x, target_y, score) or None.
    """
    best = None
    best_score = 0.0

    for i, mp in enumerate(my_players):
        if i == shooter_idx or i == 0:  # Don't pass to self or GK
            continue
        mx, my, mvx, mvy = mp[0], mp[1], mp[2], mp[3]
        # Lead the receiver slightly
        tx = clamp(mx + mvx * 12.0 + 18.0, -pitch_hw + 60.0, pitch_hw - 45.0)
        ty = clamp(my + mvy * 12.0, -280.0, 280.0)

        dx = tx - bx
        dy = ty - by
        dist = math.hypot(dx, dy)
        # Good passing range: 110 to 460 units, and advancing forward
        if dist < 110.0 or dist > 460.0 or dx < 65.0:
            continue

        # Check lane clearance from opponents
        min_lane_d = 9999.0
        min_recv_d = 9999.0
        for op in opp_players:
            ox, oy = op[0], op[1]
            ld = math.sqrt(point_to_segment_dist_sq(ox, oy, bx, by, tx, ty))
            if ld < min_lane_d:
                min_lane_d = ld
            rd = math.hypot(ox - tx, oy - ty)
            if rd < min_recv_d:
                min_recv_d = rd

        if min_lane_d < 36.0 or min_recv_d < 55.0:
            continue

        # Score: forward progress + openness + central finish potential
        score = dx * 0.8 + min(min_lane_d, 100.0) * 1.2 + min(min_recv_d, 140.0) * 0.8 - abs(ty) * 0.15
        if score > best_score:
            best_score = score
            best = (tx, ty, score)

    return best


class TeamAlphaBot:
    def __init__(self) -> None:
        self.team = 0
        self.team_size = 5
        self.pitch_hw = 750.0
        self.pitch_hh = 320.0
        self.goal_hh = 105.0
        self.kick_margin = 4.0

    def handle_init(self, msg: dict) -> dict:
        self.team = int(msg["team"])
        self.team_size = int(msg["teamSize"])
        self.pitch_hw = float(msg["pitchHalfWidth"])
        self.pitch_hh = float(msg.get("pitchHalfHeight", 320.0))
        self.goal_hh = float(msg["goalHalfHeight"])
        self.kick_margin = float(msg["kickMargin"])
        return {"type": "ready", "teamName": "TeamAlphaHeuristic"}

    def act_for_match(self, state: dict) -> list[int]:
        # Canonical coordinates: own team ALWAYS attacks +X (goal at +pitch_hw), defends -X (goal at -pitch_hw)
        sign = 1.0 if self.team == 0 else -1.0
        phw = self.pitch_hw
        phh = self.pitch_hh
        ghh = self.goal_hh
        ts = self.team_size

        ball = state["ball"]
        bx = ball[0] * sign
        by = ball[1]
        bvx = ball[2] * sign
        bvy = ball[3]
        br = ball[4]

        raw_players = state["players"]
        my_base = 0 if self.team == 0 else ts
        opp_base = ts if self.team == 0 else 0

        # Tuple format: (x, y, vx, vy, radius, kickCooldown)
        my_players = []
        for i in range(ts):
            p = raw_players[my_base + i]
            my_players.append((
                p["x"] * sign,
                p["y"],
                p.get("vx", 0.0) * sign,
                p.get("vy", 0.0),
                p["radius"],
                p["kickCooldown"],
            ))

        opp_players = []
        for i in range(ts):
            p = raw_players[opp_base + i]
            opp_players.append((
                p["x"] * sign,
                p["y"],
                p.get("vx", 0.0) * sign,
                p.get("vy", 0.0),
                p["radius"],
                p["kickCooldown"],
            ))

        # 1. Predict ball trajectory
        traj, own_goal_tick, own_goal_y = predict_ball_trajectory(
            bx, by, bvx, bvy, br, phw, phh, ghh, steps=48
        )

        # 2. Estimate time-to-intercept for all players
        my_ints = [estimate_intercept(p[0], p[1], p[2], p[3], traj) for p in my_players]
        opp_ints = [estimate_intercept(p[0], p[1], p[2], p[3], traj) for p in opp_players]

        min_opp_t = min(oi[0] for oi in opp_ints) if opp_ints else 999
        nearest_opp_ball_d = min(math.hypot(op[0] - bx, op[1] - by) for op in opp_players) if opp_players else 999.0

        # 3. Dynamic Role Assignment (for 5v5, generalizes to any team_size >= 1)
        # Slot 0 is dedicated GK unless team_size == 1
        gk_idx = 0 if ts >= 2 else -1
        outfield = [i for i in range(ts) if i != gk_idx]

        # Pick BALL_1 (primary challenger/carrier) from outfielders
        ball1_idx = -1
        best_b1_cost = 1e9
        for i in outfield:
            t_int, ix, iy = my_ints[i]
            px = my_players[i][0]
            # Slight penalty if player is ahead of the intercept point (wrong-sided)
            wrong_side_pen = 6.0 if px > ix + 18.0 else 0.0
            cost = t_int + wrong_side_pen
            if cost < best_b1_cost:
                best_b1_cost = cost
                ball1_idx = i

        my_best_t = my_ints[ball1_idx][0] if ball1_idx != -1 else 999
        we_have_initiative = my_best_t <= min_opp_t + 3

        rem = [i for i in outfield if i != ball1_idx]

        # Pick DEF_1 (central sweeper/anchor) from remaining outfielders
        def1_idx = -1
        if rem:
            # Ideal sweeper anchor point
            sw_x = clamp(bx - 210.0, -phw + 135.0, 140.0)
            sw_y = clamp(by * 0.45, -140.0, 140.0)
            def1_idx = min(rem, key=lambda i: math.hypot(my_players[i][0] - sw_x, my_players[i][1] - sw_y))
            rem.remove(def1_idx)

        # Remaining outfielders become WING_TOP and WING_BOT (or extra midfielders)
        wing_top_idx = -1
        wing_bot_idx = -1
        if len(rem) >= 2:
            a, b = rem[0], rem[1]
            # Minimize vertical crossing
            if my_players[a][1] <= my_players[b][1]:
                wing_top_idx, wing_bot_idx = a, b
            else:
                wing_top_idx, wing_bot_idx = b, a
        elif len(rem) == 1:
            if my_players[rem[0]][1] <= 0.0:
                wing_top_idx = rem[0]
            else:
                wing_bot_idx = rem[0]

        # Precompute shot target and pass target
        shot_y, shot_clear = best_shot_target_y(bx, by, opp_players, phw, ghh)

        # 4. Compute actions per player
        actions = [NONE] * ts

        for i in range(ts):
            px, py, pvx, pvy, pr, kcd = my_players[i]
            kick_range = pr + br + self.kick_margin
            dx_b = bx - px
            dy_b = by - py
            dist_b = math.hypot(dx_b, dy_b)
            can_kick = (kcd == 0) and (dist_b <= kick_range)

            bits = NONE

            # =========================================================
            # ROLE: GOALKEEPER
            # =========================================================
            if i == gk_idx:
                t_int, ix, iy = my_ints[i]
                # Emergency: shot heading into our goal!
                if own_goal_tick != -1 and own_goal_tick <= 46:
                    # Intercept near goal line
                    tx = -phw + pr + 12.0
                    ty = clamp(own_goal_y, -(ghh - pr * 0.7), ghh - pr * 0.7)
                    # If we can intercept it slightly further out safely, do so
                    if t_int < own_goal_tick and ix < -phw + 220.0 and px <= ix + 6.0:
                        tx, ty = ix - 8.0, iy
                    bits = steer_to(px, py, pvx, pvy, tx, ty, lead_k=4.0, deadzone=2.0)
                # Sweeper-keeper: ball is loose inside our immediate box and GK can win it
                elif bx < -phw + 210.0 and abs(by) < ghh + 75.0 and t_int <= min_opp_t + 2 and (ball1_idx == -1 or t_int + 4 < my_ints[ball1_idx][0]):
                    # Approach from goal-side to clear
                    tx = ix - 16.0
                    ty = iy
                    if px > ix + 4.0:
                        tx = max(-phw + 18.0, ix - 28.0)
                        ty = iy + (26.0 if py >= iy else -26.0)
                    bits = steer_to(px, py, pvx, pvy, tx, ty, lead_k=3.5, deadzone=2.0)
                else:
                    # Angle-bisector positioning along goal arc
                    # Step out slightly when ball is closer and central, stay deeper when ball is far/wide
                    ball_dist_goal = math.hypot(bx + phw, by)
                    depth = clamp(24.0 + max(0.0, 420.0 - ball_dist_goal) * 0.14, 22.0, 72.0)
                    gk_x = -phw + depth
                    # Project line from ball to center of goal (-phw - 15, 0) onto x = gk_x
                    denom = max(40.0, bx - (-phw - 15.0))
                    frac = (gk_x - (-phw - 15.0)) / denom
                    raw_y = by * frac
                    # Also bias slightly toward predicted ball y in 12 ticks
                    b12_x, b12_y, _, _ = traj[min(12, len(traj) - 1)]
                    raw_y2 = b12_y * (gk_x - (-phw - 15.0)) / max(40.0, b12_x - (-phw - 15.0))
                    ty = clamp(0.6 * raw_y + 0.4 * raw_y2, -(ghh - pr - 4.0), ghh - pr - 4.0)
                    bits = steer_to(px, py, pvx, pvy, gk_x, ty, lead_k=7.5, deadzone=3.0)

                # GK kick logic: clear hard whenever safe (never own-goal!)
                if can_kick and dist_b > 1e-4:
                    knx, kny = dx_b / dist_b, dy_b / dist_b
                    if knx > 0.15 and not ray_hits_own_goal(bx, by, knx, kny, phw, ghh):
                        bits |= KICK

            # =========================================================
            # ROLE: PRIMARY BALL CHALLENGER / CARRIER (BALL_1)
            # =========================================================
            elif i == ball1_idx:
                t_int, ix, iy = my_ints[i]
                # Decide intended target for the ball: Shot vs Pass vs Clear vs Dribble
                in_def_zone = bx < -260.0
                in_shot_zone = bx > 180.0
                under_pressure = nearest_opp_ball_d < 115.0

                pass_opt = None
                if not in_shot_zone or shot_clear < 28.0:
                    pass_opt = find_best_pass_target(i, bx, by, my_players, opp_players, phw)

                # Choose aim target (aim_tx, aim_ty) and mode
                if in_def_zone and under_pressure:
                    # Emergency clear upfield & away from center
                    aim_tx = phw
                    aim_ty = (200.0 if by >= 0.0 else -200.0)
                    want_kick = True
                    kick_align_thresh = 0.65
                elif in_shot_zone and (shot_clear >= 26.0 or bx > 460.0):
                    # Shoot at open part of goal!
                    aim_tx = phw
                    aim_ty = shot_y
                    want_kick = True
                    kick_align_thresh = 0.90 if bx < 450.0 else 0.82
                elif pass_opt is not None and (under_pressure or bx < 220.0):
                    # Pass to open forward teammate
                    aim_tx, aim_ty, _ = pass_opt
                    want_kick = True
                    kick_align_thresh = 0.92
                else:
                    # Advance / dribble toward opponent goal (aim slightly toward open side)
                    aim_tx = phw
                    aim_ty = shot_y * 0.7
                    # Kick if opponent is closing fast or we have a clean long shot
                    want_kick = under_pressure or (bx > 300.0 and shot_clear > 40.0)
                    kick_align_thresh = 0.88 if not under_pressure else 0.72

                # Compute approach vector behind intercept point (ix, iy)
                adx = aim_tx - ix
                ady = aim_ty - iy
                alen = max(1e-4, math.hypot(adx, ady))
                anx, any_ = adx / alen, ady / alen

                strike_off = pr + br * 0.75
                app_x = ix - anx * strike_off
                app_y = iy - any_ * strike_off

                # Check if player is goal-side (behind the ball relative to aim direction)
                rel_x = px - ix
                rel_y = py - iy
                along = rel_x * anx + rel_y * any_
                perp = abs(rel_x * (-any_) + rel_y * anx)

                if along < -4.0:
                    # Behind the ball! If aligned, drive straight through ball; else line up on approach
                    if perp < 12.0 and dist_b < 85.0:
                        tx, ty = ix + anx * 6.0, iy + any_ * 6.0
                    else:
                        tx, ty = app_x, app_y
                    bits = steer_to(px, py, pvx, pvy, tx, ty, lead_k=3.0, deadzone=1.5)
                else:
                    # Wrong side of the ball: wrap around cleanly so we don't hit it backward!
                    side = 1.0 if (rel_x * (-any_) + rel_y * anx) >= 0.0 else -1.0
                    # Avoid wrapping into sideline wall
                    wrap_y = iy + side * 40.0
                    if abs(wrap_y) > phh - 24.0:
                        side = -side
                        wrap_y = iy + side * 40.0
                    wrap_x = clamp(ix - anx * 38.0, -phw + 22.0, phw - 22.0)
                    bits = steer_to(px, py, pvx, pvy, wrap_x, wrap_y, lead_k=3.0, deadzone=2.0)

                # Kick decision
                if can_kick and dist_b > 1e-4:
                    knx, kny = dx_b / dist_b, dy_b / dist_b
                    if not ray_hits_own_goal(bx, by, knx, kny, phw, ghh):
                        align = knx * anx + kny * any_
                        # Also check if current kick vector is directly on-target into opp goal!
                        on_goal = False
                        if knx > 0.25 and bx > 150.0:
                            t_g = (phw - bx) / knx
                            y_g = by + kny * t_g
                            if abs(y_g) <= ghh - 16.0:
                                on_goal = True
                        if on_goal or (want_kick and align >= kick_align_thresh):
                            bits |= KICK
                        elif in_def_zone and knx > 0.35 and nearest_opp_ball_d < 85.0:
                            bits |= KICK

            # =========================================================
            # ROLE: CENTRAL SWEEPER / DEFENSIVE ANCHOR (DEF_1)
            # =========================================================
            elif i == def1_idx:
                # Stay goal-side of ball, guarding central lane and ready to step in
                if bx < -120.0:
                    # Defending deep: sit between ball and goal center, guarding dangerous opp striker
                    tx = clamp(bx - 135.0, -phw + 125.0, -180.0)
                    ty = clamp(by * 0.52, -(ghh + 45.0), ghh + 45.0)
                elif we_have_initiative:
                    # Supporting attack from central midfield (ready for recycle or counter-stop)
                    tx = clamp(bx - 210.0, -380.0, 220.0)
                    ty = clamp(by * 0.40, -130.0, 130.0)
                else:
                    # Opponent has ball in midfield/their half: hold central defensive screen
                    tx = clamp(bx - 230.0, -phw + 150.0, 80.0)
                    ty = clamp(by * 0.48, -145.0, 145.0)

                # Repulsion from teammates
                for j, mp in enumerate(my_players):
                    if j == i:
                        continue
                    rx, ry = px - mp[0], py - mp[1]
                    rd = math.hypot(rx, ry)
                    if 1e-3 < rd < 95.0:
                        push = (95.0 - rd) * 0.55
                        tx += (rx / rd) * push
                        ty += (ry / rd) * push

                tx = clamp(tx, -phw + 95.0, phw - 80.0)
                ty = clamp(ty, -phh + 35.0, phh - 35.0)
                bits = steer_to(px, py, pvx, pvy, tx, ty, lead_k=7.0, deadzone=4.0)

                # Opportunistic clear/block if ball comes right to sweeper
                if can_kick and dist_b > 1e-4:
                    knx, kny = dx_b / dist_b, dy_b / dist_b
                    if knx > 0.25 and not ray_hits_own_goal(bx, by, knx, kny, phw, ghh):
                        bits |= KICK

            # =========================================================
            # ROLE: ATTACKING WINGS / SUPPORT MIDFIELDERS
            # =========================================================
            else:
                lane_sign = -1.0 if i == wing_top_idx else 1.0
                if we_have_initiative:
                    # Push up into dangerous passing & tap-in positions
                    if bx > 320.0:
                        # Near opponent box: crash the far/near post for tap-ins & rebounds!
                        tx = clamp(bx + 115.0, 380.0, phw - 65.0)
                        ty = lane_sign * 92.0
                    else:
                        # Midfield / transition: wide passing lane ahead of ball
                        tx = clamp(bx + 210.0, -240.0, phw - 90.0)
                        ty = lane_sign * 175.0
                else:
                    # Defending: drop into half-space to press passing lanes & counter-attack
                    if bx < -200.0:
                        # Ball deep in our half: one wing helps defend edge of box, other stays as outlet
                        if (by < 0.0 and lane_sign < 0.0) or (by >= 0.0 and lane_sign > 0.0):
                            # Ball-side wing: help defend wing/cutback
                            tx = clamp(bx + 70.0, -phw + 170.0, -80.0)
                            ty = lane_sign * 140.0
                        else:
                            # Weak-side wing: counter-attack outlet near midfield
                            tx = clamp(bx + 290.0, -260.0, 120.0)
                            ty = lane_sign * 155.0
                    else:
                        tx = clamp(bx - 30.0, -420.0, 320.0)
                        ty = lane_sign * 165.0

                # Repulsion from teammates
                for j, mp in enumerate(my_players):
                    if j == i:
                        continue
                    rx, ry = px - mp[0], py - mp[1]
                    rd = math.hypot(rx, ry)
                    if 1e-3 < rd < 105.0:
                        push = (105.0 - rd) * 0.6
                        tx += (rx / rd) * push
                        ty += (ry / rd) * push

                tx = clamp(tx, -phw + 60.0, phw - 50.0)
                ty = clamp(ty, -phh + 30.0, phh - 30.0)
                bits = steer_to(px, py, pvx, pvy, tx, ty, lead_k=6.5, deadzone=4.0)

                # Opportunistic one-timer shot or forward touch if ball arrives
                if can_kick and dist_b > 1e-4:
                    knx, kny = dx_b / dist_b, dy_b / dist_b
                    if knx > 0.25 and not ray_hits_own_goal(bx, by, knx, kny, phw, ghh):
                        # Shoot on goal or redirect forward
                        t_g = (phw - bx) / max(0.25, knx)
                        y_g = by + kny * t_g
                        if (bx > 180.0 and abs(y_g) <= ghh - 14.0) or (knx > 0.55 and nearest_opp_ball_d < 110.0):
                            bits |= KICK

            # Mirror LEFT <-> RIGHT back if playing as Blue (team == 1)
            if self.team == 1:
                has_l = bool(bits & LEFT)
                has_r = bool(bits & RIGHT)
                bits &= ~(LEFT | RIGHT)
                if has_l:
                    bits |= RIGHT
                if has_r:
                    bits |= LEFT

            actions[i] = bits

        return actions


def main() -> None:
    bot = TeamAlphaBot()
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
            resp = bot.handle_init(msg)
            stdout.write(dumps(resp) + "\n")
            stdout.flush()
        elif mtype == "reset_matches":
            pass
        elif mtype == "step_batch":
            actions = [
                {
                    "matchId": st["matchId"],
                    "inputs": bot.act_for_match(st),
                }
                for st in msg["states"]
            ]
            stdout.write(
                dumps({"type": "act_batch", "batchSeq": msg["batchSeq"], "actions": actions})
                + "\n"
            )
            stdout.flush()
        elif mtype == "shutdown":
            break


if __name__ == "__main__":
    main()
