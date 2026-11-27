//! Unit tests verifying physics invariants, kickoff bitmasks, goal detection, and bit-exact determinism.

use crate::math::Vec2;
use crate::physics::{resolve_disc_disc, resolve_disc_plane, resolve_disc_segment};
use crate::stadium::StadiumConfig;
use crate::state::GameState;
use crate::types::{collision_flags, ArcGeometry, Disk, GamePhase, Plane, PlayerInput, Segment};

#[test]
fn elastic_head_on_collision_conserves_momentum() {
    let mut a = Disk {
        pos: Vec2::new(-9.0, 0.0),
        vel: Vec2::new(4.0, 0.0),
        radius: 10.0,
        inv_mass: 0.5, // mass = 2.0
        damping: 1.0,
        b_coef: 1.0,
        c_group: collision_flags::RED,
        c_mask: collision_flags::ALL,
    };
    let mut b = Disk {
        pos: Vec2::new(9.0, 0.0),
        vel: Vec2::new(-2.0, 0.0),
        radius: 10.0,
        inv_mass: 1.0, // mass = 1.0
        damping: 1.0,
        b_coef: 1.0,
        c_group: collision_flags::BALL,
        c_mask: collision_flags::ALL,
    };

    let p_before = (1.0 / a.inv_mass) * a.vel.x + (1.0 / b.inv_mass) * b.vel.x;
    assert!(resolve_disc_disc(&mut a, &mut b));
    let p_after = (1.0 / a.inv_mass) * a.vel.x + (1.0 / b.inv_mass) * b.vel.x;

    assert!(
        (p_before - p_after).abs() < 1e-4,
        "momentum mismatch: {p_before} vs {p_after}"
    );
    assert!(
        (b.pos.x - a.pos.x) >= a.radius + b.radius - 1e-4,
        "discs still overlapping after separation"
    );
}

#[test]
fn curved_arc_blocks_disc_from_both_sides() {
    // Right semicircle of radius 75 centered at origin
    let arc = Segment::circular_arc(
        Vec2::new(0.0, -75.0),
        Vec2::new(0.0, 75.0),
        ArcGeometry::from_endpoints(
            Vec2::new(0.0, -75.0),
            Vec2::new(0.0, 75.0),
            Vec2::ZERO,
            75.0,
            Vec2::new(75.0, 0.0),
        ),
        0.5,
        collision_flags::RED_KO,
        collision_flags::BLUE | collision_flags::RED,
    );

    // Blue approaching from outside (+X)
    let mut blue = Disk {
        pos: Vec2::new(85.0, 0.0), // overlaps r=75 with radius=15 (85 < 90)
        vel: Vec2::new(-3.0, 0.0),
        radius: 15.0,
        inv_mass: 0.5,
        damping: 0.96,
        b_coef: 0.5,
        c_group: collision_flags::BLUE,
        c_mask: collision_flags::RED_KO,
    };
    assert!(resolve_disc_segment(&mut blue, &arc));
    assert!(
        blue.pos.x >= 89.99,
        "blue should be pushed outside arc: {}",
        blue.pos.x
    );
    assert!(
        blue.vel.x > 0.0,
        "blue velocity should reflect outward: {}",
        blue.vel.x
    );

    // Red approaching from inside (< 75)
    let mut red = Disk {
        pos: Vec2::new(65.0, 0.0), // overlaps r=75 from inside (75 - 65 = 10 < 15)
        vel: Vec2::new(3.0, 0.0),
        radius: 15.0,
        inv_mass: 0.5,
        damping: 0.96,
        b_coef: 0.5,
        c_group: collision_flags::RED,
        c_mask: collision_flags::RED_KO,
    };
    assert!(resolve_disc_segment(&mut red, &arc));
    assert!(
        red.pos.x <= 60.01,
        "red should be kept inside arc: {}",
        red.pos.x
    );
    assert!(
        red.vel.x < 0.0,
        "red velocity should reflect inward: {}",
        red.vel.x
    );
}

#[test]
fn plane_collision_keeps_disc_inside_bounds() {
    let plane = Plane {
        normal: Vec2::new(1.0, 0.0),
        dist: -420.0,
        b_coef: 0.5,
        c_group: collision_flags::WALL,
        c_mask: collision_flags::RED,
    };
    let mut disc = Disk {
        pos: Vec2::new(-415.0, 0.0),
        vel: Vec2::new(-5.0, 0.0),
        radius: 15.0,
        inv_mass: 0.5,
        damping: 1.0,
        b_coef: 0.5,
        c_group: collision_flags::RED,
        c_mask: collision_flags::WALL,
    };
    assert!(resolve_disc_plane(&mut disc, &plane));
    assert!((disc.pos.x - (-405.0)).abs() < 1e-4);
    assert!(disc.vel.x > 0.0);
}

#[test]
fn kickoff_barrier_blocks_defending_team_until_ball_touch() {
    let mut state = GameState::new(42, 1);
    assert_eq!(state.phase, GamePhase::KickoffRed);

    // Blue (index 1) runs left toward the center circle while Red stands still
    let blue_left = [
        PlayerInput(PlayerInput::NONE),
        PlayerInput(PlayerInput::LEFT),
    ];
    for _ in 0..120 {
        state.step(&blue_left);
    }

    assert_eq!(state.phase, GamePhase::KickoffRed);
    let min_blue_x = state.config.kickoff_radius + state.config.player_radius - 0.5;
    assert!(
        state.players[1].pos.x >= min_blue_x,
        "Blue crossed kickoff circle barrier: x = {}, min = {}",
        state.players[1].pos.x,
        min_blue_x
    );

    // Now Red runs right and touches the ball at (0, 0)
    let red_right = [
        PlayerInput(PlayerInput::RIGHT),
        PlayerInput(PlayerInput::LEFT),
    ];
    for _ in 0..150 {
        state.step(&red_right);
        if state.phase == GamePhase::Playing {
            break;
        }
    }
    assert_eq!(
        state.phase,
        GamePhase::Playing,
        "Ball touch should clear kickoff phase"
    );

    // Verify kickoff flags were cleared from player collision masks
    assert_eq!(state.players[1].c_mask & collision_flags::RED_KO, 0);
    assert_eq!(state.players[1].c_mask & collision_flags::BLUE_KO, 0);
}

#[test]
fn kick_applies_impulse_and_sets_cooldown() {
    let mut state = GameState::new(7, 1);
    // Place Red right behind the ball within kick margin
    state.players[0].pos = Vec2::new(-27.0, 0.0);
    state.ball.pos = Vec2::ZERO;

    state.step(&[
        PlayerInput(PlayerInput::KICK),
        PlayerInput(PlayerInput::NONE),
    ]);

    assert!(
        state.ball.vel.x > 4.0,
        "Ball should receive strong +X kick impulse: {}",
        state.ball.vel.x
    );
    assert_eq!(state.kick_cooldowns[0], state.config.kick_cooldown_ticks);
    assert_eq!(
        state.phase,
        GamePhase::Playing,
        "Kicking the ball starts play"
    );
}

#[test]
fn goal_detection_increments_score_and_resets_to_conceding_team_kickoff() {
    let mut cfg = StadiumConfig::classic();
    cfg.goal_reset_ticks = 10;
    let mut state = GameState::with_config(1, 1, cfg);
    state.phase = GamePhase::Playing;

    // Shoot ball into Blue's goal (+X)
    state.ball.pos = Vec2::new(cfg.pitch_half_width + cfg.ball_radius - 1.0, 0.0);
    state.ball.vel = Vec2::new(8.0, 0.0);

    state.step(&[PlayerInput::default(), PlayerInput::default()]);
    assert_eq!(state.scores, [1, 0]);
    assert_eq!(state.phase, GamePhase::GoalScored);

    // Advance through celebration timer
    for _ in 0..10 {
        state.step(&[PlayerInput::default(), PlayerInput::default()]);
    }
    assert_eq!(state.phase, GamePhase::KickoffBlue);
    assert_eq!(state.ball.pos, Vec2::ZERO);
}

#[test]
fn bit_exact_determinism_over_full_match_and_snapshot_roundtrip() {
    let mut s1 = GameState::new(12345, 2);
    let mut s2 = GameState::new(12345, 2);

    let mut mid_snapshot: Option<Vec<u8>> = None;

    for t in 0..1200_u32 {
        let inputs = [
            PlayerInput(((t / 7) as u8) & 0x1F),
            PlayerInput(((t / 11 + 3) as u8) & 0x1F),
            PlayerInput(((t / 5 + 9) as u8) & 0x1F),
            PlayerInput(((t / 13 + 17) as u8) & 0x1F),
        ];
        s1.step(&inputs);
        s2.step(&inputs);

        if t == 600 {
            mid_snapshot = Some(s1.to_bytes());
        }
    }

    assert_eq!(
        s1.state_hash(),
        s2.state_hash(),
        "Two identical runs diverged"
    );

    // Verify restoring tick-600 snapshot and re-running ticks 601..1200 yields exact same hash
    let mut s3 = GameState::new(12345, 2);
    s3.load_bytes(mid_snapshot.as_ref().unwrap()).unwrap();
    for t in 601..1200_u32 {
        let inputs = [
            PlayerInput(((t / 7) as u8) & 0x1F),
            PlayerInput(((t / 11 + 3) as u8) & 0x1F),
            PlayerInput(((t / 5 + 9) as u8) & 0x1F),
            PlayerInput(((t / 13 + 17) as u8) & 0x1F),
        ];
        s3.step(&inputs);
    }

    assert_eq!(
        s1.state_hash(),
        s3.state_hash(),
        "Snapshot restore + replay diverged from continuous simulation"
    );
}

#[test]
fn snapshot_load_validates_errors_and_clears_inactive_slots() {
    let mut s_1v1 = GameState::new(11, 1);
    s_1v1.step(&[
        PlayerInput(PlayerInput::RIGHT),
        PlayerInput(PlayerInput::LEFT),
    ]);
    let valid_bytes = s_1v1.to_bytes();

    // Error cases
    let mut target = GameState::new(22, 2);
    assert!(target.load_bytes(&[]).is_err());
    assert!(target.load_bytes(b"BAD!").is_err());

    let mut bad_team = valid_bytes.clone();
    bad_team[12] = 0; // team_size byte
    assert_eq!(target.load_bytes(&bad_team), Err("invalid team size"));

    bad_team[12] = 9;
    assert_eq!(target.load_bytes(&bad_team), Err("invalid team size"));

    // Load 1v1 snapshot into a 2v2 state and verify inactive slots are cleared cleanly
    target.load_bytes(&valid_bytes).unwrap();
    assert_eq!(target.active_players, 2);
    for slot in &target.players[2..] {
        assert_eq!(*slot, Disk::default());
    }
    assert_eq!(target.to_bytes(), valid_bytes);
    assert_eq!(target.state_hash(), s_1v1.state_hash());

    // Verify backwards compatibility with legacy 4-slot and 6-slot HXB1 snapshots
    let legacy4_bytes = &valid_bytes[..40 + 4 * 21];
    let mut legacy4_target = GameState::new(44, 3);
    legacy4_target.load_bytes(legacy4_bytes).unwrap();
    assert_eq!(legacy4_target.active_players, 2);
    assert_eq!(legacy4_target.state_hash(), s_1v1.state_hash());

    let s_3v3_leg = GameState::with_config(33, 3, StadiumConfig::big());
    let snap_3v3_full = s_3v3_leg.to_bytes();
    let legacy6_bytes = &snap_3v3_full[..40 + 6 * 21];
    let mut legacy6_target = GameState::with_config(33, 5, StadiumConfig::big());
    legacy6_target.load_bytes(legacy6_bytes).unwrap();
    assert_eq!(legacy6_target.active_players, 6);
    assert_eq!(legacy6_target.state_hash(), s_3v3_leg.state_hash());

    // Verify 4v4, 5v5, and 6v6 spawn in-bounds and non-overlapping across presets
    for (ts, cfg) in [
        (4, StadiumConfig::big()),
        (5, StadiumConfig::huge()),
        (6, StadiumConfig::huge()),
        (6, StadiumConfig::classic()),
    ] {
        let s = GameState::with_config(55, ts, cfg);
        assert_eq!(s.active_players, ts * 2);
        for i in 0..s.active_players {
            let p = s.players[i];
            assert!(p.pos.x.abs() + p.radius <= s.config.pitch_half_width);
            assert!(p.pos.y.abs() + p.radius <= s.config.pitch_half_height);
            for j in (i + 1)..s.active_players {
                let d = (s.players[j].pos - p.pos).length();
                assert!(
                    d >= p.radius * 2.0,
                    "{ts}v{ts} spawn overlap between {i} and {j}"
                );
            }
        }
    }

    // Verify 3v3 spawns 6 active players in-bounds, non-overlapping, and round-trips cleanly
    let mut s_3v3 = GameState::with_config(33, 3, StadiumConfig::big());
    assert_eq!(s_3v3.active_players, 6);
    assert_eq!(s_3v3.team_size, 3);
    for i in 0..6 {
        let p = s_3v3.players[i];
        assert!(p.pos.x.abs() + p.radius <= s_3v3.config.pitch_half_width);
        assert!(p.pos.y.abs() + p.radius <= s_3v3.config.pitch_half_height);
        for j in (i + 1)..6 {
            let d = (s_3v3.players[j].pos - p.pos).length();
            assert!(d >= p.radius * 2.0, "3v3 spawn overlap between {i} and {j}");
        }
    }
    let inputs_3v3 = [
        PlayerInput(PlayerInput::RIGHT),
        PlayerInput(PlayerInput::RIGHT | PlayerInput::DOWN),
        PlayerInput(PlayerInput::RIGHT | PlayerInput::UP),
        PlayerInput(PlayerInput::LEFT),
        PlayerInput(PlayerInput::LEFT | PlayerInput::DOWN),
        PlayerInput(PlayerInput::LEFT | PlayerInput::UP),
    ];
    for _ in 0..60 {
        s_3v3.step(&inputs_3v3);
    }
    let snap_3v3 = s_3v3.to_bytes();
    let mut restored_3v3 = GameState::with_config(33, 3, StadiumConfig::big());
    restored_3v3.load_bytes(&snap_3v3).unwrap();
    assert_eq!(restored_3v3.state_hash(), s_3v3.state_hash());

    // Verify 5v5 on Huge preset spawns 10 non-overlapping in-bounds players and round-trips cleanly
    let mut s_5v5 = GameState::with_config(55, 5, StadiumConfig::huge());
    assert_eq!(s_5v5.active_players, 10);
    for i in 0..10 {
        let p = s_5v5.players[i];
        assert!(p.pos.x.abs() + p.radius <= s_5v5.config.pitch_half_width);
        assert!(p.pos.y.abs() + p.radius <= s_5v5.config.pitch_half_height);
        for j in (i + 1)..10 {
            let d = (s_5v5.players[j].pos - p.pos).length();
            assert!(d >= p.radius * 2.0, "5v5 spawn overlap between {i} and {j}");
        }
    }
    s_5v5.step(&[PlayerInput(PlayerInput::RIGHT); 10]);
    let snap_5v5 = s_5v5.to_bytes();
    let mut restored_5v5 = GameState::with_config(55, 5, StadiumConfig::huge());
    restored_5v5.load_bytes(&snap_5v5).unwrap();
    assert_eq!(restored_5v5.state_hash(), s_5v5.state_hash());
}

#[test]
fn match_finishes_on_score_limit_and_duration_limit() {
    // Score limit termination
    let mut cfg = StadiumConfig::classic();
    cfg.score_limit = 1;
    let mut state = GameState::with_config(1, 1, cfg);
    state.phase = GamePhase::Playing;
    state.ball.pos = Vec2::new(cfg.pitch_half_width + cfg.ball_radius - 1.0, 0.0);
    state.ball.vel = Vec2::new(8.0, 0.0);

    state.step(&[PlayerInput::default(), PlayerInput::default()]);
    assert_eq!(state.scores, [1, 0]);
    assert_eq!(state.phase, GamePhase::Finished);
    let tick_at_finish = state.tick;
    state.step(&[PlayerInput(PlayerInput::RIGHT), PlayerInput::default()]);
    assert_eq!(
        state.tick, tick_at_finish,
        "Finished match should not advance"
    );

    // Duration limit termination
    let mut dur_cfg = StadiumConfig::classic();
    dur_cfg.match_duration_ticks = 5;
    dur_cfg.score_limit = 0;
    let mut dur_state = GameState::with_config(2, 1, dur_cfg);
    for _ in 0..5 {
        dur_state.step(&[PlayerInput::default(), PlayerInput::default()]);
    }
    assert_eq!(dur_state.phase, GamePhase::Finished);
}

#[test]
fn kickoff_jitter_breaks_symmetry_deterministically_and_stays_in_bounds() {
    let mut cfg = StadiumConfig::big();
    cfg.kickoff_jitter = 12.0;

    let s1 = GameState::with_config(101, 3, cfg);
    let s2 = GameState::with_config(101, 3, cfg);
    let s3 = GameState::with_config(202, 3, cfg);

    assert_eq!(
        s1.state_hash(),
        s2.state_hash(),
        "same seed must match bit-exact"
    );
    assert_ne!(
        s1.state_hash(),
        s3.state_hash(),
        "different seeds should diverge"
    );
    assert_ne!(
        s1.players[0].pos.y, s1.players[3].pos.y,
        "jitter should break exact left-right symmetry"
    );

    for i in 0..6 {
        let p = s1.players[i];
        assert!(p.pos.x.abs() + p.radius <= cfg.pitch_half_width);
        assert!(p.pos.y.abs() + p.radius <= cfg.pitch_half_height);
        assert!(p.pos.x.abs() >= cfg.kickoff_radius + p.radius);
    }
}
