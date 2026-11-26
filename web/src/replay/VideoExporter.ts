/**
 * In-browser WebM video exporter using `HTMLCanvasElement.captureStream(60)` + `MediaRecorder`.
 */
export class CanvasVideoExporter {
  private recorder: MediaRecorder | null = null;
  private chunks: Blob[] = [];
  private stream: MediaStream | null = null;
  private stopping = false;
  private cancelled = false;
  private pendingStopResolve: (() => void) | null = null;

  get isRecording(): boolean {
    return this.recorder !== null && this.recorder.state === 'recording' && !this.stopping;
  }

  get isBusy(): boolean {
    return this.isRecording || this.stopping;
  }

  start(canvas: HTMLCanvasElement, fps = 60): void {
    if (this.isBusy) return;
    if (typeof MediaRecorder === 'undefined' || typeof canvas.captureStream !== 'function') {
      throw new Error('MediaRecorder / canvas.captureStream is not supported in this browser');
    }

    const mimeCandidates = [
      'video/webm;codecs=vp9',
      'video/webm;codecs=vp8',
      'video/webm',
    ];
    const mimeType = mimeCandidates.find((m) => MediaRecorder.isTypeSupported(m)) ?? '';

    this.chunks = [];
    this.cancelled = false;
    this.stopping = false;

    try {
      this.stream = canvas.captureStream(fps);
      this.recorder = mimeType
        ? new MediaRecorder(this.stream, { mimeType, videoBitsPerSecond: 4_000_000 })
        : new MediaRecorder(this.stream);

      this.recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) {
          this.chunks.push(ev.data);
        }
      };
      this.recorder.start(250);
    } catch (err) {
      this.cleanup();
      throw err;
    }
  }

  async stopAndDownload(filename: string): Promise<void> {
    if (!this.recorder || this.stopping) return;
    const rec = this.recorder;
    this.stopping = true;

    const blob = await new Promise<Blob | null>((resolve) => {
      const finish = (result: Blob | null) => {
        this.pendingStopResolve = null;
        resolve(result);
      };
      this.pendingStopResolve = () => finish(null);

      rec.onstop = () => {
        if (this.cancelled) {
          finish(null);
          return;
        }
        finish(new Blob(this.chunks, { type: rec.mimeType || 'video/webm' }));
      };

      if (rec.state !== 'inactive') {
        rec.stop();
      } else {
        finish(this.cancelled ? null : new Blob(this.chunks, { type: rec.mimeType || 'video/webm' }));
      }
    });

    const wasCancelled = this.cancelled;
    this.cleanup();

    if (wasCancelled || !blob) return;

    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  }

  cancel(): void {
    this.cancelled = true;
    if (this.recorder && this.recorder.state !== 'inactive') {
      this.recorder.onstop = null;
      this.recorder.stop();
    }
    if (this.pendingStopResolve) {
      this.pendingStopResolve();
    }
    this.cleanup();
  }

  private cleanup(): void {
    if (this.stream) {
      for (const track of this.stream.getTracks()) {
        track.stop();
      }
      this.stream = null;
    }
    this.recorder = null;
    this.chunks = [];
    this.stopping = false;
  }
}
