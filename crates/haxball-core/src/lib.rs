//! Deterministic 2D circle-physics soccer engine inspired by HaxBall.

pub mod math;
pub mod physics;
pub mod stadium;
pub mod state;
pub mod types;

#[cfg(test)]
mod tests;

pub use math::Vec2;
pub use stadium::{StadiumConfig, StadiumGeometry};
pub use state::GameState;
pub use types::{
    collision_flags, ActiveStatFeatures, ArcGeometry, Disk, EntityObservation, GamePhase,
    ObservationSnapshot, Plane, PlayerAttributes, PlayerInput, PlayerObservation, Segment,
    SetPieceKind, StatWeights, Team, MAX_PLAYERS,
};
