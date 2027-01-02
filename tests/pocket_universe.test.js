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
    if (kind === 'draw') { h.stats.failDraw = true; h.stats.run(100); h.stats.run(200); }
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
});
