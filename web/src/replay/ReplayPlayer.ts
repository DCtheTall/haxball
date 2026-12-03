import type { GameStateSnapshot, StadiumPreset, TeamSize } from '../engine/types';
import { HaxBallEngine } from '../engine/wasmLoader';
import { REPLAY_FORMAT_VERSION, type ReplayFile } from './types';

export interface DecodedKeyframe {
  tick: number;
  bytes: Uint8Array;
}

/** Decodes a standard base64 string into a `Uint8Array`. */
export function decodeBase64(b64: string): Uint8Array {
  const binary = atob(b64);
  const out = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) {
    out[i] = binary.charCodeAt(i);
  }
  return out;
}

/** Binary search for the largest index `i` with `keyframes[i].tick <= targetTick`, or `-1` if none. */
export function findNearestKeyframeIndex(
  keyframes: ReadonlyArray<{ tick: number }>,
  targetTick: number,
): number {
  let lo = 0;
  let hi = keyframes.length - 1;
  let best = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >>> 1;
    if (keyframes[mid].tick <= targetTick) {
      best = mid;
      lo = mid + 1;
    } else {
      hi = mid - 1;
    }
  }
  return best;
}

/** Validates a parsed `ReplayFile` and returns its decoded input (and optional signed curve) buffers. */
export function validateAndDecodeReplay(replay: ReplayFile): {
  rawInputs: Uint8Array;
  rawCurves: Int8Array | null;
  keyframes: DecodedKeyframe[];
  preset: StadiumPreset;
  teamSize: TeamSize;
} {
  if (!replay || typeof replay !== 'object' || !replay.metadata) {
    throw new Error('Invalid replay file: missing metadata');
  }
  const m = replay.metadata;
  if (m.version !== REPLAY_FORMAT_VERSION) {
    throw new Error(`Unsupported replay version ${m.version} (expected ${REPLAY_FORMAT_VERSION})`);
  }
  if (!Number.isInteger(m.teamSize) || m.teamSize < 1 || m.teamSize > 11) {
    throw new Error(`Invalid teamSize ${m.teamSize} (expected 1..11)`);
  }
  if (!Number.isInteger(m.totalTicks) || m.totalTicks < 0) {
    throw new Error(`Invalid totalTicks ${m.totalTicks}`);
  }
  if (typeof replay.inputsB64 !== 'string') {
    throw new Error('Invalid replay file: inputsB64 must be a base64 string');
  }

  const rawInputs = decodeBase64(replay.inputsB64);
  const stride = m.teamSize * 2;
  const expectedLen = m.totalTicks * stride;
  if (rawInputs.length !== expectedLen) {
    throw new Error(`Input buffer length mismatch: got ${rawInputs.length}, expected ${expectedLen}`);
  }

  let rawCurves: Int8Array | null = null;
  if (typeof replay.curvesB64 === 'string') {
    const curveBytes = decodeBase64(replay.curvesB64);
    if (curveBytes.length !== expectedLen) {
      throw new Error(
        `Curve buffer length mismatch: got ${curveBytes.length}, expected ${expectedLen}`,
      );
    }
    rawCurves = new Int8Array(curveBytes.buffer, curveBytes.byteOffset, curveBytes.byteLength);
  }

  const keyframes: DecodedKeyframe[] = (replay.keyframes ?? [])
    .map((kf) => {
      if (!Number.isInteger(kf.tick) || kf.tick < 0 || kf.tick > m.totalTicks) {
        throw new Error(`Invalid keyframe tick ${kf.tick} (expected 0..${m.totalTicks})`);
      }
      if (typeof kf.stateB64 !== 'string') {
        throw new Error(`Invalid keyframe stateB64 at tick ${kf.tick}`);
      }
      return {
        tick: kf.tick,
        bytes: decodeBase64(kf.stateB64),
      };
    })
    .sort((a, b) => a.tick - b.tick);

  const presetLower = String(m.stadiumPreset).toLowerCase();
  const preset: StadiumPreset =
    presetLower === 'soccer'
      ? 'soccer'
      : presetLower === 'huge'
        ? 'huge'
        : presetLower === 'big'
          ? 'big'
          : 'classic';

  return {
    rawInputs,
    rawCurves,
    keyframes,
    preset,
    teamSize: m.teamSize as TeamSize,
  };
}

/** Deterministic browser replay engine backed by `haxball-wasm` + 60-tick keyframes. */
export class ReplayPlayer {
  readonly replay: ReplayFile;
  private readonly engine: HaxBallEngine;
  private readonly rawInputs: Uint8Array;
  private readonly rawCurves: Int8Array | null;
  private readonly keyframes: DecodedKeyframe[];
  private readonly stride: number;
  private readonly preset: StadiumPreset;
  private readonly teamSize: TeamSize;
  private currentTick = 0;

  private constructor(
    replay: ReplayFile,
    engine: HaxBallEngine,
    rawInputs: Uint8Array,
    rawCurves: Int8Array | null,
    keyframes: DecodedKeyframe[],
    preset: StadiumPreset,
    teamSize: TeamSize,
  ) {
    this.replay = replay;
    this.engine = engine;
    this.rawInputs = rawInputs;
    this.rawCurves = rawCurves;
    this.keyframes = keyframes;
    this.preset = preset;
    this.teamSize = teamSize;
    this.stride = teamSize * 2;
  }

  private static applyReplayMetadataToEngine(engine: HaxBallEngine, replay: ReplayFile): void {
    const cfg = engine.getPhysicsConfig();
    cfg.matchDurationTicks = replay.metadata.matchDurationTicks;
    cfg.scoreLimit = replay.metadata.scoreLimit;
    cfg.kickoffJitter = replay.metadata.kickoffJitter ?? 0;
    cfg.staminaKickEnabled = replay.metadata.staminaKickEnabled ?? false;
    cfg.staminaEnabled = replay.metadata.staminaEnabled ?? false;
    cfg.variableKickEnabled = replay.metadata.variableKickEnabled ?? false;
    cfg.curveShotsEnabled = replay.metadata.curveShotsEnabled ?? false;
    cfg.playerStatsEnabled = replay.metadata.playerStatsEnabled ?? false;
    cfg.soccerRulesEnabled = replay.metadata.soccerRulesEnabled ?? false;
    engine.updatePhysicsConfig(cfg);
    if (cfg.playerStatsEnabled && replay.metadata.playerStatWeights) {
      engine.setPlayerStatWeights(replay.metadata.playerStatWeights);
    }
    if (cfg.kickoffJitter > 0) {
      engine.resetKickoff();
    }
  }

  static async create(replay: ReplayFile): Promise<ReplayPlayer> {
    const { rawInputs, rawCurves, keyframes, preset, teamSize } = validateAndDecodeReplay(replay);
    const engine = await HaxBallEngine.create(replay.metadata.seed, teamSize, preset);

    // Sync match duration, score limit, kickoff jitter, feature flags, and player stat weights so Wasm matches Rust CLI
    ReplayPlayer.applyReplayMetadataToEngine(engine, replay);

    return new ReplayPlayer(replay, engine, rawInputs, rawCurves, keyframes, preset, teamSize);
  }

  get tick(): number {
    return this.currentTick;
  }

  get totalTicks(): number {
    return this.replay.metadata.totalTicks;
  }

  getSnapshot(): GameStateSnapshot {
    return this.engine.getSnapshot();
  }

  stateHashHex(): string {
    return this.engine.stateHashHex();
  }

  /** Advances playback by `count` ticks (clamped to `totalTicks`). */
  stepForward(count = 1): boolean {
    const remaining = this.totalTicks - this.currentTick;
    const toStep = Math.min(Math.max(0, count), remaining);
    if (toStep === 0) return false;

    const startByte = this.currentTick * this.stride;
    const endByte = (this.currentTick + toStep) * this.stride;
    if (this.rawCurves) {
      this.engine.stepManyWithCurves(
        this.rawInputs.subarray(startByte, endByte),
        this.rawCurves.subarray(startByte, endByte),
        toStep,
      );
    } else {
      this.engine.stepMany(this.rawInputs.subarray(startByte, endByte), toStep);
    }
    this.currentTick += toStep;
    return true;
  }

  /** Seeks to an exact tick using the nearest preceding keyframe + `stepMany()`. */
  seekToTick(targetTick: number): void {
    const clamped = Math.max(0, Math.min(Math.floor(targetTick), this.totalTicks));
    if (clamped === this.currentTick) return;

    // Fast path: stepping forward a short distance without needing keyframe reload
    if (clamped > this.currentTick && clamped - this.currentTick <= 90) {
      this.stepForward(clamped - this.currentTick);
      return;
    }

    const kfIdx = findNearestKeyframeIndex(this.keyframes, clamped);
    if (kfIdx >= 0) {
      const kf = this.keyframes[kfIdx];
      this.engine.loadState(kf.bytes);
      this.currentTick = kf.tick;
    } else {
      this.engine.reset(this.replay.metadata.seed, this.teamSize, this.preset);
      ReplayPlayer.applyReplayMetadataToEngine(this.engine, this.replay);
      this.currentTick = 0;
    }

    if (clamped > this.currentTick) {
      this.stepForward(clamped - this.currentTick);
    }
  }

  /**
   * Verifies bit-exact Rust CLI ↔ Browser Wasm determinism by re-simulating all `totalTicks`
   * from tick 0 through Wasm (bypassing keyframes) and comparing `stateHashHex()` against
   * `metadata.finalStateHash`, then restores the prior tick.
   */
  verifyFinalHash(): { matches: boolean; actualHash: string; expectedHash: string } {
    const savedTick = this.currentTick;
    this.engine.reset(this.replay.metadata.seed, this.teamSize, this.preset);
    ReplayPlayer.applyReplayMetadataToEngine(this.engine, this.replay);
    if (this.totalTicks > 0) {
      if (this.rawCurves) {
        this.engine.stepManyWithCurves(this.rawInputs, this.rawCurves, this.totalTicks);
      } else {
        this.engine.stepMany(this.rawInputs, this.totalTicks);
      }
    }
    const actualHash = this.engine.stateHashHex();
    const expectedHash = this.replay.metadata.finalStateHash;
    this.currentTick = this.totalTicks;
    this.seekToTick(savedTick);
    return {
      matches: actualHash === expectedHash,
      actualHash,
      expectedHash,
    };
  }

  free(): void {
    this.engine.free();
  }
}
