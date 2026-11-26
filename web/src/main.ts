import './styles.css';
import { PlaygroundView } from './playground/PlaygroundView';

async function bootstrap(): Promise<void> {
  const app = document.querySelector<HTMLElement>('#app');
  if (!app) {
    throw new Error('Missing #app root element');
  }

  app.innerHTML = `
    <header class="topbar">
      <div class="brand">
        <span>HAXBALL ENGINE</span>
        <span class="brand-badge">RUST + WASM · 60Hz</span>
      </div>
      <nav class="nav-tabs" aria-label="Views">
        <button class="nav-tab active" type="button">Playground</button>
        <button class="nav-tab" type="button" disabled title="Coming in Phase 3">Tournament</button>
        <button class="nav-tab" type="button" disabled title="Coming in Phase 3">Replay Theater</button>
      </nav>
    </header>
    <main class="main-container" id="view-root"></main>
  `;

  const viewRoot = app.querySelector<HTMLElement>('#view-root')!;
  const playground = new PlaygroundView(viewRoot);
  await playground.mount();
}

bootstrap().catch((err) => {
  console.error('Failed to bootstrap HaxBall Playground:', err);
  const app = document.querySelector<HTMLElement>('#app');
  if (app) {
    const pre = document.createElement('pre');
    pre.style.padding = '24px';
    pre.style.color = '#f87171';
    pre.textContent = `Failed to initialize Wasm engine:\n${String(err)}`;
    app.replaceChildren(pre);
  }
});
