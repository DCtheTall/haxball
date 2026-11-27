export const PlayerInputFlags = {
  NONE: 0,
  UP: 1 << 0,
  DOWN: 1 << 1,
  LEFT: 1 << 2,
  RIGHT: 1 << 3,
  KICK: 1 << 4,
  SPRINT: 1 << 5,
  KICK_POWER_STANDARD: 0 << 6,
  KICK_POWER_SOFT: 1 << 6,
  KICK_POWER_MEDIUM: 2 << 6,
  KICK_POWER_POWER: 3 << 6,
} as const;

export type StadiumPreset = 'classic' | 'big' | 'huge';
export type TeamSize = 1 | 2 | 3 | 4 | 5 | 6;

export type GamePhase =
  | 'KICKOFF_RED'
  | 'KICKOFF_BLUE'
  | 'PLAYING'
  | 'GOAL_SCORED'
  | 'FINISHED';

export interface EntityObservation {
  x: number;
  y: number;
  vx: number;
  vy: number;
  radius: number;
}

export interface PlayerObservation extends EntityObservation {
  id: number;
  team: 0 | 1;
  isKicking: boolean;
  kickCooldown: number;
  kickFlash: number;
  stamina: number;
  lastKickPower: number;
  staminaState: number;
}

export interface PitchInfo {
  width: number;
  height: number;
  outerWidth: number;
  outerHeight: number;
  goalHalfHeight: number;
  goalDepth: number;
  kickoffRadius: number;
  goalpostRadius: number;
}

export interface GameStateSnapshot {
  tick: number;
  timeRemainingTicks: number;
  phase: GamePhase;
  scores: [number, number];
  staminaKickEnabled: boolean;
  pitch: PitchInfo;
  ball: EntityObservation;
  players: PlayerObservation[];
}

export interface PhysicsConfig {
  pitchHalfWidth: number;
  pitchHalfHeight: number;
  outerHalfWidth: number;
  outerHalfHeight: number;
  goalHalfHeight: number;
  goalDepth: number;
  kickoffRadius: number;
  goalpostRadius: number;
  playerRadius: number;
  playerInvMass: number;
  playerDamping: number;
  playerBCoef: number;
  playerAccel: number;
  kickingAccel: number;
  kickingDamping: number;
  kickStrength: number;
  kickMargin: number;
  kickCooldownTicks: number;
  ballRadius: number;
  ballInvMass: number;
  ballDamping: number;
  ballBCoef: number;
  collisionIterations: number;
  goalResetTicks: number;
  matchDurationTicks: number;
  scoreLimit: number;
  kickoffJitter?: number;
  staminaKickEnabled?: boolean;
  sprintAccelMult?: number;
  sprintDrainPerTick?: number;
  moveStaminaDeltaPerTick?: number;
  idleRegenPerTick?: number;
  minSprintStamina?: number;
  minFatigueAccelMult?: number;
  minFatigueKickMult?: number;
  goalStaminaRecovery?: number;
  kickPowerMults?: [number, number, number, number];
  kickStaminaCosts?: [number, number, number, number];
}

export interface HaxBallTeamController {
  readonly teamName: string;
  init?(teamId: 0 | 1, config: Record<string, unknown>): void;
  act(state: Readonly<GameStateSnapshot>): Uint8Array;
}
