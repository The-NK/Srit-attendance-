(() => {
  const esc = (s) => window.SRITTools.escapeHtml(s);
  const $ = (id) => document.getElementById(id);
  const clone = (v) => JSON.parse(JSON.stringify(v));
  const FORM_FIELDS = ['fPptTopic', 'fPptCourse', 'fPptDept', 'fPptPresenter', 'fPptRoll',
    'fSlideCount', 'fSimplicity', 'fTone', 'fPptNotes', 'fPptReferences', 'fSeminarDraft'];

  function errorMessage(data, fallback) {
    const d = data && data.detail;
    if (typeof d === 'string') return d;
    if (Array.isArray(d)) return d.map((x) => x.msg || 'Invalid field').join(' ');
    if (d && d.message) return d.message;
    return fallback;
  }

  async function readJson(res, fallback) {
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(errorMessage(data, fallback));
      err.status = res.status;
      err.code = data && data.detail && data.detail.code;
      throw err;
    }
    return data;
  }

  function requestId() {
    if (window.crypto && typeof window.crypto.randomUUID === 'function') return window.crypto.randomUUID();
    return 'ppt-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 12);
  }

  const jsonOptions = (method, body, signal) => ({
    method, credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body), signal,
  });

  const lines = (text) => text.split('\n').map((x) => x.trim()).filter(Boolean);
  const num = (v) => Number(v) * 72;
  const fmt = (v) => Number.isInteger(Number(v)) ? String(v) : String(Number(Number(v).toFixed(3)));

  function chartSvg(e) {
    const c = e.chart;
    const x = num(e.x), y = num(e.y), w = num(e.w), h = num(e.h);
    const colors = e.colors;
    const series = c.series;
    let out = '';
    const label = (tx, ty, value, anchor = 'middle', size = 11, color = e.ink) =>
      `<text x="${tx}" y="${ty}" text-anchor="${anchor}" font-family="Calibri, Carlito, sans-serif" font-size="${size}" fill="${esc(color)}">${esc(value)}</text>`;

    if (c.type === 'pie') {
      const vals = series[0].values;
      const total = vals.reduce((a, b) => a + b, 0);
      const r = Math.max(10, Math.min(w * .29, h * .43));
      const cx = x + w * .34, cy = y + h / 2;
      let angle = -Math.PI / 2;
      vals.forEach((v, i) => {
        const next = angle + (v / total) * Math.PI * 2;
        const color = colors[i % colors.length];
        if (v === total) {
          out += `<circle cx="${cx}" cy="${cy}" r="${r}" fill="${color}"/>`;
        } else if (v > 0) {
          const x1 = cx + r * Math.cos(angle), y1 = cy + r * Math.sin(angle);
          const x2 = cx + r * Math.cos(next), y2 = cy + r * Math.sin(next);
          out += `<path d="M ${cx} ${cy} L ${x1} ${y1} A ${r} ${r} 0 ${v / total > .5 ? 1 : 0} 1 ${x2} ${y2} Z" fill="${color}" stroke="${e.card}"/>`;
        }
        const ly = y + 18 + i * Math.min(22, (h - 20) / vals.length);
        out += `<rect x="${x + w * .67}" y="${ly - 9}" width="10" height="10" fill="${color}"/>`;
        out += label(x + w * .67 + 16, ly, `${c.categories[i]} (${fmt(v)})`, 'start', 10);
        angle = next;
      });
      return `<g role="img" aria-label="${esc(c.title)}">${out}</g>`;
    }

    const all = series.flatMap((s) => s.values);
    let min = Math.min(0, ...all), max = Math.max(0, ...all);
    if (max === min) max = min + 1;
    const padding = (max - min) * .12;
    max += padding;
    if (min < 0) min -= padding;
    const legend = series.length > 1 ? 24 : 0;
    const horizontal = c.type === 'bar';
    const left = x + (horizontal ? 90 : 52);
    const right = x + w - 18;
    const top = y + 14;
    const bottom = y + h - (horizontal ? 30 : 48) - legend;
    const pw = Math.max(1, right - left), ph = Math.max(1, bottom - top);
    const sy = (v) => bottom - (v - min) / (max - min) * ph;
    const sx = (v) => left + (v - min) / (max - min) * pw;

    for (let i = 0; i <= 4; i++) {
      const v = min + (max - min) * i / 4;
      if (horizontal) {
        out += `<line x1="${sx(v)}" x2="${sx(v)}" y1="${top}" y2="${bottom}" stroke="${e.muted}" stroke-opacity=".22"/>`;
        out += label(sx(v), bottom + 16, fmt(v), 'middle', 10, e.muted);
      } else {
        out += `<line x1="${left}" x2="${right}" y1="${sy(v)}" y2="${sy(v)}" stroke="${e.muted}" stroke-opacity=".22"/>`;
        out += label(left - 7, sy(v) + 3, fmt(v), 'end', 10, e.muted);
      }
    }
    const n = c.categories.length;
    c.categories.forEach((cat, i) => {
      if (horizontal) {
        const cy = top + (i + .5) * ph / n;
        out += label(left - 8, cy + 3, cat, 'end', 10);
      } else {
        const cx = left + (i + .5) * pw / n;
        out += label(cx, bottom + 17, cat, 'middle', n > 6 ? 9 : 10);
      }
    });

    series.forEach((s, si) => {
      const color = colors[si % colors.length];
      const points = [];
      s.values.forEach((v, i) => {
        if (horizontal) {
          const band = ph / n;
          const bh = band * .68 / series.length;
          const by = top + i * band + band * .16 + si * bh;
          out += `<rect x="${Math.min(sx(0), sx(v))}" y="${by}" width="${Math.abs(sx(v) - sx(0))}" height="${bh}" fill="${color}"><title>${esc(s.name)}: ${esc(fmt(v))}</title></rect>`;
          if (series.length === 1) out += label(sx(v) + (v >= 0 ? 4 : -4), by + bh / 2 + 3, fmt(v), v >= 0 ? 'start' : 'end', 10);
        } else if (c.type === 'line') {
          points.push([left + (i + .5) * pw / n, sy(v)]);
        } else {
          const band = pw / n;
          const bw = band * .68 / series.length;
          const bx = left + i * band + band * .16 + si * bw;
          out += `<rect x="${bx}" y="${Math.min(sy(0), sy(v))}" width="${bw}" height="${Math.abs(sy(v) - sy(0))}" fill="${color}"><title>${esc(s.name)}: ${esc(fmt(v))}</title></rect>`;
          if (series.length === 1) out += label(bx + bw / 2, sy(v) + (v >= 0 ? -5 : 12), fmt(v), 'middle', 10);
        }
      });
      if (c.type === 'line') {
        out += `<polyline points="${points.map((p) => p.join(',')).join(' ')}" fill="none" stroke="${color}" stroke-width="2.5"/>`;
        points.forEach((p, i) => {
          out += `<circle cx="${p[0]}" cy="${p[1]}" r="3.5" fill="${color}"><title>${esc(c.categories[i])}: ${esc(fmt(s.values[i]))}</title></circle>`;
        });
      }
      if (series.length > 1) {
        const lx = left + si * pw / series.length;
        out += `<rect x="${lx}" y="${y + h - 14}" width="10" height="10" fill="${color}"/>`;
        out += label(lx + 15, y + h - 5, s.name, 'start', 10);
      }
    });
    if (c.unit) {
      out += `<text transform="translate(${x + 12},${top + ph / 2}) rotate(-90)" text-anchor="middle" font-family="Calibri, Carlito, sans-serif" font-size="11" fill="${esc(e.ink)}">${esc(c.unit)}</text>`;
    }
    return `<g role="img" aria-label="${esc(c.title)}">${out}</g>`;
  }

  function previewColors(data) {
    const result = clone(data);
    const colorKeys = new Set(['background', 'fill', 'line', 'color', 'ink', 'muted', 'card']);
    const hex = (v) => typeof v === 'string' && /^[0-9a-f]{6}$/i.test(v) ? '#' + v : v;
    result.scene.background = hex(result.scene.background);
    result.scene.elements.forEach((e) => {
      Object.keys(e).forEach((k) => {
        if (colorKeys.has(k)) e[k] = hex(e[k]);
      });
      if (e.colors) {
        if (Array.isArray(e.colors)) e.colors = e.colors.map(hex);
        else Object.keys(e.colors).forEach((k) => { e.colors[k] = hex(e.colors[k]); });
      }
      (e.paragraphs || []).forEach((p) => { p.color = hex(p.color); });
    });
    return result;
  }

  function sceneSvg(data) {
    data = previewColors(data);
    const scene = data.scene;
    const marker = 'ppt-arrow-' + (++window.PptApp.previewMarker);
    let out = `<svg xmlns="http://www.w3.org/2000/svg" class="ppt-scene" viewBox="0 0 ${num(data.width)} ${num(data.height)}" role="img" aria-label="${esc(scene.title)}">`;
    out += `<defs><marker id="${marker}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="context-stroke"/></marker></defs>`;
    out += `<rect width="100%" height="100%" fill="${esc(scene.background)}"/>`;
    scene.elements.forEach((e, i) => {
      const x = num(e.x), y = num(e.y), w = num(e.w), h = num(e.h);
      if (e.kind === 'shape') {
        const radius = e.shape === 'round' ? Math.min(w, h) * .06 : 0;
        out += `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${radius}" fill="${esc(e.fill)}" stroke="${esc(e.line || 'none')}" stroke-width=".8"/>`;
      } else if (e.kind === 'line') {
        const id = `${marker}-${i}`;
        if (e.arrow) out += `<defs><marker id="${id}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M 0 0 L 10 5 L 0 10 z" fill="${esc(e.color)}"/></marker></defs>`;
        out += `<line x1="${num(e.x1)}" y1="${num(e.y1)}" x2="${num(e.x2)}" y2="${num(e.y2)}" stroke="${esc(e.color)}" stroke-width="${e.width}" ${e.arrow ? `marker-end="url(#${id})"` : ''}/>`;
      } else if (e.kind === 'text') {
        let height = 0;
        e.paragraphs.forEach((p, pi) => {
          height += p.lines.length * p.size * 1.2;
          if (pi < e.paragraphs.length - 1) height += p.after || 0;
        });
        let cy = y + (e.anchor === 'middle' ? (h - height) / 2 : e.anchor === 'bottom' ? h - height : 0);
        out += `<g data-role="${esc(e.role)}">`;
        e.paragraphs.forEach((p) => {
          const indent = p.bullet ? num(.28) : 0;
          const anchor = p.align === 'center' ? 'middle' : p.align === 'right' ? 'end' : 'start';
          const tx = p.align === 'center' ? x + w / 2 : p.align === 'right' ? x + w : x + indent;
          p.lines.forEach((line, li) => {
            const baseline = cy + p.size * .95;
            if (p.bullet && li === 0) {
              out += `<text x="${x}" y="${baseline}" font-family="Calibri, Carlito, sans-serif" font-size="${p.size}" fill="${esc(p.color)}">•</text>`;
            }
            out += `<text x="${tx}" y="${baseline}" text-anchor="${anchor}" font-family="Calibri, Carlito, sans-serif" font-size="${p.size}" font-weight="${p.bold ? 700 : 400}" fill="${esc(p.color)}">${esc(line)}</text>`;
            cy += p.size * 1.2;
          });
          cy += p.after || 0;
        });
        out += '</g>';
      } else if (e.kind === 'image') {
        out += `<image href="${esc(e.data)}" x="${x}" y="${y}" width="${w}" height="${h}" preserveAspectRatio="xMidYMid meet"><title>${esc(e.alt)}</title></image>`;
      } else if (e.kind === 'table') {
        let cy = y;
        e.rows.forEach((row, r) => {
          let cx = x;
          const rh = num(e.heights[r]);
          row.forEach((cell, col) => {
            const cw = num(e.widths[col]);
            const c = e.colors;
            out += `<rect x="${cx}" y="${cy}" width="${cw}" height="${rh}" fill="${r === 0 ? c.primary : (r % 2 ? c.card : c.soft)}" stroke="${c.border}" stroke-width=".5"/>`;
            // Server supplies the same wrapped cell lines used to measure the exported table.
            const wrapped = e.cellLines[r][col];
            let ty = cy + (rh - wrapped.length * e.size * 1.2) / 2 + e.size * .95;
            wrapped.forEach((line) => {
              out += `<text x="${cx + num(.12)}" y="${ty}" font-family="Calibri, Carlito, sans-serif" font-size="${e.size}" font-weight="${r === 0 ? 700 : 400}" fill="${r === 0 ? c.on_primary : c.ink}">${esc(line)}</text>`;
              ty += e.size * 1.2;
            });
            cx += cw;
          });
          cy += rh;
        });
      } else if (e.kind === 'chart') {
        out += chartSvg(e);
      }
    });
    return out + '</svg>';
  }

  window.PptApp = {
    sourceMode: 'topic',
    theme: 'cobalt',
    currentDeckId: null,
    currentDeck: null,
    revision: null,
    selectedIndex: 0,
    seminarDrafts: [],
    dirty: false,
    busy: false,
    operation: null,
    previewSequence: 0,
    previewMarker: 0,
    previewTimer: null,
    previewController: null,
    storageKey: null,
    seminarSequence: 0,

    async init() {
      // Establish one guest session before the shared header requests account information.
      try {
        const session = await readJson(await fetch('/api/tools/ppt/session', { credentials: 'same-origin', cache: 'no-store' }), 'Could not open session.');
        this.storageKey = 'srit_tools_ppt_draft_' + session.scope;
      } catch (e) {
        this.showAlert('Browser draft recovery is unavailable. Save your presentation regularly.');
      }
      window.SRITTools.mountHeader('ppt');
      await this.loadSeminarDrafts();

      const restored = this.restoreDraft();
      const params = new URLSearchParams(window.location.search);
      const draftId = params.get('draftId');
      if (draftId && (!restored || confirm('Open the selected Seminar draft? Cancel to keep your recovered presentation draft.'))) {
        if (restored) this.discardLocalDraft();
        this.setSourceMode('seminar');
        const sel = $('fSeminarDraft');
        if (sel) {
          sel.value = draftId;
          await this.onSeminarDraftChange(draftId);
        }
      }

      FORM_FIELDS.forEach((id) => {
        const el = $(id);
        if (!el) return;
        el.addEventListener('input', () => this.persistDraft());
        el.addEventListener('change', () => this.persistDraft());
      });
      window.addEventListener('beforeunload', (ev) => {
        this.persistDraft();
        if (this.dirty || this.busy) {
          ev.preventDefault();
          ev.returnValue = '';
        }
      });
      window.SRITTools.onIdentityChange = async () => {
        if (!this.storageKey) return;
        try {
          const res = await fetch('/api/tools/ppt/session', { credentials: 'same-origin', cache: 'no-store' });
          if (!res.ok) return;
          const data = await res.json();
          if ('srit_tools_ppt_draft_' + data.scope !== this.storageKey) {
            this.storageKey = null;
            this.dirty = false;
            this.busy = false;
            window.location.reload();
          }
        } catch (e) {}
      };

      document.addEventListener('keydown', (ev) => {
        if (!this.currentDeck || !this.currentDeck.slides || !this.currentDeck.slides.length) return;
        const tag = (ev.target && ev.target.tagName || '').toLowerCase();
        if (tag === 'input' || tag === 'textarea' || tag === 'select' || ev.target.isContentEditable) return;
        if (ev.key === 'ArrowLeft') { ev.preventDefault(); this.stepSlide(-1); }
        else if (ev.key === 'ArrowRight') { ev.preventDefault(); this.stepSlide(1); }
      });
    },

    persistDraft() {
      if (!this.storageKey) return;
      try {
        const form = {};
        FORM_FIELDS.forEach((id) => { if ($(id)) form[id] = $(id).value; });
        localStorage.setItem(this.storageKey, JSON.stringify({
          version: 1, savedAt: Date.now(), form, sourceMode: this.sourceMode,
          theme: this.theme, currentDeckId: this.currentDeckId, currentDeck: this.currentDeck,
          revision: this.revision, selectedIndex: this.selectedIndex, dirty: this.dirty,
        }));
      } catch (e) {
        this.showNotice('The browser could not preserve this draft locally. Save the presentation to keep your changes.');
      }
    },

    restoreDraft() {
      if (!this.storageKey) return false;
      try {
        const raw = localStorage.getItem(this.storageKey);
        if (!raw) return false;
        const d = JSON.parse(raw);
        if (!d || d.version !== 1) return false;
        FORM_FIELDS.forEach((id) => {
          if ($(id) && d.form && typeof d.form[id] === 'string') $(id).value = d.form[id];
        });
        this.setSourceMode(d.sourceMode === 'seminar' ? 'seminar' : 'topic');
        this.theme = THEMES.includes(d.theme) ? d.theme : 'cobalt';
        this.syncTheme();
        $('slideCountVal').textContent = $('fSlideCount').value;
        if (d.currentDeck && Array.isArray(d.currentDeck.slides)) {
          this.currentDeck = d.currentDeck;
          this.currentDeckId = d.currentDeckId;
          this.revision = d.revision || null;
          this.selectedIndex = Math.max(0, Math.min(d.selectedIndex || 0, d.currentDeck.slides.length - 1));
          this.dirty = !!d.dirty;
          this.renderDeckWorkspace();
        }
        this.showNotice(this.dirty ? 'Recovered your unsaved presentation draft.' : 'Restored your previous presentation workspace.');
        this.setStatus(this.dirty ? 'Unsaved edits' : 'Restored', this.dirty ? 'pill pill-warn' : 'pill');
        return true;
      } catch (e) {
        return false;
      }
    },

    discardLocalDraft() {
      if (this.busy) return;
      this.currentDeck = null;
      this.currentDeckId = null;
      this.revision = null;
      this.dirty = false;
      this.selectedIndex = 0;
      try { if (this.storageKey) localStorage.removeItem(this.storageKey); } catch (e) {}
      this.invalidatePreview();
      this.renderDeckWorkspace();
    },

    setStatus(text, cls = 'pill') {
      const p = $('pptStatusPill');
      if (!p) return;
      p.textContent = text;
      p.className = cls;
    },

    showAlert(msg) {
      const box = $('pptAlertBox');
      if (!msg) { box.classList.add('hidden'); return; }
      box.textContent = typeof msg === 'string' ? msg : 'The operation could not be completed.';
      box.classList.remove('hidden');
    },

    showNotice(msg) {
      const box = $('pptNoticeBox');
      if (!msg) { box.classList.add('hidden'); return; }
      box.textContent = msg;
      box.classList.remove('hidden');
    },

    beginOperation(kind, cancellable = false) {
      if (this.busy) return null;
      this.busy = true;
      const op = { kind, controller: new AbortController(), id: requestId(), cancelled: false };
      this.operation = op;
      this.syncControls();
      if (cancellable) {
        $('cancelPptBtn').classList.remove('hidden');
        if (kind === 'regenerate') $('cancelRegenerateBtn').classList.remove('hidden');
      }
      return op;
    },

    endOperation(op) {
      if (this.operation !== op) return;
      this.operation = null;
      this.busy = false;
      $('cancelPptBtn').classList.add('hidden');
      $('cancelPptBtn').disabled = false;
      $('cancelRegenerateBtn').classList.add('hidden');
      this.syncControls();
      this.persistDraft();
    },

    syncControls() {
      document.querySelectorAll('[data-ppt-action], #generateDeckBtn, #saveDeckBtn, #topExportPptBtn, #mainExportPptBtn').forEach((el) => {
        el.disabled = this.busy;
      });
      const editor = $('slideEditorCard');
      if (editor) {
        editor.querySelectorAll('button, input, textarea, select').forEach((el) => {
          el.disabled = this.busy && el.id !== 'cancelRegenerateBtn';
        });
      }
      const gen = $('generateDeckBtn');
      gen.textContent = this.busy && this.operation && this.operation.kind === 'generate' ? 'Generating...' : 'Generate Presentation';
    },

    async cancelOperation() {
      const op = this.operation;
      if (!op || op.cancelled || !['generate', 'regenerate'].includes(op.kind)) return;
      op.cancelled = true;
      $('cancelPptBtn').disabled = true;
      this.setStatus('Cancelling...', 'pill pill-warn');
      try {
        const data = await readJson(await fetch('/api/tools/ppt/cancel', jsonOptions('POST', { requestId: op.id })), 'Could not cancel generation.');
        op.completedBeforeCancel = !!data.completed;
      } catch (e) {
        op.cancelUnconfirmed = true;
      } finally {
        op.controller.abort();
      }
    },

    setSourceMode(mode) {
      this.sourceMode = mode;
      $('modeTopicBtn').className = mode === 'topic' ? 'btn btn-primary btn-sm' : 'btn btn-secondary btn-sm';
      $('modeSeminarBtn').className = mode === 'seminar' ? 'btn btn-primary btn-sm' : 'btn btn-secondary btn-sm';
      $('seminarDraftWrap').classList.toggle('hidden', mode !== 'seminar');
      this.persistDraft();
    },

    syncTheme() {
      document.querySelectorAll('.theme-chip').forEach((el) => {
        el.classList.toggle('selected', el.getAttribute('data-theme') === this.theme);
      });
    },

    setTheme(theme) {
      if (this.busy || !THEMES.includes(theme)) return;
      this.theme = theme;
      this.syncTheme();
      if (this.currentDeck) {
        this.currentDeck.theme = theme;
        this.markDirty();
        this.renderPreview();
      }
      this.persistDraft();
    },

    markDirty() {
      this.dirty = true;
      this.setStatus('Unsaved edits', 'pill pill-warn');
      this.persistDraft();
    },

    async loadSeminarDrafts() {
      try {
        const res = await fetch('/api/tools/assignments/drafts', { credentials: 'same-origin', cache: 'no-store' });
        if (!res.ok) return;
        const data = await res.json();
        this.seminarDrafts = (data.drafts || []).filter((d) => d.reportType === 'seminar');
        const sel = $('fSeminarDraft');
        if (!sel) return;
        sel.innerHTML = '<option value="">Choose a saved Seminar draft...</option>' +
          this.seminarDrafts.map((d) => `<option value="${esc(d.id)}">${esc(d.title || 'Untitled Seminar')} (${esc(d.academicYear || 'No Year')})</option>`).join('');
      } catch (e) {}
    },

    async onSeminarDraftChange(draftId) {
      const seq = ++this.seminarSequence;
      if (!draftId) return;
      try {
        const res = await fetch(`/api/tools/assignments/drafts/${encodeURIComponent(draftId)}`, {
          credentials: 'same-origin', cache: 'no-store',
        });
        const bundle = await readJson(res, 'Could not load the Seminar draft.');
        if (seq !== this.seminarSequence) return;
        const d = bundle.draft || {};
        if (d.title) $('fPptTopic').value = d.title;
        if (d.courseTitle) $('fPptCourse').value = d.courseTitle;
        if (d.studentName) $('fPptPresenter').value = d.studentName;
        if (d.rollNumber) $('fPptRoll').value = d.rollNumber;
        if (d.department) $('fPptDept').value = d.department;
        this.persistDraft();
      } catch (e) {
        if (seq === this.seminarSequence) this.showAlert(e.message);
      }
    },

    acceptDeck(data) {
      this.currentDeckId = data.id;
      this.currentDeck = data.deck;
      this.revision = data.revision || null;
      this.theme = THEMES.includes(data.deck.theme) ? data.deck.theme : 'cobalt';
      this.syncTheme();
      this.dirty = false;
      this.invalidatePreview();
      this.persistDraft();
    },

    async generateDeck() {
      if (this.busy) return;
      const topic = $('fPptTopic').value.trim();
      const sourceDraftId = this.sourceMode === 'seminar' ? ($('fSeminarDraft').value || null) : null;
      if (!topic && !sourceDraftId) {
        this.showAlert('Please enter a presentation topic or select a saved Seminar draft.');
        return;
      }
      if (this.dirty && !confirm('Generate a new presentation? Your current presentation has unsaved edits. Save it first to keep those edits.')) return;
      this.showAlert('');
      this.showNotice('');
      const op = this.beginOperation('generate', true);
      if (!op) return;
      this.setStatus('Generating...', 'pill pill-accent');
      this.persistDraft();

      try {
        const payload = {
          sourceDraftId, topic,
          courseTitle: $('fPptCourse').value.trim(),
          presenterName: $('fPptPresenter').value.trim(),
          presenterRoll: $('fPptRoll').value.trim().toUpperCase(),
          department: $('fPptDept').value.trim(),
          slideCount: parseInt($('fSlideCount').value, 10) || 8,
          simplicity: $('fSimplicity').value,
          tone: $('fTone').value,
          notes: $('fPptNotes').value.trim(),
          references: lines($('fPptReferences').value),
          theme: this.theme,
          requestId: op.id,
        };
        const res = await fetch('/api/tools/ppt/generate', jsonOptions('POST', payload, op.controller.signal));
        const data = await readJson(res, 'Could not generate presentation.');
        if (op.cancelled) return;
        this.selectedIndex = 0;
        this.acceptDeck(data);
        if (data.notice) this.showNotice(data.notice);
        this.setStatus(`${this.currentDeck.slides.length} slides ready`, 'pill pill-safe');
        this.renderDeckWorkspace();
      } catch (err) {
        this.handleOperationError(err, op);
      } finally {
        this.endOperation(op);
      }
    },

    handleOperationError(err, op) {
      this.persistDraft();
      if (op.cancelled || (err && err.name === 'AbortError')) {
        this.setStatus('Cancelled', 'pill pill-warn');
        if (op.completedBeforeCancel) {
          this.showNotice('The operation finished before cancellation reached the server. The completed presentation is available in My Decks. Your previous workspace is preserved.');
        } else if (op.cancelUnconfirmed) {
          this.showNotice('Cancellation could not be confirmed by the server. Your previous workspace is preserved; check My Decks before retrying.');
        } else {
          this.showNotice('Operation cancelled. Your draft and saved presentation are preserved. Retry with the same settings to resume completed generation work.');
        }
        return;
      }
      this.setStatus(this.dirty ? 'Unsaved edits' : 'Error', 'pill pill-danger');
      this.showAlert(err.message || 'The operation could not be completed.');
    },

    renderDeckWorkspace() {
      const hasDeck = !!(this.currentDeck && Array.isArray(this.currentDeck.slides) && this.currentDeck.slides.length);
      ['slideEditorCard', 'topExportPptBtn', 'mainExportPptBtn', 'previewNavBtns', 'speakerNotesPreview'].forEach((id) => {
        $(id).classList.toggle('hidden', !hasDeck);
      });
      if (!hasDeck) {
        this.invalidatePreview();
        $('slideStageHost').innerHTML = '<div class="ppt-empty">Your editable 16:9 presentation slides will preview here.</div>';
        $('previewSlideMeta').textContent = 'Generate a presentation to preview and export.';
        return;
      }
      const slides = this.currentDeck.slides;
      if (this.selectedIndex >= slides.length) this.selectedIndex = slides.length - 1;
      if (this.selectedIndex < 0) this.selectedIndex = 0;
      $('deckSlideCountBadge').textContent = String(slides.length);
      $('deckTitleInput').value = this.currentDeck.title || '';
      $('slideThumbStrip').innerHTML = slides.map((s, idx) => `
        <button type="button" class="slide-thumb ${idx === this.selectedIndex ? 'active' : ''}" onclick="PptApp.selectSlide(${idx})">
          <span class="mono" style="font-size:0.68rem;color:var(--accent-ink);font-weight:700;">#${idx + 1} · ${esc(s.layout || 'content')}</span>
          <span style="font-size:0.75rem;font-weight:700;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(s.title || 'Untitled')}</span>
        </button>`).join('');
      this.populateEditor();
      this.renderPreview();
      this.syncControls();
    },

    selectSlide(idx) {
      if (!this.currentDeck || idx < 0 || idx >= this.currentDeck.slides.length) return;
      this.selectedIndex = idx;
      this.persistDraft();
      this.renderDeckWorkspace();
    },

    stepSlide(delta) {
      if (!this.currentDeck || !this.currentDeck.slides.length) return;
      this.selectSlide(this.selectedIndex + delta);
    },

    populateEditor() {
      const s = this.currentDeck.slides[this.selectedIndex];
      if (!s) return;
      $('editingSlideLabel').textContent = `Editing Slide ${this.selectedIndex + 1} of ${this.currentDeck.slides.length}`;
      $('edSlideTitle').value = s.title || '';
      $('edSlideSubtitle').value = s.subtitle || '';
      $('edSlideLayout').value = s.layout || 'content';
      $('edSlideBullets').value = (s.bullets || []).join('\n');
      $('edSlideNotes').value = s.speakerNotes || '';
      $('edSlideExample').value = s.example || '';
      $('edSlideCitations').value = (s.citations || []).map((c) => c.url ? `${c.title} | ${c.url}` : c.title).join('\n');

      const isTwoCol = (s.layout || 'content') === 'two_column';
      $('twoColFields').classList.toggle('hidden', !isTwoCol);
      if (isTwoCol) {
        $('edLeftHeading').value = s.leftHeading || '';
        $('edRightHeading').value = s.rightHeading || '';
        $('edLeftBullets').value = (s.leftBullets || []).join('\n');
        $('edRightBullets').value = (s.rightBullets || []).join('\n');
      }
      this.populateVisualEditor();
    },

    populateVisualEditor() {
      const s = this.currentDeck.slides[this.selectedIndex];
      const host = $('visualEditor');
      const layout = s.layout || 'content';
      host.classList.toggle('hidden', !['diagram', 'table', 'chart', 'image'].includes(layout));
      let html = '';
      if (layout === 'diagram') {
        const d = s.diagram || { type: 'flow', title: '', nodes: [] };
        html = `
          <div class="form-grid cols-2">
            <div class="field"><label for="edDiagramType">Diagram type</label>
              <select id="edDiagramType" class="select">${['flow', 'hierarchy', 'cycle', 'timeline', 'blocks'].map((t) => `<option value="${t}" ${d.type === t ? 'selected' : ''}>${t[0].toUpperCase() + t.slice(1)}</option>`).join('')}</select>
            </div>
            <div class="field"><label for="edDiagramTitle">Diagram title</label><input id="edDiagramTitle" class="input" value="${esc(d.title || '')}"></div>
          </div>
          <div class="field"><label for="edDiagramNodes">Diagram nodes (one per line: label | optional description)</label>
            <textarea id="edDiagramNodes" class="textarea" rows="4">${esc((d.nodes || []).map((n) => (n.label || '') + (n.sublabel ? ' | ' + n.sublabel : '')).join('\n'))}</textarea>
          </div>
          <div class="field"><label for="edDiagramEdges">Connections (optional, one per line: 1 -> 2 | optional label)</label>
            <textarea id="edDiagramEdges" class="textarea" rows="2">${esc((d.edges || []).map((e) => {
              const a = d.nodes.findIndex((n) => n.id === e.from) + 1;
              const b = d.nodes.findIndex((n) => n.id === e.to) + 1;
              return `${a} -> ${b}${e.label ? ' | ' + e.label : ''}`;
            }).join('\n'))}</textarea>
          </div>`;
      } else if (layout === 'table') {
        const t = s.table || { headers: [], rows: [] };
        html = `<div class="field"><label for="edTable">Table (one row per line; separate cells with |)</label>
          <textarea id="edTable" class="textarea" rows="5" placeholder="Category | Description">${esc([t.headers || [], ...(t.rows || [])].filter((r) => r.length).map((r) => r.join(' | ')).join('\n'))}</textarea></div>`;
      } else if (layout === 'chart') {
        const c = s.chart || {};
        html = `<div class="field"><label for="edChart">Chart data (JSON)</label>
          <textarea id="edChart" class="textarea mono" rows="10" spellcheck="false">${esc(s.chart ? JSON.stringify(c, null, 2) : '')}</textarea>
          <span class="field-hint">Use your own data with basis "supplied", or an illustrative calculation. Supported types: column, bar, line, pie.</span>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" id="insertChartExample">Insert illustrative chart</button>`;
      } else if (layout === 'image') {
        const im = s.image || {};
        html = `<div class="field"><label for="edImageFile">Upload image (PNG, JPEG, or WebP; up to 2 MB)</label>
            <input type="file" id="edImageFile" class="input" accept="image/png,image/jpeg,image/webp"></div>
          <div class="field"><label for="edImageAlt">Image description</label><input id="edImageAlt" class="input" value="${esc(im.alt || '')}"></div>
          <div class="field"><label for="edImageCaption">Image caption</label><input id="edImageCaption" class="input" value="${esc(im.caption || '')}"></div>
          <div class="field"><label for="edImageCredit">Image credit</label><input id="edImageCredit" class="input" value="${esc(im.credit || '')}"></div>`;
      }
      host.innerHTML = html;
      if (layout === 'diagram' || layout === 'table' || layout === 'chart') {
        host.querySelectorAll('textarea, input, select').forEach((el) => {
          el.addEventListener('input', () => this.updateVisualEditor());
          el.addEventListener('change', () => this.updateVisualEditor());
        });
      }
      if (layout === 'chart') {
        $('insertChartExample').addEventListener('click', () => {
          $('edChart').value = JSON.stringify({
            type: 'line', title: 'Illustrative growth', categories: ['1', '2', '3', '4'],
            unit: '', basis: 'illustrative',
            calculation: { x: [1, 2, 3, 4], formulas: [{ name: 'Output', expression: '2*x' }],
              explanation: 'Hypothetical values calculated as twice the input.' },
          }, null, 2);
          this.updateVisualEditor();
        });
      }
      if (layout === 'image') {
        $('edImageFile').addEventListener('change', (ev) => this.uploadImage(ev.target.files[0]));
        [['edImageAlt', 'alt'], ['edImageCaption', 'caption'], ['edImageCredit', 'credit']].forEach(([id, key]) => {
          $(id).addEventListener('input', () => {
            const slide = this.currentDeck && this.currentDeck.slides[this.selectedIndex];
            if (!slide || !slide.image) return;
            slide.image[key] = $(id).value;
            this.markDirty();
            this.renderPreview();
          });
        });
      }
    },

    updateVisualEditor() {
      if (!this.currentDeck || this.busy) return;
      const s = this.currentDeck.slides[this.selectedIndex];
      try {
        if (s.layout === 'diagram') {
          const nodes = lines($('edDiagramNodes').value).map((line, i) => {
            const parts = line.split('|');
            return { id: `n${i + 1}`, label: parts[0].trim(), sublabel: parts.slice(1).join('|').trim() };
          });
          const d = { type: $('edDiagramType').value, title: $('edDiagramTitle').value.trim(), nodes };
          const edges = lines($('edDiagramEdges').value).map((line) => {
            const m = line.match(/^(\d+)\s*->\s*(\d+)(?:\s*\|\s*(.*))?$/);
            if (!m) throw new Error('Write each diagram connection as 1 -> 2.');
            const a = Number(m[1]), b = Number(m[2]);
            if (!nodes[a - 1] || !nodes[b - 1]) throw new Error('Diagram connection refers to a missing node.');
            return { from: nodes[a - 1].id, to: nodes[b - 1].id, ...(m[3] ? { label: m[3].trim() } : {}) };
          });
          if (edges.length) d.edges = edges;
          s.diagram = d;
        } else if (s.layout === 'table') {
          const rows = lines($('edTable').value).map((line) => line.split('|').map((c) => c.trim()));
          s.table = { headers: rows[0] || [], rows: rows.slice(1) };
        } else if (s.layout === 'chart') {
          const raw = $('edChart').value.trim();
          const chart = raw ? JSON.parse(raw) : null;
          if (!chart || typeof chart !== 'object' || Array.isArray(chart)) throw new Error('Enter a chart object in JSON format.');
          s.chart = chart;
        }
        this.editorError = '';
        this.showAlert('');
      } catch (e) {
        this.editorError = e instanceof SyntaxError ? 'Chart data is not valid JSON.' : e.message;
        this.showAlert(this.editorError);
      }
      // Keep raw editor text in the local draft so invalid intermediate edits survive reload.
      s._editorDraft = this.editorError ? this.captureVisualEditor() : undefined;
      if (!s._editorDraft) delete s._editorDraft;
      this.markDirty();
      this.renderPreview();
    },

    captureVisualEditor() {
      const out = {};
      $('visualEditor').querySelectorAll('textarea, input, select').forEach((el) => {
        if (el.id && el.type !== 'file') out[el.id] = el.value;
      });
      return out;
    },

    async uploadImage(file) {
      if (!file || this.busy || !this.currentDeckId) return;
      if (file.size > 2_000_000) {
        this.showAlert('Upload an image smaller than 2 MB.');
        return;
      }
      const op = this.beginOperation('upload');
      const deckId = this.currentDeckId;
      const index = this.selectedIndex;
      try {
        const data = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(reader.result);
          reader.onerror = () => reject(new Error('Could not read the selected image.'));
          reader.readAsDataURL(file);
        });
        const slide = this.currentDeck.slides[index];
        const result = await readJson(await fetch(`/api/tools/ppt/decks/${encodeURIComponent(deckId)}/images`,
          jsonOptions('POST', {
            data, alt: $('edImageAlt').value.trim() || file.name.slice(0, 200),
            caption: $('edImageCaption').value.trim(), credit: $('edImageCredit').value.trim(),
          })), 'Could not upload image.');
        if (this.currentDeckId !== deckId) return;
        slide.image = result.image;
        delete slide._editorDraft;
        this.markDirty();
        this.showAlert('');
        this.populateEditor();
        this.renderPreview();
      } catch (e) {
        this.showAlert(e.message);
      } finally {
        this.endOperation(op);
      }
    },

    updateSlideField(key, value) {
      if (!this.currentDeck || this.busy) return;
      const s = this.currentDeck.slides[this.selectedIndex];
      s[key] = value;
      if (key === 'layout') {
        delete s._editorDraft;
        if (value === 'two_column' && !(s.leftBullets || []).length && !(s.rightBullets || []).length && (s.bullets || []).length >= 2) {
          const half = Math.ceil(s.bullets.length / 2);
          s.leftBullets = s.bullets.slice(0, half);
          s.rightBullets = s.bullets.slice(half);
          s.bullets = [];
        }
      }
      this.markDirty();
      if (key === 'layout') this.renderDeckWorkspace();
      else {
        if (key === 'title') {
          const thumb = $('slideThumbStrip').children[this.selectedIndex];
          if (thumb && thumb.children[1]) thumb.children[1].textContent = value || 'Untitled';
        }
        this.renderPreview();
      }
    },

    updateSlideBullets(text) {
      this.updateSlideField('bullets', lines(text));
    },

    updateColBullets(key, text) {
      this.updateSlideField(key, lines(text));
    },

    updateCitations(text) {
      const citations = lines(text).map((line) => {
        const sep = line.lastIndexOf(' | ');
        if (sep >= 0) return { title: line.slice(0, sep).trim(), url: line.slice(sep + 3).trim() };
        return { title: line };
      });
      this.updateSlideField('citations', citations);
    },

    updateDeckTitle(value) {
      if (!this.currentDeck || this.busy) return;
      this.currentDeck.title = value;
      this.markDirty();
      this.renderPreview();
    },

    moveSlide(delta) {
      if (this.busy) return;
      const slides = this.currentDeck && this.currentDeck.slides;
      if (!slides) return;
      const target = this.selectedIndex + delta;
      if (target < 0 || target >= slides.length) return;
      [slides[this.selectedIndex], slides[target]] = [slides[target], slides[this.selectedIndex]];
      this.selectedIndex = target;
      this.markDirty();
      this.renderDeckWorkspace();
    },

    addSlide() {
      if (this.busy) return;
      const slides = this.currentDeck && this.currentDeck.slides;
      if (!slides) return;
      if (slides.length >= 20) {
        this.showAlert('Maximum 20 slides per presentation.');
        return;
      }
      const insertAt = Math.max(1, slides.length - 1);
      slides.splice(insertAt, 0, {
        title: `New Slide ${insertAt + 1}`, subtitle: '', layout: 'content',
        bullets: ['Write the main point for this slide.'],
        speakerNotes: '',
      });
      this.selectedIndex = insertAt;
      this.currentDeck.slideCount = slides.length;
      this.markDirty();
      this.renderDeckWorkspace();
    },

    removeCurrentSlide() {
      if (this.busy) return;
      const slides = this.currentDeck && this.currentDeck.slides;
      if (!slides) return;
      if (slides.length <= 4) {
        this.showAlert('Minimum 4 slides required per presentation.');
        return;
      }
      slides.splice(this.selectedIndex, 1);
      this.currentDeck.slideCount = slides.length;
      if (this.selectedIndex >= slides.length) this.selectedIndex = slides.length - 1;
      this.markDirty();
      this.renderDeckWorkspace();
    },

    cleanDeck() {
      const deck = clone(this.currentDeck);
      const invalid = deck.slides.findIndex((s) => s._editorDraft);
      if (invalid >= 0) throw new Error(`Correct the visual content on slide ${invalid + 1} before saving or exporting.`);
      return deck;
    },

    async saveInternal() {
      if (!this.currentDeckId || !this.currentDeck) return false;
      const deckId = this.currentDeckId;
      const deck = this.cleanDeck();
      const snapshot = JSON.stringify(this.currentDeck);
      const res = await fetch(`/api/tools/ppt/decks/${encodeURIComponent(deckId)}`, jsonOptions('PUT', {
        title: deck.title, slideCount: deck.slides.length, simplicity: deck.simplicity,
        tone: deck.tone, theme: deck.theme || this.theme, slides: deck.slides, revision: this.revision,
      }));
      const data = await readJson(res, 'Could not save presentation.');
      if (deckId !== this.currentDeckId) return false;
      if (JSON.stringify(this.currentDeck) === snapshot) {
        this.currentDeck = data.deck;
        this.dirty = false;
      }
      this.revision = data.revision || null;
      this.persistDraft();
      return true;
    },

    async saveDeck(silent = false) {
      if (!this.currentDeckId || !this.currentDeck || this.busy) return false;
      const op = this.beginOperation('save');
      try {
        this.showAlert('');
        const ok = await this.saveInternal();
        if (ok && !silent) {
          this.setStatus(this.dirty ? 'Unsaved edits' : 'Saved', this.dirty ? 'pill pill-warn' : 'pill pill-safe');
          if ($('pptNoticeBox').textContent.startsWith('Recovered your unsaved')) this.showNotice('');
        }
        if (ok) this.renderPreview();
        return ok;
      } catch (err) {
        this.showAlert(err.message);
        this.persistDraft();
        return false;
      } finally {
        this.endOperation(op);
      }
    },

    async regenerateCurrentSlide() {
      if (!this.currentDeckId || this.busy) return;
      const guidance = prompt('Optional guidance for regenerating this slide (for example, "add a concrete example"):');
      if (guidance === null || this.busy) return;
      const op = this.beginOperation('regenerate', true);
      const deckId = this.currentDeckId;
      const index = this.selectedIndex;
      this.showAlert('');
      try {
        if (this.dirty && !(await this.saveInternal())) return;
        if (op.cancelled) return;
        this.setStatus('Regenerating slide...', 'pill pill-accent');
        const res = await fetch(`/api/tools/ppt/decks/${encodeURIComponent(deckId)}/regenerate-slide`,
          jsonOptions('POST', { slideIndex: index, guidance: guidance.trim(), revision: this.revision, requestId: op.id }, op.controller.signal));
        const data = await readJson(res, 'Slide regeneration failed.');
        if (op.cancelled || deckId !== this.currentDeckId) return;
        this.acceptDeck(data);
        this.setStatus(data.aiUsed ? 'Slide regenerated with AI' : 'Slide updated with your guidance', 'pill pill-safe');
        this.renderDeckWorkspace();
      } catch (err) {
        this.handleOperationError(err, op);
      } finally {
        this.endOperation(op);
      }
    },

    invalidatePreview() {
      this.previewSequence++;
      if (this.previewTimer) clearTimeout(this.previewTimer);
      this.previewTimer = null;
      if (this.previewController) this.previewController.abort();
      this.previewController = null;
    },

    renderPreview() {
      const host = $('slideStageHost');
      const deck = this.currentDeck;
      this.invalidatePreview();
      if (!deck || !deck.slides.length) return;
      const seq = this.previewSequence;
      const idx = this.selectedIndex;
      const deckId = this.currentDeckId;
      const s = deck.slides[idx];
      $('previewSlideMeta').textContent = `Slide ${idx + 1} of ${deck.slides.length} · ${deck.simplicity} · ${deck.tone} · ${this.theme}`;
      $('speakerNotesPreviewText').textContent = s.speakerNotes || '(No speaker notes for this slide)';
      host.setAttribute('aria-busy', 'true');
      host.innerHTML = '<div class="slide-stage ppt-preview-message">Updating preview...</div>';
      const snapshot = clone(deck);
      snapshot.slides.forEach((slide) => { delete slide._editorDraft; });

      if (s._editorDraft) {
        host.innerHTML = '<div class="slide-stage ppt-preview-message">Correct the visual content to update this preview.</div>';
        host.setAttribute('aria-busy', 'false');
        return;
      }
      this.previewTimer = setTimeout(async () => {
        const controller = new AbortController();
        this.previewController = controller;
        try {
          const res = await fetch(`/api/tools/ppt/decks/${encodeURIComponent(deckId)}/preview`,
            jsonOptions('POST', { slideIndex: idx, deck: snapshot }, controller.signal));
          const data = await readJson(res, 'Could not render preview.');
          if (seq !== this.previewSequence || deckId !== this.currentDeckId || idx !== this.selectedIndex) return;
          host.innerHTML = `<div class="slide-stage">${sceneSvg(data)}</div>`;
          $('speakerNotesPreviewText').textContent = data.scene.notes || '(No speaker notes for this slide)';
          host.setAttribute('aria-busy', 'false');
        } catch (err) {
          if (seq !== this.previewSequence || err.name === 'AbortError') return;
          host.innerHTML = `<div class="slide-stage ppt-preview-message" role="alert">${esc(err.message)}</div>`;
          host.setAttribute('aria-busy', 'false');
        }
      }, 180);
    },

    async exportPptx() {
      if (!this.currentDeckId || this.busy) return;
      const op = this.beginOperation('export');
      this.showAlert('');
      try {
        if (this.dirty && !(await this.saveInternal())) return;
        this.cleanDeck();
        this.setStatus('Building .pptx...', 'pill pill-accent');
        const query = this.revision ? `?revision=${encodeURIComponent(this.revision)}` : '';
        const res = await fetch(`/api/tools/ppt/decks/${encodeURIComponent(this.currentDeckId)}/export/pptx${query}`, {
          method: 'POST', credentials: 'same-origin',
        });
        if (!res.ok) await readJson(res, 'Could not export PowerPoint.');
        const blob = await res.blob();
        const cd = res.headers.get('Content-Disposition') || '';
        const match = cd.match(/filename="([^"]+)"/);
        const filename = match ? match[1] : 'SRIT_Presentation.pptx';
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1500);
        this.setStatus('Downloaded .pptx', 'pill pill-safe');
      } catch (err) {
        this.setStatus('Export failed', 'pill pill-danger');
        this.showAlert(err.message);
      } finally {
        this.endOperation(op);
      }
    },

    async openDecksModal() {
      const list = $('savedDecksList');
      list.innerHTML = '<div class="field-hint">Loading saved decks...</div>';
      $('savedDecksModal').classList.remove('hidden');
      try {
        const data = await readJson(await fetch('/api/tools/ppt/decks', { credentials: 'same-origin', cache: 'no-store' }), 'Could not load presentations.');
        const decks = data.decks || [];
        if (!decks.length) {
          list.innerHTML = '<div class="field-hint">No saved presentations yet.</div>';
          return;
        }
        list.innerHTML = decks.map((d) => `
          <div class="deck-item">
            <div style="min-width:0;">
              <div style="font-size:0.86rem;font-weight:800;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(d.title)}</div>
              <div style="font-size:0.74rem;color:var(--ink-muted);" class="mono">${d.slideCount} slides · ${esc(d.simplicity)} · ${esc(d.tone)}</div>
            </div>
            <div style="display:flex;gap:6px;flex-shrink:0;">
              <button type="button" class="btn btn-primary btn-sm" data-open-deck="${esc(d.id)}">Open</button>
              <button type="button" class="btn btn-danger-soft btn-sm" data-delete-deck="${esc(d.id)}">Delete</button>
            </div>
          </div>`).join('');
        list.querySelectorAll('[data-open-deck]').forEach((b) => b.addEventListener('click', () => this.loadDeck(b.dataset.openDeck)));
        list.querySelectorAll('[data-delete-deck]').forEach((b) => b.addEventListener('click', () => this.deleteDeck(b.dataset.deleteDeck)));
      } catch (err) {
        list.innerHTML = `<div class="alert alert-error">${esc(err.message)}</div>`;
      }
    },

    closeDecksModal() {
      $('savedDecksModal').classList.add('hidden');
    },

    async loadDeck(deckId) {
      if (this.busy) return;
      if (this.dirty && !confirm('Open another presentation and discard your unsaved edits?')) return;
      const op = this.beginOperation('load');
      try {
        const data = await readJson(await fetch(`/api/tools/ppt/decks/${encodeURIComponent(deckId)}`, {
          credentials: 'same-origin', cache: 'no-store',
        }), 'Could not open deck.');
        this.selectedIndex = 0;
        this.acceptDeck(data);
        $('fPptTopic').value = data.deck.title || '';
        $('fPptCourse').value = data.deck.courseTitle || '';
        $('fPptPresenter').value = data.deck.presenterName || '';
        $('fPptRoll').value = data.deck.presenterRoll || '';
        $('fPptDept').value = data.deck.department || '';
        $('fSlideCount').value = data.deck.slides.length || 8;
        $('slideCountVal').textContent = $('fSlideCount').value;
        $('fSimplicity').value = data.simplicity || 'Balanced';
        $('fTone').value = data.tone || 'Formal';
        $('fPptNotes').value = data.deck.sourceNotes || '';
        $('fPptReferences').value = '';
        this.closeDecksModal();
        this.showAlert('');
        this.showNotice('');
        this.setStatus('Loaded', 'pill pill-safe');
        this.renderDeckWorkspace();
      } catch (err) {
        this.showAlert(err.message);
      } finally {
        this.endOperation(op);
      }
    },

    async deleteDeck(deckId) {
      if (this.busy || !confirm('Delete this saved presentation?')) return;
      const op = this.beginOperation('delete');
      try {
        const query = deckId === this.currentDeckId && this.revision ? `?revision=${encodeURIComponent(this.revision)}` : '';
        await readJson(await fetch(`/api/tools/ppt/decks/${encodeURIComponent(deckId)}${query}`, {
          method: 'DELETE', credentials: 'same-origin',
        }), 'Could not delete presentation.');
        if (this.currentDeckId === deckId) {
          this.currentDeckId = null;
          this.currentDeck = null;
          this.revision = null;
          this.dirty = false;
          this.renderDeckWorkspace();
        }
      } catch (err) {
        this.showAlert(err.message);
      } finally {
        this.endOperation(op);
      }
      await this.openDecksModal();
    },
  };

  const THEMES = ['cobalt', 'slate', 'emerald', 'plum', 'midnight'];

  // Restore invalid intermediate visual edits after the normal editor is populated.
  const originalPopulate = window.PptApp.populateVisualEditor;
  window.PptApp.populateVisualEditor = function () {
    originalPopulate.call(this);
    const s = this.currentDeck && this.currentDeck.slides[this.selectedIndex];
    if (s && s._editorDraft) {
      Object.entries(s._editorDraft).forEach(([id, value]) => { if ($(id)) $(id).value = value; });
    }
  };

  document.addEventListener('DOMContentLoaded', () => window.PptApp.init());
})();
