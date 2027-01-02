const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const source = fs.readFileSync('static/tools/assignments.js', 'utf8');
const sceneSource = fs.readFileSync('static/tools/pocket-universe.js', 'utf8');
const html = fs.readFileSync('static/tools/assignments.html', 'utf8');
const slice = (a, b) => source.slice(source.indexOf(a), source.indexOf(b));
const flush = () => new Promise(r => setImmediate(r));

function makeDom() {
  const stats = { listeners: 0, observers: 0, frames: new Map(), next: 1, failDraw: false, noCanvas: false };
  class Node {
    constructor(tag = 'div') {
      this.tag = tag; this.children = []; this.attrs = {}; this.handlers = {}; this.style = {}; this.textContent = '';
      const set = new Set();
      this.classList = {
        add: c => set.add(c), remove: c => set.delete(c), contains: c => set.has(c),
        toggle: (c, on) => (on ? set.add(c) : set.delete(c)),
      };
    }
    get firstChild() { return this.children[0]; }
    append(...n) { for (const c of n) { c.parent = this; this.children.push(c); } }
    replaceChildren(...n) { this.children = []; this.append(...n); }
    remove() { if (this.parent) this.parent.children = this.parent.children.filter(c => c !== this); }
    contains(n) { for (; n; n = n.parent) if (n === this) return true; return false; }
    setAttribute(k, v) { this.attrs[k] = String(v); }
    getAttribute(k) { return this.attrs[k]; }
    hasAttribute(k) { return k in this.attrs; }
    removeAttribute(k) { delete this.attrs[k]; }
    focus() { doc.activeElement = this; }
    addEventListener(t, f) { (this.handlers[t] ||= new Set()).add(f); stats.listeners++; }
    removeEventListener(t, f) { if (this.handlers[t]?.delete(f)) stats.listeners--; }
    fire(t, e = {}) { for (const f of [...(this.handlers[t] || [])]) f({ preventDefault() {}, stopPropagation() {}, ...e }); }
    dispatchEvent(e) { this.fire(e.type, e); }
    getBoundingClientRect() { return { left: 0, top: 0, width: 400, height: 260 }; }
    all() { return this.children.flatMap(c => [c, ...c.all()]); }
    getContext() {
      if (stats.noCanvas) return null;
      return new Proxy({}, {
        get: (_, k) => {
          if (stats.failDraw) throw new Error('draw failed');
          if (k === 'createImageData') return (w, h) => ({ data: new Uint8ClampedArray(w * h * 4) });
          return () => ({ addColorStop() {} });
        },
        set: () => true,
      });
    }
  }
  const doc = new Node('doc');
  doc.createElement = t => Object.assign(new Node(t), { ownerDocument: doc });
  doc.head = doc.createElement('head');
  doc.hidden = false;
  const media = Object.assign(new Node('media'), { matches: false });
  class Observer { observe() { stats.observers++; } disconnect() { stats.observers--; } }
  const win = {
    Event: class { constructor(type) { this.type = type; } },
    matchMedia: () => media, ResizeObserver: Observer, IntersectionObserver: Observer,
    performance: { now: () => 0 },
    requestAnimationFrame: f => { stats.frames.set(stats.next, f); return stats.next++; },
    cancelAnimationFrame: id => stats.frames.delete(id),
  };
  doc.defaultView = win;
  stats.run = t => { const fs_ = [...stats.frames.values()]; stats.frames.clear(); fs_.forEach(f => f(t)); };
  return { doc, win, media, stats };
}

function loadScene() {
  const ctx = vm.createContext({});
  vm.runInContext(sceneSource, ctx);
  return ctx.PocketUniverse;
}
const find = (root, text) => root.all().find(n => n.tag === 'button' && n.textContent === text);
const msg = root => root.all().find(n => n.className === 'pu-msg').textContent;

function makeHost(responses) {
  const dom = makeDom();
  const els = {};
  const $ = id => els[id] ||= dom.doc.createElement();
  $('universeHost').append($('universeOpen'), $('universePanel'), $('universeNote'));
  $('universePanel').append($('universeClose'), $('universeRoot'));
  $('universeHost').classList.add('hidden');
  $('universePanel').classList.add('hidden');
  const queue = [...responses];
  const ctx = {
    $, document: dom.doc, window: {}, matchMedia: dom.win.matchMedia, AbortController, Date, Math,
    renderOp: null, renderVersion: 0, renderBundle: null, pendingStops: Promise.resolve(), saves: Promise.resolve(),
    currentBundle: { id: 'd1', draft: { contentSource: 'ai', pdfStyle: 'modern' } }, selectedStyle: 'modern',
    setTimeout: f => setImmediate(f), setGlobalAlert() {}, showResume: r => { ctx.resume = r; },
    setRenderBusy() {}, setFormStatus: m => { $('formStatusText').textContent = m; },
    cloneDraft: v => ({ ...v }), sameValue: (a, b) => a === b, saveNow: async () => true,
    rememberSaved() {}, backupDraft() {}, updateModeUI() {}, renderPostGenEditor() {},
    displayRenderedPDF: () => { ctx.sceneAtDisplay = $('universeRoot').children.length; },
    fetch: async (url, o) => ({ ok: true, url, o }),
    parseJsonSafe: async res => res.url.endsWith('/start') ? { jobId: 'j1' } : (queue.length > 1 ? queue.shift() : queue[0]),
  };
  vm.createContext(ctx);
  vm.runInContext(slice('  function cancelServerJob', '  function updateStyleUI')
    + slice('  let universeLoad', '  window.AssignmentsApp ='), ctx);
  const done = { status: 'done', result: { draftId: 'd1', draft: { pdfStyle: 'modern' } } };
  return { ...dom, $, ctx, queue, done, hidden: id => $(id).classList.contains('hidden') };
}
const running = { status: 'running', stage: 'Finding sources', progress: 40, elapsedSeconds: 12 };

test('scene is lazy and has no storage or network access', () => {
  assert.ok(!html.includes('pocket-universe.js'));
  assert.doesNotMatch(sceneSource, /fetch\(|XMLHttpRequest|WebSocket|sendBeacon|localStorage|sessionStorage|indexedDB|cookie|innerHTML|\/api\//);
});

test('offered only after a running status; indeterminate bar; clock outside announcements', async () => {
  const h = makeHost([running]);
  const run = h.ctx.executeRender('generate');
  assert.ok(h.hidden('universeHost'));
  await flush(); await flush(); await flush();
  assert.ok(!h.hidden('universeHost'));
  assert.equal(h.doc.head.children.length, 0);
  assert.equal(h.$('genProgressTrack').getAttribute('aria-valuenow'), undefined);
  assert.equal(h.$('genProgressPct').textContent, '12s');
  assert.equal(h.$('formStatusText').textContent, 'Finding sources');
  assert.equal(h.$('genProgressLabel').textContent, 'Finding sources');
  assert.match(html, /id="genProgressPct"[^>]*aria-live="off"/);
  assert.doesNotMatch(html, /id="genProgressWrap"[^>]*aria-live/);
  h.queue[0] = h.done;
  await run;
  assert.ok(h.hidden('universeHost'));
});

test('Escape closes; completion tears down before downloads and moves focus', async () => {
  const h = makeHost([running]);
  h.ctx.window.PocketUniverse = loadScene();
  const run = h.ctx.executeRender('generate');
  await flush(); await flush(); await flush();
  await h.$('universeOpen').onclick();
  assert.equal(h.doc.activeElement, h.$('universeClose'));
  h.$('universeHost').fire('keydown', { key: 'Escape' });
  assert.equal(h.doc.activeElement, h.$('universeOpen'));
  assert.equal(h.$('universeRoot').children.length, 0);
  await h.$('universeOpen').onclick();
  h.queue[0] = h.done;
  await run;
  assert.equal(h.ctx.sceneAtDisplay, 0);
  assert.equal(h.doc.activeElement, h.$('downloadPdfBtn'));
  assert.equal(h.stats.listeners + h.stats.observers + h.stats.frames.size, 0);
});

test('stale loads are rejected after cancel or draft switch', async () => {
  for (const detach of [false, true]) {
    const h = makeHost([running]);
    const run = h.ctx.executeRender('generate');
    await flush(); await flush(); await flush();
    const opening = h.$('universeOpen').onclick();
    const tag = h.doc.head.children[0];
    h.ctx.invalidatePreview('', { detach });
    assert.ok(h.hidden('universeHost'));
    let mounted = false;
    h.ctx.window.PocketUniverse = { mount() { mounted = true; } };
    tag.onload();
    await opening; await run;
    assert.equal(mounted, false);
  }
});

test('load, mount and draw failures leave the report flow working', async () => {
  for (const kind of ['load', 'canvas', 'draw']) {
    const h = makeHost([running]);
    if (kind !== 'load') h.ctx.window.PocketUniverse = loadScene();
    if (kind === 'canvas') h.stats.noCanvas = true;
    const run = h.ctx.executeRender('generate');
    await flush(); await flush(); await flush();
    const opening = h.$('universeOpen').onclick();
    if (kind === 'load') h.doc.head.children[0].onerror();
    await opening;
    if (kind === 'draw') {
      h.$('universeRoot').children[0].focus();
      h.stats.failDraw = true; h.stats.run(100); h.stats.run(200);
      assert.equal(h.doc.activeElement, h.$('pdfEmptyTitle'));
    }
    assert.match(h.$('universeNote').textContent, /unavailable/);
    assert.equal(h.$('universeRoot').children.length, 0);
    h.queue[0] = h.done;
    await run;
    assert.equal(h.ctx.sceneAtDisplay, 0);
  }
});

test('scene interactions, reduced motion, visibility and cleanup', () => {
  const { doc, media, stats } = makeDom();
  const api = loadScene();
  const root = doc.createElement();
  const scene = api.mount(root, { seed: 7, reducedMotion: false });
  assert.equal(stats.frames.size, 1);
  doc.hidden = true; doc.fire('visibilitychange');
  assert.equal(stats.frames.size, 0);
  doc.hidden = false; doc.fire('visibilitychange');
  assert.equal(stats.frames.size, 1);
  scene.pause(); assert.equal(stats.frames.size, 0);
  scene.resume(); assert.equal(stats.frames.size, 1);
  media.matches = true; media.fire('change');
  assert.equal(stats.frames.size, 0);
  find(root, 'Plant tree').onclick();
  assert.match(msg(root), /planted|underwater/);
  find(root, 'Rotate left').onclick();
  find(root, 'Gravity').onclick();
  find(root, 'Launch').onclick();
  assert.equal(msg(root), '3 lights in orbit.');
  find(root, 'Stars').onclick();
  for (const n of ['1', '2', '3', '1']) find(root, n).onclick();
  assert.match(msg(root), /3 lines.*galaxy/);
  find(root, 'Undo').onclick();
  assert.match(msg(root), /^2 lines/);
  find(root, 'Pattern').onclick();
  for (const n of ['2', '7', '4', '9']) find(root, n).onclick();
  assert.match(msg(root), /matched/);
  scene.destroy(); scene.destroy();
  assert.equal(stats.listeners + stats.observers + stats.frames.size + root.children.length, 0);
});

test('gravity stays finite at zero distance and the seed is deterministic', () => {
  const api = loadScene();
  const b = { x: 0, y: 0, vx: 0, vy: 0 };
  for (let i = 0; i < 100; i++) assert.ok(api.advance(b, [0, 0]));
  assert.equal(api.rng(5)(), api.rng(5)());
});

test('non-resumable failures never offer Resume', async () => {
  for (const body of [
    { error: { code: 'RECOVERY_EXHAUSTED', retryable: false, resumable: false } },
    { error: { code: 'RECOVERY_EXHAUSTED' } },
    { resumable: false },
    { error: { code: 'GENERATED_CODE_REPAIR_INCOMPLETE', resumable: false } },
  ]) {
    const h = makeHost([running, { status: 'error', statusCode: 422, detail: 'Server says no.', ...body }]);
    await h.ctx.executeRender('generate');
    assert.equal(h.ctx.resume, null);
    assert.equal(h.$('formStatusText').textContent, 'Server says no.');
    assert.ok(h.hidden('universeHost'));
    if (body.error?.code === 'RECOVERY_EXHAUSTED') assert.equal(h.$('pdfEmptyTitle').textContent, 'Report could not be verified');
  }
  const h = makeHost([{ status: 'error', statusCode: 503, detail: 'Busy' }]);
  await h.ctx.executeRender('generate');
  assert.equal(h.ctx.resume.draftId, 'd1');
});

test('reload does not offer Resume when recovery is exhausted', async () => {
  const load = async state => {
    const ctx = {
      loadSequence: 0, renderVersion: 0, renderOp: null, currentBundle: null, ACTIVE_DRAFT_KEY: 'k',
      sessionStorage: { setItem() {} }, resume: undefined,
      fetch: async url => ({ ok: true, json: async () => url.endsWith('/jobs') ? state : { id: 'd1', draft: {} } }),
    };
    for (const f of ['setGlobalAlert', 'invalidatePreview', 'flushBeforeSwitch', 'rememberSaved', 'restoreUnsavedDraft',
      'hydrateFormFromBundle', 'setSavePill', 'setFormStatus', 'executeRender', 'offerResumeForCurrent']) ctx[f] = () => false;
    ctx.canAutoRestorePreview = () => false;
    ctx.showResume = r => { ctx.resume = r; };
    vm.runInNewContext(slice('  async function loadExistingDraft', '  function offerResumeForCurrent'), ctx);
    await ctx.loadExistingDraft('d1');
    return ctx.resume;
  };
  const job = { jobId: 'j1', status: 'error', action: 'generate' };
  assert.equal((await load({ job, resumable: false })).draftId, 'd1');
  assert.ok(!(await load({ job, resumable: false, recoveryExhausted: true })));
  assert.ok(!(await load({ job: null, resumable: true, recoveryExhausted: true })));
  assert.equal((await load({ job, resumable: false, recoveryExhausted: true, freshStart: true })).fresh, true);
});

test('unrepairable progress offers one explicit fresh start', async () => {
  const h = makeHost([{ status: 'error', statusCode: 422, detail: 'Start fresh.',
    error: { code: 'RECOVERY_EXHAUSTED', retryable: false, resumable: false, freshStart: true } }]);
  const bodies = [];
  h.ctx.fetch = async (url, o) => { if (url.endsWith('/start')) bodies.push(JSON.parse(o.body)); return { ok: true, url, o }; };
  await h.ctx.executeRender('generate');
  assert.equal(h.ctx.resume.fresh, true);
  assert.equal(bodies[0].freshStart, undefined);
  await h.ctx.executeRender('generate', null, true);
  assert.equal(bodies[1].freshStart, true);
  const ctx = { $: h.$, resumeRequest: null };
  vm.runInNewContext(slice('  function showResume', '  function setRenderBusy'), ctx);
  ctx.showResume({ fresh: true });
  assert.equal(h.$('resumeGenerateBtn').textContent, 'Start fresh');
  ctx.showResume({ draftId: 'd1' });
  assert.equal(h.$('resumeGenerateBtn').textContent, 'Resume');
});

function scene(reducedMotion = true) {
  const dom = makeDom();
  const api = loadScene();
  const root = dom.doc.createElement();
  const handle = api.mount(root, { seed: 7, reducedMotion });
  let t = 100;
  return {
    ...dom, api, root, handle, cv: root.children[0],
    click: (n, times = 1) => { for (let i = 0; i < times; i++) find(root, n).onclick(); },
    msg: () => msg(root),
    clock: () => root.all().find(n => n.className === 'pu-msg pu-clock').textContent,
    run: (n, gap = 160) => { for (let i = 0; i < n; i++) dom.stats.run(t += gap); },
    key: key => root.children[0].fire('keydown', { key }),
  };
}

test('ring alignment works with buttons, keys and drag, and is skippable', () => {
  const s = scene();
  s.click('Align rings');
  assert.equal(s.clock(), '');
  assert.equal(s.stats.frames.size, 0);
  s.click('Turn ring 1', 6);
  assert.match(s.msg(), /Ring 1 ✓ aligned/);
  s.key('ArrowUp'); s.click('Turn ring 2', 2); s.key('ArrowRight');
  s.click('Turn ring 3');
  assert.match(s.msg(), /All three rings aligned/);
  s.click('Align rings');
  // A cancelled drag restores the ring.
  const at = { pointerId: 1, clientX: 200 + 260 * .18, clientY: 130 };
  s.cv.fire('pointerdown', at);
  s.cv.fire('pointermove', { ...at, clientX: 200, clientY: 180 });
  s.cv.fire('pointercancel', at);
  s.click('Turn ring 1');
  assert.match(s.msg(), /Ring 1 1 step away/);
  s.click('Skip');
  assert.ok(find(s.root, 'Plant tree'));
  s.handle.destroy();
});

test('each flyby course has exactly one winning preset', () => {
  const api = loadScene();
  for (const i of api.FLYBYS) {
    const gate = api.flyby(i);
    const wins = api.AIMS.filter(a => {
      const b = api.shot(a);
      for (let n = 0; n < 90; n++) { api.advance(b, [0, 0]); if (api.through(b, gate)) return true; }
      return false;
    });
    assert.deepEqual([...wins], [api.AIMS[i]]);
  }
  const s = scene();
  s.click('Gravity'); s.click('Flyby');
  s.click('0°'); assert.match(s.msg(), /Missed/);
  s.key('ArrowRight'); s.key('ArrowRight'); s.key('Enter');
  assert.match(s.msg(), /Clean flyby/);
  s.click('Launch'); assert.equal(s.msg(), '3 lights in orbit.');
});

test('extra gravity wells are capped and pull lights', () => {
  const s = scene();
  const b = { x: 50, y: 0, vx: 0, vy: 0 };
  s.api.advance(b, [0, 0], [[50, 20]]);
  assert.ok(b.vy > 0);
  s.click('Gravity'); s.click('Add well', 2);
  assert.equal(s.msg(), '3 gravity wells.');
  s.click('Add well'); assert.equal(s.msg(), 'One gravity well.');
});

test('challenge clock can be held, stops when hidden and expires cleanly', () => {
  const s = scene();
  s.click('30 s align rings');
  assert.equal(s.clock(), '30 s left');
  s.click('Hold clock');
  assert.equal(s.stats.frames.size, 0);
  assert.match(s.clock(), /held/);
  s.click('Hold clock');
  s.doc.hidden = true; s.doc.fire('visibilitychange');
  assert.equal(s.stats.frames.size, 0);
  s.doc.hidden = false; s.doc.fire('visibilitychange');
  s.run(200);
  assert.match(s.msg(), /Time is up/);
  assert.equal(s.clock(), '');
  assert.equal(s.stats.frames.size, 0);
});

test('crossfade keeps one scheduler and is skipped under reduced motion', () => {
  for (const reduced of [false, true]) {
    const s = scene(reduced);
    let made = 0;
    const create = s.doc.createElement;
    s.doc.createElement = t => { made++; return create(t); };
    const picker = s.root.all().find(n => n.tag === 'select');
    picker.value = '1'; picker.onchange();
    s.click('Gravity'); s.run(5, 50);
    assert.equal(s.stats.frames.size, reduced ? 0 : 1);
    assert.ok(made < 40);
    s.handle.destroy();
    assert.equal(s.stats.frames.size + s.stats.listeners + s.stats.observers, 0);
  }
});

test('repeated stalls freeze motion and then disable the scene', () => {
  const s = scene(false);
  let failed = 0;
  s.root.addEventListener('pocket-universe-error', () => failed++);
  s.run(1); s.run(2, 600);
  assert.match(s.msg(), /Motion paused/);
  assert.equal(s.stats.frames.size, 0);
  s.click('Play motion'); s.run(1); s.run(2, 600);
  assert.equal(failed, 1);
  assert.equal(s.root.children.length, 0);
});

test('late host polls disable the scene without affecting the report', async () => {
  const h = makeHost([running]);
  h.ctx.window.PocketUniverse = loadScene();
  h.ctx.Event = h.win.Event;
  let skew = 0;
  h.ctx.Date = { now: () => (skew += 3000) };
  const run = h.ctx.executeRender('generate');
  for (let i = 0; i < 8; i++) await flush();
  assert.match(h.$('universeNote').textContent, /unavailable/);
  h.queue[0] = h.done;
  await run;
  assert.equal(h.$('genProgressLabel').textContent, 'Your report is ready.');
});

test('completion wins over a challenge input in the same turn', async () => {
  const h = makeHost([running]);
  h.ctx.window.PocketUniverse = loadScene();
  const run = h.ctx.executeRender('generate');
  await flush(); await flush(); await flush();
  await h.$('universeOpen').onclick();
  const root = h.$('universeRoot');
  find(root, '30 s align rings').onclick();
  const stale = find(root, 'Turn ring 1'), frames = [...h.stats.frames.values()];
  h.queue[0] = h.done;
  await run;
  stale.onclick(); frames.forEach(f => f(99999));
  assert.equal(root.children.length + h.stats.frames.size, 0);
  assert.equal(h.doc.activeElement, h.$('downloadPdfBtn'));
});

test('lost status keeps the last confirmed stage; expired session ends the scene', async () => {
  const h = makeHost([running]);
  const run = h.ctx.executeRender('generate');
  await flush(); await flush(); await flush();
  let status = 503;
  h.ctx.fetch = async url => ({ ok: false, status, url });
  h.queue[0] = { detail: 'Session expired.' };
  await flush(); await flush();
  assert.match(h.$('formStatusText').textContent, /Last confirmed stage: Finding sources/);
  status = 401;
  await run;
  assert.equal(h.$('formStatusText').textContent, 'Session expired.');
  assert.ok(h.hidden('universeHost'));
});

async function startedHost() {
  const h = makeHost([running]);
  h.calls = [];
  h.ctx.fetch = async (url, o) => { h.calls.push(url); return { ok: true, url, o }; };
  h.shown = 0;
  h.ctx.displayRenderedPDF = () => { h.shown++; h.ctx.sceneAtDisplay = h.$('universeRoot').children.length; };
  h.run = h.ctx.executeRender('generate');
  await flush(); await flush(); await flush();
  return h;
}

function assertSettled(h, calls) {
  assert.equal(h.shown, 1);
  assert.equal(h.calls.length, calls, 'no request after completion');
  assert.equal(h.calls.filter(u => u.endsWith('/start')).length, 1);
  assert.equal(h.ctx.renderOp, null);
  assert.equal(h.ctx.renderBundle, h.done.result);
  assert.ok(h.hidden('universeHost') && h.hidden('universePanel'));
  assert.ok(!h.$('pdfStage').classList.contains('universe-open'));
  assert.equal(h.$('universeRoot').children.length, 0);
  assert.equal(h.$('universeNote').textContent, '');
  assert.equal(h.$('genProgressLabel').textContent, 'Your report is ready.');
  assert.equal(h.stats.listeners + h.stats.observers + h.stats.frames.size, 0);
}

test('a module load that settles after completion changes nothing', async () => {
  for (const outcome of ['load', 'error']) {
    for (const focused of ['universeOpen', 'fTopicInput']) {
      const h = await startedHost();
      h.$(focused).focus();
      const staleOpen = h.$('universeOpen').onclick;
      const opening = staleOpen();
      await staleOpen();
      assert.equal(h.doc.head.children.length, 1, 'a second click shares the pending load');
      h.queue[0] = h.done;
      await h.run; // Rendering never waits for the pending module.
      const calls = h.calls.length;
      const expected = h.$(focused === 'universeOpen' ? 'downloadPdfBtn' : focused);
      assert.equal(h.doc.activeElement, expected);
      let mounted = 0;
      if (outcome === 'load') h.ctx.window.PocketUniverse = { mount() { mounted++; } };
      h.doc.head.children[0][outcome === 'load' ? 'onload' : 'onerror']();
      await opening; await staleOpen();
      await flush(); await flush();
      assert.equal(mounted, 0);
      assert.equal(h.doc.activeElement, expected);
      assert.equal(h.$('universeOpen').hasAttribute('aria-busy'), false);
      assertSettled(h, calls);
    }
  }
});

test('a late load from an earlier job serves only the job that asked again', async () => {
  for (const askAgain of [false, true]) {
    const h = await startedHost();
    const first = h.$('universeOpen').onclick();
    h.queue[0] = h.done;
    await h.run;
    h.queue[0] = running;
    const next = h.ctx.executeRender('generate');
    await flush(); await flush(); await flush();
    const second = askAgain ? h.$('universeOpen').onclick() : null;
    assert.equal(h.doc.head.children.length, 1);
    let mounted = 0;
    const api = loadScene();
    h.ctx.window.PocketUniverse = { mount: (...a) => { mounted++; return api.mount(...a); } };
    h.doc.head.children[0].onload();
    await first; await second;
    assert.equal(mounted, askAgain ? 1 : 0);
    assert.equal(h.hidden('universePanel'), !askAgain);
    h.queue[0] = h.done;
    await next;
    assert.equal(h.stats.listeners + h.stats.observers + h.stats.frames.size, 0);
  }
});

test('completion during an active drag releases capture in every mode', async () => {
  const modes = [[], ['Gravity'], ['Stars'], ['Align rings'], ['Gravity', 'Flyby'], ['30 s align rings']];
  for (const reduced of [false, true]) {
    for (const path of modes) {
      const h = await startedHost();
      h.media.matches = reduced;
      h.ctx.window.PocketUniverse = loadScene();
      await h.$('universeOpen').onclick();
      const root = h.$('universeRoot');
      for (const name of path) find(root, name).onclick();
      const cv = root.children[0];
      const captured = new Set();
      cv.setPointerCapture = id => captured.add(id);
      cv.releasePointerCapture = id => { captured.delete(id); cv.fire('lostpointercapture', { pointerId: id }); };
      cv.focus();
      const at = { pointerId: 4, button: 0, clientX: 230, clientY: 130, pointerType: reduced ? 'touch' : 'mouse' };
      cv.fire('pointerdown', at);
      cv.fire('pointermove', { ...at, clientX: 170, clientY: 160 });
      assert.ok(captured.has(4));
      const late = ['pointermove', 'pointerup', 'pointercancel', 'lostpointercapture'].flatMap(t => [...cv.handlers[t]]);
      h.queue[0] = h.done;
      await h.run;
      const calls = h.calls.length;
      assert.equal(captured.size, 0);
      assert.equal(h.ctx.sceneAtDisplay, 0);
      assert.equal(h.doc.activeElement, h.$('downloadPdfBtn'));
      h.stats.failDraw = true;
      for (const f of late) f({ ...at, preventDefault() {} });
      assert.equal(cv.width, 0);
      assert.equal(h.doc.activeElement, h.$('downloadPdfBtn'));
      assertSettled(h, calls);
    }
  }
});

test('a scene that throws on teardown cannot block downloads', async () => {
  const h = await startedHost();
  h.ctx.window.PocketUniverse = { mount: root => { root.append(h.doc.createElement()); return { destroy() { throw new Error('x'); } }; } };
  await h.$('universeOpen').onclick();
  h.queue[0] = h.done;
  await h.run;
  assert.equal(h.ctx.sceneAtDisplay, 0);
  assertSettled(h, h.calls.length);
});

test('a replaced or expired report offers a rerender without new generation', async () => {
  const h = makeHost([{ status: 'error', statusCode: 409, detail: 'This report was replaced or has expired.' }]);
  h.ctx.currentBundle.draft.reportPlan = {};
  h.ctx.fetch = async (url, o) => ({ ok: !url.endsWith('/d1'), url, o });
  await h.ctx.executeRender('generate', { jobId: 'j1' });
  assert.equal(h.ctx.resume.action, 'rerender');
  assert.equal(h.ctx.resume.jobId, undefined);
});
