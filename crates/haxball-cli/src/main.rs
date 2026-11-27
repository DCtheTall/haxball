//! Headless Rust CLI for running HaxBall bot matches and round-robin tournaments.

mod bot;
mod replay;
mod video;

use std::collections::BTreeMap;
use std::fs;
use std::path::PathBuf;

use clap::{Parser, Subcommand};
use haxball_core::MAX_PLAYERS;

use crate::bot::create_bot;
use crate::replay::{run_match, verify_replay, MatchOptions, ReplayFile};
use crate::video::export_replay_to_mp4;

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
        other => Err(format!(
            "unknown --preset '{other}' (available: classic, big)"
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
        /// Players per team (1 for 1v1, 2 for 2v2, 3 for 3v3).
        #[arg(long, default_value_t = 1)]
        team_size: usize,
        /// Stadium preset (`classic` or `big`).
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
        /// Output path for `.replay.json`.
        #[arg(long, short = 'o')]
        out: PathBuf,
    },
    /// Run a round-robin batch tournament across multiple bots and seeds.
    Tournament {
        /// Comma-separated list of bot names.
        #[arg(long, value_delimiter = ',', default_values_t = vec!["idle".to_string(), "chaser".to_string(), "goalie".to_string()])]
        bots: Vec<String>,
        /// Number of seeded matches per matchup pair (both sides played).
        #[arg(long, default_value_t = 3)]
        seeds: u64,
        /// Players per team (1 for 1v1, 2 for 2v2, 3 for 3v3).
        #[arg(long, default_value_t = 1)]
        team_size: usize,
        /// Stadium preset (`classic` or `big`).
        #[arg(long, default_value = "classic")]
        preset: String,
        /// Optional match duration in ticks.
        #[arg(long)]
        max_ticks: Option<u32>,
        /// Optional score limit.
        #[arg(long)]
        score_limit: Option<u8>,
        /// Directory to save `.replay.json` files (optional).
        #[arg(long)]
        out_dir: Option<PathBuf>,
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
    },
}

#[derive(Default)]
struct BotStats {
    played: u32,
    wins: u32,
    draws: u32,
    losses: u32,
    goals_for: u32,
    goals_against: u32,
    faults: u32,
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
            out,
        } => {
            let team_size = validate_team_size(team_size)?;
            let preset = normalize_preset(&preset)?;
            let mut red_bot = create_bot(&red)?;
            let mut blue_bot = create_bot(&blue)?;
            let opts = MatchOptions {
                seed,
                team_size,
                preset,
                max_ticks,
                score_limit,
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
            out_dir,
        } => {
            if bots.len() < 2 {
                return Err("tournament requires at least 2 bots".to_string());
            }
            if seeds == 0 {
                return Err("--seeds must be at least 1".to_string());
            }
            let team_size = validate_team_size(team_size)?;
            let preset = normalize_preset(&preset)?;
            for name in &bots {
                create_bot(name)?;
            }
            if let Some(ref dir) = out_dir {
                fs::create_dir_all(dir).map_err(|e| format!("failed to create out_dir: {e}"))?;
            }

            let mut standings: BTreeMap<String, BotStats> = BTreeMap::new();
            let mut total_matches = 0u32;
            let mut total_ticks = 0u64;
            let mut total_ms = 0.0_f64;

            for i in 0..bots.len() {
                for j in 0..bots.len() {
                    if i == j {
                        continue;
                    }
                    for s in 1..=seeds {
                        let mut red_bot = create_bot(&bots[i])?;
                        let mut blue_bot = create_bot(&bots[j])?;
                        let opts = MatchOptions {
                            seed: s,
                            team_size,
                            preset: preset.clone(),
                            max_ticks,
                            score_limit,
                            ..MatchOptions::default()
                        };
                        let replay = run_match(red_bot.as_mut(), blue_bot.as_mut(), &opts);
                        let m = &replay.metadata;

                        total_matches += 1;
                        total_ticks += m.total_ticks as u64;
                        total_ms += m.elapsed_ms;

                        {
                            let r = standings.entry(m.red_team.clone()).or_default();
                            r.played += 1;
                            r.goals_for += m.final_score[0] as u32;
                            r.goals_against += m.final_score[1] as u32;
                            r.faults += m.red_faults;
                            if m.final_score[0] > m.final_score[1] {
                                r.wins += 1;
                            } else if m.final_score[0] < m.final_score[1] {
                                r.losses += 1;
                            } else {
                                r.draws += 1;
                            }
                        }
                        {
                            let b = standings.entry(m.blue_team.clone()).or_default();
                            b.played += 1;
                            b.goals_for += m.final_score[1] as u32;
                            b.goals_against += m.final_score[0] as u32;
                            b.faults += m.blue_faults;
                            if m.final_score[1] > m.final_score[0] {
                                b.wins += 1;
                            } else if m.final_score[1] < m.final_score[0] {
                                b.losses += 1;
                            } else {
                                b.draws += 1;
                            }
                        }

                        if let Some(ref dir) = out_dir {
                            let file_name = format!(
                                "{}_vs_{}_seed{}.replay.json",
                                bots[i].to_ascii_lowercase(),
                                bots[j].to_ascii_lowercase(),
                                s
                            );
                            let path = dir.join(file_name);
                            let json = serde_json::to_string(&replay)
                                .map_err(|e| format!("failed to serialize replay: {e}"))?;
                            fs::write(&path, json)
                                .map_err(|e| format!("failed to write {}: {e}", path.display()))?;
                        }
                    }
                }
            }

            let mut rows: Vec<_> = standings.into_iter().collect();
            rows.sort_by(|a, b| {
                let pts_a = a.1.wins * 3 + a.1.draws;
                let pts_b = b.1.wins * 3 + b.1.draws;
                let gd_a = a.1.goals_for as i32 - a.1.goals_against as i32;
                let gd_b = b.1.goals_for as i32 - b.1.goals_against as i32;
                pts_b.cmp(&pts_a).then_with(|| gd_b.cmp(&gd_a))
            });

            println!(
                "\nTournament Complete: {total_matches} matches, {total_ticks} ticks in {:.2} ms ({:.0} ticks/sec)",
                total_ms,
                if total_ms > 0.0 {
                    (total_ticks as f64) / (total_ms / 1000.0)
                } else {
                    0.0
                }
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
        } => {
            let text = fs::read_to_string(&replay)
                .map_err(|e| format!("failed to read {}: {e}", replay.display()))?;
            let parsed: ReplayFile = serde_json::from_str(&text)
                .map_err(|e| format!("failed to parse replay JSON: {e}"))?;
            let start = std::time::Instant::now();
            export_replay_to_mp4(&parsed, &out, width, height)?;
            println!(
                "Exported {} frames ({}x{} @ 60fps) to {} in {:.2}s",
                u64::from(parsed.metadata.total_ticks) + 1,
                width,
                height,
                out.display(),
                start.elapsed().as_secs_f64()
            );
        }
    }

    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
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
        };
        let replay = run_match(&mut red, &mut blue, &opts);
        assert!(
            replay.metadata.final_score[0] >= 1,
            "ChaserBot should score against IdleBot: {:?}",
            replay.metadata.final_score
        );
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
        oversized_team.metadata.team_size = 4;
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
        crate::video::render_frame(&mut pixmap, &obs, state.config.goalpost_radius, &trail);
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
}
