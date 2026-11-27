import { describe, expect, it } from 'vitest';
import {
  decodeBase64,
  findNearestKeyframeIndex,
  validateAndDecodeReplay,
} from './ReplayPlayer';
import type { ReplayFile } from './types';

function makeMinimalReplay(overrides: Partial<ReplayFile['metadata']> = {}): ReplayFile {
  // 2 ticks * 2 players = 4 zero bytes -> base64 "AAAAAA=="
  return {
    metadata: {
      version: 1,
      seed: 1,
      stadiumPreset: 'classic',
      teamSize: 1,
      matchDurationTicks: 10800,
      scoreLimit: 3,
      redTeam: 'ChaserBot',
      blueTeam: 'GoalieBot',
      finalScore: [0, 0],
      totalTicks: 2,
      goalEvents: [],
      finalStateHash: '0123456789abcdef',
      keyframeInterval: 60,
      elapsedMs: 1.5,
      redFaults: 0,
      blueFaults: 0,
      ...overrides,
    },
    inputsB64: 'AAAAAA==',
    keyframes: [{ tick: 0, stateB64: 'SFhCMQ==' }],
  };
}

describe('ReplayPlayer helpers', () => {
  it('decodes base64 to exact bytes', () => {
    const bytes = decodeBase64('SFhCMQ=='); // "HXB1"
    expect(Array.from(bytes)).toEqual([72, 88, 66, 49]);
  });

  it('finds nearest preceding keyframe via binary search', () => {
    const kfs = [{ tick: 0 }, { tick: 60 }, { tick: 120 }, { tick: 180 }];
    expect(findNearestKeyframeIndex(kfs, 0)).toBe(0);
    expect(findNearestKeyframeIndex(kfs, 59)).toBe(0);
    expect(findNearestKeyframeIndex(kfs, 60)).toBe(1);
    expect(findNearestKeyframeIndex(kfs, 179)).toBe(2);
    expect(findNearestKeyframeIndex(kfs, 250)).toBe(3);
    expect(findNearestKeyframeIndex([], 10)).toBe(-1);
  });

  it('validates replay metadata and input byte length', () => {
    const valid = validateAndDecodeReplay(makeMinimalReplay());
    expect(valid.rawInputs.length).toBe(4);
    expect(valid.preset).toBe('classic');
    expect(valid.teamSize).toBe(1);

    // 3v3 replay: 2 ticks * 6 players = 12 zero bytes -> "AAAAAAAAAAAAAAAA"
    const valid3v3 = makeMinimalReplay({ teamSize: 3, stadiumPreset: 'big' });
    valid3v3.inputsB64 = 'AAAAAAAAAAAAAAAA';
    const decoded3v3 = validateAndDecodeReplay(valid3v3);
    expect(decoded3v3.teamSize).toBe(3);
    expect(decoded3v3.preset).toBe('big');
    expect(decoded3v3.rawInputs.length).toBe(12);

    // 5v5 huge replay: 2 ticks * 10 players = 20 zero bytes
    const valid5v5 = makeMinimalReplay({ teamSize: 5, stadiumPreset: 'huge' });
    valid5v5.inputsB64 = btoa('\0'.repeat(20));
    const decoded5v5 = validateAndDecodeReplay(valid5v5);
    expect(decoded5v5.teamSize).toBe(5);
    expect(decoded5v5.preset).toBe('huge');
    expect(decoded5v5.rawInputs.length).toBe(20);

    expect(() => validateAndDecodeReplay(makeMinimalReplay({ version: 2 }))).toThrow(
      /Unsupported replay version/,
    );
    expect(() => validateAndDecodeReplay(makeMinimalReplay({ teamSize: 7 }))).toThrow(
      /Invalid teamSize/,
    );
    expect(() => validateAndDecodeReplay(makeMinimalReplay({ totalTicks: 10 }))).toThrow(
      /length mismatch/,
    );
  });

  it('sorts unsorted keyframes and rejects invalid inputsB64 or out-of-range keyframe ticks', () => {
    const unsorted = makeMinimalReplay();
    unsorted.keyframes = [
      { tick: 2, stateB64: 'SFhCMQ==' },
      { tick: 0, stateB64: 'SFhCMQ==' },
    ];
    const decoded = validateAndDecodeReplay(unsorted);
    expect(decoded.keyframes.map((k) => k.tick)).toEqual([0, 2]);

    const badInputs = makeMinimalReplay();
    (badInputs as unknown as { inputsB64: unknown }).inputsB64 = 123;
    expect(() => validateAndDecodeReplay(badInputs)).toThrow(/inputsB64/);

    const negKf = makeMinimalReplay();
    negKf.keyframes = [{ tick: -1, stateB64: 'SFhCMQ==' }];
    expect(() => validateAndDecodeReplay(negKf)).toThrow(/Invalid keyframe tick/);

    const futureKf = makeMinimalReplay();
    futureKf.keyframes = [{ tick: 99, stateB64: 'SFhCMQ==' }];
    expect(() => validateAndDecodeReplay(futureKf)).toThrow(/Invalid keyframe tick/);
  });
});
