import type { GameStateSnapshot } from '../engine/types';

export interface RenderOptions {
  showDebug: boolean;
  stateHashHex?: string;
}

interface TrailPoint {
  x: number;
  y: number;
}

const MAX_TRAIL_POINTS = 14;

export class CanvasRenderer {
  private readonly canvas: HTMLCanvasElement;
  private readonly ctx: CanvasRenderingContext2D;
  private ballTrail: TrailPoint[] = [];
  private ballSeamAngle = 0;
  private lastTick = -1;
  private lastPhase: GameStateSnapshot['phase'] | null = null;
  private lastScores: [number, number] | null = null;
  private lastGoalTeam: 0 | 1 | null = null;

  constructor(canvas: HTMLCanvasElement) {
    this.canvas = canvas;
    const ctx = canvas.getContext('2d');
    if (!ctx) {
      throw new Error('Failed to acquire 2D canvas rendering context');
    }
    this.ctx = ctx;
  }

  clearTrail(): void {
    this.ballTrail = [];
    this.ballSeamAngle = 0;
    this.lastTick = -1;
    this.lastPhase = null;
    this.lastScores = null;
    this.lastGoalTeam = null;
  }

  render(snapshot: GameStateSnapshot, options: RenderOptions): void {
    const { ctx, canvas } = this;
    const dpr = window.devicePixelRatio || 1;
    const cssWidth = canvas.clientWidth || 960;
    const cssHeight = canvas.clientHeight || 500;
    const targetW = Math.round(cssWidth * dpr);
    const targetH = Math.round(cssHeight * dpr);

    if (canvas.width !== targetW || canvas.height !== targetH) {
      canvas.width = targetW;
      canvas.height = targetH;
    }

    // Track phase transitions to latch scoring team and clear stale ball trails on kickoff reset
    const enteredGoal = snapshot.phase === 'GOAL_SCORED' && this.lastPhase !== 'GOAL_SCORED';
    const enteredKickoff =
      (snapshot.phase === 'KICKOFF_RED' || snapshot.phase === 'KICKOFF_BLUE') &&
      this.lastPhase !== snapshot.phase;

    if (enteredGoal) {
      if (this.lastScores && snapshot.scores[0] > this.lastScores[0]) {
        this.lastGoalTeam = 0;
      } else if (this.lastScores && snapshot.scores[1] > this.lastScores[1]) {
        this.lastGoalTeam = 1;
      } else {
        this.lastGoalTeam = snapshot.ball.x > 0 ? 0 : 1;
      }
    } else if (snapshot.phase !== 'GOAL_SCORED') {
      this.lastGoalTeam = null;
    }

    // Update ball trail on tick advance (reset if match restarted, jumped, or reset to kickoff)
    if (enteredKickoff || snapshot.tick < this.lastTick || snapshot.tick - this.lastTick > 10) {
      this.ballTrail = [];
      this.ballSeamAngle = 0;
    }
    if (snapshot.tick !== this.lastTick) {
      this.lastTick = snapshot.tick;
      this.ballSeamAngle += (snapshot.ball.omega ?? 0) * 0.45;
      const speedSq =
        snapshot.ball.vx * snapshot.ball.vx + snapshot.ball.vy * snapshot.ball.vy;
      if (speedSq > 0.25) {
        const prev = this.ballTrail[this.ballTrail.length - 1];
        if (prev) {
          const dx = snapshot.ball.x - prev.x;
          const dy = snapshot.ball.y - prev.y;
          if (dx * dx + dy * dy > 100 * 100) {
            this.ballTrail = [];
          }
        }
        this.ballTrail.push({ x: snapshot.ball.x, y: snapshot.ball.y });
        if (this.ballTrail.length > MAX_TRAIL_POINTS) {
          this.ballTrail.shift();
        }
      } else if (this.ballTrail.length > 0) {
        this.ballTrail.shift();
      }
    }

    this.lastPhase = snapshot.phase;
    this.lastScores = [snapshot.scores[0], snapshot.scores[1]];

    ctx.save();
    ctx.scale(dpr, dpr);

    // Background apron
    ctx.fillStyle = '#1b2620';
    ctx.fillRect(0, 0, cssWidth, cssHeight);

    // Compute world-to-canvas uniform scale with padding
    const pad = 28;
    const worldW = snapshot.pitch.outerWidth + snapshot.pitch.goalDepth * 0.4;
    const worldH = snapshot.pitch.outerHeight;
    const scale = Math.max(
      0.1,
      Math.min((cssWidth - pad * 2) / worldW, (cssHeight - pad * 2) / worldH),
    );

    ctx.save();
    ctx.translate(cssWidth / 2, cssHeight / 2);
    ctx.scale(scale, scale);

    this.drawPitch(snapshot);
    this.drawKickoffBarrier(snapshot);
    this.drawGoals(snapshot);
    this.drawBallTrail(snapshot);
    this.drawPlayers(snapshot, options.showDebug);
    this.drawBall(snapshot, options.showDebug);

    ctx.restore();

    // Screen-space overlays
    if (options.showDebug) {
      this.drawDebugHud(snapshot, options.stateHashHex);
    }
    this.drawPhaseBanner(snapshot, cssWidth, cssHeight);

    ctx.restore();
  }

  private drawPitch(snapshot: GameStateSnapshot): void {
    const { ctx } = this;
    const pw = snapshot.pitch.width / 2;
    const ph = snapshot.pitch.height / 2;
    const ow = snapshot.pitch.outerWidth / 2;
    const oh = snapshot.pitch.outerHeight / 2;
    const kr = snapshot.pitch.kickoffRadius;

    // Outer apron boundary
    ctx.fillStyle = '#38573c';
    ctx.beginPath();
    ctx.roundRect(-ow, -oh, ow * 2, oh * 2, 12);
    ctx.fill();
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.14)';
    ctx.lineWidth = 2;
    ctx.stroke();

    // Playable turf with subtle vertical mowing stripes
    ctx.save();
    ctx.beginPath();
    ctx.rect(-pw, -ph, pw * 2, ph * 2);
    ctx.clip();

    const stripes = 10;
    const stripeW = (pw * 2) / stripes;
    for (let i = 0; i < stripes; i++) {
      ctx.fillStyle = i % 2 === 0 ? '#5c8c58' : '#53814f';
      ctx.fillRect(-pw + i * stripeW, -ph, stripeW + 0.5, ph * 2);
    }
    ctx.restore();

    // Pitch lines
    ctx.strokeStyle = 'rgba(240, 250, 240, 0.78)';
    ctx.lineWidth = 2.5;
    ctx.strokeRect(-pw, -ph, pw * 2, ph * 2);

    // Midline
    ctx.beginPath();
    ctx.moveTo(0, -ph);
    ctx.lineTo(0, ph);
    ctx.stroke();

    // Center circle & spot
    ctx.beginPath();
    ctx.arc(0, 0, kr, 0, Math.PI * 2);
    ctx.stroke();

    ctx.fillStyle = 'rgba(240, 250, 240, 0.85)';
    ctx.beginPath();
    ctx.arc(0, 0, 4, 0, Math.PI * 2);
    ctx.fill();
  }

  private drawKickoffBarrier(snapshot: GameStateSnapshot): void {
    if (snapshot.phase !== 'KICKOFF_RED' && snapshot.phase !== 'KICKOFF_BLUE') {
      return;
    }

    const { ctx } = this;
    const oh = snapshot.pitch.outerHeight / 2;
    const kr = snapshot.pitch.kickoffRadius;
    const isRedKo = snapshot.phase === 'KICKOFF_RED';

    ctx.save();
    ctx.strokeStyle = isRedKo
      ? 'rgba(239, 68, 68, 0.72)'
      : 'rgba(59, 130, 246, 0.72)';
    ctx.lineWidth = 3;
    ctx.setLineDash([8, 6]);

    // Top midline barrier
    ctx.beginPath();
    ctx.moveTo(0, -oh);
    ctx.lineTo(0, -kr);
    ctx.stroke();

    // Bottom midline barrier
    ctx.beginPath();
    ctx.moveTo(0, kr);
    ctx.lineTo(0, oh);
    ctx.stroke();

    // Active center-circle arc barrier
    ctx.beginPath();
    if (isRedKo) {
      // Right semicircle (-PI/2 -> +PI/2)
      ctx.arc(0, 0, kr, -Math.PI / 2, Math.PI / 2, false);
    } else {
      // Left semicircle (+PI/2 -> 3*PI/2)
      ctx.arc(0, 0, kr, Math.PI / 2, (Math.PI * 3) / 2, false);
    }
    ctx.stroke();
    ctx.restore();
  }

  private drawGoals(snapshot: GameStateSnapshot): void {
    const { ctx } = this;
    const pw = snapshot.pitch.width / 2;
    const gh = snapshot.pitch.goalHalfHeight;
    const gd = snapshot.pitch.goalDepth;
    const postR = snapshot.pitch.goalpostRadius;

    const drawNet = (x0: number, x1: number, tint: string) => {
      const left = Math.min(x0, x1);
      const width = Math.abs(x1 - x0);

      ctx.fillStyle = tint;
      ctx.fillRect(left, -gh, width, gh * 2);

      // Net mesh grid
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.22)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (let x = left + 8; x < left + width; x += 8) {
        ctx.moveTo(x, -gh);
        ctx.lineTo(x, gh);
      }
      for (let y = -gh + 10; y < gh; y += 10) {
        ctx.moveTo(left, y);
        ctx.lineTo(left + width, y);
      }
      ctx.stroke();

      // Net frame
      ctx.strokeStyle = '#d9e2ec';
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.moveTo(x0, -gh);
      ctx.lineTo(x1, -gh);
      ctx.lineTo(x1, gh);
      ctx.lineTo(x0, gh);
      ctx.stroke();
    };

    drawNet(-pw, -pw - gd, 'rgba(239, 68, 68, 0.16)');
    drawNet(pw, pw + gd, 'rgba(59, 130, 246, 0.16)');

    // Four goalposts
    const posts: [number, number, string][] = [
      [-pw, -gh, '#fca5a5'],
      [-pw, gh, '#fca5a5'],
      [pw, -gh, '#93c5fd'],
      [pw, gh, '#93c5fd'],
    ];
    for (const [px, py, fill] of posts) {
      ctx.beginPath();
      ctx.arc(px, py, postR, 0, Math.PI * 2);
      ctx.fillStyle = fill;
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = '#111827';
      ctx.stroke();
    }
  }

  private drawBallTrail(snapshot: GameStateSnapshot): void {
    const { ctx } = this;
    const len = this.ballTrail.length;
    if (len < 2) return;

    const omega = snapshot.ball.omega ?? 0;
    const spinAbs = Math.abs(omega);
    let r = 255;
    let g = 255;
    let b = 255;
    let maxAlpha = 0.22;
    if (spinAbs > 0.15) {
      const blend = Math.min(1, (spinAbs - 0.15) / 0.85);
      if (omega > 0) {
        r = Math.round(255 - 221 * blend);
        g = Math.round(255 - 44 * blend);
        b = Math.round(255 - 17 * blend);
      } else {
        r = 255;
        g = Math.round(255 - 155 * blend);
        b = Math.round(255 - 75 * blend);
      }
      maxAlpha = 0.22 + 0.28 * Math.min(1, spinAbs);
    }

    for (let i = 0; i < len; i++) {
      const pt = this.ballTrail[i];
      const frac = (i + 1) / len;
      ctx.beginPath();
      ctx.arc(pt.x, pt.y, snapshot.ball.radius * (0.35 + 0.55 * frac), 0, Math.PI * 2);
      ctx.fillStyle = `rgba(${r}, ${g}, ${b}, ${(frac * maxAlpha).toFixed(3)})`;
      ctx.fill();
    }
  }

  private drawPlayers(snapshot: GameStateSnapshot, showDebug: boolean): void {
    const { ctx } = this;
    let redNum = 0;
    let blueNum = 0;

    for (const p of snapshot.players) {
      const isRed = p.team === 0;
      const label = isRed ? ++redNum : ++blueNum;

      // Kick impulse flash ring (luminance, thickness, and radius scale with kick power tier)
      if (p.kickFlash > 0) {
        const progress = 1 - p.kickFlash / 8;
        const fade = 1 - progress;
        if (snapshot.variableKickEnabled ?? snapshot.staminaKickEnabled) {
          let lum = 0.92;
          let lineWidth = 2.7;
          let baseR = 4;
          let expand = 10;
          let rgb = '255, 255, 255';
          if (p.lastKickPower === 1) {
            lum = 0.4;
            lineWidth = 1.6;
            baseR = 3;
            expand = 6;
            rgb = '203, 213, 225';
          } else if (p.lastKickPower === 2) {
            lum = 0.68;
            lineWidth = 2.2;
            baseR = 3.5;
            expand = 8.5;
            rgb = '226, 232, 240';
          } else if (p.lastKickPower === 3) {
            lum = 1.0;
            lineWidth = 3.6;
            baseR = 5;
            expand = 13;
            rgb = '254, 240, 138';
          }
          if (p.lastKickPower === 3) {
            ctx.beginPath();
            ctx.arc(p.x, p.y, p.radius + baseR + progress * expand + 2.5, 0, Math.PI * 2);
            ctx.strokeStyle = `rgba(250, 204, 21, ${(fade * 0.42).toFixed(2)})`;
            ctx.lineWidth = 5.5;
            ctx.stroke();
          }
          ctx.beginPath();
          ctx.arc(p.x, p.y, p.radius + baseR + progress * expand, 0, Math.PI * 2);
          ctx.strokeStyle = `rgba(${rgb}, ${(fade * lum).toFixed(2)})`;
          ctx.lineWidth = lineWidth;
          ctx.stroke();
        } else {
          ctx.beginPath();
          ctx.arc(p.x, p.y, p.radius + 4 + progress * 10, 0, Math.PI * 2);
          ctx.strokeStyle = `rgba(255, 255, 255, ${fade.toFixed(2)})`;
          ctx.lineWidth = 2.5;
          ctx.stroke();
        }
      }

      // Disc body
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.radius, 0, Math.PI * 2);
      ctx.fillStyle = isRed ? '#e55039' : '#3b82f6';
      ctx.fill();

      // White ring when kick is armed, dark ring otherwise
      ctx.lineWidth = p.isKicking ? 3.2 : 2.2;
      ctx.strokeStyle = p.isKicking ? '#ffffff' : '#111827';
      ctx.stroke();

      // Subtle edge overlay when sprinting (amber-gold) or recovering stamina (soft emerald)
      const staminaOn = Boolean(snapshot.staminaEnabled ?? snapshot.staminaKickEnabled);
      if (staminaOn && p.staminaState > 0) {
        ctx.beginPath();
        if (p.staminaState === 1) {
          ctx.arc(p.x, p.y, p.radius + 1.8, 0, Math.PI * 2);
          ctx.strokeStyle = 'rgba(251, 191, 36, 0.72)';
          ctx.lineWidth = 2.0;
        } else if (p.staminaState === 2) {
          ctx.arc(p.x, p.y, p.radius + 1.5, 0, Math.PI * 2);
          ctx.strokeStyle = 'rgba(74, 222, 128, 0.34)';
          ctx.lineWidth = 1.6;
        } else {
          ctx.arc(p.x, p.y, p.radius + 1.7, 0, Math.PI * 2);
          ctx.strokeStyle = 'rgba(74, 222, 128, 0.62)';
          ctx.lineWidth = 2.0;
        }
        ctx.stroke();
      }

      // Player number
      ctx.fillStyle = '#ffffff';
      ctx.font = `700 ${Math.round(p.radius * 0.85)}px ui-sans-serif, system-ui, sans-serif`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(String(label), p.x, p.y + 0.5);

      // Per-player stamina bar when Stamina mode is enabled
      if (staminaOn) {
        const maxSt = p.maxStamina ?? 1;
        const st = Math.max(0, Math.min(1, (p.stamina ?? maxSt) / Math.max(1e-6, maxSt)));
        const barW = p.radius * 2;
        const barH = 3.5;
        const bx = p.x - barW * 0.5;
        const by = p.y + p.radius + 3.5;
        ctx.fillStyle = 'rgba(15, 23, 42, 0.78)';
        ctx.fillRect(bx, by, barW, barH);
        if (st > 0.01) {
          ctx.fillStyle = st > 0.5 ? '#22c55e' : st > 0.25 ? '#f59e0b' : '#ef4444';
          ctx.fillRect(bx, by, barW * st, barH);
        }
        if (showDebug) {
          ctx.fillStyle = '#f8fafc';
          ctx.font = '600 9px ui-monospace, SFMono-Regular, Menlo, monospace';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'top';
          ctx.fillText(`${Math.round(st * 100)}%`, p.x, by + barH + 2);
        }
      }

      if (showDebug) {
        this.drawVelocityVector(p.x, p.y, p.vx, p.vy, '#fde047');
      }
    }
  }

  private drawBall(snapshot: GameStateSnapshot, showDebug: boolean): void {
    const { ctx } = this;
    const { ball } = snapshot;

    ctx.beginPath();
    ctx.arc(ball.x, ball.y, ball.radius, 0, Math.PI * 2);
    ctx.fillStyle = '#f8fafc';
    ctx.fill();

    // Spinning seam indicator when angular velocity is active
    const omega = ball.omega ?? 0;
    if (Math.abs(omega) > 0.15) {
      const r = ball.radius * 0.85;
      const dx = Math.cos(this.ballSeamAngle) * r;
      const dy = Math.sin(this.ballSeamAngle) * r;
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(ball.x - dx, ball.y - dy);
      ctx.lineTo(ball.x + dx, ball.y + dy);
      ctx.lineWidth = 2.2;
      ctx.strokeStyle = omega > 0 ? 'rgba(6, 182, 212, 0.9)' : 'rgba(236, 72, 153, 0.9)';
      ctx.stroke();
      ctx.restore();
    }

    ctx.lineWidth = 2;
    ctx.strokeStyle = '#0f172a';
    ctx.stroke();

    if (showDebug) {
      this.drawVelocityVector(ball.x, ball.y, ball.vx, ball.vy, '#38bdf8');
    }
  }

  private drawVelocityVector(
    x: number,
    y: number,
    vx: number,
    vy: number,
    color: string,
  ): void {
    const { ctx } = this;
    const scale = 8;
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x + vx * scale, y + vy * scale);
    ctx.stroke();
    ctx.restore();
  }

  private drawDebugHud(snapshot: GameStateSnapshot, stateHashHex?: string): void {
    const { ctx } = this;
    const lines = [
      `TICK: ${snapshot.tick}  PHASE: ${snapshot.phase}`,
      `BALL: (${snapshot.ball.x.toFixed(1)}, ${snapshot.ball.y.toFixed(1)})  VEL: (${snapshot.ball.vx.toFixed(2)}, ${snapshot.ball.vy.toFixed(2)})${snapshot.curveShotsEnabled ? `  OMEGA: ${(snapshot.ball.omega ?? 0).toFixed(2)}` : ''}`,
      ...(stateHashHex ? [`HASH: ${stateHashHex}`] : []),
    ];

    if (snapshot.staminaEnabled ?? snapshot.staminaKickEnabled) {
      const redSt: string[] = [];
      const blueSt: string[] = [];
      let rIdx = 0;
      let bIdx = 0;
      for (const p of snapshot.players) {
        const maxSt = p.maxStamina ?? 1;
        const ratio = Math.max(0, Math.min(1, (p.stamina ?? maxSt) / Math.max(1e-6, maxSt)));
        const pct = snapshot.playerStatsEnabled
          ? `${Math.round(ratio * 100)}%(${Math.round(maxSt * 100)})`
          : `${Math.round(ratio * 100)}%`;
        if (p.team === 0) {
          redSt.push(`#${++rIdx} ${pct}`);
        } else {
          blueSt.push(`#${++bIdx} ${pct}`);
        }
      }
      if (redSt.length > 0) lines.push(`RED STAMINA:  ${redSt.join('  ')}`);
      if (blueSt.length > 0) lines.push(`BLUE STAMINA: ${blueSt.join('  ')}`);
    }

    ctx.save();
    ctx.font = '12px ui-monospace, SFMono-Regular, Menlo, monospace';
    let maxTextW = 325;
    for (const line of lines) {
      maxTextW = Math.max(maxTextW, ctx.measureText(line).width);
    }
    const boxW = Math.ceil(maxTextW + 20);

    ctx.fillStyle = 'rgba(15, 23, 42, 0.78)';
    ctx.beginPath();
    ctx.roundRect(12, 12, boxW, lines.length * 18 + 14, 8);
    ctx.fill();

    ctx.fillStyle = '#a7f3d0';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    lines.forEach((line, idx) => {
      ctx.fillText(line, 22, 20 + idx * 18);
    });
    ctx.restore();
  }

  private drawPhaseBanner(
    snapshot: GameStateSnapshot,
    cssWidth: number,
    cssHeight: number,
  ): void {
    if (snapshot.phase !== 'GOAL_SCORED' && snapshot.phase !== 'FINISHED') {
      return;
    }

    const { ctx } = this;
    let title = '';
    let accent = '#ffffff';
    if (snapshot.phase === 'GOAL_SCORED') {
      const redScored = this.lastGoalTeam !== null ? this.lastGoalTeam === 0 : snapshot.ball.x > 0;
      title = redScored ? 'GOAL! RED SCORES' : 'GOAL! BLUE SCORES';
      accent = redScored ? '#f87171' : '#60a5fa';
    } else {
      const [r, b] = snapshot.scores;
      title =
        r > b ? 'FULL TIME — RED WINS!' : b > r ? 'FULL TIME — BLUE WINS!' : 'FULL TIME — DRAW';
      accent = r > b ? '#f87171' : b > r ? '#60a5fa' : '#e2e8f0';
    }

    ctx.save();
    const boxW = 340;
    const boxH = 56;
    const x = (cssWidth - boxW) / 2;
    const y = cssHeight * 0.14;
    ctx.fillStyle = 'rgba(15, 23, 42, 0.86)';
    ctx.beginPath();
    ctx.roundRect(x, y, boxW, boxH, 12);
    ctx.fill();
    ctx.strokeStyle = accent;
    ctx.lineWidth = 2;
    ctx.stroke();

    ctx.fillStyle = accent;
    ctx.font = '800 22px ui-sans-serif, system-ui, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(title, cssWidth / 2, y + boxH / 2);
    ctx.restore();
  }
}
