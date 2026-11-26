import './styles.css';
import { PlaygroundView } from './playground/PlaygroundView';
import { ReplayView } from './replay/ReplayView';

type TabId = 'playground' | 'replay';

interface ActiveView {
  destroy(): void;
}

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
        <button class="nav-tab active" data-tab="playground" type="button">Playground</button>
        <button class="nav-tab" data-tab="replay" type="button">Replay Theater</button>
      </nav>
    </header>
    <main class="main-container" id="view-root"></main>
  `;

  const viewRoot = app.querySelector<HTMLElement>('#view-root')!;
  const tabButtons = Array.from(app.querySelectorAll<HTMLButtonElement>('.nav-tab'));
  let currentTab: TabId | null = null;
  let activeView: ActiveView | null = null;
  let tabToken = 0;

  const switchTab = async (tab: TabId): Promise<void> => {
    if (tab === currentTab) return;
    currentTab = tab;
    const token = ++tabToken;

    for (const btn of tabButtons) {
      btn.classList.toggle('active', btn.dataset.tab === tab);
      btn.blur();
    }

    if (activeView) {
      activeView.destroy();
      activeView = null;
    }

    const nextView = tab === 'playground' ? new PlaygroundView(viewRoot) : new ReplayView(viewRoot);
    activeView = nextView;
    await nextView.mount();
    if (token !== tabToken) {
      nextView.destroy();
    }
  };

  for (const btn of tabButtons) {
    btn.addEventListener('click', () => {
      const tab = btn.dataset.tab === 'replay' ? 'replay' : 'playground';
      void switchTab(tab);
    });
  }

  await switchTab('playground');
}

bootstrap().catch((err) => {
  console.error('Failed to bootstrap HaxBall app:', err);
  const app = document.querySelector<HTMLElement>('#app');
  if (app) {
    const pre = document.createElement('pre');
    pre.style.padding = '24px';
    pre.style.color = '#f87171';
    pre.textContent = `Failed to initialize Wasm engine:\n${String(err)}`;
    app.replaceChildren(pre);
  }
});
