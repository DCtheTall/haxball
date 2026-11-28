import type { GameStateSnapshot, PhysicsConfig, StadiumPreset, TeamSize } from '../engine/types';
import { HaxBallEngine } from '../engine/wasmLoader';
import { CanvasRenderer } from '../render/CanvasRenderer';
import { KeyboardInput } from './KeyboardInput';

const FIXED_TICK_MS = 1000 / 60;
const MAX_ACCUM_MS = 100;

interface SliderSpec {
  key: keyof PhysicsConfig;
  label: string;
  min: number;
  max: number;
  step: number;
  decimals: number;
}

const TUNING_SLIDERS: SliderSpec[] = [
  { key: 'playerAccel', label: 'Player Accel', min: 0.02, max: 0.3, step: 0.005, decimals: 3 },
  { key: 'kickingAccel', label: 'Kicking Accel', min: 0.01, max: 0.2, step: 0.005, decimals: 3 },
  { key: 'playerDamping', label: 'Player Damping', min: 0.85, max: 0.995, step: 0.005, decimals: 3 },
  { key: 'ballDamping', label: 'Ball Damping', min: 0.9, max: 0.999, step: 0.002, decimals: 3 },
  { key: 'kickStrength', label: 'Kick Strength', min: 1.0, max: 12.0, step: 0.25, decimals: 2 },
  { key: 'kickMargin', label: 'Kick Margin', min: 0.0, max: 14.0, step: 0.5, decimals: 1 },
  { key: 'playerBCoef', label: 'Player Bounce', min: 0.0, max: 1.5, step: 0.05, decimals: 2 },
  { key: 'ballBCoef', label: 'Ball Bounce', min: 0.0, max: 1.5, step: 0.05, decimals: 2 },
  { key: 'playerRadius', label: 'Player Radius', min: 10, max: 24, step: 1, decimals: 0 },
  { key: 'ballRadius', label: 'Ball Radius', min: 6, max: 18, step: 1, decimals: 0 },
];

function formatClock(ticksRemaining: number): string {
  const totalSeconds = Math.ceil(ticksRemaining / 60);
  const mins = Math.floor(totalSeconds / 60);
  const secs = totalSeconds % 60;
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

export class PlaygroundView {
  private readonly root: HTMLElement;
  private readonly keyboard = new KeyboardInput();
  private engine: HaxBallEngine | null = null;
  private renderer: CanvasRenderer | null = null;
  private rafId: number | null = null;
  private lastFrameMs = 0;
  private accumulatorMs = 0;

  private preset: StadiumPreset = 'classic';
  private teamSize: TeamSize = 1;
  private paused = false;
  private showDebug = false;
  private destroyed = false;
  private seed = 1;
  private config: PhysicsConfig | null = null;

  // DOM refs
  private redScoreEl!: HTMLElement;
  private blueScoreEl!: HTMLElement;
  private clockEl!: HTMLElement;
  private phaseEl!: HTMLElement;
  private pauseBtn!: HTMLButtonElement;
  private sliderInputs = new Map<keyof PhysicsConfig, { input: HTMLInputElement; valueEl: HTMLElement }>();
  private copyToastEl!: HTMLElement;

  constructor(root: HTMLElement) {
    this.root = root;
  }

  async mount(): Promise<void> {
    this.renderShell();
    const canvas = this.root.querySelector<HTMLCanvasElement>('#pitch-canvas');
    if (!canvas) {
      throw new Error('Missing #pitch-canvas element');
    }
    this.renderer = new CanvasRenderer(canvas);
    const engine = await HaxBallEngine.create(this.seed, this.teamSize, this.preset);
    if (this.destroyed) {
      engine.free();
      return;
    }
    this.engine = engine;
    this.config = this.engine.getPhysicsConfig();
    this.syncSlidersFromConfig();
    this.keyboard.attach(window);

    this.lastFrameMs = performance.now();
    this.accumulatorMs = 0;
    this.renderCurrentFrame();
    this.rafId = requestAnimationFrame((now) => this.loop(now));
  }

  destroy(): void {
    this.destroyed = true;
    if (this.rafId !== null) {
      cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
    this.keyboard.detach(window);
    if (this.engine) {
      this.engine.free();
      this.engine = null;
    }
  }

  private renderShell(): void {
    this.root.innerHTML = `
      <div class="playground-layout">
        <section class="arena-column">
          <div class="scoreboard-bar">
            <div class="score-pill red">
              <span class="team-dot red"></span>
              <span class="team-label">RED</span>
              <span class="score-val" id="score-red">0</span>
            </div>
            <div class="match-meta">
              <span class="match-clock" id="match-clock">03:00</span>
              <span class="phase-badge" id="phase-badge">KICKOFF RED</span>
            </div>
            <div class="score-pill blue">
              <span class="score-val" id="score-blue">0</span>
              <span class="team-label">BLUE</span>
              <span class="team-dot blue"></span>
            </div>
            <div class="scoreboard-actions">
              <button class="btn" id="btn-pause" type="button">Pause</button>
              <button class="btn btn-primary" id="btn-reset" type="button">Reset Match</button>
            </div>
          </div>

          <div class="canvas-stage">
            <canvas id="pitch-canvas"></canvas>
          </div>

          <div class="controls-legend">
            <div class="legend-group">
              <span class="team-dot red"></span>
              <strong>Red (P1):</strong>
              <kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd> Move &nbsp;·&nbsp; <kbd>L-Shift</kbd> Sprint &nbsp;·&nbsp; <kbd>Q</kbd>/<kbd>C</kbd>/<kbd>Space</kbd>/<kbd>E</kbd> Kick &nbsp;·&nbsp; <kbd>Z</kbd>/<kbd>R</kbd> Curve
            </div>
            <div class="legend-group">
              <span class="team-dot blue"></span>
              <strong>Blue (P2):</strong>
              <kbd>↑</kbd><kbd>←</kbd><kbd>↓</kbd><kbd>→</kbd> Move &nbsp;·&nbsp; <kbd>/</kbd> Sprint &nbsp;·&nbsp; <kbd>[</kbd>/<kbd>;</kbd>/<kbd>Enter</kbd>/<kbd>]</kbd> Kick &nbsp;·&nbsp; <kbd>,</kbd>/<kbd>.</kbd> Curve
            </div>
          </div>
        </section>

        <aside class="tuning-panel">
          <div class="panel-header">
            <h2>Physics &amp; Stadium</h2>
            <label class="toggle-row">
              <input type="checkbox" id="toggle-debug" />
              <span>Debug HUD</span>
            </label>
          </div>

          <div class="control-row">
            <label for="select-preset">Stadium Preset</label>
            <select id="select-preset">
              <option value="classic">Classic</option>
              <option value="big">Big</option>
              <option value="huge">Huge</option>
            </select>
          </div>

          <div class="control-row">
            <label for="select-mode">Match Format</label>
            <select id="select-mode">
              <option value="1">1v1 (2 players)</option>
              <option value="2">2v2 (4 players)</option>
              <option value="3">3v3 (6 players)</option>
              <option value="4">4v4 (8 players)</option>
              <option value="5">5v5 (10 players)</option>
              <option value="6">6v6 (12 players)</option>
            </select>
          </div>

          <div class="control-row">
            <label class="toggle-row">
              <input type="checkbox" id="toggle-stamina" />
              <span>Stamina (Sprint &amp; Fatigue)</span>
            </label>
          </div>

          <div class="control-row">
            <label class="toggle-row">
              <input type="checkbox" id="toggle-variable-kick" />
              <span>Variable Kick Power (4 Tiers)</span>
            </label>
          </div>

          <div class="control-row">
            <label class="toggle-row">
              <input type="checkbox" id="toggle-curve-shots" />
              <span>Curve Shots (Magnus Spin)</span>
            </label>
          </div>

          <div class="control-row">
            <label class="toggle-row">
              <input type="checkbox" id="toggle-player-stats" />
              <span>Player Stat Customization</span>
            </label>
          </div>

          <div class="sliders-list" id="sliders-list"></div>

          <div class="panel-footer">
            <button class="btn" id="btn-reset-physics" type="button">Reset Physics</button>
            <button class="btn" id="btn-copy-config" type="button">Copy JSON</button>
          </div>
          <div class="copy-toast" id="copy-toast"></div>
        </aside>
      </div>
    `;

    this.redScoreEl = this.root.querySelector('#score-red')!;
    this.blueScoreEl = this.root.querySelector('#score-blue')!;
    this.clockEl = this.root.querySelector('#match-clock')!;
    this.phaseEl = this.root.querySelector('#phase-badge')!;
    this.pauseBtn = this.root.querySelector('#btn-pause')!;
    this.copyToastEl = this.root.querySelector('#copy-toast')!;

    // Build physics sliders
    const slidersContainer = this.root.querySelector('#sliders-list')!;
    this.sliderInputs.clear();
    for (const spec of TUNING_SLIDERS) {
      const row = document.createElement('div');
      row.className = 'slider-item';
      row.innerHTML = `
        <div class="slider-label-row">
          <span>${spec.label}</span>
          <span class="slider-val" data-val-for="${spec.key}">--</span>
        </div>
        <input
          type="range"
          min="${spec.min}"
          max="${spec.max}"
          step="${spec.step}"
          data-key="${spec.key}"
        />
      `;
      const input = row.querySelector('input')!;
      const valueEl = row.querySelector<HTMLElement>('.slider-val')!;
      input.addEventListener('input', () => {
        const val = parseFloat(input.value);
        valueEl.textContent = val.toFixed(spec.decimals);
        this.applySliderUpdate(spec.key, val);
      });
      input.addEventListener('change', () => input.blur());
      this.sliderInputs.set(spec.key, { input, valueEl });
      slidersContainer.appendChild(row);
    }

    // Wire actions
    this.pauseBtn.addEventListener('click', () => {
      this.paused = !this.paused;
      this.pauseBtn.textContent = this.paused ? 'Resume' : 'Pause';
      this.pauseBtn.blur();
    });

    const resetBtn = this.root.querySelector<HTMLButtonElement>('#btn-reset')!;
    resetBtn.addEventListener('click', () => {
      this.resetMatch(false);
      resetBtn.blur();
    });

    const debugCheckbox = this.root.querySelector<HTMLInputElement>('#toggle-debug')!;
    debugCheckbox.addEventListener('change', () => {
      this.showDebug = debugCheckbox.checked;
      debugCheckbox.blur();
      this.renderCurrentFrame();
    });

    const staminaCheckbox = this.root.querySelector<HTMLInputElement>('#toggle-stamina')!;
    const variableKickCheckbox = this.root.querySelector<HTMLInputElement>('#toggle-variable-kick')!;
    const curveCheckbox = this.root.querySelector<HTMLInputElement>('#toggle-curve-shots')!;
    const statsCheckbox = this.root.querySelector<HTMLInputElement>('#toggle-player-stats')!;
    const applyFeatureToggles = () => {
      if (!this.engine || !this.config) return;
      const staminaOn = staminaCheckbox.checked;
      const varKickOn = variableKickCheckbox.checked;
      const curveOn = curveCheckbox.checked;
      let statsOn = statsCheckbox.checked;
      if (statsOn && !staminaOn && !varKickOn && !curveOn) {
        // Player stats require at least one mechanic dimension besides base cruise
        statsOn = false;
        statsCheckbox.checked = false;
      }
      const next: PhysicsConfig = {
        ...this.config,
        staminaKickEnabled: staminaOn && varKickOn,
        staminaEnabled: staminaOn,
        variableKickEnabled: varKickOn,
        curveShotsEnabled: curveOn,
        playerStatsEnabled: statsOn,
      };
      this.engine.updatePhysicsConfig(next);
      this.config = this.engine.getPhysicsConfig();
      this.syncSlidersFromConfig();
      this.renderCurrentFrame();
    };
    for (const cb of [staminaCheckbox, variableKickCheckbox, curveCheckbox, statsCheckbox]) {
      cb.addEventListener('change', () => {
        if (cb === statsCheckbox && statsCheckbox.checked) {
          if (!staminaCheckbox.checked && !variableKickCheckbox.checked && !curveCheckbox.checked) {
            staminaCheckbox.checked = true;
            variableKickCheckbox.checked = true;
          }
        }
        applyFeatureToggles();
        cb.blur();
      });
    }

    const presetSelect = this.root.querySelector<HTMLSelectElement>('#select-preset')!;
    presetSelect.addEventListener('change', () => {
      this.preset =
        presetSelect.value === 'huge'
          ? 'huge'
          : presetSelect.value === 'big'
            ? 'big'
            : 'classic';
      presetSelect.blur();
      this.resetMatch(true);
    });

    const modeSelect = this.root.querySelector<HTMLSelectElement>('#select-mode')!;
    modeSelect.addEventListener('change', () => {
      const parsed = Number(modeSelect.value);
      this.teamSize = (parsed >= 1 && parsed <= 6 ? parsed : 1) as TeamSize;
      modeSelect.blur();
      this.resetMatch(false);
    });

    const resetPhysicsBtn = this.root.querySelector<HTMLButtonElement>('#btn-reset-physics')!;
    resetPhysicsBtn.addEventListener('click', () => {
      this.resetMatch(true);
      resetPhysicsBtn.blur();
    });

    const copyBtn = this.root.querySelector<HTMLButtonElement>('#btn-copy-config')!;
    copyBtn.addEventListener('click', async () => {
      copyBtn.blur();
      if (!this.config) return;
      try {
        await navigator.clipboard.writeText(JSON.stringify(this.config, null, 2));
        this.copyToastEl.textContent = 'Copied physics config JSON to clipboard!';
      } catch {
        this.copyToastEl.textContent = 'Clipboard unavailable — check console.';
        console.log('HaxBall PhysicsConfig:', JSON.stringify(this.config, null, 2));
      }
      setTimeout(() => {
        this.copyToastEl.textContent = '';
      }, 2400);
    });
  }

  private resetMatch(resetPhysicsToPreset: boolean): void {
    if (!this.engine) return;
    const prevCustomConfig = !resetPhysicsToPreset ? this.config : null;
    this.seed += 1;
    this.engine.reset(this.seed, this.teamSize, this.preset);

    if (prevCustomConfig) {
      // Preserve user's tuned physics values across match reset, while keeping stadium dimensions
      const fresh = this.engine.getPhysicsConfig();
      const merged: PhysicsConfig = {
        ...fresh,
        playerAccel: prevCustomConfig.playerAccel,
        kickingAccel: prevCustomConfig.kickingAccel,
        playerDamping: prevCustomConfig.playerDamping,
        ballDamping: prevCustomConfig.ballDamping,
        kickStrength: prevCustomConfig.kickStrength,
        kickMargin: prevCustomConfig.kickMargin,
        playerBCoef: prevCustomConfig.playerBCoef,
        ballBCoef: prevCustomConfig.ballBCoef,
        playerRadius: prevCustomConfig.playerRadius,
        ballRadius: prevCustomConfig.ballRadius,
        staminaKickEnabled: prevCustomConfig.staminaKickEnabled ?? false,
        staminaEnabled: prevCustomConfig.staminaEnabled ?? false,
        variableKickEnabled: prevCustomConfig.variableKickEnabled ?? false,
        curveShotsEnabled: prevCustomConfig.curveShotsEnabled ?? false,
        playerStatsEnabled: prevCustomConfig.playerStatsEnabled ?? false,
      };
      this.engine.updatePhysicsConfig(merged);
      this.config = merged;
    } else {
      this.config = this.engine.getPhysicsConfig();
    }

    this.syncSlidersFromConfig();
    this.renderer?.clearTrail();
    this.paused = false;
    this.pauseBtn.textContent = 'Pause';
    this.accumulatorMs = 0;
    this.renderCurrentFrame();
  }

  private applySliderUpdate(key: keyof PhysicsConfig, value: number): void {
    if (!this.engine || !this.config) return;
    const next: PhysicsConfig = { ...this.config, [key]: value };
    this.engine.updatePhysicsConfig(next);
    this.config = next;
  }

  private syncSlidersFromConfig(): void {
    if (!this.config) return;
    for (const spec of TUNING_SLIDERS) {
      const pair = this.sliderInputs.get(spec.key);
      if (!pair) continue;
      const val = Number(this.config[spec.key]);
      pair.input.value = String(val);
      pair.valueEl.textContent = val.toFixed(spec.decimals);
    }
    const staminaCheckbox = this.root.querySelector<HTMLInputElement>('#toggle-stamina');
    if (staminaCheckbox) {
      staminaCheckbox.checked = Boolean(
        this.config.staminaEnabled ?? this.config.staminaKickEnabled,
      );
    }
    const varKickCheckbox = this.root.querySelector<HTMLInputElement>('#toggle-variable-kick');
    if (varKickCheckbox) {
      varKickCheckbox.checked = Boolean(
        this.config.variableKickEnabled ?? this.config.staminaKickEnabled,
      );
    }
    const curveCheckbox = this.root.querySelector<HTMLInputElement>('#toggle-curve-shots');
    if (curveCheckbox) {
      curveCheckbox.checked = Boolean(this.config.curveShotsEnabled);
    }
    const statsCheckbox = this.root.querySelector<HTMLInputElement>('#toggle-player-stats');
    if (statsCheckbox) {
      statsCheckbox.checked = Boolean(this.config.playerStatsEnabled);
    }
  }

  private loop(nowMs: number): void {
    const dt = Math.max(0, Math.min(nowMs - this.lastFrameMs, MAX_ACCUM_MS));
    this.lastFrameMs = nowMs;

    if (!this.paused && this.engine) {
      this.accumulatorMs += dt;
      const activePlayers = this.engine.activePlayers();
      while (this.accumulatorMs >= FIXED_TICK_MS) {
        const inputs = this.keyboard.buildInputBuffer(activePlayers);
        if (this.config?.curveShotsEnabled) {
          const curves = this.keyboard.buildCurveBuffer(activePlayers);
          this.engine.stepWithCurves(inputs, curves);
        } else {
          this.engine.step(inputs);
        }
        this.accumulatorMs -= FIXED_TICK_MS;
      }
    }

    this.renderCurrentFrame();
    this.rafId = requestAnimationFrame((t) => this.loop(t));
  }

  private renderCurrentFrame(): void {
    if (!this.engine || !this.renderer) return;
    const snap = this.engine.getSnapshot();
    this.updateScoreboard(snap);
    this.renderer.render(snap, {
      showDebug: this.showDebug,
      stateHashHex: this.showDebug ? this.engine.stateHashHex() : undefined,
    });
  }

  private updateScoreboard(snap: GameStateSnapshot): void {
    this.redScoreEl.textContent = String(snap.scores[0]);
    this.blueScoreEl.textContent = String(snap.scores[1]);
    this.clockEl.textContent = formatClock(snap.timeRemainingTicks);
    this.phaseEl.textContent = snap.phase.replace('_', ' ');
    this.phaseEl.dataset.phase = snap.phase;
  }
}
