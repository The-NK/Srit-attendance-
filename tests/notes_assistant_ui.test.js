const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');

function setup(file) {
  const elements = new Map();
  function element(id) {
    if (!elements.has(id)) {
      const classes = new Set();
      elements.set(id, {
        id, value: '', textContent: '', innerHTML: '', disabled: false, checked: false,
        files: [], scrollTop: 0, scrollHeight: 0, isConnected: true,
        classList: {
          add: (c) => classes.add(c),
          remove: (c) => classes.delete(c),
          contains: (c) => classes.has(c),
          toggle: (c, force) => {
            const on = force === undefined ? !classes.has(c) : force;
            if (on) classes.add(c); else classes.delete(c);
            return on;
          },
        },
        setAttribute() {},
        getAttribute() { return null; },
        addEventListener() {},
        querySelector() { return null; },
        querySelectorAll() { return []; },
        focus() {},
        reset() {},
      });
    }
    return elements.get(id);
  }
  const requests = [];
  const xhrs = [];
  class XHR {
    constructor() { this.upload = {}; xhrs.push(this); }
    open(method, url) { this.method = method; this.url = url; }
    send(body) { this.body = body; }
    abort() { if (this.onabort) this.onabort(); }
    respond(status, data) {
      this.status = status;
      this.responseText = JSON.stringify(data);
      this.onload();
    }
  }
  const ctx = {
    window: { SRITTools: { escapeHtml: (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    })[c]), me: null } },
    document: { getElementById: element, addEventListener() {}, querySelectorAll() { return []; } },
    URLSearchParams, AbortController, XMLHttpRequest: XHR,
    FormData: class { constructor() { this.entries = []; } append(k, v) { this.entries.push([k, v]); } },
    setTimeout, clearTimeout, confirm: () => true,
    fetch: (url, options = {}) => new Promise((resolve, reject) => requests.push({ url, options, resolve, reject })),
    console,
  };
  ctx.window.addEventListener = () => {};
  vm.runInNewContext(fs.readFileSync(file, 'utf8'), ctx);
  const reply = (request, data, status = 200) => request.resolve({
    ok: status >= 200 && status < 300, status, json: async () => data,
  });
  return { ctx, element, requests, xhrs, reply };
}

const tick = () => new Promise((resolve) => setImmediate(resolve));

test('notes ignore stale search responses even when a request ignores cancellation', async () => {
  const s = setup('static/tools/notes.js');
  const app = s.ctx.window.NotesApp;
  s.element('fNoteSearch').value = 'old';
  const first = app.loadNotes();
  s.element('fNoteSearch').value = 'new';
  const second = app.loadNotes();
  s.reply(s.requests[1], { notes: [] });
  await second;
  s.reply(s.requests[0], { notes: [{ id: 'old', title: 'Old result' }] });
  await first;
  assert.equal(app.notes.length, 0);
  assert.match(s.element('notesListContainer').innerHTML, /No matching notes yet/);
});

test('notes upload reports progress, preserves failed form, and supports retry and cancellation', async () => {
  const s = setup('static/tools/notes.js');
  const app = s.ctx.window.NotesApp;
  s.element('upFile').files = [{ name: 'lesson.txt', size: 12 }];
  s.element('upTitle').value = 'Lesson notes';
  s.element('upSubject').value = 'Operating Systems';
  s.element('upBranch').value = 'CSE';
  s.element('upSemester').value = '3-1';

  let pending = app.submitUpload();
  s.xhrs[0].upload.onprogress({ lengthComputable: true, loaded: 5, total: 10 });
  assert.equal(s.element('upProgress').value, 50);
  s.xhrs[0].respond(503, { detail: 'Storage unavailable' });
  await pending;
  assert.equal(s.element('upTitle').value, 'Lesson notes');
  assert.match(s.element('uploadErrorBox').textContent, /Storage unavailable/);
  assert.equal(s.element('retryUploadBtn').classList.contains('hidden'), false);

  pending = app.submitUpload();
  app.cancelUpload();
  await pending;
  assert.match(s.element('uploadErrorBox').textContent, /cancelled/);
  assert.equal(s.element('upFile').files.length, 1);

  pending = app.submitUpload();
  s.xhrs[2].respond(201, { ok: true, id: 'abc' });
  await tick();
  assert.equal(s.requests.length, 1);
  s.reply(s.requests[0], { notes: [] });
  await pending;
  assert.match(s.element('notesSuccessBox').textContent, /uploaded successfully/);
});

test('assistant clearing discards an in-flight response and failed clearing keeps history', async () => {
  const s = setup('static/tools/assistant.js');
  const app = s.ctx.window.AssistantApp;
  app.clearVersion = 0;
  s.element('chatInput').value = 'Explain trees';
  const sending = app.sendMessage();
  const clearing = app.clearChat();
  s.reply(s.requests[1], { ok: true, clearVersion: 1 });
  await clearing;
  s.reply(s.requests[0], { ok: true, reply: 'Late answer', sources: [], aiUsed: true });
  await sending;
  assert.equal(app.messages.length, 0);

  app.messages = [{ role: 'user', content: 'Keep me' }];
  const failed = app.clearChat();
  s.reply(s.requests[2], { detail: 'Database unavailable' }, 503);
  await tick();
  s.reply(s.requests[3], { messages: app.messages, clearVersion: 1 });
  await failed;
  assert.equal(app.messages.length, 1);
  assert.match(s.element('assistantAlertBox').textContent, /Database unavailable/);
});

test('assistant labels generated and official content separately', () => {
  const s = setup('static/tools/assistant.js');
  const app = s.ctx.window.AssistantApp;
  app.messages = [
    { role: 'assistant', content: '<script>alert(1)</script>', contentType: 'ai_generated',
      sources: [{ title: 'Exam circular', officialSource: 'SRIT', noticeDate: '2026-12-01', body: 'Original notice' }] },
    { role: 'assistant', content: 'Original notice', contentType: 'official_notice', sources: [] },
  ];
  app.renderMessages();
  const html = s.element('chatMessages').innerHTML;
  assert.match(html, /AI-generated answer/);
  assert.match(html, /Official notice: Exam circular/);
  assert.match(html, /Official SRIT notice/);
  assert.doesNotMatch(html, /<script>/);
});
