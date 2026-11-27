//! Pure-Rust bot controller interface and baseline bots (`IdleBot`, `ChaserBot`, `GoalieBot`).

use haxball_core::{ObservationSnapshot, PlayerInput, StadiumConfig, Team};

/// Contract implemented by every competing pure-Rust bot team.
pub trait TeamController: Send {
    /// Human-readable team/bot name recorded in replay metadata.
    fn team_name(&self) -> &str;

    /// Optional setup hook called once before match kickoff.
    fn init(&mut self, _team: Team, _config: &StadiumConfig) {}

    /// Called once per 60Hz tick. Writes one `PlayerInput` per player owned by this team.
    fn act(&mut self, state: &ObservationSnapshot, out_inputs: &mut [PlayerInput]);
}

/// Converts a desired movement vector `(dx, dy)` into directional `PlayerInput` bits
/// using a small deadzone to avoid jitter.
fn move_bits_toward(dx: f32, dy: f32, deadzone: f32) -> u8 {
    let mut bits = PlayerInput::NONE;
    if dx < -deadzone {
        bits |= PlayerInput::LEFT;
    } else if dx > deadzone {
        bits |= PlayerInput::RIGHT;
    }
    if dy < -deadzone {
        bits |= PlayerInput::UP;
    } else if dy > deadzone {
        bits |= PlayerInput::DOWN;
    }
    bits
}

/// Baseline bot that never moves or kicks.
pub struct IdleBot;

impl TeamController for IdleBot {
    fn team_name(&self) -> &str {
        "IdleBot"
    }

    fn act(&mut self, _state: &ObservationSnapshot, out_inputs: &mut [PlayerInput]) {
        for slot in out_inputs.iter_mut() {
            *slot = PlayerInput::default();
        }
    }
}

/// Baseline bot that chases the ball and kicks when positioned to drive it toward the opponent's goal.
pub struct ChaserBot {
    team: Team,
    kick_margin: f32,
}

impl ChaserBot {
    pub fn new() -> Self {
        Self {
            team: Team::Red,
            kick_margin: 4.0,
        }
    }
}

impl Default for ChaserBot {
    fn default() -> Self {
        Self::new()
    }
}

/// Computes chasing & goal-aligned striking input for a single player.
fn chaser_player_input(
    state: &ObservationSnapshot,
    player_idx: usize,
    slot_idx: usize,
    attack_dir: f32,
    kick_margin: f32,
) -> PlayerInput {
    let p = &state.players[player_idx];
    let opp_goal_x = attack_dir * state.pitch_half_width;

    // Aim slightly toward a goal corner when the ball is centered to beat a stationary defender
    let target_goal_y = if state.ball.y.abs() < 12.0 {
        if slot_idx.is_multiple_of(2) {
            28.0
        } else {
            -28.0
        }
    } else {
        0.0
    };

    let gx = opp_goal_x - state.ball.x;
    let gy = target_goal_y - state.ball.y;
    let g_len = (gx * gx + gy * gy).sqrt().max(1e-4);
    let aim_nx = gx / g_len;
    let aim_ny = gy / g_len;

    // Ideal strike position slightly behind the ball along the goal-aim line
    let strike_offset = p.radius + state.ball.radius * 0.7;
    let approach_x = state.ball.x - aim_nx * strike_offset;
    let approach_y = state.ball.y - aim_ny * strike_offset;

    let dx_ball = state.ball.x - p.x;
    let dy_ball = state.ball.y - p.y;
    let dist_sq = dx_ball * dx_ball + dy_ball * dy_ball;
    let kick_range = p.radius + state.ball.radius + kick_margin;

    let behind_ball = (state.ball.x - p.x) * attack_dir > -2.0;
    let (tx, ty) = if behind_ball {
        let perp_err = ((p.x - state.ball.x) * (-aim_ny) + (p.y - state.ball.y) * aim_nx).abs();
        if perp_err < 10.0 {
            (state.ball.x, state.ball.y)
        } else {
            (approach_x, approach_y)
        }
    } else {
        let y_offset = if p.y <= state.ball.y { -28.0 } else { 28.0 };
        (approach_x, state.ball.y + y_offset)
    };

    let mut bits = move_bits_toward(tx - p.x, ty - p.y, 2.5);
    if dist_sq <= kick_range * kick_range && (dx_ball * attack_dir) > 0.0 && p.kick_cooldown == 0 {
        bits |= PlayerInput::KICK;
    }
    PlayerInput::new(bits)
}

impl TeamController for ChaserBot {
    fn team_name(&self) -> &str {
        "ChaserBot"
    }

    fn init(&mut self, team: Team, config: &StadiumConfig) {
        self.team = team;
        self.kick_margin = config.kick_margin;
    }

    fn act(&mut self, state: &ObservationSnapshot, out_inputs: &mut [PlayerInput]) {
        let team_size = state.active_players / 2;
        let base_idx = if self.team == Team::Red { 0 } else { team_size };
        let attack_dir = if self.team == Team::Red {
            1.0_f32
        } else {
            -1.0_f32
        };

        for (slot_idx, out) in out_inputs.iter_mut().enumerate().take(team_size) {
            *out = chaser_player_input(
                state,
                base_idx + slot_idx,
                slot_idx,
                attack_dir,
                self.kick_margin,
            );
        }
    }
}

/// Defensive bot: tracks the ball's Y position on the goal line and clears when the ball enters its half.
/// In 2v2, player 0 plays Goalkeeper while player 1 plays Striker.
pub struct GoalieBot {
    team: Team,
    kick_margin: f32,
}

impl GoalieBot {
    pub fn new() -> Self {
        Self {
            team: Team::Red,
            kick_margin: 4.0,
        }
    }
}

impl Default for GoalieBot {
    fn default() -> Self {
        Self::new()
    }
}

impl TeamController for GoalieBot {
    fn team_name(&self) -> &str {
        "GoalieBot"
    }

    fn init(&mut self, team: Team, config: &StadiumConfig) {
        self.team = team;
        self.kick_margin = config.kick_margin;
    }

    fn act(&mut self, state: &ObservationSnapshot, out_inputs: &mut [PlayerInput]) {
        let team_size = state.active_players / 2;
        let base_idx = if self.team == Team::Red { 0 } else { team_size };
        let attack_dir = if self.team == Team::Red {
            1.0_f32
        } else {
            -1.0_f32
        };
        let own_goal_x = -attack_dir * state.pitch_half_width;

        for (slot_idx, out) in out_inputs.iter_mut().enumerate().take(team_size) {
            let player_idx = base_idx + slot_idx;
            if slot_idx > 0 {
                // Non-keeper teammates play as full chasers (e.g., 1 goalie + 2 chasers in 3v3)
                *out =
                    chaser_player_input(state, player_idx, slot_idx, attack_dir, self.kick_margin);
                continue;
            }

            let p = &state.players[player_idx];
            let dx_ball = state.ball.x - p.x;
            let dy_ball = state.ball.y - p.y;
            let dist_sq = dx_ball * dx_ball + dy_ball * dy_ball;
            let kick_range = p.radius + state.ball.radius + self.kick_margin;

            let ball_close_to_goal =
                (state.ball.x - own_goal_x).abs() < state.pitch_half_width * 0.55;

            let (tx, ty) = if !ball_close_to_goal {
                // Hold goal-line position clamped within goal mouth
                let home_x = own_goal_x + attack_dir * (p.radius + 16.0);
                let clamp_y = (state.goal_half_height - p.radius * 0.6).max(10.0);
                let home_y = state.ball.y.clamp(-clamp_y, clamp_y);
                (home_x, home_y)
            } else {
                // Clear: position behind the ball toward opponent goal
                let behind_ball = (state.ball.x - p.x) * attack_dir > -2.0;
                if behind_ball {
                    (state.ball.x, state.ball.y)
                } else {
                    let y_offset = if p.y <= state.ball.y { -28.0 } else { 28.0 };
                    (
                        state.ball.x - attack_dir * (p.radius + state.ball.radius),
                        state.ball.y + y_offset,
                    )
                }
            };

            let mut bits = move_bits_toward(tx - p.x, ty - p.y, 2.5);
            if dist_sq <= kick_range * kick_range
                && (dx_ball * attack_dir) > -1.0
                && p.kick_cooldown == 0
            {
                bits |= PlayerInput::KICK;
            }
            *out = PlayerInput::new(bits);
        }
    }
}

/// Diagnostic bot that intentionally panics on a specific tick to verify panic isolation in `MatchRunner`.
pub struct FaultyBot {
    panic_tick: u32,
}

impl FaultyBot {
    pub fn new(panic_tick: u32) -> Self {
        Self { panic_tick }
    }
}

impl TeamController for FaultyBot {
    fn team_name(&self) -> &str {
        "FaultyBot"
    }

    fn act(&mut self, state: &ObservationSnapshot, out_inputs: &mut [PlayerInput]) {
        if state.tick == self.panic_tick {
            panic!("FaultyBot intentional panic at tick {}", state.tick);
        }
        for slot in out_inputs.iter_mut() {
            *slot = PlayerInput::default();
        }
    }
}

/// Instantiates a built-in bot by name (`idle`, `chaser`, `goalie`, `faulty`).
pub fn create_bot(name: &str) -> Result<Box<dyn TeamController>, String> {
    match name.to_ascii_lowercase().as_str() {
        "idle" | "idlebot" => Ok(Box::new(IdleBot)),
        "chaser" | "chaserbot" => Ok(Box::new(ChaserBot::new())),
        "goalie" | "goaliebot" => Ok(Box::new(GoalieBot::new())),
        "faulty" | "faultybot" => Ok(Box::new(FaultyBot::new(120))),
        other => Err(format!(
            "unknown bot '{other}' (available: idle, chaser, goalie, faulty)"
        )),
    }
}
