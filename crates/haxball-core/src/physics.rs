//! Deterministic collision detection and resolution (disc-disc, disc-segment/arc, disc-plane).
//!
//! All operations use `f32` arithmetic (`+`, `-`, `*`, `/`) and `f32::sqrt()` only.

use crate::math::Vec2;
use crate::types::{collision_flags, Disk, Plane, Segment};

/// Optional surface-spin bounce parameters `(wall_spin_retention, wall_english_coef)`.
pub type WallSpinParams = Option<(f32, f32)>;

/// Resolves collision between two discs (dynamic-dynamic or dynamic-static).
/// Performs positional penetration separation proportional to `inv_mass` before elastic impulse.
/// Returns `true` if a collision occurred.
pub fn resolve_disc_disc(a: &mut Disk, b: &mut Disk) -> bool {
    resolve_disc_disc_with_spin(a, b, None)
}

/// Resolves collision between two discs with optional static-obstacle spin bounce (`a` dynamic, `b` static).
pub fn resolve_disc_disc_with_spin(
    a: &mut Disk,
    b: &mut Disk,
    static_spin_params: WallSpinParams,
) -> bool {
    if !collision_flags::masks_collide(a.c_group, a.c_mask, b.c_group, b.c_mask) {
        return false;
    }

    let inv_mass_sum = a.inv_mass + b.inv_mass;
    if inv_mass_sum <= 0.0 {
        return false;
    }

    let delta = b.pos - a.pos;
    let min_dist = a.radius + b.radius;
    let dist_sq = delta.length_sq();
    if dist_sq >= min_dist * min_dist {
        return false;
    }

    let dist = dist_sq.sqrt();
    let normal = if dist > 1e-6 {
        delta.scale(1.0 / dist)
    } else {
        Vec2::new(1.0, 0.0)
    };

    // 1. Positional penetration separation
    let penetration = min_dist - dist;
    let a_share = a.inv_mass / inv_mass_sum;
    let b_share = b.inv_mass / inv_mass_sum;
    a.pos = a.pos - normal.scale(penetration * a_share);
    b.pos = b.pos + normal.scale(penetration * b_share);

    // 2. Elastic impulse restitution along collision normal
    let rel_vel = (b.vel - a.vel).dot(normal);
    if rel_vel < 0.0 {
        let pre_speed_a = a.vel.length();
        let restitution = a.b_coef * b.b_coef;
        let impulse = -(1.0 + restitution) * rel_vel / inv_mass_sum;
        a.vel = a.vel - normal.scale(impulse * a.inv_mass);
        b.vel = b.vel + normal.scale(impulse * b.inv_mass);

        // Apply wall/goalpost spin english once on inward impact (`rel_vel < 0`).
        if let Some((retention, english_coef)) = static_spin_params {
            if b.inv_mass == 0.0 && a.omega != 0.0 {
                // Outward normal from static post `b` toward dynamic disc `a` is `-normal`.
                let out_n = normal.scale(-1.0);
                let tangent = Vec2::new(-out_n.y, out_n.x);
                a.vel = a.vel + tangent.scale(english_coef * a.omega * pre_speed_a);
                a.omega *= retention;
            }
        }
    }

    true
}

/// Resolves collision between a dynamic disc and a static segment (straight or circular arc).
/// Returns `true` if a collision occurred.
pub fn resolve_disc_segment(disc: &mut Disk, seg: &Segment) -> bool {
    resolve_disc_segment_with_spin(disc, seg, None)
}

/// Resolves collision between a dynamic disc and a static segment with optional spin bounce english.
pub fn resolve_disc_segment_with_spin(
    disc: &mut Disk,
    seg: &Segment,
    spin_params: WallSpinParams,
) -> bool {
    if disc.inv_mass <= 0.0 {
        return false;
    }
    if !collision_flags::masks_collide(disc.c_group, disc.c_mask, seg.c_group, seg.c_mask) {
        return false;
    }

    let (closest, fallback_normal) = if let Some(arc) = seg.arc {
        let d = disc.pos - arc.center;
        let in_wedge = arc.u0.cross(d) >= 0.0 && d.cross(arc.u1) >= 0.0;
        if in_wedge {
            let d_len_sq = d.length_sq();
            let dir = if d_len_sq > 1e-12 {
                d.scale(1.0 / d_len_sq.sqrt())
            } else {
                arc.mid_dir
            };
            (arc.center + dir.scale(arc.radius), dir)
        } else {
            let d0_sq = (disc.pos - seg.v0).length_sq();
            let d1_sq = (disc.pos - seg.v1).length_sq();
            if d0_sq <= d1_sq {
                (seg.v0, arc.mid_dir)
            } else {
                (seg.v1, arc.mid_dir)
            }
        }
    } else {
        let ab = seg.v1 - seg.v0;
        let ab_len_sq = ab.length_sq();
        let t = if ab_len_sq > 1e-12 {
            ((disc.pos - seg.v0).dot(ab) / ab_len_sq).clamp(0.0, 1.0)
        } else {
            0.0
        };
        let closest = seg.v0 + ab.scale(t);
        let perp = Vec2::new(-ab.y, ab.x).normalize_or_zero();
        let fallback = if perp.length_sq() > 0.0 {
            perp
        } else {
            Vec2::new(1.0, 0.0)
        };
        (closest, fallback)
    };

    let delta = disc.pos - closest;
    let dist_sq = delta.length_sq();
    if dist_sq >= disc.radius * disc.radius {
        return false;
    }

    let dist = dist_sq.sqrt();
    let normal = if dist > 1e-6 {
        delta.scale(1.0 / dist)
    } else {
        fallback_normal
    };

    // 1. Positional penetration separation
    let penetration = disc.radius - dist;
    disc.pos = disc.pos + normal.scale(penetration);

    // 2. Elastic impulse restitution
    let vn = disc.vel.dot(normal);
    if vn < 0.0 {
        let pre_speed = disc.vel.length();
        let restitution = disc.b_coef * seg.b_coef;
        disc.vel = disc.vel - normal.scale((1.0 + restitution) * vn);
        if let Some((retention, english_coef)) = spin_params {
            if disc.omega != 0.0 {
                let tangent = Vec2::new(-normal.y, normal.x);
                disc.vel = disc.vel + tangent.scale(english_coef * disc.omega * pre_speed);
                disc.omega *= retention;
            }
        }
    }

    true
}

/// Resolves collision between a dynamic disc and an infinite boundary plane.
/// Valid half-space is `dot(pos, plane.normal) >= plane.dist + disc.radius`.
/// Returns `true` if a collision occurred.
pub fn resolve_disc_plane(disc: &mut Disk, plane: &Plane) -> bool {
    resolve_disc_plane_with_spin(disc, plane, None)
}

/// Resolves collision between a dynamic disc and an infinite boundary plane with optional spin bounce english.
pub fn resolve_disc_plane_with_spin(
    disc: &mut Disk,
    plane: &Plane,
    spin_params: WallSpinParams,
) -> bool {
    if disc.inv_mass <= 0.0 {
        return false;
    }
    if !collision_flags::masks_collide(disc.c_group, disc.c_mask, plane.c_group, plane.c_mask) {
        return false;
    }

    let signed_dist = disc.pos.dot(plane.normal) - plane.dist;
    if signed_dist >= disc.radius {
        return false;
    }

    // 1. Positional penetration separation
    let penetration = disc.radius - signed_dist;
    disc.pos = disc.pos + plane.normal.scale(penetration);

    // 2. Elastic impulse restitution
    let vn = disc.vel.dot(plane.normal);
    if vn < 0.0 {
        let pre_speed = disc.vel.length();
        let restitution = disc.b_coef * plane.b_coef;
        disc.vel = disc.vel - plane.normal.scale((1.0 + restitution) * vn);
        if let Some((retention, english_coef)) = spin_params {
            if disc.omega != 0.0 {
                let tangent = Vec2::new(-plane.normal.y, plane.normal.x);
                disc.vel = disc.vel + tangent.scale(english_coef * disc.omega * pre_speed);
                disc.omega *= retention;
            }
        }
    }

    true
}
