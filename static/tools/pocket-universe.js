// Pocket Universe: an optional, purely cosmetic scene shown while a report is prepared.
// Adapted from the SRIT V15.1 reader prototype. No storage, network or report data.
// Interface: mount(root, { reducedMotion, maxPixels, seed }) -> { pause, resume, destroy }.
// A runtime failure cleans up and dispatches a 'pocket-universe-error' event on root.
// Escaping or invalid orbiting lights are removed.
(() => {
  const TAU = 2 * Math.PI;
  const STEP = 0.04;
  const G = 430;
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const SCENES = ['Cosmic Garden', 'Bioluminescence', 'Floating Islands', 'Particle Landscape'];
  const COLORS = [['#081427', '#1b536b', '#89f8de', '#ffda91'], ['#03172b', '#064858', '#42ebff', '#acd4ff'],
    ['#221e3c', '#9c5057', '#ffda95', '#ffad8f'], ['#120d33', '#43206b', '#e9bfff', '#f495dc']];
  const PALETTES = [[[9, 46, 93], [12, 146, 157], [85, 175, 138], [208, 212, 149]],
    [[3, 29, 73], [6, 173, 178], [110, 240, 226], [187, 247, 255]],
    [[53, 46, 99], [219, 97, 111], [251, 160, 96], [255, 226, 178]],
    [[36, 19, 76], [123, 76, 198], [218, 88, 169], [255, 221, 249]]];
  const RIM = [97, 182, 227], AMBIENT = [2, 9, 22];
  const STARS = [[.2, .38], [.35, .24], [.47, .52], [.53, .16], [.66, .31], [.77, .58], [.57, .79], [.29, .72], [.82, .21]];
  const PATTERNS = [[1, 6, 3, 8], [0, 2, 4, 5], [7, 0, 1, 3]];

  function rng(seed) {
    seed = (seed >>> 0) || 1524;
    return () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 4294967296; };
  }

  // Semi-implicit Euler with softened gravity and capped acceleration and speed.
  function advance(b, well) {
    const x = well[0] - b.x, y = well[1] - b.y, inv = G / (x * x + y * y + 49) ** 1.5;
    b.vx = clamp(b.vx + clamp(x * inv, -1, 1), -9, 9);
    b.vy = clamp(b.vy + clamp(y * inv, -1, 1), -9, 9);
    b.x += b.vx; b.y += b.vy;
    return Number.isFinite(b.x + b.y + b.vx + b.vy);
  }

  function terrain(lon, lat, offset) {
    const sy = Math.sin(4 * lat);
    lon += offset;
    let v = 0, f = 1, amp = .56;
    for (let m = 0; m < 5; m++, f *= 2, amp *= .53) {
      v += amp * (Math.sin(3 * f * lon + sy * 1.8 + 1.4 * Math.sin(6 * lat * f + 2 * lon)) * Math.cos(4 * f * lat - lon * f)
        + .58 * Math.sin(6 * f * lat + lon * 2 * f + Math.sin(4 * lon * f)));
    }
    return v;
  }

  function mount(root, options = {}) {
    const doc = root.ownerDocument || document;
    const win = doc.defaultView || window;
    const cleanup = [];
    let alive = true, frame = 0, redraw = 0, last = 0, acc = 0;
    let hostPaused = false, onScreen = true, drag = null;
    const now = () => (win.performance ? win.performance.now() : Date.now());
    const canvases = [];

    function destroy() {
      if (!alive) return;
      alive = false;
      win.cancelAnimationFrame(frame); win.cancelAnimationFrame(redraw);
      frame = redraw = 0;
      if (drag) { try { cv.releasePointerCapture(drag.id); } catch {} drag = null; }
      for (const fn of cleanup.splice(0)) { try { fn(); } catch {} }
      for (const c of canvases) c.width = c.height = 0;
      bodies = []; trees = []; edges = []; history = []; challenge = null;
      root.replaceChildren();
    }
    const guard = fn => (...args) => {
      if (!alive) return;
      try { return fn(...args); } catch {
        destroy();
        root.dispatchEvent(new win.Event('pocket-universe-error'));
      }
    };
    const on = (target, type, fn) => {
      const h = guard(fn);
      target.addEventListener(type, h);
      cleanup.push(() => target.removeEventListener(type, h));
    };
    const el = (tag, text, parent, cls) => {
      const e = doc.createElement(tag);
      if (text) e.textContent = text;
      if (cls) e.className = cls;
      if (parent) parent.append(e);
      return e;
    };
    const button = (parent, label, fn) => {
      const b = el('button', label, parent, 'pu-btn');
      b.type = 'button';
      b.onclick = guard(fn);
      return b;
    };
    const canvas = () => {
      const c = el('canvas');
      const ctx = c.getContext && c.getContext('2d');
      if (!ctx) throw new Error('Canvas unavailable');
      canvases.push(c);
      return [c, ctx];
    };

    let cv, bodies = [], trees = [], edges = [], history = [], challenge = null;
    try {
      let g, c, s, globe, sky;
      [cv, g] = canvas(); [globe, c] = canvas(); [sky, s] = canvas();
      const random = rng(options.seed);
      const offset = random() * TAU;
      const maxPixels = clamp(Number(options.maxPixels) || 900000, 150000, 1300000);
      const media = win.matchMedia ? win.matchMedia('(prefers-reduced-motion: reduce)') : null;
      let reduced = options.reducedMotion ?? Boolean(media && media.matches);
      let paused = reduced;
      const dust = Array.from({ length: 360 }, () => [random(), random(), random() ** 3, random()]);
      let W = 320, H = 240, X = 160, Y = 120, R = 60, k = 1, backKey = '';
      let scene = 0, mode = 0, angle = 0, pitch = 0, sea = .04, ring = true, zoom = 1, phase = 0;
      let well = [0, 0], sel = 0, anchor = -1, path = [], played = 0, timed = false, round = 0, skyShift = 0;
      let pointer = null, quality = 1, cost = 0, samples = 0;

      cv.className = 'pu-canvas';
      cv.tabIndex = 0;
      cv.setAttribute('role', 'img');
      const box = el('div', '', null, 'pu-play');
      root.append(cv, box);
      const bar = el('div', '', box, 'pu-row');
      const modes = ['Terrarium', 'Gravity', 'Stars'].map((name, i) => button(bar, name, () => setMode(i)));
      const picker = el('select', '', bar);
      picker.setAttribute('aria-label', 'Scene');
      SCENES.forEach((name, i) => { el('option', name, picker).value = String(i); });
      picker.onchange = guard(() => { scene = clamp(Number(picker.value) || 0, 0, 3); surface(); paint(); });
      const pauseBtn = button(bar, '', () => { paused = !paused; syncPause(); sync(); });
      button(bar, 'Reset', () => { resetMode(); controls(); surface(); paint(); sync(); });
      const opts = el('div', '', box, 'pu-row');
      const message = el('div', '', box, 'pu-msg');
      message.setAttribute('role', 'status');
      const clock = el('div', '', box, 'pu-msg pu-clock');
      clock.setAttribute('aria-live', 'off');

      const status = t => { if (message.textContent !== t) message.textContent = t; };
      const syncPause = () => { pauseBtn.textContent = paused ? 'Play motion' : 'Pause motion'; };

      // View <-> planet coordinates.
      function toPlanet(x, y) {
        const z = Math.sqrt(Math.max(0, 1 - x * x - y * y)), cp = Math.cos(pitch), sp = Math.sin(pitch);
        const py = y * cp + z * sp, pz = z * cp - y * sp;
        return [Math.atan2(x, pz) + angle, Math.asin(clamp(py, -1, 1))];
      }
      function toView(lon, lat) {
        const t = lon - angle, cl = Math.cos(lat), x = cl * Math.sin(t), py = Math.sin(lat), pz = cl * Math.cos(t);
        const cp = Math.cos(pitch), sp = Math.sin(pitch);
        return [x, py * cp - pz * sp, pz * cp + py * sp];
      }

      function surface() {
        const r = Math.round(clamp(R * (drag ? .6 : 1.1) * quality, 40, 120)), sz = r * 2;
        globe.height = globe.width = sz;
        const im = c.createImageData(sz, sz), p = im.data, pal = PALETTES[scene];
        const cp = Math.cos(pitch), sp = Math.sin(pitch);
        for (let j = 0; j < sz; j++) {
          const y = j / r - 1;
          for (let i = 0; i < sz; i++) {
            const x = i / r - 1, q2 = 1 - x * x - y * y;
            if (q2 <= 0) continue;
            const z = Math.sqrt(q2), py = y * cp + z * sp, pz = z * cp - y * sp;
            const lat = Math.asin(clamp(py, -1, 1)), lon = Math.atan2(x, pz) + angle;
            const v = terrain(lon, lat, offset), land = v > sea;
            let t = land ? Math.min(1, (v - sea) * 1.3) : Math.max(.02, 1 + (v - sea) * 1.2);
            if (Math.abs(v - sea) < .019) t = 1;
            const light = .13 + 1.02 * Math.max(0, -.68 * x - .64 * y + .27 * z), rim = (1 - z) ** 4;
            const cloud = 700 * Math.max(0, Math.sin(12 * lat + Math.cos(3 * lon) + v * 1.1) - .88) * Math.max(0, Math.cos(8 * lon + v));
            const a = pal[land ? 2 : 0], b = pal[land ? 3 : 1], h = (j * sz + i) * 4;
            for (let q = 0; q < 3; q++) p[h + q] = (a[q] + t * (b[q] - a[q]) + cloud) * light + rim * RIM[q] * (.4 + light) + AMBIENT[q];
            p[h + 3] = 255;
          }
        }
        c.putImageData(im, 0, 0);
      }

      function dot(x, y, r, color, ctx = g) { ctx.fillStyle = color; ctx.beginPath(); ctx.arc(x, y, r, 0, TAU); ctx.fill(); }
      function glow(x, y, r, color) {
        const p = g.createRadialGradient(x, y, 0, x, y, r);
        p.addColorStop(0, color + 'a0'); p.addColorStop(.25, color + '30'); p.addColorStop(1, color + '00');
        g.fillStyle = p; g.fillRect(x - r, y - r, 2 * r, 2 * r);
      }
      function line(x, y, a, b, color, w = 1, ctx = g) {
        ctx.lineWidth = w; ctx.strokeStyle = color; ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(a, b); ctx.stroke();
      }
      function drawRing(front) {
        g.save(); g.translate(X, Y); g.rotate(-.27); g.scale(1, .225);
        for (let i = 0; i < 54; i += quality < 1 ? 3 : 1) {
          g.lineWidth = R * (i === 46 ? .027 : .012) * (quality < 1 ? 2.5 : 1);
          g.strokeStyle = i < 5 ? '#7bcee174' : i % 7 === 0 ? '#fff4dca8' : i > 39 && i < 46 ? '#efbd7920' : i < 29 ? '#96e4ea4b' : '#fccc8372';
          g.beginPath(); g.arc(0, 0, R * (1.2 + i / 94), front ? 0 : Math.PI, front ? Math.PI : TAU); g.stroke();
        }
        g.restore();
      }
      function background() {
        const p = COLORS[scene];
        let bg;
        if (scene === 2) { bg = s.createLinearGradient(0, 0, 0, H); bg.addColorStop(0, p[0]); bg.addColorStop(1, p[1]); }
        else if (scene === 1) { bg = s.createLinearGradient(0, 0, 0, H); bg.addColorStop(0, p[1]); bg.addColorStop(1, p[0]); }
        else { bg = s.createRadialGradient(X, Y, 10, X, Y, Math.max(W, H) * .85); bg.addColorStop(0, p[1]); bg.addColorStop(.6, p[0]); bg.addColorStop(1, '#07142b'); }
        s.fillStyle = bg; s.fillRect(0, 0, W, H);
        for (const [a, b, f, d] of dust) {
          const x = a * W, y = b * H;
          s.globalAlpha = .3 + .52 * f;
          dot(x, y, .32 + f * 1.1, d > .78 ? p[3] : '#e5f9ff', s);
          if (f > .94) { line(x - 4, y, x + 4, y, '#d2faff88', 1, s); line(x, y - 4, x, y + 4, '#d2faff88', 1, s); }
        }
        s.globalAlpha = 1;
      }
      function wave(y0, amp, freq, shift, color, w) {
        g.strokeStyle = color; g.lineWidth = w; g.beginPath();
        for (let i = 0; i <= 40; i++) g.lineTo(W * i / 40, y0 + amp * Math.sin(i * freq + shift));
        g.stroke();
      }
      function ambient(p) {
        const n = quality < 1 ? 14 : 32;
        if (scene === 0) {
          for (let i = 0; i < n; i++) {
            const [a, b, f] = dust[i];
            dot(((a + phase * .0006 * (.4 + f)) % 1) * W, b * H + 6 * Math.sin(phase * .03 + i), .8 + f * 2, p[3] + '99');
          }
        } else if (scene === 1) {
          for (let h = 0; h < 3; h++) wave(H * (.08 + h * .07), 6, .5 + h * .1, phase * .04 + h * 2, '#59e2ee33', 1.5);
          for (let i = 0; i < n; i++) {
            const [a, b, f] = dust[i];
            dot(a * W + 5 * Math.sin(phase * .04 + i), H * ((b + 1 - (phase * .002 * (.5 + f)) % 1) % 1), 1 + f * 3, p[2] + '88');
          }
          g.strokeStyle = '#021a24'; g.lineWidth = 7;
          for (let i = 0; i < 9; i++) {
            const x = W * (i + .5) / 9, top = H * (.95 - .12 - dust[i][0] * .2);
            g.beginPath(); g.moveTo(x, H + 4); g.quadraticCurveTo(x - 14, (H + top) / 2, x + 12 * Math.sin(phase * .04 + i), top); g.stroke();
          }
        } else if (scene === 2) {
          g.fillStyle = '#ffd9c022';
          for (let i = 0; i < 5; i++) {
            const x = ((dust[i][0] + phase * .0004 * (1 + i % 3)) % 1.3 - .15) * W;
            g.beginPath(); g.ellipse(x, H * (.2 + i * .13), 50 + i * 8, 8, 0, 0, TAU); g.fill();
          }
          for (let h = 0; h < 6; h++) {
            const x = W * (.08 + h * .165), y = H * (.7 + .14 * Math.sin(h * 5 + phase * .03)), r = 16 + h * 3;
            g.fillStyle = '#362749'; g.beginPath(); g.moveTo(x - r, y); g.lineTo(x + 3, y + r); g.lineTo(x + r, y); g.fill();
            line(x - r, y, x + r, y, '#ffbf8677', 4);
            if (h === 1) for (let i = 0; i < 8; i++) dot(x + r * .6, y + ((i * 9 + phase) % 72), 1.6, p[2] + 'aa');
          }
        } else {
          for (let h = 0; h < 7; h++) wave(H * (.73 + .024 * h), H * .09, .24, phase * .025 + h * .57, '#e5a8ff55', 1);
          for (let i = 0; i < n; i++) {
            let x = dust[i][0] * W, y = dust[i][1] * H;
            if (pointer) {
              const dx = x - pointer[0], dy = y - pointer[1], d = Math.hypot(dx, dy) || 1, push = Math.max(0, 90 - d) * .5;
              x += dx / d * push; y += dy / d * push;
            }
            dot(x, y, 1.8, p[2] + 'bb');
          }
        }
      }

      const starAt = i => {
        const [x, y] = STARS[i];
        if (!skyShift) return [x * W, y * H];
        return [(x + .05 * Math.sin(skyShift * 7 + i * 3)) * W, (y + .05 * Math.cos(skyShift * 5 + i * 2)) * H];
      };
      function loop() {
        // A closed shape exists once some connected group has at least as many edges as stars.
        const parent = STARS.map((_, i) => i);
        const find = i => parent[i] === i ? i : (parent[i] = find(parent[i]));
        for (const [a, b] of edges) {
          const ra = find(a), rb = find(b);
          if (ra === rb) return STARS.map((_, i) => i).filter(i => find(i) === ra).map(starAt);
          parent[ra] = rb;
        }
        return null;
      }

      function paint() {
        const p = COLORS[scene], key = [W, H, scene, cv.width, cv.height].join('/');
        if (key !== backKey) {
          sky.width = cv.width; sky.height = cv.height;
          s.setTransform(k, 0, 0, k, 0, 0); background(); backKey = key;
        }
        g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.drawImage(sky, 0, 0); g.restore();
        ambient(p);
        if (mode === 0) {
          glow(X, Y, R * 1.52, p[2]); g.strokeStyle = '#91dced51'; g.lineWidth = 1;
          g.beginPath(); g.ellipse(X, Y, 2.32 * R, 1.02 * R, -.42, 0, TAU); g.stroke();
          if (ring) drawRing(false);
          g.drawImage(globe, X - R, Y - R, 2 * R, 2 * R);
          for (const o of trees) {
            const [vx, vy, vz] = toView(o.lon, o.lat);
            if (vz < .05) continue;
            const x = X + R * vx, y = Y + R * vy;
            if (o.v <= sea) { dot(x, y, 1.8, p[2] + 'aa'); continue; }
            const grow = paused ? 1 : Math.min(1, .3 + (phase - o.born) / 20);
            const top = y - 12 * grow;
            glow(x, top, 16 + 4 * Math.sin(phase * .1 + o.lon), p[3]);
            line(x, y, x, top, '#3a2410', 2.5); dot(x, top, 6 * grow, '#3a2410'); dot(x, top, 4.6 * grow, p[3]);
          }
          if (ring) drawRing(true);
          for (let u = 0; u < 3; u++) {
            const t = phase * .015 + u * 2.45 + .61;
            const xx = X + R * (2.32 * Math.cos(t) * .913 + 1.02 * Math.sin(t) * .408);
            const yy = Y + R * (-2.32 * Math.cos(t) * .408 + 1.02 * Math.sin(t) * .913);
            glow(xx, yy, 13, p[3]); dot(xx, yy, u === 0 ? 4 : 2, p[3]);
          }
        } else if (mode === 1) {
          glow(X + well[0], Y + well[1], 48, p[3]); dot(X + well[0], Y + well[1], 6, p[3]);
          for (const b of bodies) {
            g.strokeStyle = p[2] + '92'; g.lineWidth = 1.2; g.beginPath();
            for (let i = 0; i < b.n; i++) {
              const j = ((b.head - b.n + i + 128) % 64) * 2;
              g.lineTo(X + b.trail[j], Y + b.trail[j + 1]);
            }
            g.stroke(); glow(X + b.x, Y + b.y, 14, p[2]); dot(X + b.x, Y + b.y, 3.2, p[2]);
          }
          if (drag && drag.moved) {
            line(drag.x, drag.y, drag.cx, drag.cy, '#ffffff88');
            const ghost = pulled();
            for (let i = 0; i < 60; i++) { advance(ghost, well); if (i % 4 === 0) dot(X + ghost.x, Y + ghost.y, 1.5, '#ffffffaa'); }
          }
        } else {
          const shape = loop();
          if (shape) {
            const cx = shape.reduce((t, q) => t + q[0], 0) / shape.length, cy = shape.reduce((t, q) => t + q[1], 0) / shape.length;
            const spread = Math.max(30, ...shape.map(q => Math.hypot(q[0] - cx, q[1] - cy)));
            glow(cx, cy, spread * 1.3, p[2]);
            const local = rng(edges.reduce((h, [a, b]) => h * 31 + a * 10 + b + 1, 7) % 4294967296);
            for (let i = 0; i < 90; i++) {
              const t = i / 90, a = t * 9 + (i % 2) * Math.PI + local() * .6, d = t * spread * .8;
              dot(cx + Math.cos(a) * d, cy + Math.sin(a) * d * .6, 1.2, p[3] + 'aa');
            }
          }
          const seg = (a, b, color, w) => line(...starAt(a), ...starAt(b), color, w);
          if (challenge) for (let i = 1; i < challenge.length; i++) seg(challenge[i - 1], challenge[i], '#ffffff44', 6);
          for (const [a, b] of edges) seg(a, b, p[2], 2);
          if (!challenge && anchor >= 0 && anchor !== sel) seg(anchor, sel, '#ffffff66', 1);
          g.font = 'bold 14px system-ui';
          STARS.forEach((_, i) => {
            const [x, y] = starAt(i);
            glow(x, y, 24, p[2]); dot(x, y, i === sel ? 8 : 5, i === sel ? p[3] : p[2]);
            if (i === anchor) { g.strokeStyle = '#fff'; g.lineWidth = 1.5; g.beginPath(); g.arc(x, y, 12, 0, TAU); g.stroke(); }
            g.fillStyle = 'white'; g.fillText(String(i + 1), x + 11, y - 6);
          });
        }
      }

      function size() {
        const b = cv.getBoundingClientRect();
        if (b.width >= 1 && b.height >= 1) { W = b.width; H = b.height; }
        k = Math.min(W < 500 ? 1.25 : 1.5, win.devicePixelRatio || 1, Math.sqrt(maxPixels * quality / (W * H)));
        cv.width = Math.round(W * k); cv.height = Math.round(H * k);
        g.setTransform(k, 0, 0, k, 0, 0);
        X = W * .5; Y = H * .5; R = Math.min(H * .34, W * .24) * zoom;
        for (const body of bodies) body.n = 0;
        if (mode === 0) surface();
        paint();
      }

      function addBody(b) {
        if (bodies.length >= 16) bodies.shift();
        bodies.push({ x: b.x, y: b.y, vx: b.vx, vy: b.vy, trail: new Float32Array(128), head: 0, n: 0 });
      }
      function launch(x, y) {
        let a = x - well[0], b = y - well[1], r = Math.hypot(a, b);
        if (r < 12) { a = 50; b = 0; r = 50; }
        const v = Math.sqrt(G / r);
        addBody({ x: well[0] + a, y: well[1] + b, vx: -b / r * v, vy: a / r * v });
      }
      function pulled() {
        let vx = (drag.x - drag.cx) / 18, vy = (drag.y - drag.cy) / 18;
        const sp = Math.hypot(vx, vy);
        if (sp > 5) { vx *= 5 / sp; vy *= 5 / sp; }
        return { x: drag.x - X, y: drag.y - Y, vx, vy };
      }
      function step() {
        phase++;
        if (mode !== 1) return;
        const limit = quality < 1 ? 24 : 64;
        bodies = bodies.filter(b => {
          if (!advance(b, well) || Math.hypot(b.x, b.y) > W + H) return false;
          b.trail[b.head * 2] = b.x; b.trail[b.head * 2 + 1] = b.y;
          b.head = (b.head + 1) % 64; b.n = Math.min(limit, b.n + 1);
          return true;
        });
      }
      function advanceMany(n) { for (let i = 0; i < n; i++) step(); }

      const running = () => alive && !hostPaused && !doc.hidden && onScreen && (!paused || (challenge && timed));
      function sync() {
        win.cancelAnimationFrame(frame); frame = 0; last = 0; acc = 0;
        if (running()) frame = win.requestAnimationFrame(tick);
      }
      const tick = guard(t => {
        frame = 0;
        if (!running()) return;
        if (!last) last = t;
        const interval = quality < 1 ? 60 : 39;
        if (t - last >= interval) {
          const dt = Math.min((t - last) / 1000, .16); last = t;
          if (!paused) {
            acc += dt;
            for (let i = 0; i < 4 && acc >= STEP; i++) { step(); acc -= STEP; }
            const t0 = now(); paint(); cost += now() - t0;
            if (++samples === 30) {
              if (cost / samples > 24) {
                if (quality === 1) { quality = .6; size(); }
                else { paused = true; syncPause(); status('Motion paused to keep the page responsive.'); }
              }
              cost = samples = 0;
            }
          }
          if (challenge && timed) { played += dt; updateClock(); }
        }
        if (running()) frame = win.requestAnimationFrame(tick);
      });
      function later(rebuild) {
        if (rebuild) later.rebuild = true;
        if (redraw) return;
        redraw = win.requestAnimationFrame(guard(() => {
          redraw = 0;
          if (later.rebuild && mode === 0) surface();
          later.rebuild = false; paint();
        }));
      }

      const names = list => list.map(x => x + 1).join(' → ');
      function updateClock() {
        if (challenge && timed && played >= 30) {
          endChallenge(); controls(); status('Time is up. Keep drawing or start again.'); paint(); return;
        }
        const t = challenge && timed ? `${Math.ceil(30 - played)} s left` : '';
        if (clock.textContent !== t) clock.textContent = t;
      }
      function endChallenge() { challenge = null; timed = false; path = []; anchor = -1; clock.textContent = ''; }
      function describe() {
        if (!edges.length) return anchor >= 0 ? `Started at star ${anchor + 1}. Choose another star.` : 'No lines yet. Choose a star to begin.';
        return `${edges.length} line${edges.length > 1 ? 's' : ''}: ${edges.map(([a, b]) => `${a + 1}–${b + 1}`).join(', ')}.`
          + (loop() ? ' A closed shape opened a small galaxy.' : '');
      }
      function link(a, b) {
        if (a === b) return false;
        const e = a < b ? [a, b] : [b, a];
        if (edges.some(([x, y]) => x === e[0] && y === e[1])) return false;
        edges.push(e); return true;
      }
      function star(i) {
        sel = i;
        if (challenge) {
          if (i !== challenge[path.length]) { path = []; edges = []; anchor = -1; status(`✗ Try again from star ${challenge[0] + 1}. Pattern: ${names(challenge)}`); }
          else {
            if (path.length) link(path[path.length - 1], i);
            path.push(i); anchor = i;
            if (path.length === challenge.length) { endChallenge(); controls(); status('✓ Pattern matched. Your constellation is complete.'); }
            else status(`✓ ${path.length} of 4. Pattern: ${names(challenge)}`);
          }
        } else {
          history.push({ edges: edges.slice(), anchor });
          if (history.length > 40) history.shift();
          if (anchor >= 0) link(anchor, i);
          anchor = anchor === i ? -1 : i;
          status(describe());
        }
        paint();
      }
      function plant(x, y) {
        if (x * x + y * y > .97) return;
        const [lon, lat] = toPlanet(x, y), v = terrain(lon, lat, offset);
        if (trees.length >= 32) trees.shift();
        trees.push({ lon, lat, v, born: phase });
        paint();
        status(v > sea ? `Glowing tree planted (${trees.length}).` : 'That spot is underwater. Lower the oceans to reveal the tree.');
      }
      function plantOnLand() {
        for (let i = 0; i < 40; i++) {
          const x = (random() - .5) * 1.2, y = (random() - .5) * 1.2;
          if (terrain(...toPlanet(x, y), offset) > sea) return plant(x, y);
        }
        plant(0, 0);
      }
      function turn(d, dp = 0) { angle += d; pitch = clamp(pitch + dp, -.7, .7); surface(); paint(); }

      function resetMode() {
        drag = null;
        if (mode === 0) { trees = []; angle = pitch = 0; zoom = 1; sea = .04; ring = true; R = Math.min(H * .34, W * .24); }
        if (mode === 1) { well = [0, 0]; bodies = []; launch(56, 0); launch(-88, 0); if (paused) advanceMany(30); }
        if (mode === 2) { endChallenge(); edges = []; history = []; sel = 0; }
      }
      function setMode(i) {
        mode = i; drag = null;
        if (challenge) { endChallenge(); edges = []; }
        for (const b of bodies) b.n = 0;
        if (mode === 1 && !bodies.length) resetMode();
        controls(); if (mode === 0) surface(); paint(); sync();
      }
      function range(label, min, max, value, fn) {
        const l = el('label', label + ' ', opts), r = el('input', '', l);
        r.type = 'range'; r.min = min; r.max = max; r.value = value;
        r.oninput = guard(() => fn(+r.value));
      }
      function controls() {
        const hadFocus = opts.contains && opts.contains(doc.activeElement);
        opts.replaceChildren();
        modes.forEach((b, i) => b.setAttribute('aria-pressed', String(i === mode)));
        syncPause();
        cv.setAttribute('aria-label', ['Planet. Arrow keys rotate it and Enter plants a tree.',
          'Orbits. Arrow keys move the gravity center and Enter launches a light.',
          'Star field. Arrow keys choose a star and Enter connects it.'][mode]);
        if (mode === 0) {
          button(opts, 'Plant tree', plantOnLand);
          button(opts, 'Rotate left', () => turn(-.35));
          button(opts, 'Rotate right', () => turn(.35));
          button(opts, 'Tilt up', () => turn(0, .25));
          button(opts, 'Tilt down', () => turn(0, -.25));
          const t = button(opts, 'Ring', () => { ring = !ring; t.setAttribute('aria-pressed', String(ring)); paint(); });
          t.setAttribute('aria-pressed', String(ring));
          range('Oceans', -50, 50, Math.round(sea * 100), x => { sea = x / 100; later(true); });
          range('Zoom', 70, 120, Math.round(zoom * 100), x => { zoom = x / 100; R = Math.min(H * .34, W * .24) * zoom; later(true); });
          status('Drag to rotate. Tap the planet to plant a glowing tree.');
        } else if (mode === 1) {
          const fire = (x, y) => { launch(x, y); if (paused) advanceMany(20); paint(); status(`${bodies.length} lights in orbit.`); };
          button(opts, 'Launch', () => { const a = random() * TAU, r = 45 + random() * 50; fire(well[0] + r * Math.cos(a), well[1] + r * Math.sin(a)); });
          button(opts, 'Near orbit', () => fire(well[0] + 40, well[1]));
          button(opts, 'Wide orbit', () => fire(well[0] - 100, well[1]));
          button(opts, 'Step', () => { advanceMany(10); paint(); });
          range('Gravity center', -75, 75, well[0], x => { well[0] = x; paint(); });
          status('Tap to launch a light, or pull and release to aim it.');
        } else {
          STARS.forEach((_, i) => button(opts, String(i + 1), () => star(i)).setAttribute('aria-label', `Star ${i + 1}`));
          if (challenge) {
            button(opts, 'Skip', () => { endChallenge(); edges = []; controls(); paint(); sync(); });
            status(`Connect ${names(challenge)}`);
          } else {
            button(opts, 'Undo', () => {
              const h = history.pop();
              if (h) { edges = h.edges; anchor = h.anchor; }
              status(describe()); paint();
            });
            button(opts, 'Lift pen', () => { anchor = -1; status('Pen lifted. Choose a star to start a new line.'); paint(); });
            button(opts, 'New sky', () => { skyShift++; resetMode(); status(describe()); paint(); });
            const start = t => {
              played = 0; edges = []; history = []; path = []; anchor = -1;
              challenge = PATTERNS[round++ % PATTERNS.length]; timed = t;
              controls(); updateClock(); paint(); sync();
            };
            button(opts, 'Pattern', () => start(false));
            button(opts, '30 s pattern', () => start(true));
            status(edges.length ? describe() : 'Connect stars by tapping them or using the numbers.');
          }
        }
        if (hadFocus && opts.firstChild) opts.firstChild.focus({ preventScroll: true });
      }

      const pos = e => { const b = cv.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
      on(cv, 'pointerdown', e => {
        if (drag || e.button > 0) return;
        const [x, y] = pos(e);
        try { cv.setPointerCapture(e.pointerId); } catch {}
        drag = { x, y, cx: x, cy: y, a: angle, p: pitch, id: e.pointerId, moved: false };
      });
      on(cv, 'pointermove', e => {
        const [x, y] = pos(e);
        if (scene === 3) { pointer = [x, y]; if (paused) later(false); }
        if (!drag || drag.id !== e.pointerId) return;
        drag.cx = x; drag.cy = y;
        if (Math.hypot(x - drag.x, y - drag.y) >= 7) drag.moved = true;
        if (!drag.moved) return;
        if (mode === 0) { angle = drag.a - (x - drag.x) / R; pitch = clamp(drag.p - (y - drag.y) / R, -.7, .7); later(true); }
        if (mode === 1) later(false);
      });
      on(cv, 'pointerup', e => {
        if (!drag || drag.id !== e.pointerId) return;
        const [x, y] = pos(e), d = drag;
        if (d.moved) {
          if (mode === 1) { addBody(pulled()); if (paused) advanceMany(20); status(`${bodies.length} lights in orbit.`); }
          drag = null; if (mode === 0) surface(); paint(); return;
        }
        drag = null;
        if (mode === 0) plant((x - X) / R, (y - Y) / R);
        if (mode === 1) { launch(x - X, y - Y); if (paused) advanceMany(20); paint(); status(`${bodies.length} lights in orbit.`); }
        if (mode === 2) {
          const ds = STARS.map((_, i) => { const [a, b] = starAt(i); return Math.hypot(x - a, y - b); });
          const near = Math.min(...ds);
          if (near < 35) star(ds.indexOf(near));
        }
      });
      const drop = e => {
        if (!drag || drag.id !== e.pointerId) return;
        drag = null; if (mode === 0) surface(); paint();
      };
      on(cv, 'pointercancel', drop);
      on(cv, 'lostpointercapture', drop);
      on(cv, 'keydown', e => {
        if (e.ctrlKey || e.metaKey || e.altKey) return;
        const dir = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
        const act = e.key === 'Enter' || e.key === ' ';
        if (!dir && !act) return;
        e.preventDefault();
        if (mode === 0) { if (act) plantOnLand(); else turn(-dir[0] * .3, -dir[1] * .2); }
        if (mode === 1) {
          if (act) { launch(well[0] + 50 + bodies.length * 4, well[1]); if (paused) advanceMany(20); }
          else well = [clamp(well[0] + dir[0] * 15, -75, 75), clamp(well[1] + dir[1] * 15, -75, 75)];
          paint();
        }
        if (mode === 2) {
          if (act) star(sel);
          else { sel = (sel + dir[0] + dir[1] + 9) % 9; if (!challenge) status(`Star ${sel + 1} selected.`); paint(); }
        }
      });
      on(doc, 'visibilitychange', sync);
      if (media && media.addEventListener) on(media, 'change', () => { reduced = media.matches; paused = reduced; syncPause(); paint(); sync(); });
      if (win.ResizeObserver) {
        const ro = new win.ResizeObserver(guard(() => {
          const b = cv.getBoundingClientRect();
          if (Math.abs(b.width - W) > 1 || Math.abs(b.height - H) > 1) size();
        }));
        ro.observe(cv); cleanup.push(() => ro.disconnect());
      }
      if (win.IntersectionObserver) {
        const io = new win.IntersectionObserver(guard(([e]) => { onScreen = e.isIntersecting; sync(); }));
        io.observe(cv); cleanup.push(() => io.disconnect());
      }
      controls(); size(); sync();
      return {
        pause() { hostPaused = true; sync(); },
        resume() { hostPaused = false; sync(); },
        destroy,
      };
    } catch (err) {
      destroy();
      throw err;
    }
  }

  globalThis.PocketUniverse = { mount, advance, rng };
})();
