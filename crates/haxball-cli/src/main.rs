//! Headless Rust CLI for running HaxBall bot matches and round-robin tournaments.

mod bot;
mod ipc;
mod replay;
mod video;

use std::collections::BTreeMap;
use std::fs;
use std::path::PathBuf;
use std::time::Instant;

use clap::{Parser, Subcommand};
use haxball_core::MAX_PLAYERS;
use rayon::prelude::*;
use serde::Serialize;

use crate::bot::create_bot;
use crate::ipc::{run_batched_ipc_matches, serve_builtin_bot_stdio, BatchedIpcOptions};
use crate::replay::{
    run_match, run_match_with_telemetry, verify_replay, MatchOptions, MatchTelemetry, ReplayFile,
    SaveReplayPolicy,
};
use crate::video::{export_replay_to_mp4_with_camera, CameraMode};

fn validate_team_size(team_size: usize) -> Result<usize, String> {
    if !(1..=MAX_PLAYERS / 2).contains(&team_size) {
        return Err(format!(
            "invalid --team-size {team_size} (must be 1..={})",
            MAX_PLAYERS / 2
        ));
    }
    Ok(team_size)
}

fn normalize_preset(preset: &str) -> Result<String, String> {
    match preset.to_ascii_lowercase().as_str() {
        "classic" => Ok("classic".to_string()),
        "big" => Ok("big".to_string()),
        "huge" => Ok("huge".to_string()),
        "soccer" | "11v11" | "full" => Ok("soccer".to_string()),
        other => Err(format!(
            "unknown --preset '{other}' (available: classic, big, huge, soccer)"
        )),
    }
}

#[derive(Parser)]
#[command(
    name = "haxball-cli",
    about = "Deterministic headless HaxBall bot runner"
)]
struct Cli {
    #[command(subcommand)]
    command: Commands,
}

#[derive(Subcommand)]
enum Commands {
    /// Run a single headless match between two bots and save a `.replay.json` file.
    Match {
        /// Red team bot name (`idle`, `chaser`, `goalie`, `faulty`).
        #[arg(long, default_value = "chaser")]
        red: String,
        /// Blue team bot name (`idle`, `chaser`, `goalie`, `faulty`).
        #[arg(long, default_value = "goalie")]
        blue: String,
        /// Players per team (1..=6, e.g. 1 for 1v1, 5 for 5v5).
        #[arg(long, default_value_t = 1)]
        team_size: usize,
        /// Stadium preset (`classic`, `big`, or `huge`).
        #[arg(long, default_value = "classic")]
        preset: String,
        /// Deterministic match seed.
        #[arg(long, default_value_t = 1)]
        seed: u64,
        /// Optional match duration in ticks (default: preset 10800 = 3 min).
        #[arg(long)]
        max_ticks: Option<u32>,
        /// Optional score limit (default: preset 3; 0 = unlimited).
        #[arg(long)]
        score_limit: Option<u8>,
        /// Optional deterministic kickoff jitter in world units (0..=40).
        #[arg(long, default_value_t = 0.0)]
        jitter: f32,
        /// Legacy shorthand enabling both `--stamina` and `--variable-kick`.
        #[arg(long, default_value_t = false)]
        stamina_kick: bool,
        /// Enable per-player stamina (sprint, fatigue, active-rest recovery, stamina costs).
        #[arg(long, default_value_t = false)]
        stamina: bool,
        /// Enable 4-tier variable kick power (Standard/Soft/Medium/Power).
        #[arg(long, default_value_t = false)]
        variable_kick: bool,
        /// Enable 2D Magnus curve shots and damped ball angular momentum.
        #[arg(long, default_value_t = false)]
        curve_shots: bool,
        /// Enable zero-sum per-player stat customization (activates stats for enabled mechanics; defaults to stamina+variable-kick if passed alone).
        #[arg(long, default_value_t = false)]
        player_stats: bool,
        /// Enable outdoor soccer rules (out of bounds, throw-ins, corners, goal kicks, offside, free-kick barriers; enabled automatically by `--preset soccer`).
        #[arg(long, default_value_t = false)]
        soccer_rules: bool,
        /// Output path for `.replay.json`.
        #[arg(long, short = 'o')]
        out: PathBuf,
    },
    /// Run a parallel round-robin batch tournament across multiple bots and seeds.
    Tournament {
        /// Comma-separated list of bot names.
        #[arg(long, value_delimiter = ',', default_values_t = vec!["idle".to_string(), "chaser".to_string(), "goalie".to_string()])]
        bots: Vec<String>,
        /// Number of seeded matches per matchup pair (both sides played).
        #[arg(long, default_value_t = 3)]
        seeds: u64,
        /// Players per team (1..=6, e.g. 1 for 1v1, 5 for 5v5).
        #[arg(long, default_value_t = 1)]
        team_size: usize,
        /// Stadium preset (`classic`, `big`, or `huge`).
        #[arg(long, default_value = "classic")]
        preset: String,
        /// Optional match duration in ticks.
        #[arg(long)]
        max_ticks: Option<u32>,
        /// Optional score limit.
        #[arg(long)]
        score_limit: Option<u8>,
        /// Optional deterministic kickoff jitter in world units (0..=40).
        #[arg(long, default_value_t = 0.0)]
        jitter: f32,
        /// Legacy shorthand enabling both `--stamina` and `--variable-kick`.
        #[arg(long, default_value_t = false)]
        stamina_kick: bool,
        /// Enable per-player stamina (sprint, fatigue, active-rest recovery, stamina costs).
        #[arg(long, default_value_t = false)]
        stamina: bool,
        /// Enable 4-tier variable kick power (Standard/Soft/Medium/Power).
        #[arg(long, default_value_t = false)]
        variable_kick: bool,
        /// Enable 2D Magnus curve shots and damped ball angular momentum.
        #[arg(long, default_value_t = false)]
        curve_shots: bool,
        /// Enable zero-sum per-player stat customization (activates stats for enabled mechanics; defaults to stamina+variable-kick if passed alone).
        #[arg(long, default_value_t = false)]
        player_stats: bool,
        /// Enable outdoor soccer rules (enabled automatically by `--preset soccer`).
        #[arg(long, default_value_t = false)]
        soccer_rules: bool,
        /// Directory to save `.replay.json` files (optional).
        #[arg(long)]
        out_dir: Option<PathBuf>,
        /// Which replays to save when `--out-dir` is set (`none`, `losses`, `goals`, `all`).
        #[arg(long, default_value = "all")]
        save_replays: String,
        /// Optional path to write structured JSON tournament & per-match telemetry.
        #[arg(long)]
        stats_out: Option<PathBuf>,
    },
    /// Re-simulate a `.replay.json` file and verify bit-exact state hash determinism.
    Verify {
        /// Path to the `.replay.json` file.
        #[arg(long)]
        replay: PathBuf,
    },
    /// Render a `.replay.json` file headlessly at 60 FPS into an H.264 `.mp4` video via `ffmpeg`.
    ExportVideo {
        /// Path to the input `.replay.json` file.
        #[arg(long)]
        replay: PathBuf,
        /// Path to the output `.mp4` video file.
        #[arg(long, short = 'o')]
        out: PathBuf,
        /// Video width in pixels (even integer >= 320).
        #[arg(long, default_value_t = 1280)]
        width: u32,
        /// Video height in pixels (even integer >= 240).
        #[arg(long, default_value_t = 720)]
        height: u32,
        /// Camera framing mode (`full` for static full pitch, `dynamic` for 5v5-zoomed follow-cam).
        #[arg(long, default_value = "full")]
        camera: String,
    },
    /// Run a built-in Rust bot as a standalone 1-process-per-team batched NDJSON stdio bot.
    BotStdio {
        /// Built-in bot name (`idle`, `chaser`, `goalie`, `faulty`).
        #[arg(long, default_value = "goalie")]
        bot: String,
    },
    /// Run parallel batched matches between two external team processes over NDJSON stdin/stdout.
    IpcMatch {
        /// Command to launch the Red team process (e.g. `python3 bots/python/chaser_bot.py`).
        #[arg(long)]
        red_cmd: String,
        /// Command to launch the Blue team process.
        #[arg(long)]
        blue_cmd: String,
        /// Total number of seeded matches to run.
        #[arg(long, default_value_t = 4)]
        matches: u64,
        /// Number of matches to step concurrently per IPC batch.
        #[arg(long, default_value_t = 4)]
        batch_size: usize,
        /// Starting seed (matches use `seed..seed+matches`).
        #[arg(long, default_value_t = 1)]
        seed: u64,
        /// Players per team (1..=6, e.g. 1 for 1v1, 5 for 5v5).
        #[arg(long, default_value_t = 1)]
        team_size: usize,
        /// Stadium preset (`classic`, `big`, or `huge`).
        #[arg(long, default_value = "classic")]
        preset: String,
        /// Optional match duration in ticks.
        #[arg(long)]
        max_ticks: Option<u32>,
        /// Optional score limit.
        #[arg(long)]
        score_limit: Option<u8>,
        /// Optional deterministic kickoff jitter in world units (0..=40).
        #[arg(long, default_value_t = 0.0)]
        jitter: f32,
        /// Legacy shorthand enabling both `--stamina` and `--variable-kick`.
        #[arg(long, default_value_t = false)]
        stamina_kick: bool,
        /// Enable per-player stamina (sprint, fatigue, active-rest recovery, stamina costs).
        #[arg(long, default_value_t = false)]
        stamina: bool,
        /// Enable 4-tier variable kick power (Standard/Soft/Medium/Power).
        #[arg(long, default_value_t = false)]
        variable_kick: bool,
        /// Enable 2D Magnus curve shots and damped ball angular momentum.
        #[arg(long, default_value_t = false)]
        curve_shots: bool,
        /// Enable zero-sum per-player stat customization (activates stats for enabled mechanics; defaults to stamina+variable-kick if passed alone).
        #[arg(long, default_value_t = false)]
        player_stats: bool,
        /// Disable blind scouting so bots can see opponent player attributes (default: blind scouting).
        #[arg(long, default_value_t = false)]
        open_stats: bool,
        /// Enable outdoor soccer rules (enabled automatically by `--preset soccer`).
        #[arg(long, default_value_t = false)]
        soccer_rules: bool,
        /// Per-batch reply timeout in milliseconds.
        #[arg(long, default_value_t = 100)]
        timeout_ms: u64,
        /// Initial bot process handshake timeout in milliseconds.
        #[arg(long, default_value_t = 5000)]
        init_timeout_ms: u64,
        /// Directory to save `.replay.json` files (optional).
        #[arg(long)]
        out_dir: Option<PathBuf>,
        /// Which replays to save when `--out-dir` is set (`none`, `losses`, `goals`, `all`).
        #[arg(long, default_value = "goals")]
        save_replays: String,
        /// Optional path to write structured JSON telemetry report.
        #[arg(long)]
        stats_out: Option<PathBuf>,
    },
}

#[derive(Default, Serialize)]
#[serde(rename_all = "camelCase")]
struct BotStats {
    played: u32,
    wins: u32,
    draws: u32,
    losses: u32,
    goals_for: u32,
    goals_against: u32,
    faults: u32,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct TournamentReport {
    total_matches: usize,
    total_ticks: u64,
    wall_ms: f64,
    ticks_per_sec: f64,
    standings: BTreeMap<String, BotStats>,
    matches: Vec<MatchTelemetry>,
}

fn validate_jitter(jitter: f32) -> Result<f32, String> {
    if !jitter.is_finite() || !(0.0..=40.0).contains(&jitter) {
        return Err(format!(
            "invalid --jitter {jitter} (must be finite in 0..=40)"
        ));
    }
    Ok(jitter)
}

fn main() -> Result<(), String> {
    let cli = Cli::parse();

    match cli.command {
        Commands::Match {
            red,
            blue,
            team_size,
            preset,
            seed,
            max_ticks,
            score_limit,
            jitter,
            stamina_kick,
            stamina,
            variable_kick,
            curve_shots,
            player_stats,
            soccer_rules,
            out,
        } => {
            let team_size = validate_team_size(team_size)?;
            let preset = normalize_preset(&preset)?;
            let kickoff_jitter = validate_jitter(jitter)?;
            let mut red_bot = create_bot(&red)?;
            let mut blue_bot = create_bot(&blue)?;
            let opts = MatchOptions {
                seed,
                team_size,
                preset,
                max_ticks,
                score_limit,
                kickoff_jitter,
                stamina_kick_enabled: stamina_kick,
                stamina_enabled: stamina,
                variable_kick_enabled: variable_kick,
                curve_shots_enabled: curve_shots,
                player_stats_enabled: player_stats,
                soccer_rules_enabled: soccer_rules,
                ..MatchOptions::default()
            };

            let replay = run_match(red_bot.as_mut(), blue_bot.as_mut(), &opts);
            if let Some(parent) = out.parent() {
                if !parent.as_os_str().is_empty() {
                    fs::create_dir_all(parent)
                        .map_err(|e| format!("failed to create output directory: {e}"))?;
                }
            }
            let json = serde_json::to_string_pretty(&replay)
                .map_err(|e| format!("failed to serialize replay: {e}"))?;
            fs::write(&out, json).map_err(|e| format!("failed to write replay file: {e}"))?;

            let m = &replay.metadata;
            println!(
                "{} {} - {} {}  ({} ticks in {:.2} ms, hash={}, faults=[{}, {}])",
                m.red_team,
                m.final_score[0],
                m.final_score[1],
                m.blue_team,
                m.total_ticks,
                m.elapsed_ms,
                m.final_state_hash,
                m.red_faults,
                m.blue_faults
            );
            println!("Saved replay -> {}", out.display());
        }
        Commands::Tournament {
            bots,
            seeds,
            team_size,
            preset,
            max_ticks,
            score_limit,
            jitter,
            stamina_kick,
            stamina,
            variable_kick,
            curve_shots,
            player_stats,
            soccer_rules,
            out_dir,
            save_replays,
            stats_out,
        } => {
            if bots.len() < 2 {
                return Err("tournament requires at least 2 bots".to_string());
            }
            if seeds == 0 {
                return Err("--seeds must be at least 1".to_string());
            }
            let team_size = validate_team_size(team_size)?;
            let preset = normalize_preset(&preset)?;
            let kickoff_jitter = validate_jitter(jitter)?;
            let save_policy = SaveReplayPolicy::parse(&save_replays)?;
            for name in &bots {
                create_bot(name)?;
            }
            if let Some(ref dir) = out_dir {
                fs::create_dir_all(dir).map_err(|e| format!("failed to create out_dir: {e}"))?;
            }

            let record_replays = out_dir.is_some() && save_policy != SaveReplayPolicy::None;
            let mut schedule = Vec::new();
            for i in 0..bots.len() {
                for j in 0..bots.len() {
                    if i == j {
                        continue;
                    }
                    for s in 1..=seeds {
                        schedule.push((bots[i].clone(), bots[j].clone(), s));
                    }
                }
            }

            let wall_start = Instant::now();
            let results: Vec<(String, String, u64, crate::replay::MatchOutcome)> = schedule
                .into_par_iter()
                .map(|(red_name, blue_name, seed)| {
                    let mut red_bot = create_bot(&red_name).expect("validated bot");
                    let mut blue_bot = create_bot(&blue_name).expect("validated bot");
                    let opts = MatchOptions {
                        seed,
                        team_size,
                        preset: preset.clone(),
                        max_ticks,
                        score_limit,
                        kickoff_jitter,
                        stamina_kick_enabled: stamina_kick,
                        stamina_enabled: stamina,
                        variable_kick_enabled: variable_kick,
                        curve_shots_enabled: curve_shots,
                        player_stats_enabled: player_stats,
                        soccer_rules_enabled: soccer_rules,
                        record_replay: record_replays,
                        ..MatchOptions::default()
                    };
                    let outcome =
                        run_match_with_telemetry(red_bot.as_mut(), blue_bot.as_mut(), &opts);
                    (red_name, blue_name, seed, outcome)
                })
                .collect();
            let wall_ms = wall_start.elapsed().as_secs_f64() * 1000.0;

            let mut standings: BTreeMap<String, BotStats> = BTreeMap::new();
            let mut total_ticks = 0u64;
            let mut all_telemetry = Vec::with_capacity(results.len());
            let mut saved_count = 0usize;

            for (red_arg, blue_arg, seed, outcome) in results {
                let t = &outcome.telemetry;
                total_ticks += u64::from(t.total_ticks);

                {
                    let r = standings.entry(t.red_team.clone()).or_default();
                    r.played += 1;
                    r.goals_for += u32::from(t.final_score[0]);
                    r.goals_against += u32::from(t.final_score[1]);
                    r.faults += t.red_faults;
                    if t.final_score[0] > t.final_score[1] {
                        r.wins += 1;
                    } else if t.final_score[0] < t.final_score[1] {
                        r.losses += 1;
                    } else {
                        r.draws += 1;
                    }
                }
                {
                    let b = standings.entry(t.blue_team.clone()).or_default();
                    b.played += 1;
                    b.goals_for += u32::from(t.final_score[1]);
                    b.goals_against += u32::from(t.final_score[0]);
                    b.faults += t.blue_faults;
                    if t.final_score[1] > t.final_score[0] {
                        b.wins += 1;
                    } else if t.final_score[1] < t.final_score[0] {
                        b.losses += 1;
                    } else {
                        b.draws += 1;
                    }
                }

                if let (Some(ref dir), Some(ref replay)) = (&out_dir, &outcome.replay) {
                    if save_policy.should_save(t.final_score) {
                        let file_name = format!(
                            "{}_vs_{}_seed{}.replay.json",
                            red_arg.to_ascii_lowercase(),
                            blue_arg.to_ascii_lowercase(),
                            seed
                        );
                        let path = dir.join(file_name);
                        let json = serde_json::to_string(replay)
                            .map_err(|e| format!("failed to serialize replay: {e}"))?;
                        fs::write(&path, json)
                            .map_err(|e| format!("failed to write {}: {e}", path.display()))?;
                        saved_count += 1;
                    }
                }

                all_telemetry.push(outcome.telemetry);
            }

            let total_matches = all_telemetry.len();
            let ticks_per_sec = if wall_ms > 0.0 {
                (total_ticks as f64) / (wall_ms / 1000.0)
            } else {
                0.0
            };

            let mut rows: Vec<_> = standings.iter().collect();
            rows.sort_by(|a, b| {
                let pts_a = a.1.wins * 3 + a.1.draws;
                let pts_b = b.1.wins * 3 + b.1.draws;
                let gd_a = a.1.goals_for as i32 - a.1.goals_against as i32;
                let gd_b = b.1.goals_for as i32 - b.1.goals_against as i32;
                pts_b.cmp(&pts_a).then_with(|| gd_b.cmp(&gd_a))
            });

            println!(
                "\nTournament Complete (Rayon parallel): {total_matches} matches, {total_ticks} ticks in {:.2} ms ({:.0} ticks/sec)",
                wall_ms, ticks_per_sec
            );
            println!(
                "{:<14} {:>3} {:>3} {:>3} {:>3} {:>4} {:>4} {:>4} {:>4} {:>6}",
                "BOT", "P", "W", "D", "L", "GF", "GA", "GD", "PTS", "FAULTS"
            );
            println!("{}", "-".repeat(60));
            for (name, st) in rows {
                let pts = st.wins * 3 + st.draws;
                let gd = st.goals_for as i32 - st.goals_against as i32;
                println!(
                    "{:<14} {:>3} {:>3} {:>3} {:>3} {:>4} {:>4} {:>+4} {:>4} {:>6}",
                    name,
                    st.played,
                    st.wins,
                    st.draws,
                    st.losses,
                    st.goals_for,
                    st.goals_against,
                    gd,
                    pts,
                    st.faults
                );
            }
            if let Some(ref dir) = out_dir {
                println!("Saved {saved_count} replay(s) -> {}", dir.display());
            }

            if let Some(stats_path) = stats_out {
                if let Some(parent) = stats_path.parent() {
                    if !parent.as_os_str().is_empty() {
                        fs::create_dir_all(parent)
                            .map_err(|e| format!("failed to create stats dir: {e}"))?;
                    }
                }
                let report = TournamentReport {
                    total_matches,
                    total_ticks,
                    wall_ms,
                    ticks_per_sec,
                    standings,
                    matches: all_telemetry,
                };
                let json = serde_json::to_string_pretty(&report)
                    .map_err(|e| format!("failed to serialize stats: {e}"))?;
                fs::write(&stats_path, json)
                    .map_err(|e| format!("failed to write stats file: {e}"))?;
                println!("Saved telemetry -> {}", stats_path.display());
            }
        }
        Commands::Verify { replay } => {
            let text = fs::read_to_string(&replay)
                .map_err(|e| format!("failed to read {}: {e}", replay.display()))?;
            let parsed: ReplayFile = serde_json::from_str(&text)
                .map_err(|e| format!("failed to parse replay JSON: {e}"))?;
            let hash = verify_replay(&parsed)?;
            println!(
                "VERIFIED {} ({} {} - {} {}, {} ticks, hash={})",
                replay.display(),
                parsed.metadata.red_team,
                parsed.metadata.final_score[0],
                parsed.metadata.final_score[1],
                parsed.metadata.blue_team,
                parsed.metadata.total_ticks,
                hash
            );
        }
        Commands::ExportVideo {
            replay,
            out,
            width,
            height,
            camera,
        } => {
            let camera_mode = CameraMode::parse(&camera)?;
            let text = fs::read_to_string(&replay)
                .map_err(|e| format!("failed to read {}: {e}", replay.display()))?;
            let parsed: ReplayFile = serde_json::from_str(&text)
                .map_err(|e| format!("failed to parse replay JSON: {e}"))?;
            let start = std::time::Instant::now();
            export_replay_to_mp4_with_camera(&parsed, &out, width, height, camera_mode)?;
            println!(
                "Exported {} frames ({}x{} @ 60fps, camera={}) to {} in {:.2}s",
                u64::from(parsed.metadata.total_ticks) + 1,
                width,
                height,
                camera,
                out.display(),
                start.elapsed().as_secs_f64()
            );
        }
        Commands::BotStdio { bot } => {
            serve_builtin_bot_stdio(&bot)?;
        }
        Commands::IpcMatch {
            red_cmd,
            blue_cmd,
            matches,
            batch_size,
            seed,
            team_size,
            preset,
            max_ticks,
            score_limit,
            jitter,
            stamina_kick,
            stamina,
            variable_kick,
            curve_shots,
            player_stats,
            open_stats,
            soccer_rules,
            timeout_ms,
            init_timeout_ms,
            out_dir,
            save_replays,
            stats_out,
        } => {
            if matches == 0 {
                return Err("--matches must be at least 1".to_string());
            }
            if batch_size == 0 {
                return Err("--batch-size must be at least 1".to_string());
            }
            let team_size = validate_team_size(team_size)?;
            let preset = normalize_preset(&preset)?;
            let kickoff_jitter = validate_jitter(jitter)?;
            let save_policy = SaveReplayPolicy::parse(&save_replays)?;
            if let Some(ref dir) = out_dir {
                fs::create_dir_all(dir).map_err(|e| format!("failed to create out_dir: {e}"))?;
            }

            let seeds: Vec<u64> = (0..matches).map(|i| seed.wrapping_add(i)).collect();
            let record_replays = out_dir.is_some() && save_policy != SaveReplayPolicy::None;

            let opts = BatchedIpcOptions {
                seeds,
                batch_size,
                team_size,
                preset,
                max_ticks,
                score_limit,
                kickoff_jitter,
                stamina_kick_enabled: stamina_kick,
                stamina_enabled: stamina,
                variable_kick_enabled: variable_kick,
                curve_shots_enabled: curve_shots,
                player_stats_enabled: player_stats,
                fog_of_stats: !open_stats,
                soccer_rules_enabled: soccer_rules,
                keyframe_interval: crate::replay::DEFAULT_KEYFRAME_INTERVAL,
                record_replays,
                tick_timeout_ms: timeout_ms,
                init_timeout_ms,
            };

            let wall_start = Instant::now();
            let (red_name, blue_name, outcomes) =
                run_batched_ipc_matches(&red_cmd, &blue_cmd, &opts)?;
            let wall_ms = wall_start.elapsed().as_secs_f64() * 1000.0;

            let mut standings: BTreeMap<String, BotStats> = BTreeMap::new();
            let mut total_ticks = 0u64;
            let mut all_telemetry = Vec::with_capacity(outcomes.len());
            let mut saved_count = 0usize;

            let red_key = format!("{red_name} (Red)");
            let blue_key = format!("{blue_name} (Blue)");

            for outcome in outcomes {
                let t = &outcome.telemetry;
                total_ticks += u64::from(t.total_ticks);

                {
                    let r = standings.entry(red_key.clone()).or_default();
                    r.played += 1;
                    r.goals_for += u32::from(t.final_score[0]);
                    r.goals_against += u32::from(t.final_score[1]);
                    r.faults += t.red_faults;
                    if t.final_score[0] > t.final_score[1] {
                        r.wins += 1;
                    } else if t.final_score[0] < t.final_score[1] {
                        r.losses += 1;
                    } else {
                        r.draws += 1;
                    }
                }
                {
                    let b = standings.entry(blue_key.clone()).or_default();
                    b.played += 1;
                    b.goals_for += u32::from(t.final_score[1]);
                    b.goals_against += u32::from(t.final_score[0]);
                    b.faults += t.blue_faults;
                    if t.final_score[1] > t.final_score[0] {
                        b.wins += 1;
                    } else if t.final_score[1] < t.final_score[0] {
                        b.losses += 1;
                    } else {
                        b.draws += 1;
                    }
                }

                if let (Some(ref dir), Some(ref replay)) = (&out_dir, &outcome.replay) {
                    if save_policy.should_save(t.final_score) {
                        let file_name = format!("ipc_match_seed{}.replay.json", t.seed);
                        let path = dir.join(file_name);
                        let json = serde_json::to_string(replay)
                            .map_err(|e| format!("failed to serialize replay: {e}"))?;
                        fs::write(&path, json)
                            .map_err(|e| format!("failed to write {}: {e}", path.display()))?;
                        saved_count += 1;
                    }
                }

                all_telemetry.push(outcome.telemetry);
            }

            let total_matches = all_telemetry.len();
            let ticks_per_sec = if wall_ms > 0.0 {
                (total_ticks as f64) / (wall_ms / 1000.0)
            } else {
                0.0
            };

            println!(
                "\nBatched IPC Complete (batch_size={batch_size}): {total_matches} matches, {total_ticks} ticks in {:.2} ms ({:.0} ticks/sec)",
                wall_ms, ticks_per_sec
            );
            for (name, st) in &standings {
                println!(
                    "  {:<26} W:{} D:{} L:{}  GF:{} GA:{}  Faults:{}",
                    name, st.wins, st.draws, st.losses, st.goals_for, st.goals_against, st.faults
                );
            }
            if let Some(ref dir) = out_dir {
                println!("Saved {saved_count} replay(s) -> {}", dir.display());
            }

            if let Some(stats_path) = stats_out {
                if let Some(parent) = stats_path.parent() {
                    if !parent.as_os_str().is_empty() {
                        fs::create_dir_all(parent)
                            .map_err(|e| format!("failed to create stats dir: {e}"))?;
                    }
                }
                let report = TournamentReport {
                    total_matches,
                    total_ticks,
                    wall_ms,
                    ticks_per_sec,
                    standings,
                    matches: all_telemetry,
                };
                let json = serde_json::to_string_pretty(&report)
                    .map_err(|e| format!("failed to serialize stats: {e}"))?;
                fs::write(&stats_path, json)
                    .map_err(|e| format!("failed to write stats file: {e}"))?;
                println!("Saved telemetry -> {}", stats_path.display());
            }
        }
    }

    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::video::export_replay_to_mp4;
    use crate::bot::{ChaserBot, FaultyBot, GoalieBot, IdleBot};
    use crate::replay::verify_replay;

    #[test]
    fn chaser_beats_idle_and_replay_verifies() {
        let mut red = ChaserBot::new();
        let mut blue = IdleBot;
        let opts = MatchOptions {
            seed: 42,
            team_size: 1,
            preset: "classic".to_string(),
            max_ticks: Some(3600),
            score_limit: Some(3),
            keyframe_interval: 60,
            ..MatchOptions::default()
        };
        let outcome = run_match_with_telemetry(&mut red, &mut blue, &opts);
        let replay = outcome.replay.unwrap();
        assert!(
            replay.metadata.final_score[0] >= 1,
            "ChaserBot should score against IdleBot: {:?}",
            replay.metadata.final_score
        );
        assert!(outcome.telemetry.red_kicks >= 1);
        assert!(outcome.telemetry.red_possession_ticks > 0);
        assert_eq!(replay.metadata.red_faults, 0);
        assert_eq!(replay.metadata.blue_faults, 0);
        assert!(!replay.keyframes.is_empty());
        verify_replay(&replay).expect("replay verification failed");
    }

    #[test]
    fn faulty_bot_panic_is_isolated_without_crashing_match() {
        let mut red = FaultyBot::new(10);
        let mut blue = GoalieBot::new();
        let opts = MatchOptions {
            seed: 7,
            team_size: 1,
            preset: "classic".to_string(),
            max_ticks: Some(120),
            score_limit: Some(3),
            keyframe_interval: 60,
            ..MatchOptions::default()
        };
        let replay = run_match(&mut red, &mut blue, &opts);
        assert_eq!(replay.metadata.red_faults, 1);
        assert_eq!(replay.metadata.blue_faults, 0);
        assert_eq!(replay.metadata.total_ticks, 120);
        verify_replay(&replay).expect("fault-isolated replay should still verify bit-exact");
    }

    #[test]
    fn verify_replay_rejects_tampered_and_invalid_replays() {
        let mut red = ChaserBot::new();
        let mut blue = GoalieBot::new();
        let opts = MatchOptions {
            seed: 5,
            team_size: 1,
            preset: "classic".to_string(),
            max_ticks: Some(120),
            score_limit: Some(3),
            keyframe_interval: 60,
            ..MatchOptions::default()
        };
        let replay = run_match(&mut red, &mut blue, &opts);

        // JSON round-trip succeeds
        let json = serde_json::to_string(&replay).unwrap();
        let parsed: ReplayFile = serde_json::from_str(&json).unwrap();
        verify_replay(&parsed).unwrap();

        // Tampered final hash rejected
        let mut tampered = parsed.clone();
        tampered.metadata.final_state_hash = "0000000000000000".to_string();
        assert!(verify_replay(&tampered).is_err());

        // Invalid team_size (0 and 4) rejected without panicking
        let mut zero_team = parsed.clone();
        zero_team.metadata.team_size = 0;
        assert!(verify_replay(&zero_team).is_err());

        let mut oversized_team = parsed.clone();
        oversized_team.metadata.team_size = 7;
        assert!(verify_replay(&oversized_team).is_err());

        // Unsupported version rejected
        let mut bad_ver = parsed;
        bad_ver.metadata.version = 999;
        assert!(verify_replay(&bad_ver).is_err());
    }

    #[test]
    fn video_renderer_produces_non_empty_frame() {
        let state = haxball_core::GameState::new(1, 1);
        let obs = state.observe();
        let mut pixmap = tiny_skia::Pixmap::new(640, 360).unwrap();
        let trail = std::collections::VecDeque::new();
        crate::video::render_frame(
            &mut pixmap,
            &obs,
            state.config.goalpost_radius,
            state.config.stamina_enabled,
            state.config.variable_kick_enabled,
            &trail,
            0.0,
        );
        // Verify alpha channel is opaque across frame
        assert_eq!(pixmap.data().len(), 640 * 360 * 4);
        assert!(pixmap
            .data()
            .as_chunks::<4>()
            .0
            .iter()
            .all(|px| px[3] == 255));
    }

    #[test]
    fn export_video_validates_inputs_before_spawning_ffmpeg() {
        let mut red = IdleBot;
        let mut blue = IdleBot;
        let opts = MatchOptions {
            seed: 1,
            team_size: 1,
            preset: "classic".to_string(),
            max_ticks: Some(10),
            score_limit: Some(3),
            keyframe_interval: 60,
            ..MatchOptions::default()
        };
        let replay = run_match(&mut red, &mut blue, &opts);
        let dummy_out = PathBuf::from("/tmp/should_not_be_created.mp4");

        assert!(export_replay_to_mp4(&replay, &dummy_out, 641, 360).is_err());
        assert!(export_replay_to_mp4(&replay, &dummy_out, 160, 120).is_err());

        let mut bad_ver = replay.clone();
        bad_ver.metadata.version = 99;
        assert!(export_replay_to_mp4(&bad_ver, &dummy_out, 640, 360).is_err());

        let mut bad_team = replay.clone();
        bad_team.metadata.team_size = 0;
        assert!(export_replay_to_mp4(&bad_team, &dummy_out, 640, 360).is_err());

        let mut bad_inputs = replay;
        bad_inputs.inputs_b64 = String::new();
        assert!(export_replay_to_mp4(&bad_inputs, &dummy_out, 640, 360).is_err());
    }

    #[test]
    fn two_v_two_chaser_vs_goalie_is_deterministic() {
        let opts = MatchOptions {
            seed: 99,
            team_size: 2,
            preset: "big".to_string(),
            max_ticks: Some(600),
            score_limit: Some(3),
            keyframe_interval: 60,
            ..MatchOptions::default()
        };
        let mut r1 = ChaserBot::new();
        let mut b1 = GoalieBot::new();
        let rep1 = run_match(&mut r1, &mut b1, &opts);

        let mut r2 = ChaserBot::new();
        let mut b2 = GoalieBot::new();
        let rep2 = run_match(&mut r2, &mut b2, &opts);

        assert_eq!(
            rep1.metadata.final_state_hash,
            rep2.metadata.final_state_hash
        );
        assert_eq!(rep1.inputs_b64, rep2.inputs_b64);
    }

    #[test]
    fn save_replay_policy_and_jitter_validation_work() {
        assert_eq!(
            SaveReplayPolicy::parse("NONE").unwrap(),
            SaveReplayPolicy::None
        );
        assert_eq!(
            SaveReplayPolicy::parse("losses").unwrap(),
            SaveReplayPolicy::Losses
        );
        assert_eq!(
            SaveReplayPolicy::parse("Goals").unwrap(),
            SaveReplayPolicy::Goals
        );
        assert_eq!(
            SaveReplayPolicy::parse("all").unwrap(),
            SaveReplayPolicy::All
        );
        assert!(SaveReplayPolicy::parse("unknown").is_err());

        assert!(!SaveReplayPolicy::None.should_save([2, 1]));
        assert!(SaveReplayPolicy::Losses.should_save([0, 1]));
        assert!(!SaveReplayPolicy::Losses.should_save([1, 1]));
        assert!(!SaveReplayPolicy::Losses.should_save([2, 0]));
        assert!(!SaveReplayPolicy::Goals.should_save([0, 0]));
        assert!(SaveReplayPolicy::Goals.should_save([1, 1]));
        assert!(SaveReplayPolicy::All.should_save([0, 0]));

        assert_eq!(validate_jitter(0.0).unwrap(), 0.0);
        assert_eq!(validate_jitter(40.0).unwrap(), 40.0);
        assert!(validate_jitter(-0.1).is_err());
        assert!(validate_jitter(40.1).is_err());
        assert!(validate_jitter(f32::NAN).is_err());
        assert!(validate_jitter(f32::INFINITY).is_err());
    }

    #[test]
    fn jitter_replay_verifies_and_record_replay_false_matches_hash() {
        let opts_rec = MatchOptions {
            seed: 77,
            team_size: 2,
            preset: "big".to_string(),
            max_ticks: Some(300),
            score_limit: Some(3),
            kickoff_jitter: 10.0,
            record_replay: true,
            ..MatchOptions::default()
        };
        let mut r1 = GoalieBot::new();
        let mut b1 = GoalieBot::new();
        let out_rec = run_match_with_telemetry(&mut r1, &mut b1, &opts_rec);
        let replay = out_rec.replay.unwrap();
        verify_replay(&replay).unwrap();

        // Tampering kickoff_jitter must fail verification
        let mut tampered = replay.clone();
        tampered.metadata.kickoff_jitter = 0.0;
        assert!(verify_replay(&tampered).is_err());

        // Legacy replay JSON without kickoffJitter defaults cleanly to 0.0
        let mut v: serde_json::Value = serde_json::to_value(&replay).unwrap();
        v["metadata"]
            .as_object_mut()
            .unwrap()
            .remove("kickoffJitter");
        let parsed_legacy: ReplayFile = serde_json::from_value(v).unwrap();
        assert_eq!(parsed_legacy.metadata.kickoff_jitter, 0.0);

        // record_replay: false produces no ReplayFile but identical hash & telemetry
        let opts_norec = MatchOptions {
            record_replay: false,
            ..opts_rec
        };
        let mut r2 = GoalieBot::new();
        let mut b2 = GoalieBot::new();
        let out_norec = run_match_with_telemetry(&mut r2, &mut b2, &opts_norec);
        assert!(out_norec.replay.is_none());
        assert_eq!(
            out_norec.telemetry.final_state_hash,
            out_rec.telemetry.final_state_hash
        );
        assert_eq!(out_norec.telemetry.red_kicks, out_rec.telemetry.red_kicks);
    }

    #[test]
    fn split_command_handles_quotes_and_rejects_empty() {
        assert_eq!(
            crate::ipc::split_command("python3 \"bots/my bot.py\" --flag 'a b'").unwrap(),
            vec!["python3", "bots/my bot.py", "--flag", "a b"]
        );
        assert!(crate::ipc::split_command("   ").is_err());
        assert!(crate::ipc::split_command("python3 \"unterminated").is_err());
    }

    #[test]
    fn batched_ipc_python_bot_runs_parallel_matches_and_verifies() {
        let script =
            PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../bots/python/chaser_bot.py");
        let cmd = format!("python3 \"{}\"", script.display());
        let opts = BatchedIpcOptions {
            seeds: vec![1, 2, 3, 4],
            batch_size: 2,
            team_size: 2,
            preset: "big".to_string(),
            max_ticks: Some(120),
            score_limit: Some(3),
            kickoff_jitter: 8.0,
            stamina_kick_enabled: false,
            stamina_enabled: false,
            variable_kick_enabled: false,
            curve_shots_enabled: false,
            player_stats_enabled: false,
            fog_of_stats: true,
            soccer_rules_enabled: false,
            keyframe_interval: 60,
            record_replays: true,
            tick_timeout_ms: 500,
            init_timeout_ms: 5000,
        };
        let (red_name, blue_name, outcomes) = run_batched_ipc_matches(&cmd, &cmd, &opts).unwrap();
        assert_eq!(red_name, "PythonChaserBot");
        assert_eq!(blue_name, "PythonChaserBot");
        assert_eq!(outcomes.len(), 4);
        for outcome in &outcomes {
            assert_eq!(outcome.telemetry.red_faults, 0);
            assert_eq!(outcome.telemetry.blue_faults, 0);
            assert_eq!(outcome.telemetry.total_ticks, 120);
            verify_replay(outcome.replay.as_ref().unwrap()).unwrap();
        }
    }

    #[test]
    fn batched_ipc_hung_bot_does_not_deadlock_pipe_and_verifies_replay() {
        // Hung bot sends `ready` once, then sleeps without reading stdin
        let hung_cmd = r#"python3 -c "import sys,time; sys.stdin.readline(); print('{\"type\":\"ready\",\"teamName\":\"HungBot\"}', flush=True); time.sleep(30)""#;
        let script =
            PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../bots/python/chaser_bot.py");
        let good_cmd = format!("python3 \"{}\"", script.display());

        // 40 ticks * batch_size 4 * 3v3 > 64 KB of StepBatch JSON -> exceeds 16 KB macOS pipe buffer
        let opts = BatchedIpcOptions {
            seeds: vec![1, 2, 3, 4],
            batch_size: 4,
            team_size: 3,
            preset: "big".to_string(),
            max_ticks: Some(40),
            score_limit: Some(3),
            kickoff_jitter: 0.0,
            stamina_kick_enabled: false,
            stamina_enabled: false,
            variable_kick_enabled: false,
            curve_shots_enabled: false,
            player_stats_enabled: false,
            fog_of_stats: true,
            soccer_rules_enabled: false,
            keyframe_interval: 20,
            record_replays: true,
            tick_timeout_ms: 5,
            init_timeout_ms: 5000,
        };
        let (red_name, blue_name, outcomes) =
            run_batched_ipc_matches(hung_cmd, &good_cmd, &opts).unwrap();
        assert_eq!(red_name, "HungBot");
        assert_eq!(blue_name, "PythonChaserBot");
        assert_eq!(outcomes.len(), 4);
        for outcome in &outcomes {
            assert_eq!(outcome.telemetry.red_faults, 40);
            assert_eq!(outcome.telemetry.total_ticks, 40);
            verify_replay(outcome.replay.as_ref().unwrap()).unwrap();
        }
    }

    #[test]
    fn stamina_kick_replay_and_ipc_verify_roundtrip() {
        let mut red = create_bot("chaser").unwrap();
        let mut blue = create_bot("goalie").unwrap();
        let opts = MatchOptions {
            seed: 42,
            team_size: 2,
            preset: "big".to_string(),
            max_ticks: Some(180),
            score_limit: Some(3),
            kickoff_jitter: 6.0,
            stamina_kick_enabled: true,
            ..MatchOptions::default()
        };
        let replay = run_match(red.as_mut(), blue.as_mut(), &opts);
        assert!(replay.metadata.stamina_kick_enabled);
        verify_replay(&replay).unwrap();

        // Legacy Python bot works cleanly even when stamina_kick_enabled = true
        let script =
            PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../bots/python/chaser_bot.py");
        let cmd = format!("python3 \"{}\"", script.display());
        let ipc_opts = BatchedIpcOptions {
            seeds: vec![10],
            batch_size: 1,
            team_size: 2,
            preset: "big".to_string(),
            max_ticks: Some(120),
            score_limit: Some(3),
            kickoff_jitter: 0.0,
            stamina_kick_enabled: true,
            stamina_enabled: false,
            variable_kick_enabled: false,
            curve_shots_enabled: false,
            player_stats_enabled: false,
            fog_of_stats: true,
            soccer_rules_enabled: false,
            keyframe_interval: 60,
            record_replays: true,
            tick_timeout_ms: 500,
            init_timeout_ms: 5000,
        };
        let (_, _, outcomes) = run_batched_ipc_matches(&cmd, &cmd, &ipc_opts).unwrap();
        assert_eq!(outcomes.len(), 1);
        assert_eq!(outcomes[0].telemetry.red_faults, 0);
        assert_eq!(outcomes[0].telemetry.blue_faults, 0);
        let ipc_replay = outcomes[0].replay.as_ref().unwrap();
        assert!(ipc_replay.metadata.stamina_kick_enabled);
        assert!(!ipc_replay.metadata.player_stats_enabled);
        assert!(ipc_replay.metadata.player_stat_weights.is_none());
        verify_replay(ipc_replay).unwrap();
    }

    #[test]
    fn player_stats_ipc_roster_fog_and_verify_roundtrip() {
        // Custom bot submits a 2-player zero-sum roster and asserts blind scouting (fog_of_stats=true):
        // own players include `attributes`, opponents do NOT include `attributes`.
        let custom_bot = r#"python3 -c "import sys, json
team = 0
for line in sys.stdin:
    m = json.loads(line)
    t = m['type']
    if t == 'init':
        team = m['team']
        assert m.get('playerStatsEnabled') is True
        assert m.get('fogOfStats') is True
        roster = [
            {'cruise': -0.4, 'sprint': 0.4, 'kick': 1.0, 'stamina': -0.4, 'regen': -0.6},
            {'cruise': 0.8, 'sprint': -0.6, 'kick': -0.6, 'stamina': 0.2, 'regen': 0.2},
        ]
        print(json.dumps({'type': 'ready', 'teamName': 'CustomRosterFC', 'roster': roster}), flush=True)
    elif t == 'step_batch':
        actions = []
        for st in m['states']:
            for p in st['players']:
                if p['team'] == team:
                    assert 'attributes' in p and 'maxStamina' in p
                else:
                    assert 'attributes' not in p and 'maxStamina' not in p
            actions.append({'matchId': st['matchId'], 'inputs': [8 | 32, 8]})
        print(json.dumps({'type': 'act_batch', 'batchSeq': m['batchSeq'], 'actions': actions}), flush=True)
    elif t == 'shutdown':
        break
""#;
        let legacy_script =
            PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../bots/python/chaser_bot.py");
        let legacy_cmd = format!("python3 \"{}\"", legacy_script.display());

        let ipc_opts = BatchedIpcOptions {
            seeds: vec![77],
            batch_size: 1,
            team_size: 2,
            preset: "big".to_string(),
            max_ticks: Some(90),
            score_limit: Some(3),
            kickoff_jitter: 0.0,
            stamina_kick_enabled: false, // automatically enabled by player_stats_enabled when passed alone
            stamina_enabled: false,
            variable_kick_enabled: false,
            curve_shots_enabled: false,
            player_stats_enabled: true,
            fog_of_stats: true,
            soccer_rules_enabled: false,
            keyframe_interval: 30,
            record_replays: true,
            tick_timeout_ms: 500,
            init_timeout_ms: 5000,
        };

        let (red_name, blue_name, outcomes) =
            run_batched_ipc_matches(custom_bot, &legacy_cmd, &ipc_opts).unwrap();
        assert_eq!(red_name, "CustomRosterFC");
        assert_eq!(blue_name, "PythonChaserBot");
        assert_eq!(outcomes.len(), 1);
        assert_eq!(outcomes[0].telemetry.red_faults, 0);
        assert_eq!(outcomes[0].telemetry.blue_faults, 0);

        let replay = outcomes[0].replay.as_ref().unwrap();
        assert!(replay.metadata.stamina_kick_enabled);
        assert!(replay.metadata.player_stats_enabled);
        let weights = replay.metadata.player_stat_weights.as_ref().unwrap();
        assert_eq!(weights.len(), 4);
        assert!((weights[0].kick - 1.0).abs() < 1e-5);
        assert!((weights[1].cruise - 0.8).abs() < 1e-5);
        // Legacy Blue bot omitted `roster` -> defaulted to 0.0 weights
        assert_eq!(weights[2].kick, 0.0);
        assert_eq!(weights[3].cruise, 0.0);
        verify_replay(replay).unwrap();
    }

    #[test]
    fn curve_shots_ipc_finesse_and_verify_roundtrip() {
        let curve_bot = r#"python3 -c "
import json, sys
team = 0
for line in sys.stdin:
    m = json.loads(line)
    t = m['type']
    if t == 'init':
        team = m['team']
        assert m.get('curveShotsEnabled') is True
        assert m.get('playerStatsEnabled') is True
        assert m.get('staminaEnabled') is False
        roster = [
            {'cruise': -0.8, 'finesse': 0.8},
        ]
        print(json.dumps({'type': 'ready', 'teamName': 'CurveOnlyFC', 'roster': roster}), flush=True)
    elif t == 'step_batch':
        actions = []
        for st in m['states']:
            assert 'ballOmega' in st
            actions.append({'matchId': st['matchId'], 'inputs': [8 | 16], 'curves': [100]})
        print(json.dumps({'type': 'act_batch', 'batchSeq': m['batchSeq'], 'actions': actions}), flush=True)
    elif t == 'shutdown':
        break
""#;
        let legacy_script =
            PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../bots/python/chaser_bot.py");
        let legacy_cmd = format!("python3 \"{}\"", legacy_script.display());

        let ipc_opts = BatchedIpcOptions {
            seeds: vec![88],
            batch_size: 1,
            team_size: 1,
            preset: "classic".to_string(),
            max_ticks: Some(120),
            score_limit: Some(3),
            kickoff_jitter: 0.0,
            stamina_kick_enabled: false,
            stamina_enabled: false,
            variable_kick_enabled: false,
            curve_shots_enabled: true,
            player_stats_enabled: true,
            fog_of_stats: true,
            soccer_rules_enabled: false,
            keyframe_interval: 30,
            record_replays: true,
            tick_timeout_ms: 500,
            init_timeout_ms: 5000,
        };

        let (red_name, blue_name, outcomes) =
            run_batched_ipc_matches(curve_bot, &legacy_cmd, &ipc_opts).unwrap();
        assert_eq!(red_name, "CurveOnlyFC");
        assert_eq!(blue_name, "PythonChaserBot");
        assert_eq!(outcomes[0].telemetry.red_faults, 0);
        assert_eq!(outcomes[0].telemetry.blue_faults, 0);

        let replay = outcomes[0].replay.as_ref().unwrap();
        assert!(replay.metadata.curve_shots_enabled);
        assert!(!replay.metadata.stamina_enabled);
        assert!(!replay.metadata.variable_kick_enabled);
        assert!(replay.metadata.player_stats_enabled);
        assert!(replay.curves_b64.is_some());
        let weights = replay.metadata.player_stat_weights.as_ref().unwrap();
        assert!((weights[0].finesse - 0.8).abs() < 1e-5);
        assert!((weights[0].cruise + 0.8).abs() < 1e-5);
        verify_replay(replay).unwrap();
    }

    #[test]
    fn dynamic_camera_zooms_to_5v5_scale_and_tracks_play_on_soccer_field() {
        use crate::video::{render_frame_with_camera, CameraMode, CameraState};
        use haxball_core::{GameState, StadiumConfig};
        use std::collections::VecDeque;

        let mut soccer = GameState::with_config(1, 11, StadiumConfig::soccer());
        let huge = GameState::with_config(1, 5, StadiumConfig::huge());

        let mut cam_huge = CameraState::new(CameraMode::Full);
        cam_huge.update(&huge.observe(), 1280.0, 720.0, true);

        let mut cam_full_soccer = CameraState::new(CameraMode::Full);
        cam_full_soccer.update(&soccer.observe(), 1280.0, 720.0, true);

        let mut cam_dyn_soccer = CameraState::new(CameraMode::Dynamic);
        cam_dyn_soccer.update(&soccer.observe(), 1280.0, 720.0, true);

        // Dynamic camera on 11v11 soccer must match the 5v5 `huge` zoom scale
        assert!(
            (cam_dyn_soccer.scale - cam_huge.scale).abs() < 1e-4,
            "dyn={} vs huge={}",
            cam_dyn_soccer.scale,
            cam_huge.scale
        );
        assert!(cam_dyn_soccer.scale > cam_full_soccer.scale * 1.5);

        // Move ball into top-right corner and verify smooth tracking + arena edge clamping
        soccer.ball.pos = haxball_core::Vec2::new(1180.0, -580.0);
        soccer.ball.vel = haxball_core::Vec2::new(6.0, -2.0);
        let obs = soccer.observe();
        for _ in 0..60 {
            cam_dyn_soccer.update(&obs, 1280.0, 720.0, false);
        }
        assert!(cam_dyn_soccer.x > 250.0, "camera should pan right: x={}", cam_dyn_soccer.x);
        assert!(cam_dyn_soccer.y < -150.0, "camera should pan up: y={}", cam_dyn_soccer.y);
        assert!(cam_dyn_soccer.x <= obs.outer_half_width);
        assert!(cam_dyn_soccer.y >= -obs.outer_half_height);

        // Verify frame renders cleanly at 1280x720 with HUD intact
        let mut pixmap = tiny_skia::Pixmap::new(1280, 720).unwrap();
        let trail = VecDeque::new();
        render_frame_with_camera(&mut pixmap, &obs, soccer.config.goalpost_radius, true, true, &trail, 0.0, &cam_dyn_soccer);
        assert!(pixmap.data().iter().any(|&b| b != 0));
    }
}
