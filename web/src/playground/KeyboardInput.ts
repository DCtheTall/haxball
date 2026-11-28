import { PlayerInputFlags } from '../engine/types';

const PREVENT_DEFAULT_CODES = new Set([
  'ArrowUp',
  'ArrowDown',
  'ArrowLeft',
  'ArrowRight',
  'Space',
  'Slash',
]);

/**
 * Tracks local 2-player keyboard controls:
 * - Red (P1): WASD + Space (or X)
 * - Blue (P2): Arrow Keys + Enter (or ShiftRight)
 */
export class KeyboardInput {
  private readonly pressed = new Set<string>();
  private readonly onKeyDownBound: (e: KeyboardEvent) => void;
  private readonly onKeyUpBound: (e: KeyboardEvent) => void;
  private readonly onBlurBound: () => void;

  constructor() {
    this.onKeyDownBound = (e) => this.handleKeyDown(e);
    this.onKeyUpBound = (e) => this.handleKeyUp(e);
    this.onBlurBound = () => this.clear();
  }

  attach(target: Window = window): void {
    target.addEventListener('keydown', this.onKeyDownBound);
    target.addEventListener('keyup', this.onKeyUpBound);
    target.addEventListener('blur', this.onBlurBound);
  }

  detach(target: Window = window): void {
    target.removeEventListener('keydown', this.onKeyDownBound);
    target.removeEventListener('keyup', this.onKeyUpBound);
    target.removeEventListener('blur', this.onBlurBound);
    this.clear();
  }

  clear(): void {
    this.pressed.clear();
  }

  pressCode(code: string): void {
    this.pressed.add(code);
  }

  releaseCode(code: string): void {
    this.pressed.delete(code);
  }

  private handleKeyDown(e: KeyboardEvent): void {
    const tag = (e.target as HTMLElement | null)?.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') {
      return;
    }
    if (PREVENT_DEFAULT_CODES.has(e.code)) {
      e.preventDefault();
    }
    this.pressed.add(e.code);
  }

  private handleKeyUp(e: KeyboardEvent): void {
    this.pressed.delete(e.code);
  }

  /** Computes the 1-byte PlayerInput bitmask for Red P1 (WASD + ShiftLeft sprint + Q/C/Space/E kick tiers). */
  getRedInput(): number {
    let mask = PlayerInputFlags.NONE;
    if (this.pressed.has('KeyW')) mask |= PlayerInputFlags.UP;
    if (this.pressed.has('KeyS')) mask |= PlayerInputFlags.DOWN;
    if (this.pressed.has('KeyA')) mask |= PlayerInputFlags.LEFT;
    if (this.pressed.has('KeyD')) mask |= PlayerInputFlags.RIGHT;
    if (this.pressed.has('ShiftLeft')) mask |= PlayerInputFlags.SPRINT;
    if (this.pressed.has('KeyE')) {
      mask |= PlayerInputFlags.KICK | PlayerInputFlags.KICK_POWER_POWER;
    } else if (this.pressed.has('KeyQ')) {
      mask |= PlayerInputFlags.KICK | PlayerInputFlags.KICK_POWER_SOFT;
    } else if (this.pressed.has('KeyC')) {
      mask |= PlayerInputFlags.KICK | PlayerInputFlags.KICK_POWER_MEDIUM;
    } else if (this.pressed.has('Space') || this.pressed.has('KeyX')) {
      mask |= PlayerInputFlags.KICK | PlayerInputFlags.KICK_POWER_STANDARD;
    }
    return mask;
  }

  /** Computes the 1-byte PlayerInput bitmask for Blue P2 (Arrows + Slash sprint + [/;/Enter/] kick tiers). */
  getBlueInput(): number {
    let mask = PlayerInputFlags.NONE;
    if (this.pressed.has('ArrowUp')) mask |= PlayerInputFlags.UP;
    if (this.pressed.has('ArrowDown')) mask |= PlayerInputFlags.DOWN;
    if (this.pressed.has('ArrowLeft')) mask |= PlayerInputFlags.LEFT;
    if (this.pressed.has('ArrowRight')) mask |= PlayerInputFlags.RIGHT;
    if (this.pressed.has('Slash')) mask |= PlayerInputFlags.SPRINT;
    if (this.pressed.has('BracketRight')) {
      mask |= PlayerInputFlags.KICK | PlayerInputFlags.KICK_POWER_POWER;
    } else if (this.pressed.has('BracketLeft')) {
      mask |= PlayerInputFlags.KICK | PlayerInputFlags.KICK_POWER_SOFT;
    } else if (this.pressed.has('Semicolon')) {
      mask |= PlayerInputFlags.KICK | PlayerInputFlags.KICK_POWER_MEDIUM;
    } else if (this.pressed.has('Enter') || this.pressed.has('ShiftRight')) {
      mask |= PlayerInputFlags.KICK | PlayerInputFlags.KICK_POWER_STANDARD;
    }
    return mask;
  }

  /** Computes signed curve request (-100..=100) for Red P1 (`KeyZ` = -100, `KeyR` = +100). */
  getRedCurve(): number {
    const neg = this.pressed.has('KeyZ');
    const pos = this.pressed.has('KeyR');
    if (pos && !neg) return 100;
    if (neg && !pos) return -100;
    return 0;
  }

  /** Computes signed curve request (-100..=100) for Blue P2 (`Comma` = -100, `Period` = +100). */
  getBlueCurve(): number {
    const neg = this.pressed.has('Comma');
    const pos = this.pressed.has('Period');
    if (pos && !neg) return 100;
    if (neg && !pos) return -100;
    return 0;
  }

  /** Builds the full `Uint8Array` input buffer for `activePlayers` (2 for 1v1, 4 for 2v2). */
  buildInputBuffer(activePlayers: number): Uint8Array {
    const buf = new Uint8Array(activePlayers);
    const teamSize = activePlayers / 2;
    buf[0] = this.getRedInput();
    buf[teamSize] = this.getBlueInput();
    return buf;
  }

  /** Builds the parallel `Int8Array` signed curve buffer for `activePlayers`. */
  buildCurveBuffer(activePlayers: number): Int8Array {
    const buf = new Int8Array(activePlayers);
    const teamSize = activePlayers / 2;
    buf[0] = this.getRedCurve();
    buf[teamSize] = this.getBlueCurve();
    return buf;
  }
}
