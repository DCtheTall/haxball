//! Unit tests verifying physics invariants, kickoff bitmasks, goal detection, and bit-exact determinism.

use crate::math::Vec2;
use crate::physics::{resolve_disc_disc, resolve_disc_plane, resolve_disc_segment};
use crate::stadium::StadiumConfig;
use crate::state::GameState;
use crate::types::{
    collision_flags, ArcGeometry, Disk, GamePhase, Plane, PlayerAttributes, PlayerInput, Segment,
    StatWeights, Team,
};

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

#[test]
fn stamina_flag_disabled_preserves_legacy_determinism_and_hxb1() {
    let cfg = StadiumConfig::classic();
    assert!(!cfg.stamina_kick_enabled);

    let mut legacy = GameState::with_config(77, 1, cfg);
    let mut with_high_bits = GameState::with_config(77, 1, cfg);

    for tick in 0..120 {
        let base_r = if tick % 15 == 0 {
            PlayerInput::RIGHT | PlayerInput::KICK
        } else {
            PlayerInput::RIGHT
        };
        let base_b = PlayerInput::LEFT;
        legacy.step(&[PlayerInput(base_r), PlayerInput(base_b)]);

        // Set sprint + power kick bits on the second sim; when disabled they must be ignored
        let hi_r = PlayerInput::with_kick_power(
            base_r | PlayerInput::SPRINT,
            PlayerInput::KICK_POWER_POWER,
        );
        let hi_b = PlayerInput::with_kick_power(
            base_b | PlayerInput::SPRINT,
            PlayerInput::KICK_POWER_SOFT,
        );
        with_high_bits.step(&[hi_r, hi_b]);
    }

    assert_eq!(legacy.state_hash(), with_high_bits.state_hash());
    let snap = legacy.to_bytes();
    assert_eq!(&snap[0..4], b"HXB1", "legacy mode must emit HXB1 snapshots");
    assert_eq!(snap, with_high_bits.to_bytes());
    assert_eq!(legacy.stamina[0], 1.0);
}

#[test]
fn stamina_sprint_drains_jog_regens_and_idle_recovers_faster() {
    let mut cfg = StadiumConfig::classic();
    cfg.stamina_kick_enabled = true;
    let mut s_sprint = GameState::with_config(10, 1, cfg);
    let mut s_jog = GameState::with_config(10, 1, cfg);
    s_sprint.phase = GamePhase::Playing;
    s_jog.phase = GamePhase::Playing;

    for _ in 0..30 {
        s_sprint.step(&[
            PlayerInput(PlayerInput::RIGHT | PlayerInput::SPRINT),
            PlayerInput::default(),
        ]);
        s_jog.step(&[PlayerInput(PlayerInput::RIGHT), PlayerInput::default()]);
    }

    assert!(
        s_sprint.players[0].pos.x > s_jog.players[0].pos.x,
        "sprinting should outrun jogging"
    );
    assert!(
        s_sprint.stamina[0] < 0.90,
        "sprinting should drain stamina (got {})",
        s_sprint.stamina[0]
    );
    assert_eq!(s_jog.stamina[0], 1.0, "jogging at full stamina stays at 1.0");

    // Compare jogging slow-regen vs idle fast-regen from the same depleted state
    let mut s_jog_rec = s_sprint.clone();
    let mut s_idle_rec = s_sprint.clone();
    let before = s_sprint.stamina[0];
    for _ in 0..20 {
        s_jog_rec.step(&[PlayerInput(PlayerInput::RIGHT), PlayerInput::default()]);
        s_idle_rec.step(&[PlayerInput::default(), PlayerInput::default()]);
    }
    assert!(
        s_jog_rec.stamina[0] > before,
        "jogging should slowly regenerate stamina"
    );
    assert!(
        s_idle_rec.stamina[0] > s_jog_rec.stamina[0],
        "standing still should regenerate faster than jogging"
    );
}

#[test]
fn variable_kick_power_tiers_and_fatigue_scaling() {
    let mut cfg = StadiumConfig::classic();
    cfg.stamina_kick_enabled = true;

    let run_kick = |tier: u8, start_stamina: f32| -> (f32, f32) {
        let mut s = GameState::with_config(1, 1, cfg);
        s.phase = GamePhase::Playing;
        s.players[0].pos = Vec2::new(-20.0, 0.0);
        s.ball.pos = Vec2::new(0.0, 0.0);
        s.stamina[0] = start_stamina;
        let inp = PlayerInput::with_kick_power(PlayerInput::KICK, tier);
        s.step(&[inp, PlayerInput::default()]);
        (s.ball.vel.x, s.stamina[0])
    };

    let (v_soft, st_soft) = run_kick(PlayerInput::KICK_POWER_SOFT, 1.0);
    let (v_med, st_med) = run_kick(PlayerInput::KICK_POWER_MEDIUM, 1.0);
    let (v_std, st_std) = run_kick(PlayerInput::KICK_POWER_STANDARD, 1.0);
    let (v_pow, st_pow) = run_kick(PlayerInput::KICK_POWER_POWER, 1.0);

    assert!(v_soft > 0.0 && v_soft < v_med && v_med < v_std && v_std < v_pow);
    assert!(st_soft > st_med && st_med > st_std && st_std > st_pow);

    // Exhausted striker's Power kick is weaker than fresh striker's Power kick
    let (v_pow_tired, _) = run_kick(PlayerInput::KICK_POWER_POWER, 0.10);
    assert!(
        v_pow_tired < v_pow * 0.85,
        "fatigued kick ({v_pow_tired}) should be weaker than fresh ({v_pow})"
    );
}

#[test]
fn goal_reset_gives_partial_stamina_recovery_while_initial_kickoff_is_full() {
    let mut cfg = StadiumConfig::classic();
    cfg.stamina_kick_enabled = true;
    cfg.goal_reset_ticks = 2;
    cfg.goal_stamina_recovery = 0.40;
    cfg.score_limit = 5;

    let mut s = GameState::with_config(5, 1, cfg);
    assert_eq!(s.stamina[0], 1.0, "initial match kickoff must start at 1.0");

    // Deplete player 0 and score a goal
    s.phase = GamePhase::Playing;
    s.tick = 100;
    s.stamina[0] = 0.20;
    s.ball.pos = Vec2::new(cfg.pitch_half_width + cfg.ball_radius - 1.0, 0.0);
    s.ball.vel = Vec2::new(6.0, 0.0);
    s.step(&[PlayerInput::default(), PlayerInput::default()]);
    assert_eq!(s.phase, GamePhase::GoalScored);

    // Advance through goal_reset_ticks so reset_positions_for_kickoff triggers
    let mut st_before_reset = s.stamina[0];
    for _ in 0..cfg.goal_reset_ticks {
        st_before_reset = s.stamina[0];
        s.step(&[PlayerInput::default(), PlayerInput::default()]);
    }
    assert_eq!(s.phase, GamePhase::KickoffBlue);
    // Partial recovery (+0.40) leaves player below 1.0 (not a full 1.0 reset!)
    assert!(
        s.stamina[0] > st_before_reset + 0.35 && s.stamina[0] < 0.90,
        "post-goal stamina should partially recover (+0.40), got {}",
        s.stamina[0]
    );
}

#[test]
fn stamina_hxb2_snapshot_roundtrip_is_bit_exact() {
    let mut cfg = StadiumConfig::classic();
    cfg.stamina_kick_enabled = true;
    let mut s = GameState::with_config(99, 2, cfg);
    for tick in 0..40 {
        let r0 = PlayerInput::with_kick_power(
            PlayerInput::RIGHT | PlayerInput::SPRINT | if tick == 20 { PlayerInput::KICK } else { 0 },
            PlayerInput::KICK_POWER_POWER,
        );
        s.step(&[r0, PlayerInput(PlayerInput::DOWN), PlayerInput(PlayerInput::LEFT), PlayerInput::default()]);
    }
    let snap = s.to_bytes();
    assert_eq!(&snap[0..4], b"HXB2", "stamina mode must emit HXB2 snapshots");

    let mut restored = GameState::with_config(99, 2, cfg);
    restored.load_bytes(&snap).unwrap();
    assert_eq!(restored.state_hash(), s.state_hash());
    assert_eq!(restored.stamina[0], s.stamina[0]);

    // Step both forward and confirm identical trajectory
    for _ in 0..30 {
        let inp = [PlayerInput(PlayerInput::RIGHT | PlayerInput::SPRINT); 4];
        s.step(&inp);
        restored.step(&inp);
    }
    assert_eq!(restored.state_hash(), s.state_hash());
}

#[test]
fn stat_weights_zero_sum_normalization_and_compound_sprint_clamp() {
    // 1. Default 0.0 weights match v3 baseline exactly
    let base = StatWeights::default().to_validated_attributes();
    assert_eq!(base, PlayerAttributes::default());
    assert!((base.cruise_accel - 0.100).abs() < 1e-6);
    assert!((base.sprint_mult - 1.35).abs() < 1e-6);
    assert!((base.max_kick_strength - 5.0).abs() < 1e-6);
    assert!((base.max_stamina - 1.0).abs() < 1e-6);
    assert!((base.stamina_regen_max - 0.0055).abs() < 1e-7);

    // 2. Non-zero-sum & NaN inputs deterministically project to zero-sum within 1e-4
    let bad = StatWeights {
        cruise: f32::NAN,
        sprint: 2.5,
        kick: 1.0,
        stamina: 1.0,
        regen: -1.0,
    };
    let norm = bad.normalized();
    let sum = norm.cruise + norm.sprint + norm.kick + norm.stamina + norm.regen;
    assert!(sum.abs() <= 1e-4, "normalized sum must be 0, got {sum}");
    for v in [norm.cruise, norm.sprint, norm.kick, norm.stamina, norm.regen] {
        assert!(v.is_finite() && (-1.0..=1.0).contains(&v));
    }

    // 3. Compound sprint velocity safety clamp (cruise * sprint <= 0.195)
    let maxed_speed = StatWeights {
        cruise: 1.0,
        sprint: 1.0,
        kick: -1.0,
        stamina: -0.5,
        regen: -0.5,
    }
    .to_validated_attributes();
    assert!((maxed_speed.cruise_accel - 0.125).abs() < 1e-6);
    assert!(
        maxed_speed.cruise_accel * maxed_speed.sprint_mult <= 0.195 + 1e-6,
        "compound sprint accel {} exceeded 0.195",
        maxed_speed.cruise_accel * maxed_speed.sprint_mult
    );
    assert!((maxed_speed.sprint_mult - (0.195 / 0.125)).abs() < 1e-5);
}

#[test]
fn player_stats_zero_weights_match_v3_physics_and_flag_off_ignores_weights() {
    // Flag OFF ignores set_team_stat_weights completely
    let mut cfg_off = StadiumConfig::classic();
    cfg_off.stamina_kick_enabled = true;
    cfg_off.player_stats_enabled = false;
    let mut s_ref = GameState::with_config(42, 2, cfg_off);
    let mut s_ignored = GameState::with_config(42, 2, cfg_off);
    s_ignored.set_team_stat_weights(
        Team::Red,
        &[
            StatWeights {
                cruise: -0.4,
                sprint: 0.4,
                kick: 1.0,
                stamina: -0.4,
                regen: -0.6,
            },
            StatWeights::default(),
        ],
    );
    for tick in 0..80 {
        let inp = [
            PlayerInput::with_kick_power(
                PlayerInput::RIGHT | PlayerInput::SPRINT | if tick == 30 { PlayerInput::KICK } else { 0 },
                PlayerInput::KICK_POWER_POWER,
            ),
            PlayerInput(PlayerInput::UP),
            PlayerInput(PlayerInput::LEFT),
            PlayerInput::default(),
        ];
        s_ref.step(&inp);
        s_ignored.step(&inp);
    }
    assert_eq!(s_ref.state_hash(), s_ignored.state_hash());

    // Flag ON with 0.0 weights produces identical positions/velocities/stamina to v3
    let mut cfg_on = StadiumConfig::classic();
    cfg_on.player_stats_enabled = true; // implies stamina_kick_enabled = true
    let mut s_zero = GameState::with_config(42, 2, cfg_on);
    assert!(s_zero.config.stamina_kick_enabled);
    let mut s_v3 = GameState::with_config(42, 2, cfg_off);
    for tick in 0..80 {
        let inp = [
            PlayerInput::with_kick_power(
                PlayerInput::RIGHT | PlayerInput::SPRINT | if tick == 30 { PlayerInput::KICK } else { 0 },
                PlayerInput::KICK_POWER_MEDIUM,
            ),
            PlayerInput(PlayerInput::DOWN),
            PlayerInput(PlayerInput::LEFT | PlayerInput::SPRINT),
            PlayerInput::default(),
        ];
        s_zero.step(&inp);
        s_v3.step(&inp);
    }
    assert_eq!(s_zero.ball.pos, s_v3.ball.pos);
    assert_eq!(s_zero.ball.vel, s_v3.ball.vel);
    for i in 0..4 {
        assert_eq!(s_zero.players[i].pos, s_v3.players[i].pos);
        assert_eq!(s_zero.players[i].vel, s_v3.players[i].vel);
        assert_eq!(s_zero.stamina[i], s_v3.stamina[i]);
    }
}

#[test]
fn player_stats_archetypes_differentiate_physics_and_roundtrip_hxb2() {
    let mut cfg = StadiumConfig::classic();
    cfg.player_stats_enabled = true;
    let mut s = GameState::with_config(7, 2, cfg);

    let striker = StatWeights {
        cruise: -0.40,
        sprint: 0.40,
        kick: 1.00,
        stamina: -0.40,
        regen: -0.60,
    };
    let presser = StatWeights {
        cruise: 0.80,
        sprint: -0.60,
        kick: -0.60,
        stamina: 0.20,
        regen: 0.20,
    };
    let marathon = StatWeights {
        cruise: -0.50,
        sprint: -0.50,
        kick: 0.00,
        stamina: 1.00,
        regen: 0.00,
    };
    let gk = StatWeights {
        cruise: -0.50,
        sprint: 0.30,
        kick: 0.20,
        stamina: -0.60,
        regen: 0.60,
    };
    s.set_team_stat_weights(Team::Red, &[striker, presser]);
    s.set_team_stat_weights(Team::Blue, &[marathon, gk]);

    // Check initial stamina pools reflect custom max_stamina (including > 1.0)
    assert!((s.stamina[0] - 0.92).abs() < 1e-5);
    assert!((s.stamina[2] - 1.25).abs() < 1e-5);
    assert!((s.stamina[3] - 0.88).abs() < 1e-5);

    // High-press engine (slot 1) accelerates faster while jogging than Target Striker (slot 0)
    s.phase = GamePhase::Playing;
    for _ in 0..20 {
        s.step(&[
            PlayerInput(PlayerInput::RIGHT),
            PlayerInput(PlayerInput::RIGHT),
            PlayerInput(PlayerInput::NONE),
            PlayerInput(PlayerInput::NONE),
        ]);
    }
    assert!(
        s.players[1].vel.x > s.players[0].vel.x * 1.2,
        "presser ({}) should out-jog striker ({})",
        s.players[1].vel.x,
        s.players[0].vel.x
    );

    // HXB2 snapshot round-trips stamina > 1.0 (1.25) losslessly
    let snap = s.to_bytes();
    let mut restored = GameState::with_config(7, 2, cfg);
    restored.set_team_stat_weights(Team::Red, &[striker, presser]);
    restored.set_team_stat_weights(Team::Blue, &[marathon, gk]);
    restored.load_bytes(&snap).unwrap();
    assert_eq!(restored.stamina[2], s.stamina[2]);
    assert!(restored.stamina[2] > 1.20);
    assert_eq!(restored.state_hash(), s.state_hash());

    // Striker (7.2 kick) blasts ball noticeably harder than baseline (5.0 kick)
    let mut s_kick = GameState::with_config(11, 1, cfg);
    s_kick.set_team_stat_weights(Team::Red, &[striker]);
    s_kick.phase = GamePhase::Playing;
    s_kick.players[0].pos = Vec2::new(-22.0, 0.0);
    s_kick.ball.pos = Vec2::ZERO;
    s_kick.step(&[PlayerInput(PlayerInput::KICK), PlayerInput::default()]);
    assert!(
        s_kick.ball.vel.x > 6.8,
        "striker standard kick should exceed 6.8 u/tick, got {}",
        s_kick.ball.vel.x
    );
}
