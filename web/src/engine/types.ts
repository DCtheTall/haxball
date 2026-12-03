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

export type StadiumPreset = 'classic' | 'big' | 'huge' | 'soccer';
export type TeamSize = 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11;

export type GamePhase =
  | 'KICKOFF_RED'
  | 'KICKOFF_BLUE'
  | 'PLAYING'
  | 'GOAL_SCORED'
  | 'SET_PIECE_RED'
  | 'SET_PIECE_BLUE'
  | 'FINISHED';

export interface EntityObservation {
  x: number;
  y: number;
  vx: number;
  vy: number;
  radius: number;
  /** Angular velocity in [-1.0, 1.0]; non-zero on ball when curve shots are enabled */
  omega?: number;
}

export interface StatWeights {
  cruise: number; // [-1.0, 1.0]
  sprint: number; // [-1.0, 1.0]
  kick: number; // [-1.0, 1.0]
  stamina: number; // [-1.0, 1.0]
  regen: number; // [-1.0, 1.0]
  finesse?: number; // [-1.0, 1.0] (active when curveShotsEnabled is true)
  // Constraint: sum of active weights === 0.0
}

export interface PlayerAttributes {
  cruiseAccel: number;
  sprintMult: number;
  maxKickStrength: number;
  maxStamina: number;
  staminaRegenMax: number;
  maxSpinImpulse?: number;
  curveStaminaCostMult?: number;
}

export interface PlayerObservation extends EntityObservation {
  id: number;
  team: 0 | 1;
  isKicking: boolean;
  kickCooldown: number;
  kickFlash: number;
  stamina: number;
  maxStamina?: number;
  lastKickPower: number;
  staminaState: number;
  attributes?: PlayerAttributes;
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
  staminaEnabled?: boolean;
  variableKickEnabled?: boolean;
  curveShotsEnabled?: boolean;
  playerStatsEnabled?: boolean;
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
  soccerRulesEnabled?: boolean;
  kickoffJitter?: number;
  staminaKickEnabled?: boolean;
  staminaEnabled?: boolean;
  variableKickEnabled?: boolean;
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
  curveShotsEnabled?: boolean;
  magnusCoef?: number;
  spinDamping?: number;
  kickSpinCarryover?: number;
  wallSpinRetention?: number;
  wallEnglishCoef?: number;
  maxCurveStaminaCost?: number;
  baseMaxSpinImpulse?: number;
  playerStatsEnabled?: boolean;
  fogOfStats?: boolean;
}

export interface HaxBallTeamController {
  readonly teamName: string;
  init?(teamId: 0 | 1, config: Record<string, unknown>): void;
  /** Optional: Return one zero-sum StatWeights object per controlled player before tick 0 */
  configureRoster?(teamId: 0 | 1, teamSize: number): StatWeights[];
  act(state: Readonly<GameStateSnapshot>): Uint8Array;
}
