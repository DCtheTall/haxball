import { describe, expect, it } from 'vitest';
import { PlayerInputFlags } from '../engine/types';
import { KeyboardInput } from './KeyboardInput';

describe('KeyboardInput', () => {
  it('maps WASD + Space/X to Red P1 bitmask', () => {
    const kb = new KeyboardInput();
    kb.pressCode('KeyW');
    kb.pressCode('KeyD');
    kb.pressCode('Space');

    expect(kb.getRedInput()).toBe(
      PlayerInputFlags.UP | PlayerInputFlags.RIGHT | PlayerInputFlags.KICK,
    );
    expect(kb.getBlueInput()).toBe(PlayerInputFlags.NONE);
  });

  it('maps Arrows + Enter/ShiftRight to Blue P2 bitmask', () => {
    const kb = new KeyboardInput();
    kb.pressCode('ArrowDown');
    kb.pressCode('ArrowLeft');
    kb.pressCode('Enter');

    expect(kb.getBlueInput()).toBe(
      PlayerInputFlags.DOWN | PlayerInputFlags.LEFT | PlayerInputFlags.KICK,
    );
    expect(kb.getRedInput()).toBe(PlayerInputFlags.NONE);
  });

  it('populates correct player slots for 1v1 and 2v2 buffers', () => {
    const kb = new KeyboardInput();
    kb.pressCode('KeyD');
    kb.pressCode('ArrowLeft');

    expect(Array.from(kb.buildInputBuffer(2))).toEqual([
      PlayerInputFlags.RIGHT,
      PlayerInputFlags.LEFT,
    ]);
    expect(Array.from(kb.buildInputBuffer(4))).toEqual([
      PlayerInputFlags.RIGHT,
      PlayerInputFlags.NONE,
      PlayerInputFlags.LEFT,
      PlayerInputFlags.NONE,
    ]);
  });

  it('clears all pressed keys on clear() and releaseCode()', () => {
    const kb = new KeyboardInput();
    kb.pressCode('KeyW');
    kb.pressCode('KeyX');
    kb.releaseCode('KeyW');
    expect(kb.getRedInput()).toBe(PlayerInputFlags.KICK);

    kb.clear();
    expect(kb.getRedInput()).toBe(PlayerInputFlags.NONE);
  });

  it('ignores keydown events from INPUT/SELECT targets and prevents default on arrows/space', () => {
    const kb = new KeyboardInput();
    const listeners = new Map<string, (e: unknown) => void>();
    const fakeWindow = {
      addEventListener: (type: string, fn: (e: unknown) => void) => listeners.set(type, fn),
      removeEventListener: (type: string) => listeners.delete(type),
    } as unknown as Window;

    kb.attach(fakeWindow);
    const onKeyDown = listeners.get('keydown')!;

    let prevented = false;
    onKeyDown({
      code: 'Space',
      target: { tagName: 'INPUT' },
      preventDefault: () => {
        prevented = true;
      },
    });
    expect(prevented).toBe(false);
    expect(kb.getRedInput()).toBe(PlayerInputFlags.NONE);

    onKeyDown({
      code: 'ArrowUp',
      target: { tagName: 'CANVAS' },
      preventDefault: () => {
        prevented = true;
      },
    });
    expect(prevented).toBe(true);
    expect(kb.getBlueInput()).toBe(PlayerInputFlags.UP);

    kb.detach(fakeWindow);
  });

  it('encodes Sprint and dedicated Kick Power tier keys for Red and Blue', () => {
    const kb = new KeyboardInput();
    kb.pressCode('KeyD');
    kb.pressCode('ShiftLeft');
    kb.pressCode('KeyE');
    expect(kb.getRedInput()).toBe(
      PlayerInputFlags.RIGHT |
        PlayerInputFlags.SPRINT |
        PlayerInputFlags.KICK |
        PlayerInputFlags.KICK_POWER_POWER,
    );

    kb.releaseCode('KeyE');
    kb.pressCode('KeyQ');
    expect(kb.getRedInput()).toBe(
      PlayerInputFlags.RIGHT |
        PlayerInputFlags.SPRINT |
        PlayerInputFlags.KICK |
        PlayerInputFlags.KICK_POWER_SOFT,
    );

    kb.pressCode('ArrowLeft');
    kb.pressCode('Slash');
    kb.pressCode('BracketRight');
    expect(kb.getBlueInput()).toBe(
      PlayerInputFlags.LEFT |
        PlayerInputFlags.SPRINT |
        PlayerInputFlags.KICK |
        PlayerInputFlags.KICK_POWER_POWER,
    );
  });
});
