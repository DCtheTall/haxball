//! Deterministic `f32` 2D vector math restricted to `+`, `-`, `*`, `/`, and `f32::sqrt()`.

/// 1 / sqrt(2) in IEEE-754 f32 for diagonal input normalization.
pub const INV_SQRT_2: f32 = core::f32::consts::FRAC_1_SQRT_2;

#[repr(C)]
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Vec2 {
    pub x: f32,
    pub y: f32,
}

impl Vec2 {
    pub const ZERO: Self = Self { x: 0.0, y: 0.0 };

    #[inline]
    pub const fn new(x: f32, y: f32) -> Self {
        Self { x, y }
    }

    #[inline]
    pub fn scale(self, s: f32) -> Self {
        Self {
            x: self.x * s,
            y: self.y * s,
        }
    }

    #[inline]
    pub fn dot(self, rhs: Self) -> f32 {
        self.x * rhs.x + self.y * rhs.y
    }

    /// 2D scalar cross product (`self.x * rhs.y - self.y * rhs.x`).
    #[inline]
    pub fn cross(self, rhs: Self) -> f32 {
        self.x * rhs.y - self.y * rhs.x
    }

    #[inline]
    pub fn length_sq(self) -> f32 {
        self.x * self.x + self.y * self.y
    }

    #[inline]
    pub fn length(self) -> f32 {
        self.length_sq().sqrt()
    }

    /// Returns a unit vector or `Vec2::ZERO` if length is below epsilon.
    #[inline]
    pub fn normalize_or_zero(self) -> Self {
        let len_sq = self.length_sq();
        if len_sq > 1e-12 {
            let inv_len = 1.0 / len_sq.sqrt();
            self.scale(inv_len)
        } else {
            Self::ZERO
        }
    }
}

impl core::ops::Add for Vec2 {
    type Output = Self;

    #[inline]
    fn add(self, rhs: Self) -> Self {
        Self {
            x: self.x + rhs.x,
            y: self.y + rhs.y,
        }
    }
}

impl core::ops::Sub for Vec2 {
    type Output = Self;

    #[inline]
    fn sub(self, rhs: Self) -> Self {
        Self {
            x: self.x - rhs.x,
            y: self.y - rhs.y,
        }
    }
}

/// Deterministic `SplitMix64` mixing function (zero dependencies, bit-exact across platforms).
#[inline]
pub const fn splitmix64(mut x: u64) -> u64 {
    x = x.wrapping_add(0x9E37_79B9_7F4A_7C15);
    x = (x ^ (x >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    x = (x ^ (x >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    x ^ (x >> 31)
}

/// Maps a deterministic `(seed, salt)` pair to a uniform `f32` in `[-1.0, 1.0]`.
#[inline]
pub fn deterministic_signed_unit(seed: u64, salt: u64) -> f32 {
    let h = splitmix64(seed ^ splitmix64(salt));
    // Use top 24 bits for exact IEEE-754 f32 mantissa precision in [0, 1]
    let unit = ((h >> 40) as f32) / ((1u32 << 24) as f32);
    unit * 2.0 - 1.0
}
