const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const source = require('fs').readFileSync('static/tools/assignments.js', 'utf8');

function setup() {
  const requests = [];
  const elements = new Map();
  const op = { draftId: 'draft1', jobId: 'job1', controller: new AbortController(), stopped: false };
  const ctx = {
    renderOp: op, renderVersion: 0, renderBundle: {}, pendingStops: Promise.resolve(),
    document: { fullscreenElement: null },
    $: id => {
      if (!elements.has(id)) elements.set(id, {
        classList: { add() {}, remove() {}, toggle() {} },
        replaceChildren() {}, setAttribute() {},
      });
      return elements.get(id);
    },
    setGenProgress() {}, showResume() {},
    fetch: async (url, options) => { requests.push([url, options.method]); },
  };
  const start = source.indexOf('  function cancelServerJob');
  const end = source.indexOf('  function updateStyleUI');
  vm.runInNewContext(source.slice(start, end), ctx);
  return { ctx, op, requests };
}

test('clearing the previous preview keeps the newly started generation active', () => {
  const { ctx, op, requests } = setup();
  ctx.invalidatePreview('', { keepOperation: true });
  assert.equal(ctx.renderOp, op);
  assert.equal(op.stopped, false);
  assert.equal(op.controller.signal.aborted, false);
  assert.equal(requests.length, 0);
});

test('editing cancels generation while switching drafts detaches from it', () => {
  const edited = setup();
  edited.ctx.invalidatePreview('Edited');
  assert.equal(edited.ctx.renderOp, null);
  assert.equal(edited.op.controller.signal.aborted, true);
  assert.equal(edited.requests.length, 1);
  assert.equal(edited.requests[0][1], 'DELETE');

  const switched = setup();
  switched.ctx.invalidatePreview('', { detach: true });
  assert.equal(switched.ctx.renderOp, null);
  assert.equal(switched.requests.length, 0);
});

async function completedFailure(code, status) {
  const title = {};
  const ctx = {
    renderOp: null, currentBundle: { id: 'draft1', draft: { contentSource: 'ai' } },
    AbortController, pendingStops: Promise.resolve(), saves: Promise.resolve(),
    setGlobalAlert: message => { ctx.alert = message; },
    showResume: request => { ctx.resume = request; },
    setRenderBusy: busy => { ctx.busy = busy; },
    progressUpdate() {}, invalidatePreview() {}, setFormStatus(message) { ctx.form = message; }, cloneDraft: value => ({ ...value }),
    $: id => id === 'pdfEmptyTitle' ? title : {},
    fetch: async () => ({ ok: true }),
    parseJsonSafe: async () => ({
      status: 'error', statusCode: status, detail: 'Specific guidance.', error: { code },
    }),
  };
  vm.runInNewContext(
    source.slice(source.indexOf('  function errorMessage'), source.indexOf('  function progressUpdate'))
      + source.slice(source.indexOf('  async function executeRender'), source.indexOf('  window.AssignmentsApp =')),
    ctx,
  );
  await ctx.executeRender('generate', { jobId: 'job1' });
  assert.equal(ctx.form, 'Specific guidance.');
  assert.equal(ctx.alert, code === 'ACADEMIC_VERIFICATION_INCOMPLETE' ? 'Specific guidance.' : '');
  assert.equal(ctx.busy, false);
  return { title, resume: ctx.resume };
}

test('missing experiment evidence gives guidance and can resume saved generation', async () => {
  const { title, resume } = await completedFailure('MEASUREMENT_EVIDENCE_REQUIRED', 422);
  assert.equal(title.textContent, 'Generated measurement needs another check');
  assert.equal(resume.draftId, 'draft1');
  assert.equal(resume.action, 'generate');
});

test('interrupted provider jobs remain resumable', async () => {
  const { resume } = await completedFailure('ACADEMIC_VERIFICATION_INCOMPLETE', 503);
  assert.equal(resume.draftId, 'draft1');
  assert.equal(resume.action, 'generate');
});

test('unresolved generated performance evidence can resume without editing the form', async () => {
  const { title, resume } = await completedFailure('PERFORMANCE_EVIDENCE_REQUIRED', 422);
  assert.equal(title.textContent, 'Generated performance claim needs another check');
  assert.equal(resume.draftId, 'draft1');
  assert.equal(resume.action, 'generate');
});

test('edited performance claims still ask the student to check their own edit', async () => {
  const title = {};
  const ctx = {
    renderOp: null, currentBundle: { id: 'draft1', draft: { contentSource: 'ai' } },
    AbortController, pendingStops: Promise.resolve(), saves: Promise.resolve(),
    setGlobalAlert() {}, showResume: request => { ctx.resume = request; },
    setRenderBusy() {}, progressUpdate() {}, invalidatePreview() {},
    setFormStatus(message) { ctx.form = message; }, cloneDraft: value => ({ ...value }),
    $: id => id === 'pdfEmptyTitle' ? title : {},
    fetch: async () => ({ ok: true }),
    parseJsonSafe: async () => ({
      status: 'error', statusCode: 422, detail: 'Check the edited claim.',
      error: { code: 'PERFORMANCE_EVIDENCE_REQUIRED' },
    }),
  };
  vm.runInNewContext(
    source.slice(source.indexOf('  function errorMessage'), source.indexOf('  function progressUpdate'))
      + source.slice(source.indexOf('  async function executeRender'), source.indexOf('  window.AssignmentsApp =')),
    ctx,
  );
  await ctx.executeRender('rerender', { jobId: 'job1' });
  assert.equal(title.textContent, 'Check the edited performance claim');
  assert.equal(ctx.resume, null);
});

test('generated code can be resumed without asking the student to edit it', async () => {
  const { title, resume } = await completedFailure('GENERATED_CODE_REPAIR_INCOMPLETE', 503);
  assert.equal(title.textContent, 'Code example needs another check');
  assert.equal(resume.action, 'generate');
  assert.equal(resume.draftId, 'draft1');
});
