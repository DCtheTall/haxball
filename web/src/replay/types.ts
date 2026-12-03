import type { StadiumPreset, StatWeights } from '../engine/types';

export const REPLAY_FORMAT_VERSION = 1;

export interface GoalEvent {
  tick: number;
  team: 0 | 1;
  scores: [number, number];
}

export interface ReplayKeyframe {
  tick: number;
  stateB64: string;
}

export interface ReplayMetadata {
  version: number;
  seed: number;
  stadiumPreset: StadiumPreset | string;
  teamSize: number;
  matchDurationTicks: number;
  scoreLimit: number;
  kickoffJitter?: number;
  staminaKickEnabled?: boolean;
  staminaEnabled?: boolean;
  variableKickEnabled?: boolean;
  curveShotsEnabled?: boolean;
  playerStatsEnabled?: boolean;
  soccerRulesEnabled?: boolean;
  playerStatWeights?: StatWeights[];
  redTeam: string;
  blueTeam: string;
  finalScore: [number, number];
  totalTicks: number;
  goalEvents: GoalEvent[];
  finalStateHash: string;
  keyframeInterval: number;
  elapsedMs: number;
  redFaults: number;
  blueFaults: number;
}

export interface ReplayFile {
  metadata: ReplayMetadata;
  inputsB64: string;
  curvesB64?: string;
  keyframes: ReplayKeyframe[];
}
