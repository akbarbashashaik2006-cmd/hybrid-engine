// ============================================================
//  App Router + XAI Panel v2 + Toast + Confetti
// ============================================================

// =========================================================
//  TOAST NOTIFICATION SYSTEM
// =========================================================
const Toast = {
  container: null,
  init() {
    this.container = document.getElementById('toast-container');
  },
  show(msg, type = 'info', duration = 3500) {
    if (!this.container) return;
    const t = document.createElement('div');
    t.className = `toast toast-${type}`;
    const icons = { info: 'ℹ️', success: '✅', warning: '⚠️', ai: '🧠' };
    t.innerHTML = `<span class="toast-icon">${icons[type] || 'ℹ️'}</span><span class="toast-msg">${msg}</span>`;
    this.container.appendChild(t);
    requestAnimationFrame(() => t.classList.add('toast-in'));
    setTimeout(() => {
      t.classList.remove('toast-in');
      t.classList.add('toast-out');
      setTimeout(() => t.remove(), 400);
    }, duration);
  }
};

// =========================================================
//  CONFETTI SYSTEM
// =========================================================
const Confetti = {
  canvas: null, ctx: null, pieces: [], active: false, raf: null,
  init() {
    this.canvas = document.getElementById('confetti-canvas');
    if (!this.canvas) return;
    this.ctx = this.canvas.getContext('2d');
    this.canvas.width = window.innerWidth;
    this.canvas.height = window.innerHeight;
    window.addEventListener('resize', () => {
      if (this.canvas) { this.canvas.width = window.innerWidth; this.canvas.height = window.innerHeight; }
    });
  },
  burst() {
    if (!this.canvas) return;
    this.canvas.style.display = 'block';
    this.pieces = Array.from({ length: 120 }, () => ({
      x: Math.random() * this.canvas.width,
      y: -20,
      r: Math.random() * 8 + 4,
      color: ['#00f5d4','#7c6af5','#f5a623','#ff4d6d','#fff'][Math.floor(Math.random() * 5)],
      dx: (Math.random() - 0.5) * 6,
      dy: Math.random() * 4 + 2,
      rot: Math.random() * 360,
      drot: (Math.random() - 0.5) * 8,
      shape: Math.random() > 0.5 ? 'rect' : 'circle',
      life: 1
    }));
    this.active = true;
    this._draw();
    setTimeout(() => { this.active = false; }, 3000);
  },
  _draw() {
    if (!this.ctx) return;
    this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    this.pieces.forEach(p => {
      this.ctx.save();
      this.ctx.globalAlpha = p.life;
      this.ctx.fillStyle = p.color;
      this.ctx.translate(p.x, p.y);
      this.ctx.rotate(p.rot * Math.PI / 180);
      if (p.shape === 'rect') { this.ctx.fillRect(-p.r/2, -p.r/2, p.r, p.r * 0.6); }
      else { this.ctx.beginPath(); this.ctx.arc(0, 0, p.r/2, 0, Math.PI*2); this.ctx.fill(); }
      this.ctx.restore();
      p.x += p.dx; p.y += p.dy; p.rot += p.drot;
      p.life -= 0.008;
    });
    this.pieces = this.pieces.filter(p => p.life > 0);
    if (this.active || this.pieces.length > 0) {
      this.raf = requestAnimationFrame(() => this._draw());
    } else {
      this.canvas.style.display = 'none';
    }
  }
};

window.Confetti = Confetti;
window.Toast = Toast;

// =========================================================
//  XAI PANEL v2
// =========================================================
const COMPLEXITY_DATA = {
  'A*': {
    time: 'O(b^d)', space: 'O(b^d)',
    desc: 'b = branching factor, d = depth of solution. Heuristic guides search — much faster than BFS in practice.'
  },
  'Minimax': {
    time: 'O(b^m)', space: 'O(bm)',
    desc: 'b = moves per state, m = max depth. Alpha-beta pruning reduces to O(b^(m/2)) in best case.'
  },
  'CSP': {
    time: 'O(d^n)', space: 'O(n)',
    desc: 'n = variables, d = domain size. MRV heuristic reduces effective branching factor significantly.'
  }
};

const WHATIF_DATA = {
  'A*': {
    minimax: 'Minimax would fail — it requires two adversarial players taking turns. A maze has no opponent.',
    csp: 'CSP could model the maze as constraints but has no concept of cost or optimality. It would find A valid path, not the SHORTEST path.'
  },
  'Minimax': {
    astar: 'A* would fail — it needs a fixed goal cell on a spatial grid. In Tic-Tac-Toe there is no coordinate space to navigate.',
    csp: 'CSP could find a valid game state but cannot reason about opponent strategy or future moves — the AI would be easily beaten.'
  },
  'CSP': {
    astar: 'A* would fail — it needs a single start and goal, but Sudoku has 81 variables. There is no meaningful heuristic distance.',
    minimax: 'Minimax would struggle — Sudoku has no opponent. The branching factor (9^81) makes it computationally explosive without constraint pruning.'
  }
};

const XAI = {
  currentAlgo: null,
  speaking: false,
  speechUtterance: null,

  update({ algorithm, reason, whyNotAStar, whyNotMinimax, whyNotCSP, nodes, time, pathLength, confidence }) {
    const panel = document.getElementById('xai-panel');
    if (!panel) return;
    panel.classList.add('xai-active');
    this.currentAlgo = algorithm;

    const set = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val ?? '—'; };
    const setHTML = (id, val) => { const el = document.getElementById(id); if (el) el.innerHTML = val ?? '—'; };

    // ---- Algorithm name & badge ----
    set('xai-algo', algorithm);
    const badge = document.getElementById('xai-algo');
    if (badge) {
      badge.className = 'xai-algo-name';
      if (algorithm.startsWith('A*')) badge.classList.add('xai-algo-astar');
      else if (algorithm.startsWith('Minimax')) badge.classList.add('xai-algo-minimax');
      else badge.classList.add('xai-algo-csp');
    }

    // ---- Reason ----
    set('xai-reason', reason);

    // ---- Why-not labels & text ----
    const l1 = document.getElementById('xai-not1-label');
    const l2 = document.getElementById('xai-not2-label');
    let not1Text = '', not2Text = '';
    if (algorithm.startsWith('A*')) {
      if (l1) l1.textContent = '❌ Why not Minimax';
      if (l2) l2.textContent = '❌ Why not CSP';
      not1Text = whyNotMinimax || ''; not2Text = whyNotCSP || '';
    } else if (algorithm.startsWith('Minimax')) {
      if (l1) l1.textContent = '❌ Why not A*';
      if (l2) l2.textContent = '❌ Why not CSP';
      not1Text = whyNotAStar || whyNotMinimax || ''; not2Text = whyNotCSP || '';
    } else {
      if (l1) l1.textContent = '❌ Why not A*';
      if (l2) l2.textContent = '❌ Why not Minimax';
      not1Text = whyNotAStar || ''; not2Text = whyNotMinimax || '';
    }
    set('xai-not1', not1Text);
    set('xai-not2', not2Text);

    // ---- Confidence Meter ----
    const pct = confidence || 100;
    const bar = document.getElementById('xai-confidence-bar');
    const val = document.getElementById('xai-confidence-val');
    if (bar) { bar.style.width = pct + '%'; bar.dataset.pct = pct; }
    if (val) val.textContent = pct + '%';

    // ---- Performance ----
    set('xai-nodes', nodes ?? '—');
    // Handle both numeric and string time values
    if (time !== null && time !== undefined) {
      set('xai-time', typeof time === 'number' ? time + ' ms' : time + ' ms');
    } else {
      set('xai-time', '—');
    }
    // Show path/result appropriately
    if (pathLength !== null && pathLength !== undefined) {
      set('xai-path', pathLength + ' cells');
    } else {
      set('xai-path', '—');
    }

    // ---- Complexity Table ----
    let algoKey = 'A*';
    if (algorithm.startsWith('Minimax')) algoKey = 'Minimax';
    else if (algorithm.startsWith('CSP')) algoKey = 'CSP';
    const cdata = COMPLEXITY_DATA[algoKey];
    if (cdata) {
      set('xai-complexity-time', cdata.time);
      set('xai-complexity-space', cdata.space);
      set('xai-complexity-desc', cdata.desc);
    }

    // ---- What-If Section ----
    const wdata = WHATIF_DATA[algoKey];
    if (wdata) {
      const wi1 = document.getElementById('xai-whatif1');
      const wi2 = document.getElementById('xai-whatif2');
      const wipairs = Object.entries(wdata);
      if (wi1 && wipairs[0]) {
        wi1.innerHTML = `<strong>${wipairs[0][0].toUpperCase()}</strong>: ${wipairs[0][1]}`;
      }
      if (wi2 && wipairs[1]) {
        wi2.innerHTML = `<strong>${wipairs[1][0].toUpperCase()}</strong>: ${wipairs[1][1]}`;
      }
    }

    // ---- Animate ----
    panel.style.animation = 'none';
    requestAnimationFrame(() => { panel.style.animation = ''; panel.classList.add('xai-pulse'); });
    setTimeout(() => panel.classList.remove('xai-pulse'), 700);

    // ---- Stop any speech ----
    if (window.speechSynthesis) window.speechSynthesis.cancel();
    this.speaking = false;
    const voiceBtn = document.getElementById('xai-voice-btn');
    if (voiceBtn) voiceBtn.textContent = '🔊 Explain';
  },

  speak() {
    if (!window.speechSynthesis) {
      Toast.show('Voice not supported in this browser.', 'warning');
      return;
    }
    if (this.speaking) {
      window.speechSynthesis.cancel();
      this.speaking = false;
      const btn = document.getElementById('xai-voice-btn');
      if (btn) btn.textContent = '🔊 Explain';
      return;
    }

    const algo = document.getElementById('xai-algo')?.textContent || '';
    const reason = document.getElementById('xai-reason')?.textContent || '';
    const not1Label = document.getElementById('xai-not1-label')?.textContent?.replace('❌ ', '') || '';
    const not1 = document.getElementById('xai-not1')?.textContent || '';
    const nodes = document.getElementById('xai-nodes')?.textContent || '';
    const time = document.getElementById('xai-time')?.textContent || '';

    const text = `Algorithm chosen: ${algo}. Reason: ${reason}. ${not1Label}: ${not1}. Performance: ${nodes} nodes explored in ${time}.`;

    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = 0.95; utterance.pitch = 1; utterance.lang = 'en-US';
    utterance.onend = () => {
      this.speaking = false;
      const btn = document.getElementById('xai-voice-btn');
      if (btn) btn.textContent = '🔊 Explain';
    };
    this.speaking = true;
    const btn = document.getElementById('xai-voice-btn');
    if (btn) btn.textContent = '🛑 Stop';
    window.speechSynthesis.speak(utterance);
  }
};

window.XAI = XAI;

// =========================================================
//  ROUTER
// =========================================================
const pages = {
  maze:   () => { window.MazePage.render(document.getElementById('page-content')); },
  game:   () => { window.GamePage.render(document.getElementById('page-content')); },
  sudoku: () => { window.SudokuPage.render(document.getElementById('page-content')); },
  race:   () => { window.RacePage.render(document.getElementById('page-content')); }
};

function navigate(page) {
  document.querySelectorAll('.nav-tab').forEach(t => t.classList.toggle('active', t.dataset.page === page));
  const panel = document.getElementById('xai-panel');
  if (panel) panel.classList.remove('xai-active');
  if (window.speechSynthesis) window.speechSynthesis.cancel();
  XAI.speaking = false;

  // Transition animation
  const content = document.getElementById('page-content');
  if (content) {
    content.style.opacity = '0'; content.style.transform = 'translateY(12px)';
    setTimeout(() => {
      if (pages[page]) pages[page]();
      content.style.transition = 'opacity 0.3s ease, transform 0.3s ease';
      content.style.opacity = '1'; content.style.transform = 'translateY(0)';
    }, 150);
  }

  const labels = { maze: 'Maze Solver (A*)', game: 'Tic-Tac-Toe (Minimax)', sudoku: 'Sudoku (CSP)', race: '🥊 BFS vs A* Race' };
  Toast.show(`Loaded: ${labels[page]}`, 'ai', 2000);
}

// =========================================================
//  INIT
// =========================================================
document.addEventListener('DOMContentLoaded', () => {
  Toast.init();
  Confetti.init();

  // Nav tabs
  document.querySelectorAll('.nav-tab').forEach(tab => {
    tab.addEventListener('click', () => navigate(tab.dataset.page));
  });

  // Landing cards → app screen
  document.querySelectorAll('.landing-card').forEach(card => {
    card.addEventListener('click', () => {
      const page = card.dataset.page;
      const hs = document.getElementById('home-screen');
      const as = document.getElementById('app-screen');
      hs.classList.add('screen-exit');
      setTimeout(() => {
        hs.style.display = 'none'; hs.classList.remove('screen-exit');
        as.style.display = 'flex';
        navigate(page);
      }, 300);
    });
    // keyboard enter
    card.addEventListener('keydown', e => { if (e.key === 'Enter') card.click(); });
  });

  // Back to home
  document.getElementById('btn-home')?.addEventListener('click', () => {
    if (window.speechSynthesis) window.speechSynthesis.cancel();
    const as = document.getElementById('app-screen');
    const hs = document.getElementById('home-screen');
    as.style.display = 'none';
    hs.style.display = 'flex';
    hs.classList.add('screen-enter');
    setTimeout(() => hs.classList.remove('screen-enter'), 500);
  });

  // XAI voice button
  document.getElementById('xai-voice-btn')?.addEventListener('click', () => XAI.speak());

  // Keyboard shortcuts — work from BOTH home and app screen
  document.addEventListener('keydown', e => {
    // Ignore if typing in an input
    if (['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName)) return;

    const appScreen = document.getElementById('app-screen');
    const homeScreen = document.getElementById('home-screen');
    const isOnAppScreen = window.getComputedStyle(appScreen).display !== 'none';

    let targetPage = null;
    if (e.key === 'm' || e.key === 'M') targetPage = 'maze';
    if (e.key === 'g' || e.key === 'G') targetPage = 'game';
    if (e.key === 's' || e.key === 'S') targetPage = 'sudoku';

    if (!targetPage) return;

    if (isOnAppScreen) {
      // Already in app — just switch page
      navigate(targetPage);
    } else {
      // On home screen — transition to app first
      homeScreen.style.display = 'none';
      appScreen.style.display = 'flex';
      navigate(targetPage);
      Toast.show(`⌨️ Shortcut: opened ${targetPage.charAt(0).toUpperCase() + targetPage.slice(1)}`, 'ai', 2000);
    }
  });

  // Init particles
  initParticles();

  // Show keyboard shortcut toast after 1.5s on home
  setTimeout(() => Toast.show('Tip: Press M · G · S for shortcuts inside the app', 'info', 4000), 1500);
});

// =========================================================
//  PARTICLE CANVAS BACKGROUND
// =========================================================
function initParticles() {
  const canvas = document.getElementById('bg-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  let W = canvas.width = window.innerWidth;
  let H = canvas.height = window.innerHeight;
  window.addEventListener('resize', () => { W = canvas.width = window.innerWidth; H = canvas.height = window.innerHeight; });

  const particles = Array.from({ length: 80 }, () => ({
    x: Math.random() * W, y: Math.random() * H,
    r: Math.random() * 2 + 0.5,
    dx: (Math.random() - 0.5) * 0.4,
    dy: (Math.random() - 0.5) * 0.4,
    alpha: Math.random() * 0.5 + 0.1,
    hue: Math.random() > 0.5 ? 258 : 168  // purple or teal
  }));

  // Mouse repelsor
  let mx = -999, my = -999;
  window.addEventListener('mousemove', e => { mx = e.clientX; my = e.clientY; });

  function draw() {
    ctx.clearRect(0, 0, W, H);
    particles.forEach(p => {
      // Gentle mouse repel
      const ddx = p.x - mx, ddy = p.y - my;
      const dist = Math.sqrt(ddx*ddx + ddy*ddy);
      if (dist < 100) {
        p.dx += (ddx / dist) * 0.08;
        p.dy += (ddy / dist) * 0.08;
      }
      // Dampen
      p.dx *= 0.99; p.dy *= 0.99;

      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
      ctx.fillStyle = `hsla(${p.hue}, 90%, 65%, ${p.alpha})`;
      ctx.fill();
      p.x += p.dx; p.y += p.dy;
      if (p.x < 0 || p.x > W) p.dx *= -1;
      if (p.y < 0 || p.y > H) p.dy *= -1;
    });

    // Connection lines
    for (let i = 0; i < particles.length; i++) {
      for (let j = i + 1; j < particles.length; j++) {
        const dx = particles[i].x - particles[j].x;
        const dy = particles[i].y - particles[j].y;
        const dist = Math.sqrt(dx*dx + dy*dy);
        if (dist < 130) {
          ctx.beginPath();
          ctx.moveTo(particles[i].x, particles[i].y);
          ctx.lineTo(particles[j].x, particles[j].y);
          ctx.strokeStyle = `rgba(0, 245, 212, ${0.08 * (1 - dist / 130)})`;
          ctx.lineWidth = 0.5;
          ctx.stroke();
        }
      }
    }
    requestAnimationFrame(draw);
  }
  draw();
}
