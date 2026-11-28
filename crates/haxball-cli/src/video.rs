//! Deterministic headless 60 FPS MP4 video exporter using `tiny-skia` and `ffmpeg`.

use std::collections::VecDeque;
use std::io::Write;
use std::path::Path;
use std::process::{Command, Stdio};

use base64::engine::general_purpose::STANDARD as BASE64;
use base64::Engine as _;
use haxball_core::{
    GamePhase, GameState, ObservationSnapshot, PlayerInput, StadiumConfig, StatWeights, Team,
    MAX_PLAYERS,
};
use tiny_skia::{Color, FillRule, Paint, PathBuilder, Pixmap, Rect, Stroke, StrokeDash, Transform};

use crate::replay::{sanitize_jitter, ReplayFile, REPLAY_FORMAT_VERSION};

const MAX_TRAIL_POINTS: usize = 14;
const HUD_HEIGHT: f32 = 52.0;

/// Minimal 3x5 bitmap glyphs for digits `0-9` and `:` / `-` so headless video rendering needs no system fonts.
fn glyph_3x5(ch: char) -> [u8; 5] {
    match ch {
        '0' => [0b111, 0b101, 0b101, 0b101, 0b111],
        '1' => [0b010, 0b110, 0b010, 0b010, 0b111],
        '2' => [0b111, 0b001, 0b111, 0b100, 0b111],
        '3' => [0b111, 0b001, 0b111, 0b001, 0b111],
        '4' => [0b101, 0b101, 0b111, 0b001, 0b001],
        '5' => [0b111, 0b100, 0b111, 0b001, 0b111],
        '6' => [0b111, 0b100, 0b111, 0b101, 0b111],
        '7' => [0b111, 0b001, 0b001, 0b010, 0b010],
        '8' => [0b111, 0b101, 0b111, 0b101, 0b111],
        '9' => [0b111, 0b101, 0b111, 0b001, 0b111],
        ':' => [0b000, 0b010, 0b000, 0b010, 0b000],
        '-' => [0b000, 0b000, 0b111, 0b000, 0b000],
        _ => [0; 5],
    }
}

fn draw_bitmap_text(
    pixmap: &mut Pixmap,
    text: &str,
    x: f32,
    y: f32,
    pixel_size: f32,
    color: Color,
) {
    let mut paint = Paint::default();
    paint.set_color(color);
    let mut cursor_x = x;
    for ch in text.chars() {
        let rows = glyph_3x5(ch);
        for (ry, &bits) in rows.iter().enumerate() {
            for rx in 0..3 {
                if (bits & (1 << (2 - rx))) != 0 {
                    if let Some(rect) = Rect::from_xywh(
                        cursor_x + rx as f32 * pixel_size,
                        y + ry as f32 * pixel_size,
                        pixel_size,
                        pixel_size,
                    ) {
                        pixmap.fill_rect(rect, &paint, Transform::identity(), None);
                    }
                }
            }
        }
        cursor_x += pixel_size * 4.0;
    }
}

fn fill_circle(pixmap: &mut Pixmap, cx: f32, cy: f32, r: f32, color: Color, xf: Transform) {
    let Some(path) = PathBuilder::from_circle(cx, cy, r) else {
        return;
    };
    let mut paint = Paint {
        anti_alias: true,
        ..Paint::default()
    };
    paint.set_color(color);
    pixmap.fill_path(&path, &paint, FillRule::Winding, xf, None);
}

fn stroke_circle(
    pixmap: &mut Pixmap,
    cx: f32,
    cy: f32,
    r: f32,
    width: f32,
    color: Color,
    xf: Transform,
) {
    let Some(path) = PathBuilder::from_circle(cx, cy, r) else {
        return;
    };
    let mut paint = Paint {
        anti_alias: true,
        ..Paint::default()
    };
    paint.set_color(color);
    let stroke = Stroke {
        width,
        ..Stroke::default()
    };
    pixmap.stroke_path(&path, &paint, &stroke, xf, None);
}

fn stroke_line(
    pixmap: &mut Pixmap,
    p0: (f32, f32),
    p1: (f32, f32),
    stroke: &Stroke,
    color: Color,
    xf: Transform,
) {
    let mut pb = PathBuilder::new();
    pb.move_to(p0.0, p0.1);
    pb.line_to(p1.0, p1.1);
    let Some(path) = pb.finish() else {
        return;
    };
    let mut paint = Paint {
        anti_alias: true,
        ..Paint::default()
    };
    paint.set_color(color);
    pixmap.stroke_path(&path, &paint, stroke, xf, None);
}

/// Renders a single match frame into `pixmap` (opaque RGBA).
pub fn render_frame(
    pixmap: &mut Pixmap,
    obs: &ObservationSnapshot,
    goalpost_radius: f32,
    stamina_enabled: bool,
    variable_kick_enabled: bool,
    trail: &VecDeque<(f32, f32)>,
    seam_angle: f32,
) {
    let w = pixmap.width() as f32;
    let h = pixmap.height() as f32;

    // 1. Solid background
    pixmap.fill(Color::from_rgba8(27, 38, 32, 255));

    // 2. Top HUD scoreboard bar
    let mut hud_paint = Paint::default();
    hud_paint.set_color(Color::from_rgba8(15, 23, 42, 255));
    if let Some(r) = Rect::from_xywh(0.0, 0.0, w, HUD_HEIGHT) {
        pixmap.fill_rect(r, &hud_paint, Transform::identity(), None);
    }

    // Red & Blue score badges + clock
    fill_circle(
        pixmap,
        w * 0.5 - 125.0,
        HUD_HEIGHT * 0.5,
        8.0,
        Color::from_rgba8(239, 68, 68, 255),
        Transform::identity(),
    );
    fill_circle(
        pixmap,
        w * 0.5 + 125.0,
        HUD_HEIGHT * 0.5,
        8.0,
        Color::from_rgba8(59, 130, 246, 255),
        Transform::identity(),
    );

    let score_str = format!("{} - {}", obs.scores[0], obs.scores[1]);
    let score_w = score_str.len() as f32 * 4.0 * 4.5;
    draw_bitmap_text(
        pixmap,
        &score_str,
        w * 0.5 - score_w * 0.5,
        14.0,
        4.5,
        Color::from_rgba8(248, 250, 252, 255),
    );

    let secs_left = obs.time_remaining_ticks.div_ceil(60);
    let clock_str = format!("{:02}:{:02}", secs_left / 60, secs_left % 60);
    draw_bitmap_text(
        pixmap,
        &clock_str,
        24.0,
        18.0,
        3.2,
        Color::from_rgba8(148, 163, 184, 255),
    );

    // 3. World-to-screen transform below HUD
    let pad = 28.0;
    let arena_h = (h - HUD_HEIGHT).max(100.0);
    let world_w = obs.outer_half_width * 2.0 + obs.goal_depth * 0.4;
    let world_h = obs.outer_half_height * 2.0;
    let scale = ((w - pad * 2.0) / world_w)
        .min((arena_h - pad * 2.0) / world_h)
        .max(0.1);

    let xf = Transform::from_translate(w * 0.5, HUD_HEIGHT + arena_h * 0.5).pre_scale(scale, scale);

    let pw = obs.pitch_half_width;
    let ph = obs.pitch_half_height;
    let ow = obs.outer_half_width;
    let oh = obs.outer_half_height;
    let gh = obs.goal_half_height;
    let gd = obs.goal_depth;
    let kr = obs.kickoff_radius;

    // Outer apron
    let mut apron_paint = Paint::default();
    apron_paint.set_color(Color::from_rgba8(56, 87, 60, 255));
    if let Some(r) = Rect::from_xywh(-ow, -oh, ow * 2.0, oh * 2.0) {
        pixmap.fill_rect(r, &apron_paint, xf, None);
    }

    // Striped turf
    let stripes = 10;
    let stripe_w = (pw * 2.0) / stripes as f32;
    for i in 0..stripes {
        let mut p = Paint::default();
        p.set_color(if i % 2 == 0 {
            Color::from_rgba8(92, 140, 88, 255)
        } else {
            Color::from_rgba8(83, 129, 79, 255)
        });
        if let Some(r) = Rect::from_xywh(-pw + i as f32 * stripe_w, -ph, stripe_w + 0.5, ph * 2.0) {
            pixmap.fill_rect(r, &p, xf, None);
        }
    }

    // Pitch markings
    let line_color = Color::from_rgba8(240, 250, 240, 200);
    let line_stroke = Stroke {
        width: 2.5,
        ..Stroke::default()
    };
    stroke_line(pixmap, (-pw, -ph), (pw, -ph), &line_stroke, line_color, xf);
    stroke_line(pixmap, (-pw, ph), (pw, ph), &line_stroke, line_color, xf);
    stroke_line(pixmap, (-pw, -ph), (-pw, ph), &line_stroke, line_color, xf);
    stroke_line(pixmap, (pw, -ph), (pw, ph), &line_stroke, line_color, xf);
    stroke_line(pixmap, (0.0, -ph), (0.0, ph), &line_stroke, line_color, xf);
    stroke_circle(pixmap, 0.0, 0.0, kr, 2.5, line_color, xf);
    fill_circle(pixmap, 0.0, 0.0, 4.0, line_color, xf);

    // Kickoff barrier indicator
    if matches!(obs.phase, GamePhase::KickoffRed | GamePhase::KickoffBlue) {
        let ko_color = if obs.phase == GamePhase::KickoffRed {
            Color::from_rgba8(239, 68, 68, 185)
        } else {
            Color::from_rgba8(59, 130, 246, 185)
        };
        let dash_stroke = Stroke {
            width: 3.0,
            dash: StrokeDash::new(vec![8.0, 6.0], 0.0),
            ..Stroke::default()
        };
        stroke_line(pixmap, (0.0, -oh), (0.0, -kr), &dash_stroke, ko_color, xf);
        stroke_line(pixmap, (0.0, kr), (0.0, oh), &dash_stroke, ko_color, xf);
    }

    // Goal nets
    let mut left_net = Paint::default();
    left_net.set_color(Color::from_rgba8(239, 68, 68, 45));
    if let Some(r) = Rect::from_xywh(-pw - gd, -gh, gd, gh * 2.0) {
        pixmap.fill_rect(r, &left_net, xf, None);
    }
    let mut right_net = Paint::default();
    right_net.set_color(Color::from_rgba8(59, 130, 246, 45));
    if let Some(r) = Rect::from_xywh(pw, -gh, gd, gh * 2.0) {
        pixmap.fill_rect(r, &right_net, xf, None);
    }

    let net_frame = Color::from_rgba8(217, 226, 236, 255);
    stroke_line(
        pixmap,
        (-pw, -gh),
        (-pw - gd, -gh),
        &line_stroke,
        net_frame,
        xf,
    );
    stroke_line(
        pixmap,
        (-pw - gd, -gh),
        (-pw - gd, gh),
        &line_stroke,
        net_frame,
        xf,
    );
    stroke_line(
        pixmap,
        (-pw - gd, gh),
        (-pw, gh),
        &line_stroke,
        net_frame,
        xf,
    );

    stroke_line(
        pixmap,
        (pw, -gh),
        (pw + gd, -gh),
        &line_stroke,
        net_frame,
        xf,
    );
    stroke_line(
        pixmap,
        (pw + gd, -gh),
        (pw + gd, gh),
        &line_stroke,
        net_frame,
        xf,
    );
    stroke_line(pixmap, (pw + gd, gh), (pw, gh), &line_stroke, net_frame, xf);

    // Goalposts
    let posts = [
        (-pw, -gh, Color::from_rgba8(252, 165, 165, 255)),
        (-pw, gh, Color::from_rgba8(252, 165, 165, 255)),
        (pw, -gh, Color::from_rgba8(147, 197, 253, 255)),
        (pw, gh, Color::from_rgba8(147, 197, 253, 255)),
    ];
    let dark = Color::from_rgba8(17, 24, 39, 255);
    for (px, py, col) in posts {
        fill_circle(pixmap, px, py, goalpost_radius, col, xf);
        stroke_circle(pixmap, px, py, goalpost_radius, 2.0, dark, xf);
    }

    // Ball motion trail (tinted cyan/magenta by ball angular velocity when spinning)
    let trail_len = trail.len();
    if trail_len >= 2 {
        let omega = obs.ball.omega;
        let spin_abs = omega.abs();
        let (tr_r, tr_g, tr_b) = if spin_abs > 0.15 {
            let blend = ((spin_abs - 0.15) / 0.85).clamp(0.0, 1.0);
            if omega > 0.0 {
                // Cyan tint for +omega
                (
                    (255.0 - 221.0 * blend) as u8,
                    (255.0 - 44.0 * blend) as u8,
                    (255.0 - 17.0 * blend) as u8,
                )
            } else {
                // Magenta/orange tint for -omega
                (
                    255u8,
                    (255.0 - 155.0 * blend) as u8,
                    (255.0 - 75.0 * blend) as u8,
                )
            }
        } else {
            (255u8, 255u8, 255u8)
        };
        let alpha_boost = if spin_abs > 0.15 {
            56.0 + 70.0 * spin_abs.clamp(0.0, 1.0)
        } else {
            56.0
        };
        for (i, &(tx, ty)) in trail.iter().enumerate() {
            let frac = (i + 1) as f32 / trail_len as f32;
            let alpha = (frac * alpha_boost).clamp(0.0, 255.0) as u8;
            fill_circle(
                pixmap,
                tx,
                ty,
                obs.ball.radius * (0.35 + 0.55 * frac),
                Color::from_rgba8(tr_r, tr_g, tr_b, alpha),
                xf,
            );
        }
    }

    // Players
    for p in obs.players.iter().take(obs.active_players) {
        if p.kick_flash > 0 {
            let prog = 1.0 - (p.kick_flash as f32 / 8.0);
            let fade = 1.0 - prog;
            if variable_kick_enabled {
                let (lum, flash_w, base_r, expand, rgb) = match p.last_kick_power {
                    1 => (0.40_f32, 1.6_f32, 3.0_f32, 6.0_f32, (203u8, 213u8, 225u8)), // Soft (dim)
                    2 => (0.68_f32, 2.2_f32, 3.5_f32, 8.5_f32, (226u8, 232u8, 240u8)), // Medium
                    3 => (1.00_f32, 3.6_f32, 5.0_f32, 13.0_f32, (254u8, 240u8, 138u8)), // Power (blazing)
                    _ => (0.92_f32, 2.7_f32, 4.0_f32, 10.0_f32, (255u8, 255u8, 255u8)), // Standard
                };
                let alpha = (fade * lum * 255.0).clamp(0.0, 255.0) as u8;
                if p.last_kick_power == 3 {
                    let halo_alpha = (fade * 0.42 * 255.0).clamp(0.0, 255.0) as u8;
                    stroke_circle(
                        pixmap,
                        p.x,
                        p.y,
                        p.radius + base_r + prog * expand + 2.5,
                        5.5,
                        Color::from_rgba8(250, 204, 21, halo_alpha),
                        xf,
                    );
                }
                stroke_circle(
                    pixmap,
                    p.x,
                    p.y,
                    p.radius + base_r + prog * expand,
                    flash_w,
                    Color::from_rgba8(rgb.0, rgb.1, rgb.2, alpha),
                    xf,
                );
            } else {
                let alpha = (fade * 255.0) as u8;
                stroke_circle(
                    pixmap,
                    p.x,
                    p.y,
                    p.radius + 4.0 + prog * 10.0,
                    2.5,
                    Color::from_rgba8(255, 255, 255, alpha),
                    xf,
                );
            }
        }

        let fill = if p.team == Team::Red {
            Color::from_rgba8(229, 80, 57, 255)
        } else {
            Color::from_rgba8(59, 130, 246, 255)
        };
        fill_circle(pixmap, p.x, p.y, p.radius, fill, xf);

        let (ring_w, ring_col) = if p.is_kicking {
            (3.2, Color::from_rgba8(255, 255, 255, 255))
        } else {
            (2.2, dark)
        };
        stroke_circle(pixmap, p.x, p.y, p.radius, ring_w, ring_col, xf);

        if stamina_enabled {
            // Subtle edge overlay for sprinting (amber-gold) or recovering (soft emerald)
            match p.stamina_state {
                1 => stroke_circle(
                    pixmap,
                    p.x,
                    p.y,
                    p.radius + 1.8,
                    2.0,
                    Color::from_rgba8(251, 191, 36, 184),
                    xf,
                ),
                2 => stroke_circle(
                    pixmap,
                    p.x,
                    p.y,
                    p.radius + 1.5,
                    1.6,
                    Color::from_rgba8(74, 222, 128, 88),
                    xf,
                ),
                3 => stroke_circle(
                    pixmap,
                    p.x,
                    p.y,
                    p.radius + 1.7,
                    2.0,
                    Color::from_rgba8(74, 222, 128, 158),
                    xf,
                ),
                _ => {}
            }
            let bar_w = p.radius * 2.0;
            let bar_h = 3.5;
            let bx = p.x - bar_w * 0.5;
            let by = p.y + p.radius + 3.5;
            let mut bg = Paint::default();
            bg.set_color(Color::from_rgba8(15, 23, 42, 200));
            if let Some(r) = Rect::from_xywh(bx, by, bar_w, bar_h) {
                pixmap.fill_rect(r, &bg, xf, None);
            }
            let st = (p.stamina / p.max_stamina.max(1e-6)).clamp(0.0, 1.0);
            if st > 0.01 {
                let st_col = if st > 0.5 {
                    Color::from_rgba8(34, 197, 94, 240)
                } else if st > 0.25 {
                    Color::from_rgba8(245, 158, 11, 240)
                } else {
                    Color::from_rgba8(239, 68, 68, 240)
                };
                let mut fg = Paint::default();
                fg.set_color(st_col);
                if let Some(r) = Rect::from_xywh(bx, by, bar_w * st, bar_h) {
                    pixmap.fill_rect(r, &fg, xf, None);
                }
            }
        }
    }

    // Ball
    fill_circle(
        pixmap,
        obs.ball.x,
        obs.ball.y,
        obs.ball.radius,
        Color::from_rgba8(248, 250, 252, 255),
        xf,
    );
    // Spinning seam indicator when ball angular velocity is active
    if obs.ball.omega.abs() > 0.15 {
        let r = obs.ball.radius * 0.85;
        let dx = seam_angle.cos() * r;
        let dy = seam_angle.sin() * r;
        let seam_col = if obs.ball.omega > 0.0 {
            Color::from_rgba8(6, 182, 212, 230)
        } else {
            Color::from_rgba8(236, 72, 153, 230)
        };
        let seam_stroke = Stroke {
            width: 2.2,
            ..Stroke::default()
        };
        stroke_line(
            pixmap,
            (obs.ball.x - dx, obs.ball.y - dy),
            (obs.ball.x + dx, obs.ball.y + dy),
            &seam_stroke,
            seam_col,
            xf,
        );
    }
    stroke_circle(
        pixmap,
        obs.ball.x,
        obs.ball.y,
        obs.ball.radius,
        2.0,
        dark,
        xf,
    );
}

/// Replays a `.replay.json` deterministically at 60 FPS and encodes an H.264 `.mp4` via `ffmpeg`.
pub fn export_replay_to_mp4(
    replay: &ReplayFile,
    out_path: &Path,
    width: u32,
    height: u32,
) -> Result<(), String> {
    if replay.metadata.version != REPLAY_FORMAT_VERSION {
        return Err(format!(
            "unsupported replay version {} (expected {})",
            replay.metadata.version, REPLAY_FORMAT_VERSION
        ));
    }
    if !(1..=MAX_PLAYERS / 2).contains(&replay.metadata.team_size) {
        return Err(format!("invalid team_size {}", replay.metadata.team_size));
    }
    if width < 320 || height < 240 || !width.is_multiple_of(2) || !height.is_multiple_of(2) {
        return Err("video width and height must be even integers >= 320x240".to_string());
    }

    let raw_inputs = BASE64
        .decode(&replay.inputs_b64)
        .map_err(|e| format!("failed to decode inputs_b64: {e}"))?;
    let stride = replay.metadata.team_size * 2;
    let expected_len = (replay.metadata.total_ticks as usize)
        .checked_mul(stride)
        .ok_or_else(|| "replay input size overflow".to_string())?;
    if raw_inputs.len() != expected_len {
        return Err(format!(
            "input length mismatch: got {}, expected {}",
            raw_inputs.len(),
            expected_len
        ));
    }

    let raw_curves = if let Some(ref b64) = replay.curves_b64 {
        let decoded = BASE64
            .decode(b64)
            .map_err(|e| format!("failed to decode curves_b64: {e}"))?;
        if decoded.len() != expected_len {
            return Err(format!(
                "curves length mismatch: got {}, expected {}",
                decoded.len(),
                expected_len
            ));
        }
        Some(decoded)
    } else {
        None
    };

    if let Some(parent) = out_path.parent() {
        if !parent.as_os_str().is_empty() {
            std::fs::create_dir_all(parent)
                .map_err(|e| format!("failed to create output directory: {e}"))?;
        }
    }

    let mut cfg = StadiumConfig::from_preset(&replay.metadata.stadium_preset);
    cfg.match_duration_ticks = replay.metadata.match_duration_ticks;
    cfg.score_limit = replay.metadata.score_limit;
    cfg.kickoff_jitter = sanitize_jitter(replay.metadata.kickoff_jitter);
    replay.metadata.apply_feature_flags(&mut cfg);

    let mut state = GameState::with_config(replay.metadata.seed, replay.metadata.team_size, cfg);
    if cfg.player_stats_enabled {
        if let Some(ref weights) = replay.metadata.player_stat_weights {
            let core_weights: Vec<StatWeights> = weights.iter().copied().map(Into::into).collect();
            state.set_player_stat_weights(&core_weights);
        }
    }
    let mut pixmap =
        Pixmap::new(width, height).ok_or_else(|| "failed to allocate render pixmap".to_string())?;
    let mut trail: VecDeque<(f32, f32)> = VecDeque::with_capacity(MAX_TRAIL_POINTS + 1);
    let mut last_phase = state.phase;
    let mut seam_angle: f32 = 0.0;

    let size_arg = format!("{width}x{height}");
    let mut child = Command::new("ffmpeg")
        .args([
            "-y",
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgba",
            "-s",
            &size_arg,
            "-r",
            "60",
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
        ])
        .arg(out_path)
        .stdin(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("failed to spawn ffmpeg (is ffmpeg installed?): {e}"))?;

    let mut stdin = child
        .stdin
        .take()
        .ok_or_else(|| "failed to open ffmpeg stdin".to_string())?;

    let pipe_result = (|| -> Result<(), String> {
        let mut write_frame = |st: &GameState,
                               pm: &mut Pixmap,
                               tr: &mut VecDeque<(f32, f32)>,
                               prev_phase: &mut GamePhase,
                               seam: &mut f32|
         -> Result<(), String> {
            let obs = st.observe();
            let entered_ko = matches!(obs.phase, GamePhase::KickoffRed | GamePhase::KickoffBlue)
                && *prev_phase != obs.phase;
            if entered_ko {
                tr.clear();
                *seam = 0.0;
            }
            *prev_phase = obs.phase;
            *seam += obs.ball.omega * 0.45;

            let speed_sq = obs.ball.vx * obs.ball.vx + obs.ball.vy * obs.ball.vy;
            if speed_sq > 0.25 {
                tr.push_back((obs.ball.x, obs.ball.y));
                if tr.len() > MAX_TRAIL_POINTS {
                    tr.pop_front();
                }
            } else if !tr.is_empty() {
                tr.pop_front();
            }

            render_frame(
                pm,
                &obs,
                st.config.goalpost_radius,
                st.config.stamina_enabled,
                st.config.variable_kick_enabled,
                tr,
                *seam,
            );
            stdin
                .write_all(pm.data())
                .map_err(|e| format!("failed to pipe frame to ffmpeg: {e}"))
        };

        // Frame 0 (initial kickoff state)
        write_frame(
            &state,
            &mut pixmap,
            &mut trail,
            &mut last_phase,
            &mut seam_angle,
        )?;

        let mut tick_inputs = [PlayerInput::default(); MAX_PLAYERS];
        for t in 0..(replay.metadata.total_ticks as usize) {
            let base = t * stride;
            for i in 0..stride {
                let curve = raw_curves
                    .as_ref()
                    .map(|c| c[base + i] as i8)
                    .unwrap_or(0);
                tick_inputs[i] = PlayerInput::with_curve(raw_inputs[base + i], curve);
            }
            state.step(&tick_inputs[..stride]);
            write_frame(
                &state,
                &mut pixmap,
                &mut trail,
                &mut last_phase,
                &mut seam_angle,
            )?;
        }
        Ok(())
    })();

    drop(stdin);
    if let Err(pipe_err) = pipe_result {
        let _ = child.kill();
        let stderr = child
            .wait_with_output()
            .map(|o| String::from_utf8_lossy(&o.stderr).trim().to_string())
            .unwrap_or_default();
        return if stderr.is_empty() {
            Err(pipe_err)
        } else {
            Err(format!("{pipe_err} (ffmpeg stderr: {stderr})"))
        };
    }

    let output = child
        .wait_with_output()
        .map_err(|e| format!("failed to wait on ffmpeg: {e}"))?;
    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("ffmpeg exited with {}: {}", output.status, stderr));
    }

    Ok(())
}
