import { CanvasRenderer } from '../render/CanvasRenderer';
import { ReplayPlayer } from './ReplayPlayer';
import type { ReplayFile } from './types';
import { CanvasVideoExporter } from './VideoExporter';

const FIXED_TICK_MS = 1000 / 60;
const MAX_ACCUM_MS = 120;
const SPEEDS = [0.25, 0.5, 1, 2, 4];

interface SampleEntry {
  label: string;
  url: string;
}

function formatTicksAsClock(ticks: number): string {
  const totalSeconds = Math.floor(ticks / 60);
  const mins = Math.floor(totalSeconds / 60);
  const secs = totalSeconds % 60;
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

export class ReplayView {
  private readonly root: HTMLElement;
  private readonly exporter = new CanvasVideoExporter();
  private renderer: CanvasRenderer | null = null;
  private canvasEl: HTMLCanvasElement | null = null;
  private player: ReplayPlayer | null = null;

  private rafId: number | null = null;
  private lastFrameMs = 0;
  private accumulatorMs = 0;
  private playing = false;
  private speed = 1;
  private showDebug = false;
  private isExportingFull = false;
  private destroyed = false;
  private loadToken = 0;

  // DOM refs
  private redNameEl!: HTMLElement;
  private blueNameEl!: HTMLElement;
  private redScoreEl!: HTMLElement;
  private blueScoreEl!: HTMLElement;
  private clockEl!: HTMLElement;
  private phaseEl!: HTMLElement;
  private verifyBadgeEl!: HTMLElement;
  private playBtn!: HTMLButtonElement;
  private exportBtn!: HTMLButtonElement;
  private scrubberEl!: HTMLInputElement;
  private tickReadoutEl!: HTMLElement;
  private goalMarkersEl!: HTMLElement;
  private statusEl!: HTMLElement;
  private sampleSelectEl!: HTMLSelectElement;

  private readonly onKeyDownBound: (e: KeyboardEvent) => void;

  constructor(root: HTMLElement) {
    this.root = root;
    this.onKeyDownBound = (e) => this.handleKeyDown(e);
  }

  async mount(): Promise<void> {
    this.renderShell();
    const canvas = this.root.querySelector<HTMLCanvasElement>('#replay-canvas');
    if (!canvas) {
      throw new Error('Missing #replay-canvas element');
    }
    this.canvasEl = canvas;
    this.renderer = new CanvasRenderer(canvas);
    window.addEventListener('keydown', this.onKeyDownBound);

    this.lastFrameMs = performance.now();
    this.rafId = requestAnimationFrame((now) => this.loop(now));

    await this.loadSampleManifest();
  }

  destroy(): void {
    this.destroyed = true;
    this.loadToken += 1;
    if (this.rafId !== null) {
      cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
    window.removeEventListener('keydown', this.onKeyDownBound);
    this.exporter.cancel();
    if (this.player) {
      this.player.free();
      this.player = null;
    }
  }

  private renderShell(): void {
    this.root.innerHTML = `
      <div class="replay-layout">
        <div class="replay-toolbar">
          <div class="replay-loader-group">
            <label class="btn btn-primary file-btn">
              Load .replay.json
              <input type="file" id="replay-file-input" accept=".json,.replay.json" hidden />
            </label>
            <select id="sample-replay-select" class="sample-select" aria-label="Sample replays">
              <option value="">Sample replays...</option>
            </select>
          </div>
          <div class="replay-meta-right">
            <span class="verify-badge" id="verify-badge">No replay loaded</span>
            <label class="toggle-row">
              <input type="checkbox" id="replay-toggle-debug" />
              <span>Debug HUD</span>
            </label>
          </div>
        </div>

        <div class="scoreboard-bar">
          <div class="score-pill red">
            <span class="team-dot red"></span>
            <span class="team-label" id="replay-red-name">RED</span>
            <span class="score-val" id="replay-score-red">0</span>
          </div>
          <div class="match-meta">
            <span class="match-clock" id="replay-clock">00:00</span>
            <span class="phase-badge" id="replay-phase">IDLE</span>
          </div>
          <div class="score-pill blue">
            <span class="score-val" id="replay-score-blue">0</span>
            <span class="team-label" id="replay-blue-name">BLUE</span>
            <span class="team-dot blue"></span>
          </div>
        </div>

        <div class="canvas-stage replay-stage" id="replay-dropzone">
          <canvas id="replay-canvas"></canvas>
          <div class="replay-empty-hint" id="replay-status">
            Drop a <code>.replay.json</code> file here, click <strong>Load .replay.json</strong>, or pick a sample replay above.
          </div>
        </div>

        <div class="timeline-card">
          <div class="timeline-track-wrap">
            <div class="goal-markers-layer" id="goal-markers"></div>
            <input
              type="range"
              id="replay-scrubber"
              min="0"
              max="0"
              value="0"
              disabled
              aria-label="Replay timeline"
            />
          </div>

          <div class="transport-bar">
            <div class="transport-left">
              <button class="btn" id="btn-restart" type="button" disabled>Restart</button>
              <button class="btn" id="btn-step-back" type="button" disabled>-1</button>
              <button class="btn btn-primary" id="btn-play" type="button" disabled>Play</button>
              <button class="btn" id="btn-step-fwd" type="button" disabled>+1</button>
              <span class="tick-readout" id="tick-readout">0 / 0 (00:00 / 00:00)</span>
            </div>
            <div class="transport-right">
              <div class="speed-group" id="speed-group"></div>
              <button class="btn" id="btn-export-webm" type="button" disabled>Export WebM</button>
            </div>
          </div>
        </div>
      </div>
    `;

    this.redNameEl = this.root.querySelector('#replay-red-name')!;
    this.blueNameEl = this.root.querySelector('#replay-blue-name')!;
    this.redScoreEl = this.root.querySelector('#replay-score-red')!;
    this.blueScoreEl = this.root.querySelector('#replay-score-blue')!;
    this.clockEl = this.root.querySelector('#replay-clock')!;
    this.phaseEl = this.root.querySelector('#replay-phase')!;
    this.verifyBadgeEl = this.root.querySelector('#verify-badge')!;
    this.playBtn = this.root.querySelector('#btn-play')!;
    this.exportBtn = this.root.querySelector('#btn-export-webm')!;
    this.scrubberEl = this.root.querySelector('#replay-scrubber')!;
    this.tickReadoutEl = this.root.querySelector('#tick-readout')!;
    this.goalMarkersEl = this.root.querySelector('#goal-markers')!;
    this.statusEl = this.root.querySelector('#replay-status')!;
    this.sampleSelectEl = this.root.querySelector('#sample-replay-select')!;

    // Speed buttons
    const speedGroup = this.root.querySelector('#speed-group')!;
    for (const s of SPEEDS) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = `btn speed-btn${s === this.speed ? ' active' : ''}`;
      btn.textContent = `${s}×`;
      btn.dataset.speed = String(s);
      btn.addEventListener('click', () => {
        this.speed = s;
        speedGroup.querySelectorAll('.speed-btn').forEach((el) => {
          el.classList.toggle('active', el === btn);
        });
        btn.blur();
      });
      speedGroup.appendChild(btn);
    }

    // File input
    const fileInput = this.root.querySelector<HTMLInputElement>('#replay-file-input')!;
    fileInput.addEventListener('change', async () => {
      const file = fileInput.files?.[0];
      if (!file) return;
      try {
        const text = await file.text();
        await this.loadReplayJson(text);
      } catch (err) {
        this.showError(err);
      }
      fileInput.value = '';
    });

    // Drag & drop
    const dropzone = this.root.querySelector<HTMLElement>('#replay-dropzone')!;
    dropzone.addEventListener('dragover', (e) => {
      e.preventDefault();
      dropzone.classList.add('drag-over');
    });
    dropzone.addEventListener('dragleave', () => {
      dropzone.classList.remove('drag-over');
    });
    dropzone.addEventListener('drop', async (e) => {
      e.preventDefault();
      dropzone.classList.remove('drag-over');
      const file = e.dataTransfer?.files?.[0];
      if (!file) return;
      try {
        const text = await file.text();
        await this.loadReplayJson(text);
      } catch (err) {
        this.showError(err);
      }
    });

    // Sample selector
    this.sampleSelectEl.addEventListener('change', async () => {
      const url = this.sampleSelectEl.value;
      this.sampleSelectEl.blur();
      if (!url) return;
      try {
        const resp = await fetch(this.resolvePublicUrl(url));
        if (!resp.ok) throw new Error(`HTTP ${resp.status} loading ${url}`);
        const text = await resp.text();
        await this.loadReplayJson(text);
      } catch (err) {
        this.showError(err);
      }
    });

    // Debug toggle
    const debugCb = this.root.querySelector<HTMLInputElement>('#replay-toggle-debug')!;
    debugCb.addEventListener('change', () => {
      this.showDebug = debugCb.checked;
      debugCb.blur();
      this.renderCurrentFrame();
    });

    // Transport controls
    this.playBtn.addEventListener('click', () => {
      this.togglePlay();
      this.playBtn.blur();
    });

    const restartBtn = this.root.querySelector<HTMLButtonElement>('#btn-restart')!;
    restartBtn.addEventListener('click', () => {
      if (!this.player) return;
      this.player.seekToTick(0);
      this.renderer?.clearTrail();
      this.renderCurrentFrame();
      restartBtn.blur();
    });

    const stepBackBtn = this.root.querySelector<HTMLButtonElement>('#btn-step-back')!;
    stepBackBtn.addEventListener('click', () => {
      if (!this.player) return;
      this.setPlaying(false);
      this.player.seekToTick(Math.max(0, this.player.tick - 1));
      this.renderCurrentFrame();
      stepBackBtn.blur();
    });

    const stepFwdBtn = this.root.querySelector<HTMLButtonElement>('#btn-step-fwd')!;
    stepFwdBtn.addEventListener('click', () => {
      if (!this.player) return;
      this.setPlaying(false);
      this.player.stepForward(1);
      this.renderCurrentFrame();
      stepFwdBtn.blur();
    });

    this.scrubberEl.addEventListener('input', () => {
      if (!this.player) return;
      const target = Number(this.scrubberEl.value);
      this.player.seekToTick(target);
      this.renderer?.clearTrail();
      this.renderCurrentFrame();
    });
    this.scrubberEl.addEventListener('change', () => this.scrubberEl.blur());

    this.exportBtn.addEventListener('click', async () => {
      this.exportBtn.blur();
      if (!this.player || !this.canvasEl) return;

      if (this.exporter.isRecording) {
        this.isExportingFull = false;
        this.setPlaying(false);
        this.exportBtn.disabled = true;
        this.exportBtn.textContent = 'Saving...';
        try {
          await this.exporter.stopAndDownload(this.buildExportFilename());
        } catch (err) {
          if (!this.destroyed) this.showError(err);
        } finally {
          if (!this.destroyed) {
            this.exportBtn.disabled = false;
            this.exportBtn.textContent = 'Export WebM';
          }
        }
        return;
      }

      if (this.exporter.isBusy) return;

      try {
        this.player.seekToTick(0);
        this.renderer?.clearTrail();
        this.speed = 1;
        this.root.querySelectorAll<HTMLElement>('.speed-btn').forEach((el) => {
          el.classList.toggle('active', el.dataset.speed === '1');
        });
        this.renderCurrentFrame();
        this.exporter.start(this.canvasEl, 60);
        this.isExportingFull = true;
        this.exportBtn.textContent = 'Stop & Save WebM';
        this.setPlaying(true);
      } catch (err) {
        this.showError(err);
      }
    });
  }

  private resolvePublicUrl(path: string): string {
    if (/^https?:\/\//i.test(path)) return path;
    const base = import.meta.env.BASE_URL.endsWith('/')
      ? import.meta.env.BASE_URL
      : `${import.meta.env.BASE_URL}/`;
    return `${base}${path.replace(/^\/+/, '')}`;
  }

  private async loadSampleManifest(): Promise<void> {
    try {
      const resp = await fetch(this.resolvePublicUrl('replays/manifest.json'));
      if (!resp.ok || this.destroyed) return;
      const entries = (await resp.json()) as SampleEntry[];
      if (this.destroyed) return;
      for (const entry of entries) {
        const opt = document.createElement('option');
        opt.value = entry.url;
        opt.textContent = entry.label;
        this.sampleSelectEl.appendChild(opt);
      }
    } catch {
      // Optional manifest; ignore if not present
    }
  }

  private async loadReplayJson(text: string): Promise<void> {
    const token = ++this.loadToken;
    const parsed = JSON.parse(text) as ReplayFile;
    const nextPlayer = await ReplayPlayer.create(parsed);

    if (this.destroyed || token !== this.loadToken) {
      nextPlayer.free();
      return;
    }

    if (this.exporter.isBusy) {
      this.exporter.cancel();
      this.isExportingFull = false;
      this.exportBtn.disabled = false;
      this.exportBtn.textContent = 'Export WebM';
    }
    if (this.player) {
      this.player.free();
    }

    this.player = nextPlayer;
    this.renderer?.clearTrail();

    const m = parsed.metadata;
    this.redNameEl.textContent = m.redTeam.toUpperCase();
    this.blueNameEl.textContent = m.blueTeam.toUpperCase();
    this.scrubberEl.max = String(m.totalTicks);
    this.scrubberEl.value = '0';
    this.scrubberEl.disabled = false;

    this.root
      .querySelectorAll<HTMLButtonElement>(
        '#btn-restart, #btn-step-back, #btn-play, #btn-step-fwd, #btn-export-webm',
      )
      .forEach((b) => {
        b.disabled = false;
      });

    this.statusEl.style.display = 'none';
    this.renderGoalMarkers(parsed);

    // Cross-verify Rust CLI hash vs Browser Wasm hash
    const check = nextPlayer.verifyFinalHash();
    if (check.matches) {
      this.verifyBadgeEl.textContent = `✓ Rust↔Wasm Verified (${check.actualHash.slice(0, 8)})`;
      this.verifyBadgeEl.dataset.status = 'ok';
    } else {
      this.verifyBadgeEl.textContent = `⚠ Hash Mismatch (${check.actualHash.slice(0, 8)} ≠ ${check.expectedHash.slice(0, 8)})`;
      this.verifyBadgeEl.dataset.status = 'err';
    }

    this.setPlaying(true);
    this.renderCurrentFrame();
  }

  private renderGoalMarkers(replay: ReplayFile): void {
    this.goalMarkersEl.replaceChildren();
    const total = Math.max(1, replay.metadata.totalTicks);

    for (const ev of replay.metadata.goalEvents) {
      const pct = Math.max(0, Math.min(100, (ev.tick / total) * 100));
      const pin = document.createElement('button');
      pin.type = 'button';
      pin.className = `goal-marker ${ev.team === 0 ? 'red' : 'blue'}`;
      pin.style.left = `${pct}%`;
      pin.title = `Goal (${ev.team === 0 ? replay.metadata.redTeam : replay.metadata.blueTeam}) at ${formatTicksAsClock(ev.tick)} — click to jump`;
      pin.addEventListener('click', () => {
        if (!this.player) return;
        const jumpTick = Math.max(0, ev.tick - 120);
        this.player.seekToTick(jumpTick);
        this.renderer?.clearTrail();
        this.setPlaying(true);
        this.renderCurrentFrame();
        pin.blur();
      });
      this.goalMarkersEl.appendChild(pin);
    }
  }

  private togglePlay(): void {
    if (!this.player) return;
    if (!this.playing && this.player.tick >= this.player.totalTicks) {
      this.player.seekToTick(0);
      this.renderer?.clearTrail();
    }
    this.setPlaying(!this.playing);
  }

  private setPlaying(next: boolean): void {
    this.playing = next;
    this.playBtn.textContent = next ? 'Pause' : 'Play';
    this.accumulatorMs = 0;
  }

  private handleKeyDown(e: KeyboardEvent): void {
    const tag = (e.target as HTMLElement | null)?.tagName;
    if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return;
    if (e.code === 'Space' && this.player) {
      e.preventDefault();
      this.togglePlay();
    }
  }

  private buildExportFilename(): string {
    if (!this.player) return 'haxball-replay.webm';
    const m = this.player.replay.metadata;
    const slug = `${m.redTeam}_vs_${m.blueTeam}_seed${m.seed}`
      .toLowerCase()
      .replace(/[^a-z0-9_-]+/g, '-');
    return `${slug}.webm`;
  }

  private showError(err: unknown): void {
    this.verifyBadgeEl.textContent = `Error: ${String(err)}`;
    this.verifyBadgeEl.dataset.status = 'err';
  }

  private loop(nowMs: number): void {
    const dt = Math.max(0, Math.min(nowMs - this.lastFrameMs, MAX_ACCUM_MS));
    this.lastFrameMs = nowMs;

    if (this.playing && this.player) {
      this.accumulatorMs += dt * this.speed;
      while (this.accumulatorMs >= FIXED_TICK_MS) {
        const advanced = this.player.stepForward(1);
        this.accumulatorMs -= FIXED_TICK_MS;
        if (!advanced) {
          this.setPlaying(false);
          if (this.isExportingFull && this.exporter.isRecording) {
            this.isExportingFull = false;
            this.exportBtn.disabled = true;
            this.exportBtn.textContent = 'Saving...';
            const fname = this.buildExportFilename();
            void this.exporter
              .stopAndDownload(fname)
              .catch((err) => {
                if (!this.destroyed) this.showError(err);
              })
              .finally(() => {
                if (!this.destroyed) {
                  this.exportBtn.disabled = false;
                  this.exportBtn.textContent = 'Export WebM';
                }
              });
          }
          break;
        }
      }
      this.renderCurrentFrame();
    }

    this.rafId = requestAnimationFrame((t) => this.loop(t));
  }

  private renderCurrentFrame(): void {
    if (!this.player || !this.renderer) return;
    const snap = this.player.getSnapshot();
    this.redScoreEl.textContent = String(snap.scores[0]);
    this.blueScoreEl.textContent = String(snap.scores[1]);
    this.clockEl.textContent = formatTicksAsClock(snap.tick);
    this.phaseEl.textContent = snap.phase.replace('_', ' ');

    this.scrubberEl.value = String(this.player.tick);
    this.tickReadoutEl.textContent = `${this.player.tick} / ${this.player.totalTicks} (${formatTicksAsClock(this.player.tick)} / ${formatTicksAsClock(this.player.totalTicks)})`;

    this.renderer.render(snap, {
      showDebug: this.showDebug,
      stateHashHex: this.showDebug ? this.player.stateHashHex() : undefined,
    });
  }
}
