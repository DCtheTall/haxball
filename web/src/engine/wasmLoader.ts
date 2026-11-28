import initWasm, { WasmGameEngine } from '../wasm-pkg/haxball_wasm.js';
import type {
  GameStateSnapshot,
  PhysicsConfig,
  StadiumPreset,
  StatWeights,
  TeamSize,
} from './types';

let wasmInitPromise: Promise<unknown> | null = null;

export async function ensureWasmReady(): Promise<void> {
  if (!wasmInitPromise) {
    wasmInitPromise = initWasm().catch((err) => {
      wasmInitPromise = null;
      throw err;
    });
  }
  await wasmInitPromise;
}

export class HaxBallEngine {
  private readonly inner: WasmGameEngine;

  private constructor(inner: WasmGameEngine) {
    this.inner = inner;
  }

  static async create(
    seed: number | bigint,
    teamSize: TeamSize,
    preset: StadiumPreset,
  ): Promise<HaxBallEngine> {
    await ensureWasmReady();
    const inner = new WasmGameEngine(BigInt(seed), teamSize, preset);
    return new HaxBallEngine(inner);
  }

  reset(seed: number | bigint, teamSize: TeamSize, preset: StadiumPreset): void {
    this.inner.reset(BigInt(seed), teamSize, preset);
  }

  resetKickoff(): void {
    this.inner.reset_kickoff();
  }

  activePlayers(): number {
    return this.inner.active_players();
  }

  step(inputs: Uint8Array): void {
    this.inner.step(inputs);
  }

  stepWithCurves(inputs: Uint8Array, curves: Int8Array): void {
    this.inner.step_with_curves(inputs, curves);
  }

  stepMany(flatInputs: Uint8Array, ticks: number): void {
    this.inner.step_many(flatInputs, ticks);
  }

  stepManyWithCurves(flatInputs: Uint8Array, flatCurves: Int8Array, ticks: number): void {
    this.inner.step_many_with_curves(flatInputs, flatCurves, ticks);
  }

  getSnapshot(): GameStateSnapshot {
    return this.inner.get_snapshot() as GameStateSnapshot;
  }

  getPhysicsConfig(): PhysicsConfig {
    return this.inner.get_physics_config() as PhysicsConfig;
  }

  updatePhysicsConfig(config: PhysicsConfig): void {
    this.inner.update_physics_config(config);
  }

  setPlayerStatWeights(weights: StatWeights[]): void {
    this.inner.set_player_stat_weights(weights);
  }

  saveState(): Uint8Array {
    return this.inner.save_state();
  }

  loadState(bytes: Uint8Array): void {
    this.inner.load_state(bytes);
  }

  stateHashHex(): string {
    return this.inner.state_hash_hex();
  }

  free(): void {
    this.inner.free();
  }
}
