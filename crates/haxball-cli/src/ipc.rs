//! 1-process-per-team batched async IPC over `stdin`/`stdout` (NDJSON).
//!
//! Spawns two warm team processes (Red & Blue) and multiplexes `B` parallel matches
//! per tick in a single batched round-trip, fanning out to both processes concurrently.

use std::collections::{HashMap, VecDeque};
use std::io::{BufRead, BufReader, Write};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{self, Receiver, RecvTimeoutError, SyncSender};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use base64::engine::general_purpose::STANDARD as BASE64;
use base64::Engine as _;
use haxball_core::{
    EntityObservation, GamePhase, GameState, ObservationSnapshot, PlayerAttributes, PlayerInput,
    PlayerObservation, SetPieceKind, StadiumConfig, StatWeights, Team, MAX_PLAYERS,
};
use rayon::prelude::*;
use serde::{Deserialize, Serialize};

use crate::bot::{create_bot, TeamController};
use crate::replay::{
    sanitize_jitter, GoalEvent, MatchOutcome, MatchTelemetry, ReplayFile, ReplayKeyframe,
    ReplayMetadata, ReplayPlayerAttributes, ReplayStatWeights, TelemetryAccumulator,
    REPLAY_FORMAT_VERSION,
};

const MAX_STDERR_LINES: usize = 20;

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct IpcPlayer {
    pub id: u8,
    pub team: u8,
    pub x: f32,
    pub y: f32,
    pub vx: f32,
    pub vy: f32,
    pub radius: f32,
    pub is_kicking: bool,
    pub kick_cooldown: u8,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub stamina: Option<f32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub max_stamina: Option<f32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub is_offside_flagged: Option<bool>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub attributes: Option<ReplayPlayerAttributes>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct IpcMatchState {
    pub match_id: usize,
    pub tick: u32,
    pub phase: u8,
    pub scores: [u8; 2],
    /// `[x, y, vx, vy, radius]`
    pub ball: [f32; 5],
    /// Ball angular velocity in `[-1.0, +1.0]` (present when `curve_shots_enabled` is true).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub ball_omega: Option<f32>,
    /// Active outdoor soccer set-piece kind (`1`=ThrowIn, `2`=CornerKick, `3`=GoalKick, `4`=OffsideFreeKick).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub set_piece_kind: Option<u8>,
    /// Active set-piece ball spot `[x, y]` (present when a set piece is active).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub set_piece_spot: Option<[f32; 2]>,
    /// Last team that touched the ball (`0` = Red, `1` = Blue; present when `soccer_rules_enabled`).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub last_touch_team: Option<u8>,
    /// True if the most recent restart kick was offside-exempt (ThrowIn/CornerKick/GoalKick).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub no_offside_restart: Option<bool>,
    /// Slot index (`0..team_size`) restricted to taking the current set piece (e.g. `0` on GoalKick).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub set_piece_kicker_slot: Option<u8>,
    pub players: Vec<IpcPlayer>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct IpcMatchAction {
    pub match_id: usize,
    pub inputs: Vec<u8>,
    /// Optional per-player signed curve requests in `-100..=100` (defaults to 0 if omitted).
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub curves: Vec<i8>,
}

fn default_sprint_accel_mult() -> f32 {
    StadiumConfig::classic().sprint_accel_mult
}

fn default_kick_power_mults() -> [f32; 4] {
    StadiumConfig::classic().kick_power_mults
}

fn default_magnus_coef() -> f32 {
    StadiumConfig::classic().magnus_coef
}

fn default_spin_damping() -> f32 {
    StadiumConfig::classic().spin_damping
}

fn default_kick_spin_carryover() -> f32 {
    StadiumConfig::classic().kick_spin_carryover
}

fn default_max_curve_stamina_cost() -> f32 {
    StadiumConfig::classic().max_curve_stamina_cost
}

fn default_fog_of_stats() -> bool {
    true
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum HostMessage {
    #[serde(rename_all = "camelCase")]
    Init {
        team: u8,
        team_size: usize,
        batch_size: usize,
        pitch_half_width: f32,
        pitch_half_height: f32,
        goal_half_height: f32,
        kick_margin: f32,
        #[serde(default)]
        stamina_kick_enabled: bool,
        #[serde(default)]
        stamina_enabled: bool,
        #[serde(default)]
        variable_kick_enabled: bool,
        #[serde(default)]
        curve_shots_enabled: bool,
        #[serde(default = "default_sprint_accel_mult")]
        sprint_accel_mult: f32,
        #[serde(default = "default_kick_power_mults")]
        kick_power_mults: [f32; 4],
        #[serde(default = "default_magnus_coef")]
        magnus_coef: f32,
        #[serde(default = "default_spin_damping")]
        spin_damping: f32,
        #[serde(default = "default_kick_spin_carryover")]
        kick_spin_carryover: f32,
        #[serde(default = "default_max_curve_stamina_cost")]
        max_curve_stamina_cost: f32,
        #[serde(default)]
        player_stats_enabled: bool,
        #[serde(default = "default_fog_of_stats")]
        fog_of_stats: bool,
        #[serde(default)]
        soccer_rules_enabled: bool,
        #[serde(default)]
        goal_box_depth: f32,
        #[serde(default)]
        goal_box_half_height: f32,
        #[serde(default)]
        set_piece_barrier_radius: f32,
    },
    #[serde(rename_all = "camelCase")]
    StepBatch {
        batch_seq: u64,
        states: Vec<IpcMatchState>,
    },
    #[serde(rename_all = "camelCase")]
    ResetMatches {
        match_ids: Vec<usize>,
    },
    Shutdown,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum BotMessage {
    #[serde(rename_all = "camelCase")]
    Ready {
        team_name: String,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        roster: Option<Vec<ReplayStatWeights>>,
    },
    #[serde(rename_all = "camelCase")]
    ActBatch {
        batch_seq: u64,
        actions: Vec<IpcMatchAction>,
    },
}

/// Splits a command string into `(program, args)` supporting single and double quotes.
pub fn split_command(cmd: &str) -> Result<Vec<String>, String> {
    let mut parts = Vec::new();
    let mut current = String::new();
    let mut in_single = false;
    let mut in_double = false;
    let mut escape = false;

    for ch in cmd.chars() {
        if escape {
            current.push(ch);
            escape = false;
            continue;
        }
        match ch {
            '\\' if !in_single => escape = true,
            '\'' if !in_double => in_single = !in_single,
            '"' if !in_single => in_double = !in_double,
            c if c.is_whitespace() && !in_single && !in_double => {
                if !current.is_empty() {
                    parts.push(std::mem::take(&mut current));
                }
            }
            c => current.push(c),
        }
    }
    if in_single || in_double {
        return Err("unterminated quote in bot command".to_string());
    }
    if !current.is_empty() {
        parts.push(current);
    }
    if parts.is_empty() {
        return Err("bot command is empty".to_string());
    }
    Ok(parts)
}

fn snapshot_to_ipc(
    match_id: usize,
    obs: &ObservationSnapshot,
    include_stamina: bool,
    include_curve: bool,
    include_stats: bool,
    viewer_team: Option<Team>,
    fog_of_stats: bool,
) -> IpcMatchState {
    let players = obs.players[..obs.active_players]
        .iter()
        .map(|p| {
            let show_attrs = include_stats
                && (!fog_of_stats || viewer_team.is_none() || viewer_team == Some(p.team));
            IpcPlayer {
                id: p.id,
                team: if p.team == Team::Red { 0 } else { 1 },
                x: p.x,
                y: p.y,
                vx: p.vx,
                vy: p.vy,
                radius: p.radius,
                is_kicking: p.is_kicking,
                kick_cooldown: p.kick_cooldown,
                stamina: if include_stamina {
                    Some(p.stamina)
                } else {
                    None
                },
                max_stamina: if show_attrs && include_stamina {
                    Some(p.max_stamina)
                } else {
                    None
                },
                is_offside_flagged: if obs.soccer_rules_enabled && p.is_offside_flagged {
                    Some(true)
                } else {
                    None
                },
                attributes: if show_attrs {
                    Some(ReplayPlayerAttributes::from(p.attributes))
                } else {
                    None
                },
            }
        })
        .collect();

    IpcMatchState {
        match_id,
        tick: obs.tick,
        phase: obs.phase as u8,
        scores: obs.scores,
        ball: [
            obs.ball.x,
            obs.ball.y,
            obs.ball.vx,
            obs.ball.vy,
            obs.ball.radius,
        ],
        ball_omega: if include_curve {
            Some(obs.ball.omega)
        } else {
            None
        },
        set_piece_kind: if obs.set_piece_kind != SetPieceKind::None {
            Some(obs.set_piece_kind as u8)
        } else {
            None
        },
        set_piece_spot: if obs.set_piece_kind != SetPieceKind::None {
            Some(obs.set_piece_spot)
        } else {
            None
        },
        last_touch_team: if obs.soccer_rules_enabled {
            obs.last_touch_team.map(|t| t as u8)
        } else {
            None
        },
        no_offside_restart: if obs.soccer_rules_enabled && obs.no_offside_restart {
            Some(true)
        } else {
            None
        },
        set_piece_kicker_slot: if obs.soccer_rules_enabled {
            obs.set_piece_kicker_slot
        } else {
            None
        },
        players,
    }
}

fn ipc_to_snapshot(
    st: &IpcMatchState,
    cfg: &StadiumConfig,
    team_size: usize,
) -> ObservationSnapshot {
    let mut players = [PlayerObservation {
        id: 0,
        team: Team::Red,
        x: 0.0,
        y: 0.0,
        vx: 0.0,
        vy: 0.0,
        radius: cfg.player_radius,
        is_kicking: false,
        kick_cooldown: 0,
        kick_flash: 0,
        stamina: 1.0,
        max_stamina: 1.0,
        last_kick_power: 0,
        stamina_state: 0,
        is_offside_flagged: false,
        attributes: PlayerAttributes::default(),
    }; MAX_PLAYERS];

    let active_players = (team_size * 2).min(MAX_PLAYERS);
    for (idx, p) in st.players.iter().enumerate().take(active_players) {
        let attrs = p
            .attributes
            .map(PlayerAttributes::from)
            .unwrap_or_default();
        players[idx] = PlayerObservation {
            id: p.id,
            team: if p.team == 0 { Team::Red } else { Team::Blue },
            x: p.x,
            y: p.y,
            vx: p.vx,
            vy: p.vy,
            radius: p.radius,
            is_kicking: p.is_kicking,
            kick_cooldown: p.kick_cooldown,
            kick_flash: 0,
            stamina: p.stamina.unwrap_or(1.0),
            max_stamina: p.max_stamina.unwrap_or(attrs.max_stamina),
            last_kick_power: 0,
            stamina_state: 0,
            is_offside_flagged: p.is_offside_flagged.unwrap_or(false),
            attributes: attrs,
        };
    }

    let phase = match st.phase {
        0 => GamePhase::KickoffRed,
        1 => GamePhase::KickoffBlue,
        2 => GamePhase::Playing,
        3 => GamePhase::GoalScored,
        5 => GamePhase::SetPieceRed,
        6 => GamePhase::SetPieceBlue,
        _ => GamePhase::Finished,
    };
    let set_piece_kind = match st.set_piece_kind.unwrap_or(0) {
        1 => SetPieceKind::ThrowIn,
        2 => SetPieceKind::CornerKick,
        3 => SetPieceKind::GoalKick,
        4 => SetPieceKind::OffsideFreeKick,
        _ => SetPieceKind::None,
    };

    ObservationSnapshot {
        tick: st.tick,
        time_remaining_ticks: cfg.match_duration_ticks.saturating_sub(st.tick),
        phase,
        scores: st.scores,
        pitch_half_width: cfg.pitch_half_width,
        pitch_half_height: cfg.pitch_half_height,
        outer_half_width: cfg.outer_half_width,
        outer_half_height: cfg.outer_half_height,
        goal_half_height: cfg.goal_half_height,
        goal_depth: cfg.goal_depth,
        kickoff_radius: cfg.kickoff_radius,
        soccer_rules_enabled: cfg.soccer_rules_enabled,
        goal_box_depth: cfg.goal_box_depth,
        goal_box_half_height: cfg.goal_box_half_height,
        set_piece_kind,
        set_piece_spot: st.set_piece_spot.unwrap_or([0.0, 0.0]),
        set_piece_barrier_radius: cfg.set_piece_barrier_radius,
        last_touch_team: st.last_touch_team.map(|t| if t == 0 { Team::Red } else { Team::Blue }),
        no_offside_restart: st.no_offside_restart.unwrap_or(false),
        set_piece_kicker_slot: st.set_piece_kicker_slot,
        ball: EntityObservation {
            x: st.ball[0],
            y: st.ball[1],
            vx: st.ball[2],
            vy: st.ball[3],
            radius: st.ball[4],
            omega: st.ball_omega.unwrap_or(0.0),
        },
        active_players,
        players,
    }
}

/// Manages one warm external bot team process over NDJSON `stdin`/`stdout`.
/// Uses a non-blocking bounded writer thread so a hung bot can never deadlock the host.
/// Automatically sends `shutdown`, kills, and reaps the child process on `Drop`.
pub struct BatchedProcessTeam {
    pub team_name: String,
    pub roster: Vec<StatWeights>,
    child: Child,
    stdin_tx: Option<SyncSender<String>>,
    rx: Receiver<Result<BotMessage, String>>,
    stderr_tail: Arc<Mutex<VecDeque<String>>>,
}

impl BatchedProcessTeam {
    pub fn spawn(
        cmd_str: &str,
        team: Team,
        team_size: usize,
        batch_size: usize,
        cfg: &StadiumConfig,
        init_timeout: Duration,
    ) -> Result<Self, String> {
        let parts = split_command(cmd_str)?;
        let mut child = Command::new(&parts[0])
            .args(&parts[1..])
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .map_err(|e| format!("failed to spawn bot '{}': {e}", cmd_str))?;

        let mut stdin = child
            .stdin
            .take()
            .ok_or_else(|| "failed to open bot stdin".to_string())?;
        let stdout = child
            .stdout
            .take()
            .ok_or_else(|| "failed to open bot stdout".to_string())?;
        let stderr = child
            .stderr
            .take()
            .ok_or_else(|| "failed to open bot stderr".to_string())?;

        // Bounded writer thread prevents OS pipe backpressure from ever blocking the host
        let (stdin_tx, stdin_rx) = mpsc::sync_channel::<String>(4);
        thread::spawn(move || {
            for line in stdin_rx {
                if stdin
                    .write_all(line.as_bytes())
                    .and_then(|_| stdin.write_all(b"\n"))
                    .and_then(|_| stdin.flush())
                    .is_err()
                {
                    break;
                }
            }
        });

        let (tx, rx) = mpsc::channel();
        thread::spawn(move || {
            let mut reader = BufReader::new(stdout);
            let mut line = String::new();
            loop {
                line.clear();
                match reader.read_line(&mut line) {
                    Ok(0) => break, // EOF
                    Ok(_) => {
                        let trimmed = line.trim();
                        if trimmed.is_empty() {
                            continue;
                        }
                        let parsed = serde_json::from_str::<BotMessage>(trimmed)
                            .map_err(|e| format!("invalid bot JSON: {e}"));
                        if tx.send(parsed).is_err() {
                            break;
                        }
                    }
                    Err(e) => {
                        let _ = tx.send(Err(format!("bot stdout read error: {e}")));
                        break;
                    }
                }
            }
        });

        let stderr_tail = Arc::new(Mutex::new(VecDeque::with_capacity(MAX_STDERR_LINES)));
        let stderr_clone = Arc::clone(&stderr_tail);
        thread::spawn(move || {
            let reader = BufReader::new(stderr);
            for line in reader.lines().map_while(Result::ok) {
                if let Ok(mut buf) = stderr_clone.lock() {
                    if buf.len() >= MAX_STDERR_LINES {
                        buf.pop_front();
                    }
                    buf.push_back(line);
                }
            }
        });

        let mut proc = Self {
            team_name: parts[0].clone(),
            roster: vec![StatWeights::default(); team_size],
            child,
            stdin_tx: Some(stdin_tx),
            rx,
            stderr_tail,
        };

        let init_msg = HostMessage::Init {
            team: if team == Team::Red { 0 } else { 1 },
            team_size,
            batch_size,
            pitch_half_width: cfg.pitch_half_width,
            pitch_half_height: cfg.pitch_half_height,
            goal_half_height: cfg.goal_half_height,
            kick_margin: cfg.kick_margin,
            stamina_kick_enabled: cfg.stamina_kick_enabled,
            stamina_enabled: cfg.stamina_enabled,
            variable_kick_enabled: cfg.variable_kick_enabled,
            curve_shots_enabled: cfg.curve_shots_enabled,
            sprint_accel_mult: cfg.sprint_accel_mult,
            kick_power_mults: cfg.kick_power_mults,
            magnus_coef: cfg.magnus_coef,
            spin_damping: cfg.spin_damping,
            kick_spin_carryover: cfg.kick_spin_carryover,
            max_curve_stamina_cost: cfg.max_curve_stamina_cost,
            player_stats_enabled: cfg.player_stats_enabled,
            fog_of_stats: cfg.fog_of_stats,
            soccer_rules_enabled: cfg.soccer_rules_enabled,
            goal_box_depth: cfg.goal_box_depth,
            goal_box_half_height: cfg.goal_box_half_height,
            set_piece_barrier_radius: cfg.set_piece_barrier_radius,
        };
        proc.send_msg(&init_msg)?;

        match proc.rx.recv_timeout(init_timeout) {
            Ok(Ok(BotMessage::Ready { team_name, roster })) => {
                if !team_name.trim().is_empty() {
                    proc.team_name = team_name;
                }
                if cfg.player_stats_enabled {
                    let features = cfg.active_stat_features();
                    if let Some(raw_roster) = roster {
                        for (slot, w) in raw_roster.into_iter().take(team_size).enumerate() {
                            proc.roster[slot] =
                                StatWeights::from(w).normalized_for_features(features);
                        }
                    }
                }
                Ok(proc)
            }
            Ok(Ok(other)) => Err(format!(
                "expected 'ready' handshake from bot '{}', got {:?}",
                cmd_str, other
            )),
            Ok(Err(e)) => Err(format!(
                "bot '{}' handshake parse error: {e} (stderr: {})",
                cmd_str,
                proc.stderr_summary()
            )),
            Err(_) => Err(format!(
                "bot '{}' timed out during init handshake (stderr: {})",
                cmd_str,
                proc.stderr_summary()
            )),
        }
    }

    pub fn send_msg(&mut self, msg: &HostMessage) -> Result<(), String> {
        let tx = self
            .stdin_tx
            .as_ref()
            .ok_or_else(|| "bot stdin closed".to_string())?;
        let line =
            serde_json::to_string(msg).map_err(|e| format!("failed to serialize host msg: {e}"))?;
        tx.try_send(line)
            .map_err(|e| format!("bot stdin queue backpressure/closed: {e}"))
    }

    /// Waits until `deadline` for an `ActBatch` matching `expected_seq`, discarding stale responses.
    pub fn recv_act_batch_until(
        &self,
        expected_seq: u64,
        deadline: Instant,
    ) -> Result<HashMap<usize, (Vec<u8>, Vec<i8>)>, String> {
        loop {
            let now = Instant::now();
            if now >= deadline {
                return Err("batch timeout".to_string());
            }
            let remaining = deadline - now;
            match self.rx.recv_timeout(remaining) {
                Ok(Ok(BotMessage::ActBatch { batch_seq, actions })) => {
                    if batch_seq < expected_seq {
                        // Discard stale late response from an earlier tick
                        continue;
                    }
                    if batch_seq > expected_seq {
                        return Err(format!(
                            "out-of-order batch_seq {batch_seq} (expected {expected_seq})"
                        ));
                    }
                    let mut map = HashMap::with_capacity(actions.len());
                    for a in actions {
                        map.insert(a.match_id, (a.inputs, a.curves));
                    }
                    return Ok(map);
                }
                Ok(Ok(_)) => continue,
                Ok(Err(e)) => return Err(e),
                Err(RecvTimeoutError::Timeout) => return Err("batch timeout".to_string()),
                Err(RecvTimeoutError::Disconnected) => {
                    return Err(format!(
                        "bot process disconnected (stderr: {})",
                        self.stderr_summary()
                    ));
                }
            }
        }
    }

    pub fn stderr_summary(&self) -> String {
        self.stderr_tail
            .lock()
            .map(|b| b.iter().cloned().collect::<Vec<_>>().join(" | "))
            .unwrap_or_default()
    }
}

impl Drop for BatchedProcessTeam {
    fn drop(&mut self) {
        let _ = self.send_msg(&HostMessage::Shutdown);
        self.stdin_tx.take();
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

/// Options for running multiple matches concurrently across 2 warm team processes.
#[derive(Clone, Debug)]
pub struct BatchedIpcOptions {
    pub seeds: Vec<u64>,
    pub batch_size: usize,
    pub team_size: usize,
    pub preset: String,
    pub max_ticks: Option<u32>,
    pub score_limit: Option<u8>,
    pub kickoff_jitter: f32,
    pub stamina_kick_enabled: bool,
    pub stamina_enabled: bool,
    pub variable_kick_enabled: bool,
    pub curve_shots_enabled: bool,
    pub player_stats_enabled: bool,
    pub fog_of_stats: bool,
    pub soccer_rules_enabled: bool,
    pub keyframe_interval: u32,
    pub record_replays: bool,
    pub tick_timeout_ms: u64,
    pub init_timeout_ms: u64,
}

struct ActiveMatchSlot {
    match_id: usize,
    seed: u64,
    state: GameState,
    raw_inputs: Vec<u8>,
    raw_curves: Vec<u8>,
    keyframes: Vec<ReplayKeyframe>,
    goal_events: Vec<GoalEvent>,
    prev_scores: [u8; 2],
    telemetry: TelemetryAccumulator,
    red_faults: u32,
    blue_faults: u32,
    started_at: Instant,
}

/// Runs `opts.seeds.len()` matches in parallel batches of `opts.batch_size` using 2 warm team processes.
pub fn run_batched_ipc_matches(
    red_cmd: &str,
    blue_cmd: &str,
    opts: &BatchedIpcOptions,
) -> Result<(String, String, Vec<MatchOutcome>), String> {
    if opts.seeds.is_empty() {
        return Err("at least one seed is required".to_string());
    }
    if !(1..=MAX_PLAYERS / 2).contains(&opts.team_size) {
        return Err(format!(
            "invalid team_size {} (must be 1..={})",
            opts.team_size,
            MAX_PLAYERS / 2
        ));
    }
    let batch_size = opts.batch_size.max(1).min(opts.seeds.len());
    let mut cfg = StadiumConfig::from_preset(&opts.preset);
    if let Some(max_ticks) = opts.max_ticks {
        cfg.match_duration_ticks = max_ticks;
    }
    if let Some(score_limit) = opts.score_limit {
        cfg.score_limit = score_limit;
    }
    cfg.kickoff_jitter = sanitize_jitter(opts.kickoff_jitter);
    cfg.stamina_kick_enabled = opts.stamina_kick_enabled;
    cfg.stamina_enabled = opts.stamina_enabled;
    cfg.variable_kick_enabled = opts.variable_kick_enabled;
    cfg.curve_shots_enabled = opts.curve_shots_enabled;
    cfg.player_stats_enabled = opts.player_stats_enabled;
    cfg.fog_of_stats = opts.fog_of_stats;
    if opts.soccer_rules_enabled {
        cfg.soccer_rules_enabled = true;
    }
    cfg.sync_feature_flags();

    let hard_tick_cap = if cfg.match_duration_ticks > 0 {
        cfg.match_duration_ticks
    } else {
        36_000
    };
    let kf_interval = opts.keyframe_interval.max(1);
    let init_timeout = Duration::from_millis(opts.init_timeout_ms.max(500));
    let tick_timeout = Duration::from_millis(opts.tick_timeout_ms.max(1));

    let mut red = BatchedProcessTeam::spawn(
        red_cmd,
        Team::Red,
        opts.team_size,
        batch_size,
        &cfg,
        init_timeout,
    )?;
    let mut blue = BatchedProcessTeam::spawn(
        blue_cmd,
        Team::Blue,
        opts.team_size,
        batch_size,
        &cfg,
        init_timeout,
    )?;

    let red_name = red.team_name.clone();
    let blue_name = blue.team_name.clone();
    let red_roster = red.roster.clone();
    let blue_roster = blue.roster.clone();

    let mut outcomes = Vec::with_capacity(opts.seeds.len());
    let mut batch_seq = 0u64;

    for chunk in opts.seeds.chunks(batch_size) {
        let mut slots: Vec<ActiveMatchSlot> = chunk
            .iter()
            .enumerate()
            .map(|(match_id, &seed)| {
                let mut state = GameState::with_config(seed, opts.team_size, cfg);
                if cfg.player_stats_enabled {
                    state.set_team_stat_weights(Team::Red, &red_roster);
                    state.set_team_stat_weights(Team::Blue, &blue_roster);
                }
                let mut keyframes = Vec::new();
                if opts.record_replays {
                    keyframes.push(ReplayKeyframe {
                        tick: 0,
                        state_b64: BASE64.encode(state.to_bytes()),
                    });
                }
                ActiveMatchSlot {
                    match_id,
                    seed,
                    state,
                    raw_inputs: Vec::new(),
                    raw_curves: Vec::new(),
                    keyframes,
                    goal_events: Vec::new(),
                    prev_scores: [0, 0],
                    telemetry: TelemetryAccumulator::default(),
                    red_faults: 0,
                    blue_faults: 0,
                    started_at: Instant::now(),
                }
            })
            .collect();

        let reset_ids: Vec<usize> = slots.iter().map(|s| s.match_id).collect();
        let reset_msg = HostMessage::ResetMatches {
            match_ids: reset_ids,
        };
        let _ = red.send_msg(&reset_msg);
        let _ = blue.send_msg(&reset_msg);

        loop {
            let active_indices: Vec<usize> = slots
                .iter()
                .enumerate()
                .filter(|(_, s)| {
                    s.state.phase != GamePhase::Finished && s.state.tick < hard_tick_cap
                })
                .map(|(idx, _)| idx)
                .collect();

            if active_indices.is_empty() {
                break;
            }

            batch_seq += 1;
            let obs_list: Vec<(usize, ObservationSnapshot)> = active_indices
                .iter()
                .map(|&idx| (slots[idx].match_id, slots[idx].state.observe()))
                .collect();

            // Fan out to both team processes concurrently under one shared tick deadline.
            // When player_stats_enabled && fog_of_stats, each team only receives its own attributes.
            let deadline = Instant::now() + tick_timeout;
            let (red_send_ok, blue_send_ok) = if cfg.player_stats_enabled && cfg.fog_of_stats {
                let red_msg = HostMessage::StepBatch {
                    batch_seq,
                    states: obs_list
                        .iter()
                        .map(|(mid, obs)| {
                            snapshot_to_ipc(
                                *mid,
                                obs,
                                cfg.stamina_enabled,
                                cfg.curve_shots_enabled,
                                true,
                                Some(Team::Red),
                                true,
                            )
                        })
                        .collect(),
                };
                let blue_msg = HostMessage::StepBatch {
                    batch_seq,
                    states: obs_list
                        .iter()
                        .map(|(mid, obs)| {
                            snapshot_to_ipc(
                                *mid,
                                obs,
                                cfg.stamina_enabled,
                                cfg.curve_shots_enabled,
                                true,
                                Some(Team::Blue),
                                true,
                            )
                        })
                        .collect(),
                };
                (red.send_msg(&red_msg).is_ok(), blue.send_msg(&blue_msg).is_ok())
            } else {
                let msg = HostMessage::StepBatch {
                    batch_seq,
                    states: obs_list
                        .iter()
                        .map(|(mid, obs)| {
                            snapshot_to_ipc(
                                *mid,
                                obs,
                                cfg.stamina_enabled,
                                cfg.curve_shots_enabled,
                                cfg.player_stats_enabled,
                                None,
                                false,
                            )
                        })
                        .collect(),
                };
                (red.send_msg(&msg).is_ok(), blue.send_msg(&msg).is_ok())
            };

            let red_map = if red_send_ok {
                red.recv_act_batch_until(batch_seq, deadline).ok()
            } else {
                None
            };
            let blue_map = if blue_send_ok {
                blue.recv_act_batch_until(batch_seq, deadline).ok()
            } else {
                None
            };

            // Step all active matches in parallel via Rayon
            let team_size = opts.team_size;
            let active_players = team_size * 2;
            let record_replays = opts.record_replays;

            slots.par_iter_mut().for_each(|slot| {
                if slot.state.phase == GamePhase::Finished || slot.state.tick >= hard_tick_cap {
                    return;
                }

                let mut tick_inputs = [PlayerInput::default(); MAX_PLAYERS];

                match &red_map {
                    Some(map) => {
                        if let Some((inps, curves)) = map.get(&slot.match_id) {
                            for (i, &b) in inps.iter().take(team_size).enumerate() {
                                let c = curves.get(i).copied().unwrap_or(0);
                                tick_inputs[i] = PlayerInput::with_curve(b, c);
                            }
                        } else {
                            slot.red_faults += 1;
                        }
                    }
                    None => slot.red_faults += 1,
                }

                match &blue_map {
                    Some(map) => {
                        if let Some((inps, curves)) = map.get(&slot.match_id) {
                            for (i, &b) in inps.iter().take(team_size).enumerate() {
                                let c = curves.get(i).copied().unwrap_or(0);
                                tick_inputs[team_size + i] = PlayerInput::with_curve(b, c);
                            }
                        } else {
                            slot.blue_faults += 1;
                        }
                    }
                    None => slot.blue_faults += 1,
                }

                if record_replays {
                    for inp in tick_inputs.iter().take(active_players) {
                        slot.raw_inputs.push(inp.buttons);
                        if cfg.curve_shots_enabled {
                            slot.raw_curves.push(inp.kick_curve as u8);
                        }
                    }
                }

                slot.state.step(&tick_inputs[..active_players]);
                slot.telemetry.observe_tick(&slot.state);

                if slot.state.scores[0] > slot.prev_scores[0] {
                    slot.goal_events.push(GoalEvent {
                        tick: slot.state.tick,
                        team: 0,
                        scores: slot.state.scores,
                    });
                    slot.prev_scores = slot.state.scores;
                } else if slot.state.scores[1] > slot.prev_scores[1] {
                    slot.goal_events.push(GoalEvent {
                        tick: slot.state.tick,
                        team: 1,
                        scores: slot.state.scores,
                    });
                    slot.prev_scores = slot.state.scores;
                }

                if record_replays && slot.state.tick.is_multiple_of(kf_interval) {
                    slot.keyframes.push(ReplayKeyframe {
                        tick: slot.state.tick,
                        state_b64: BASE64.encode(slot.state.to_bytes()),
                    });
                }
            });
        }

        for slot in slots {
            let elapsed_ms = slot.started_at.elapsed().as_secs_f64() * 1000.0;
            let final_state_hash = format!("{:016x}", slot.state.state_hash());

            let telemetry = MatchTelemetry {
                seed: slot.seed,
                red_team: red_name.clone(),
                blue_team: blue_name.clone(),
                final_score: slot.state.scores,
                total_ticks: slot.state.tick,
                red_possession_ticks: slot.telemetry.red_possession_ticks,
                blue_possession_ticks: slot.telemetry.blue_possession_ticks,
                red_kicks: slot.telemetry.red_kicks,
                blue_kicks: slot.telemetry.blue_kicks,
                red_half_ticks: slot.telemetry.red_half_ticks,
                blue_half_ticks: slot.telemetry.blue_half_ticks,
                avg_ball_x: slot.telemetry.avg_ball_x(),
                red_faults: slot.red_faults,
                blue_faults: slot.blue_faults,
                elapsed_ms,
                final_state_hash: final_state_hash.clone(),
            };

            let replay = if opts.record_replays {
                Some(ReplayFile {
                    metadata: ReplayMetadata {
                        version: REPLAY_FORMAT_VERSION,
                        seed: slot.seed,
                        stadium_preset: opts.preset.clone(),
                        team_size: opts.team_size,
                        match_duration_ticks: cfg.match_duration_ticks,
                        score_limit: cfg.score_limit,
                        kickoff_jitter: cfg.kickoff_jitter,
                        stamina_kick_enabled: cfg.stamina_kick_enabled,
                        stamina_enabled: cfg.stamina_enabled,
                        variable_kick_enabled: cfg.variable_kick_enabled,
                        curve_shots_enabled: cfg.curve_shots_enabled,
                        player_stats_enabled: cfg.player_stats_enabled,
                        soccer_rules_enabled: cfg.soccer_rules_enabled,
                        player_stat_weights: if cfg.player_stats_enabled {
                            let active = opts.team_size * 2;
                            Some(
                                slot.state.player_stat_weights[..active]
                                    .iter()
                                    .copied()
                                    .map(ReplayStatWeights::from)
                                    .collect(),
                            )
                        } else {
                            None
                        },
                        red_team: red_name.clone(),
                        blue_team: blue_name.clone(),
                        final_score: slot.state.scores,
                        total_ticks: slot.state.tick,
                        goal_events: slot.goal_events,
                        final_state_hash,
                        keyframe_interval: kf_interval,
                        elapsed_ms,
                        red_faults: slot.red_faults,
                        blue_faults: slot.blue_faults,
                    },
                    inputs_b64: BASE64.encode(&slot.raw_inputs),
                    curves_b64: if cfg.curve_shots_enabled {
                        Some(BASE64.encode(&slot.raw_curves))
                    } else {
                        None
                    },
                    keyframes: slot.keyframes,
                })
            } else {
                None
            };

            outcomes.push(MatchOutcome { telemetry, replay });
        }
    }

    Ok((red_name, blue_name, outcomes))
}

/// Runs any built-in Rust bot (`idle`, `chaser`, `goalie`, `faulty`) as an external batched-IPC team process.
pub fn serve_builtin_bot_stdio(bot_name: &str) -> Result<(), String> {
    // Validate bot name immediately
    let probe = create_bot(bot_name)?;
    let display_name = probe.team_name().to_string();
    drop(probe);

    let stdin = std::io::stdin();
    let stdout = std::io::stdout();
    let mut out = std::io::BufWriter::new(stdout.lock());

    let mut team = Team::Red;
    let mut team_size = 1usize;
    let mut cfg = StadiumConfig::classic();
    let mut controllers: HashMap<usize, Box<dyn TeamController>> = HashMap::new();

    for line_res in stdin.lock().lines() {
        let line = line_res.map_err(|e| format!("stdin read error: {e}"))?;
        let trimmed = line.trim();
        if trimmed.is_empty() {
            continue;
        }
        let msg: HostMessage =
            serde_json::from_str(trimmed).map_err(|e| format!("invalid host message: {e}"))?;

        match msg {
            HostMessage::Init {
                team: t,
                team_size: ts,
                batch_size: _,
                pitch_half_width,
                pitch_half_height,
                goal_half_height,
                kick_margin,
                stamina_kick_enabled,
                stamina_enabled,
                variable_kick_enabled,
                curve_shots_enabled,
                sprint_accel_mult,
                kick_power_mults,
                magnus_coef,
                spin_damping,
                kick_spin_carryover,
                max_curve_stamina_cost,
                player_stats_enabled,
                fog_of_stats,
                soccer_rules_enabled,
                goal_box_depth,
                goal_box_half_height,
                set_piece_barrier_radius,
            } => {
                team = if t == 0 { Team::Red } else { Team::Blue };
                team_size = ts.clamp(1, MAX_PLAYERS / 2);
                cfg.pitch_half_width = pitch_half_width;
                cfg.pitch_half_height = pitch_half_height;
                cfg.goal_half_height = goal_half_height;
                cfg.kick_margin = kick_margin;
                cfg.stamina_kick_enabled = stamina_kick_enabled;
                cfg.stamina_enabled = stamina_enabled;
                cfg.variable_kick_enabled = variable_kick_enabled;
                cfg.curve_shots_enabled = curve_shots_enabled;
                cfg.player_stats_enabled = player_stats_enabled;
                cfg.fog_of_stats = fog_of_stats;
                cfg.soccer_rules_enabled = soccer_rules_enabled;
                if goal_box_depth > 0.0 {
                    cfg.goal_box_depth = goal_box_depth;
                }
                if goal_box_half_height > 0.0 {
                    cfg.goal_box_half_height = goal_box_half_height;
                }
                if set_piece_barrier_radius > 0.0 {
                    cfg.set_piece_barrier_radius = set_piece_barrier_radius;
                }
                cfg.sync_feature_flags();
                cfg.sprint_accel_mult = sprint_accel_mult;
                cfg.kick_power_mults = kick_power_mults;
                cfg.magnus_coef = magnus_coef;
                cfg.spin_damping = spin_damping;
                cfg.kick_spin_carryover = kick_spin_carryover;
                cfg.max_curve_stamina_cost = max_curve_stamina_cost;
                controllers.clear();

                let reply = BotMessage::Ready {
                    team_name: display_name.clone(),
                    roster: None,
                };
                serde_json::to_writer(&mut out, &reply)
                    .map_err(|e| format!("stdout serialize error: {e}"))?;
                out.write_all(b"\n")
                    .and_then(|_| out.flush())
                    .map_err(|e| format!("stdout write error: {e}"))?;
            }
            HostMessage::ResetMatches { match_ids } => {
                for id in match_ids {
                    let mut c = create_bot(bot_name)?;
                    c.init(team, &cfg);
                    controllers.insert(id, c);
                }
            }
            HostMessage::StepBatch { batch_seq, states } => {
                let mut actions = Vec::with_capacity(states.len());
                let mut buf = [PlayerInput::default(); MAX_PLAYERS / 2];

                for st in &states {
                    let ctrl = controllers.entry(st.match_id).or_insert_with(|| {
                        let mut c = create_bot(bot_name).expect("validated bot");
                        c.init(team, &cfg);
                        c
                    });
                    let obs = ipc_to_snapshot(st, &cfg, team_size);
                    for slot in buf.iter_mut().take(team_size) {
                        *slot = PlayerInput::default();
                    }
                    ctrl.act(&obs, &mut buf[..team_size]);
                    actions.push(IpcMatchAction {
                        match_id: st.match_id,
                        inputs: buf[..team_size].iter().map(|p| p.buttons).collect(),
                        curves: if cfg.curve_shots_enabled {
                            buf[..team_size].iter().map(|p| p.kick_curve).collect()
                        } else {
                            Vec::new()
                        },
                    });
                }

                let reply = BotMessage::ActBatch { batch_seq, actions };
                serde_json::to_writer(&mut out, &reply)
                    .map_err(|e| format!("stdout serialize error: {e}"))?;
                out.write_all(b"\n")
                    .and_then(|_| out.flush())
                    .map_err(|e| format!("stdout write error: {e}"))?;
            }
            HostMessage::Shutdown => break,
        }
    }

    Ok(())
}
